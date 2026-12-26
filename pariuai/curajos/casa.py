"""O „casă”: un cont curajos întreg, cu banii, bursa simulată, jucătorii și executantul lui, pe piețele comune. Procesul ține două: contul care se vede și varianta prudentă, alături.
Aici stau și viețile: golirea sau lichidarea, autopsia, viața nouă."""
from __future__ import annotations

import json
from collections import deque

from . import convingere
from .autopsie import fotografia, lectia, pierderea
from .cont import ContCurajos, Garantia
from .executant import Executant
from .intregi import Intregi
from .jucator import Jucator
from .ordine import BursaCont
from .piata import stinsa
from .poarta import Poarta

UNITATI_ASTEPTARE, UNITATI_IMEDIAT = 375, 100                # cu cele 25 ale semnului de viață de la 15–20 de secunde (vezi `ordine.py`), cel mult 500 la 10 secunde, limita bursei; ordinele imediate au
#                                                              partea lor, ca să nu stea la rând după mutările plasei
LIBER_SUPRA = 100                                            # la suprascriere sunt multe ordine de mutat: peste atâtea unități pleacă în loturi din ce în ce mai rare, nu fiecare pe loc până la limită
GARANTIE_MAX = 0.80                                          # la suprascriere, ordinele de intrare ale plasei nu duc garanția cerută de bursă, cu tot cu direcția, peste atâta din cont
GRESELI_ORA = 20
CAPITAL_USD = 10000.0
LINISTE_PCT = 1.5                                            # viața nouă pornește când Bitcoin s-a mișcat sub atât într-o oră (aug.–dec. 2026: așa e în 94% din timp; după o oră de peste 3% se
PAUZA_MAX_MS = 24 * 3600000                                  # așteaptă de obicei 1–2 ore, cel mult 9) și oricum după 24 de ore
VIATA = {"golit": "contul a coborât sub a zecea parte din banii de pornire", "lichidat": "contul nu mai avea marja de întreținere", "cerut": "viață nouă cerută din comenzi"}


class _Paza:
    """Ce vede bursa în locul unui jucător: o eroare a lui nu oprește nimic."""
    __slots__ = ("casa", "j")

    def __init__(self, casa, j):
        self.casa, self.j = casa, j

    def la_ordin(self, t, loc, ev):
        self.casa.pazeste(self.j, self.j.la_ordin, t, loc, ev)


class Casa:
    """Pentru jucători, casa este `gazda`: gazda.cont, gazda.bursa, gazda.indrazneala, gazda.piete_favorite, gazda.ceas_ms()."""

    def __init__(self, id_, nume, piete, latenta, reg, ceas_ms, eroare, capital=CAPITAL_USD):
        self.id, self.nume, self.piete, self.reg, self.ceas_ms, self.eroare = id_, nume, piete, reg, ceas_ms, eroare
        self.cont = ContCurajos(piete, capital, self._la_umplere, self._la_tranzactie, self._la_pozitie)
        self.poarta, self.poarta_imediat = Poarta(UNITATI_ASTEPTARE), Poarta(UNITATI_IMEDIAT)
        self.bursa = self.cont.bursa = BursaCont(piete, latenta, self.cont, self.poarta, self.poarta_imediat)
        self.jucatori: dict = {}
        self.executant = Executant(self)
        self.executant.la_inchis = self._la_inchis
        self.bursa.jucatori[self.executant.id] = self.executant
        self.deschide, self.indrazneala = True, 3
        self.calibrare = convingere.Calibrare()              # ce am zis și ce a ieșit, pe jucători; corectează încet mărimile și siguranța arătată
        self.loc: dict = {}                                  # jucător -> câți USD de expunere are voie acum, din împărțirea contului
        self.piete_oprite, self.piete_favorite = frozenset(), ()
        self.opriti: dict = {}                               # jucător -> de ce e oprit
        self._greseli: dict = {}
        self._cu_evenimente: tuple = ()
        self.ultimele: deque = deque(maxlen=60)
        self.intregi = Intregi() if id_ == "curajos" else None      # tranzacțiile întregi, numai la contul care se vede
        self.proba_usd = None                                # la contul de probă al Oracolului: suma fixă a unei tranzacții
        self.clipe = None                                    # `clipe.Clipe`, numai la contul care se vede
        self.casier = None                                   # `casierie.Casieria`, numai la contul care se vede: în umbră sau la conducere, după `casier.json`
        self.povesti = None                                  # `parcurs.Parcurs`, numai la contul care se vede
        self.conducerea = None                               # `conducere.Conducerea`, tot numai la el: cine conduce plasa mare și ce parte din ea ascultă straturile
        self.murdar = True                                   # s-a schimbat ceva de scris în registru
        self.t_proaspat = 0                                  # de când așteptăm prețuri noi pentru pozițiile reluate
        self.pauza = None                                    # după o golire: {de când se așteaptă să se liniștească piața, cu cât s-a încheiat viața}; până atunci nu se deschide nimic
        self.dubiu = None                                    # ora primei verificări care a găsit contul mort; a doua se face numai cu tickere venite după ea
        self.marcaje_bune: dict = {}                         # marcajele de la ultima verificare cu contul viu

    # ---------- jucătorii ----------
    def adauga(self, j):
        j.gazda = self
        self.jucatori[j.id] = j
        self.bursa.jucatori[j.id] = _Paza(self, j)
        self._aseaza()

    def _aseaza(self):
        self._cu_evenimente = tuple(j for j in self.jucatori.values() if j.id not in self.opriti and type(j).la_eveniment is not Jucator.la_eveniment)

    def pazeste(self, j, f, *a):
        """Cheamă o funcție a unui jucător; dacă aruncă, se notează și se merge mai departe. După 20 de erori într-o oră jucătorul e oprit, iar pozițiile lui se închid."""
        if j.id in self.opriti:
            return ()
        try:
            return f(*a)
        except Exception as e:  # noqa: BLE001
            t = self.ceas_ms()
            L = self._greseli.setdefault(j.id, deque(maxlen=GRESELI_ORA))
            L.append(t)
            self.eroare(j.nume, e)
            if len(L) == GRESELI_ORA and t - L[0] < 3600000:
                self.opriti[j.id] = f"oprit după {GRESELI_ORA} erori într-o oră ({type(e).__name__}: {str(e)[:120]})"
                self.reg.eveniment(t, "jucator", f"{self.id}: {j.nume} {self.opriti[j.id]}")
                self._aseaza()
                self.bursa.uita(j.id)
                self.executant.renunta(j.id, t)
            return ()

    def spune(self, t, pf, fel):
        for j in self._cu_evenimente:
            c = self.pazeste(j, j.la_eveniment, t, pf, fel)
            if c:
                self.executant.primeste(c, t)

    # ---------- împărțirea contului ----------
    def imparte(self):
        """O dată pe minut: fiecare jucător care ține mult spune ce ar vrea, iar `convingere.imparte` face să încapă toți sub plafonul contului întreg și ca el să treacă viu printr-o zi ca 10.10.2025.
        Plasa cere loc pentru o singură parte (atât se umple într-o cădere); dacă ține și pe cealaltă, ceilalți îi cedează loc, fiindcă nimeni nu primește peste ce lasă liber ceilalți acum."""
        C = [c for c in (self.pazeste(j, j.cerere) for j in self.jucatori.values()) if c]
        liber = self.brut_liber()
        P = convingere.imparte(self.cont.valoare, C, self.indrazneala, golit=self.cont.golit) if C else {}
        if self.casier is not None:
            P = self.casier.minut(C, P)                      # în umbră o întoarce neschimbată
        cerut = self.executant.rezervat()
        self.loc = {i: min(x["brut_usd"], liber + self._brut(i) + cerut.get(i, 0.0)) for i, x in P.items()}

    def _brut(self, jucator=None) -> float:
        """Expunerea adunată (LONG plus SHORT), la un jucător sau la toți."""
        return sum(abs(x.cant) * (self.piete[pf].marcaj or x.mediu) for (j, pf), x in self.cont.poz.items() if x.cant and jucator in (None, j))

    def brut_liber(self) -> float:
        """Cât mai încape în contul întreg: plafonul treptei (5 × valoarea la treptele 1–3) minus tot ce se ține acum. Plasa își taie ordinele după el, deci plafonul se ține și când e plină pe
        ambele părți; cu brațele din studiu nu a tăiat aproape nimic (stocul ei adunat a fost cel mult 8.900 USD în 84 de zile). Ce au cerut ceilalți și nu s-a umplut încă ocupă și el loc."""
        return max(convingere.PLAFON_BRUT[self.indrazneala] * self.cont.valoare - self._brut() - sum(self.executant.rezervat().values()), 0.0)

    def loc_marire(self, loc) -> float:
        """Câți USD mai poate adăuga acum ordinul unei ținte: ce e liber în contul întreg, cu ordinul ei pus deoparte și cu ordinele de intrare ale plasei socotite umplute."""
        P = self.piete
        plasa = sum(o.rest * (P[o.pf].marcaj or o.P * P[o.pf].pas) for o in self.bursa.viu.values() if o.jucator != self.executant.id and not o.inchide)
        return max(self.brut_liber() + self.executant._de_marit(loc) - plasa, 0.0)

    def garantia(self, jucator, pozitii=True) -> Garantia:
        """Ce ține contul la bursă în afară de ordinele de intrare ale jucătorului, care se împart din nou; de aici își iau ele partea. pozitii=False: și fără pozițiile și ieșirile lui."""
        c, P, ale_lui = self.cont, self.piete, {}
        for o in self.bursa.viu.values():
            if o.jucator == jucator and not (o.inchide and pozitii):
                ale_lui.setdefault(o.pf, {"B": 0.0, "S": 0.0})[o.parte] += o.rest
        G = Garantia(GARANTIE_MAX * c.valoare, lambda pf, usd: P[pf].marja(usd, c.general)[0])
        for pf in dict.fromkeys([*c.net_cant, *c.ord]):
            m, o, a = P[pf].marcaj or P[pf].mijloc or 0.0, c.ord.get(pf) or (0.0, 0.0), ale_lui.get(pf) or {"B": 0.0, "S": 0.0}
            x = None if pozitii else c.poz.get((jucator, pf))
            G.pune(pf, (c.net_cant.get(pf, 0.0) - (x.cant if x else 0.0)) * m, max(o[0] - a["B"], 0.0) * m, max(o[1] - a["S"], 0.0) * m)
        return G

    def loc_liber(self, jucator) -> float:
        """Câți USD de expunere mai are voie un jucător: partea lui minus ce ține și, oricum, cât mai încape în contul întreg."""
        liber = self.brut_liber()
        return max(liber if jucator not in self.loc else min(liber, self.loc[jucator] - self._brut(jucator) - self.executant.rezervat().get(jucator, 0.0)), 0.0)

    # ---------- piața ----------
    def carte(self, pf, t):
        self.bursa.cotatie(pf, t)
        self.spune(t, pf, "carte")
        if self.executant.vii:
            self.executant.pandeste(pf, t)

    def intoarce(self, pf, t, tranz):
        """Legătura pieței s-a întors (vezi `BursaCont.intoarce`)."""
        ora = self.bursa.anulate.get(pf)
        self.bursa.intoarce(pf, t, tranz)
        if ora is not None:
            self.executant.prelungeste(pf, ora, t)

    def date_schimbate(self, pf, t, bune):
        """Datele pieței au devenit bune sau nu mai sunt."""
        for j in list(self.jucatori.values()):
            self.pazeste(j, j.date_schimbate, t, pf, bune)

    def libera(self, pf) -> bool:
        """Contul nu mai are nimic pe piața asta: nicio poziție, niciun ordin (nici pe drum), nicio tranzacție sau țintă."""
        b, e = self.bursa, self.executant
        return not (any(x.cant for (_j, q), x in self.cont.poz.items() if q == pf) or any(o.pf == pf for o in b.viu.values()) or any(m.pf == pf for L in b.pe_drum.values() for m in L)
                    or any(x.op.piata == pf for x in e.vii.values()) or any(q == pf for _j, q in e.tinte))

    def inchide_piata(self, pf, t):
        """Bursa a scos contractul: ce ținea contul pe el se încheie la ultimul preț știut, ca orice ieșire: cu un spread obișnuit, cu comision, cu rânduri în registru și cu un eveniment."""
        c, n = self.cont, self.cont.nr
        self.bursa.uita(pf=pf)
        c.inchide_piata(pf, t, 5)
        self.executant.inchide_tot(t, "scoasa", pf)
        for j in list(self.jucatori.values()):
            self.pazeste(j, j.piata_scoasa, t, pf)
        if c.nr > n:
            c.evalueaza()
            self.murdar, pret = True, c.pret_inchidere[pf]
            self.reg.eveniment(t, "piete", f"{self.id}: bursa nu mai are {pf}; ce țineam pe ea s-a încheiat, cu comision, la {f'ultimul preț știut, {pret:g}' if pret else 'prețul de intrare: altul nu se știa'}")

    # ---------- timpul ----------
    def secunda(self, t):
        for j in list(self.jucatori.values()):
            self.executant.primeste(self.pazeste(j, j.la_secunda, t), t)
        self.executant.secunda(t)
        if self.pauza is not None and self.linistit(t):
            self._porneste(t)
        c, P = self.cont, self.piete
        v = c.evalueaza()
        if not c.net_cant and v >= c.golit or not self.preturi_proaspete(t):
            return
        motiv = self._mort({})
        if motiv is None:
            self.dubiu, self.marcaje_bune = None, {pf: P[pf].marcaj for pf in c.net_cant}
        elif c.net_cant and self.dubiu is None:
            self.dubiu = t                                   # un singur marcaj greșit nu omoară contul: se judecă din nou peste o secundă
        elif not c.net_cant or self._mort({pf: self.marcaje_bune.get(pf) or P[pf].mijloc for pf in c.net_cant if P[pf].t_marcaj <= self.dubiu}):
            self.sfarsit(t, motiv)

    def _mort(self, pret: dict):
        """None, „golit” sau „lichidat”. `pret`: prețurile piețelor care n-au primit încă un ticker nou de la prima verificare (cele de când contul era viu); numai tickerele noi pot confirma moartea."""
        v, intretinere = self.cont.judecata(pret)
        return "golit" if v < self.cont.golit else "lichidat" if v <= intretinere else None

    def preturi_proaspete(self, t) -> bool:
        """După o repornire: întâi un marcaj nou pentru fiecare poziție (cel mult 5 minute), abia apoi se judecă dacă a murit contul."""
        if all(self.piete[pf].t_marcaj for pf in self.cont.net_cant):
            return True
        self.t_proaspat = self.t_proaspat or t
        return t - self.t_proaspat > 300000

    def minut(self, t):
        c = self.cont
        c.pornita_la = c.pornita_la or int(t)                # prima viață
        for (_j, pf), x in c.poz.items():
            if x.cant:
                c.finanteaza(x, pf, t)
        c.reface_marja()
        c.evalueaza()
        c.inseamna_minutul(t // 60000)
        self.imparte()
        for j in list(self.jucatori.values()):
            self.executant.primeste(self.pazeste(j, j.la_minut, t), t)
        self.murdar = True
        e = c.expunere()
        self.reg.adauga("minute", t // 60000 * 60, self.id, round(c.valoare, 2), round(c.intrat, 2), c.nr_tranz, round(c.rulaj_tot, 2), round(e["brut"], 2), round(e["net"], 2), round(c.im_total, 2))

    # ---------- viața ----------
    def sfarsit(self, t, motiv, capital=None):
        """Golit, lichidat sau cerut: se scot ordinele, se închide tot pe registrul de acum, se scrie autopsia și se pregătește viața următoare, cu același capital sau cu cel cerut. Cea cerută pornește pe loc; după o
        golire așteaptă întâi să se liniștească piața, ca să nu intre în aceeași prăbușire."""
        if self.pauza is not None and motiv == "cerut":
            if capital:                                      # viața următoare e deja pregătită, fără poziții: i se schimbă numai banii
                self.cont.viata -= 1
                self.cont.viata_noua(t, capital)
            return self._porneste(t)
        c, self.dubiu = self.cont, None
        a = fotografia(self, t, motiv)
        if motiv != "cerut":                                 # moartea a fost verificată de două ori: valoarea de acum e adevărată
            c.scadere_max = max(c.scadere_max, 1 - c.valoare / c.maxim)
        self.bursa.uita()
        if self.intregi is not None:
            self.intregi.taiem = motiv == "cerut"
        c.inchide_tot(t, 5)
        if self.intregi is not None:
            self.intregi.taiem = False
        self.executant.inchide_tot(t, "viata")
        pierderea(self, a)
        self.reg.adauga("vieti", self.id, c.viata, c.pornita_la, int(t), round(c.maxim, 2), round(c.valoare, 2), VIATA[motiv], self._lectie(a, motiv), json.dumps(a, ensure_ascii=False))
        self.reg.eveniment(t, "viata", f"{self.id}: viața {c.viata} s-a încheiat cu {c.valoare:.2f} USD ({VIATA[motiv]})")
        self.pauza = None if motiv == "cerut" else {"de_la": int(t), "final": round(c.valoare, 2)}
        c.viata_noua(t, capital)
        if self.conducerea is not None:
            self.conducerea.viata_noua()
        for j in list(self.jucatori.values()):
            self.pazeste(j, j.viata_noua, t)
        self.murdar = True

    def _porneste(self, t):
        """Viața care aștepta începe: jucătorii o iau de la început, iar ce au cerut în pauză se uită."""
        self.pauza, self.cont.pornita_la, self.murdar = None, int(t), True
        self.bursa.uita()
        self.executant.inchide_tot(t, "viata")
        for j in list(self.jucatori.values()):
            self.pazeste(j, j.viata_noua, t)
        self.reg.eveniment(t, "viata", f"{self.id}: a început viața {self.cont.viata}")

    @property
    def joaca(self) -> bool:
        """Are voie să deschidă? Nu, dacă e oprit din comenzi sau dacă așteaptă, după o golire, să se liniștească piața."""
        return self.deschide and self.pauza is None

    def miscarea_orei(self):
        """Cât s-a mișcat Bitcoin în ultima oră (maximul față de minimul minutelor), ca fracție; None fără cel puțin 55 de minute de prețuri."""
        L = [x for x in getattr(self.piete.get("PF_XBTUSD"), "ora_pret", ()) if x]
        return max(L) / min(L) - 1 if len(L) >= 55 else None

    def linistit(self, t) -> bool:
        x = self.miscarea_orei()
        return t - self.pauza["de_la"] >= PAUZA_MAX_MS or (x is not None and 100 * x < LINISTE_PCT)

    def _lectie(self, a, motiv) -> str:
        return lectia(a, motiv, {i: j.nume for i, j in self.jucatori.items()})

    # ---------- ce se scrie ----------
    def _la_umplere(self, d):
        p = self.piete[d["piata"]]
        self.reg.adauga("umpleri", self.id, d["nr"], d["viata"], d["jucator"], d["piata"], d["t"], d["sens"], d["cum"], d["pret"], d["cant"], d["usd"], d["comision"], d["net"], d["poz_dupa"], p.marcaj, p.bid, p.ask)
        self.murdar = True
        if self.intregi is not None:
            self.intregi.umplere(d)
        if self.conducerea is not None and d["jucator"] == "plasa":
            self.conducerea.la_umplere(d)
        if self.povesti is not None:
            self.povesti("umplere", d)
        if self.clipe is not None and d["jucator"] == "plasa":
            sg = 1 if d["sens"] > 0 else -1
            inchide = d["poz_dupa"] * sg <= 0                # după umplere nu ținem nimic în sensul ei: a fost o ieșire
            self.clipe.umplere("plasa", d["piata"], d["t"], sg, d["pret"], d["cant"], d["cum"], inchide, None if inchide else self.jucatori["plasa"].k_ordin.get((d["piata"], "B" if sg > 0 else "S")))

    def _la_tranzactie(self, u):
        if not self.ultimele or u["nr"] > self.ultimele[-1]["nr"]:
            self.ultimele.append(u)
        self.reg.tranz[(self.id, u["nr"])] = u
        if self.povesti is not None:
            self.povesti("tranzactia_noastra", u)

    def _la_pozitie(self, d):
        """O poziție a ajuns la zero: un singur rând, din care se verifică siguranța arătată."""
        self.reg.adauga("pozitii_inchise", self.id, d["nr"], d["viata"], d["jucator"], d["piata"], d["sens"], d["deschisa_la"], d["inchisa_la"], d["siguranta_pct"], d["net"])
        if self.intregi is not None:
            self.intregi.pozitie(d)
        if self.povesti is not None:
            self.povesti("pozitie", d)

    def _la_inchis(self, x, rez):
        o, h = x.op, x.h
        if x.t_deschis is not None:
            if rez["motiv"] != "viata":                      # o închidere forțată nu spune nimic despre semnal
                self.calibrare.noteaza(o.cheie, h, rez["net_pb"])
            self.reg.adauga("oportunitati", self.id, x.nr, self.cont.viata, o.jucator, o.piata, o.sens, int(x.t_cerut), int(x.t_deschis), int(rez["inchisa_la"]), rez["usd"], h.get("levier"), h.get("siguranta_pct"),
                            h.get("risc_pct"), o.mu_pb, o.sd_pb, o.orizont_s, o.stop_pb, o.tinta_pb, rez["net_usd"], rez["net_pb"], rez["alunecare_pb"], rez["motiv"], h.get("taiat_de"), o.de_ce)
        self.murdar = True

    def ecran(self, t) -> dict:
        """Casa întreagă, arătată ca un braț de urmărit (contractele noi)."""
        c, j = self.cont, next(iter(self.jucatori.values()))
        zile, net = (t - c.pornita_la) / 86400000 if c.pornita_la else 0.0, c.valoare - c.intrat
        return {"id": self.id, "nume": self.nume, "net_usd": round(net, 2), "umpleri": c.nr, "usd_zi": round(net / zile, 2) if zile >= 1 else None, "zile": round(zile, 1), "text": j.ecran()["text"]}

    # ---------- repornire ----------
    def stare(self) -> dict:
        return {"cont": self.cont.stare(), "executant": self.executant.stare(), "jucatori": {j.id: self.pazeste(j, j.stare) or {} for j in self.jucatori.values()}, "calibrare": self.calibrare.stare(), "pauza": self.pauza,
                "casier": self.casier.stare() if self.casier is not None else None, "intregi": self.intregi.stare() if self.intregi is not None else None}

    def reia(self, d, t, marcaje=None):
        """Continuă din starea scrisă. Un contract pe care bursa l-a scos între timp intră în lume numai cât se încheie poziția de pe el."""
        scoase = {pf: stinsa(pf, (marcaje or {}).get(pf)) for pf in sorted(self.cont.piete_tinute(d["cont"]) - set(self.piete))}
        self.piete.update(scoase)
        try:
            self._reia(d, t)
            for pf in scoase:
                self.inchide_piata(pf, t)
        finally:
            for pf in scoase:
                del self.piete[pf]

    def _reia(self, d, t):
        self.cont.reia(d["cont"])
        for pf in self.cont.net_cant:
            self.piete[pf].rata_de_aflat = True              # finanțarea de cât am lipsit se plătește la prima rată venită, nu la zero
        self.calibrare.reia(d.get("calibrare"))
        self.pauza = d.get("pauza")
        if self.casier is not None:
            self.casier.reia(d.get("casier"))
        for j in self.jucatori.values():
            v = (d.get("jucatori") or {}).get(j.id)
            if v:
                self.pazeste(j, j.reia, v)
        self.executant.reia(d.get("executant") or {}, t)
        if self.intregi is not None:
            self.intregi.reia(d.get("intregi"), self.reg.c, self.id)
        for j in {k[0] for k, x in self.cont.poz.items() if x.cant} - set(self.jucatori):
            self.executant.renunta(j, t)                     # jucătorul nu mai e în aplicație: pozițiile lui nu rămân fără stăpân
        for r in self.reg.c.execute("SELECT nr, viata, t, jucator, piata, sens, ce, pret, usd, net, cum, siguranta_pct, levier, risc_pct, orizont_s, de_ce FROM tranzactii WHERE cont=? ORDER BY nr DESC LIMIT 60", (self.id,)).fetchall()[::-1]:
            self.ultimele.append(dict(zip(("nr", "viata", "t", "jucator", "piata", "sens", "ce", "pret", "usd", "net", "cum", "siguranta_pct", "levier", "risc_pct", "orizont_s", "de_ce"), r)))
        for m, *v in self.reg.c.execute("SELECT t / 60, valoare, intrat, tranzactii, rulaj FROM minute WHERE cont=? AND t>=? ORDER BY t", (self.id, t // 1000 - 90000)):
            self.cont.minute.append((m, *v))
