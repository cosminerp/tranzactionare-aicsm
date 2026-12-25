"""Piețele de predicții mari despre crypto și economie (Polymarket, API-ul public de citire): probabilitatea fiecărui răspuns „da”, la 5 minute; un salt mare devine eveniment.
Se lasă pe dinafară piețele de câteva ore („Bitcoin sus sau jos în 15 minute”), care numai repetă prețul. Adresa: docs.polymarket.com, `gamma-api.polymarket.com/events`."""
from __future__ import annotations

import json
import re
from collections import deque

from ..masuri import tarie
from ..unelte import cate, cifra, curata, din_iso, nr
from . import Citit, ev

ADRESA = "https://gamma-api.polymarket.com/events?limit=60&closed=false&order=volume24hr&ascending=false&tag_slug="
TEME = ("crypto", "economy")
MONEDE = (("BTC", r"bitcoin|\bbtc\b"), ("ETH", r"ethereum|\beth\b"), ("SOL", r"solana|\bsol\b"), ("XRP", r"\bxrp\b|ripple"), ("DOGE", r"dogecoin|\bdoge\b"), ("HYPE", r"hyperliquid|\bhype\b"), ("BNB", r"\bbnb\b"))
SCURTE = re.compile(r"up-or-down|updown|-5m-|-15m-|-1h-|-4h-")
VOLUM_MIN, SERII = 20_000, 40                                # USD pe zi; câte piețe se țin ca serie


def piete(text):
    return [p for p, x in MONEDE if re.search(x, text, re.I)]


class Cititor(Citit):
    id, nume, fel = "polymarket", "Piețe de predicții (Polymarket)", "predicții"
    ritm_s = 300
    gazde = {"gamma-api.polymarket.com": 1.0}
    serii = {"predictie": 300}

    def __init__(self):
        super().__init__()
        self.p, self.spus = {}, {}

    def citeste(self, net, acum):
        M = {}
        for tema in TEME:
            d = net.json(ADRESA + tema)
            for e in d if isinstance(d, list) else d.get("data") or d.get("events") or []:
                if SCURTE.search(e.get("slug") or "") or (din_iso(e.get("endDate")) or 1e12) < acum + 86400:
                    continue
                for m in e.get("markets") or []:
                    p, v = self._da(m), nr(m.get("volume24hr")) or 0
                    if p is not None and v >= VOLUM_MIN and not m.get("closed") and m.get("slug"):
                        M[m["slug"]] = (p, v, curata(m.get("question") or e.get("title"), 160), curata(e.get("title"), 120))
        E, C = [], []
        for slug, (p, v, intrebare, titlu) in M.items():
            d = self.p.setdefault(slug, deque(maxlen=14))
            a = next((x for x in d if x[0] >= acum - 3900), None)
            if a and acum - a[0] >= 240:
                s = 100 * (p - a[1])
                z, u = tarie(abs(s), (8, 14, 22, 35)), self.spus.get(slug)
                if z and not (u and acum - u[0] < 3600 and z < u[1] + 1 and (s > 0) == u[2]):
                    self.spus[slug] = (acum, z, s > 0)
                    minute = max(5, 5 * round((acum - a[0]) / 300))
                    E.append(ev("predicție", f"„{intrebare}”: de la {cifra(100 * a[1])}% la {cifra(100 * p)}% în {minute} de minute" if minute >= 20 else f"„{intrebare}”: de la {cifra(100 * a[1])}% la {cifra(100 * p)}% în {minute} minute",
                                piete(intrebare + " " + titlu), None, z, acum, f"{slug}|{int(acum) // 300}", pe_scurt="un salt pe o piață de predicții", acum=round(p, 3), inainte=round(a[1], 3), volum24=round(v), adresa=slug))
            d.append((acum, p))
        for slug in sorted(M, key=lambda k: -M[k][1])[:SERII]:
            C.append(("predictie", slug, None, M[slug][0]))
        self.p = {k: d for k, d in self.p.items() if k in M or acum - d[-1][0] < 7200}
        if M:
            sus = max(M.values(), key=lambda x: x[1])
            self.text = f"{cate(len(M), 'întrebare', 'întrebări', True)}; cea mai jucată: „{sus[2]}”, {cifra(100 * sus[0])}%"
        return E, C

    @staticmethod
    def _da(m):
        """Probabilitatea lui „da” (primul răspuns), între 0 și 1."""
        try:
            R, P = (json.loads(x) if isinstance(x, str) else x for x in (m.get("outcomes") or "[]", m.get("outcomePrices") or "[]"))
            v = nr(P[0]) if R and str(R[0]).lower() == "yes" else None
        except (ValueError, IndexError, TypeError):
            v = None
        v = nr(m.get("lastTradePrice")) if v is None and str(m.get("outcomes") or "").lower().startswith('["yes"') else v
        return v if v is not None and 0 <= v <= 1 else None
