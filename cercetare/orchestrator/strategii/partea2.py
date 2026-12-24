"""Partea 2 și 3: 8 stiluri + corelații, motor zilnic comun. python3 partea2.py -> rezultat_p2.json (după partea1.py)"""
import json, os, sys, warnings
import numpy as np, pandas as pd
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [A, "/home/claude/orch/strategii/copie"]
from pariuai.directia_lenta import STAB
from date_binance import citeste, Panou, ZI, W
from masura import sumar, an_zi, PER, m1, m2, pval, holm
warnings.simplefilter("ignore")


def pregateste():
    d, _ = citeste(STAB); P = Panou(d); z = np.load("/tmp/p1.npz"); T = z["T"]
    n, m = P.n, P.m; X = {"P": P, "T": T}
    s = np.full(n, -1); 
    for i, t in enumerate(T): s[t // ZI + 7 - P.z0: t // ZI + 14 - P.z0] = i     # ziua d folosește semnalul săptămânii i, încheiată înainte de d
    X["s"] = s; X["joi"] = (P.zile % 7 == 0) & (s >= 0)
    zU = np.zeros((n, m), bool); zL = zU.copy(); q = s >= 0; zU[q] = z["U"][s[q]]; zL[q] = z["LQ"][s[q]]; X["U"], X["LQ"], X["Us"], X["LQs"], X["w"] = zU, zL, z["U"], z["LQ"], z["w"]
    # închideri săptămânale (ultima bară din săptămână), pentru sd și randamente
    C = np.full((len(T), m), np.nan)
    for i, t in enumerate(T):
        a = t // ZI - P.z0
        for k in range(max(a, 0), a + 7): C[i] = np.where(P.bara[k], P.c[k], C[i])
    R = np.full_like(C, np.nan); R[1:] = C[1:] / C[:-1] - 1; sd = np.full_like(C, np.nan)
    for i in range(11, len(T)):
        x = R[i - 11:i + 1]; sd[i] = np.where(np.isfinite(x).sum(0) >= 10, np.nanstd(x, 0), np.nan)
    X["C"], X["sd"] = C, sd; X["r"] = P.P[1:] / P.P[:-1] - 1
    X["viu"] = np.arange(n)[:, None] <= P.ultima[None, :]
    return X


def motor(X, tinta, masca):
    """tinta[d]: ponderea dorită la deschiderea zilei d; masca[d] (zi sau zi x monedă): se tranzacționează. Poziția crește cu prețul între tranzacții.
    Fără bară nu se tranzacționează, în afară de delistare: ieșire la ultima închidere."""
    P = X["P"]; n, m = P.n, P.m; V = np.zeros((n, m)); TR = np.zeros((n, m)); v = np.zeros(m); r = np.nan_to_num(X["r"]); masca = np.broadcast_to(masca if masca.ndim == 2 else masca[:, None], (n, m))
    for d in range(n):
        nou = np.where(masca[d] & P.bara[d], tinta[d], v); nou = np.where(X["viu"][d], nou, 0.)
        TR[d] = nou - v; V[d] = nou; v = nou * (1 + r[d])
    return V, TR


def net_sapt(X, V, TR, k=1., r=None):
    r = np.nan_to_num(X["r"]) if r is None else r
    g = (V * r).sum(1); c = k * ((np.abs(TR) * np.where(X["LQ"], 10.5, 18.) * 1e-4).sum(1) + np.maximum(V, 0).sum(1) * .10 / 365)
    q = X["s"] >= 0; N = len(X["T"]); return np.bincount(X["s"][q], g[q], N), np.bincount(X["s"][q], c[q], N)


def pe_zile(X, ws):
    t = np.zeros((X["P"].n, X["P"].m)); q = X["s"] >= 0; t[q] = ws[X["s"][q]]; return t


def cincimi(scor, U, invers=False):
    """+0,5 pe cincimea de sus, -0,5 pe cea de jos"""
    w = np.zeros_like(scor)
    for i in range(len(scor)):
        j = np.flatnonzero(U[i] & np.isfinite(scor[i]))
        if len(j) < 10: continue
        k = max(1, round(len(j) / 5)); o = j[np.argsort(scor[i, j], kind="stable")]; w[i, o[-k:]] = .5 / k; w[i, o[:k]] = -.5 / k
    return -w if invers else w


def stiluri(X):
    P, C, sd, Us, U = X["P"], X["C"], X["sd"], X["Us"], X["U"]; n, m = P.n, P.m; J = X["joi"]; N = np.maximum(Us.sum(1, keepdims=True), 1); out = {}
    marime = np.where(Us, np.minimum(1, .10 / sd), 0) / N
    out["T_trend_saptamanal"] = (pe_zile(X, X["w"]), J)
    r4 = np.full_like(C, np.nan); r4[4:] = C[4:] / C[:-4] - 1; out["S1_moment_transversal"] = (pe_zile(X, cincimi(r4, Us)), J)
    # S2: c[d-1] e ultima închidere cunoscută la deschiderea lui d
    lc = np.log(pd.DataFrame(P.c).ffill(limit=6).to_numpy()); r1 = np.vstack([np.full(m, np.nan), np.diff(lc, axis=0)]); s30 = pd.DataFrame(r1).rolling(30, min_periods=20).std(ddof=0).to_numpy(); sc = np.zeros((n, m))
    for k in range(1, 6): x = np.full((n, m), np.nan); x[k:] = (lc[k:] - lc[:-k]) / (s30[k:] * k ** .5); sc += x / 5
    ieri = np.full((n, m), np.nan); ieri[1:] = np.where(P.bara[:-1], sc[:-1], np.nan); z = cincimi(ieri, U, True); t = np.zeros((n, m))
    for k in range(5): t[k:] += z[:n - k] / 5
    out["S2_revenire_1_5_zile"] = (t, np.ones(n, bool) & (X["s"] >= 0))
    # S3
    H, L, Cz = (pd.DataFrame(x) for x in (P.h, P.l, P.c)); h55, l55, h20, l20 = H.rolling(55).max().shift(1).to_numpy(), L.rolling(55).min().shift(1).to_numpy(), H.rolling(20).max().shift(1).to_numpy(), L.rolling(20).min().shift(1).to_numpy()
    pc = Cz.shift(1); tr = np.fmax(P.h - P.l, np.fmax((H - pc).abs().to_numpy(), (L - pc).abs().to_numpy())); atr = pd.DataFrame(tr).rolling(20).mean().to_numpy(); poz = np.zeros(m); pin = np.zeros(m); a0 = np.zeros(m); t = np.zeros((n, m)); M = np.zeros((n, m), bool); mz = pe_zile(X, marime)
    for d in range(1, n):
        c = P.c[d - 1]; b = P.bara[d] & P.bara[d - 1]; ies = b & (((poz > 0) & ((c < l20[d - 1]) | (c <= pin - 2 * a0))) | ((poz < 0) & ((c > h20[d - 1]) | (c >= pin + 2 * a0)))); poz[ies] = 0; poz[~X["viu"][d]] = 0
        inn = b & ~ies & (poz == 0) & U[d] & (atr[d - 1] > 0) & np.isfinite(mz[d]); sus, jos = inn & (c > h55[d - 1]), inn & (c < l55[d - 1])
        for q, sg in ((sus, 1), (jos, -1)): poz[q] = sg * mz[d][q]; pin[q] = P.o[d][q]; a0[q] = atr[d - 1][q]
        e = np.abs(poz).sum(); t[d] = poz / max(1., e); M[d] = J[d] | ies | sus | jos
    out["S3_canal_55_20_ATR"] = (t, M)
    # S4: aceeași funcție de semn, numai BTC și ETH
    w = np.zeros_like(C)
    for s in ("BTC", "ETH"):
        j = P.nume.index(s)
        for i in range(25, len(C)):
            if np.isfinite(C[i - 25:i + 1, j]).all(): w[i, j] = np.mean([np.sign(C[i, j] / C[i - k, j] - 1) for k in (2, 4, 8, 16)]) * min(1, .10 / sd[i, j]) / 2
    out["S4_trend_BTC_ETH"] = (pe_zile(X, w), J)
    # S5
    LQ = X["LQ"]; bk = np.where(LQ.any(1), np.where(LQ, np.nan_to_num(X["r"]), 0).sum(1) / np.maximum(LQ.sum(1), 1), np.nan); t = np.zeros((n, m)); prima = np.flatnonzero(np.isfinite(bk))[0]; wd = P.zile % 7
    for d in range(prima + 364, n):
        x, y = bk[prima:d], wd[prima:d]; t[d] = LQ[d] / 5 * np.sign(x[y == wd[d]].mean() - x.mean())
    out["S5_sezonalitate_zi"] = (t, X["s"] >= 0)
    out["S6_volatilitate_mica_minus_mare"] = (pe_zile(X, cincimi(sd, Us, True)), J)
    out["S7_tinere_egala"] = (pe_zile(X, Us / N), J)
    return out


ORDINE = ["T_trend_saptamanal", "S1_moment_transversal", "S2_revenire_1_5_zile", "S3_canal_55_20_ATR", "S5_sezonalitate_zi", "S6_volatilitate_mica_minus_mare", "S4_trend_BTC_ETH"]


def combinatie(X, B):
    """B: nume -> (V, TR, net săptămânal, prima săptămână activă). Alegere anuală numai din corelații trecute."""
    P, T, s = X["P"], X["T"], X["s"]; an = an_zi(T // ZI + 7); V = np.zeros((P.n, P.m)); TR = V.copy(); ales = {}; vechi = {}
    for a in np.unique(an):
        i0 = np.flatnonzero(an == a)[0]; lua = []
        for q in ORDINE:
            x, f = B[q][2], B[q][3]; st = max(i0 - 104, f)
            if i0 - st < 52: continue                                              # săptămâna i0-1 s-a încheiat la deschiderea lui i0
            if all(abs(np.corrcoef(x[max(st, B[y][3]):i0], B[y][2][max(st, B[y][3]):i0])[0, 1]) < .3 for y in lua): lua.append(q)
        if not lua and not vechi: continue
        nou = {q: 1 / len(lua) for q in lua}; dd = np.flatnonzero(np.isin(s, np.flatnonzero(an == a)))
        for q in set(nou) | set(vechi):
            al, av = nou.get(q, 0), vechi.get(q, 0); V[dd] += al * B[q][0][dd]; TR[dd] += al * B[q][1][dd]
            if al != av: TR[dd[0]] += (al - av) * (B[q][0][dd[0]] - B[q][1][dd[0]])   # mutarea capitalului se plătește pe poziția purtată
        ales[int(a)] = lua; vechi = nou
    return V, TR, ales


def evalueaza(X, V, TR):
    T, P = X["T"], X["P"]; g, c = net_sapt(X, V, TR); net = g - c; f = np.flatnonzero(np.bincount(X["s"][X["s"] >= 0], np.abs(V).sum(1)[X["s"] >= 0], len(T)) > 0)[0]; an = an_zi(T // ZI + 7); act = np.arange(len(T)) >= f
    pr = {k: sumar(net[act & (an >= a) & (an <= b)]) for k, (a, b) in PER.items()}; o = {"total": sumar(net[act]), "brut_pct_an": round(5200 * g[act].mean(), 1), "cost_pct_an": round(5200 * c[act].mean(), 1), "perioade": pr, "pe_an_pct": {int(a): round(100 * net[act & (an == a)].sum(), 1) for a in np.unique(an[act])}}
    zi = X["s"] >= f; o["expunere_medie"] = round(float(np.abs(V[zi]).sum(1).mean()), 3); o["expunere_neta"] = round(float(V[zi].sum(1).mean()), 3); o["rulaj_x_an"] = round(float(np.abs(TR[zi]).sum() / zi.sum() * 365), 1)
    per = np.digitize(an_zi(P.zile[zi]), [2021, 2024]); s1, r1 = m1(V[zi], X["r"][zi], (X["U"] | (V != 0))[zi], per); assert abs(r1 - g[act].sum()) < 1e-6
    o["peste_M1_pct"] = round(100 * float((s1 < r1 - 1e-12).mean()), 1); o["peste_M2_pct"] = round(100 * float((m2(g[act], c[act]) < net[act].mean()).mean()), 1)
    # întârziere de o zi: aceleași poziții, mutate cu o zi
    V1, T1 = np.vstack([np.zeros(P.m), V[:-1]]), np.vstack([np.zeros(P.m), TR[:-1]]); g1, c1 = net_sapt(X, V1, T1); o["intarziere_1_zi"] = {k: sumar((g1 - c1)[act])[k] for k in ("net_pct_an", "t")}
    o["LONG_brut_pct_an"] = round(5200 * net_sapt(X, np.maximum(V, 0), TR)[0][act].mean(), 1); o["SHORT_brut_pct_an"] = round(5200 * net_sapt(X, np.minimum(V, 0), TR)[0][act].mean(), 1)
    return o, net, int(f)


def main():
    X = pregateste(); rez = {}; B = {}
    for q, (t, M) in stiluri(X).items():
        assert np.abs(t).sum(1).max() <= 1 + 1e-9, q
        V, TR = motor(X, t, M); rez[q], net, f = evalueaza(X, V, TR); B[q] = (V, TR, net, f); print(q, flush=True)
    V, TR, ales = combinatie(X, B); rez["S8_combinatie"], net, f = evalueaza(X, V, TR); rez["S8_combinatie"]["alese"] = ales; B["S8_combinatie"] = (V, TR, net, f)
    h = holm({q: pval(v["total"]["t"]) for q, v in rez.items()})
    for q, v in rez.items():
        p = [v["perioade"][k].get("net_pct_an", -1) for k in PER]; v["p_holm"] = h[q]
        v["conditii"] = {"net_pozitiv": v["total"]["net_pct_an"] > 0, "t_3_sau_holm": v["total"]["net_pct_an"] > 0 and (v["total"]["t"] >= 3 or h[q] < .05), "M1_95": v["peste_M1_pct"] >= 95, "M2_95": v["peste_M2_pct"] >= 95, "perioade": sum(x > 0 for x in p) >= 2 and p[2] > 0}; v["conditii"] = {k: bool(x) for k, x in v["conditii"].items()}; v["trece"] = all(v["conditii"].values())
    f = max(b[3] for b in B.values()); K = list(B); cr = np.corrcoef([B[q][2][f:] for q in K]); an = an_zi(X["T"] // ZI + 7)
    c24 = np.corrcoef([B[q][2][an >= 2024] for q in K])
    json.dump({"stiluri": rez, "corelatii_saptamanale": {"saptamani": len(X["T"]) - f, "ordine": K, "tot": np.round(cr, 2).tolist(), "din_2024": np.round(c24, 2).tolist()}}, open(os.path.join(A, "rezultat_p2.json"), "w"), ensure_ascii=False, indent=1)
    np.savez_compressed("/tmp/p2.npz", **{q: b[2] for q, b in B.items()})


if __name__ == "__main__":
    main()
