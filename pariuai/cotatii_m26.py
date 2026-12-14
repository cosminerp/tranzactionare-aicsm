"""[M26 §1] Alegerea cotației pe fiecare pereche, între fluxul WebSocket și REST.

Înainte: `{**rest, **ws}` — orice pereche din flux, oricât de veche (până la 120 s permis de `healthy()`), acoperea o cotație REST
mai nouă. Acum, pentru FIECARE pereche separat:
1. se resping candidații fără preț, cu bid > ask, cu prețuri nepozitive sau cu ceasul în viitor (ceas imposibil);
2. se compară ora cotației după timpi comparabili: ora serverului când există la ambii (WS „time”, REST „timestamp” ccxt), altfel
   ora recepției la ambii — nu se amestecă ora serverului unuia cu ora recepției celuilalt;
3. câștigă cea mai nouă cotație bilaterală; o cotație fără bid/ask câștigă numai dacă nu există nicio cotație bilaterală validă;
4. la egalitate: regula deterministă „ws înaintea rest” (proveniența e scrisă în rezultat, `sursa_cotatie`).
Rezultatul păstrează separat vârsta fluxului, a cotației și a ultimei tranzacții.
"""
from __future__ import annotations

import math

CEAS_VIITOR_S = 5.0
ORDINE = {"ws": 0, "rest": 1}


def _valid(x: dict | None, acum: float) -> str | None:
    """Motivul respingerii sau None dacă e valid."""
    if not x:
        return "lipsa"
    last = x.get("last")
    if not isinstance(last, (int, float)) or not math.isfinite(last) or last <= 0:
        return "lipsa_pret"
    b, a = x.get("bid"), x.get("ask")
    if b is not None and a is not None and (b <= 0 or a <= 0 or b > a):
        return "incrucisat"
    for k in ("ts_server", "ts_primit", "ts"):
        t = x.get(k)
        if t is not None and t > acum + CEAS_VIITOR_S:
            return "ceas_imposibil"
    return None


def _bil(x):
    return x.get("bid") is not None and x.get("ask") is not None


def _ora(x, server: bool):
    if server:
        return x.get("ts_server")
    return x.get("ts_primit") or x.get("ts")


def alege(rest: dict, ws: dict, acum: float, varsta_flux_s: float | None = None) -> tuple[dict, dict]:
    """(tickere alese, contor respingeri/proveniență). `rest` și `ws`: simbol -> ticker."""
    out, cnt = {}, {"ws": 0, "rest": 0, "respinse": {}}
    for s in set(rest) | set(ws):
        cand = []
        for src, x in (("ws", ws.get(s)), ("rest", rest.get(s))):
            if x is None:
                continue
            m = _valid(x, acum)
            if m:
                cnt["respinse"][m] = cnt["respinse"].get(m, 0) + 1
                continue
            cand.append((src, x))
        if not cand:
            continue
        bil = [c for c in cand if _bil(c[1])]
        pool = bil or cand
        server = all(_ora(x, True) is not None for _, x in pool)
        src, x = max(pool, key=lambda c: ((_ora(c[1], server) or 0.0), -ORDINE[c[0]]))
        y = dict(x)
        y["sursa_cotatie"] = src
        t_cot = y.get("ts_cotatie") or _ora(x, server) or y.get("ts")
        y["varsta_cotatie_s"] = None if t_cot is None else round(max(acum - t_cot, 0.0), 3)
        t_tr = y.get("ts_tranzactie") or y.get("ts_last")
        y["varsta_tranzactie_s"] = None if t_tr is None else round(max(acum - t_tr, 0.0), 3)
        y["varsta_flux_s"] = varsta_flux_s
        y["baza_comparatie"] = "server" if server else "receptie"
        out[s] = y
        cnt[src] += 1
    return out, cnt
