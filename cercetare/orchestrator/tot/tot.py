"""Agentul pe tot: trăsături, arbori și cont pe fonduri din toate clasele. python3 tot.py trasaturi | arbori <Gf|Gt> <blocuri> | cont [examen]"""
import json, sys, time, warnings
import numpy as np, pandas as pd
warnings.filterwarnings('ignore'); F = np.float32; L = 'lucru/'; U = 'date/'
CL = ['indici', 'sectoare', 'marfuri', 'obligatiuni', 'valute', 'companii', 'monede']; BL = {'2008': ('2008-01-01', '2009-12-31'), '2010': ('2010-01-01', '2011-12-31'), '2012': ('2012-01-01', '2013-12-31'), '2014': ('2014-01-01', '2015-12-31'), '2016': ('2016-01-01', '2017-12-31'), '2018': ('2018-01-01', '2019-12-31'), '2020': ('2020-01-01', '2021-12-31'), '2022': ('2022-01-01', '2022-12-31'), '2023': ('2023-01-01', '2024-12-31'), '2025': ('2025-01-01', '2026-12-31')}
D = lambda x: pd.DataFrame(x)
def curata(a):
    d = D(a); m = d.rolling(5, center=True, min_periods=3).median(); return d.where(~((d / m - 1).abs() > .25)).to_numpy()
def panou(cale, K=None):
    z = np.load(cale, allow_pickle=True); P = [str(x) for x in z['piete']]; T = pd.to_datetime(z['zile']); a, c, o, h, l, v = (z[k].astype(float) for k in 'acohlv'); a[(a <= 0)] = np.nan; a = curata(a); k = a / c; return P, T, a, o * k, np.maximum(h * k, a), np.minimum(l * k, a), c * v
def trasaturi(lp, hi, lo, dv, cl, zi252=252):
    """lp = logaritmul prețului (zile × piețe). Întoarce numele și tabloul zile × piețe × trăsături; numai din trecut și ziua de azi."""
    d = D(lp).ffill(limit=5); r = d.diff(); X = {}; v60 = r.ewm(halflife=25, min_periods=40).std().clip(lower=5e-4); s = lambda h: (d - d.shift(h)) / (v60 * h ** .5)
    for h in (1, 2, 3, 5, 10, 21, 42, 63, 126, 189, 252, 504): X[f'z{h}'] = s(h)
    X['z12_1'] = (d.shift(21) - d.shift(252)) / (v60 * 231 ** .5); X['sez1'] = (d.shift(231) - d.shift(252)) / (v60 * 21 ** .5); X['sez2'] = (d.shift(483) - d.shift(504)) / (v60 * 21 ** .5)
    for a, b in ((8, 24), (16, 48), (32, 96)): X[f'macd{a}'] = (d.ewm(span=a, min_periods=b).mean() - d.ewm(span=b, min_periods=b).mean()) / (v60 * b ** .5)
    H, W = D(np.log(hi)), D(np.log(lo))
    for h in (63, 252): X[f'sub_max{h}'] = (d - H.rolling(h, min_periods=h // 2).max()) / (v60 * h ** .5); X[f'peste_min{h}'] = (d - W.rolling(h, min_periods=h // 2).min()) / (v60 * h ** .5)
    v5, v20, v250 = (r.rolling(n, min_periods=max(4, n * 2 // 3)).std() for n in (5, 20, 250)); X['v5_60'] = np.log((v5 / v60).clip(.05, 20)); X['v20_250'] = np.log((v20 / v250).clip(.05, 20)); X['v60'] = np.log(v60)
    X['str63'] = r.rolling(63, min_periods=40).skew(); X['max21'] = r.rolling(21, min_periods=14).max() / v60; X['min21'] = r.rolling(21, min_periods=14).min() / v60
    for h in (21, 63): X[f'drept{h}'] = (d - d.shift(h)) / r.abs().rolling(h, min_periods=h * 2 // 3).sum()
    q = D(np.log(np.where(dv > 0, dv, np.nan))); X['vol5_60'] = q.rolling(5, min_periods=3).mean() - q.rolling(60, min_periods=30).mean(); X['amplit'] = ((H - W).rolling(10, min_periods=6).mean()) / v60
    cl = np.asarray(cl)
    for k in ('z5', 'z21', 'z63', 'z252'):
        M, R = np.full(lp.shape, np.nan), np.full(lp.shape, np.nan); x = X[k].to_numpy()
        for c in np.unique(cl): j = np.flatnonzero(cl == c); M[:, j] = np.nanmean(x[:, j], 1, keepdims=True); R[:, j] = D(x[:, j]).rank(axis=1, pct=True).to_numpy()
        X[f'{k}_clasa'], X[f'{k}_rang'] = M, R
    return list(X), np.stack([np.asarray(x, F) for x in X.values()], 2), v60.to_numpy()
def context(P, T, a):
    g = lambda p: pd.Series(a[:, P.index(p)], T).ffill(limit=10); C = {}; vix = g('^VIX'); C['vix'] = np.log(vix); C['vix_panta'] = np.log(vix / g('^VIX3M')); C['vix5'] = np.log(vix / vix.shift(5))
    for p, e in (('SPY', 'actiuni'), ('TLT', 'oblig'), ('DX-Y.NYB', 'dolar'), ('GLD', 'aur'), ('DBC', 'marfa'), ('HYG', 'credit')):
        d = np.log(g(p)); r = d.diff(); v = r.ewm(halflife=25, min_periods=40).std()
        for h in (21, 126): C[f'{e}{h}'] = (d - d.shift(h)) / (v * h ** .5)
    C['dob10'] = g('^TNX') - g('^TNX').shift(63); C['dob3l'] = g('^IRX'); C['panta'] = g('^TNX') - g('^IRX'); return pd.DataFrame(C)
def tinta(lp, lo, v, h=10):
    d = D(lp).ffill(limit=5).to_numpy(); n = len(d); y = np.full(d.shape, np.nan); y[:n - h] = d[h:] - lo[1:n - h + 1]; return np.clip(y / (v * h ** .5), -4, 4).astype(F)
def scrie():
    K = json.load(open('tot_tickere.json'))['clase']; P, T, a, o, h, l, dv = panou(U + 'tot/pret.npz'); C = context(P, T, a); j = [i for i, p in enumerate(P) if K[p] != 'context']; cl = [CL.index(K[P[i]]) for i in j]
    lp = np.log(a[:, j]); N, X, v = trasaturi(lp, h[:, j], l[:, j], dv[:, j], cl); ADV = D(dv[:, j]).rolling(63, min_periods=30).median().to_numpy(); y = tinta(lp, np.log(o[:, j]), v); print('fonduri', X.shape, flush=True)
    ok = np.isfinite(X[:, :, N.index('z126')]) & np.isfinite(lp) & (ADV > 1e6); zi, pi = np.nonzero(ok); Cv = C.to_numpy(F); np.savez(L + 'fonduri.npz', X=np.concatenate([X[zi, pi], Cv[zi], np.array(cl, F)[pi][:, None]], 1), y=y[zi, pi], zi=zi.astype(np.int32), pi=pi.astype(np.int16), nume=np.array(N + list(C) + ['clasa'])); np.savez_compressed(L + 'piata.npz', P=np.array(P)[j], cl=np.array(cl), T=T.to_numpy('datetime64[D]'), a=a[:, j], o=o[:, j], v=v, adv=ADV, rf=pd.Series(a[:, P.index('^IRX')]).ffill().to_numpy())
    pc, Tc, a, o, h, l, dv = panou(U + 'companii/pret.npz'); lp = np.log(a); N2, X, v = trasaturi(lp, h, l, dv, [5] * len(pc)); y = tinta(lp, np.log(o), v); ADV = D(dv).rolling(63, min_periods=30).median().to_numpy(); ok = np.isfinite(X[:, :, N.index('z126')]) & np.isfinite(y) & (ADV > 3e6); ok[np.arange(len(ok)) % 5 != 0] = False; zi, pi = np.nonzero(ok); Cc = C.reindex(Tc).to_numpy(F); assert N2 == N
    np.savez(L + 'companii.npz', X=np.concatenate([X[zi, pi], Cc[zi], np.full((len(zi), 1), 5, F)], 1), y=y[zi, pi], T=Tc.to_numpy('datetime64[D]')[zi]); print('companii', len(zi), flush=True); del X
    A = np.load('date/aux_v5.npz', allow_pickle=True); R = A['R'].astype(float); vm = A['volm'].astype(float); rg = D(np.where(A['E'] & np.isfinite(vm), vm, np.nan)).rank(axis=1, ascending=False).to_numpy(); j = np.flatnonzero((rg <= 150).any(0)); r = np.log1p(np.clip(R[:, j], -.95, 5)); lp = np.where(np.isfinite(r), np.nancumsum(r, 0), np.nan); T3 = pd.DatetimeIndex(A['T']); pr = np.exp(lp)
    N3, X, v = trasaturi(lp, pr, pr, vm[:, j], [6] * len(j)); assert N3 == N; n = len(lp); y = np.full(lp.shape, np.nan); y[:n - 10] = lp[10:] - lp[:n - 10]; y = np.clip(y / (v * 10 ** .5), -4, 4); ok = np.isfinite(X[:, :, N.index('z126')]) & np.isfinite(y) & (rg[:, j] <= 150); ok[np.arange(n) % 3 != 0] = False; zi, pi = np.nonzero(ok); Cm = C.reindex(C.index.union(T3)).ffill(limit=5).reindex(T3).to_numpy(F); np.savez(L + 'monede.npz', X=np.concatenate([X[zi, pi], Cm[zi], np.full((len(zi), 1), 6, F)], 1), y=y[zi, pi].astype(F), T=T3.to_numpy('datetime64[D]')[zi]); print('monede', len(zi), flush=True)
def arbori(care, blocuri):
    import lightgbm as lgb
    f = np.load(L + 'fonduri.npz'); T = np.load(L + 'piata.npz')['T']; X, y, zi = f['X'], f['y'], f['zi']; nm = [str(x) for x in f['nume']]; t0 = time.time(); alt = [np.load(L + q) for q in ('companii.npz', 'monede.npz')] if care == 'Gt' else []
    for b in blocuri:
        z0, z1 = np.searchsorted(T, np.datetime64(BL[b][0])), np.searchsorted(T, np.datetime64(BL[b][1]), 'right'); tr = np.flatnonzero((zi < z0 - 15) & (zi % 2 == 0) & np.isfinite(y)); te = np.flatnonzero((zi >= z0 - 1) & (zi < z1)); lim = T[z0 - 15]; XX, yy = [X[tr]], [y[tr]]
        for q in alt: k = q['T'] < lim; XX.append(q['X'][k]); yy.append(q['y'][k])
        XX, yy = np.concatenate(XX), np.concatenate(yy); c = XX[:, -1].astype(int); cnt = np.bincount(c, minlength=7); w = (len(yy) / max((cnt > 0).sum(), 1) / np.maximum(cnt, 1))[c]; S = lgb.Dataset(XX, yy, weight=w, categorical_feature=[len(nm) - 1], params=dict(max_bin=63, verbose=-1)).construct(); p = pt = imp = 0
        for sam in range(3): M = lgb.train(dict(objective='regression', num_leaves=31, min_data_in_leaf=2000, learning_rate=.03, feature_fraction=.5, bagging_fraction=.5, bagging_freq=1, lambda_l2=10., max_bin=63, num_threads=2, verbose=-1, seed=sam), S, 300); p = p + M.predict(X[te]); pt = pt + M.predict(X[tr[::3]]); imp = imp + M.feature_importance('gain')
        np.savez_compressed(f'{L}{care}_{b}.npz', te=te, p=(p / 3).astype(F), ab=pt.std() / 3, imp=imp); g = np.isfinite(y[te]); print(care, b, 'rânduri', cnt.tolist(), 'corelație' , round(float(np.corrcoef(p[g], y[te][g])[0, 1]), 4) if int(b) < 2023 else '(ascunsă)', round(time.time() - t0), 's', flush=True); del S, XX, yy
def scor(care, f, q):
    n, N = q['a'].shape; s = np.full((n, N), np.nan); zi, pi = f['zi'], f['pi']; nm = [str(x) for x in f['nume']]
    if care == 'L': s[zi, pi] = 1.
    elif care == 'R': s[zi, pi] = np.mean([np.tanh(np.nan_to_num(f['X'][:, nm.index(f'z{h}')])) for h in (21, 63, 126, 252)], 0)
    else:
        for b in BL:
            try: g = np.load(f'{L}{care}_{b}.npz')
            except FileNotFoundError: continue
            s[zi[g['te']], pi[g['te']]] = np.tanh(1.5 * g['p'] / float(g['ab']))
    return s
def cont(s, q, pas=.1, rau=1.):
    a, o, v, cl = D(q['a']).ffill(limit=5).to_numpy(), q['o'], q['v'], q['cl']; n, N = a.shape; on = np.nan_to_num(o[1:] / a[:-1] - 1); on = np.vstack([np.zeros((1, N)), np.clip(on, -.5, .5)]); idz = np.clip(np.nan_to_num(a / o - 1), -.5, .5); tot = np.vstack([np.zeros((1, N)), np.nan_to_num(a[1:] / a[:-1] - 1)]); rupt = ~np.isfinite(o); on[rupt] = tot[rupt]; idz[rupt] = 0
    bun = np.isfinite(s) & (np.nan_to_num(q['adv']) > 3e6) & np.isfinite(v); u = np.where(bun, np.nan_to_num(s) / np.maximum(v, 5e-4), 0.); W = np.zeros((n, N)); rf = np.nan_to_num(q['rf']) / 100 / 252; cst = np.where(np.nan_to_num(q['adv']) > 5e7, 2, np.where(np.nan_to_num(q['adv']) > 1e7, 4, 8)) * 1e-4 * rau; PC = {}
    for c in np.unique(cl):
        j = np.flatnonzero(cl == c); k = bun[:, j].sum(1, keepdims=True); w = np.where(k >= 2, u[:, j] / np.maximum(k, 1), 0.); brut = np.r_[0, (w[:-1] * (tot[1:, j] - rf[1:, None])).sum(1)]; sig = pd.Series(np.where(k[:, 0] >= 2, brut, np.nan)).rolling(252, min_periods=126).std().to_numpy(); g = np.nan_to_num(.10 / 252 ** .5 / np.maximum(sig, 1e-9) * np.isfinite(sig)); W[:, j] = w * g[:, None]
    Q = np.zeros((n, N)); p = np.zeros(N)
    for t in range(n): p = p + pas * (W[t] - p); p[~bun[t]] = 0.; Q[t] = p
    V = np.vstack([np.zeros((1, N)), Q[:-1]]); U2 = np.vstack([np.zeros((2, N)), Q[:-2]]); pl = U2 * on + V * idz - V * rf[:, None] - np.maximum(-V, 0) * .01 / 252 - np.abs(V - U2) * cst; return pl, Q, np.abs(V - U2).sum(1)
sh = lambda x: float(x.mean() / x.std() * 252 ** .5) if len(x) and x.std() > 0 else 0.
if __name__ == '__main__':
    if sys.argv[1] == 'trasaturi': scrie()
    elif sys.argv[1] == 'arbori': arbori(sys.argv[2], sys.argv[3].split(','))
