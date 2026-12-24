"""Motorul temei REZIDUURI: date orare, reziduuri (numai din trecut), acoperire, castig pe unitati, costuri. Toate deciziile la inchiderea barei t, executia la deschiderea t+1."""
import sys, ctypes, os
sys.path.insert(0, '/home/claude/orch/comun')
from comun import *
DATE = D                                                        # folderul de date (D e folosit local ca dictionar)
AICI = os.path.dirname(os.path.abspath(__file__)); LUCRU = '/home/claude/orch/s_reziduuri/lucru/'      # rezultate partiale
_L = ctypes.CDLL(AICI + '/nucleu.so'); _d = np.ctypeslib.ndpointer(np.float64, flags='C'); _u8 = np.ctypeslib.ndpointer(np.uint8, flags='C'); _i8 = np.ctypeslib.ndpointer(np.int8, flags='C'); _f = ctypes.c_double; _i = ctypes.c_int
_L.prag.argtypes = [_i, _i, _d, _u8, _u8, _f, _f, _i, _i, _i, _i, _i8]; _L.acop.argtypes = [_i, _i, _d, _d, _f, _d]
_L.castig.argtypes = [_i, _i, _d, _d, _d, _d, _d, ctypes.c_void_p, _i, _f, _d, _d]; _L.pereche.argtypes = [_i, _d, _i, _f, _f, _f, _i, _u8, _i8, _d]
for x in (_L.prag, _L.acop, _L.castig, _L.pereche): x.restype = None
FIN = 0.10 / 8760
def c_(x, t=np.float64): return np.ascontiguousarray(x, dtype=t)
def prag(z, cond, elig, zin, zout, maxh, maxpos, cross=1, dir=-1):
    z = c_(z); T, N = z.shape; p = np.zeros((T, N), np.int8); _L.prag(T, N, z, c_(cond, np.uint8), c_(elig, np.uint8), zin, zout, maxh, maxpos, cross, dir, p); return p
def acoperire(w, beta, banda=0.10):
    w = c_(w); T, N = w.shape; h = np.zeros((T, 2)); _L.acop(T, N, w, c_(beta), banda, h); return h
def cost_asteptare(simboluri, vol_pb, ranguri=None):
    """Costul masurat al ordinului care asteapta (comun.cost_latura, formula agentului EXECUTIE), ora x moneda, in fractii. vol_pb = volatilitatea pe ora cunoscuta la decizie."""
    ranguri = [None] * len(simboluri) if ranguri is None else ranguri; k = [dict(rang=g) for g in ranguri]; im = np.array([cost_latura(s, **q) for s, q in zip(simboluri, k)]); a = np.array([cost_latura(s, fel='asteptare', vol_ora_pb=0., **q) for s, q in zip(simboluri, k)]); b = np.array([cost_latura(s, fel='asteptare', vol_ora_pb=1., **q) for s, q in zip(simboluri, k)]) - a
    return np.minimum(im, a + np.where(a < im, b, 0) * np.nan_to_num(vol_pb, nan=100.)) / 1e4
def vol_pe_ora(r, h, l, n=24):
    """pb: cea mai mare dintre media patratica a ultimelor n bare si intinderea ultimei bare (Parkinson); prudent dupa socuri."""
    return 1e4 * np.fmax(np.sqrt(pd.DataFrame(r ** 2).rolling(n, min_periods=n // 2).mean().to_numpy()), np.log(np.maximum(h, 1e-12) / np.maximum(l, 1e-12)) / 1.6651)
def castig(W, O, C, ci, ca, d=0, fin=FIN, fr=None):
    W = c_(W); T, M = W.shape; ci, ca = c_(np.broadcast_to(ci, (T, M))), c_(np.broadcast_to(ca, (T, M))); out = np.zeros((T, 7)); pm = np.zeros((M, 4)); fr = None if fr is None else c_(fr)
    _L.castig(T, M, W, c_(O), c_(C), ci, ca, None if fr is None else fr.ctypes.data, d, fin, out, pm); return out, pm

def incarca(sursa='binance', pana='2025-01-01'):
    """Date orare pe grila completa, taiate fizic la `pana`. sursa: binance (orar.csv.gz) sau kraken (kraken_orar.csv.gz)."""
    f = 'orar.csv.gz' if sursa == 'binance' else 'kraken_orar.csv.gz'; P = panou(f)
    if sursa == 'kraken' and os.path.exists(DATE + 'kraken_scoase_orar.csv.gz'):            # si contractele scoase intre timp: viata = de la prima pana la ultima ora cu volum
        Q = panou('kraken_scoase_orar.csv.gz'); nou = [s for s in Q['c'].columns if s not in P['c'].columns]; ix = P['c'].index.union(Q['c'].index); viu = Q['vol'][nou].reindex(ix) > 0; ult = viu[::-1].cummax()[::-1]; P = {c: pd.concat([P[c].reindex(ix), Q[c][nou].reindex(ix).where(ult)], axis=1) for c in P}
    P = {k: v[v.index < pd.Timestamp(pana)] for k, v in P.items()}; P = {k: v.loc[:, P['c'].notna().any()] for k, v in P.items()} if sursa == 'kraken' else P
    col = [s for s in P['c'].columns if (moneda(s) not in STABILE | NEMONEDE and e_moneda(s) and not (s.endswith('BUSDT') and s[:-5] in _ACTIUNI) and moneda(s) not in ('RWUSD', 'U'))]
    B, E = (('BTCUSDT', 'ETHUSDT') if sursa == 'binance' else ('PF_XBTUSD', 'PF_ETHUSD')); col = [B, E] + sorted(c for c in col if c not in (B, E))
    t0 = P['c'].index[0].normalize() + (pd.Timedelta(days=1) if P['c'].index[0].hour else pd.Timedelta(0)); idx = pd.date_range(t0, P['c'].index[-1].normalize() + pd.Timedelta(hours=23), freq='h')
    D = {k: P[k][col].reindex(idx).to_numpy(np.float64) for k in 'ohlc'}; v = P['vol_usd' if 'vol_usd' in P else 'vol'][col].reindex(idx).to_numpy(np.float64)
    if 'vol_usd' not in P: v = v * D['c']
    v = np.nan_to_num(v); viu = np.maximum.accumulate(np.isfinite(D['c']), axis=0); real = np.isfinite(D['c']); C = pd.DataFrame(D['c']).ffill().to_numpy()
    for k in 'ohl': D[k] = np.where(real, D[k], np.where(viu, C, np.nan))
    ultim = pd.DataFrame(np.where(real, 1.0, np.nan)).ffill(limit=48).notna().to_numpy()   # moarta daca lipseste de peste 48 h
    X = {'S': col, 'idx': idx, 'o': D['o'], 'h': D['h'], 'l': D['l'], 'c': C, 'v': v, 'viu': viu & ultim, 'sursa': sursa}
    lc = np.log(C); r = np.vstack([np.full((1, len(col)), np.nan), np.diff(lc, axis=0)]); X['r'] = r; X['medv'] = pd.DataFrame(np.where(viu, v, np.nan)).rolling(720, min_periods=700).median().to_numpy()
    ist = np.cumsum(np.isfinite(r), axis=0) >= 1440
    if sursa == 'binance': lich = np.nan_to_num(X['medv']) * 24 >= 1e6
    else: lich = np.nan_to_num(pd.DataFrame((v > 0).astype(float)).rolling(720, min_periods=700).mean().to_numpy()) >= 0.90
    X['elig'] = X['viu'] & ist & lich; vz = np.where(X['elig'], np.nan_to_num(X['medv']), 0.); rg = pd.Series(np.where(X['elig'].any(0), np.nanmedian(np.where(vz > 0, (-vz).argsort(1).argsort(1) + 1., np.nan), axis=0) if len(vz) else 60, 60)).fillna(60).tolist()   # rangul median de volum: numai pentru contractele fara spread masurat
    X['ci'] = np.array([cost_latura(s, rang=g) for s, g in zip(col, rg)]) / 1e4; X['volp'] = vol_pe_ora(X['r'], X['h'], X['l']); X['ca'] = cost_asteptare(col, X['volp'], rg)
    return X
_ACTIUNI = set("MU CRCL SNDK NVDA SPCX INTC MSTR SOXL GOOGL KORU TSLA AAPL AMZN META COIN HOOD QQQ SPY".split())

def reziduuri(X, W=1440, K=3):
    """e = randamentul orei minus partea explicata de BTC, ETH si K componente; coeficientii zilei d vin din orele [d-W, d)."""
    r = np.nan_to_num(X['r']); T, N = r.shape; e = np.full((T, N), np.nan); beta = np.full((T, N, 2), np.nan); beta[:, 0] = (1, 0); beta[:, 1] = (0, 1); ist = np.cumsum(np.isfinite(X['r']), axis=0) >= W
    for d in range(W, T, 24):
        k = np.where(ist[d - 1] & X['viu'][d - 1])[0]; k = k[k > 1]
        if len(k) < 6: continue
        F = r[d - W:d, :2]; Y = r[d - W:d][:, k]; Fc = F - F.mean(0); Yc = Y - Y.mean(0); b = np.linalg.solve(Fc.T @ Fc, Fc.T @ Yc); R = Yc - Fc @ b; s = R.std(0); s[s < 1e-9] = 1e-9; Z = R / s
        w, V = np.linalg.eigh(Z.T @ Z / W); V = V[:, ::-1][:, :K]; q = slice(d, min(d + 24, T)); z = (r[q][:, k] - r[q][:, :2] @ b) / s; z = z - (z @ V) @ V.T; e[q.start:q.stop, k] = z * s; beta[q.start:q.stop, k] = b.T
    return e, beta
def rul(x, n, f='sum', mp=None): return getattr(pd.DataFrame(x).rolling(n, min_periods=mp or n), f)().to_numpy()
def intarzie(x, n): y = np.full_like(x, np.nan); y[n:] = x[:len(x) - n]; return y
def abatere(e, H, L=720):
    """z pe H ore; sigma din cele L ore dinaintea ferestrei."""
    return rul(e, H) / (intarzie(rul(e, L, 'std', 600), H) * np.sqrt(H))
def volum_rel(X, H): return np.log(np.maximum(rul(X['v'], H) / H, 1e-9) / np.maximum(intarzie(X['medv'], H), 1e-9))
def volum_mic(z, a, zin, elig, zile=180, minim=200):
    """True daca volumul abaterii e sub mediana volumelor la abaterile la fel de mari din trecut (pana la sfarsitul zilei dinainte)."""
    T = len(z); m = np.full(T, np.nan); M = (np.abs(z) >= zin) & elig & np.isfinite(a); L = [a[t:t + 24][M[t:t + 24]] for t in range(0, T, 24)]
    for d in range(1, len(L)):
        x = np.concatenate(L[max(0, d - zile):d]); 
        if len(x) >= minim: m[d * 24:d * 24 + 24] = np.median(x)
    return np.nan_to_num(a, nan=99.) < np.nan_to_num(m[:, None], nan=-99.)

COL = ['brut', 'cost', 'cost_asteptare', 'finantare', 'rotatie', 'expunere', 'neta']
def zilnic(idx, out): d = pd.DataFrame(out, index=idx, columns=COL); z = d.groupby(d.index.normalize()).sum(); z['expunere'] /= 24; z['neta'] /= 24; return z
def ruleaza(X, W, d=0, ci=None, ca=None, fr=None):
    """W = ponderi hotarate la inchiderea fiecarei ore (T x monede). Intoarce tabelul zilnic si sumele pe monede."""
    out, pm = castig(W, X['o'], X['c'], X['ci'] if ci is None else ci, X['ca'] if ca is None else ca, d, fr=fr); return zilnic(X['idx'], out), pd.DataFrame(pm, index=X['S'], columns=['brut_LONG', 'brut_SHORT', 'rotatie', 'intrari'])
def cu_acoperire(X, poz, felie, beta, banda=0.10):
    w = poz.astype(np.float64) * felie; w[:, :2] = 0; h = acoperire(w, np.nan_to_num(beta), banda); w[:, 0] = h[:, 0]; w[:, 1] = h[:, 1]; return w
def rezumat(z, pm=None, coin=slice(None)):
    z = z[:DEV_PANA]; a = z.expunere.ne(0); net = z.brut - z.cost + z.finantare; neta = z.brut - z.cost_asteptare + z.finantare; n = max(1, len(z.loc[a.idxmax():])) if a.any() else 1; z1 = z.loc[a.idxmax():] if a.any() else z
    an = 36500 / n; o = {'de_la': str(z1.index[0].date()), 'zile': n, 'brut_an': round(z1.brut.sum() * an, 1), 'cost_imediat_an': round(z1.cost.sum() * an, 1), 'cost_asteptare_an': round(z1.cost_asteptare.sum() * an, 1), 'finantare_an': round(z1.finantare.sum() * an, 1),
        'net_prudent_an': round(net.sum() * an, 1), 'net_asteptare_an': round(neta.sum() * an, 1), 'net_cost_x1_5_an': round((net - .5 * z.cost).sum() * an, 1), 't_brut': round(nw_t(z1.brut), 2), 't_net_prudent': round(nw_t(net.loc[z1.index]), 2), 't_net_asteptare': round(nw_t(neta.loc[z1.index]), 2),
        'rotatie_pe_zi': round(z1.rotatie.mean(), 3), 'expunere_medie': round(z1.expunere.mean(), 3), 'neta_medie': round(z1.neta.mean(), 3), 'brut_pb_pe_dolar_tranzactionat': round(1e4 * z1.brut.sum() / max(z1.rotatie.sum(), 1e-9), 1), 'cost_pb_pe_dolar': round(1e4 * z1.cost.sum() / max(z1.rotatie.sum(), 1e-9), 1),
        'ani_net_prudent': {int(y): round(100 * float(x.sum()), 1) for y, x in net.loc[z1.index].groupby(z1.index.year)}, 'ani_brut': {int(y): round(100 * float(x.sum()), 1) for y, x in z1.brut.groupby(z1.index.year)}}
    if pm is not None: o['intrari'] = int(pm.intrari.iloc[coin].sum()); o['brut_LONG_total'] = round(100 * pm.brut_LONG.sum(), 1); o['brut_SHORT_total'] = round(100 * pm.brut_SHORT.sum(), 1)
    return o
# ---------- date mai bune, sosite dupa protocol: costul din spreadul istoric Kraken si finantarea reala (Binance) ----------
from comun import _DUPA
def _pf(s): m = moneda(s); return s if s.startswith('PF_') else _DUPA.get(m, 'PF_' + m + 'USD')
def costuri_istorice(X):
    zi = X['idx'].normalize(); z = pd.DatetimeIndex(sorted(set(zi))); P = [_pf(s) for s in X['S']]; im = cost_istoric(list(dict.fromkeys(P)), z)[P].to_numpy(np.float64)[z.get_indexer(zi)]; s = (im * 1e4 - 6) * 2; v = X['volp'] if 'volp' in X else 100.
    return im, np.where(s <= 18, np.minimum(im, (2.85 + .40 * s + .0065 * np.nan_to_num(v, nan=100.)) / 1e4), im)
def finantare_reala(X):
    """Suma ratelor platite in fiecare bara (fractie din valoare); NaN = moneda n-avea inca perpetuu, se ia presupunerea de 10% pe an."""
    d = pd.read_csv(DATE + 'binance_finantare.csv.gz'); pas = X['idx'][1] - X['idx'][0]; d['t'] = pd.to_datetime(d.ts, unit='ms').dt.floor(pas); d = d[(d.t >= X['idx'][0]) & (d.t <= X['idx'][-1])]; d['m'] = d.simbol.map({s: moneda(s) for s in d.simbol.unique()}); p = d.groupby(['m', 'simbol']).size().reset_index(name='n').sort_values('n').drop_duplicates('m', keep='last'); d = d[d.simbol.isin(p.simbol)]
    F = d.pivot_table(index='t', columns='m', values='rata', aggfunc='sum').reindex(X['idx']); M = [moneda(s) for s in X['S']]; F = F.reindex(columns=M).to_numpy(np.float64); are = np.isfinite(F); de = np.maximum.accumulate(are, 0) & np.maximum.accumulate(are[::-1], 0)[::-1]; return np.where(are, F, np.where(de, 0., np.nan))
