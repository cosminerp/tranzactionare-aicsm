"""Strategul în contul curajos: o dată pe zi, după ce Contul AI a adus barele zilei, un proces separat socotește cât ar ține el pe fiecare piață (`python -m pariuai.strateg`); bucla contului numai citește ce e gata.

Ce a ieșit stă în `strateg.json`, deci după o repornire rămâne părerea dinainte, cel mult două zile. Dacă socoteala nu reușește, „Direcția” lucrează ca fără el, la mărimea ei întreagă."""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from pathlib import Path

from ..strateg import VECHI_ZILE

ZI_S, ORA_MS = 86_400, 3_600_000
REIA_MS, LIMITA_MS = 1_800_000, 1_200_000                    # după o încercare nereușită se reia peste o jumătate de oră; o socoteală durează sub un minut, 20 de minute înseamnă că s-a agățat
ORICUM_MS = 3 * ORA_MS                                       # dacă la 03:00 UTC Contul AI încă nu a ales, se încearcă oricum: poate barele au venit
RAD = Path(__file__).resolve().parents[2]


def bune(P) -> bool:
    """Fișierul e întreg și are cifre care se pot folosi?"""
    try:
        w = [x["w"] for x in P["piete"].values()]
        return P["versiune"] == 1 and type(P["zi"]) is int and 30 <= len(w) <= 200 and all(isinstance(y, (int, float)) and math.isfinite(y) for x in P["piete"].values() for y in (x["w"], x["vol"], x["volum"])) \
            and all(x["vol"] > 0 for x in P["piete"].values()) and 0 < sum(map(abs, w)) < 2000
    except (KeyError, TypeError, AttributeError):
        return False


class Strateg:
    def __init__(self, dosar, date, comanda=None):
        self.fisier, self.date, self.comanda = Path(dosar) / "strateg.json", Path(date), comanda
        self.P, self.eroare, self.proces, self.t_cerut, self.zi_ceruta = self._citeste(), None, None, None, None

    def _citeste(self) -> dict:
        try:
            P = json.loads(self.fisier.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return P if bune(P) else {}

    def pozitii(self, zi: int) -> dict:
        """{piața: {"w", "loc", "vol", "volum", …}} cât părerea e proaspătă; altfel gol"""
        return self.P["piete"] if self.P and 0 <= zi - self.P["zi"] <= VECHI_ZILE else {}

    def motiv(self, p) -> str | None:
        x = (self.P.get("piete") or {}).get(p)
        if not x:
            return None
        singur = "se așteaptă să meargă altfel decât restul pieței" if abs(x["relativ"]) >= abs(x["liber"]) else "se așteaptă la o mișcare a ei, nu numai față de rest"
        return f"Locul {x['loc']} din {self.P['cate']} după cât ar ține rețeaua; {singur}, deci {'LONG' if x['w'] > 0 else 'SHORT'}."

    def minut(self, t_ms: int, ales_la: int | None) -> bool:
        """Pornește socoteala zilei sau îi ia rezultatul; nu așteaptă niciodată. True = a venit o părere nouă."""
        zi = t_ms // 1000 // ZI_S
        if self.proces is not None:
            cod = self.proces.poll()
            if cod is None:
                if t_ms - self.t_cerut > LIMITA_MS:
                    self.proces.kill()
                return False
            self.proces = None
            P = self._citeste() if cod == 0 else {}
            if P and P["zi"] == self.zi_ceruta:
                nou, self.P, self.eroare = P != self.P, P, None
                return nou
            self.eroare = f"socoteala Strategului nu a reușit (cod {cod}): {self._ultimul_rand()}"[:240]
            return False
        if self.P.get("zi") == zi or not (self.date / "cont_ai" / "model2" / "istoric.npz").exists():
            return False
        if not (ales_la is not None and ales_la // 1000 // ZI_S == zi) and t_ms % (ZI_S * 1000) < ORICUM_MS:
            return False                                     # barele zilei încă nu sunt aduse
        if self.t_cerut is not None and t_ms - self.t_cerut < REIA_MS and self.zi_ceruta == zi:
            return False
        self.t_cerut, self.zi_ceruta = t_ms, zi
        try:
            self.proces = self._porneste(zi)
        except OSError as e:
            self.eroare = f"Strategul nu a pornit: {type(e).__name__}"
        return False

    def _porneste(self, zi):
        cmd = [*(self.comanda or [sys.executable, "-X", "utf8", "-m", "pariuai.strateg"]), "--date", str(self.date), "--zi", str(zi), "--iesire", str(self.fisier), "--parinte", str(os.getpid())]
        steaguri = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) if os.name == "nt" else 0
        with open(self.fisier.with_name("strateg.log"), "wb") as f:      # numai încercarea din urmă
            return subprocess.Popen(cmd, cwd=str(RAD), stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, creationflags=steaguri)

    def _ultimul_rand(self) -> str:
        try:
            L = self.fisier.with_name("strateg.log").read_text(encoding="utf-8", errors="replace").strip().splitlines()
            return L[-1] if L else "fără mesaj"
        except OSError:
            return "fără mesaj"
