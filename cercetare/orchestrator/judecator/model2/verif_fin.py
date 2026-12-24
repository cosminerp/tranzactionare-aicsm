import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare'); from motorul_meu import *
M2 = '/home/claude/orch/s_model2/lucru/'; a = np.load(M2 + 'aux_v4.npz'); T = pd.DatetimeIndex(a['T']).as_unit('ns'); act, perp = a['activ'], a['perp']
f = pd.read_csv(D + 'binance_finantare.csv.gz', dtype={'simbol': 'category'}); f['zi'] = (pd.to_datetime(f.ts, unit='ms') - pd.Timedelta(hours=1)).dt.floor('D'); ff = f.groupby(['zi', 'simbol'], observed=True).rata.sum().unstack().reindex(T)
f['zi2'] = ((f.ts / 60000).round() - 1) // 1440; f2 = f.groupby(['zi2', 'simbol'], observed=True).rata.sum().unstack(); f2.index = pd.to_datetime(f2.index * 86400, unit='s'); f2 = f2.reindex(T)
cel, s1, s2, tot = [], 0, 0, 0; E = a['E'].astype(bool)
for i, p in enumerate(perp):
    if p not in ff: continue
    m, h, q = ff[p].to_numpy(float), a['fb'][:, i].astype(float), f2[p].to_numpy(float); r = np.isfinite(a['R'][:, i]); k = r & (np.abs(np.nan_to_num(m) - np.nan_to_num(h)) > 1e-6); tot += r.sum(); s1 += k.sum(); d = np.abs(np.nan_to_num(q) - np.nan_to_num(h)); k2 = r & (d > 1e-5) & E[:, i]; s2 += k2.sum()
    for x in np.flatnonzero(k)[:3]: cel.append((p, str(T[x].date()), round(float(m[x]), 5) if m[x] == m[x] else None, round(float(h[x]), 5) if h[x] == h[x] else None, bool(E[x, i]), float(a['vp'][x, i])))
print('zile-moneda cu finantare diferita (aceeasi impartire pe zile): %d din %d' % (s1, tot), cel[:12]); print('zile-moneda eligibile unde impartirea (d 00:00, d+1 00:00] la minut difera de a lui (-1 ora): %d' % s2)
# cat de des plateste Binance la fiecare ora (monede cu plata la 1 ora: plata de la 00:00-01:00 cade in ziua gresita?)
f['ora'] = (pd.to_datetime(f.ts, unit='ms') + pd.Timedelta(minutes=1)).dt.hour; f['an'] = pd.to_datetime(f.ts, unit='ms').dt.year; print('plati la ora 1 (contracte cu plata din ora in ora), pe ani:', f[f.ora == 1].groupby('an').size().to_dict(), 'din', f.groupby('an').size().to_dict())
