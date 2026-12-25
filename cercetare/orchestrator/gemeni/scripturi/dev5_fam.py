"""Ca dev5.py, dar câte o familie pe rând (sub 20 s fiecare)."""
from dev5 import *
if __name__ == '__main__':
    k0 = sys.argv[1:]; Q = []
    for fam, a, b in FAM:
        if fam not in k0: continue
        b0 = DEV_FIN_COREEA if fam == '5_coreea' else DEV_FIN; q = pregateste(fam, a, b, pd.Timestamp('2026-08-05'), b0); Q.append(q); d = 1e4 * (q['x'] - q['MS'][48][0]); d = d[np.isfinite(d)]
        print(f"{fam} {a}-{b}: {np.isfinite(q['x']).sum()} momente din {len(q['x'])}, {q['su']}, |abatere| de la mediana 48 h: median {np.median(np.abs(d)):.1f} p99 {np.quantile(np.abs(d), .99):.0f} max {np.abs(d).max():.0f}; jumătăți de spread {[round(float(np.nanmedian(l.jum)), 1) for l in q['L']]}; ponderi {[round(float(np.nanmedian(l.w)), 2) for l in q['L']]}")
        for cost in ('imediat', 'formula'):
            for W, k in VAR: s = sumar(ruleaza_var(q, W, k, cost), q['luni']); print(f"   {cost:8s} W{W:3d} k{k}", {a_: (float(c) if isinstance(c, np.floating) else c) for a_, c in s.items() if a_ in ('n', 'pe_luna', 'brut', 'fin', 'cost', 'net', 'sd', 'plus', 't', 'ore', 'rau', 'stopuri')})
    pd.to_pickle(Q, LU + 'dev5_' + '_'.join(k0) + '.pkl')
