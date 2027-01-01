"""Regula înghețată pe scorurile anuale: python3 cod/citeste_bursa.py <dosar> <an0> <an1>"""
import sys, glob; sys.path.insert(0, './companii/cod')
import numpy as np, pandas as pd
def sh(x): return float(x.mean() / (x.std() + 1e-12) * 252 ** .5)
def incarca(u, a0, a1):
    z = np.load(f'{u}/baza.npz', allow_pickle=False); D = {k: z[k] for k in z.files}; D['T'] = pd.DatetimeIndex(D['T']); D['P'] = [str(x) for x in D['P']]; n, N = D['E'].shape; S = np.zeros(n * N, np.float32)
    for an in range(a0, a1 + 1): q = np.load(f'{u}/{an}.npz'); S[q['rows']] = q['s']
    D['S'] = S.reshape(n, N); dv = np.where(D['E'], np.nan_to_num(D['dv60']), -1); D['rg'] = (-dv).argsort(1).argsort(1); D['fw'] = np.clip(np.nan_to_num(D['fw']), -.95, 2.3); a = D['a'].astype(float); c = np.zeros((n, N)); c[:n - 2] = np.nan_to_num(a[2:] / a[1:n - 1] - 1); D['cc'] = np.clip(c, -.95, 2.3); D['z'] = np.flatnonzero((D['T'] >= f'{a0}-01-01') & (D['T'] <= f'{a1}-12-31') & (np.arange(n) < n - 2)); return D
def alege(S, E, K, tampon, sens=1):
    n, N = S.shape; W = np.zeros((n, N)); tin = np.zeros(N, bool); X = np.where(E, S * sens, -9.)
    for i in range(n):
        o = (-X[i]).argsort(kind='stable'); rg = np.empty(N, int); rg[o] = np.arange(N); tin &= (rg < tampon * K) & E[i]; lip = K - tin.sum()
        if lip > 0: tin[o[~tin[o] & E[i][o]][:lip]] = True
        W[i, tin] = 1 / K
    return W
def banii(W, fw, c=3e-4, imp=.005 / 252): dP = np.abs(np.diff(W, axis=0, prepend=np.zeros((1, W.shape[1])))).sum(1); br = (W * fw).sum(1); return br - c * dP - imp * np.maximum(-W, 0).sum(1), br, dP
def an_(D, x, f=sh): a = D['T'][D['z']].year.to_numpy(); return {int(y): round(f(x[a == y]), 2) for y in np.unique(a)}
def cad(x): e = np.r_[0, np.cumsum(x)]; return 100 * (np.maximum.accumulate(e) - e).max()
def raport(D, K=50, t=2, c=3e-4, vorbe=True):
    z = D['z']; E = (D['E'] & (D['rg'] < 300))[z]; S = D['S'][z]; fw = D['fw'][z]; a, b = alege(S, E, K, t), alege(S, E, K, t, -1); med = np.where(E, 1, 0) / np.maximum(E.sum(1), 1)[:, None]; spy = fw[:, D['P'].index('SPY')]; R = {}
    for nume, f in (('deschidere', fw), ('închidere', D['cc'][z])):
        x, br, sc = banii(a - b, f, c); l = banii(a, f, c)[0]; m = (med * f).sum(1); d = l - m; s = banii(b, f, c)[0]; R[nume] = dict(x=x, l=l, m=m, d=d)
        if vorbe: print(f"intrare la {nume}: LONG+SHORT net {sh(x):.2f} (t {sh(x) * (len(x) / 252) ** .5:.1f}), fără costuri {sh(br):.2f}, {25200 * x.mean():.1f}% pe an, mișcare {100 * x.std() * 252 ** .5:.1f}%, cădere {cad(x):.1f}%, schimbă {100 * sc.mean():.0f}% pe zi, ani {an_(D, x)}\n   cele {K} cumpărate {25200 * l.mean():.1f}% pe an | media celor 300 {25200 * m.mean():.1f}% | SPY {25200 * spy.mean():.1f}% | peste medie {25200 * d.mean():.1f}% pe an (t {d.mean() / d.std() * len(d) ** .5:.1f}), ani {an_(D, d, lambda q: 25200 * q.mean())} | cele {K} vândute {25200 * s.mean():.1f}% pe an", flush=True)
    R['a'], R['b'] = a, b; return R
if __name__ == '__main__': raport(incarca(sys.argv[1], int(sys.argv[2]), int(sys.argv[3])))
