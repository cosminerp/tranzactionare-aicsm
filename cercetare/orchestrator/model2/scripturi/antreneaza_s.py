"""LIN-S (varianta 4). python3 antreneaza_s.py v2 2024-12-31 lucru/s_LIN_S.npz [grupuri scoase]"""
from evalueaza import *
def fa(et='v2', pana='2024-12-31', fara=(), numai=None, taie=4.):
    M = Lume(et, pana); z = np.load(L + f'tablou_{et}.npz'); T0 = pd.DatetimeIndex(np.load(L + f'aux_{et}.npz')['T']); rows = z['rows']; f = T0[rows // M.N] <= pd.Timestamp(pana); rows = rows[f]; nume = list(z['nume']); G = json.loads(str(z['G'])); X = z['X'][f]; w = greutati(rows, M.N, X[:, nume.index('rangvol')])
    j = [i for i, k in enumerate(nume) if (numai is None or any(k in G[g] for g in numai)) and not any(k in G.get(g, []) for g in fara)]; a = list(M.activ); e = rezidual_zi(M.R, np.maximum(M.v60, .01), M.b1, M.b2, M.gama, a.index('BTC'), a.index('ETH'), getattr(M, 'fb', None))
    s, B, P = scor_lin_s(X[:, j], rows, M.N, M.T, e, w, M.b1, M.bm, luni(M.T, '2020-01-01', pana), taie=taie); return rows, s, B, P, [nume[i] for i in j], M
if __name__ == '__main__':
    t = time.time(); et, pana, ies = sys.argv[1:4]; rows, s, B, P, nm, M = fa(et, pana, sys.argv[4].split(',') if len(sys.argv) > 4 and sys.argv[4] != '-' else (), taie=float(sys.argv[5]) if len(sys.argv) > 5 else 4.); np.savez(L + os.path.basename(ies), rows=rows, s=s)
    o = np.argsort(-np.abs(B[-1])); print('ponderi la final', [(nm[i], round(float(B[-1][i] / np.abs(B[-1]).sum()), 3)) for i in o[:20]], round(time.time() - t, 1), 's')
