"""Modelul orar (HA/HB/HC) fata de vocea 'ansamblu' din aplicatie, pe aceleasi momente si piete (volum >= 250.000 USD). Protocol: P3_orar_secundar.fata_de_actual"""
import json, sqlite3, numpy as np, pandas as pd
from studiu_zilnic import nw_t
z = np.load('../lucru/scor_orar.npz'); t0 = pd.Timestamp('2026-12-06').value // 10**6; k = z['ts'] >= t0; sim = [s[:-4] for s in z['simbol']]
T = {a: pd.DataFrame(z[a][k], z['ts'][k], sim).stack() for a in 'ABC'}
c = sqlite3.connect('file:/home/claude/orch/date/extras.db?mode=ro&immutable=1', uri=True)
p = pd.read_sql("SELECT ts, symbol, voice, signal, realized FROM predictions WHERE voice IN ('ansamblu','trend') AND realized != 0 AND ts < 1798038000000 ORDER BY id", c).drop_duplicates(['ts', 'symbol', 'voice'])
p = p.pivot(index=['ts', 'symbol'], columns='voice', values='signal').join(p.drop_duplicates(['ts', 'symbol']).set_index(['ts', 'symbol']).realized).reset_index(); p['s'] = p.symbol.str.split('/').str[0].replace({'XBT': 'BTC', 'XDG': 'DOGE'})
i = pd.MultiIndex.from_arrays([p.ts, p.s])
for a in 'ABC': p['H' + a] = T[a].reindex(i).to_numpy()
p = p.dropna(); col = ['ansamblu', 'trend', 'HA', 'HB', 'HC']; o = []
for t, g in p.groupby('ts'):
    if len(g) < 20: continue
    r = g[col + ['realized']].rank(); o.append([t, len(g)] + [r[a].corr(r.realized) if g[a].nunique() > 1 else np.nan for a in col])
o = pd.DataFrame(o, columns=['ts', 'n'] + col); d = o.groupby(o.ts // 86_400_000)[col].mean(); f = lambda x: [round(float(x.mean()), 4), round(nw_t(x.dropna(), 3), 2)]
R = dict(momente=len(o), zile=len(d), piete=round(float(o.n.mean()), 1), ic={a: f(d[a]) for a in col}, diferente={f'{a}-ansamblu': f(d[a] - d.ansamblu) for a in ('HA', 'HB', 'HC')}); print(json.dumps(R)); json.dump(R, open('../lucru/comparatie_actual.json', 'w'))
