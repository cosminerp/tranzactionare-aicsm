"""M pe istoria DEV: antrenat 1-31.10, ales pragul pe 1-11.11, judecat pe 12-22.11. Întrebarea: există lovituri la 278 ms cu net calculat > 0 care ies chiar pe plus?"""
import numpy as np, sys, time
from sklearn.ensemble import HistGradientBoostingRegressor as G, HistGradientBoostingClassifier as C
z = np.load('<lucru>/s_vanator/lucru/M_dev.npz'); X, Y, T, U, I, nume = z['X'], z['Y'], z['T'], z['U'], z['I'], z['nume']; T0 = 1790812800; zi = (T // 1000 - T0) // 86400
tr, ca, te = zi < 31, (zi >= 31) & (zi < 42), zi >= 42; H = [10, 60, 300]; t0 = time.time()
def zile(y, u, d, nd):
    s = np.bincount(d, y * u / 1e4, nd); return s
for h in range(3):
    y = Y[:, h]; ok = np.isfinite(y); a = np.flatnonzero(tr & ok); a = np.random.default_rng(1).permutation(a)[:400000]
    g = G(max_iter=250, learning_rate=.06, max_leaf_nodes=31, min_samples_leaf=400, l2_regularization=10., random_state=0).fit(X[a], np.clip(y[a], -150, 150)); c = C(max_iter=200, learning_rate=.06, max_leaf_nodes=31, min_samples_leaf=400, l2_regularization=10., random_state=0).fit(X[a], y[a] > 0)
    for nm, k in (("calibrare 1-11.11", ca & ok), ("judecată 12-22.11", te & ok)):
        k = np.flatnonzero(k); m = g.predict(X[k]); pr = c.predict_proba(X[k])[:, 1]; d = zi[k] - zi[k].min(); nd = int(d.max()) + 1; print("orizont %3d s, %s: corelație calculat-ieșit %.3f" % (H[h], nm, np.corrcoef(m, np.clip(y[k], -150, 150))[0, 1]))
        for q in (-15, -10, -5, 0, 2, 5, 10, 20):
            s = m >= q
            if s.sum() < 20: print("   net calculat >= %3d: %d" % (q, s.sum())); continue
            v = zile(y[k][s], U[k][s], d[s], nd); print("   net calculat >= %3d: %7.1f/zi, a ieșit net %6.1f pb (mediana %6.1f), calculat %5.1f, siguranță zisă %.0f%% ieșită %.0f%%, USD/zi %6.2f, t zile %5.1f, piețe %d" % (q, s.sum() / nd / .35, y[k][s].mean(), np.median(y[k][s]), m[s].mean(), 100 * pr[s].mean(), 100 * (y[k][s] > 0).mean(), v.mean() / .35, v.mean() / (v.std(ddof=1) / np.sqrt(nd) + 1e-9), len(np.unique(I[k][s]))))
    print(round(time.time() - t0), 's', flush=True)
