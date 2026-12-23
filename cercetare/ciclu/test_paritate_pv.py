"""Paritate: variabilele planului prospectiv (ultimele 300 de bare) = variabilele studiului (tot istoricul), pe aceleași bare sintetice."""
import math, os, random, sys
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(A, "..", "scalp"), os.path.join(A, "..", "..", "pariuai"), os.path.join(A, "..", "..")]
import studiu_reguli as S
from pariuai import plan_pv as P, scalp_reguli as R
r = random.Random(4); n = 1200; t0 = S.utc(2026, 7, 1); p = 50.0; X = []
for i in range(n):
    q = p * math.exp(r.gauss(0, 0.008)); X.append((t0 + i * 3600, p, max(p, q) * 1.002, min(p, q) * 0.998, q, r.uniform(1, 9))); p = q
b = lambda y: R.Bare(*[[z[k] for z in y] for k in range(6)], 3600)
rows = S.randuri({"X": b(X)}, [("t", 0, t0 + n * 3600 + 10 ** 6)])["t"]; mx = 0.0
for ts, x, ret5, _, sd, _ in rows:
    i = (ts - t0) // 3600; v, r60, s20 = P.trasaturi(b(X[max(0, i - 299):i + 1])); assert (ts // 3600) % 5 == 4
    mx = max([mx, abs(s20 - sd)] + [abs(a - x[k]) for a, k in zip(v, P.MODEL["trasaturi"])])
assert len(rows) > 150 and mx < 1e-6, (len(rows), mx); print(f"OK   {len(rows)} momente, abatere maximă {mx:.1e}")
