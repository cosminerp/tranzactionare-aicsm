"""Fotografia zilnică de la 00:00 UTC (bid/ask la toate piețele deodată): depărtări fără prețuri vechi, pe DEV."""
from baza import *
import gzip
def bbo_zilnic(simb, b=DEV_FIN):
    S = {PF(s): s for s in simb}; o = {}
    for l in gzip.open(D + 'analitice/spreads_86400.jsonl.gz', 'rt'):
        q = json.loads(l)
        if q['s'] not in S: continue
        R = [pd.DataFrame({'b': pd.to_numeric(pd.Series(V['bid'].get('best_price') or V['bid'].get('bestPrice')), errors='coerce').to_numpy(), 'a': pd.to_numeric(pd.Series(V['ask'].get('best_price') or V['ask'].get('bestPrice')), errors='coerce').to_numpy()}, index=pd.to_datetime(pd.Series(T), unit='s')) for T, V in zip(q['T'], q['V'])]
        x = pd.concat(R); x = x[~x.index.duplicated()].sort_index(); o[S[q['s']]] = x[x.index < b]
    return o
if __name__ == '__main__':
    P = [('XAU', 'XAUT'), ('XAU', 'PAXG'), ('XAUT', 'PAXG'), ('GLDX', 'XAUT'), ('GLDX', 'XAU'), ('US100', 'QQQX'), ('WTIOIL', 'BRENTOIL')]; B = bbo_zilnic({s for p in P for s in p})
    for a, b in P:
        x, y = B[a], B[b]; ix = x.dropna().index.intersection(y.dropna().index); x, y = x.loc[ix], y.loc[ix]; m = np.log((x.a + x.b) / (y.a + y.b)) * 1e4; r = m.rolling(7, min_periods=4).median().shift(1); d = (m - r).dropna(); c = 1e4 * ((x.a - x.b) / x.b + (y.a - y.b) / y.b) + 24
        dd = d.index; z = m.reindex(dd + pd.Timedelta(days=1)).to_numpy() - m.reindex(dd).to_numpy(); ok = np.isfinite(z); q = d.abs() > c.reindex(dd)
        print(f"{a}-{b}: {len(ix)} zile, abaterea de la mediana pe 7 zile: median {d.abs().median():.1f}, p90 {d.abs().quantile(.9):.1f}, max {d.abs().max():.0f} pb; cost dus-întors {c.median():.0f} pb; zile cu abaterea peste cost: {int(q.sum())} ({100 * q.mean():.0f}%); câte din ele se întorc a doua zi: {float((-np.sign(d) * z)[q & ok].mean()):+.1f} pb în medie; panta întoarcerii {np.polyfit(d[ok], z[ok], 1)[0]:+.2f}")
