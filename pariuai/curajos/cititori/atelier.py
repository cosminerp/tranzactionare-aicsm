"""Cititorul Atelierului: o regulă cerută de Claude și trecută prin probă (`pariuai/atelier`) ajunge și la contul curajos. Atelierul scrie după fiecare oră `date/atelier/semnale.json`; aici numai se citește.
Fiecare regulă e un fel de semnal separat, deci joacă întâi cele 30 de tranzacții mici de probă ale Oracolului. Regulile cu acoperire rămân la brațul lor din Atelier: contul curajos nu ține o poziție din două bucăți."""
from __future__ import annotations

import json
from pathlib import Path

from ..convingere import Oportunitate
from . import Cititor as Baza

PAS_MS, TINE_MINTE = 2000, 400
STOP_DEPARTE = 4.0                                           # o regulă fără stop primește unul la 4 abateri: contul nu ține nimic fără margine


class Cititor(Baza):
    id, nume = "atelier", "Atelierul lui Claude"

    def __init__(self, piete, dosar, config):
        super().__init__(piete, dosar, config)
        self.fisier = Path((config or {}).get("date") or Path(dosar).parent) / "atelier" / "semnale.json"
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
            return ()                                        # încă nescris, sau chiar acum se înlocuiește: se citește data viitoare
        self.amprenta = (st.st_mtime_ns, st.st_size)
        o = []
        for s in d.get("semnale") or ():
            if s["id"] in self.luate or t_ms >= s["valabil_pana"] or s["piata"] not in self.piete or s["acoperire"] != "nimic" or not (s["mu_pb"] or 0) > 0 or not (s["sd_pb"] or 0) > 0 or s["tine_pana"] <= t_ms:
                continue
            self.luate = [*self.luate, s["id"]][-TINE_MINTE:]
            sens = 1 if s["sens"] > 0 else -1
            studiat = (s.get("t_corectat") or 0) > 1.2       # altfel dovada lui rămâne proba de aici, nu istoricul
            o.append(Oportunitate("oracol", s["piata"], sens, t_ms, float(s["mu_pb"]), float(s["sd_pb"]), (s["tine_pana"] - t_ms) / 1000, 100 * s["stop_pct"] if s["stop_pct"] else min(STOP_DEPARTE * s["sd_pb"], 5000.0),
                                  100 * s["tinta_pct"] if s["tinta_pct"] else None, valabil_ms=30_000, pret_max=s["pret"] * (1 + sens * s["mu_pb"] / 2e4) if s["pret"] else None, n_dovezi=int(s["n"]) if studiat else 0,
                                  t_sursa=s["t_corectat"] if studiat else None, de_ce=f"{s['nume']}. {s['de_ce']}"[:300], fel=f"{self.id}.{s['nume'][:60]} [{s['regula'][:4]}]"))
        self.citite += len(o)
        self.ultima_la = t_ms // 1000 if o else self.ultima_la
        return o

    def stare(self):
        return {"luate": self.luate}

    def reia(self, d):
        self.luate = [str(x) for x in d.get("luate") or ()][-TINE_MINTE:]
