"""Doua burse, partea 1: costul pe latura al unui ordin de 50-300 USD, din registrele OKX si cotatiile Kraken din 24.12 22:42 UTC. Scrie lucru/burse_cost.json"""
import sys; sys.path.insert(0, '/home/claude/orch/s_model2/cod')
from date_m2 import *; from nucleu2 import baza_mult
Q = D + 'locuri/'; L = '/home/claude/orch/s_model2/lucru/'
inst = {x['instId']: x for x in json.load(open(D + 'okx/instrumente.json'))}; tk = {x['instId']: x for x in json.load(open(Q + 'okx_eea_tick_FUTURES.json'))['d']['data']}; ca = json.load(open(Q + 'okx_eea_carti.json')); kt = {x['symbol']: x for x in json.load(open(Q + 'kraken_tick.json'))['d']['tickers']}; km = json.load(open(D + 'cost_kraken.json'))['piete']
def mers(niv, mult, usd):                                 # pretul mediu al unui ordin la piata de `usd`, mers prin registru
    r, q = usd, 0.
    for p, s, *_ in niv:
        p, s = float(p), float(s) * mult; v = min(r, p * s); q += v / p; r -= v
        if r <= 1e-9: return usd / q
    return None
def fl(x): return float(x) if x not in ('', None) else np.nan
O = {}
for k, x in inst.items():
    b = x['ctValCcy'].upper(); m = float(x['ctVal']) * float(x['ctMult'] or 1); t = tk.get(k); r = {'cat': x['instCategory'], 'instId': k}
    if t and fl(t['askPx']) >= fl(t['bidPx']) > 0: a, d = fl(t['askPx']), fl(t['bidPx']); r.update(spread=1e4 * (a - d) / ((a + d) / 2), varf_usd=min(fl(t['askSz']) * m * a, fl(t['bidSz']) * m * d), vol24=fl(t['volCcy24h']) * fl(t['last']), minim_usd=float(x['minSz']) * m * a)
    if k in ca and ca[k]['carte'][0]['asks'] and ca[k]['carte'][0]['bids']:
        c = ca[k]['carte'][0]; mid = (float(c['asks'][0][0]) + float(c['bids'][0][0])) / 2; r['spread_carte'] = 1e4 * (float(c['asks'][0][0]) - float(c['bids'][0][0])) / mid
        for u in (50, 100, 300, 1000):
            a, d = mers(c['asks'], m, u), mers(c['bids'], m, u); r[f'ef{u}'] = 1e4 * (a - d) / mid if a and d else np.nan      # spread efectiv dus-intors
    O[b] = r
K = {}
for s, t in kt.items():
    if s.startswith('PF_') and t.get('bid') and t.get('ask') and t['ask'] >= t['bid'] > 0 and e_moneda(s): mid = (t['ask'] + t['bid']) / 2; K[baza_mult(s)[0]] = {'pf': s, 'foto': 1e4 * (t['ask'] - t['bid']) / mid, 'varf_usd': min(t['askSize'] * t['ask'], t['bidSize'] * t['bid']), 'vol24': t.get('volumeQuote') or 0, 'mediana3l': (km.get(s) or {}).get('spread_pb')}
o = {b: r for b, r in O.items() if r['cat'] == '1' and 'spread' in r}; com = sorted(set(o) & set(K)); q = lambda x: [round(float(v), 1) for v in np.nanquantile(x, [.25, .5, .75])]
print('OKX: monede', len(o), 'actiuni/marfuri', sum(r['cat'] != '1' for r in O.values()), '| Kraken monede', len(K), '| comune', len(com), '| numai OKX', len(set(o) - set(K)), '| numai Kraken', len(set(K) - set(o)))
print('spread OKX (varf) pe comune', q([o[b]['spread'] for b in com]), 'Kraken foto', q([K[b]['foto'] for b in com]), 'Kraken mediana 3 luni', q([K[b]['mediana3l'] or np.nan for b in com]), '(quartile, pb)')
rap = np.array([K[b]['mediana3l'] / K[b]['foto'] for b in K if K[b]['mediana3l'] and K[b]['foto'] > 0]); print('Kraken: mediana 3 luni / fotografie, quartile', q(rap * 100), '% pe', len(rap)); cor = float(np.median(rap))
print('varf de carte sub 300 USD: OKX', round(np.mean([o[b]['varf_usd'] < 300 for b in com]), 2), 'Kraken', round(np.mean([K[b]['varf_usd'] < 300 for b in com]), 2)); z = [b for b in o if 'ef300' in o[b]]; print('OKX spread efectiv dus-intors 50/100/300/1000 USD, mediana pe', len(z), 'registre', [round(float(np.nanmedian([o[b][f'ef{u}'] for b in z])), 1) for u in (50, 100, 300, 1000)], 'varf', round(float(np.nanmedian([o[b]['spread_carte'] for b in z])), 1))
kef = float(np.nanmedian([o[b]['ef300'] / max(o[b]['spread_carte'], .05) for b in z])); print('raport efectiv 300 / varf, median', round(kef, 2))
for b in o: o[b]['ef'] = o[b].get('ef300') if np.isfinite(o[b].get('ef300', np.nan)) else o[b]['spread'] * max(kef, 1.)
c = lambda s: 6 + s / 2; vol = lambda b: K[b]['vol24'] + o[b]['vol24']; R = []
for b in com: R.append(dict(b=b, k_foto=c(K[b]['foto']), k_med=c(K[b]['mediana3l']) if K[b]['mediana3l'] else np.nan, o_foto=c(o[b]['ef']), o_cor=c(o[b]['ef'] * cor), vk=K[b]['vol24'], vo=o[b]['vol24']))
t = pd.DataFrame(R).set_index('b'); t['castig_foto'] = t.k_foto - np.minimum(t.k_foto, t.o_foto); t['castig_cor'] = t.k_med - np.minimum(t.k_med, t.o_cor); print(t.describe().loc[['25%', '50%', '75%', 'mean']].round(1).to_string()); print('OKX mai ieftin: fotografie', round(float((t.o_foto < t.k_foto - .5).mean()), 2), ', corectat fata de mediana', round(float((t.o_cor < t.k_med - .5).mean()), 2)); print('mediana volumului 24h, milioane USD: Kraken', round(float(t.vk.median() / 1e6), 2), 'OKX', round(float(t.vo.median() / 1e6), 2))
json.dump({'okx': o, 'kraken': K, 'corectie': cor, 'comune': com}, open(L + 'burse_cost.json', 'w'), default=float)
