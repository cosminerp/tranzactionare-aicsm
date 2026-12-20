"""TAI-SCALP-01 secț. 10 — registrul de predicții: scris înainte de rezultat, evaluat o singură dată, refuzurile păstrate."""
import calendar, math, os, random, sqlite3, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pariuai import scalp_registru as G

T0 = calendar.timegm((2026, 12, 20, 6, 0, 0))


def lume(n=420, piete=("A/USD:USD", "B/USD:USD")):
    d = tempfile.mkdtemp(); mem = sqlite3.connect(os.path.join(d, "memorie.db")); mem.execute("CREATE TABLE candles_1m (symbol, ts, o, h, l, c, v)")
    random.seed(5); bare = {}
    for s in piete:
        p = 100.0; rr = []
        for i in range(n):
            a = p * math.exp(random.gauss(0, 0.0003)); p = a * math.exp(random.gauss(0, 0.001)); w = abs(random.gauss(0, 0.0005))
            rr.append((s, (T0 + i * 60) * 1000, a, max(a, p) * (1 + w), min(a, p) * (1 - w), p, 1 + random.random() * 9))
        bare[s] = rr
    return d, mem, bare


def ruleaza(d, mem, bare, de_la, pana_la, con=None, intarziere=5):
    con = con or G.baza(d)
    for i in range(de_la, pana_la):
        for rr in bare.values(): mem.execute("INSERT INTO candles_1m VALUES (?,?,?,?,?,?,?)", rr[i])
        mem.commit(); acum = T0 + (i + 1) * 60 + intarziere
        G.pas(con, mem, d, acum, prognoze={"TREND": {"L": 30.0, "S": 0.4}}); G.evalueaza(con, mem, acum)
    return con


def t01_nimic_despre_trecut_si_scris_inainte_de_rezultat():
    d, mem, bare = lume()
    for rr in bare.values(): mem.executemany("INSERT INTO candles_1m VALUES (?,?,?,?,?,?,?)", rr[:300])
    con = G.baza(d); G.pas(con, mem, d, T0 + 300 * 60 + 5, prognoze={})
    assert con.execute("SELECT COUNT(*) FROM predictii").fetchone()[0] == 0          # prima rulare: numai notează pornirea
    ruleaza(d, mem, bare, 300, 420, con)
    rr = con.execute("SELECT ts_scris, ts_bara, scadenta_ts FROM predictii").fetchall()
    assert len(rr) >= 10, len(rr)
    assert all(ts + 60 <= scris < ts + 120 and scad > scris for scris, ts, scad in rr)  # scrisă în minutul de după bară, înainte de orice rezultat
    assert min(ts for _a, ts, _b in rr) >= T0 + 300 * 60


def t02_evaluata_o_singura_data_si_de_nesters():
    d, mem, bare = lume(); mem.executemany("INSERT INTO candles_1m VALUES (?,?,?,?,?,?,?)", [r for rr in bare.values() for r in rr[:300]])
    con = G.baza(d); G.pas(con, mem, d, T0 + 300 * 60 + 5, prognoze={}); ruleaza(d, mem, bare, 300, 420, con)
    ev = con.execute("SELECT id, COUNT(*) FROM evaluari GROUP BY id").fetchall()
    assert ev and all(n == 4 for _i, n in ev)                                         # câte una pe fel: piață și limită, înainte și după scriere
    inainte = con.execute("SELECT COUNT(*), SUM(net_pb) FROM evaluari").fetchone()
    assert G.evalueaza(con, mem, T0 + 420 * 60 + 5) == 0                              # a doua trecere nu mai evaluează nimic
    assert con.execute("SELECT COUNT(*), SUM(net_pb) FROM evaluari").fetchone() == inainte
    for sql in ("UPDATE predictii SET directie = -directie", "DELETE FROM predictii", "UPDATE evaluari SET net_pb = 99", "DELETE FROM evaluari"):
        try: con.execute(sql); raise AssertionError(sql)
        except sqlite3.DatabaseError: pass
    # nicio evaluare înainte de scadență
    assert con.execute("SELECT COUNT(*) FROM evaluari e JOIN predictii p ON p.id = e.id WHERE e.ts_evaluat < p.scadenta_ts").fetchone()[0] == 0


def t03_refuzurile_se_pastreaza_si_se_evalueaza():
    d, mem, bare = lume(); mem.executemany("INSERT INTO candles_1m VALUES (?,?,?,?,?,?,?)", [r for rr in bare.values() for r in rr[:300]])
    con = G.baza(d); G.pas(con, mem, d, T0 + 300 * 60 + 5, prognoze={}); ruleaza(d, mem, bare, 300, 420, con)
    dec = dict(con.execute("SELECT decizie, COUNT(*) FROM predictii GROUP BY 1").fetchall())
    assert dec.get("refuzat", 0) > 0
    assert con.execute("SELECT COUNT(*) FROM predictii p JOIN evaluari e ON e.id = p.id WHERE p.decizie = 'refuzat' AND e.fel = 'taker' AND e.executat = 1").fetchone()[0] > 0
    x = con.execute("SELECT decizie, net_estimat_pb, cost_versiune, intrari FROM predictii WHERE regula = 'TREND' AND directie = 1 LIMIT 1").fetchone()
    if x: assert x[0] == "intra" and abs(x[1] - 9.0) < 1e-9 and x[2] == G.COST_VERSIUNE and "stop_pb" in x[3]
    y = con.execute("SELECT decizie, motiv FROM predictii WHERE regula != 'TREND' LIMIT 1").fetchone()
    assert y and y[0] == "refuzat" and "prognoză" in y[1]


def t04_barele_intarziate_nu_se_folosesc():
    d, mem, bare = lume(); mem.executemany("INSERT INTO candles_1m VALUES (?,?,?,?,?,?,?)", [r for rr in bare.values() for r in rr[:300]])
    con = G.baza(d); G.pas(con, mem, d, T0 + 300 * 60 + 5, prognoze={}); ruleaza(d, mem, bare, 300, 360, con, intarziere=200)
    assert con.execute("SELECT COUNT(*) FROM predictii").fetchone()[0] == 0
    assert int(G._stare(con, "sarite_intarziate")) > 50


def t05_rezumatul_se_desface_in_randuri():
    d, mem, bare = lume(); mem.executemany("INSERT INTO candles_1m VALUES (?,?,?,?,?,?,?)", [r for rr in bare.values() for r in rr[:300]])
    con = G.baza(d); G.pas(con, mem, d, T0 + 300 * 60 + 5, prognoze={}); ruleaza(d, mem, bare, 300, 420, con)
    acum = T0 + 421 * 60
    for fel in ("taker", "maker", "taker_inainte", "maker_inainte"):
        r = G.rezumat(con, acum, "azi", fel=fel, limita=10000); t = r["total"]
        assert t["predictii"] == len(r["randuri"]) == sum(g["predictii"] for g in r["pe_directie"]) == sum(g["predictii"] for g in r["pe_regula"])
        s = sum(x["net_pb"] for x in r["randuri"] if x["net_pb"] is not None)
        assert t["net_pb"] is None or abs(t["net_pb"] - s) < 0.5
    L = G.rezumat(con, acum, "azi", directie="LONG", limita=10000); assert all(x["directie"] == "LONG" for x in L["randuri"])
    A = G.rezumat(con, acum, "azi", simbol="A/USD:USD", limita=10000); assert A["randuri"] and all(x["simbol"] == "A/USD:USD" for x in A["randuri"])


def t06_ora_romaniei():
    assert G.ora_ro(calendar.timegm((2026, 12, 20, 5, 0, 0))) == "20.12 07:00" and G.ora_ro(calendar.timegm((2026, 7, 1, 5, 0, 0))) == "01.07 08:00"
    assert G.inceput_zi_ro(calendar.timegm((2026, 12, 20, 5, 0, 0))) == calendar.timegm((2026, 12, 19, 22, 0, 0))
    assert G.inceput_zi_ro(calendar.timegm((2026, 12, 19, 22, 30, 0))) == calendar.timegm((2026, 12, 19, 22, 0, 0))


def t07_fara_drum_spre_ordine_si_cauza_exacta():
    import ast
    arb = ast.parse(open(G.__file__, encoding="utf-8").read()); imp = set()
    for n in ast.walk(arb):
        if isinstance(n, ast.Import): imp |= {a.name.split(".")[0] for a in n.names}
        if isinstance(n, ast.ImportFrom): imp |= {a.name for a in n.names} if not n.module else {n.module.split(".")[0]}
    assert imp <= {"calendar", "json", "sqlite3", "threading", "time", "uuid", "pathlib", "scalp_reguli"}, imp
    d = tempfile.mkdtemp(); r = G.raspuns(d, d)
    assert r["simulat"] is True and "SCALP_REGISTRU" in r["cauza"]


def t08_intrarea_numai_dupa_scrierea_predictiei():
    """[ASTRA 02 §6] Versiunea 1 intra la b.o[1] (deschiderea barei de după semnal), preț de DINAINTEA scrierii (ts_scris = închidere + 5 s).
    Felul corect intră la deschiderea primei bare care începe după ts_scris + latență și pune limita abia de la scriere."""
    d, mem, bare = lume(); mem.executemany("INSERT INTO candles_1m VALUES (?,?,?,?,?,?,?)", [r for rr in bare.values() for r in rr[:300]])
    con = G.baza(d); G.pas(con, mem, d, T0 + 300 * 60 + 5, prognoze={}); ruleaza(d, mem, bare, 300, 420, con)
    rr = con.execute("SELECT p.ts_bara, p.ts_scris, p.simbol, v.pret_intrare, n.pret_intrare, n.motiv FROM predictii p JOIN evaluari v ON v.id = p.id AND v.fel = 'taker' "
                     "JOIN evaluari n ON n.id = p.id AND n.fel = 'taker_dupa' WHERE v.executat = 1 AND n.executat = 1").fetchall()
    assert rr
    o = {(s_, r[1] // 1000): r[2] for s_, lst in bare.items() for r in lst}              # deschiderea fiecărei bare
    for ts, scris, sim, vechi, nou, motiv in rr:
        assert vechi == o[(sim, ts + 60)] and ts + 60 < scris                              # vechiul: prețul unei bare începute înainte de scriere
        assert nou == o[(sim, ts + 120)] and ts + 120 >= scris + G.LATENTA_S and "aproximare" in motiv
    for (pid, ts, scris, lim) in con.execute("SELECT p.id, p.ts_bara, p.ts_scris, n.pret_intrare FROM predictii p JOIN evaluari n ON n.id = p.id AND n.fel = 'maker_dupa' "
                                             "WHERE n.executat = 1").fetchall():
        assert lim == con.execute("SELECT pret_decizie FROM predictii WHERE id = ?", (pid,)).fetchone()[0]


if __name__ == "__main__":
    for nume, f in sorted(globals().items()):
        if nume.startswith("t0") and callable(f): f(); print("ok", nume)
    print("TOATE TESTELE AU TRECUT")
