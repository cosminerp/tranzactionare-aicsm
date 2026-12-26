"""Companiile contului curajos: perpetuele Kraken pe acțiuni și fonduri (NVDA, AAPL, TSLA, MSTR, SPY, QQQ și celelalte), după aceeași regulă de trend ca monedele.

Contul AI nu le urmărește: lista lui e fixată numai pe monede, iar modelele zilnice au învățat numai din ele. De aceea aici vorbește numai trendul săptămânal, cu funcția înghețată din
`pariuai/directia_lenta.py` (2, 4, 8 și 16 săptămâni încheiate; cel puțin 26 de săptămâni de istoric; volum median de cel puțin 500.000 USD pe săptămână), pe lumânările zilnice ale perpetuelor înseși.
O companie are aici ponderea pe care ar avea-o o monedă la fel de liniștită între cele 40 ale trendului; jucătorul o ia la jumătate (`directie.COMPANII`). Părerea se schimbă numai joia, ca la monede.

Istoricul se cere o dată pe zi, într-un fir separat, cu pauză între cereri; bucla contului numai citește ce e gata. Ce a ieșit se scrie în `companii.json`, deci după o repornire sau cât tace bursa rămâne
părerea dinainte, cel mult 8 zile."""
from __future__ import annotations

import json
import os
import statistics
import threading
import time
from pathlib import Path

import numpy as np

from .. import directia_lenta as lenta
from ..cont_ai import date as DA
from ..cont_ai.instrumente import e_actiune
from ..cont_ai.surse import trend

ZI_S = 86_400
ISTORIC_ZILE = 430                                           # cât se cere la o citire: regula vede 26 de săptămâni
VECHI_ZILE = 8                                               # o părere mai veche nu se mai folosește
REIA_MS = 1_800_000                                          # după o citire neizbutită se reia peste o jumătate de oră
DIMINEATA_MS = 300_000                                       # la 5 minute după miezul nopții UTC bara de ieri e scrisă
RABDARE_MS = 600_000                                         # la prima pornire, alegerea așteaptă istoricul cel mult atât
ZILE_RISC = 60


def _acum(zi) -> int:
    """începutul ultimei săptămâni încheiate înaintea zilei `zi` (săptămânile încep joia, ca la Kraken)"""
    return (zi // 7 - 1) * trend.W


def socoteala(bare: dict, zi: int) -> dict:
    """bare: {piața: [(zi, o, h, l, c, volum USD)]}, numai zile dinainte de `zi`. Întoarce {"zi", "piete": {piața: {"pondere" cu semn, "motiv", "vol" pe zi, "volum" USD pe zi, "r": randamentele ultimelor 60 de zile}},
    "afara": {piața: de ce nu are direcție}}."""
    S = {p: trend.saptamani([x for x in b if x[0] < zi], zi) for p, b in bare.items()}
    t = _acum(zi)
    T = lenta.tinte(S, t)
    o, afara = {}, {}
    for p, b in bare.items():
        x, n = T.get(p), sum(q <= t for q in S[p])
        if x is None:
            afara[p] = f"are {n} din cele 26 de săptămâni de istoric cerute de regulă" if n < 26 else "volumul pe săptămână e sub 500.000 USD sau îi lipsesc săptămâni"
            continue
        if not x["pondere"]:
            afara[p] = "nu are o direcție clară"
            continue
        c = {z: y for z, _o, _h, _l, y, _v in b if z < zi}
        r = [c[z] / c[z - 1] - 1 if c.get(z) and c.get(z - 1) else 0.0 for z in range(zi - ZILE_RISC, zi)]
        v = [y for z, *_x, y in b if zi - 30 <= z < zi]
        o[p] = {"pondere": x["pondere"] * len(T) / lenta.UNIVERS, "motiv": trend._text(S[p], t, x["pondere"]), "vol": max(statistics.stdev(r), 0.003), "volum": statistics.median(v) if len(v) >= 20 else 0.0,
                "r": [round(min(max(y, -0.5), 0.5), 5) for y in r]}
    return {"zi": zi, "piete": o, "afara": afara}


class Companii:
    def __init__(self, dosar, get=None, dormi=time.sleep):
        """`get`: citirea dată de gazdă (teste); lipsă = citirea publică Kraken a Contului AI."""
        self.fisier, self.dormi = Path(dosar) / "companii.json", dormi
        self.citeste = (lambda cale: get(_adresa(cale))) if get else DA._kraken
        self.P, self.eroare = {}, None
        self.fir, self.t_cerut, self.t_prima = None, None, None
        try:
            P = json.loads(self.fisier.read_text(encoding="utf-8"))
            if P.get("versiune") == 1 and type(P["zi"]) is int and isinstance(P["cerute"], list) and isinstance(P["afara"], dict) and all(x["pondere"] and x["vol"] > 0 and len(x["r"]) == ZILE_RISC for x in P["piete"].values()):
                self.P = P
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass                                             # se cere din nou

    # ---------- bucla contului ----------
    def minut(self, t_ms: int, piete):
        """Pornește citirea zilei, dacă lipsește. Nu așteaptă niciodată după ea."""
        L, zi = sorted(p for p in piete if e_actiune(p)), t_ms // 1000 // ZI_S
        if self.t_prima is None:
            self.t_prima = t_ms
        if not L or (self.fir is not None and self.fir.is_alive()) or (self.t_cerut is not None and t_ms - self.t_cerut < REIA_MS):
            return
        if self.P.get("zi") == zi and set(L) <= set(self.P["cerute"]) or (self.P and t_ms % (ZI_S * 1000) < DIMINEATA_MS):
            return
        self.t_cerut = t_ms
        self.fir = threading.Thread(target=self._lucru, args=(zi, L), name="curajos-companii", daemon=True)
        self.fir.start()

    def gata(self, t_ms: int, piete) -> bool:
        """Se poate alege? La prima pornire se așteaptă istoricul companiilor cel mult 10 minute: altfel locurile lor le-ar lua monedele, iar peste o oră s-ar plăti schimbul."""
        return bool(self.semnale(t_ms // 1000 // ZI_S)) or not any(map(e_actiune, piete)) or (self.t_prima is not None and t_ms - self.t_prima >= RABDARE_MS) or self.P.get("zi") == t_ms // 1000 // ZI_S

    def semnale(self, zi: int) -> dict:
        return self.P["piete"] if self.P and 0 <= zi - self.P["zi"] <= VECHI_ZILE else {}

    def zile(self, zi: int) -> dict:
        """{piața: randamentele zilelor [zi − 60, zi)}; zilele de după ultima citire se socotesc fără mișcare."""
        k = zi - self.P["zi"] if self.P else 0
        return {p: np.array(x["r"][k:] + [0.0] * k) for p, x in self.semnale(zi).items()}

    # ---------- firul care citește ----------
    def _lucru(self, zi, L):
        try:
            bare, lipsa = {}, []
            for p in L:
                try:
                    bare[p] = DA._bare(p, zi - ISTORIC_ZILE, zi, self.citeste, self.dormi)
                except Exception:  # noqa: BLE001 — o piață care nu răspunde păstrează părerea dinainte
                    lipsa.append(p)
                self.dormi(DA.PAUZA_S)
            if 2 * len(lipsa) > len(L):
                self.eroare = f"istoricul companiilor nu a venit la {len(lipsa)} din {len(L)}; se reia"
                return
            P, vechi = socoteala(bare, zi), self.P if self.P and zi - self.P["zi"] <= VECHI_ZILE else {}
            for p in lipsa:
                if p in vechi.get("piete", {}):
                    x = vechi["piete"][p]
                    P["piete"][p] = {**x, "r": x["r"][zi - vechi["zi"]:] + [0.0] * (zi - vechi["zi"])}
            P = {"versiune": 1, **P, "cerute": L}
            tmp = self.fisier.with_name(self.fisier.name + ".tmp")
            tmp.write_text(json.dumps(P, ensure_ascii=False, allow_nan=False), encoding="utf-8")
            self.P, self.eroare = P, None
            os.replace(tmp, self.fisier)
        except Exception as e:  # noqa: BLE001 — contul merge mai departe cu ce știa
            self.eroare = f"companiile: {type(e).__name__}: {e}"[:200]


def _adresa(cale: str) -> str:
    from ..kraken_public_m31 import CHART, FUT
    return (CHART if "/1d?" in cale else FUT) + cale
