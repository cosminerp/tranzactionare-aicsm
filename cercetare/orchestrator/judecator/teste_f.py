from rapid import *
import time, glob, os
t0 = time.time(); X = Date(); P = pregateste(X); K = teren_kraken(X, P); b = K.fa('2022-03-23', '2026-12-23'); REZ = {}; ret = P['ret']
def ols_nw(y, F, k=10):
    Z = np.column_stack([np.ones(len(y)), F]); XtX = np.linalg.inv(Z.T @ Z); be = XtX @ Z.T @ y; e = y - Z @ be; u = Z * e[:, None]; S = u.T @ u
    for i in range(1, k + 1): w = 1 - i / (k + 1); G = u[i:].T @ u[:-i]; S += w * (G + G.T)
    V = XtX @ S @ XtX; return be, be / np.sqrt(np.diag(V)), 1 - e.var() / y.var()
cum = lambda n: dat(np.expm1(rulare(np.log1p(ret), n, n - 2, 'sum')))
F = {}
for nume, sem in {'trend30': -cum(30), 'revenire7': cum(7), 'vol_mica': P['vz'], 'marime_mic': P['vm'], 'trend90': -cum(90)}.items():
    s = np.where(np.isfinite(sem), sem, np.nan); el = K.el.astype(bool) & np.isfinite(s); F[nume] = K.fa('2022-03-23', '2026-12-23', sem=np.nan_to_num(s), el=el).brut
i = np.array([K.zile.get_loc(z) for z in b.index]); F['piata_egal'] = pd.Series([K.rz[k][K.el[k] == 1].mean() if K.el[k].any() else 0 for k in i], b.index); F['btc'] = pd.Series(K.rz[i, X.btc], b.index)
F = pd.DataFrame(F); print('castigul brut al factorilor pe an 2025-26:', (F['2025':].mean() * 36500).round(1).to_dict(), '\n   DEV:', (F['2022-04-22':'2024'].mean() * 36500).round(1).to_dict())
for per, (a, z) in {'2025-26': ('2025', '2026'), 'DEV': ('2022-04-22', '2024'), 'toata istoria': ('2022-04-22', '2026')}.items():
    for ce in ('net', 'brut'):
        y = b[ce][a:z]; f = F.loc[y.index]; be, t, r2 = ols_nw(y.to_numpy(), f.to_numpy()); REZ[f'{per} {ce}'] = {'alfa_an': 36500 * be[0], 't': t[0], 'r2': r2, 'bete': dict(zip(f.columns, be[1:].round(3))), 't_bete': dict(zip(f.columns, t[1:].round(1)))}
        print(f"{per} {ce}: fara factori {36500*y.mean():.1f} (t {nw_t(y):.2f}) -> alfa {36500*be[0]:.1f} (t {t[0]:.2f}), R2 {r2:.2f}", dict(zip(f.columns, be[1:].round(2))), 't', dict(zip(f.columns, t[1:].round(1))))
# fluxurile existente ale celorlalte surse
G = {}
for f in sorted(glob.glob('/home/claude/orch/comun/fluxuri/*.csv')):
    n = os.path.basename(f)[:-4]
    if n == 'finantare': continue
    G[n] = pd.read_csv(f, index_col=0, parse_dates=True).net
G = pd.DataFrame(G); 
for per, (a, z) in {'2025-26': ('2025', '2026'), 'DEV': ('2022-04-22', '2024')}.items():
    y = b.net[a:z]; g = G.reindex(y.index); print('corelatii', per, {c: round(float(y.corr(g[c])), 2) for c in g}); REZ['corelatii ' + per] = {c: round(float(y.corr(g[c])), 3) for c in g}
    gg = g.fillna(0); gg = gg.loc[:, gg.std() > 0]; be, t, r2 = ols_nw(y.to_numpy(), gg.to_numpy()); print('   alfa fata de fluxuri: %.1f (t %.2f) R2 %.2f' % (36500 * be[0], t[0], r2), dict(zip(gg.columns, be[1:].round(2)))); REZ['alfa_fluxuri ' + per] = {'alfa_an': 36500 * be[0], 't': t[0], 'r2': r2}
bt = F.btc['2025':]; y = b.net['2025':]; be = np.cov(y, bt)[0, 1] / bt.var(); print('beta BTC %.3f corelatie %.3f; dupa BTC %.1f t %.2f' % (be, y.corr(bt), 36500 * (y - be * bt).mean(), nw_t(y - be * bt))); REZ['btc'] = {'beta': be, 'corelatie': y.corr(bt)}
json.dump(REZ, open(L + 'rez_f.json', 'w'), default=float, indent=1); F.to_pickle(L + 'factori.pkl'); print('timp', round(time.time() - t0, 1))
