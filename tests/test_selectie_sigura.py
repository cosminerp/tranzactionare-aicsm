"""Regresii de învățare și execuție. Doar date sintetice locale, fără motor, cont sau acces de rețea."""
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[k] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from pariuai import cercetare_istorica as C, model_m26 as M, raport_m26 as R, selectie_istorica as S
from pariuai.company import influenta as I
from pariuai.portofoliu_spot import PortofoliuSpot
from pariuai import generatii_m26 as G


class Cercetare(unittest.TestCase):
    def test_selectie(self):
        def probe(h, avantaj, stres, zile=7):
            return [("m26", h, h, str(i), avantaj + 0.0001 * i, 0.02, 10, 4, 10, stres, 3) for i in range(zile)]
        rows = probe("bun", 0.01, 1) + probe("pierde", 0.01, -1) + probe("putine", 0.01, 1, 4)
        c = {r["cfg_hash"]: r for r in S.clasifica(rows + rows)}
        self.assertEqual(c["bun"]["zile"], 7)
        self.assertEqual(c["bun"]["factor"], 2)
        self.assertEqual(c["pierde"]["factor"], 1)
        self.assertEqual(c["putine"]["factor"], 1)
        self.assertLessEqual(c["bun"]["p"], c["bun"]["p_holm"])
        self.assertEqual(S.clasifica(probe("rau", -0.02, 5))[0]["factor"], 0.5)

    def test_piete_si_termen(self):
        with tempfile.TemporaryDirectory() as d:
            rad = Path(d)
            rez = {"calculat_la": 100, "cod": C._sha_cod(), "configuratii": [
                {"mutatie": "a", "factor": f, "set_piete": s} for f, s in [(2, "m26"), (0.5, "m26_spot")]]}
            (rad / "rezumat.json").write_text(json.dumps(rez), encoding="utf-8")
            self.assertEqual(C.prioritati(rad, "m26_spot", 100), {"a": 0.5})
            self.assertEqual(C.prioritati(rad, "m26", 100), {"a": 2})
            self.assertEqual(C.prioritati(rad, "m26", 99), {})
            with patch.object(C, "_sha_cod", return_value="altul"):
                self.assertEqual(C.prioritati(rad), {})

    def test_spot_nu_vinde_in_lipsa(self):
        out = np.zeros((2, len(M.IESIRI)))
        out[:, M.IE["q50"]] = [-600, 170]
        out[:, M.IE["net_short"]] = [582, -188]
        out[:, M.IE["p_jos_mare"]] = [0.8, 0.1]
        mv, sp = np.array([-300., 200.]), np.full(2, 2.)
        self.assertEqual(S.economic(out, mv, sp, True), (32., -52., 1))
        self.assertEqual(S.economic(out, mv, sp, False), (282., 273., 1))

    def test_generatii_spot_exclud_short_si_istoricul_vechi(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "m26_spot").mkdir()
            g = G.Generatii(Path(d) / "m26_spot")
            w = G._db(g.dosar)
            try:
                w.execute("INSERT INTO scor(cand_id,minut,n,brier,net_est,n_alese) VALUES ('campion',1,1,1,999,1)")
                out = np.zeros((2, len(M.IESIRI)))
                out[:, M.IE["q50"]] = [-500., 200.]
                F = np.ones((2, len(M.TRASATURI)))
                r = dict(minut=3600, lab=np.array([[-400., 0.], [250., 2.]]), calitate=np.ones(2),
                         F=F, out=out, alegere=np.array([-1, 1]))
                with patch.object(G, "_citeste", return_value=[r]):
                    g.noteaza(w, 10800)
                c = g.raport()["candidati"][0]
                self.assertEqual((c["alegeri"], c["net_estimat_pb"]), (1, 83.))
                self.assertEqual(w.execute("SELECT net_est FROM scor WHERE minut = 1").fetchone()[0], 999)
            finally:
                w.close()

    def test_limita_rezerva_si_lot_partajat(self):
        lot = C._LotZi(Path("m26"), "2026-01-01")
        tr = (np.ones((200, len(M.TRASATURI))), np.arange(200), np.full(200, 50.))
        with patch.object(lot.g, "_date_antrenare", return_value=tr) as citiri, \
                patch.object(G, "_citeste", return_value=[]) as test, patch.object(M, "antreneaza_lot", return_value={}):
            lot.baza(M.config_baza())
            self.assertEqual(test.call_args.kwargs["limita"], lot.d0 + 86400 - 1)
            lot.antrenare(dict(M.config_baza(), l2=3))
            self.assertEqual(citiri.call_count, 1)
            lot.antrenare(dict(M.config_baza(), memorie="scurta"))
            self.assertEqual(citiri.call_count, 2)
        with patch("pariuai.autopsie_m26.motive_reale", side_effect=AssertionError("viitor")) as motive:
            C.experimente(Path("m26"))
            motive.assert_not_called()

    def test_eroare_partajata(self):
        lot = C._LotZi(Path("m26"), "2026-01-01")
        def eroare():
            raise ValueError("partiție defectă")
        with ThreadPoolExecutor(4) as pool:
            futures = [pool.submit(lot.o_data, "baza", eroare) for _ in range(4)]
            for f in futures:
                with self.assertRaisesRegex(ValueError, "partiție"):
                    f.result(timeout=2)

    def test_limita_fire_si_expirare(self):
        d = C.Dozator(Path("."), 20, maxim=2, citeste=lambda: (0.1, 2, time.time() + 100))
        self.assertEqual(d.limita, 2)
        d.limita = 1
        self.assertEqual(d.decide(), 1)
        self.assertEqual(d.ruleaza([1, 2], lambda x: {}, lambda *a: None, time.time() - 1), 0)

    def test_online_identic_cu_pasi_individuali(self):
        r = np.random.default_rng(16)
        F = r.normal(size=(80, len(M.TRASATURI)))
        F[::3, 5] = np.nan
        y = 55 * F[:, 0]
        y[::7] = np.nan
        p = np.full(80, 50.)
        a, b = M.model_nou(M.config_baza()), M.model_nou(M.config_baza())
        M.actualizeaza(a, F, y, p)
        for i in range(len(F)):
            M.actualizeaza(b, F[i:i + 1], y[i:i + 1], p[i:i + 1])
        self.assertEqual(a, b)
        self.assertTrue(M.sanatos(a))


class Finante(unittest.TestCase):
    def test_finantare(self):
        rows = []
        for zi in range(90):
            for i in range(7):
                rows.append((f"{zi}-{i}", 0, zi * C.ZI, 1, 10., -11., 10., 2.,
                             "anunțată" if i == 2 else "orară decontată", "{}", "complet"))
        with patch("pariuai.registru_m26.randuri", return_value=rows):
            v = R.economic(Path("."))
        self.assertEqual(v["pozitii_long"], 630)
        self.assertEqual(v["ore_provizorii"], 90)
        self.assertEqual(v["pozitii_evaluabile"], 0)
        self.assertEqual(v["verdict"], "nedovedit")

    def test_stres_si_dispersie(self):
        z = {i: dict(model=10. + i % 3, cost=30., selectie=-20., refuz=-10.) for i in range(90)}
        r = R.evalueaza(z)
        self.assertTrue(all(c["p_holm"] < 0.05 for c in r["comparatii"].values()))
        self.assertLess(r["cost_plus_50"]["net_model_pb"], 0)
        self.assertEqual(r["verdict"], "avantaj nedovedit")
        for d in z.values():
            d["cost"] = 1.
        self.assertIn("confirmat", R.evalueaza(z)["verdict"])
        for d in z.values():
            d["model"] = 10.
        self.assertIsNone(R.evalueaza(z)["comparatii"]["numerar"]["p"])

    def test_spot(self):
        with tempfile.TemporaryDirectory() as d:
            p = PortofoliuSpot(d)
            try:
                out = np.zeros((1, len(M.IESIRI)))
                out[0, M.IE["q50"]] = 500
                P = dict(out=out, calitate=[1])
                def tk(t, vol=100000):
                    return {"A": dict(bid=100., ask=100.1, ts_primit=t, vol24=vol)}
                self.assertEqual(p.decide(100, P, ["A"], tk(60))["alese"], 0)
                self.assertEqual(p.decide(200, P, ["A"], tk(200, 0))["alese"], 0)
                self.assertEqual(p.decide(300, P, ["A"], tk(300), acum=305)["alese"], 1)
                p.pas(308, tk(306))
                self.assertEqual(p.db.execute("SELECT stare FROM pozitii").fetchone()[0], "decis")
                p.pas(309, tk(309))
                self.assertEqual(p.pas(3910, tk(3908)), 0)
                self.assertEqual(p.pas(3911, tk(3911)), 1)
                self.assertLess(p.raport()["net_usd"], 0)
            finally:
                p.db.close()


    def test_pauza_doar_in_umbra(self):
        from pariuai.portofoliu_spot import VERSIUNE
        with tempfile.TemporaryDirectory() as d:
            p = PortofoliuSpot(d)
            try:
                E = 10 * C.ZI
                for i in range(20):
                    p.db.execute("INSERT INTO pozitii(simbol,decizie_ts,stare,iesire_ts,net_usd,versiune) "
                                 "VALUES (?,?, 'inchis', ?, -1, ?)", (str(i), i, E - (i // 4 + 1) * C.ZI, VERSIUNE))
                p.db.execute("INSERT INTO pozitii(stare,iesire_ts,net_usd,versiune) VALUES ('inchis',?,1000,?)", (E, VERSIUNE))
                out = np.zeros((1, len(M.IESIRI)))
                out[0, M.IE["q50"]] = 500
                P = dict(out=out, calitate=[1])
                tk = {"A": dict(bid=100., ask=100.1, vol24=100000)}
                self.assertEqual(p.decide(E, P, ["A"], tk)["alese"], 1)
                self.assertEqual(p.db.execute("SELECT inchise,net_7z,pauza FROM pauza_umbra").fetchone(), (20, -20., 1))
                p.pas(E + 3, tk)
                p.pas(E + 3604, tk)
                r = p.raport()["pauza_umbra"]
                self.assertEqual((r["perechi"], r["omise"], r["net_pauza_usd"]), (1, 1, 0.))
                self.assertLess(r["net_baza_usd"], 0)
                p.decide(E + C.ZI, P, ["A"], tk)
                self.assertEqual(p.db.execute("SELECT pauza FROM pauza_umbra WHERE decizie_ts=?", (E+C.ZI,)).fetchone()[0], 0)
            finally:
                p.db.close()


class Academie(unittest.TestCase):
    def test_voturi(self):
        cand = [({"pl": {"X": 0.9}}, 0.75), ({"pl": {"X": 0.7}}, 0.75)]
        self.assertAlmostEqual(I._amesteca({"pl": {"X": 0.1}}, {"R09": cand})["pl"]["X"], 0.8)

    def test_pondere_fara_dovezi_noi(self):
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.executescript(I.SCHEMA)
        def zi(j, prov="shadow_prospectiv"):
            t = j * I.ZI
            con.executemany("INSERT INTO inf_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
                (t, "C01", "-", "-", "baza", "CASH", "[]", prov, 0., 0, "complete", t),
                (t, "C01", "C01-R01", "nou", "cu", "LONG", "[1]", "shadow_prospectiv", 4. + j % 3, 1, "complete", t)])
        for j in range(1, 15):
            zi(j)
        zi(15, "replay")
        zi(55)
        self.assertEqual(len(I._pereche(con, acum=16 * I.ZI)), 14)
        I.examineaza(con, 16 * I.ZI)
        self.assertEqual(I._ponderi_active(con)[1], {"C01-R01|nou": 0.25})
        self.assertEqual(I.examineaza(con, 24 * I.ZI)["trec"], 0)
        self.assertEqual(I._ponderi_active(con)[1], {"C01-R01|nou": 0.25})
        for j in range(25, 32):
            zi(j)
        I.examineaza(con, 32 * I.ZI)
        self.assertEqual(I._ponderi_active(con)[1], {"C01-R01|nou": 0.5})


if __name__ == "__main__":
    unittest.main(verbosity=2)
