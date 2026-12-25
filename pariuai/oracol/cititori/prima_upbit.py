"""Prima coreeană: cu cât e mai scumpă aceeași monedă pe Upbit (woni) decât pe Binance. Două cereri pe minut, plus cursul dolarului în woni la 6 ore (frankfurter.dev, cursuri oficiale).
`upbit_prima` = preț în woni / (prețul Binance × cursul oficial) − 1, pe primele 30 de monede; `usdt_krw` = prețul USDT pe Upbit; `usd_krw` = cursul oficial.
Un val de cumpărători coreeni se vede și ca volum: volumele ieșite din comun de pe Upbit devin evenimente pentru toate monedele cu contract pe Kraken.
Adresa: docs.upbit.com, `ticker/all?quote_currencies=KRW` (publică, fără cont)."""
from __future__ import annotations

from ..masuri import Miscari
from ..unelte import moneda, nr, procent
from . import Citit, ev
from ._prime import LISTA, Prima, binance

ADRESA, CURS = "https://api.upbit.com/v1/ticker/all?quote_currencies=KRW", "https://api.frankfurter.dev/v2/rate/usd/krw"


class Cititor(Citit):
    id, nume, fel = "prima_upbit", "Prima coreeană (Upbit)", "primă"
    ritm_s = 60
    gazde = {"api.upbit.com": 1.0, "data-api.binance.vision": 1.0, "api.frankfurter.dev": 2.0}
    serii = {"upbit_prima": 60, "usdt_krw": 300, "usd_krw": 0}

    def __init__(self):
        super().__init__()
        self.m, self.v, self.incalzit = Prima("pe Upbit", .02, .015), Miscari("pe Upbit", volum_min=500_000), False
        self.spus = {}

    def _curs(self, net, acum):
        """Woni pentru un dolar, după cursul oficial; dacă nu răspunde, rămâne ultimul știut (None = încă niciunul); se reîncearcă peste o oră."""
        t, v = self.tine.get("curs") or (0, None)
        if acum - t > 21600:
            try:
                d = net.json(CURS)
                n = nr(d.get("rate")) or nr((d.get("rates") or {}).get("KRW")) if isinstance(d, dict) else None
                if not n or not 500 < n < 5000:
                    raise ValueError("curs necitibil")
                v = n
                self.tine["curs"] = [acum, v]
            except Exception:  # noqa: BLE001 — cursul nu are voie să oprească primele
                self.tine["curs"] = [acum - 18000, v]
        return v

    def citeste(self, net, acum):
        oficial, L, b = self._curs(net, acum), net.json(ADRESA), binance(net, self.comun, acum)
        P = {moneda(x["market"][4:]): (nr(x["trade_price"]), nr(x.get("acc_trade_price_24h"))) for x in L if str(x.get("market", "")).startswith("KRW-") and nr(x.get("trade_price"))}
        if "BTC" not in P:
            raise ValueError("Upbit fără BTC")
        if not self.incalzit:
            self.incalzit = True
            for p in LISTA:
                self.m.reia(p, self.istoric("upbit_prima", p, acum - 86400))
        E, C = [], [("usd_krw", "KRW", None, oficial)]
        if "USDT" in P:
            C.append(("usdt_krw", "USDT", None, P["USDT"][0]))
        curs = oficial or (P["USDT"][0] if "USDT" in P else P["BTC"][0] / b["BTC"])      # fără curs oficial nu există prima întreagă; una față de alta se compară la fel de bine
        general = P["BTC"][0] / (b["BTC"] * curs) - 1
        cu, vol = self.comun.get("contracte") or set(LISTA), {}
        for p, (v, bani24) in P.items():
            if p in b:
                x = v / (b[p] * curs) - 1
                if abs(x - general) > .5:                    # nu e aceeași monedă
                    continue
                if p in LISTA and oficial:
                    C.append(("upbit_prima", p, None, x))
                    e = self.m.vezi(acum, p, x) if p == "BTC" else None
                    E += [e] if e else []
                if p in cu:
                    vol[p] = (b[p], (bani24 or 0) / curs, None)
                    E += self._fata_de_btc(acum, p, (1 + x) / (1 + general) - 1)
        E += self.v.vezi(acum, vol, lambda p: False)
        self.text = f"în Coreea, BTC e cu {procent(abs(100 * general), 1, False)} {'mai scump' if general > 0 else 'mai ieftin'} decât pe Binance" if oficial else "merge, dar fără cursul oficial al wonului"
        return E, C

    def _fata_de_btc(self, t, p, r):
        """O monedă mai scumpă în Coreea decât restul pieței de acolo: cumpărătorii coreeni o vor pe ea."""
        tar = 0 if abs(r) < .03 else 3 if abs(r) < .06 else 4 if abs(r) < .15 else 5
        u = self.spus.get(p)
        if not tar or (u and t - u[0] < 6 * 3600 and tar <= u[1] and (r > 0) == u[2]):
            return []
        self.spus[p] = (t, tar, r > 0)
        return [ev("primă", f"{p} e cu {procent(abs(100 * r), 1, False)} {'mai scumpă' if r > 0 else 'mai ieftină'} pe Upbit decât restul pieței coreene", [p], 1 if r > 0 else -1, tar, t,
                   f"{p}|{int(t) // 21600}|{tar}|{r > 0}", pe_scurt=f"o primă coreeană de {procent(100 * r, 1)}", fata_de_btc_pct=round(100 * r, 2))]
