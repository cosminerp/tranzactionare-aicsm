"""Probe cu arhive locale fabricate. Nu accesează rețeaua sau datele utilizatorului."""
import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai.atelier import panou as PN
from pariuai.lectii.istoric import ORA, analiza


def ora(i):
    return (PN.INCEPUT + i) * ORA


class Istoric(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.date = Path(d.name)

    def arhiva(self, *serii, nume="atelier", start=0, fisier="baza_1.npz"):
        d = self.date / nume / "panou"
        d.mkdir(exist_ok=True, parents=True)
        n = len(serii)
        c = [np.asarray(s, float) for s in serii]
        v = [np.where(np.isfinite(s), 10., 0.) for s in c]
        PN.scrie(d / fisier, ["PF_XBTUSD", "PF_ETHUSD"][:n], ["monede"]*n,
                 [True, False][:n], [start]*n, c, c, c, v, [np.zeros(len(s)) for s in c],
                 {k: np.zeros((1, n)) for k in PN.ZILNICE})

    def registru(self, *randuri):
        d = self.date / "curajos"
        d.mkdir()
        with closing(sqlite3.connect(d / "curajos.db")) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE tranzactii(t INTEGER, piata TEXT, sens INTEGER, ce TEXT, cont TEXT)")
            db.executemany("INSERT INTO tranzactii VALUES(?,?,?,?,?)", randuri)
            db.commit()

    def test_fara_arhiva_sau_corupta(self):
        self.assertEqual(analiza(self.date, ora(100))["stare"], "asteapta")
        self.assertEqual(list(self.date.iterdir()), [])
        d = self.date / "geometrie" / "panou"
        d.mkdir(parents=True)
        (d / "baza_1.npz").write_bytes(b"defect")
        self.assertEqual(analiza(self.date, ora(100))["stare"], "indisponibil")
        self.arhiva([100, 100, 100, 90])
        self.assertIn("atelier", analiza(self.date, ora(100))["sursa"])

    def test_decalaj_timp_si_inchidere(self):
        self.arhiva([100, 101, 200, 190], start=7)
        self.assertEqual(analiza(self.date, ora(11)-1)["cazuri"], 0)
        a = analiza(self.date, ora(11))
        self.assertEqual(a["cazuri"], 1)
        self.assertEqual(a["pana_la"], ora(11))
        self.assertEqual(a["exemple"], [dict(piata="PF_XBTUSD", t=ora(9), pct=-5.,
                                              urma="registru indisponibil")])
        self.assertEqual(a["model"][3]["n"], 1)
        self.assertGreater(a["model"][3]["p_jos"], a["model"][3]["p_sus"])
        self.assertIsNone(a["brier"])
        json.dumps(a, allow_nan=False)
        self.arhiva([100, 101, 200, 190, 9000, 10, 0, np.nan, 6], start=7)
        self.assertEqual(a, analiza(self.date, ora(11)))

    def test_toti_contractele_si_golurile(self):
        self.arhiva([100, 100, 100, 100, np.nan, 100, 100, 100, 90], [90, 90, 90, 120])
        self.arhiva([90, 90, 90, 120], fisier="activ_1.npz")
        a = analiza(self.date, ora(10))
        self.assertEqual((a["piete"], a["piete_total"], a["cazuri"]), (2, 2, 3))
        self.assertEqual(a["ferestre_excluse"], 4)
        self.assertEqual(a["model"][2]["n"], 3)
        for k in ("p_jos", "p_plat", "p_sus"):
            self.assertAlmostEqual(a["model"][2][k], 1/3, places=6)
        self.assertEqual(len(a["exemple"]), 2)
        b = analiza(self.date, ora(200))
        self.assertEqual(b["exemple"], [])
        self.assertEqual(b["model"], a["model"])

    def test_fara_anticipare_nici_intre_piete(self):
        # La t=5 cunoaștem strict înaintea orei numai etichetele de la t=2.
        # Cele două piețe au avut atunci creșteri. Urmează două scăderi.
        self.arhiva([10, 11, 12, 13, 14, 15, 14], [10, 11, 12, 13, 14, 15, 13])
        a = analiza(self.date, ora(7))
        self.assertEqual((a["cazuri"], a["probe"]), (8, 2))
        self.assertAlmostEqual(a["brier_martor"], .8**2 + .2**2 + .6**2)
        self.assertAlmostEqual(a["brier"], (1-4/22)**2 + (4/22)**2 + (14/22)**2)
        self.assertIsNone(analiza(self.date, ora(6))["brier"])

    def test_registre_si_arhives_citite_fara_scriere(self):
        self.arhiva([100, 100, 100, 120, 110, 150, 100])
        self.registru((ora(2)*1000, "PF_XBTUSD", 1, "deschide", "curajos"),
                      (ora(4)*1000-1, "PF_XBTUSD", 1, "deschide", "curajos"),
                      (ora(4)*1000, "PF_XBTUSD", 1, "inchide", "curajos"),
                      (ora(5)*1000, "PF_XBTUSD", -1, "deschide", "umbra"),
                      (ora(20)*1000, "PF_XBTUSD", -1, "deschide", "curajos"))

        def continut():
            return {f: f.read_bytes() for f in self.date.rglob("*") if f.is_file()}

        initial = continut()
        a = analiza(self.date, ora(7))
        self.assertEqual(initial, continut())
        self.assertEqual(a["cazuri"], 4)
        self.assertEqual({e["t"]: e["urma"] for e in a["exemple"]},
                         {ora(3): "intrare în sens opus", ora(4): "fără intrare consemnată",
                          ora(5): "fără intrare consemnată"})

    def test_alege_arhiva_recenta_fara_dubluri(self):
        self.arhiva([100]*4, nume="geometrie")
        self.arhiva([100]*6)
        self.assertIn("geometrie", analiza(self.date, ora(4))["sursa"])
        a = analiza(self.date, ora(6))
        self.assertIn("atelier", a["sursa"])
        self.assertEqual(a["cazuri"], 3)


if __name__ == "__main__":
    unittest.main()
