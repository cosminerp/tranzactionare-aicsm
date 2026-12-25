"""Adaugat dupa: cat de sus urca siguranta si cat se adevereste. Pentru fiecare an, castigul asteptat pe risc se invata numai din anii dinainte (micsorat cu ani/(ani+4)), siguranta = Phi(mu/sd); se compara cu cate tranzactii au iesit pe plus.   greu python3 -W ignore zis_iesit.py"""
import json, sys, warnings; warnings.filterwarnings('ignore'); sys.path.insert(0, '<lucru>/s_convingere/lucru')
import numpy as np, pandas as pd; from scipy.stats import norm; from trepte import tranzactii
R = {}
for et, inv, pr, tarie in (('model 2', 'M2_bin', 'M2_kr', True), ('modelul A', 'A_bin', 'A_kr', True), ('trend saptamanal', 'TS_bin', 'TS_kr', False), ('trend BTC/ETH', 'TB', 'TB', False)):
    a, b = tranzactii(inv), tranzactii(pr); o = []
    for an in range(2022, 2027):
        t = a[a.zi + np.timedelta64(8, 'D') < np.datetime64(f'{an}-01-01')]; q = b[pd.DatetimeIndex(b.zi).year == an]
        if not len(q) or len(t) < 300: continue
        n = (t.zi.max() - t.zi.min()) / np.timedelta64(365, 'D'); s = n / (n + 4); x, g = t.x.to_numpy(), t.g.to_numpy(); be = np.cov(x, g)[0, 1] / x.var() if tarie else 0.; al = g.mean() - be * x.mean(); mu = s * (al + be * q.x.to_numpy()); o.append(pd.DataFrame({'an': an, 'p': norm.cdf(mu / g.std()), 'plus': q.net.to_numpy() > 0, 'net': q.net.to_numpy(), 'mu': mu * q.s7.to_numpy(), 'g': q.g.to_numpy()}))
    o = pd.concat(o); gr = pd.cut(o.p, [0, .48, .49, .5, .51, .52, .53, .54, .56, 1]); T = o.groupby(gr, observed=True).agg(n=('p', 'size'), zis=('p', 'mean'), iesit=('plus', 'mean'), asteptat_pb=('mu', lambda x: 1e4 * x.mean()), iesit_pb=('net', lambda x: 1e4 * x.mean())); T['zis'] *= 100; T['iesit'] *= 100
    print('\n' + et, 'maxim zis %.1f%%' % (100 * o.p.max())); print(T.round(1).to_string()); R[et] = {str(k): v for k, v in T.round(2).to_dict('index').items()}
for f in ('M2_bin', 'M2_kr', 'A_bin', 'A_kr'):
    t = tranzactii(f); r = t.groupby('d').x.rank(pct=True); print(f, {et: (int(k.sum()), '+%.1f%%' % (100 * (t.net[k] > 0).mean()), 'net %.0f pb' % (1e4 * t.net[k].mean()), 'pe risc %.3f' % t.g[k].mean()) for et, k in (('sus 20%', r > .8), ('sus 10%', r > .9), ('sus 5%', r > .95), ('sus 2%', r > .98))}); R[f + ' varf'] = {et: [int(k.sum()), float((t.net[k] > 0).mean()), float(t.net[k].mean())] for et, k in (('20', r > .8), ('10', r > .9), ('5', r > .95), ('2', r > .98))}
json.dump(R, open('<lucru>/s_convingere/lucru/zis_iesit.json', 'w'), indent=1, ensure_ascii=False, default=float)
