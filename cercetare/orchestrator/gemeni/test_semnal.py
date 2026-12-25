"""Probe: funcția pură dă aceleași intrări și ieșiri ca motorul pe TEST (dacă există lucru/test.pkl) și respectă paza. Rulare: python3 test_semnal.py"""
import os, sys, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from semnal import *
def proba_paza():
    r = np.random.default_rng(0); t = np.arange(700) * 300 + 1.8e9 // 3600 * 3600; x = r.normal(0, 3e-4, 700); acum = t[-1] + 300; z = np.zeros(30); k = dict(jum_a=2., jum_b=1., rate_a=z, rate_b=z, spread_a=4., spread_b=2.)
    assert intrare(t, x, acum, 1e-3, **k) is None                                    # 10 pb: sub cost
    o = intrare(t, x, acum, 60e-4, **k); assert o['p'] == -1 and abs(o['mu_pb'] - (o['abatere_pb'] - 30)) < 1e-9   # 60 pb: A scump, se vinde A
    assert intrare(t, x, acum, -60e-4, **k)['p'] == 1; assert intrare(t, x, acum, 600e-4, **k) is None            # peste 500 pb: eveniment
    assert intrare(t, x, acum, 60e-4, **dict(k, spread_a=150.)) is None; f = np.full(30, 1e-4); o = intrare(t, x, acum, 20e-4, **dict(k, rate_a=f)); assert o and abs(o['finantare_pb'] - 48) < 1e-9
    y = x.copy(); y[-12:] += 1; h = acum // 3600 * 3600; assert reper(t, y, h) == reper(t[t < h], y[t < h], h) and reper(t[:100], x[:100], t[100]) is None; assert iesire(t, x, acum, 0., 1, z, z, -151., 150.) == 'stop'
def proba_reproducere():
    f = '<lucru>/s_gemeni/lucru/test.pkl'
    if not os.path.exists(f): return 'sărită: lipsește ' + f
    sys.path.insert(0, '<lucru>/s_gemeni/lucru'); import warnings; warnings.simplefilter('ignore'); import pandas as pd; from baza import finantare; rez, QS = pd.read_pickle(f); T = rez['H1']['2_aur_fond|GLDX-XAU']['imediat_T'][0]; q = QS['GLDX-XAU']; t, x = q['t'], q['x']; F = finantare(['GLDX', 'XAU']); of = (F.index - pd.Timestamp(0)).total_seconds().to_numpy(); fa, fb = F.iloc[:, 0].to_numpy(), F.iloc[:, 1].to_numpy(); L = q['L']
    ra = lambda i: (fa[:np.searchsorted(of, t[i], 'right')], fb[:np.searchsorted(of, t[i], 'right')]); ist = lambda i: (t[max(0, i - 700):i + 1], x[max(0, i - 700):i + 1]); n = 0
    for r in T.itertuples():
        i = r.i; o = intrare(*ist(i), t[i], x[i], L[0].hs[i], L[1].hs[i], *ra(i), 2 * L[0].jum[i], 2 * L[1].jum[i]); assert o and o['p'] == r.p and abs(o['mu_pb'] - (r.asteptat_pb - r.cost_ast_pb)) < 1e-6, r
        b = i - 1
        while b > 0 and not np.isfinite(x[b]): b -= 1
        if r.motiv == 'tinta': j = r.j; assert iesire(*ist(j), t[j], x[j], r.p, *ra(j), 0., 1e9) == 'tinta', r
        n += 1
    # între tranzacții nu apare nimic în plus: 400 de clipe la întâmplare din afara pozițiilor
    liber = np.ones(len(t), bool)
    for r in T.itertuples(): liber[r.i:r.q + 1] = False
    c = np.flatnonzero(liber & np.isfinite(x) & (t >= (pd.Timestamp('2026-10-01') - pd.Timestamp(0)).total_seconds())); c = np.random.default_rng(1).choice(c, 400, replace=False); assert not any(intrare(*ist(i), t[i], x[i], L[0].hs[i], L[1].hs[i], *ra(i), 2 * L[0].jum[i], 2 * L[1].jum[i]) for i in c); return f'{n} intrări și ieșiri identice cu motorul; 400 de clipe libere fără semnal'
if __name__ == '__main__': proba_paza(); print('paza: bună'); print('reproducere:', proba_reproducere())
