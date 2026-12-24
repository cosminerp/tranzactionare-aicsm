"""Baza temei FINANȚARE: panouri aliniate, finanțare pe zi, univers, volatilitate, beta. Fără rezultate."""
import sys, os, warnings; sys.path.insert(0, '/home/claude/orch/comun'); warnings.filterwarnings('ignore')
from comun import *
L = '/home/claude/orch/s_finantare/lucru/'; V = '/home/claude/orch/s_finantare/livrare/'

def finantare_binance(sursa='finantare'):
    """Zi × simbol, fracție din valoare plătită de LONG în ziua d = plățile din (d 00:00, d+1 00:00]. sursa='prima' = substitut provizoriu."""
    if sursa == 'prima':
        P = panou('binance_prima_zilnic.csv.gz', ['o', 'c']); x = (P['o'].astype('float64') + P['c'].astype('float64')) / 2
        f = x + (0.0001 - x).clip(-0.0005, 0.0005); return (3 * f).clip(-.12, .12)          # regula Binance: prima medie + max/min(dobânda 0,01% - prima, ±0,05%), la 8 ore
    f = L + 'fb.pkl'; src = D + 'binance_finantare.csv.gz'
    if not os.path.exists(f) or os.path.getmtime(f) < os.path.getmtime(src):
        t = pd.read_csv(src); c = [x for x in t.columns if x not in ('simbol', 'ts')][0]
        ts = pd.to_datetime(t.ts, unit='ms') if t.ts.dtype.kind in 'iu' else pd.to_datetime(t.ts, utc=True).dt.tz_localize(None)
        ts = ts.dt.round('min'); t['zi'] = (ts - pd.Timedelta(minutes=1)).dt.floor('D')      # plata de la 00:00 aparține zilei care se încheie
        x = t.groupby(['zi', 'simbol'], observed=True)[c].agg(['sum', 'count']); s = x['sum'].unstack(); n = x['count'].unstack()
        pd.to_pickle({'F': s, 'n': n}, f)
    z = pd.read_pickle(f); s = z['F']; return s[s.index < TAIERE]

def finantare_kraken():
    f = L + 'fk.pkl'; src = D + 'kraken_finantare.csv.gz'
    if not os.path.exists(f) or os.path.getmtime(f) < os.path.getmtime(src):
        sys.path.insert(0, V); from finantare_kraken import zilnic; zilnic().to_pickle(f)
    return pd.read_pickle(f)

def e_cripto_binance():
    info = {x['symbol']: x for x in json.load(open(D + 'binance_perp_info.json'))}
    S = panou('binance_perp_zilnic.csv.gz', ['c'])['c'].columns
    return [s for s in S if s.endswith('USDT') and info.get(s, {}).get('underlyingType', 'COIN') == 'COIN' and moneda(s) not in STABILE | NEMONEDE | _TRAD_ and s not in ('BTCDOMUSDT', 'DEFIUSDT', 'ALLUSDT', '1000000BOBUSDT')]
from comun import _TRAD as _TRAD_

def piata(loc):
    """dict cu matrice zi × simbol pentru 'binance' sau 'kraken': o, c, volum USD, corespondența către simbolul Binance (semnal)."""
    if loc == 'binance':
        S = e_cripto_binance(); P = panou('binance_perp_zilnic.csv.gz', ['o', 'c', 'vol_usd']); o, c, v = (P[k][S].astype('float64') for k in ('o', 'c', 'vol_usd')); sb = list(S)
    else:
        K = kraken_zilnic(['o', 'c', 'vol']); bin_ = {moneda(s): s for s in e_cripto_binance()}; S = [s for s in K['c'].columns if moneda(s) in bin_]
        o, c = (K[k][S].astype('float64') for k in ('o', 'c')); v = K['vol'][S].astype('float64') * c; sb = [bin_[moneda(s)] for s in S]
    z = pd.date_range(c.index[0], c.index[-1], freq='D'); o, c, v = o.reindex(z), c.reindex(z), v.reindex(z)
    btc = S.index('BTCUSDT' if loc == 'binance' else 'PF_XBTUSD')
    return {'loc': loc, 'zile': z, 'S': S, 'sb': sb, 'btc': btc, 'o': o.to_numpy(), 'c': c.to_numpy(), 'v': v.to_numpy()}

def pregateste(P, prag_saritura=.5, vmin=0., nmax=100, niesire=120, minist=30):
    """Tot ce se știe la deschiderea zilei d (numai date până la d-1): univers, volatilitate, beta. Plus randamentul deschidere-deschidere al zilei d."""
    o, c, v = P['o'], P['c'], P['v']; T, N = c.shape
    r = np.full((T, N), np.nan); r[:-1] = o[1:] / o[:-1] - 1; ultim = np.isnan(r) & ~np.isnan(c) & ~np.isnan(o); r[ultim] = (c / o - 1)[ultim]      # ziua scoaterii: ieșire la ultima închidere
    salt = np.zeros((T, N), bool); q = np.abs(np.log(o[1:] / c[:-1])) > math.log(1 + prag_saritura); salt[1:] = np.nan_to_num(q, nan=0).astype(bool)
    rd = r.copy(); rd[:-1][salt[1:]] = (c / o - 1)[:-1][salt[1:]]; r = rd                     # noaptea cu salt: numai mișcarea din timpul zilei
    rc = np.full((T, N), np.nan); rc[1:] = c[1:] / c[:-1] - 1; rc[salt] = np.nan
    RC = pd.DataFrame(rc); sig = RC.rolling(30, min_periods=20).std().shift(1).to_numpy(); b = RC[P['btc']]
    mb = b.rolling(90, min_periods=30).mean(); var = b.rolling(90, min_periods=30).var(); cov = RC.rolling(90, min_periods=30).cov(b); beta = (cov.div(var, axis=0)).shift(1).to_numpy(); beta = np.clip(.5 + .5 * np.where(np.isnan(beta), 1., beta), .3, 2.)
    beta[:, P['btc']] = 1.
    VV = pd.DataFrame(np.nan_to_num(v)); med = VV.rolling(30, min_periods=20).median().shift(1).to_numpy(); ist = pd.DataFrame(~np.isnan(c)).rolling(minist + 1, min_periods=1).sum().shift(1).to_numpy(); bar = np.zeros((T, N), bool); bar[1:] = ~np.isnan(c[:-1]) & (np.nan_to_num(v[:-1]) > 0)
    sr = pd.DataFrame(salt).rolling(30, min_periods=1).max().shift(1).fillna(0).to_numpy() > 0
    el = bar & (ist >= minist) & (med >= max(vmin, 1.)) & ~np.isnan(o) & (sig > 0) & ~sr
    U = np.zeros((T, N), bool); inn = np.zeros(N, bool)
    for t in range(T):
        m = np.where(el[t], med[t], -1); rg = np.empty(N, int); rg[np.argsort(-m, kind='stable')] = np.arange(1, N + 1); inn = el[t] & ((rg <= nmax) | (inn & (rg <= niesire))); U[t] = inn
    P.update(r=r, sig=sig, beta=beta, med=med, U=U, salt=salt, ultim=ultim); return P
def costuri(P, fel='imediat', istoric=True):
    """Costul pe latură (fracție), zi × piață. Kraken: spreadul de la data t (cost_istoric, din 06.2023; înainte, primul nivel cunoscut al pieței). Binance: spreadul Kraken de azi al monedei sau, dacă nu e pe Kraken, treapta după rangul de volum al zilei."""
    from comun import _DUPA, _C; T, N = P['c'].shape
    if P['loc'] == 'kraken' and istoric: return cost_istoric(P['S'], P['zile'], fel=fel).to_numpy('float64')
    ks = [s if s.startswith('PF_') else _DUPA.get(moneda(s)) for s in P['S']]; f = np.array([cost_latura(k, fel=fel) if k in _C else np.nan for k in ks]) / 1e4; K = np.empty((T, N)); K[:] = f; lip = np.where(np.isnan(f))[0]
    if len(lip):
        m = np.nan_to_num(P['med']); rg = (-m).argsort(axis=1, kind='stable').argsort(axis=1, kind='stable') + 1; tr = np.array([cost_latura(None, rang=x, fel=fel) for x in range(1, N + 1)]) / 1e4; K[:, lip] = tr[rg[:, lip] - 1]
    return K
