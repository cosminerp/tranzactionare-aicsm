"""Modelul M pe istorie: orice lovitură făcută de altcineva e un preț la care puteam lovi și noi (limită optimistă). Intrările: numai ce se știa cu R ms înainte."""
from ist import *
from urme import val10
NUME = ["dif_marcaj", "dif_opus", "varsta_opus", "dif_acelasi", "varsta_acelasi", "flux1", "flux10", "flux60", "flux600", "mk1", "mk5", "mk15", "mk60", "mk300", "mk1800", "D_ult", "varsta_val", "lic60", "S", "sigma", "ora", "actiune", "f10", "f60", "dif_bin", "bin_min", "varsta_marcaj"]
HZ = [10, 60, 300]
def factor_piata(W_=W, zile=53, t_zero=T0):
    """Mediana mișcării marcajului pe piețe crypto, pe grilă de o secundă: randamentul pe 10 s și 60 s."""
    n = zile * 86400; X = []
    for p in piete():
        if p in ACTIUNI: continue
        e = exec_(p, W_)
        if len(e['t']) < 40000: continue
        g = (t_zero + np.arange(0, n, 5)) * 1000; j = np.searchsorted(e['t'], g) - 1; v = np.where(j >= 0, np.log(e['mk'][np.maximum(j, 0)]), np.nan); v[(j < 0) | (g - e['t'][np.maximum(j, 0)] > 20000)] = np.nan; X.append(v.astype('f4'))
    X = np.array(X); r = {}
    for h in (10, 60): k = h // 5; d = np.full(X.shape, np.nan, 'f4'); d[:, k:] = X[:, k:] - X[:, :-k]; r[h] = (1e4 * np.nanmedian(d, axis=0)).astype('f4')
    return r
def piata(n, fac, R=278, frac=.35, W_=W, seed=0, t_zero=T0, zile=53):
    e = exec_(n, W_); t, s, p, mk, usd, fe = e['t'], e['s'].astype('i4'), e['p'], e['mk'], e['usd'], e['fel']; N = len(t)
    if N < 5000: return None
    i0, i1 = val10(e); q = np.random.default_rng(seed).random(len(i0)) < frac; i0 = i0[q]; T = t[i0]; sg = s[i0].astype('f8'); P = p[i0]; lim = T - R; a = np.searchsorted(t, lim, side='right') - 1; ok = a >= 200; i0, T, sg, P, lim, a = [v[ok] for v in (i0, T, sg, P, lim, a)]
    X = np.full((len(T), len(NUME)), np.nan, 'f4'); c = NUME.index; X[:, c("dif_marcaj")] = sg * 1e4 * np.log(mk[a] / P); X[:, c("varsta_marcaj")] = np.log10(1 + (T - t[a]) / 1000)
    lb = np.maximum.accumulate(np.where(s == 1, np.arange(N), -1)); ls = np.maximum.accumulate(np.where(s == -1, np.arange(N), -1)); op = np.where(sg > 0, ls[a], lb[a]); ac = np.where(sg > 0, lb[a], ls[a])
    for nm, j in (("opus", op), ("acelasi", ac)): X[:, c("dif_" + nm)] = np.where(j >= 0, sg * 1e4 * np.log(p[np.maximum(j, 0)] / P), np.nan); X[:, c("varsta_" + nm)] = np.log10(1 + (T - t[np.maximum(j, 0)]) / 1000)
    cu = np.r_[0, np.cumsum(s * usd)]; med = np.median(usd) * 10
    for h in (1, 10, 60, 600): b = np.searchsorted(t, lim - h * 1000, side='right'); f = sg * (cu[a + 1] - cu[b]) / med; X[:, c("flux%d" % h)] = np.sign(f) * np.log1p(np.abs(f))
    lm = np.log(mk)
    for h in (1, 5, 15, 60, 300, 1800): b = np.maximum(np.searchsorted(t, lim - h * 1000, side='right') - 1, 0); X[:, c("mk%d" % h)] = sg * 1e4 * (lm[a] - lm[b])
    # ultimul val terminat înainte de lim: cât de departe a ajuns de marcajul lui
    dd = s * 1e4 * np.log(p / mk); X[:, c("D_ult")] = sg * s[a] * dd[a]; X[:, c("varsta_val")] = X[:, c("varsta_marcaj")]
    lic = np.isin(fe, [i for i, x in enumerate(e['nume_fel']) if 'iquid' in x]); cl = np.r_[0, np.cumsum(s * lic * usd)]; b = np.searchsorted(t, lim - 60000, side='right'); f = sg * (cl[a + 1] - cl[b]) / med; X[:, c("lic60")] = np.sign(f) * np.log1p(np.abs(f))
    # spread și abatere: din trecut
    dz = np.abs(1e4 * np.log(p / mk)); k = np.isfinite(dz); al = .5 ** (1 / 500); X[:, c("S")] = (lfilter([1 - al], [1, -al], np.where(k, np.minimum(dz, 200), 0))[a]).astype('f4')
    m0 = t_zero // 60; mi = t // 60000 - m0; M = np.full(zile * 1440 + 2, np.nan); M[np.clip(mi, 0, len(M) - 1)] = lm; ff = np.maximum.accumulate(np.where(np.isfinite(M), np.arange(len(M)), 0)); M = M[ff]; r = np.r_[0, np.diff(M)] * 1e4; r[~np.isfinite(r)] = 0; al = .5 ** (1 / 30); sig = np.sqrt(lfilter([1 - al], [1, -al], np.minimum(r ** 2, 1e6))); X[:, c("sigma")] = sig[np.clip(lim // 60000 - m0 - 1, 0, len(sig) - 1)]
    X[:, c("ora")] = (T // 1000 % 86400) / 3600; X[:, c("actiune")] = n in ACTIUNI; g = np.clip((lim // 1000 - t_zero) // 5, 0, len(fac[10]) - 1)
    for h in (10, 60): X[:, c("f%d" % h)] = sg * fac[h][g]
    f = '<lucru>/date/formator/PF_%sUSD_binance.csv.gz' % n
    if os.path.exists(f):                                      # ultimul minut Binance închis înainte de lim, cu diferența obișnuită (60 min)
        z = np.load(W_ + 'PF_%sUSD.npz' % n); bc, bo = z['bc'], z['bo']; L = np.log(bc); u = mi; ob = 1e4 * (lm - L[np.clip(u - 1, 0, len(L) - 1)]); kk = np.isfinite(ob) & (u >= 1); so = np.bincount(u[kk], ob[kk], len(L)); no = np.bincount(u[kk], minlength=len(L)); al = .5 ** (1 / 60); y = np.where(no > 0, so / np.maximum(no, 1), 0); B = lfilter([1], [1, -al], y) / np.maximum(lfilter([1], [1, -al], (no > 0).astype(float)), 1e-9); v = np.clip(lim // 60000 - m0 - 1, 1, len(L) - 1); X[:, c("dif_bin")] = sg * 1e4 * (L[v] + B[v - 1] / 1e4 - np.log(P)); X[:, c("bin_min")] = sg * 1e4 * (L[v] - L[v - 1])
    Y = np.full((len(T), len(HZ)), np.nan, 'f4'); jb, js = np.flatnonzero(s == 1), np.flatnonzero(s == -1)
    for h_, h in enumerate(HZ):
        for v, j in ((1, js), (-1, jb)):
            k = np.flatnonzero(sg == v); q = np.searchsorted(t[j], T[k] + h * 1000); g = q < len(j); k, q = k[g], q[g]; g = t[j[q]] - T[k] - h * 1000 <= max(30000, h * 200); k, q = k[g], q[g]; Y[k, h_] = v * 1e4 * np.log(p[j[q]] / P[k]) - 12
    return X, Y, T, np.minimum(usd[i0], 300.).astype('f4')
if __name__ == "__main__":
    import time; t0 = time.time(); fac = factor_piata(); np.savez('<lucru>/s_vanator/lucru/factor.npz', f10=fac[10], f60=fac[60]); print('factor', round(time.time() - t0, 1), flush=True); A = []; pp = piete()
    for i, n in enumerate(pp):
        r = piata(n, fac)
        if r is None: continue
        A.append((*r, np.full(len(r[2]), i, 'i2')))
    X, Y, T, U, I = [np.concatenate([a[k] for a in A]) for k in range(5)]; o = np.argsort(T, kind='stable'); np.savez('<lucru>/s_vanator/lucru/M_dev.npz', X=X[o], Y=Y[o], T=T[o], U=U[o], I=I[o], nume=np.array(pp)); print(X.shape, 'net mediu', np.nanmean(Y, 0).round(1), round(time.time() - t0, 1))
