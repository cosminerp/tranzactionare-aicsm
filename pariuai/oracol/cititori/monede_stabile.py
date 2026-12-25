"""Câți dolari digitali există (DefiLlama, API-ul public și gratuit), o cerere pe oră: total, USDT, USDC și celelalte mari. Emisiunile mari și îndepărtarea de 1 dolar devin evenimente.
Adresa: api-docs.defillama.com, `stablecoins.llama.fi/stablecoins`."""
from __future__ import annotations

from ..unelte import bani, nr, pret
from . import Citit, ev


class Cititor(Citit):
    id, nume, fel = "monede_stabile", "Monede stabile (DefiLlama)", "bani noi"
    ritm_s = 3600
    gazde = {"stablecoins.llama.fi": 5.0}
    serii = {"stabile_usd": 3600}

    def citeste(self, net, acum):
        usd = lambda x: nr((x or {}).get("peggedUSD"))
        L = []
        for x in net.json("https://stablecoins.llama.fi/stablecoins?includePrices=true")["peggedAssets"]:
            v = usd(x.get("circulating"))
            if v and v > 0:
                L.append((v, str(x["symbol"]), usd(x.get("circulatingPrevDay")), usd(x.get("circulatingPrevWeek")), nr(x.get("price"))))
        L.sort(reverse=True)
        if len(L) < 5:
            raise ValueError("listă prea scurtă")
        tot, ieri = sum(x[0] for x in L), sum(x[2] or x[0] for x in L)
        E, C, zi = [], [("stabile_usd", "TOATE", None, tot)], int(acum) // 86400
        for v, s, zi_u, _sapt, p in L[:8]:
            C.append(("stabile_usd", s, None, v))
            d = v - zi_u if zi_u else 0
            tar = 0 if abs(d) < 5e8 or abs(d) > .5 * v else 2 if abs(d) < 1e9 else 3 if abs(d) < 2e9 else 4
            if tar:
                E.append(ev("stabile", f"{bani(abs(d))} în {s} {'nou creați' if d > 0 else 'retrași'} în ultimele 24 de ore (acum {bani(v)})", [], 1 if d > 0 else -1, tar, acum, f"{s}|{zi}|{tar}|{d > 0}",
                            moneda=s, usd=round(d), total=round(v)))
            if p and v > 1e9 and .5 < p < 1.5 and abs(p - 1) >= .005:
                E.append(ev("stabile", f"{s} s-a depărtat de 1 dolar: {pret(p)}", [], -1, 5 if abs(p - 1) >= .01 else 4, acum, f"legat|{s}|{zi}|{abs(p - 1) >= .01}", moneda=s, pret=p))
        self.text = f"în total {bani(tot)}, {'+' if tot > ieri else ''}{bani(tot - ieri)} în 24 de ore"
        return E, C
