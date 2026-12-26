"""Comunicatele oficiale, din sursa lor: Rezerva Federală (Fed), Banca Centrală Europeană (BCE) și autoritatea americană a contractelor futures (CFTC). Fluxuri RSS publice, fără cheie; o cerere la cinci minute, pe rând.
Ora evenimentului e ora comunicatului; `t_aflat` e ora la care l-am citit noi. Din catalogul cerut de Cosmin pe 26.12.2026 („instrumente gratuite”)."""
from __future__ import annotations

import html
import re
from email.utils import parsedate_to_datetime

from ..unelte import curata, din_iso
from . import Citit, ev

FLUXURI = (("Fed", "https://www.federalreserve.gov/feeds/press_monetary.xml", 3), ("Fed", "https://www.federalreserve.gov/feeds/press_all.xml", 1), ("Fed, discurs", "https://www.federalreserve.gov/feeds/speeches_and_testimony.xml", 1),
           ("BCE", "https://www.ecb.europa.eu/rss/press.html", 1), ("CFTC", "https://www.cftc.gov/RSS/RSSGP/rssgp.xml", 1))
MARE = re.compile(r"FOMC statement|monetary policy decision|federal funds rate|emergency|interest rate", re.I)
MEDIU = re.compile(r"minutes|economic projections|crypto|digital asset|stablecoin|bitcoin|tokeni[sz]|balance sheet|inflation", re.I)
VECHI_S = 7 * 86400


def _t(x):
    """„Wed, 9 Dec 2026 19:00:00 GMT” sau ISO → secunde epoch"""
    try:
        return parsedate_to_datetime(x).timestamp()
    except (TypeError, ValueError, IndexError):
        return din_iso(x)


def desface(text) -> list:
    """[(titlul, adresa, ora sau None)] dintr-un flux RSS."""
    o = []
    for b in re.findall(r"<item\b.*?</item>", text, re.S | re.I):
        c = lambda n: (lambda m: html.unescape(re.sub(r"<!\[CDATA\[|\]\]>|<[^>]+>", "", m[1])).strip() if m else "")(re.search(rf"<{n}\b[^>]*>(.*?)</{n}>", b, re.S | re.I))  # noqa: E731
        if c("title"):
            o.append((curata(c("title"), 220), c("link"), _t(c("pubDate") or c("dc:date"))))
    return o


class Cititor(Citit):
    id, nume, fel = "banci_centrale", "Fed, BCE și CFTC", "știre"
    ritm_s = 300
    gazde = {"www.federalreserve.gov": 2.0, "www.ecb.europa.eu": 2.0, "www.cftc.gov": 2.0}
    serii: dict = {}

    def citeste(self, net, acum):
        k = int(self.tine.get("rand", 0)) % len(FLUXURI)     # câte un flux de fiecare dată, ca o gazdă căzută să nu le țină pe celelalte
        self.tine["rand"] = k + 1
        if k + 1 < len(FLUXURI):
            self.continua = 5
        cine, adresa, tarie = FLUXURI[k]
        L = desface(net.ia(adresa, timp=20).decode("utf-8-sig", "replace"))
        E, stiute = [], self.tine.setdefault("vazute", [])
        for titlu, leg, tp in L:
            cheie = leg or titlu
            if cheie in stiute:
                continue
            stiute.append(cheie)
            if tp is None or acum - tp > VECHI_S:
                continue
            tare = 4 if MARE.search(titlu) and cine in ("Fed", "BCE") else max(tarie, 2) if MEDIU.search(titlu) else tarie
            E.append(ev("știre", f"{cine}: {titlu}", ("BTC", "ETH") if tare >= 3 or re.search(r"crypto|digital asset|bitcoin|stablecoin", titlu, re.I) else (), tarie=tare, t_produs=tp, cheie=cheie, titlu_original=titlu, adresa=leg))
        self.tine["vazute"] = stiute[-400:]
        if L:
            self.text = f"{cine}: {L[0][0][:120]}"
        return E, []
