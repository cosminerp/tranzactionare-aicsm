"""Brațul „Gemenii”: aurul (XAU) și fondul lui (GLDX) merg împreună; când se depărtează, vinde geamănul scump și îl cumpără pe cel ieftin, aceeași sumă pe fiecare picior.

E numai de urmărit: pe trecut nu a trecut pragul (README-ul agentului GEMENI). Joacă 1.000 USD virtuali ai lui, 2.500 USD pe picior, și nu atinge contul curajos. Regula e cea din studiu, copiată literă cu
literă în `gemeni_semnal.py`; execuția, tot ca acolo: hotărăște la fiecare 5 minute, intră și iese imediat, din registrul viu, la prima secundă bună de după semnal, niciodată cu spread peste 100 pb.
Se oprește singur la −300 pb adunat și nu mai intră după 31.03.2027. Trece dacă cele cel puțin 25 de tranzacții noi aduc în medie +20 pb."""
from __future__ import annotations

import calendar
import math

from ..plasa.conturi import TAKER
from .plasa_mare import cate, mii

A, B = "PF_GLDXUSD", "PF_XAUUSD"
CAPITAL_USD, PICIOR_USD = 1000.0, 2500.0
STOP_ADUNAT_PB, ULTIMA_ZI = -300.0, calendar.timegm((2027, 4, 1, 0, 0, 0)) * 1000
PROBA_MS, ORA = 300_000, 3_600_000
INTARZIERE_MS, PAUZA_STOP_MS = ORA, 48 * ORA                 # o intrare care nu s-a putut face într-o oră se lasă; după un stop perechea stă 48 de ore
PASTRATE = ("probe", "jum", "rate", "poz", "cerere", "bani", "adunat_pb", "n", "castigate", "umpleri", "pauza", "oprit", "pornit_la")


class Gemenii:
    id, nume = "gemenii", "Gemenii"

    def __init__(self, piete: dict, reg):
        from . import gemeni_semnal                          # are nevoie de numpy
        self.R, self.reg = gemeni_semnal, reg
        self.P = [piete.get(A), piete.get(B)]
        self.probe: list = []                                # [secunda, ln marcaj GLDX − ln marcaj XAU], ultimele 49 de ore
        self.jum: list = []                                  # [secunda, jumătatea de spread GLDX, XAU], ultimele 24 de ore
        self.rate: list = [[], []]                           # [ora, rata relativă], ultimele 30 de ore, la fiecare picior
        self.poz = self.cerere = self.oprit = self.pornit_la = None
        self.bani, self.adunat_pb = CAPITAL_USD, 0.0         # banii fără poziția deschisă
        self.n = self.castigate = self.umpleri = 0
        self.pauza, self.murdar = 0, False
        self._ult = None
        d = reg.ia("gemenii")
        if d:
            for k in PASTRATE:
                setattr(self, k, d[k])

    def stare(self) -> dict:
        return {k: getattr(self, k) for k in PASTRATE}

    # ---------- piața ----------
    def _bun(self) -> bool:
        return all(p.date_bune and p.marcaj and p.spread_pb is not None and p.spread_pb <= self.R.SPREAD_MAX for p in self.P)

    def _la_piata(self, p, q):
        """Prețul mediu la care se ia acum cantitatea q (cu semn) din registru; None dacă nu e destulă."""
        rest, bani = abs(q), 0.0
        for pr, c in p.niveluri(1 if q > 0 else -1, 5000):
            x = min(c, rest)
            bani += x * pr
            rest -= x
            if rest <= 1e-12:
                return bani / abs(q)
        return None

    def _finantare(self, t):
        z = self.poz
        if z:
            for i, p in enumerate(self.P):
                if p.marcaj:
                    z["fin"] -= z["q"][i] * p.marcaj * p.finantare_ora * (t - z["t_fin"]) / ORA
            z["t_fin"] = t

    # ---------- timpul ----------
    def secunda(self, t):
        if None in self.P:
            return
        if self.cerere and t > self.cerere["t"]:
            self._executa(t)
        if self._ult is not None and t // PROBA_MS != self._ult:
            self._proba(t)
        self._ult = t // PROBA_MS

    def _proba(self, t):
        s, h = t // 1000, t // ORA
        self.murdar, self.pornit_la = True, self.pornit_la or t
        self._finantare(t)
        for L, p in zip(self.rate, self.P):
            if L and L[-1][0] == h:
                L[-1][1] = p.finantare_ora
            else:
                L.append([h, p.finantare_ora])
                del L[:-30]
        if not self._bun():
            return
        a, b = self.P
        x = math.log(a.marcaj / b.marcaj)
        self.probe = [y for y in self.probe if y[0] >= s - 49 * 3600] + [[s, x]]
        obisnuit = [sorted(y[i] for y in self.jum) for i in (1, 2)]                  # spreadul obișnuit: numai din probele de dinainte
        self.jum = [y for y in self.jum if y[0] >= s - 86400] + [[s, a.spread_pb / 2, b.spread_pb / 2]]
        if self.cerere:
            return
        T, X, (ra, rb) = [y[0] for y in self.probe], [y[1] for y in self.probe], ([y[1] for y in L] for L in self.rate)
        if self.poz:
            ce = self.R.iesire(T, X, s, x, self.poz["p"], ra, rb, self._acum_pb(), self.poz["stop_pb"])
            if ce:
                self.cerere = {"t": t, "ce": "iese", "motiv": ce}
        elif not self.oprit and t < ULTIMA_ZI and t >= self.pauza and len(obisnuit[0]) >= 6:
            med = [(L[(len(L) - 1) // 2] + L[len(L) // 2]) / 2 for L in obisnuit]
            r = self.R.intrare(T, X, s, x, med[0], med[1], ra, rb, a.spread_pb, b.spread_pb, (A, B))
            if r:
                self.cerere = {"t": t, "ce": "intră", "p": r["p"], "stop_pb": r["stop_pb"], "mu_pb": r["mu_pb"], "abatere_pb": r["abatere_pb"], "cost_pb": r["cost_pb"], "de_ce": r["de_ce"]}

    def _acum_pb(self) -> float:
        """Rezultatul de acum la mijlocul registrului, cu finanțarea și fără costuri, în pb din valoarea unui picior."""
        z, (a, b) = self.poz, self.P
        return z["p"] * ((a.mijloc / z["mijloc"][0] - 1) - (b.mijloc / z["mijloc"][1] - 1)) * 1e4 + 1e4 * z["fin"] / PICIOR_USD

    def _executa(self, t):
        c = self.cerere
        if c["ce"] == "intră" and t - c["t"] > INTARZIERE_MS:
            self.cerere, self.murdar = None, True
            return
        if not self._bun():
            return
        if c["ce"] == "intră":
            q = [int(s * PICIOR_USD / p.mijloc / p.lot + 1e-6) * p.lot for s, p in zip((c["p"], -c["p"]), self.P)]
        else:
            q = [-x for x in self.poz["q"]]
        pret = [self._la_piata(p, x) if x else None for p, x in zip(self.P, q)]
        if None in pret:
            return                                           # registrul nu duce suma: se încearcă secunda următoare
        com = sum(abs(x) * pr for x, pr in zip(q, pret)) * TAKER
        flux = -sum(x * pr for x, pr in zip(q, pret)) - com
        self.cerere, self.murdar = None, True
        self.umpleri += 2
        if c["ce"] == "intră":
            self.poz = {"p": c["p"], "q": q, "pret": pret, "mijloc": [p.mijloc for p in self.P], "t": t, "t_semnal": c["t"], "t_fin": t, "fin": 0.0, "com": com, "flux": flux, **{k: c[k] for k in ("stop_pb", "mu_pb", "abatere_pb", "cost_pb", "de_ce")}}
            self.reg.eveniment(t, "gemeni", f"intră: {c['de_ce']}")
            return
        self._finantare(t)
        z, self.poz = self.poz, None
        net = z["flux"] + flux + z["fin"]
        pb = 1e4 * net / PICIOR_USD
        self.bani += net
        self.adunat_pb += pb
        self.n += 1
        self.castigate += net > 0
        if c["motiv"] == "stop":
            self.pauza = t + PAUZA_STOP_MS
        self.reg.adauga("gemeni", self.n, z["t_semnal"], z["t"], t, z["p"], z["abatere_pb"], z["mu_pb"], z["cost_pb"], z["pret"][0], z["pret"][1], pret[0], pret[1], z["com"] + com, z["fin"], net, pb, c["motiv"], z["de_ce"])
        self.reg.eveniment(t, "gemeni", f"iese ({c['motiv']}): {net:+.2f} USD, {pb:+.0f} pb; adunat {self.adunat_pb:+.0f} pb din {self.n} tranzacții")
        if self.adunat_pb <= STOP_ADUNAT_PB:
            self.oprit = f"s-a oprit singur la −{abs(self.adunat_pb):.0f} pb adunat"
            self.reg.eveniment(t, "gemeni", self.oprit)

    # ---------- ecran ----------
    def net(self) -> float:
        z = self.poz
        return self.bani - CAPITAL_USD + (z["flux"] + z["fin"] + sum(x * (p and p.marcaj or pr) for x, p, pr in zip(z["q"], self.P, z["pret"])) if z else 0.0)

    def ecran(self, t) -> dict:
        zile, net, z = (t - self.pornit_la) / 86400000 if self.pornit_la else 0.0, self.net(), self.poz
        if None in self.P:
            acum = "una din cele două piețe nu mai e la bursă"
        elif z:
            acum = f"ține {'LONG' if z['p'] > 0 else 'SHORT'} GLDX și {'SHORT' if z['p'] > 0 else 'LONG'} XAU, câte {mii(PICIOR_USD)} USD, de {cate(max(round((t - z['t']) / ORA), 1), 'o oră', 'ore')}"
        elif self.oprit:
            acum = self.oprit
        elif t >= ULTIMA_ZI:
            acum = "perioada de urmărit s-a încheiat pe 31 martie 2027"
        elif t < self.pauza:
            acum = "stă 48 de ore după o ieșire pe pierdere"
        elif len(self.probe) < self.R.W_ORE * 6:
            acum = f"strânge prețuri: {len(self.probe)} din {self.R.W_ORE * 6} de probe"
        else:
            acum = "așteaptă să se depărteze destul"
        adunat = f"{'−' if self.adunat_pb < 0 else '+'}{abs(self.adunat_pb):.0f}"
        return {"id": self.id, "nume": self.nume, "net_usd": round(net, 2), "umpleri": self.umpleri, "usd_zi": round(net / zile, 2) if zile >= 1 else None, "zile": round(zile, 1),
                "text": f"Aurul și fondul lui, XAU și GLDX: {acum}. {cate(self.n, 'O tranzacție încheiată', 'tranzacții încheiate')}, {self.castigate} pe plus, {adunat} pb adunat. Numai de urmărit: se oprește la −300 pb sau pe 31 martie 2027."}
