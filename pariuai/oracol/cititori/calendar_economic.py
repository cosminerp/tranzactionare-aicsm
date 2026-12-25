"""Punctele mari din calendar, spuse dinainte: hotărârile Fed, inflația și locurile de muncă din SUA (datele oficiale, din `calendar.json`), expirările lunare de opțiuni (ultima vineri, 08:00 UTC) și lista
echipei LUMEA pentru 30 de zile (`calendar_viu.json`, exact cum o dau ei: bursa închisă, rezultate, bănci centrale; se reface lunar). Fără rețea.
Fiecare punct se spune de trei ori: cu o zi înainte, cu o oră înainte și la ora lui. Pentru altele se adaugă rânduri în `calendar.json`: {"t", "ce", "titlu", "tarie", "piete"}."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..unelte import data_ro, din_iso, fus_ro, moneda, ora_ro
from . import Citit, ev


def expirari(acum: float, luni: int = 3) -> list:
    """Ultima vineri din lună, 08:00 UTC: expiră opțiunile lunare de pe Deribit; în martie, iunie, septembrie și decembrie cele de trimestru, mult mai mari."""
    d, o = datetime.fromtimestamp(acum, timezone.utc), []
    an, luna = d.year, d.month
    for _ in range(luni):
        u = datetime(an + luna // 12, luna % 12 + 1, 1, 8, tzinfo=timezone.utc) - timedelta(days=1)
        u -= timedelta(days=(u.weekday() - 4) % 7)
        mare = luna % 3 == 0
        o.append({"t": u.timestamp(), "ce": "optiuni", "titlu": f"expiră opțiunile {'de trimestru' if mare else 'lunare'} pe Bitcoin și Ethereum", "tarie": 4 if mare else 3, "piete": ["BTC", "ETH"]})
        an, luna = an + luna // 12, luna % 12 + 1
    return o


def viu(d: dict) -> list:
    """Lista echipei LUMEA în forma noastră. Tranzacțiile după regulă nu intră (aici se spun fapte, nu ordine), iar deblocările le spune cititorul lor."""
    o = []
    for x in d["evenimente"]:
        if x["fel"] == "tranzactie" or x["ce"].startswith("Deblocarea"):
            continue
        titlu = re.sub(r"^După fereastr[aă][^:]*:\s*", "", x["ce"])
        o.append({"t": din_iso(x["t"]), "ce": "viu-" + hashlib.sha1(x["ce"].encode()).hexdigest()[:8], "titlu": titlu[:1].upper() + titlu[1:],
                  "tarie": (4 if x["fel"] == "ferit" else 2) - (not x["sigur"]) * .5, "piete": [moneda(p) for p in re.findall(r"[A-Z][A-Z0-9_]{1,}", x["piete"])], "nesigur": not x["sigur"] and not re.search("confirmat|estimat|aproximativ|neanunțat|țintă", titlu), "adresa": x["sursa"]})
    return o


class Cititor(Citit):
    id, nume, fel = "calendar", "Calendarul", "calendar"
    ritm_s, usor = 60, True
    FISIER, VIU = Path(__file__).with_name("calendar.json"), Path(__file__).with_name("calendar_viu.json")

    def __init__(self):
        super().__init__()
        self.puncte = [{**x, "t": din_iso(x["t"])} for x in json.loads(self.FISIER.read_text(encoding="utf-8"))["puncte"]]
        self.vii = viu(json.loads(self.VIU.read_text(encoding="utf-8"))) if self.VIU.is_file() else []

    def citeste(self, net, acum):
        L = self.puncte + expirari(acum)
        L += [x for x in self.vii if not any(abs(x["t"] - y["t"]) <= 600 for y in L)]      # același punct în amândouă listele: rămâne cel oficial
        L, K = sorted([x for x in L if x["t"] > acum - 900], key=lambda x: x["t"]), self.comun.get("contracte") or ()
        E, spuse = [], set(self.tine.get("spuse") or ())
        for x in L:
            cat = x["t"] - acum
            pas = "zi" if 7200 < cat <= 86400 else "ora" if 0 < cat <= 3600 else "acum" if cat <= 0 else None
            cheie = f"{x['ce']}|{int(x['t'])}|{pas}"
            if pas is None or cheie in spuse:
                continue
            spuse.add(cheie)
            maine = int(x["t"] + fus_ro(x["t"])) // 86400 > int(acum + fus_ro(acum)) // 86400
            cand = {"zi": f"{'Mâine' if maine else 'Azi'} la {ora_ro(x['t'])}", "ora": f"Peste cel mult o oră, la {ora_ro(x['t'])}", "acum": f"Acum, la {ora_ro(x['t'])}"}[pas]
            piete = [p + "X" if p not in K and p + "X" in K else p for p in x["piete"]]      # „COIN” e pe Kraken „COINX”
            E.append(ev("calendar", f"{cand}: {x['titlu']}" + (" (de confirmat)" if x.get("nesigur") else ""), piete, None, max(1, x["tarie"] - (pas == "zi")), acum, cheie, pe_scurt="un punct din calendar", t_punct=x["t"], ce=x["ce"], pas=pas,
                        adresa=x.get("adresa")))
        self.tine["spuse"] = sorted(c for c in spuse if int(c.split("|")[1]) > acum - 7 * 86400)
        self.text = f"urmează {L[0]['titlu']}, {data_ro(L[0]['t'])} la {ora_ro(L[0]['t'])}" if L else "niciun punct trecut în calendar"
        return E, []
