"""Motorul Arenei în Python curat (numpy), pentru calculatoarele pe care biblioteca C nu pornește. Aceleași reguli, aceleași cifre (test: `tests/test_arena.py`), de vreo sută de ori mai încet."""
from __future__ import annotations

import math

import numpy as np

PARTE, NOU, INTRA, IESE = 1, 2, 4, 8
M64 = (1 << 64) - 1


def zar(samanta, a, b) -> float:
    x = ((samanta * 0x9E3779B97F4A7C15) ^ (a * 0xBF58476D1CE4E5B9) ^ (b * 0x94D049BB133111EB)) & M64
    x ^= x >> 33
    x = (x * 0xFF51AFD7ED558CCD) & M64
    x ^= x >> 33
    x = (x * 0xC4CEB9FE1A85EC53) & M64
    x ^= x >> 33
    return (x >> 11) / 9007199254740992.0


def gandeste(B, X, acc, baza):
    """Ieșirile rețelei: X [n, D] întregi mici, acc [n, DA], baza [n, 16] sau None → [n, 24]."""
    z = np.concatenate([X[:, B.ix].astype("f8") * B.c.scara_x, acc], 1)
    a = z @ B.W1.astype("f8") + B.b1
    o = a[:, B.H:] + np.tanh(a[:, :B.H]) @ B.W2.astype("f8")
    if baza is not None:
        o[:, :8] += B.c.sr * baza[:, :8]
        o[:, 16:] += B.c.su * baza[:, 8:]
    return o


def hotaraste(o, q):
    """(brațul sau −1, prețul ultimului USD, suma obișnuită) pentru fiecare rând; aceeași regulă ca în creiere/retea.py."""
    r, e, u = q * np.exp(np.clip(o[:, :6], -20, 1.5)), o[:, 8:14] * 100, q * np.exp(np.clip(o[:, 16:22], -6, 1))
    v = r * e * 1e-4
    k = v.argmax(1)
    i = np.arange(len(k))
    return np.where(v[i, k] > 0, k, -1), v[i, k] / u[i, k], u[i, k]


def imparte(a, b, q0, C):
    """Plafonul unei părți: ultimul USD valorează la fel peste tot."""
    if q0.sum() <= C:
        return q0.copy()
    la = np.log(a)
    hi = la.max()
    lo = hi - 60
    for _ in range(60):
        mu = 0.5 * (lo + hi)
        if np.clip(b * (la - mu), 0, q0).sum() > C:
            lo = mu
        else:
            hi = mu
    return np.minimum(b * (la - hi), q0)


def arena(L, c, B, dat, N0, N1, pz, zile, eqm, fil, R):
    M, tick = L.M, L.tick
    lim = lambda x, a: max(-a, min(a, x))
    pos, cash, tdes, rz, f_, eq0 = (np.zeros(M) for _ in range(6))
    rem, rez, tinta, w2, tr = np.full((M, 2), -1.0), np.zeros((M, 2)), np.zeros((M, 2)), np.zeros((M, 2)), np.zeros((M, 2), "i8")
    murdar = np.zeros(M, bool)
    bani = eq = varf = eqzi = ordm = stm = 0.0
    nf = nact = 0
    inel, u5, u60 = [], [0.0, 0.0], [0.0, 0.0]
    st = dict.fromkeys(("comision", "finantare", "rulaj", "imediat", "minim", "scadere", "ora_rea", "stoc_max", "intrat"), 0.0)
    lich, Q, cap, mn = -1.0, c["Q"], c["cap"], c["min_usd"]
    franat = N0                                              # până la minutul acesta straturile tac (frâna)

    def scrie(*x):
        nonlocal nf
        if fil is not None and nf < len(fil):
            fil[nf] = x
        nf += 1
    for i in range(N0, N1):
        T, zi = i * 60000, i // 1440
        F, V, Vu, hs, on = L.F[i], L.V[i], L.V[i + 1], L.hs[i], L.on[i]
        inv = [0.0, 0.0]
        if i % 1440 == 0:
            rz[:] = 0
        if c["fr_ora"] > 0 and eq - (inel[-60] if len(inel) >= 60 else 0.0) < -c["fr_ora"]:
            franat = i + int(c["fr_min"])
        mu, av = (c[x][i] if c[x] is not None and i >= franat else None for x in ("mu", "av"))
        for m in np.flatnonzero(pos):
            if F[m] > 0:
                f_[m] = F[m]
            if i % 60 == 0:
                x = pos[m] * V[m] * L.rata[i // 60, m]
                if x == x:
                    cash[m] -= x
                    bani -= x
                    st["finantare"] -= x
            if (T - tdes[m]) / 60000.0 >= c["A2"] or (mu is not None and c["mu_x"] > 0 and V[m] == V[m] and (mu[m] if pos[m] > 0 else -mu[m]) < -c["mu_x"] * (2 * hs[m] + c["slip"] + c["ft"] - c["fm"])):
                sg = 1 if pos[m] > 0 else -1
                px, qv = V[m] * (1 - sg * (hs[m] + c["slip"]) * 1e-4), abs(pos[m])
                tx = qv * px * c["ft"] * 1e-4
                cash[m] += pos[m] * px - tx
                bani += pos[m] * px - tx
                st["comision"] += tx
                st["rulaj"] += qv * px
                st["imediat"] += qv * V[m] * (hs[m] + c["slip"]) * 1e-4 + tx
                scrie(m, -sg, 4, 1, 0, i, 0, T + c["lat"], px, qv, f_[m], 0)
                pos[m] = 0
                rem[m] = -1
                tr[m] = T + c["lat"]
                continue
            inv[0 if pos[m] > 0 else 1] += abs(pos[m]) * f_[m]
        a = int(L.ia[i])
        loc = [c["parte"] - inv[0], c["parte"] - inv[1]]
        if a >= 0:
            r0, r1 = int(L.ro[a]), int(L.ro[a + 1])
            w2[:] = rez[:] = tinta[:] = 0
            np.copyto(f_, F, where=F > 0)
            rm = np.asarray(L.rm[r0:r1])
            for s in (0, 1):
                sg, Cp = 1 - 2 * s, loc[s]
                if not Cp >= mn and not c["exact"]:
                    continue
                pu = pos[rm] * f_[rm]
                j = np.flatnonzero((on[rm] > 0) & (rz[rm] < c["part"] * L.adv[zi][rm]))
                if c["x"] and B is None:
                    w2[rm[j], s] = np.asarray(dat[r0:r1, s, 0])[j]
                j = j[pu[j] * sg >= 0]
                if B is not None:
                    acc = np.zeros((len(j), B.da))
                    if B.da:
                        acc[:, 0] = np.abs(pu[j]) / cap
                        acc[:, 1:] = [inv[s] / c["parte"], inv[1 - s] / c["parte"], lim((eq - eqzi) / c["capital"] * 50, 3), lim((eq - bani) / c["capital"] * 50, 3), math.log1p(u5[s] / 1000),
                                      math.log1p(u60[s] / 1000), lim((varf - eq) / c["capital"] * 20, 3)]
                    o = gandeste(B, np.asarray(L.X[r0:r1, s])[j], acc, None if B.baza is None else np.asarray(B.baza[r0:r1, s])[j])
                    if mu is not None:
                        o[:, 8:14] += (c["mu_e"] * sg * mu[rm[j]] * .01)[:, None]
                    k, pr, su = hotaraste(o, B.q_usd)
                    j, k, pr, su = j[k >= 0], k[k >= 0], pr[k >= 0], su[k >= 0]
                    w = np.asarray(L.lat[r0:r1])[j, k]
                    if B.Ap is not None:
                        z = float(B.Ap[B.da]) + float(sum(B.Ap[x] * (acc[0, x] if len(acc) else 0.0) for x in range(1, B.da)))
                        Cp *= 1 if z >= 0 else math.exp(z)
                else:
                    d = np.asarray(dat[r0:r1, s], float)[j]
                    j, (w, pr, su) = j[d[:, 0] > 0], d[d[:, 0] > 0].T
                w2[rm[j], s] = w
                x = np.minimum(Q, cap - np.abs(pu[j]))
                g = (x >= mn) & (pr > 0)
                if not g.any() or not Cp >= mn:
                    continue
                q = imparte(np.asarray(pr, float)[g], np.asarray(su, float)[g], x[g], Cp)
                for m, y in zip(rm[j[g]], q):
                    y = 0.0 if y < mn else y
                    if y > loc[s]:
                        y = loc[s] if loc[s] >= mn else 0.0
                    rez[m, s] = tinta[m, s] = y
                    loc[s] -= y
                    ordm += y
            nact += 1
            stm += inv[0] + inv[1]
        pmin = [0.0, 0.0]
        for e in L.ev[L.gs[i]:L.gs[i + 1]]:
            m, fl, f, t = int(e["m"]), int(e["fl"]), float(e["f"]), int(e["t"])
            s = fl & PARTE
            sg = 1 - 2 * s
            inch = pos[m] * sg < 0
            if not c["exact"] and not fl & (IESE if inch else INTRA):
                continue
            dl, p = -1.0, int(pos[m] < 0)
            opresc = 0 < c["fr_stoc"] < inv[p] or 0 < c["fr_net"] < inv[p] - inv[1 - p]
            if inch and c["dst"] is not None and i >= franat:
                q = max(int(np.searchsorted(c["vst"], (t - tdes[m]) / 60000.0, "right")) - 1, 0)
                dl = float(c["dst"][q, i // (L.NM // c["dst"].shape[1]), m, p])
                if dl >= 1e5:
                    if not opresc:
                        continue
                    dl = 0.0
            if inch and dl < 0 and (av is not None or mu is not None):
                if (av[m, p] if av is not None else -mu[m] if p else mu[m]) > c["mu_h"] and not opresc:
                    continue
            if not f > 0 or (a < 0 and not inch) or (not (max(w2[m]) > 0 and a >= 0) and pos[m] == 0):
                continue
            w = float(w2[m, s]) if a >= 0 and w2[m, s] > 0 else hs[m] + 5
            pu = pos[m] * f
            u = lim(pu / cap, 1)
            if inch and dl >= 0:
                d = dl
            elif inch:
                d = c["ies_pb"] + c["ies_hs"] * hs[m]
                if c["ies_tau"] > 0:
                    d *= max(0.0, 1 - (t - tdes[m]) / 60000.0 / c["ies_tau"])
                if c["ies_av"] != 0 and (av is not None or mu is not None):
                    d += c["ies_av"] * (av[m, p] if av is not None else -mu[m] if p else mu[m])
                d = max(d, 0.0)
            else:
                d = max(w + sg * c["k_inc"] * u * w, 0.5 * w)
            if not inch and c["zgomot"] > 0:
                d += c["zgomot"] * (zar(c["samanta"], i * M + m, 2 + s) + zar(c["samanta"], i * M + m, 4 + s) - 1)
            P, gg = f * (1 - sg * d * 1e-4) / tick[m], int(e["ep0"]) * (1 - sg * (0 if inch else c["dbb"]) * 1e-4)
            iP = min(math.floor(P + 1e-6), math.floor(gg + 1e-6)) if s == 0 else max(math.ceil(P - 1e-6), math.ceil(gg - 1e-6))
            if inch:
                Q_ = abs(pu) / f
                if rem[m, s] < 0 or t >= tr[m, s] or rem[m, s] > Q_:
                    rem[m, s] = Q_
            else:
                des = on[m] and a >= 0 and w2[m, s] > 0 and rz[m] < c["part"] * L.adv[zi][m]
                Qd = min(Q if c["x"] else tinta[m, s], cap - abs(pu)) if des else 0.0
                tn = min(Qd if Qd >= mn else 0.0, rez[m, s] + max(loc[s], 0))
                tn = tn if tn >= mn else 0.0
                if rem[m, s] < 0 or t >= tr[m, s]:
                    loc[s] -= tn - rez[m, s]
                    rez[m, s] = tn
                    rem[m, s] = tn / f
                elif rem[m, s] > tn / f:
                    rem[m, s] = tn / f
            pr = int(e["pr"])
            if not rem[m, s] > 0 or not ((iP >= pr if s == 0 else iP <= pr) if fl & NOU else (iP > pr if s == 0 else iP < pr)):
                continue
            if (not inch or c["y"]) and c["rateaza"] > 0 and zar(c["samanta"], i * M + m, 6 + s if inch else s) < c["rateaza"]:
                continue
            q, px, ab = min(rem[m, s], float(e["q"]) * c["scara_q"]), iP * tick[m], abs(pos[m])
            tx = q * px * c["fm"] * 1e-4
            rem[m, s] -= q
            tr[m, s] = t + c["lat"]
            if pos[m] * sg >= 0:
                tdes[m] = (tdes[m] * ab + t * q) / (ab + q)
            elif q > ab:
                tdes[m] = t
            pos[m] += sg * q
            if abs(pos[m]) * px < 1e-6:
                pos[m] = 0
            murdar[m] = True
            if F[m] > 0:
                f_[m] = F[m]
            cash[m] -= sg * q * px + tx
            bani -= sg * q * px + tx
            st["comision"] += tx
            st["rulaj"] += q * px
            rz[m] += q * px
            if inch:
                inv[1 - s] -= q * f
                loc[1 - s] += q * f
            else:
                inv[s] += q * f
                st["intrat"] += q * px
                pmin[s] += q * px
                rez[m, s] -= q * f
                if rez[m, s] < 0:
                    loc[s] += rez[m, s]
                    rez[m, s] = 0
                st["stoc_max"] = max(st["stoc_max"], inv[s])
            scrie(m, sg, 2 if fl & NOU else 0, inch, 0, i, 0, t, px, q, f, d)
        for s in (0, 1):
            u5[s], u60[s] = u5[s] * math.exp(-1 / 5) + pmin[s], u60[s] * math.exp(-1 / 60) + pmin[s]
        ult = i + 1 == N1
        H = np.flatnonzero(pos)
        v = np.where(np.isfinite(Vu[H]), Vu[H], f_[H])
        eq, brut = bani + float(pos[H] @ v), float(np.abs(pos[H]) @ v)
        mort = c["mm"] > 0 and brut > 0 and c["capital"] + eq < c["mm"] * brut
        if mort:
            lich = i
        if ult or mort:
            for m in H:
                cst = abs(pos[m]) * Vu[m] * (hs[m] + c["slip"] + c["ft"] + (c["taxa_lich"] if mort else 0)) * 1e-4
                cash[m] -= cst
                bani -= cst
                eq -= cst
                st["imediat"] += cst
        if (i + 1) % 1440 == 0 or ult or mort:
            for m in np.flatnonzero(murdar | (pos != 0)):
                e = cash[m] + (pos[m] * Vu[m] if pos[m] else 0.0)
                if e == e:
                    if pz is not None:
                        pz[m, zi] += e - eq0[m]
                    zile[zi] += e - eq0[m]
                    eq0[m] = e
            eqzi = eq
        if eqm is not None:
            eqm[i] = eq
        varf = max(varf, eq)
        st["scadere"], st["minim"] = max(st["scadere"], varf - eq), min(st["minim"], eq)
        inel.append(eq)
        st["ora_rea"] = min(st["ora_rea"], eq - (inel[-61] if len(inel) > 60 else 0.0))
        if mort:
            break
    R[:] = [eq, st["comision"], st["finantare"], st["rulaj"], st["imediat"], st["minim"], st["scadere"], st["ora_rea"], st["stoc_max"], ordm / max(nact, 1), nf, lich, st["intrat"], stm / max(nact, 1), 0, 0]
