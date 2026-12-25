"""Îngheață modelele M (antrenate pe TOT DEV-ul) înainte de TEST: M pe istorie (net la 60 s, ieșire imediată; și limita optimistă în așteptare nu se folosește) și M pe flux (imediat 60 s, în așteptare 60 s)."""
import numpy as np, pickle, hashlib
from sklearn.ensemble import HistGradientBoostingRegressor as G, HistGradientBoostingClassifier as C
D = '<lucru>/s_vanator/lucru/'; O = '<lucru>/s_vanator/livrare/modele/'; K = dict(max_iter=250, learning_rate=.06, max_leaf_nodes=31, min_samples_leaf=400, l2_regularization=10., random_state=0)
z = np.load(D + 'M_dev.npz'); X, Y = z['X'], z['Y']; M = {}
for c, h in enumerate((10, 60, 300)):
    y = Y[:, c]; a = np.random.default_rng(1).permutation(np.flatnonzero(np.isfinite(y)))[:500000]; M[h] = (G(**K).fit(X[a], np.clip(y[a], -150, 150)), C(**{**K, 'max_iter': 200}).fit(X[a], y[a] > 0))
pickle.dump(M, open(O + 'm_istorie.pkl', 'wb')); z = np.load(D + 'M_flux.npz'); X, Y, um = z['X'], z['Y'], z['um']; F = {}
for c, nm in ((1, 'imediat60'), (2, 'asteptare60')):
    y = Y[:, c]; a = np.random.default_rng(1).permutation(np.flatnonzero(um & np.isfinite(y)))[:500000]; F[nm] = (G(max_iter=200, learning_rate=.05, max_leaf_nodes=31, min_samples_leaf=300, l2_regularization=10., random_state=0).fit(X[a], np.clip(y[a], -150, 150)), C(max_iter=150, learning_rate=.05, max_leaf_nodes=31, min_samples_leaf=300, l2_regularization=10., random_state=0).fit(X[a], y[a] > 0))
pickle.dump(F, open(O + 'm_flux.pkl', 'wb'))
for f in ('m_istorie.pkl', 'm_flux.pkl'): print(f, hashlib.sha256(open(O + f, 'rb').read()).hexdigest()[:16])
