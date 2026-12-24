"""Rulare:  python3 test_figuri.py"""
import random, sys, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import figuri as F

ZI = 86_400_000


def mers(n, sem, vol=0.04):
    r, p, out = random.Random(sem), 100.0, []
    for i in range(n):
        o = p
        pasi = [o]
        for _ in range(8):
            pasi.append(pasi[-1] * (1 + r.gauss(0, vol / 3)))
        p = pasi[-1]
        out.append([i * ZI, o, max(pasi), min(pasi), p])
    return out


def din_puncte(puncte, latime=0.4):
    """Bare care merg drept între punctele (bară, preț)."""
    y = []
    for (x0, p0), (x1, p1) in zip(puncte, puncte[1:]):
        y += [p0 + (p1 - p0) * k / (x1 - x0) for k in range(x1 - x0)]
    y.append(puncte[-1][1])
    return [[i * ZI, (y[i - 1] if i else y[0]), max(y[i], y[i - 1] if i else y[0]) + latime,
             min(y[i], y[i - 1] if i else y[0]) - latime, y[i]] for i in range(len(y))]


def intors(bare, s=300):
    return [[t, s - o, s - l, s - h, s - c] for t, o, h, l, c in bare]


W = din_puncte([(0, 120), (30, 122), (50, 100), (60, 110), (70, 100.3), (90, 122)])
CAP = din_puncte([(0, 125), (30, 126), (50, 105), (58, 112), (68, 97), (78, 112), (86, 105.3), (100, 125)])


class T(unittest.TestCase):
    def tip(self, bare, t):
        return [d for d in F.detecteaza(bare) if d["tip"] == t]

    def test_w_si_m(self):
        d = self.tip(W, "W")
        self.assertEqual(len(d), 1); d = d[0]
        self.assertEqual(d["sens"], "LONG")
        self.assertEqual([p[0] // ZI for p in d["puncte"][:3]], [50, 60, 70])
        i = d["ts_confirmare"] // ZI
        self.assertGreater(W[i][4], d["nivel"]); self.assertLessEqual(W[i - 1][4], d["nivel"])
        m = self.tip(intors(W), "M")
        self.assertEqual([x["ts_confirmare"] for x in m], [d["ts_confirmare"]]); self.assertEqual(m[0]["sens"], "SHORT")

    def test_cap_umeri(self):
        self.assertEqual(len(self.tip(CAP, "cap_umeri_inversat")), 1)
        self.assertEqual(len(self.tip(intors(CAP), "cap_umeri")), 1)

    def test_coada(self):
        b = din_puncte([(0, 120), (40, 100)])
        b[-1] = [40 * ZI, 100.5, 101.0, 92.0, 100.8]
        self.assertEqual([d["ts_confirmare"] for d in self.tip(b, "coada_jos")], [40 * ZI])
        self.assertEqual(len(self.tip(intors(b), "coada_sus")), 1)

    def test_nivel(self):
        b = din_puncte([(0, 110), (20, 115), (30, 100), (40, 110), (50, 100.2), (60, 110), (72, 92)])
        r = self.tip(b, "rupere_suport")
        self.assertEqual(len(r), 1); self.assertAlmostEqual(r[0]["nivel"], 99.7, delta=0.5)
        self.assertEqual(len(self.tip(intors(b), "rupere_rezistenta")), 1)
        b = b[:67]; b[66] = [66 * ZI, 100.6, 104, 99.7, 103.5]
        self.assertEqual(len(self.tip(b, "respingere_suport")), 1)
        self.assertEqual(len(self.tip(intors(b), "respingere_rezistenta")), 1)

    def test_triunghi_si_trend(self):
        b = din_puncte([(0, 100), (20, 100), (30, 120), (40, 102), (50, 116), (60, 106), (66, 111), (75, 124)])
        self.assertEqual(len(self.tip(b, "triunghi_sus")), 1)
        self.assertEqual(len(self.tip(intors(b), "triunghi_jos")), 1)
        b = din_puncte([(0, 105), (20, 110), (30, 100), (45, 112), (55, 105), (68, 118), (85, 95)])
        self.assertEqual(len(self.tip(b, "rupere_trend_urcator")), 1)
        self.assertEqual(len(self.tip(intors(b), "rupere_trend_coborator")), 1)

    def test_fara_viitor(self):
        """Istoricul tăiat la bara t dă exact figurile confirmate până la t: nici mai puține, nici altele."""
        total, tipuri = 0, set()
        for sem in range(6):
            b = mers(420, sem); tot = F.detecteaza(b); total += len(tot); tipuri |= {d["tip"] for d in tot}
            for t in range(20, 420, 1 if sem < 2 else 7):
                self.assertEqual(F.detecteaza(b[:t]), [d for d in tot if d["ts_confirmare"] < t * ZI], (sem, t))
        self.assertGreater(total, 200); self.assertGreaterEqual(len(tipuri), 14)

    def test_viitor_schimbat(self):
        """Alt viitor după bara t nu schimbă trecutul."""
        for sem in range(6):
            b, x = mers(500, sem), mers(500, 100 + sem)
            f = b[300][4] / x[300][4]
            alt = b[:300] + [[t, *(v * f * 3 for v in r)] for t, *r in x[300:]]
            tine = lambda z: [d for d in F.detecteaza(z) if d["ts_confirmare"] < 300 * ZI]
            self.assertEqual(tine(b), tine(alt))

    def test_memorie_finita(self):
        """După MIN_BARE bare, începutul istoricului nu mai contează."""
        for sem in range(6):
            b = mers(900, sem); lim = (300 + F.MIN_BARE) * ZI
            cheie = lambda z: [(d["tip"], d["ts_confirmare"], d["puncte"]) for d in F.detecteaza(z) if d["ts_confirmare"] >= lim]
            self.assertEqual(cheie(b), cheie(b[300:]))

    def test_oglinda(self):
        per = {"W": "M", "coada_jos": "coada_sus", "respingere_suport": "respingere_rezistenta", "rupere_suport": "rupere_rezistenta",
               "respingere_trend_urcator": "respingere_trend_coborator", "rupere_trend_urcator": "rupere_trend_coborator",
               "triunghi_sus": "triunghi_jos", "cap_umeri_inversat": "cap_umeri"}
        per.update({v: k for k, v in per.items()})
        b = [[t, *(round(v * 1024) / 1024 for v in r)] for t, *r in mers(600, 3)]
        s1 = sorted((d["ts_confirmare"], per[d["tip"]]) for d in F.detecteaza(b))
        self.assertEqual(s1, sorted((d["ts_confirmare"], d["tip"]) for d in F.detecteaza(intors(b, 4096))))

    def test_intrari(self):
        self.assertEqual(F.detecteaza([]), []); self.assertEqual(F.detecteaza(W[:5]), [])
        self.assertEqual(F.detecteaza([[i * ZI, 1, 1, 1, 1] for i in range(300)]), [])
        dic = [dict(zip(("ts", "o", "h", "l", "c"), r)) for r in W]
        self.assertEqual(F.detecteaza(dic), F.detecteaza(W))
        self.assertEqual(F.detecteaza(W, acum_ms=W[-1][0] + 5), F.detecteaza(W[:-1]))
        self.assertEqual(F.detecteaza(W, acum_ms=W[-1][0] + ZI), F.detecteaza(W))

    def test_viteza(self):
        b = mers(500, 1); t = []
        for _ in range(15):
            a = time.perf_counter(); F.detecteaza(b); t.append(time.perf_counter() - a)
        ms = sorted(t)[7] * 1000
        print(f"viteză: {ms:.1f} ms la 500 de bare")
        self.assertLess(ms, 50)


if __name__ == "__main__":
    unittest.main()
