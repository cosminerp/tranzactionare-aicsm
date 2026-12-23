"""H04: funcțiile REALE plan_pv.urmareste + net_pb, cu cotații la +8 s și +19 s și bucla la +20 s. Demonstrează problema și corecția de laborator;
verifică ordinea, expirarea la 15 s, egalitatea cu decizia, fereastra de 15 minute și limita ieșirii la ±1 ms. plan_pv.py rămâne neschimbat."""
import os, sqlite3, sys, tempfile
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(R), str(Path(__file__).resolve().parent)]
from pariuai import plan_pv as P, registru_oportunitati as RO  # noqa: E402
from jurnal_cotatii import JurnalCotatii  # noqa: E402
H, M, S = P.H, P.M, 1000; A = "BTC/USD:USD"; BARA = P.T0 + 2 * H - H; BARA -= 0
while (BARA // H) % 5 != 4: BARA += H
T = BARA + H + 30 * S                                                       # ora deciziei


def cot(bid, ask, ts, **k): return {"bid": bid, "ask": ask, "cotatie_bilaterala": True, "ts_primit": ts / 1000, "bid_size": 1.0, "ask_size": 1.0, **k}


def baza(sens):
    d = tempfile.mkdtemp(); mem = sqlite3.connect(d + "/m.db"); mem.execute("CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL)")
    mem.executemany("INSERT INTO funding VALUES (?,?,0)", [(A, BARA + k * H) for k in range(12)]); mem.commit(); c = P._db(d + "/p.db")
    c.execute("INSERT INTO pv_cazuri (cheie, bara_ts, simbol, ts_decizie, p, selectat, sens_pv, sens_rev, sd20_pb, stare) VALUES ('k',?,?,?,.9,1,?,?,50,'asteapta')", (BARA, A, T, sens, sens)); return c, mem


def rand(c): c.row_factory = sqlite3.Row; r = dict(c.execute("SELECT * FROM pv_cazuri").fetchone()); c.row_factory = None; return r


def ruleaza(sens, q8, q19, ies, pe_evenimente):
    c, mem = baza(sens); J = JurnalCotatii(); J.primeste(A, q8); J.primeste(A, q19)
    if pe_evenimente:
        q = J.prima(A, T, T + 15 * M); P.urmareste(c, mem, {A: q}, q["ts"])                 # prima recepție, la ora ei
    P.urmareste(c, mem, {A: q19}, T + 20 * S)                                                 # bucla de 20 s: dicționarul are numai ultima cotație
    te = BARA + 6 * H + S; P.urmareste(c, mem, {A: cot(*ies, te)}, te); return P.net_pb(rand(c), sens), rand(c)["ts0"] - T


def main():
    L = (cot(99.98, 100.00, T + 8 * S), cot(100.18, 100.20, T + 19 * S), (100.30, 100.32)); K = (cot(100.00, 100.02, T + 8 * S), cot(99.80, 99.82, T + 19 * S), (99.68, 99.70))
    for sens, (a, b, ies), ult in ((1, L, -6.02), (-1, K, -5.98)):
        n1, d1 = ruleaza(sens, a, b, ies, True); n2, d2 = ruleaza(sens, a, b, ies, False)
        assert abs(n1 - 14) < 1e-6 and d1 == 8 * S and abs(n2 - ult) < 0.005 and d2 == 19 * S, (sens, n1, d1, n2, d2)
    bun = ruleaza(1, L[0], cot(99.78, 99.80, T + 19 * S), L[2], False)[0]; assert bun > 14                 # prețul ulterior mai bun: eroarea poate și ajuta
    print(f"OK   prima cotație +14,00 pb în ambele sensuri; ultima −6,02 / −5,98 pb; ulterior mai bun {bun:.2f} pb: eroarea are ambele semne")
    # limite: egalitate cu decizia, ±1 ms, 15 s, 15 minute
    f = lambda ts, acum, pana=T + 15 * M: RO._cotatie(cot(99, 100, ts), T, acum, pana) is not None
    assert not f(T, T + S) and f(T + 1, T + S) and f(T + S, T + 16 * S) and not f(T + S, T + 16 * S + 1)
    assert f(T + 15 * M, T + 15 * M) and not f(T + 15 * M + 1, T + 15 * M + 2) and not f(T + 5 * S, T + 4 * S)
    for d, ok in ((-1, False), (0, True), (1, True)):
        c, mem = baza(1); q = cot(99.9, 100, T + S); P.urmareste(c, mem, {A: q}, T + S); te = BARA + 6 * H + d; P.urmareste(c, mem, {A: cot(100, 100.1, te)}, te + 5)
        assert (rand(c)["ts1"] is not None) == ok, d
    J = JurnalCotatii(); J.primeste(A, cot(1, 2, T + 9 * S)); J.primeste(A, cot(3, 4, T + 5 * S)); J.primeste(A, {**cot(5, 6, T + 2 * S), "cotatie_bilaterala": False})
    assert J.in_afara_ordinii == 2 and J.prima(A, T, T + 15 * M)["bid"] == 3 and J.prima(A, T + 9 * S, T + 15 * M) is None and J.prima(A, T, T + 4 * S) is None
    print("OK   egalitatea cu decizia refuzată; 15 s și 15 min respectate la ±1 ms; ieșirea la −1 ms refuzată, la 0 și +1 ms acceptată; sosire în afara ordinii tratată")


if __name__ == "__main__":
    main(); print("REZULTAT: TOATE OK")
