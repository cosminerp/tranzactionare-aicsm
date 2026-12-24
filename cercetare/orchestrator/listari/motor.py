"""LISTĂRI NOI: motorul comun al studiului (date, vârste, sigma, beta, ținte, simulare zi cu zi).
Totul se taie la `pana` la încărcare (implicit 31.12.2024), ca seiful să nu poată fi văzut din greșeală."""
import sys; sys.path.insert(0, '/home/claude/orch/comun')
from comun import *; from comun import _TRAD, _C, _DUPA
import warnings; warnings.filterwarnings('ignore', category=RuntimeWarning)

ZERO = pd.Timestamp('2019-09-08'); KR0 = pd.Timestamp('2022-03-23')
EXCL = STABILE | NEMONEDE | _TRAD | {'MOONSHOTX', 'OURAX', 'BTCDOM', 'DEFI', 'ALL', 'FOOTBALL', 'BLUEBIRD', 'WBTC', 'WBETH', 'BETH', 'BNSOL', 'STETH'}
VECHI_KR = {'CRO', 'CSPR', 'MNT', 'ZIG', 'RARI', 'OMI', 'VRA', 'CTC', 'BDX', 'VELO'}      # numai pe Kraken și mult mai vechi decât listarea
LANSARE = {'SWEAT': '2022-09-12', 'CORE': '2023-02-08', 'LOOKS': '2022-01-10', 'HONEY': '2022-11-01', 'WEN': '2024-01-26', 'GIGA': '2024-01-15', 'PRCL': '2024-04-16', 'ZEUS': '2024-04-04', 'DOG': '2024-04-24', 'APU': '2024-03-01', 'BLAST': '2024-06-26',
           'ALEO': '2024-09-18', 'X': '2024-10-24', 'SUNDOG': '2024-08-15', 'CLOUD': '2024-07-18', 'DBR': '2024-10-17', 'MAJOR': '2024-11-28', 'PI': '2025-02-20'}      # lansarea reală a celor care există numai pe Kraken (nu apar pe Binance)
# moneda redenumită nu e monedă nouă: moștenește vârsta numelui vechi
REDEN = {'POL': 'MATIC', 'S': 'FTM', 'A': 'EOS', 'RENDER': 'RNDR', 'KAIA': 'KLAY', 'G': 'GAL', 'VANRY': 'TVK', 'BEAMX': 'MC', 'SKY': 'MKR', 'XNO': 'NANO', 'STRAX': 'STRAT', 'VIC': 'TOMO', 'LUMIA': 'ORN',
         'LUNC': 'LUNA', 'BTTC': 'BTT', 'FORM': 'BNX', 'D': 'DAR', 'HEI': 'LIT', 'NOM': 'OMNI', 'SYRUP': 'MPL', 'COMBO': 'COCOS', 'LEVER': 'RAMP', 'HIFI': 'MFT', 'PUNDIX': 'NPXS', 'DODOX': 'DODO', 'RAYSOL': 'RAY',
         'BCH': 'BCC', 'BCHABC': 'BCC', 'BSV': 'BCHSV', 'EGLD': 'ERD', 'AAVE': 'LEND', 'VGX': 'BQX', 'POLYX': 'POLY', 'VET': 'VEN', 'AWE': 'STPT', 'EPIC': 'ERN', 'ELIZAOS': 'AI16Z', 'DYDX': 'ETHDYDX', 'T': 'KEEP'}
FIN_COL = 'rata'
SIG0, SIGMIN, CAP, SMAX, PRAG, PRAGH, TAIE = .08, .03, .04, .50, .20, .10, 1.5

def nasteri():
    """moneda -> (prima zi oriunde, prima zi ca perpetuu). Numai date calendaristice, fără prețuri."""
    bp = panou('binance_perp_zilnic.csv.gz', ['vol_usd']); v = bp['vol_usd'] > 0; sp = spot_zilnic(['c'])['c'].notna(); k = kraken_zilnic(['c'])['c'].notna()
    a, p = {}, {}
    def pune(d, m, z): d[m] = min(d.get(m, z), z)
    for s in v.columns:
        z = v[s].idxmax(); pune(a, moneda(s), z); pune(p, moneda(s), z)
    for s in sp.columns: pune(a, moneda(s), sp[s].idxmax())
    for s in k.columns: z = k[s].idxmax(); pune(a, moneda(s), z); pune(p, moneda(s), z)
    for n, o in REDEN.items():
        if n in a and o in a: a[n] = min(a[n], a[o])
    for m in VECHI_KR & set(a): a[m] = pd.Timestamp('2018-01-01')
    for m, z in LANSARE.items():
        if m in a: a[m] = min(a[m], pd.Timestamp(z))
    a = {m: (pd.Timestamp('2018-01-01') if z < ZERO else z) for m, z in a.items()}      # prea vechi ca să-i știm vârsta
    return a, p

def _intreg(f):
    try:
        with gzip.open(f, 'rb') as g:
            while g.read(1 << 24): pass
        return True
    except EOFError: return False

def _finantare_zi(fis, col):
    """suma ratelor pe zi și pe contract (zile × simbol), ținută într-un fișier local; + înseamnă că LONG plătește SHORT. O arhivă trunchiată e refuzată."""
    f = D + fis; g = '/home/claude/orch/s_listari/lucru/' + fis.replace('.csv.gz', '_zi.pkl')
    if not os.path.exists(f): return None
    if not os.path.exists(g) or os.path.getmtime(g) < os.path.getmtime(f):
        if not _intreg(f): return None
        t = pd.read_csv(f, usecols=['simbol', 'ts', col], dtype={col: 'float32'})
        z = pd.to_datetime(t.ts, unit='ms' if t.ts.iloc[0] > 1e11 else 's').dt.floor('D') if t.ts.dtype.kind in 'iuf' else pd.to_datetime(t.ts.astype(str).str.slice(0, 10))
        t[col].groupby([z.rename('zi'), t.simbol.astype(str)]).sum(min_count=1).unstack().to_pickle(g)
    return pd.read_pickle(g)

class Fata:
    """O piață de probă: B = Binance perpetue, K = Kraken numai contractele vii azi, KC = Kraken complet (și cele scoase, prețuri reale Kraken), S = Binance spot (cu perechile scoase)."""
    def __init__(s, nume, pana=DEV_PANA, fin_reala=True, stres=1.0):
        s.nume = nume; A, P = nasteri()
        if nume == 'B':
            p = panou('binance_perp_zilnic.csv.gz', ['o', 'h', 'l', 'c', 'vol_usd']); info = {x['symbol']: x for x in json.load(open(D + 'binance_perp_info.json'))}
            S = [x for x in p['c'].columns if info[x]['underlyingType'] == 'COIN' and moneda(x) not in EXCL]; V = p['vol_usd'][S]; s.vmin = 1e6
        elif nume in ('K', 'KC'): p = kraken_zilnic(complet=nume == 'KC'); S = [x for x in p['c'].columns if moneda(x) not in EXCL]; V = p['vol'][S] * p['c'][S]; s.vmin = 25e3
        elif nume == 'S': p = spot_zilnic(['o', 'h', 'l', 'c', 'vol_usd']); S = [x for x in p['c'].columns if moneda(x) not in EXCL]; V = p['vol_usd'][S]; s.vmin = 1e6
        z = V.index[(V.index <= pana) & (V.index >= (ZERO if nume != 'S' else pd.Timestamp('2017-08-17')))]; s.zile = z; s.S = S; s.M = [moneda(x) for x in S]; s.N = len(S); s.T = len(z)
        f = lambda c: p[c][S].loc[z].to_numpy('float64')
        s.O, s.C, H, L = f('o'), f('c'), f('h'), f('l'); s.V = np.nan_to_num(V.loc[z].to_numpy('float64'))
        s.viu = (s.V > 0) & np.isfinite(s.C) & ((H > L) if nume == 'B' else True); s.C = np.where(s.viu, s.C, np.nan)
        # contractul există între prima și ultima zi cu volum; o pauză de cel puțin 7 zile fără volum = oprit (pozițiile s-au închis la ultimul preț)
        t = np.arange(s.T)[:, None]; pr = np.maximum.accumulate(np.where(s.viu, t, -10**6), axis=0); ur = np.minimum.accumulate(np.where(s.viu, t, 10**6)[::-1], axis=0)[::-1]; s.exista = s.viu | ((pr >= 0) & (ur < s.T) & (ur - pr - 1 < 7))
        Cf = pd.DataFrame(s.C).ffill().to_numpy(); Oe = np.where(s.viu & np.isfinite(s.O), s.O, np.vstack([np.full((1, s.N), np.nan), Cf[:-1]]))
        nz = lambda d: np.array([(d.get(m, pd.Timestamp('2018-01-01')) - z[0]).days for m in s.M])
        s.varsta = t - nz(A)[None]; s.varsta_perp = t - nz(P)[None]; s.prima = np.array([np.argmax(x) if x.any() else 10**6 for x in s.viu.T]); s.nastere = nz(A)
        # randament deschidere -> deschidere; în ultima zi de viață se închide la ultimul preț
        O1 = np.vstack([Oe[1:], np.full((1, s.N), np.nan)]); e1 = np.vstack([s.exista[1:], np.zeros((1, s.N), bool)]); s.R = np.nan_to_num(np.where(s.exista, np.where(e1 & np.isfinite(O1), O1, Cf) / Oe - 1, 0.0))
        r = np.full_like(s.C, np.nan); r[1:] = s.C[1:] / s.C[:-1] - 1; s.r = r; s.b, s.e = s.M.index('BTC'), s.M.index('ETH'); s._cost(stres); s._rul(); s._fin(fin_reala)
    def _cost(s, stres):
        """cost pe latură, fracție, zi × simbol. Kraken: din spreadul de ATUNCI (cost_istoric). Binance (dovada lungă): spreadul median Kraken al aceleiași monede, dacă a fost vreodată acolo, altfel treapta rang 150 (rang 40 pentru coșul celor 20 vechi)."""
        if s.nume in ('K', 'KC'): s.cost = s.cost_vechi = cost_istoric(s.S, s.zile, stres=stres).to_numpy('float64'); return
        med = spread_istoric_pb()[:DEV_PANA].median(); med = {moneda(x): v for x, v in med.items() if np.isfinite(v)}
        g = lambda rang: np.array([(6 + min(med[m], 400) / 2) if m in med else cost_latura(x) if m in _DUPA else cost_latura(rang=rang) for x, m in zip(s.S, s.M)]) * stres / 1e4
        s.cost = np.broadcast_to(g(150), (s.T, s.N)); s.cost_vechi = np.broadcast_to(g(40), (s.T, s.N))
    def _fin(s, reala):
        """finanțarea zilnică pe contract: Kraken unde există (numai din 17.12.2025), altfel Binance pe aceeași monedă, altfel NaN = presupunerea din reguli."""
        F = pd.DataFrame(np.nan, index=s.zile, columns=s.S); s.sursa_fin = 'presupusa'
        if reala:
            b = _finantare_zi('binance_finantare.csv.gz', FIN_COL)
            if b is not None:
                b = b.reindex(s.zile); s.sursa_fin = 'Binance'; m = {}
                for x in b.columns: m.setdefault(moneda(x), x) if not (moneda(x) in m and x in s.S) else m.update({moneda(x): x})
                for x, n in zip(s.S, s.M):
                    y = x if x in b.columns else m.get(n)
                    if y is not None: F[x] = b[y].to_numpy()
            if s.nume in ('K', 'KC'):
                k = _finantare_zi('kraken_finantare.csv.gz', 'rata_relativa').reindex(index=s.zile, columns=s.S); F = k.combine_first(F)[s.S]; s.sursa_fin += '+Kraken'
        F = F.to_numpy('float64'); s.F_reala = F
        s.Flong = np.where(np.isfinite(F), F, .10 / 365); s.Fshort = np.where(np.isfinite(F), F, 0.0)      # fără date: LONG plătește 10% pe an, SHORT nu încasează nimic
        s.F3 = pd.DataFrame(F).rolling(3, min_periods=1).mean().shift(1).to_numpy()
    def _rul(s):
        v = pd.DataFrame(s.viu); s.ok3 = (v.rolling(3).sum().shift(1) == 3).to_numpy(); s.vmed = pd.DataFrame(np.where(s.viu, s.V, np.nan)).rolling(14, min_periods=3).median().shift(1).to_numpy(); s.vmed30 = pd.DataFrame(np.where(s.viu, s.V, np.nan)).rolling(30, min_periods=15).median().shift(1).to_numpy()
        l = pd.DataFrame(np.log1p(s.r)); n = l.rolling(30, min_periods=1).count().shift(1).fillna(0).to_numpy(); q = np.nan_to_num(l.rolling(30, min_periods=2).var().shift(1).to_numpy())
        s.sig = np.maximum(SIGMIN, np.sqrt((n * q + 10 * SIG0 ** 2) / (n + 10)))
        s._beta = {}
    def instrument(s, fel):
        """randamentul zilnic al instrumentului de acoperire + componenta (pentru coșul vechi, refăcut în prima luni a lunii)."""
        if fel == 'BTC+ETH': return np.nanmean(s.r[:, [s.b, s.e]], axis=1), None
        if fel == 'BTC': return s.r[:, s.b], None
        if fel == 'VECHI_LARG':      # toate monedele vechi eligibile, invers volatilității; ponderile zilei t se știu la deschiderea ei
            e = s.ok3 & (s.varsta > 365) & (s.vmed >= s.vmin) & s.viu; e[:, [s.b, s.e]] = False; W = np.where(e, 1 / s.sig, 0.0); W /= np.maximum(W.sum(1, keepdims=True), 1e-12); x = np.where(e.sum(1) >= 5, np.nansum(np.where(e, W * s.r, 0), axis=1), np.nan); return x, W
        G = np.zeros((s.T, s.N), bool); cur = None; luna = None
        for t in range(s.T):
            z = s.zile[t]
            if z.weekday() == 0 and z.month != luna or cur is None:
                e = s.ok3[t] & (s.varsta[t] > 365) & np.isfinite(s.vmed30[t]); e[[s.b, s.e]] = False
                if e.sum() >= 5: cur = np.zeros(s.N, bool); cur[np.argsort(-np.where(e, s.vmed30[t], -1))[:min(20, e.sum())]] = True; luna = z.month
            if cur is not None: G[t] = cur & s.viu[t]
        return np.nanmean(np.where(G, s.r, np.nan), axis=1), G
    def beta(s, fel):
        if fel in s._beta: return s._beta[fel]
        x, G = s.instrument(fel); y = np.clip(s.r, -.30, .30); X = np.where(np.isfinite(y), x[:, None], np.nan); X = np.where(np.isfinite(X), X, np.nan); y = np.where(np.isfinite(X), y, np.nan)
        def ols(y, X, w, mn):
            y, X = pd.DataFrame(y), pd.DataFrame(X); R = lambda a: a.rolling(w, min_periods=mn).mean()
            c = R(y * X) - R(y) * R(X); v = R(X * X) - R(X) ** 2; return (c / v).shift(1).to_numpy(), X.rolling(w, min_periods=1).count().shift(1).fillna(0).to_numpy()
        tin = (s.varsta >= 3) & (s.varsta <= 365); m = np.nanmean(np.where(tin, y, np.nan), axis=1)[:, None]; bp, _ = ols(np.where(np.isfinite(m), m, np.nan), np.where(np.isfinite(m), x[:, None], np.nan), 90, 30)
        bp = np.clip(np.where(np.isfinite(bp), bp, 1.2), .6, 1.8); bi, n = ols(y, X, 60, 5); bi = np.where(np.isfinite(bi), bi, bp)
        s._beta[fel] = ((n * bi + 30 * bp) / (n + 30), G, bp[:, 0]); return s._beta[fel]

def pune_plafon(q, S=SMAX, cap=CAP):
    """ponderi proporționale cu q, suma S, plafon cap; ce trece peste plafon se împarte la restul, până la plafon."""
    q = np.asarray(q, float); w = np.zeros(len(q)); liber = q > 0; rest = min(S, cap * liber.sum())
    while liber.any() and rest > 1e-12:
        x = q * liber; x = x / x.sum() * rest; peste = liber & (x >= cap - 1e-12)
        if not peste.any(): w[liber] = x[liber]; break
        w[peste] = cap; rest -= cap * peste.sum(); liber = liber & ~peste
    return w

VAR = {k: dict(a=30, b=365, inst='BTC+ETH', marime='inv', zilnic=False, varsta='nastere', filtru=False) for k in ('F3_30', 'F7_60', 'F14_90', 'F30_180', 'F30_365', 'BTC', 'VECHI', 'EGAL', 'ZILNIC', 'PERP', 'FILTRU_FIN')}
for k, (a, b) in {'F3_30': (3, 30), 'F7_60': (7, 60), 'F14_90': (14, 90), 'F30_180': (30, 180)}.items(): VAR[k].update(a=a, b=b)
VAR['BTC'].update(inst='BTC'); VAR['VECHI'].update(inst='VECHI'); VAR['EGAL'].update(marime='egal'); VAR['ZILNIC'].update(zilnic=True); VAR['PERP'].update(varsta='perp'); VAR['FILTRU_FIN'].update(filtru=True); VAR['LONG_LISTARE'] = dict(lung=True)
VAR['VECHI_LARG'] = dict(VAR['F30_365'], inst='VECHI_LARG')      # adăugată după primele rezultate; se numără

def tinta(F, t, v, cap=CAP, smax=SMAX):
    """țintele la deschiderea zilei t, numai din ce se știa la t (toate matricele rulante sunt deja decalate cu o zi)."""
    vz = F.varsta[t] if v['varsta'] == 'nastere' else F.varsta_perp[t]
    e = F.ok3[t] & (vz >= v['a']) & (vz <= v['b']) & (F.vmed[t] >= F.vmin); e[[F.b, F.e]] = False
    if v.get('masca') is not None: e &= v['masca']
    if v['filtru']: e &= ~(np.nan_to_num(F.F3[t]) < -.001)
    w = np.zeros(F.N); be, G, _ = F.beta(v['inst'])
    if e.any(): w[e] = pune_plafon(1 / F.sig[t][e] if v['marime'] == 'inv' else np.ones(e.sum()), smax, cap)
    h = float(w @ np.nan_to_num(be[t])); tot = w.sum() + h; k = 1 / max(1.0, tot); q = np.zeros(F.N)
    if h > 0:
        if v['inst'] == 'BTC+ETH': q[[F.b, F.e]] = h / 2
        elif v['inst'] == 'BTC': q[F.b] = h
        elif v['inst'] == 'VECHI_LARG': q = h * G[t]
        elif G[t].any(): q[G[t]] = h / G[t].sum()
    return -w * k, q * k

def simuleaza(F, v, de_la=None, pana=None, zi_sapt=0, cap=CAP, smax=SMAX, detaliu=False):
    """Zi cu zi, pe capital 1 (randamente adunate). Întoarce DataFrame: brut, cost, finantare, net, expunere, scurt, lung, rotatie, n."""
    if v.get('lung'): return _lung(F, de_la, pana)
    t0 = 0 if de_la is None else int(F.zile.searchsorted(de_la)); t1 = F.T if pana is None else int(F.zile.searchsorted(pana, side='right')); ps = np.zeros(F.N); pl = np.zeros(F.N); out = []; Det = np.zeros((F.T, F.N)) if detaliu else None; Poz = np.zeros((F.T, F.N)) if detaliu else None
    cl = F.cost_vechi if v['inst'] == 'VECHI' else F.cost
    for t in range(t0, t1):
        cost = rot = 0.0; ns, nl = ps.copy(), pl.copy(); mort = ~F.exista[t]; ns[mort] = 0; nl[mort] = 0
        if v['zilnic'] or F.zile[t].weekday() == zi_sapt:
            ts, tl = tinta(F, t, v, cap, smax); ts[mort] = 0; tl[mort] = 0; d = np.abs(ts - ns); sch = (d >= PRAG * np.abs(ts)) | (ts == 0); ns[sch] = ts[sch]
            d = np.abs(tl - nl); sch = (d >= (PRAG if v['inst'].startswith('VECHI') else PRAGH) * tl) | (tl == 0); nl[sch] = tl[sch]
        ns = np.where(ns < -TAIE * cap, -cap, ns)
        ds, dl = np.abs(ns - ps), np.abs(nl - pl); cost = float(ds @ F.cost[t] + dl @ cl[t]); rot = float(ds.sum() + dl.sum()); ps, pl = ns, nl
        gs, gl = ps * F.R[t], pl * F.R[t]; fs, fl = float(-ps @ F.Fshort[t]), float(-pl @ F.Flong[t])
        out.append((gs.sum() + gl.sum(), cost, fs + fl, np.abs(ps).sum() + pl.sum(), gs.sum(), gl.sum(), rot, int((ps < 0).sum()), fs, float(ds @ F.cost[t])))
        if detaliu: Det[t] = gs - ds * F.cost[t] - ps * F.Fshort[t]; Poz[t] = ps
        ps = ps * (1 + F.R[t]); pl = pl * (1 + F.R[t])
    d = pd.DataFrame(out, index=F.zile[t0:t1], columns=['brut', 'cost', 'finantare', 'expunere', 'scurt', 'lung', 'rotatie', 'n', 'fin_scurt', 'cost_scurt']); d['net'] = d.brut - d.cost + d.finantare
    return (d, Det, Poz) if detaliu else d

def _lung(F, de_la, pana):
    """LONG 5 zile după prima zi a contractului, pentru monede tranzacționate în altă parte de cel puțin 7 zile."""
    t0 = 0 if de_la is None else int(F.zile.searchsorted(de_la)); t1 = F.T if pana is None else int(F.zile.searchsorted(pana, side='right')); be, _, _ = F.beta('BTC+ETH'); p = np.zeros(F.N); h = np.zeros(F.N); out = []
    ev = {}
    for i in range(F.N):
        f = F.prima[i]
        if f + 1 < F.T and f > 0 and F.nastere[i] <= f - 7 and i not in (F.b, F.e): ev.setdefault(f + 1, []).append(i)      # f>0: prima zi a platformei nu e eveniment
    iese = {}
    for t in range(t0, t1):
        np_, nh = p.copy(), h.copy(); m = ~F.exista[t]; np_[m] = 0
        for i in iese.pop(t, []): np_[i] = 0
        for i in ev.get(t, []):
            if F.exista[t, i] and np_.sum() + CAP <= SMAX + 1e-9: np_[i] = CAP; iese.setdefault(t + 5, []).append(i)
        th = np.zeros(F.N); x = float(np_ @ np.nan_to_num(be[t])); th[[F.b, F.e]] = -x / 2; d = np.abs(th - nh); sch = (d >= PRAGH * np.abs(th)) | (th == 0); nh[sch] = th[sch]
        dp, dh = np.abs(np_ - p), np.abs(nh - h); cost = float(dp @ F.cost[t] + dh @ F.cost[t]); p, h = np_, nh
        out.append(((p + h) @ F.R[t], cost, float(-p @ F.Flong[t] - h @ F.Fshort[t]), np.abs(p).sum() + np.abs(h).sum(), h @ F.R[t], p @ F.R[t], float(dp.sum() + dh.sum()), int((p > 0).sum()), float(-h @ F.Fshort[t]), float(dh @ F.cost[t])))
        p = p * (1 + F.R[t]); h = h * (1 + F.R[t])
    d = pd.DataFrame(out, index=F.zile[t0:t1], columns=['brut', 'cost', 'finantare', 'expunere', 'scurt', 'lung', 'rotatie', 'n', 'fin_scurt', 'cost_scurt']); d['net'] = d.brut - d.cost + d.finantare; return d
def lipeste(b, k): return pd.concat([b[:KR0 - pd.Timedelta(days=1)], k[KR0:]])
