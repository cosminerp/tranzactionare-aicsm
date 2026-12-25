"""Cât din tranzacționarea unei monede se face în Coreea: volumul pe 24 de ore de pe Upbit împărțit la cel de pe Binance (spot), din oră în oră. Două cereri.
`cota_upbit` = ln(volumul Upbit, în dolari / volumul Binance, în USDT), pentru fiecare monedă cu contract pe Kraken și pereche pe amândouă bursele. Wonii se fac dolari după prețul BTC de pe cele două burse.
Citirea de la 23:59 UTC e cifra zilei care se încheie: după ea învață simțul „Lumea” (graba coreeană).
Adresele: docs.upbit.com, `ticker/all`; developers.binance.com, `ticker/24hr` (publice, fără cont)."""
from __future__ import annotations

import math

from ..unelte import moneda, nr, pereche_usdt
from . import Asteapta, Citit

ADRESA, BINANCE = "https://api.upbit.com/v1/ticker/all?quote_currencies=KRW", "https://data-api.binance.vision/api/v3/ticker/24hr?type=MINI"


class Cititor(Citit):
    id, nume, fel = "cota_upbit", "Cât se tranzacționează în Coreea", "atenție"
    ritm_s, faza = 3600, 3540                                # cu un minut înainte de ora fixă
    gazde = {"api.upbit.com": 1.0, "data-api.binance.vision": 1.0}
    serii = {"cota_upbit": 3600}

    def citeste(self, net, acum):
        cu = self.comun.get("contracte")
        if not cu:
            raise Asteapta(30, "lista contractelor Kraken")
        U = {moneda(x["market"][4:]): (nr(x.get("trade_price")), nr(x.get("acc_trade_price_24h"))) for x in net.json(ADRESA) if str(x.get("market", "")).startswith("KRW-")}
        B = {}
        for x in net.json(BINANCE):
            p, v = pereche_usdt(str(x.get("symbol", ""))), nr(x.get("quoteVolume"))
            if p and v and v > B.get(p, (0, 0))[1]:
                B[p] = (nr(x.get("lastPrice")), v)
        won, usd = (U.get("BTC") or (None,))[0], (B.get("BTC") or (None,))[0]
        if not won or not usd:
            raise ValueError("lipsește BTC pe una dintre burse")
        C = {p: math.log(v / (won / usd) / B[p][1]) for p, (_, v) in U.items() if v and p in cu and p in B and p != "USDT"}
        if C:
            p = max(C, key=C.get)
            self.text = f"cel mai mult în Coreea: {p}, volum de {math.exp(C[p]):.1f} ori cât pe Binance".replace(".", ",")
        return [], [("cota_upbit", p, None, v) for p, v in sorted(C.items())]
