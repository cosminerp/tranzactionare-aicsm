"""Măsurarea pe 2008–2022 (alegerea) sau, o singură dată, pe 2023–2026. python3 masoara.py L,R,Gf,Gt [examen]"""
import sys; A = sys.argv[1].split(','); EX = len(sys.argv) > 2 and sys.argv[2] == 'examen'
from tot import *
f = np.load(L + 'fonduri.npz'); f = {k: f[k] for k in ('X', 'zi', 'pi', 'nume')}; q = np.load(L + 'piata.npz'); q = {k: q[k] for k in q.files}; T = pd.DatetimeIndex(q['T'])
m = (T >= '2023-01-01') if EX else (T >= '2008-01-01') & (T <= '2022-12-31'); PL = {}
for k in A:
    pl, Q, mis = cont(scor(k, f, q), q); net = pl.sum(1); PL[k] = pd.Series(net[m], T[m]); pa = {CL[c]: round(sh(pl[m][:, q['cl'] == c].sum(1)), 2) for c in range(5)}; x = PL[k]; cum = (1 + x / x.std() * .10 / 252 ** .5).cumprod()
    print(f"{k:3s} Sharpe {sh(x):.2f} | la mișcare de 10% pe an: {1000 * sh(x) / 100:.1f}%/an, cea mai mare scădere {100 * (1 - cum / cum.cummax()).max():.0f}% | pe clase {pa} | rulaj/zi {100 * mis[m].mean() / max(np.abs(Q[m]).sum(1).mean(), 1e-9):.1f}% din poziții | fără costuri? cost/an la 10%: {0:.0f}")
    an = x.groupby(x.index.year); print('    ', {int(a): round(sh(z), 1) for a, z in an})
X = pd.DataFrame(PL); print(X.corr().round(2).to_string())
if 'L' in PL:
    for k in A:
        if k != 'L': z = PL['L'] / PL['L'].std() + PL[k] / PL[k].std(); print('L +', k, round(sh(z), 2), 'față de L', round(sh(PL['L']), 2))
X.to_pickle(L + ('examen' if EX else 'alegere') + '.pkl')
