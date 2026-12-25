"""Monedele în vogă, la un sfert de oră: cele mai căutate pe CoinGecko și grupurile de lichiditate cele mai urmărite pe GeckoTerminal. Numai monedele cu contract pe Kraken contează ca eveniment și ca
serie (locul în listă; 0 = a ieșit). Pe lângă nume se verifică și prețul: pe blockchain oricine poate face o monedă care se numește „FET”.
Accesul fără cheie e pentru citiri rare (cam 5 pe minut, și cer să fie numiți ca sursă): aici sunt 4 pe oră la fiecare. Documentația: docs.coingecko.com (keyless-public-api, trending-search, trending-pools-list)."""
from __future__ import annotations

from ..unelte import bani, cate, moneda, nr, procent
from . import Asteapta, Citit, ev

ZI_S = 86400


class Voga(Citit):
    fel, ritm_s = "atenție", 900
    oprit = "documentația lor spune că accesul fără cheie nu e pentru citiri programate; se poate porni cu o cheie gratuită făcută de Cosmin"
    lista_lui, serie = "", ""

    def lista(self, net) -> list:
        """[(moneda, prețul în USD, % în 24 h, cum se spune)] în ordinea din listă"""
        return []

    def citeste(self, net, acum):
        P = self.comun.get("preturi")
        if not P:
            raise Asteapta(10, "aștept prețurile Kraken")
        L = self.lista(net)
        if not L:
            raise ValueError("listă goală")
        E, C, acumul, stiute = [], [], {}, {k: t for k, t in (self.tine.get("vazute") or {}).items() if acum - t < ZI_S}
        for loc, (m, pret, r, spus) in enumerate(L, 1):
            if m in acumul or not pret or not P.get(m) or not .85 < pret / P[m] < 1.18:
                continue
            acumul[m] = loc
            C.append((self.serie, m, None, loc))
            if m not in stiute:
                tar = min(4.0, 2 + .5 * (loc <= 3) + .5 * (abs(r or 0) >= 15) + .5 * (abs(r or 0) >= 40))
                E.append(ev("vogă", f"{m} a intrat {self.lista_lui}, pe locul {loc}{spus}", [m], None, tar, acum, f"{m}|{int(acum) // 3600}", pe_scurt="o apariție în vogă", loc=loc, pct24=None if r is None else round(r, 2)))
            stiute[m] = int(acum)
        C += [(self.serie, m, None, 0) for m in self.tine.get("acum") or () if m not in acumul]
        self.tine.update(vazute=stiute, acum=sorted(acumul))
        self.text = f"în listă, cu contract pe Kraken: {', '.join(acumul)}" if acumul else f"{cate(len(L), 'monedă', 'monede', True)} în listă, niciuna cu contract pe Kraken"
        return E, C


class CoinGecko(Voga):
    id, nume, serie, lista_lui = "coingecko", "Cele mai căutate monede (date CoinGecko)", "voga_coingecko", "în lista celor mai căutate monede de pe CoinGecko"
    gazde, serii = {"api.coingecko.com": 15.0}, {"voga_coingecko": 0}

    def lista(self, net):
        o = []
        for x in net.json("https://api.coingecko.com/api/v3/search/trending")["coins"]:
            x = x.get("item") or x
            d = x.get("data") or {}
            r = d.get("price_change_percentage_24h")
            r = nr(r.get("usd") if isinstance(r, dict) else r)
            o.append((moneda(str(x["symbol"]).upper()), nr(str(d.get("price", "")).replace("$", "").replace(",", "")), r, f" ({procent(r)} în 24 de ore)" if r is not None else ""))
        return o


class GeckoTerminal(Voga):
    id, nume, serie, lista_lui = "geckoterminal", "Ce se tranzacționează pe blockchain (date GeckoTerminal)", "voga_geckoterminal", "printre cele mai urmărite pe bursele de pe blockchain"
    gazde, serii = {"api.geckoterminal.com": 15.0}, {"voga_geckoterminal": 0}

    def lista(self, net):
        o = []
        for x in net.json("https://api.geckoterminal.com/api/v2/networks/trending_pools?page=1")["data"]:
            a = x["attributes"]
            r, v = nr((a.get("price_change_percentage") or {}).get("h24")), nr((a.get("volume_usd") or {}).get("h24"))
            o.append((moneda(str(a["name"]).split(" / ")[0].strip().lstrip("$").upper()), nr(a.get("base_token_price_usd")), r, f" ({bani(v)} pe zi)" if v else ""))
        return o


CITITORI = [CoinGecko, GeckoTerminal]
