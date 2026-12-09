"""[RADAR] Clasamentul laboratorului în panou, după costuri (cardul culoarului Laborator, cerut în P-URGENT U3).

Tabelul vechi din panou ordona strategiile după „rezultat %” al contului, adică mai ales după valoarea de piață a pozițiilor
încă deschise (pe 8.12: primele 11 locuri aveau 0 tranzacții închise), și arăta numai primele 12 din 26: brațele U3 (cele
care tranzacționează pe fluxul producției) și controalele aleatoare nu apăreau deloc.

Aici, pe fiecare braț, numai tranzacțiile ÎNCHISE, în pb pe tranzacție (independent de mărime), după toate costurile:
    pe închidere = `lab_tranzactii.ret` (umplerea simulatorului la ultima tranzacție, comision, alunecare, spread, funding);
    pe mijloc    = `lab_mijloc` (aceleași tranzacții, prețul de referință = mijlocul cotației, costurile la fel): fără
                   saltul bid/ask al ultimei tranzacții, deci cifra cinstită;
    intervalul 95% grupat pe blocuri de 6 h după ora ieșirii (tranzacțiile din același bloc nu sunt independente), numai
                   cu cel puțin 3 blocuri; culoarea verde/roșu numai când intervalul nu atinge 0;
    față de control = diferența de pb față de controlul grupului (U3: aleator de aceeași frecvență; D2: aleator pe coș;
                   D3/D4/D5: B04 rezidual; D10: mărimea după stop; D1: controlul înghețat), cu intervalul combinat.
Plus contul principal al simulării (tranzacțiile reale ale simulării, „peste prag” și „învățare” separat), cu netul din
registrul contabil [CONT] (numerarul: fill, comisioane, funding), ca să se vadă lângă brațele care îl copiază.
Ordinea: U3 și contul principal întâi (P-URGENT), apoi D1…D10, apoi variantele de parametri; în grup, întâi brațele cu
interval (≥ 3 blocuri), după pb pe mijloc (altfel pe închidere), apoi cele cu prea puține date; controlul la sfârșit. Doar citește memoria: nu schimbă nicio strategie, tranzacție sau limită."""
import math
import time

import numpy as np
import pandas as pd

H = 3_600_000
BLOC_H = 6
MIN_BLOCURI = 3
ORDINE_GRUP = ("U3", "Cont", "Producție", "D1", "D2", "D3", "D4", "D5", "D10", "Parametri")
NUME_GRUP = {"U3": "U3 · regula de intrare, pe fluxul producției", "Cont": "Contul principal al simulării",
             "Producție": "Producția în laborator", "D1": "D1 · acoperire BTC × ieșire", "D2": "D2 · selecție relativă",
             "D3": "D3 · înclinare pe regim", "D4": "D4 · funding și bază", "D5": "D5 · SHORT după salt eșuat",
             "D10": "D10 · dimensionare", "Parametri": "Variante de parametri"}
CONTROL = {"U3": "exp_u3_aleator2", "D1": "exp_d1_control", "D2": "exp_d2_aleator", "D3": "exp_d2_b04_rez",
           "D4": "exp_d2_b04_rez", "D5": "exp_d2_b04_rez", "D10": "exp_d10_stop"}


def _r(x, n=1):
    try:
        x = float(x)
        return round(x, n) if math.isfinite(x) else None
    except Exception:
        return None


def grup(sid: str) -> str:
    sid = str(sid)
    if sid == "productie":
        return "Producție"
    if sid.startswith("cont_"):
        return "Cont"
    if sid.startswith("exp_"):
        g = sid.split("_")[1] if len(sid.split("_")) > 1 else ""
        return {"d1": "D1", "d2": "D2", "d3": "D3", "d4": "D4", "d5": "D5", "d10": "D10", "u3": "U3"}.get(g, g.upper())
    return "Parametri"


def statistica(pb, t_ms) -> dict:
    """pb pe tranzacție: media, mediana, intervalul 95% grupat pe blocuri de 6 h (≥ 3 blocuri), nimerit %."""
    pb = np.asarray(pb, dtype=float)
    t = np.asarray(t_ms, dtype="int64")
    ok = np.isfinite(pb)
    pb, t = pb[ok], t[ok]
    n = int(len(pb))
    out = {"n": n, "pb": None, "mediana": None, "ic95": None, "plus_pct": None, "blocuri": 0, "_se": None}
    if not n:
        return out
    m = float(pb.mean())
    out.update({"pb": _r(m), "mediana": _r(float(np.median(pb))), "plus_pct": _r(100.0 * float((pb > 0).mean()))})
    bloc = t // (BLOC_H * H)
    out["blocuri"] = int(len(np.unique(bloc)))
    if out["blocuri"] >= MIN_BLOCURI:
        s = pd.Series(pb - m).groupby(bloc).sum()
        se = math.sqrt(float((s ** 2).sum())) / n
        out["_se"] = se
        out["ic95"] = _r(1.96 * se)
    return out


def _semn(st: dict):
    """+1 / −1 când intervalul 95% nu atinge 0; 0 altfel (gri)."""
    if st.get("pb") is None or st.get("ic95") is None:
        return 0
    return 1 if st["pb"] - st["ic95"] > 0 else -1 if st["pb"] + st["ic95"] < 0 else 0


def _cont_principal(store, mod: str, capital: float) -> list:
    """Tranzacțiile închise ale contului principal, cu netul din registrul contabil (fill + comisioane + funding)."""
    try:
        from .contabilitate_pnl import SituatiePnL
        tr = SituatiePnL(store, mod, capital).tranzactii()
    except Exception:
        tr = {}
    rows = store.query("SELECT id, side, size, entry, entry_ts, exit_ts, pnl, why FROM trades WHERE mode=? AND exit_ts IS NOT NULL",
                       (mod,))
    out = []
    for tid, side, size, entry, ets, xts, pnl, why in rows:
        notional = abs(float(size or 0.0)) * float(entry or 0.0)
        if notional <= 0:
            continue
        t = tr.get(tid)
        net = float(t["net"]) if t is not None and t.get("net") is not None else float(pnl or 0.0)
        out.append({"id": tid, "invatare": str(why or "").startswith("[învățare]"), "side": 1 if side == "long" else -1,
                    "t1": int(xts), "pb": net / notional * 1e4, "pnl": net, "din_registru": t is not None})
    return out


def clasament(store, strategii: list = None, stari: dict = None, mod: str = "simulare", capital: float = 10000.0,
              now_ms: int = None) -> dict:
    """/api/laborator: un rând pe braț, ordonat pe grupuri; cifrele numai din tranzacțiile închise."""
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    strategii = list(strategii or [])
    stari = stari or {}
    try:
        tr = store.df("SELECT strategie, side, t1, ret, pnl, motiv FROM lab_tranzactii")
    except Exception:
        tr = pd.DataFrame(columns=["strategie", "side", "t1", "ret", "pnl", "motiv"])
    try:
        mj = store.df("SELECT strategie, t1, notional, pnl_mijloc FROM lab_mijloc")
    except Exception:
        mj = pd.DataFrame(columns=["strategie", "t1", "notional", "pnl_mijloc"])
    G = {k: g for k, g in tr.groupby("strategie")} if len(tr) else {}
    M = {k: g for k, g in mj.groupby("strategie")} if len(mj) else {}
    info = {str(s.get("id")): s for s in strategii}
    ids = list(info)
    for k in list(G) + list(M):  # un braț cu tranzacții, dar ieșit din clasamentul laboratorului, tot apare
        if k not in info:
            ids.append(k)
            info[k] = {"id": k, "nume": k}
    rows = []
    for sid in dict.fromkeys(ids):
        s = info[sid]
        g = G.get(sid)
        if g is None:
            g = pd.DataFrame(columns=["side", "t1", "ret", "pnl", "motiv"])
        pb_c = g["ret"].astype(float).to_numpy() * 1e4
        t1 = g["t1"].astype("int64").to_numpy() if len(g) else np.array([], dtype="int64")
        st_c = statistica(pb_c, t1)
        m = M.get(sid)
        if m is not None and len(m):
            nt = m["notional"].astype(float).clip(lower=1e-9)
            st_m = statistica((m["pnl_mijloc"].astype(float) / nt * 1e4).to_numpy(), m["t1"].astype("int64").to_numpy())
        else:
            st_m = statistica([], [])
        side = g["side"].astype(float).to_numpy() if len(g) else np.array([])
        a = stari.get(sid) or {}
        rows.append({"id": sid, "nume": s.get("nume") or sid, "grup": grup(sid), "zile": s.get("zile"),
                     "rezultat_pct": s.get("rezultat_pct"), "deschise": len(a.get("pos") or {}),
                     "inchise": st_c["n"], "inchise_24h": int((t1 >= now_ms - 24 * H).sum()),
                     "long_n": int((side > 0).sum()), "short_n": int((side < 0).sum()),
                     "long_pb": _r(pb_c[side > 0].mean()) if (side > 0).any() else None,
                     "short_pb": _r(pb_c[side < 0].mean()) if (side < 0).any() else None,
                     "stop_pct": _r(100.0 * float((g["motiv"] == "stop").mean())) if len(g) else None,
                     "pnl_usd": _r(float(g["pnl"].astype(float).sum()), 2) if len(g) else 0.0,
                     "inchidere": st_c, "mijloc": st_m, "validare": s.get("validare")})
    # contul principal al simulării: peste prag și „învățare” separat
    try:
        cp = _cont_principal(store, mod, capital)
    except Exception:
        cp = []
    for sid, nume, inv in (("cont_peste_prag", "Contul principal: peste prag", False),
                           ("cont_invatare", "Contul principal: „învățare” (U1)", True)):
        x = [t for t in cp if t["invatare"] == inv]
        pb = np.array([t["pb"] for t in x], dtype=float)
        t1 = np.array([t["t1"] for t in x], dtype="int64")
        sd = np.array([t["side"] for t in x], dtype=float)
        st = statistica(pb, t1)
        rows.append({"id": sid, "nume": nume, "grup": "Cont", "zile": None, "rezultat_pct": None, "deschise": None,
                     "inchise": st["n"], "inchise_24h": int((t1 >= now_ms - 24 * H).sum()),
                     "long_n": int((sd > 0).sum()), "short_n": int((sd < 0).sum()),
                     "long_pb": _r(pb[sd > 0].mean()) if (sd > 0).any() else None,
                     "short_pb": _r(pb[sd < 0].mean()) if (sd < 0).any() else None, "stop_pct": None,
                     "pnl_usd": _r(sum(t["pnl"] for t in x), 2), "inchidere": st,
                     # netul din registru este deja numerarul real (fill-ul include spreadul): e cifra „cinstită”
                     "mijloc": dict(st), "din_registru": all(t["din_registru"] for t in x) if x else None,
                     "validare": None})
    byid = {r["id"]: r for r in rows}
    for r in rows:
        r["control"] = CONTROL.get(r["grup"])
        if r["grup"] == "Cont":
            r["control"] = CONTROL["U3"]  # contul principal se compară cu aleatorul U3 (aceleași piețe lichide, 6 h)
        r["este_control"] = r["id"] in CONTROL.values() and r["control"] == r["id"]
        r["cifra"] = "mijloc" if r["mijloc"]["n"] else "inchidere"
        x = r[r["cifra"]]
        r["pb"], r["ic95"], r["semn"] = x["pb"], x["ic95"], _semn(x)
        r["fata_de_control_pb"] = r["fata_de_control_ic95"] = None
        r["fata_de_control_semn"] = 0
        c = byid.get(r["control"]) if r["control"] and not r["este_control"] else None
        if c is not None:
            cx = c[r["cifra"]] if c[r["cifra"]]["n"] else c["inchidere"]
            if x["pb"] is not None and cx["pb"] is not None:
                d = x["pb"] - cx["pb"]
                r["fata_de_control_pb"] = _r(d)
                if x["_se"] is not None and cx["_se"] is not None:
                    ic = 1.96 * math.sqrt(x["_se"] ** 2 + cx["_se"] ** 2)
                    r["fata_de_control_ic95"] = _r(ic)
                    r["fata_de_control_semn"] = 1 if d - ic > 0 else -1 if d + ic < 0 else 0
    for r in rows:
        for k in ("inchidere", "mijloc"):
            r[k].pop("_se", None)

    def cheie(r):
        gi = ORDINE_GRUP.index(r["grup"]) if r["grup"] in ORDINE_GRUP else len(ORDINE_GRUP)
        # întâi brațele cu interval (≥ 3 blocuri de 6 h), apoi cele cu prea puține date: 2 tranzacții norocoase nu urcă primele
        return (gi, 1 if r["este_control"] else 0, 0 if r["pb"] is not None else 1, 0 if r["ic95"] is not None else 1,
                -(r["pb"] or 0.0), str(r["nume"]))
    rows.sort(key=cheie)
    cu = [r for r in rows if r["inchise"]]
    return {"randuri": rows, "n_brate": len([r for r in rows if r["grup"] != "Cont"]),
            "cu_tranzactii": len(cu), "inchise": int(sum(r["inchise"] for r in rows if r["grup"] != "Cont")),
            "inchise_24h": int(sum(r["inchise_24h"] for r in rows if r["grup"] != "Cont")),
            "deschise": int(sum(r["deschise"] or 0 for r in rows)), "grupuri": NUME_GRUP, "bloc_h": BLOC_H,
            "min_blocuri": MIN_BLOCURI, "calculat": now_ms}
