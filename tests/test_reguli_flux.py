"""Regulile în flux (ultima bară completă) ↔ redarea în lot: H1V (Nasdaq, Tipare §5), H1, R04, R07 — aceleași semnale, aceleași
distanțe; viitorul adăugat nu schimbă trecutul; o bară lipsă / scurtarea istoricului sub încălzire nu produce semnal."""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import reguli_flux as RF  # noqa: E402
from pariuai import scalp_reguli as R  # noqa: E402


def serie(n=900, samanta=3, pas=3600):
    rnd = random.Random(samanta); p = 100.0; ts, o, h, l, c, v = [], [], [], [], [], []
    for i in range(n):
        r = rnd.gauss(0, 0.006) + (0.03 if i % 211 == 150 else -0.03 if i % 173 == 120 else 0.0)        # câteva ieșiri bruște din interval
        q = p * (1 + r); hh = max(p, q) * (1 + abs(rnd.gauss(0, 0.002))); ll = min(p, q) * (1 - abs(rnd.gauss(0, 0.002)))
        ts.append(i * pas); o.append(p); h.append(hh); l.append(ll); c.append(q); v.append(rnd.uniform(1, 2) * (3.0 if abs(r) > 0.02 else 1.0)); p = q
    return R.Bare(ts, o, h, l, c, v, pas)


def t01_paritate_flux_lot_si_invarianta():
    for regula in ("H1V", "H1", "R04", "R07"):
        for sam in (3, 11, 29):
            b = serie(samanta=sam)
            lot = R.semnale(b, R.Ind(b), regula)                                     # lotul omite ultimele două bare
            flux = [x for x in RF.semnale_flux(regula, b) if x[0] < b.n - 2]
            assert [(i, d) for i, d, _ in flux] == [(i, d) for i, d, _ in lot], (regula, sam, flux[:5], lot[:5])
            assert all(math.isclose(a[2], z[2], rel_tol=1e-9, abs_tol=1e-12) for a, z in zip(flux, lot))
            for i, d, s in lot[:5]:                                                   # viitorul (oricare) nu schimbă semnalul barei i
                p = R.Bare(b.ts[:i + 1], b.o[:i + 1], b.h[:i + 1], b.l[:i + 1], b.c[:i + 1], b.v[:i + 1], b.pas)
                assert RF.ultima_bara(regula, p)[0] == d
    b = serie(n=100); assert RF.ultima_bara("H1V", b) == (0, None)                 # sub încălzire: nimic
    print("OK   H1V / H1 / R04 / R07: fluxul pe ultima bară completă = lotul (semnal, sens, distanță), viitorul nu schimbă trecutul")


def t02_h1v_definitia():
    b = serie(n=200, samanta=5)
    I = R.Ind(b)
    for i in range(101, b.n):
        d, _ = R.h1v(i, b, I)
        if d < 0:
            assert b.c[i] < min(b.l[i - 60:i]) and b.v[i] >= 1.5 * sum(b.v[i - 60:i]) / 60       # strict sub minimul celor 60 precedente, volum ≥ 1,5× media lor
        if d > 0:
            assert b.c[i] > max(b.h[i - 60:i]) and b.v[i] >= 1.5 * sum(b.v[i - 60:i]) / 60
    print("OK   H1V: închidere strict dincolo de extrema celor 60 de bare precedente, volum ≥ 1,5 × media lor, fără bara curentă")


if __name__ == "__main__":
    t01_paritate_flux_lot_si_invarianta(); t02_h1v_definitia()
    print("REZULTAT: TOATE OK")
