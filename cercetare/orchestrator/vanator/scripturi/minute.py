"""Explorare DEV la scara minutelor (întârzierea nu mai contează): după o mișcare mare într-un minut, mergem cu ea sau împotriva ei? Prețuri de intrare și ieșire = tranzacții adevărate; 12 pb costuri; statistica pe zile."""
from ist import *
import pandas as pd
HM = [1, 5, 15, 60, 240]
def piata(n, W_=W, zile=53):
    e = exec_(n, W_); t, s, p, mk = e['t'], e['s'].astype('i4'), e['p'], e['mk']; N = len(t)
    if N < 5000: return []
    g = (T0 + np.arange(1, zile * 1440) * 60) * 1000; j = np.searchsorted(t, g) - 1; m = np.where(j >= 0, np.log(mk[np.maximum(j, 0)]), np.nan); m[(j < 0) | (g - t[np.maximum(j, 0)] > 45000)] = np.nan; r1 = np.r_[np.nan, np.diff(m)] * 1e4; al = .5 ** (1 / 60); v = np.where(np.isfinite(r1), np.minimum(r1 ** 2, 4e4), 0); sg = np.sqrt(lfilter([1], [1, -al], v) / np.maximum(lfilter([1], [1, -al], np.isfinite(r1).astype(float)), 1e-9)); sg = np.r_[np.nan, sg[:-1]]
    f = '<lucru>/date/formator/PF_%sUSD_binance.csv.gz' % n; rb = np.full(len(g), np.nan)
    if os.path.exists(f): z = np.load(W_ + 'PF_%sUSD.npz' % n); L = np.log(z['bc'][:zile * 1440]); rb = np.r_[np.nan, np.diff(L)][:len(g) + 1][0:len(g)] * 1e4
    k = np.flatnonzero((np.abs(r1) >= np.maximum(5 * sg, 40))); jb, js = np.flatnonzero(s == 1), np.flatnonzero(s == -1); O = []; liber = -1
    def urm(x, parte, lim): q = jb if parte == 1 else js; i = np.searchsorted(t[q], x); return int(q[i]) if i < len(q) and t[q[i]] - x <= lim else -1
    for q in k:
        if g[q] < liber: continue
        d = 1 if r1[q] > 0 else -1; o = [n, int(g[q]), float(abs(r1[q])), float(d * rb[q])]; liber = g[q] + 300000
        for sens in (d, -d):
            a = urm(g[q] + 500, sens, 30000)
            for h in HM: b = urm(t[a] + h * 60000, -sens, max(30000, h * 6000)) if a >= 0 else -1; o.append(sens * 1e4 * np.log(p[b] / p[a]) - 12 if b >= 0 else np.nan)
        O.append(o)
    return O
if __name__ == "__main__":
    X = pd.DataFrame([o for n in piete() for o in piata(n)], columns=['n', 't', 'r', 'rb'] + ['cu%d' % h for h in HM] + ['contra%d' % h for h in HM]); X['zi'] = (X.t // 1000 - T0) // 86400; print(len(X), "evenimente,", round(len(X) / 53, 1), "pe zi")
    def rand(nume, Y):
        o = []
        for c in ['cu%d' % h for h in HM] + ['contra%d' % h for h in HM]:
            y = Y[c].dropna()
            if len(y) < 20: o.append("-"); continue
            m = y.mean(); u, i = np.unique(Y.zi[y.index], return_inverse=True); se = np.sqrt((np.bincount(i, y - m) ** 2).sum()) / len(y); o.append("%.0f(%.1f)" % (m, m / se))
        print("%-34s n=%5d | cu mișcarea %s | împotrivă %s" % (nume, len(Y), " ".join(o[:5]), " ".join(o[5:])))
    print("minute:", HM)
    for a, b in ((40, 80), (80, 160), (160, 320), (320, 1e9)): rand("|r| %d..%s" % (a, b if b < 1e8 else ''), X[(X.r >= a) & (X.r < b)])
    K = X[X.rb.notna()]; q = K.rb / K.r; rand("Binance s-a mișcat la fel (>70%)", K[q > .7]); rand("Binance s-a mișcat 30-70%", K[(q > .3) & (q <= .7)]); rand("numai Kraken (<30%)", K[q <= .3]); rand("numai Kraken, |r| >= 80", K[(q <= .3) & (K.r >= 80)]); A = X.n.isin(ACTIUNI); rand("acțiuni, mărfuri", X[A]); rand("monede", X[~A])
