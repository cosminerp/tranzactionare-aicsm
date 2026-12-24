"""B3. LightGBM antrenat de mine: aceeasi matrice de trasaturi (verificata separat), dar tinta, greutatile si bucla sunt scrise de mine, pe zilele IMPARE (el: pare) si cu alte seminte. Intai 7 luni razlete, apoi restul seifului."""
import sys, time, json, numpy as np, pandas as pd, lightgbm as lgb, resource
M2 = '/home/claude/orch/s_model2/lucru/'; LM = '/home/claude/orch/s_judecator/lucru/m2/'; t0 = time.time()
z = np.load(M2 + 'tablou_v4.npz'); a = np.load(M2 + 'aux_v4.npz'); T = pd.DatetimeIndex(a['T']); act = list(a['activ']); N = len(act); n = len(T); rows = z['rows']; zi = rows // N; nume = list(z['nume']); H = 7
R = np.nan_to_num(a['R'].astype(float)).clip(-1, 3); are = np.isfinite(a['R']); fb = np.nan_to_num(a['fb'].astype(float)); g = np.nan_to_num(a['gama'].astype(float), nan=1.); E = a['E'].astype(bool)
def inainte(x):                                                    # suma pe zilele d+1..d+7; NaN daca nu s-au incheiat toate
    o = np.full(x.shape, np.nan)
    for d in range(n - H - 1): o[d] = x[d + 1:d + H + 1].sum(0)
    return o
b, e = act.index('BTC'), act.index('ETH'); y = inainte(R - fb); yb = inainte(R[:, [b]]); ye = inainte(R[:, [e]]); y = y - a['b1'] * yb - a['b2'] * (ye - g[:, None] * yb); viu = np.vstack([are[1:], np.zeros((1, N), bool)]); y[~(E & viu)] = np.nan; y = (y - np.nanmean(y, 1, keepdims=True)) / (a['v60'].astype(float) * H ** .5); yv = y.ravel()[rows]; yt = np.clip(yv, -3, 3)
his = z['y7']; k = np.isfinite(his) & np.isfinite(yt); print('tinta mea fata de a lui: corelatie %.6f, dif max %.4f, goluri diferite %d' % (np.corrcoef(his[k], yt[k])[0, 1], np.abs(his[k] - yt[k]).max(), (np.isfinite(his) != np.isfinite(yt)).sum()), flush=True)
rv = np.nan_to_num(z['X'][:, nume.index('rangvol')]); w = .25 + .75 * (rv + .5); sz = np.bincount(zi, w, minlength=n); nz = np.bincount(zi, minlength=n); w = w * np.sqrt(nz[zi]) / sz[zi]; M = np.concatenate([z['X'], z['C'][zi]], 1).astype(np.float32); del z
P = dict(num_leaves=15, learning_rate=.03, min_data_in_leaf=500, bagging_fraction=.7, bagging_freq=1, feature_fraction=.5, lambda_l2=5., max_bin=63, verbose=-1, objective='regression', num_threads=2)
luni = ['2021-04-01', '2022-08-01', '2023-05-01', '2024-03-01', '2025-04-01', '2025-12-01', '2026-07-01']; seif = [str(x.date()) for x in pd.date_range('2025-01-01', '2026-12-01', freq='MS')]; luni += [x for x in seif if x not in luni]; out = np.full(len(rows), np.nan, np.float32); el = np.full(len(rows), np.nan, np.float32)
for et in ('s4', 's4v'): q = np.load(M2 + f'{et}_ARB_7.npz'); f = np.isfinite(q['s']); el[:len(q['s'])][f] = q['s'][f]
from scipy.stats import rankdata
def rho(x, y): return np.corrcoef(rankdata(x), rankdata(y))[0, 1]
REZ = []
for i, l in enumerate(luni):
    t1 = time.time(); p0 = T.get_loc(pd.Timestamp(l)); p1 = min(n, T.get_indexer([pd.Timestamp(l) + pd.offsets.MonthBegin(1)])[0] if pd.Timestamp(l) + pd.offsets.MonthBegin(1) <= T[-1] else n)
    k = np.flatnonzero((zi <= p0 - 9) & (zi % 2 == 1) & np.isfinite(yt)); assert zi[k].max() + H + 1 <= p0 - 1                # ultima tinta s-a incheiat inainte de prima zi prezisa
    D = lgb.Dataset(M[k], yt[k], weight=w[k], free_raw_data=True, params={'max_bin': 63, 'verbose': -1}); s = [lgb.train({**P, 'seed': sd}, D, 300) for sd in ((101, 202) if i < 7 else (101,))]; m = (zi >= p0) & (zi < p1); out[m] = np.mean([q.predict(M[m], num_threads=2) for q in s], 0)
    j = np.flatnonzero(m); dz = np.unique(zi[j]); c, im, ie = [], [], []
    for d in dz:
        q = j[zi[j] == d]; c.append(rho(out[q], el[q])); v = np.isfinite(yv[q])
        if v.sum() > 20: im.append(rho(out[q][v], yv[q][v])); ie.append(rho(el[q][v], yv[q][v]))
    REZ.append({'luna': l[:7], 'randuri': len(k), 'seminte': len(s), 'corelatie_cu_el': float(np.mean(c)), 'corelatie_min': float(np.min(c)), 'putere_a_mea': float(np.mean(im)) if im else None, 'putere_a_lui': float(np.mean(ie)) if ie else None, 'secunde': round(time.time() - t1, 1)}); print(json.dumps(REZ[-1]), flush=True); json.dump(REZ, open(LM + 'rez_b3.json', 'w'), indent=1); np.savez(LM + 'scor_arb_meu.npz', rows=rows, s=out)
print('gata', round(time.time() - t0), 's; MB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
