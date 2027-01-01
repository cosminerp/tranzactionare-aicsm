"""Rețelele: măsura pe blocurile gata. python3 masoara_n.py <blocuri> <semințe> [examen]"""
import sys; BB, SS = sys.argv[1].split(','), [int(x) for x in sys.argv[2].split(',')]; EX = len(sys.argv) > 3 and sys.argv[3] == 'examen'; sys.argv = ['retea.py', '2008', '0']
exec(open('retea.py').read().split("if __name__")[0]); assert EX or all(int(b) < 2023 for b in BB)
d = date(); q = np.load(L + 'piata.npz'); q = {k: q[k] for k in q.files}; T = pd.DatetimeIndex(q['T']); f = np.load(L + 'fonduri.npz'); f = {k: f[k] for k in ('X', 'zi', 'pi', 'nume')}; m = (T >= BL[BB[0]][0]) & (T <= BL[BB[-1]][1]); n, N = q['a'].shape
a, o, adv = D(q['a']).ffill(limit=5).to_numpy(), q['o'], np.nan_to_num(q['adv']); on = np.vstack([np.zeros((1, N)), np.clip(np.nan_to_num(o[1:] / a[:-1] - 1), -.5, .5)]); idz = np.clip(np.nan_to_num(a / o - 1), -.5, .5); tot = np.vstack([np.zeros((1, N)), np.nan_to_num(a[1:] / a[:-1] - 1)]); ru = ~np.isfinite(o); on[ru] = tot[ru]; idz[ru] = 0; rf = np.nan_to_num(q['rf']) / 100 / 252; cst = np.where(adv > 5e7, 2, np.where(adv > 1e7, 4, 8)) * 1e-4
def merge(S, pas=.1):
    W = S * d['SC']; Q = np.zeros((n, N)); p = np.zeros(N); bun = d['SC'] > 0
    for t in range(n): p = p + pas * (W[t] - p); p[~bun[t]] = 0.; Q[t] = p
    V = np.vstack([np.zeros((1, N)), Q[:-1]]); U2 = np.vstack([np.zeros((2, N)), Q[:-2]]); return U2 * on + V * idz - V * rf[:, None] - np.maximum(-V, 0) * .01 / 252 - np.abs(V - U2) * cst, Q
sR = np.zeros((n, N)); nm = [str(x) for x in f['nume']]; sR[f['zi'], f['pi']] = np.mean([np.tanh(np.nan_to_num(f['X'][:, nm.index(f'z{h}')])) for h in (21, 63, 126, 252)], 0)
PL = {'L': merge(np.ones((n, N)))[0], 'R': merge(sR)[0]}; R0 = cont(scor('R', f, q), q)[0]; PL['R (protocol)'] = R0
for k in PASI:
    S = np.zeros((n, N)); unu = []
    for s in SS:
        S1 = np.zeros((n, N))
        for b in BB: z = np.load(f'{L}N_{b}_{s}.npz'); S1[z['zi'], z['pi']] = z[f's{k}']
        unu.append(round(sh(merge(S1)[0].sum(1)[m]), 2)); S += S1 / len(SS)
    PL[f'N{k}'] = merge(S)[0]; print('pași', k, 'fiecare sămânță singură', unu)
X = pd.DataFrame({k: v.sum(1)[m] for k, v in PL.items()}, T[m])
for k in PASI: X[f'N{k}+R'] = X[f'N{k}'] / X[f'N{k}'].std() + X['R (protocol)'] / X['R (protocol)'].std()
X['L+R'] = X['L'] / X['L'].std() + X['R (protocol)'] / X['R (protocol)'].std()
for k in X: an = X[k].groupby(X.index.year); print(f"{k:13s} {sh(X[k]):5.2f} |", {int(a): round(sh(z), 1) for a, z in an}, '' if k not in PL else {CL[c]: round(sh(PL[k][m][:, q['cl'] == c].sum(1)), 2) for c in range(5)})
print(X[['L', 'R (protocol)'] + [f'N{k}' for k in PASI]].corr().round(2).to_string()); X.to_pickle(L + ('ex_' if EX else 'al_') + 'n.pkl')
