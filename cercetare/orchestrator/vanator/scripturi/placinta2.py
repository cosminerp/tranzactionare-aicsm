"""Cât ar aduce o reacție mai scurtă, la ce comision: toate loviturile făcute după săriturile Binance (>= 10 pb în 1 s), 16 piețe x 19 zile, pe ferestre de reacție. Limita de sus: ca și cum am lua noi tot ce au luat ceilalți în fereastra aceea."""
from ist import *
import collections
BIN = [0, 50, 75, 100, 150, 250, 500, 1000, 3000]
def ruleaza(J0=10, w=1000):
    R = []; zile = set()
    for n in sorted({os.path.basename(f)[3:].split('USD_')[0] for f in glob.glob(B1 + '*_b100.csv.gz')}):
        e = exec_(n); Sz = np.nanmedian(e['sp']) if np.isfinite(e['sp']).any() else 15.
        for z in zile_b100(n):
            tb, pb = b100(n, z); a = zi_ms(z); k = (e['t'] >= a) & (e['t'] < a + 86400000); t, p, s, usd, mk = e['t'][k], e['p'][k], e['s'][k], e['usd'][k], e['mk'][k]
            if len(t) < 50: continue
            zile.add(z); x = 1e4 * np.log(mk / la(tb, pb, t)); base = ema_t(t, x, 600); J = 1e4 * np.log(pb / la(tb, pb, tb - w)); c = np.flatnonzero(np.abs(J) >= J0); u = -10**15; o = []
            for i in c:
                if tb[i] - u >= 5000 and tb[i] > a + 1800000 and tb[i] < a + 86400000 - 70000: o.append(i); u = tb[i]
            for i in o:
                te, sj = tb[i], np.sign(J[i]); F0 = pb[i] * np.exp(base(te) / 1e4); i0, i1 = np.searchsorted(t, te), np.searchsorted(t, te + 3000)
                for q in range(i0, i1):
                    if s[q] != sj: continue
                    g = sj * 1e4 * np.log(F0 / p[q]) - Sz / 2
                    if g < 2: continue
                    V = la(tb, pb, np.array([t[q] + 60000]))[0] * np.exp(base(t[q] + 60000) / 1e4); R.append((n, z, t[q] - te, g, sj * 1e4 * np.log(V / p[q]) - Sz / 2, usd[q]))
    return R, len(zile), sorted(zile)
if __name__ == "__main__":
    import json; R, nz, zile = ruleaza(); zi = {z: i for i, z in enumerate(zile)}; D = np.array([zi[r[1]] for r in R]); dt, g, y, usd = [np.array([r[k] for r in R], float) for k in (2, 3, 4, 5)]; T = {}
    print("USD câștig net pe zi, pe 16 piețe, dacă am lua tot (t pe zile):"); print("%-22s" % "comision pe latură", *["%14s" % ("%d-%d ms" % (a, b)) for a, b in zip(BIN[:-1], BIN[1:])])
    for com in (5, 2.5, 1, 0):
        o = []; T[com] = {}
        for a, b in zip(BIN[:-1], BIN[1:]):
            k = (dt >= a) & (dt < b) & (g >= 2 * com) & np.isfinite(y); v = np.bincount(D[k], (y[k] - 2 * com) * usd[k] / 1e4, nz); o.append("%8.1f(%4.1f)" % (v.mean(), v.mean() / (v.std(ddof=1) / np.sqrt(nz) + 1e-9))); T[com]["%d-%d" % (a, b)] = [round(float(v.mean()), 2), round(float(v.mean() / (v.std(ddof=1) / np.sqrt(nz) + 1e-9)), 1), round(float(usd[k].sum() / nz))]
        print("%-22s" % ("%.1f pb" % com), *["%14s" % x for x in o])
    json.dump(T, open('<lucru>/s_vanator/lucru/placinta2.json', 'w'), indent=1)
