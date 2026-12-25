"""A4, A5: prag potrivit pentru ieșirea în așteptare. Flux DEV și registru."""
from lovitura import *
import variante_flux as V, pe_registru as PR, glob, sys, pickle, tabel_f
from model_flux import judeca
def semnal(p, J0, m):
    x = p.F.P[p.n]; k = ~x["bA"]; tb, b = x["tb"][k], x["bi"][k]
    if not p.are_b or not len(tb): return np.zeros(0, "i8"), np.zeros(0)
    J = 1e4 * np.log(b / la(x["tb"], x["bi"], tb - 1000)); c = np.flatnonzero(np.abs(J) >= J0); c = c[p.F.bun(p.n, tb[c])]; i = np.minimum(tb[c] // 1000, len(p.b) - 1); s = np.sign(J[c]); mid = (la(p.tq, p.ask, tb[c]) + la(p.tq, p.bid, tb[c])) / 2; e = s * 1e4 * np.log(b[c] * np.exp(p.b[i] / 1e4) / mid); g = np.isfinite(e) & (e >= m); t, s = tb[c][g], s[g]; o = []; u = -10**12
    for j in range(len(t)):
        if t[j] - u >= 65000: o.append(j); u = t[j]
    return t[o].astype("i8"), s[o]
def ruleaza(L, D, eticheta, zile):
    for nume, J0, m in (("A4", 5, 10), ("A5", 10, 15)):
        for R, d in D.items():
            O = []
            for p in L:
                t, s = semnal(p, J0, m); k = t + 70000 < p.F.T; t, s = t[k], s[k]
                if not len(t): continue
                a = judeca(p, t, s, d); b = judeca(p, t, s, d, egal=1); O += [(p.n, int(t[j]) + p.F.t0, a[0][j] > 0, a[3][j], b[3][j], a[2][j]) for j in range(len(t))]
            U = [o for o in O if o[2]]; f = lambda k: np.array([o[k] for o in U]); g = np.array([o[1] // 300000 for o in U])
            if len(U) > 2: y = f(3); mm = y.mean(); u, i = np.unique(g, return_inverse=True); tt = mm / (np.sqrt((np.bincount(i, y - mm) ** 2).sum()) / len(y)); print("%-9s %s R=%4s: ocazii %4d (%.1f/zi-piață), umplute %4d | în așteptare strict %6.1f (t %.1f, pe plus %.0f%%), la preț egal %6.1f, imediat 60 s %6.1f" % (eticheta, nume, R, len(O), len(O) / zile, len(U), mm, tt, 100 * (y > 0).mean(), f(4).mean(), f(5).mean()))
            else: print("%-9s %s R=%4s: ocazii %d, umplute %d %s" % (eticheta, nume, R, len(O), len(U), [round(float(o[3]), 1) for o in U]))
if __name__ == "__main__":
    F = Flux(AICI / "flux_dev.npz"); ruleaza([Piata(F, n) for n in F.nume if n not in FARA_B], {"150": -62, "250": 38, "500": 288, "1000": 788}, "flux", 65 * 5.7 / 24)
    L = []
    for f in sorted(glob.glob("<lucru>/s_formator/lucru/ordine/PF_*.npz")): G = PR.Reg(f); L.append(Piata(G, G.nume[0]))
    ruleaza(L, {"50": 50, "150": 150, "250": 250, "500": 500, "1000": 1000}, "registru", 5)
