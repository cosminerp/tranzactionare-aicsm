"""Partea comună a primelor: prețul de referință de pe Binance (o cerere pentru toate perechile, greutate 4) și observarea unei prime care a ieșit din obișnuitul ei."""
from __future__ import annotations

from collections import deque

from ..unelte import nr, pereche_usdt, procent
from . import ev

BINANCE = "https://data-api.binance.vision/api/v3/ticker/bookTicker"
LISTA = ("BTC ETH SOL XRP DOGE ADA AVAX LINK LTC BCH DOT UNI AAVE SUI NEAR HBAR XLM ETC ZEC PEPE SHIB ONDO ENA WLD FIL ARB APT ALGO INJ FET").split()      # primele 30: cu contract pe Kraken și perechi pe amândouă bursele


def binance(net, comun: dict, acum: float) -> dict:
    """{moneda: mijlocul cotației în USDT}; amândouă primele se citesc una după alta și folosesc același răspuns"""
    t, o = comun.get("binance_spot") or (0, None)
    if o and 0 <= acum - t <= 20:
        return o
    o = {}
    for x in net.json(BINANCE):
        p, a, b = pereche_usdt(x["symbol"]), nr(x["bidPrice"]), nr(x["askPrice"])
        if p and a and b and 0 < a <= b and not x["symbol"].startswith("1000"):
            o[p] = (a + b) / 2
    if "BTC" not in o:
        raise ValueError("Binance fără BTC")
    comun["binance_spot"] = (acum, o)
    return o


class Prima:
    """Prima fiecărei monede față de mijlocul ei pe ultimele 24 de ore (cel mult o citire la 5 minute ținută minte)."""
    def __init__(self, unde, prag, prag_mare):
        self.unde, self.prag, self.prag_mare, self.p, self.spus, self.sir = unde, prag, prag_mare, {}, {}, {}

    def reia(self, piata, R):
        d = self.p.setdefault(piata, deque(maxlen=288))
        for t, _tp, v in R:
            if v is not None and (not d or t - d[-1][0] >= 290):
                d.append((t, v))

    def vezi(self, t, p, v, tarii=(1, 2, 4, 8)):
        """Eveniment dacă prima stă de 3 citiri la rând departe de obișnuit (cel puțin pragul; BTC și ETH au unul mai mic)."""
        d = self.p.setdefault(p, deque(maxlen=288))
        L = sorted(x[1] for x in d)
        if not d or t - d[-1][0] >= 290:
            d.append((t, v))
        if len(L) < 24:                                      # sub două ore de istorie: nu știm ce e obișnuit
            return None
        med, prag = L[len(L) // 2], self.prag_mare if p in ("BTC", "ETH") else self.prag
        ori = (v - med) / prag
        self.sir[p] = self.sir.get(p, 0) + 1 if abs(ori) >= 1 else 0
        u = self.spus.get(p)
        if self.sir[p] < 3 or (u and t - u[0] < 4 * 3600 and abs(ori) < 1.7 * u[1] and (ori > 0) == u[2]):
            return None
        self.spus[p] = (t, abs(ori), ori > 0)
        tar = min(5.0, 2 + sum(abs(ori) >= x for x in tarii[1:]))
        mai = "mai scump" if v > 0 else "mai ieftin"
        return ev("primă", f"{p} e cu {procent(abs(100 * v), 2, False)} {mai} {self.unde} decât pe Binance (de obicei {procent(100 * med, 2)})", [p], 1 if ori > 0 else -1, tar, t, f"{p}|{int(t) // 60}",
                  pe_scurt=f"o primă de {procent(100 * v, 2)} {self.unde}", prima_pct=round(100 * v, 3), obisnuit_pct=round(100 * med, 3))
