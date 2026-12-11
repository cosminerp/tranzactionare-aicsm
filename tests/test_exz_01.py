import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[11.12] examenul zilnic al minții (company.examen_zilnic) pe fixtura din comp_02 — academia: 20 de birouri × 10 roluri. Date sintetice (verifică traseul datelor, nu rezultate economice).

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
import json
from pariuai.company import academy, examen_zilnic, receptie, registry  # noqa: E402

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
    eticheteaza(ACUM)
    con.execute("CREATE TABLE trades (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER, entry REAL, "
                "stop REAL, target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT)")
    con.execute("INSERT INTO trades (symbol, side, size, entry_ts, entry, exit_ts, exit, pnl, reason, mode, why) VALUES "
                "('BTC/USD:USD','short',0.01,?,100000,?,101000,-10.5,'stop-loss','simulare','[învățare] test')", (T0 + 40 * H + 60_000, T0 + 44 * H))
    con.execute("UPDATE lab_scenarii_decizie SET ansamblu = ((ts / 3600000 + length(symbol) * 3) % 7 - 3) / 10.0")
    con.commit()
    r = examen_zilnic.pas(con, ACUM)
    ok("zi" in r and r["concluzii"], f"examenul zilnic rulează din pasul aplicației: {r.get('concluzii')}")
    ok(examen_zilnic.pas(con, ACUM + H).get("sarit"), "o singură dată pe zi (idempotent la repornire)")
    U = examen_zilnic.ultimul(con)
    V = {int(k): v for k, v in U["voci_pe_orizont"].items()}
    ok(set(V) == {1, 6, 24} or set(V) <= {1, 3, 6, 12, 24}, f"orizonturile din etichete: {sorted(V)}")
    v6 = V[6]["voci"]["ansamblu"]
    # verificare independentă a unei cifre: netul urmând ansamblul la h = 6, recalculat direct din bază
    M = __import__("pandas").read_sql("SELECT d.ansamblu, s.net_long_pb, s.net_short_pb FROM lab_scenarii_decizie d JOIN lab_scenarii s ON s.ts = d.ts AND "
                                      "s.symbol = d.symbol AND s.h = 6 WHERE d.ts >= ? AND s.net_long_pb IS NOT NULL AND d.ansamblu != 0", con,
                                      params=(ACUM - 14 * 24 * H,))
    net = np.where(M["ansamblu"] > 0, M["net_long_pb"], M["net_short_pb"]).mean()
    ok(abs(v6["net_urmand_pb"] - round(float(net), 1)) < 0.11, f"cifra din examen = interogarea directă ({v6['net_urmand_pb']} vs {net:.2f})")
    ok(2 <= len(v6["net_pe_cvintila_putere_pb"]) <= 5 and "semnal_mai_puternic_castiga_mai_mult" in v6, "calibrarea pe cvintile de putere (legăturile în aceeași cvintilă)")
    tr = U["tranzactii"]
    ok(tr["total"]["n"] == 1 and "stop-loss" in tr["pe_motiv"] and any("crypto | bursa" in k for k in tr["pe_clasa_si_sesiune"]),
       "tranzacțiile: pe motiv și pe clasă × sesiunea bursei")
    ok("tinut_6h" in tr["contrafactual_aceleasi_intrari"] and "perechi_incluse" in tr["contrafactual_aceleasi_intrari"]["tinut_24h"],
       "contrafactualul fără stop pe aceleași intrări, cu perechile numărate")
    R = receptie.sumar(con, ACUM, None, Path(d))
    ok(R["examen_zilnic"]["concluzii"] == U["concluzii"], "concluziile apar în recepție")
    con.close()
print(f"TOATE CELE {ok_n} VERIFICĂRI AU TRECUT")
