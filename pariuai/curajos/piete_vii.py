"""Lista piețelor, pe viu. La pornire se aleg piețele contului (`flux.univers`); pe ele stau plasa, brațele și creierele, care au nevoie de istorie. După aceea intră și ies alte piețe, „oaspeții”, fără
repornire:
  * o dată pe oră, orice contract cu volum de peste 100.000 USD pe zi care nu era la pornire (monedele care se încing);
  * la cererea unui cititor, între orele cerute de el (`Cititor.vreau`), oricât ar fi volumul; un contract abia listat se caută la bursă din minut în minut, cât ține cererea.
Pe un oaspete joacă numai semnalele Oracolului și direcția. Iese când nu mai e cerut și volumul i-a scăzut sub jumătate, dar numai după ce niciun cont și niciun braț nu mai are pe el poziție, ordin sau tranzacție.
La repornirea următoare, cei cu volum bun devin piețe obișnuite."""
from __future__ import annotations

from .flux import MIN, VOLUM_MIN_USD, fise_statice, o_piata
from .plasa_mare import mii

LOCURI = 40                                                  # câți oaspeți deodată
INAINTE_MS = 60000                                           # o piață cerută de la o oră anume se adaugă cu un minut mai devreme, ca registrul ei să fie în picioare


class PieteVii:
    def __init__(self, P, instrumente=None, tickere=None):
        self.P, self.statice = P, fise_statice()
        self.fise: dict = {}                                 # contractele care se tranzacționează acum la bursă: simbol -> fișa publică
        self.tickere: dict = {}
        self.la_bursa: dict = {}                             # același dicționar, în mâna cititorilor: simbol -> {volum_usd (24 h), finantare_ora, spread_pb}
        self.oaspeti: dict = {}                              # simbol -> {de_la: ora, de_ce: „volum” sau numele cititorului}
        self._negasite: set = set()
        self._minut = None
        self._pune(instrumente, tickere)

    def _pune(self, instrumente, tickere):
        if not instrumente:
            return
        afara = set(self.statice["excluse"])
        self.fise = {x["symbol"]: x for x in instrumente if x["symbol"].startswith("PF_") and x["symbol"] not in afara and x.get("tradeable", True) and not x.get("isExpired")}
        self.tickere = {x["symbol"]: x for x in tickere or () if x.get("symbol") in self.fise}
        nou = {}
        for pf in self.fise:
            x = self.tickere.get(pf) or {}
            b, a, m = (float(x.get(k) or 0.0) for k in ("bid", "ask", "markPrice"))
            nou[pf] = {"volum_usd": float(x.get("volumeQuote") or 0.0), "finantare_ora": float(x.get("fundingRate") or 0.0) / m if m else 0.0, "spread_pb": round(2e4 * (a - b) / (a + b), 1) if 0 < b < a else None}
        self.la_bursa.clear()
        self.la_bursa.update(nou)

    def volum(self, pf) -> float:
        return (self.la_bursa.get(pf) or {}).get("volum_usd", 0.0)

    # ---------- ce se cere ----------
    def cerute(self, t) -> dict:
        """{piață: numele cititorului} pentru cererile în vigoare acum; cele trecute se șterg."""
        o = {}
        for c in getattr(self.P.casa.jucatori.get("oracol"), "cititori", ()):
            for pf, (de_la, pana_la) in list(c.cerute.items()):
                if t >= pana_la:
                    del c.cerute[pf]
                elif t >= de_la - INAINTE_MS:
                    o[pf] = c.nume
        return o

    def lista(self, instrumente, tickere, t):
        """Răspunsul proaspăt al bursei, o dată pe oră sau la cerere: intră monedele care s-au încins, în ordinea volumului, cât sunt locuri."""
        self._pune(instrumente, tickere)
        for pf in self.oaspeti:
            self.P.piete[pf].adv = self.volum(pf) or self.P.piete[pf].adv
        for pf in sorted(self.fise, key=lambda q: -self.volum(q)):
            if self.volum(pf) < VOLUM_MIN_USD or len(self.oaspeti) >= LOCURI:
                break
            if pf not in self.P.piete:
                self._adauga(pf, t, "volum")

    # ---------- timpul ----------
    def secunda(self, t):
        cerute = self.cerute(t)
        for pf, cine in cerute.items():
            if pf in self.P.piete:
                self._negasite.discard(pf)
            elif pf in self.fise:
                if len(self.oaspeti) < LOCURI or self._fa_loc(cerute, t):
                    self._adauga(pf, t, cine)
            else:                                            # poate abia se listează
                if pf not in self._negasite:
                    self._negasite.add(pf)
                    self.P.eveniment(t, "piete", f"{cine} cere {pf}, dar la bursă nu e; îl caut din minut în minut")
                self.P.flux.cere_lista(t)
        if t // MIN != self._minut:
            self._minut = t // MIN
            for pf in [pf for pf in self.oaspeti if pf not in cerute and self.volum(pf) < VOLUM_MIN_USD / 2]:
                self._scoate(pf, t)

    def _fa_loc(self, cerute, t) -> bool:
        """Cererile trec înaintea volumului: iese oaspetele necerut cel mai mic, dintre cei liberi."""
        return any(self._scoate(pf, t) for pf in sorted((q for q in self.oaspeti if q not in cerute), key=self.volum))

    def _adauga(self, pf, t, de_ce):
        p = o_piata(pf, self.fise[pf], self.tickere.get(pf) or {}, self.statice["piete"].get(pf), None, oaspete=True)
        if p is None:
            return
        self.oaspeti[pf] = {"de_la": int(t), "de_ce": de_ce}
        self.P.adauga_piata(p, t)
        self.P.eveniment(t, "piete", f"intră {pf}, {'s-a încins' if de_ce == 'volum' else 'cerută de ' + de_ce}; volum pe zi: {mii(self.volum(pf))} USD")

    def _scoate(self, pf, t) -> bool:
        if not self.P.libera(pf):
            return False
        del self.oaspeti[pf]
        self.P.scoate_piata(pf, t)
        self.P.eveniment(t, "piete", f"iese {pf}")
        return True

    def ecran(self) -> dict:
        return {"locuri": LOCURI, "acum": [{"piata": pf, "de_la": x["de_la"] // 1000, "de_ce": x["de_ce"], "volum_usd": round(self.volum(pf))} for pf, x in self.oaspeti.items()]}
