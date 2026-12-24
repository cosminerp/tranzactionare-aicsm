"""A6: reziduuri invatate zilnic pe perpetue Binance, cu tot cu cele scoase (fara prejudecata listei de azi). Decizie la inchiderea zilei d, executie la deschiderea d+1."""
from motor import *
def incarca_perp(pana='2025-01-01', redus=None):
    P = panou('binance_perp_zilnic.csv.gz'); P = {k: v[v.index < pd.Timestamp(pana)] for k, v in P.items()}
    S = [s for s in P['c'].columns if e_moneda(s) and s not in ('BTCDOMUSDT', 'DEFIUSDT', 'FOOTBALLUSDT', 'BLUEBIRDUSDT', 'ALLUSDT')]; S = ['BTCUSDT', 'ETHUSDT'] + [s for s in S if s not in ('BTCUSDT', 'ETHUSDT') and (redus is None or moneda(s) in redus)]
    idx = pd.date_range(P['c'].index[0], P['c'].index[-1]); X = {k: P[n][S].reindex(idx).to_numpy(np.float64) for k, n in (('o', 'o'), ('h', 'h'), ('l', 'l'), ('c', 'c'), ('v', 'vol_usd'), ('b', 'cumparari_usd'))}; X['S'] = S; X['idx'] = idx
    real = np.isfinite(X['c']); C = pd.DataFrame(X['c']).ffill(limit=10).to_numpy(); X['real'] = real; X['o'] = np.where(real & np.isfinite(X['o']), X['o'], C); X['c'] = C; X['v'] = np.where(real, np.nan_to_num(X['v']), 0.); X['b'] = np.where(real, np.nan_to_num(X['b']), 0.)
    X['r'] = np.vstack([np.full((1, len(S)), np.nan), np.diff(np.log(C), axis=0)]); X['r'][~real] = np.nan; ist = rul(np.isfinite(X['r']).astype(float), 90); X['ist'] = np.nan_to_num(ist) >= 90
    mv = pd.DataFrame(np.where(real, X['v'], np.nan)).rolling(30, min_periods=30).median().to_numpy(); X['mv'] = mv; q = np.where(X['ist'] & real, np.nan_to_num(mv), 0.); q[:, :2] = 0; rg = (-q).argsort(axis=1, kind='stable').argsort(axis=1); X['top'] = (rg < 60) & (q > 0); X['rang'] = rg + 3
    med = np.array([np.median(X['rang'][X['top'][:, i], i]) if X['top'][:, i].any() else 60 for i in range(len(S))]); X['ci'] = np.array([cost_latura(s, rang=(1 if i < 2 else m)) for i, (s, m) in enumerate(zip(S, med))]) / 1e4; X['ca'] = cost_asteptare(S, vol_pe_ora(X['r'], X['h'], X['l'], 5) / np.sqrt(24), [1, 1] + [float(m) for m in med[2:]]); X['volp'] = vol_pe_ora(X['r'], X['h'], X['l'], 5) / np.sqrt(24); return X
def rezid_zi(X, W=90, K=3):
    r = X['r']; T, N = r.shape; e = np.full((T, N), np.nan); beta = np.full((T, N, 2), np.nan); sg = np.full((T, N), np.nan); beta[:, 0] = (1, 0); beta[:, 1] = (0, 1)
    for d in range(W + 1, T):                       # coeficientii zilei d vin din zilele [d-W, d)
        k = np.where(X['ist'][d - 1] & X['real'][d - 1])[0]; k = k[k > 1]
        if len(k) < 15: continue
        Y = r[d - W:d][:, k]; F = r[d - W:d, :2]; F = F - F.mean(0); Y = Y - Y.mean(0); b = np.linalg.solve(F.T @ F, F.T @ Y); R = Y - F @ b; s = np.maximum(R.std(0), 1e-6); Z = R / s; tp = np.where(X['top'][d - 1][k])[0]
        w, V = np.linalg.eigh(Z[:, tp].T @ Z[:, tp] / W); V = V[:, ::-1][:, :K]; f = Z[:, tp] @ V; lo = np.linalg.solve(f.T @ f, f.T @ Z); R2 = Z - f @ lo; sg[d, k] = np.maximum(R2.std(0), .05) * s; beta[d, k] = b.T
        z = (r[d, k] - r[d, :2] @ b) / s; zt = np.nan_to_num(z[tp]); e[d, k] = (z - (zt @ V) @ lo) * s
    return e, beta, sg
def pune_a6(X, info=None):
    e, beta, sg = rezid_zi(X); T, N = e.shape; s0 = intarzie(sg, 6); mv = intarzie(X['mv'], 7); oi = np.where(X['v'] > 0, 2 * X['b'] / np.maximum(X['v'], 1e-9) - 1, np.nan); om = intarzie(rul(oi, 30, 'mean', 25), 7); os_ = intarzie(rul(oi, 30, 'std', 25), 7); F = []
    for a, b in ((0, 1), (1, 3), (3, 7)):
        L = b - a; g = lambda x: intarzie(rul(x, L), a) if a else rul(x, L); z = np.clip(g(e) / (s0 * np.sqrt(L)), -5, 5); vr = np.clip(np.log(np.maximum(g(X['v']) / L, 1e-9) / np.maximum(mv, 1e-9)), -1.5, 1.5); F += [z, z * vr, np.clip((g(oi) / L - om) / np.maximum(os_, 1e-6) * np.sqrt(L), -5, 5)]
    F = np.stack(F, -1); K = F.shape[-1]; O = X['o']; y = np.full((T, N), np.nan); g = O[4:] / O[1:-3] - 1; t = np.arange(T - 4); g = g[:len(t)]; bb = np.where(np.isfinite(beta[t]), beta[t], np.nan); y[t] = np.clip((g - bb[..., 0] * g[:, :1] - bb[..., 1] * g[:, 1:2]) / (sg[t] * np.sqrt(3)), -5, 5)
    bun = X['top'] & np.isfinite(F).all(-1) & np.isfinite(sg); mu = np.full((T, N), np.nan); G = np.zeros((K, K)); g_ = np.zeros(K); n = 0; pus = 0; prim = None; coef = {}; i = X['idx']; pr = np.where(i.day == 1)[0]
    for j, t0 in enumerate(pr):
        q = np.arange(pus, max(pus, t0 - 4)); pus = max(pus, t0 - 4); m = bun[q] & np.isfinite(y[q]); A = F[q][m]; Y = y[q][m]; G += A.T @ A; g_ += A.T @ Y; n += len(Y)      # tinta exemplului q se incheie la deschiderea q+4 <= t0-1
        if prim is None and len(Y): prim = q[m.any(1)][0]
        if prim is None or t0 - prim < 365: continue
        w = np.linalg.solve(G + .1 * n * np.eye(K), g_); coef[str(i[t0].date())] = [round(float(v), 4) for v in w]; q = np.arange(t0 - 1, (pr[j + 1] - 1) if j + 1 < len(pr) else T); p = F[q] @ w * sg[q] * np.sqrt(3); p[~bun[q]] = np.nan; mu[q] = p
    if info is not None: info.update(coeficienti=coef, y=y, mu=mu)
    q = mu / (2 * X['ci']); p = prag(q, np.ones_like(q, np.uint8), X['top'] & np.isfinite(q), 1., 0., 0, 20, 0, 1); w = p * .05; w[:, :2] = 0; h = acoperire(w, np.nan_to_num(beta), .10); w[:, 0] = h[:, 0]; w[:, 1] = h[:, 1]; return w
def ruleaza_zi(X, W, d=0, ci=None, ca=None, fr=None):
    out, pm = castig(W, X['o'], X['c'], X['ci'] if ci is None else ci, X['ca'] if ca is None else ca, d, .10 / 365, fr); z = pd.DataFrame(out, index=X['idx'], columns=COL); return z, pd.DataFrame(pm, index=X['S'], columns=['brut_LONG', 'brut_SHORT', 'rotatie', 'intrari'])
