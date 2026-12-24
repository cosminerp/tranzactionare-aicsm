"""P3, partea zilnica. Protocol: protocol.json (scris inainte). Ruleaza: nice -n 10 python3 studiu_zilnic.py"""
import json, sys, time
import numpy as np, pandas as pd, lightgbm as lgb
Z = 86_400_000; LIM = pd.Timestamp('2026-12-24').value // 10**6; H = 7; PURJ = 9; PAS = 56
PAR = dict(n_estimators=220, learning_rate=.03, num_leaves=15, min_child_samples=200, subsample=.7, subsample_freq=1, colsample_bytree=.7, reg_lambda=5., verbose=-1, n_jobs=1)
LEV = {'BEARUSDT', 'BULLUSDT', 'BNBBEARUSDT', 'BNBBULLUSDT', 'EOSBEARUSDT', 'EOSBULLUSDT', 'ETHBEARUSDT', 'ETHBULLUSDT', 'XRPBEARUSDT', 'XRPBULLUSDT'}

def date():
    d = pd.read_csv('/home/claude/orch/date/zilnic.csv.gz'); d = d[(d.ts < LIM) & ~d.simbol.isin(LEV)].sort_values(['simbol', 'ts'])
    seg = (d.groupby('simbol').ts.diff() > Z).groupby(d.simbol).cumsum()
    d['a'] = d.simbol + np.where(seg > 0, '#' + seg.astype(str), '')
    idx = np.arange(d.ts.min(), LIM, Z)
    return {k: d.pivot(index='ts', columns='a', values=k).reindex(idx) for k in ('o', 'h', 'l', 'c', 'vol_usd')}

def trasaturi(W):
    c, h, l, v = W['c'], W['h'], W['l'], W['vol_usd']; lc = np.log(c); r = lc.diff(); F = {}
    v7, v30, v60 = r.rolling(7, min_periods=5).std(), r.rolling(30, min_periods=20).std(), r.rolling(60, min_periods=60).std()
    volm = v.rolling(30, min_periods=30).median()
    el = (volm >= 1e6) & (v60 >= .01) & c.notna()
    for n in (1, 3, 7, 14, 30, 90):
        x = lc.diff(n); m = x.where(el).median(axis=1); F[f'r{n}'] = x.sub(m, axis=0) / (v60 * np.sqrt(n))
        if n in (7, 30):
            F[f'rang{n}'] = x.where(el).rank(axis=1, pct=True); F[f'piata{n}'] = pd.DataFrame(np.repeat(m.values[:, None], c.shape[1], 1), c.index, c.columns)
        if n == 7: F['disp7'] = pd.DataFrame(np.repeat(x.where(el).std(axis=1).values[:, None], c.shape[1], 1), c.index, c.columns)
    F['vol7'], F['vol30'], F['vol60'], F['volr'] = v7, v30, v60, v7 / v30
    dd = c.diff(); up = dd.clip(lower=0).ewm(alpha=1/14, adjust=False).mean(); dn = (-dd.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    F['rsi14'] = 1 - 1 / (1 + up / dn.replace(0, np.nan))
    for n in (20, 50, 200): F[f'ema{n}'] = (c / c.ewm(span=n, adjust=False, min_periods=n // 2).mean() - 1) / v60
    pc = c.shift(); tr = np.maximum(np.maximum(h - l, (h - pc).abs()), (l - pc).abs()); F['atr'] = tr.rolling(14, min_periods=7).mean() / c
    for n in (20, 100):
        lo, hi = l.rolling(n, min_periods=n // 2).min(), h.rolling(n, min_periods=n // 2).max(); F[f'poz{n}'] = (c - lo) / (hi - lo).replace(0, np.nan)
    F['volz'] = (v - v.rolling(30, min_periods=20).mean()) / v.rolling(30, min_periods=20).std().replace(0, np.nan)
    F['rangvol'] = volm.where(el).rank(axis=1, pct=True)
    F['amihud'] = np.log((r.abs() / v.replace(0, np.nan)).rolling(30, min_periods=20).mean())
    F['max30'] = r.rolling(30, min_periods=20).max(); F['varsta'] = np.log1p(c.notna().cumsum())
    # pretul de executie: deschiderea; dupa disparitie, ultimul pret cunoscut
    P = W['o'].copy(); P = P.fillna(c.ffill()); intra = W['o'].shift(-1).notna()
    fr = np.log(P.shift(-1 - H) / P.shift(-1)).where(intra)
    y_brut = fr.where(el); rel = y_brut.sub(y_brut.median(axis=1), axis=0); y = (rel / (v60 * np.sqrt(H))).clip(-3, 3)
    return F, el, volm, v60, P, intra, y, y_brut

def nw_t(x, L=4):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; n = len(x); e = x - x.mean(); s = e @ e / n
    for k in range(1, L + 1): s += 2 * (1 - k / (L + 1)) * (e[k:] @ e[:-k]) / n
    return float(x.mean() / np.sqrt(s / n))

def carti(S, el, volm, vol, P, intra, T0, seed=7, reps=1000):
    """S: scorul (zi x activ). Intoarce seria zilnica brut/net si martorii."""
    n, m = P.shape; Pv = P.values; rng = np.random.default_rng(seed); B, C, Fn = np.zeros(n), np.zeros(n), np.zeros(n)
    vechi = [None] * H; gm, gr, nd, nr = [], np.zeros(reps), 0, []
    E, V, VL, I, SV = el.values, volm.values, vol.values, intra.values, S.values
    for d in range(T0, n - 1):
        k = d % H; W = np.zeros(m); u = np.where(E[d] & I[d])[0]; u = u[np.argsort(-V[d, u])][:40]
        cost = np.full(m, 18e-4); cost[u[:5]] = 10.5e-4
        ok = len(u) >= 15 and np.isfinite(SV[d, u]).all()
        if ok:
            q = int(.2 * len(u)); o = np.argsort(SV[d, u], kind='stable'); iv = 1 / VL[d, u]
            L, Sh = u[o[-q:]], u[o[:q]]; W[L] = .5 * (1/VL[d, L]) / (1/VL[d, L]).sum(); W[Sh] = -.5 * (1/VL[d, Sh]) / (1/VL[d, Sh]).sum()
        w0, d0 = vechi[k] if vechi[k] is not None else (np.zeros(m), d)
        drift = np.where(w0 != 0, w0 * Pv[d + 1] / np.where(w0 != 0, Pv[d0 + 1], 1), 0)
        C[d + 1] += (np.abs(W - drift) * cost).sum() / H; vechi[k] = (W, d); a = np.where(W != 0)[0]
        fin = min(d + 1 + H, n - 1)
        for t in range(d + 1, fin): B[t] += (W[a] * (Pv[t + 1, a] - Pv[t, a]) / Pv[d + 1, a]).sum() / H
        Fn[d + 1:fin] += W[W > 0].sum() * .10 / 365 / H
        if ok and d + 1 + H <= n - 1:
            R = Pv[d + 1 + H, u] / Pv[d + 1, u] - 1; gm.append((W[u] * R).sum()); nd += 1
            z = np.argpartition(rng.random((reps, len(u))), (q, 2 * q), axis=1); wl, ws = iv[z[:, :q]], iv[z[:, q:2*q]]
            g = .5 * (wl * R[z[:, :q]]).sum(1) / wl.sum(1) - .5 * (ws * R[z[:, q:2*q]]).sum(1) / ws.sum(1); gr += g; nr.append(d)
    idx = pd.to_datetime(P.index, unit='ms')
    s = pd.DataFrame({'brut': B, 'cost': C, 'fin': Fn}, index=idx).iloc[T0 + 1:]; s['net'] = s.brut - s.cost - s.fin
    return s, float((gr / nd < np.mean(gm)).mean()), float(np.mean(gm))

def rezumat(s):
    w = s.resample('W-THU').sum(); o = {}
    for nume, a, b in (('total', '2000', '2100'), ('pana_2020', '2000', '2021'), ('2021_2023', '2021', '2024'), ('din_2024', '2024', '2100')):
        q = w[(w.index >= a) & (w.index < b)]
        if len(q) < 20: continue
        o[nume] = dict(sapt=len(q), brut_an=round(100*q.brut.mean()*52, 2), cost_an=round(100*(q.cost+q.fin).mean()*52, 2), net_an=round(100*q.net.mean()*52, 2), t_brut=round(nw_t(q.brut), 2), t_net=round(nw_t(q.net), 2), sharpe=round(q.net.mean()/q.net.std()*52**.5, 2), scadere_max=round(100*float((q.net.cumsum().cummax()-q.net.cumsum()).max()), 1))
    return o, w

def ic(S, y, u):
    a = S.where(u).rank(axis=1); b = y.where(u).rank(axis=1); k = (a.notna() & b.notna()); a, b = a.where(k), b.where(k)
    a = a.sub(a.mean(axis=1), axis=0); b = b.sub(b.mean(axis=1), axis=0); return ((a*b).sum(axis=1)/np.sqrt((a*a).sum(axis=1)*(b*b).sum(axis=1)))[k.sum(axis=1) >= 15]

if __name__ == '__main__':
    t0 = time.time(); W = date(); F, el, volm, v60, P, intra, y, yb = trasaturi(W); nume = list(F)
    del W; n, m = P.shape; E = el.values; X = np.empty((int(E.sum()), len(nume)), np.float32)
    for i, k in enumerate(nume): X[:, i] = F.pop(k).values[E]
    X[~np.isfinite(X)] = np.nan; Y, YB = y.values, yb.values; VN = v60.values
    T0 = int(np.searchsorted(P.index, pd.Timestamp('2018-10-01').value // 10**6)); print(X.shape, len(nume), T0, time.time()-t0, flush=True)
    S = {k: np.full((n, m), np.nan) for k in 'ABC'}
    for t in range(T0, n, PAS):
        sf = min(t + PAS, n); te = np.zeros((n, m), bool); te[t:sf] = E[t:sf]
        for k in 'ABC':
            hi = t - PURJ; lo = 0 if k == 'A' else max(0, t - 183); tr = np.zeros((n, m), bool); tr[lo:hi+1] = E[lo:hi+1] & np.isfinite(Y[lo:hi+1]); tr[1::2] = False
            pr = 0
            for sd in (1, 2):
                if k == 'C':
                    g = lgb.LGBMClassifier(**PAR, random_state=sd).fit(X[tr[E]], (YB[tr] > 0).astype(int), sample_weight=np.clip(np.abs(YB[tr] / (VN[tr]*H**.5)), 0, 3) + .1); pr = pr + g.predict_proba(X[te[E]])[:, 1]
                else: pr = pr + lgb.LGBMRegressor(**PAR, random_state=sd).fit(X[tr[E]], Y[tr]).predict(X[te[E]])
            S[k][te] = pr / 2
        print(pd.Timestamp(P.index[t], unit='ms').date(), int(tr.sum()), round(time.time()-t0), flush=True)
    np.savez_compressed('../lucru/scor_zilnic.npz', **{k: v.astype(np.float32) for k, v in S.items()}); del X
    rez, wk = {}, {}
    rv = volm.where(el & intra).rank(axis=1, ascending=False) <= 40
    for k in 'ABC':
        s, pm, g = carti(pd.DataFrame(S[k], P.index, P.columns), el, volm, v60, P, intra, T0); o, w = rezumat(s); wk[k] = w.net
        i = ic(pd.DataFrame(S[k], P.index, P.columns), y, rv).dropna(); i.index = pd.to_datetime(i.index, unit='ms'); iw = i.resample('W-THU').mean()
        rez[k] = dict(perioade=o, bate_martori_pct=round(100*pm, 1), ic=round(float(i.mean()), 4), ic_t=round(nw_t(iw), 2), ic_ani={int(a): round(float(b), 4) for a, b in i.groupby(i.index.year).mean().items()}); s.to_csv(f'../lucru/serie_{k}.csv')
    for a, b in ('AB', 'AC'):
        q = (wk[a] - wk[b]).dropna(); rez[f'{a}-{b}'] = dict(net_an=round(5200*q.mean(), 2), t=round(nw_t(q), 2))
    import resource; print('varf MB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
    json.dump(rez, open('../lucru/rezultat_zilnic.json', 'w'), indent=1); print(json.dumps(rez, indent=1), time.time()-t0)
