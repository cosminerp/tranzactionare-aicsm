"""[RADAR] A7, partea a doua — lanțul selectabil al unei decizii de birou: analiști → coordonator → CIO → CRO → rezultat.

Numai citire: conexiune read-only, o singură tranzacție de citire (aceeași stare a bazei pentru tot răspunsul = același
`as_of`), fără tabele noi, fără scrieri. Pentru orice bară a unui birou:
  1. analiștii: versiunea folosită de coordonator, ce a spus fiecare rol (voturi, șanse, cost, funding, regim) și cum a
     ieșit fiecare vot după 6 h, plus precizia rolului pe tot istoricul biroului (după costuri);
  2. coordonatorul: candidații (voturile însumate, șansele R09 / R10, costul, fundingul) cu netul realizat pe fiecare sens;
  3. CIO: ce a propus fiecare versiune (control / învățat) și ce a refuzat, cu motivul;
  4. CRO: verdictul, ponderea aprobată și motivele;
  5. rezultatul: pe poziție (pondere × net) și total, contrafactualul refuzatelor, echipa fără fiecare rol.

Controlul DB = API: decizia de control e refăcută aici din prognozele scrise în registru ÎNAINTE de emiterea ei, cu
aceeași regulă înghețată (`coordinator.decide_ctl`); candidații din `acad_coord_x` sunt comparați cu voturile refăcute;
rezultatul fiecărei decizii maturizate e refăcut din etichetele `lab_scenarii` (aceleași ca ale analiștilor). Abaterile se
numără, nu se ascund. Panoul citește apoi înapoi cifrele afișate (UI = API)."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import pandas as pd

from .company import coordinator, registry
from .company.academy import H, ROLURI

HC = coordinator.HC
CTL, G1 = coordinator.CTL, coordinator.G1
SELECTIE = coordinator.SELECTIE
ORDINE = ("R01", "R02", "R03", "R06", "R07", "R09", "R10", "R04", "R05", "R08")
EPS = 1e-6
_CACHE: dict = {}
TTL_S = 60


def _ro(db):
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=10)
    con.isolation_level = None
    return con


def _j(x, d=None):
    try:
        return json.loads(x) if x else d
    except Exception:                    # noqa: BLE001
        return d


def _f(x):
    return None if x is None or x != x else float(x)


def _baza(sy: str) -> str:
    return (sy or "").split("/")[0]


def _cheie_poz(poz) -> list:
    return sorted((p.get("symbol"), int(p.get("sens", 0)), int(p.get("voturi", 0))) for p in (poz or []))


def _prognoze(con, ts: int, desk: str) -> pd.DataFrame:
    """Prognozele pe 6 h ale celor zece analiști ai biroului la bara `ts` (cheia primară începe cu ts, analyst_id)."""
    return pd.read_sql("SELECT analyst_id, model, desk, rol, symbol, sens, tip, valoare, ales, scris_la FROM acad_prognoze "
                       "WHERE ts = ? AND analyst_id >= ? AND analyst_id < ? AND h = ?", con,
                       params=(int(ts), f"{desk}-", f"{desk}.", HC))


def _etichete(con, ts_list) -> dict:
    """(ts, simbol) → (net LONG, net SHORT, brut, funding, cost realizat), din `lab_scenarii` pe 6 h."""
    if not ts_list or con.execute("SELECT 1 FROM sqlite_master WHERE name = 'lab_scenarii'").fetchone() is None:
        return {}
    E = pd.read_sql("SELECT ts, symbol, brut_pb, fund_pb, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = ? AND ts >= ? AND ts <= ? "
                    "AND net_long_pb IS NOT NULL", con, params=(HC, int(min(ts_list)), int(max(ts_list))))
    out = {}
    for t, s, b, f, nl, ns in E.itertuples(index=False):
        cost = None if b is None or f is None or nl is None else float(b) - float(nl) - float(f)
        out[(int(t), s)] = (_f(nl), _f(ns), _f(b), _f(f), cost)
    return out


def _rezultat(poz, L: dict, ts: int, cheie: str):
    """Σ pondere × netul realizat pe sens (aceeași formulă ca la maturizare) + detaliul pe poziție."""
    tot, n, det = 0.0, 0, []
    for p in poz or []:
        e = L.get((int(ts), p.get("symbol")))
        w = float(p.get(cheie, p.get("w_cio", 0.0)) or 0.0)
        net = None if e is None else (e[0] if int(p.get("sens", 0)) > 0 else e[1])
        if net is not None:
            tot += w * net
            n += 1
        det.append({"symbol": p.get("symbol"), "sens": int(p.get("sens", 0)), "pondere": w, "net_pb": net,
                    "contributie_pb": None if net is None else w * net})
    return tot, n, det


def _citeste_decizii(con, desk: str) -> pd.DataFrame:
    return pd.read_sql("SELECT ts, model, decizie, pozitii, motive, surse, refuzat, cro, cro_motive, comparatie, emis_la, provenienta, "
                       "net_pb, net_pb_0, contrafactual_pb, n_etichete, stare, rev, actualizat_la FROM acad_decizii WHERE desk = ? AND h = ? "
                       "ORDER BY ts", con, params=(desk, HC))


def _control_bara(F: pd.DataFrame, desk: str, rd: dict) -> dict:
    """Decizia de control refăcută din prognozele scrise până la emiterea ei; voturile și versiunile folosite comparate."""
    em = int(rd["emis_la"]) if rd.get("emis_la") is not None else None
    dupa = int((F["scris_la"] > em).sum()) if em is not None and len(F) else 0
    F0 = F[~(F["scris_la"] > em)] if em is not None else F      # fără ora scrierii = citită (ca la coordonator)
    I = coordinator._intrari(F0, desk)
    poz, mot, ref = coordinator.decide_ctl(I)
    su = _j(rd.get("surse"), {}) or {}
    return {"I": I, "poz": poz, "motive": mot, "refuzat": ref, "dupa_emitere": dupa,
            "decizie_ok": _cheie_poz(poz) == _cheie_poz(_j(rd.get("pozitii"), [])) and _cheie_poz(ref) == _cheie_poz(_j(rd.get("refuzat"), []))
            and (_j(rd.get("motive"), []) or [])[:len(mot)] == mot,
            "voturi_ok": su.get("voturi") == I["voturi"] and su.get("folosite") == I["surse"] and sorted(su.get("lipsa") or []) == sorted(I["lipsa"])}


def _control_birou(con, desk: str, D: pd.DataFrame, L: dict) -> dict:
    """Aceleași verificări pe toate barele biroului (cache 60 s pe birou: refacerea citește toate prognozele lui)."""
    n_dec = n_dec_ok = n_vot_ok = dupa = 0
    abateri = []
    for r in D[D["model"] == CTL].to_dict("records"):
        c = _control_bara(_prognoze(con, int(r["ts"]), desk), desk, r)
        n_dec += 1
        n_dec_ok += int(c["decizie_ok"])
        n_vot_ok += int(c["voturi_ok"])
        dupa += c["dupa_emitere"]
        if not (c["decizie_ok"] and c["voturi_ok"]) and len(abateri) < 20:
            abateri.append({"ts": int(r["ts"]), "ce": "decizia" if not c["decizie_ok"] else "voturile / versiunile folosite"})
    n_net = n_net_ok = 0
    for r in D[D["stare"] == "complete"].to_dict("records"):
        net, n, _ = _rezultat(_j(r["pozitii"], []), L, r["ts"], "w_cro")
        n_net += 1
        ok = n == len(_j(r["pozitii"], []) or []) and r["net_pb"] is not None and abs(net - float(r["net_pb"])) < EPS
        n_net_ok += int(ok)
        if not ok and len(abateri) < 20:
            abateri.append({"ts": int(r["ts"]), "ce": f"rezultatul {r['model']}: registru {r['net_pb']}, refăcut {round(net, 6)} ({n} etichete)"})
    return {"decizii_ctl": n_dec, "decizii_refacute": n_dec_ok, "voturi_identice": n_vot_ok, "prognoze_dupa_emitere": dupa,
            "rezultate_maturizate": n_net, "rezultate_refacute": n_net_ok, "abateri": abateri}


def _precizie_roluri(D: pd.DataFrame, X: pd.DataFrame, L: dict) -> dict:
    """Precizia fiecărui rol pe istoricul biroului, numai pe barele cu etichetă (după costuri, pe 6 h):
    selecția = voturile care au ieșit pe plus după cost; R09 / R10 = șansa medie dată față de frecvența realizată;
    R04 / R05 = eroarea medie absolută a costului / fundingului estimat față de cel realizat."""
    out = {}
    vot = {r: [0, 0, 0.0, 0] for r in SELECTIE}                       # n, pe plus, Σ net, direcția nimerită (brut)
    for r in D[D["model"] == CTL].to_dict("records"):
        for rol, v in ((_j(r["surse"], {}) or {}).get("voturi") or {}).items():
            if rol not in vot:
                continue
            for sy, se in v.items():
                e = L.get((int(r["ts"]), sy))
                if e is None or e[0] is None:
                    continue
                net = e[0] if int(se) > 0 else e[1]
                a = vot[rol]
                a[0] += 1; a[1] += int(net > 0); a[2] += net; a[3] += int((e[2] or 0) * int(se) > 0)
    for rol, (n, p, s, d) in vot.items():
        out[rol] = {"tip": "selectie", "n": n, "pe_plus_pct": 100.0 * p / n if n else None, "net_mediu_pb": s / n if n else None,
                    "directie_pct": 100.0 * d / n if n else None}
    acc = {"R09": [0, 0.0, 0], "R10": [0, 0.0, 0], "R04": [0, 0.0], "R05": [0, 0.0]}
    for t, sy, pl, ps, cost, fund in X[["ts", "symbol", "pl", "ps", "cost", "fund"]].itertuples(index=False):
        e = L.get((int(t), sy))
        if e is None or e[0] is None:
            continue
        if pl == pl and pl is not None:
            a = acc["R09"]; a[0] += 1; a[1] += float(pl); a[2] += int(e[0] > 0)
        if ps == ps and ps is not None:
            a = acc["R10"]; a[0] += 1; a[1] += float(ps); a[2] += int(e[1] > 0)
        if cost == cost and cost is not None and e[4] is not None:
            a = acc["R04"]; a[0] += 1; a[1] += abs(float(cost) - e[4])
        if fund == fund and fund is not None and e[3] is not None:
            a = acc["R05"]; a[0] += 1; a[1] += abs(float(fund) - e[3])
    for rol in ("R09", "R10"):
        n, sp, k = acc[rol]
        out[rol] = {"tip": "prob", "n": n, "sansa_medie_pct": 100.0 * sp / n if n else None, "realizat_pct": 100.0 * k / n if n else None}
    for rol in ("R04", "R05"):
        n, se = acc[rol]
        out[rol] = {"tip": "cost", "n": n, "eroare_medie_pb": se / n if n else None}
    out["R08"] = {"tip": "regim", "n": None}
    return out


def _analisti(I: dict, rd: dict, simb_cheie, L: dict, ts: int, prec: dict) -> list:
    su = _j(rd.get("surse"), {}) or {}
    fol = su.get("folosite") or {}
    an = []
    for rol in ORDINE:
        nume, tip = ROLURI[rol][0], ROLURI[rol][1]
        x = {"rol": rol, "nume": nume, "tip": tip, "ce_produce": ROLURI[rol][4], "versiune": fol.get(rol), "lipseste": rol in (su.get("lipsa") or []),
             "precizie": prec.get(rol)}
        if rol in SELECTIE:
            vv = []
            for sy, se in sorted((I["voturi"].get(rol) or {}).items(), key=lambda kv: (-kv[1], kv[0])):
                e = L.get((int(ts), sy))
                vv.append({"symbol": sy, "sens": int(se), "net_pb": None if e is None else (e[0] if se > 0 else e[1])})
            x["voturi"] = vv
            x["abtinere"] = rol in I["voturi"] and not vv
        elif rol in ("R09", "R10"):
            d = I["pl"] if rol == "R09" else I["ps"]
            x["sanse"] = [{"symbol": sy, "p": _f(d.get(sy)), "net_pb": None if L.get((int(ts), sy)) is None else L[(int(ts), sy)][0 if rol == "R09" else 1]}
                          for sy in simb_cheie if sy in d]
            x["n_instrumente"] = len(d)
        elif rol in ("R04", "R05"):
            d = I["cost"] if rol == "R04" else I["fund"]
            x["estimari"] = [{"symbol": sy, "pb": _f(d.get(sy)), "realizat_pb": None if L.get((int(ts), sy)) is None else L[(int(ts), sy)][4 if rol == "R04" else 3]}
                             for sy in simb_cheie if sy in d]
            x["n_instrumente"] = len(d)
        else:
            x["p_stres"] = _f(I["pstres"])
            x["prag"] = coordinator.REGULI_CTL["p_stres"]
        an.append(x)
    return an


def _model(rd: dict, L: dict, ts: int) -> dict:
    poz, ref = _j(rd.get("pozitii"), []) or [], _j(rd.get("refuzat"), []) or []
    net, n, det = _rezultat(poz, L, ts, "w_cro")
    cf, ncf, detcf = _rezultat(ref, L, ts, "w_cio")
    st = rd.get("stare")
    return {"model": rd["model"], "eticheta": "regula simplă (control)" if rd["model"] == CTL else "candidatul învățat",
            "decizie": rd.get("decizie"), "provenienta": rd.get("provenienta"), "emis_la": rd.get("emis_la"),
            "cio": {"propuse": [{k: p.get(k) for k in ("symbol", "sens", "voturi", "p", "cost", "fund", "asteptat", "w_cio")} for p in poz],
                    "refuzate": [{k: p.get(k) for k in ("symbol", "sens", "voturi", "p", "cost", "fund", "asteptat", "w_cio")} for p in ref],
                    "motive": _j(rd.get("motive"), []) or []},
            "cro": {"verdict": rd.get("cro"), "motive": _j(rd.get("cro_motive"), []) or [],
                    "aprobate": [{"symbol": p.get("symbol"), "sens": p.get("sens"), "w_cio": p.get("w_cio"), "w_cro": p.get("w_cro")} for p in poz]},
            "rezultat": {"stare": st, "rev": rd.get("rev"), "net_pb": _f(rd.get("net_pb")), "net_pb_0": _f(rd.get("net_pb_0")),
                         "contrafactual_pb": _f(rd.get("contrafactual_pb")), "n_etichete": rd.get("n_etichete"), "maturizat_la": int(ts) + HC * H,
                         "pozitii": det, "refuzate": detcf,
                         "refacut_pb": net if (n == len(poz) and (poz or st == "complete")) else None,
                         "refacut_ok": None if st != "complete" else bool(n == len(poz) and rd.get("net_pb") is not None and abs(net - float(rd["net_pb"])) < EPS)},
            "comparatie": _j(rd.get("comparatie"), None)}


def lant(db, desk: str, ts: int | None = None, intrari: bool = False, acum_ms: int | None = None) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    t0 = time.perf_counter()
    if desk not in registry.BIROURI:
        return {"as_of": acum, "eroare": "birou necunoscut"}
    con = _ro(db)
    try:
        con.execute("BEGIN")                                     # o singură stare a bazei pentru tot răspunsul
        if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'acad_decizii'").fetchone() is None:
            return {"as_of": acum, "pornita": False, "mesaj": "Coordonatorul de birou nu a făcut încă primul pas."}
        birouri = [{"desk": d, "nume": registry.BIROURI[d], "decizii": n, "intrari": k} for d, n, k in con.execute(
            "SELECT desk, COUNT(*), SUM(decizie != 'CASH') FROM acad_decizii WHERE desk != '-' AND model = ? GROUP BY desk ORDER BY desk", (CTL,))]
        D = _citeste_decizii(con, desk)
        if D.empty:
            return {"as_of": acum, "pornita": True, "desk": desk, "nume": registry.BIROURI[desk], "birouri": birouri, "bare": [],
                    "mesaj": "Biroul nu are încă decizii (analiștii lui nu au prognoze)."}
        ts_all = sorted(int(t) for t in D["ts"].unique())
        L = _etichete(con, ts_all)
        X = pd.read_sql("SELECT ts, symbol, voturi, pl, ps, cost, fund, pstres FROM acad_coord_x WHERE desk = ?", con, params=(desk,))
        bare = []
        for t in reversed(ts_all):
            g = {r["model"]: r for r in D[D["ts"] == t].to_dict("records")}
            c, gg = g.get(CTL, {}), g.get(G1, {})
            bare.append({"ts": t, "ctl": c.get("decizie"), "ctl_net": _f(c.get("net_pb")), "g1": gg.get("decizie"), "g1_net": _f(gg.get("net_pb")),
                         "stare": c.get("stare"), "intrare": c.get("decizie", "CASH") != "CASH" or gg.get("decizie", "CASH") != "CASH"})
        alese = [b for b in bare if b["intrare"]] if intrari else bare
        if ts is None or int(ts) not in ts_all:
            ts = (alese or bare)[0]["ts"]
        ts = int(ts)
        g = {r["model"]: r for r in D[D["ts"] == ts].to_dict("records")}
        rc = g.get(CTL) or next(iter(g.values()))
        F = _prognoze(con, ts, desk)
        cb = _control_bara(F, desk, rc)
        I = cb["I"]
        Xb = X[X["ts"] == ts]
        # candidații coordonatorului (registru) față de voturile refăcute din prognoze
        tv = coordinator._total_voturi(I)
        x_ok = all(abs(float(v) - float(tv.get(sy, 0))) < EPS for sy, v in zip(Xb["symbol"], Xb["voturi"])) and set(Xb["symbol"]) == set(I["simboluri"])
        cand = []
        for r in Xb.itertuples(index=False):
            e = L.get((ts, r.symbol))
            cand.append({"symbol": r.symbol, "voturi": _f(r.voturi), "pl": _f(r.pl), "ps": _f(r.ps), "cost": _f(r.cost), "fund": _f(r.fund),
                         "net_long_pb": None if e is None else e[0], "net_short_pb": None if e is None else e[1]})
        cand.sort(key=lambda c: (-abs(c["voturi"] or 0), -max(c["pl"] or 0, c["ps"] or 0), c["symbol"]))
        cheie = []
        for m in g.values():
            for p in (_j(m.get("pozitii"), []) or []) + (_j(m.get("refuzat"), []) or []):
                if p.get("symbol") not in cheie:
                    cheie.append(p.get("symbol"))
        for c in cand:
            if len(cheie) >= 6:
                break
            if c["symbol"] not in cheie and (c["voturi"] or 0) != 0:
                cheie.append(c["symbol"])
        k_ts = f"{Path(db).resolve()}|{desk}"
        hit = _CACHE.get(k_ts)
        amprenta = (len(D), int(D["actualizat_la"].max() or 0), int(D["rev"].fillna(0).sum()), len(L))
        if hit and hit[0] == amprenta and time.time() - hit[1] < TTL_S:
            ctrl, prec = hit[2], hit[3]
        else:
            ctrl, prec = _control_birou(con, desk, D, L), _precizie_roluri(D, X, L)
            _CACHE[k_ts] = (amprenta, time.time(), ctrl, prec)
        fara = [{"rol": r, "nume": ROLURI[r][0] if r in ROLURI else "control: R01 numărat de două ori", "schimbat": bool(s), "decizie": d,
                 "net_pb": _f(n)} for r, s, d, n in con.execute(
            "SELECT rol, schimbat, decizie, net_pb FROM acad_decizii_fara WHERE ts = ? AND desk = ? AND model = ? ORDER BY rol", (ts, desk, CTL))]
        modele = [_model(g[m], L, ts) for m in (CTL, G1) if m in g]
        i = [b["ts"] for b in alese].index(ts) if ts in [b["ts"] for b in alese] else None
        return {
            "as_of": acum, "pornita": True, "desk": desk, "nume": registry.BIROURI[desk], "ts": ts, "intrari": bool(intrari),
            "birouri": birouri, "bare": alese, "n_bare": len(bare), "n_intrari": sum(b["intrare"] for b in bare),
            "mai_noua": alese[i - 1]["ts"] if i is not None and i > 0 else None,
            "mai_veche": alese[i + 1]["ts"] if i is not None and i + 1 < len(alese) else None,
            "analisti": _analisti(I, rc, cheie, L, ts, prec), "candidati": cand[:10], "n_candidati": len(cand),
            "pstres": _f(I["pstres"]), "modele": modele, "fara": fara,
            "control": {"bara": {"decizie_refacuta": cb["decizie_ok"], "voturi_identice": cb["voturi_ok"], "candidati_identici": bool(x_ok),
                                 "prognoze_dupa_emitere": cb["dupa_emitere"], "prognoze_citite": int(len(F)),
                                 "rezultate_refacute": [m["rezultat"]["refacut_ok"] for m in modele]},
                        "birou": ctrl},
            "unitate": "pb din capitalul virtual al biroului (pondere × netul realizat pe 6 h, după cost și funding); cash = 0",
            "durata_s": round(time.perf_counter() - t0, 3),
        }
    finally:
        try:
            con.execute("COMMIT")
        except Exception:                # noqa: BLE001
            pass
        con.close()
