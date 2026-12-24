"""Date pentru două burse: potrivirea numelor, spreaduri din instantaneu, costuri, panouri orare/zilnice Kraken + OKX Europe. Nimic de la 24.12.2026 încolo (din instantanee se folosesc numai spreadul și volumul)."""
from baza import *
Q = D + 'locuri/'; OK = D + 'okx/'
def _d(n): x = json.load(open(Q + n))['d']; return x.get('data', x.get('instruments', x.get('tickers', x))) if isinstance(x, dict) else x
XP = {a['ctValCcy']: a for a in _d('okx_eea_instr_FUTURES.json') if a.get('ruleType') == 'xperp'}
TO = {a['instId']: a for a in _d('okx_eea_tick_FUTURES.json')}; TK = {a['symbol']: a for a in _d('kraken_tick.json')}
def _sp(a, b): a, b = float(a or 0), float(b or 0); return (a - b) / (a + b) * 2e4 if a > 0 and b > 0 else np.nan
def baza_kraken(s):
    m = moneda(s)
    if m == 'ANTX': return 'ANTHROPIC'
    if m == 'OPENAIX': return 'OPENAI'
    return m[:-1] if m.endswith('X') and m[:-1] in XP and not e_moneda(s) else m
KR = {baza_kraken(s): s for s in TK if s.startswith('PF_')}; COM = sorted(set(KR) & set(XP))
SPO = {b: _sp(TO.get(a['instId'], {}).get('askPx'), TO.get(a['instId'], {}).get('bidPx')) for b, a in XP.items()}; SPK = {b: _sp(TK[s].get('ask'), TK[s].get('bid')) for b, s in KR.items()}
XS = json.load(open(D + 'xstocks_ticker.json'))['ticker']; SPS = {b: _sp(XS[b + 'xUSD']['a'][0], XS[b + 'xUSD']['b'][0]) for b in set(XP) | set(KR) if b + 'xUSD' in XS}
def cost_pf(sp, stres=1.): return stres * (5 + sp / 2 + 1) / 1e4                # o latură, perpetuu, ordin imediat (la fel pe Kraken și OKX: 0,05% comision)
def cost_spot(sp, stres=1.): return stres * (8 + sp / 2) / 1e4                   # o latură, spot xStock
def e_actiune(b): return XP.get(b, {}).get('instCategory') in ('3', '4') or (b in KR and not e_moneda(KR[b]))

# ---------- istoricul OKX ----------
INCEPUT = pd.Timestamp('2026-08-15'); DEV0, DEV1, INCH0, INCH1 = map(pd.Timestamp, ('2026-09-22', '2026-11-15', '2026-11-16', '2026-12-23'))
SPLITURI = {'SNDK': (8., pd.Timestamp('2026-11-20 13:00'), pd.Timestamp('2026-11-20 03:00'))}
def _citeste(f):
    t = pd.read_csv(f); c = {x.lower(): x for x in t.columns}; k = c.get('ts') or list(t.columns)[0]; t = t.rename(columns={k: 'ts'}); t['t'] = pd.to_datetime(t.ts.astype('int64'), unit='ms' if t.ts.iloc[0] > 1e11 else 's'); return t[t.t < TAIERE].drop_duplicates('t').set_index('t').sort_index()
def okx_finantare(b):
    """Finanțarea OKX pe zi UTC: suma ratelor REALIZATE plătite în (d 00:00, d+1 00:00]. Întoarce (sumă, număr de plăți)."""
    t = _citeste(OK + f'{b}_fin.csv.gz'); r = pd.to_numeric(t['realizat'], errors='coerce').dropna(); z = (r.index.round('min') - pd.Timedelta(minutes=1)).floor('D'); g = r.groupby(z); return g.sum(), g.count()
def okx_orar(b):
    t = _citeste(OK + f'{b}_ora.csv.gz'); return t[t.index >= INCEPUT]
def matrice(baze, redo=False):
    """Panouri orare (o, c, volum USD) și finanțare zilnică pentru ambele burse, coloane = baza. Cache în lucru3."""
    f = L.replace('lucru/', 'lucru3/') + 'matrice.pkl'
    if os.path.exists(f) and not redo: return pd.read_pickle(f)
    h = pd.date_range(INCEPUT, TAIERE - pd.Timedelta(hours=1), freq='h'); H = panou('kraken_orar.csv.gz', ['o', 'c', 'vol', 'h', 'l']); FK = _fin_kraken(); M = {}
    kr = [KR[b] for b in baze if b in KR]; ren = {KR[b]: b for b in baze if b in KR}; g = lambda x: x.reindex(index=h, columns=kr).astype('float64').rename(columns=ren).reindex(columns=baze)
    M['ko'], M['kc'], M['kh'], M['kl'] = g(H['o']), g(H['c']), g(H['h']), g(H['l']); M['kv'] = g(H['vol']) * M['kc']; M['fk'] = FK.reindex(columns=kr).rename(columns=ren).reindex(columns=baze)
    X = {k: {} for k in ('oo', 'oc', 'oh', 'ol', 'ov')}; F, N = {}, {}; lip = []
    for b in baze:
        if b not in XP or not os.path.exists(OK + f'{b}_ora.csv.gz') or not os.path.exists(OK + f'{b}_fin.csv.gz'): lip.append(b); continue
        t = okx_orar(b); c = {x.lower(): x for x in t.columns}; q = lambda n: pd.to_numeric(t[c[n]], errors='coerce'); X['oo'][b], X['oc'][b], X['oh'][b], X['ol'][b] = q('deschidere'), q('inchidere'), q('maxim'), q('minim')
        X['ov'][b] = q('usd'); F[b], N[b] = okx_finantare(b)
    for k, v in X.items(): M[k] = pd.DataFrame(v).reindex(index=h, columns=baze).astype('float64')
    for b, (k, tk, to) in SPLITURI.items():
        if b in baze:
            for x, tt in ((('ko', 'kc', 'kh', 'kl'), tk), (('oo', 'oc', 'oh', 'ol'), to)):
                for q_ in x: M[q_].loc[M[q_].index < tt, b] /= k          # split: unitățile vechi se aduc la cele noi, pe fiecare bursă la ora ei
    M['fo'] = pd.DataFrame(F).reindex(columns=baze); M['no'] = pd.DataFrame(N).reindex(columns=baze); M['lipsa'] = lip; pd.to_pickle(M, f); return M
def _fin_kraken():
    f = L.replace('lucru/', 'lucru3/') + 'fk_toate.pkl'
    if not os.path.exists(f):
        t = pd.read_csv(D + 'kraken_finantare.csv.gz', usecols=['simbol', 'ts', 'rata_relativa'], dtype={'simbol': 'category'}); t['ts'] = pd.to_datetime(t.ts, utc=True).dt.tz_localize(None); t = t[(t.ts < TAIERE) & (t.ts >= INCEPUT - pd.Timedelta(days=60))]; p = t.pivot(index='ts', columns='simbol', values='rata_relativa'); p.columns = [str(x) for x in p.columns]; pd.to_pickle(p.resample('D').sum(min_count=20), f)
    return pd.read_pickle(f)
