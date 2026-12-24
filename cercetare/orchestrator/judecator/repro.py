from motorul_meu import *
class Reg:                                    # parametrii regulii din protocol + butoanele pentru teste
    fer = 7; topn = 100; iesire = None; volmin = 25e3; plafon = .10; banda = .5; norma = 1.01169; stres = 1.0; spread_max = None; fara_short_sub = 0; deriva = True
def finantare_tinere(X, fel='protocol'):
    """rata zilnică plătită de LONG pe Kraken; înainte de 17.12.2025 = a + b x Binance (regresie monedă-săptămână pe perioada comună)"""
    kf = np.where(X.kfo >= 20, X.kf, np.nan); bz = X.fzi; i0 = X.zile.get_loc(pd.Timestamp('2025-12-17')); w = (np.arange(X.T) // 7)
    a = pd.DataFrame(kf).groupby(w).mean().where(pd.DataFrame(kf).groupby(w).count() >= 5); b = pd.DataFrame(np.where(np.isfinite(kf), bz, np.nan)).groupby(w).mean(); y, z = a.to_numpy().ravel(), b.to_numpy().ravel(); ok = np.isfinite(y) & np.isfinite(z); y, z = y[ok], z[ok]
    qy, qz = np.quantile(y, [.01, .99]), np.quantile(z, [.01, .99]); y, z = np.clip(y, *qy), np.clip(z, *qz); B = np.cov(z, y)[0, 1] / z.var(ddof=1); B = min(max(B, 0), 1); A = y.mean() - B * z.mean()
    est = A + B * bz; X.ab = (A, B, len(y), np.corrcoef(y, z)[0, 1])
    if fel == 'zero': return np.zeros_like(est)
    if fel == 'binance': return np.where(np.isfinite(bz), bz, 0)
    f = np.where(np.arange(X.T)[:, None] >= i0, np.where(np.isfinite(X.kf), X.kf, est), est); return np.where(np.isfinite(f), f, 0)
def pregateste(X, R=Reg):
    """tot ce se știe la 00:00 în ziua d (numai din zilele <= d-1)"""
    ret = X.c / np.vstack([np.full((1, X.S), np.nan), X.c[:-1]]) - 1; usd = X.vol * X.c
    vm = dat(rulare(usd, 30, 30, 'median')); vz = dat(rulare(ret, 30, 20, 'std'))
    b = ret[:, [X.btc]]; m = np.isfinite(ret) & np.isfinite(b); rr = np.where(m, ret, np.nan); bb = np.where(m, b, np.nan)
    mx, my, mxy, mxx = rulare(bb, 90, 30, 'mean'), rulare(rr, 90, 30, 'mean'), rulare(bb * rr, 90, 30, 'mean'), rulare(bb * bb, 90, 30, 'mean'); beta = dat((mxy - mx * my) / (mxx - mx * mx)); beta = .5 + .5 * beta
    sem = dat(np.round(rulare(X.fzi, R.fer, R.fer, 'mean'), 9)); varsta = np.cumsum(np.isfinite(X.c), 0) - 1.0
    return dict(ret=ret, vm=vm, vz=vz, beta=beta, sem=sem, varsta=varsta)
def ranguri(x):
    return pd.Series(x).rank().to_numpy()
def tinta(sem, vz, beta, plafon, short_ok=None):
    n = len(sem); r = ranguri(sem) - (n + 1) / 2; v = np.clip(vz, .5 * np.median(vz), 3 * np.median(vz)); w = -r / v
    if short_ok is not None: w = np.where((w < 0) & ~short_ok, 0, w)
    lo, sh = np.where(w > 0, w, 0), np.where(w < 0, -w, 0); lo /= max(lo.sum(), 1e-12); sh /= max(sh.sum(), 1e-12)
    for _ in range(50):                                                                       # aceeași beta pe cele două părți, expunere 1, cel mult 10% pe piață
        bl, bs = lo @ beta, sh @ beta; a, z = bs / (bl + bs), bl / (bl + bs); W = np.minimum(a * lo, plafon) - np.minimum(z * sh, plafon)
        if (a * lo <= plafon + 1e-12).all() and (z * sh <= plafon + 1e-12).all(): break
        lo = np.where(W > 0, W, 0); sh = np.where(W < 0, -W, 0); lo /= lo.sum(); sh /= sh.sum()
    return W
def ruleaza(X, P, R=Reg, fin=None, pret=None, dela='2022-03-23', sem=None, intarziere=0, elig_extra=None, detalii=False):
    """pret = (T x S) prețul la care se execută și se marchează la ora deciziei zilei d; implicit deschiderea zilnică Kraken"""
    fin = finantare_tinere(X) if fin is None else fin; sem = P['sem'] if sem is None else sem; T, S = X.T, X.S
    q = X.o if pret is None else pret; urm = np.vstack([q[1:], np.full((1, S), np.nan)]); urm = np.where(np.isfinite(urm), urm, X.c); rz = urm / q - 1        # ultima zi de viață: iese la ultima închidere
    sp = np.where(np.isfinite(X.sp), X.sp, 7.8); cost = (6 + np.clip(sp, 0, 400) / 2) / 1e4 * R.stres
    viu = np.isfinite(X.c) & np.isfinite(q); el = viu & np.isfinite(sem) & np.isfinite(P['vz']) & (P['vz'] > 0) & np.isfinite(P['beta']) & (P['vm'] >= R.volmin)
    if R.spread_max: el &= sp <= R.spread_max
    if elig_extra is not None: el &= elig_extra
    pos = np.zeros(S); hp = 0.0; intra = np.zeros(S, bool); O = []; H = np.zeros((T, S)); i0 = X.zile.get_loc(pd.Timestamp(dela)); tinte = {}; rot_i = np.zeros((T, S))
    for d in range(i0, T - 1):
        e = np.flatnonzero(el[d]); tr = np.zeros(S)
        if len(e):
            ord_ = e[np.argsort(-P['vm'][d, e], kind='stable')]; rk = np.empty(S); rk[:] = 1e9; rk[ord_] = np.arange(1, len(ord_) + 1)
            intra = (rk <= R.topn) if R.iesire is None else ((rk <= R.topn) | (intra & (rk <= R.iesire)))
        else: intra = np.zeros(S, bool)
        u = np.flatnonzero(intra); W = np.zeros(S)
        if len(u) >= 10: W[u] = tinta(sem[d, u], P['vz'][d, u], P['beta'][d, u], R.plafon, (P['varsta'][d, u] >= R.fara_short_sub) if R.fara_short_sub else None)
        else: u = u[:0]
        tinte[d] = (u, W[u])
        dt = d - intarziere
        if intarziere: (u, wu) = tinte.get(dt, (u[:0], np.zeros(0))); W = np.zeros(S); W[u] = wu; u = u[viu[d, u]]
        nou = np.zeros(S); 
        if len(u):
            inu = np.zeros(S, bool); inu[u] = True; dif = np.abs(W - pos); nou = np.where(inu, np.where(dif > R.banda / len(u), W, pos), 0)
        nou = np.where(viu[d], nou, 0)
        bt = P['beta'][d]; rb = float(np.nansum(np.where(nou != 0, nou * bt, 0))); hn = -rb if abs(rb) > .01 else 0.0                                 # restul de beta, acoperit cu BTC dacă trece de 1%
        tr = np.abs(nou - pos); trh = np.abs((nou[X.btc] + hn) - (pos[X.btc] + hp)) - tr[X.btc]                                                        # BTC din portofoliu și din acoperire se tranzacționează împreună
        g = np.nansum(nou * np.nan_to_num(rz[d])) + hn * np.nan_to_num(rz[d, X.btc]); co = np.sum(tr * np.nan_to_num(cost[d])) + trh * cost[d, X.btc]; f = -np.sum(nou * fin[d]) - hn * fin[d, X.btc]
        O.append((X.zile[d], g, co, f, np.abs(nou).sum() + abs(hn), tr.sum() + abs(trh), len(u), nou[nou > 0].sum(), hn)); H[d] = nou; H[d, X.btc] += hn; rot_i[d] = tr
        pos = nou * (1 + np.nan_to_num(rz[d])) if R.deriva else nou.copy(); hp = hn * (1 + np.nan_to_num(rz[d, X.btc])) if R.deriva else hn
        moarta = ~np.isfinite(np.vstack([q[1:], np.full((1, S), np.nan)])[d]) & (pos != 0)
        if moarta.any() and d < T - 2: O[-1] = (O[-1][0], g, co + np.sum(np.abs(pos[moarta]) * np.nan_to_num(cost[d][moarta]))) + O[-1][3:]; pos[moarta] = 0
    o = pd.DataFrame(O, columns=['zi', 'brut', 'cost', 'finantare', 'expunere', 'rotatie', 'n', 'long', 'acoperire']).set_index('zi'); o[['brut', 'cost', 'finantare']] /= R.norma; o['net'] = o.brut - o.cost + o.finantare
    return (o, H, rz, cost) if detalii else o
if __name__ == '__main__':
    import time; t0 = time.time(); X = Date(); P = pregateste(X); print('perechi', X.S, 'incarcat', round(time.time() - t0, 1)); fin = finantare_tinere(X); print('a, b, n, corelatie:', X.ab)
    lui = pd.read_csv('/home/claude/orch/comun/fluxuri/finantare.csv', index_col=0, parse_dates=True)
    for nume, kw in {'fara histerezis, cu deriva': {}, 'cu histerezis 120': {'iesire': 120}, 'fara deriva': {'deriva': False}, 'histerezis, fara deriva': {'iesire': 120, 'deriva': False}}.items():
        R = type('R', (Reg,), kw); o = ruleaza(X, P, R, fin); z = pd.concat([o.net, lui.net], axis=1, keys=['eu', 'el']).dropna(); s = z['2025':]
        print(f"{nume}: 2025-26 {masura(o.net['2025':])} | DEV {masura(o.net['2022-04-22':'2024'])} | corelatie seif {s.corr().iloc[0,1]:.4f} DEV {z[:'2024'].corr().iloc[0,1]:.4f} | rotatie {o.rotatie['2025':].mean():.3f} expunere {o.expunere['2025':].mean():.3f}")
    print('AL LUI: 2025-26', masura(lui.net['2025':]), '| DEV', masura(lui.net[:'2024'])); print('timp', round(time.time() - t0, 1))
