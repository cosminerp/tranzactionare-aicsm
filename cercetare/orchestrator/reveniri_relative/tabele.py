"""Tabelele descriptive din protocol (numai DEV; nu sunt variante). greu python3 tabele.py"""
from variante import *
X = pregateste(incarca()); T, N = X['e'].shape; O, C, idx = X['o'], X['c'], X['idx']; J = {}; zi = np.arange(T) // 24
def inainte(H, acop=True):
    y = np.full((T, N), np.nan); y[:T - H - 1] = O[1 + H:] / O[1:T - H] - 1
    if acop: y = y - X['beta'][..., 0] * y[:, :1] - X['beta'][..., 1] * y[:, 1:2]
    return y
def tz(x, z):                                                    # medie si t cu erori pe zile (blocuri), in pb
    m = np.isfinite(x); x, z = x[m], z[m]
    if len(x) < 10: return None
    u, k = np.unique(z, return_inverse=True); s = np.bincount(k, x - x.mean()); return [round(1e4 * float(x.mean()), 1), round(float(x.mean() / (np.sqrt((s ** 2).sum()) / len(x))), 2), len(x), len(u)]
ZI = np.repeat(zi[:, None], N, 1); OR = (1, 2, 4, 8, 12, 24, 48)
ev, z, v = soc_piata(X, 5., 0.); evs, _, _ = soc_piata(X, 5., 0., 1); a = {}
for nume, e_, sg in (('cadere', ev, 1), ('urcare', evs, -1)):
    for vn, k in (('volum>=5x', v >= 5), ('volum<5x', v < 5)):
        a[nume + ' ' + vn] = {f'{H}h': tz((sg * inainte(H, False)[:, :2].mean(1))[e_ & k], zi[e_ & k]) for H in OR}
J['soc_piata_revenire_pb [medie, t, ore, zile]'] = a
z, v = soc_moneda(X); a = {}
for nume, sg in (('cadere', -1), ('urcare', 1)):
    for vn, k in (('volum>=5x', v >= 5), ('volum<5x', v < 5)):
        m = X['ok'] & (z * sg >= 8) & k; a[nume + ' ' + vn] = {f'{H}h': tz((-sg * inainte(H))[m], ZI[m]) for H in OR}
J['soc_moneda_revenire_acoperita_pb [medie, t, ore, zile]'] = a
a = {}
for H0, zz in ((6, abatere(X['e'], 6)), (24, abatere(X['e'], 24)), (72, abatere(X['e'], 72)), (120, abatere(X['e'], 120))):
    vr = volum_rel(X, H0); y = inainte(24); six = (np.arange(T) % 6 == 5)[:, None]
    for l, h in ((1, 2), (2, 3), (3, 99)):
        M = X['ok'] & six & (np.abs(zz) >= l) & (np.abs(zz) < h) & np.isfinite(vr) & np.isfinite(y); q = np.quantile(vr[M], [1 / 3, 2 / 3]); x = -np.sign(zz) * y
        a[f'reziduu {H0}h, |z| {l}-{h}'] = {'volum mic': tz(x[M & (vr < q[0])], ZI[M & (vr < q[0])]), 'volum mediu': tz(x[M & (vr >= q[0]) & (vr < q[1])], ZI[M & (vr >= q[0]) & (vr < q[1])]), 'volum mare': tz(x[M & (vr >= q[1])], ZI[M & (vr >= q[1])])}
J['revenire_pe_urmatoarele_24h_dupa_z_si_volum_pb'] = a
b = np.full((T, 3), np.nan); g = np.vstack([O[1:] / O[:-1] - 1, C[-1:] / O[-1:] - 1]); b[:, :2] = g[:, :2]; g2 = np.where(X['elig'], g, np.nan); b[:, 2] = np.nanmean(np.where(np.isfinite(g2).any(1)[:, None], g2, 0), 1)
h = idx.hour.to_numpy(); an = idx.year.to_numpy(); wd = idx.dayofweek.to_numpy(); a = {}
for i, n in enumerate(('BTC', 'ETH', 'cos')): a[n] = {f'{k:02d}': [round(1e4 * float(b[(h == k) & (an == y), i].mean()), 2) for y in (2021, 2022, 2023, 2024)] + [round(1e4 * float(b[h == k, i].mean()), 2), round(float(b[h == k, i].mean() / b[h == k, i].std() * np.sqrt((h == k).sum())), 2)] for k in range(24)}
J['ora_deschiderii_UTC_pb [2021, 2022, 2023, 2024, toti, t]'] = a; a = {}
for i, n in enumerate(('BTC', 'ETH', 'cos')):
    d = b[:, i].reshape(-1, 24).sum(1); w = wd[::24]; y_ = an[::24]; a[n] = {k_: [round(1e4 * float(d[(w == k) & (y_ == y)].mean()), 1) for y in (2021, 2022, 2023, 2024)] + [round(1e4 * float(d[w == k].mean()), 1), round(float(d[w == k].mean() / d[w == k].std() * np.sqrt((w == k).sum())), 2)] for k, k_ in enumerate(('luni', 'marti', 'miercuri', 'joi', 'vineri', 'sambata', 'duminica'))}
J['ziua_saptamanii_pb [2021, 2022, 2023, 2024, toti, t]'] = a
inf = {}; mu, dec = invata_orar(X, inf); y = inf['y']; q = mu / (2 * X['ci']); s = [np.corrcoef(pd.Series(mu[t][k]).rank(), pd.Series(y[t][k]).rank())[0, 1] for t in dec for k in [np.isfinite(mu[t]) & np.isfinite(y[t])] if k.sum() >= 10]
J['A5_diagnostic'] = {'IC_rang_mediu': round(float(np.mean(s)), 4), 't_pe_momente_suprapuse': round(float(np.mean(s) / np.std(s) * np.sqrt(len(s) / 4)), 2), 'momente': len(s)}
real = inainte(24); M = np.isfinite(mu) & np.isfinite(real); J['A5_calculat_fata_de_realizat_pb'] = {f'{l}-{u} pb': tz((np.sign(mu) * real)[M & (np.abs(mu) * 1e4 >= l) & (np.abs(mu) * 1e4 < u)], ZI[M & (np.abs(mu) * 1e4 >= l) & (np.abs(mu) * 1e4 < u)]) for l, u in ((0, 5), (5, 10), (10, 15), (15, 20), (20, 30), (30, 999))}
json.dump(J, open(LUCRU + 'tabele.json', 'w'), ensure_ascii=False, indent=1)
for k, v in J.items():
    print('\n##', k)
    for a, b in v.items(): print('  ', a, b if not isinstance(b, dict) else '')  if not isinstance(b, dict) else print('  ', a, '|', ' | '.join(f'{x}: {y}' for x, y in b.items()))
