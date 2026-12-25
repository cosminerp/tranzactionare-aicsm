"""D. Votul orar muta intrarea cu cel mult 6 ore: castig de pret pe latura (protocol.json, partea D).   greu python3 -W ignore ora.py"""
import json, sqlite3; import numpy as np, pandas as pd, sys; sys.path.insert(0, '<lucru>/comun'); import comun as C
c = sqlite3.connect('file:<lucru>/date/extras.db?mode=ro&immutable=1', uri=True); t = pd.read_sql("select ts, symbol, signal, price from predictions where voice='ansamblu'", c); t = t.drop_duplicates(['ts', 'symbol'], keep='last'); s = t.pivot(index='ts', columns='symbol', values='signal'); p = t.pivot(index='ts', columns='symbol', values='price'); ix = np.arange(s.index[0], s.index[-1] + 1, 3_600_000); s, p = s.reindex(ix), p.reindex(ix); S, P = s.to_numpy(float), p.to_numpy(float); n, m = S.shape; W = 6; R = {}
print('ore', n, 'piete', m, 'ore fara vot', int(np.isnan(S).all(1).sum()))
def proba(lista, nume):
    rez, amanat, asteptare, zi = [], [], [], []
    for q in (1, -1):
        for d in range(n - W):
            a = S[d]; ok = np.isfinite(a) & np.isfinite(P[d]) & lista; con = ok & (q * a < 0); k = np.full(m, 0); g = np.zeros(m); activ = con.copy()
            for h in range(1, W + 1):
                gata = activ & np.isfinite(S[d + h]) & np.isfinite(P[d + h]) & ((q * S[d + h] >= 0) | (h == W)); k[gata] = h; g[gata] = q * (P[d][gata] - P[d + h][gata]) / P[d][gata]; activ &= ~gata
            ok &= ~activ; con &= ~activ; rez.append(g[ok]); amanat.append(con[ok]); asteptare.append(k[ok]); zi.append(np.full(ok.sum(), ix[d] // 86_400_000))
    g, a, k, z = map(np.concatenate, (rez, amanat, asteptare, zi)); pe = pd.Series(1e4 * g).groupby(z).mean(); x = dict(n=len(g), amanate_pct=round(100 * float(a.mean()), 1), ore_asteptare=round(float(k[a].mean()), 1), castig_pb_pe_latura=round(1e4 * float(g.mean()), 2), castig_pb_la_cele_amanate=round(1e4 * float(g[a].mean()), 2), t_pe_zile=round(float(pe.mean() / pe.std() * len(pe) ** .5), 2), zile=len(pe), zile_plus_pct=round(100 * float((pe > 0).mean())), abatere_pb=round(1e4 * float(g[a].std()))); R[nume] = x; print(nume, x)
pf = {x: C._DUPA.get(C.moneda(x.split('/')[0])) for x in s.columns}; vol = np.array([(C._C.get(pf[x]) or {}).get('volum_median_30z_usd', 0) for x in s.columns], float); proba(np.ones(m, bool), 'toate pietele'); proba(vol >= 1e6, 'piete cu volum peste 1 milion USD'); proba(np.isin(s.columns, ['BTC/USD:USD', 'ETH/USD:USD']), 'BTC si ETH')
json.dump(R, open('<lucru>/s_convingere/lucru/ora.json', 'w'), indent=1, ensure_ascii=False)
