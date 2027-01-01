"""Regula întreagă a contului curajos (plafon strict 3%, minimum 200 USD, 1% din volum), cu Strategul de azi și cu amestecul, la același sfert din risc. Regula scrisă la 16:30, înainte de cifre: intră dacă Sharpe-ul pe tot nu e mai mic decât cu Strategul de azi, în 2025–2026 nu scade cu peste 0,05 și scăderea maximă nu crește."""
import sys; sys.path.insert(0, './arbori_monede/cod'); sys.path.insert(0, './strateg/cod')
import inspect
import motor_minim as MM, motor_plus as MP
from motor_plus import *
E_ = dict(D_motor=D)
src = inspect.getsource(MM.fuga2); a = "mu = D.mutari(usd, h, D.BANDA, prag);"; assert src.count(a) == 1
src = src.replace("def fuga2(Z, r=99., jos=1., prag=10., volum=True):", "def fuga3(Z, r=99., jos=1., prag=10., tol=.0):").replace(a, a + " lim3 = {p: r * V0 / (2 * vo.get(p, .05) * 7 ** .5) for p in h}; taiate = {p: u for p, u in usd.items() if p in h and abs(h[p]) > (1 + tol) * lim3[p] and p not in mu}; mu = {**mu, **taiate};"); exec(src)
import importlib; S2 = importlib.import_module('examen_arbori'); from seif import pondere
Dd = S2.date(); K = S2.kraken(Dd); o = S2.serii(Dd, K); d = slice('2022-07-13', '2024-12-31'); W_ = {k: pondere(Dd, v[1], v[2]) for k, v in o.items()}; y = {k: v[0] for k, v in o.items()}; sn, sd, sg = (float(y[k][d].std()) for k in 'NDG')
Wa = W_['N'].div(sn).add(W_['D'].div(sd), fill_value=0); na = y['N'] / sn + y['D'] / sd; sa = float(na[d].std()); Wm = Wa.div(sa).add(W_['G'].div(sg), fill_value=0); nm = na / sa + y['G'].reindex(na.index).fillna(0) / sg; print('constante', dict(sn=sn, sd=sd, sg=sg, sa=sa, sm=float(nm[d].std())), flush=True)
Wm.to_pickle('./arbori_monede/lucru/pondere_amestec.pkl'); nm.to_pickle('./arbori_monede/lucru/net_amestec.pkl')
def pune(W, net_):
    w = np.zeros((len(B.iq), len(B.sim))); t = B.iq.get_indexer(W.index); ok = t >= 0
    for p in W.columns:
        if p in B.ps: w[t[ok], B.ps[p]] = np.nan_to_num(W[p].to_numpy()[ok])
    MP.w, MP.net, MP.ST = w, net_, float(net_['2022-07-13':'2024-12-31'].std())
pune_agentul(None, None); Z0 = zilele(D.COMPANII); k = dict(r=.03, jos=200., prag=100.); par = .25; n = ((1 - par) ** 2 + par ** 2 + 2 * par * (1 - par) * .2) ** .5
for nume, W, net_ in (('Strategul de azi', Wa, na), ('Strategul + arborii', Wm, nm)):
    pune(W, net_); b = fuga3(plus(Z0, (1 - par) / n, par / n * TINTA_ZI), **k); b.to_pickle(f'./arbori_monede/lucru/cont_{"azi" if W is Wa else "amestec"}.pkl'); q = arata(b); print(nume, scurt(b), '| cost pe an', round(36500 * float(b.cost.mean()), 1), '| expunere', round(float(b.brut.mean()), 2), '| pe an', {x: q[x]['pe_an'] for x in q}, '| zi rea', q['tot']['zi_rea'], flush=True)
