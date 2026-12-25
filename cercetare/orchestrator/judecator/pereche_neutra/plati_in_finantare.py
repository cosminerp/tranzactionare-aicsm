"""Q2. Este dividendul deja în istoricul de finanțare Kraken? Pentru fiecare data ex: suma ratelor absolute (USD pe unitate) în +-48 h, minus obișnuitul (mediana pe 14 zile din jur), ora cu rata cea mai negativă, și cât înseamnă din D. Martor: zile la întâmplare."""
import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare/pereche_neutra'); from dividende import *
PF = {'AAPL': 'PF_AAPLXUSD', 'AMD': 'PF_AMDUSD', 'EWY': 'PF_EWYUSD', 'GOOGL': 'PF_GOOGLXUSD', 'META': 'PF_METAXUSD', 'MRVL': 'PF_MRVLUSD', 'MU': 'PF_MUUSD', 'NVDA': 'PF_NVDAXUSD', 'QQQ': 'PF_QQQXUSD', 'SOXL': 'PF_SOXLUSD', 'SPY': 'PF_SPYXUSD', '000660.KS': 'PF_SKHYUSD'}
def finantare():
    f = LP + 'fin.pkl'
    try: return pd.read_pickle(f)
    except Exception: pass
    t = pd.concat([x[x.simbol.isin(TOATE)] for x in pd.read_csv(D + 'kraken_finantare.csv.gz', dtype={'simbol': str}, chunksize=500_000)]); t['ts'] = pd.to_datetime(t.ts, utc=True).dt.tz_localize(None); t = t[t.ts < TAIERE]; R = {k: t.pivot_table(index='ts', columns='simbol', values=k, aggfunc='last') for k in ('rata', 'rata_relativa')}; pd.to_pickle(R, f); return R
TOATE = ['PF_AAPLXUSD', 'PF_AMDUSD', 'PF_AMZNXUSD', 'PF_ANTXUSD', 'PF_COINXUSD', 'PF_CRCLXUSD', 'PF_EWYUSD', 'PF_GLDXUSD', 'PF_GOOGLXUSD', 'PF_HOODXUSD', 'PF_INTCUSD', 'PF_METAXUSD', 'PF_MRVLUSD', 'PF_MSTRXUSD', 'PF_MUUSD', 'PF_NBISUSD', 'PF_NVDAXUSD', 'PF_PLTRUSD', 'PF_QQQXUSD', 'PF_SKHYUSD', 'PF_SNDKUSD', 'PF_SOXLUSD', 'PF_SPCXXUSD', 'PF_SPYXUSD', 'PF_TSLAXUSD']
def abatere(a, z, h=48):
    """(suma în +-h minus obișnuitul, ora cea mai negativă, valoarea ei, ora cea mai pozitivă, valoarea ei, ore)"""
    w = a[z - pd.Timedelta(hours=h):z + pd.Timedelta(hours=h + 24)].dropna(); b = a[z - pd.Timedelta(days=7):z + pd.Timedelta(days=8)].dropna()
    if len(w) < 40 or len(b) < 100: return None
    m = b.median(); return float((w - m).sum()), w.idxmin(), float(w.min()), w.idxmax(), float(w.max()), len(w), float(m), float((b - m).abs().median())
if __name__ == '__main__':
    F = finantare(); a, rr = F['rata'], F['rata_relativa']; print('ore', a.index[0], a.index[-1], 'prima ora pe piata', {k[3:-3]: str(a[k].first_valid_index())[:10] for k in a}); dv = pd.read_csv(LP + 'dividende.csv', parse_dates=['ex']); O = []
    for _, e in dv.iterrows():
        p = PF.get(e.actiune)
        if p is None or p not in a: continue
        x = abatere(a[p], e.ex)
        if x is None: continue
        O.append(dict(pf=p, ex=str(e.ex.date()), D=round(e.D, 4), pb=round(e.pb, 1), suma_minus_obisnuit=round(x[0], 4), parte_din_D=round(x[0] / e.D, 2), ora_min=str(x[1]), rata_min=round(x[2], 5), min_din_D=round(x[2] / e.D, 2), ora_max=str(x[3]), rata_max=round(x[4], 5), obisnuit_pe_ora=round(x[6], 5)))
    T = pd.DataFrame(O); print(T.to_string()); T.to_csv(LP + 'plati.csv', index=False)
    g = np.random.default_rng(5); M = []                                     # martor
    for _, e in dv.iterrows():
        p = PF.get(e.actiune)
        if p is None or p not in a: continue
        s = a[p].dropna()
        if len(s) < 1000: continue
        for z in g.choice(s.index[400:-400].normalize().unique(), 20):
            z = pd.Timestamp(z)
            if min(abs((z - q).days) for q in dv.ex[dv.actiune == e.actiune]) < 5: continue
            x = abatere(s, z)
            if x: M.append(x[0] / e.D)
    M = np.array(M); print('martor, parte din D: mediana %.2f, p5 %.2f, p95 %.2f, n %d' % (np.median(M), *np.percentile(M, [5, 95]), len(M))); print('cea mai negativa ora pe toata istoria, relativ:', rr.min().sort_values().head(8).round(5).to_dict()); print(rr.idxmin()[rr.min().sort_values().index[:8]].to_dict())
