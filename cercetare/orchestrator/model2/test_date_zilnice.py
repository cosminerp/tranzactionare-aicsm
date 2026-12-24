"""Raspunsuri inventate exact in forma Binance / Kraken, facute din panourile noastre: istoricul pana ieri + raspunsurile zilei = istoricul pana azi. Plus salvare si recitire."""
import os, sys, tempfile; A = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, A); sys.path.insert(1, os.path.join(A, '..', 'cod')); sys.path.insert(2, '/home/claude/orch/comun')
import numpy as np, pandas as pd, date_zilnice as Z
from comun import panou, kraken_zilnic
zi = pd.Timestamp('2024-05-05'); de = '2024-04-20'; a = Z.ms(zi); tai = lambda x, b: x.loc[de:b]
d = {'spot': panou('zilnic.csv.gz'), 'perp': panou('binance_perp_zilnic.csv.gz'), 'kraken': kraken_zilnic(), 'prima': panou('binance_prima_zilnic.csv.gz')}; g = np.random.default_rng(0); r = d['perp']['c'].loc[zi]; r = r[r.notna()]; fin = pd.DataFrame(g.normal(1e-4, 1e-4, d['perp']['c'].shape), d['perp']['c'].index, d['perp']['c'].columns).astype('float32')
azi = {k: {c: tai(x, zi) for c, x in v.items()} for k, v in d.items()}; ieri = {k: {c: tai(x, zi - pd.Timedelta(days=1)) for c, x in v.items()} for k, v in d.items()}; ieri['fin_binance'] = tai(fin, zi - pd.Timedelta(days=1)); sp = pd.DataFrame(10., pd.date_range(de, zi - pd.Timedelta(days=1)), ['PF_XBTUSD', 'PF_ETHUSD'], dtype='float32'); ieri['spread'] = sp
R = {}
for k, n in (('spot', 'spot'), ('perp', 'perp'), ('prima', 'prima')):
    for s in d[k]['c'].columns:
        v = [d[k][c].at[zi, s] for c in Z.CAMP[k]]
        if np.isfinite(v[3]): q = [a] + [repr(float(x)) for x in v[:4]] + ['0', a + Z.ZI - 1, repr(float(v[4])) if k != 'prima' else '0', 5, '0', repr(float(v[5])) if k == 'perp' else '0', '0']; R[(k, s)] = [q, [a + Z.ZI] + q[1:]]          # si o lumanare din ziua urmatoare, care trebuie ignorata
for s in d['kraken']['c'].columns:
    v = [d['kraken'][c].at[zi, s] for c in Z.CAMP['kraken']]
    if np.isfinite(v[3]): R[('kraken', s)] = {'candles': [dict(time=a, open=str(v[0]), high=str(v[1]), low=str(v[2]), close=str(v[3]), volume=str(v[4]))]}
R[('finantare', '1')] = [{'symbol': s, 'fundingTime': a + 8 * 3600000 + 3, 'fundingRate': repr(float(fin.at[zi, s]) / 2)} for s in r.index]; R[('finantare', '5')] = [{'symbol': s, 'fundingTime': a + Z.ZI, 'fundingRate': repr(float(fin.at[zi, s]) / 2)} for s in r.index] + [{'symbol': s, 'fundingTime': a, 'fundingRate': '9'} for s in r.index]     # plata de la 00:00 a zilei apartine zilei dinainte
R[('spread', '')] = {'tickers': [{'symbol': 'PF_XBTUSD', 'bid': 99.95, 'ask': 100.05}, {'symbol': 'PF_NOUUSD', 'bid': 1, 'ask': 1.01}]}
n = Z.lipeste(ieri, zi, R); bine = True
for k in d:
    for c in Z.CAMP[k]: x, y = n[k][c].align(azi[k][c]); e = float(np.nanmax(np.abs(x.to_numpy() / y.where(y != 0).to_numpy() - 1))) if k != 'prima' else float(np.nanmax(np.abs(x.to_numpy() - y.to_numpy()))); la_fel = (x.notna().to_numpy() == y.notna().to_numpy()).all(); bine &= la_fel and e < 1e-6
f = n['fin_binance'].loc[zi, r.index]; bine &= float((f - fin.loc[zi, r.index]).abs().max()) < 1e-7 and abs(n['spread'].at[zi, 'PF_XBTUSD'] - 10) < .01 and 'PF_NOUUSD' in n['spread'].columns
c = os.path.join(tempfile.mkdtemp(), 'ist.npz'); Z.salveaza(n, c); m = Z.citeste(c); bine &= all(m[k][q].equals(n[k][q].astype('float32')) or (np.nan_to_num(m[k][q].to_numpy()) == np.nan_to_num(n[k][q].to_numpy())).all() for k in d for q in n[k])
print('TEST DATE', 'TRECUT' if bine else 'PICAT', len(R), 'raspunsuri'); sys.exit(0 if bine else 1)
