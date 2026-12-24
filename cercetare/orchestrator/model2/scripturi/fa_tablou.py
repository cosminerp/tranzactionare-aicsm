"""Tabloul de trasaturi si tintele, salvate pe disc (float32). Ruleaza: greu python3 cod/fa_tablou.py [eticheta]"""
import time; t0 = time.time()
from date_m2 import *; from nucleu2 import *
import sys, resource
L = '/home/claude/orch/s_model2/lucru/'; et = sys.argv[1] if len(sys.argv) > 1 else 'v1'
P = panou_comun(incarca_date()); extra = {}
from context_m2 import context_extra; extra = context_extra()
nume, G, X, rows, C, CZ, A = trasaturi(P, extra); print('trasaturi', X.shape, G, round(time.time() - t0, 1), flush=True)
R, RK = randamente(P); Y = {H: tinta(P, A, R, H) for H in (3, 7, 14, 28)}
np.savez(L + f'tablou_{et}.npz', X=X, rows=rows, nume=np.array(nume), C=C.to_numpy(np.float32), CZ=CZ.to_numpy(np.float32), Cn=np.array(list(C.columns)), G=np.array(json.dumps(G)), **{f'y{h}': y.ravel()[rows] for h, y in Y.items()})
aux = {k: v for k, v in A.items()}; aux.update({k: P[k].astype(np.float32) for k in ('ko', 'kc', 'kv', 'vs', 'vp') if k in P}); aux.update({k: P[k].astype(np.float32) for k in ('fb', 'fk') if k in P})
np.savez(L + f'aux_{et}.npz', R=R.astype(np.float32), RK=RK.astype(np.float32), T=P['T'].values.astype('datetime64[D]'), activ=P['nume'].astype(str), kraken=P['kraken'].astype(str), perp=P['perp'].astype(str), **aux)
T = P['T']; E = A['E']
for y in range(2018, 2025): m = T.year == y; print(y, 'eligibile/zi', round(float(E[m].sum(1).mean()), 1), 'Kraken eligibile/zi', round(float((E & np.isfinite(P['kc']))[m].sum(1).mean()), 1))
dv = (T[rows // E.shape[1]] <= '2024-12-31'); print('randuri', len(rows), 'pana in 2024', int(dv.sum())); print('goluri % pe trasatura (DEV)', {k: round(100 * float(np.isnan(X[dv, j]).mean()), 1) for j, k in enumerate(nume) if np.isnan(X[dv, j]).mean() > .02})
print('tinte: abatere', {h: round(float(np.nanstd(y.ravel()[rows][dv])), 3) for h, y in Y.items()}, 'MB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, round(time.time() - t0, 1))
