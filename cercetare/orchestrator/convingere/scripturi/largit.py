"""B, a doua parte: puterea cinstita a fiecarei surse si portofoliul largit cu A si F7; socul 10.10.2025 pus pe pozitiile fiecarei zile.   greu python3 -W ignore largit.py"""
import json, sys, warnings; warnings.filterwarnings('ignore'); sys.path.insert(0, '<lucru>/comun')
import numpy as np, pandas as pd, comun as C
FX = '<lucru>/comun/fluxuri/'; J = '<lucru>/s_judecator/lucru/cont_ai/'; L = '<lucru>/s_manager/lucru/'; O = '<lucru>/s_convingere/lucru/'; AN = 365 ** .5
g = lambda f: pd.read_csv(f, index_col=0, parse_dates=True).net
K = {'TB': g(J + 'cinstit_trend_btc_eth.csv'), 'TS': g(J + 'cinstit_trend_saptamanal.csv'), 'M2': g(J + 'cinstit_model2.csv'), 'A': g(L + 'model_A_aplicatie.csv'), 'F7': g(FX + 'finantare.csv')}
LUNG = {'TB': g(FX + 'trend_btc_eth.csv'), 'TS': pd.concat([g(FX + 'trend_saptamanal.csv')[:K['TS'].index[0] - pd.Timedelta(days=1)], K['TS']]), 'M2': K['M2'], 'A': K['A'], 'F7': K['F7']}
sh = lambda x: float(x.mean() / x.std() * AN); D = {}
for s in K:
    x = LUNG[s]; x = x.loc[(x != 0).idxmax():]; n = len(x) / 365; D[s] = dict(ani=round(n, 1), masurat=round(sh(x), 2), pana_2024=round(sh(x[:'2024']), 2), vazuti_2025_26=round(sh(x['2025':]), 2), cinstit=round(sh(x) * n / (n + 4), 2), nesiguranta=round((1 / (n + 4)) ** .5, 2))
    print(s, D[s])
de = '2022-07-13'; R = pd.DataFrame({s: x[de:'2026-12-23'] for s, x in K.items()}).fillna(0.); k = R.corr(); print(k.round(2).to_string()); w = R.resample('W-WED').sum().corr(); print('pe saptamani'); print(w.round(2).to_string())
def comb(S, red=None):
    a = np.array([D[s]['cinstit'] for s in S]); q = w.loc[S, S].to_numpy(); ri = np.linalg.solve(q, a); ri = np.maximum(ri, 0); ri = ri / np.sqrt(ri @ q @ ri); return float(a @ ri), dict(zip(S, ri.round(2)))
for S in (['TB', 'TS', 'M2'], ['TB', 'TS', 'M2', 'A'], ['TB', 'TS', 'M2', 'F7'], ['TB', 'TS', 'M2', 'A', 'F7'], ['TS', 'M2', 'A', 'F7'], ['M2', 'A', 'F7']):
    s_, ri = comb(S); x = sum(R[q] / R[q].std() * ri[q] for q in S); print('+'.join(S), 'putere cinstita', round(s_, 2), 'riscuri', ri, '| masurata pe aceeasi fereastra', round(sh(x), 2), 'pana 2024', round(sh(x[:'2024']), 2)); D['+'.join(S)] = dict(cinstit=round(s_, 2), riscuri={a: float(b) for a, b in ri.items()}, masurat=round(sh(x), 2), pana_2024=round(sh(x[:'2024']), 2), vol_kelly_pe_zi_pct=round(100 * s_ / AN, 2))
# socul: miscarile din ora in ora de pe 10-11.10.2025 peste pozitiile fiecarei zile
z = np.load(O + 'portofoliu.npz'); T, sim, zile = z['T'].astype(float), z['sim'], pd.DatetimeIndex(z['zile']); c = pd.concat([C.panou(f, ['c'])['c'] for f in ('kraken_orar.csv.gz', 'kraken_scoase_orar.csv.gz')], axis=1); c = c.loc[:, ~c.columns.duplicated()]; l = pd.concat([C.panou(f, ['l'])['l'] for f in ('kraken_orar.csv.gz', 'kraken_scoase_orar.csv.gz')], axis=1); l = l.loc[:, ~l.columns.duplicated()]
p = c.loc['2025-10-10 19:00':'2025-10-11 06:00']; b = p.iloc[0]; m = (p / b - 1); jos = (l.loc['2025-10-10 20:00':'2025-10-11 06:00'] / b - 1); med = m.median(axis=1); print('mediana contractelor, ora cu ora %:', (100 * med).round(1).tolist(), '| minim pe ora, mediana %:', (100 * jos.median(axis=1)).round(1).tolist()[:4])
ms = m.reindex(columns=sim); ms = ms.apply(lambda col: col.fillna(med)); ml = jos.reindex(columns=sim).apply(lambda col: col.fillna(jos.median(axis=1)))
x = ms.to_numpy() @ T.T; rau = x.min(0); y = (ml.to_numpy() @ np.where(T > 0, T, 0).T + ms.iloc[1:].to_numpy() @ np.where(T < 0, T, 0).T).min(0); br = np.abs(T).sum(1)
for et, v in (('la inchiderea orei', rau), ('pe minimul orei, SHORT-urile la inchidere', y)): q = 1 / np.maximum(-v / br + .05, 1e-3); print(et, 'pierderea contului la expunerea lui, %:', np.quantile(100 * v, (0, .01, .05, .25, .5)).round(2), '| levierul brut care supravietuieste: in 99% din zile', round(float(np.quantile(q, .01)), 1), 'in 95%', round(float(np.quantile(q, .05)), 1), 'in 75%', round(float(np.quantile(q, .25)), 1)); D['soc ' + et] = dict(p1=float(np.quantile(100 * v, .01)), p5=float(np.quantile(100 * v, .05)), mediana=float(np.median(100 * v)), levier99=float(np.quantile(q, .01)), levier95=float(np.quantile(q, .05)))
json.dump(D, open(O + 'largit.json', 'w'), indent=1, ensure_ascii=False, default=float)
