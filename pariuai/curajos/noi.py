"""Contractele abia listate: plasa adâncă, cu lățime fixă, în prima lor săptămână. Regula e în protocolul sigilat al agentului OKX (protocol_noi.json), iar cifrele, în `noi.json`; cât scrie „stins” acolo,
nimic de aici nu lucrează.

Când e aprins: un contract nou intră în flux din minutul în care apare la bursă și rămâne 30 de zile, oricât de mic i-ar fi volumul (`piete_vii.py`). Patru ore i se măsoară numai spreadul, pe registrul viu.
Apoi, până la șapte zile, stau pe el ordine de cumpărare și de vânzare la lățimea k0; din ziua a opta numai se închide ce a rămas, iar mai departe hotărăște alegerea zilnică a Bătrânului, când brațele
au strâns destulă istorie. Plafonul e al lor, separat de al plasei mari. Pe zi se rulează cel mult 5% din volumul mediu al zilelor încheiate de la listare; în prima zi, 5% din ce s-a tranzacționat până atunci."""
from __future__ import annotations

import json
from pathlib import Path

from ..plasa.formator import JOS, SUS, Piata
from ..plasa.piata_vie import S_MINIM
from .plasa_mare import PlasaMare, cate, mii

ZI = 86400000
PARTE_VOLUM = 0.05


def regula(cale=None) -> dict:
    return json.loads(Path(cale or Path(__file__).with_name("noi.json")).read_text(encoding="utf-8"))


class PlasaNoi(PlasaMare):
    id, nume = "noi", "Contractele noi"

    def __init__(self, piete, dosar, config):
        """config: {regula, listate: fn() -> {piață: ora listării}, ora: fn() -> ms}."""
        self.R, self.listate = config["regula"], config["listate"]
        super().__init__({}, dosar, {"marime": self.R, "sansa": lambda pf, k: None})
        self.piete = piete                                   # dicționarul comun: contractele noi apar în el pe parcurs
        self.volume: dict = {}                               # piața -> volumul fiecărei zile încheiate de la listare (USD)
        self.pana_acum = 0

    def cerere(self):
        return {"jucator": self.id, "brut_usd": self.R["usd_pe_parte"], "castig_zi_usd": self.R["castig_zi_usd"], "pierdere_soc_usd": 0.5 * self.R["usd_pe_parte"]}

    def _de_ce_nu(self, pf, varsta) -> str | None:
        """None = are voie să deschidă."""
        p = self.piete[pf]
        if varsta >= self.R["zile_cu_k0"] * ZI:
            return "a trecut săptămâna"
        if len(p.spread) < self.R["minute_spread"]:
            return "se măsoară spreadul"
        return "spread prea mic" if p.S < S_MINIM else "ieșită din comun" if p.afara else "oprită" if pf in self.gazda.piete_oprite else None

    def la_minut(self, t_ms):
        M, listate, bune, self.pana_acum = self.motor, self.listate(), [], t_ms
        for pf in [pf for pf in M.P if pf not in self.piete]:
            del M.P[pf]                                      # a ieșit din flux, deci nu mai era nimic pe ea
            M.ocupate.pop(pf, None)
            self.volume.pop(pf, None)
        for pf, t0 in listate.items():
            p = self.piete.get(pf)
            if p is None or (pf not in M.P and t_ms - t0 >= self.R["zile_cu_k0"] * ZI):
                continue
            if pf not in M.P:
                M.P[pf] = Piata(p.pas, pf)
                self.marimi_noi(t_ms, pf)
            v = self.volume.setdefault(pf, [])
            if p.vol24 and (t_ms - t0) // ZI > len(v):
                v.append(round(p.vol24))                     # la fiecare 24 de ore de la listare, volumul pe 24 de ore e chiar al zilei încheiate
            M.cota[pf] = PARTE_VOLUM * (sum(v[-14:]) / len(v[-14:]) if v else p.vol24 or 0.0)
            nu = self._de_ce_nu(pf, t_ms - t0)
            (M.inchise.discard if nu is None else M.inchise.add)(pf)
            if nu is None:
                bune.append(pf)
        k = dict.fromkeys(bune, float(self.R["k0"]))
        bune.sort(key=lambda pf: listate[pf], reverse=True)
        self.condu({pf: k.get(pf) for pf in M.P}, {pf: k.get(pf) for pf in M.P}, {JOS: bune, SUS: bune})
        return super().la_minut(t_ms)

    def marimi_noi(self, t, pf):
        if pf in self.motor.P:
            super().marimi_noi(t, pf)

    def pas_nou(self, pf):
        if pf in self.motor.P:
            super().pas_nou(pf)

    def reper_schimbat(self, pf):
        if pf in self.motor.P:
            super().reper_schimbat(pf)

    # ---------- repornire și ecran ----------
    def stare(self):
        return {**super().stare(), "volume": self.volume}

    def reia(self, d):
        self.volume = {pf: list(v) for pf, v in (d.get("volume") or {}).items()}
        for pf in d.get("poz") or {}:
            if pf in self.piete and pf not in self.motor.P:
                self.motor.P[pf] = Piata(self.piete[pf].pas, pf)
        super().reia(d)

    def ecran(self):
        M = self.motor
        stau = sum(1 for pf in M.P if pf not in M.inchise)
        masoara = sum(1 for pf in M.P if pf in self.piete and len(self.piete[pf].spread) < self.R["minute_spread"])
        return {"text": f"Contracte listate de curând: {cate(len(M.P), 'unul urmărit', 'urmărite')}; stau ordine pe {stau}, iar pe {masoara} se măsoară întâi spreadul, patru ore. "
                        f"Cel mult {mii(self.R['usd_pe_ordin'])} USD pe ordin și {mii(self.plafon_parte)} USD pe o parte, separat de plasa mare."}
