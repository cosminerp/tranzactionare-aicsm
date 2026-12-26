"""Graficul unei piețe cu figurile trasate (W, M, cozi, suport/rezistență, linii, triunghi, cap și umeri) și nivelurile calculate.

Informativ: nu schimbă poziții, semnale sau conturi. Citește numai lumânări publice Kraken. Procentele de reușită vin din studiul din 24.12.2026
(niciuna dintre figuri nu a trecut pragul de dovadă); detectorul e același cod ca în studiu."""
from __future__ import annotations

import threading
import time

from ..directia_lenta import _citeste, perechi
from . import figuri, niveluri

INTERVALE = {"1d": (1440, 86_400_000, 900), "1h": (60, 3_600_000, 300)}   # minute Kraken, durata barei, cache în secunde
_cache: dict = {}
_lacat = threading.Lock()


def _tine(cheie, ttl, f):
    v = _cache.get(cheie)
    if v and time.time() - v[0] < ttl:
        return v[1]
    with _lacat:                                                          # o singură cerere spre Kraken odată
        v = _cache.get(cheie)
        if v and time.time() - v[0] < ttl:
            return v[1]
        r = f()
        if len(_cache) > 80:
            for k in sorted(_cache, key=lambda k: _cache[k][0])[:40]:
                _cache.pop(k, None)
        _cache[cheie] = (time.time(), r)
        return r


def piete(citeste=_citeste) -> list:
    """Primele 60 de piețe în USD după volumul pe 24 h (fără monede stabile și valute)."""
    def f():
        p, t = perechi(citeste), citeste("Ticker")
        v = sorted(((float(t[k]["v"][1]) * float(t[k]["p"][1]), k, n) for k, n in p.items() if k in t), reverse=True)[:60]
        return [{"pereche": k, "moneda": n} for _, k, n in v]
    return _tine("piete", 3600, f)


def formele_noi(bare, interval, de_la) -> list:
    """Celelalte 32 de forme ale creierului geometric (canale, pene, steaguri, Fibonacci, armonice, lumânări), pe aceleași bare, cu reușita lor din studiul pe toate piețele."""
    try:
        from ..geometrie import forme
        from ..geometrie.lucru import reusite
        R, S = reusite().get({"1d": "24", "1h": "1"}[interval], {}), [[b[k] for b in bare] for k in (1, 2, 3, 4)]
        o = []
        for t, i, pct, nv in forme.noi(*S) if len(bare) > 40 else ():
            if bare[i][0] >= de_la:
                r = R.get(t)
                o.append({"tip": t, "sens": forme.TIPURI[t][0], "ts_confirmare": bare[i][0], "puncte": [[bare[x][0], y] for x, y in pct], "nivel": nv, "nume": forme.TIPURI[t][1],
                          **({"procent": r[0], "procent_martor": r[1], "cazuri": r[2], "medie_neta_pct": r[3], "trece": False} if r else {})})
        return o
    except (ImportError, OSError, KeyError, ValueError):
        return []


def grafic(pereche: str = "", interval: str = "1d", citeste=_citeste, acum_ms=None) -> dict:
    P = piete(citeste)
    if interval not in INTERVALE:
        raise ValueError("interval necunoscut")
    m = next((x for x in P if x["pereche"] == pereche), None) if pereche else P[0]
    if not m:
        raise ValueError("piața nu e în listă")
    minute, durata, ttl = INTERVALE[interval]

    def f():
        acum = acum_ms or int(time.time() * 1000)
        r = citeste(f"OHLC?pair={m['pereche']}&interval={minute}")
        b = [[int(x[0]) * 1000, float(x[1]), float(x[2]), float(x[3]), float(x[4]), float(x[5]) * float(x[6])] for x in next(v for k, v in r.items() if k != "last")]
        inchise = [x for x in b if x[0] + durata <= acum]
        proc = figuri.procente().get(interval, {})
        de_la = b[-120][0] if len(b) > 120 else b[0][0]
        F = [dict(x, nume=figuri.TIPURI[x["tip"]][1], **proc.get(x["tip"], {})) for x in figuri.detecteaza(inchise) if x["ts_confirmare"] >= de_la]
        F = sorted(F + formele_noi(inchise, interval, de_la), key=lambda x: x["ts_confirmare"])
        niv = None
        if interval == "1d":
            try:
                niv = niveluri.niveluri(inchise)
            except ValueError as e:
                niv = {"ok": False, "motiv": str(e)}
        return {"as_of": acum // 1000, "pereche": m["pereche"], "moneda": m["moneda"], "interval": interval, "bare": [x[:5] for x in b[-120:]], "figuri": F[::-1][:18],
                "bare_istoric": len(inchise), "istoric_scurt": len(inchise) < figuri.MIN_BARE + 120, "niveluri": niv, "tine": "5 zile" if interval == "1d" else "24 de ore"}
    return dict(_tine((m["pereche"], interval), ttl, f), piete=P)
