"""Construiește perechile din protocol pe o grilă oarecare: semnalul x, picioarele, readucerile. Aceleași funcții pentru orar, 5 minute, DEV și TEST."""
from baza import *
from motor import *
ORE = 3600
FAM = [('1_aur', 'XAU', 'XAUT'), ('1_aur', 'XAU', 'PAXG'), ('1_aur', 'XAUT', 'PAXG'), ('2_aur_fond', 'GLDX', 'XAU'), ('3_nasdaq', 'US100', 'QQQX'), ('4_sox', 'SOXL', 'SOXS'), ('5_coreea', 'EWY', 'SAMSUNG+SKHY'), ('6_petrol', 'WTIOIL', 'BRENTOIL'), ('7_mstr', 'MSTRX', 'XBT'), ('8_coin', 'COINX', 'XBT')]
GEMENI = ('1_aur', '2_aur_fond', '3_nasdaq', '4_sox')
SARB_SUA = {pd.Timestamp(x) for x in ('2025-11-27', '2025-12-25', '2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03', '2026-05-25', '2026-06-19', '2026-07-03', '2026-09-07', '2026-11-26', '2026-12-25')}
SCURTE = {pd.Timestamp(x) for x in ('2025-11-28', '2025-12-24', '2026-11-27', '2026-12-24')}
def inchideri_sua(a, b):
    """Orele oficiale de închidere ale bursei SUA (UTC, naive) între a și b: 16:00 New York, 13:00 în zilele scurte."""
    z = pd.date_range(a.floor('D') - pd.Timedelta(days=1), b.floor('D') + pd.Timedelta(days=1), freq='D'); z = [d for d in z if d.weekday() < 5 and d not in SARB_SUA]
    l = [(d + pd.Timedelta(hours=13 if d in SCURTE else 16)).tz_localize('America/New_York').tz_convert('UTC').tz_localize(None) for d in z]; return [q for q in l if a <= q <= b]
def finantari(simb, t):
    F = finantare(simb); of = (F.index - pd.Timestamp(0)).total_seconds().to_numpy().astype('int64'); o = {}
    for s in simb: o[s] = finantare_la(t, of, F[PF(s)].to_numpy()) if PF(s) in F else (np.zeros(len(t)), np.zeros(len(t)))
    return o
def vol_ora(p, t):
    """Volatilitatea pe oră (pb) din prețul p pe grilă, medie pe toată seria (folosită numai în formula costului)."""
    s = pd.Series(np.log(p), index=pd.to_datetime(t, unit='s')).resample('h').last().dropna().diff(); s = s.clip(*s.quantile([.005, .995])) if len(s) > 50 else s; return float(1e4 * s.std())
def sox_x(t, L, S):
    """Depărtarea oglinzii, adunată zi cu zi. L, S = prețurile celor două pe grilă (NaN permis). Întoarce x, L/L0, S/S0, indicii readucerilor. Baza se ia la ultimul preț cunoscut la închiderea oficială."""
    ix = pd.to_datetime(t, unit='s'); R = inchideri_sua(ix[0], ix[-1]); r = np.searchsorted(t, [(q - pd.Timestamp(0)).total_seconds() for q in R], 'left'); r = np.unique(r[(r > 0) & (r < len(t))]); l = pd.Series(L).ffill().to_numpy(); s = pd.Series(S).ffill().to_numpy(); n = len(t); x = np.full(n, np.nan); u = np.full(n, np.nan); w = np.full(n, np.nan); b0 = int(np.argmax(np.isfinite(l) & np.isfinite(s))); baza = 0.; cap = list(r[r > b0]) + [n]; a = b0
    for z in cap:
        u[a:z] = l[a:z] / l[a]; w[a:z] = s[a:z] / s[a]; x[a:z] = baza + u[a:z] + w[a:z] - 2
        if z < n: baza = baza + l[z] / l[a] + s[z] / s[a] - 2
        a = z
    x = np.where(np.isfinite(L) & np.isfinite(S), x, np.nan); return x, u, w, r[r > b0]
def beta_zilnic(t, y, X, zile=20, minim=10):
    """Regresie pe randamente orare (fără termen liber), ultimele `zile`, refăcută la 00:00 UTC numai din trecut. y, X = ln preț pe grilă. Întoarce tablou n × coloane."""
    ix = pd.to_datetime(t, unit='s'); H = pd.DataFrame(np.column_stack([y] + list(X)), index=ix).resample('h').last(); d = H.diff().dropna(); o = np.full((len(t), len(X)), np.nan); zi = ix.floor('D')
    for q in pd.unique(zi):
        w = d[(d.index < q) & (d.index >= q - pd.Timedelta(days=zile))]
        if len(w) < minim * 24 * .5: continue
        a = w.iloc[:, 1:].to_numpy(); b = w.iloc[:, 0].to_numpy(); lim = 5 * np.median(np.abs(b)) * 1.4826 + 1e-9; ok = np.abs(b) < max(lim, .02); a, b = a[ok], b[ok]; o[np.asarray(zi == q)] = np.linalg.lstsq(a, b, rcond=None)[0]
    return o
def construieste(fam, a, b, t, P, B, pas_s):
    """t = grila (s). P[s] = prețul semnalului (marcaj) pe grilă; B[s] = (bid, ask) pe grilă. Întoarce (x, picioare, readuceri)."""
    if fam == '5_coreea':
        S = ['EWY', 'SAMSUNG', 'SKHY']; F = finantari(S, t); lp = {s: np.log(P[s]) for s in S}; be = beta_zilnic(t, lp['EWY'], [lp['SAMSUNG'], lp['SKHY']]); r = np.column_stack([lp['SAMSUNG'], lp['SKHY']])
        # x = reziduul adunat: d ln EWY − beta·d ln coș, cu beta zilei (nu sare când se schimbă beta)
        dx = np.diff(lp['EWY'], prepend=np.nan) - np.nansum(be * np.diff(r, axis=0, prepend=np.nan), axis=1); dx = np.where(np.isfinite(be).all(1) & np.isfinite(dx), dx, np.nan); x = np.where(np.isfinite(dx), np.nancumsum(dx), np.nan); w = [1., -be[:, 0], -be[:, 1]]; rd = None
    elif fam == '4_sox':
        S = [a, b]; F = finantari(S, t); x, u, w_, rd = sox_x(t, P[a], P[b]); w = [np.nan_to_num(u, nan=1.), np.nan_to_num(w_, nan=1.)]; return x, [Picior(s, *B[s], *F[s], w[i], vol_ora(P[s], t), pas_s) for i, s in enumerate(S)], rd
    else:
        S = [a, b]; F = finantari(S, t); lp = {s: np.log(P[s]) for s in S}; rd = None
        if fam in ('7_mstr', '8_coin'):
            be = beta_zilnic(t, lp[a], [lp[b]])[:, 0]; dx = np.diff(lp[a], prepend=np.nan) - be * np.diff(lp[b], prepend=np.nan); x = np.where(np.isfinite(dx), np.nancumsum(dx), np.nan); w = [1., -be]
        else: x = lp[a] - lp[b]; w = [1., -1.]
    return x, [Picior(s, *B[s], *F[s], w[i], vol_ora(P[s], t), pas_s) for i, s in enumerate(S)], rd
