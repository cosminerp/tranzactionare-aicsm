"""Arborii pe monede. python3 cod/arbori.py <h> <ani>   scrie lucru/arbori/G<h>_<an>.npz"""
import sys, time; sys.path.insert(0, './strateg/cod')
from runda2 import *
import lightgbm as lgb
IES = './arbori_monede/lucru/arbori/'
def tinta(D, h):
    R = D['a']['R'].astype(float); v = np.clip(D['a']['v60'].astype(float), .01, .25); n, N = R.shape; l = np.log1p(np.clip(np.nan_to_num(R), -.95, 5)); c = np.vstack([np.zeros((1, N)), np.cumsum(l, 0)]); are = np.vstack([np.zeros((1, N)), np.cumsum(np.isfinite(R), 0)])
    y = np.full((n, N), np.nan); y[:n - h] = c[1 + h:n + 1] - c[1:n + 1 - h]; k = np.full((n, N), 0.); k[:n - h] = are[1 + h:n + 1] - are[1:n + 1 - h]; b = np.nan_to_num(D['a']['b1'].astype(float), nan=1.); j = list(D['a']['activ']).index('BTC') if 'BTC' in list(D['a']['activ']) else [i for i, q in enumerate(D['a']['perp']) if str(q).startswith('BTCUSD')][0]
    y = (y - b * y[:, [j]]) / (v * h ** .5); y[k < h] = np.nan; y = y[D['zi'], D['ac']]; ok = np.isfinite(y) & (D['rg'] < 150); m = np.bincount(D['zi'][ok], y[ok], D['n']) / np.maximum(np.bincount(D['zi'][ok], minlength=D['n']), 1); return np.clip(y - m[D['zi']], -3, 3).astype(F), ok
def rang(D, i, s): o = pd.Series(s).groupby(D['zi'][i]).rank(pct=True).to_numpy(); return (2 * o - 1).astype(F)
if __name__ == '__main__':
    h, ani = int(sys.argv[1]), [int(x) for x in sys.argv[2].split(',')]; t0 = time.time(); D = date(); y, ok = tinta(D, h); X = D['X']; print(X.shape, 'ținta', round(float(y[ok].std()), 2), flush=True)
    for an in ani:
        z1 = np.searchsorted(D['T'], pd.Timestamp(f'{an - 1}-12-31')) - h; tr = np.flatnonzero(ok & (D['zi'] <= z1)); a, b = np.searchsorted(D['T'], pd.Timestamp(f'{an}-01-01')) - 1, np.searchsorted(D['T'], pd.Timestamp(f'{an}-12-31')); te = np.flatnonzero((D['zi'] >= a) & (D['zi'] < b) & (D['rg'] < 150)); S = lgb.Dataset(X[tr], y[tr], params=dict(max_bin=63, verbose=-1)).construct(); p = 0; imp = 0
        for sam in range(5): M = lgb.train(dict(objective='regression', num_leaves=31, min_data_in_leaf=500, learning_rate=.03, feature_fraction=.5, bagging_fraction=.5, bagging_freq=1, lambda_l2=10., max_bin=63, num_threads=2, verbose=-1, seed=sam), S, 300); p = p + M.predict(X[te])
        g = ok[te]; np.savez_compressed(f'{IES}G{h}_{an}.npz', rand=D['rows'][te], s=rang(D, te, p)); print(h, an, len(tr), 'corelație pe anul nevăzut', round(float(np.corrcoef(p[g], y[te][g])[0, 1]), 4) if an < 2025 else '(ascunsă)', round(time.time() - t0), 's', flush=True)
