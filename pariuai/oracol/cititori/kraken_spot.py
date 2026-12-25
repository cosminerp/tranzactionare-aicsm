"""Toate perechile Kraken spot în dolari, dintr-o singură cerere pe minut. Pentru monedele fără contract cu levier spune și mișcările de preț; pentru celelalte numai volumele ieșite din comun
(prețul îl spune contractul). Perechile noi devin evenimente. Adrese: docs.kraken.com/api-reference/market-data/get-ticker-information, AssetPairs."""
from __future__ import annotations

from ..masuri import Miscari
from ..unelte import cate, moneda, nr
from . import Citit, ev

BAZA = "https://api.kraken.com/0/public/"
VOLUM_SERIE = 100_000                                        # sub atât pe zi și fără contract la Kraken, perechea nu intră în serii


class Cititor(Citit):
    id, nume, fel = "kraken_spot", "Kraken spot, toate perechile", "piață"
    ritm_s, usor = 60, True
    gazde = {"api.kraken.com": 1.5}
    serii = {"spot_pret": 300, "spot_volum24": 300}

    def __init__(self):
        super().__init__()
        self.m, self.perechi, self.perechi_t = Miscari("pe Kraken spot"), {}, 0.0

    def _lista(self, net, acum):
        """Numele perechilor în dolari: „XXBTZUSD” → BTC. O dată pe zi, plus când apare una necunoscută."""
        d = net.json(BAZA + "AssetPairs")
        if d.get("error"):
            raise ValueError(f"AssetPairs: {d['error'][:2]}")
        L = {k: moneda(x["wsname"].split("/")[0]) for k, x in d["result"].items() if str(x.get("wsname", "")).endswith("/USD") and x.get("status", "online") != "delisted"}
        if len(L) < 20:
            raise ValueError("lista de perechi e prea scurtă")
        E, stiu = [], self.tine.get("perechi")
        for p in sorted(set(L.values()) - set(stiu or ())) if stiu else ():
            E.append(ev("contract", f"Kraken a adăugat perechea spot {p}/USD", [p], None, 3, acum, f"spot|{p}|{int(acum) // 86400}", pe_scurt="o pereche nouă pe Kraken spot"))
        self.tine["perechi"] = sorted(set(L.values()))
        self.perechi, self.perechi_t = L, acum
        return E

    def citeste(self, net, acum):
        E = self._lista(net, acum) if acum - self.perechi_t > 21600 else []
        d = net.json(BAZA + "Ticker")
        if d.get("error"):
            raise ValueError(f"Ticker: {d['error'][:2]}")
        P, C, cu = {}, [], self.comun.get("contracte") or set()
        for k, x in d["result"].items():
            p = self.perechi.get(k)
            if p is None:
                continue
            v, vol, mediu = nr(x["c"][0]), nr(x["v"][1]), nr(x["p"][1])
            if not v or vol is None:
                continue
            usd = vol * (mediu or v)
            P[p] = (v, usd, None)
            if usd >= VOLUM_SERIE or p in cu:
                C += [("spot_pret", p, None, v), ("spot_volum24", p, None, usd)]
        if len(P) < .5 * len(self.perechi):
            self.perechi_t = 0.0                             # numele s-au schimbat: lista se cere din nou data viitoare
        E += self.m.vezi(acum, P, lambda p: p not in cu)
        self.text = f"{cate(len(P), 'pereche', 'perechi', True)} în dolari, {cate(sum(v[1] >= 1e6 for v in P.values()), 'trecută', 'trecute', True)} de un milion USD pe zi"
        return E, C
