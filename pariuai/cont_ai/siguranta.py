"""Siguranța afișată: probabilitatea că media netă e pozitivă. Pornește sceptic (jumătate din Sharpe-ul din trecut, cu eroarea lui întreagă) și se schimbă numai cu rezultatele din exercițiu."""
import datetime as dt
import math

from .regula import P, ZI, numar

AN = 365.0


def _phi(x): return .5 * math.erfc(-x / 2 ** .5)


def sharpe(zile) -> tuple:
    """(Sharpe pe an, varianța lui) din randamente zilnice; None sub 10 zile sau fără mișcare. Pentru semnul mediei contează numai eroarea mediei: 365 / zile."""
    n = len(zile)
    if n < 10:
        return None
    m = math.fsum(zile) / n; sd = math.sqrt(math.fsum((x - m) ** 2 for x in zile) / (n - 1))
    if sd <= 0:
        return None
    return m / sd * AN ** .5, AN / n


def probabilitate(sharpe_trecut, ani_trecut, zile) -> float | None:
    """Procent. Presupunerea de pornire: normală, media = jumătate din Sharpe-ul din trecut, varianța = cea a estimării lui; apoi se combină după precizie cu Sharpe-ul din exercițiu."""
    if sharpe_trecut is None or not ani_trecut:
        return None
    m, v = sharpe_trecut / 2, 1 / ani_trecut; x = sharpe(zile)
    if x:
        w = 1 / v + 1 / x[1]; m, v = (m / v + x[0] / x[1]) / w, 1 / w
    return round(100 * _phi(m / math.sqrt(v)), 1)


def oprire_sursa(id_, zile) -> str | None:
    """Regula de oprire a unei surse, pe exercițiul ei la expunere 1. Se uită la tot drumul, deci o oprire rămâne oprire și după ce sursa își revine. zile = [(ziua, câștigul în USD la 10.000)]"""
    r, B, varf = P["oprire_sursa"].get(id_), P["baza"], 0.0
    if not r or not zile:
        return None
    for _, v in zile:
        varf = max(varf, v)
        if varf - v >= r["scadere"] * B:
            return f"exercițiul ei a scăzut cu {numar(100 * (varf - v) / B)}% din vârf (limita {numar(100 * r['scadere'], 0)}%)"
    for s, prag in r["praguri"]:
        x = next((v for z, v in zile if z >= zile[0][0] + 7 * s), None)
        if x is not None and x < prag * B:
            return f"după {s} de săptămâni exercițiul ei era la {numar(100 * x / B)}%, sub pragul de {numar(100 * prag, 0)}%"
    return None


def regula_text(id_) -> str:
    """Regula de oprire a sursei, în cuvinte, din aceiași parametri pe care îi folosește oprire_sursa"""
    r = P["oprire_sursa"].get(id_)
    if not r:
        return ""
    return f"Iese definitiv din cont dacă exercițiul ei scade cu {numar(100 * r['scadere'], 0)}% din vârf" + "".join(f", dacă la {s} de săptămâni e sub {numar(100 * x, 0) + '%' if x else 'zero'}" for s, x in r["praguri"]) + "."


def oprire_cont(saptamani, total) -> str | None:
    """Regula contului întreg, la o dată fixată la pornire: câștigul total (fracție) față de banii de pornire. Întoarce motivul opririi."""
    p = {s: x for s, x in P["oprire_cont"]}.get(saptamani)
    return None if p is None or total >= p else f"la {saptamani} de săptămâni contul e la {numar(100 * total)}% față de pornire, sub {f'pragul de {numar(100 * p, 0)}%' if p else 'zero'}; judecătorul îl rejudecă"


def regula_cont(lim) -> str:
    """Când se oprește singur contul, în cuvinte, din aceiași parametri pe care îi folosește regula"""
    return f"Contul închide tot și se oprește la −{numar(100 * lim['oprire'], 0)}% față de vârf" + "".join(f"{' și' if i == len(P['oprire_cont']) - 1 else ','} la {s} de săptămâni dacă e sub {numar(100 * x, 0) + '%' if x else 'zero'}" for i, (s, x) in enumerate(P["oprire_cont"])) + ". Repornește numai Cosmin."


def verdicte(start_ms, acum_ms, zile, sharpe_trecut, ani_trecut) -> list:
    """Datele de verdict și, când au trecut, propunerea calculată numai din zilele de până atunci. zile = [(ziua, randament)]"""
    z0, o = start_ms // 1000 // ZI, []
    for s in P["verdicte_sapt"]:
        z = z0 + 7 * s; r = None
        if acum_ms // 1000 // ZI >= z:
            p = probabilitate(sharpe_trecut, ani_trecut, [x for d, x in zile if d <= z]); r = None if p is None else {"siguranta_pct": p, "propunere": "se oprește" if p < 35 else "rămâne în exercițiu" if p < 60 else "merge mai departe"}
        o.append({"data": (dt.date(1970, 1, 1) + dt.timedelta(days=int(z))).isoformat(), "saptamani": s, "rezultat": r})
    return o
