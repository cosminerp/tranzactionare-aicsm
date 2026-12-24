"""Proba de supravietuire (descriptiva, numai DEV): ce urmeaza dupa abateri mari, pe panouri zilnice cu tot cu monedele scoase, fata de aceleasi monede existente in lista de azi. greu python3 supravietuire.py"""
from zilnic_a6 import *
def tz(x, z):
    m = np.isfinite(x); x, z = x[m], z[m]
    if len(x) < 20: return None
    u, k = np.unique(z, return_inverse=True); s = np.bincount(k, x - x.mean()); return [round(1e4 * float(x.mean()), 1), round(float(x.mean() / (np.sqrt((s ** 2).sum()) / len(x))), 2), len(x), len(u)]
def tabel(X, azi, univ):
    e, beta, sg = rezid_zi(X); T, N = e.shape; O = X['o']; s0 = lambda H: intarzie(sg, H - 1); T_ = {}; Z = np.repeat(np.arange(T)[:, None], N, 1)
    def fwd(H):
        y = np.full((T, N), np.nan); y[:T - H - 1] = O[1 + H:] / O[1:T - H] - 1; return y - beta[..., 0] * y[:, :1] - beta[..., 1] * y[:, 1:2]
    Y = {H: fwd(H) for H in (1, 2, 3, 5)}; grup = {'toate, cu cele scoase': univ, 'numai cele din lista de azi': univ & azi[None, :]}
    for H0 in (1, 3, 5):
        z = rul(e, H0) / (s0(H0) * np.sqrt(H0)); vr = np.log(np.maximum(rul(X['v'], H0) / H0, 1e-9) / np.maximum(intarzie(X['mv'], H0), 1e-9))
        for vn, k in (('volum >=3x', vr >= np.log(3)), ('volum 1-3x', (vr >= 0) & (vr < np.log(3))), ('volum <1x', vr < 0)):
            for sn, sg_ in (('cadere', -1), ('urcare', 1)):
                for g, u in grup.items():
                    m = u & np.isfinite(z) & (z * sg_ >= 2.5) & k; T_[f'{H0} zile, {sn}, {vn}, {g}'] = {f'{H}z': tz(Y[H][m], Z[m]) for H in Y}
    T_['fara conditie (media)'] = {g: {f'{H}z': tz(Y[H][u & np.isfinite(e)], Z[u & np.isfinite(e)]) for H in Y} for g, u in grup.items()}; return T_
lista60 = {moneda(s) for s in panou('orar.csv.gz', ['c'])['c'].columns}
X = incarca_perp(); azi = np.array([moneda(s) in lista60 for s in X['S']]); J = {'binance_perp (primele 60 dupa volum)': tabel(X, azi, X['top'])}
P = kraken_zilnic(); P = {k: v[v.index < pd.Timestamp('2025-01-01')] for k, v in P.items()}; S = ['PF_XBTUSD', 'PF_ETHUSD'] + [s for s in P['c'].columns if s not in ('PF_XBTUSD', 'PF_ETHUSD')]; idx = pd.date_range(P['c'].index[0], P['c'].index[-1])
K = {k: P[k][S].reindex(idx).to_numpy(np.float64) for k in 'ohlc'}; K['v'] = np.nan_to_num(P['vol'][S].reindex(idx).to_numpy(np.float64)) * np.nan_to_num(K['c']); real = np.isfinite(K['c']); C = pd.DataFrame(K['c']).ffill(limit=10).to_numpy(); K['real'] = real; K['o'] = np.where(real, K['o'], C); K['c'] = C; K['r'] = np.vstack([np.full((1, len(S)), np.nan), np.diff(np.log(C), axis=0)]); K['r'][~real] = np.nan
K['ist'] = np.nan_to_num(rul(np.isfinite(K['r']).astype(float), 90)) >= 90; K['mv'] = pd.DataFrame(np.where(real, K['v'], np.nan)).rolling(30, min_periods=30).median().to_numpy(); q = np.where(K['ist'] & real, np.nan_to_num(K['mv']), 0.); q[:, :2] = 0; rg = (-q).argsort(1, kind='stable').argsort(1); K['top'] = (rg < 60) & (q >= 1e5)
azik = np.array([s in P_ for P_ in [set(panou('kraken_zilnic.csv.gz', ['c'])['c'].columns)] for s in S]); print('Kraken: contracte in DEV', int(np.isfinite(K['c']).any(0).sum()), 'din care scoase', int((np.isfinite(K['c']).any(0) & ~azik).sum()), '| eligibile pe zi', {y: round(K['top'][idx.year == y].sum(1).mean(), 1) for y in (2022, 2023, 2024)})
J['kraken_zilnic complet (volum median >= 100.000 USD)'] = tabel(K, azik, K['top'])
json.dump(J, open(LUCRU + 'supravietuire.json', 'w'), ensure_ascii=False, indent=1)
for a, b in J.items():
    print('\n##', a)
    for c, d in b.items(): print('  ', c, '|', d if c.startswith('fara') else ' | '.join(f'{x}: {y}' for x, y in d.items()))
