"""Formele pe care le vede creierul geometric: cele 16 figuri de până acum (`grafic/figuri.py`, neschimbate) și încă 28: canal, pană, dreptunghi, steag, minim triplu, cupă cu toartă, retragere la Fibonacci, AB = CD,
Gartley, Liliacul, Fluturele, Crabul, înghițire, steaua dimineții, trei soldați, bară interioară, fiecare în sus și în jos (cele de sus sunt aceleași reguli pe graficul întors).

Nimic nu privește în viitor: un pivot contează după K bare, iar forma apare la închiderea barei care o confirmă. Pragurile sunt în ATR (mișcarea obișnuită a unei bare) și au fost scrise înainte de orice rezultat.

    toate(o, h, l, c) -> [(tip, bara, [(bara, preț)...], nivel), ...], în ordinea confirmării
"""
from __future__ import annotations

import numpy as np

from ..grafic import figuri as F

K, N_ATR = F.K, F.N_ATR
ROLURI = ("canal", "pana", "dreptunghi", "steag", "triplu", "cupa", "fib", "abcd", "gartley", "liliac", "fluture", "crab", "inghitire", "steaua", "trei", "interioara")
NOI = {  # rol -> (numele în sus, numele în jos)
    "canal": ("Canal coborâtor rupt în sus", "Canal urcător rupt în jos"), "pana": ("Pană coborâtoare ruptă în sus", "Pană urcătoare ruptă în jos"),
    "dreptunghi": ("Dreptunghi rupt în sus", "Dreptunghi rupt în jos"), "steag": ("Steag în urcare", "Steag în coborâre"), "triplu": ("Minim triplu", "Maxim triplu"),
    "cupa": ("Cupă cu toartă", "Cupă întoarsă"), "fib": ("Retragere la Fibonacci, în urcare", "Retragere la Fibonacci, în coborâre"), "abcd": ("AB = CD, întoarcere în sus", "AB = CD, întoarcere în jos"),
    "gartley": ("Gartley în sus", "Gartley în jos"), "liliac": ("Liliacul în sus", "Liliacul în jos"), "fluture": ("Fluturele în sus", "Fluturele în jos"), "crab": ("Crabul în sus", "Crabul în jos"),
    "inghitire": ("Înghițire în sus", "Înghițire în jos"), "steaua": ("Steaua dimineții", "Steaua serii"), "trei": ("Trei soldați", "Trei corbi"), "interioara": ("Bară interioară, ruptă în sus", "Bară interioară, ruptă în jos")}
TIPURI = {**F.TIPURI, **{r + "_sus": ("LONG", n[0]) for r, n in NOI.items()}, **{r + "_jos": ("SHORT", n[1]) for r, n in NOI.items()}}
VECHI_ROL = {"W": "W", "M": "W", "coada_jos": "coada", "coada_sus": "coada", "respingere_suport": "niv_resp", "respingere_rezistenta": "niv_resp", "rupere_rezistenta": "niv_rup", "rupere_suport": "niv_rup",
             "respingere_trend_urcator": "tr_resp", "respingere_trend_coborator": "tr_resp", "rupere_trend_coborator": "tr_rup", "rupere_trend_urcator": "tr_rup", "triunghi_sus": "tri", "triunghi_jos": "tri", "cap_umeri_inversat": "cap", "cap_umeri": "cap"}
FELURI = (*dict.fromkeys(VECHI_ROL.values()), *ROLURI)       # 8 + 16: felul formei, fără sens
FEL = {**VECHI_ROL, **{f"{r}_{x}": r for r in ROLURI for x in ("sus", "jos")}}
RUPERE, TOL = .25, .25                                       # cât trebuie să treacă închiderea de linie; cât are voie să iasă din formă pe drum


def atr(h, l, c):
    """Media ultimelor N_ATR mișcări adevărate; NaN cât nu sunt destule bare."""
    n = len(c)
    a = np.full(n, np.nan)
    if n > N_ATR:
        tr = np.maximum(h[1:], c[:-1]) - np.minimum(l[1:], c[:-1])
        s = np.cumsum(np.r_[0.0, tr])
        a[N_ATR:] = (s[N_ATR:] - s[:-N_ATR]) / N_ATR
    a[~(a > 0)] = np.nan
    return a


def pivoti(l):
    """Minimele locale, ca în `figuri._pivoti`; pivotul j e cunoscut la bara j + K."""
    n = len(l)
    if n < 2 * K + 1:
        return np.zeros(0, int)
    x = l[K:n - K]
    ok = np.ones(len(x), bool)
    for d in range(1, K + 1):
        ok &= (x < l[K - d:n - K - d]) & (x <= l[K + d:n - K + d])
    return np.flatnonzero(ok) + K


def _min_mobil(x, w):
    """Minimul ultimelor w valori, cu cea de acum; primele, din câte sunt."""
    y = np.r_[np.full(w - 1, np.inf), x]
    return np.lib.stride_tricks.sliding_window_view(y, w).min(1)


def _zigzag(l, h, jos, sus):
    """Pivoții, pe rând minim și maxim, așa cum se știau atunci: după fiecare pivot nou dă ultimele cinci puncte. Din doi de același fel la rând rămâne cel mai adânc, dar numai de acolo înainte: un minim care
    s-a dovedit mai târziu prea sus a fost, la vremea lui, un minim adevărat. → [[(bara, semn, preț)...]...], semn −1 = minim."""
    z = []
    for j, s in sorted([(int(j), -1) for j in jos] + [(int(j), 1) for j in sus]):
        p = float(l[j] if s < 0 else h[j])
        if z and z[-1][1] == s:
            if (p - z[-1][2]) * s <= 0:
                continue
            z[-1] = (j, s, p)
        else:
            z.append((j, s, p))
        yield z[-5:]


def _rupe(c, y0, m, x0, de_la, pana_la, tol, jos_y0=None, jos_m=0.0, jos_x0=0):
    """Prima închidere peste linia y0 + m (i − x0) + tol, dacă până atunci prețul nu a ieșit pe dedesubt."""
    if pana_la <= de_la:
        return None
    i = np.arange(de_la, pana_la)
    sus = c[de_la:pana_la] > y0 + m * (i - x0) + tol
    k = int(sus.argmax()) if sus.any() else None
    if k is None:
        return None
    if jos_y0 is not None and (c[de_la:de_la + k] < jos_y0 + jos_m * (i[:k] - jos_x0) - tol).any():
        return None
    return de_la + k


def _in_sus(o, h, l, c, a, jos, sus):
    """Formele care spun LONG. Dă (rol, bara, puncte, nivel)."""
    n, out = len(c), []
    L_ = lambda j: float(l[j])  # noqa: E731
    H_ = lambda j: float(h[j])  # noqa: E731

    # Linii: ultimele două maxime și ultimele două minime (canal, pană, dreptunghi)
    ij = iu = 0
    for t0 in sorted({int(q) + K for q in jos} | {int(q) + K for q in sus}):
        while ij < len(jos) and jos[ij] + K <= t0:
            ij += 1
        while iu < len(sus) and sus[iu] + K <= t0:
            iu += 1
        at = a[t0]
        if not at > 0 or ij < 2 or iu < 2:
            continue
        j1, j2, s1, s2 = int(jos[ij - 2]), int(jos[ij - 1]), int(sus[iu - 2]), int(sus[iu - 1])
        st, dr = min(j1, s1), max(j2, s2)
        if not 12 <= dr - st <= 80:
            continue
        mj, ms = (L_(j2) - L_(j1)) / (j2 - j1), (H_(s2) - H_(s1)) / (s2 - s1)
        lat0 = H_(s1) + ms * (st - s1) - L_(j1) - mj * (st - j1)
        lat1 = H_(s1) + ms * (t0 - s1) - L_(j1) - mj * (t0 - j1)
        if lat0 < 2 * at or lat1 < .5 * at:
            continue
        i = np.arange(st, t0)
        if (c[st:t0] > H_(s1) + ms * (i - s1) + TOL * at).any() or (c[st:t0] < L_(j1) + mj * (i - j1) - TOL * at).any():
            continue
        med = (ms + mj) / 2
        rol = ("dreptunghi" if max(abs(ms), abs(mj)) <= .03 * at and lat1 >= 2.5 * at else
               "canal" if med <= -.06 * at and abs(ms - mj) <= .35 * abs(med) else
               "pana" if ms < mj < -.02 * at and lat1 <= .75 * lat0 else None)
        if rol:
            k = _rupe(c, H_(s1), ms, s1, t0, min(n, dr + 31), RUPERE * at, L_(j1), mj, j1)
            if k is not None:
                y = H_(s1) + ms * (k - s1)
                out.append((rol, k, [(s1, H_(s1)), (s2, H_(s2)), (j1, L_(j1)), (j2, L_(j2)), (k, float(c[k]))], y))

    # Minim triplu: trei minime la același preț, confirmat de închiderea peste gât
    for k3 in range(2, len(jos)):
        p1, p2, p3 = (int(jos[k3 - d]) for d in (2, 1, 0))
        t0 = p3 + K
        at = a[t0]
        if not at > 0 or p3 - p1 > 120 or min(p2 - p1, p3 - p2) < 5:
            continue
        m = (L_(p1), L_(p2), L_(p3))
        if max(m) - min(m) > .75 * at or l[p1:p3 + 1].min() < min(m):
            continue
        q = p1 + int(h[p1:p3].argmax())
        gat = H_(q)
        if gat - max(m) < 2 * at:
            continue
        k = _rupe(c, gat, 0.0, 0, t0, min(n, p3 + 31), RUPERE * at, min(m))
        if k is not None:
            out.append(("triplu", k, [(p1, m[0]), (q, gat), (p2, m[1]), (p3, m[2]), (k, float(c[k]))], gat))

    # Steag și cupă: pornesc dintr-un maxim
    for k1, p1 in enumerate(sus):
        p1 = int(p1)
        t0 = p1 + K
        at = a[p1]
        if not at > 0:
            continue
        v = H_(p1)
        st = max(0, p1 - 15)
        p0 = st + int(l[st:p1 + 1].argmin())
        inalt = v - L_(p0)
        if inalt >= 5 * at and p1 - p0 >= 2:
            k = _rupe(c, v, 0.0, 0, max(t0, p1 + 4), min(n, p1 + 21), RUPERE * at)
            if k is not None:
                fund = float(l[p1 + 1:k].min())
                if .12 * inalt <= v - fund <= .5 * inalt and h[p1 + 1:k].max() <= v + RUPERE * at:
                    q = p1 + 1 + int(l[p1 + 1:k].argmin())
                    out.append(("steag", k, [(p0, L_(p0)), (p1, v), (q, fund), (k, float(c[k]))], v))
        for p2 in sus[k1 + 1:k1 + 30]:
            p2 = int(p2)
            if p2 - p1 < 30:
                continue
            if p2 - p1 > 120 or p2 + K >= n:
                break
            at2 = a[p2 + K]
            if not at2 > 0 or abs(H_(p2) - v) > at2 or h[p1 + 1:p2].max() > max(v, H_(p2)):
                continue
            q = p1 + int(l[p1:p2].argmin())
            fund, tr = L_(q), (p2 - p1) / 3
            ad = min(v, H_(p2)) - fund
            if ad < 4 * at2 or not p1 + tr * .7 <= q <= p2 - tr * .7 or float(np.mean(l[int(p1 + tr):int(p2 - tr)])) > fund + .4 * ad:
                break
            nv = max(v, H_(p2))
            k = _rupe(c, nv, 0.0, 0, p2 + K, min(n, p2 + 21), RUPERE * at2)
            if k is not None and l[p2 + 1:k].min() >= min(v, H_(p2)) - .4 * ad:
                w = p2 + 1 + int(l[p2 + 1:k].argmin())
                out.append(("cupa", k, [(p1, v), (q, fund), (p2, H_(p2)), (w, L_(w)), (k, float(c[k]))], nv))
            break

    # Rapoarte între picioare: Fibonacci, AB = CD, armonicele. Se judecă la minimul de la capăt, când e cunoscut
    for Z in _zigzag(l, h, jos, sus):
        q, (d, s, pd) = len(Z) - 1, Z[-1]
        if s > 0 or d + K >= n or q < 2 or not a[d + K] > 0:
            continue
        at, i = a[d + K], d + K
        if c[i] < pd + .3 * at:                              # întoarcerea trebuie să se vadă deja
            continue
        (xc, _, pc), (xb, _, pb) = Z[q - 1], Z[q - 2]
        picior = pc - pb                                     # ultimul picior în sus
        if picior >= 5 * at and xc - xb <= 40 and d - xc <= 40 and .33 <= (pc - pd) / picior <= .66:
            out.append(("fib", i, [(xb, pb), (xc, pc), (d, pd), (i, float(c[i]))], pd))
        if q < 3:
            continue
        xa, _, pa = Z[q - 3]
        ab, bc, cd = pa - pb, pc - pb, pc - pd
        if ab < 2 * at or not 0 < bc / ab <= 1:
            continue
        if .9 <= cd / ab <= 1.15 and .5 <= bc / ab <= .8 and .5 <= (d - xc) / max(xb - xa, 1) <= 2 and pd < pb:
            out.append(("abcd", i, [(xa, pa), (xb, pb), (xc, pc), (d, pd), (i, float(c[i]))], pd))
        if q < 4 or not .35 <= bc / ab <= .92:
            continue
        xx, _, px = Z[q - 4]
        xa_ = pa - px
        if xa_ < 3 * at or d - xx > 150:
            continue
        r, f = ab / xa_, (pa - pd) / xa_
        rol = ("gartley" if abs(r - .618) <= .07 and abs(f - .786) <= .05 else "liliac" if .35 <= r <= .53 and abs(f - .886) <= .05 else
               "fluture" if abs(r - .786) <= .07 and 1.2 <= f <= 1.45 else "crab" if .35 <= r <= .65 and 1.52 <= f <= 1.72 else None)
        if rol:
            out.append((rol, i, [(xx, px), (xa, pa), (xb, pb), (xc, pc), (d, pd), (i, float(c[i]))], pd))

    # Lumânările: două sau trei bare la rând, la minimul ultimelor 20
    if n > 25:
        corp, a1 = c - o, np.r_[np.nan, a[:-1]]
        fund = _min_mobil(l, 20)
        p = lambda x, d: np.r_[np.full(d, np.nan), x[:-d]]  # noqa: E731
        with np.errstate(invalid="ignore"):
            la_minim = np.minimum(l, p(l, 1)) <= p(fund, 1)
            ing = (p(corp, 1) < 0) & (c > p(o, 1)) & (corp >= .8 * a1) & (corp > -p(corp, 1)) & la_minim
            ste = (p(corp, 2) <= -.8 * a1) & (np.abs(p(corp, 1)) <= .3 * a1) & (c > p(c, 2) - p(corp, 2) / 2) & (corp > 0) & (np.minimum(p(l, 1), p(l, 2)) <= p(fund, 2))
            pl = (corp >= .6 * a1) & (h - c <= .3 * np.maximum(h - l, 1e-300))
            varf = -_min_mobil(-h, 20)
            tre = pl & (p(pl.astype(float), 1) == 1) & (p(pl.astype(float), 2) == 1) & (p(o, 2) <= (p(fund, 3) + p(varf, 3)) / 2)
            inte = (p(h, 1) < p(h, 2)) & (p(l, 1) > p(l, 2)) & (p(h, 2) - p(l, 2) >= 1.2 * p(a, 2)) & (c > p(h, 2))
        for rol, x, d in (("inghitire", ing, 1), ("steaua", ste, 2), ("trei", tre, 2), ("interioara", inte, 2)):
            for i in np.flatnonzero(x):
                i = int(i)
                if i >= N_ATR + 3:
                    nv = H_(i - 2) if rol == "interioara" else float(l[i - d:i + 1].min())
                    out.append((rol, i, [(i - d, H_(i - d) if rol == "interioara" else L_(i - d)), (i, float(c[i]))], nv))
    return out


def noi(o, h, l, c):
    """Numai formele noi, în sus și în jos."""
    o, h, l, c = (np.asarray(x, "f8") for x in (o, h, l, c))
    a, jos, sus = atr(h, l, c), pivoti(l), pivoti(-h)
    out, vazut = [], set()
    for sens, (oo, hh, ll, cc, j, s) in (("sus", (o, h, l, c, jos, sus)), ("jos", (-o, -l, -h, -c, sus, jos))):
        for rol, i, pct, nv in _in_sus(oo, hh, ll, cc, a, j, s):
            t = f"{rol}_{sens}"
            if (t, i) not in vazut:
                vazut.add((t, i))
                out.append((t, i, pct if sens == "sus" else [(x, -y) for x, y in pct], nv if sens == "sus" else -nv))
    return out


def toate(o, h, l, c, vechi=True):
    out = noi(o, h, l, c) + (F._indici(*([float(v) for v in x] for x in (o, h, l, c))) if vechi and len(c) > N_ATR + 2 * K + 2 else [])
    out.sort(key=lambda r: (r[1], r[0]))
    return out
