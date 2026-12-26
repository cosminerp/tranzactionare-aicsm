"""Pozițiile marilor jucători pe bursele americane de futures (raportul Commitments of Traders al CFTC, public, fără cheie): cât țin fondurile LONG față de SHORT la Bitcoin, Ether, Solana, XRP, aur, argint, cupru, petrol, gaz,
Nasdaq și S&P 500. Raportul arată pozițiile de acum câteva zile, deci contează ora la care l-am citit, nu ziua lui. Se compară cu ultimul an. Din catalogul cerut de Cosmin pe 26.12.2026."""
from __future__ import annotations

import urllib.parse

from ..unelte import cifra, data_ro, din_iso, nr
from . import Citit, ev

BAZA = "https://publicreporting.cftc.gov/resource/"
# codul CFTC -> (piața de la Kraken, cum se spune). Financiare: fondurile cu levier și administratorii de active; mărfuri: banii administrați
FINANCIARE = {"133741": ("BTC", "Bitcoin"), "146021": ("ETH", "Ether"), "177741": ("SOL", "Solana"), "176740": ("XRP", "XRP"), "20974+": ("US100", "Nasdaq 100"), "13874+": ("SPYX", "S&P 500")}
MARFURI = {"088691": ("XAU", "aur"), "084691": ("XAG", "argint"), "085692": ("XCU", "cupru"), "067651": ("WTIOIL", "petrol WTI"), "06765T": ("BRENTOIL", "petrol Brent"), "023651": ("NATGAS", "gaz")}
ORA, AN = 3600, 366 * 86400


class Cititor(Citit):
    id, nume, fel = "pozitii_cftc", "Pozițiile fondurilor (CFTC)", "poziții"
    ritm_s = 6 * ORA
    gazde = {"publicreporting.cftc.gov": 3.0}
    serii = {"cot_fonduri": 0}                               # LONG minus SHORT al fondurilor, % din toate contractele deschise

    def _ia(self, net, acum, resursa, coduri, long_, short_):
        de_la = data_iso(acum - AN)
        q = {"$select": f"cftc_contract_market_code,report_date_as_yyyy_mm_dd,open_interest_all,{','.join((*long_, *short_))}", "$limit": "3000", "$order": "report_date_as_yyyy_mm_dd",
             "$where": f"report_date_as_yyyy_mm_dd>'{de_la}' AND cftc_contract_market_code in({','.join(repr(c) for c in coduri)})"}
        o = {}
        for x in net.json(BAZA + resursa + "?" + urllib.parse.urlencode(q), timp=40):
            oi, t = nr(x.get("open_interest_all")), din_iso(str(x.get("report_date_as_yyyy_mm_dd"))[:10] + "T00:00:00Z")
            L, S = (sum(nr(x.get(c)) or 0 for c in y) for y in (long_, short_))
            if oi and t and x.get("cftc_contract_market_code") in coduri:
                o.setdefault(x["cftc_contract_market_code"], []).append((t, 100 * (L - S) / oi))
        return o

    def citeste(self, net, acum):
        D = {**self._ia(net, acum, "gpe5-46if.json", FINANCIARE, ("asset_mgr_positions_long", "lev_money_positions_long"), ("asset_mgr_positions_short", "lev_money_positions_short")),
             **self._ia(net, acum, "72hh-3qpy.json", MARFURI, ("m_money_positions_long_all",), ("m_money_positions_short_all",))}
        E, C, spus = [], [], self.tine.setdefault("raport", {})
        for cod, L in D.items():
            piata, om = {**FINANCIARE, **MARFURI}[cod]
            t, v = L[-1]
            if spus.get(piata) == t:
                continue
            spus[piata] = t
            C.append(("cot_fonduri", piata, t, round(v, 2)))
            v_ = [y for _, y in L]
            inainte = v_[-2] if len(v_) > 1 else v
            loc = sum(y <= v for y in v_) / len(v_)
            capat = "mai LONG decât oricând în ultimul an" if loc >= .999 and len(v_) > 20 else "mai SHORT decât oricând în ultimul an" if loc <= 1 / len(v_) + 1e-9 and len(v_) > 20 else None
            if capat or abs(v - inainte) >= 5:
                E.append(ev("poziții", f"Fondurile, la {om}: {cifra(abs(v), 0)}% {'LONG' if v >= 0 else 'SHORT'} net" + (f", {capat}" if capat else f"; la raportul dinainte, {cifra(abs(inainte), 0)}% {'LONG' if inainte >= 0 else 'SHORT'}") + f" (raportul CFTC din {data_ro(t)})",
                            [piata], tarie=2 if capat else 1, t_produs=t, cheie=f"{piata}|{int(t)}", net_pct=round(v, 2), inainte_pct=round(inainte, 2), loc_in_an=round(loc, 2)))
        if D:
            self.text = "; ".join(f"{om} {cifra(abs(D[c][-1][1]), 0)}% {'LONG' if D[c][-1][1] >= 0 else 'SHORT'}" for c, (_p, om) in {**FINANCIARE, **MARFURI}.items() if c in D)[:240]
        return E, C


def data_iso(t) -> str:
    import time
    return time.strftime("%Y-%m-%d", time.gmtime(t))
