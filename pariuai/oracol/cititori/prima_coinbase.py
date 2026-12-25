"""Prima Coinbase: cu cât e mai scumpă aceeași monedă pe Coinbase (dolari, cumpărători americani) decât pe Binance (USDT), pentru fiecare monedă cu contract pe Kraken.
Două cereri pe minut, la secunda 45: când straturile socotesc minutul, cifra are 15 secunde.
`coinbase_prima` = mijlocul cotației Coinbase / (prețul Binance × prețul USDT în dolari) − 1; `coinbase_pret` = prețul ultimei tranzacții de acolo, în dolari; `usdt_usd` = prețul USDT pe Coinbase.
Se strâng la minut, cu ora la care le-am aflat noi, fiindcă din arhiva pe ore nu se poate învăța: din iulie 2025, la monedele rare, închiderea orei cuprinde și minute de după oră (măsurat pe 25.12.2026).
Lista perechilor se ia întreagă la 12 ore; în rest se cer numai cele cu contract. Adresa: docs.cdp.coinbase.com, „List Public Products” (publică, fără cont)."""
from __future__ import annotations

from ..net import Eroare, FaraRaspuns
from ..unelte import moneda, nr, procent
from . import Citit
from ._prime import LISTA, Prima, binance

ADRESA = "https://api.coinbase.com/api/v3/brokerage/market/products?product_type=SPOT"
INTREAGA_S = 43200
STA = ("is_disabled", "trading_disabled", "cancel_only", "limit_only", "post_only", "auction_mode", "view_only")      # nu se tranzacționează ca de obicei: prețul nu spune nimic


class Cititor(Citit):
    id, nume, fel = "prima_coinbase", "Prima Coinbase", "primă"
    ritm_s, faza = 60, 45
    gazde = {"api.coinbase.com": 1.0, "data-api.binance.vision": 1.0}
    serii = {"coinbase_prima": 60, "coinbase_pret": 60, "usdt_usd": 300}

    def __init__(self):
        super().__init__()
        self.m, self.incalzit = Prima("pe Coinbase", .005, .0015), False

    def _produse(self, net, acum, cu) -> list:
        t, L = self.tine.get("perechi") or (0, [])
        if L and 0 <= acum - t < INTREAGA_S:
            try:
                d = net.json(ADRESA + "".join("&product_ids=" + p for p in L))["products"]
                if len({x["product_id"] for x in d} & set(L)) >= .8 * len(L):
                    return d
            except FaraRaspuns:
                raise
            except (Eroare, KeyError, TypeError):
                pass
            L = []                                           # lista scurtă nu a fost înțeleasă: până la următoarea înnoire se ia cea întreagă
        d = net.json(ADRESA + "&limit=1000")["products"]
        if not t or acum - t >= INTREAGA_S or acum < t:
            t, L = acum, sorted({x["product_id"] for x in d if x["product_id"].endswith("-USD") and moneda(x["product_id"][:-4]) in cu | {"BTC", "USDT"}})
        self.tine["perechi"] = [t, L]
        return d

    def citeste(self, net, acum):
        cu = set(self.comun.get("contracte") or LISTA)
        d, b = self._produse(net, acum, cu), binance(net, self.comun, acum)
        P, U = {}, {}
        for x in d:
            m, _, q = x["product_id"].partition("-")
            u = nr(x.get("price"))
            v = nr(x.get("mid_market_price")) or u
            if q == "USD" and v and not any(x.get(k) for k in STA):
                P[moneda(m)], U[moneda(m)] = v, u
        if "BTC" not in P:
            raise ValueError("Coinbase fără BTC")
        usdt = P.get("USDT") or 1.0
        usdt = usdt if .9 < usdt < 1.1 else 1.0
        self.comun["usdt_usd"] = usdt
        if not self.incalzit:
            self.incalzit = True
            for p in LISTA:
                self.m.reia(p, self.istoric("coinbase_prima", p, acum - 86400))
        E, C, n = [], [("usdt_usd", "USDT", None, usdt)], 0
        for p in sorted(cu & P.keys() & b.keys() - {"USDT"}):
            v = P[p] / (b[p] * usdt) - 1
            if abs(v) >= .2:                                 # peste atât nu e aceeași monedă
                continue
            n += 1
            C.append(("coinbase_prima", p, None, v))
            if U[p] and abs(U[p] / P[p] - 1) < .2:
                C.append(("coinbase_pret", p, None, U[p]))
            if p in LISTA:                                   # la monedele rare, cotațiile largi ar face evenimente din nimic
                e = self.m.vezi(acum, p, v)
                E += [e] if e else []
            if p == "BTC":
                self.text = f"BTC pe Coinbase față de Binance: {procent(100 * v, 2)}"
        self.text += f"; {n} monede" if n > 1 else ""
        return E, C
