"""Măsuri, martori și bani pe zile pentru tranzacțiile motorului."""
from dev5 import *
def trasee(T, q):
    """Banii pe zile (pb din N), marcați la mijloc, cu finanțarea orară; costul: jumătate la intrare, jumătate la ieșire. q = perechea pregătită."""
    zi = pd.to_datetime(q['t'], unit='s').floor('D'); o = pd.Series(0., index=pd.date_range(zi[0], zi[-1]))
    M = [pd.Series(l.mij).ffill().to_numpy() for l in q['L']]; W = [l.w for l in q['L']]; r = [l.rata for l in q['L']]; t = q['t']; rs = set(q['rd']) if q['rd'] is not None else set()
    for x in T.itertuples():
        e, s = int(x.e), int(x.q); P0 = [m[e] for m in M]; w = [float(a[e]) for a in W]; ant = 0.; real = 0.
        for d in pd.unique(zi[e:s + 1]):
            pass
        idx = np.arange(e, s + 1); g = np.zeros(len(idx)); b0 = [m[e] for m in M]; ww = list(w); rl = 0.
        for n_, j in enumerate(idx):
            g[n_] = rl + x.p * sum(ww[a] * (M[a][j] / b0[a] - 1) for a in range(len(M))) * 1e4
            if j in rs and j > e: rl = g[n_]; b0 = [m[j] for m in M]; ww = [float(a[j]) for a in W]
        f = np.zeros(len(idx)); dt = np.diff(t[idx]) / 3600.
        if len(dt): f[1:] = np.cumsum(-x.p * sum(np.nan_to_num(w[a] * r[a][idx[:-1]]) for a in range(len(M))) * dt * 1e4)
        c = pd.Series(g + f, index=zi[idx]).groupby(level=0).last(); inc = c.diff(); inc.iloc[0] = c.iloc[0]; o = o.add(inc, fill_value=0.); cst = x.brut_pb + x.finantare_pb - x.net_pb; o[zi[e]] -= cst / 2; o[zi[s]] -= cst / 2; o[zi[s]] += (x.brut_pb + x.finantare_pb) - (g[-1] + f[-1])
    return o
def sharpe(z): return round(float(z.mean() / z.std() * 365 ** .5), 2) if z.std() > 0 else None
def fara_cea_mai_buna_zi(T):
    z = pd.to_datetime(T.t_intrare, unit='s').dt.floor('D'); g = T.groupby(z).net_pb.sum(); return round(float(T[z != g.idxmax()].net_pb.mean()), 1) if len(g) > 1 else None
def martor_m1(T, q, n=1000, seed=1):
    """Aceleași sensuri și durate, momente la întâmplare din aceeași perioadă: media brutului + finanțarea, 1.000 de ori. Întoarce (media martorului, locul rezultatului adevărat în %)."""
    r = np.random.default_rng(seed); M = [pd.Series(l.mij).ffill().bfill().to_numpy() for l in q['L']]; N = len(q['t']); L = q['L']; fc = [np.concatenate([[0.], np.cumsum(np.nan_to_num(l.rata[:-1]) * np.diff(q['t']) / 3600.)]) for l in L]; tot = np.zeros(n); v = np.zeros(len(T))
    x_ = pd.Series(q['x']).ffill().bfill().to_numpy()
    for i_, x in enumerate(T.itertuples()):
        d = int(x.q - x.e); e = r.integers(0, N - d - 1, n); s = e + d; g = np.zeros(n)
        if q['rd'] is not None: g += x.p * (x_[s] - x_[e]) * 1e4; g += -x.p * sum(np.nan_to_num(l.w[e]) * (f[s] - f[e]) for l, f in zip(L, fc)) * 1e4
        else:
            for l, m, f in zip(L, M, fc): w = np.nan_to_num(l.w[e]); g += x.p * w * (m[s] / m[e] - 1) * 1e4 - x.p * w * (f[s] - f[e]) * 1e4
        tot += g; v[i_] = x.brut_pb + x.finantare_pb
    tot /= len(T); return round(float(tot.mean()), 1), round(100 * float((tot < v.mean()).mean()), 1)
def fisa_fam(T, q, stres_T=None):
    s = sumar(T, q['luni']); s = {a: (float(c) if isinstance(c, np.floating) else c) for a, c in s.items()}
    if s['n'] == 0: return s
    z = trasee(T, q); s['sharpe_an'] = sharpe(z); s['fara_cea_mai_buna_zi'] = fara_cea_mai_buna_zi(T); s['net_cost_x1_5'] = round(float((T.brut_pb + T.finantare_pb - 1.5 * (T.brut_pb + T.finantare_pb - T.net_pb)).mean()), 1); s['cel_mai_rau_sigma'] = round(float(np.nanmax(np.r_[T.z_rau.to_numpy(float), 0])), 1) if 'z_rau' in T else None; s['cel_mai_rau_USD_la_10x'] = round(5 * s['rau']); s['pierderea_cea_mare_pb'] = round(float(T.net_pb.min()), 1); s['m1_medie'], s['m1_loc_pct'] = martor_m1(T, q) if 'e' in T else (None, None); return s
if __name__ == '__main__':
    Q = pd.read_pickle(LU + 'dev5_q.pkl')
    for cost in ('imediat', 'formula'):
        for q in Q:
            T = ruleaza_var(q, 48, 2, cost)
            if len(T): f = fisa_fam(T, q); print(cost, q['a'] + '-' + q['b'], {k: f[k] for k in ('n', 'net', 't', 'plus', 'sharpe_an', 'net_cost_x1_5', 'fara_cea_mai_buna_zi', 'rau', 'cel_mai_rau_sigma', 'cel_mai_rau_USD_la_10x', 'm1_medie', 'm1_loc_pct')}, 'verificare sumă', round(trasee(T, q).sum() - T.net_pb.sum(), 3))
