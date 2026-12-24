"""Verificări: execuția pe exemple socotite de mână, o a doua implementare lentă, fără privit în viitor, volatilitatea față de niveluri.py."""
import math, os, sys
import numpy as np
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [A, os.path.join(A, "..", "copie")]
import partea1 as p
from date_binance import citeste, Panou, ZI


def caz(o, h, l, c, sens, js, jt=None):
    B = np.ones((4, 1, 7, 1)); B[:, 0, :len(o), 0] = [o, h, l, c]; Y = np.array([[c[-1] - 1.]]); q = lambda x: None if x is None else np.array([[x]])
    y, z, f = p.iesiri(B, Y, np.array([[float(sens)]]), q(js), q(jt)); return round(float(y[0, 0]), 6), int(z[0, 0]), int(f[0, 0])


def test_executie():
    assert caz([1, .95], [1.02, .97], [.96, .85], [.95, .9], 1, .9) == (-.1, 1, 1)                # la nivel
    assert caz([1, .8], [1.02, .95], [.96, .75], [.95, .9], 1, .9) == (-.2, 1, 1)                 # deschidere mai rea
    assert caz([1, 1.3], [1.05, 1.4], [.9, 1.2], [1.0, 1.25], -1, 1.1) == (.3, 1, 1)              # SHORT, salt
    assert caz([1], [1.2], [.8], [1.1], 1, .9, 1.1) == (-.1, 0, 1)                                # ambele: cazul rău
    assert caz([1, 1.2], [1.05, 1.3], [.99, 1.1], [1.04, 1.2], 1, .9, 1.1) == (.1, 1, 2)          # ținta nu ia saltul bun


def test_date_reale():
    P = Panou(citeste(p.STAB)[0]); T, w, tr, U, LQ, sd = p.baza(P); B, Y = p.bare(P, T); v, _ = p.har(P); s7 = np.sign(w); v7 = v[T // ZI + 6 - P.z0]; v7 = np.where(np.isfinite(v7), v7, sd)
    js = np.exp(-2 * s7 * np.where(U, v7, 0)); jt = 1 / js; y, z, f = p.iesiri(B, Y, s7, js, jt); g, c = p.cont(w, LQ, y, z, f); rapid = (g - c).sum(1)
    tinut, lent = {}, []                                                                         # a doua implementare: buclă pe tranzacții
    for i, t in enumerate(T):
        a = int(t // ZI + 7 - P.z0); tot, nou = 0., {}
        for j in np.flatnonzero((w[i] != 0) | np.isin(np.arange(P.m), list(tinut))):
            x = float(w[i, j]); hs = 2.5e-4 if LQ[i, j] else 1e-3; tot -= abs(x - tinut.get(j, 0.)) * (8e-4 + hs); nou[j] = x
            if not x: del nou[j]; continue
            zile, intrat = 7, bool(P.bara[a, j]); S = P.P[a, j]; pret = P.P[min(a + 7, P.n), j]
            if intrat:
                st, ti = S * js[i, j], S * jt[i, j]
                for d in range(a, min(a + 7, P.n)):
                    if not P.bara[d, j]: continue
                    o, h, l = P.o[d, j], P.h[d, j], P.l[d, j]
                    if (x > 0 and l <= st) or (x < 0 and h >= st):
                        pret = (min if x > 0 else max)(o, st); tot -= abs(x) * (5e-4 + 2 * (3e-4 + hs)); zile = d - a + 1; del nou[j]; break
                    if (x > 0 and h >= ti) or (x < 0 and l <= ti):
                        pret = ti; tot -= abs(x) * (8e-4 + hs); zile = d - a + 1; del nou[j]; break
                tot += x * (pret / S - 1)
            tot -= max(x, 0) * .10 / 52 * zile / 7
        tinut = nou; lent.append(tot)
    assert np.abs(np.array(lent) - rapid).max() < 1e-9, np.abs(np.array(lent) - rapid).max()
    # viitorul stricat: vol și stopurile de dinainte rămân identice
    D = 2500; k = np.random.default_rng(1).lognormal(0, .3, (P.n - D, P.m)); 
    for x in (P.o, P.h, P.l, P.c, P.v): x[D:] *= k
    P.h[D:] *= 1.2; v2, _ = p.har(P); assert np.array_equal(v[:D], v2[:D], equal_nan=True) and not np.array_equal(v[D:], v2[D:], equal_nan=True)


def test_vol_ca_in_aplicatie():
    from pariuai.grafic.niveluri import niveluri
    P = Panou(citeste(p.STAB)[0]); v, _ = p.har(P); r = []
    for s in ("BTC", "ETH", "SOL", "DOGE", "ADA"):
        j = P.nume.index(s); x = P.n - 60; b = [(int(P.zile[d]) * ZI * 1000, P.o[d, j], P.h[d, j], P.l[d, j], P.c[d, j], P.v[d, j]) for d in range(x - 399, x + 1)]; r.append(v[x, j] / niveluri(b)["vol"]["7z"])
    print("vol studiu / vol aplicație", np.round(r, 3)); assert max(abs(math.log(q)) for q in r) < .1


def test_orar():
    """partea 3 față de o buclă simplă, pe o serie fabricată cu salturi"""
    import pandas as pd, partea3 as q
    from pariuai.risk import stop_distance
    r = np.random.default_rng(3); n = 3000; c = 100 * np.exp(np.cumsum(r.normal(0, .01, n))); o = np.r_[100, c[:-1]] * np.exp(r.normal(0, .004, n)); h = np.maximum(o, c) * np.exp(np.abs(r.normal(0, .005, n))); l = np.minimum(o, c) / np.exp(np.abs(r.normal(0, .005, n)))
    t = 1_609_459_200_000 + np.arange(n) * 3_600_000; X = q.simuleaza(pd.DataFrame({"b": "X", "ts": t, "o": o, "h": h, "l": l, "c": c, "vol_usd": 1e6})); X["net"] = X.brut - X.norm - X["sup"] - X.fin; nr = goluri = 0
    for x in X.iloc[r.integers(0, len(X), 1500)].itertuples():
        e = int((x.t - t[0]) // 3_600_000); tr = [max(h[i], c[i - 1]) - min(l[i], c[i - 1]) for i in range(e - 14, e)]; a = np.mean(tr) / c[e - 1]; vol = np.std(np.diff(np.log(c[e - 25:e])), ddof=1)
        sd = stop_distance(a, vol, 6, float(x.m)); s = int(x.s); hs = 2.5e-4 if x.norm < 3e-3 else 1e-3; niv = o[e] * (1 - s * sd); pret, k, sup = c[e + x.H - 1], x.H, 0
        for i in range(e, e + x.H):
            if (l[i] <= niv) if s > 0 else (h[i] >= niv):
                pret = min(niv, o[i]) if s > 0 else max(niv, o[i]); k, sup = i - e + 1, 3e-4 + hs; goluri += pret != niv; break
        net = s * (pret / o[e] - 1) - 2 * (8e-4 + hs) - sup - (.1 * k / 8760 if s > 0 else 0); assert abs(net - x.net) < 1e-6, (net, x); nr += 1
    print("orar:", nr, "intrări verificate, din care cu salt peste stop:", goluri); assert goluri > 5


if __name__ == "__main__":
    test_executie(); print("execuție ok", flush=True); test_vol_ca_in_aplicatie(); test_orar(); test_date_reale(); print("a doua implementare și viitorul stricat: ok")
