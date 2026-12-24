from repro import *
import time
R0 = type('R0', (Reg,), {'iesire': 120}); t0 = time.time(); X = Date(); P = pregateste(X); FIN = finantare_tinere(X); REZ = {}
from teste_comune import an, linie
def scrie(k, o): REZ[k] = an(o); print(linie(k, REZ[k]))
B = pd.read_pickle(L + 'baza.pkl'); b0, H, rz, cost = B['baza'], B['H'], B['rz'], B['cost']; i = np.array([X.zile.get_loc(z) for z in b0.index]); i1 = X.zile.get_loc(pd.Timestamp('2025-12-17')); i2 = X.zile.get_loc(pd.Timestamp('2025-01-01'))
# --- finantarea: reala fata de estimata, pe aceleasi pozitii
a, bb = X.ab[0], X.ab[1]; est = np.nan_to_num(a + bb * X.fzi); real = np.where(np.isfinite(X.kf), X.kf, np.nan); u = i[i >= i1]; are = np.isfinite(real[u]) & (H[u] != 0); print('ore/zi in finantarea Kraken (mediana):', np.median(X.kfo[u][X.kfo[u] > 0]), '| pozitii cu finantare reala: %.1f%% din expunere' % (100 * np.abs(H[u][are]).sum() / np.abs(H[u]).sum()))
R_, E_, B_ = [-(H[u] * np.where(are, q, 0)).sum(1) for q in (np.nan_to_num(real[u]), est[u], np.nan_to_num(X.fzi[u]))]; n = len(u)
print('17.12.2025-23.12.2026, aceleasi pozitii, incasat pe an: Kraken REAL %.1f%% | estimat a+b*Binance %.1f%% | Binance %.1f%% | corelatie zilnica real-estimat %.2f' % (R_.sum() / n * 365e2, E_.sum() / n * 365e2, B_.sum() / n * 365e2, np.corrcoef(R_, E_)[0, 1]))
lo, sh = np.where(H[u] > 0, H[u], 0), np.where(H[u] < 0, H[u], 0); print('   pe parti (real): LONG %.1f%%, SHORT %.1f%%; (estimat): LONG %.1f%%, SHORT %.1f%%' % tuple(-365e2 / n * (q * np.where(are, w, 0)).sum() for w in (np.nan_to_num(real[u]), est[u]) for q in (lo, sh)))
x = real[u][are]; print('rata Kraken reala, pe an: mediana %.1f%%, p5 %.1f%%, p95 %.1f%%' % tuple(365e2 * np.quantile(x, q) for q in (.5, .05, .95)))
top = np.argsort(-np.abs(np.where(are, H[u] * np.nan_to_num(real[u]), 0)).sum(0))[:8]; print('cele mai mari incasari din finantare 2026:', [(X.k[k], round(float(-(H[u][:, k] * np.nan_to_num(real[u][:, k])).sum() * 100), 2)) for k in top])
br = b0['2025':]; print('t brut pret %.2f | t finantare %.2f | t (brut-cost) %.2f' % (nw_t(br.brut), nw_t(br.finantare), nw_t(br.brut - br.cost)))
# --- B6 corect: fara ultima zi din date
moarte = np.isfinite(X.c) & ~np.isfinite(np.vstack([X.c[1:], np.full((1, X.S), 0.0)])); ul = X.zile.get_loc(pd.Timestamp('2026-12-23')); moarte[ul] = False; el = H != 0
print('scoateri cu pozitie:', [(str(X.zile[d].date()), X.k[k], round(float(H[d, k]), 3), round(100 * float(rz[d, k]), 1)) for d, k in zip(*np.nonzero(moarte & el))])
o6 = b0.copy(); o6['net'] = o6.net - (np.where(moarte & el, np.abs(H), 0).sum(1) * .10)[i] / R0.norma; scrie('B6 scoase: inca 10% pierdere la iesire', o6)
# --- C realism
scrie('BAZA', b0); zz = np.load(L + 'ore.npz'); o1, o2 = zz['o'][1].astype(float), zz['o'][2].astype(float); p1 = np.where(np.isfinite(o1), o1, X.o); m12 = np.where(np.isfinite(o1) & np.isfinite(o2), (o1 + o2) / 2, X.o)
V = lambda **k: type('V', (R0,), k)
scrie('C decizie 00:40, pret 01:00 (scoasele la 00:00)', ruleaza(X, P, R0, FIN, pret=p1)); scrie('C o zi intarziere', ruleaza(X, P, R0, FIN, intarziere=1)); scrie('C doua zile intarziere', ruleaza(X, P, R0, FIN, intarziere=2))
for s in (1.5, 2.0, 3.0): scrie(f'C cost x{s}', ruleaza(X, P, V(stres=s), FIN))
for v in (50e3, 200e3, 1e6): scrie(f'C volum minim {v:.0f}', ruleaza(X, P, V(volmin=v), FIN))
for s in (100, 60, 30): scrie(f'C spread maxim {s} pb', ruleaza(X, P, V(spread_max=s), FIN))
scrie('C fara SHORT sub 60 de zile', ruleaza(X, P, V(fara_short_sub=60), FIN)); scrie('C fara SHORT sub 120 de zile', ruleaza(X, P, V(fara_short_sub=120), FIN))
scrie('C numai contracte vii azi', ruleaza(X, P, R0, FIN, elig_extra=np.array([k in X.vii for k in X.k])[None, :]))
json.dump(REZ, open(L + 'rez_c.json', 'w'), default=float, indent=1); print('timp', round(time.time() - t0, 1))
