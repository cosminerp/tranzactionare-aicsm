"""Testele motorului: python3 test_formator.py (câteva secunde)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from formator import Formator, JOS, SUS, scor, alege_k
from bursa_simulata import Bursa
PF = 'PF_TEST'; ADM = dict(ad_med_bid=1e5, ad_med_ask=1e5)
def nou(lat=250, param=None, cota=None):
    M = Formator({PF: .01}, param, cota); B = Bursa(M, PF, .01, lat); B.marime(0, 10.0, 5.0, 0.0); B.binance(-4000, 100.05); B.cotatie(0, 10000, 10010, 1e5, 1e5, **ADM); return M, B
def rel(a, b): return abs(a - b) <= 1e-9 * max(1, abs(b))

# 1. prețul de intrare: min(100,00·(1−7 pb) = 99,93; 100,05·(1−(5+2·5) pb) = 99,8999) → 99,89; la vânzare max(100,17007; 100,2001) → 100,21
M, B = nou(); B.pana_la(250); assert B.viu[JOS][0] == 9989 and B.viu[SUS][0] == 10021
# 2. înainte de latență nu există umplere; după ea, da, numai dacă trece strict prin noi
M, B = nou(); B.tranzactie(100, 'S', 9980, 5); assert not B.umpleri; B.tranzactie(300, 'S', 9989, 5); assert not B.umpleri; B.tranzactie(310, 'S', 9988, 5); assert len(B.umpleri) == 1 and rel(B.umpleri[0][3], 99.89)
# 3. cantitatea: cel mult cât s-a tranzacționat, cel mult ordinul
M, B = nou(); B.tranzactie(300, 'S', 9980, .4); assert rel(B.umpleri[0][4], .4); B.tranzactie(301, 'S', 9980, 50); assert abs(sum(u[4] for u in B.umpleri) - 100 / 100.05) < 1e-6
# 4. ieșirea așteaptă la cel mai bun ask, nu sub F
B.pana_la(900); assert B.viu[SUS][3] is True and B.viu[SUS][0] == 10010
# 5. stocul mărește distanța și respectă plafonul de 300 USD
M, B = nou(); t = 300
for _ in range(12): B.tranzactie(t, 'S', 9000, 50); t += 1500; B.cotatie(t, 10000, 10010, 1e5, 1e5, **ADM); t += 1500
assert M.P[PF].poz * 100.05 <= 301 and M.P[PF].poz * 100.05 > 280; assert B.viu[JOS] is None
# 6. retragere: Binance cade 11 pb în 3 s → fără cumpărare; după pauză ordinul revine
M, B = nou(); B.binance(4000, 99.94); B.pana_la(4300); assert B.viu[JOS] is None and B.viu[SUS] is not None; B.binance(7500, 99.95); B.pana_la(8600); assert B.viu[JOS] is not None
# 7. registrul de partea noastră se golește → ne retragem
M, B = nou(param=dict(gol=.4)); B.pana_la(300); B.cotatie(2000, 10000, 10010, 3e4, 1e5, **ADM); B.pana_la(2300); assert B.viu[JOS] is None and B.viu[SUS] is not None
# 8. post-only: dacă piața a coborât sub ordinul aflat în zbor, bursa îl refuză
M, B = nou(); B.cotatie(100, 9970, 9985, 1e5, 1e5, **ADM); B.pana_la(250); assert B.viu[JOS] is None or B.viu[JOS][0] < 9985
# 9. un ordin real ajuns la prețul nostru înainte să plecăm ne umple
M, B = nou(1000); B.pana_la(1000); B.cotatie(3000, 9970, 9985, 1e5, 1e5, **ADM); assert B.umpleri and B.umpleri[0][2] == 2
# 10. deschide=False: numai închideri; cota zilnică atinsă: la fel
M, B = nou(); M.deschide = False; B.cotatie(1500, 10001, 10011, 1e5, 1e5, **ADM); B.pana_la(1800); assert B.viu[JOS] is None and B.viu[SUS] is None
M, B = nou(cota={PF: 50.0}); B.tranzactie(300, 'S', 9980, 50); B.cotatie(2000, 10000, 10010, 1e5, 1e5, **ADM); B.pana_la(3000); assert B.viu[JOS] is None and B.viu[SUS][3] is True
# 11. poziție veche: după 4 h ieșirea coboară la F, după 24 h cere ieșire imediată
M, B = nou(); B.tranzactie(300, 'S', 9980, 5); h = 3600000; B.binance(4 * h + 1000, 100.05); B.pana_la(4 * h + 2000); assert B.viu[SUS][0] == 10005; assert M.iese_imediat(PF, 23 * h) == 0 and M.iese_imediat(PF, 24 * h + 400) < 0

# 12. alegerea pe piață, numai din trecut: scor cu prudență, k cel mai bun sau None; None = numai închideri
assert scor([1] * 6, [5] * 6) == -1 and scor([1] * 14, [1] * 14) == -1 and rel(scor([1.0] * 14, [5] * 14), 14 / .5)
assert alege_k({1.0: ([-1] * 14, [5] * 14), 2.0: ([1, 0] * 7, [5] * 14), 3.5: ([.1] * 14, [5] * 14)}) == 2.0 and alege_k({1.0: ([-1] * 14, [5] * 14)}) is None
M, B = nou(); M.k_piata[PF] = None; B.cotatie(1500, 10001, 10011, 1e5, 1e5, **ADM); B.pana_la(1800); assert B.viu[JOS] is None and B.viu[SUS] is None
M, B = nou(); M.k_piata[PF] = 1.0; B.cotatie(1500, 10001, 10011, 1e5, 1e5, **ADM); B.pana_la(1800); assert B.viu[JOS][0] == 9993      # min(100,01·(1−7 pb) = 99,93999; 100,05·(1−10 pb) = 99,94995)
# 13. valul general: plafon pe parte (două piețe, loc numai pentru un ordin) și plafon net
M = Formator({'A': .01, 'B': .01}, dict(plafon_parte_usd=150.0)); A = []
for n in 'AB':
    M.la_eveniment(dict(fel='marime', piata=n, t=0, S=10., sigma=5., baza=0.)); M.la_eveniment(dict(fel='binance', piata=n, t=0, pret=100.05)); A += M.la_eveniment(dict(fel='cotatie', piata=n, t=1, bid=100., ask=100.1, ad_bid=1., ad_ask=1.))
assert [(a['piata'], a['parte']) for a in A] == [('A', 'B'), ('A', 'S')]
M, B = nou(param=dict(plafon_net_usd=90.0)); B.tranzactie(300, 'S', 9980, 50); B.cotatie(2000, 10000, 10010, 1e5, 1e5, **ADM); B.pana_la(3000); assert B.viu[JOS] is None and B.viu[SUS][3] is True

# 14. proba reală: 3 ore din registrul MON (04.11.2026), aceleași umpleri ca simulatorul C
z = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'proba_registru.npz')); z = {k: z[k] for k in z.files}; pas = float(z['pas']); t0, t1, m0, T0 = (int(z[k]) for k in ('t0', 't1', 'm0', 'T0'))
for K in ('k1', 'k0.3'):
    M = Formator({PF: pas}, dict(k=float(K[1:]), gol=.4), {PF: float(z['cota'])}); B = Bursa(M, PF, pas, 250); x = M.P[PF]; rt, nt, te = z['rt'], z['nt'], z['t4']; ib, jn, ie = np.searchsorted(rt, t0), np.searchsorted(nt, t0), np.searchsorted(te, t0)
    for j in range(max(0, jn - 400), jn): B.binance(int(nt[j]), float(z['np'][j]))
    B.cotatie(int(rt[ib - 1]), int(z['bb'][ib - 1]), int(z['ba'][ib - 1]), float(z['dB'][ib - 1]), float(z['dA'][ib - 1]), ad_med_bid=float(z['mB'][ib - 1]), ad_med_ask=float(z['mA'][ib - 1])); B.zb = {JOS: [], SUS: []}; x.zbor = {JOS: [], SUS: []}; x.cred = {JOS: None, SUS: None}; mi = -1
    E = sorted([(int(te[i]), 1, i) for i in range(ie, len(te))] + [(int(rt[i]), 2, i) for i in range(ib, len(rt))] + [(int(nt[i]), 3, i) for i in range(jn, len(nt))])
    for t, fel, i in E:
        for ta in iter(lambda: B.urmatorul(), None):                        # mesajele în zbor de dinainte, cu mărimile minutului lor
            if ta > t: break
            m = (ta - T0 * 1000) // 60000 - m0
            if m != mi: mi = m; B.marime(ta, float(z['S'][m]), float(z['sig'][m]), float(z['bz'][m]))
            B.pana_la(ta)
        m = (t - T0 * 1000) // 60000 - m0
        if m != mi: mi = m; B.marime(t, float(z['S'][m]), float(z['sig'][m]), float(z['bz'][m]))
        if fel == 1: B.tranzactie(t, 'S' if z['f4'][i] == 0 else 'B', int(z['p4'][i]), float(z['q4'][i]), int(z['l4'][i]))
        elif fel == 2: B.cotatie(t, int(z['bb'][i]), int(z['ba'][i]), float(z['dB'][i]), float(z['dA'][i]), ad_med_bid=float(z['mB'][i]), ad_med_ask=float(z['mA'][i]))
        else: B.binance(t, float(z['np'][i]))
    C = z[K]; assert len(C) == len(B.umpleri), (K, len(C), len(B.umpleri))
    for a, b in zip(B.umpleri, C): assert a[0] == b[0] and a[1] == b[1] and a[2] == b[2] and abs(a[3] / b[3] - 1) < 1e-9 and abs(a[4] - b[4]) <= 1e-3 * b[4], (a, b)
    print('proba reală', K, len(C), 'umpleri identice cu simulatorul C')
print('formator.py: toate testele trec')
