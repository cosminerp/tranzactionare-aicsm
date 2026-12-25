"""Dividendele din fișierul public Yahoo zilnic: factorul adj/c se schimbă numai la data ex; D = c(ieri) x (1 - factor(ieri)/factor(azi)). Împărțirile sunt deja în c."""
import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare'); import numpy as np, pandas as pd, json
D = '/home/claude/orch/date/'; LP = '/home/claude/orch/s_judecator/lucru/pereche/'; TAIERE = pd.Timestamp('2026-12-24')
def lung():
    t = pd.read_csv(D + 'traditional_lung.csv.gz'); t['zi'] = pd.to_datetime(t.ts, unit='s', utc=True).dt.tz_convert('America/New_York').dt.tz_localize(None).dt.normalize(); t = t[t.zi < TAIERE]; return t
def dividende(t, de_la='2025-12-01'):
    O = []
    for s, x in t.groupby('simbol'):
        x = x.dropna(subset=['c', 'adj']).drop_duplicates('zi').set_index('zi').sort_index(); f = x.adj / x.c; r = f / f.shift(1); d = x.c.shift(1) * (1 - 1 / r); k = (r - 1).abs() > 2e-5
        for z in x.index[k & (x.index >= de_la)]: O.append((s, z, float(d[z]), float(x.c.shift(1)[z]), float(1e4 * d[z] / x.c.shift(1)[z])))
    return pd.DataFrame(O, columns=['actiune', 'ex', 'D', 'pret_ieri', 'pb'])
if __name__ == '__main__':
    t = lung(); A = {'AAPL', 'AMD', 'AMZN', 'COIN', 'CRCL', 'EWY', 'GLD', 'GOOGL', 'HOOD', 'INTC', 'META', 'MRVL', 'MSTR', 'MU', 'NBIS', 'NVDA', 'PLTR', 'QQQ', 'SNDK', 'SOXL', 'SPCX', 'SPY', 'TSLA', '000660.KS'}; x = dividende(t[t.simbol.isin(A)]); print('actiuni in fisier', sorted(A & set(t.simbol)), 'lipsesc', sorted(A - set(t.simbol)), 'ultima zi', t.zi.max().date()); print(x.round(4).to_string()); x.to_csv(LP + 'dividende.csv', index=False)
    y = t[t.simbol == 'SNDK'].set_index('zi').c; print('SNDK in jurul impartirii', y['2026-11-16':'2026-11-25'].round(2).to_dict())
