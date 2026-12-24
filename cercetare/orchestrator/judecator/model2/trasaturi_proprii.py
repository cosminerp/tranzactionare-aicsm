"""B2. Trasaturi si masuri de risc refacute de mine din CSV-urile brute Binance, comparate cu tabloul lui (rangul pe zi). Numai monede cu cel putin 200 de zile de perpetuu, ca istoria sa fie dintr-o singura sursa."""
import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare'); from motorul_meu import *; import time
M2 = '/home/claude/orch/s_model2/lucru/'; LM = '/home/claude/orch/s_judecator/lucru/m2/'; t0 = time.time()
z = np.load(M2 + 'tablou_v4.npz'); a = np.load(M2 + 'aux_v4.npz'); T = pd.DatetimeIndex(a['T']).as_unit('ns'); act, perp = a['activ'], a['perp']; N = len(act); rows = z['rows']; nume = list(z['nume'])
t = pd.read_csv(D + 'binance_perp_zilnic.csv.gz', dtype={'simbol': 'category'}); t['zi'] = pd.to_datetime(t.ts, unit='ms'); t = t[t.vol_usd > 0]; g = lambda c: t.pivot(index='zi', columns='simbol', values=c).reindex(T)
O, H_, L_, C, V, B = [g(c).to_numpy(float) for c in ('o', 'h', 'l', 'c', 'vol_usd', 'cumparari_usd')]; S = list(t.simbol.cat.categories); poz = {s: i for i, s in enumerate(S)}
j = np.array([(i, poz[p]) for i, p in enumerate(perp) if p in poz]); cc = pd.DataFrame(C[:, j[:, 1]]); vv = pd.DataFrame(V[:, j[:, 1]]); by = pd.DataFrame(B[:, j[:, 1]]); hh, ll = pd.DataFrame(H_[:, j[:, 1]]), pd.DataFrame(L_[:, j[:, 1]]); lr = np.log(cc).diff(); varst = cc.notna().cumsum(); v60 = lr.rolling(60, min_periods=45).std(); btc = lr[[k for k in range(len(j)) if perp[j[k, 0]] == 'BTCUSDT'][0]]; eth = lr[[k for k in range(len(j)) if perp[j[k, 0]] == 'ETHUSDT'][0]]
f = pd.read_csv(D + 'binance_finantare.csv.gz', dtype={'simbol': 'category'}); f['zi'] = (pd.to_datetime(f.ts, unit='ms') - pd.Timedelta(hours=1)).dt.floor('D'); ff = f.groupby(['zi', 'simbol'], observed=True).rata.sum().unstack().reindex(T); ff = pd.DataFrame(np.stack([ff[S[k]].to_numpy(float) if S[k] in ff else np.full(len(T), np.nan) for k in j[:, 1]], 1))
pr = pd.read_csv(D + 'binance_prima_zilnic.csv.gz', dtype={'simbol': 'category'}); pr['zi'] = pd.to_datetime(pr.ts, unit='ms'); pr['m'] = (pr.o + pr.h + pr.l + pr.c) / 4; pp = pr.pivot(index='zi', columns='simbol', values='m').reindex(T); pp = pd.DataFrame(np.stack([pp[S[k]].to_numpy(float) if S[k] in pp else np.full(len(T), np.nan) for k in j[:, 1]], 1))
rol = lambda x, w, m: x.rolling(w, min_periods=m); im = 2 * by / vv - 1; F = {'r1': lr / v60, 'r7': np.log(cc).diff(7) / v60, 'r30': np.log(cc).diff(30) / v60, 'vol7': rol(lr, 7, 5).std(), 'vol60': v60, 'max30': rol(lr, 30, 20).max(), 'min30': rol(lr, 30, 20).min(), 'im1': im, 'im7': rol(by, 7, 5).sum() / rol(vv, 7, 5).sum(), 'im30': rol(by, 30, 20).sum() / rol(vv, 30, 20).sum(), 'fn1': ff.round(7), 'fn7': rol(ff, 7, 5).mean().round(7), 'fn30': rol(ff, 30, 15).mean().round(7), 'pr1': pp.round(7), 'pr7': rol(pp, 7, 5).mean().round(7), 'poz20': (cc - rol(ll, 20, 10).min()) / (rol(hh, 20, 10).max() - rol(ll, 20, 10).min()), 'dmax180': np.log(cc) - np.log(rol(hh, 180, 60).max()), 'skew60': rol(lr, 60, 45).skew(), 'ema50': (cc / cc.ewm(span=50, adjust=False, min_periods=25).mean() - 1) / v60}
# beta la BTC pe 90 de zile, din formula mea
def beta(y): x = np.where(np.isfinite(lr) & np.isfinite(y.to_numpy())[:, None], 1., np.nan); X, Y = lr * x, pd.DataFrame(x * y.to_numpy()[:, None]); return (rol(X * Y, 90, 45).mean() - rol(X, 90, 45).mean() * rol(Y, 90, 45).mean()) / (rol(Y * Y, 90, 45).mean() - rol(Y, 90, 45).mean() ** 2)
F['beta'] = beta(btc); ok = (varst >= 200).to_numpy(); from scipy.stats import rankdata; R = {}; E = a['E'].astype(bool); per = {'DEV 2021-2024': ('2021-06-01', '2024-12-31'), 'seif': ('2025-01-01', '2026-12-23')}; pozr = np.full((len(T), N), -1); pozr.ravel()[rows] = np.arange(len(rows))
for n, x in F.items():
    X = x.to_numpy(float); q = nume.index(n); r = {}
    for p, (u, w) in per.items():
        c = []
        for d in range(T.get_loc(pd.Timestamp(u)), T.get_loc(pd.Timestamp(w)) + 1, 11):
            k = np.flatnonzero(ok[d] & E[d, j[:, 0]] & np.isfinite(X[d])); h = pozr[d, j[k, 0]]; y = z['X'][h, q] if False else XH[h, q] if 'XH' in globals() else None
            if y is None: XH = z['X']; y = XH[h, q]
            m = np.isfinite(y); c.append(np.corrcoef(rankdata(X[d, k][m]), rankdata(y[m]))[0, 1])
        r[p] = [float(np.mean(c)), float(np.min(c)), len(c)]
    R[n] = r
print('corelatia rangurilor pe zi, trasatura mea fata de a lui (medie, minim):'); print({n: {p: (round(v[0], 4), round(v[1], 4)) for p, v in r.items()} for n, r in R.items()})
# riscul: v60, b1 (cu micsorarea lui 2/3 + medie/3), R
k = np.isfinite(a['v60'][:, j[:, 0]]) & ok & np.isfinite(v60.to_numpy()); print('vol60: raport mediu %.5f, corelatie %.6f' % (np.nanmean(a['v60'][:, j[:, 0]][k] / v60.to_numpy()[k]), np.corrcoef(a['v60'][:, j[:, 0]][k], v60.to_numpy()[k])[0, 1]))
on = np.vstack([O[1:], np.full((1, O.shape[1]), np.nan)])[:, j[:, 1]]; rr = on / O[:, j[:, 1]] - 1; hr = a['R'][:, j[:, 0]].astype(float); k = np.isfinite(rr) & np.isfinite(hr) & ok; print('randamentul deschidere-deschidere: corelatie %.7f, dif max %.5f, dif peste 1%%: %d din %d' % (np.corrcoef(rr[k], hr[k])[0, 1], np.abs(rr[k] - hr[k]).max(), (np.abs(rr[k] - hr[k]) > .01).sum(), k.sum())); fk = np.nan_to_num(ff.to_numpy()); hf = np.nan_to_num(a['fb'][:, j[:, 0]].astype(float)); print('finantarea pe zi: dif max %.6f' % np.abs(fk[k] - hf[k]).max()); json.dump(R, open(LM + 'rez_b2.json', 'w'), indent=1); print('timp', round(time.time() - t0, 1))
