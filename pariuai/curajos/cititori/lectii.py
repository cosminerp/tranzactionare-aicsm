"""Cititorul lecțiilor de fiecare minut (`pariuai/lectii`): drumul de la ce au învățat ele la o tranzacție virtuală, fără nicio mână de om.

Ele scriu `date/lectii/semnale.json` numai când un termen și-a dovedit priceperea pe viu, iar cea mai bună alegere de acum iese pe plus după costuri. De aici semnalele trec prin aceleași uși ca oricare altele: întâi
tranzacții mici în contul de probă al Oracolului, cu registrul, întârzierile, comisioanele și finanțarea simulatorului. În contul mare intră singure abia după 60 de tranzacții de probă din cel puțin 10 zile, cu un
câștig pe care zilele îl susțin (t de cel puțin 2,5, cu ziua drept observație, judecat numai la 10, 20, 40 și 60 de zile, nu în fiecare zi până iese bine); se întorc singure la probă dacă ultimele 30 de acolo ies pe minus. Regula: cercetare/lectii/protocol.json, scrisă înaintea primului rezultat."""
from __future__ import annotations

import json
import math
from pathlib import Path

from ..convingere import Oportunitate
from . import Cititor as Baza

PAS_MS, TINE_MINTE, ZI_MS = 2000, 200, 86_400_000
ZILE, T_ZILE, STOP_ORI, SIGMA = (10, 20, 40, 60), 2.5, 2.5, 15.0      # la câte zile de probă se judecă; cât de sigur trebuie să fie câștigul pe zile; stopul, în abateri pe termen; abaterea pe minut (pb) când piața încă nu o știe


class Cititor(Baza):
    id, nume = "lectii", "Lecțiile de fiecare minut"
    cere = (60, 2.0)                                         # câte tranzacții de probă și ce t peste ele, în loc de 30 și 1

    def __init__(self, piete, dosar, config):
        super().__init__(piete, dosar, config)
        self.fisier = Path((config or {}).get("date") or Path(dosar).parent) / "lectii" / "semnale.json"
        self.uitat, self.amprenta, self.luate, self.zile = 0, None, [], {}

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
        for s in d.get("semnale") or () if d.get("versiune") == 1 else ():
            p = self.piete.get(s["piata"])
            if s["id"] in self.luate or not s["t"] <= t_ms < s["valabil_pana"] or p is None or s["sens"] not in (1, -1) or not 0 < s["mu_pb"] < 2000 or not 1 <= s["minute"] <= 1440:
                continue                                     # văzut deja, expirat, din viitor sau fără noimă: nu se execută nimic
            self.luate = [*self.luate, s["id"]][-TINE_MINTE:]
            sd = max(getattr(p, "sigma", None) or SIGMA, 1.0) * math.sqrt(s["minute"])
            o.append(Oportunitate("oracol", s["piata"], s["sens"], t_ms, float(s["mu_pb"]), sd, 60.0 * s["minute"], STOP_ORI * sd, valabil_ms=3000, de_ce=str(s["de_ce"])[:300],
                                  fel=f"{self.id}.{'ore' if s['minute'] < 480 else 'zi'}"))
        self.citite += len(o)
        self.ultima_la = t_ms // 1000 if o else self.ultima_la
        return o

    def rezultat(self, op, rez):
        if rez["motiv"] not in ("neumplut", "viata") and rez.get("usd"):
            z = self.zile.setdefault(op.fel, {})
            k = str(int(op.t_ms) // ZI_MS)
            z[k] = round(z.get(k, 0.0) + float(rez["net_pb"]), 2)
            self.zile[op.fel] = dict(sorted(z.items())[-ZILE[-1]:])

    def dovedit(self, fel) -> bool:
        """Tranzacțiile aceleiași zile câștigă și pierd împreună, deci dovada se numără în zile."""
        v = list(self.zile.get(fel, {}).values())
        if len(v) not in ZILE:
            return False
        m = sum(v) / len(v)
        ab = math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))
        return m > 0 and (ab == 0 or m / ab * math.sqrt(len(v)) >= T_ZILE)

    def stare(self):
        return {"luate": self.luate, "zile": self.zile}

    def reia(self, d):
        self.luate = [str(x) for x in d.get("luate") or ()][-TINE_MINTE:]
        self.zile = {str(f): {str(k): float(v) for k, v in z.items()} for f, z in (d.get("zile") or {}).items()}
