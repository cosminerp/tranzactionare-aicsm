"""Lista piețelor, pe viu. La pornire se aleg piețele contului (`flux.univers`); pe ele stau plasa, brațele și creierele, care au nevoie de istorie. După aceea intră și ies alte piețe, „oaspeții”, fără
repornire:
  * o dată pe oră, orice contract cu volum de peste 100.000 USD pe zi care nu era la pornire (monedele care se încing);
  * la cererea unui cititor, între orele cerute de el (`Cititor.vreau`), oricât ar fi volumul; un contract abia listat se caută la bursă din minut în minut, cât ține cererea;
  * contractele abia listate, din minutul în care apar și timp de 30 de zile, dacă locul lor e aprins (`noi.json`); ora la care apare fiecare se ține minte oricum.
Pe un oaspete joacă numai semnalele Oracolului și direcția; prețul de pe Binance îl are și el, dacă moneda e acolo. Iese când nu mai e cerut și volumul i-a scăzut sub jumătate, dar numai după ce niciun
cont și niciun braț nu mai are pe el poziție, ordin sau tranzacție. Un contract scos de bursă se încheie la ultimul preț știut.
La repornirea următoare, cei cu volum bun devin piețe obișnuite."""
from __future__ import annotations

from ..plasa.fluxuri import _ora_iso as ora_iso
from ..plasa.piata_vie import NEPOTRIVIRE_PB
from .flux import MIN, VOLUM_MIN_USD, fise_statice, o_piata
from .plasa_mare import cate, mii

LOCURI = 40                                                  # câți oaspeți deodată
ZI = 86400000
ZILE_NOI = 30                                                # cât timp un contract e „nou”
PERECHI_MS = 600000                                          # din zece în zece minute se caută pe Binance perechea piețelor care nu o au
SCOASA_MS = 600000                                           # un contract care lipsește din lista bursei și tace de atât nu mai există
INAINTE_MS = 60000                                           # o piață cerută de la o oră anume se adaugă cu un minut mai devreme, ca registrul ei să fie în picioare


def perechea(pf: str, marcaj: float, preturi: dict) -> tuple | None:
    """(simbolul de pe Binance, câte monede are o unitate a lui) pentru un contract Kraken: după nume, cu prețul drept dovadă (la cel mult 3%). Binance pune uneori 1000 sau 1.000.000 de monede într-una,
    iar acțiunile de pe Kraken au un X în plus (AAPLX)."""
    b = {"XBT": "BTC", "XDG": "DOGE"}.get(pf[3:-3], pf[3:-3])
    for nume in (b, *([b[:-1]] if b.endswith("X") and len(b) > 2 else ())):
        for inainte, scara in (("", 1.0), ("1000", 1e3), ("10000", 1e4), ("1000000", 1e6), ("1M", 1e6)):
            x = preturi.get(f"{inainte}{nume}USDT")
            if x and marcaj and abs(x / scara / marcaj - 1) < NEPOTRIVIRE_PB * 1e-4:
                return f"{inainte}{nume}USDT", scara
    return None


class PieteVii:
    def __init__(self, P, instrumente=None, tickere=None):
        self.P, self.statice = P, fise_statice()
        self.fise: dict = {}                                 # contractele care se tranzacționează acum la bursă: simbol -> fișa publică
        self.tickere: dict = {}
        self.la_bursa: dict = {}                             # același dicționar, în mâna cititorilor: simbol -> {volum_usd (24 h), finantare_ora, spread_pb}
        self.oaspeti: dict = {}                              # simbol -> {de_la: ora, de_ce: „volum” sau numele cititorului}
        self._negasite: set = set()
        self._minut = None
        self.listate: dict = P.reg.ia("contracte") or {}     # orice contract văzut vreodată -> ora listării lui (ms), 0 = dinainte de prima noastră privire și fără dată
        self.t_privire = 0                                   # când am văzut ultima dată lista întreagă
        self.urmareste_noi = False                           # pusă de gazdă când locul contractelor noi e aprins
        self.t_perechi = 0
        self.gasite: dict = P.reg.ia("perechi") or {}        # simbol -> [perechea Binance, scara], pentru contractele care nu sunt în fișa noastră
        self._pune(instrumente, tickere)
        if instrumente and P.cu_fise:                        # fișele păstrate pe disc sunt numai ale piețelor noastre: după ele, toate celelalte ar părea noi
            self._listari(P.ceas.ms())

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
            nou[pf] = {"volum_usd": float(x.get("volumeQuote") or 0.0), "finantare_ora": float(x.get("fundingRate") or 0.0) / m if m else 0.0, "spread_pb": round(2e4 * (a - b) / (a + b), 1) if 0 < b < a else None, "categorie": str(self.fise[pf].get("category") or "")}
        self.la_bursa.clear()
        self.la_bursa.update(nou)

    def _listari(self, t):
        """Contractele pe care nu le-am mai văzut: listate între privirea trecută și acum. La prima privire din viața contului și după o repornire se ia data scrisă de bursă, dacă e."""
        prima, noi = not self.listate, []
        for pf, x in self.fise.items():
            if pf not in self.listate:
                try:
                    d = int(ora_iso(x["openingDate"]))
                except (KeyError, TypeError, ValueError):
                    d = 0
                if d and (d < self.t_privire - 2 * ZI or prima or not self.t_privire):
                    self.listate[pf] = min(d, t)             # data bursei; un contract vechi care numai lipsise din listă nu e nou
                else:
                    self.listate[pf] = 0 if prima else min(max(d, self.t_privire), t) if self.t_privire else t
                noi.append(pf)
        self.t_privire = t
        if noi:
            self.P.reg.pune("contracte", self.listate)
            if not prima:
                self.P.eveniment(t, "piete", f"{cate(len(noi), 'contract nou', 'contracte noi')} la bursă: {', '.join(noi[:12])}")

    def noi(self, t, zile=ZILE_NOI) -> dict:
        """{piața: ora listării} pentru contractele de cel mult atâtea zile care se tranzacționează acum."""
        return {pf: t0 for pf, t0 in self.listate.items() if t0 and t - t0 < zile * ZI and pf in self.fise}

    def simboluri(self, S, t):
        """O privire scurtă, din minut în minut: a apărut vreun simbol necunoscut? Atunci se cere lista întreagă, cu fișe (cel mult o dată la cinci minute, fiindcă unul anunțat poate să nu se tranzacționeze încă)."""
        if any(s.startswith("PF_") and s not in self.listate and s not in self.statice["excluse"] for s in S) and t - self.P.flux.t_lista >= 5 * MIN:
            self.P.flux.cere_lista(t)

    def volum(self, pf) -> float:
        return (self.la_bursa.get(pf) or {}).get("volum_usd", 0.0)

    # ---------- ce se cere ----------
    def cerute(self, t) -> dict:
        """{piață: numele cititorului} pentru cererile în vigoare acum; cele trecute se șterg. Contractele noi, dacă locul lor e aprins, sunt cerute cât au sub 30 de zile."""
        o = dict.fromkeys(self.noi(t), "contract nou") if self.urmareste_noi else {}
        for c in getattr(self.P.casa.jucatori.get("oracol"), "cititori", ()):
            for pf, ore in list(c.cerute.items()):
                try:
                    de_la, pana_la = ore
                    if t >= pana_la:
                        del c.cerute[pf]
                    elif t >= de_la - INAINTE_MS:
                        o[pf] = c.nume
                except (TypeError, ValueError):              # o cerere scrisă greșit de cititor nu are voie să atingă bucla contului
                    del c.cerute[pf]
                    self.P.eroare(f"cititorul {c.nume}", f"cerere nepotrivită pentru {pf}: {ore!r}"[:200])
        return o

    def lista(self, instrumente, tickere, t):
        """Răspunsul proaspăt al bursei, o dată pe oră sau la cerere: intră monedele care s-au încins, în ordinea volumului, cât sunt locuri."""
        self._pune(instrumente, tickere)
        self._listari(t)
        self._scoase(instrumente, t)
        for pf in self.oaspeti:
            self.P.piete[pf].adv = self.volum(pf) or self.P.piete[pf].adv
        for pf in sorted(self.fise, key=lambda q: -self.volum(q)):
            if self.volum(pf) < VOLUM_MIN_USD or len(self.oaspeti) >= LOCURI:
                break
            if pf not in self.P.piete:
                self._adauga(pf, t, "volum")

    def _scoase(self, instrumente, t):
        """Contractele pe care bursa nu le mai are: lipsesc din lista ei, iar prețul nu le mai vine de zece minute. O listă ciuntită (sub jumătate din piețele de la pornire) nu se crede."""
        sunt = {x["symbol"] for x in instrumente or () if not x.get("isExpired")}
        if 2 * sum(pf in sunt for pf in self.P.fixe) < len(self.P.fixe):
            return
        for pf, p in list(self.P.piete.items()):
            if pf not in sunt and t - p.t_marcaj > SCOASA_MS:
                self.P.piata_scoasa(pf, t)

    # ---------- timpul ----------
    def secunda(self, t):
        cerute, lipsesc = self.cerute(t), False
        for pf, cine in cerute.items():
            if pf in self.P.piete:
                self._negasite.discard(pf)
            elif pf in self.fise:
                if len(self.oaspeti) < LOCURI or self._fa_loc(cerute, t):
                    self._adauga(pf, t, cine)
            else:                                            # poate abia se listează
                lipsesc = True
                if pf not in self._negasite:
                    self._negasite.add(pf)
                    if len(self._negasite) <= LOCURI:
                        self.P.eveniment(t, "piete", f"{cine} cere {pf}, dar la bursă nu e; îl caut din minut în minut")
        if lipsesc:
            self.P.flux.cere_lista(t)
        if t // MIN != self._minut:
            self._minut = t // MIN
            if self.urmareste_noi:
                self.P.flux.cere_simboluri()
            if t - self.t_perechi >= PERECHI_MS and any(p.binance is None and pf not in self.gasite for pf, p in self.P.piete.items()):
                self.t_perechi = t
                self.P.flux.cere_perechi()
            for pf in [pf for pf in self.oaspeti if pf not in cerute and self.volum(pf) < VOLUM_MIN_USD / 2]:
                self._scoate(pf, t)

    def perechi(self, preturi, t):
        """Prețurile de pe Binance au venit: fiecare piață fără pereche și-o caută. Un oaspete o are de acum; o piață de la pornire, de la pornirea următoare (creierele își țin fișa ei cât merg)."""
        noi = []
        for pf, p in self.P.piete.items():
            x = perechea(pf, p.marcaj, preturi) if p.binance is None and p.t_marcaj and pf not in self.gasite else None
            if x and x[0] not in self.P.flux.dupa_binance and list(x) not in self.gasite.values():
                self.gasite[pf] = list(x)
                noi.append(f"{pf} cu {x[0]}")
                if p.oaspete:
                    self.P.flux.leaga(p, *x)
        if noi:
            self.P.reg.pune("perechi", self.gasite)
            self.P.eveniment(t, "piete", f"perechi găsite pe Binance: {', '.join(noi[:12])}")

    def _fa_loc(self, cerute, t) -> bool:
        """Cererile trec înaintea volumului: iese oaspetele necerut cel mai mic, dintre cei liberi."""
        return any(self._scoate(pf, t) for pf in sorted((q for q in self.oaspeti if q not in cerute), key=self.volum))

    def _adauga(self, pf, t, de_ce):
        p = o_piata(pf, self.fise[pf], self.tickere.get(pf) or {}, self.statice["piete"].get(pf), None, oaspete=True)
        if p is None:
            return
        self.oaspeti[pf] = {"de_la": int(t), "de_ce": de_ce}
        self.P.adauga_piata(p, t)
        st = self.statice["piete"].get(pf) or {}
        x = (st["binance"], st["scara"]) if st.get("binance") else self.gasite.get(pf)
        if x:
            self.P.flux.leaga(p, *x)
        self.P.eveniment(t, "piete", f"intră {pf}, {'s-a încins' if de_ce == 'volum' else de_ce if de_ce == 'contract nou' else 'cerută de ' + de_ce}; volum pe zi: {mii(self.volum(pf))} USD")

    def _scoate(self, pf, t) -> bool:
        if not self.P.libera(pf):
            return False
        del self.oaspeti[pf]
        self.P.scoate_piata(pf, t)
        self.P.eveniment(t, "piete", f"iese {pf}")
        return True

    def ecran(self) -> dict:
        return {"locuri": LOCURI, "acum": [{"piata": pf, "de_la": x["de_la"] // 1000, "de_ce": x["de_ce"], "volum_usd": round(self.volum(pf))} for pf, x in self.oaspeti.items()]}
