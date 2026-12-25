"""Descriptiv pe istorie (DEV): ce face prețul după un val. Pornire: prețul la care am putea lovi ÎN DIRECȚIA valului (următoarea tranzacție de aceeași parte după R) și ieșire la prima tranzacție de sens opus după h. pb, după 12 pb costuri (spreadul e deja în prețuri)."""
from ist import *
def val10(e):
    """Un val = tranzacții de aceeași parte cu pauze <= 10 ms."""
    t, s, p = e['t'], e['s'], e['p']; nou = np.r_[True, (s[1:] != s[:-1]) | (t[1:] - t[:-1] > 10)]; i0 = np.flatnonzero(nou); i1 = np.r_[i0[1:], len(t)] - 1; return i0, i1
H = [1000, 5000, 10000, 30000, 60000, 300000, 1800000]
def masoara(n, R=278):
    e = exec_(n); t, s, p, mk, usd, fe = e['t'], e['s'], e['p'], e['mk'], e['usd'], e['fel']; N = len(t)
    if N < 5000: return None
    i0, i1 = val10(e); cu = np.r_[0, np.cumsum(usd)]; U = cu[i1 + 1] - cu[i0]; sg = s[i0].astype(float); pre = mk[np.maximum(i0 - 1, 0)]; D = sg * 1e4 * np.log(p[i1] / pre); ad = sg * 1e4 * np.log(p[i1] / p[i0]); lic = np.isin(fe[i0], [i for i, x in enumerate(e['nume_fel']) if 'iquid' in x]); mkt = np.isin(fe[i0], [i for i, x in enumerate(e['nume_fel']) if x == 'Market']); T = t[i1]
    # următoarea tranzacție cu partea dată la sau după ora x
    jb, js = np.flatnonzero(s == 1), np.flatnonzero(s == -1)
    def urm(x, parte):
        r = np.full(len(x), -1); 
        for v, j in ((1, jb), (-1, js)):
            k = parte == v; q = np.searchsorted(t[j], x[k]); ok = q < len(j); y = np.full(k.sum(), -1); y[ok] = j[q[ok]]; r[k] = y
        return r
    a = urm(T + R, sg); ok = (a >= 0); ok[ok] &= t[a[ok]] - T[ok] <= 3000; M = np.full((len(T), len(H)), np.nan); Mm = np.full((len(T), len(H)), np.nan)
    for c, h in enumerate(H):
        b = urm(T + R + h, -sg); g = ok & (b >= 0); g[g] &= t[b[g]] - (T[g] + R + h) <= max(5000, h); M[g, c] = sg[g] * 1e4 * np.log(p[b[g]] / p[a[g]]) - 12
        j = np.searchsorted(t, T + h); g = j < N; g[g] &= t[j[g]] - T[g] - h <= max(5000, h); Mm[g, c] = sg[g] * 1e4 * np.log(mk[j[g]] / pre[g])
    return dict(n=n, T=T, D=D, ad=ad, U=U, lic=lic, mkt=mkt, M=M, Mm=Mm, dt=np.where(ok, t[np.maximum(a, 0)] - T, -1), sg=sg)
if __name__ == "__main__":
    import pickle; A = [x for x in (masoara(n) for n in piete()) if x]; pickle.dump(A, open('<lucru>/s_vanator/lucru/urme.pkl', 'wb')); cat = lambda k: np.concatenate([a[k] for a in A]); D, U, lic, mkt, M, Mm, T, ad = [cat(k) for k in ('D', 'U', 'lic', 'mkt', 'M', 'Mm', 'T', 'ad')]; zi = (T // 1000 - T0) // 86400; print("valuri", len(D), "pe zi", len(D) // 53)
    def rand(nume, k):
        if k.sum() < 30: return
        print("%-34s %8.1f/zi |" % (nume, k.sum() / 53), "marcaj:", " ".join("%6.1f" % np.nanmean(Mm[k, c]) for c in range(len(H))), "| lovit în direcție, net:", " ".join("%6.1f" % np.nanmean(M[k, c]) for c in range(len(H))), "| n=%d" % np.isfinite(M[k, 4]).sum())
    print("orizont s:", [h // 1000 for h in H])
    for nume, f in (("IoC etc.", ~lic & ~mkt), ("Market", mkt), ("Lichidare", lic)):
        for a, b in ((-1e9, 5), (5, 10), (10, 20), (20, 40), (40, 80), (80, 160), (160, 1e9)): rand("%s D %s..%s" % (nume, a if a > -1e8 else '', b if b < 1e8 else ''), f & (D >= a) & (D < b))
    print("după mărimea valului, D >= 20")
    for a, b in ((0, 100), (100, 1000), (1000, 5000), (5000, 20000), (20000, 1e12)): rand("USD %d..%d" % (a, b), (D >= 20) & (U >= a) & (U < b))
