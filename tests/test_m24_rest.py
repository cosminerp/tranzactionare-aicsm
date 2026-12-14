"""M24 · restanțele M23 (A–D), registrul agenților, progresul și recepția. SQLite temporar, ceas artificial, fără rețea, fără bani."""
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_m24r_")
os.environ["PARIUAI_DATA"] = TMP
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import contabilitate, store, portofoliu_m15, experiment_scenarii  # noqa: E402
from pariuai import stop_m24, conturi_m24, compensare_m24, agenti_m24, progres_m24, sanatate_m24, invata_m24 as m  # noqa: E402
from pariuai.company import coordinator  # noqa: E402
from pariuai.store import Store  # noqa: E402
from pariuai.broker import PaperBroker  # noqa: E402

H = 3_600_000
T0 = 20525 * 24 * H


def baza(path):
    con = sqlite3.connect(path)
    for sql in (store.SCHEMA, portofoliu_m15.SCHEMA, *contabilitate.SCHEMA):
        con.executescript(sql)
    stop_m24.migreaza(con)
    return con


class TestStop(unittest.TestCase):
    def test_prag_inclusiv(self):
        f = stop_m24.clasifica_reintrare
        self.assertEqual(f(59_999, True, "stop-loss"), "dupa_stop")
        self.assertEqual(f(60_000, True, "stop-loss"), "dupa_stop")
        self.assertEqual(f(60_001, True, "stop-loss"), "peste_60s")
        self.assertEqual(f(1_000, False, "stop-loss"), "schimbare_sens")
        self.assertEqual(f(-5, True, "stop-loss"), "suprapunere_de_verificat")
        self.assertEqual(f(10, True, "timp expirat"), "dupa_expirare")
        self.assertEqual(f(None, True, None), "fara_precedent")

    def test_jurnal_idempotent_restart_si_lacune(self):
        d = tempfile.mkdtemp()
        st = Store(str(Path(d) / "a.db"))
        b = PaperBroker(st, 1000)
        b.open("AAA/USD:USD", 1, 1.0, 100.0, 95.0, 1, "x", 5.0)
        tid = b.positions["AAA/USD:USD"]["trade_id"]
        # mutare cu cotă absentă (ts_pret None) și eveniment dublat
        for _ in range(2):
            stop_m24.inregistreaza(st, "simulare", tid, "AAA/USD:USD", "mutare", stop_inainte=95.0, stop_dupa=97.0, motiv="urmărire",
                                   pret_observat=103.0, ts_pret=1234)
        st.conn.close()
        st2 = Store(str(Path(d) / "a.db"))                         # repornire: evenimentele rămân
        tr = stop_m24.traseu(st2.conn, tid)
        faze = [s["faza"] for s in tr["stopuri"]]
        self.assertEqual(faze, ["init", "mutare"])                 # dublura nu se scrie
        self.assertEqual(tr["stopuri"][1]["stop_inainte"], 95.0)
        self.assertTrue(any("decizia lipsește" in l or "fără intenție" in l for l in tr["lacune"]))
        # gol de preț la stop: declanșare fără execuție observată → interval incert numit explicit
        st2.conn.execute("UPDATE trades SET exit_ts = ?, exit = 90, reason = 'stop-loss' WHERE id = ?", (int(time.time() * 1000), tid))
        st2.conn.commit()
        tr = stop_m24.traseu(st2.conn, tid)
        self.assertTrue(any("ordinea intrabar" in l for l in tr["lacune"]))
        st2.conn.close()

    def test_comparatie_reintrari(self):
        con = baza(":memory:")
        rows = [(1, "A", "long", T0, T0 + H, "stop-loss"), (2, "A", "long", T0 + H + 60_000, T0 + 2 * H, "timp expirat"),
                (3, "A", "long", T0 + 2 * H + 60_001, T0 + 3 * H, "timp expirat"), (4, "A", "short", T0 + 3 * H + 10, T0 + 4 * H, "x")]
        for i, s, sd, te, tx, r in rows:
            con.execute("INSERT INTO trades (id, symbol, side, size, entry_ts, exit_ts, reason, mode) VALUES (?,?,?,?,?,?,?, 'simulare')",
                        (i, s, sd, 1, te, tx, r))
            for tip, v in (("pnl_realizat", -1.0 if i == 2 else 2.0), ("comision_intrare", -0.1), ("comision_iesire", -0.1)):
                con.execute("INSERT INTO jurnal_contabil (ts, mod, tip, trade_id, suma_usd) VALUES (?,?,?,?,?)", (tx, "simulare", tip, i, v))
        o = stop_m24.compara_reintrari(con, T0, T0 + 5 * H)["pe_categorie"]
        self.assertEqual(o["dupa_stop"]["n"], 1)
        self.assertAlmostEqual(o["dupa_stop"]["pierderi_evitate_usd"], 1.2)
        self.assertEqual(o["peste_60s"]["n"], 1)
        self.assertEqual(o["schimbare_sens"]["n"], 1)


class TestRoluri(unittest.TestCase):
    def test_R08_marime(self):
        a = [{"symbol": "X", "sens": 1, "w_cio": 0.05}]
        b = [{"symbol": "X", "sens": 1, "w_cio": 0.10}]
        self.assertEqual(coordinator.schimbare(a, b), 1)          # aceeași poziție, mărime diferită = schimbare
        self.assertEqual(coordinator.schimbare(a, [dict(a[0])]), 0)

    def test_registru_fara_zero_inventat(self):
        con = sqlite3.connect(":memory:")
        from pariuai.company import academy
        con.executescript(academy.SCHEMA)
        con.execute("INSERT INTO acad_roluri VALUES ('A-R04','A','R04','Cost','c',0)")
        con.execute("INSERT INTO acad_roluri VALUES ('A-R01','A','R01','Trend','t',0)")
        o = agenti_m24.construieste(con, {"roluri": {"agenti": {}}}, {"voci": {"trend": {"usd": None, "schimbari": 0}}})
        r = {x["agent"]: x for x in o["agenti"]}
        self.assertIsNone(r["A-R01"]["delta_usd_pre_cro"])
        self.assertIn("costul", r["A-R04"]["unde_se_opreste"])
        self.assertIsNone(r["voce:trend"]["delta_usd_coloana_m24"])
        self.assertTrue(r["voce:trend"]["motiv_fara_usd"])


class TestGeneratii(unittest.TestCase):
    def test_bani_candidat_si_abtinere(self):
        from pariuai.company import generatia
        con = sqlite3.connect(":memory:")
        con.executescript(generatia.SCHEMA)
        con.execute(experiment_scenarii.SCHEMA_SCENARII)
        con.execute("INSERT INTO gen_candidati (cand_id, familie, parinte, generatie, versiune_model, semnatura, stare, creat_la) "
                    "VALUES ('G9','directie','R1',9,'gen-9','s','activ_umbra',0)")
        for k, (sens, act, net_l, net_s) in enumerate(((1, "intra", 40.0, -60.0), (-1, "intra", 10.0, -30.0), (1, "abtinere", 99.0, 0.0))):
            t = T0 + k * H
            con.execute("INSERT INTO gen_emisii (cand_id, cheie, symbol, h, ts_bara, sens, actiune) VALUES ('G9', ?, 'A', 6, ?, ?, ?)", (str(k), t, sens, act))
            con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (t + 2 * H, "A", 6, 0, 0, 0, 0, net_l, net_s))
        r = {x["agent"]: x for x in agenti_m24.construieste(con, None, None)["agenti"]}["G9"]
        self.assertEqual(r["cazuri_comparabile"], 2)                    # abținerea nu intră în bani
        self.assertAlmostEqual(r["delta_usd_vs_numerar"], (40.0 - 30.0) * 500 / 1e4)


class FakeReg:
    def __init__(self, sold):
        self.s = sold

    def sold(self, mod):
        return (self.s, 1)


class FakeBroker:
    mode = "simulare"

    def __init__(self, cash, positions=None, sold=None):
        self.cash, self.positions, self.hedges = cash, positions or {}, {}
        self._s = sold if sold is not None else cash

    def _reg(self):
        return FakeReg(self._s)


class TestConturi(unittest.TestCase):
    def test_reconciliere_si_blocaj(self):
        d = tempfile.mkdtemp()
        con = baza(":memory:")
        z = T0
        conturi_m24.fotografie(FakeBroker(1000.0), {}, d, z)
        # în ziua 1: comision −0,5, realizat +3, finanțare −0,2; o poziție deschisă +1,5 la închidere
        for tip, v in (("comision_intrare", -0.5), ("pnl_realizat", 3.0), ("finantare", -0.2)):
            con.execute("INSERT INTO jurnal_contabil (ts, mod, tip, suma_usd) VALUES (?,?,?,?)", (z + H, "simulare", tip, v))
        conturi_m24.fotografie(FakeBroker(1002.3, {"P": {"side": 1, "size": 1, "entry": 10.0}}), {"P": 11.5}, d, z + 24 * H)
        r = conturi_m24.reconciliere_zilnica(con, d, z + 25 * H)
        zi = r["zile"][0]
        self.assertEqual(zi["verdict"], "reconciliat")
        self.assertAlmostEqual(zi["variatie_capital"], 3.8)
        self.assertAlmostEqual(zi["variatie_pozitii_deschise"], 1.5)
        self.assertAlmostEqual(zi["reziduu"], 0.0)
        # un flux neînregistrat (numerar fără rând în registru) → reziduu, verdict blocat; nimic ajustat
        conturi_m24.fotografie(FakeBroker(1003.3, {"P": {"side": 1, "size": 1, "entry": 10.0}}), {"P": 11.5}, d, z + 48 * H)
        r = conturi_m24.reconciliere_zilnica(con, d, z + 49 * H)
        self.assertEqual(r["zile"][1]["verdict"], "blocat")
        self.assertAlmostEqual(r["zile"][1]["reziduu"], 1.0)
        self.assertTrue(r["zile"][-1]["partiala"] or len(r["zile"]) == 2)

    def test_abatere_constanta_si_ora_reala(self):
        d = tempfile.mkdtemp()
        con = baza(":memory:")
        z = T0
        # numerarul e cu 1,05 sub registru tot timpul (abatere moștenită); fotografia se face la :00:40, nu la :00
        conturi_m24.fotografie(FakeBroker(1000.0, sold=1001.05), {}, d, z + 40_000)
        con.execute("INSERT INTO jurnal_contabil (ts, mod, tip, suma_usd) VALUES (?,?,?,?)", (z + 20_000, "simulare", "comision_intrare", -0.3))
        con.execute("INSERT INTO jurnal_contabil (ts, mod, tip, suma_usd) VALUES (?,?,?,?)", (z + 24 * H + 20_000, "simulare", "comision_intrare", -0.2))
        conturi_m24.fotografie(FakeBroker(999.8, sold=1000.85), {}, d, z + 24 * H + 40_000)
        r = conturi_m24.reconciliere_zilnica(con, d, z + 25 * H)["zile"][0]
        self.assertEqual(r["verdict"], "reconciliat", r)
        self.assertAlmostEqual(r["comisioane"], -0.2)
        self.assertAlmostEqual(r["registru_vs_numerar_sfarsit"], -1.05)

    def test_componente_identitate(self):
        con = baza(":memory:")
        bara = T0
        for s, base in (("A", 100.0), ("B", 50.0), ("C", 20.0)):
            for k in range(-2, 12):
                con.execute("INSERT INTO candles (symbol, ts, o, h, l, c, v) VALUES (?,?,?,?,?,?,?)", (s, bara + k * H, base, base, base, base * (1 + 0.01 * k), 1))
        te, tx = bara + H + 300_000, bara + 8 * H
        con.execute("INSERT INTO trades (id, symbol, side, size, entry_ts, entry, exit_ts, exit, mode) VALUES (1,'A','long',1,?,101.2,?,107.9,'simulare')", (te, tx))
        con.execute("INSERT INTO m15_intentii (cheie, trade_id, stare, bara_ts, notional, risc_usd) VALUES ('k',1,'executat',?,100,1)", (bara,))
        con.execute("INSERT INTO executii (ts, mod, trade_id, faza, sens, cantitate, pret_ref, mijloc, pret_executie) VALUES (?,?,1,'intrare',1,1,101,101.1,101.2)", (te, "simulare"))
        con.execute("INSERT INTO executii (ts, mod, trade_id, faza, sens, cantitate, pret_ref, mijloc, pret_executie) VALUES (?,?,1,'iesire',-1,1,108,108.0,107.9)", (tx, "simulare"))
        o = conturi_m24.componente_episoade(con, T0, T0 + 10 * H)
        self.assertEqual(o["episoade"], 1, o)
        zi = next(iter(o["zile"].values()))
        suma = sum(zi[k] for k in ("piata", "selectie", "moment_intrare", "durata", "executie", "interactiuni"))
        self.assertAlmostEqual(suma, zi["brut_executie"], places=6)
        self.assertAlmostEqual(zi["brut_executie"], 107.9 - 101.2, places=6)


class TestCompensare(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.db = Path(self.d) / "m.db"
        self.con = baza(str(self.db))
        self.n = 0

    def pereche(self, motiv="timp expirat", q2=1.0, side2="long", gol=10_000, e=5.0, bara2=1, cotatie=True):
        i = self.n * 10 + 1
        self.n += 1
        tx = T0 + 6 * H + self.n * 24 * H
        self.con.execute("INSERT INTO trades (id, symbol, side, size, entry_ts, entry, stop, exit_ts, exit, reason, mode) VALUES "
                         "(?, 'A', 'long', 1.0, ?, 100, 95, ?, 101, ?, 'simulare')", (i, tx - 6 * H, tx, motiv))
        self.con.execute("INSERT INTO trades (id, symbol, side, size, entry_ts, entry, stop, mode) VALUES (?, 'A', ?, ?, ?, 101.2, 97, 'simulare')",
                         (i + 1, side2, q2, tx + gol))
        self.con.execute("INSERT INTO m15_intentii (cheie, trade_id, stare, bara_ts, tip, risc_usd) VALUES (?, ?, 'executat', 0, 'avantaj', 1)", (f"v{i}", i))
        self.con.execute("INSERT INTO m15_intentii (cheie, trade_id, stare, bara_ts, tip, risc_usd) VALUES (?, ?, 'executat', ?, 'avantaj', 1)", (f"n{i}", i + 1, bara2))
        self.con.execute("CREATE TABLE IF NOT EXISTS executii_cotatie (ts INTEGER, mod TEXT, trade_id INTEGER, faza TEXT, simbol TEXT, "
                         "ts_cotatie INTEGER, bid REAL, ask REAL, cantitate REAL, pret_executie REAL)")
        if cotatie:
            q = tx if gol <= 120_000 else None
            self.con.execute("INSERT INTO executii_cotatie VALUES (?,?,?,?,?,?,?,?,?,?)", (tx, "simulare", i, "iesire", "A", tx, 101, 101.1, 1, 101))
            self.con.execute("INSERT INTO executii_cotatie VALUES (?,?,?,?,?,?,?,?,?,?)", (tx + gol, "simulare", i + 1, "intrare", "A",
                                                                                          tx if q else tx + gol, 101, 101.1, q2, 101.2))
        self.con.execute("INSERT INTO m23_enet (cheie, trade_id, e_net) VALUES (?, ?, ?)", (f"n{i}", i + 1, e))
        self.con.execute("INSERT INTO executii (ts, mod, trade_id, faza, sens, cantitate, mijloc, pret_executie, cost_usd) VALUES (?,?,?,'iesire',-1,1,101.05,101,0.05)",
                         (tx, "simulare", i))
        self.con.execute("INSERT INTO executii (ts, mod, trade_id, faza, sens, cantitate, mijloc, pret_executie, cost_usd) VALUES (?,?,?,'intrare',1,?,101.1,101.2,0.1)",
                         (tx + gol, "simulare", i + 1, q2))
        self.con.execute("INSERT INTO jurnal_contabil (ts, mod, tip, trade_id, suma_usd) VALUES (?,?,?,?,?)", (tx, "simulare", "comision_iesire", i, -0.05))
        self.con.execute("INSERT INTO jurnal_contabil (ts, mod, tip, trade_id, suma_usd) VALUES (?,?,?,?,?)", (tx + gol, "simulare", "comision_intrare", i + 1, -0.05 * q2))
        self.con.commit()
        return i

    def rez(self):
        (Path(self.d) / "specificatii.json").write_text(json.dumps({"A": {"pas_cantitate": 0.001}}), encoding="utf-8")
        r = compensare_m24.actualizeaza(self.db, self.d)
        with closing(sqlite3.connect(Path(self.d) / "compensare.db")) as w:
            return r, {a: (b, c, e) for a, b, c, e in w.execute("SELECT vechi, actiune, comun, economie_cost FROM pereche")}

    def test_cazuri(self):
        a = self.pereche()                                  # cantitate identică
        b = self.pereche(q2=1.5)                            # creștere
        c = self.pereche(q2=0.5)                            # reducere
        d_ = self.pereche(side2="short")                    # reversare
        e = self.pereche(motiv="stop-loss")                 # stop: protecția are prioritate
        f = self.pereche(gol=200_000)                       # cotație veche
        g = self.pereche(bara2=0)                           # fără informație nouă
        h = self.pereche(cotatie=False)                     # fără identificatorul cotației: economie nerecunoscută
        r, x = self.rez()
        self.assertEqual(x[h][0], "necunoscut")
        self.assertEqual(x[a][0], "diferenta")
        self.assertAlmostEqual(x[a][1], 1.0)
        from pariuai.broker import FEE_RATE
        self.assertAlmostEqual(x[a][2], 0.05 + 0.1 + float(FEE_RATE) * (101 + 101.2), places=9)   # comisionul ACESTOR execuții
        self.assertEqual((x[b][0], round(x[b][1], 9)), ("diferenta", 1.0))
        self.assertEqual((x[c][0], round(x[c][1], 9)), ("diferenta", 0.5))
        for k in (d_, e, f, g):
            self.assertEqual(x[k][0], "fara_compensare", k)
        n0 = len(x)
        r2, x2 = self.rez()                                 # repornire / eveniment dublat: nimic scris de două ori
        self.assertEqual(len(x2), n0)
        self.assertEqual(r2["evaluate_noi"], 0)


class TestVoci(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT / "tests"))
        import test_m24_6h as t6
        self.t6 = t6
        self.tmp = tempfile.mkdtemp()
        self.path = Path(self.tmp) / "motor.db"
        t6.db_test(self.path)

    def test_voce_cu_pondere_zero_si_identica(self):
        # „istoric” = copia exactă a lui „trend”; „kronos” lipsește (pondere zero / tăcere)
        with closing(sqlite3.connect(self.path)) as c:
            c.execute("UPDATE lab_scenarii_decizie SET istoric = trend")
            c.commit()
        T = self.t6.T
        for i in range(4):
            m.ciclu(self.path, Path(self.tmp) / "m24", lambda i=i: T + 10 * 60000 + i * m.PAS)
        x = m.raport(Path(self.tmp) / "m24", T + 18 * H + 10 * 60000)
        self.assertIsNone(x["voci"]["kronos"]["usd"])        # fără date: necunoscut, nu zero
        self.assertIn("usd_total", x["voci"]["trend"])         # efectul total (cu căile derivate) separat de coloană
        self.assertIsNotNone(x["refuz_aleator"])

    def test_receptie_dupa_decizie(self):
        T = self.t6.T
        d = Path(self.tmp) / "m24b"
        m.ciclu(self.path, d, lambda: T + 10 * 60000)
        with closing(sqlite3.connect(d / (m.VERS + ".db"))) as w:
            a = w.execute("SELECT sha FROM sloturi WHERE t = ?", (T,)).fetchone()[0]
        with closing(sqlite3.connect(self.path)) as c:                # o știre / un semnal sosit după decizie
            c.execute("UPDATE lab_scenarii_decizie SET stiri = 0.9 WHERE ts = ?", (T - H,))
            c.commit()
        m.ciclu(self.path, d, lambda: T + 30 * 60000)
        with closing(sqlite3.connect(d / (m.VERS + ".db"))) as w:
            b = w.execute("SELECT sha FROM sloturi WHERE t = ?", (T,)).fetchone()[0]
        self.assertEqual(a, b)                                   # predicția emisă nu se reconstruiește după termen


class TestExperiment(unittest.TestCase):
    def test_rezultat_sters_nu_schimba_deciziile_emise(self):
        sys.path.insert(0, str(ROOT / "instrumente" / "m23"))
        import experiment_refuz23 as ex
        rng = np.random.default_rng(1)
        t = pd.date_range("2026-09-01", periods=120, freq="6h", tz="UTC")
        d = pd.DataFrame({"t": np.repeat(t, 2), "sens": np.tile([1, -1], 120)})
        for f in ex.FEATS:
            d[f] = rng.normal(size=len(d))
        d["net"] = rng.normal(size=len(d))
        r1, i1 = ex.model_b(d, intoarce_incalzire=True)
        k = 100
        d2 = d.copy()
        d2.loc[k, "net"] = np.nan                                 # rezultat șters
        r2, i2 = ex.model_b(d2, intoarce_incalzire=True)
        tk = d.loc[k, "t"] + pd.Timedelta(hours=6)
        dec = (d["t"] <= tk).to_numpy()                            # decizii emise înainte ca rezultatul să fie cunoscut
        self.assertTrue(np.array_equal(r1[dec], r2[dec]))
        self.assertTrue(i1[:60].all())                            # încălzirea e marcată, nu tratată ca acceptare


class TestProgresReceptie(unittest.TestCase):
    def test_ipoteza_o_data_si_poarta(self):
        d = tempfile.mkdtemp()
        a = progres_m24.inregistreaza_ipoteza(d)
        b = progres_m24.inregistreaza_ipoteza(d)
        self.assertEqual(a, b)
        c = progres_m24.curba({"generatii": [], "politica": "m24-r1"})
        self.assertEqual(c["verdict"], "nedovedit")
        self.assertFalse(c["poarta"]["90_zile"])

    def test_ora_romania(self):
        self.assertEqual(sanatate_m24.ora_romania(1797206400000), "02:00 EET")          # 14.12 00:00 UTC
        self.assertTrue(sanatate_m24.ora_romania(1784000000000).endswith("EEST"))      # iulie

    def test_verificare_cod2_fara_date(self):
        r = sanatate_m24.verifica(tempfile.mkdtemp())
        self.assertEqual(r["cod"], 2)
        self.assertIn("fără repornire", r["urmatoarea_actiune"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
