"""Cât a stat plasa fără ordine, deși le-ar fi vrut, și de ce; și de câte ori a stat pe loc bucla însăși. Numai numără: `stare.json` → `date.fara_ordine` și `date.bucla`.

O secundă e „fără ordine” când în contul adevărat stau la bursă sub jumătate din ordinele de intrare (în USD) pe care plasa le-ar pune acum cu toate datele bune. Motivul e cel care a început lipsa și ține până când
ordinele sunt la loc:
  * kraken: legătura cu bursa lipsește sau e în urmă;
  * binance: prețul Binance lipsește sau e în urmă; piețele trec pe marcajul Kraken, iar ordinele se pun din nou;
  * repornire: procesul abia a pornit, cu tot cu timpul cât a fost oprit, dacă a ținut cel mult 15 minute;
  * oprit: aplicația sau calculatorul au stat închise ori adormite mai mult;
  * piata: motorul și-a retras singur ordinele (preț care fuge, registre care se refac, piețe suspendate)."""
from __future__ import annotations

from itertools import zip_longest

from ..plasa.formator import JOS

MOTIVE = ("kraken", "binance", "repornire", "oprit", "piata")
SPUSE = {"kraken": "legătura cu Kraken a lipsit sau a rămas în urmă", "binance": "prețul Binance a lipsit sau a rămas în urmă", "repornire": "repornire", "oprit": "aplicația a fost oprită",
         "piata": "ordinele s-au retras singure sau piețele nu aveau date bune"}
REPORNIRE_S, SOMN_S = 900, 60                                # cât poate ține o repornire; o secundă care întârzie mai mult înseamnă calculator adormit
STA_MS = 2000                                                # bucla a stat pe loc dacă secunda ei vine cu atât mai târziu
SCRIE_S = 60                                                 # o lipsă mai lungă lasă și un rând în evenimente


def cat_vrea(pl) -> float:
    """Câți USD de ordine de intrare ar pune plasa acum dacă toate datele ar fi bune: ce a ales conducătorul, cât încape sub plafoane și, la suprascriere, în garanția bursei."""
    m, g = pl.motor, pl.gazda
    stoc, brut, L = m.stoc_parte(), g.brut_liber(), []
    for parte, piete in pl.ordinea.items():
        rest, sg = m.supra * min(pl.plafon_parte - stoc[parte], brut), 1 if parte == JOS else -1
        L.append([])
        for pf in piete:
            if rest < m.p["minim_usd"]:
                break
            x = m.P[pf]
            if m.k_de(pf, parte) is None or x.poz * sg < 0 or x.rulat >= x.cota:
                continue
            q = min(m.q_parte[parte].get(pf, m.p["Q"]), m.plafon_pe.get(pf, m.p["plafon"]) - abs(x.poz) * (pl.piete[pf].marcaj or 0.0), rest)
            if q >= m.p["minim_usd"]:
                L[-1].append((pf, parte, q))
                rest -= q
    if m.supra > 1:
        G = g.garantia(pl.id)
        return sum(G.ia(*x, m.p["minim_usd"]) for r in zip_longest(*L) for x in r if x is not None)
    return sum(x[2] for y in L for x in y)


class Lipsuri:
    def __init__(self, P, d=None, viu_la=None):
        d = d or {}
        self.P = P
        self.total, self.azi = ({"cu": 0, **dict.fromkeys(MOTIVE, 0), **(d.get(k) or {})} for k in ("total", "azi"))
        self.de_la = d.get("de_la")
        self.bucla = {"opriri": 0, "max_ms": 0, **(d.get("bucla") or {})}      # azi: de câte ori a stat pe loc și cât cel mai mult
        self.motiv, self.s_lipsa, self._t = "repornire", 0, None
        self._jos = max((P.ceas.ms() - viu_la) // 1000, 0) if viu_la and self.de_la else 0      # cât a fost oprit procesul

    def _numara(self, motiv, s):
        self.total[motiv] += s
        self.azi[motiv] += s

    def _de_ce(self) -> str:
        """Ce lipsește chiar acum."""
        f = self.P.flux
        if f.gol or not f.k_sus or f.veche_k:
            return "kraken"
        B = [p.cu_binance for p in f.dupa_binance.values()]
        return "binance" if not f.b_sus or f.veche_b or B and sum(B) < len(B) / 2 else "piata"

    def secunda(self, t):
        P, k = self.P, self.P.casa
        gol, self._t = (t - self._t if self._t is not None else 1000), t
        if gol >= 1000 + STA_MS:
            self.bucla["opriri"] += 1
        self.bucla["max_ms"] = max(self.bucla["max_ms"], round(gol - 1000))
        s = max(round(gol / 1000), 1)
        pl = k.jucatori["plasa"]
        if not (P.comenzi["pornit"] and k.joaca and P.alegere_zi):
            return
        vrea = cat_vrea(pl)
        if vrea < 2 * pl.motor.p["minim_usd"]:
            return
        self.de_la = self.de_la or t // 1000
        if self._jos:
            self._numara("repornire" if self._jos <= REPORNIRE_S else "oprit", self._jos)
            self._jos = 0
        if s > SOMN_S:
            self._numara("oprit", s - 1)
            s = 1
        are = sum(o.rest * (P.piete[o.pf].marcaj or 0.0) for o in k.bursa.stau() if o.jucator == pl.id and not o.inchide)
        if are >= vrea / 2:
            if self.s_lipsa >= SCRIE_S:
                P.eveniment(t, "fara_ordine", f"plasa a stat {self.s_lipsa} s cu sub jumătate din ordine: {SPUSE[self.motiv]}")
            self.motiv, self.s_lipsa = None, 0
            return self._numara("cu", s)
        acum = self._de_ce()
        if self.motiv in (None, "piata") or self.motiv == "binance" and acum == "kraken":
            self.motiv = acum
        self.s_lipsa += s
        self._numara(self.motiv, s)

    def zi_noua(self):
        self.azi, self.bucla = {"cu": 0, **dict.fromkeys(MOTIVE, 0)}, {"opriri": 0, "max_ms": 0}

    def stare(self) -> dict:
        return {"total": self.total, "azi": self.azi, "de_la": self.de_la, "bucla": self.bucla}

    def ecran(self) -> dict:
        return {"azi": dict(self.azi), "total": dict(self.total), "de_la": self.de_la, "acum": self.motiv}
