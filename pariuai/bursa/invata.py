"""Cum învață o rețea nouă pentru contul „Bursa”: nu „sus sau jos”, ci direct banii rămași după costuri, pe toate zilele din 1993 până ieri și pe toate fondurile la un loc.

Poziția fiecărui fond = răspunsul rețelei (între −1 și 1) × mărimea lui din ziua aceea; câștigul, de la deschiderea de mâine la cea de poimâine, peste dobândă, minus costurile ×1,25 pentru fiecare schimbare. Se urcă raportul dintre
câștigul mediu și mișcarea lui pe trei sferturi din bucăți de 45 de zile, trase la sorți; restul bucăților și un sfert din neuroni lipsesc la fiecare pas, ca rețeaua să nu învețe pe de rost. Rețeta e cea din studiu, neschimbată."""
from __future__ import annotations

import numpy as np

from . import calcul as C
from .cont import cost

PASI, H1, H2, LIPSESC, SCADE, PAS, COST_ORI, BUCATA = 400, 32, 16, .25, 1e-3, 3e-3, 1.25, 45
F = np.float32


def exemple(m: dict) -> dict:
    """Din masă: ce vede rețeaua în fiecare zi, mărimea, câștigul de după și costul. Ultimele două zile n-au încă urmare."""
    a = C.pd.DataFrame(m["a"]).ffill(limit=5).to_numpy()
    n, N = a.shape
    o, r = np.where(np.isfinite(m["o"]), m["o"], a), np.zeros((n, N))
    with np.errstate(invalid="ignore", divide="ignore"):
        r[:n - 2] = np.clip(np.nan_to_num(o[2:] / o[1:-1] - 1), -.5, .5)
    sc = C.scala(m)
    X, zi, pi = C.intrari(m, np.arange(n - 2))
    k = sc[zi, pi] > 0
    X, zi, pi = X[k], zi[k], pi[k]
    c = np.vectorize(cost)(np.nan_to_num(m["volum"][zi, pi]))
    return {"X": X, "zi": zi, "pi": pi, "N": N, "sc": sc[zi, pi].astype(F), "ret": (r - m["rf"][:, None])[zi, pi].astype(F), "c": c.astype(F)}


def invata(e: dict, samanta: int, pasi=PASI, oprire=lambda: False) -> dict | None:
    """O rețea: {"mu", "sd", "W0".."W5", "nota"}; None dacă a fost oprită pe drum."""
    X, zi, pi, N = e["X"], e["zi"], e["pi"], e["N"]
    t = zi - zi[0]
    nz = int(t[-1]) + 1
    loc = np.full((nz + 2, N), -1)
    loc[t + 1, pi] = np.arange(len(t))                       # rândul 0 = „înainte de prima zi”
    ieri, maine = loc[t, pi], loc[t + 2, pi]
    mu, sd = np.nanmean(X, 0), np.nanstd(X, 0) + 1e-6
    X = np.clip(np.nan_to_num((X - mu) / sd), -4, 4).astype(F)
    sc, ret, c, S = e["sc"], e["ret"], e["c"] * COST_ORI, lambda x: np.bincount(t, x, nz)
    g = np.random.default_rng(samanta)
    W = [g.normal(0, (1.5 / a) ** .5, (a, b)).astype(F) if b else np.zeros(a, F) for a, b in ((X.shape[1], H1), (H1, 0), (H1, H2), (H2, 0), (H2, 1), (1, 0))]
    W[4] *= .1
    m, v, G = [np.zeros_like(w) for w in W], [np.zeros_like(w) for w in W], [None] * 6
    are = S(np.ones(len(t))) > 0
    tin = (g.random(nz // BUCATA + 1) < .75)[np.arange(nz) // BUCATA] & are
    nk, ai, am, me, de = tin.sum(), ieri >= 0, maine >= 0, 0.0, 1.0
    for pas in range(1, pasi + 1):
        if oprire():
            return None
        X_ = X * (g.random(X.shape[1]) > .1).astype(F)
        h1 = np.tanh(X_ @ W[0] + W[1])
        m1 = (g.random(h1.shape, F) > LIPSESC).astype(F) / (1 - LIPSESC)
        a1 = h1 * m1
        h2 = np.tanh(a1 @ W[2] + W[3])
        m2 = (g.random(h2.shape, F) > LIPSESC).astype(F) / (1 - LIPSESC)
        a2 = h2 * m2
        s = np.tanh((a2 @ W[4] + W[5])[:, 0])
        w = s * sc
        dw = w - np.where(ai, w[ieri], 0)
        sg = dw / np.sqrt(dw * dw + 1e-10)
        net = S(w * ret) - S(np.abs(dw) * c) - np.r_[0, S(np.where(am, 0, np.abs(w)) * c)[:-1]]
        y = net[tin]
        me, de = y.mean(), y.std() + 1e-9
        q = np.zeros(nz)
        q[tin] = (1 / de - me * (y - me) / de ** 3) / nk      # cât urcă raportul dacă urcă netul zilei
        q1 = np.r_[q[1:], 0]
        gw = q[t] * ret - q[t] * c * sg + np.where(am, q1[t] * c[maine] * sg[maine], -q1[t] * c * np.sign(w))
        gs = -(gw * sc * (1 - s * s) * 15.9).astype(F)[:, None]
        G[4], G[5] = a2.T @ gs, gs.sum(0)
        d2 = (gs @ W[4].T) * m2 * (1 - h2 * h2)
        G[2], G[3] = a1.T @ d2, d2.sum(0)
        d1 = (d2 @ W[2].T) * m1 * (1 - h1 * h1)
        G[0], G[1] = X_.T @ d1, d1.sum(0)
        for j in range(6):
            m[j] = .9 * m[j] + .1 * G[j]
            v[j] = .99 * v[j] + .01 * G[j] ** 2
            W[j] = (W[j] - PAS * (m[j] / (1 - .9 ** pas) / (np.sqrt(v[j] / (1 - .99 ** pas)) + 1e-8) + (SCADE * 10 * W[j] if j % 2 == 0 else 0))).astype(F)
    if not all(np.isfinite(w).all() for w in W):
        raise ValueError("rețeaua a ieșit din numere")
    return {"mu": mu.astype(F), "sd": sd.astype(F), **{f"W{j}": w for j, w in enumerate(W)}, "nota": round(float(me / de * C.ZI_AN ** .5), 2)}
