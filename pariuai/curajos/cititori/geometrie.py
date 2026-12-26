"""Cititorul creierului geometric (`pariuai/geometrie`): el scrie semnale în `date/geometrie/semnale.json` numai după trei examene trecute la câte 30 de zile unul de altul, cu formele alese pe viu pe plus; până atunci lista e goală. Aici numai se citește. Fiecare fel de semnal joacă
întâi tranzacțiile mici de probă ale Oracolului."""
from __future__ import annotations

import json
from pathlib import Path

from ..convingere import Oportunitate
from . import Cititor as Baza

PAS_MS, TINE_MINTE = 5000, 200


class Cititor(Baza):
    id, nume = "geometrie", "Creierul geometric"

    def __init__(self, piete, dosar, config):
        super().__init__(piete, dosar, config)
        self.fisier = Path((config or {}).get("date") or Path(dosar).parent) / "geometrie" / "semnale.json"
        self.uitat, self.amprenta, self.luate = 0, None, []

    def la_secunda(self, t_ms):
        if 0 <= t_ms - self.uitat < PAS_MS:
            return ()
        self.uitat = t_ms
        try:
            st = self.fisier.stat()
            if (st.st_mtime_ns, st.st_size) == self.amprenta:
                return ()
            d = json.loads(self.fisier.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ()
        self.amprenta, o = (st.st_mtime_ns, st.st_size), []
        for s in d.get("semnale") or ():
            if s["id"] in self.luate or t_ms >= s["valabil_pana"] or s["tine_pana"] <= t_ms or s["piata"] not in self.piete or not s["mu_pb"] > 0 or not s["sd_pb"] > 0:
                continue
            self.luate = [*self.luate, s["id"]][-TINE_MINTE:]
            sens = 1 if s["sens"] > 0 else -1
            o.append(Oportunitate("oracol", s["piata"], sens, t_ms, float(s["mu_pb"]), float(s["sd_pb"]), (s["tine_pana"] - t_ms) / 1000, 100 * s["stop_pct"], 100 * s["tinta_pct"], valabil_ms=60_000,
                                  pret_max=s["pret"] * (1 + sens * s["mu_pb"] / 2e4), de_ce=s["de_ce"][:300], fel=f"{self.id}.forme"))
        self.citite += len(o)
        self.ultima_la = t_ms // 1000 if o else self.ultima_la
        return o

    def stare(self):
        return {"luate": self.luate}

    def reia(self, d):
        self.luate = [str(x) for x in d.get("luate") or ()][-TINE_MINTE:]
