"""Prețurile Kraken la ore fixe (deschiderea barei orare = ultima tranzacție dinainte), plus prețul primei tranzacții de DUPĂ decizie."""
from motorul_meu import *
import os, time
def citeste(f):
    P = []
    for t in pd.read_csv(D + f, usecols=['simbol', 'ts', 'o', 'c', 'vol'], dtype={'simbol': 'category', 'o': 'float32', 'c': 'float32', 'vol': 'float32'}, chunksize=1_500_000):
        h = (t.ts // 3600000) % 24; t = t[(h <= 6) & (t.ts < int(pd.Timestamp('2026-12-24').timestamp() * 1000))].copy(); t['ora'] = ((t.ts // 3600000) % 24).astype('int8'); t['zi'] = (t.ts // 86400000).astype('int32'); t['simbol'] = t.simbol.astype(str); P.append(t.drop(columns='ts'))
    return pd.concat(P)
if __name__ == '__main__':
    t0 = time.time(); X = Date(); T = citeste('kraken_orar.csv.gz')
    if os.path.exists(D + 'kraken_scoase_orar.csv.gz'): q = citeste('kraken_scoase_orar.csv.gz'); T = pd.concat([T, q[~q.simbol.isin(set(T.simbol))]])
    z0 = int(X.zile[0].timestamp() // 86400); j = T.simbol.map({k: i for i, k in enumerate(X.k)}); ok = j.notna(); T = T[ok]; j = j[ok].astype(int).to_numpy(); d = T.zi.to_numpy() - z0; h = T.ora.to_numpy(); o = {}
    for c in ('o', 'c', 'vol'):
        a = np.full((7, X.T, X.S), np.nan, 'float32'); a[h, d, j] = T[c].to_numpy(); o[c] = a
    np.savez(L + 'ore.npz', **o); print('gata', round(time.time() - t0, 1), 'contracte cu ore', len(set(j)))
