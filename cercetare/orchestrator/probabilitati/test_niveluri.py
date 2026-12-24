"""python3 test_niveluri.py  (sau pytest). Numai biblioteca standard."""
import math, random, time, unittest
from niveluri import niveluri, ZI_MS

def serie(n=200, vol=.04, seed=1, v=5e6):
    g = random.Random(seed); p, r = 100.0, []
    for i in range(n):
        pas = [g.gauss(0, vol / 24**.5) for _ in range(24)]; o, x, hi, lo = p, p, p, p
        for d in pas: x *= math.exp(d); hi, lo = max(hi, x), min(lo, x)
        r.append((1_700_006_400_000 + i * ZI_MS, o, hi, lo, x, v)); p = x
    return r

class T(unittest.TestCase):
    def test_probabilitati_coerente(self):
        q = niveluri(serie()); self.assertTrue(q["ok"])
        for et in ("1z", "7z"):
            for k in ("prob_sus", "prob_jos"):
                v = [q[k][et][f"{x}vol"]["p"] for x in ("0.5", "1", "1.5", "2")]
                self.assertTrue(all(0 <= b <= a <= 1 for a, b in zip(v, v[1:])))
            for d in q["care_intai"][et].values(): self.assertAlmostEqual(sum(d.values()), 1, places=6)
            i = q["interval80_" + et]; S = q["pret_referinta"]
            self.assertTrue(i["minim"][0] < i["minim"][1] <= S <= i["maxim"][0] < i["maxim"][1])
    def test_7z_mai_probabil_ca_1z_la_procent_fix(self):
        q = niveluri(serie()); self.assertGreater(q["prob_sus"]["7z"]["+10%"]["p"], q["prob_sus"]["1z"]["+10%"]["p"])
    def test_volatilitate_mai_mare(self):
        a, b = niveluri(serie(vol=.02)), niveluri(serie(vol=.06)); self.assertGreater(b["prob_jos"]["1z"]["-5%"]["p"], a["prob_jos"]["1z"]["-5%"]["p"])
    def test_scara_pretului_nu_conteaza(self):
        r = serie(); m = [(t, *(x * 1e-6 for x in (o, h, l, c)), v) for t, o, h, l, c, v in r]
        self.assertAlmostEqual(niveluri(r)["prob_sus"]["7z"]["1vol"]["p"], niveluri(m)["prob_sus"]["7z"]["1vol"]["p"], places=9)
    def test_bara_neinchisa_lasata(self):
        r = serie(); self.assertEqual(niveluri(r, acum_ms=r[-1][0] + 1000), niveluri(r[:-1]))
    def test_refuzuri(self):
        self.assertFalse(niveluri(serie(40))["ok"]); r = serie(); del r[180]; self.assertFalse(niveluri(r)["ok"])
        self.assertFalse(niveluri(serie(vol=.0005))["ok"])
        with self.assertRaises(ValueError): niveluri(serie()[::-1])
    def test_directie_fara_avantaj(self):
        q = niveluri(serie()); self.assertEqual(q["directie"], "fara avantaj dovedit"); self.assertEqual(q["p_sus_1z"], niveluri(serie(seed=9))["p_sus_1z"])
    def test_sub_5_ms(self):
        r = serie(400); niveluri(r); t = time.perf_counter()
        for _ in range(200): niveluri(r)
        ms = (time.perf_counter() - t) * 5; print(f"\n{ms:.2f} ms pe piata"); self.assertLess(ms, 5)

if __name__ == "__main__": unittest.main()
