"""Familia A pe istorie (DEV, 16 piețe x 19 zile): după o săritură Binance, cine lovește pe Kraken, la câte ms, și cât câștigă după costuri. Prețul la care a lovit altcineva = un preț la care se putea lovi."""
from ist import *
BIN = [-1000, -100, 0, 50, 75, 100, 125, 150, 200, 250, 350, 500, 1000, 2000, 5000]; G = {}
import collections
def ruleaza(J0=10, w=1000, m=0):
    A = collections.defaultdict(list); nev = 0; zile = set()
    for n in sorted({os.path.basename(f)[3:].split('USD_')[0] for f in glob.glob(B1 + '*_b100.csv.gz')}):
        e = exec_(n); Sz = np.nanmedian(e['sp']) if np.isfinite(e['sp']).any() else 15.
        for z in zile_b100(n):
            b = b100(n, z); a = zi_ms(z)
            if b is None: continue
            tb, pb = b; k = (e['t'] >= a) & (e['t'] < a + 86400000); t, p, s, usd, mk = e['t'][k], e['p'][k], e['s'][k], e['usd'][k], e['mk'][k]
            if len(t) < 50: continue
            zile.add(z); x = 1e4 * np.log(mk / la(tb, pb, t)); base = ema_t(t, x, 600); J = 1e4 * np.log(pb / la(tb, pb, tb - w)); c = np.flatnonzero(np.abs(J) >= J0); u = -10**15; o = []
            for i in c:
                if tb[i] - u >= 5000 and tb[i] > a + 1800000 and tb[i] < a + 86400000 - 70000: o.append(i); u = tb[i]
            if not o: continue
            o = np.array(o); te, sj = tb[o], np.sign(J[o]); F0 = pb[o] * np.exp(base(te) / 1e4); nev += len(o)
            for h, (l, r) in enumerate(zip(BIN[:-1], BIN[1:])):
                for q in range(len(o)):
                    i, j = np.searchsorted(t, te[q] + l), np.searchsorted(t, te[q] + r)
                    if j <= i: continue
                    g = s[i:j] == sj[q]
                    if not g.any(): continue
                    P = p[i:j][g]; dif = sj[q] * 1e4 * np.log(F0[q] / P) - 12 - Sz / 2; g2 = dif >= m
                    if not g2.any(): continue
                    tt = t[i:j][g][g2]; V = la(tb, pb, tt + 60000) * np.exp(base(tt + 60000) / 1e4); net = sj[q] * 1e4 * np.log(V / P[g2]) - 12 - Sz / 2; A[h].append((n, z, te[q], np.nansum(net * usd[i:j][g][g2]) / 1e4, usd[i:j][g][g2].sum(), np.nansum(net * usd[i:j][g][g2]) / usd[i:j][g][g2].sum()))
    return A, nev, len(zile)
if __name__ == "__main__":
    for J0 in (10, 20, 40):
        A, nev, nz = ruleaza(J0); print("\n|J| >= %d pb în 1 s: %d sărituri pe zi pe 16 piețe (%d zile). Loviturile în direcția săriturii la un preț care, după toate costurile, mai lăsa >= 0 pb:" % (J0, nev / nz, nz)); print("%-14s %8s %9s %10s %10s %8s" % ("ms după", "ocaz/zi", "USD/zi", "net USD/zi", "net pb/USD", "t zile"))
        for h, (l, r) in enumerate(zip(BIN[:-1], BIN[1:])):
            L = A[h]
            if not L: print("%5d..%-6d" % (l, r), "nimic"); continue
            d = collections.defaultdict(float)
            for x in L: d[x[1]] += x[3]
            v = np.array(list(d.values()) + [0] * (nz - len(d))); print("%5d..%-6d %8.1f %9.0f %10.2f %10.1f %8.1f" % (l, r, len(L) / nz, sum(x[4] for x in L) / nz, v.mean(), 1e4 * sum(x[3] for x in L) / max(sum(x[4] for x in L), 1), v.mean() / (v.std(ddof=1) / np.sqrt(nz) + 1e-9)))
