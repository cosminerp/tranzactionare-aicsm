"""Încărcare proprie, numai din fișierele brute (fără comun.py), pentru reproducerea independentă. Pe bucăți: kraken | binance | finantare | kfin | spread"""
import gzip, json, csv, os, sys, time
import numpy as np, pandas as pd
D = '/home/claude/orch/date/'; L = '/home/claude/orch/s_judecator/lucru/'
TAIERE = pd.Timestamp('2026-12-24')
def lung(f, camp):
    t = pd.read_csv(D + f, usecols=['simbol', 'ts'] + camp, dtype={'simbol': 'category'}); t = t[t.ts < TAIERE.value // 10**6 if TAIERE.unit == 'ns' else t.ts < int(TAIERE.timestamp() * 1000)]; return t
def piv(t, c):
    S = t.simbol.cat.remove_unused_categories() if hasattr(t.simbol, 'cat') else t.simbol.astype('category'); u, ti = np.unique(t.ts.to_numpy(), return_inverse=True)
    m = np.full((len(u), len(S.cat.categories)), np.nan); m[ti, S.cat.codes.to_numpy()] = t[c].to_numpy(); return pd.DataFrame(m, index=pd.to_datetime(u, unit='ms').as_unit('ns'), columns=list(S.cat.categories))
def kraken():
    k = lung('kraken_zilnic.csv.gz', ['o', 'h', 'l', 'c', 'vol']); q = lung('kraken_scoase_zilnic.csv.gz', ['o', 'h', 'l', 'c', 'vol'])
    k['simbol'] = k.simbol.astype(str); q['simbol'] = q.simbol.astype(str); vii = set(k.simbol); q = q[~q.simbol.isin(vii)].copy()
    sc = {r[0]: r[1] for r in csv.reader(open(D + 'kraken_scoase.csv')) if len(r) > 1 and r[0].startswith('PF_')}
    print('kraken vii', len(vii), '| scoase cu date', q.simbol.nunique(), '| in lista de scoateri', len(sc), '| scoase fara date', len(set(sc) - set(q.simbol) - vii))
    q['scos'] = pd.to_datetime(q.simbol.map(sc)).map(lambda x: x.timestamp() * 1000 if pd.notna(x) else np.inf); uv = q[q.vol > 0].groupby('simbol').ts.max(); q['uv'] = q.simbol.map(uv)
    q = q[(q.ts <= q.uv) & (q.ts <= q.scos)]; a = pd.concat([k, q[k.columns]]); a['simbol'] = a.simbol.astype('category')
    o = {'k_' + c: piv(a, c) for c in ['o', 'h', 'l', 'c', 'vol']}; o['scoase'] = sc; o['vii'] = sorted(vii); return o
def binance():
    b = lung('binance_perp_zilnic.csv.gz', ['o', 'c', 'vol_usd']); return {'b_' + c: piv(b, c) for c in ['o', 'c', 'vol_usd']}
def finantare():
    f = lung('binance_finantare.csv.gz', ['rata']); f['min'] = np.rint(f.ts / 60000).astype('int64'); return {'f': f[['simbol', 'min', 'rata']].reset_index(drop=True)}
def kfin():
    k = pd.read_csv(D + 'kraken_finantare.csv.gz', usecols=['simbol', 'ts', 'rata_relativa'], dtype={'simbol': 'category', 'ts': 'str'}); u, i = np.unique(k.ts.to_numpy().astype('U20'), return_inverse=True); T = pd.to_datetime(u).tz_localize(None); k['ora'] = T.values[i]; k = k[k.ora < TAIERE]
    k['zi'] = k.ora.dt.floor('D'); g = k.groupby(['zi', 'simbol'], observed=True).rata_relativa; return {'kf_suma': g.sum().unstack(), 'kf_ore': g.count().unstack()}
def spread():
    B, A = {}, {}
    n = lambda x: float(x) if x not in (None, '') else np.nan
    for l in gzip.open(D + 'analitice/spreads_86400.jsonl.gz', 'rt'):
        q = json.loads(l); b = {}; a = {}
        for T, V in zip(q['T'], q['V']):
            vb = V['bid'].get('best_price') or V['bid'].get('bestPrice'); va = V['ask'].get('best_price') or V['ask'].get('bestPrice')
            for t, x, y in zip(T, vb, va): b[t] = n(x); a[t] = n(y)
        B[q['s']] = b; A[q['s']] = a
    b = pd.DataFrame(B); a = pd.DataFrame(A); b.index = pd.to_datetime(b.index, unit='s'); a.index = pd.to_datetime(a.index, unit='s')
    q = pd.read_csv(D + 'kraken_scoase_spread.csv.gz'); q['zi'] = pd.to_datetime(q.ts, unit='s'); qb = q.pivot(index='zi', columns='simbol', values='bid'); qa = q.pivot(index='zi', columns='simbol', values='ask'); nou = [s for s in qb if s not in b]
    b = pd.concat([b, qb[nou]], axis=1).sort_index(); a = pd.concat([a, qa[nou]], axis=1).sort_index(); return {'bid': b[b.index < TAIERE], 'ask': a[a.index < TAIERE]}
if __name__ == '__main__':
    for p in sys.argv[1:]:
        t0 = time.time(); o = globals()[p](); pd.to_pickle(o, L + p + '.pkl'); print(p, round(time.time() - t0, 1), 's', {k: v.shape for k, v in o.items() if hasattr(v, 'shape')})
