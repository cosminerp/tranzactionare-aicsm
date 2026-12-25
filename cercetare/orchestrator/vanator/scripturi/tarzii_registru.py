"""Loviturile târzii găsite din execuții (F din marcaj, bază de 10 min) față de registrul adevărat: mai era prețul bun după F-ul făcut din mijlocul registrului? Și: ce ar fi ieșit pentru noi la 500 ms?"""
from lovitura import *
import pe_registru as PR, glob, pandas as pd
D = pd.read_pickle(AICI / "tarzii.pkl"); L = []
for f in sorted(glob.glob("<lucru>/s_formator/lucru/ordine/PF_*.npz")):
    G = PR.Reg(f); n = G.nume[0]; p = Piata(G, n); X = D[(D.n == n) & (D.z == G.zi)]
    for _, o in X.iterrows():
        t = int(o.t - G.t0); 
        if t < 200000 or t > G.T - 100000: continue
        s = 1 if o.J > 0 else -1
        # sensul loviturii = sensul săriturii; J e pus în direcția ei, deci îl iau din tranzacție
        k = np.flatnonzero(np.abs(p.tt - t) <= 0); s = int(p.st[k[0]]) if len(k) else s; b0, a0, ok = p.bbo(t - 1); P = a0 if s > 0 else b0; F2 = p.F_la(t - 1); S = p.S[min(t // 1000, len(p.S) - 1)]; L.append((n, G.zi, int(o["dt"]), round(o.dif, 1), round(float(s * 1e4 * np.log(F2 / P) - 12 - S / 2), 1), round(float((a0 - b0) / (a0 + b0) * 2e4), 1), round(float(S), 1), round(o.n60, 1)))
R = pd.DataFrame(L, columns=["n", "zi", "ms", "dif_din_marcaj", "dif_din_registru", "spread_acum", "spread_obisnuit", "net60"]); print(len(R)); print(R.groupby("n")[["dif_din_marcaj", "dif_din_registru", "spread_acum", "spread_obisnuit", "net60"]].agg(["mean", "size"]).round(1).iloc[:, [0, 1, 2, 4, 6, 8]]); print("câte aveau diferența >= 0 și după registru:", (R.dif_din_registru >= 0).sum(), "din", len(R)); print(R[R.dif_din_registru >= -5])
# o dată pe zi-piață, media egală, cu erori pe zile, pentru toate cele 19 zile
for J0 in (20, 30, 40):
    Y = D[D.J >= J0]
    for c in ("nF", "n10", "n60", "n300"):
        y = Y[c].dropna(); m = y.mean(); u, i = np.unique(Y.z[y.index], return_inverse=True); se = np.sqrt((np.bincount(i, y - m) ** 2).sum()) / len(y); print("J>=%d %s: n=%d (%.1f/zi pe 16 piețe) net %.1f pb, t pe zile %.1f, mediana %.1f, fără cele mai bune 5%%: %.1f" % (J0, c, len(y), len(y) / 19, m, m / se, y.median(), y[y < y.quantile(.95)].mean()))
