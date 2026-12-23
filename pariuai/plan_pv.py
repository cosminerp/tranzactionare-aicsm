"""Planul P+V 2 × 2 (mandat 22.12 seara, punctul G): modelul cu preț și volum adaugă valoare prin alegerea MOMENTULUI sau a DIRECȚIEI?
Studiu PROSPECTIV, bani virtuali, cotații reale: niciun ordin, niciun broker, nicio cheie; nu schimbă contul, limitele, M26 sau poarta.
Distinct de M19, R07 și H-V1. Bază separată (date/plan_pv.db). Protocolul: cercetare/ciclu/protocol_PV_2x2.json, publicat înainte de T0.

Modelul e cel al ferestrei FINAL_dec din cercetare/scalp/studiu_dovada.py (antrenare 06.06–31.10.2026, prag din noiembrie), înghețat cu amprentă;
reproduce exact decembrie: 475 selecții, +19,86 pb. Nu se reantrenează.
Moment: bara orară închisă cu (ora UTC % 5) == 4, ca în studiu. Pentru TOATE cele 40 de piețe eligibile se scrie decizia (probabilitate, selecție,
direcția P+V, direcția revenirii pe 60 de bare) înaintea cotației de intrare. Intrare: prima cotație bilaterală primită STRICT după decizie, ≤ 15 min.
Ieșire: prima cotație după închiderea barei a 5-a (bara + 6 h), ≤ 15 min. Ambele direcții se evaluează pe aceleași două cotații.
Cost: spreadul e în prețuri (ask / bid); comision 5 pb + alunecare 3 pb pe fiecare capăt; finanțare pe segmente. 1.000 USD virtuali pe caz, 1×, fără stop.

Plan: selecție P+V sau aleatoare potrivită × direcție P+V sau revenire. Martorul potrivit = media tuturor cazurilor din aceeași zi, aceeași treaptă
de spread (≤5 / 5–15 / >15 pb) și de volatilitate (treimile din antrenare), cu numărul selecțiilor P+V: valoarea așteptată exactă a unei alegeri la
întâmplare fără înlocuire, fără semințe. Grupele unde toate cazurile sunt selectate n-au alegere reală și se numără separat.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import sqlite3
import statistics
import threading
import time
from collections import defaultdict
from pathlib import Path

from . import scalp_reguli as R
from .registru_oportunitati import _cotatie, _finantare_pb

VERSIUNE = "plan-pv-1"
FISIER_DB, FISIER_JSON = "plan_pv.db", "plan_pv.json"
M, H, ZI = 60_000, 3_600_000, 86_400_000
T0 = 1798070400000                       # 2026-12-24T00:00:00Z
TERMEN = 1805846400000                   # 2027-03-24T00:00:00Z: o singură evaluare (90 de zile)
ASTEPTARE_MS = 15 * M
COMISION_PB, ALUNECARE_PB = 5.0, 3.0
MIN_ZILE, MIN_SELECTII = 60, 900
FAMILIE = ("selectia_la_directia_PV", "selectia_la_revenire", "directia_la_selectia_PV", "directia_la_selectia_aleatoare", "interactiunea", "PV_minus_numerar")
REPETARI, BLOC, SAMANTA = 10000, 3, 20261223
MODEL = {
    "trasaturi": ["r1", "r5", "r15", "r60", "poz60", "agit", "dvwap", "compr", "vrel", "sv5", "sv20"],
    "medie": [0.0008284250323432844, 0.03246482829018903, 0.09013824361115008, 0.24906401422247904, -0.019561632789298858, 0.9216512125928401, -0.014313582388456392, 0.5911254221931223, 1.0290296370949674, -0.020987004816407938, -0.034948302100736614],
    "abatere": [0.9897398516258832, 2.22936230101937, 3.727656560784918, 7.467846763518184, 0.27149445122853705, 0.3667992575256274, 1.6307572527934153, 0.20524161319277662, 1.5257786530400022, 0.5238856237636156, 0.3112227674805256],
    "greutati": [0.3508538561898407, -0.4900636903465606, -0.12053218812136819, -0.11440902350374786, -0.5851386676682201, 0.05788747566255484, 0.33283614849515175, 0.28855553258430555, 0.17954567740546784, -0.46286736486978336, 0.14855513393903713],
    "termen_liber": -0.36241843265462653,
    "prag": 0.3516963891160092,
    "univers": ["AAVE/USD:USD", "ADA/USD:USD", "ALGO/USD:USD", "APT/USD:USD", "ARB/USD:USD", "ATOM/USD:USD", "AVAX/USD:USD", "BCH/USD:USD", "BNB/USD:USD", "BTC/USD:USD", "CRV/USD:USD", "DOGE/USD:USD", "DOT/USD:USD", "ENA/USD:USD", "ETC/USD:USD", "ETH/USD:USD", "FARTCOIN/USD:USD", "FET/USD:USD", "FIL/USD:USD", "HYPE/USD:USD", "ICP/USD:USD", "INJ/USD:USD", "LINK/USD:USD", "LTC/USD:USD", "NEAR/USD:USD", "ONDO/USD:USD", "OP/USD:USD", "PEPE/USD:USD", "SHIB/USD:USD", "SOL/USD:USD", "SUI/USD:USD", "TAO/USD:USD", "TRUMP/USD:USD", "UNI/USD:USD", "WIF/USD:USD", "WLD/USD:USD", "XLM/USD:USD", "XMR/USD:USD", "XRP/USD:USD", "ZEC/USD:USD"],
    "volatilitate_treimi_sd20_pb": [54.134072617476654, 85.48363307197192],
    "amprenta": "e807090e2ab6b43c"
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS pv_meta (cheie TEXT PRIMARY KEY, valoare TEXT);
CREATE TABLE IF NOT EXISTS pv_cazuri (cheie TEXT PRIMARY KEY, bara_ts INTEGER, simbol TEXT, ts_decizie INTEGER, p REAL, selectat INTEGER, sens_pv INTEGER,
  sens_rev INTEGER, sd20_pb REAL, stare TEXT, motiv TEXT, ts0 INTEGER, bid0 REAL, ask0 REAL, bid0_size REAL, ask0_size REAL, ts1 INTEGER, bid1 REAL,
  ask1 REAL, bid1_size REAL, ask1_size REAL, finantare_long_pb REAL, ore_lipsa INTEGER);
CREATE INDEX IF NOT EXISTS pv_stare ON pv_cazuri (stare);
"""


def trasaturi(b: "R.Bare"):
    """Exact variabilele P și V din studiu, la ultima bară (închisă). → (vector brut în ordinea MODEL, r60, sd20 în pb) sau None."""
    n = b.n; i = n - 1
    if n < 241: return None
    lr = [0.0] + [math.log(b.c[k] / b.c[k - 1]) for k in range(1, n)]
    a, s20, v240 = R._abatere(lr, 240)[i], R._abatere(lr, 20)[i], R._medie(b.v, 240)[i]
    if not a or not s20: return None
    I = R.Ind(b); sv = [(1 if b.c[k] > b.o[k] else -1 if b.c[k] < b.o[k] else 0) * b.v[k] for k in range(n)]
    v20, sv20 = R._medie(b.v, 20)[i], R._medie(sv, 20)[i]; am = I.max60[i] - I.min60[i]
    x = {"r1": lr[i] / a, "r5": math.log(b.c[i] / b.c[i - 5]) / a, "r15": math.log(b.c[i] / b.c[i - 15]) / a, "r60": math.log(b.c[i] / b.c[i - 60]) / a,
         "poz60": (b.c[i] - I.min60[i]) / am - 0.5 if am > 0 else 0.0, "agit": s20 / a, "dvwap": (b.c[i] - I.vwap[i]) / b.c[i] / a if I.vwap[i] else 0.0,
         "compr": (I.max20[i] - I.min20[i]) / am if am > 0 else 0.0, "vrel": b.v[i] / v240 if v240 else 0.0,
         "sv5": I.sv5[i] / I.v5[i] if I.v5[i] else 0.0, "sv20": sv20 / v20 if v20 else 0.0}
    return [x[k] for k in MODEL["trasaturi"]], x["r60"], s20 * 1e4


def probabilitate(x) -> float:
    z = MODEL["termen_liber"] + sum(w * max(-5.0, min(5.0, (v - m) / s)) for w, v, m, s in zip(MODEL["greutati"], x, MODEL["medie"], MODEL["abatere"]))
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))


def _bare(mem, sym, bara):
    rr = mem.execute("SELECT ts, o, h, l, c, v FROM candles WHERE symbol = ? AND ts <= ? ORDER BY ts DESC LIMIT 300", (sym, bara)).fetchall()[::-1]
    rr = [r for r in rr if r[1] and r[2] and r[3] and r[4] and r[4] > 0 and r[2] >= r[3]]
    if not rr or rr[-1][0] != bara: return None, "bara orară lipsă"
    if len(rr) < 241 or rr[-1][0] - rr[-241][0] > 252 * H: return None, "istoric insuficient"          # cel mult ~5% goluri în 240 de ore
    if any(r[5] is None for r in rr[-241:]): return None, "volum lipsă"
    return R.Bare([r[0] // 1000 for r in rr], *[[float(r[k] or 0) for r in rr] for k in range(1, 6)], 3600), None


def _db(cale):
    c = sqlite3.connect(str(cale), timeout=30, isolation_level=None)
    c.execute("PRAGMA journal_mode=WAL"); c.executescript(SCHEMA)
    return c


def protocol() -> dict:
    return {"versiune": VERSIUNE, "model": MODEL["amprenta"], "T0_ms": T0, "termen_ms": TERMEN, "min_zile": MIN_ZILE, "min_selectii": MIN_SELECTII, "familie": list(FAMILIE),
            "comision_pb": COMISION_PB, "alunecare_pb": ALUNECARE_PB, "asteptare_ms": ASTEPTARE_MS, "bootstrap": [REPETARI, BLOC, SAMANTA]}


def decide(c, mem, acum_ms):
    """Deciziile barei curente (ora % 5 == 4), numai în primele 15 minute după închidere; piețele fără bară până atunci = „ratat”."""
    bara = (int(acum_ms) // H - 1) * H
    if (bara // H) % 5 != 4 or bara + H < T0 or bara + H >= TERMEN - 6 * H: return 0
    scrise = {r[0] for r in c.execute("SELECT simbol FROM pv_cazuri WHERE bara_ts = ?", (bara,))}; n = 0
    tarziu = acum_ms > bara + H + ASTEPTARE_MS
    for sym in MODEL["univers"]:
        if sym in scrise: continue
        b, motiv = (None, "decizie după fereastra de 15 minute") if tarziu else _bare(mem, sym, bara)
        if motiv == "bara orară lipsă": continue                                     # bara încă nu a sosit
        t = None if motiv else trasaturi(b)
        if t is None:
            c.execute("INSERT OR IGNORE INTO pv_cazuri (cheie, bara_ts, simbol, ts_decizie, stare, motiv) VALUES (?,?,?,?,?,?)",
                      (f"{bara}|{sym}", bara, sym, int(acum_ms), "ratat" if tarziu else "neeligibil", motiv or "volatilitate zero")); continue
        p = probabilitate(t[0])
        c.execute("INSERT OR IGNORE INTO pv_cazuri (cheie, bara_ts, simbol, ts_decizie, p, selectat, sens_pv, sens_rev, sd20_pb, stare) VALUES (?,?,?,?,?,?,?,?,?,'asteapta')",
                  (f"{bara}|{sym}", bara, sym, int(acum_ms), p, int(abs(p - 0.5) >= MODEL["prag"]), 1 if p > 0.5 else -1, -1 if t[1] > 0 else 1, t[2])); n += 1
    return n


def urmareste(c, mem, tickers, acum_ms):
    for k, sym, bara, ts, stare, t0 in c.execute("SELECT cheie, simbol, bara_ts, ts_decizie, stare, ts0 FROM pv_cazuri WHERE stare IN ('asteapta', 'deschis')").fetchall():
        de, cap = (ts, 0) if stare == "asteapta" else (bara + 6 * H - 1, 1)
        q = _cotatie((tickers or {}).get(sym), de, acum_ms, de + ASTEPTARE_MS)
        if q:
            c.execute(f"UPDATE pv_cazuri SET stare = ?, ts{cap} = ?, bid{cap} = ?, ask{cap} = ?, bid{cap}_size = ?, ask{cap}_size = ? WHERE cheie = ?",
                      ("deschis" if cap == 0 else "iesit", q["ts"], q["bid"], q["ask"], q["bid_size"], q["ask_size"], k))
        elif acum_ms > de + ASTEPTARE_MS:
            c.execute("UPDATE pv_cazuri SET stare = 'date insuficiente', motiv = ? WHERE cheie = ?", ("fără cotație la " + ("intrare" if cap == 0 else "ieșire"), k))
    for k, sym, t0, t1 in c.execute("SELECT cheie, simbol, ts0, ts1 FROM pv_cazuri WHERE stare = 'iesit'").fetchall():
        f, lipsa = _finantare_pb(mem, sym, 1, t0, t1)
        if lipsa and acum_ms <= t1 + 3 * H: continue
        c.execute("UPDATE pv_cazuri SET stare = ?, finantare_long_pb = ?, ore_lipsa = ? WHERE cheie = ?", ("matur" if not lipsa else "finantare incompleta", f, lipsa, k))


def pas(cale_memorie, cale_db, acum_ms, tickers):
    c = _db(cale_db); mem = sqlite3.connect(f"file:{Path(cale_memorie).as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("SELECT valoare FROM pv_meta WHERE cheie = 'protocol'").fetchone(); p = json.dumps(protocol(), sort_keys=True)
        if r is None: c.execute("INSERT INTO pv_meta VALUES ('protocol', ?)", (p,))
        elif r[0] != p: raise RuntimeError("protocolul înghețat diferă de cod: planul P+V se oprește")
        n = decide(c, mem, acum_ms); urmareste(c, mem, tickers, acum_ms); c.execute("COMMIT"); return n
    except Exception:
        try: c.execute("ROLLBACK")
        except sqlite3.Error: pass
        raise
    finally:
        mem.close(); c.close()


# ------------------------------------------------------------------------------------------------ evaluarea (fixată înainte de date)
def net_pb(e, sens, stres_pb=0.0, exec_mult=1.0) -> float:
    """Netul în pb pe direcția cerută: mișcarea mijlocului − execuția (spread + alunecare) × multiplicator − comisioane + finanțare − stres."""
    m0, m1 = (e["bid0"] + e["ask0"]) / 2, (e["bid1"] + e["ask1"]) / 2
    pin, pout = (e["ask0"], e["bid1"]) if sens > 0 else (e["bid0"], e["ask1"])
    mij = sens * (m1 / m0 - 1) * 1e4; executie = mij - sens * (pout / pin - 1) * 1e4 + 2 * ALUNECARE_PB
    return mij - exec_mult * executie - 2 * COMISION_PB + sens * e["finantare_long_pb"] - stres_pb


def grupa(e):
    s = (e["ask0"] - e["bid0"]) / ((e["ask0"] + e["bid0"]) / 2) * 1e4; v = MODEL["volatilitate_treimi_sd20_pb"]
    return (e["ts0"] // ZI, 0 if s <= 5 else 1 if s <= 15 else 2, 0 if e["sd20_pb"] <= v[0] else 1 if e["sd20_pb"] <= v[1] else 2)


def pe_zile(caz, stres_pb=0.0, exec_mult=1.0, fara_simbol=None):
    """{zi: [A, B, C, D]} în USD la 1.000 USD pe caz. A = selecție P+V, direcție P+V; B = selecție P+V, revenire; C, D = selecție aleatoare potrivită."""
    G = defaultdict(list); out = {}
    for e in caz:
        if e["simbol"] == fara_simbol: continue
        a, b = net_pb(e, e["sens_pv"], stres_pb, exec_mult), net_pb(e, e["sens_rev"], stres_pb, exec_mult)
        G[grupa(e)].append((e["selectat"], a, b)); out.setdefault(e["ts0"] // ZI, [0.0] * 4)
    ctrl = {"grupe_cu_selectii": 0, "grupe_fara_alegere_reala": 0, "selectii_fara_alegere_reala": 0}
    for g, v in G.items():
        k = sum(x[0] for x in v)
        if not k: continue
        ctrl["grupe_cu_selectii"] += 1
        if k == len(v): ctrl["grupe_fara_alegere_reala"] += 1; ctrl["selectii_fara_alegere_reala"] += k
        z = out[g[0]]; z[0] += sum(x[1] for x in v if x[0]) / 10; z[1] += sum(x[2] for x in v if x[0]) / 10
        z[2] += k * sum(x[1] for x in v) / len(v) / 10; z[3] += k * sum(x[2] for x in v) / len(v) / 10
    return out, ctrl


def efecte(z):
    A, B, C, D = z
    return dict(zip(FAMILIE, (A - C, B - D, A - B, C - D, (A - B) - (C - D), A)))


def limite(zile: dict, fara=()) -> dict:
    """Limite inferioare SIMULTANE de 95% (unilateral, Bonferroni pe familie), reeșantionare circulară pe blocuri de 3 zile, aceleași blocuri la toate."""
    ks = [k for k in sorted(zile) if k not in fara]; n = len(ks)
    if n < 10: return {}
    E = [efecte(zile[k]) for k in ks]; rnd = random.Random(SAMANTA); S = {f: [] for f in FAMILIE}
    P = {f: [0.0] for f in FAMILIE}                                                       # sume prefix pe șirul dublat
    for f in FAMILIE:
        for j in range(n + BLOC): P[f].append(P[f][-1] + E[j % n][f])
    for _ in range(REPETARI):
        st = []; r = n
        while r > 0: L = min(BLOC, r); st.append((rnd.randrange(n), L)); r -= L
        for f in FAMILIE: S[f].append(sum(P[f][a + L] - P[f][a] for a, L in st) / n)
    q = max(0, int(0.05 / len(FAMILIE) * REPETARI) - 1)
    return {f: {"medie_usd_pe_zi": round(statistics.mean(e[f] for e in E), 2), "limita_inferioara_simultana": round(sorted(S[f])[q], 2)} for f in FAMILIE}


def evalueaza(caz) -> dict:
    """Evaluarea unică de la termen. Funcție pură; `caz` = cazurile mature (dict)."""
    zile, ctrl = pe_zile(caz); sel = [e for e in caz if e["selectat"]]; ks = sorted(zile)
    ps = defaultdict(float)
    for e in sel: ps[e["simbol"]] += net_pb(e, e["sens_pv"]) / 10
    dom = max(ps, key=ps.get) if ps else None; top = lambda f: sorted(ks, key=lambda k: -f(k))[:3]
    sc = {"baza": limite(zile), "cost_plus_5pb": limite(pe_zile(caz, stres_pb=5.0)[0]), "executie_x1_5": limite(pe_zile(caz, exec_mult=1.5)[0]),
          "fara_simbolul_dominant": limite(pe_zile(caz, fara_simbol=dom)[0])}
    fz = {f: limite(zile, top(lambda k, f=f: efecte(zile[k])[f])).get(f) for f in FAMILIE}                 # fiecare efect fără propriile lui 3 zile dominante
    sc["fara_cele_mai_bune_3_zile"] = {f: v for f, v in fz.items() if v}
    destul = len({e["ts0"] // ZI for e in sel}) >= MIN_ZILE and len(sel) >= MIN_SELECTII
    sust = {f: bool(destul and all(x.get(f, {}).get("limita_inferioara_simultana", -1) > 0 for x in sc.values())) for f in FAMILIE}
    def descrie(sens):
        v = [net_pb(e, e[sens]) for e in sel]; p, m = [x for x in v if x > 0], [x for x in v if x <= 0]; cum = vf = dd = 0.0
        for e, x in sorted(zip(sel, v), key=lambda t: t[0]["ts1"]): cum += x / 10; vf = max(vf, cum); dd = max(dd, vf - cum)
        return {"n": len(v), "net_mediu_pb": round(statistics.mean(v), 2) if v else None, "pct_net_pozitiv": round(100 * len(p) / len(v), 1) if v else None,
                "castig_mediu_pb": round(statistics.mean(p), 2) if p else None, "pierdere_medie_pb": round(statistics.mean(m), 2) if m else None, "scadere_maxima_usd": round(dd, 2)}
    nes = [net_pb(e, e["sens_pv"]) / 10 for e in caz if not e["selectat"]]; H_ = defaultdict(int)
    for e in sel: H_[e["bara_ts"]] += 1
    return {"cazuri_mature": len(caz), "selectii": len(sel), "zile": len(ks), "zile_cu_selectii": len({e["ts0"] // ZI for e in sel}), "potrivire": ctrl, "scenarii": sc,
            "PV_cu_directia_PV": descrie("sens_pv"), "PV_cu_revenire": descrie("sens_rev"),
            "neselectate": {"n": len(nes), "pierderi_evitate_usd": round(-sum(x for x in nes if x < 0), 2), "castiguri_ratate_usd": round(sum(x for x in nes if x > 0), 2)},
            "expunere_maxima_usd": 1000 * max(H_.values(), default=0), "simbol_dominant": dom, "pondere_simbol_maxima_pct": round(100 * max((sum(1 for e in sel if e["simbol"] == s) for s in ps), default=0) / len(sel), 1) if sel else None,
            "efecte_sustinute": sust, "verdict": "insuficient: sub minimul de zile sau de selecții" if not destul else
            "candidat pentru cercetare suplimentară (fără promovare)" if sust["PV_minus_numerar"] and any(sust[f] for f in FAMILIE[:5]) else
            "efect relativ, avantaj față de numerar nedovedit" if any(sust[f] for f in FAMILIE[:5]) else "niciun efect dovedit"}


def cazuri(c):
    c.row_factory = sqlite3.Row
    return [dict(r) for r in c.execute("SELECT * FROM pv_cazuri WHERE stare = 'matur' AND ts0 >= ? AND ts1 < ?", (T0, TERMEN))]


def rezumat(cale_db, acum_ms=None) -> dict:
    """Până la termen: numai câte cazuri s-au strâns, fără rezultate (evaluarea e una singură, la termen)."""
    acum = int(time.time() * 1000) if acum_ms is None else int(acum_ms); c = sqlite3.connect(f"file:{Path(cale_db).as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        st = dict(c.execute("SELECT stare, COUNT(*) FROM pv_cazuri GROUP BY stare").fetchall()); s = c.execute(
            "SELECT COUNT(*), COUNT(DISTINCT ts0 / 86400000) FROM pv_cazuri WHERE selectat = 1 AND stare = 'matur'").fetchone()
        out = {"versiune": VERSIUNE, "protocol": protocol(), "calculat_la": acum, "momente": c.execute("SELECT COUNT(DISTINCT bara_ts) FROM pv_cazuri").fetchone()[0], "stari": st,
               "selectii": c.execute("SELECT COUNT(*) FROM pv_cazuri WHERE selectat = 1").fetchone()[0], "selectii_mature": s[0], "zile_cu_selectii": s[1],
               "directii_diferite": c.execute("SELECT COUNT(*) FROM pv_cazuri WHERE selectat = 1 AND sens_pv != sens_rev").fetchone()[0]}
        if acum >= TERMEN + 6 * H: out["evaluare"] = evalueaza(cazuri(c))
        return out
    finally:
        c.close()


def raspuns(data_dir) -> dict:
    f = Path(data_dir) / FISIER_JSON
    if not f.exists(): return {"versiune": VERSIUNE, "stare": "în așteptare: primul rezumat"}
    try: return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex: return {"versiune": VERSIUNE, "eroare": type(ex).__name__}


def ruleaza(engine, data_dir, perioada_s: float = 20.0, oprire: threading.Event | None = None):
    """Pornit de motor (steagul PLAN_PV). Un pas la 20 s; rezumatul la 5 min; erorile numai în jurnalul local."""
    db = Path(data_dir) / FISIER_DB; ultim = 0.0; vazute = {}
    while not (oprire and oprire.is_set()):
        try:
            pas(engine.store.path, db, int(time.time() * 1000), dict(getattr(engine, "tickers", {}) or {}))
            if time.time() - ultim >= 300:
                f = Path(data_dir) / FISIER_JSON; tmp = f.with_suffix(".tmp")
                tmp.write_text(json.dumps(rezumat(db), ensure_ascii=False), encoding="utf-8"); tmp.replace(f); ultim = time.time()
        except Exception as ex:  # noqa: BLE001
            k = f"{type(ex).__name__}: {str(ex)[:160]}"
            if time.time() - vazute.get(k, 0) > 600:
                vazute[k] = time.time()
                try: engine.store.log(f"planul P+V: {k}", "warn")
                except Exception: pass  # noqa: BLE001
        if oprire: oprire.wait(perioada_s)
        else: time.sleep(perioada_s)


def amprenta_model() -> str:
    return hashlib.sha256(json.dumps({k: v for k, v in MODEL.items() if k != "amprenta"}, sort_keys=True).encode()).hexdigest()[:16]
