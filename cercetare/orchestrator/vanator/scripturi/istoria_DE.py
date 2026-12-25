"""Familiile D și E pe execuțiile din istorie. DEV implicit; TEST numai cu --test (după alegere)."""
from ist import *
from bisect import bisect_left, bisect_right
import pickle
LIC = ("Liquidation", "PartialLiquidation")
def S_zi(e):
    """Spreadul obișnuit: mediana pe zi din fișierul de minut; fără el, din istoricul zilnic Kraken al zilei precedente (făcut de formator)."""
    return float(np.nanmedian(e['sp'])) if np.isfinite(e['sp']).any() else np.nan
def valuri(e, D0):
    """Prima tranzacție a fiecărui val (aceeași parte, pauze <= 1 s) care ajunge la D0 pb dincolo de marcajul de dinaintea valului."""
    t, s, p, mk = e['t'], e['s'], e['p'], e['mk']; nou = np.r_[True, (s[1:] != s[:-1]) | (t[1:] - t[:-1] > 1000)]; g = np.cumsum(nou) - 1; i0 = np.flatnonzero(nou); m0 = mk[i0][g]; D = s * 1e4 * np.log(p / m0); mis = np.abs(1e4 * np.log(mk / m0)); k = np.flatnonzero((D >= D0) & (mis <= D / 3)); k = k[np.r_[True, g[k][1:] != g[k][:-1]]] if len(k) else k; return k, D[k]
def imediat(e, S, D0, m, R, H=60000):
    """D1 / D2: lovim după val, la timp fix de ieșire (60 s) și la întoarcere în așteptare la F."""
    k, D = valuri(e, D0); t, s, p, mk, usd = e['t'], e['s'], e['p'], e['mk'], e['usd']; tl = t.tolist(); O = []; liber = -1
    for q, d in zip(k, D):
        if t[q] < liber: continue
        sens = -int(s[q]); a = bisect_left(tl, t[q] + R); b = bisect_right(tl, t[q] + 3000); j = a + np.flatnonzero(s[a:b] == sens)
        r = dict(t=int(t[q]), D=float(d), sens=sens, umplut=False, net=0., usd=0.)
        if not len(j): O.append({**r, 'motiv': 'nimeni n-a tranzacționat'}); liber = t[q] + 5000; continue
        j = int(j[0]); dif = sens * 1e4 * np.log(mk[j] / p[j]) - 12 - S / 2
        if dif < m: O.append({**r, 'motiv': 'preț deja bun', 'dif': float(dif)}); liber = t[q] + 5000; continue
        a = bisect_left(tl, t[j] + H); x = np.flatnonzero(s[a:a + 3000] == -sens)
        if not len(x): continue
        x = a + int(x[0]); net = sens * 1e4 * np.log(p[x] / p[j]) - 12; O.append({**r, 'umplut': True, 'net': float(net), 'usd': float(min(300, usd[j])), 'dif': float(dif), 'dur': (t[x] - t[j]) / 1000, 'motiv': ''}); liber = t[x] + 5000
    return O
def asteapta(e, S, fel, R, Q=300., Hmax=300000, D0=20):
    """D3, E1, E2: ordin în așteptare; ieșire în așteptare la F (marcaj), mutată cel mult o dată pe secundă; după 300 s imediat."""
    t, s, p, mk, usd = e['t'], e['s'], e['p'], e['mk'], e['usd']; tl = t.tolist(); O = []; liber = -1; n = len(t)
    if fel == "D3": k, _ = valuri(e, D0); val = 10000
    else:
        lic = np.isin(e['fel'], [i for i, x in enumerate(e['nume_fel']) if x in LIC]); k = np.flatnonzero(lic); val = 30000 if fel == "E1" else 60000
    prag = {"D3": 5., "E1": 10., "E2": 40.}[fel]; z = 0
    while z < len(k):
        q = int(k[z]); z += 1
        if t[q] < liber: continue
        sens = -int(s[q]); act = t[q] + R; P = p[q]; F = mk[q]; P = min(P, F * (1 - prag / 1e4)) if sens > 0 else max(P, F * (1 + prag / 1e4))
        if fel == "E2": P = F * (1 - sens * prag / 1e4)
        fin = t[q] + val; j = q + 1; fill = None; urm = None
        r = dict(t=int(t[q]), D=float(-sens * 1e4 * np.log(p[q] / mk[q])), sens=sens, umplut=False, net=0., usd=0.)
        while j < n and t[j] <= fin:
            if urm is not None and t[j] >= urm[0]: P = urm[1]; urm = None
            if t[j] > act and s[j] == -sens and (p[j] < P if sens > 0 else p[j] > P): fill = j; break
            if fel != "D3" and lic[j] and s[j] == -sens:               # lichidare nouă: prelungește și mută
                fin = t[j] + val; F = mk[j]; P2 = (min(p[j], F * (1 - prag / 1e4)) if sens > 0 else max(p[j], F * (1 + prag / 1e4))) if fel == "E1" else F * (1 - sens * prag / 1e4); urm = (t[j] + R, P2)
            j += 1
        if fill is None: O.append(r); liber = fin; continue
        # cantitatea: tot ce trece strict prin prețul nostru în același val (până la 1 s), cel mult Q
        x = fill; u = 0.
        while x < n and t[x] - t[fill] <= 1000 and u < Q:
            if s[x] == -sens and (p[x] < P if sens > 0 else p[x] > P): u += usd[x]
            x += 1
        u = min(u, Q); tf = t[fill]; X = None; j = fill + 1; ta = tf + R; Fv = mk[fill]; ies = None
        # ieșire în așteptare la F: prețul în vigoare = marcajul de acum >= 1 s, cunoscut la ultima mutare
        cur = None; tm = ta
        while j < n and t[j] <= tf + Hmax:
            if t[j] >= tm: cur = mk[j - 1]; tm = t[j] + 1000
            if cur is not None and t[j] > ta and s[j] == sens and (p[j] > cur if sens > 0 else p[j] < cur): ies = (t[j], cur, 2.); break
            j += 1
        if ies is None:
            y = np.flatnonzero(s[j:j + 3000] == -sens)
            if not len(y): continue
            y = j + int(y[0]); ies = (t[y], p[y], 6.)
        net = sens * 1e4 * np.log(ies[1] / P) - 2 - ies[2]; O.append({**r, 'umplut': True, 'net': float(net), 'usd': float(u), 'dur': (ies[0] - tf) / 1000, 'pas': ies[2] == 2., 'adanc': float(sens * 1e4 * np.log(mk[fill] / P)), 'tf': int(tf)}); liber = ies[0] + 1000
    return O
def toate(W_=W, nume=None, reactii=(278, 500, 1000)):
    R_ = {}
    for n in nume or piete():
        e = exec_(n, W_)
        if len(e['t']) < 2000: continue
        S = S_zi(e)
        if not S == S: S = SPR.get(n, 15.)
        for R in reactii:
            R_[(n, 'D1', R)] = imediat(e, S, 20, 0, R); R_[(n, 'D2', R)] = imediat(e, S, 40, 5, R)
            for f in ("D3", "E1", "E2"): R_[(n, f, R)] = asteapta(e, S, f, R)
    return R_
SPR = {k[3:-3]: v['spread_pb'] for k, v in json.load(open('<lucru>/date/cost_kraken.json'))['piete'].items()}
def sumar(R_, zile):
    print("%-4s %5s %9s %8s %9s %9s %9s %9s %7s %6s %8s" % ("var", "R", "ocaz/zi", "umpl/zi", "net pb", "pb pe USD", "USD/zi", "median", "t zile", "%plus", "zile+%"))
    for v in ("D1", "D2", "D3", "E1", "E2"):
        for R in sorted({k[2] for k in R_}):
            L = [(n, o) for (n, a, b), O in R_.items() if a == v and b == R for o in O]; U = [(n, o) for n, o in L if o['umplut']]
            if not U: continue
            y = np.array([o['net'] for _, o in U]); u = np.array([o['usd'] for _, o in U]); d = np.array([(o['t'] // 1000 - T0) // 86400 for _, o in U]); Z = np.bincount(d, y * u / 1e4, zile)[:zile]; print("%-4s %5d %9.1f %8.1f %9.1f %9.1f %9.2f %9.1f %7.1f %6.0f %8.0f" % (v, R, len(L) / zile, len(U) / zile, y.mean(), (y * u).sum() / u.sum(), Z.mean(), np.median(y), Z.mean() / (Z.std(ddof=1) / np.sqrt(len(Z))), 100 * (y > 0).mean(), 100 * (Z > 0).mean()))
if __name__ == "__main__":
    R_ = toate(); pickle.dump(R_, open('<lucru>/s_vanator/lucru/DE_dev.pkl', 'wb')); sumar(R_, 53)
