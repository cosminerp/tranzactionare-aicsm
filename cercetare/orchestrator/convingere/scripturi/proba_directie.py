"""Istoria trecuta prin codul livrat: functiile pure din directie.py, zi de zi, pe contractele Kraken care existau atunci (13.07.2022-23.12.2026), cu capital care se compune, banda, cost si finantare.
greu python3 -W ignore proba_directie.py [variante|trepte]"""
import sys, json, types, importlib, warnings; warnings.filterwarnings('ignore'); COD = '<lucru>/s_convingere/copie'; sys.path[:0] = [COD, '<lucru>/comun']
from dataclasses import dataclass
import numpy as np, pandas as pd, comun as C
try: importlib.import_module('pariuai.curajos.jucator')
except ImportError:
    m = types.ModuleType('pariuai.curajos.jucator'); m.Jucator = type('Jucator', (), {}); m.Tinta = dict; sys.modules['pariuai.curajos.jucator'] = m
from pariuai.curajos import convingere as V, directie as D
O = '<lucru>/s_convingere/lucru/'; L = '<lucru>/s_manager/lucru/'; AN = 365 ** .5; DE, PANA = pd.Timestamp('2022-07-13'), pd.Timestamp('2026-12-23'); idx = pd.date_range(DE, PANA)
q = np.load(O + 'p/TS_kr.npz'); iq = pd.DatetimeIndex(q['zile']); sim = list(q['sim']); ps = {x: j for j, x in enumerate(sim)}; r = q['r'].astype(float); cst = q['c'].astype(float); fin = q['f'].astype(float); d0 = iq.get_loc(DE); n = len(idx); N = len(sim)
vol = pd.DataFrame(np.where(np.isfinite(r), r, np.nan)).rolling(60, min_periods=20).std().shift(1).to_numpy(); K = C.kraken_zilnic(['c', 'vol']); med = (K['c'] * K['vol']).rolling(30, min_periods=15).median().shift(1).reindex(index=iq, columns=sim).to_numpy()
def pune(V_, zile, nume):
    o = np.zeros((len(iq), N)); t = iq.get_indexer(pd.DatetimeIndex(zile)); ok = t >= 0
    for j, x in enumerate(nume):
        if x in ps: o[t[ok], ps[x]] += np.nan_to_num(V_[ok, j])
    return o
z = np.load(L + 'poz_trend_btc_eth.npz', allow_pickle=True); W = {'trend_btc_eth': pune(z['V'], z['idx'], ['PF_XBTUSD' if 'BTC' in s else 'PF_ETHUSD' for s in z['sim']])}
z = np.load(L + 'poz_trend_saptamanal_kraken.npz', allow_pickle=True); W['trend_saptamanal'] = pune(z['V'], z['idx'], z['nume']); z = np.load('<lucru>/s_model2/lucru/W_final.npz'); W['model2'] = pune(z['W'], z['T'], z['kraken']); z = np.load(L + 'poz_model_A_aplicatie.npz', allow_pickle=True); W['model'] = pune(z['V'], z['idx'], z['nume'])
def tine(f, nume):                          # taria trendului, tinuta de joi pana joia urmatoare
    z = np.load(O + 'p/' + f + '.npz'); u = z['u']; x = np.where(u, z['x'], np.nan); joi = u.any(1); g = pd.DataFrame(x); g[~joi] = np.nan; g = g.ffill(limit=6); return pune(g.to_numpy(), z['zile'], nume(z))
X = {'trend_btc_eth': tine('TB', lambda z: ['PF_XBTUSD', 'PF_ETHUSD']), 'trend_saptamanal': tine('TS_kr', lambda z: z['sim'])}; z = np.load(O + 'p/A_kr.npz'); X['model'] = pune(np.where(z['u'], z['x'], np.nan), z['zile'], z['sim'])
IST = json.load(open(COD + '/pariuai/cont_ai/istoric_surse.json')); E0 = (iq - pd.Timestamp('1970-01-01')).days.to_numpy()
def m_zi(d, ids):
    z0 = min(IST[s]['de_la'] for s in ids); zi = int(E0[d]); o = {}
    for s in ids: x = np.full(zi - z0, np.nan); i = IST[s]['de_la'] - z0; k = min(len(IST[s]['net']), len(x) - i); x[i:i + k] = IST[s]['net'][:k]; o[s] = x
    return D.multiplicatori(o)
_M = {}
def ruleaza(ind=3, ids=('trend_btc_eth', 'trend_saptamanal', 'model2', 'model'), tarie=True, tarieA=True, banda=.30, putere=.66, cap=True, v0=1e4, cost=1.0, jurnal=False, constant=True):
    v, h, S, poz = v0, {}, [], []
    for i in range(n):
        d = d0 + i; carti, tr = {}, {}
        for s in ids:
            w = {sim[j]: float(W[s][d, j]) for j in np.flatnonzero(W[s][d])}
            if not w: continue
            vo = {p: float(vol[d, ps[p]]) if np.isfinite(vol[d, ps[p]]) else .05 for p in w}
            if s in ('trend_btc_eth', 'trend_saptamanal'): x = {p: float(X[s][d, ps[p]]) or 1.0 for p in w}; x = x if tarie else {p: .75 for p in w}
            elif s == 'model': a = {p: float(X[s][d, ps[p]]) for p in w}; k = [y for y in a.values() if y]; me = np.mean(k) if k else 1.; x = {p: (y / me if y and tarieA else 1.) for p, y in a.items()}
            else: a = {p: abs(w[p]) * vo[p] for p in w}; me = np.mean(list(a.values())); x = {p: y / me for p, y in a.items()}
            carti[s], tr[s] = w, x
        a_ = tuple(s for s in ids if s in carti); M = _M.setdefault((d, a_), None) or _M.__setitem__((d, a_), m_zi(d, a_)) or _M[(d, a_)]; P = {p for w in carti.values() for p in w} | set(h); zi = {p: np.nan_to_num(np.clip(r[d - 60:d, ps[p]], -.5, .5)) for p in P}; vo = {p: float(vol[d, ps[p]]) if np.isfinite(vol[d, ps[p]]) else .05 for p in P}
        T = D.tinte(carti, tr, M, zi, vo, {p: (float(med[d, ps[p]]) if np.isfinite(med[d, ps[p]]) else 0.) if cap else 1e15 for p in P}, v, ind, putere)
        mu = D.mutari(T['usd'], h, banda) if v > 1000 else {p: 0. for p in h}; c = sum(abs(u - h.get(p, 0.)) * cst[d, ps[p]] for p, u in mu.items()) * cost; ru = sum(abs(u - h.get(p, 0.)) for p, u in mu.items()); h = {**h, **mu}; h = {p: u for p, u in h.items() if u}
        br = sum(map(abs, h.values())); g = sum(u * np.nan_to_num(r[d, ps[p]]) for p, u in h.items()); f = -sum(u * np.nan_to_num(fin[d, ps[p]]) for p, u in h.items()); rmax = max((abs(u) * 2 * vo[p] * 7 ** .5 for p, u in h.items()), default=0) / v; rel = (g + f - c) / v
        if jurnal: poz.append(dict(h))
        S.append((rel, g / v, f / v, c / v, br / v, ru / v, len(mu), len(h), rmax, T['risc_zi'], T['taiat_de'] == 'levier', len(T['lichiditate']))); v += g + f - c; h = {p: u * (1 + np.nan_to_num(r[d, ps[p]])) for p, u in h.items()}; h = {p: u for p, u in h.items() if np.isfinite(r[d, ps[p]]) or abs(u) > 0}
        if constant and v > 0: h = {p: u * v0 / v for p, u in h.items()}; v = v0
        if v <= 1000 and not h: break
    s = pd.DataFrame(S, idx[:len(S)], ['net', 'pret', 'fin', 'cost', 'brut', 'rulaj', 'mutari', 'pozitii', 'risc_max', 'risc_zi', 'taiat', 'subtiri']); return (s, poz) if jurnal else s
def arata(nume, s):
    o = {}
    for et, x in (('pana 2024', s[:'2024']), ('2025-26', s['2025':]), ('tot', s)):
        if len(x) < 60: continue
        cv = (1 + x.net).cumprod(); o[et] = dict(S=round(float(x.net.mean() / x.net.std() * AN), 2), an=round(100 * (float(cv.iloc[-1]) ** (365 / len(x)) - 1)), osc_zi=round(100 * float(x.net.std()), 2), scadere=round(100 * float((1 - cv / cv.cummax()).max())), cea_mai_rea_zi=round(100 * float(x.net.min()), 1), cost_an=round(36500 * float(x.cost.mean()), 1), brut=round(float(x.brut.mean()), 2))
    print(f"{nume:44s}", ' | '.join(f"{k}: S {v['S']}, {v['an']:+d}%/an, osc {v['osc_zi']}%, scadere {v['scadere']}%, zi rea {v['cea_mai_rea_zi']}%, cost {v['cost_an']}%, brut {v['brut']}" for k, v in o.items()), f"| mutari/zi {s.mutari.mean():.0f}, pozitii {s.pozitii.mean():.0f}, risc max pozitie {100 * s.risc_max.quantile(.5):.0f}/{100 * s.risc_max.max():.0f}%, taiat {100 * s.taiat.mean():.0f}%, subtiri {s.subtiri.mean():.1f}", flush=True); return o
if __name__ == '__main__':
    R = {}
    if (sys.argv[1:] or ['variante'])[0] == 'variante':
        for nume, k in (('livrat', {}), ('trendul cu taria in marime (regula sursei)', dict(tarie=False)), ('A fara tarie', dict(tarieA=False)), ('fara modelul A', dict(ids=('trend_btc_eth', 'trend_saptamanal', 'model2'))), ('banda 10%', dict(banda=.1)), ('banda 20%', dict(banda=.2)), ('fara plafonul de volum', dict(cap=False))): R[nume] = arata(nume, ruleaza(**k))
    else:
        for i in (1, 2, 3, 4, 5): s = ruleaza(ind=i); R[i] = arata(f'treapta {i}', s); print('    10.10.2025: ziua', round(100 * float(s.net.get(pd.Timestamp('2025-10-10'), np.nan)), 1), '%, 11.10:', round(100 * float(s.net.get(pd.Timestamp('2025-10-11'), np.nan)), 1), '%')
    json.dump(R, open(O + f"proba_directie_{(sys.argv[1:] or ['variante'])[0]}.json", 'w'), indent=1, ensure_ascii=False, default=float)
