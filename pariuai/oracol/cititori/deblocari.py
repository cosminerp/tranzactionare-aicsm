"""Deblocările mari de monede (când investitorii și echipele primesc dreptul să vândă), din calendarele proiectelor, strânse de echipa LUMEA în `deblocari.json`. Fără rețea.
Fiecare se spune de trei ori: cu 7 zile înainte, cu o zi înainte și în ziua ei (de la 00:00 UTC). Sensul rămâne gol: dacă prețul scade de obicei, o spune studiul lor, nu presupunerea noastră."""
from __future__ import annotations

import json
from pathlib import Path

from ..masuri import tarie
from ..unelte import ZI, cate, cifra, data_ro, din_iso, moneda, procent
from . import Citit, ev


class Cititor(Citit):
    id, nume, fel = "deblocari", "Deblocări de monede", "calendar"
    ritm_s, usor = 600, True
    FISIER = Path(__file__).with_name("deblocari.json")

    def __init__(self):
        super().__init__()
        self.puncte = sorted(({**x, "t": din_iso(x["data"]), "m": moneda(x["piata"])} for x in json.loads(self.FISIER.read_text(encoding="utf-8"))["evenimente"]), key=lambda x: x["t"])

    def citeste(self, net, acum):
        L, E, spuse = [x for x in self.puncte if x["t"] > acum - ZI], [], set(self.tine.get("spuse") or ())
        for x in L:
            cat = x["t"] - acum
            pas = "saptamana" if ZI < cat <= 7 * ZI else "zi" if 0 < cat <= ZI else "azi" if cat <= 0 else None
            cheie = f"{x['m']}|{int(x['t'])}|{pas}"
            if pas is None or cheie in spuse:
                continue
            spuse.add(cheie)
            zile = -int(-cat // ZI)
            cand = {"saptamana": f"Peste {cate(zile, 'zi', 'zile', True)} ({data_ro(x['t'])})", "zi": f"Mâine ({data_ro(x['t'])})", "azi": f"Azi ({data_ro(x['t'])})"}[pas]
            E.append(ev("calendar", f"{cand} se deblochează {cifra(x['milioane'], 1 if x['milioane'] < 20 else 0)} {'de ' if x['milioane'] >= 20 else ''}milioane {x['m']}, {procent(x['procent'], 1, False)} din câte circulă ({x['primitori']})",
                        [x["m"]], None, max(1.0, tarie(x["procent"], (1, 3, 10, 25)) - (pas == "saptamana")), acum, cheie, pe_scurt="o deblocare de monede", ce="deblocare", t_punct=x["t"], procent=x["procent"], milioane=x["milioane"], adresa=x["sursa"]))
        self.tine["spuse"] = sorted(c for c in spuse if int(c.split("|")[1]) > acum - 3 * ZI)
        self.text = f"urmează {L[0]['m']}, {data_ro(L[0]['t'])}: {procent(L[0]['procent'], 1, False)} din câte circulă" if L else "nicio deblocare trecută în listă"
        return E, []
