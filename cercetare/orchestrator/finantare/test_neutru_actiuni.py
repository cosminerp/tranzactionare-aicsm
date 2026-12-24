"""Teste: (1) modulul dă zi cu zi aceleași perechi, mărimi și ieșiri ca rularea R6 din studiu; (2) viitorul stricat nu schimbă nimic; (3) SHORT = -LONG, plafoane; (4) citirea tickerului spot; (5) frânele; (6) marja."""
from neutru_spot import *
import neutru_actiuni as m
Z = date_curate(); C = list(Z['so'].columns); assert C == list(m.PERECHI) and m.PERECHI == PERECHI; sp = spread_spot(); pi = json.load(open(D + 'cost_kraken.json'))['piete']; spp = {p: (pi.get(p) or {}).get('spread_pb') or 20. for p in C}; U = univers(Z)
for p, (a, b) in costuri_perechi().items(): assert abs(m.cost_dus_intors(sp[p], spp[p]) - 2 * (a + b)) < 1e-12
d, W, pn, PS, jur = ruleaza(Z, U, costuri_perechi(), frane=True); so, sc = Z['so'].to_numpy(), Z['sc'].ffill().to_numpy(); z = Z['z']; baza = {'finantare': Z['fr'], 'volum_spot_usd': Z['sv'], 'volum_perp_usd': Z['pv'], 'spread_spot_pb': sp, 'spread_perp_pb': spp}
q = np.zeros(len(C)); oprit = False; err = 0.; zile = 0; cu = 0
for t in range(len(z)):
    s0 = np.nan_to_num(np.where(np.isnan(so[t]), sc[t - 1] if t else np.nan, so[t])); r = m.tinte({**baza, 'deschise': {p: q[i] * s0[i] for i, p in enumerate(C) if q[i]}, 'oprit': oprit, 'spot_deschis': {p: bool(np.nan_to_num(Z['sn'].iat[t, i]) > 0) for i, p in enumerate(C)}}, z[t]); oprit = r['oprit']
    q = np.array([r['perechi'][p]['long_spot'] / s0[i] if p in r['perechi'] and s0[i] else 0. for i, p in enumerate(C)]); w = q * np.nan_to_num(sc[t]); e = float(np.abs(w - W.iloc[t].to_numpy()).max()); err = max(err, e); zile += e > 1e-9; cu += bool(r['perechi'])
    assert all(v['short_perp'] == -v['long_spot'] and 0 < v['long_spot'] <= .10 for v in r['perechi'].values())
print('1. diferența maximă față de studiu:', err, 'zile diferite:', zile, 'din', len(z), '(cu perechi deschise:', cu, ')'); assert zile == 0
zi = pd.Timestamp('2026-11-10'); a = m.tinte(baza, zi); st = {k: (v.copy() if hasattr(v, 'loc') else v) for k, v in baza.items()}
for k in ('finantare', 'volum_spot_usd', 'volum_perp_usd'): st[k].loc[zi:] = 9e9
assert m.tinte(st, zi) == a; print('2. viitor stricat: identic;', len(a['perechi']), 'perechi, capital', round(a['capital_folosit'], 3)); assert a['capital_folosit'] <= .3501
s, mid = m.spread_din_ticker(json.load(open(D + 'xstocks_ticker.json'))); assert abs(s['PF_AAPLXUSD'] - sp['PF_AAPLXUSD']) < 1e-9 and len(s) == len(C); print('4. ticker spot citit:', len(s), 'piețe')
f = Z['fr'].copy(); f.loc['2026-10-27':'2026-11-09'] = -.0001; r = m.tinte({**baza, 'finantare': f, 'deschise': {'PF_NVDAXUSD': .02, 'PF_TSLAXUSD': .02}}, zi); assert r['oprit'] and not r['perechi'] and len(r['inchide']) == 2; print('5. frâna pe tot:', r['inchide']['PF_NVDAXUSD'])
r = m.tinte({**baza, 'deschise': {'PF_NVDAXUSD': .02}, 'baza': {'PF_NVDAXUSD': .05}, 'baza_ore': {'PF_NVDAXUSD': 30}}, zi); assert 'PF_NVDAXUSD' in r['inchide']; print('   frâna pe bază:', r['inchide']['PF_NVDAXUSD'])
assert abs(m.marja_necesara(1000, .5) - 575) < 1e-9 and abs(m.castig_pereche(2, 100, 110, 101, 111.5, [.01] * 24) - 2 * (10 - 10.5 + .24)) < 1e-9; print('6. marja și câștigul: corecte'); print('TOATE TESTELE AU TRECUT')
