"""Familia 9 pe TEST (nu e orb: studiul celor două burse a măsurat deja −37 pb pe aceleași luni). Aceeași regulă, W 48 h, k 2, bare orare, execuție la ora următoare."""
import warnings; warnings.simplefilter('ignore')
from doua_burse import *
P = lista(); lim = (pd.Timestamp('2026-10-01') - pd.Timestamp(0)).total_seconds(); O = {}
for cost in ('imediat', 'formula'):
    for vechi in ((False, True) if cost == 'imediat' else (False,)):
        L = []
        for s, b in P:
            t, x, L_, bun, _ = date_pereche(s, b, True); m, sg = reper(t, x, 48, 3600); m = np.where(t >= lim, m, np.nan); L.append(ruleaza(t, x, L_, 48, 2, 3600, cost=cost, bun=bun, pas_exec=0 if vechi else 1, max_intarziere_s=3600 * 3, m=m, s=sg))
        T = pd.concat(L); q = sumar(T, 84 / 30.4); O[cost + ('|pret vechi' if vechi else '')] = {a: (float(c) if isinstance(c, (np.floating, np.integer)) else c) for a, c in q.items()}; print(cost, 'ACELAȘI preț' if vechi else 'ora următoare', O[cost + ('|pret vechi' if vechi else '')])
json.dump({'perechi': len(P), 'rezultat': O}, open(LU + 'doua_burse_test.json', 'w'), indent=1)
