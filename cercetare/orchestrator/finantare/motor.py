"""Motorul temei FINANȚARE: semnale -> ponderi -> poziții cu bandă, acoperire BTC, cost, finanțare. Totul cu informație până la d-1, execuție la deschiderea zilei d."""
from baza import *
from scipy.stats import rankdata
PLAFON = .10; BANDA = .5; MINP = 10
ANDEV = {'binance': '2020-01-01', 'kraken': '2022-04-22'}

def aliniaza(P, Fb):
    """Finanțarea Binance (semnal) pe zilele și coloanele pieței P: matrice T×N, rândul d = finanțarea zilei d (cunoscută la d+1 00:00)."""
    return Fb.reindex(index=P['zile'], columns=P['sb']).to_numpy(dtype='float64')
def medie(F, k, minim=None):
    """Media ultimelor k zile, cunoscută la deschiderea zilei d (zilele d-k … d-1)."""
    x = pd.DataFrame(F); v = x.notna().rolling(k, min_periods=1).sum(); cs = x.fillna(0).cumsum(); m = (cs - cs.shift(k).fillna(0)) / v
    return np.round(m.where(v >= (minim or k)).shift(1).to_numpy(), 9)          # rotunjit ca egalitățile (rata de bază Binance) să fie egalități adevărate
def rang(X, U):
    """Rang centrat în univers, între -0,5 și 0,5; egalitățile iau rangul mediu; NaN în afara universului."""
    Z = np.full(X.shape, np.nan)
    for t in range(len(X)):
        m = U[t] & ~np.isnan(X[t]); n = m.sum()
        if n >= MINP: Z[t, m] = (rankdata(X[t, m]) - (n + 1) / 2) / n
    return Z
def ponderi(Z, P):
    """-(rang)/volatilitate, cele două părți la aceeași beta, expunere brută 1, plafon 10%."""
    T, N = Z.shape; W = np.zeros((T, N)); s, b = P['sig'], P['beta']
    for t in range(T):
        m = ~np.isnan(Z[t])
        if m.sum() < MINP: continue
        i = np.where(m)[0]; q = s[t, i]; md = np.median(q); q = np.clip(q, .5 * md, 3 * md); x = -Z[t, i] / q; be = b[t, i]
        for _ in range(3):
            l, sh = x > 0, x < 0; bl, bs = (x[l] * be[l]).sum(), (-x[sh] * be[sh]).sum()
            if bl <= 0 or bs <= 0: x = x * 0; break
            x = np.where(l, x / bl, x / bs); g = np.abs(x).sum(); x = np.clip(x / g, -PLAFON, PLAFON)
        W[t, i] = x
    return W
def semnale(P, F):
    """Cele 8 variante de portofoliu relativ -> ponderi țintă."""
    U = P['U']; R = {k: rang(medie(F, k), U) for k in (1, 3, 7, 14)}; W = {'1_F1': ponderi(R[1], P), '2_F3': ponderi(R[3], P), '3_F7': ponderi(R[7], P), '4_F14': ponderi(R[14], P)}
    ok = ~np.isnan(R[14]); fm = np.where(ok, (R[1] + R[3] + R[7] + R[14]) / 4, np.nan); W['5_FM'] = ponderi(rang(np.round(fm, 9), U), P)
    W['6_FS7'] = ponderi(rang(np.round(medie(F, 7) - medie(F, 60), 9), U), P)
    z = R[7]; e = np.where(np.isnan(z), np.nan, np.where(np.abs(z) >= .3, np.sign(z) * .5, 0.)); Q = ponderi(e, P); A = np.zeros_like(Q)
    for j in range(7): A[j:] += Q[:len(Q) - j] / 7
    W['7_FX7'] = A
    c = P['c']; ret = lambda k: pd.DataFrame(c / pd.DataFrame(c).shift(k).to_numpy() - 1).shift(1).to_numpy(); m7, m30 = rang(ret(7), U), rang(ret(30), U); X = np.full(z.shape, np.nan)
    for t in range(len(z)):
        m = ~np.isnan(z[t]) & ~np.isnan(m7[t]) & ~np.isnan(m30[t])
        if m.sum() >= MINP: A2 = np.column_stack([m7[t, m], m30[t, m]]); co, *_ = np.linalg.lstsq(A2, z[t, m], rcond=None); X[t, m] = z[t, m] - A2 @ co
    W['8_FR7'] = ponderi(rang(X, U), P); return W

def simuleaza(P, W, Fp, K, banda=BANDA, acopera=True, r=None, intarziere=0, banda_abs=None):
    """Poziții zilnice (fracții din capital constant). Întoarce serii zilnice: pret, fin, cost, rotatie, expunere, net_dolari, beta, picioare. Fp = finanțarea plătită de LONG în ziua d."""
    r = P['r'] if r is None else r; r0 = np.nan_to_num(r); f0 = np.nan_to_num(Fp); U, be, ib = P['U'], np.nan_to_num(P['beta'], nan=1.), P['btc']; T, N = W.shape
    n = np.zeros(N); h = 0.; O = {k: np.zeros(T) for k in ('pret', 'fin', 'cost', 'rot', 'exp', 'net', 'beta', 'pl', 'ps', 'fl', 'fs', 'ph', 'fh', 'nr')}; Poz = np.zeros((T, N), 'float32')
    for t in range(T):
        w = W[t - intarziere] if t >= intarziere else W[0] * 0; act = np.abs(w) > 0; na = max(int(U[t].sum()), 1); ban = banda / na if banda_abs is None else banda_abs; d = w - n
        ies = (~U[t]) & (n != 0); tr = (np.abs(d) > ban) & (U[t] | (n != 0)) | ies; dn = np.where(ies, -n, np.where(tr & U[t], d, 0.)); n = n + dn; c = (np.abs(dn) * K[t]).sum(); ro = np.abs(dn).sum()
        if acopera:
            ht = -(n * be[t]).sum()
            if abs(ht - h) > .01: c += abs(ht - h) * K[t, ib]; ro += abs(ht - h); h = ht
        x = n * r0[t]; y = -n * f0[t]; L_, S_ = n > 0, n < 0; ph, fh = h * r0[t, ib], -h * f0[t, ib]
        O['pret'][t] = x.sum() + ph; O['fin'][t] = y.sum() + fh; O['pl'][t], O['ps'][t], O['fl'][t], O['fs'][t], O['ph'][t], O['fh'][t] = x[L_].sum(), x[S_].sum(), y[L_].sum(), y[S_].sum(), ph, fh
        O['exp'][t] = np.abs(n).sum() + abs(h); O['net'][t] = n.sum() + h; O['beta'][t] = (n * be[t]).sum() + h; O['nr'][t] = (n != 0).sum(); Poz[t] = n; Poz[t, ib] += h
        n = n * (1 + r0[t]); h *= 1 + r0[t, ib]; u = P['ultim'][t] & (n != 0)
        if u.any(): c += (np.abs(n[u]) * K[t, u]).sum(); ro += np.abs(n[u]).sum(); n[u] = 0.
        O['cost'][t] = c; O['rot'][t] = ro
    D_ = pd.DataFrame(O, index=P['zile']); D_.attrs['poz'] = Poz; return D_
def norma(d, loc):
    """Constanta de aducere la expunere brută medie 1, calculată numai pe DEV."""
    x = d['exp'][ANDEV[loc]:DEV_PANA]; x = x[x > 0]; return float(x.mean()) if len(x) else 1.
def fisa(d, loc, stres=1.0, detaliu=True):
    """Fișa pe DEV la expunere brută 1: brut din preț, finanțare, cost, net, rotație, măsuri. Nimic după 31.12.2024."""
    g = norma(d, loc); x = d[ANDEV[loc]:DEV_PANA] / g; net = x.pret + x.fin - stres * x.cost; a = lambda s: round(36500 * float(s.mean()), 1)
    o = {'pret_an': a(x.pret), 'finantare_an': a(x.fin), 'cost_an': round(stres * a(x.cost), 1), 'net_an': a(net), 't': round(nw_t(net), 2), 't_brut': round(nw_t(x.pret + x.fin), 2), 't_pret': round(nw_t(x.pret), 2), 'rotatie_zi': round(float(x.rot.mean()), 3), 'sharpe': round(float(net.mean() / net.std() * 365 ** .5), 2) if net.std() > 0 else None}
    if detaliu: o |= {'long_pret': a(x.pl), 'short_pret': a(x.ps), 'long_fin': a(x.fl), 'short_fin': a(x.fs), 'btc_acoperire_pret': a(x.ph), 'btc_acoperire_fin': a(x.fh), 'piete_medii': round(float(x.nr.mean() * g), 1), 'expunere_bruta_inainte_de_norma': round(g, 3), 'net_dolari_mediu': round(float(x.net.mean()), 3), 'net_cost_x1.5': a(x.pret + x.fin - 1.5 * x.cost), 'net_cost_x2': a(x.pret + x.fin - 2 * x.cost), 'masura': masoara(net), 'regimuri': pe_regim(net), 'btc': fata_de_btc(net)}
    return o
