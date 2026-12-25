"""O „casă”: un cont curajos întreg, cu banii, bursa simulată, jucătorii și executantul lui, pe piețele comune. Procesul ține două: contul care se vede și varianta prudentă, alături.
Aici stau și viețile: golirea sau lichidarea, autopsia, viața nouă."""
from __future__ import annotations

import json
from collections import deque

from ..plasa.conturi import Poarta
from . import convingere
from .cont import GOLIT_USD, ContCurajos
from .executant import Executant
from .jucator import Jucator
from .ordine import BursaCont

UNITATI_ASTEPTARE, UNITATI_IMEDIAT = 400, 100                # împreună cel mult 500 la 10 secunde, limita bursei; ordinele imediate au partea lor, ca să nu stea la rând după mutările plasei
GRESELI_ORA = 20
CAPITAL_USD = 10000.0
VIATA = {"golit": "contul a coborât sub 1.000 USD", "lichidat": "contul nu mai avea marja de întreținere", "cerut": "viață nouă cerută din comenzi"}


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
        self.bursa = BursaCont(piete, latenta, self.cont, self.poarta, self.poarta_imediat)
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
        self.murdar = True                                   # s-a schimbat ceva de scris în registru
        self.t_proaspat = 0                                  # de când așteptăm prețuri noi pentru pozițiile reluate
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
        """O dată pe minut: fiecare jucător care ține mult spune ce ar vrea, iar `convingere.imparte` face să încapă toți sub plafonul contului întreg și ca el să treacă viu printr-o zi ca 10.10.2025."""
        C = [c for c in (self.pazeste(j, j.cerere) for j in self.jucatori.values()) if c]
        self.loc = {i: x["brut_usd"] for i, x in convingere.imparte(self.cont.valoare, C, self.indrazneala).items()} if C else {}

    def loc_liber(self, jucator) -> float:
        """Câți USD de expunere mai are voie un jucător: partea lui minus ce ține și, oricum, cât mai încape în contul întreg."""
        al_lui = tot = 0.0
        for (j, pf), x in self.cont.poz.items():
            if x.cant:
                u = abs(x.cant) * (self.piete[pf].marcaj or x.mediu)
                tot += u
                al_lui += u if j == jucator else 0.0
        liber = convingere.PLAFON_BRUT[self.indrazneala] * self.cont.valoare - tot
        return max(liber if jucator not in self.loc else min(liber, self.loc[jucator] - al_lui), 0.0)

    # ---------- piața ----------
    def carte(self, pf, t):
        self.bursa.cotatie(pf, t)
        self.spune(t, pf, "carte")
        if self.executant.vii:
            self.executant.pandeste(pf, t)

    def date_schimbate(self, pf, t, bune):
        """Datele pieței au devenit bune sau nu mai sunt."""
        for j in list(self.jucatori.values()):
            self.pazeste(j, j.date_schimbate, t, pf, bune)

    # ---------- timpul ----------
    def secunda(self, t):
        for j in list(self.jucatori.values()):
            self.executant.primeste(self.pazeste(j, j.la_secunda, t), t)
        self.executant.secunda(t)
        c, P = self.cont, self.piete
        v = c.evalueaza()
        if not c.net_cant and v >= GOLIT_USD or not self.preturi_proaspete(t):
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
        return "golit" if v < GOLIT_USD else "lichidat" if v <= intretinere else None

    def preturi_proaspete(self, t) -> bool:
        """După o repornire: întâi un marcaj nou pentru fiecare poziție (cel mult 5 minute), abia apoi se judecă dacă a murit contul."""
        if all(self.piete[pf].t_marcaj for pf in self.cont.net_cant):
            return True
        self.t_proaspat = self.t_proaspat or t
        return t - self.t_proaspat > 300000

    def minut(self, t):
        c = self.cont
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
    def sfarsit(self, t, motiv):
        """Golit, lichidat sau cerut: se scot ordinele, se închide tot pe registrul de acum, se scrie autopsia și pornește viața următoare cu 10.000 USD."""
        c, self.dubiu = self.cont, None
        a = self._autopsie(t, motiv)
        self.bursa.uita()
        c.inchide_tot(t, 5)
        self.executant.inchide_tot(t, "viata")
        a["final"] = round(c.valoare, 2)
        a["la_jumatate_de_marime"] = round(c.capital + (c.valoare - c.capital) / 2, 2)      # aceleași tranzacții cu sume de două ori mai mici: jumătate din pierdere (socoteală simplă, fără efectul asupra umplerilor)
        lectie = self._lectie(a, motiv)
        self.reg.adauga("vieti", self.id, c.viata, c.pornita_la, int(t), round(c.maxim, 2), round(c.valoare, 2), VIATA[motiv], lectie, json.dumps(a, ensure_ascii=False))
        self.reg.eveniment(t, "viata", f"{self.id}: viața {c.viata} s-a încheiat cu {c.valoare:.2f} USD ({VIATA[motiv]})")
        c.viata_noua(t)
        for j in list(self.jucatori.values()):
            self.pazeste(j, j.viata_noua, t)
        self.murdar = True

    def _autopsie(self, t, motiv) -> dict:
        """Fotografia contului înainte să se închidă tot: cine a pierdut, pe ce piețe, cu ce levier și ce făcea piața."""
        c, e = self.cont, self.cont.expunere()
        piete: dict = {}
        for (_j, pf) in c.poz:
            piete[pf] = piete.get(pf, 0.0) + c.net((_j, pf))
        poz = sorted(((j, pf, x.cant * (self.piete[pf].marcaj or x.mediu), c.net((j, pf))) for (j, pf), x in c.poz.items() if x.cant), key=lambda v: v[3])
        ora = [x for x in getattr(self.piete.get("PF_XBTUSD"), "ora_pret", ()) if x]
        return {"motiv": motiv, "ore": round((t - c.pornita_la) / 3600000, 1), "valoare_inainte": round(c.valoare, 2), "maxim": round(c.maxim, 2), "levier": round(e["la_bursa"] / c.valoare, 1) if c.valoare > 0 else None,
                "pe_jucatori": {j: round(c.net_jucator(j), 2) for j in {k[0] for k in c.poz}}, "piete_rele": [[pf, round(n, 2)] for pf, n in sorted(piete.items(), key=lambda v: v[1])[:5] if n < 0],
                "pozitii": [[j, pf, round(u, 2), round(n, 2)] for j, pf, u, n in poz[:15]], "cea_mai_proasta_ora": round(c.ora_rea, 2), "btc_ultima_ora_pb": round(1e4 * (ora[-1] / ora[0] - 1), 1) if ora else None, "tranzactii": c.tranzactii}

    def _lectie(self, a, motiv) -> str:
        r = min(a["pe_jucatori"].items(), key=lambda v: v[1], default=None)
        o = []
        if r and r[1] < 0:
            o.append(f"Cel mai mult a pierdut {self.jucatori[r[0]].nume if r[0] in self.jucatori else r[0]}: {r[1]:.0f} USD".replace("-", "−"))
        if a["piete_rele"]:
            o.append("cele mai rele piețe: " + ", ".join(f"{pf[3:-3]} {n:.0f}".replace("-", "−") for pf, n in a["piete_rele"][:3]))
        if motiv != "cerut":
            o.append(f"cu sume pe jumătate ar fi rămas cu {a['la_jumatate_de_marime']:.0f} USD, deci " + ("mărimea a fost greșeala" if a["la_jumatate_de_marime"] > 5000 else "nici mărimea mai mică nu l-ar fi salvat"))
        return ("; ".join(o) + ".") if o else "Fără pierderi de explicat."

    # ---------- ce se scrie ----------
    def _la_umplere(self, d):
        p = self.piete[d["piata"]]
        self.reg.adauga("umpleri", self.id, d["nr"], d["viata"], d["jucator"], d["piata"], d["t"], d["sens"], d["cum"], d["pret"], d["cant"], d["usd"], d["comision"], d["net"], d["poz_dupa"], p.marcaj, p.bid, p.ask)
        self.murdar = True

    def _la_tranzactie(self, u):
        if not self.ultimele or u["nr"] > self.ultimele[-1]["nr"]:
            self.ultimele.append(u)
        self.reg.tranz[(self.id, u["nr"])] = u

    def _la_pozitie(self, d):
        """O poziție a ajuns la zero: un singur rând, din care se verifică siguranța arătată."""
        self.reg.adauga("pozitii_inchise", self.id, d["nr"], d["viata"], d["jucator"], d["piata"], d["sens"], d["deschisa_la"], d["inchisa_la"], d["siguranta_pct"], d["net"])

    def _la_inchis(self, x, rez):
        o, h = x.op, x.h
        if x.t_deschis is not None:
            if rez["motiv"] != "viata":                      # o închidere forțată nu spune nimic despre semnal
                self.calibrare.noteaza(o.jucator, h, rez["net_pb"])
            self.reg.adauga("oportunitati", self.id, x.nr, self.cont.viata, o.jucator, o.piata, o.sens, int(x.t_cerut), int(x.t_deschis), int(rez["inchisa_la"]), rez["usd"], h.get("levier"), h.get("siguranta_pct"),
                            h.get("risc_pct"), o.mu_pb, o.sd_pb, o.orizont_s, o.stop_pb, o.tinta_pb, rez["net_usd"], rez["net_pb"], rez["alunecare_pb"], rez["motiv"], h.get("taiat_de"), o.de_ce)
        self.murdar = True

    # ---------- repornire ----------
    def stare(self) -> dict:
        return {"cont": self.cont.stare(), "executant": self.executant.stare(), "jucatori": {j.id: self.pazeste(j, j.stare) or {} for j in self.jucatori.values()}, "calibrare": self.calibrare.stare()}

    def reia(self, d, t, marcaje=None):
        self.cont.reia(d["cont"], marcaje)
        self.calibrare.reia(d.get("calibrare"))
        for j in self.jucatori.values():
            v = (d.get("jucatori") or {}).get(j.id)
            if v:
                self.pazeste(j, j.reia, v)
        self.executant.reia(d.get("executant") or {}, t)
        for j in {k[0] for k, x in self.cont.poz.items() if x.cant} - set(self.jucatori):
            self.executant.renunta(j, t)                     # jucătorul nu mai e în aplicație: pozițiile lui nu rămân fără stăpân
        for r in self.reg.c.execute("SELECT nr, viata, t, jucator, piata, sens, ce, pret, usd, net, cum, siguranta_pct, levier, risc_pct, orizont_s, de_ce FROM tranzactii WHERE cont=? ORDER BY nr DESC LIMIT 60", (self.id,)).fetchall()[::-1]:
            self.ultimele.append(dict(zip(("nr", "viata", "t", "jucator", "piata", "sens", "ce", "pret", "usd", "net", "cum", "siguranta_pct", "levier", "risc_pct", "orizont_s", "de_ce"), r)))
        for m, *v in self.reg.c.execute("SELECT t / 60, valoare, intrat, tranzactii, rulaj FROM minute WHERE cont=? AND t>=? ORDER BY t", (self.id, t // 1000 - 90000)):
            self.cont.minute.append((m, *v))
