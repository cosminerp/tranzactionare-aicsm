"""Registrul oportunităților (audit 22.12, punctul 2; decizia lui Cosmin din 22.12, 17:43): TOATE oportunitățile fezabile, capturate
ÎNAINTE de alegere — inclusiv cele refuzate — fiecare cu o singură cheie stabilă (bara, piața) și trei variante virtuale pe aceleași
semnale: intrare IMEDIATĂ (la piață), ordin LIMITĂ (pasiv) și NUMERAR. Simulare pe cotații reale, bani virtuali: niciun ordin, niciun
broker, nicio cheie; nu schimbă nimic în contul principal, în poartă sau în limite. Bază separată (date/registru_oportunitati.db).

Sursa oportunității: rândul m19_decizii scris de motor la ora deciziei, înainte de ordin, pentru toți candidații (dovada cronologiei:
cercetare/rev2/cronologie_865_rezultat.json). Sensul = cel cu estimarea netă mai mare; estimarea = netul propriu după costuri (pb).

Execuția virtuală (o singură regulă temporală): prima cotație bilaterală primită STRICT după decizie, în cel mult 15 minute.
  * imediat: LONG la ask / SHORT la bid ale acelei cotații; comision 5 pb + alunecare 3 pb pe fiecare capăt (regimul simulării);
  * limită: ordin pasiv la bid (LONG) / ask (SHORT) al acelei cotații; se consideră umplut NUMAI dacă în 15 minute o cotație ulterioară
    TRECE prin preț (ask ≤ limită la LONG, bid ≥ limită la SHORT) — atingerea nu garantează execuția; fără alunecare la intrare;
    comision conservator 5 pb (nu se presupune treaptă de tarif), iar scenariul „maker 2 pb” e raportat separat, ca ipoteză;
    neumplut → rezultat 0, numărat separat, cu costul de oportunitate (rezultatul variantei imediate pe aceeași oportunitate);
  * ieșirea, la ambele: prima cotație validă după orizontul comun (decizie + 6 h), la piață, cu comision și alunecare;
  * numerar: 0 prin construcție.
Finanțarea: pe segmente orare [intrare, ieșire), din ratele înregistrate; o oră fără rată → „finanțare incompletă”, în afara mediilor.
Lipsa cotației e „date insuficiente”, nu abținere și nu zero.

Levierul automat (cererea lui Cosmin): levier = 0 când estimarea ≤ 0 (numerar); altfel estimarea / 50 pb (50 pb = 1×, 100 pb = 2×),
plafonat la levierul maxim setat de Cosmin (levier_global, numai CITIT). Se aplică aici numai virtual, lângă rezultatul la 1×.
"""
from __future__ import annotations

import json
import math
import sqlite3
import threading
import time
from pathlib import Path

from . import contabilitate_finantare as CF

VERSIUNE = "registru-oportunitati-3"
FISIER_DB = "registru_oportunitati.db"
FISIER_JSON = "registru_oportunitati.json"
M = 60_000
H = 3_600_000
ORIZONT_MS = 6 * H
ASTEPTARE_MS = 15 * M                 # prima cotație după decizie; apoi fereastra de umplere a limitei; apoi fereastra ieșirii
GOL_MAX_MS = 5 * M                    # limita: cel mai lung interval fără nicio cotație văzută; peste el, fereastra nu e acoperită
PROASPAT_S = 15.0
COMISION_PB = 5.0
ALUNECARE_PB = 3.0
MAKER_IPOTETIC_PB = 2.0
PB_PE_LEVIER = 50.0
NOTIONAL_USD = 1000.0                 # unitatea de raportare: 1.000 USD virtuali pe oportunitate la 1×
VARIANTE = ("imediat", "limita")

SCHEMA = """
CREATE TABLE IF NOT EXISTS ro_meta (cheie TEXT PRIMARY KEY, valoare TEXT);
CREATE TABLE IF NOT EXISTS ro_oportunitati (cheie TEXT PRIMARY KEY, bara_ts INTEGER, simbol TEXT, ts_decizie INTEGER, ts_scriere INTEGER, sens INTEGER,
  est_pb REAL, e_long_pb REAL, e_short_pb REAL, ales INTEGER, motiv TEXT, versiune_semnal TEXT, levier_auto REAL, levier_max REAL, orizont_ms INTEGER);
CREATE TABLE IF NOT EXISTS ro_variante (cheie TEXT, varianta TEXT, stare TEXT, ts_cotatie INTEGER, bid0 REAL, ask0 REAL, marime0 REAL, limita REAL,
  ts_intrare INTEGER, pret_intrare REAL, ts_iesire INTEGER, pret_iesire REAL, brut_pb REAL, cost_pb REAL, finantare_pb REAL, finantare_ore_lipsa INTEGER,
  net_pb REAL, net_maker_pb REAL, motiv TEXT, cotatii_vazute INTEGER DEFAULT 0, atinsa INTEGER DEFAULT 0, ts_atinsa INTEGER, marime_atinsa REAL,
  ts_ultima INTEGER, gol_max_ms INTEGER, bid1 REAL, ask1 REAL, marime1 REAL, miscare_mijloc_pb REAL, executie_pb REAL,
  PRIMARY KEY (cheie, varianta)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ro_sens (cheie TEXT PRIMARY KEY, bara_ts INTEGER, simbol TEXT, ts_decizie INTEGER, sens_maxim INTEGER, scor TEXT,
  sens_propus INTEGER, sens_folosit INTEGER, ales INTEGER, motiv TEXT, incercari INTEGER, trade_id INTEGER, ts_intrare_cont INTEGER, risc_usd REAL);
CREATE TABLE IF NOT EXISTS ro_h1 (cheie TEXT PRIMARY KEY, stare TEXT, t_ora INTEGER, intarziere_ms INTEGER, deschidere REAL, inchidere REAL,
  brut_prima_pb REAL, brut_ora_iesire_comuna_pb REAL, brut_h1_nativ_pb REAL);
CREATE INDEX IF NOT EXISTS ro_var_stare ON ro_variante (stare);
CREATE INDEX IF NOT EXISTS ro_op_ts ON ro_oportunitati (ts_decizie);
"""


def _db(cale):
    c = sqlite3.connect(str(cale), timeout=30, isolation_level=None)
    c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA busy_timeout=30000"); c.executescript(SCHEMA)
    are = {r[1] for r in c.execute("PRAGMA table_info(ro_variante)")}                # baze create de versiunea 1: coloanele noi se adaugă, nimic nu se rescrie
    for col, tip in (("cotatii_vazute", "INTEGER DEFAULT 0"), ("atinsa", "INTEGER DEFAULT 0"), ("ts_atinsa", "INTEGER"), ("marime_atinsa", "REAL"),
                     ("ts_ultima", "INTEGER"), ("gol_max_ms", "INTEGER"), ("bid1", "REAL"), ("ask1", "REAL"), ("marime1", "REAL"), ("miscare_mijloc_pb", "REAL"), ("executie_pb", "REAL")):
        if col not in are: c.execute(f"ALTER TABLE ro_variante ADD COLUMN {col} {tip}")
    return c


def _mem(cale):
    return sqlite3.connect(f"file:{Path(cale).as_posix()}?mode=ro", uri=True, timeout=30)


def _meta(c, k, implicit=None):
    r = c.execute("SELECT valoare FROM ro_meta WHERE cheie = ?", (k,)).fetchone()
    return json.loads(r[0]) if r else implicit


def _pune(c, k, v):
    c.execute("INSERT OR REPLACE INTO ro_meta VALUES (?,?)", (k, json.dumps(v)))


def levier_auto(est_pb, levier_max) -> float:
    """0 când estimarea nu e pozitivă (numerar); altfel estimarea / 50 pb, plafonat la levierul maxim setat de proprietar."""
    if est_pb is None or not math.isfinite(est_pb) or est_pb <= 0: return 0.0
    return round(max(0.0, min(float(levier_max), est_pb / PB_PE_LEVIER)), 4)


def _cotatie(t, dupa_ms, acum_ms, pana_ms):
    """Cotația bilaterală cu recepția în (dupa_ms, min(acum, pana_ms)] și proaspătă. → dict sau None."""
    if not t or not t.get("cotatie_bilaterala"): return None
    bid, ask, tp = t.get("bid"), t.get("ask"), t.get("ts_primit") or t.get("ts")
    if not (bid and ask and tp) or not (0 < bid <= ask): return None
    tp_ms = int(tp * 1000)
    if not (dupa_ms < tp_ms <= min(acum_ms, pana_ms)) or acum_ms / 1000 - tp > PROASPAT_S: return None
    def f(x):
        try: return float(x) if x is not None and math.isfinite(float(x)) else None
        except (TypeError, ValueError): return None
    return {"bid": float(bid), "ask": float(ask), "ts": tp_ms, "bid_size": f(t.get("bid_size")), "ask_size": f(t.get("ask_size"))}


def captureaza(c, mem, acum_ms, levier_max, t0_ms) -> int:
    """Oportunitățile noi din m19_decizii (prima decizie a fiecărei perechi bară × piață, după T0). Cheia e stabilă pentru toate variantele."""
    cur = int(_meta(c, "cursor_ts", t0_ms))
    try:
        rr = mem.execute("SELECT bara_ts, simbol, ts, e_long_pb, e_short_pb, ales, motiv, versiune, sens FROM m19_decizii WHERE ts > ? AND ts <= ? ORDER BY ts LIMIT 4000",
                         (cur, int(acum_ms))).fetchall()
    except sqlite3.Error:
        return 0
    n = 0
    for bara, sym, ts, el, es, ales, motiv, ver, sm in rr:
        cur = max(cur, int(ts))
        if el is None or es is None or not (math.isfinite(el) and math.isfinite(es)): continue
        cheie = f"{int(bara)}|{sym}"
        sens = 1 if el >= es else -1; est = float(max(el, es))
        x = c.execute("INSERT OR IGNORE INTO ro_oportunitati VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (cheie, int(bara), sym, int(ts), int(acum_ms), sens, est, float(el), float(es), int(ales or 0), motiv, ver,
                       levier_auto(est, levier_max), float(levier_max), ORIZONT_MS))
        if x.rowcount:
            n += 1
            # sensul maxim (0 = egalitate), sensul propus de motor (m19.sens cât timp rândul nu e ales; după alegere devine cel folosit)
            c.execute("INSERT OR IGNORE INTO ro_sens (cheie, bara_ts, simbol, ts_decizie, sens_maxim, scor, sens_propus, ales, motiv) VALUES (?,?,?,?,?,?,?,?,?)",
                      (cheie, int(bara), sym, int(ts), 0 if el == es else sens, "pozitiv" if est > 0 else "zero" if est == 0 else "negativ",
                       None if ales or sm is None else int(sm), int(ales or 0), motiv))
            for v in VARIANTE:
                c.execute("INSERT OR IGNORE INTO ro_variante (cheie, varianta, stare) VALUES (?,?,'asteapta')", (cheie, v))
    _pune(c, "cursor_ts", cur)
    return n


def leaga(c, mem, acum_ms):
    """Alegerea se scrie DUPĂ rândul m19: timp de 2 h de la decizie se recitesc alegerea, încercările ulterioare pe aceeași bară și legătura cu
    poziția deschisă (m43_legatura). Nu schimbă oportunitatea, sensul maxim sau variantele. Motivul refuzului pe piață nu e scris de motor."""
    for cheie, bara, sym, ts in c.execute("SELECT cheie, bara_ts, simbol, ts_decizie FROM ro_sens WHERE ts_decizie >= ?", (int(acum_ms) - 2 * H,)).fetchall():
        try:
            r = mem.execute("SELECT COUNT(*), MAX(ales) FROM m19_decizii WHERE bara_ts = ? AND simbol = ? AND ts >= ?", (bara, sym, ts)).fetchone()
            c.execute("UPDATE ro_sens SET incercari = ?, ales = ? WHERE cheie = ?", (r[0], int(r[1] or 0), cheie))
            l = mem.execute("SELECT l.sens_propus, l.sens_folosit, l.trade_id, l.ts, i.risc_usd FROM m43_legatura l LEFT JOIN m15_intentii i ON i.cheie = l.cheie "
                            "WHERE l.simbol = ? AND l.bara_ts = ? AND l.ts_decizie >= ? AND l.trade_id IS NOT NULL ORDER BY l.ts LIMIT 1", (sym, bara, ts)).fetchone()
        except sqlite3.Error:
            continue                                             # memorie fără tabelele de legătură: rămâne necunoscut, nu zero
        if l: c.execute("UPDATE ro_sens SET sens_propus = COALESCE(?, sens_propus), sens_folosit = ?, trade_id = ?, ts_intrare_cont = ?, risc_usd = ? WHERE cheie = ?", (*l, cheie))


def intarzierea_h1(c, mem, acum_ms):
    """Aceeași oportunitate, același sens (maxim): prima cotație după decizie față de deschiderea primei bare orare de la sau după decizie, cu
    IEȘIRE COMUNĂ (mijlocul cotației de ieșire a variantei imediate); separat, testul nativ H1 (închiderea celei de-a 6-a bare). Brut, fără costuri."""
    for cheie, sym, sens, ts, tcot, b0, a0, b1, a1 in c.execute(
            "SELECT o.cheie, o.simbol, o.sens, o.ts_decizie, v.ts_cotatie, v.bid0, v.ask0, v.bid1, v.ask1 FROM ro_oportunitati o JOIN ro_variante v ON v.cheie = o.cheie "
            "AND v.varianta = 'imediat' JOIN ro_sens s ON s.cheie = o.cheie LEFT JOIN ro_h1 h ON h.cheie = o.cheie WHERE h.cheie IS NULL AND v.bid1 IS NOT NULL").fetchall():
        t0 = -(-int(ts) // H) * H; gata = t0 + 6 * H
        if acum_ms < gata + M: continue
        try:
            o = mem.execute("SELECT o FROM candles WHERE symbol = ? AND ts = ?", (sym, t0)).fetchone()
            k = mem.execute("SELECT c FROM candles WHERE symbol = ? AND ts = ?", (sym, t0 + 5 * H)).fetchone()
        except sqlite3.Error:
            o = k = None
        if not (o and k and o[0] and k[0]):
            if acum_ms > gata + 3 * H: c.execute("INSERT INTO ro_h1 (cheie, stare, t_ora) VALUES (?, 'date insuficiente', ?)", (cheie, t0))
            continue
        m0, m1 = (b0 + a0) / 2, (b1 + a1) / 2; pb = lambda din, la: sens * (la / din - 1.0) * 1e4
        c.execute("INSERT INTO ro_h1 VALUES (?,?,?,?,?,?,?,?,?)", (cheie, "gata", t0, t0 - int(tcot), o[0], k[0], pb(m0, m1), pb(o[0], m1), pb(o[0], k[0])))


def _net(sens, p_in, p_out, alunecare_in_pb, comision_in_pb):
    brut = sens * (p_out / p_in - 1.0) * 1e4
    cost = comision_in_pb + alunecare_in_pb + COMISION_PB + ALUNECARE_PB      # intrarea (după variantă) + ieșirea la piață
    return brut, cost


def _finantare_pb(mem, sym, sens, t_in, t_out):
    """Finanțarea semnată în pb pe noțional, pe segmente [intrare, ieșire); (pb, ore fără rată)."""
    segm = CF.segmente(int(t_in), int(t_out)) if t_out > t_in else []
    if not segm: return 0.0, 0
    try:
        rate = dict(mem.execute("SELECT ts, rate FROM funding WHERE symbol = ? AND ts >= ? AND ts <= ?", (sym, segm[0][0], segm[-1][0])).fetchall())
    except sqlite3.Error:
        return 0.0, len(segm)
    tot, lipsa = 0.0, 0
    for L, fr in segm:
        r = rate.get(L)
        if r is None: lipsa += 1
        else: tot += -sens * float(r) * fr * 1e4
    return tot, lipsa


def executa(c, mem, tickers, acum_ms):
    """Intrările: prima cotație după decizie (imediat deschide, limita se plasează); umplerea limitei; expirările."""
    for cheie, var, stare, sym, sens, tdec, tcot, lim in c.execute(
            "SELECT v.cheie, v.varianta, v.stare, o.simbol, o.sens, o.ts_decizie, v.ts_cotatie, v.limita FROM ro_variante v JOIN ro_oportunitati o ON o.cheie = v.cheie "
            "WHERE v.stare IN ('asteapta', 'plasata')").fetchall():
        t = (tickers or {}).get(sym)
        if stare == "asteapta":
            q = _cotatie(t, tdec, acum_ms, tdec + ASTEPTARE_MS)
            if q is None:
                if acum_ms > tdec + ASTEPTARE_MS:
                    c.execute("UPDATE ro_variante SET stare = 'date insuficiente', motiv = 'fără cotație bilaterală în 15 min după decizie' WHERE cheie = ? AND varianta = ?", (cheie, var))
                continue
            marime = q["ask_size"] if sens > 0 else q["bid_size"]
            if var == "imediat":
                p = q["ask"] if sens > 0 else q["bid"]
                c.execute("UPDATE ro_variante SET stare = 'deschisa', ts_cotatie = ?, bid0 = ?, ask0 = ?, marime0 = ?, ts_intrare = ?, pret_intrare = ? WHERE cheie = ? AND varianta = ?",
                          (q["ts"], q["bid"], q["ask"], marime, q["ts"], p, cheie, var))
            else:
                p = q["bid"] if sens > 0 else q["ask"]
                c.execute("UPDATE ro_variante SET stare = 'plasata', ts_cotatie = ?, bid0 = ?, ask0 = ?, marime0 = ?, limita = ? WHERE cheie = ? AND varianta = ?",
                          (q["ts"], q["bid"], q["ask"], q["bid_size"] if sens > 0 else q["ask_size"], p, cheie, var))
        else:
            # Limită plasată. Prioritatea în coadă și cantitatea executabilă la prețul nostru NU sunt cunoscute, deci:
            #  - TRAVERSARE (piața trece STRICT prin preț: ask < limită la LONG, bid > limită la SHORT) → umplută integral la limită;
            #  - ATINGERE (ask = limită / bid = limită) → se notează (ora, mărimea afișată), dar NU se consideră executată;
            #  - nicio cotație observată în toată fereastra → „date insuficiente” (flux întrerupt), nu „neumplută” cu zero.
            q = _cotatie(t, tcot, acum_ms, tcot + ASTEPTARE_MS)
            if q is not None:
                c.execute("UPDATE ro_variante SET cotatii_vazute = COALESCE(cotatii_vazute, 0) + 1, gol_max_ms = MAX(COALESCE(gol_max_ms, 0), ? - COALESCE(ts_ultima, ts_cotatie)), "
                          "ts_ultima = ? WHERE cheie = ? AND varianta = ?", (q["ts"], q["ts"], cheie, var))
            if q is not None and ((sens > 0 and q["ask"] < lim) or (sens < 0 and q["bid"] > lim)):
                c.execute("UPDATE ro_variante SET stare = 'deschisa', ts_intrare = ?, pret_intrare = ? WHERE cheie = ? AND varianta = ?", (q["ts"], lim, cheie, var))
            elif q is not None and ((sens > 0 and q["ask"] == lim) or (sens < 0 and q["bid"] == lim)):
                c.execute("UPDATE ro_variante SET atinsa = 1, ts_atinsa = COALESCE(ts_atinsa, ?), marime_atinsa = COALESCE(marime_atinsa, ?) WHERE cheie = ? AND varianta = ?",
                          (q["ts"], q["ask_size"] if sens > 0 else q["bid_size"], cheie, var))
            elif acum_ms > tcot + ASTEPTARE_MS:
                vazute, atinsa, gol = c.execute("SELECT COALESCE(cotatii_vazute, 0), COALESCE(atinsa, 0), MAX(COALESCE(gol_max_ms, 0), ts_cotatie + ? - COALESCE(ts_ultima, ts_cotatie)) FROM ro_variante WHERE cheie = ? AND varianta = ?", (ASTEPTARE_MS, cheie, var)).fetchone()
                if not vazute:
                    c.execute("UPDATE ro_variante SET stare = 'date insuficiente', motiv = 'nicio cotație observată după plasare (flux întrerupt)' WHERE cheie = ? AND varianta = ?", (cheie, var))
                elif gol > GOL_MAX_MS:                            # fluxul s-a întrerupt în fereastră: nu știm dacă piața a trecut prin preț
                    c.execute("UPDATE ro_variante SET stare = 'date insuficiente', gol_max_ms = ?, motiv = 'fereastra limitei neacoperită de cotații (gol peste 5 min)' WHERE cheie = ? AND varianta = ?",
                              (gol, cheie, var))
                else:
                    c.execute("UPDATE ro_variante SET stare = 'neumpluta', net_pb = 0.0, net_maker_pb = 0.0, motiv = ? WHERE cheie = ? AND varianta = ?",
                              ("atinsă, dar netraversată în 15 min (execuție incertă)" if atinsa else "piața nu a ajuns la preț în 15 min", cheie, var))


def inchide(c, mem, tickers, acum_ms):
    """Ieșirea la orizontul comun (decizie + 6 h): prima cotație validă de după, la piață; fără cotație în 15 min → date insuficiente."""
    for cheie, var, sym, sens, tdec, t_in, p_in, oriz in c.execute(
            "SELECT v.cheie, v.varianta, o.simbol, o.sens, o.ts_decizie, v.ts_intrare, v.pret_intrare, o.orizont_ms FROM ro_variante v JOIN ro_oportunitati o "
            "ON o.cheie = v.cheie WHERE v.stare = 'deschisa' AND o.ts_decizie + o.orizont_ms <= ?", (int(acum_ms),)).fetchall():
        scad = tdec + oriz
        q = _cotatie((tickers or {}).get(sym), scad, acum_ms, scad + ASTEPTARE_MS)
        if q is None:
            if acum_ms > scad + ASTEPTARE_MS:
                c.execute("UPDATE ro_variante SET stare = 'date insuficiente', motiv = 'fără cotație la ieșire în 15 min după orizont' WHERE cheie = ? AND varianta = ?", (cheie, var))
            continue
        p_out = q["bid"] if sens > 0 else q["ask"]
        c.execute("UPDATE ro_variante SET stare = 'iesita', ts_iesire = ?, pret_iesire = ?, bid1 = ?, ask1 = ?, marime1 = ? WHERE cheie = ? AND varianta = ?",
                  (q["ts"], p_out, q["bid"], q["ask"], q["bid_size"] if sens > 0 else q["ask_size"], cheie, var))


def finalizeaza(c, mem, acum_ms):
    """Decontarea după ieșire: finanțarea ultimei ore se publică la ora următoare, deci netul se închide când toate ratele segmentelor
    sunt înregistrate sau, după 3 ore de așteptare, ca „finanțare incompletă” (în afara mediilor)."""
    for cheie, var, sym, sens, t_in, p_in, t_out, p_out in c.execute(
            "SELECT v.cheie, v.varianta, o.simbol, o.sens, v.ts_intrare, v.pret_intrare, v.ts_iesire, v.pret_iesire FROM ro_variante v JOIN ro_oportunitati o "
            "ON o.cheie = v.cheie WHERE v.stare = 'iesita'").fetchall():
        fin, lipsa = _finantare_pb(mem, sym, sens, t_in, t_out) if ":" in sym else (0.0, 0)
        if lipsa and acum_ms <= t_out + 3 * H: continue
        brut, cost = _net(sens, p_in, p_out, ALUNECARE_PB if var == "imediat" else 0.0, COMISION_PB)
        net = brut - cost + fin
        maker = (net + (COMISION_PB - MAKER_IPOTETIC_PB)) if var == "limita" else None
        c.execute("UPDATE ro_variante SET stare = ?, brut_pb = ?, cost_pb = ?, finantare_pb = ?, finantare_ore_lipsa = ?, net_pb = ?, net_maker_pb = ? "
                  "WHERE cheie = ? AND varianta = ?", ("inchisa" if not lipsa else "inchisa, finantare incompleta", brut, cost, fin, lipsa, net, maker, cheie, var))
        # descompunere: brut = mișcarea mijlocului cotației (de la prima cotație la ieșire) + diferența de execuție (spread); costul rămâne separat
        c.execute("UPDATE ro_variante SET miscare_mijloc_pb = ? * ((bid1 + ask1) / (bid0 + ask0) - 1.0) * 1e4 WHERE cheie = ? AND varianta = ? AND bid1 IS NOT NULL", (sens, cheie, var))
        c.execute("UPDATE ro_variante SET executie_pb = brut_pb - miscare_mijloc_pb WHERE cheie = ? AND varianta = ?", (cheie, var))


def pas(cale_memorie, cale_db, acum_ms, tickers, levier_max=1.0) -> dict:
    c = _db(cale_db); mem = _mem(cale_memorie)
    try:
        c.execute("BEGIN IMMEDIATE")
        t0 = _meta(c, "T0_ms")
        prot = _meta(c, "protocol") or {}
        if t0 is not None and prot.get("versiune") != VERSIUNE:      # altă versiune a regulilor → T0 propriu; rândurile vechi rămân, în afara ferestrelor
            _pune(c, "versiuni_anterioare", (_meta(c, "versiuni_anterioare") or []) + [{"versiune": prot.get("versiune"), "T0_ms": t0, "pana_la_ms": int(acum_ms)}])
            t0 = None
        if t0 is None:
            t0 = int(acum_ms); _pune(c, "T0_ms", t0)
            _pune(c, "protocol", {"versiune": VERSIUNE, "T0_ms": t0, "orizont_ms": ORIZONT_MS, "asteptare_ms": ASTEPTARE_MS, "comision_pb": COMISION_PB,
                                  "alunecare_pb": ALUNECARE_PB, "maker_ipotetic_pb": MAKER_IPOTETIC_PB, "pb_pe_levier": PB_PE_LEVIER,
                                  "regula_limita": "umplere numai la traversare strictă; atingerea se notează separat; fără cotații după plasare sau gol peste 5 min = date insuficiente", "gol_max_ms": GOL_MAX_MS, "regula_levier": "0 la estimare ≤ 0; estimare / 50 pb, plafonat la levier_global"})
        n = captureaza(c, mem, acum_ms, levier_max, t0)
        executa(c, mem, tickers, acum_ms); inchide(c, mem, tickers, acum_ms); finalizeaza(c, mem, acum_ms)
        leaga(c, mem, acum_ms); intarzierea_h1(c, mem, acum_ms)
        c.execute("COMMIT")
        return {"noi": n}
    except Exception:
        try: c.execute("ROLLBACK")
        except sqlite3.Error: pass
        raise
    finally:
        mem.close(); c.close()


def _agregat(rr):
    """rr: [(net_pb, levier, est)] → medii la 1× și cu levierul automat (USD la 1.000 USD virtuali pe oportunitate)."""
    if not rr: return {"n": 0}
    net = [r[0] for r in rr]
    return {"n": len(rr), "net_mediu_pb": round(sum(net) / len(net), 2), "pe_plus_pct": round(100 * sum(x > 0 for x in net) / len(net), 1),
            "net_usd_la_1x": round(sum(net) * NOTIONAL_USD / 1e4, 2),
            "net_usd_cu_levier_automat": round(sum(r[0] * r[1] for r in rr) * NOTIONAL_USD / 1e4, 2), "levier_mediu": round(sum(r[1] for r in rr) / len(rr), 3)}


def _sensuri(c, de_la) -> dict:
    """Sensul maxim față de cel propus și cel folosit; pe oportunitățile mature, mișcarea brută la mijloc pe sensul maxim și pe cel propus (aceleași cazuri)."""
    rel = lambda a, b: "necunoscut" if a is None or b is None else "egalitate" if a == 0 else "acord" if a == b else "opus"
    med = lambda v: round(sum(v) / len(v), 2) if v else None
    rr = c.execute("SELECT s.sens_maxim, s.sens_propus, s.sens_folosit, s.scor, s.ales, s.incercari, v.stare, v.miscare_mijloc_pb, v.net_pb, o.sens FROM ro_sens s "
                   "JOIN ro_oportunitati o ON o.cheie = s.cheie JOIN ro_variante v ON v.cheie = s.cheie AND v.varianta = 'imediat' WHERE s.ts_decizie >= ?", (de_la,)).fetchall()
    out = {"oportunitati": len(rr), "alese": sum(1 for r in rr if r[4]), "cu_pozitie_in_cont": sum(1 for r in rr if r[2] is not None),
           "cu_incercari_ulterioare": sum(1 for r in rr if (r[5] or 0) > 1), "propus_fata_de_maxim": {}, "folosit_fata_de_maxim": {}, "scor": {}}
    for r in rr:
        for camp, k in (("propus_fata_de_maxim", rel(r[0], r[1])), ("folosit_fata_de_maxim", rel(r[0], r[2])), ("scor", r[3])):
            g = out[camp].setdefault(k, {"n": 0, "_m": []}); g["n"] += 1
            if r[6] == "inchisa" and r[7] is not None: g["_m"].append((r[7], r[8], r[7] * r[9] * r[1] if r[1] else None))
    for camp in ("propus_fata_de_maxim", "folosit_fata_de_maxim", "scor"):
        for g in out[camp].values():
            m = g.pop("_m"); p = [x for x in m if x[2] is not None]
            g.update(mature=len(m), mijloc_sens_maxim_pb=med([x[0] for x in m]), net_sens_maxim_pb=med([x[1] for x in m]),
                     perechi_cu_sens_propus=len(p), mijloc_sens_maxim_pe_perechi_pb=med([x[0] for x in p]), mijloc_sens_propus_pe_perechi_pb=med([x[2] for x in p]))
    h = c.execute("SELECT h.stare, h.intarziere_ms, h.brut_prima_pb, h.brut_ora_iesire_comuna_pb, h.brut_h1_nativ_pb FROM ro_h1 h JOIN ro_sens s ON s.cheie = h.cheie "
                  "WHERE s.ts_decizie >= ?", (de_la,)).fetchall()
    g = [x for x in h if x[0] == "gata"]
    out["prima_cotatie_fata_de_ora"] = {"gata": len(g), "date_insuficiente": len(h) - len(g), "intarziere_medie_min": med([x[1] / M for x in g]), "brut_prima_cotatie_pb": med([x[2] for x in g]),
        "brut_deschiderea_orei_iesire_comuna_pb": med([x[3] for x in g]), "brut_H1_nativ_pb": med([x[4] for x in g])}
    return out


def rezumat(cale_db, acum_ms=None) -> dict:
    """Numai citire. Pe grupe de estimare (pozitivă = ce ar intra după regula lui Cosmin; negativă = refuzate, ipotetic), fiecare variantă,
    pe TOATE intențiile (neumplutele = 0) și condiționat de umplere; date insuficiente separat."""
    acum = int(time.time() * 1000) if acum_ms is None else int(acum_ms)
    c = sqlite3.connect(f"file:{Path(cale_db).as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        t0 = _meta(c, "T0_ms"); out = {"versiune": VERSIUNE, "T0_ms": t0, "protocol": _meta(c, "protocol"), "calculat_la": acum, "ferestre": {}}
        out["oportunitati"] = c.execute("SELECT COUNT(*), SUM(est_pb > 0), SUM(ales), MAX(ts_decizie), MIN(est_pb), MAX(est_pb) FROM ro_oportunitati WHERE ts_decizie >= ?", (t0 or 0,)).fetchone()
        out["versiuni_anterioare"] = _meta(c, "versiuni_anterioare", [])
        for nume, de_la in (("de la T0", t0 or 0), ("24 h", max(t0 or 0, acum - 24 * H))):
            fer = {}
            for grup, cond in (("estimare_pozitiva", "o.est_pb > 0"), ("estimare_zero", "o.est_pb = 0"), ("estimare_negativa_ipotetic", "o.est_pb < 0"), ("toate", "1 = 1")):
                g = {"oportunitati": c.execute(f"SELECT COUNT(*) FROM ro_oportunitati o WHERE {cond} AND o.ts_decizie >= ?", (de_la,)).fetchone()[0]}
                for var in VARIANTE:
                    rr = c.execute(f"SELECT v.stare, v.net_pb, v.net_maker_pb, o.levier_auto, o.est_pb, v.cheie, COALESCE(v.atinsa, 0) FROM ro_variante v JOIN ro_oportunitati o ON o.cheie = v.cheie "
                                   f"WHERE v.varianta = ? AND {cond} AND o.ts_decizie >= ?", (var, de_la)).fetchall()
                    st = {}
                    for r in rr: st[r[0]] = st.get(r[0], 0) + 1
                    inch = [(r[1], r[3], r[4]) for r in rr if r[0] == "inchisa"]
                    x = {"stari": st, "inchise": _agregat(inch)}
                    if var == "limita":
                        neum = [r for r in rr if r[0] == "neumpluta"]
                        toate = inch + [(0.0, r[3], r[4]) for r in neum]
                        x["toate_intentiile"] = _agregat(toate)
                        x["umplute_pct"] = round(100 * len(inch) / len(toate), 1) if toate else None
                        x["scenariu_maker_2pb"] = _agregat([(r[2], r[3], r[4]) for r in rr if r[0] == "inchisa" and r[2] is not None] + [(0.0, r[3], r[4]) for r in neum])
                        x["neumplute_atinse_netraversate"] = sum(1 for r in neum if r[6])
                        # costul de oportunitate: ce a dat intrarea imediată pe ACELEAȘI oportunități neumplute (asociere pe cheie, fără prag de număr)
                        im = c.execute(f"SELECT a.net_pb FROM ro_variante b JOIN ro_variante a ON a.cheie = b.cheie AND a.varianta = 'imediat' AND a.stare = 'inchisa' "
                                       f"JOIN ro_oportunitati o ON o.cheie = b.cheie WHERE b.varianta = 'limita' AND b.stare = 'neumpluta' AND {cond} AND o.ts_decizie >= ?", (de_la,)).fetchall()
                        x["cost_oportunitate_neumplute"] = {"n": len(im), "net_mediu_imediat_pb": round(sum(r[0] for r in im) / len(im), 2) if im else None}
                    g[var] = x
                # aceleași oportunități, ambele variante mature: diferența limită − imediat (neumplutele = 0)
                per = c.execute(f"SELECT a.net_pb, CASE WHEN b.stare = 'neumpluta' THEN 0.0 ELSE b.net_pb END FROM ro_variante a JOIN ro_variante b ON b.cheie = a.cheie AND b.varianta = 'limita' "
                                f"JOIN ro_oportunitati o ON o.cheie = a.cheie WHERE a.varianta = 'imediat' AND a.stare = 'inchisa' AND b.stare IN ('inchisa', 'neumpluta') AND {cond} "
                                f"AND o.ts_decizie >= ?", (de_la,)).fetchall()
                g["perechi_mature"] = len(per)
                g["limita_minus_imediat_pb"] = round(sum(b - a for a, b in per) / len(per), 2) if per else None
                g["numerar"] = {"net_mediu_pb": 0.0}
                fer[grup] = g
            out["ferestre"][nume] = fer
        out["sensuri"] = _sensuri(c, t0 or 0)
        out["ultimele"] = [dict(zip(("ts_decizie", "simbol", "sens", "est_pb", "levier_auto", "ales", "imediat", "net_imediat_pb", "limita", "net_limita_pb"), r)) for r in c.execute(
            "SELECT o.ts_decizie, o.simbol, o.sens, o.est_pb, o.levier_auto, o.ales, a.stare, a.net_pb, b.stare, b.net_pb FROM ro_oportunitati o "
            "JOIN ro_variante a ON a.cheie = o.cheie AND a.varianta = 'imediat' JOIN ro_variante b ON b.cheie = o.cheie AND b.varianta = 'limita' "
            "ORDER BY o.est_pb DESC, o.ts_decizie DESC LIMIT 12")]
        return out
    finally:
        c.close()


def raspuns(data_dir) -> dict:
    """Pentru pagină: ultimul rezumat scris de fir (fără calcul, fără scriere)."""
    f = Path(data_dir) / FISIER_JSON
    if not f.exists(): return {"versiune": VERSIUNE, "stare": "în așteptare: firul motorului scrie primul rezumat"}
    try: return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex: return {"versiune": VERSIUNE, "eroare": type(ex).__name__}


def ruleaza(engine, data_dir, perioada_s: float = 20.0, oprire: threading.Event | None = None):
    """Pornit o singură dată de motor (steagul REGISTRU_OPORTUNITATI). Un pas la 20 s; rezumatul la 5 min; erorile se notează local."""
    db = Path(data_dir) / FISIER_DB; vazute = {}; ultim_rez = 0.0
    while not (oprire and oprire.is_set()):
        try:
            try: lmax = float((getattr(engine, "s", None) or {}).get("levier_global", 1.0) or 1.0)      # numai citit
            except (TypeError, ValueError): lmax = 1.0
            pas(engine.store.path, db, int(time.time() * 1000), dict(getattr(engine, "tickers", {}) or {}), lmax)
            if time.time() - ultim_rez >= 300:
                r = rezumat(db); f = Path(data_dir) / FISIER_JSON; tmp = f.with_suffix(".tmp")
                tmp.write_text(json.dumps(r, ensure_ascii=False, default=str), encoding="utf-8"); tmp.replace(f); ultim_rez = time.time()
        except Exception as ex:  # noqa: BLE001
            k = f"{type(ex).__name__}: {str(ex)[:160]}"
            if time.time() - vazute.get(k, 0) > 600:
                vazute[k] = time.time()
                try: engine.store.log(f"registrul oportunităților: {k}", "warn")
                except Exception: pass  # noqa: BLE001
        if oprire: oprire.wait(perioada_s)
        else: time.sleep(perioada_s)
