"""Dislocări care au ținut destul ca să ajungem și noi: cineva a lovit la prețul p (sau mai bun) cu cel puțin 278 ms (și cel mult 5 s) înainte, iar alt cineva a mai lovit la p acum. Cât rămâne după costuri?"""
from ist import *
from urme import val10
import pandas as pd
SPR = {k[3:-3]: v['spread_pb'] for k, v in json.load(open('<lucru>/date/cost_kraken.json'))['piete'].items()}
def piata(n, R=278, W_=W):
    e = exec_(n, W_); t, s, p, mk, usd, fe = e['t'], e['s'].astype('i4'), e['p'], e['mk'], e['usd'], e['fel']; N = len(t)
    if N < 5000: return []
    S = float(np.nanmedian(e['sp'])) if np.isfinite(e['sp']).any() else SPR.get(n, 15.); i0, _ = val10(e); jb, js = np.flatnonzero(s == 1), np.flatnonzero(s == -1); O = []; liber = {1: -1, -1: -1}
    a = np.searchsorted(t, t[i0] - R, side='right') - 1; g = a >= 10; i0, a = i0[g], a[g]; dif = s[i0] * 1e4 * np.log(mk[a] / p[i0]) - 12 - S / 2; g = dif >= 0; i0, a, dif = i0[g], a[g], dif[g]
    for q, k, d in zip(i0, a, dif):
        sg = int(s[q])
        if t[q] < liber[sg]: continue
        b = np.searchsorted(t, t[q] - 5000); w = np.flatnonzero((s[b:k + 1] == sg) & (sg * np.log(p[b:k + 1] / p[q]) <= 1e-4))
        if not len(w): continue
        d2 = sg * 1e4 * np.log(mk[k] / p[q]) - 12 - S / 2; r = []
        for h in (10, 60, 300, 900):
            for j, com in ((js if sg == 1 else jb, 12), (jb if sg == 1 else js, 8)):
                x = np.searchsorted(t[j], t[q] + h * 1000); r.append(sg * 1e4 * np.log(p[j[x]] / p[q]) - com if x < len(j) and t[j[x]] - t[q] - h * 1000 <= max(30000, h * 200) else np.nan)
        O.append((n, int(t[q]), sg, float(d2), float(usd[q]), *r)); liber[sg] = t[q] + 60000
    return O
if __name__ == "__main__":
    L = [];
    for n in piete(): L += piata(n)
    C = ['n', 't', 's', 'dif', 'usd'] + ['%s%d' % (a, h) for h in (10, 60, 300, 900) for a in ('imed', 'ast')]; X = pd.DataFrame(L, columns=C); X['zi'] = (X.t // 1000 - T0) // 86400; X.to_pickle('<lucru>/s_vanator/lucru/persistente.pkl'); print("ocazii persistente:", len(X), "pe zi", len(X) / 53)
    for a, b in ((0, 5), (5, 10), (10, 20), (20, 40), (40, 80), (80, 1e9)):
        Y = X[(X.dif >= a) & (X.dif < b)]; o = []
        for c in C[5:]:
            y = Y[c].dropna(); 
            if len(y) < 10: o.append('   -'); continue
            m = y.mean(); g = Y.zi[y.index]; u, i = np.unique(g, return_inverse=True); se = np.sqrt((np.bincount(i, y - m) ** 2).sum()) / len(y); o.append("%s %5.1f(%4.1f)" % (c, m, m / se))
        print("dif %d..%s: n=%d (%.1f/zi, %d piețe), USD median %.0f | %s" % (a, b if b < 1e8 else '', len(Y), len(Y) / 53, Y.n.nunique(), Y.usd.median(), " ".join(o)))
