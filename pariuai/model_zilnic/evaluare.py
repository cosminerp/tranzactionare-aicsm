"""Măsurile M1–M3 și verdictul, calculate numai din baza proprie. Funcția e fixată odată cu protocolul (intră în amprentă)."""
import math

from .registru import CARTI, FEREASTRA, MINIM, PORNIRE, ZI, ZILE, deschide


def nw_t(x, L=4):
    """t Newey-West pe media seriei, ca în studiu."""
    n = len(x)
    if n < 3:
        return None
    m = sum(x) / n; e = [v - m for v in x]; s = sum(v * v for v in e) / n
    for k in range(1, min(L, n - 1) + 1):
        s += 2 * (1 - k / (L + 1)) * sum(a * b for a, b in zip(e[k:], e)) / n
    return m / math.sqrt(s / n) if s > 0 else None


def _rang(x):
    s = sorted(x); return [(s.index(v) + len(s) - s[::-1].index(v) + 1) / 2 for v in x]


def _cor(a, b):
    ma, mb = sum(a) / len(a), sum(b) / len(b); u = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / u if u else 0.0


def alfa(y, x, L=4):
    """Ordonata regresiei y = a + b·x și t-ul ei Newey-West."""
    n = len(y); mx = sum(x) / max(n, 1); sxx = sum((v - mx) ** 2 for v in x)
    if n < 5 or sxx <= 0:
        return None, None
    my = sum(y) / n; b = sum((v - mx) * w for v, w in zip(x, y)) / sxx; a = my - b * mx
    g = [(w - a - b * v) * (1 / n - mx * (v - mx) / sxx) for v, w in zip(x, y)]; s = sum(v * v for v in g)
    for k in range(1, min(L, n - 1) + 1):
        s += 2 * (1 - k / (L + 1)) * sum(p * q for p, q in zip(g[k:], g))
    return a, a / math.sqrt(s) if s > 0 else None


def _pe_saptamani(d):
    s = {}
    for zi, v in d.items():
        s.setdefault(zi // 7, []).append(v)       # săptămâni joi–miercuri, ca în studiu
    return [sum(v) / len(v) for _, v in sorted(s.items())]


def masuri(db, pana_la):
    """M1–M3 numai din ce era închis până la momentul `pana_la`."""
    with deschide(db) as c:
        Z = {}
        for zi, s, v, a, b, la in c.execute("SELECT zi, scor, vol60, mid_in, mid_out, inchis_la FROM scoruri WHERE inchis_la <= ?", (pana_la,)):
            Z.setdefault(zi, []).append((s, -v, math.log(b / a), la))
        cap = {k: dict(c.execute("SELECT zi, valoare FROM capital WHERE carte = ? AND la <= ? ORDER BY zi", (k, pana_la))) for k in CARTI}
        lipsa, ore = c.execute("SELECT COALESCE(SUM(ore_lipsa), 0), COALESCE(SUM((inchis_la - intrat_la) / 3600.0), 0) FROM pozitii WHERE inchis_la <= ?", (pana_la,)).fetchone()
        ratate = c.execute("SELECT COUNT(*) FROM zile WHERE stare = 'ratată' AND scris_la <= ?", (pana_la,)).fetchone()[0]
    ic, icp, excluse = {}, {}, 0
    for zi, L in Z.items():
        if len(L) < MINIM or max(x[3] for x in L) > (zi + ZILE) * ZI + PORNIRE + FEREASTRA:   # prețul final luat prea târziu: ziua nu intră în M1 și M2
            excluse += 1
            continue
        s, v, r = (_rang([x[i] for x in L]) for i in range(3)); a, b, d = _cor(s, r), _cor(s, v), _cor(v, r)
        ic[zi] = a; u = (1 - b * b) * (1 - d * d)
        if u > 0:
            icp[zi] = (a - b * d) / math.sqrt(u)
    R = {}
    for k in CARTI:                                    # randamentul săptămânal: ultimul capital al săptămânii față de cel al săptămânii precedente
        ult = {}
        for zi, v in cap[k].items():
            ult[zi // 7] = v
        w = sorted(ult); R[k] = {b: ult[b] / ult[a] - 1 for a, b in zip(w, w[1:])}
    com = sorted(set(R["model"]) & set(R["martor"])); y, x = ([R[k][w] for w in com] for k in CARTI); al, tal = alfa(y, x)
    m1, m2 = _pe_saptamani(ic), _pe_saptamani(icp); md = lambda v: sum(v) / len(v) if v else None
    net = {k: cap[k][max(cap[k])] / cap[k][min(cap[k])] - 1 if cap[k] else None for k in CARTI}
    return {"zile_masurate": len(ic), "zile_excluse": excluse, "zile_ratate": ratate, "ore_finantare_lipsa_pct": round(100 * lipsa / ore, 2) if ore else None,
            "M1": {"corelatie": md(m1), "t": nw_t(m1)}, "M2": {"corelatie": md(m2), "t": nw_t(m2)}, "M3": {"net": net["model"], "net_martor": net["martor"], "alfa_pe_saptamana": al, "t_alfa": tal}}


def evalueaza(db, acum):
    """Verdictele se iau numai pe datele existente la 26, respectiv 52 de săptămâni de la prima zi scrisă."""
    with deschide(db) as c:
        z0 = c.execute("SELECT MIN(zi) FROM zile WHERE stare = 'scrisă'").fetchone()[0]
    o = {"saptamani": 0 if z0 is None else max(0, (acum - z0 * ZI) // (7 * ZI)), **masuri(db, acum), "la_26": None, "la_52": None}
    if o["saptamani"] >= 26:
        m = masuri(db, (z0 + 182) * ZI); t = m["M1"]["t"]
        o["la_26"] = {**m, "verdict": "SE OPREȘTE" if t is None or t < 1 else "merge mai departe până la 52 de săptămâni"}
    if o["saptamani"] >= 52:
        m = masuri(db, (z0 + 364) * ZI); ok = (m["M1"]["t"] or 0) >= 3 and (m["M2"]["t"] or 0) >= 2 and (m["M3"]["net"] or 0) > 0
        o["la_52"] = {**m, "verdict": "CONTINUĂ" if ok else "NU CONTINUĂ"}
    return o
