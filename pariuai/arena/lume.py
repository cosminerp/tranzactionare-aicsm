"""Pregătește o „lume” pentru Arenă: tranzacțiile care ar putea umple ceva, prețurile pe minut și intrările creierului, numai în minutele în care are rost să gândească.

Sursa P (din studiul plasei): P.d[m] = {et, ep, ep0, eq, ef, fm, F, V, hs, S, sig, soc, rata, adv, tick}, P.gs / P.gm / P.ge = ordinea comună a evenimentelor, P.pf = numele piețelor."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..creiere import intrari as I
from .motor import EV, IESE, INTRA, NOU, SCARA_X

W_MIN, W_MAX = 5.0, 400.0


def latimi(S, sig):
    """Lățimile celor șase brațe, în pb: [..., 6]."""
    return np.minimum(np.maximum(W_MIN, np.asarray(S)[..., None] / 2 + np.array(I.BRATE, "f4") * np.asarray(sig)[..., None]), W_MAX).astype("f4")


def candidati(d, minut, tick, dbb=7.0, joc=0.0, jos=1.0):
    """Pentru fiecare eveniment al unei piețe: ar umple un ordin de intrare pus la cea mai mică lățime (`jos` · sigma; cu `joc` pb îngăduință)? dar unul de ieșire?"""
    s = d["ef"] & 1
    sg = np.where(s == 0, 1.0, -1.0)
    f, pr, ep0, egal = np.asarray(d["fm"], float), np.asarray(d["ep"], float), np.asarray(d["ep0"], float), np.asarray(d["ef"]) >= 2
    w = np.minimum(np.maximum(W_MIN, np.asarray(d["S"], float)[minut] / 2 + jos * np.asarray(d["sig"], float)[minut]), W_MAX) - joc
    e = np.where(s == 0, 1e-6, -1e-6)

    def loveste(dist, db):
        P, g = f * (1 - sg * dist * 1e-4) / tick + e, ep0 * (1 - sg * db * 1e-4) + e
        with np.errstate(invalid="ignore"):
            iP = np.where(s == 0, np.minimum(np.floor(P), np.floor(g)), np.maximum(np.ceil(P), np.ceil(g)))
            return (f > 0) & np.where(s == 0, np.where(egal, iP >= pr, iP > pr), np.where(egal, iP <= pr, iP < pr))
    with np.errstate(invalid="ignore"):
        return loveste(w, dbb) & (w > 0), loveste(0.0, 0.0)


def construieste(P, dosar, z0, z1, X_zi, ok, norma=None, exact=False, joc=0.0, T0=None, noteaza=print):
    """Scrie lumea zilelor [z0, z1) în `dosar`. X_zi(z) → intrările zilei z [1440, piețe, 2, D]; ok [minute, piețe]; norma = (media, abaterea) cu care se normalizează intrările (se scrie în fișă).
    exact = toate evenimentele și toate minutele (numai pentru verificarea față de motorul din studiu)."""
    d = Path(dosar)
    d.mkdir(parents=True, exist_ok=True)
    M, NM, NZ, a0 = len(P.pf), (z1 - z0) * 1440, z1 - z0, z0 * 1440
    col = lambda k, n, t: np.stack([np.asarray(x[k][a0:a0 + n]) for x in P.d], 1).astype(t)
    for k, t in (("F", "f8"), ("V", "f8"), ("hs", "f4")):
        np.save(d / f"{k}.npy", col(k, NM + 1, t))
    ok = np.asarray(ok[a0:a0 + NM]).astype(bool)
    np.save(d / "on.npy", (1 - col("soc", NM, "u1")).astype("u1"))
    np.save(d / "rata.npy", np.stack([np.asarray(x["rata"][z0 * 24:z1 * 24], float) for x in P.d], 1))
    np.save(d / "adv.npy", np.stack([np.asarray(x["adv"][z0:z1], float) for x in P.d], 1))
    tick = np.array([float(x["tick"]) for x in P.d])
    np.save(d / "tick.npy", tick)
    # evenimentele
    fl = []
    for m, x in enumerate(P.d):
        lo, hi = np.searchsorted(x["et"], [a0 * 60000, (a0 + NM) * 60000])
        y = {k: np.asarray(x[k][lo:hi]) for k in ("et", "ep", "ep0", "eq", "ef", "fm")}
        y["S"], y["sig"] = x["S"], x["sig"]
        mi = (y["et"] // 60000).astype(int)
        a, b = candidati(y, mi, tick[m], joc=joc)
        a &= ok[mi - a0, m]
        fl.append((lo, (y["ef"] & 1).astype("u1") | (NOU * (y["ef"] >= 2)).astype("u1") | (INTRA * a).astype("u1") | (IESE * b).astype("u1")))
    g0, g1 = int(P.gs[a0]), int(P.gs[a0 + NM])
    p, activ, n = 0, np.zeros(NM, bool), np.zeros(NM, "i8")
    nk = g1 - g0 if exact else sum(int(np.count_nonzero(x & (INTRA | IESE))) for _, x in fl)
    ev = np.lib.format.open_memmap(d / "ev.npy", "w+", EV, (nk,)) if nk else np.zeros(0, EV)
    for g in range(g0, g1, 2_000_000):                       # pe bucăți: memoria rămâne mică
        gm, ge = np.asarray(P.gm[g:min(g + 2_000_000, g1)]), np.asarray(P.ge[g:min(g + 2_000_000, g1)])
        f = np.zeros(len(gm), "u1")
        for m in range(M):
            q = np.flatnonzero(gm == m)
            f[q] = fl[m][1][ge[q] - fl[m][0]]
        q = np.arange(len(gm)) if exact else np.flatnonzero(f & (INTRA | IESE))
        e = np.zeros(len(q), EV)
        e["m"], e["fl"] = gm[q], f[q]
        for m in range(M):
            j = np.flatnonzero(gm[q] == m)
            k = ge[q][j]
            for a, b in (("t", "et"), ("f", "fm"), ("q", "eq"), ("pr", "ep"), ("ep0", "ep0")):
                e[a][j] = P.d[m][b][k]
        e["t"] -= a0 * 60000
        mi = e["t"] // 60000
        n += np.bincount(mi, minlength=NM)
        activ[mi[(e["fl"] & INTRA) > 0]] = True
        ev[p:p + len(e)] = e
        p += len(e)
    if p != nk:
        raise ValueError(f"evenimente păstrate: {p} în loc de {nk}")
    ptr = sum(int(np.count_nonzero(x & INTRA)) for _, x in fl)
    ev.flush() if nk else np.save(d / "ev.npy", ev)
    np.save(d / "gs.npy", np.r_[0, np.cumsum(n)].astype("i8"))
    if exact:
        activ[:] = ok.any(1)
    # minutele în care se gândește și rândurile lor
    na = np.flatnonzero(activ)
    ia = np.full(NM, -1, "i4")
    ia[na] = np.arange(len(na))
    r = ok[na]
    np.save(d / "ia.npy", ia)
    np.save(d / "ro.npy", np.r_[0, np.cumsum(r.sum(1))].astype("i4"))
    mr, rm = np.nonzero(r)
    np.save(d / "rm.npy", rm.astype("i2"))
    S, sg = col("S", NM, "f4"), col("sig", NM, "f4")
    np.save(d / "lat.npy", latimi(S[na[mr], rm], sg[na[mr], rm]))
    X = np.lib.format.open_memmap(d / "X.npy", "w+", "i1", (len(rm), 2, I.D))
    if norma is None:
        norma = np.zeros(I.D, "f4"), np.ones(I.D, "f4")
    med, ab = (np.asarray(v, "f4") for v in norma)
    del fl, ev
    p = 0
    for z in range(z0, z1):
        q = na[(na >= (z - z0) * 1440) & (na < (z - z0 + 1) * 1440)]
        if len(q) and X_zi is not None:
            x = X_zi(z)[q - (z - z0) * 1440][r[ia[q]]].astype("f4")
            X[p:p + len(x)] = np.rint(np.clip((x - med) / ab, -5, 5) / SCARA_X)
            p += len(x)
    X.flush()
    (d / "fisa.json").write_text(json.dumps({"piete": list(P.pf), "T0": int(T0 + a0 * 60) if T0 else 0, "zi0": z0, "M": M, "NM": NM, "NZ": NZ, "D": I.D, "exact": bool(exact), "joc": joc, "med": med.tolist(), "ab": ab.tolist(), "intrari": I.VERSIUNE}), encoding="utf-8")
    noteaza(f"{d.name}: {NZ} zile, {M} piețe, {nk} evenimente păstrate din {g1 - g0} ({100 * nk / max(g1 - g0, 1):.1f}%), din care pentru intrare {ptr}; minute de gândit {len(na)} din {NM}; rânduri {2 * len(rm)}")
