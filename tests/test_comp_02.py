import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[COMPANIE] 02 — academia: 20 de birouri × 10 roluri. Date sintetice (verifică traseul datelor, nu rezultate economice).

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
from pariuai.company import academy, academy_read, registry  # noqa: E402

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


def amprenta(path, ts):
    con = sqlite3.connect(path)
    r = con.execute("SELECT analyst_id, model, h, symbol, sens, tip, ROUND(valoare, 9), ales FROM acad_prognoze WHERE ts = ? ORDER BY 1,2,3,4,5", (ts,)).fetchall()
    con.close()
    return hashlib.sha1(repr(r).encode()).hexdigest(), len(r)


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    db = Path(d) / "m.db"
    # citirea înainte de primul pas: nu creează nimic
    sqlite3.connect(db).close()
    s0 = academy_read.sumar(db)
    con0 = sqlite3.connect(db)
    ok(s0.get("pornita") is False and con0.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] == 0,
       "citirea panoului înainte de primul pas nu creează tabele")
    con0.close()
    db.unlink()

    con, eticheteaza = baza(db, np.random.default_rng(7))
    ACUM = T0 + (N_BARE - 1) * H + 5 * 60_000          # 5 minute după ultima bară: rezultatul ei NU există
    T_ULT = T0 + (N_BARE - 1) * H
    intarziat = (T0 + 80 * H, SYM[0], 6)
    eticheteaza(ACUM, sari={intarziat})
    con.close()

    r1 = academy.pas(db, acum_ms=ACUM, emis_ms=ACUM)
    con = sqlite3.connect(db)
    q = lambda sql, *a: con.execute(sql, a).fetchall()
    ok(q("SELECT COUNT(*), COUNT(DISTINCT analyst_id) FROM acad_roluri")[0] == (200, 200), "catalogul: 200 de identități unice (20 × 10)")
    ok(r1["bare_noi"] == N_BARE and r1["prognoze"] > 0, f"toate cele {N_BARE} de bare au prognoze ({r1['prognoze']})")
    ok(q("SELECT provenienta FROM acad_emiteri WHERE ts = ? AND h = 6", T_ULT)[0][0] == "shadow_prospectiv" and
       q("SELECT COUNT(*) FROM lab_scenarii WHERE ts = ?", T_ULT)[0][0] == 0 and
       q("SELECT COUNT(*) FROM acad_prognoze p JOIN acad_emiteri e ON e.ts = p.ts AND e.h = p.h WHERE p.ts = ? AND e.provenienta = 'shadow_prospectiv'", T_ULT)[0][0] > 0 and
       q("SELECT COUNT(*) FROM acad_emiteri WHERE ts < ? AND provenienta = 'shadow_prospectiv'", T_ULT - 24 * H)[0][0] == 0,
       "bara curentă: prognozele sunt în registru înainte să existe vreun rezultat al ei")
    doua = q("SELECT COUNT(DISTINCT model) FROM acad_prognoze WHERE ts = ? AND analyst_id = 'C01-R01' AND h = 6", T_ULT)[0][0]
    ok(doua >= 2, f"modele concurente coexistă pe aceeași bară, analist și orizont ({doua} versiuni)")
    ok(q("SELECT COUNT(DISTINCT h) FROM acad_prognoze WHERE analyst_id = 'C01-R01'")[0][0] == 3, "trendul emite pe 1 / 6 / 24 h, fără să se suprascrie")
    lucr = q("SELECT COUNT(*) FROM acad_stare WHERE stare = 'lucreaza'")[0][0]
    fara = q("SELECT COUNT(*) FROM acad_stare WHERE stare = 'asteapta_date' AND (blocaj IS NULL OR blocaj = '')")[0][0]
    emis = q("SELECT COUNT(DISTINCT analyst_id) FROM acad_prognoze")[0][0]
    ok(lucr == emis and lucr >= 30 and fara == 0, f"{lucr} analiști au emis din propriile intrări; fiecare rol în așteptare are motivul scris")
    ok(q("SELECT COUNT(*) FROM acad_stare WHERE analyst_id LIKE 'E06-%' AND stare = 'asteapta_date'")[0][0] == 10,
       "un birou fără instrumente are cele zece roluri definite, toate în așteptare")
    roluri_emise = {x[0] for x in q("SELECT DISTINCT rol FROM acad_prognoze WHERE desk = 'C01'")}
    ok(roluri_emise == set(academy.ROLURI), "C01: toate cele zece roluri au produs ieșiri")
    st = dict(q("SELECT stare, COUNT(*) FROM acad_scor GROUP BY 1"))
    nemat = q("SELECT COUNT(*) FROM acad_prognoze p WHERE p.ts = ? AND NOT EXISTS (SELECT 1 FROM acad_scor s WHERE s.ts = p.ts)", T_ULT)[0][0]
    ok(st.get("complete", 0) > 0 and nemat > 0, f"scoruri numai pentru barele maturizate: {st}; bara curentă încă fără scor")
    rp = q("SELECT stare, n_prognoze, n_etichete, rev, valoare FROM acad_scor WHERE ts = ? AND analyst_id = 'C01-R04' AND model = 'ctl' AND h = 6", intarziat[0])[0]
    ok(rp[0] == "partial" and rp[2] == rp[1] - 1, f"eticheta lipsă: bara rămâne «partial» ({rp[2]} din {rp[1]}), nu devine câștig zero")
    retrase = q("SELECT COUNT(*) FROM acad_trials WHERE stare = 'retras'")[0][0]
    urm = q("SELECT COUNT(*) FROM acad_trials WHERE generatie > 1")[0][0]
    ok(retrase > 0 and urm > 0, f"candidații sub martor sunt retrași ({retrase}) și academia pornește singură ipoteza următoare ({urm})")
    ok(q("SELECT COUNT(*) FROM acad_trials WHERE stare = 'promovat_cercetare'")[0][0] == 0 and
       q("SELECT COUNT(*) FROM acad_stare WHERE influenta != 'niciuna'")[0][0] == 0,
       "cu 4 zile de date nimeni nu e promovat și nimeni nu are influență (dovezi insuficiente)")
    con.close()

    # reluare identică: nimic dublat, nimic schimbat
    a1, n1 = amprenta(db, T_ULT)
    con = sqlite3.connect(db); tot1 = con.execute("SELECT COUNT(*) FROM acad_prognoze").fetchone()[0]; sc1 = con.execute("SELECT COUNT(*), SUM(rev) FROM acad_scor").fetchone(); con.close()
    r2 = academy.pas(db, acum_ms=ACUM, emis_ms=ACUM)
    con = sqlite3.connect(db); tot2 = con.execute("SELECT COUNT(*) FROM acad_prognoze").fetchone()[0]; sc2 = con.execute("SELECT COUNT(*), SUM(rev) FROM acad_scor").fetchone(); con.close()
    ok(tot1 == tot2 and sc1 == sc2 and amprenta(db, T_ULT) == (a1, n1), "a doua rulare cu aceleași date: aceeași stare, nimic dublat")

    # sosește rezultatul (inclusiv eticheta întârziată): prognoza inițială rămâne, scorul se actualizează o singură dată
    con = sqlite3.connect(db); conb, et2 = None, None
    con.close()
    conx = sqlite3.connect(db)
    rng = np.random.default_rng(7)
    # reconstruim aceleași prețuri ca să scriem etichetele târzii
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d2:
        c2, et = baza(Path(d2) / "x.db", np.random.default_rng(7))
        et(T_ULT + 30 * H)
        rows = c2.execute("SELECT * FROM lab_scenarii").fetchall()
        c2.close()
    conx.executemany("INSERT OR IGNORE INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", rows)
    conx.commit(); conx.close()
    academy.pas(db, acum_ms=T_ULT + 30 * H)
    ok(amprenta(db, T_ULT) == (a1, n1), "sosirea rezultatului nu schimbă ce s-a prezis la bara aceea")
    con = sqlite3.connect(db)
    rc = con.execute("SELECT stare, n_prognoze, n_etichete, rev, valoare FROM acad_scor WHERE ts = ? AND analyst_id = 'C01-R04' AND model = 'ctl' AND h = 6", (intarziat[0],)).fetchone()
    ok(rc[0] == "complete" and rc[2] == rc[1] and rc[3] == rp[3] + 1 and rc[4] != rp[4], "eticheta întârziată a intrat în scor: «complete», o singură revizie")
    ok(con.execute("SELECT COUNT(*) FROM acad_scor WHERE ts = ? AND stare = 'complete'", (T_ULT,)).fetchone()[0] > 0, "bara curentă a fost scorată la maturizare")
    con.close()
    academy.pas(db, acum_ms=T_ULT + 30 * H)
    con = sqlite3.connect(db)
    ok(con.execute("SELECT rev FROM acad_scor WHERE ts = ? AND analyst_id = 'C01-R04' AND model = 'ctl' AND h = 6", (intarziat[0],)).fetchone()[0] == rc[3],
       "a treia trecere nu mai revizuiește nimic")
    v0 = con.execute("PRAGMA data_version").fetchone()[0]
    n_ev = con.execute("SELECT COUNT(*) FROM acad_evenimente").fetchone()[0]
    S = academy_read.sumar(db, acum_ms=T_ULT + 30 * H)
    B = academy_read.birou(db, "C01"); A = academy_read.analist(db, "C01-R01"); E = academy_read.evenimente(db, 0, 10)
    ok(con.execute("PRAGMA data_version").fetchone()[0] == v0, "citirea panoului (sumar, birou, analist, evenimente) nu scrie nimic")
    ok(S["astazi"]["definiti"] == 200 and S["astazi"]["au_emis_la_ultima_bara"] == lucr and S["astazi"]["cu_influenta"] == 0
       and len(S["birouri"]) == 20 and len(S["roluri"]) == 10 and S["astazi"]["date_proaspete"] is False,
       "sumarul: 200 definiți, câți lucrează, 0 cu influență; date vechi de 30 h apar «întârziate»")
    ok(len(B["analisti"]) == 10 and A["exemplu"] is not None and "ctl" in A["curbe"] and E["total"] == n_ev and len(E["evenimente"]) <= 10,
       "fișa biroului are zece analiști; fișa analistului are un lanț complet și curba față de martor; evenimentele sunt paginate")
    con.close()

    # starea inițială: copie prin API-ul de backup, restaurare verificată, manifest fără secrete, o singură dată
    from pariuai.company import baseline
    from pariuai.config import SETTINGS_FILE
    (Path(d) / SETTINGS_FILE.name).write_text('{"mod": "simulare", "capital_simulare": 10000, "api_key": "SECRET", "stop_zilnic_pct": 3}', encoding="utf-8")
    m = baseline.asigura(db, d)
    txt = next((Path(d) / "baseline").glob("manifest_*.json")).read_text(encoding="utf-8")
    ok(m and m["restaurare_verificata"] and m["integritate"] == "ok" and "SECRET" not in txt and "api_key" not in txt
       and m["configuratie_publica"].get("mod") == "simulare" and baseline.asigura(db, d) is None,
       "starea inițială: copie consistentă, restaurare verificată, manifest fără chei, făcută o singură dată")

    # fără viitor: aceeași bază, dar cu lumânările de după bara 60 lipsă -> prognozele barei 60 sunt identice
    T60 = T0 + 60 * H
    db3 = Path(d) / "m3.db"
    c3, et3 = baza(db3, np.random.default_rng(7), lumanari_pana=T60)
    et3(T60)
    c3.execute("DELETE FROM lab_scenarii_decizie WHERE ts > ?", (T60,)); c3.commit(); c3.close()
    academy.pas(db3, acum_ms=T60 + 60_000)
    h_a, n_a = amprenta(db, T60)
    h_b, n_b = amprenta(db3, T60)
    ok(n_a == n_b and n_a > 0 and h_a == h_b, f"nimic din viitor: prognozele barei 60 sunt identice cu și fără datele de după ea ({n_a} rânduri)")

print(f"\nTOATE CELE {ok_n} VERIFICĂRI AU TRECUT")
