"""Cele 12 teste independente ale prototipului registru21 (emitere, abținere, ceas, duplicate, modificări, lipsuri, maturitate),
portate pe registrul de producție M21, plus revizia distinctă și lipsa explicită."""
import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import registru_m21 as r  # noqa: E402

H = r.H


class Test(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:", isolation_level=None)
        r.init(self.c)
        self.t = 480000 * H
        self.cid = r.cohorta(self.c, {"sha_model": "m", "sha_cod": "c", "configuratie": {"x": 1}, "inghetat_la_ms": self.t - 100})
        self.x = dict(cohorta_id=self.cid, strategie="P", simbol="X", t=self.t, h=24, ultim_input=self.t, trasaturi={"a": .4}, pondere=-1.0,
                      now=lambda: self.t + 50)
        self.k = r.emite(self.c, **self.x)
        self.c.execute("INSERT INTO inst21 VALUES (?,?,?,?,?,?,?,?,?,?)", (self.t + 100, "X", 99.9, 100.1, 1, 1, 100, 0, "t", None))
        self.c.execute("INSERT INTO inst21 VALUES (?,?,?,?,?,?,?,?,?,?)", (self.t + 100 + 24 * H, "X", 98.9, 99.1, 1, 1, 99, 0, "t", None))
        self.fin = lambda s, a, b: [0.0] * 24
        self.later = lambda: self.t + 25 * H

    def out(self, k):
        import json
        row = self.c.execute("SELECT payload FROM out21 WHERE k = ?", (k,)).fetchone()
        return None if row is None else json.loads(row[0])

    def test_side(self):
        r.maturizeaza(self.c, self.fin, now=self.later)
        o = self.out(self.k)
        self.assertAlmostEqual(o["net_pb"], o["S_pb"])
        self.assertGreater(o["S_pb"], 0)

    def test_zero(self):
        k = r.emite(self.c, **{**self.x, "strategie": "Z", "pondere": 0.0})
        r.maturizeaza(self.c, self.fin, now=self.later)
        self.assertEqual(self.out(k)["net_pb"], 0.0)

    def test_late(self):
        with self.assertRaises(r.Ratat):
            r.emite(self.c, **{**self.x, "strategie": "L", "now": self.later})

    def test_freeze(self):
        cid = r.cohorta(self.c, {"sha_model": "m", "sha_cod": "c", "configuratie": {"x": 1}, "inghetat_la_ms": self.t + 1})
        with self.assertRaises(ValueError):
            r.emite(self.c, **{**self.x, "cohorta_id": cid})

    def test_future(self):
        with self.assertRaises(ValueError):
            r.emite(self.c, **{**self.x, "strategie": "F", "ultim_input": self.t + 51})

    def test_repeat(self):
        self.assertEqual(self.k, r.emite(self.c, **{**self.x, "now": lambda: self.t + 55}))
        r.maturizeaza(self.c, self.fin, now=self.later)
        a = self.out(self.k)
        r.maturizeaza(self.c, self.fin, now=self.later)
        self.assertEqual(a, self.out(self.k))

    def test_changed(self):
        with self.assertRaises(ValueError):
            r.emite(self.c, **{**self.x, "pondere": 1.0})

    def test_label(self):
        r.maturizeaza(self.c, self.fin, now=self.later)
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.execute("UPDATE out21 SET payload = 'x'")

    def test_write(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.c.execute("DELETE FROM pred21")

    def test_clock(self):
        st = r.maturizeaza(self.c, self.fin, now=lambda: self.t + 24 * H)
        self.assertIsNone(self.out(self.k))
        self.assertGreaterEqual(st["in_asteptare"], 1)

    def test_missing(self):
        k = r.emite(self.c, **{**self.x, "simbol": "Y"})                 # fără cotații pentru Y
        r.maturizeaza(self.c, self.fin, now=self.later)
        self.assertIsNone(self.out(k))
        self.assertEqual(r._exec(self.c, k, "intrare")["stare"], "lipsă cotație")

    def test_nan(self):
        with self.assertRaises(ValueError):
            r.emite(self.c, **{**self.x, "strategie": "N", "pondere": float("nan")})

    def test_finantare_lipsa(self):
        st = r.maturizeaza(self.c, lambda s, a, b: None, now=self.later)
        self.assertIsNone(self.out(self.k))
        self.assertEqual(st["lipsa_finantare"], 1)

    def test_revizie(self):
        r.maturizeaza(self.c, self.fin, now=self.later)
        a = self.out(self.k)
        r.revizuieste(self.c, self.k, {"net_pb": 1.0}, "finanțare corectată de furnizor")
        self.assertEqual(a, self.out(self.k))
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM rev21").fetchone()[0], 1)

    def test_lipsa_explicita(self):
        k = r.lipsa(self.c, cohorta_id=self.cid, strategie="P", simbol="W", t=self.t, h=24, motiv="ratată")
        self.assertIsNotNone(self.c.execute("SELECT 1 FROM lipsa21 WHERE k = ?", (k,)).fetchone())
        self.assertIsNone(self.c.execute("SELECT 1 FROM pred21 WHERE k = ?", (k,)).fetchone())
        self.assertEqual(r.lipsa(self.c, cohorta_id=self.cid, strategie="P", simbol="X", t=self.t, h=24, motiv="x"), self.k)
        self.assertIsNone(self.c.execute("SELECT 1 FROM lipsa21 WHERE k = ?", (self.k,)).fetchone())


if __name__ == "__main__":
    res = unittest.main(exit=False).result
    print("REZULTAT:", "TOATE OK" if res.wasSuccessful() else "EȘECURI")
    sys.exit(0 if res.wasSuccessful() else 1)
