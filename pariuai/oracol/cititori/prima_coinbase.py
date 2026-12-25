"""Prima Coinbase: cu cât e mai scumpă aceeași monedă pe Coinbase (dolari, cumpărători americani) decât pe Binance (USDT). Două cereri pe minut, pentru toate monedele deodată.
`coinbase_prima` = prețul Coinbase / (prețul Binance × prețul USDT în dolari) − 1; `usdt_usd` = prețul USDT pe Coinbase.
Adresa: docs.cdp.coinbase.com, „List Public Products” (publică, fără cont)."""
from __future__ import annotations

from ..unelte import moneda, nr, procent
from . import Citit
from ._prime import LISTA, Prima, binance

ADRESA = "https://api.coinbase.com/api/v3/brokerage/market/products?product_type=SPOT&limit=250"


class Cititor(Citit):
    id, nume, fel = "prima_coinbase", "Prima Coinbase", "primă"
    ritm_s = 60
    gazde = {"api.coinbase.com": 1.0, "data-api.binance.vision": 1.0}
    serii = {"coinbase_prima": 60, "usdt_usd": 300}

    def __init__(self):
        super().__init__()
        self.m, self.incalzit = Prima("pe Coinbase", .005, .0015), False

    def citeste(self, net, acum):
        d, b = net.json(ADRESA), binance(net, self.comun, acum)
        P = {}
        for x in d["products"]:
            m, _, q = x["product_id"].partition("-")
            v = nr(x.get("mid_market_price")) or nr(x.get("price"))
            if q == "USD" and v and not x.get("is_disabled") and not x.get("trading_disabled"):
                P[moneda(m)] = v
        if "BTC" not in P:
            raise ValueError("Coinbase fără BTC")
        usdt = P.get("USDT") or 1.0
        usdt = usdt if .9 < usdt < 1.1 else 1.0
        self.comun["usdt_usd"] = usdt
        if not self.incalzit:
            self.incalzit = True
            for p in LISTA:
                self.m.reia(p, self.istoric("coinbase_prima", p, acum - 86400))
        E, C = [], [("usdt_usd", "USDT", None, usdt)]
        for p in LISTA:
            if p in P and p in b:
                v = P[p] / (b[p] * usdt) - 1
                if abs(v) < .2:                              # peste atât nu e aceeași monedă
                    C.append(("coinbase_prima", p, None, v))
                    e = self.m.vezi(acum, p, v)
                    E += [e] if e else []
                    if p == "BTC":
                        self.text = f"BTC pe Coinbase față de Binance: {procent(100 * v, 2)}"
        return E, C
