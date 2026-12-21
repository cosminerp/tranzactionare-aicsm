"""Laboratorul-oglindă (mandatul rev. 2): portofolii virtuale pe intrările contului principal, de la T0, decizii imuabile cu
informația de la intrare, B cu refuzuri ipotetice, A_traseu / A_mic / stop_1_25 pe 1 minut (mărimea separată de stop),
decontare pe netul contabil × k, date insuficiente fără lecții, numai citire, fără drum spre bursă."""
import os
import sqlite3
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import contabilitate as K  # noqa: E402
from pariuai import laborator_oglinda as LO  # noqa: E402
from pariuai import portofoliu_m15 as P  # noqa: E402

H, M = LO.H, LO.M
T0 = 1_797_000_000_000 // H * H
ERORI = []
threading.excepthook = lambda a: ERORI.append(repr(a.exc_value))


def mem_noua(cale):
    c = sqlite3.connect(cale)
    c.executescript("""CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER, entry REAL, stop REAL,
        target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT);
        CREATE TABLE candles_1m (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));
        CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));""")
    for sql in K.SCHEMA: c.execute(sql)
    P.migreaza(c); c.commit(); return c


def intrare(c, tid, ets, sym="X/USD:USD", sens=1, px=100.0, q=10.0, stop=99.0, risc=12.0, est=None, intentie=True):
    c.execute("INSERT INTO trades VALUES (?,?,?,?,1,?,?,?,NULL,NULL,NULL,NULL,NULL,'simulare',?)",
              (tid, sym, "long" if sens > 0 else "short", q, ets, px, stop, "[învățare] [portofoliu] [explorare] LONG"))
    c.execute("INSERT INTO executii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (ets, "simulare", sym, tid, "intrare", sens, q, px, px, "cotatie", px, 0.0002, 0.0, 0.0))
    c.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id, nota) VALUES (?,?,?,?,?,?,'')", (ets, "simulare", sym, "comision_intrare", -px * q * 0.0005, tid))
    if intentie: c.execute("INSERT INTO m15_intentii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (f"k{tid}", ets, sym, ets // H * H, sens, q, risc, px * q, "explorare", "executat", tid, "", "t"))
    if est is not None:
        c.execute("INSERT INTO m43_legatura VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (f"k{tid}", tid, sym, ets // H * H, ets, sens, sens, est, -est, None, None, est, min(0, est), "explorare", 0, ets))
    c.commit()


def inchide(c, tid, xts, brut, sym="X/USD:USD", px=100.0, q=10.0):
    c.execute("UPDATE trades SET exit_ts = ?, exit = ?, pnl = ? WHERE id = ?", (xts, px, brut, tid))
    for tip, v in (("pnl_realizat", brut), ("comision_iesire", -px * q * 0.0005)):
        c.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id, nota) VALUES (?,?,?,?,?,?,'')", (xts, "simulare", sym, tip, v, tid))
    c.execute("INSERT INTO executii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (xts, "simulare", sym, tid, "iesire", -1, q, px, px, "cotatie", px, 0.0002, 0.0, 0.0))
    c.commit()


def t01_T0_decizii_imuabile_B():
    d = tempfile.mkdtemp(); c = mem_noua(d + "/m.db"); db = d + "/lo.db"
    intrare(c, 1, T0 - 30 * M)                                                     # înainte de T0: ignorată
    LO.pas(d + "/m.db", db, T0 - 10 * M)
    intrare(c, 2, T0 + 5 * M, est=-20.0); intrare(c, 3, T0 + 6 * M, sym="Y/USD:USD", est=-5.0); intrare(c, 4, T0 + 7 * M, sym="Z/USD:USD")
    intrare(c, 5, T0 + 8 * M, sym="W/USD:USD", intentie=False)
    r = LO.pas(d + "/m.db", db, T0 + 10 * M); assert r["noi"] == 4 and r["T0"] == T0
    o = sqlite3.connect(db)
    dec = {(t, p): x for t, p, x in o.execute("SELECT trade_id, portofoliu, decizie FROM lo_decizii")}
    assert (1, "B") not in dec and dec[(2, "B")] == "refuz" and dec[(3, "B")] == "intrare" and dec[(4, "B")] == "intrare"
    assert dec[(5, "politica_actuala")] == "date insuficiente"
    assert LO.rezumat(db, T0 + 10 * M)["ferestre"]["de la T0"]["B_fara_estimare"] == 1       # Z: fără M43 / M23 → acceptată implicit de B-oglindă (H03)
    k = o.execute("SELECT k FROM lo_intrari WHERE trade_id = 2").fetchone()[0]; assert abs(k - 100.0 / 12.0) < 1e-12
    try: o.execute("UPDATE lo_decizii SET decizie = 'intrare'"); assert False
    except sqlite3.DatabaseError as ex: assert "imuabil" in str(ex)
    q_mic, st125 = o.execute("SELECT d1.cantitate, d2.stop FROM lo_decizii d1, lo_decizii d2 WHERE d1.trade_id = 3 AND d1.portofoliu = 'A_mic' AND d2.trade_id = 3 AND d2.portofoliu = 'stop_1_25'").fetchone()
    cst = 2 * (LO.FEE + LO.SLIP) + LO.SALT; f = (0.01 + cst) / (0.0125 + cst)
    assert abs(q_mic - 10 * f) < 1e-12 and abs(st125 - 98.75) < 1e-12
    risc_A = 10 * 100 * (0.01 + cst); risc_B = 10 * f * 100 * (0.0125 + cst); assert abs(risc_A - risc_B) < 1e-9
    LO.pas(d + "/m.db", db, T0 + 11 * M); assert o.execute("SELECT COUNT(*) FROM lo_intrari").fetchone()[0] == 4      # restart: fără dubluri
    o.close(); c.close()
    print("OK   T0 propriu; decizii scrise o dată (imuabile) cu informația de la intrare; B refuză < −15 pb; fără intenție → date insuficiente; risc inițial egal pentru stopul 1,25×")


def t02_decontare_net_x_k_si_refuzuri_ipotetice():
    d = tempfile.mkdtemp(); c = mem_noua(d + "/m.db"); db = d + "/lo.db"
    LO.pas(d + "/m.db", db, T0 - 10 * M)
    intrare(c, 2, T0 + 5 * M, est=-20.0); intrare(c, 3, T0 + 6 * M, sym="Y/USD:USD", est=-5.0)
    LO.pas(d + "/m.db", db, T0 + 10 * M)
    inchide(c, 2, T0 + 30 * M, -3.0); inchide(c, 3, T0 + 31 * M, 2.0, sym="Y/USD:USD")
    c.executemany("INSERT INTO funding VALUES (?,?,0.0)", [("X/USD:USD", T0), ("Y/USD:USD", T0)]); c.commit()
    LO.pas(d + "/m.db", db, T0 + 40 * M)
    r = LO.rezumat(db, T0 + 41 * M)["ferestre"]["de la T0"]
    k = 100 / 12; net2 = (-3.0 - 1.0) * k; net3 = (2.0 - 1.0) * k
    assert abs(r["politica_actuala"]["net_virtual_usd"] - (net2 + net3)) < 1e-3 and r["politica_actuala"]["mature"] == 2       # rezumatul rotunjește la 0,0001
    assert abs(r["B"]["net_virtual_usd"] - net3) < 1e-3 and r["B"]["refuzate"] == 1 and abs(r["B"]["pierderi_evitate_usd"] + net2) < 1e-3
    c.close()
    print("OK   decontare pe netul contabil al episodului × k (bugetul de 100 USD / riscul inițial); refuzurile lui B decontate ipotetic: pierderea evitată")


def t05_eligibilitatea_M43_net_la_ora_evaluarii():
    """Sugestia TAI-10H H02: la T rata lipsește pentru X și e zero confirmat pentru Y → 1 episod comparabil, 0 pierderi evitate
    (refuzul lui B pe X nu primește credit); la T+1 min, după recepția ratei zero pentru X → 2 episoade, 1 pierdere evitată;
    reluarea la T reproduce 1 și 0, fără dublări."""
    d = tempfile.mkdtemp(); cale = d + "/m.db"; c = mem_noua(cale); db = d + "/lo.db"
    c.execute("CREATE TABLE funding_receptie (symbol TEXT, ts INTEGER, primit_la INTEGER, PRIMARY KEY (symbol, ts))")
    LO.pas(cale, db, T0 - 10 * M)
    intrare(c, 2, T0 + 5 * M, est=-20.0); intrare(c, 3, T0 + 6 * M, sym="Y/USD:USD", est=-5.0)
    LO.pas(cale, db, T0 + 10 * M)
    inchide(c, 2, T0 + 30 * M, -3.0); inchide(c, 3, T0 + 31 * M, 2.0, sym="Y/USD:USD")
    c.execute("INSERT INTO funding VALUES ('Y/USD:USD', ?, 0.0)", (T0,)); c.execute("INSERT INTO funding_receptie VALUES ('Y/USD:USD', ?, ?)", (T0, T0 + 1000)); c.commit()
    T = T0 + 40 * M
    LO.pas(cale, db, T)
    r = LO.rezumat(db, T)["ferestre"]["de la T0"]
    assert r["politica_actuala"]["mature"] == 1 and r["B"]["refuzuri_comparabile"] == 0 and r["B"]["pierderi_evitate_usd"] in (None, 0, 0.0), r
    c.execute("INSERT INTO funding VALUES ('X/USD:USD', ?, 0.0)", (T0,)); c.execute("INSERT INTO funding_receptie VALUES ('X/USD:USD', ?, ?)", (T0, T + 60_000)); c.commit()
    LO.pas(cale, db, T + 60_000)
    r1 = LO.rezumat(db, T + 60_000)["ferestre"]["de la T0"]
    k = 100 / 12
    assert r1["politica_actuala"]["mature"] == 2 and r1["B"]["refuzuri_comparabile"] == 1 and abs(r1["B"]["pierderi_evitate_usd"] - 4.0 * k) < 1e-3, r1
    r0 = LO.rezumat(db, T)["ferestre"]["de la T0"]
    assert r0["politica_actuala"]["mature"] == 1 and r0["B"]["refuzuri_comparabile"] == 0                       # reluarea la T
    LO.pas(cale, db, T + 120_000)
    o = sqlite3.connect(db); assert o.execute("SELECT COUNT(*) FROM lo_rezultate WHERE portofoliu IN ('politica_actuala', 'B')").fetchone()[0] == 4; o.close()
    c.close()
    print("OK   martorul și B decontate numai când M43-net consideră episodul eligibil la ora evaluării; reluarea la T reproduce cifrele; fără dublări")


def t06_grup_500_diagnostic():
    """R07/Net §3: aceleași rezultate mature împărțite după noționalul inițial (≥ 500 USD vs sub); suma pe grupuri = totalul; nicio decizie schimbată."""
    d = tempfile.mkdtemp(); c = mem_noua(d + "/m.db"); db = d + "/lo.db"
    LO.pas(d + "/m.db", db, T0 - 10 * M)
    intrare(c, 2, T0 + 5 * M, est=-20.0, q=10.0); intrare(c, 3, T0 + 6 * M, sym="Y/USD:USD", est=-5.0, q=6.0, risc=7.2)      # 1.000 USD vs 600 USD
    intrare(c, 4, T0 + 7 * M, sym="Z/USD:USD", est=-5.0, q=2.0, risc=2.4)                                                       # 200 USD
    LO.pas(d + "/m.db", db, T0 + 10 * M)
    dec0 = sorted(sqlite3.connect(db).execute("SELECT trade_id, portofoliu, decizie FROM lo_decizii").fetchall())
    inchide(c, 2, T0 + 30 * M, -3.0); inchide(c, 3, T0 + 31 * M, 2.0, sym="Y/USD:USD", q=6.0); inchide(c, 4, T0 + 32 * M, 1.0, sym="Z/USD:USD", q=2.0)
    c.executemany("INSERT INTO funding VALUES (?,?,0.0)", [("X/USD:USD", T0), ("Y/USD:USD", T0), ("Z/USD:USD", T0)]); c.commit()
    LO.pas(d + "/m.db", db, T0 + 40 * M)
    r = LO.rezumat(db, T0 + 41 * M)["ferestre"]["de la T0"]; g = r["grup_notional_500"]
    assert g["intrari_ge_500"] == 2, g
    assert r["B_fara_estimare"] == 0, r["B_fara_estimare"]                                    # toate trei au estimare M43
    assert g["ge_500"]["politica_actuala"]["mature"] == 2 and g["sub_500"]["politica_actuala"]["mature"] == 1, g
    tot = g["ge_500"]["politica_actuala"]["net_virtual_usd"] + g["sub_500"]["politica_actuala"]["net_virtual_usd"]
    assert abs(tot - r["politica_actuala"]["net_virtual_usd"]) < 1e-3
    assert g["ge_500"]["B"]["refuzuri_comparabile"] == 1 and g["ge_500"]["B"]["mature"] == 1 and g["sub_500"]["B"]["mature"] == 1, g
    assert abs(g["ge_500"]["B"]["net_refuzuri_usd"] - (-4.0 * 100 / 12)) < 1e-3
    assert sorted(sqlite3.connect(db).execute("SELECT trade_id, portofoliu, decizie FROM lo_decizii").fetchall()) == dec0
    c.close()
    print("OK   diagnosticul grupului ≥ 500 USD noțional inițial: grupurile însumează totalul; refuzurile lui B separate; deciziile neschimbate")


def t03_traseu_marime_separata_de_stop():
    d = tempfile.mkdtemp(); c = mem_noua(d + "/m.db"); db = d + "/lo.db"
    LO.pas(d + "/m.db", db, T0 - 10 * M)
    ets = T0 + 5 * M + 10_000; intrare(c, 7, ets)
    m0 = (ets // M + 1) * M
    rows = [(m0 + i * M, 100.0, 100.1, 99.9, 100.0) for i in range(30)] + [(m0 + 30 * M, 99.5, 99.6, 98.9, 99.2)] + \
           [(m0 + i * M, 100.5, 100.6, 100.4, 100.5) for i in range(31, 6 * 60 + 2)]
    c.executemany("INSERT INTO candles_1m VALUES ('X/USD:USD',?,?,?,?,?,1)", rows)
    c.executemany("INSERT INTO funding VALUES ('X/USD:USD',?,0.0)", [(T0 + h * H,) for h in range(8)]); c.commit()
    LO.pas(d + "/m.db", db, T0 + 10 * M)
    LO.pas(d + "/m.db", db, ets + 6 * H + 10 * M)
    o = sqlite3.connect(db)
    res = {p: (m, n) for p, m, n in o.execute("SELECT portofoliu, motiv, net FROM lo_rezultate WHERE trade_id = 7")}
    assert res["A_traseu"][0] == "stop" and res["A_mic"][0] == "stop" and res["stop_1_25"][0] == "orizont", res
    assert res["A_mic"][1] > res["A_traseu"][1] and res["stop_1_25"][1] > res["A_mic"][1]
    dc = LO.rezumat(db)["ferestre"]["de la T0"]["descompunere_stop"]
    assert dc["perechi"] == 1 and dc["marime_usd"] > 0 and dc["mutarea_stopului_usd"] > 0 and abs(dc["total_usd"] - dc["marime_usd"] - dc["mutarea_stopului_usd"]) < 1e-3
    assert o.execute("SELECT COUNT(*) FROM lo_diagnostice WHERE trade_id = 7").fetchone()[0] == 4
    o.close(); c.close()
    print("OK   traseul pe 1 minut: A oprit la stop, copia cu stop 1,25× ține până la orizont; mărimea (A_mic − A) separată de mutarea stopului (stop_1_25 − A_mic)")


def t04_date_insuficiente_si_numai_citire():
    d = tempfile.mkdtemp(); cale = d + "/m.db"; c = mem_noua(cale); db = d + "/lo.db"
    LO.pas(cale, db, T0 - 10 * M); intrare(c, 8, T0 + 5 * M); c.close()
    o1 = Path(cale).read_bytes()
    LO.pas(cale, db, T0 + 10 * M); LO.pas(cale, db, T0 + 5 * M + 6 * H + 3 * H)
    assert Path(cale).read_bytes() == o1
    o = sqlite3.connect(db)
    st = dict(o.execute("SELECT portofoliu, stare FROM lo_rezultate WHERE trade_id = 8"))
    assert st.get("A_traseu") == "date insuficiente" and "politica_actuala" not in st                        # fără minute; principalul încă deschis
    o.close()
    class St:
        path = cale; jurnal = []
        def log(self, m, n): self.jurnal.append((m, n))
    class Mot:
        store = St(); s = {"risc_pe_tranzactie_pct": 1.0, "orizont_bare": 6}
    dd = tempfile.mkdtemp(); ev = threading.Event()
    f = threading.Thread(target=LO.ruleaza, args=(Mot(), dd), kwargs={"perioada_s": 0.05, "oprire": ev}, daemon=True); f.start(); ev.wait(0.4); ev.set(); f.join(5)
    assert LO.raspuns(dd)["versiune"] == LO.VERSIUNE
    Mot.store.path = dd + "/lipsa/m.db"; ev2 = threading.Event(); dd2 = tempfile.mkdtemp()
    f2 = threading.Thread(target=LO.ruleaza, args=(Mot(), dd2), kwargs={"perioada_s": 0.05, "oprire": ev2}, daemon=True); f2.start(); ev2.wait(0.3); ev2.set(); f2.join(5)
    assert Mot.store.jurnal and Mot.store.jurnal[0][1] == "warn"
    import ast
    arb = ast.parse(Path(LO.__file__).read_text(encoding="utf-8"))
    imp = {a.name for n in ast.walk(arb) if isinstance(n, ast.Import) for a in n.names} | {(n.module or "") for n in ast.walk(arb) if isinstance(n, ast.ImportFrom)}
    assert imp <= {"__future__", "json", "math", "sqlite3", "threading", "time", "pathlib", ""}, imp          # (+ module interne: finanțare, M43-net)
    e = (Path(LO.__file__).parent / "engine.py").read_text(encoding="utf-8"); assert '("laborator_oglinda", "LABORATOR_OGLINDA", "laborator-oglinda")' in e
    print("OK   fără minute complete → date insuficiente (fără lecție); memorie.db neatinsă; firul supraviețuiește erorilor; nimic spre bursă")


if __name__ == "__main__":
    for f in (t01_T0_decizii_imuabile_B, t02_decontare_net_x_k_si_refuzuri_ipotetice, t05_eligibilitatea_M43_net_la_ora_evaluarii,
              t03_traseu_marime_separata_de_stop, t04_date_insuficiente_si_numai_citire, t06_grup_500_diagnostic):
        f()
    assert not ERORI, ERORI
    print("REZULTAT: TOATE OK")
