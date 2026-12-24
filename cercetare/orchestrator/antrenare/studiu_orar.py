"""P3, partea orara (secundara). Protocol: protocol.json. Foloseste trasaturile de pret ale aplicatiei (features._wide_features)."""
import json, sys, time
import numpy as np, pandas as pd, lightgbm as lgb
sys.path.insert(0, '/home/claude/orch/antrenare/copie')
from studiu_zilnic import PAR, nw_t, rezumat, ic
from pariuai.features import _wide_features
H1 = 3_600_000; LIM = pd.Timestamp('2026-12-24').value // 10**6; H = 6; PURJ = 8; PAS = 56 * 24; reps = 1000

def carti(S, el, volm, vol, P, intra, T0, seed=7):
    n, m = P.shape; Pv = P.values; rng = np.random.default_rng(seed); B, C, Fn = np.zeros(n), np.zeros(n), np.zeros(n); vechi = [None] * H; gm, gr, nd = [], np.zeros(reps), 0
    E, V, VL, I, SV = el.values, volm.values, vol.values, intra.values, S
    for d in range(T0, n - 1):
        k = d % H; W = np.zeros(m); u = np.where(E[d] & I[d])[0]; u = u[np.argsort(-V[d, u])]; cost = np.full(m, 18e-4); cost[u[:5]] = 10.5e-4
        ok = len(u) >= 15 and np.isfinite(SV[d, u]).all()
        if ok:
            q = int(.2 * len(u)); o = np.argsort(SV[d, u], kind='stable'); iv = 1 / VL[d, u]; L, Sh = u[o[-q:]], u[o[:q]]
            W[L] = .5 / VL[d, L] / (1/VL[d, L]).sum(); W[Sh] = -.5 / VL[d, Sh] / (1/VL[d, Sh]).sum()
        w0, d0 = vechi[k] if vechi[k] is not None else (np.zeros(m), d); drift = np.where(w0 != 0, w0 * Pv[d + 1] / np.where(w0 != 0, Pv[d0 + 1], 1), 0)
        C[d + 1] += (np.abs(W - drift) * cost).sum() / H; vechi[k] = (W, d); a = np.where(W != 0)[0]; f = min(d + 1 + H, n - 1)
        if len(a): B[d + 1:f] += ((Pv[d + 2:f + 1, :][:, a] - Pv[d + 1:f, :][:, a]) / Pv[d + 1, a] @ W[a]) / H
        Fn[d + 1:f] += W[W > 0].sum() * .10 / 8760 / H
        if ok and d + 1 + H <= n - 1:
            R = Pv[d + 1 + H, u] / Pv[d + 1, u] - 1; gm.append((W[u] * R).sum()); nd += 1
            if d % H == 0:       # martorii: o felie din sase (aceeasi medie asteptata), ca timpul sa ramana mic
                z = np.argpartition(rng.random((reps, len(u))), (q, 2*q), axis=1); wl, ws = iv[z[:, :q]], iv[z[:, q:2*q]]
                gr += .5 * (wl * R[z[:, :q]]).sum(1) / wl.sum(1) - .5 * (ws * R[z[:, q:2*q]]).sum(1) / ws.sum(1)
    s = pd.DataFrame({'brut': B, 'cost': C, 'fin': Fn}, index=pd.to_datetime(P.index, unit='ms')).iloc[T0 + 1:]; s['net'] = s.brut - s.cost - s.fin
    # martorii pe felia 0 se compara cu modelul pe aceeasi felie
    g0 = [g for g, d in zip(gm, [d for d in range(T0, n - 1) if (len(np.where(E[d] & I[d])[0]) >= 15 and np.isfinite(SV[d, E[d] & I[d]]).all() and d + 1 + H <= n - 1)]) if d % H == 0]
    return s, float((gr / max(len(g0), 1) < np.mean(g0)).mean())

if __name__ == '__main__':
    t0 = time.time(); d = pd.read_csv('/home/claude/orch/date/orar.csv.gz'); d = d[d.ts < LIM].drop_duplicates(['simbol', 'ts']); idx = np.arange(d.ts.min(), LIM, H1)
    W = {a: d.pivot(index='ts', columns='simbol', values=b).reindex(idx) for a, b in (('c', 'c'), ('h', 'h'), ('l', 'l'), ('v', 'vol_usd'), ('o', 'o'))}; del d
    c = W['c']; btc = 'BTCUSDT'; n, m = c.shape; lc = np.log(c); r1 = lc.diff(); vol = r1.rolling(24, min_periods=12).std()
    volm = W['v'].rolling(24, min_periods=24).sum(); el = (volm >= 1e6) & (vol >= .001) & c.notna() & lc.diff(72).notna(); E = el.values
    P = W['o'].fillna(c.ffill()); intra = W['o'].shift(-1).notna(); fr = np.log(P.shift(-1 - H) / P.shift(-1)).where(intra & el); y = (fr.sub(fr.median(axis=1), axis=0) / (vol * H**.5)).clip(-3, 3)
    hh = pd.to_datetime(c.index, unit='ms'); nume = list(_wide_features({k: v.iloc[:900, :2] for k, v in W.items() if k != 'o'})); toate = nume + ['lead_r1', 'lead_r6', 'lead_r24', 'rel24', 'rel72', 'hs', 'hc', 'zi']
    X = np.empty((int(E.sum()), len(toate)), np.float32); poz = np.cumsum(E.ravel()).reshape(n, m) - 1
    for j in range(0, m, 15):
        col = slice(j, min(j + 15, m)); G = _wide_features({k: v.iloc[:, col] for k, v in W.items() if k != 'o'}); Ej = E[:, col]; pj = poz[:, col][Ej]
        for i, k in enumerate(nume): X[pj, i] = G[k].values[Ej]
        del G
    def pune(k, A): X[:, toate.index(k)] = A[E]
    pune('xs_mom_24', lc.diff(24).rank(axis=1, pct=True).values); pune('xs_mom_168', lc.diff(168).rank(axis=1, pct=True).values)
    for k in (1, 6, 24): pune(f'lead_r{k}', np.broadcast_to(lc.diff(k)[btc].values[:, None], (n, m)))
    for k in (24, 72): pune(f'rel{k}', lc.diff(k).sub(lc.diff(k)[btc], axis=0).values)
    for k, v in (('hs', np.sin(2*np.pi*hh.hour/24)), ('hc', np.cos(2*np.pi*hh.hour/24)), ('zi', hh.dayofweek)): pune(k, np.broadcast_to(np.asarray(v, float)[:, None], (n, m)))
    X[~np.isfinite(X)] = np.nan; del W, lc, r1; Y, YB, VN = y.values, fr.values, vol.values; T0 = int(np.searchsorted(c.index, pd.Timestamp('2022-01-01').value // 10**6)); print(X.shape, T0, time.time()-t0, flush=True)
    S = {k: np.full((n, m), np.nan, np.float32) for k in 'ABC'}
    for t in range(T0, n, PAS):
        sf = min(t + PAS, n); te = np.zeros((n, m), bool); te[t:sf] = E[t:sf]; Xt = X[te[E]]
        for k in 'ABC':
            hi = t - PURJ; lo = 0 if k == 'A' else max(0, t - 183*24); r = np.arange(lo, hi + 1); r = r[r % 3 == 0]; tr = np.zeros((n, m), bool); tr[r] = E[r] & np.isfinite(Y[r]); Xr = X[tr[E]]
            if k == 'C': S[k][te] = lgb.LGBMClassifier(**PAR, random_state=1).fit(Xr, (YB[tr] > 0).astype(int), sample_weight=np.clip(np.abs(YB[tr] / (VN[tr]*H**.5)), 0, 3) + .1).predict_proba(Xt)[:, 1]
            else: S[k][te] = lgb.LGBMRegressor(**PAR, random_state=1).fit(Xr, Y[tr]).predict(Xt)
        print(hh[t], int(tr.sum()), round(time.time()-t0), flush=True)
    del X; rez, wk = {}, {}
    for k in 'ABC':
        s, pm = carti(S[k], el, volm, vol, P, intra, T0); z = s.resample('D').sum(); o, w = rezumat(z); wk[k] = w.net
        i = ic(pd.DataFrame(S[k], c.index, c.columns), y, el).dropna(); i.index = pd.to_datetime(i.index, unit='ms'); rez['H' + k] = dict(perioade=o, bate_martori_pct=round(100*pm, 1), ic=round(float(i.mean()), 4), ic_t=round(nw_t(i.resample('D').mean().dropna()), 2), ic_ani={int(a): round(float(b), 4) for a, b in i.groupby(i.index.year).mean().items()}); z.to_csv(f'../lucru/serie_H{k}.csv')
    for a, b in ('AB', 'AC'): q = (wk[a] - wk[b]).dropna(); rez[f'H{a}-H{b}'] = dict(net_an=round(5200*q.mean(), 2), t=round(nw_t(q), 2))
    np.savez_compressed('../lucru/scor_orar.npz', ts=c.index.values, simbol=np.array(c.columns, dtype=str), y=Y.astype(np.float32), **S)
    import resource; print('varf MB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
    json.dump(rez, open('../lucru/rezultat_orar.json', 'w'), indent=1); print(json.dumps(rez, indent=1), time.time()-t0)
