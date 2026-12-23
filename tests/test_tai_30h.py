"""Regresie offline. Python 3.10+ fără dependențe. Citiți sursa din copia izolată."""
import ast
import math
from pathlib import Path
import sqlite3
import sys
import unittest


def citeste_sql(cale):
    arbore = ast.parse(cale.read_text(encoding="utf-8-sig"))
    func = next((f for f in arbore.body if getattr(f, "name", "") == "_emisii_ultima"), None)
    if func is None:
        raise ValueError("Lipsește _emisii_ultima. Aplică patch-ul numai pe copia de test.")
    selecturi = [n.value for n in ast.walk(func) if isinstance(n, ast.Constant)
                 and isinstance(n.value, str) and n.value.strip().upper().startswith("SELECT ")]
    if len(selecturi) != 1:
        raise ValueError("Verifică manual interogarea din noua versiune.")
    return selecturi[0]


class Regresie(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.addCleanup(self.c.close)
        self.c.execute("CREATE TABLE acad_prognoze(ts INTEGER,desk TEXT,analyst_id TEXT,model TEXT)")
        self.c.executemany("INSERT INTO acad_prognoze VALUES (?,?,?,?)", [
            (100, "C01", "C01-R10", "ctl"),
            (100, "C01", "C01-R10", "ctl-prev"),
            (100, "C01", "C01-R09", "ctl"),
            (100, "C01", "C01-R09", "comun-g1"),
            (100, "C01", "C01-R09", "comun-g1"),
            (100, "E01", "E01-R10", "ctl-prev"),
            (200, "C01", "C01-R10", "comun-g1")])
        self.c.execute("PRAGMA query_only=ON")

    def test_numarare(self):
        inainte = self.c.execute("SELECT COUNT(DISTINCT analyst_id) FROM acad_prognoze WHERE ts=? AND model != 'ctl'", (100,)).fetchone()[0]
        self.assertEqual(inainte, 3)
        self.assertEqual(sorted(self.c.execute(SQL,(100,))), [("C01",2,1),("E01",1,0)])
        self.assertEqual(list(self.c.execute(SQL,(200,))), [("C01",1,1)])
        self.assertEqual(list(self.c.execute(SQL,(300,))), [])

    def test_martor_suplimentar(self):
        self.assertEqual(sum(m for _,_,m in self.c.execute(SQL,(100,))), 1)

    def test_cotatii_sintetice(self):
        # Calcul independent. Cele două observații pot fi proaspete la +20 s.
        # Intrare la ask și ieșire la bid pentru LONG, invers pentru SHORT.
        for semn, ieșire, ulterior in [(1,100.30,100.20),(-1,99.70,99.80)]:
            net = lambda intrare: semn*(ieșire/intrare-1)*10000 - 2*(5+3)
            self.assertTrue(math.isclose(net(100),14,abs_tol=1e-8))
            self.assertLess(net(ulterior),0)
            self.assertGreater(net(200-ulterior),14)

    def test_calendar_independent(self):
        h = 3600000
        start = 1798070400000
        momente = [k for k in range(24) if ((start + k*h)//h - 1) % 5 == 4]
        self.assertEqual(momente,[1,6,11,16,21])


if __name__ == "__main__":
    RAD = Path(sys.argv.pop(1)) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]     # suita aplicației îl rulează fără argument
    SQL = citeste_sql(RAD / "pariuai" / "company" / "academy_read.py")
    unittest.main()
