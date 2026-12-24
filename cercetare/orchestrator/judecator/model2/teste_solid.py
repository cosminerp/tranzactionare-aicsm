"""D. Soliditate: trimestre, regimuri, concentrare, factori, corelatii, placebo (scorurile mutate intre piete, cu aceeasi persistenta)."""
from rapid_m2 import *
import glob, os
t0 = time.time(); W = Lume(); K = Rapid(W); K.inc = np.load(LM + 'inc_baza.npy'); b, H = K.fa(H=True); s = b['2025':]; R = {}
q = b.net.resample('QE').sum() * 100; R['trimestre'] = {str(k.date())[:7]: round(v, 1) for k, v in q.items()}; print('trimestre', R['trimestre'], '| seif pe plus', int((q['2025':] > 0).sum()), 'din 8; tot', int((q > 0).sum()), 'din', len(q)); m = b.net.resample('ME').sum() * 100; print('luni pe plus seif', int((m['2025':] > 0).sum()), 'din', len(m['2025':]), 'cea mai rea', round(m.min(), 1))
btc = pd.Series(np.load(M2 + 'aux_v4.npz')['R'][:, W.btc].astype(float), W.T); mm = (1 + btc).cumprod().resample('ME').last().pct_change(); et = mm.map(lambda x: 'urcare' if x > .10 else 'coborare' if x < -.10 else 'lateral'); et.index = et.index.to_period('M')
def reg(r): e = pd.Series(r.index.to_period('M'), index=r.index).map(et.to_dict()); return {k: (int((e == k).sum()), round(36500 * r[e == k].mean(), 1), round(nw_t(r[e == k]), 2)) for k in ('urcare', 'lateral', 'coborare')}
R['regimuri seif'], R['regimuri tot'] = reg(s.net), reg(b.net); print('regimuri seif', R['regimuri seif'], '\nregimuri tot', R['regimuri tot'])
for n, x in (('seif', s.net), ('tot', b.net)): y = x.sort_values(); R['fara_10_zile ' + n] = masura(x.drop(y.index[-10:])); print('fara cele mai bune 10 zile', n, R['fara_10_zile ' + n])
ii = W.T.get_indexer(b.index); h = H[ii].astype(float); r = np.zeros((W.n, W.N)); r[1:] = K.r[:-1]; co = np.zeros((W.n, W.N)); co[1:] = K.cost[:-1]; fk = np.zeros((W.n, W.N)); fk[1:] = K.fk[:-1]; tr = np.abs(np.diff(np.vstack([np.zeros((1, W.N)), h]), axis=0)); c = h * r[ii] - tr * co[ii] - h * fk[ii]; ms = b.index >= '2025-01-01'
for n, k in (('seif', ms), ('tot', np.ones(len(b), bool))):
    ap = pd.Series(c[k].sum(0) * 100, W.act).sort_values(ascending=False); ap = ap[ap != 0]; print(n, 'monede pe plus %d din %d; cele mai bune 5: %s; cele mai rele 5: %s' % ((ap > 0).sum(), len(ap), ap.head(5).round(1).to_dict(), ap.tail(5).round(1).to_dict())); bune = [list(W.act).index(x) for x in ap.index[:5]]; kk = K.k.copy(); kk[:, bune] = False; K5 = Rapid(W, kr=kk); K5.inc = K.inc; f = K5.fa(); R['fara_5_monede ' + n] = fisa(f)['seif' if n == 'seif' else 'tot']; print('   fara ele:', R['fara_5_monede ' + n])
L_, S_ = np.where(h > 0, h, 0), np.where(h < 0, h, 0); pi = np.array([np.nanmean(np.where(K.k[i - 1], r[i], np.nan)) for i in ii]); 
for n, k in (('seif', ms), ('tot', np.ones(len(b), bool))): print(n, 'LONG fata de media pietei %.1f%%, SHORT %.1f%%' % tuple(36500 * ((x * r[ii]).sum(1) - x.sum(1) * pi)[k].mean() for x in (L_, S_)))
# factori + finantare + fluxurile celorlalti
F = pd.read_pickle(L + 'factori.pkl').reindex(b.index); fl = {os.path.basename(f)[:-4]: pd.read_csv(f, index_col=0, parse_dates=True).net for f in glob.glob('/home/claude/orch/comun/fluxuri/*.csv') if 'model2' not in f}; F['finantare'] = fl['finantare'].reindex(b.index)
def ols(y, X, k=10):
    Z = np.column_stack([np.ones(len(y)), X]); A = np.linalg.inv(Z.T @ Z); be = A @ Z.T @ y; e = y - Z @ be; u = Z * e[:, None]; S = u.T @ u
    for i in range(1, k + 1): G = u[i:].T @ u[:-i]; S += (1 - i / (k + 1)) * (G + G.T)
    return be, be / np.sqrt(np.diag(A @ S @ A)), 1 - e.var() / y.var()
for n, a, z in (('seif', '2025', '2026'), ('DEV', '2022-07-13', '2024'), ('tot', '2022-07-13', '2026')): y = b.net[a:z]; X = F.loc[y.index].fillna(0); be, t, r2 = ols(y.to_numpy(), X.to_numpy()); R['alfa ' + n] = {'net': 36500 * y.mean(), 'alfa': 36500 * be[0], 't': t[0], 'r2': r2, 'bete': dict(zip(X.columns, be[1:].round(2)))}; print('alfa', n, 'net %.1f -> %.1f (t %.2f) R2 %.2f' % (36500 * y.mean(), 36500 * be[0], t[0], r2), R['alfa ' + n]['bete'])
R['corelatii'] = {n: {k: round(float(b.net[a:].corr(v)), 2) for k, v in fl.items()} for n, a in (('seif', '2025'), ('tot', '2022-07-13'))}; print('corelatii', R['corelatii']); json.dump(R, open(LM + 'rez_d.json', 'w'), default=float, indent=1); print('timp', round(time.time() - t0, 1))
