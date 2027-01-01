"""Probele de adevăr pentru arbori la costul bursei, numai 2013–2022: ce cumpără, intrarea la închidere, fără companiile agitate, companiile lipsă."""
import sys; sys.path.insert(0, './companii/cod')
from bursa import *
D = date(X=True); z = zile(D, '2013-01-01', '2022-12-28'); E0 = (D['E'] & (D['rg'] < 300)); E = E0[z]; S = strange(D, 'G5')[z]; fwt = D['fw'][z]; K, t = 50, 2
med = lambda E: np.where(E, 1, 0) / np.maximum(E.sum(1), 1)[:, None]
a, b = alege(S, E, K, t), alege(S, E, K, t, -1); ix = np.full(D['n'] * D['N'], -1); ix[D['rows']] = np.arange(len(D['rows'])); ix = ix.reshape(D['n'], D['N'])[z]; nume = [str(x) for x in D['nume']]
L, H, T = ix[a > 0], ix[b > 0], ix[E]; L, H, T = L[L >= 0], H[H >= 0], T[T >= 0]; X = D['X']; m = X[T[::5]].mean(0); d1, d2 = X[L].mean(0) - m, X[H].mean(0) - m; o = np.argsort(-np.abs(d1[:51] - d2[:51]))[:16]
print('ce cumpără / ce vinde (rang −1…1):', ' | '.join(f"{nume[q]} {d1[q]:+.2f}/{d2[q]:+.2f}" for q in o), flush=True)
def rand(nume_, a, b, fw, E): p = (med(E) * fw).sum(1); x, l = banii(a - b, fw, 3e-4), banii(a, fw, 3e-4)[0]; d = l - p; print(f"{nume_:34} LONG+SHORT {spune(D, z, *x)} || LONG peste medie {252 * 100 * d.mean():5.1f}% (t {d.mean() / d.std() * len(d) ** .5:4.1f})", flush=True)
rand('de bază', a, b, fwt, E)
P = np.load('./companii/lucru/pret.npz'); pi = [str(x) for x in P['piete']]; n = D['n']; A = P['a'][:n][:, [pi.index(p) for p in D['P']]]; A = pd.DataFrame(np.where(A > 0, A, np.nan)).ffill(limit=5).to_numpy(); c1 = np.zeros((n, D['N'])); c1[:n - 2] = np.nan_to_num(A[2:] / A[1:n - 1] - 1); c1 = np.clip(c1, -.9, 2.3)
rand('intrare la închiderea de mâine', a, b, c1[z], E)
v = D['X'][:, nume.index('r_idio')] if 'r_idio' in nume else None; vv = scor(D, D['rows'], D['X'][:, nume.index('r_vol60')])[z]
for prag in (.6, .2): Ev = E & (vv < prag); rand(f'fără cele mai agitate {int((1 - prag) * 50)}%', alege(S, Ev, K, t), alege(S, Ev, K, t, -1), fwt, Ev)
M = pd.read_csv('./companii/lucru/companii_membri.csv', parse_dates=['opt_in', 'opt_out']); are = set(D['P']); 
for an in (2013, 2016, 2019, 2022): q = M[(M.opt_in <= f'{an}-07-01') & (M.opt_out.isna() | (M.opt_out > f'{an}-07-01'))].symbol.str.replace('.', '-', regex=False); print(an, 'membri', len(q), 'fără prețuri', sum(x not in are for x in q), flush=True)
q = M[(M.opt_out > '2013-01-01') & ~M.symbol.str.replace('.', '-', regex=False).isin(are)]; print(len(q), ' '.join(f"{s}:{str(o)[:7]}" for s, o in zip(q.symbol, q.opt_out)))
