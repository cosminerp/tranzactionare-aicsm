"""Adaugat dupa: aceeasi simulare, plus o zi ca 10.10.2025 care poate cadea oricand (in medie una la 4,5 ani), peste pozitiile unei zile oarecare. Pierderea = media dintre inchiderea orei si minimul orei.   greu python3 -W ignore soc.py"""
import sys, warnings; warnings.filterwarnings('ignore'); sys.path[:0] = ['<lucru>/comun', '<lucru>/s_convingere/lucru']
import json, numpy as np, pandas as pd, comun as C, contextlib, io
with contextlib.redirect_stdout(io.StringIO()): import kelly as K
O = '<lucru>/s_convingere/lucru/'; z = np.load(O + 'portofoliu.npz'); T, sim = z['T'].astype(float), z['sim']; f = ('kraken_orar.csv.gz', 'kraken_scoase_orar.csv.gz')
def tot(k): x = pd.concat([C.panou(q, [k])[k] for q in f], axis=1); return x.loc[:, ~x.columns.duplicated()]
c, l = tot('c'), tot('l'); b = c.loc['2025-10-10 19:00']; m, j = c.loc['2025-10-10 20:00':'2025-10-11 06:00'] / b - 1, l.loc['2025-10-10 20:00':'2025-10-11 06:00'] / b - 1; m, j = (x.reindex(columns=sim).apply(lambda q: q.fillna(x.median(axis=1))).to_numpy() for x in (m, j))
inch = np.minimum((m @ T.T).min(0), 0); mini = np.minimum((j @ np.where(T > 0, T, 0).T + m @ np.where(T < 0, T, 0).T).min(0), 0); sf = m[-1] @ T.T; mij = (inch + mini) / 2; np.savez(O + 'soc.npz', inch=inch, mini=mini, sfarsit=sf); e, r, jos, g = K.e, K.r, K.jos, K.g
def drumuri(f_, s_dim, s_adev, p=1 / 1625, plafon=10., ns=20000, zile=365, seed=11):
    rng = np.random.default_rng(seed); m_ = f_ * s_dim / K.sa; i = rng.integers(0, len(r) - 20, (ns, zile // 20 + 1)); ix = (i[..., None] + np.arange(20)).reshape(ns, -1)[:, :zile]; sv = np.broadcast_to(np.asarray(s_adev, float), (ns,)) * K.sa / 365; so = rng.random((ns, zile)) < p; v, mn, viu, li = np.ones(ns), np.ones(ns), np.ones(ns, bool), np.zeros(ns, bool); o = {}
    for d in range(zile):
        q = ix[:, d]; G = m_ * g[q]; mm = m_ * np.minimum(1, plafon / G); G = np.minimum(G, plafon); x = mm * (e[q] + sv) - K.CR * G * np.abs(mm * (e[q] + sv)); lo = mm * jos[q]; s = so[:, d]; lo = np.where(s, np.minimum(lo, mm * mij[q]), lo); x = np.where(s, mm * np.minimum(sf[q], 0), x); L = viu & (1 + lo <= .05 * G); li |= L; x = np.where(L, -.97, x); mn = np.minimum(mn, np.where(viu, v * np.maximum(1 + np.minimum(lo, x), 0), mn)); v = np.where(viu, v * np.maximum(1 + x, 0), v); viu &= ~(v < .1) & ~L
        if d + 1 in (30, 90, 365): o[d + 1] = dict(jum=round(100 * float((mn <= .5).mean()), 1), golit=round(100 * float(((mn <= .1) | li).mean()), 2), minus=round(100 * float((v < 1).mean()), 1), mediana=round(float(np.median(v)), 3))
    return o
inc = np.random.default_rng(3).normal(.66, .28, 20000); R = {}
for p, et in ((0, 'fara soc'), (1 / 1625, 'cu soc')):
    for t in (.25, .5, 1., 1.5, 2.): R[f'{et} {t}'] = q = drumuri(t, .66, inc, p); print(et, t, q, flush=True)
json.dump(R, open(O + 'soc.json', 'w'), indent=1)
