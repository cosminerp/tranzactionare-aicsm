"""Verificari DUPA rezultat (nu sunt in protocol, nu schimba verdictul, nu aleg alta varianta): incearca sa darame varianta A."""
import json, numpy as np, pandas as pd
from studiu_zilnic import *
W = date(); F, el, volm, v60, P, intra, y, yb = trasaturi(W); R = {}
# 1) scurgere: trasaturile refacute pe date taiate la trei momente trebuie sa fie identice
mx = 0.
for t in ('2021-05-10', '2024-03-05', '2026-06-20'):
    k = int(np.searchsorted(P.index, pd.Timestamp(t).value // 10**6)); G = trasaturi({a: b.iloc[:k+1] for a, b in W.items()}); assert (G[1].iloc[-1] == el.iloc[k]).all()
    for n_ in F: a, b = F[n_].values[k][el.values[k]], G[0][n_].values[-1][el.values[k]]; mx = max(mx, float(np.nanmax(np.abs(a - b)))); assert (np.isnan(a) == np.isnan(b)).all(), n_
    del G
R['scurgere_abatere_max'] = mx
simple = {'moment30': F['r30'].copy(), 'volatilitate_mica': -F['vol60'], 'nu_a_sarit_max30': -F['max30']}; del F, W
S = pd.DataFrame(np.load('../lucru/scor_zilnic.npz')['A'].astype(float), P.index, P.columns); T0 = int(np.searchsorted(P.index, pd.Timestamp('2018-10-01').value // 10**6))
ret = np.log(P.shift(-1) / P); piata = ret.where(volm.where(el).rank(axis=1, ascending=False) <= 40).mean(axis=1); piata.index = pd.to_datetime(piata.index, unit='ms'); wp = np.expm1(piata).resample('W-THU').sum(); btc = np.expm1(ret['BTCUSDT']); btc.index = piata.index; wb = btc.resample('W-THU').sum()
def fa(nume, S_, el_=el, vol_=v60, extra=0.):
    s, pm, _ = carti(S_, el_, volm, vol_, P, intra, T0, reps=200); o, w = rezumat(s); r = {k: (v['net_an'], v['t_net']) for k, v in o.items()}; r['brut_an'], r['cost_an'] = o['total']['brut_an'], o['total']['cost_an']
    q = pd.DataFrame({'n': w.net - extra / 52, 'p': wp, 'b': wb}).dropna(); 
    for et, col in (('piata', ['p']), ('piata_si_btc', ['p', 'b'])):
        for pn, qq in (('total', q), ('din_2024', q[q.index >= '2024'])):
            X = np.c_[np.ones(len(qq)), qq[col].values]; b = np.linalg.lstsq(X, qq.n.values, rcond=None)[0]; r[f'alfa_{et}_{pn}'] = (round(5200*b[0], 1), round(nw_t(qq.n.values - X[:, 1:] @ b[1:]), 2)); r[f'beta_{et}_{pn}'] = [round(float(z), 2) for z in b[1:]]
    R[nume] = r; print(nume, r, flush=True); return s
s = fa('A', S); fa('A_intarziere_1_zi', S.shift(1).where(el)); fa('A_short_plateste_10pct', S, extra=.05)
kr = set(json.load(open('/home/claude/orch/date/saptamanal.json'))); bz = [c.split('#')[0][:-4] in kr for c in P.columns]; R['active_pe_Kraken'] = int(sum(bz)); fa('A_numai_piete_Kraken_azi', S, el & np.array(bz))
fa('A_volatilitate_peste_2pct', S, el & (v60 >= .02))
for k, v in simple.items(): fa('regula_' + k, v.where(el))
# pe sensuri: contributia LONG si SHORT la brut, aceleasi alegeri (medie pe 7 zile, relativ la media universului)
L, Sh, B_ = [], [], []; E, I, V, VL, Pv, SV = el.values, intra.values, volm.values, v60.values, P.values, S.values
for d in range(T0, len(P) - 9):
    u = np.where(E[d] & I[d])[0]; u = u[np.argsort(-V[d, u])][:40]
    if len(u) < 15: continue
    q = int(.2*len(u)); o = np.argsort(SV[d, u], kind='stable'); r = Pv[d+8, u] / Pv[d+1, u] - 1; w = 1/VL[d, u]; f = lambda i: (w[i]*r[i]).sum()/w[i].sum(); L.append(f(o[-q:])); Sh.append(f(o[:q])); B_.append(r.mean())
R['pe_7_zile_pct'] = dict(LONG=round(100*np.mean(L), 2), SHORT_miscarea_pietelor=round(100*np.mean(Sh), 2), univers=round(100*np.mean(B_), 2))
w = s.net.resample('W-THU').sum(); x = w.sort_values(ascending=False); R['fara_cele_mai_bune_10_saptamani_net_an'] = round(100*52*x.iloc[10:].sum()/len(x), 2)
R['net_pe_ani'] = {int(a): round(100*float(v), 1) for a, v in s.net.groupby(s.index.year).sum().items()}
json.dump(R, open('../lucru/verificari_zilnic.json', 'w'), indent=1); print(json.dumps({k: v for k, v in R.items() if not isinstance(v, dict) or 'total' not in v}, indent=1))
