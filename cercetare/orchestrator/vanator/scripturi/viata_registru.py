"""Descriptiv: aceeași curbă pe registrul întreg (ore de bursă la ambele, deci reacția R se citește direct). 5 zile-piață din DEV."""
from baza import *
import glob, json
I = {a["symbol"]: a["tickSize"] for a in json.load(open("<lucru>/date/kraken_instrumente.json"))}
R_ = [-500, -100, 0, 50, 100, 120, 150, 200, 250, 500, 1000, 2000, 5000, 10000, 60000]
def incarca(f):
    z = np.load(f); r = {k: z[k] for k in z.files}; n = f.split("PF_")[1].split("USD_")[0]; pas = I["PF_%sUSD" % n]; sc = 1.0; return n, r, pas
if __name__ == "__main__":
    TOT = {}
    for f in sorted(glob.glob("<lucru>/s_formator/lucru/ordine/PF_*.npz")):
        n, r, pas = incarca(f); t, bb, ba = r["rt"], r["bb"] * pas, r["ba"] * pas; ok = (r["bb"] > 0) & (r["ba"] > r["bb"]); nt, pr = r["nt"], r["np"]; T0 = max(t[0], nt[0]); T1 = min(t[-1], nt[-1])
        print("\n", n, f[-14:-4], "rânduri", len(t), "Binance", len(nt), "ore", round((T1 - T0) / 3.6e6, 1), "spread median pb", round(float(np.median((ba[ok] - bb[ok]) / bb[ok] * 1e4)), 1))
        g = np.arange(T0 // 1000 + 1, T1 // 1000) * 1000; mid = (la(t, bb, g) + la(t, ba, g)) / 2; y = 1e4 * np.log(mid / la(nt, pr, g)); y[la(t, ok.astype(float), g) != 1] = np.nan; b = np.r_[np.nan, np.nan, ema(y, 120)[:-2]]
        for J0 in (10, 20):
            J = 1e4 * np.log(pr / la(nt, pr, nt - 1000)); c = np.flatnonzero((np.abs(J) >= J0) & (nt > T0 + 600000) & (nt < T1 - 70000)); o = []; u = -10**15
            for i in c:
                if nt[i] - u >= 5000: o.append(i); u = nt[i]
            if len(o) < 5: continue
            o = np.array(o); te, s = nt[o], np.sign(J[o]); Fc = pr[o] * np.exp(b[(te - g[0]) // 1000] / 1e4); G = np.array([s * 1e4 * np.log(Fc / np.where(s > 0, la(t, ba, te + d), la(t, bb, te + d))) for d in R_]).T; M0 = (la(t, bb, te - 1500) + la(t, ba, te - 1500)) / 2; M = np.array([s * 1e4 * np.log((la(t, bb, te + d) + la(t, ba, te + d)) / 2 / M0) for d in R_]).T
            k = np.isfinite(G).all(1) & np.isfinite(M).all(1); G, M = G[k], M[k]; TOT.setdefault(J0, []).append((G, M))
            print("  J0 %d: %d ocazii; R: %s" % (J0, k.sum(), R_)); print("    mijlocul Kraken ", np.round(M.mean(0), 1)); print("    diferența medie ", np.round(G.mean(0), 1)); print("    %% cu dif >= 12 pb", np.round(100 * (G >= 12).mean(0), 1))
    for J0, L in TOT.items():
        G = np.concatenate([a for a, _ in L]); M = np.concatenate([a for _, a in L]); print("\nTOATE J0", J0, len(G)); print("  R                ", R_); print("  mijlocul Kraken  ", np.round(M.mean(0), 1)); print("  diferența medie  ", np.round(G.mean(0), 1))
        for q in (12, 20): print("  %% cu dif >= %d   " % q, np.round(100 * (G >= q).mean(0), 1))
