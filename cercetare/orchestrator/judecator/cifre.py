from rapid import *
g = pd.read_pickle(L + 'realist.pkl').net; f0 = pd.read_csv('/home/claude/orch/comun/fluxuri/finantare.csv', index_col=0, parse_dates=True); print('fluxul lui: net = brut - cost + finantare, abatere maxima %.1e; zile lipsa %d; %s..%s' % ((f0.net - (f0.brut - f0.cost + f0.finantare)).abs().max(), pd.date_range(f0.index[0], f0.index[-1]).size - len(f0), f0.index[0].date(), f0.index[-1].date()))
def oprire(x, dd=.10, a26=-.03, a52=0.0):
    c = np.cumsum(x); vf = np.maximum(np.maximum.accumulate(c), 0); k = np.flatnonzero(vf - c >= dd); st = k[0] if len(k) else None
    for zi, p in ((182, a26), (364, a52)):
        if len(c) >= zi and c[zi - 1] < p and (st is None or st > zi): st = zi
    return st, c[min(st if st is not None else len(c) - 1, len(c) - 1)] * 100
for nume, f in (('realist', g['2022-04-22':]), ('finantare.csv', f0.net)):
    R = pd.DataFrame([(a, *oprire(f[a:].to_numpy()[:728])) for a in pd.date_range('2022-05-01', '2025-12-01', freq='MS')], columns=['start', 'oprit', 'rez']); R['an'] = np.where(R.start < '2024', '2022-2023', np.where(R.start < '2024-10', '2024 ian-sep', 'din oct 2024'))
    print(nume); print(R.groupby('an').agg(porniri=('rez', 'size'), oprite=('oprit', 'count'), rez_min=('rez', 'min'), rez_median=('rez', 'median'), rez_max=('rez', 'max'), zile_pana_la_oprire=('oprit', 'median')).round(1).to_string())
s = g['2025':]; m = s.resample('ME').sum() * 100; print('realist 2025-26: cea mai rea zi %.1f%%, cea mai rea luna %.1f%%, luni pe plus %d din %d; trimestre %s' % (100 * s.min(), m.min(), (m > 0).sum(), len(m), (s.resample('QE').sum() * 100).round(1).tolist()))
s2 = g['2022-04-22':'2024']; m2 = s2.resample('ME').sum() * 100; print('realist DEV: cea mai rea zi %.1f%%, cea mai rea luna %.1f%%' % (100 * s2.min(), m2.min()))
X = Date(); P = pregateste(X); K = teren_kraken(X, P); b, H = K.fa('2022-03-23', '2026-12-23', H=True); bet = np.nan_to_num(P['beta'], nan=1.)
for q, (a, z) in {'T4 2022': ('2022-10-01', '2022-12-31'), 'T4 2023 - T1 2024': ('2023-10-01', '2024-03-31'), 'T4 2024': ('2024-10-01', '2024-12-31')}.items():
    i = np.array([K.zile.get_loc(t) for t in pd.date_range(a, z)]); h = H[i]; r = K.rz[i]; lo, sh = np.where(h > 0, h, 0), np.where(h < 0, h, 0); B = r[:, X.btc]; el = K.el[i] == 1; ew = np.array([r[k][el[k]].mean() for k in range(len(i))]); print(q, 'net %.1f | LONG pret %.1f, SHORT pret %.1f | BTC %.0f%%, media monedelor %.0f%% | finantare %.1f' % (100 * b.net[a:z].sum(), 100 * (lo * r).sum(), 100 * (sh * r).sum(), 100 * B.sum(), 100 * ew.sum(), 100 * b.finantare[a:z].sum()))
c = b.net['2022-04-22':].cumsum(); v = c.cummax(); k = (v - c).idxmax(); print('scaderea maxima: de la', c[:k].idxmax().date(), 'pana la', k.date(), round(100 * (v - c).max(), 1)); r1 = b.net.rolling(365).sum() * 100; print('net pe 365 de zile alunecatoare, la sfarsit de semestru:', r1['2023-04-30':].resample('2QE').last().round(0).to_dict())
