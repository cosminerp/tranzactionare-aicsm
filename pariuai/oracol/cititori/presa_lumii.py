"""Câte articole din presa lumii pomenesc fiecare monedă, din sfert în sfert de oră (GDELT, API public fără cheie; ei cer cel mult o întrebare la 5 secunde, noi punem una la 15 minute).
Titlurile rămân pe calculator; se numără numai cele care numesc o piață Kraken, cu legătura pe care o are deja aplicația (`stiri_alias.py`). O monedă care apare deodată în multe publicații diferite = eveniment.
Adresa: api.gdeltproject.org/api/v2/doc/doc?mode=artlist."""
from __future__ import annotations

from collections import deque

from ..unelte import cate, curata, din_iso
from . import Asteapta, Citit, ev

ADRESA = ("https://api.gdeltproject.org/api/v2/doc/doc?query=(crypto%20OR%20cryptocurrency%20OR%20bitcoin%20OR%20blockchain%20OR%20altcoin%20OR%20memecoin)%20sourcelang:english"
          "&mode=artlist&format=json&maxrecords=250&sort=datedesc&timespan=60min")
MARI = {"BTC", "ETH"}                                        # pomenite mereu: pragul lor e altul
ORA = 3600


def leaga(titlu: str, baze) -> set:
    from ...stiri_alias import baze_din_text                 # codul aplicației care leagă titluri de piețe
    return baze_din_text(titlu, frozenset(baze))


class Cititor(Citit):
    id, nume, fel = "presa_lumii", "Presa lumii (GDELT)", "știri"
    ritm_s = 900
    gazde = {"api.gdeltproject.org": 6.0}
    serii = {"presa_articole": 900}                          # câte publicații diferite au pomenit moneda în ultima oră

    def __init__(self):
        super().__init__()
        self.vazute, self.L, self.obis = deque(maxlen=6000), deque(), {}

    def citeste(self, net, acum):
        baze = self.comun.get("contracte")
        if not baze:                                         # fără lista contractelor, titlurile ar fi trecute la „văzute” fără să fie legate
            raise Asteapta(10, "aștept lista contractelor Kraken")
        d = net.json(ADRESA, timp=20)
        stiute = set(self.vazute)
        for x in d.get("articles") or []:
            u, t = x.get("url"), curata(x.get("title"), 300)
            if not u or not t or u in stiute:
                continue
            self.vazute.append(u)
            s = str(x.get("seendate") or "")                 # 20261225T131500Z
            tp = din_iso(f"{s[:4]}-{s[4:6]}-{s[6:8]}T{s[9:11]}:{s[11:13]}:00Z") if len(s) >= 15 else None
            for m in leaga(t, baze):
                self.L.append((acum, tp or acum, m, str(x.get("domain") or "?"), t))
        while self.L and acum - self.L[0][1] > 6 * ORA:
            self.L.popleft()
        N = {}
        for _ta, tp, m, dom, t in self.L:
            if acum - tp <= ORA:
                N.setdefault(m, {})[dom] = t
        for m in self.tine.get("monede", []):
            N.setdefault(m, {})
        E = []
        for m, D in N.items():
            n, o = len(D), self.tine.setdefault("obis", {}).get(m, 0.0)      # obișnuitul: medie care uită în vreo trei zile
            prag = max(4, 4 * o + 2) * (3 if m in MARI else 1)
            if n >= prag and self.obis.get("n", 0) >= 24:    # primele șase ore: încă nu știm ce e obișnuit
                titlu = next(iter(D.values()))
                E.append(ev("știre", f"{m} e deodată în {cate(n, 'publicație', 'publicații', True)} într-o oră (de obicei {o:.1f}".replace(".", ",") + f"): „{curata(titlu, 140)}”", [m], None, min(5, 2 + n / max(o, 1) / 4), max(x[1] for x in self.L if x[2] == m),
                            f"{m}|{int(acum) // (6 * ORA)}", pe_scurt="multă presă dintr-odată", publicatii=n, obisnuit=round(o, 2)))
            self.tine["obis"][m] = round(o + (n - o) / 288, 4)
        self.obis["n"] = self.obis.get("n", 0) + 1
        self.tine["monede"] = sorted(m for m, v in self.tine["obis"].items() if v > .003 or N.get(m))
        self.tine["obis"] = {m: v for m, v in self.tine["obis"].items() if m in self.tine["monede"]}
        top = sorted(((len(D), m) for m, D in N.items() if m not in MARI and D), reverse=True)[:3]
        self.text = "în ultima oră: " + (", ".join(f"{m} în {cate(n, 'publicație', 'publicații', True)}" for n, m in top) or "numai BTC și ETH")
        return E, [("presa_articole", m, None, len(D)) for m, D in N.items()]
