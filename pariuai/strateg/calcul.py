"""Socoteala zilei: trăsăturile modelului zilnic 2, cele 16 rețele, poziția care merge încet, portofoliul. Aceleași formule ca în studiu (cercetare/orchestrator/strateg/agent.py)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from ..cont_ai import m2 as M2
from ..cont_ai.surse import model2_semnal as S
from . import COST_HARTIE, KVARSTA_MIN, KVIU_MIN, PIETE, PRIMA_VIE, RETELE

F = np.float32
MISCARI = (1, 3, 7, 14, 30, 90)


def retele(cale=RETELE) -> dict:
    """{"nume", "context", "a", "n_ori", "d_ori", "N": [rețele], "D": [rețele]}; o rețea = [W1, b1, W2, b2, w3, b3]"""
    with np.load(str(cale), allow_pickle=False) as z:
        o = {"nume": [str(x) for x in z["nume"]], "context": [str(x) for x in z["context"]], "a": float(z["a"]), "n_ori": float(z["n_ori"]), "d_ori": float(z["d_ori"]), "pana_la": str(z["pana_la"])}
        for fel in "ND":
            o[fel] = [[z[f"{fel}{i}_{j}"] for j in range(6)] for i in range(int(z["cate"]))]
    return o


def raspunde(W, X):
    h = np.tanh(X @ W[0] + W[1])
    h = np.tanh(h @ W[2] + W[3])
    return np.tanh((h @ W[4] + W[5])[:, 0])


def pregateste(D, zi, zile) -> dict:
    """Ca m2.pregateste (trăsăturile pe ultimele 850 de zile, potrivirea piețelor pe tot istoricul), dar cele două vârste se pun la loc pentru ultimele `zile` zile, nu numai pentru cea din urmă."""
    u = M2.ziua(zi - 1)
    taie = lambda x: {k: v[v.index <= u] for k, v in x.items()} if isinstance(x, dict) else x[x.index <= u]
    Q = S.panou_comun({k: taie(v) for k, v in D.items() if k not in ("extra", "spread")})
    T, n = Q["T"], len(Q["T"])
    if T[-1] != u:
        raise ValueError(f"lipsesc barele zilei {u.date()}")
    fara = {k for k, x in zip(Q["kraken"], Q["c"][-1]) if k and not math.isfinite(x)}
    L = min(M2.ZILE, n)
    viu = np.isfinite(Q["c"][-L:]).any(0)
    zile = min(zile, L)
    varste = {}
    for k, f in (("varsta", "c"), ("pvarsta", "vp")):
        m = np.isfinite(Q[f][:, viu])
        varste[k] = np.where(m, m.cumsum(0), np.nan)[-zile:]
    q = {k: v[-L:][:, viu] if isinstance(v, np.ndarray) and v.ndim == 2 else v[viu] if isinstance(v, np.ndarray) else v for k, v in Q.items() if k != "T"}
    q["T"] = T[-L:]
    del Q
    N = int(viu.sum())
    nume, _G, X, rows, C, CZ, A = S.trasaturi(q, {k: v[v.index <= u] for k, v in (D.get("extra") or {}).items()})
    R, RK = S.randamente(q)
    r = rows // N >= L - zile
    X, rows = X[r], rows[r]
    z, ac = rows // N - (L - zile), rows % N
    for k, v in varste.items():                              # rangul între piețele eligibile ale zilei lui, ca în trasaturi()
        x = np.full((zile, N), np.nan)
        x[z, ac] = v[z, ac]
        g = pd.DataFrame(x).rank(axis=1, pct=True).to_numpy(F)[z, ac]
        nz = np.bincount(z, minlength=zile)
        X[:, nume.index(k)] = g - (.5 + (.5 / nz[z]).astype(F))
    return {"nume": nume, "X": X, "z": z, "ac": ac, "zile": zile, "N": N, "C": CZ, "R": R, "RK": RK, "A": A, "kraken": q["kraken"], "fara": fara}


def intrari(q, nume, context) -> np.ndarray:
    """Exact ce a văzut rețeaua la învățare: 61 de ranguri ×2 (gol = 0), dacă piața are perpetuu, mișcarea proprie pe 6 ferestre, cele 10 măsuri ale pieței"""
    X, z, ac, L = q["X"], q["z"], q["ac"], len(q["R"])
    d = z + L - q["zile"]
    lr = np.log1p(np.clip(np.nan_to_num(q["R"].astype(float)), -.95, 5))
    cs, v, m = np.cumsum(lr, 0), q["A"]["v60"].astype(float), []
    for k in MISCARI:
        x = cs.copy()
        x[k:] -= cs[:-k]
        m.append(np.clip(x[d, ac] / (v[d, ac] * k ** .5), -3, 3) / 2)
    j = [q["nume"].index(k) for k in nume]
    c = q["C"].reindex(columns=context).fillna(0.).to_numpy(F)[d]      # o măsură lipsă azi = obișnuită
    o = np.concatenate([np.nan_to_num(X[:, j]) * 2, np.isfinite(X[:, [q["nume"].index("im7")]]).astype(F) - .5, np.stack(m, 1).astype(F), c], 1).astype(F)
    o[~np.isfinite(o)] = 0
    return o


def lent(s, z, ac, N, a) -> np.ndarray:
    """Poziția fiecărui rând: în fiecare zi merge cu partea `a` spre cea cerută; o piață care lipsește o zi o ia de la zero"""
    e, u, o = np.zeros(N, F), np.full(N, -9), np.empty(len(s), F)
    cap = np.flatnonzero(np.r_[True, z[1:] != z[:-1], True])
    for x, y in zip(cap[:-1], cap[1:]):
        k = ac[x:y]
        e[k] = np.where(z[x] - u[k] == 1, e[k], 0)
        e[k] += a * (s[x:y] - e[k])
        u[k], o[x:y] = z[x], e[k]
    return o


def neutru(u, beta, q):
    """Fără dolar net și fără beta la Bitcoin; abaterea o iau piețele liniștite (ponderea q = 1 / oscilația²)"""
    a, b, c = q.sum(), (q * beta).sum(), (q * beta ** 2).sum() + 1e-9
    det = max(a * c - b * b, 1e-9)
    x, y = u.sum(), (u * beta).sum()
    return u - q * ((c * x - b * y) / det + (a * y - b * x) / det * beta)


def portofoliul(q, W, e, t) -> tuple:
    """Portofoliul hotărât la sfârșitul zilei `t` a ferestrei: (piețele, partea „relativ”, partea „liber”), la un risc de 1 pe zi"""
    A, d, r = q["A"], len(q["R"]) - q["zile"] + t, np.flatnonzero(q["z"] == t)
    ac, vm = q["ac"][r], np.nan_to_num(A["kvm"][d])
    bun = A["E"][d, ac] & (A["kviu"][d, ac] >= KVIU_MIN) & (A["kvarsta"][d, ac] >= KVARSTA_MIN) & np.array([bool(q["kraken"][k]) and (t < q["zile"] - 1 or q["kraken"][k] not in q["fara"]) for k in ac], bool)
    k = np.flatnonzero(bun)
    k = k[np.argsort(-vm[ac[k]], kind="stable")][:PIETE]
    j = ac[k]
    inv = 1 / np.clip(A["v60"][d, j].astype(float), .01, .25)
    sc, beta = inv / max(len(j), 20), np.nan_to_num(A["b1"][d, j].astype(float), nan=1.0)
    return j, neutru(e["N"][r[k]] * sc, beta, inv ** 2) * W["n_ori"] if len(j) else np.zeros(0), e["D"][r[k]] * sc * W["d_ori"]


def zilele_vii(q, W, e, zi) -> list:
    """[[ziua, câștigul lui singur, la un risc de 1 pe zi]] pentru zilele de după tot ce a văzut la învățare, pe prețurile Kraken, după un cost de 15 pb pe USD tranzacționat (fără finanțare)"""
    o, ieri, L = [], None, len(q["R"])
    prima = max(q["zile"] - 1 - (zi - PRIMA_VIE), 31)        # înainte de a 31-a zi a ferestrei poziția lentă încă nu e cea adevărată
    for t in range(prima - 1, q["zile"] - 1):
        j, n, d = portofoliul(q, W, e, t)
        w = np.zeros(q["N"])
        w[j] = n + d
        if ieri is not None:
            r = np.clip(np.nan_to_num(q["RK"][L - q["zile"] + t + 1].astype(float)), -.9, 3)
            o.append([int(zi - q["zile"] + t + 1), round(float((w * r).sum() - COST_HARTIE * np.abs(w - ieri).sum()), 5)])
        ieri = w
    return o


def socoteste(D, zi, W=None, zile=60) -> dict:
    """D: panourile modelului 2 (`m2.panouri`); zi: numărul zilei în care se ține poziția. Întoarce {"zi", "piete": {contract Kraken: {"w", "loc", "vol", "volum"}}, …}; w = partea din cont la un risc de 1 pe zi."""
    W = W or retele()
    q = pregateste(D, zi, zile)
    X = intrari(q, W["nume"], W["context"])
    e = {fel: lent(np.mean([raspunde(w, X) for w in W[fel]], 0), q["z"], q["ac"], q["N"], W["a"]) for fel in "ND"}
    j, n, d = portofoliul(q, W, e, q["zile"] - 1)
    if len(j) < 30:
        raise ValueError(f"numai {len(j)} piețe Kraken bune azi")
    v, vm, w = q["A"]["v60"][-1][j].astype(float), np.nan_to_num(q["A"]["kvm"][-1]), n + d
    if not np.isfinite(w).all():
        raise ValueError("rețeaua a dat o valoare care nu e număr")
    loc = np.argsort(np.argsort(-np.abs(w) * v)) + 1
    return {"versiune": 1, "zi": int(zi), "pana_la": W["pana_la"], "cate": len(j), "net": round(float(w.sum()), 4), "brut": round(float(np.abs(w).sum()), 4), "zile": zilele_vii(q, W, e, zi),
            "piete": {str(q["kraken"][k]): {"w": round(float(w[i]), 6), "relativ": round(float(n[i]), 6), "liber": round(float(d[i]), 6), "loc": int(loc[i]), "vol": round(float(v[i]), 5), "volum": round(float(vm[k]))} for i, k in enumerate(j)}}
