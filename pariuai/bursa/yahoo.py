"""Prețurile zilnice de la Yahoo Finance, gratuite și publice. Numai citire: o dată pe zi, după închiderea bursei, circa 130 de cereri mici, cu pauză între ele. Nu trimite nimic despre cont sau despre calculator."""
from __future__ import annotations

import random
import time
from datetime import datetime, timedelta

import numpy as np

ADRESA = "https://query{}.finance.yahoo.com/v8/finance/chart/{}"
ANTETE = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36", "Accept": "application/json"}
ZILE, PAUZA_S, GATA_S = 1400, 0.2, 900                       # cât trecut se cere (zile din calendar); pauza dintre cereri; la cât timp după închidere e bara gata


class Refuzat(Exception):
    """Sursa nu mai răspunde: se reia mai târziu, nu se insistă."""


def _data(s: float, fus: int) -> str:
    return (datetime(1970, 1, 1) + timedelta(seconds=s + fus)).strftime("%Y-%m-%d")


def citeste(raspuns: dict) -> dict | None:
    """Un răspuns → {"zile", o, h, l, c, a, v, "sfarsit", "fus"}; None dacă n-are prețuri."""
    try:
        x = raspuns["chart"]["result"][0]
        t, q, fus = x["timestamp"], x["indicators"]["quote"][0], int(x["meta"].get("gmtoffset", -18000))
        aj = (x["indicators"].get("adjclose") or [{}])[0].get("adjclose") or q["close"]
        s = {k: np.array([np.nan if y is None else y for y in v], float) for k, v in (("o", q["open"]), ("h", q["high"]), ("l", q["low"]), ("c", q["close"]), ("a", aj), ("v", q["volume"]))}
        sf = ((x["meta"].get("currentTradingPeriod") or {}).get("regular") or {}).get("end")
        return {"zile": [_data(u, fus) for u in t], **s, "sfarsit": sf, "fus": fus} if t and all(len(y) == len(t) for y in s.values()) else None
    except (KeyError, TypeError, IndexError, ValueError):
        return None


def aduce(simboluri, acum=time.time, dormi=time.sleep, sesiune=None, noteaza=lambda m: None, oprire=lambda: False) -> dict:
    """{simbol: ca la `citeste`}. Opt refuzuri la rând opresc citirea."""
    if sesiune is None:
        import requests
        sesiune = requests.Session()
        sesiune.headers.update(ANTETE)
    o, rele, t1 = {}, 0, int(acum())
    for s in simboluri:
        if oprire():
            raise Refuzat("oprit")
        for k in range(3):
            try:
                r = sesiune.get(ADRESA.format(1 + k % 2, s.replace("^", "%5E")), params={"period1": t1 - ZILE * 86400, "period2": t1, "interval": "1d", "events": "div,splits"}, timeout=30)
                d = citeste(r.json()) if r.status_code == 200 else None
                cod = r.status_code
            except Exception as e:  # noqa: BLE001 — rețeaua sau un răspuns care nu e JSON
                d, cod = None, type(e).__name__
            if d:
                o[s], rele = d, 0
                break
            if cod == 404:
                break
            dormi(3 * (k + 1))
        else:
            rele += 1
            noteaza(f"{s}: {cod}")
            if rele >= 8:
                raise Refuzat(f"sursa nu răspunde ({cod})")
        dormi(PAUZA_S + PAUZA_S * random.random())
    return o


def ultima_incheiata(d: dict, acum: float) -> str | None:
    """Ultima zi cu bara întreagă: cea de azi se numără abia la un sfert de oră după închidere."""
    z = d["zile"]
    if z and d["sfarsit"] and z[-1] == _data(d["sfarsit"], d["fus"]) and acum < d["sfarsit"] + GATA_S:
        z = z[:-1]
    return z[-1] if z else None
