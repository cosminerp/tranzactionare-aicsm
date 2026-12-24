"""Datele perechilor neutre: spot xStock (Kraken) + perpetuul aceleiași acțiuni, aliniate zi și oră, cu finanțarea orară reală. Nimic de la 24.12.2026 încolo (din ticker se folosește numai spreadul)."""
from baza import *
PERECHI = {'PF_AAPLXUSD': 'AAPLxUSD', 'PF_AMDUSD': 'AMDxUSD', 'PF_AMZNXUSD': 'AMZNxUSD', 'PF_ANTXUSD': 'ANTxUSD', 'PF_COINXUSD': 'COINxUSD', 'PF_CRCLXUSD': 'CRCLxUSD', 'PF_EWYUSD': 'EWYxUSD', 'PF_GLDXUSD': 'GLDxUSD', 'PF_GOOGLXUSD': 'GOOGLxUSD', 'PF_HOODXUSD': 'HOODxUSD', 'PF_INTCUSD': 'INTCxUSD', 'PF_METAXUSD': 'METAxUSD', 'PF_MRVLUSD': 'MRVLxUSD', 'PF_MSTRXUSD': 'MSTRxUSD', 'PF_MUUSD': 'MUxUSD', 'PF_NBISUSD': 'NBISxUSD', 'PF_NVDAXUSD': 'NVDAxUSD', 'PF_PLTRUSD': 'PLTRxUSD', 'PF_QQQXUSD': 'QQQxUSD', 'PF_SKHYUSD': 'SKHYxUSD', 'PF_SNDKUSD': 'SNDKxUSD', 'PF_SOXLUSD': 'SOXLxUSD', 'PF_SPCXXUSD': 'SPCXxUSD', 'PF_SPYXUSD': 'SPYxUSD', 'PF_TSLAXUSD': 'TSLAxUSD'}
VECHI13 = ['PF_AAPLXUSD', 'PF_AMZNXUSD', 'PF_COINXUSD', 'PF_CRCLXUSD', 'PF_GOOGLXUSD', 'PF_HOODXUSD', 'PF_METAXUSD', 'PF_MSTRXUSD', 'PF_NVDAXUSD', 'PF_QQQXUSD', 'PF_SPCXXUSD', 'PF_SPYXUSD', 'PF_TSLAXUSD']
def spread_spot():
    t = json.load(open(D + 'xstocks_ticker.json'))['ticker']; return {pf: (float(t[s]['a'][0]) - float(t[s]['b'][0])) / (float(t[s]['a'][0]) + float(t[s]['b'][0])) * 2e4 for pf, s in PERECHI.items()}
def _spot(f):
    z = pd.read_csv(D + f); z['t'] = pd.to_datetime(z.ts, unit='s'); z = z[(z.t < TAIERE) & z.simbol.isin(PERECHI.values())]; inv = {v: k for k, v in PERECHI.items()}; z['pf'] = z.simbol.map(inv); return {c: z.pivot(index='t', columns='pf', values=c) for c in ('o', 'h', 'l', 'c', 'vol', 'n')}
def _finantare():
    f = L + 'fabs.pkl'
    if not os.path.exists(f):
        t = pd.read_csv(D + 'kraken_finantare.csv.gz', dtype={'simbol': 'category'}); t = t[t.simbol.isin(PERECHI)]; t['ts'] = pd.to_datetime(t.ts, utc=True).dt.tz_localize(None); t = t[t.ts < TAIERE]; t['simbol'] = t.simbol.astype(str); pd.to_pickle({k: t.pivot(index='ts', columns='simbol', values=k) for k in ('rata', 'rata_relativa')}, f)
    return pd.read_pickle(f)
def zilnic():
    S = _spot('xstocks_zilnic.csv.gz'); K = kraken_zilnic(['o', 'h', 'l', 'c', 'vol'], numai_monede=False, complet=False); F = _finantare(); z = pd.date_range(F['rata'].index[0].ceil('D'), TAIERE - pd.Timedelta(days=1)); C = list(PERECHI); r = lambda x: x.reindex(index=z, columns=C).astype('float64')
    d = F['rata'].resample('D').sum(min_count=20); rr = F['rata_relativa'].resample('D').sum(min_count=20)
    return {'z': z, 'so': r(S['o']), 'sc': r(S['c']), 'sh': r(S['h']), 'sl': r(S['l']), 'sn': r(S['n']), 'sv': r(S['vol'] * S['c']), 'po': r(K['o']), 'pc': r(K['c']), 'ph': r(K['h']), 'pl': r(K['l']), 'pv': r(K['vol'] * K['c']), 'fa': r(d), 'fr': r(rr)}
def orar():
    S = _spot('xstocks_orar.csv.gz'); H = panou('kraken_orar.csv.gz', ['o', 'h', 'l', 'c', 'vol']); F = _finantare(); z = S['c'].index; C = list(PERECHI); r = lambda x: x.reindex(index=z, columns=C).astype('float64')
    return {'z': z, 'sc': r(S['c']), 'so': r(S['o']), 'sn': r(S['n']), 'pc': r(H['c']), 'po': r(H['o']), 'ph': r(H['h']), 'pvol': r(H['vol']), 'fa': r(F['rata'])}
def costuri_perechi(fel='imediat', mult=1.0):
    """(cost pe latura spot, cost pe latura perpetuu), fracții din valoare."""
    sp = spread_spot(); pi = json.load(open(D + 'cost_kraken.json'))['piete']; o = {}
    for pf in PERECHI:
        q = (pi.get(pf) or {}).get('spread_pb') or 20.; o[pf] = ((8 + mult * sp[pf] / 2) / 1e4, (5 + mult * q / 2 + 1) / 1e4) if fel == 'imediat' else (2 / 1e4, cost_latura(pf, fel='asteptare') / 1e4)
    return o
