"""Cele 12 variante din protocol.json. Fiecare intoarce ponderile hotarate la inchiderea fiecarei ore (T x monede), sau direct tabelul zilnic (C3, A6)."""
from motor import *
from motor import _L
def pregateste(X):
    X['e'], X['beta'] = reziduuri(X); X['ok'] = X['elig'] & np.isfinite(X['e']); X['ok'][:, :2] = False; return X
def rob(x, L=720): return intarzie(1.4826 * pd.DataFrame(np.abs(x)).rolling(L, min_periods=600).median().to_numpy(), 1)   # MAD in jurul lui zero, fara bara curenta
UNU = lambda X: np.ones_like(X['ok'])
def A1(X): z = abatere(X['e'], 24); return cu_acoperire(X, prag(z, UNU(X), X['ok'], 2., .5, 48, 10), .1, X['beta'])
def A2(X): z = abatere(X['e'], 24); k = volum_mic(z, volum_rel(X, 24), 2., X['ok']); return cu_acoperire(X, prag(z, k, X['ok'], 2., .5, 48, 10), .1, X['beta'])
def A3(X): z = abatere(X['e'], 6); k = volum_mic(z, volum_rel(X, 6), 3., X['ok']); return cu_acoperire(X, prag(z, k, X['ok'], 3., -99., 24, 10), .1, X['beta'])
def scor_ou(X, L=240): c = np.cumsum(np.nan_to_num(X['e']), axis=0); s = (c - rul(c, L, 'mean')) / np.maximum(rul(c, L, 'std'), 1e-9); s[rul(np.isfinite(X['e']).astype(float), L) < L] = np.nan; return s
def A4(X): return cu_acoperire(X, prag(scor_ou(X), UNU(X), X['ok'], 2., .5, 120, 10), .1, X['beta'])
SEG = ((0, 6), (6, 24), (24, 72), (72, 168))
def trasaturi_orar(X):
    e = X['e']; s = intarzie(rul(e, 720, 'std', 600), 24); mv = intarzie(X['medv'], 168); F = []
    for a, b in SEG:
        z = np.clip((intarzie(rul(e, b - a), a) if a else rul(e, b)) / (s * np.sqrt(b - a)), -5, 5); v = rul(X['v'], b - a) / (b - a); v = intarzie(v, a) if a else v
        F += [z, z * np.clip(np.log(np.maximum(v, 1e-9) / np.maximum(mv, 1e-9)), -1.5, 1.5)]
    return np.stack(F, -1), s
def invata_orar(X, info=None):
    """Castigul calculat pe 24 h (fractie) la orele de decizie; coeficientii lunii vin numai din exemple incheiate inainte de luna."""
    F, s = trasaturi_orar(X); T, N, K = F.shape; O = X['o']; h = X['idx'].hour.to_numpy(); dec = np.where(h % 6 == 5)[0]; y = np.full((T, N), np.nan); t = dec[dec + 25 < T]
    g = O[t + 25] / O[t + 1] - 1; b = X['beta'][t]; y[t] = np.clip((g - b[..., 0] * g[:, :1] - b[..., 1] * g[:, 1:2]) / (s[t] * np.sqrt(24)), -5, 5)
    bun = X['ok'] & np.isfinite(F).all(-1); mu = np.full((T, N), np.nan); G = np.zeros((K, K)); g_ = np.zeros(K); n = 0; pus = 0; prim = None; coef = {}
    for t0 in np.where((X['idx'].day == 1) & (h == 0))[0]:
        q = dec[(dec >= pus) & (dec + 25 <= t0 - 1)]; pus = q[-1] + 1 if len(q) else pus
        if len(q):
            m = bun[q] & np.isfinite(y[q]); A = F[q][m]; Y = y[q][m]; G += A.T @ A; g_ += A.T @ Y; n += len(Y)
            if prim is None and len(Y): prim = q[m.any(1)][0]
        if prim is None or t0 - prim < 180 * 24: continue
        w = np.linalg.solve(G + .1 * n * np.eye(K), g_); coef[str(X['idx'][t0].date())] = [round(float(v), 4) for v in w]; t1 = np.where((X['idx'].day == 1) & (h == 0) & (np.arange(T) > t0))[0]; q = dec[(dec >= t0 - 1) & (dec < (t1[0] - 1 if len(t1) else T))]
        p = F[q] @ w * s[q] * np.sqrt(24); p[~bun[q]] = np.nan; mu[q] = p
    if info is not None: info['coeficienti'] = coef; info['y'] = y
    return mu, dec
def A5(X, info=None):
    mu, dec = invata_orar(X, info); q = mu[dec] / (2 * X['ci']); p = prag(q, np.ones_like(q, np.uint8), X['ok'][dec] & np.isfinite(q), 1., 0., 0, 10, 0, 1); P = np.zeros(X['ok'].shape, np.int8)
    k = np.searchsorted(dec, np.arange(len(P)), side='right') - 1; P[k >= 0] = p[k[k >= 0]]; return cu_acoperire(X, P, .1, X['beta'])
# ---------- perechi ----------
def luni(X): i = X['idx']; return list(np.where((i.day == 1) & (i.hour == 0))[0])
def alege(scor, per, k=8, maxu=2):
    u = {}; o = []
    for j in np.argsort(-scor):
        if not np.isfinite(scor[j]) or len(o) >= k: break
        a, b = per[j]
        if u.get(a, 0) < maxu and u.get(b, 0) < maxu: o.append(j); u[a] = u.get(a, 0) + 1; u[b] = u.get(b, 0) + 1
    return o
def _per(X): k = X['elig']; c = np.where(k.any(0))[0]; return [(a, b) for i, a in enumerate(c) for b in c[i + 1:] if (k[:, a] & k[:, b]).any()]
def _stare(X, per, cond):
    """cond = dictionar pereche -> masca de intrare, sau functie de indice. Intoarce {indice: pozitia orara}."""
    lc = np.log(X['c']); viu = X['viu']; T = len(lc); P = {}; zz = np.zeros(T); f = cond if callable(cond) else cond.get
    for j in (range(len(per)) if callable(cond) else cond):
        a, b = per[j]; p = np.zeros(T, np.int8); _L.pereche(T, c_(np.where(viu[:, a] & viu[:, b], lc[:, a] - lc[:, b], np.nan)), 720, 2., .5, 4., 168, c_(f(j), np.uint8), p, zz)
        if p.any(): P[j] = p
    return P
def _ponderi(X, per, P, f=.0625):
    W = np.zeros((len(X['idx']), len(X['S'])))
    for j in sorted(P): a, b = per[j]; W[:, a] += f * P[j]; W[:, b] -= f * P[j]
    W[np.abs(W) < 1e-12] = 0; return W
def marcheaza(cond, o, t0, t1, T):
    for j in o: cond.setdefault(j, np.zeros(T, bool))[t0 - 1:t1 - 1] = True
def eligP(X): k = X['elig'].copy(); return k
def B1(X, info=None):
    per = _per(X); T = len(X['idx']); cond = {}; L = luni(X) + [T]; r = X['r']; k0 = eligP(X); poz = {p: j for j, p in enumerate(per)}; ales = {}
    for t0, t1 in zip(L[:-1], L[1:]):
        if t0 < 2160: continue
        w = r[t0 - 2160:t0]; k = np.where(k0[t0 - 1] & np.isfinite(w).all(0))[0]
        if len(k) < 6: continue
        w = w[:, k] - w[:, k].mean(0); m = w.mean(1); m = m - m.mean(); R = w - np.outer(m, m @ w / (m @ m)); c = np.corrcoef(R.T); s = np.full(len(per), np.nan)
        for i in range(len(k)):
            for j in range(i + 1, len(k)): s[poz[(k[i], k[j])]] = c[i, j]
        o = alege(s, per); marcheaza(cond, o, t0, t1, T); ales[str(X['idx'][t0].date())] = [X['S'][per[j][0]][:-4] + '-' + X['S'][per[j][1]][:-4] for j in o]
    if info is not None: info['perechi'] = ales
    return _ponderi(X, per, _stare(X, per, cond))
def B2(X, info=None):
    per = _per(X); T = len(X['idx']); k0 = eligP(X); O = X['o']; g = np.zeros((T, O.shape[1])); g[:-1] = O[1:] / O[:-1] - 1; g[-1] = X['c'][-1] / O[-1] - 1; g = np.nan_to_num(g); P = _stare(X, per, lambda j: k0[:, per[j][0]] & k0[:, per[j][1]]); nz = T // 24; D = np.zeros((len(per), nz), np.float32); I = np.zeros((len(per), nz), np.int8)
    for j in P:
        a, b = per[j]
        p = np.concatenate([[0], P[j][:-1]]).astype(float); dp = np.abs(np.diff(p, prepend=0)); x = p * (g[:, a] - g[:, b]) - dp * (X['ci'][a] + X['ci'][b]) - (p != 0) * FIN; D[j] = x[:nz * 24].reshape(nz, 24).sum(1); I[j] = ((dp > 0) & (p != 0))[:nz * 24].reshape(nz, 24).sum(1)
    P = None; c2 = {}; pa, pb = np.array(per).T; L = luni(X) + [T]; ales = {}
    for t0, t1 in zip(L[:-1], L[1:]):
        d0 = t0 // 24
        if d0 < 60 + 30 + 180: continue
        w = D[:, d0 - 180:d0]; m = w.mean(1); sd = w.std(1); s = np.where((m > 0) & (I[:, d0 - 180:d0].sum(1) >= 3) & (sd > 0), m / np.maximum(sd, 1e-12), np.nan); s[~(k0[t0 - 1][pa] & k0[t0 - 1][pb])] = np.nan; s = np.where(np.isfinite(s), s, -np.inf); s[s == -np.inf] = np.nan
        o = alege(np.where(np.isfinite(s), s, np.nan), per) if np.isfinite(s).any() else []; o = [j for j in o if np.isfinite(s[j])]; marcheaza(c2, o, t0, t1, T); ales[str(X['idx'][t0].date())] = [X['S'][per[j][0]][:-4] + '-' + X['S'][per[j][1]][:-4] for j in o]
    if info is not None: info['perechi'] = ales
    return _ponderi(X, per, _stare(X, per, c2))
# ---------- socuri ----------
def soc_piata(X, k=5., vk=5., sens=-1):
    ri = X['r'][:, :2].mean(1, keepdims=True); s = rob(ri)[:, 0]; v = X['v'][:, :2].sum(1, keepdims=True); mv = intarzie(rul(v, 720, 'median', 700), 1)[:, 0]; z = ri[:, 0] / s
    with np.errstate(invalid='ignore'): return (z * sens >= k) & (v[:, 0] >= vk * mv), z, v[:, 0] / mv
def _tine(ev, n):
    """1 la orele de decizie t in care ultimul semnal are varsta < n."""
    T = len(ev); u = np.where(ev, np.arange(T), -10**9); return (np.arange(T) - np.maximum.accumulate(u)) < n
def C1(X): ev = soc_piata(X)[0]; W = np.zeros((len(ev), len(X['S']))); W[_tine(ev, 24), :2] = .5; return W
def soc_moneda(X): e = X['e']; z = e / rob(e); mv = intarzie(X['medv'], 1); return z, X['v'] / np.maximum(mv, 1e-9)
def C2(X): z, v = soc_moneda(X); return cu_acoperire(X, prag(z, np.nan_to_num(v) >= 5, X['ok'], 8., -99., 24, 10, 0), .1, X['beta'])
def C3(X, d=0, adanc=.25, valab=6, ci_=None, ca_=None, fr=None):
    ev = np.where(soc_piata(X)[0])[0]; T = len(X['idx']); out = np.zeros((T, 7)); intr = 0; tr = []
    for i in (0, 1):
        O, H, Lw, C, r = (X[k][:, i] for k in 'ohlcr'); ci, ca = np.broadcast_to(X['ci'] if ci_ is None else ci_, (T, len(X['S'])))[:, i], (X['ca'] if ca_ is None else ca_)[:, i]; j = 0; liber = 0
        while j < len(ev):
            t = ev[j]
            if t < liber: j += 1; continue
            lim = C[t] * (1 - adanc * abs(r[t])); s = None; urm = ev[j + 1] if j + 1 < len(ev) else 10**9
            for q in range(t + 1 + d, min(t + 1 + d + valab, T, urm + 1)):
                if Lw[q] < lim * .999: s = q; break
            if s is None: j += 1; continue
            fin_ = t + 25; m = j + 1
            while m < len(ev) and ev[m] < fin_ - 0 and ev[m] + 1 <= fin_: fin_ = ev[m] + 25; m += 1
            out[s, 0] += .5 * min(0., C[s] / lim - 1); out[s, 1] += .5 * ca[t]; out[s, 2] += .5 * ca[t]; out[s, 4] += .5; u = .5 / lim; m0 = C[s]
            for q in range(s + 1, min(fin_, T)): P1 = O[q + 1] if q + 1 < T else C[q]; out[q, 0] += u * (P1 - (O[q] if q > s + 1 else m0)); out[q, 3] -= u * O[q] * (FIN if fr is None else (fr[q + 1, i] if q + 1 < T else 0.)); out[q, 5] += u * O[q]; out[q, 6] += u * O[q]
            if fin_ < T: x = u * O[fin_]; out[fin_, 1] += x * ci[fin_ - 1]; out[fin_, 2] += x * ca[fin_ - 1]; out[fin_, 4] += x; tr.append((str(X['idx'][s]), X['S'][i], round(1e4 * (O[fin_] / lim - 1), 1)))
            intr += 1; liber = fin_ - 1; j += 1
    return zilnic(X['idx'], out), intr, tr
def D1(X): h = X['idx'].hour.to_numpy(); W = np.zeros((len(h), len(X['S']))); W[(h == 20) | (h == 21), :2] = .5; return W
