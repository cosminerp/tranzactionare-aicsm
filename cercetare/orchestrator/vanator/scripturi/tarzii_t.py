import pandas as pd, numpy as np
D = pd.read_pickle('<lucru>/s_vanator/lucru/tarzii.pkl'); D['aJ'] = D.J.abs()
for J0 in (20, 30, 40):
    Y = D[D.aJ >= J0]
    for c in ("nF", "n10", "n60", "n300"):
        y = Y[c].dropna(); m = y.mean(); u, i = np.unique(Y.z[y.index], return_inverse=True); se = np.sqrt((np.bincount(i, y - m) ** 2).sum()) / len(y); q = y[y < y.quantile(.95)]; print("|J|>=%d %-4s: n=%d (%.1f/zi pe 16 piețe) net %5.1f pb, t pe zile %4.1f, mediana %5.1f, fără cele mai bune 5%%: %5.1f" % (J0, c, len(y), len(y) / 19, m, m / se, y.median(), q.mean()))
