"""Semnal din contracte Binance moarte: finantarea continua sa vina la rata de baza, desi contractul nu se mai tranzactioneaza. Cat conteaza?"""
from rapid import *
X = Date(); P = pregateste(X); viu = dat((np.nan_to_num(X.bv) > 0).astype(float)) == 1; K = teren_kraken(X, P); b, H = K.fa('2022-03-23', '2026-12-23', H=True); u = K.el == 1; mort = u & ~viu; i0 = X.zile.get_loc(pd.Timestamp('2025-01-01'))
for n, s in (('DEV', slice(0, i0)), ('2025-26', slice(i0, X.T))): z = mort[s]; print(n, 'zile-piata cu semnal dintr-un contract Binance mort: %d din %d (%.1f%%), monede: %s' % (z.sum(), u[s].sum(), 100 * z.sum() / u[s].sum(), [X.k[j] for j in np.flatnonzero(z.sum(0) > 5)]))
K2 = teren_kraken(X, P, extra=viu); r = K2.fa('2022-03-23', '2026-12-23'); R = {}
for n, o in (('cum era', b), ('fara contracte moarte', r)): R[n] = {'2025-26': masura(o.net['2025':]), 'DEV': masura(o.net['2022-04-22':'2024']), 'tot': masura(o.net['2022-04-22':])}; print(n, R[n])
json.dump(R, open(L + 'rez_morti.json', 'w'), default=float, indent=1)
