"""Q3. Sunt prețurile spot (și cele ale perpetuului) ajustate cu dividendele? Raportul token / acțiune reală (Yahoo, neajustat, bare orare cu ore extinse) la aceeași clipă, înainte și după fiecare dată ex.
Panta = schimbarea raportului împărțită la D/P: 0 = neajustat, scade la fel ca acțiunea; 0,7-1 = dividendul e deja în preț."""
import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare/pereche_neutra'); from dividende import *; from plati_in_finantare import TOATE
SP = {'PF_' + a + 'USD': b for a, b in {'AAPLX': 'AAPLxUSD', 'AMD': 'AMDxUSD', 'AMZNX': 'AMZNxUSD', 'ANTX': 'ANTxUSD', 'COINX': 'COINxUSD', 'CRCLX': 'CRCLxUSD', 'EWY': 'EWYxUSD', 'GLDX': 'GLDxUSD', 'GOOGLX': 'GOOGLxUSD', 'HOODX': 'HOODxUSD', 'INTC': 'INTCxUSD', 'METAX': 'METAxUSD', 'MRVL': 'MRVLxUSD', 'MSTRX': 'MSTRxUSD', 'MU': 'MUxUSD', 'NBIS': 'NBISxUSD', 'NVDAX': 'NVDAxUSD', 'PLTR': 'PLTRxUSD', 'QQQX': 'QQQxUSD', 'SKHY': 'SKHYxUSD', 'SNDK': 'SNDKxUSD', 'SOXL': 'SOXLxUSD', 'SPCXX': 'SPCXxUSD', 'SPYX': 'SPYxUSD', 'TSLAX': 'TSLAxUSD'}.items()}
baza = lambda p: SP[p].replace('xUSD', '')
def yahoo():
    f = LP + 'yh.pkl'
    try: return pd.read_pickle(f)
    except Exception: pass
    t = pd.read_csv(D + 'actiuni_orar_yahoo.csv.gz', usecols=['simbol', 'ts', 'o', 'c'], dtype={'simbol': str}); t = t[t.simbol.isin({baza(p) for p in TOATE}) & (t.ts >= 1764547200) & (t.ts < TAIERE.timestamp())]; t['t'] = pd.to_datetime(t.ts, unit='s'); R = {k: t.pivot_table(index='t', columns='simbol', values=k, aggfunc='last') for k in 'oc'}; pd.to_pickle(R, f); return R
def kraken():
    f = LP + 'kh.pkl'
    try: return pd.read_pickle(f)
    except Exception: pass
    L = []
    for x in pd.read_csv(D + 'kraken_orar.csv.gz', usecols=['simbol', 'ts', 'o', 'c', 'vol'], dtype={'simbol': str}, chunksize=1_000_000): L.append(x[x.simbol.isin(TOATE) & (x.ts >= 1764547200000) & (x.ts < TAIERE.timestamp() * 1000)])
    t = pd.concat(L); t['t'] = pd.to_datetime(t.ts, unit='ms'); R = {k: t.pivot_table(index='t', columns='simbol', values=k, aggfunc='last') for k in ('o', 'c', 'vol')}; pd.to_pickle(R, f); return R
def spot(fis):
    inv = {v: k for k, v in SP.items()}; t = pd.read_csv(D + fis); t = t[t.simbol.isin(inv)]; t['t'] = pd.to_datetime(t.ts, unit='s'); t = t[t.t < TAIERE]; t['pf'] = t.simbol.map(inv); return {k: t.pivot_table(index='t', columns='pf', values=k, aggfunc='last') for k in ('o', 'h', 'l', 'c', 'vwap', 'vol', 'n')}
if __name__ == '__main__':
    Y, K, S = yahoo(), kraken(), spot('xstocks_zilnic.csv.gz'); dv = pd.read_csv(LP + 'dividende.csv', parse_dates=['ex']); print('yahoo', Y['c'].shape, Y['c'].index[-1], 'kraken', K['c'].shape, 'spot', S['c'].shape, S['c'].index[0], S['c'].index[-1])
    yc = Y['c'].copy(); yc.index = yc.index.ceil('h') + pd.Timedelta(hours=0)                      # bara Yahoo începe la hh:30 sau hh:00: ultimul preț al barei e cunoscut la sfârșitul ei
    def raport_perp(p):
        b = baza(p); y = Y['c'][b].dropna(); k = K['c'][p].where(K['vol'][p] > 0); r = (k.reindex(y.index) / y).dropna() if (y.index.minute == 0).mean() > .5 else None
        if r is None or len(r) < 50: y2 = y.copy(); y2.index = y2.index.floor('h'); y2 = y2[~y2.index.duplicated(keep='last')]; r = (k.reindex(y2.index) / y2).dropna()
        return r
    def raport_spot(p):
        """închiderea zilnică a tokenului (00:00 UTC) / ultimul preț Yahoo din ultimele 3 ore ale zilei"""
        b = baza(p); y = Y['c'][b].dropna(); u = y[y.index.hour >= 20].groupby(y[y.index.hour >= 20].index.normalize()).last(); c = S['c'][p].where(S['n'][p] > 5) if p in S['c'] else pd.Series(dtype=float); return (c.reindex(u.index) / u).dropna()
    O = []
    for p in TOATE:
        b = baza(p)
        if b not in Y['c']: continue
        rs, rk = raport_spot(p), raport_perp(p); q = dv[(dv.actiune == b)]; f = 1 / 8 if p == 'PF_SNDKUSD' else 1
        for _, e in q.iterrows():
            z = e.ex; pret = lambda r, n: (r[(r.index >= z) & (r.index < z + pd.Timedelta(days=n))], r[(r.index >= z - pd.Timedelta(days=n)) & (r.index < z)]); (a1, a0), (k1, k0) = pret(rs, 14), pret(rk, 10)
            O.append(dict(pf=p, ex=str(z.date()), pb=round(e.pb, 1), spot_inainte=round(1e4 * (a0.median() - 1), 1) if len(a0) > 3 else None, spot_dupa=round(1e4 * (a1.median() - 1), 1) if len(a1) > 3 else None, n0=len(a0), n1=len(a1), perp_inainte=round(1e4 * (k0.median() - 1), 1) if len(k0) > 20 else None, perp_dupa=round(1e4 * (k1.median() - 1), 1) if len(k1) > 20 else None))
    T = pd.DataFrame(O); T['schimbare_spot'] = T.spot_dupa - T.spot_inainte; T['schimbare_perp'] = T.perp_dupa - T.perp_inainte; print(T[T.ex >= '2026-01-20'].to_string())
    for k in ('spot', 'perp'):
        x = T[(T.ex >= '2026-01-20')].dropna(subset=['schimbare_' + k]); x = x[x.pb < 500]; w = x.pb; print(k, 'panta pe toate evenimentele: %.2f' % float((x['schimbare_' + k] * w).sum() / (w * w).sum()), '| mediana schimbare / D/P: %.2f' % float((x['schimbare_' + k] / x.pb).median()), 'n', len(x))
    print('raportul spot pe luni (pb fata de 1):'); G = {}
    for p in TOATE:
        if baza(p) in Y['c']: r = raport_spot(p); G[p[3:-3]] = (1e4 * (r - 1)).groupby(r.index.strftime('%y-%m')).median().round(0)
    print(pd.DataFrame(G).T.to_string()); T.to_csv(LP + 'ajustari.csv', index=False)
