"""Detector de figuri pe grafic: W, M, cozi, suport/rezistență, linii de trend, triunghi, cap și umeri.

Numai biblioteca standard. Fără privit în viitor: o figură apare abia la închiderea barei care o confirmă, iar un pivot
contează numai după K bare. Același cod a fost folosit la studiu (studiu.py), deci procentele din procente.json sunt ale lui.

    detecteaza(bare, acum_ms=None) -> [{tip, sens, ts_confirmare, puncte: [[ts, preț], ...], nivel}, ...]

bare: listă crescătoare de [ts, o, h, l, c, ...] sau dicționare cu cheile ts, o, h, l, c. DOAR bare închise; dacă ultima e
încă în lucru, dă acum_ms și ea e scoasă. ts_confirmare = ts-ul (deschiderea) barei de confirmare; figura e cunoscută la
închiderea ei. Pentru rezultate stabile dă cel puțin MIN_BARE bare înaintea zonei desenate.

Figurile „de jos” sunt calculate direct; cele „de sus” sunt aceleași reguli pe graficul întors (preț -> -preț).
"""
import json
from pathlib import Path

K = 3                    # bare de fiecare parte care confirmă un pivot
N_ATR = 14
MIN_BARE = 250           # memoria maximă a regulilor (120 + 60 + ATR, rotunjit)
P = {
    "W": dict(dist=(5, 60), egal=0.75, inaltime=2.0, inainte=20, asteptare=30),
    "coada": dict(fereastra=20, parte=0.60, corp=2.0, marime=1.0),
    "nivel": dict(memorie=120, toleranta=0.5, separare=5, plecare=1.5, viata=60, atingere=0.25, revenire=0.5, strapungere=1.0, rupere=0.5),
    "trend": dict(dist=(10, 60), panta=1.0, tol=0.25, plecare=1.5, viata=60, atingere=0.25, revenire=0.5, strapungere=1.0, rupere=0.5),
    "triunghi": dict(intindere=(15, 60), start=3.0, ingustare=0.75, minim=0.5, plat=0.02, tol=0.25, asteptare=30),
    "cap": dict(intindere=(10, 90), umeri=1.5, cap=1.0, inaltime=3.0, raport=2.5, asteptare=30),
}
TIPURI = {  # tip -> (sens, nume de afișat)
    "W": ("LONG", "W (dublu minim)"), "M": ("SHORT", "M (dublu maxim)"),
    "coada_jos": ("LONG", "Coadă lungă jos"), "coada_sus": ("SHORT", "Coadă lungă sus"),
    "respingere_suport": ("LONG", "Respingere la suport"), "respingere_rezistenta": ("SHORT", "Respingere la rezistență"),
    "rupere_rezistenta": ("LONG", "Rupere rezistență"), "rupere_suport": ("SHORT", "Rupere suport"),
    "respingere_trend_urcator": ("LONG", "Respingere la linia urcătoare"),
    "respingere_trend_coborator": ("SHORT", "Respingere la linia coborâtoare"),
    "rupere_trend_coborator": ("LONG", "Rupere linie coborâtoare"), "rupere_trend_urcator": ("SHORT", "Rupere linie urcătoare"),
    "triunghi_sus": ("LONG", "Triunghi rupt în sus"), "triunghi_jos": ("SHORT", "Triunghi rupt în jos"),
    "cap_umeri_inversat": ("LONG", "Cap și umeri inversat"), "cap_umeri": ("SHORT", "Cap și umeri"),
}
_NUME = {  # rolul în calculul „de jos” -> (tip pe graficul drept, tip pe graficul întors)
    "W": ("W", "M"), "coada": ("coada_jos", "coada_sus"), "niv_resp": ("respingere_suport", "respingere_rezistenta"),
    "niv_rup": ("rupere_suport", "rupere_rezistenta"), "tr_resp": ("respingere_trend_urcator", "respingere_trend_coborator"),
    "tr_rup": ("rupere_trend_urcator", "rupere_trend_coborator"), "tri": ("triunghi_sus", "triunghi_jos"),
    "cap": ("cap_umeri_inversat", "cap_umeri"),
}


def _atr(h, l, c):
    """Media simplă a ultimelor N_ATR mișcări adevărate; None cât nu sunt destule bare."""
    n, a = len(c), [None] * len(c)
    tr = [0.0] * n
    for i in range(1, n):
        tr[i] = max(h[i], c[i - 1]) - min(l[i], c[i - 1])
    for i in range(N_ATR, n):
        v = sum(tr[i - N_ATR + 1:i + 1]) / N_ATR      # recalculat din zero: nu depinde de începutul istoricului
        a[i] = v if v > 0 else None
    return a


def _pivoti(l):
    """Minime locale; pivotul j e cunoscut abia la bara j+K."""
    out = []
    for j in range(K, len(l) - K):
        x = l[j]
        if x < l[j - 1] and x <= l[j + 1] and x < min(l[j - K:j]) and x <= min(l[j + 1:j + K + 1]):
            out.append(j)
    return out


def _trecere(o, h, l, c, a, jos, sus):
    """Regulile „de jos”. jos/sus = indicii pivoților de minim/maxim. Dă (rol, bara confirmării, [(idx, preț)...], nivel)."""
    n, out = len(c), []

    # W: două minime apropiate, gât între ele, confirmat de prima închidere peste gât
    p = P["W"]
    for k, p2 in enumerate(jos):
        t0 = p2 + K
        at = a[t0]
        if at is None:
            continue
        for p1 in reversed(jos[max(0, k - 20):k]):
            d = p2 - p1
            if d < p["dist"][0]:
                continue
            if d > p["dist"][1] or p1 < p["inainte"]:
                break
            m1, m2 = l[p1], l[p2]
            if abs(m1 - m2) > p["egal"] * at:
                continue
            podea = min(m1, m2)
            gat = max(h[p1 + 1:p2])
            if gat - max(m1, m2) < p["inaltime"] * at or min(l[p1:p2 + 1]) < podea or max(h[p1 - p["inainte"]:p1]) < gat:
                continue
            q = h.index(gat, p1 + 1, p2)
            for i in range(p2 + 1, min(n, p2 + p["asteptare"] + 1)):
                if l[i] < podea:
                    break
                if i >= t0 and c[i] > gat:
                    out.append(("W", i, [(p1, m1), (q, gat), (p2, m2), (i, c[i])], gat))
                    break
            break

    # Coadă lungă jos la minimul ultimelor bare
    p = P["coada"]
    w = p["fereastra"]
    for i in range(max(w, N_ATR + 1), n):
        r = h[i] - l[i]
        cap = o[i] if o[i] < c[i] else c[i]
        coada = cap - l[i]
        if r <= 0 or coada < p["parte"] * r or a[i - 1] is None or r < p["marime"] * a[i - 1] or coada < p["corp"] * abs(c[i] - o[i]):
            continue
        if l[i] <= min(l[i - w + 1:i]):
            out.append(("coada", i, [(i, l[i]), (i, cap)], l[i]))

    # Suport orizontal: cel puțin 2 minime la același preț; apoi respingere sau rupere
    p = P["nivel"]
    niv = []                                         # [de la bara, până la bara, nivel, atr, atingeri]
    for k, b in enumerate(jos):
        t0 = b + K
        at = a[t0]
        if at is None:
            continue
        grup = [b]
        for q in reversed(jos[:k]):
            if b - q > p["memorie"]:
                break
            if grup[-1] - q >= p["separare"] and abs(l[q] - l[b]) <= p["toleranta"] * at:
                grup.append(q)
        if len(grup) < 2:
            continue
        niv_p = sum(l[q] for q in grup) / len(grup)
        if min(c[grup[-1]:t0 + 1]) < niv_p - p["rupere"] * at:
            continue
        for v in niv:                                # nivelul nou îl înlocuiește pe cel vechi din același loc
            if v[1] > t0 and abs(v[2] - niv_p) <= p["toleranta"] * at:
                v[1] = t0
        niv.append([t0 + 1, min(n - 1, b + p["viata"]), niv_p, at, grup[::-1]])
    for d, e, nv, at, grup in niv:
        varf, resp = max(h[grup[-1] + 1:d]), False
        for i in range(d, e + 1):
            pct = [(q, l[q]) for q in grup]
            if c[i] < nv - p["rupere"] * at:
                out.append(("niv_rup", i, pct + [(i, c[i])], nv))
                break
            if (not resp and varf >= nv + p["plecare"] * at and nv - p["strapungere"] * at <= l[i] <= nv + p["atingere"] * at
                    and c[i] >= nv + p["revenire"] * at and c[i] > o[i]):
                out.append(("niv_resp", i, pct + [(i, l[i])], nv))
                resp = True
            if h[i] > varf:
                varf = h[i]

    # Linie urcătoare prin două minime; apoi respingere sau rupere
    p = P["trend"]
    linii = []
    for k, b in enumerate(jos):
        t0 = b + K
        at = a[t0]
        if at is None:
            continue
        for x in jos[max(0, k - 20):k]:              # cea mai lungă linie valabilă
            d = b - x
            if d > p["dist"][1]:
                continue
            if d < p["dist"][0]:
                break
            if l[b] - l[x] < p["panta"] * at:
                continue
            m = (l[b] - l[x]) / d
            if any(c[i] < l[x] + m * (i - x) - p["tol"] * at for i in range(x, t0 + 1)):
                continue
            if linii and linii[-1][1] > t0:          # o singură linie urcătoare activă
                linii[-1][1] = t0
            linii.append([t0 + 1, min(n - 1, b + p["viata"]), x, b, m, at])
            break
    for d, e, x, b, m, at in linii:
        varf, resp = max(h[b + 1:d]), False
        for i in range(d, e + 1):
            y = l[x] + m * (i - x)
            if c[i] < y - p["rupere"] * at:
                out.append(("tr_rup", i, [(x, l[x]), (b, l[b]), (i, y)], y))
                break
            if (not resp and varf >= y + p["plecare"] * at and y - p["strapungere"] * at <= l[i] <= y + p["atingere"] * at
                    and c[i] >= y + p["revenire"] * at and c[i] > o[i]):
                out.append(("tr_resp", i, [(x, l[x]), (b, l[b]), (i, y)], y))
                resp = True
            if h[i] > varf:
                varf = h[i]

    # Triunghi: ultimele două maxime și ultimele două minime se apropie; confirmat de închiderea deasupra
    p = P["triunghi"]
    ij = iu = 0
    for t0 in sorted({q + K for q in jos} | {q + K for q in sus}):
        while ij < len(jos) and jos[ij] + K <= t0:
            ij += 1
        while iu < len(sus) and sus[iu] + K <= t0:
            iu += 1
        at = a[t0]
        if at is None or ij < 2 or iu < 2:
            continue
        j1, j2, s1, s2 = jos[ij - 2], jos[ij - 1], sus[iu - 2], sus[iu - 1]
        st, dr = min(j1, s1), max(j2, s2)
        if not p["intindere"][0] <= dr - st <= p["intindere"][1]:
            continue
        mj, ms = (l[j2] - l[j1]) / (j2 - j1), (h[s2] - h[s1]) / (s2 - s1)
        if ms > p["plat"] * at or mj < -p["plat"] * at or mj <= ms:
            continue
        lat0 = (h[s1] + ms * (st - s1)) - (l[j1] + mj * (st - j1))
        lat1 = (h[s1] + ms * (t0 - s1)) - (l[j1] + mj * (t0 - j1))
        if lat0 < p["start"] * at or lat1 < p["minim"] * at or lat1 > p["ingustare"] * lat0:
            continue
        tol = p["tol"] * at
        if any(c[i] > h[s1] + ms * (i - s1) + tol or c[i] < l[j1] + mj * (i - j1) - tol for i in range(st, t0)):
            continue
        for i in range(t0, min(n, dr + p["asteptare"] + 1)):
            ys, yj = h[s1] + ms * (i - s1), l[j1] + mj * (i - j1)
            if ys <= yj or c[i] < yj - tol:
                break
            if c[i] > ys + tol:
                out.append(("tri", i, [(s1, h[s1]), (s2, h[s2]), (j1, l[j1]), (j2, l[j2]), (i, c[i])], ys))
                break

    # Cap și umeri inversat: minim, minim mai jos, minim; confirmat de închiderea peste linia gâtului
    p = P["cap"]
    for k, u2 in enumerate(jos):
        t0 = u2 + K
        at = a[t0]
        if at is None:
            continue
        gasit = False
        ant = [q for q in jos[max(0, k - 30):k] if u2 - q <= p["intindere"][1]]
        for y in range(len(ant) - 1, 0, -1):
            cp = ant[y]
            if l[u2] - l[cp] < p["cap"] * at or min(l[cp:u2 + 1]) < l[cp]:
                continue
            for u1 in reversed(ant[:y]):
                s, d = cp - u1, u2 - cp
                if u2 - u1 < p["intindere"][0] or max(s, d) > p["raport"] * min(s, d):
                    continue
                if l[u1] - l[cp] < p["cap"] * at or abs(l[u1] - l[u2]) > p["umeri"] * at or min(l[u1:cp + 1]) < l[cp]:
                    continue
                g1, g2 = max(h[u1 + 1:cp]), max(h[cp + 1:u2])
                q1, q2 = h.index(g1, u1 + 1, cp), h.index(g2, cp + 1, u2)
                m = (g2 - g1) / (q2 - q1)
                if g1 + m * (cp - q1) - l[cp] < p["inaltime"] * at:
                    continue
                gasit = True
                if any(c[i] > g1 + m * (i - q1) for i in range(q2 + 1, u2 + 1)):
                    break
                for i in range(u2 + 1, min(n, u2 + p["asteptare"] + 1)):
                    if l[i] < l[cp]:
                        break
                    yg = g1 + m * (i - q1)
                    if i >= t0 and c[i] > yg:
                        out.append(("cap", i, [(u1, l[u1]), (q1, g1), (cp, l[cp]), (q2, g2), (u2, l[u2]), (i, c[i])], yg))
                        break
                break
            if gasit:
                break
    return out


def _indici(o, h, l, c):
    """(tip, bara confirmării, [(idx, preț)...], nivel), în ordinea confirmării, cel mult una pe tip și bară."""
    a = _atr(h, l, c)
    jos, nh = _pivoti(l), [-x for x in h]
    sus = _pivoti(nh)
    no, nl, nc = [-x for x in o], [-x for x in l], [-x for x in c]
    out, vazut = [], set()
    for rol, i, pct, nv in _trecere(o, h, l, c, a, jos, sus):
        t = _NUME[rol][0]
        if (t, i) not in vazut:
            vazut.add((t, i)); out.append((t, i, pct, nv))
    for rol, i, pct, nv in _trecere(no, nl, nh, nc, a, sus, jos):
        t = _NUME[rol][1]
        if (t, i) not in vazut:
            vazut.add((t, i)); out.append((t, i, [(x, -y) for x, y in pct], -nv))
    out.sort(key=lambda r: (r[1], r[0]))
    return out


def detecteaza(bare, acum_ms=None):
    if not bare:
        return []
    if isinstance(bare[0], dict):
        bare = [(b["ts"], b["o"], b["h"], b["l"], b["c"]) for b in bare]
    if acum_ms is not None and len(bare) > 1:
        pas = min(y[0] - x[0] for x, y in zip(bare, bare[1:]))
        while bare and bare[-1][0] + pas > acum_ms:
            bare = bare[:-1]
    ts = [b[0] for b in bare]
    o, h, l, c = ([float(b[k]) for b in bare] for k in (1, 2, 3, 4))
    return [{"tip": t, "sens": TIPURI[t][0], "ts_confirmare": ts[i], "puncte": [[ts[x], y] for x, y in pct], "nivel": nv}
            for t, i, pct, nv in _indici(o, h, l, c)]


def procente(cale=None):
    """Reușita măsurată la studiu: {interval: {tip: {procent, procent_martor, cazuri, medie_neta_pct, trece}}}."""
    with open(cale or Path(__file__).with_name("procente.json"), encoding="utf-8") as f:
        return json.load(f)
