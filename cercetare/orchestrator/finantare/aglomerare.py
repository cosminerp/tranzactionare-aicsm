"""Partea 2: extrema finanțării (media pe 3 zile față de propriul an) cu interes deschis în creștere. Tabel descriptiv 1/3/7/14 zile + variantele 9_A1 și 10_A2. Numai DEV."""
from motor import *
def percentila(X, fer=365, minim=180):
    """Fracția din ultimele fer zile (până la d-1) sub valoarea curentă; egalitățile la jumătate."""
    T, N = X.shape; R = np.full((T, N), np.nan)
    for t in range(minim, T):
        a = X[max(0, t - fer):t]; x = X[t]; n = (~np.isnan(a)).sum(0); ok = (n >= minim) & ~np.isnan(x)
        with np.errstate(invalid='ignore'): R[t, ok] = (((a < x).sum(0) + .5 * (a == x).sum(0)) / np.maximum(n, 1))[ok]
    return R
def evenimente(P, F, OI=None, sus=.95, jos=.05):
    """+1 = extrema de jos (SHORT aglomerat, deci LONG pentru noi), -1 = extrema de sus. Totul știut la deschiderea zilei d."""
    f3 = medie(F, 3); p = percentila(f3); E = np.where(p >= sus, -1., np.where(p <= jos, 1., 0.)); E[~P['U']] = 0
    if OI is None: return E, None
    o = pd.DataFrame(OI); g = (o.shift(1) / o.shift(8) - 1).to_numpy(); return E, g
def port_ev(P, E, h=7, plafon=PLAFON):
    """Poziții din evenimentele ultimelor h zile (tranșe egale), invers volatilității, plafon 10% pe piață, total cel mult 1."""
    T, N = E.shape; A = np.zeros((T, N))
    for j in range(h): A[j:] += E[:T - j] / h
    s = P['sig']; md = np.nanmedian(np.where(P['U'], s, np.nan), axis=1)[:, None]; q = np.clip(np.where(np.isnan(s), md, s), .5 * md, 3 * md); W = np.nan_to_num(np.clip(plafon * A * md / q, -plafon, plafon)); W[~P['U']] = 0
    g = np.abs(W).sum(1, keepdims=True); return W / np.maximum(g, 1)
def tabel(P, Fp, E, g, loc, numai=None, neutru=True):
    """Randamentul mediu pe eveniment după h zile, în sens CONTRA mulțimii (minus beta × BTC), în pb, cu t pe portofoliu calendaristic."""
    r = np.nan_to_num(P['r']); b = r[:, [P['btc']]]; x = r - (np.nan_to_num(P['beta'], nan=1.) * b if neutru else 0.); f = -np.nan_to_num(Fp); zile = P['zile']; ok = (zile >= ANDEV[loc]) & (zile <= DEV_PANA); R = {}
    M = {'sus_toate': E < 0, 'jos_toate': E > 0}
    if g is not None: M |= {'sus_OI_creste': (E < 0) & (g > 0), 'sus_OI_scade': (E < 0) & (g <= 0), 'jos_OI_creste': (E > 0) & (g > 0), 'jos_OI_scade': (E > 0) & (g <= 0)}
    for k, m in M.items():
        s = -1 if k.startswith('sus') else 1
        if numai is not None: z = np.zeros_like(m); z[:, numai] = m[:, numai]; m = z
        R[k] = {'evenimente': int(m[ok].sum())}
        for h in (1, 3, 7, 14):
            A = np.zeros(m.shape)
            for j in range(h): A[j:] += m[:len(m) - j]
            n = A.sum(1); pr = s * (A * x).sum(1) / np.maximum(n, 1); fi = s * (A * f).sum(1) / np.maximum(n, 1); v = ok & (n > 0); q = pd.Series(pr + fi, index=zile)[v]
            R[k][f'{h}z'] = {'pret_pb': round(1e4 * h * float(pr[v].mean()), 1) if v.any() else None, 'finantare_pb': round(1e4 * h * float(fi[v].mean()), 1) if v.any() else None, 't': round(nw_t(q, max(10, h)), 2), 'zile': int(v.sum())}
    return R
def incarca_oi(P):
    """Interesul deschis Bybit (în monede) aliniat pe piața P, dacă fișierul a sosit."""
    for n in ('bybit_oi_zilnic.csv.gz', 'bybit_interes_deschis.csv.gz', 'bybit_oi.csv.gz', 'interes_deschis.csv.gz'):
        if os.path.exists(D + n):
            t = pd.read_csv(D + n); c = [x for x in t.columns if x not in ('simbol', 'ts')][0]; t['zi'] = (pd.to_datetime(t.ts, unit='ms') if t.ts.dtype.kind in 'iu' else pd.to_datetime(t.ts, utc=True).dt.tz_localize(None)).dt.floor('D'); w = t.pivot_table(index='zi', columns='simbol', values=c, aggfunc='last')
            mb = {moneda(s): s for s in w.columns if s.endswith('USDT')}; return w.reindex(index=P['zile'], columns=[mb.get(moneda(s), '_') for s in P['S']]).to_numpy('float64')
    return None
