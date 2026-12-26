"""Cum învață creierul geometric. Fiecare formă văzută vreodată pe piețele Kraken Futures (din martie 2022, cu tot cu contractele scoase) e un caz: ce formă e, cât de mare, cât de tare s-a rupt, ce făceau
prețul, volumul și Bitcoin atunci, și ce a adus după costuri o intrare la închiderea barei, cu stop la 1,5 ATR și țintă la 2,25 ATR. O rețea mică învață din cazuri care sunt bune; examenul se dă pe luni nevăzute.

Barele vin din panoul orar al Atelierului (`atelier/panou.py`); cele de 4 ore și de o zi se fac din ele. Prețul de deschidere al unei bare e închiderea celei dinainte."""
from __future__ import annotations

import math
import warnings

import numpy as np

from . import forme as G

TF, TINE, NUME_TF = (1, 4, 24), {1: 24, 4: 96, 24: 240}, {1: "1 oră", 4: "4 ore", 24: "o zi"}      # ore pe bară; câte ore se ține intrarea
STOP, TINTA, VOL_MIN, COMISION = 1.5, 2.25, 250_000, .10     # în ATR; USD pe 24 de ore; % dus-întors
VECHIME = 24 * 60                                            # o formă se ia numai pe o piață care avea atunci cel puțin 60 de zile, și la învățat, și pe viu
SPREAD = ((1e8, .02), (1e7, .05), (1e6, .12), (0, .30))      # %, după volumul pe 24 de ore
CLASE = ("monede", "actiuni", "marfuri", "valute")
NUME = (*("f_" + f for f in G.FELURI), *("tf_%d" % t for t in TF), "sens", "marime", "durata", "rupere", "bara", "volum", "trend20", "trend60", "trend120", "loc", "zbucium", "atr", "bani", "btc1", "btc7", "potriviri", "zi20", *("c_" + c for c in CLASE),
        "rang7", "rang30", "latime1", "latime7", "zi60", "zi120", "loc90", "volum7", "varsta", "btc30", "fin1", "fin7", "oi7", "long_mult", "agresor")
_t = lambda v, m: max(-m, min(m, v)) if v == v else 0.0      # noqa: E731


def spread(vol):
    return next(s for v, s in SPREAD if vol >= v)


def bare(P, m, tf):
    """Barele pieței m pe tf ore, numai cele întregi: (g = ora după care s-a închis fiecare, o, h, l, c, volum)."""
    t0, c, h, l, v = int(P.t0[m]), *(np.asarray(x[m], "f8") for x in (P.c, P.h, P.l, P.v))
    s = (-t0) % tf
    n = (len(c) - s) // tf
    if n < 1:
        return None
    f = lambda x: x[s:s + n * tf].reshape(n, tf)  # noqa: E731
    C = f(c)[:, -1]
    return t0 + s + tf * np.arange(1, n + 1), np.r_[C[0], C[:-1]], f(h).max(1), f(l).min(1), C, f(v).sum(1)


def btc(P):
    """Mișcarea lui Bitcoin pe 24 de ore și pe 7 zile, la fiecare oră a panoului, în unități de o zi obișnuită."""
    m = P.nr["PF_XBTUSD"]
    c = np.full(P.ora_max + 1, np.nan)
    c[int(P.t0[m]) + 1:int(P.t0[m]) + 1 + len(P.c[m])] = P.c[m]      # c[g] = prețul la ora g (închiderea barei g − 1)
    d = lambda k, u: np.r_[np.zeros(k), np.nan_to_num(c[k:] / c[:-k] - 1)] / u  # noqa: E731
    return d(24, .02), d(168, .06)


def lumea(P) -> dict:
    """Ce se știa despre fiecare piață la sfârșitul fiecărei zile (zi × piață): locul ei între monede pe 7 și 30 de zile, câte monede urcă, drumul lung, volumul, vârsta, finanțarea, pozițiile deschise, câți sunt LONG,
    cine cumpără grăbit. Un caz din ziua d vede numai zilele încheiate dinaintea ei; zilnicele bursei, de la 02:00 UTC."""
    Z, M = P.ora_max // 24 + 1, len(P.S)
    C, V = np.full((Z, M), np.nan), np.zeros((Z, M))
    for m in range(M):
        t0, c, v = int(P.t0[m]), P.c[m], P.v[m]
        d0, d1 = -(-t0 // 24), (t0 + len(c)) // 24           # zilele întregi
        if d1 > d0:
            C[d0:d1, m] = c[24 * (np.arange(d0, d1) + 1) - 1 - t0]
            V[d0:d1, m] = v[24 * d0 - t0:24 * d1 - t0].reshape(-1, 24).sum(1)
    inapoi = lambda x, k: np.vstack([np.full((k, M), np.nan), x[:-k]]) if len(x) > k else np.full_like(x, np.nan)  # noqa: E731
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r1, r7, r30, r60, r120 = (C / inapoi(C, k) - 1 for k in (1, 7, 30, 60, 120))
        F = lambda x, w: np.nancumsum(x, 0) - np.vstack([np.zeros((min(w, Z), M)), np.nancumsum(x, 0)[:-w]])[:Z]  # noqa: E731
        ab = np.sqrt(F(r1 ** 2, 30) / 30) + 1e-4
        v7, v30 = F(V, 7) / 7, F(V, 30) / 30
        bun = np.isfinite(r7) & (v7 >= VOL_MIN) & np.array([c == "monede" for c in P.clase])

        def rang(x):
            y = np.where(bun & np.isfinite(x), x, np.nan)
            n = np.isfinite(y).sum(1, keepdims=True)
            o = np.argsort(np.argsort(np.where(np.isfinite(y), y, np.inf), 1), 1)
            return np.where(np.isfinite(y) & (n >= 10), 2 * o / np.maximum(n - 1, 1) - 1, 0.0)
        lat = lambda x: np.where(bun.sum(1) >= 10, 2 * np.nansum((x > 0) & bun, 1) / np.maximum(bun.sum(1), 1) - 1, 0.0)  # noqa: E731
        jos, sus = C.copy(), C.copy()
        for k in range(1, 90):
            y = inapoi(C, k)
            jos, sus = np.fmin(jos, y), np.fmax(sus, y)
        b = P.nr["PF_XBTUSD"]
        z = {k: np.vstack([P.zi[k][:Z], np.full((max(0, Z - len(P.zi[k])), M), np.nan)]) for k in ("fin_zi", "oi", "raport_long", "agresor")}
        f7 = np.where(np.isfinite(F(z["fin_zi"], 7)), F(z["fin_zi"], 7) / 7, 0)
        return {"rang7": rang(r7), "rang30": rang(r30), "latime1": lat(r1), "latime7": lat(r7), "zi60": r60 / (ab * math.sqrt(60)), "zi120": r120 / (ab * math.sqrt(120)), "loc90": 2 * (C - jos) / np.where(sus > jos, sus - jos, np.nan) - 1,
                "volum7": np.log(np.maximum(v7, 1) / np.maximum(v30, 1)), "btc30": r30[:, b] / .15, "fin1": z["fin_zi"], "fin7": f7, "oi7": np.log(z["oi"] / inapoi(z["oi"], 7)), "raport": z["raport_long"], "agresor": z["agresor"]}


def cazuri(P, m, tf, B, de_la=0, cere=None, lume=None):
    """Formele pieței m pe tf ore, încheiate de la ora `de_la`: listă de (tip, g, bara, puncte, nivel) și cifrele fiecăreia. `cere` = câte bare din capăt se citesc (pe viu)."""
    q = bare(P, m, tf)
    if q is None or len(q[4]) < 40:
        return [], np.zeros((0, len(NUME)), "f4"), q
    if cere and len(q[4]) > cere:
        q = tuple(x[-cere:] for x in q)
    g, o, h, l, c, v = q
    A = G.atr(h, l, c)
    vz = np.convolve(v, np.ones(max(1, 24 // tf)), "full")[:len(v)] if tf < 24 else v
    k0 = int(np.searchsorted(g, de_la))
    T = [x for x in G.toate(o, h, l, c) if A[x[1]] > 0]
    sens = np.array([1 if G.TIPURI[t][0] == "LONG" else -1 for t, *_ in T], int)
    loc = np.array([x[1] for x in T], int)
    cs = np.r_[0, np.cumsum(sens)] if len(T) else np.zeros(1, int)
    zi = bare(P, m, 24) if tf < 24 else None
    zA = G.atr(zi[2], zi[3], zi[4]) if zi is not None else None
    clasa = {"monede": 0, "actiuni": 1, "valute": 3}.get(P.clase[m], 2)      # metale, energie, indici: la un loc
    pr, t0_ = A / c, int(P.t0[m])
    L, X = [], []
    for j, (t, i, p, nv) in enumerate(T):
        if i < k0 or i < 21 or vz[i] < VOL_MIN or int(g[i]) - t0_ < VECHIME:      # vechimea de la ora formei: cât a trăit piața după aceea nu are voie să schimbe ce s-a văzut atunci
            continue
        s, a = sens[j], A[i]
        y = [w for _, w in p]
        tr = [_t(s * (c[i] - c[max(0, i - k)]) / (a * math.sqrt(k)), 4) for k in (20, 60, 120)]
        jos, sus = l[max(0, i - 120):i + 1].min(), h[max(0, i - 120):i + 1].max()
        lo = (c[i] - jos) / (sus - jos) if sus > jos else .5
        mv = v[max(0, i - 20):i].mean()
        z20 = tr[0]
        if zi is not None:
            k = int(np.searchsorted(zi[0], g[i], "right")) - 1
            z20 = _t(s * (zi[4][k] - zi[4][k - 20]) / (zA[k] * math.sqrt(20)), 4) if k >= 20 and zA[k] > 0 else 0.0
        a0 = int(np.searchsorted(loc, i - 12))
        a1 = int(np.searchsorted(loc, i, "right"))
        x = np.zeros(len(NUME), "f4")
        x[G.FELURI.index(G.FEL[t])] = 1
        x[24 + TF.index(tf)] = 1
        x[27:27 + 17] = (s, _t(math.log(max((max(y) - min(y)) / a, .05)), 4), math.log(i - p[0][0] + 1) / 3, _t(s * (c[i] - nv) / a, 4), _t((h[i] - l[i]) / a, 5) / 2, _t(math.log(max(v[i], 1) / max(mv, 1)), 3), *tr, lo if s > 0 else 1 - lo,
                         _t(math.log(pr[i] / np.nanmedian(pr[max(0, i - 250):i + 1])), 2), _t(math.log(pr[i] / .01), 3), math.log10(max(vz[i], 1)) - 7, _t(s * B[0][min(int(g[i]), len(B[0]) - 1)], 3), _t(s * B[1][min(int(g[i]), len(B[1]) - 1)], 3),
                         _t(s * (cs[a1] - cs[a0]) / 4, 3), z20)
        x[44 + clasa] = 1
        if lume is not None:
            d, u = int(g[i]) // 24 - 1, (int(g[i]) - 2) // 24 - 1
            if 0 <= d < len(lume["rang7"]) and u >= 0:
                q_ = lambda k, z: float(lume[k][z, m])  # noqa: E731
                x[48:] = (s * q_("rang7", d), s * q_("rang30", d), s * lume["latime1"][d], s * lume["latime7"][d], _t(s * q_("zi60", d), 4), _t(s * q_("zi120", d), 4), _t(s * q_("loc90", d), 1), _t(q_("volum7", d), 3),
                          math.log1p(max(g[i] - t0_, 0) / 24) / 5, _t(s * lume["btc30"][d], 3), _t(s * q_("fin1", u) * 1e3, 3), _t(s * q_("fin7", u) * 1e3, 3), _t(q_("oi7", u), 2), _t(s * (q_("raport", u) - .5) * 4, 2), _t(s * (q_("agresor", u) - .5) * 10, 2))
        L.append((t, int(g[i]), i, p, nv, a, float(vz[i])))
        X.append(x)
    return L, np.array(X, "f4").reshape(-1, len(NUME)), q


def finantarea(P, m, g, ore, sens) -> float:
    """Cât plătește (+) sau primește (−) poziția în finanțare, % din ea, de la ora g, atâtea ore: rata fiecărei zile; pentru o zi fără rată, ultima știută dinaintea ei."""
    F = P.zi.get("fin_zi") if getattr(P, "zi", None) else None
    if F is None or not len(F) or m >= F.shape[1]:
        return 0.0
    s = 0.0
    for d in range(g // 24, (g + ore - 1) // 24 + 1):
        x = F[max(0, min(d, len(F) - 1) - 7):min(d, len(F) - 1) + 1, m]
        x = x[np.isfinite(x)]
        if len(x):
            s += float(x[-1]) * (min(g + ore, 24 * (d + 1)) - max(g, 24 * d)) / 24
    return 100 * sens * s


def rezultat(P, m, g, sens, a, vol, tf):
    """Ce aduce intrarea la ora g, la prețul de închidere, după comision, spread și finanțare: (%, în stopuri, cum s-a ieșit). None cât nu s-a încheiat. Dacă o oră atinge și stopul, și ținta, se socotește stopul.
    Când prețul sare peste stop (toată ora e dincolo de el), la stop nu s-a tranzacționat nimic: se iese la prețul cel mai prost al orei aceleia."""
    k = g - int(P.t0[m])                                     # prima oră de după
    c = P.c[m]
    if k < 1 or k >= len(c):
        return None
    e, H = float(c[k - 1]), TINE[tf]
    h, l = (P.h[m][k:k + H], P.l[m][k:k + H]) if sens > 0 else (-P.l[m][k:k + H], -P.h[m][k:k + H])
    st, ti = sens * e - STOP * a, sens * e + TINTA * a
    s, t = l <= st, h >= ti
    ks, kt = (int(x.argmax()) if x.any() else H + 1 for x in (s, t))
    if min(ks, kt) > H and len(h) < H:
        return None
    ies, cum = (st if h[ks] >= st else float(l[ks]), "stop") if ks <= kt and ks <= H else (ti, "tinta") if kt <= H else (sens * float(c[min(k + H, len(c)) - 1]), "termen")
    net = 100 * (ies - sens * e) / e - COMISION - spread(vol) - finantarea(P, m, g, (min(ks, kt) if min(ks, kt) <= H else H - 1) + 1, sens)
    return net, net / (100 * STOP * a / e), cum


# ---------- rețeaua ----------
def antreneaza(X, y, w=None, straturi=(48, 16), seminte=3, treceri=15, lot=4096, pas=4e-3, strange=1e-3):
    """Rețele mici, cu ieșirea liniară: cât se așteaptă de la fiecare caz, în stopuri. → model {medie, abatere, retele}"""
    X, y = np.asarray(X, "f4"), np.asarray(y, "f4")
    w = np.ones(len(y), "f4") if w is None else np.asarray(w, "f4") / np.mean(w)
    med, ab = X.mean(0), X.std(0)
    ab[ab < 1e-6] = 1
    Z, R = (X - med) / ab, []
    dim = [X.shape[1], *straturi, 1]
    for s in range(seminte):
        g = np.random.default_rng(77 + s)
        Q = [(g.normal(0, math.sqrt(1 / a), (a, b)).astype("f4"), np.zeros(b, "f4")) for a, b in zip(dim, dim[1:])]
        Q[-1][0][:] = 0
        Q[-1][1][:] = np.average(y, weights=w)
        M = [[np.zeros_like(z) for z in q] for q in Q]
        V = [[np.zeros_like(z) for z in q] for q in Q]
        k = 0
        for tr in range(treceri):
            ord_ = g.permutation(len(y))
            for b in range(0, len(y) - lot // 2, lot):
                i = ord_[b:b + lot]
                k += 1
                H = [Z[i]]
                for W, B in Q[:-1]:
                    H.append(np.tanh(H[-1] @ W + B))
                o = (H[-1] @ Q[-1][0] + Q[-1][1])[:, 0]
                d = (np.clip(o - y[i], -1.5, 1.5) * w[i] / len(i))[:, None].astype("f4")
                rata = pas * (.5 * (1 + math.cos(math.pi * k / (treceri * (len(y) // lot + 1)))) + .05)
                for n in range(len(Q) - 1, -1, -1):
                    W, B = Q[n]
                    gw, gb = H[n].T @ d + strange * W, d.sum(0)
                    d = d @ W.T * (1 - H[n] ** 2) if n else d
                    for z, (par, gr) in enumerate(((W, gw), (B, gb))):
                        M[n][z] = .9 * M[n][z] + .1 * gr
                        V[n][z] = .999 * V[n][z] + .001 * gr * gr
                        par -= rata * (M[n][z] / (1 - .9 ** k)) / (np.sqrt(V[n][z] / (1 - .999 ** k)) + 1e-8)
        R.append(Q)
    return {"medie": med, "abatere": ab, "retele": R}


def spune(M, X):
    """Cât se așteaptă de la fiecare caz, în stopuri."""
    Z, o = (np.asarray(X, "f4") - M["medie"]) / M["abatere"], 0
    for Q in M["retele"]:
        h = Z
        for W, B in Q[:-1]:
            h = np.tanh(h @ W + B)
        o = o + (h @ Q[-1][0] + Q[-1][1])[:, 0]
    return o / len(M["retele"])


def pe_zile(y, zi):
    """Media și t-ul ei, cu zilele (sau bucățile de mai multe zile) drept observații: cazurile aceleiași bucăți merg împreună, din toate piețele."""
    if not len(y):
        return 0.0, 0.0
    z, inv = np.unique(zi, return_inverse=True)
    s, n, m = np.bincount(inv, y), np.bincount(inv), float(np.mean(y))
    se = math.sqrt(float(((s - n * m) ** 2).sum())) / len(y)
    return m, m / se if se > 0 and len(z) > 2 else 0.0
