"""Runda 2: regresie ridge și arbori pe tabelul companiilor, ținta pe 5 și 21 de zile. python3 cod/simplu2.py <L|G> <h>"""
import sys, time; sys.path.insert(0, './companii/cod')
from masoara import *
import lightgbm as lgb
IES = './companii/lucru/r2/'
def tinta(D, h):
    f, b = D['fw'].astype(np.float64), np.nan_to_num(D['b1'], nan=1.); j = D['ix']['SPY']; z = np.load('./companii/lucru/pret.npz'); n = D['n']; k = z['a'][:n] / z['c'][:n]; o = np.log(np.where(z['o'][:n] > 0, z['o'][:n] * k, np.nan)); P = [str(x) for x in z['piete']]; o = o[:, [P.index(p) for p in D['P']]]
    o = pd.DataFrame(o).ffill(limit=5).to_numpy(); y = np.full_like(o, np.nan); y[:n - 1 - h] = o[1 + h:n] - o[1:n - h]; y = y - b * y[:, [j]]; y = y / (np.clip(np.nan_to_num(D['v60'], nan=.02), .006, .12) * h ** .5); y[~D['E']] = np.nan; y -= np.nanmean(y, 1, keepdims=True); return np.clip(y, -3, 3).ravel()[D['rows']].astype(np.float32)
def rangul(D, r, s): x = np.full(D['n'] * D['N'], np.nan); x[r] = s; return (pd.DataFrame(x.reshape(D['n'], D['N'])).rank(axis=1, pct=True).to_numpy().ravel()[r] * 2 - 1).astype(np.float32)
if __name__ == '__main__':
    import os; os.makedirs(IES, exist_ok=True); fel, h = sys.argv[1], int(sys.argv[2]); t0 = time.time(); D = date(X=True); y = tinta(D, h); zi = D['rows'] // D['N']; ok = np.isfinite(y); X = D['X']; print(X.shape, 'ținta', np.nanstd(y).round(2), round(time.time() - t0), 's', flush=True)
    for an in (2012, 2014, 2016, 2018, 2020):
        z0, z1 = np.searchsorted(D['T'], pd.Timestamp('2006-07-01')), np.searchsorted(D['T'], pd.Timestamp(f'{an}-12-31'), 'right') - h - 2; tr = np.flatnonzero((zi >= z0) & (zi < z1) & ok); a, b = np.searchsorted(D['T'], pd.Timestamp(f'{an + 1}-01-01')), np.searchsorted(D['T'], pd.Timestamp(f'{an + 2}-12-31'), 'right'); te = np.flatnonzero((zi >= a) & (zi < b))
        if fel == 'L':
            A = np.zeros((X.shape[1],) * 2); B = np.zeros(X.shape[1]); m = X[tr[::7]].mean(0, dtype=np.float64); s = X[tr[::7]].std(0, dtype=np.float64) + 1e-6
            for u in range(0, len(tr), 200000): q = ((X[tr[u:u + 200000]] - m) / s).astype(np.float64); A += q.T @ q; B += q.T @ y[tr[u:u + 200000]]
            w = np.linalg.solve(A + 1e4 * np.eye(len(B)), B); p = ((X[te] - m) / s) @ w
        else:
            p = 0
            for sam in (0, 1): M = lgb.train(dict(objective='regression', num_leaves=31, min_data_in_leaf=3000, learning_rate=.03, feature_fraction=.5, bagging_fraction=.5, bagging_freq=1, lambda_l2=10., max_bin=63, num_threads=2, verbose=-1, seed=sam), lgb.Dataset(X[tr], y[tr], params=dict(max_bin=63, verbose=-1)), 300); p = p + M.predict(X[te])
        r = D['rows'][te]; np.savez_compressed(f'{IES}{fel}{h}_{an}.npz', rows=r, s=rangul(D, r, p)); g = ok[te]; print(fel, h, an, 'corelație pe ani nevăzuți', round(float(np.corrcoef(np.asarray(p)[g], y[te][g])[0, 1]), 4), round(time.time() - t0), 's', flush=True)
