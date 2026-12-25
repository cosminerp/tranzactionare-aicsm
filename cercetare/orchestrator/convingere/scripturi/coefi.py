"""Castigul asteptat pe pozitie, pentru jucatorul Directia: pe pozitiile adevarate ale surselor (nu pe tot universul), randament brut de piata pe 7 zile (cum il vede contul), net de cost la rotatia adevarata.
g = net / (volatilitatea zilnica x radical din 7).   greu python3 -W ignore coefi.py"""
import json, sys, warnings; warnings.filterwarnings('ignore'); import numpy as np, pandas as pd
O = '<lucru>/s_convingere/lucru/'; L = '<lucru>/s_manager/lucru/'; DEV = np.datetime64('2024-12-31'); H = 7
def pozitii(f, W, r, c, zile, laturi, x=None):
    n, m = W.shape; cs = np.vstack([np.zeros(m), np.cumsum(np.log1p(np.clip(np.nan_to_num(r), -.99, 20)), 0)]); R = np.full((n, m), np.nan); R[:n - H + 1] = np.expm1(cs[H:] - cs[:n - H + 1]); v = pd.DataFrame(np.where(np.isfinite(r) & (r != 0), r, np.nan)).rolling(60, min_periods=20).std().shift(1).to_numpy(); d, j = np.nonzero((W != 0) & np.isfinite(R) & np.isfinite(v) & (v > 0)); w = W[d, j]; s7 = v[d, j] * H ** .5; ri = np.abs(w) * v[d, j]; me = pd.Series(ri).groupby(d).transform('mean').to_numpy(); q = pd.DataFrame(dict(d=d, zi=zile[d], x=(ri / me if x is None else x[d, j]), net=np.sign(w) * R[d, j] - laturi * (c[d, j] if c.ndim == 2 else c[j]), s7=s7)); q['g'] = q.net / q.s7; return q
def arata(n, q, tarie):
    o = {}
    for et, k in (('pana la 2024', q.zi <= DEV), ('2025-2026', q.zi > DEV), ('tot', q.zi > np.datetime64('2000-01-01'))):
        t = q[k]
        if len(t) < 50: continue
        b = np.cov(t.x, t.g)[0, 1] / t.x.var() if tarie and t.x.var() > 0 else 0.; a = t.g.mean() - b * t.x.mean(); z = t.groupby('d').g.mean(); e = z - z.mean(); v0 = (e @ e) / len(e)
        for i in range(1, 11): v0 += 2 * (1 - i / 11) * (e.iloc[i:].to_numpy() @ e.iloc[:-i].to_numpy()) / len(e)
        o[et] = dict(n=len(t), a=round(float(a), 4), b=round(float(b), 4), g=round(float(t.g.mean()), 4), t=round(float(z.mean() / np.sqrt(v0 / len(e))), 2), sd=round(float(t.g.std()), 3), plus_pct=round(100 * float((t.net > 0).mean()), 1), net_pb=round(1e4 * float(t.net.mean()), 1), xm=round(float(t.x.mean()), 2))
    print(n, json.dumps(o, ensure_ascii=False)); return o
R = {}; Z = lambda f: np.load(O + 'p/' + f + '.npz')
for n, f in (('TB', 'TB'), ('TS Binance', 'TS_bin'), ('TS Kraken', 'TS_kr')):
    z = Z(f); u = z['u']; W = np.where(u, z['s'], 0).astype(float)          # semnalul de joi; costul: pozitia sta in medie circa 4 saptamani, deci jumatate de latura pe saptamana
    R[n] = arata(n, pozitii(f, W, z['r'].astype(float), z['c'].astype(float), z['zile'], .5, z['x'].astype(float)), False)
z = np.load('<lucru>/s_model2/lucru/W_final.npz'); k = z['kraken'] != ''; q = Z('M2_kr'); cc = np.nanmedian(np.where(q['u'], q['c'], np.nan)); R['M2 Kraken'] = arata('M2 Kraken', pozitii('m2', np.nan_to_num(z['W'][:, k]).astype(float), z['RK'][:, k].astype(float), np.full(k.sum(), cc), z['T'], 1.4), True)
z = np.load(L + 'poz_model_A_aplicatie.npz', allow_pickle=True); R['A Kraken'] = arata('A Kraken', pozitii('a', np.nan_to_num(z['V']).astype(float), z['r'].astype(float), z['ct'].astype(float), z['idx'].astype('datetime64[D]'), 1.5), True)
z = np.load(L + 'poz_model_A.npz', allow_pickle=True); R['A Binance'] = arata('A Binance', pozitii('a', np.nan_to_num(z['V']).astype(float), z['r'].astype(float), z['ct'].astype(float), z['idx'].astype('datetime64[D]'), 1.5), True)
json.dump(R, open(O + 'coefi.json', 'w'), indent=1, ensure_ascii=False)
