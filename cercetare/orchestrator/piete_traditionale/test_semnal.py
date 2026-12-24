"""Test: tinte() reda exact ponderile din simulare si nu vede viitorul. Ruleaza: python3 test_semnal.py"""
from familia_c import *
from ruleaza_c import preturi
from semnal import tinte
P = {k: v for k, v in preturi(yahoo(None)).items() if k in ('SOXL', 'SOXS')}; X, _ = panou_preturi(P, DEV_PANA); X = X.dropna(); R = X.pct_change(); L = [dublu_short(P, zi=z, pana=DEV_PANA).brut for z in range(5)]; g = np.random.default_rng(5); zile = sorted(g.choice(len(X) - 60, 60, replace=False) + 50); e1 = e5 = 0.0
v = lambda w, i: sum(w[f'PF_{s}USD'] * R[s].iloc[i] for s in ('SOXL', 'SOXS'))
for i in zile: e1 = max(e1, abs(v(tinte(P, X.index[i]), i) - L[3].iloc[i - 1])); e5 = max(e5, abs(v(tinte(P, X.index[i], (0, 1, 2, 3, 4)), i) - sum(x.iloc[i - 1] for x in L) / 5))
print('diferenta maxima fata de simulare pe', len(zile), 'de zile: C3', e1, '| 5 transe', e5); assert max(e1, e5) < 1e-9
z = X.index[zile[30]]; Q = {s: x.copy() for s, x in P.items()}
for s in Q: Q[s][Q[s].index >= z] *= 3.0
assert tinte(P, z) == tinte(Q, z); print('viitorul schimbat nu schimba semnalul: OK')
