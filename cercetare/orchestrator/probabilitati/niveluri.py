"""Probabilitatea nivelurilor atinse in urmatoarea zi si in urmatoarele 7 zile. Numai biblioteca standard; nu trimite ordine, nu citeste retea.

niveluri(bare_zilnice, praguri=None, procente=None, acum_ms=None) -> dict
  bare_zilnice: lista cronologica de (ts_ms, o, h, l, c, vol_usd) sau dict cu ts,o,h,l,c,vol_usd; ts = inceputul zilei UTC.
  acum_ms: daca e dat, bara neinchisa e lasata deoparte. FARA el, apelantul raspunde ca ultima bara e inchisa.
Referinta este ultima inchidere. Un prag x inseamna x * vol * radical(zile). Parametrii (niveluri_parametri.json) sunt antrenati pana la
22.12.2025; anul 2026 este proba lor reala. Directia NU a trecut proba: p_sus este frecventa de baza, "fara avantaj dovedit"."""
from __future__ import annotations

import json
import math
from pathlib import Path

FISIER = Path(__file__).resolve().parent / "niveluri_parametri.json"
ZI_MS = 86_400_000
_P = None


def parametri() -> dict:
    global _P
    if _P is None:
        _P = json.loads(FISIER.read_text(encoding="utf-8"))
    return _P


def _curba(g, z, pas):
    """functia de supravietuire, interpolata pe grila"""
    i = z / pas
    k = int(i)
    if k >= len(g) - 1:
        return g[-1]
    return g[k] + (g[k + 1] - g[k]) * (i - k)


def _lista(bare, acum_ms):
    r = []
    for b in bare:
        if isinstance(b, dict):
            b = (b["ts"], b["o"], b["h"], b["l"], b["c"], b.get("vol_usd", 0.0))
        t, o, h, l, c = int(b[0]), float(b[1]), float(b[2]), float(b[3]), float(b[4])
        v = float(b[5]) if len(b) > 5 and b[5] is not None else 0.0
        if not (all(map(math.isfinite, (o, h, l, c))) and 0 < l <= min(o, c) and h >= max(o, c)):
            raise ValueError(f"bara invalida la {t}")
        if r and t <= r[-1][0]:
            raise ValueError("barele trebuie sa fie in ordine, fara dubluri")
        if acum_ms is not None and t + ZI_MS > acum_ms:
            break
        if r and (t - r[-1][0] > ZI_MS or abs(math.log(o / r[-1][4])) > 0.2):
            r = []                                   # gol sau denominare: istoria veche nu mai e comparabila
        r.append((t, o, h, l, c, v))
    return r[-400:]


def niveluri(bare_zilnice, praguri=None, procente=None, acum_ms=None) -> dict:
    P = parametri()
    r = _lista(bare_zilnice, acum_ms)
    n = len(r)
    if n < P["istoric_minim"]:
        return {"ok": False, "motiv": f"istoric insuficient: {n} zile continue, minimum {P['istoric_minim']}", "incredere": "fara"}
    a = 1 - P["lambda"]                              # EWMA cu ponderi normalizate, ca in studiu
    num = den = 0.0
    for x, y in zip(r, r[1:]):
        num = num * (1 - a) + math.log(y[4] / x[4]) ** 2
        den = den * (1 - a) + 1.0
    s = math.sqrt(num / den)
    pk = [math.log(b[2] / b[3]) ** 2 / (4 * math.log(2)) for b in r[-90:]]
    e = P["eps"]
    med = lambda k: math.log(sum(pk[-k:]) / min(k, len(pk)) + e)
    X = (math.log(pk[-1] + e), med(7), med(30), med(90), math.log(s * s + e))
    S, zi = r[-1][4], r[-1][0]
    rang = sorted(math.log(b[2] / b[3]) for b in r[-30:])
    vu = sorted(b[5] for b in r[-30:])
    rang30, vol30 = (rang[14] + rang[15]) / 2, (vu[14] + vu[15]) / 2
    if rang30 < P["rang_minim"]:
        return {"ok": False, "motiv": "piata aproape nemiscata (stablecoin?): in afara domeniului testat", "incredere": "fara"}
    praguri = tuple(praguri or P["praguri"])
    procente = tuple(procente or P["procente"])
    out = {"ok": True, "zi_ultima_bara": zi, "pret_referinta": S, "vol": {"ewma_zi": s}, "prob_sus": {}, "prob_jos": {}, "care_intai": {}}
    for h in (1, 7):
        q, et = P["orizont"][str(h)], f"{h}z"
        v = math.exp((q["b"][0] + sum(b * x for b, x in zip(q["b"][1:], X)) + q["s2"] / 2) / 2) * math.sqrt(h)
        out["vol"][et] = v
        pas = P["pas_grila"]
        sus, jos, intai = {}, {}, {}
        for x in praguri:
            d = x * s * math.sqrt(h)
            z = d / v
            ps, pj, pb = _curba(q["Gs"], z, pas), _curba(q["Gj"], z, pas), _curba(q["Gb"], z, pas)
            sus[f"{x:g}vol"] = {"nivel": S * math.exp(d), "p": ps}
            jos[f"{x:g}vol"] = {"nivel": S * math.exp(-d), "p": pj}
            intai[f"{x:g}vol"] = {"sus_intai": max(0.0, ps - pb / 2), "jos_intai": max(0.0, pj - pb / 2), "niciunul": max(0.0, 1 - ps - pj + pb)}
        for p in procente:
            sus[f"+{100 * p:g}%"] = {"nivel": S * (1 + p), "p": _curba(q["Gs"], math.log(1 + p) / v, pas)}
            jos[f"-{100 * p:g}%"] = {"nivel": S * (1 - p), "p": _curba(q["Gj"], -math.log(1 - p) / v, pas)}
        out["prob_sus"][et], out["prob_jos"][et], out["care_intai"][et] = sus, jos, intai
        out[f"interval80_{et}"] = {
            "maxim": [S * math.exp(q["qs"][0] * v), S * math.exp(q["qs"][2] * v)], "maxim_median": S * math.exp(q["qs"][1] * v),
            "minim": [S * math.exp(-q["qj"][2] * v), S * math.exp(-q["qj"][0] * v)], "minim_median": S * math.exp(-q["qj"][1] * v),
            "ramane_intre": [S * math.exp(-q["banda"][0] * v), S * math.exp(q["banda"][1] * v)]}
        out[f"p_sus_{et}"] = q["p_sus_baza"]
    out["directie"] = P["directie"]
    if vol30 >= 1e6 and n >= 90:
        out["incredere"] = "buna la 1 zi, medie la 7 zile"
    elif vol30 >= 1e5:
        out["incredere"] = "medie"
    else:
        out["incredere"] = "slaba: volum sub pragul testat sau lipsa"
    return out
