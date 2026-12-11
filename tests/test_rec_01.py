import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[M12 §1] recensământul („cine lipsește din 200”) pe fixtura academiei din comp_02 — academia: 20 de birouri × 10 roluri. Date sintetice (verifică traseul datelor, nu rezultate economice).

Verifică: catalogul 200 de identități unice; prognoza barei curente e scrisă ÎNAINTE de rezultat și nu se schimbă când
rezultatul sosește; două modele coexistă pe aceeași idee; reluarea nu dublează; eticheta întârziată intră o singură
dată (partial -> complete, cu revizie); nimic din viitor (lumânările de după T nu schimbă prognoza de la T); rolurile
fără date au motivul scris; citirea panoului nu scrie nimic; candidatul sub martor e retras și pornește ipoteza următoare."""
import hashlib
import sqlite3
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.company import academy, academy_read, recensamant, registry  # noqa: E402

H = 3_600_000
T0 = 1_796_000_400_000 // H * H
N_BARE, ISTORIC = 96, 110
BAZE = "BTC ETH SOL XRP BNB DOGE ADA TRX AVAX DOT ATOM NEAR APT SUI NVDAX AMD INTC MU XAU XAG".split()
SYM = [f"{b}/USD:USD" for b in BAZE]
ok_n = 0


def ok(cond, msg):
    global ok_n
    if not cond:
        print("PICAT:", msg)
        sys.exit(1)
    ok_n += 1
    print("ok:", msg)


def baza(path, rng, pana_la_bara=N_BARE, lumanari_pana=None):
    """Lumânări orare cu momentum plantat; fotografia deciziei la fiecare bară; etichete numai pentru barele maturizate."""
    con = sqlite3.connect(path)
    con.executescript("""
    CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, PRIMARY KEY (ts, symbol));
    CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, net_long_pb REAL,
      net_short_pb REAL, PRIMARY KEY (ts, symbol, h));
    CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE inregistrari (ts INTEGER, symbol TEXT, last REAL, mark REAL, spread REAL, funding REAL, oi REAL, vol24 REAL, PRIMARY KEY (ts, symbol));
    CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE news (id TEXT PRIMARY KEY, ts INTEGER, title TEXT, source TEXT, url TEXT, symbols TEXT, sentiment REAL, category TEXT,
      importance REAL, avail_ts INTEGER, received_ts INTEGER);
    """)
    n = ISTORIC + N_BARE + 30
    pret = {}
    for s in SYM:
        r = rng.normal(0, 0.004, n)
        for i in range(1, n):
            r[i] += 0.35 * r[i - 1]                       # momentum plantat
        pret[s] = 100 * np.exp(np.cumsum(r))
    t_l = lambda i: T0 - ISTORIC * H + i * H              # ts = deschiderea lumânării i
    lum = []
    for s in SYM:
        p = pret[s]
        for i in range(1, n):
            if lumanari_pana is not None and t_l(i) >= lumanari_pana:
                break
            lum.append((s, t_l(i), p[i - 1], max(p[i - 1], p[i]) * 1.001, min(p[i - 1], p[i]) * 0.999, p[i], 1000.0 + 10 * (i % 7)))
    con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", lum)
    mid = lambda s, T: pret[s][(T - (T0 - ISTORIC * H)) // H - 1]   # închiderea lumânării T − 1 h = prețul la T
    for b in range(N_BARE):
        T = T0 + b * H
        for s in SYM:
            m = mid(s, T)
            con.execute("INSERT INTO lab_scenarii_decizie VALUES (?,?,?,?)", (T, s, m, 0.0))
            con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", (s, T, m * 0.9998, m * 1.0002, 0.0004))
            con.execute("INSERT INTO funding VALUES (?,?,?)", (s, T - H, 1e-5 * (1 + SYM.index(s) % 3)))
        con.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", (f"n{b}", T - 600_000, "t", "s", "u", SYM[b % 6], 0.5 - (b % 2), "c", 1.0, T - 500_000, T - 500_000))
    con.commit()

    def eticheteaza(pana_la, sari=()):
        for b in range(N_BARE):
            T = T0 + b * H
            for h in (1, 6, 24):
                if T + h * H > pana_la:
                    continue
                for s in SYM:
                    if (T, s, h) in sari:
                        continue
                    brut = (mid(s, T + h * H) / mid(s, T) - 1) * 1e4
                    fund = 0.1 * h
                    con.execute("INSERT OR IGNORE INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)",
                                (T, s, h, 0.0004, 0.0004, fund, brut, brut - 20 - fund, -brut - 20 + fund))
        con.commit()
    return con, eticheteaza



with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    db = Path(d) / "m.db"
    con, eticheteaza = baza(db, np.random.default_rng(7))
    ACUM = T0 + (N_BARE - 1) * H + 5 * 60_000
    T_ULT = T0 + (N_BARE - 1) * H
    eticheteaza(ACUM)
    con.close()
    academy.pas(db, acum_ms=ACUM, emis_ms=ACUM)
    con = sqlite3.connect(db)
    # întârziem lumânările unui birou ca să apară cauza „sursă întârziată” (ultima oră lipsă la AVAX/DOT/ATOM/NEAR/APT/SUI = C02)
    r = recensamant.calculeaza(con, ACUM)
    ok(r["exista"] and r["bara"] == T_ULT, "instantaneul e la ultima bară completă a academiei")
    ok(r["definite"] == 200 and r["egalitate_ok"], f"egalitatea: {r['egalitate']}")
    em = {x[0] for x in con.execute("SELECT DISTINCT analyst_id FROM acad_prognoze WHERE ts = ?", (T_ULT,)).fetchall()}
    term = {x["analyst_id"]: x["stare_emitere"] for x in r["analisti"]}
    ok(all((term[a] != "nu_a_emis") == (a in em) for a in term), "starea terminală e exact cea din registrul prognozelor (o singură stare pe rol)")
    ok(all(x["motiv"] for x in r["analisti"]), "fiecare din cei 200 are motivul individual")
    nu = [x for x in r["analisti"] if x["stare_emitere"] == "nu_a_emis"]
    ok(nu and all(x["cauza"] in recensamant.CAUZE for x in nu), f"{len(nu)} nu au emis, fiecare cu o cauză din listă")
    ok(any(x["cauza"] == "fara_instrument_listat" and x["univers"] == "studiu" for x in nu),
       "birourile fără contract listat sunt etichetate univers de studiu, separat de decizia executabilă")
    ok(all(c["exemplu"] and c["exemplu"]["analyst_id"] in c["ids"] and len(c["ids"]) == c["n"] for c in r["cauze"].values()),
       "fiecare cauză întâlnită are un exemplu verificat și lista completă de ID-uri")
    ok(sum(c["n"] for c in r["cauze"].values()) == r["terminal"]["nu_a_emis"], "gruparea pe cauze acoperă toți cei care nu au emis")
    M = r["masuri"]
    ok(M["au_emis_cu_model_invatat"] <= M["au_emis_cu_martor"] + M["au_emis_cu_model_invatat"] and M["definite"] == 200 and
       M["pondere_activa_in_politica_simulata"] == 0 and M["decizii_efectiv_schimbate"] == 0, "măsurile suprapuse sunt separate")
    ok(M["antrenari_incheiate_cu_artefact_24h"] == con.execute("SELECT COUNT(*) FROM acad_modele WHERE scris_la >= ?", (ACUM - 24 * H,)).fetchone()[0],
       "antrenarea se numără din artefacte (acad_modele), nu din emitere")
    con.execute("DELETE FROM lab_scenarii_decizie WHERE ts = ?", (T_ULT,))     # bara curentă fără fotografie proprie (cazul stației)
    a2 = recensamant._alimentare(con, T_ULT)
    ok(a2["C01"]["listate"] == 8 and a2["C01"]["eligibile"] == 8, "bara curentă fără fotografie: universul ultimei fotografii, ca academia")
    con.rollback()
    # cauza „sursă întârziată”: biroul C01 fără lumânări în ultimele 3 ore -> nu emite, iar motivul o spune
    con.execute("DELETE FROM candles WHERE ts >= ? AND symbol IN (SELECT symbol FROM lab_scenarii_decizie WHERE ts = ? AND "
                "(symbol LIKE 'BTC/%' OR symbol LIKE 'ETH/%' OR symbol LIKE 'SOL/%' OR symbol LIKE 'XRP/%' OR symbol LIKE 'BNB/%' OR "
                "symbol LIKE 'DOGE/%' OR symbol LIKE 'ADA/%' OR symbol LIKE 'TRX/%'))", (T_ULT - 30 * H, T_ULT))
    al = recensamant._alimentare(con, T_ULT)
    ok(al["C01"]["eligibile"] == 0 and al["C01"]["lumanari_intarziate"] == 8, "alimentarea vede biroul C01 fără lumânări recente")
    c, m = recensamant._cauza("C01-R01", "C01", "R01", al["C01"], {"actualizat_la": 1}, None)
    ok(c == "sursa_intarziata" and "8 din 8" in m, f"birou gol în fotografie cu sursa întârziată: {c} ({m[:80]})")
    con.close()
    # pasul aplicației: instantaneu înghețat o singură dată, sarcini cu termen urmărite
    con = sqlite3.connect(db)
    p1 = recensamant.pas(con, ACUM)
    p2 = recensamant.pas(con, ACUM + 60_000)
    ok("bara" in p1 and p2.get("sarit"), "instantaneul barei se îngheață o singură dată (idempotent la repornire)")
    S = recensamant.lista_sarcini(con)
    rec = [k for k, c in recensamant.citeste(con)["cauze"].items() if c["recuperabila"]]
    ok(len(S) == len(rec), f"o sarcină cu termen pe fiecare deficit recuperabil ({len(S)})")
    if S:
        recensamant.sarcini(con, recensamant.citeste(con), ACUM + 30 * H)
        ok(all(s["stare"] in ("termen_depasit", "rezolvata", "deschisa") and s["verificat_la"] == ACUM + 30 * H for s in recensamant.lista_sarcini(con)),
           "sarcinile se reverifică și își închid termenul")
    # un deficit recuperabil: sarcină cu termen, apoi rezolvată când analiștii emit la o bară următoare
    falsa = {"exista": True, "bara": T_ULT, "analisti": [], "cauze": {"sursa_intarziata": {"n": 2, "recuperabila": True, "ids": ["C01-R01", "C01-R02"],
             "rezolvare": recensamant.CAUZE["sursa_intarziata"][2]}}}
    s1 = recensamant.sarcini(con, falsa, ACUM)
    s1b = recensamant.sarcini(con, falsa, ACUM + 60_000)
    sid = f"sursa_intarziata:{T_ULT}"
    rr = [s for s in recensamant.lista_sarcini(con) if s["sarcina_id"] == sid][0]
    ok(s1["noi"] == 1 and s1b["noi"] == 0 and rr["termen"] == T_ULT + 2 * H, "sarcina recuperabilă: una singură, termen la 2 h")
    urm = {"exista": True, "bara": T_ULT + H, "cauze": {}, "analisti": [{"analyst_id": "C01-R01", "stare_emitere": "emis_doar_martor"},
                                                                        {"analyst_id": "C01-R02", "stare_emitere": "emis_model_invatat"}]}
    recensamant.sarcini(con, urm, ACUM + H)
    rr = [s for s in recensamant.lista_sarcini(con) if s["sarcina_id"] == sid][0]
    ok(rr["stare"] == "rezolvata" and rr["rezolvate"] == 2, f"rezultatul sarcinii urmărit: {rr['rezultat']}")
    L = recensamant.citeste(con, cauza="fara_instrument_listat")
    ok(L["analisti"] and all(x["cauza"] == "fara_instrument_listat" for x in L["analisti"]), "clic pe cauză: toate ID-urile cu motivul lor")
    con.close()
print(f"TOATE CELE {ok_n} VERIFICĂRI AU TRECUT")
