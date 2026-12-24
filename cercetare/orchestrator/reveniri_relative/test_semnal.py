"""Reproducere: tinte() fata de ponderile din studiu, la 600 de ore alese la rand si la toate orele din jurul socurilor (DEV). Si: preturile de dupa ora deciziei nu conteaza."""
from variante import *; from semnal import tinte
X = incarca(); W = C1(X); idx = X['idx']; P = panou('orar.csv.gz', ['c', 'vol_usd']); d = {k: v.loc[v.index < idx[-1] + pd.Timedelta(hours=1), ['BTCUSDT', 'ETHUSDT']] for k, v in P.items()}; rng = np.random.default_rng(1)
sch = np.where(np.diff(W[:, 0], prepend=0) != 0)[0]; q = sorted(set(rng.integers(1500, len(idx) - 2, 600)) | {int(t + k) for t in sch for k in (-1, 0, 1) if 1500 < t + k < len(idx) - 1}); gresite = 0; pline = 0
for t in q: a = tinte(d, idx[t] + pd.Timedelta(hours=1)); b = {s: .5 for s in ('BTCUSDT', 'ETHUSDT')} if W[t, 0] else {}; gresite += a != b; pline += bool(b)
print(f'{len(q)} ore verificate, {pline} cu pozitie, {gresite} diferente'); t = int(sch[10]); s = {k: v.copy() for k, v in d.items()}
for k in s: s[k].loc[s[k].index > idx[t]] *= 3.
assert tinte(s, idx[t] + pd.Timedelta(hours=1)) == tinte(d, idx[t] + pd.Timedelta(hours=1)); assert gresite == 0; print('viitorul stricat nu schimba semnalul: BINE')
