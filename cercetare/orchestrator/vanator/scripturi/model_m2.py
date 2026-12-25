"""M cu ieșire în așteptare, limita optimistă: intrare imediată la prețul la care a lovit altcineva, ieșire la prețul următoarei tranzacții de ACEEAȘI parte după h (ca și cum am fi mereu primii la rând), 8 pb costuri."""
from ist import *
from urme import val10
import trasaturi as TR
from sklearn.ensemble import HistGradientBoostingRegressor as G
import time
if __name__ == "__main__":
    z = np.load('<lucru>/s_vanator/lucru/M_dev.npz'); X, T, U, I, nume = z['X'], z['T'], z['U'], z['I'], [str(x) for x in z['nume']]; HZ = [10, 60, 300]; Y = np.full((len(T), 3), np.nan, 'f4')
    # refac prețul și partea din trăsături nu se poate; recitesc execuțiile cu aceeași alegere (aceeași sămânță)
    f = np.load('<lucru>/s_vanator/lucru/factor.npz'); o0 = 0; YY = []; TT = []; II = []
    for i, n in enumerate(nume):
        e = exec_(n); t, s, p = e['t'], e['s'].astype('i4'), e['p']; N = len(t)
        if N < 5000: continue
        i0, i1 = val10(e); q = np.random.default_rng(0).random(len(i0)) < .35; i0 = i0[q]; a = np.searchsorted(t, t[i0] - 278, side='right') - 1; i0 = i0[a >= 200]; y = np.full((len(i0), 3), np.nan, 'f4'); sg = s[i0]; jb, js = np.flatnonzero(s == 1), np.flatnonzero(s == -1)
        for c, h in enumerate(HZ):
            for v, j in ((1, jb), (-1, js)):
                k = np.flatnonzero(sg == v); q = np.searchsorted(t[j], t[i0[k]] + h * 1000); g = q < len(j); k, q = k[g], q[g]; g = t[j[q]] - t[i0[k]] - h * 1000 <= max(30000, h * 200); k, q = k[g], q[g]; y[k, c] = v * 1e4 * np.log(p[j[q]] / p[i0[k]]) - 8
        YY.append(y); TT.append(t[i0]); II.append(np.full(len(i0), i))
    YY, TT, II = np.concatenate(YY), np.concatenate(TT), np.concatenate(II); o = np.argsort(TT, kind='stable'); assert (TT[o] == T).all(); Y = YY[o]; zi = (T // 1000 - T0) // 86400; tr, ca, te = zi < 31, (zi >= 31) & (zi < 42), zi >= 42
    for h in range(3):
        y = Y[:, h]; ok = np.isfinite(y); a = np.random.default_rng(1).permutation(np.flatnonzero(tr & ok))[:400000]; g = G(max_iter=250, learning_rate=.06, max_leaf_nodes=31, min_samples_leaf=400, l2_regularization=10., random_state=0).fit(X[a], np.clip(y[a], -150, 150)); print("orizont", HZ[h], "net mediu fără alegere", round(float(np.nanmean(y)), 1))
        for nm, k in (("1-11.11", ca & ok), ("12-22.11", te & ok)):
            k = np.flatnonzero(k); m = g.predict(X[k]); d = zi[k] - zi[k].min(); nd = int(d.max()) + 1
            for q in (0, 5, 10, 20):
                s = m >= q
                if s.sum() < 20: continue
                v = np.bincount(d[s], y[k][s] * U[k][s] / 1e4, nd); print("   %s calculat >= %2d: %7.1f/zi, a ieșit %6.1f pb (mediana %6.1f), USD/zi %7.2f, t zile %5.1f" % (nm, q, s.sum() / nd / .35, y[k][s].mean(), np.median(y[k][s]), v.mean() / .35, v.mean() / (v.std(ddof=1) / np.sqrt(nd) + 1e-9)))
