"""Teste: (1) modulul dă zi cu zi aceleași perechi, semne, mărimi și ieșiri ca studiul 8_A14L, pe toate cele 93 de zile; (2) viitorul stricat nu schimbă nimic; (3) semne opuse și plafoane; (4) frâne; (5) mutarea banilor; (6) citirea finanțării OKX."""
from doua_burse_motor import *; from doua_burse_date import _citeste
import doua_burse_modul as m
P3 = L.replace('lucru/', 'lucru3/'); M = pd.read_pickle(P3 + 'matrice.pkl'); F = pd.read_pickle(P3 + 'fluxuri.pkl'); d, h, x = F['8_A14L']; G = pregateste_arb(M, COM); z = G['z']; q0 = x['q']
def pe_zi(v): q = v.resample('D').sum(min_count=1); return q.fillna(0).where(q.notna().cummax())
vk, vo = pe_zi(M['kv'][COM]), pe_zi(M['ov'][COM]); prim = {b: M['kc'][b].first_valid_index() for b in COM}
baza = {'fin_kraken': M['fk'][COM], 'fin_okx': M['fo'][COM], 'volum_kraken_usd': vk, 'volum_okx_usd': vo, 'spread_kraken_pb': {b: SPK[b] for b in COM}, 'spread_okx_pb': {b: SPO[b] for b in COM}, 'exclude': ()}
def listate(t): return {b: min((t - pd.Timestamp(int(XP[b]['listTime']), unit='ms')).days, (t - prim[b]).days if prim[b] is not None and prim[b] > INCEPUT else 99) for b in COM}
q = np.zeros(len(COM)); oprit = False; rau = 0; err = 0.; HK, HO = G['hk'], G['ho']
for t, zi in enumerate(z):
    k0 = HK.index.get_loc(zi); pk = np.where(np.isnan(G['ek'][t]), HK.iloc[k0 - 1].to_numpy(), G['ek'][t]); exe = ~np.isnan(G['ek'][t]) & ~np.isnan(G['eo'][t])
    r = m.tinte({**baza, 'zile_listate': listate(zi), 'pret_departat': {b: bool(G['rau'][t, j]) for j, b in enumerate(COM)}, 'executabil': {b: bool(exe[j]) for j, b in enumerate(COM)}, 'deschise': {b: q[j] * pk[j] for j, b in enumerate(COM) if q[j]}, 'oprit': oprit}, zi); oprit = r['oprit']
    q = np.array([r['perechi'][b]['kraken'] / pk[j] if b in r['perechi'] else 0. for j, b in enumerate(COM)]); a = q0.iloc[t].to_numpy(); e = float(np.nanmax(np.abs((q - a) * np.nan_to_num(pk)))); err = max(err, e); rau += e > 1e-9; assert all(v['kraken'] == -v['okx'] and abs(v['kraken']) <= .05 / .8 + 1e-12 for v in r['perechi'].values()) or e < 1e-9
print('1. diferența maximă față de studiu:', err, '| zile diferite:', rau, 'din', len(z)); assert rau == 0
zi = pd.Timestamp('2026-12-01'); a = m.tinte({**baza, 'zile_listate': listate(zi)}, zi); st = {k: v.copy() for k, v in baza.items() if hasattr(v, 'loc')}
for k in st: st[k].loc[zi:] = 7e7
b_ = m.tinte({**baza, **st, 'zile_listate': listate(zi)}, zi); assert list(b_['perechi']) == list(a['perechi']) and b_['oprit'] == a['oprit'] and all(abs(b_['perechi'][k][c] - a['perechi'][k][c]) < 1e-12 for k in a['perechi'] for c in ('kraken', 'okx', 'diferenta_14z_an')) and a['capital_folosit'] <= .2501; print('2-3. viitor stricat: identic (până la 1e-12);', len(a['perechi']), 'perechi, capital', round(a['capital_folosit'], 3))
b0 = [b for b in a['perechi']][:2]; f = M['fo'][COM].copy(); f.loc['2026-11-10':'2026-11-30', b0] = M['fk'].loc['2026-11-10':'2026-11-30', b0] - np.sign([a['perechi'][b]['kraken'] for b in b0]) * .001; r = m.tinte({**baza, 'fin_okx': f, 'zile_listate': listate(zi), 'deschise': {b: a['perechi'][b]['kraken'] for b in b0}}, zi); assert set(b0) <= set(r['inchide']) and r['oprit']; print('4. frâne:', r['inchide'])
assert 'ANTHROPIC' not in m.tinte({k: v for k, v in baza.items() if k != 'exclude'} | {'zile_listate': listate(zi)}, zi)['perechi']
assert m.mutare_bani(100, 300, 1000, 1000) == ('OKX -> Kraken', 100) and m.mutare_bani(300, 300, 1000, 1000) is None; print('5. mutarea banilor: corectă')
c = _citeste(OK + 'BTC_fin.csv.gz').reset_index(); s = m.finantare_okx_pe_zi({'data': [{'fundingTime': str(int(a)), 'realizedRate': str(b)} for a, b in zip(c.ts, c.realizat)]}); assert np.allclose(s.reindex(M['fo'].index).dropna(), M['fo']['BTC'].dropna()); print('6. finanțarea OKX: citită la fel;', len(s), 'zile'); print('TOATE TESTELE AU TRECUT')
