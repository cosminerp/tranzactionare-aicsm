"""Explorare DEV: împotriva valului (mai ales după lichidări), intrare imediată după R, ieșire imediată la h. Statistica pe zile, o poziție pe piață."""
from ist import *
from urme import val10
H = [10, 60, 300, 900, 1800, 3600, 7200, 14400]
def piata(n, R=278, asteapta_max=10000):
    e = exec_(n); t, s, p, mk, usd, fe = e['t'], e['s'], e['p'], e['mk'], e['usd'], e['fel']; N = len(t)
    if N < 5000: return []
    i0, i1 = val10(e); sg = s[i0]; pre = mk[np.maximum(i0 - 1, 0)]; D = sg * 1e4 * np.log(p[i1] / pre); fel = np.where(np.isin(fe[i0], [i for i, x in enumerate(e['nume_fel']) if 'iquid' in x]), 2, np.where(np.isin(fe[i0], [i for i, x in enumerate(e['nume_fel']) if x == 'Market']), 1, 0)); T = t[i1]
    jb, js = np.flatnonzero(s == 1), np.flatnonzero(s == -1); O = []
    def urm(x, parte, lim):
        j = jb if parte == 1 else js; q = np.searchsorted(t[j], x); return int(j[q]) if q < len(j) and t[j[q]] - x <= lim else -1
    k = np.flatnonzero(D >= 20); liber = {f: -1 for f in range(3)}
    cu = np.r_[0, np.cumsum(usd)]
    for q in k:
        f = int(fel[q])
        if T[q] < liber[f]: continue
        se = -int(sg[q]); a = urm(T[q] + R, se, asteapta_max)
        if a < 0: continue
        r = []
        for h in H:
            b = urm(t[a] + h * 1000, -se, max(30000, h * 100)); r.append(se * 1e4 * np.log(p[b] / p[a]) - 12 if b >= 0 else np.nan)
        O.append((n, int(T[q]), f, float(D[q]), float(cu[i1[q] + 1] - cu[i0[q]]), float(se * 1e4 * np.log(mk[a] / p[a])), float(usd[a]), se, *r)); liber[f] = T[q] + 60000
    return O
if __name__ == "__main__":
    import pandas as pd, pickle; L = []
    for n in piete(): L += piata(n)
    X = pd.DataFrame(L, columns=['n', 't', 'fel', 'D', 'U', 'dif', 'usd', 'se'] + ['h%d' % h for h in H]); X['zi'] = (X.t // 1000 - T0) // 86400; X.to_pickle('<lucru>/s_vanator/lucru/contra.pkl')
    def rand(nume, Y):
        o = []
        for h in H:
            y = Y['h%d' % h]; ok = y.notna(); g = Y.zi[ok]; m = y[ok].mean(); u, i = np.unique(g, return_inverse=True); se = np.sqrt((np.bincount(i, y[ok] - m) ** 2).sum()) / max(ok.sum(), 1); o.append("%6.1f(%4.1f)" % (m, m / se if se > 0 else 0))
        print("%-32s n=%6d %5.1f/zi | " % (nume, len(Y), len(Y) / 53) + " ".join(o))
    print("net pb după 12 pb și spreadul plătit (t pe zile); orizont s:", H)
    for f, nf in ((0, 'IoC'), (1, 'Market'), (2, 'Lichidare')):
        for a, b in ((20, 40), (40, 80), (80, 160), (160, 1e9)): rand("%s D %d..%s" % (nf, a, b if b < 1e8 else ''), X[(X.fel == f) & (X.D >= a) & (X.D < b)])
    print("după diferența rămasă la intrare (marcaj față de prețul plătit):")
    for f, nf in ((0, 'IoC'), (1, 'Market'), (2, 'Lichidare')):
        for a, b in ((-1e9, 0), (0, 10), (10, 20), (20, 40), (40, 1e9)): rand("%s dif %s..%s" % (nf, a if a > -1e8 else '', b if b < 1e8 else ''), X[(X.fel == f) & (X.dif >= a) & (X.dif < b)])
