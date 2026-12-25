"""Indicele „teamă și lăcomie” (alternative.me), o cifră pe zi, publicată la 00:00 UTC."""
from __future__ import annotations

from ..unelte import cifra, nr
from . import Citit, ev

CLASE = ((25, "teamă extremă"), (45, "teamă"), (55, "neutru"), (75, "lăcomie"), (101, "lăcomie extremă"))
clasa = lambda v: next(n for p, n in CLASE if v < p)


class Cititor(Citit):
    id, nume, fel = "frica_lacomie", "Teamă și lăcomie", "sentiment"
    ritm_s = 1800
    gazde = {"api.alternative.me": 2.0}
    serii = {"frica_lacomie": 1}

    def citeste(self, net, acum):
        L = [(nr(x["timestamp"]), nr(x["value"])) for x in net.json("https://api.alternative.me/fng/?limit=2")["data"]]
        t, v = L[0]
        if not t or v is None or not 0 <= v <= 100:
            raise ValueError("cifră necitibilă")
        ieri = L[1][1] if len(L) > 1 else None
        E = []
        if acum - t < 2 * 86400:
            schimb = ieri is not None and clasa(ieri) != clasa(v)
            salt = abs(v - ieri) if ieri is not None else 0
            E.append(ev("sentiment", f"Teamă și lăcomie: {cifra(v)} din 100, {clasa(v)}" + (f" (ieri {cifra(ieri)}, {clasa(ieri)})" if ieri is not None else ""), [], None,
                        3 if salt >= 15 else 2 if schimb or salt >= 8 or v < 10 or v > 90 else 1, t, int(t), valoare=v, ieri=ieri))
        self.text = f"{cifra(v)} din 100, {clasa(v)}"
        return E, [("frica_lacomie", "TOATE", t, v)]
