"""Arborii ca ceas al intrărilor. python3 cod/ceas.py alege | examen <θ>"""
import sys; ALEGEREA_MEA = list(sys.argv); sys.path.insert(0, './arbori_monede/cod'); sys.path.insert(0, './strateg/cod')
import inspect, importlib
import motor_minim as MM, motor_plus as MP
from motor_plus import *
src = inspect.getsource(MM.fuga2); a = "mu = D.mutari(usd, h, D.BANDA, prag);"; assert src.count(a) == 1
src = src.replace("def fuga2(Z, r=99., jos=1., prag=10., volum=True):\n    h, S = {}, []", "def fuga4(Z, r=99., jos=1., prag=10., tol=.0, G=None, teta=.6, rabdare=2):\n    h, S, ast = {}, [], {}").replace(a, a + " lim3 = {p: r * V0 / (2 * vo.get(p, .05) * 7 ** .5) for p in h}; taiate = {p: u for p, u in usd.items() if p in h and abs(h[p]) > (1 + tol) * lim3[p]}; mu = {**mu, **{p: u for p, u in taiate.items() if p not in mu}}; am = amana(mu, h, taiate, None if G is None else G[d], teta, rabdare, ast); AM.append((len(am), len(mu))); mu = {p: u for p, u in mu.items() if p not in am};"); AM = []
def amana(mu, h, taiate, g, teta, rabdare, ast):
    if g is None: return set()
    o = set()
    for p, u in mu.items():
        if p in bare or p in taiate: continue
        x = g[B.ps[p]]; s = np.sign(u - h.get(p, 0.))
        if x * s < -teta and ast.get(p, 0) < rabdare: o.add(p); ast[p] = ast.get(p, 0) + 1
        else: ast[p] = 0
    for p in list(ast):
        if p not in mu: ast[p] = 0
    return o
assert 'def fuga4' in src; exec(src)
import pandas as pd
Wa = pd.read_pickle(L + 'pondere_agent.pkl'); na = pd.read_pickle(L + 'net_agent.pkl')
def pune(W, net_):
    w = np.zeros((len(B.iq), len(B.sim))); t = B.iq.get_indexer(W.index); ok = t >= 0
    for p in W.columns:
        if p in B.ps: w[t[ok], B.ps[p]] = np.nan_to_num(W[p].to_numpy()[ok])
    MP.w, MP.net, MP.ST = w, net_, float(net_['2022-07-13':'2024-12-31'].std())
def scoruri(ani=range(2020, 2027)):
    M2 = importlib.import_module('strica2'); Dd = M2.date(); r, s = M2.arb(1, ani); i = np.searchsorted(Dd['rows'], r); z, ac = Dd['zi'][i], Dd['ac'][i]; kr = Dd['a']['kraken'][ac]; t = B.iq.get_indexer(Dd['T'][z] + pd.Timedelta(days=1)); G = np.zeros((len(B.iq), len(B.sim))); ok = np.array([k in B.ps for k in kr]) & (t >= 0); G[t[ok], [B.ps[k] for k in kr[ok]]] = s[ok]; return G
def numai(b, a, z): x = b.net[a:z]; e = x.cumsum(); return dict(sharpe=round(float(x.mean() / x.std() * 365 ** .5), 2), scadere=round(100 * float((e.cummax().clip(lower=0) - e).max()), 1), cost=round(36500 * float(b.cost[a:z].mean()), 1))
pune_agentul(None, None); Z0 = zilele(D.COMPANII); par = .25; n = ((1 - par) ** 2 + par ** 2 + 2 * par * (1 - par) * .2) ** .5; pune(Wa, na); Z = plus(Z0, (1 - par) / n, par / n * TINTA_ZI); k = dict(r=.03, jos=200., prag=100.); G = scoruri(); print('scoruri nenule pe zi', round(float((G[B.iq >= '2022-07-13'] != 0).sum(1).mean()), 1), flush=True)
if ALEGEREA_MEA[1] == 'alege':
    b = fuga4(Z, **k); print('fără ceas', numai(b, '2022-07-13', '2024-12-31'), flush=True)
    for teta in (.4, .6, .8): AM.clear(); c = fuga4(Z, G=G, teta=teta, **k); q = np.array(AM[:int((c.index <= '2024-12-31').sum())]); print('θ', teta, numai(c, '2022-07-13', '2024-12-31'), 'amânate pe zi', round(q[:, 0].mean(), 2), 'din', round(q[:, 1].mean(), 1), {y: round(float(c.net[c.index.year == y].mean() / c.net[c.index.year == y].std() * 365 ** .5), 2) for y in (2022, 2023, 2024)}, flush=True)
    c = fuga4(Z, G=-G, teta=.6, **k); print('pe dos (martor), θ 0.6', numai(c, '2022-07-13', '2024-12-31'))
else:
    teta = float(ALEGEREA_MEA[2]); b = fuga4(Z, **k); c = fuga4(Z, G=G, teta=teta, **k)
    for et, x in (('fără ceas', b), ('cu ceas', c)): print(et, '| 2022–2024', numai(x, '2022-07-13', '2024-12-31'), '| 2025–2026', numai(x, '2025-01-01', '2026-12-23'), '| tot', numai(x, '2022-07-13', '2026-12-23'), {y: round(float(x.net[x.index.year == y].mean() / x.net[x.index.year == y].std() * 365 ** .5), 2) for y in range(2022, 2027)}, flush=True)
