"""Descriptiv (nu e variantă): cât de repede urmează Kraken o săritură Binance și cât rămâne din diferență, pe orele DEV ale fluxului. Ore: ceasul nostru."""
from baza import *
import sys
F = Flux(AICI / "flux_dev.npz"); TAU = [-1000, -500, -240, -100, 0, 38, 100, 150, 288, 500, 788, 1000, 2000, 5000, 10000, 30000, 60000]
def evenimente(n, J0, w=1000, pauza=5000):
    """Prima clipă în care |mișcarea Binance pe w ms| trece de J0; apoi pauză (aceeași mișcare nu se numără de două ori)."""
    x = F.P[n]; k = ~x["bA"]; tb, b = x["tb"][k], x["bi"][k]; J = 1e4 * np.log(b / la(x["tb"], x["bi"], tb - w)); c = np.flatnonzero(np.abs(J) >= J0); c = c[F.bun(n, tb[c])]; o = []; u = -10**12
    for i in c:
        if tb[i] - u >= pauza: o.append(i); u = tb[i]
    return tb[o], np.sign(J[o]), np.abs(J[o])
R = {}; PRINCIPAL = __name__ == "__main__"
for J0 in ((5, 10, 20) if PRINCIPAL else ()):
    E = []
    for n in F.nume:
        if n in FARA_B: continue
        t, s, J = evenimente(n, J0)
        if not len(t): continue
        x = F.P[n]; b, y, mid, r = baza(F, n, 120); bz = b[np.minimum(t // 1000, len(b) - 1)]; Fc = la(x["tb"], x["bi"], t) * np.exp(bz / 1e4)
        bid0, ask0 = la(x["tq"], x["bid"], t), la(x["tq"], x["ask"], t); m0 = (bid0 + ask0) / 2; sp = (ask0 - bid0) / m0 * 1e4
        M = np.array([s * 1e4 * np.log((la(x["tq"], x["bid"], t + d) + la(x["tq"], x["ask"], t + d)) / 2 / la(x["tq"], x["bid"], t - 1500) * la(x["tq"], x["bid"], t - 1500) / ((la(x["tq"], x["bid"], t - 1500) + la(x["tq"], x["ask"], t - 1500)) / 2)) for d in TAU]).T
        FB = s * 1e4 * np.log(Fc / ((la(x["tq"], x["bid"], t - 1500) + la(x["tq"], x["ask"], t - 1500)) / 2))
        # diferența rămasă până la prețul de lovit, în timp: F(t) fix față de ask/bid la t+d
        G = np.array([s * 1e4 * np.log(Fc / np.where(s > 0, la(x["tq"], x["ask"], t + d), la(x["tq"], x["bid"], t + d))) for d in TAU]).T
        ok = np.isfinite(M).all(1) & np.isfinite(G).all(1) & (t + 60000 < F.T); E += [(n, t[i], J[i], sp[i], FB[i], M[i], G[i]) for i in np.flatnonzero(ok)]
    R[J0] = E; a = np.array([e[5] for e in E]); g = np.array([e[6] for e in E]); J = np.array([e[2] for e in E]); print("\n|mișcare Binance 1 s| >= %d pb: %d ocazii (%.0f pe zi-flux de 5,7 h), %d piețe; mișcare mediană %.1f pb, spread median %.1f pb, F față de mijlocul de dinainte: %.1f" % (J0, len(E), len(E), len({e[0] for e in E}), np.median(J), np.median([e[3] for e in E]), np.mean([e[4] for e in E])))
    print("  ms de la clipa în care am văzut săritura:", TAU); print("  mijlocul Kraken, pb în direcția săriturii: ", np.round(a.mean(0), 1)); print("  diferența până la prețul de lovit, medie:   ", np.round(g.mean(0), 1)); print("  câte au diferența >= 10 pb (%):              ", np.round(100 * (g >= 10).mean(0), 1)); print("  câte au diferența >= 20 pb (%):              ", np.round(100 * (g >= 20).mean(0), 1))
