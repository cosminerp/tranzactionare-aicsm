"""[RADAR] U4 (PLAN, P-URGENT): tranzacțiile de azi în panou și cum s-au descurcat vocile.

1. `tranzactii_azi`: tranzacțiile din ultimele 24 h (intrate, ieșite sau încă deschise), inclusiv cele de „învățare”
   (`why` începe cu „[învățare]”, engine._intrare_invatare), cu motivul fiecăreia. Pe fiecare: semnalul fiecărei voci la
   intrare (rândul din `jurnal_ai` al barei pe care s-a decis = intrare − 1 bară, fiindcă rândul barei intrării se scrie
   după ea; fără el, numerele din `why`; `control_intrari` le compară cu motivul) și, după închidere, ce a
   mers și ce nu, voce cu voce: o voce a nimerit dacă semnul ei = direcția pieței între intrare și ieșire. Pozițiile
   încă deschise primesc un verdict provizoriu, pe prețul de acum. Lângă: mișcarea BTC în aceeași perioadă (factorul
   comun) și știrile pieței din jurul tranzacției.
2. `directie_voci`: procentul de direcție corectă al fiecărei voci pe ultimele 24 de ore verificate, live: fiecare
   predicție orară, pe fiecare piață (prima copie a barei), verificată după orizont pe prețul mark (fără saltul bid/ask;
   fără mark, închiderea), comparat cu ziua dinainte și cu referința „toate LONG”.

Doar citește memoria: nu schimbă nicio decizie, tranzacție, limită sau poziție de studiu. Fără informații din viitor:
verdictul unei voci folosește doar prețurile de după decizie, iar o poziție deschisă e marcată „provizoriu”."""
import math
import re
import time

import numpy as np
import pandas as pd

H = 3_600_000
ZI = 86_400_000
PRAG_VOCE = 0.05          # |semnal| sub prag = voce neutră: nu e judecată
PRAG_MISCARE_PB = 10.0    # mișcare sub 10 pb = „fără mișcare”: nimeni nu e judecat (spreadul tipic e 17–24 pb)
MIN_RANDURI = 8           # sub 8 tranzacții în 24 h, tabelul se completează cu cele mai recente de dinainte
NUME = {"trend": "Trend", "revenire": "Revenire", "relatii": "Relații", "stiri": "Știri", "maestri": "Maeștri",
        "ml": "Model complet", "kronos": "Kronos", "istoric": "15 ani", "ansamblu": "AI (ansamblu)"}
SCURT = {"trend": "TR", "revenire": "REV", "relatii": "REL", "stiri": "ȘT", "maestri": "MAE", "ml": "ML",
         "kronos": "KR", "istoric": "15A", "ansamblu": "AI"}
RE_VOCE = re.compile(r"\b(trend|revenire|relatii|stiri|maestri|ml|kronos|istoric) ([+-]?\d+(?:\.\d+)?)")
INVATARE = "[învățare]"
BTC = "BTC/USD:USD"


def _voci():
    try:
        from .brain import VOCI
        return list(VOCI)
    except Exception:
        return ["trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric"]


def _f(x, n=2):
    try:
        x = float(x)
        return round(x, n) if math.isfinite(x) else None
    except Exception:
        return None


def _ok(x) -> bool:
    try:
        return x is not None and math.isfinite(float(x)) and float(x) > 0
    except Exception:
        return False


def _verdict(semnal, miscare):
    """corect / gresit / neutru (voce sub prag) / fara (piața nu s-a mișcat destul ca să judece pe cineva)."""
    if semnal is None or not math.isfinite(semnal) or abs(semnal) < PRAG_VOCE:
        return "neutru"
    if miscare is None or abs(miscare) * 1e4 < PRAG_MISCARE_PB:
        return "fara"
    return "corect" if np.sign(semnal) == np.sign(miscare) else "gresit"


def _voci_la_intrare(store, sym: str, entry_ts: int, why: str, bar_ms: int = H):
    """Semnalele vocilor pe bara pe care s-a decis intrarea; fără rândul ei, numerele scrise în motiv („trend -0.18, …”).
    Rândul `jurnal_ai` al barei X se scrie la decizia de după închiderea ei (X + 1 bară): la intrare se vedea cel mult
    bara „intrare − 1 bară” (cel mult 3 h înainte). Un rând cu ts în (intrare − 1 bară, intrare] a fost scris DUPĂ
    intrare: informație din viitor, deci nu se folosește (aceeași regulă ca radar_pozitii și brain.explica_tranzactii)."""
    voci = _voci()
    hi = int(entry_ts) - int(bar_ms)
    try:
        cols = ", ".join(voci)
        r = store.query(f"SELECT ts, semnal, {cols} FROM jurnal_ai WHERE symbol=? AND ts<=? AND ts>=? "
                        "ORDER BY ts DESC LIMIT 1", (sym, hi, hi - 3 * H))
    except Exception:
        r = []
    if r:
        row = r[0]
        return {v: _f(row[2 + i], 3) for i, v in enumerate(voci)}, _f(row[1], 3), "jurnal_ai", int(row[0])
    got = {k: float(x) for k, x in RE_VOCE.findall(why or "")}
    m = re.search(r"semnal AI ([+-]?\d+(?:\.\d+)?)", why or "")
    return {v: got.get(v) for v in voci}, (float(m.group(1)) if m else None), "motiv", None


TOL_CONTROL = 0.011       # numerele din motiv au 2 zecimale


def control_intrari(store, mod: str = "simulare", now_ms: int = None, bar_ms: int = H) -> dict:
    """Controlul vocilor la intrare, pe TOATE tranzacțiile modului intrate până la now_ms: bara aleasă (intrare − 1
    bară) trebuie să dea aceleași numere pe care motorul le-a scris în motiv la intrare (vocile „trend -0.18, …” și
    „semnal AI x”). Numără și rândurile scrise după intrare, pe care regula veche le-ar fi luat (excluse acum).
    Diferențele rămase vin din intrările din mijlocul barei (calea rapidă a știrilor recalculează semnalul fără să
    scrie rând nou) și din vocile sub 0,05, pe care jurnalul nu le scrie: acolo panoul arată numerele din motiv."""
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    voci = _voci()
    out = {"regula": "bara deciziei = ultimul rând jurnal_ai cu ts ≤ intrare − 1 bară (cel mult 3 h înainte)",
           "tranzactii": 0, "cu_rand": 0, "din_motiv": 0, "dupa_intrare_excluse": 0,
           "voci_n": 0, "voci_egale": 0, "semnal_n": 0, "semnal_egal": 0, "abateri": []}
    try:
        rows = store.query("SELECT id, symbol, entry_ts, why FROM trades WHERE mode=? AND entry_ts <= ? "
                           "ORDER BY entry_ts", (mod, now_ms))
    except Exception:
        return out
    cols = ", ".join(voci)
    for tid, sym, e_ts, why in rows:
        e_ts = int(e_ts)
        out["tranzactii"] += 1
        vs, sem, sursa, bara = _voci_la_intrare(store, sym, e_ts, why, bar_ms)
        try:   # un rând scris după intrare (bara intrării), pe care „ultimul rând ≤ intrare” l-ar fi luat
            out["dupa_intrare_excluse"] += bool(store.query(
                "SELECT 1 FROM jurnal_ai WHERE symbol=? AND ts>? AND ts<=? LIMIT 1", (sym, e_ts - int(bar_ms), e_ts)))
        except Exception:
            pass
        if sursa != "jurnal_ai":
            out["din_motiv"] += 1
            continue
        out["cu_rand"] += 1
        scrise = {k: float(x) for k, x in RE_VOCE.findall(why or "")}
        m = re.search(r"semnal AI ([+-]?\d+(?:\.\d+)?)", why or "")
        dif = []
        for k, x in scrise.items():
            out["voci_n"] += 1
            y = vs.get(k)
            if y is not None and abs(y - x) <= TOL_CONTROL:
                out["voci_egale"] += 1
            else:
                dif.append(f"{k} {x:+.2f} → {'—' if y is None else f'{y:+.2f}'}")
        if m:
            out["semnal_n"] += 1
            x = float(m.group(1))
            if sem is not None and abs(sem - x) <= TOL_CONTROL:
                out["semnal_egal"] += 1
            else:
                dif.append(f"semnal AI {x:+.2f} → {'—' if sem is None else f'{sem:+.2f}'}")
        if dif and len(out["abateri"]) < 30:
            out["abateri"].append({"id": int(tid), "simbol": sym, "intrare_ts": e_ts, "bara": bara,
                                   "mijlocul_barei": bool(e_ts % int(bar_ms) > 300_000),
                                   "dif": dif[:6]})
    return out


def tipuri_m15_pe_trade(store, ids: list) -> dict:
    """{trade_id: (tip, simbol, sens)} pentru intențiile M15 executate; o tranzacție cu mai multe intenții nu primește tip."""
    out, dubluri = {}, set()
    for k in range(0, len(ids), 500):
        bucata = ids[k:k + 500]
        if not bucata:
            continue
        try:
            rows = store.query("SELECT trade_id, tip, simbol, sens FROM m15_intentii WHERE stare='executat' AND trade_id IN (%s)"
                               % ",".join("?" * len(bucata)), tuple(bucata))
        except Exception:  # noqa: BLE001 — tabela lipsește (profil M15 niciodată pornit)
            return {}
        for tid, tip, simb, sens in rows:
            if tid is None:
                continue
            if int(tid) in out:
                dubluri.add(int(tid))
            out[int(tid)] = (str(tip), str(simb), int(sens))
    for d in dubluri:
        out.pop(d, None)
    return out


def _lumanare_la(store, sym: str, t_ms: int):
    """(ts, închiderea) ultimei lumânări orare încheiate până la t (fără viitor)."""
    r = store.query("SELECT ts, c FROM candles WHERE symbol=? AND ts <= ? ORDER BY ts DESC LIMIT 1",
                    (sym, int(t_ms) - H))
    return (int(r[0][0]), float(r[0][1])) if r and _ok(r[0][1]) else (None, None)


def _pret_la(store, sym: str, t_ms: int):
    return _lumanare_la(store, sym, t_ms)[1]


def _pct(x) -> str:
    return f"{x:+.2f}%".replace(".", ",").replace("-", "−")


def _stiri(store, sym: str, t0: int, t1: int, n: int = 2):
    """Știrile legate de piață din jurul tranzacției: de la 6 h înainte de intrare până la ieșire (sau acum)."""
    try:
        rows = store.query("SELECT title, symbols, COALESCE(avail_ts, ts), importance, sentiment FROM news "
                           "WHERE symbols LIKE ? AND COALESCE(avail_ts, ts) >= ? AND COALESCE(avail_ts, ts) <= ? "
                           "ORDER BY COALESCE(importance, 0) DESC, ts DESC LIMIT 60",
                           ("%" + sym + "%", int(t0) - 6 * H, int(t1)))
    except Exception:
        return 0, []
    rows = [r for r in rows if sym in [s.strip() for s in str(r[1] or "").split(",")]]
    return len(rows), [{"titlu": str(r[0])[:160], "ts": int(r[2]), "ton": _f(r[4], 2)} for r in rows[:n]]


def _concluzie(r: dict) -> str:
    m = r.get("miscare_pct")
    if m is None:
        return "Prețul de acum lipsește: verdictul vine la următoarea citire."
    pre = "Până acum piața" if r["deschisa"] else "Piața"
    if abs(m) * 100 < PRAG_MISCARE_PB:
        dir_txt = f"{pre} aproape nu s-a mișcat ({_pct(m)})"
    else:
        dir_txt = f"{pre} a {'urcat' if m > 0 else 'scăzut'} {_pct(abs(m))[1:]}"
    if r.get("btc_pct") is not None and r["simbol"] != BTC:
        dir_txt += f" (BTC {_pct(r['btc_pct'])} în aceleași ore)"
    sens_ok = r.get("sens_corect")
    if sens_ok is not None:
        dir_txt += f": {r['sens']} {'e pe direcția bună' if sens_ok else 'e pe direcția greșită'}" if r["deschisa"] \
            else f": {r['sens']} {'a avut direcția bună' if sens_ok else 'a avut direcția greșită'}"
    bun = [x["nume"] for x in r["voci"] if x["verdict"] == "corect"]
    rau = [x["nume"] for x in r["voci"] if x["verdict"] == "gresit"]
    parti = [dir_txt + "."]
    if bun:
        parti.append(("Nimeresc: " if r["deschisa"] else "Au nimerit: ") + ", ".join(bun) + ".")
    if rau:
        parti.append(("Greșesc: " if r["deschisa"] else "Au greșit: ") + ", ".join(rau) + ".")
    if not bun and not rau:
        parti.append("Nicio voce nu poate fi judecată încă (voci sub prag sau mișcare prea mică).")
    return " ".join(parti)


def tranzactii_azi(store, mod: str = "simulare", now_ms: int = None, preturi: dict = None,
                   ore: int = 24, minim: int = MIN_RANDURI, setari: dict = None, bar_ms: int = H) -> dict:
    """Tranzacțiile din ultimele `ore` (intrate, ieșite sau deschise) + cele mai recente de dinainte până la `minim`
    rânduri (marcate „vechi”). Fiecare cu motivul, rezultatul, verdictul vocilor și mărimea (levierul efectiv și de ce,
    rezultatul în R; radar_marime, M12). `setari`: riscul pe tranzacție și levierul global ale lui Cosmin (doar citite)."""
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    t0 = now_ms - int(ore) * H
    preturi = preturi or {}
    # [RADAR] N1 (a), r30: filtrarea pe fereastră se face ÎN SQL, înaintea oricărei limite (înainte: cele mai recente 200 de
    # intrări, apoi filtrul în pandas → peste 200 de tranzacții în 24 h, sau o poziție veche încă deschisă / închisă azi
    # aflată sub primele 200 de intrări, lipseau din tabel și din rezumat). Ordine stabilă: intrarea, apoi id-ul.
    col = "id, symbol, side, size, leverage, entry_ts, entry, stop, exit_ts, exit, pnl, reason, why"
    sel = store.df(f"SELECT {col} FROM trades WHERE mode=? AND entry_ts <= ? AND "
                   "(entry_ts >= ? OR exit_ts IS NULL OR exit_ts >= ?) ORDER BY entry_ts DESC, id DESC",
                   (mod, now_ms, t0, t0))
    if len(sel) < minim:   # umplutura „mai veche”: cele mai recente de dinainte de fereastră (închise înainte de t0)
        vechi = store.df(f"SELECT {col} FROM trades WHERE mode=? AND entry_ts < ? AND exit_ts IS NOT NULL AND exit_ts < ? "
                         "ORDER BY entry_ts DESC, id DESC LIMIT ?", (mod, t0, t0, int(minim - len(sel))))
        sel = vechi if sel.empty else (sel if vechi.empty else pd.concat([sel, vechi], ignore_index=True))
    if sel.empty:
        return {"acum": now_ms, "ore": ore, "randuri": [], "rezumat": _rezumat([], ore),
                "control_24h": control_fereastra(store, mod, now_ms, ore, [])}
    randuri = []
    tipuri_m15 = tipuri_m15_pe_trade(store, [int(x) for x in sel["id"]])
    voci = _voci()
    for r in sel.itertuples(index=False):
        sym, side = str(r.symbol), (1 if str(r.side).lower() == "long" else -1)
        e_ts = int(r.entry_ts)
        is_open = bool(pd.isna(r.exit_ts) or int(r.exit_ts) > now_ms)
        intr = float(r.entry) if _ok(r.entry) else None
        if is_open:
            px = preturi.get(sym)
            if _ok(px):
                px = float(px)
            else:  # fără prețul live: închiderea ultimei lumânări, doar dacă s-a încheiat după intrare
                tc, px = _lumanare_la(store, sym, now_ms)
                px = px if (tc is not None and tc + H > e_ts) else None
            t1 = now_ms
        else:
            px = float(r.exit) if _ok(r.exit) else None
            t1 = int(r.exit_ts)
        mis = (px / intr - 1.0) if (px and intr) else None
        vs, semnal_ai, sursa, bara = _voci_la_intrare(store, sym, e_ts, r.why, bar_ms)
        lista = []
        for v in voci:
            s = vs.get(v)
            if s is None or s == 0:
                continue                                     # vocea a tăcut la acea bară (ex. Kronos neinstalat)
            lista.append({"k": v, "nume": NUME.get(v, v), "scurt": SCURT.get(v, v[:3].upper()), "semnal": s,
                          "verdict": _verdict(s, mis)})
        if semnal_ai is not None:
            lista.append({"k": "ansamblu", "nume": NUME["ansamblu"], "scurt": "AI", "semnal": semnal_ai,
                          "verdict": _verdict(semnal_ai, mis)})
        (tb0, b0), (tb1, b1) = _lumanare_la(store, BTC, e_ts), _lumanare_la(store, BTC, t1)
        if tb0 is None or tb1 is None or tb1 <= tb0:   # BTC pe aceleași ore încheiate; sub o oră nu se poate spune
            b0 = b1 = None
        n_st, st = _stiri(store, sym, e_ts, t1)
        why = str(r.why or "")
        # [M23 P0.2] tipul vine din intenția M15 legată prin trade_id (simbol și sens verificate), nu din prefix:
        # portofoliul M15 prefixa ORICE intenție cu „[învățare]”, deci un „avantaj” apărea ca exercițiu
        t15 = tipuri_m15.get(int(r.id))
        if t15 is not None and t15[1] == sym and t15[2] == side:
            invat, tip_rand = t15[0] != "avantaj", t15[0]
        else:
            invat = why.startswith(INVATARE)
            tip_rand = "învățare" if invat else "peste prag"
        motiv = why[len(INVATARE):].strip() if why.startswith(INVATARE) else why
        pnl = _f(r.pnl, 2) if not is_open else (_f(side * float(r.size) * (px - intr), 2) if (px and intr and _ok(r.size)) else None)
        rr = {"id": int(r.id), "simbol": sym, "nume": sym.split("/")[0], "sens": "LONG" if side > 0 else "SHORT",
              "invatare": invat, "tip": tip_rand, "vechi": bool(not (
                  e_ts >= t0 or is_open or (not pd.isna(r.exit_ts) and int(r.exit_ts) >= t0))),
              "intrare_ts": e_ts, "intrare": _f(intr, 8), "iesire_ts": None if is_open else int(r.exit_ts),
              "pret": _f(px, 8), "deschisa": is_open, "pnl": pnl,
              "rezultat_pct": _f(100 * side * mis, 2) if mis is not None else None,
              "miscare_pct": _f(100 * mis, 2) if mis is not None else None,
              "sens_corect": (None if mis is None or abs(mis) * 1e4 < PRAG_MISCARE_PB else bool(side * mis > 0)),
              "iesire_motiv": None if is_open else str(r.reason or ""), "motiv": motiv[:400],
              "levier": _f(r.leverage, 1), "voci": lista, "voci_sursa": sursa, "bara_decizie": bara,
              "btc_pct": _f(100 * (b1 / b0 - 1.0), 2) if (b0 and b1) else None,
              "stiri_n": n_st, "stiri": st}
        rr["concluzie"] = _concluzie({**rr, "miscare_pct": rr["miscare_pct"]})
        randuri.append(rr)
    out = {"acum": now_ms, "ore": ore, "randuri": randuri, "rezumat": _rezumat(randuri, ore),
           "control": control_intrari(store, mod, now_ms, bar_ms),
           "control_24h": control_fereastra(store, mod, now_ms, ore, randuri)}
    _marime(store, mod, now_ms, setari, out)
    return out


def control_fereastra(store, mod: str, now_ms: int, ore: int, randuri: list) -> dict:
    """[RADAR] N1 (a)/(c), r30: DB = API pentru tabelul de 24 h, pe ALT drum decât interogarea tabelului: toate
    tranzacțiile modului citite rând cu rând și clasificate în Python (intrată în fereastră / deschisă la now_ms /
    ieșită în fereastră), fără WHERE pe ore și fără limită. Compară numărul, id-urile, deschisele, închisele,
    „învățare” / „peste prag” și P&L-ul închis cu rândurile întoarse de API (cele nemarcate „mai veche”)."""
    t0 = int(now_ms) - int(ore) * H
    db = {"n": 0, "deschise": 0, "inchise": 0, "invatare": 0, "pnl_inchise": 0.0, "ids": set(), "total_mod": 0}
    pn = []
    try:
        rows = store.query("SELECT id, entry_ts, exit_ts, pnl, why FROM trades WHERE mode=?", (mod,))
    except Exception as e:
        return {"eroare": str(e)[:200]}
    for tid, ets, xts, pnl, why in rows:
        if ets is None or int(ets) > now_ms:
            continue
        db["total_mod"] += 1
        deschisa = xts is None or int(xts) > now_ms
        if not (int(ets) >= t0 or deschisa or int(xts) >= t0):
            continue
        db["n"] += 1
        db["ids"].add(int(tid))
        db["invatare"] += str(why or "").startswith(INVATARE)
        if deschisa:
            db["deschise"] += 1
        else:
            db["inchise"] += 1
            pn.append(float(pnl or 0.0))
    db["pnl_inchise"] = round(math.fsum(pn), 2)
    azi = [r for r in randuri if not r.get("vechi")]
    api = {"n": len(azi), "ids": {int(r["id"]) for r in azi}, "deschise": sum(bool(r["deschisa"]) for r in azi),
           "inchise": sum(not r["deschisa"] for r in azi), "invatare": sum(bool(r["invatare"]) for r in azi),
           "pnl_inchise": round(math.fsum(float(r["pnl"] or 0.0) for r in azi if not r["deschisa"]), 2)}
    lipsa = sorted(db["ids"] - api["ids"])
    in_plus = sorted(api["ids"] - db["ids"])
    ver = [("n", "Tranzacții în fereastră"), ("deschise", "Deschise"), ("inchise", "Închise"),
           ("invatare", "„Învățare”"), ("pnl_inchise", "P&L închise (USD)")]
    rez = [{"cifra": k, "nume": nm, "db": db[k], "api": api[k],
            "egal": (abs(db[k] - api[k]) <= 0.01) if k == "pnl_inchise" else db[k] == api[k]} for k, nm in ver]
    rez.append({"cifra": "ids", "nume": "Aceleași tranzacții (id)", "db": len(db["ids"]), "api": len(api["ids"]),
                "egal": not lipsa and not in_plus})
    return {"regula": f"intrată după {ore} h în urmă, deschisă acum sau ieșită în fereastră; fără limită de rânduri",
            "ore": ore, "acum": now_ms, "total_mod": db["total_mod"], "verificari": rez,
            "n_ok": sum(x["egal"] for x in rez), "n": len(rez), "ok": all(x["egal"] for x in rez),
            "lipsa_din_api": lipsa[:20], "in_plus_in_api": in_plus[:20]}


def _marime(store, mod: str, now_ms: int, setari: dict, out: dict):
    """[RADAR] M12: pe fiecare rând, levierul efectiv și de ce (bugetul de risc, stopul, costul), rezultatul în R
    (provizoriu pe prețul de acum cât e deschisă); plus rezumatul pe toate tranzacțiile închise ale contului.
    O eroare aici nu strică tabelul tranzacțiilor."""
    try:
        from . import radar_marime
        T = radar_marime.toate(store, mod, setari, now_ms)
        pe_id = {x["id"]: x["marime"] for x in T}
        for rr in out["randuri"]:
            m = pe_id.get(rr["id"])
            if m is not None and rr["deschisa"]:
                m = dict(m)
                risc = m.get("risc_stop_usd")
                m["r"] = _f(rr["pnl"] / risc, 2) if (rr.get("pnl") is not None and risc) else None
                m["provizoriu"] = True
            rr["marime"] = m
        out["marime"] = radar_marime.rezumat(T, setari)
    except Exception as e:
        out["marime"] = {"eroare": str(e)[:200], "n": 0}


def _rezumat(randuri: list, ore: int) -> dict:
    azi = [r for r in randuri if not r["vechi"]]
    inch = [r for r in azi if not r["deschisa"]]
    voci = {}
    for r in azi:
        for v in r["voci"]:
            if v["verdict"] in ("corect", "gresit"):
                d = voci.setdefault(v["k"], {"nume": v["nume"], "corect": 0, "judecate": 0, "provizoriu": 0})
                d["judecate"] += 1
                d["corect"] += v["verdict"] == "corect"
                d["provizoriu"] += r["deschisa"]
    return {"ore": ore, "n": len(azi), "invatare": sum(r["invatare"] for r in azi),
            "peste_prag": sum(not r["invatare"] for r in azi), "deschise": sum(r["deschisa"] for r in azi),
            "inchise": len(inch), "castigatoare": sum((r["pnl"] or 0) > 0 for r in inch),
            "pnl_inchise": _f(sum(r["pnl"] or 0 for r in inch), 2),
            "pnl_deschise": _f(sum(r["pnl"] or 0 for r in azi if r["deschisa"]), 2),
            "sens_corect": sum(1 for r in azi if r["sens_corect"]), "sens_judecat": sum(r["sens_corect"] is not None for r in azi),
            "voci": voci}


def directie_voci(store, now_ms: int = None, ore: int = 24) -> dict:
    """Procentul de direcție corectă al fiecărei voci pe ultimele `ore` bare verificate (și pe cele `ore` dinainte):
    semnul semnalului = semnul mișcării pe orizont, pe prețul mark (fără mark, închiderea). Prima copie a barei;
    mișcarea 0 nu se judecă. Referința: cât ar nimeri „toate LONG” pe aceleași cazuri."""
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    gol = {"n": 0, "voci": [], "ore": ore}
    try:
        tmax = store.query("SELECT MAX(ts) FROM predictions WHERE evaluated=1 AND ts >= ? AND ts + horizon * ? <= ?",
                           (now_ms - 10 * ZI, H, now_ms))[0][0]
    except Exception:
        return gol
    if tmax is None:
        return gol
    tmax = int(tmax)
    a = tmax - (2 * int(ore) - 1) * H
    p = store.df("SELECT id, ts, symbol, voice, horizon, signal, realized FROM predictions "
                 "WHERE evaluated=1 AND ts >= ? AND ts <= ? ORDER BY id", (a, tmax))
    if p.empty:
        return gol
    p = p.drop_duplicates(["ts", "symbol", "voice"], keep="first")     # prima copie = cea pe care s-a decis
    p = p[pd.to_numeric(p["realized"], errors="coerce").notna()]
    p = p[p["ts"] + p["horizon"].astype("int64") * H <= now_ms]          # doar ce era deja verificabil la now_ms
    try:
        ir = store.df("SELECT ts, symbol, mark FROM inregistrari WHERE ts >= ? AND ts <= ?",
                      (a, tmax + 24 * H)).drop_duplicates(["ts", "symbol"], keep="first")
    except Exception:
        ir = pd.DataFrame(columns=["ts", "symbol", "mark"])
    p["t_out"] = p["ts"] + p["horizon"].astype("int64") * H
    p = p.merge(ir, on=["ts", "symbol"], how="left")
    p = p.merge(ir.rename(columns={"ts": "t_out", "mark": "mark_out"}), on=["t_out", "symbol"], how="left")
    m0 = pd.to_numeric(p["mark"], errors="coerce")
    m1 = pd.to_numeric(p["mark_out"], errors="coerce")
    pe_mark = (m0 > 0) & (m1 > 0)
    p["r"] = np.where(pe_mark, np.log(m1.where(pe_mark, 1.0) / m0.where(pe_mark, 1.0)), p["realized"].astype(float))
    p["pe_mark"] = pe_mark
    p = p[(p["r"] != 0) & np.isfinite(p["r"]) & np.isfinite(p["signal"].astype(float)) & (p["signal"] != 0)]
    if p.empty:
        return gol
    p["ok"] = np.sign(p["signal"].astype(float)) == np.sign(p["r"])
    lim = tmax - (int(ore) - 1) * H
    A, B = p[p["ts"] >= lim], p[p["ts"] < lim]

    def pct(x):
        return _f(100.0 * float(x.mean()), 1) if len(x) else None

    ordine = _voci() + ["ansamblu"]
    rez = []
    for v in ordine:
        ga, gb = A[A["voice"] == v], B[B["voice"] == v]
        if ga.empty and gb.empty:
            continue
        rez.append({"k": v, "nume": NUME.get(v, v), "n": int(len(ga)), "corect_pct": pct(ga["ok"]),
                    "long_pct": pct(ga["signal"] > 0), "n_inainte": int(len(gb)), "corect_inainte_pct": pct(gb["ok"]),
                    "piete": int(ga["symbol"].nunique())})
    baza = A[A["voice"] == "ansamblu"] if (A["voice"] == "ansamblu").any() else A.drop_duplicates(["ts", "symbol"])
    baza_b = B[B["voice"] == "ansamblu"] if (B["voice"] == "ansamblu").any() else B.drop_duplicates(["ts", "symbol"])
    return {"n": int(len(A)), "ore": ore, "bare": int(A["ts"].nunique()), "de_la": int(A["ts"].min()) if len(A) else None,
            "pana_la": tmax, "verificat_la": tmax + 6 * H, "pe_mark_pct": pct(A["pe_mark"]),
            "toate_long_pct": pct(baza["r"] > 0), "toate_long_inainte_pct": pct(baza_b["r"] > 0),
            "prag_voce": PRAG_VOCE, "voci": rez}
