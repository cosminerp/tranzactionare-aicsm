"""Capacitatea la nivelul 1 pentru o intrare virtuală (programul 7, sugestia TAI-10H H07): se folosește ULTIMA cotație observată în
[T − 60 s, T], unde T e intrarea — niciodată o cotație de după intrare și niciodată una mai veche decât ultima cunoscută. Fără cotație
cu mărime în fereastră → capacitate necunoscută (None), nu „încape”. Funcții pure, fără fișiere și fără rețea."""
from __future__ import annotations

import bisect

FEREASTRA_MS = 60_000
FACTORI = (0.25, 0.50, 1.00)


def ultima_cotatie(cotatii, T: int, fereastra_ms: int = FEREASTRA_MS, ks=None):
    """`cotatii`: listă sortată după ts de tupluri (ts, bid_size, ask_size); `ks` = ts-urile lor (opțional, precalculate).
    → tuplul ultimei cotații cu ts în [T − fereastră, T] sau None."""
    ks = ks if ks is not None else [x[0] for x in cotatii]
    i = bisect.bisect_right(ks, int(T)) - 1
    if i < 0 or cotatii[i][0] < int(T) - fereastra_ms: return None
    return cotatii[i]


def incape(cotatii, T: int, sens: int, cantitate: float, factori=FACTORI, ks=None) -> dict | None:
    """{factor: True/False} — dacă factor × cantitate încape în mărimea L1 de pe partea care se ia (ask pentru LONG, bid pentru SHORT)
    la ultima cotație din fereastră; None = capacitate necunoscută (fără cotație sau fără mărime)."""
    q = ultima_cotatie(cotatii, T, ks=ks)
    if q is None: return None
    l1 = q[2] if sens > 0 else q[1]
    if l1 is None or l1 <= 0: return None
    return {f: f * float(cantitate) <= float(l1) for f in factori}
