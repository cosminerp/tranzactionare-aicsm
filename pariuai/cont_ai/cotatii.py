"""Cotațiile tuturor perpetuelor dintr-o singură cerere publică Kraken; pentru ordinele în așteptare, cotația mai proaspătă din fluxul motorului are întâietate."""
import calendar
import math
import time

from ..model_zilnic.univers import moneda


def _nr(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def secunde(text):
    """'2026-12-24T20:43:15.123Z' → secunde UTC; None dacă lipsește sau e greșit"""
    try:
        t = str(text); return calendar.timegm(time.strptime(t[:19], "%Y-%m-%dT%H:%M:%S")) + (float("0" + t[19:].rstrip("Z")) if len(t) > 20 else 0.0)
    except ValueError:
        return None


def din_kraken(tickers, la: float) -> dict:
    """{PF_…: cotația}; rata = USD pe unitate și oră, pozitivă când plătește LONG. Cotațiile fără ambele părți sau încrucișate lipsesc."""
    o = {}
    for t in tickers:
        s = str(t.get("symbol", "")).upper(); b, a = _nr(t.get("bid")), _nr(t.get("ask"))
        if not s.startswith("PF_") or not b or not a or not 0 < b <= a:
            continue
        if b == a:
            a = b * (1 + 1e-9)                               # executorul cere bid < ask
        o[s] = {"bid": b, "ask": a, "bid_n": _nr(t.get("bidSize")), "ask_n": _nr(t.get("askSize")), "ultim": _nr(t.get("last")), "ts_tranzactie": secunde(t.get("lastTime")), "ts": la, "rata": _nr(t.get("fundingRate")),
                "zi_pct": _nr(t.get("change24h")), "volum24": _nr(t.get("volumeQuote")), "oprita": bool(t.get("suspended") or t.get("postOnly"))}
    return o


def citeste_kraken():
    """(cotațiile, ora serverului Kraken)"""
    from ..kraken_public_m31 import FUT, citeste
    d, la = citeste(FUT + "tickers")
    return din_kraken(d["tickers"], la), la


def din_motor(tickers: dict, acum: float, max_s: float = 15.0) -> dict:
    """Cotațiile proaspete din fluxul motorului, cu numele contractelor PF_."""
    o = {}
    for s, x in dict(tickers or {}).items():
        b, a, la = _nr(x.get("bid")), _nr(x.get("ask")), _nr(x.get("ts_server")) or _nr(x.get("ts"))
        if not b or not a or not 0 < b < a or la is None or not -5 <= acum - la <= max_s:
            continue
        m = str(s).split("/")[0]; o[f"PF_{ {'BTC': 'XBT', 'DOGE': 'XDG'}.get(m, m) }USD"] = {"bid": b, "ask": a, "bid_n": _nr(x.get("bid_size")), "ask_n": _nr(x.get("ask_size")), "ultim": _nr(x.get("last")), "ts_tranzactie": _nr(x.get("ts_tranzactie")), "ts": la}
    return o


def uneste(kraken: dict, motor: dict) -> dict:
    """Pe fiecare piață câștigă cotația mai nouă; rata, volumul și starea rămân cele de la Kraken."""
    return {s: {**q, **motor[s]} if s in motor and motor[s]["ts"] > q["ts"] else q for s, q in kraken.items()}


__all__ = ["din_kraken", "citeste_kraken", "din_motor", "uneste", "moneda", "secunde"]
