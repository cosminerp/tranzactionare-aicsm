"""Verificări după rezultat. Nimic de aici nu poate promova o strategie. python3 verificari.py -> verificari.json"""
import json, os, sys
import numpy as np
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [A, "/home/claude/orch/strategii/copie"]
import partea1 as p1, partea2 as p2
from date_binance import ZI, W
from masura import sumar, an_zi, PER, pval
from pariuai.directia_lenta import tinte
R = {}; X = p2.pregateste(); P, T = X["P"], X["T"]; S0 = p2.stiluri(X); rnd = np.random.default_rng(1)
# 1. viitorul stricat intenționat: țintele de dinainte trebuie să rămână identice
dif = {}
for D in (900, 1700, 2500, 3100):
    D += (4 - (P.z0 + D)) % 7                                   # zi care nu e joi, ca să fie și săptămână neterminată
    Pr = [P.o.copy(), P.h.copy(), P.l.copy(), P.c.copy(), P.v.copy()]
    f = np.exp(rnd.normal(0, .3, (P.n - D, P.m)))
    for a in (P.o, P.h, P.l, P.c): a[D:] *= f
    P.v[D:] *= f; w0, U0, L0 = X["w"], X["Us"], X["LQs"]; Db = P.saptamani(0)
    w1, U1, L1 = p1.ponderi(Db, P.nume, [int(t) for t in T]); np.savez("/tmp/strica.npz", w=w1, U=U1, LQ=L1, T=T)
    c = np.load
    X2 = dict(X); s = X["s"]; q = s >= 0; X2["w"], X2["Us"] = w1, U1; u = np.zeros((P.n, P.m), bool); l = u.copy(); u[q] = U1[s[q]]; l[q] = L1[s[q]]; X2["U"], X2["LQ"] = u, l
    cf = np.vstack([np.full(P.m, np.nan), P.c[:-1]]); Pp = np.where(P.bara, P.o, np.where(np.isfinite(P.P[:-1]), P.P[:-1], np.nan)); Pp = np.vstack([Pp, P.c[-1]]); X2["r"] = Pp[1:] / Pp[:-1] - 1
    C = X["C"].copy()
    for i, t in enumerate(T):
        a = t // ZI - P.z0
        if a + 7 > D:
            C[i] = np.nan
            for k in range(max(a, 0), a + 7): C[i] = np.where(P.bara[k], P.c[k], C[i])
    rr = np.full_like(C, np.nan); rr[1:] = C[1:] / C[:-1] - 1; sd = np.full_like(C, np.nan)
    for i in range(11, len(T)): x = rr[i - 11:i + 1]; sd[i] = np.where(np.isfinite(x).sum(0) >= 10, np.nanstd(x, 0), np.nan)
    X2["C"], X2["sd"] = C, sd; S1 = p2.stiluri(X2)
    dif[D] = {k: [float(np.nanmax(np.abs(S0[k][0][:D + 1] - S1[k][0][:D + 1]))), float(np.nanmax(np.abs(S0[k][0][D + 8:] - S1[k][0][D + 8:])))] for k in S0}
    P.o[:], P.h[:], P.l[:], P.c[:], P.v[:] = Pr
R["fara_viitor"] = {"explicatie": "[diferența maximă până la ziua stricată inclusiv (trebuie 0), diferența după (trebuie >0, altfel testul nu simte nimic)]", "max": {k: [max(v[k][0] for v in dif.values()), max(v[k][1] for v in dif.values())] for k in S0}}
# 2. delistări prinse în poziție
z = np.load("/tmp/p1.npz"); Y, dl = p1.Y_binance(P, [int(t) for t in T]); w = z["w"]
R["delistari"] = [{"moneda": P.nume[j], "saptamana": str(np.datetime64(int(T[i]) // ZI + 7, "D")), "pondere_pct": round(100 * w[i, j], 2), "randament_pct": round(100 * Y[i, j], 1)} for i, j in zip(*np.nonzero(dl & (w != 0)))]
# 3. S4: întârziere, alte zile de început, întârzieri Newey-West; post-hoc
an = an_zi(T // ZI + 7); ws = np.zeros_like(w); q = X["s"] >= 0
j = X["joi"]; ws[X["s"][j]] = S0["S4_trend_BTC_ETH"][0][j]; bt = [P.nume.index("BTC"), P.nume.index("ETH")]; act = (np.abs(ws).sum(1) > 0).cumsum() > 0; LQ = np.zeros_like(z["LQ"]); LQ[:, bt] = True
o = {}
for d in range(0, 8):
    y, _ = p1.Y_binance(P, [int(t) for t in T], d); a = act & (T // ZI + 14 + d - P.z0 <= P.n); g, c = p1.cont(ws, LQ, y); x = (g - c).sum(1); o[d] = {"total": sumar(x[a]), "perioade": {k: sumar(x[a & (an >= u) & (an <= b)]).get("net_pct_an") for k, (u, b) in PER.items()}}
R["S4_intarziere_zile"] = o; g, c = p1.cont(ws, LQ, Y); x = (g - c).sum(1)[act]; R["S4_t_dupa_intarzieri_NW"] = {l: sumar(x, l)["t"] for l in (0, 4, 8, 13)}; R["S4_fara_10_cele_mai_bune"] = sumar(x[x < np.sort(x)[-10]])
oo = {}
for h in range(1, 7):
    Th = [(int(k) * 7 + h) * ZI for k in range(-(-(P.z0 - h) // 7), (P.z1 + 1 - h) // 7 - 1)]; Dh = P.saptamani(h); wh = np.zeros((len(Th), P.m))
    for i, t in enumerate(Th):
        for q_ in bt:
            b = Dh[P.nume[q_]]
            if i >= 25 and all(t - k * W in b for k in range(26)):
                cc = [b[t - k * W][0] for k in range(13)]; sdv = np.std([cc[k] / cc[k + 1] - 1 for k in range(12)]); wh[i, q_] = np.mean([np.sign(b[t][0] / b[t - k * W][0] - 1) for k in (2, 4, 8, 16)]) * min(1, .1 / sdv) / 2
    yh, _ = p1.Y_binance(P, Th); g, c = p1.cont(wh, np.ones_like(wh, bool), yh); a = (np.abs(wh).sum(1) > 0).cumsum() > 0; m = an_zi(np.array(Th) // ZI + 7); v = (g - c).sum(1); oo[h] = {"total": sumar(v[a]), "perioade": {k: sumar(v[a & (m >= u) & (m <= b)]).get("net_pct_an") for k, (u, b) in PER.items()}}
R["S4_alta_zi_de_inceput"] = oo
# 4. combinații alese DUPĂ ce s-au văzut cifrele: numai ilustrare
n = np.load("/tmp/p2.npz"); f = 60; B = {k: n[k] for k in n.files}; act2 = np.arange(len(T)) >= max(int(np.flatnonzero(B[k])[0]) for k in ("T_trend_saptamanal", "S6_volatilitate_mica_minus_mare", "S4_trend_BTC_ETH"))
R["combinatii_ilustrative_post_hoc"] = {" + ".join(k): {"total": sumar(np.mean([B[y] for y in k], 0)[act2]), "perioade": {p: sumar(np.mean([B[y] for y in k], 0)[act2 & (an >= u) & (an <= b)]).get("net_pct_an") for p, (u, b) in PER.items()}} for k in (("T_trend_saptamanal",), ("T_trend_saptamanal", "S4_trend_BTC_ETH"), ("T_trend_saptamanal", "S6_volatilitate_mica_minus_mare"), ("T_trend_saptamanal", "S4_trend_BTC_ETH", "S6_volatilitate_mica_minus_mare"))}
r = json.load(open(os.path.join(A, "rezultat_p2.json")))["stiluri"]; p = {k: pval(v["total"]["t"]) / 2 if v["total"]["t"] > 0 else 1 - pval(v["total"]["t"]) / 2 for k, v in r.items()}
from masura import holm
R["holm_unilateral_numai_informativ"] = holm(p)
s = B["S2_revenire_1_5_zile"]; R["S2_nota"] = "brutul negativ înseamnă că mișcarea de 1-5 zile continuă; inversul ar avea brut +28,8 și cost circa 24, deci net circa +4%/an, insuficient; nenumărat ca variantă"
json.dump(R, open(os.path.join(A, "verificari.json"), "w"), ensure_ascii=False, indent=1)
print(json.dumps(R["fara_viitor"]["max"])); print(R["delistari"]); [print("int", k, v) for k, v in R["S4_intarziere_zile"].items()]; [print("zi", k, v) for k, v in oo.items()]; print(R["S4_t_dupa_intarzieri_NW"], R["S4_fara_10_cele_mai_bune"]); [print(k, v) for k, v in R["combinatii_ilustrative_post_hoc"].items()]; print(R["holm_unilateral_numai_informativ"])
