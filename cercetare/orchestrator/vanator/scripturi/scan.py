"""Descriptiv DEV: ORICE clipă (nu numai după o săritură) în care, după toate costurile, diferența până la F e >= m și încă e acolo după d ms. Baza: 2 min și 60 min. Flux (65 piețe) și registru (5 zile-piață)."""
from lovitura import *
import variante_flux as V, pe_registru as PR, glob, sys
from model_flux import judeca
def scan(p, F, d, m, H=120, pas=100, Hm=300000):
    n = p.n; g = np.arange(120000, F.T - Hm - 70000, pas); b = p.b if H == 120 else baza(F, n, H, "bi" if p.are_b else "mk")[0]; i = np.minimum(g // 1000, len(b) - 1); Fc = la(p.tr, p.r, g) * np.exp(b[i] / 1e4); a, q = la(p.tq, p.ask, g), la(p.tq, p.bid, g); ok = F.bun(n, g, 120000) & (la(p.tq, p.ok.astype(float), g) == 1); O = []
    for s, P in ((1, a), (-1, q)):
        e = s * 1e4 * np.log(Fc / P) - 12 - p.S[i] / 2; k = np.flatnonzero(ok & (e >= m)); u = -10**12; T = []
        for j in k:
            if g[j] - u >= 15000: T.append(j); u = g[j]
        if not T: continue
        T = np.array(T); r = judeca(p, g[T], np.full(len(T), s), d, 10000, 60000, Hm); O += [(n, int(g[T[x]]), s, float(e[T[x]]), bool(r[0][x] > 0), r[1][x], r[2][x], r[3][x]) for x in range(len(T))]
    return O
def arata(nume, O, zile):
    U = [o for o in O if o[4]]; c = lambda k: np.array([o[k] for o in U]); med = lambda k: "%.1f" % np.nanmean(c(k)) if U else "-"; pl = lambda k: "%.0f%%" % (100 * np.nanmean(c(k) > 0)) if U else "-"; print("%-46s ocazii %5d (%.1f/zi-piață), încă acolo %4d | net 10 s %s (%s), 60 s %s (%s), în așteptare 300 s %s (%s) | piețe %s" % (nume, len(O), len(O) / zile, len(U), med(5), pl(5), med(6), pl(6), med(7), pl(7), sorted({o[0] for o in U})[:8]))
if __name__ == "__main__":
    F = Flux(AICI / "flux_dev.npz"); PF = {n: Piata(F, n) for n in F.nume}; RG = []
    for f in sorted(glob.glob("<lucru>/s_formator/lucru/ordine/PF_*.npz")): G = PR.Reg(f); RG.append((G, Piata(G, G.nume[0])))
    for H in (120, 3600):
        for m in (0, 5, 10, 20):
            for d in (50, 278, 500): arata("flux, baza %d min, m %d, d %d" % (H // 60, m, d), [o for n in F.nume for o in scan(PF[n], F, d, m, H)], 68 * 5.7 / 24)
        for m in (0, 5, 10, 20):
            for d in (50, 278, 500): arata("registru, baza %d min, m %d, d %d" % (H // 60, m, d), [o for G, p in RG for o in scan(p, G, d, m, H)], 5)
