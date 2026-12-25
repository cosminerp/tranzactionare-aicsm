"""Familia B pe istorie (DEV): marcajul a sărit între două execuții (cel mult 2,5 s), cineva mai poate lovi după R la preț încă bun. 22 de piețe: acțiuni, mărfuri, fără Binance."""
from ist import *
import pandas as pd
SPR = {k[3:-3]: v['spread_pb'] for k, v in json.load(open('<lucru>/date/cost_kraken.json'))['piete'].items()}
L_ = sorted(ACTIUNI | {"MOVR", "RAY"})
def piata(n, J0, m, R, W_=W):
    e = exec_(n, W_); t, s, p, mk, usd = e['t'], e['s'].astype('i4'), e['p'], e['mk'], e['usd']; N = len(t)
    if N < 2000: return []
    S = float(np.nanmedian(e['sp'])) if np.isfinite(e['sp']).any() else SPR.get(n, 15.); J = np.r_[0, 1e4 * np.log(mk[1:] / mk[:-1])]; dt = np.r_[10**9, np.diff(t)]; k = np.flatnonzero((np.abs(J) >= J0) & (dt <= 2500)); jb, js = np.flatnonzero(s == 1), np.flatnonzero(s == -1); O = []; liber = -1
    for q in k:
        if t[q] < liber: continue
        sg = 1 if J[q] > 0 else -1; j = jb if sg == 1 else js; x = np.searchsorted(t[j], t[q] + R); liber = t[q] + 5000; r = dict(n=n, t=int(t[q]), J=float(J[q] * sg), umplut=False, usd=0.); 
        if x >= len(j) or t[j[x]] - t[q] - R > 3000: O.append(r); continue
        a = j[x]; dif = sg * 1e4 * np.log(mk[max(a - 1, q)] / p[a]) - 12 - S / 2
        if dif < m: O.append(r); continue
        j2 = js if sg == 1 else jb; y = {}
        for h in (10, 60, 300):
            for nm, jj, com in (('imed', j2, 12), ('ast', j, 8)):
                x = np.searchsorted(t[jj], t[a] + h * 1000); y['%s%d' % (nm, h)] = sg * 1e4 * np.log(p[jj[x]] / p[a]) - com if x < len(jj) and t[jj[x]] - t[a] - h * 1000 <= max(60000, h * 300) else np.nan
        r.update(umplut=True, usd=float(min(300, usd[a])), dif=float(dif), **y); O.append(r); liber = t[a] + 15000
    return O
if __name__ == "__main__":
    for nume, J0, m in (("B1", 5, 0), ("B2", 10, 5), ("B2 mare", 30, 5)):
        for R in (50, 278, 500, 1000):
            X = pd.DataFrame([o for n in L_ for o in piata(n, J0, m, R)]); U = X[X.umplut].copy(); U['zi'] = (U.t // 1000 - T0) // 86400; o = []
            for c in ('imed10', 'imed60', 'imed300', 'ast10', 'ast60', 'ast300'):
                y = U[c].dropna(); mm = y.mean(); g = U.zi[y.index]; u, i = np.unique(g, return_inverse=True); se = np.sqrt((np.bincount(i, y - mm) ** 2).sum()) / max(len(y), 1); o.append("%s %5.1f(%4.1f)" % (c, mm, mm / se if se > 0 else 0))
            print("%-8s R %4d: sărituri %6.1f/zi, cu preț încă bun %5.1f/zi | %s" % (nume, R, len(X) / 53, len(U) / 53, " ".join(o)))
