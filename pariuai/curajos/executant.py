"""Duce la capăt ce cer jucătorii: tranzacțiile cu cap și coadă (`Oportunitate`: intrare, stop, țintă, orizont, închidere) și pozițiile dorite (`Tinta`).

Reguli:
  * mărimea și levierul unei oportunități vin din `convingere.hotaraste`; aici i se spune numai cât loc e: în cont (fără ce e deja pe drum), la felul ei de semnal (`plafon_fel`) și în piață (`_duce`);
  * un jucător are cel mult o tranzacție deschisă pe o piață;
  * intrarea imediată are voie până la `pret_max` (lipsă: până unde mai rămâne jumătate din câștigul așteptat) și numai dacă ajunge la bursă cât e valabilă;
  * stopul se judecă pe mijlocul cotației (pe piețele cu spread mare, bidul singur ar opri orice intrare din prima clipă) și se execută imediat, deci pierderea adevărată e mai mare decât stopul
    cu jumătate de spread și cu ce mai fuge piața în 270 ms; ținta e un ordin care așteaptă; la orizont se închide imediat;
  * ce nu se poate închide dintr-o dată (registru subțire) se mai încearcă în fiecare secundă până se închide tot;
  * o țintă care nu mai stă la bursă (a anulat-o ea după un minut fără legătură, a fost refuzată, s-a schimbat pasul de preț) se pune la loc la secunda următoare; la fel portofoliile, care mai așteaptă
    cât le rămăsese, iar o intrare care aștepta și e încă valabilă, pe dată."""
from __future__ import annotations

import math
from dataclasses import asdict, replace

from .. import minim
from ..plasa.conturi import MAKER, TAKER
from . import convingere
from .flux import INCALZIRE, LIMITE_FLUX
from .jucator import Tinta
from .ordine import ANULAT, JOS, LUAT, SUS

INTRA, TINE, IESE = "intră", "ține", "iese"
REASEZARE_MS = 15000                                         # un ordin care așteaptă se mută după piață cel mult o dată la 15 s
BANDA_TINTA = 0.02                                           # o poziție la mai puțin de 2% de țintă e socotită atinsă
PESTE_CERUT = 1.02                                           # cât poate depăși o mărire banii ceruți, dacă prețul s-a mișcat între cerere și cumpărare
DEPARTE = 1 << 62
DIN_VOLUM = 0.01                                             # o tranzacție ia cel mult 1% din volumul pe zi al pieței


def pasi(pret, pas, sens) -> int:
    """Un preț-limită în pași întregi, rotunjit în favoarea noastră: cumpărăm cel mult la el, vindem cel puțin la el."""
    x = pret / pas
    return math.floor(x + 1e-6) if sens > 0 else math.ceil(x - 1e-6)


class Tranzactie:
    """O oportunitate acceptată, de la intrare la închidere."""
    __slots__ = ("nr", "op", "h", "stare", "cant", "mediu", "bani", "comision", "usd", "fin0", "t_cerut", "t_deschis", "t_expira", "motiv", "loc", "t_iesire", "alunecare", "anulat")
    PASTRATE = ("cant", "mediu", "bani", "comision", "usd", "fin0", "t_deschis", "t_expira", "alunecare")

    def __init__(self, nr, op, h, t):
        self.nr, self.op, self.h, self.stare = nr, op, h, INTRA
        self.cant = self.mediu = self.bani = self.comision = self.alunecare = self.usd = self.fin0 = 0.0
        self.t_cerut, self.t_deschis, self.t_expira, self.motiv = t, None, DEPARTE, None
        self.loc = (op.jucator, op.piata, nr)
        self.t_iesire, self.anulat = 0, False


class Executant:
    id = "executant"

    def __init__(self, casa):
        self.casa = casa                                     # cont, bursa, piete, jucatori, indrazneala…
        self.vii: dict = {}                                  # nr -> Tranzactie
        self.tinte: dict = {}                                # (jucător, piață) -> starea unei ținte
        self.nr = 0
        self.refuzate: dict = {}                             # de ce nu s-a intrat -> de câte ori
        self.la_inchis = None                                # fn(Tranzactie, rez)

    # ---------- cereri ----------
    def primeste(self, cereri, t):
        for c in cereri or ():
            if isinstance(c, Tinta):
                self._tinta_noua(c, t)
            else:
                self._oportunitate(c, t)

    def _refuz(self, de_ce, op=None, h=None):
        self.refuzate[de_ce] = self.refuzate.get(de_ce, 0) + 1
        if op is not None and self.casa.povesti is not None:
            self.casa.povesti("refuz", op, de_ce, h, self.casa.ceas_ms())
        j = self.casa.jucatori.get(op.jucator) if op is not None else None
        if j is not None:
            self.casa.pazeste(j, j.refuzat, op, de_ce)

    @staticmethod
    def _adanc(op) -> float:
        """Cât de departe de cel mai bun preț are voie o intrare imediată, ca fracție."""
        return 1e-4 * (max(op.mu_pb, 0.0) * 0.5 if op.adanc_pb is None else op.adanc_pb)

    def _duce(self, op, p, t) -> float:
        """Câți USD duce piața acum: pe partea mai subțire a registrului, cât stă până la jumătate din câștigul așteptat față de cel mai bun preț (intrarea nu merge mai departe, iar ieșirea ar costa la fel);
        oricum cel mult 1% din volumul ei pe zi."""
        o = [DIN_VOLUM * p.adv if p.adv else math.inf]
        for sens, parte, cel in ((1, SUS, p.ask), (-1, JOS, p.bid)):
            pana_la, usd = self._adanc(op) + 1e-9, 0.0
            for pret, q in p.niveluri(sens, 5000):
                if sens * (pret / cel - 1) > pana_la:
                    break
                usd += pret * self.casa.bursa.disponibil(op.piata, parte, round(pret / p.pas), q, t)
            o.append(usd)
        return min(o)

    def rezervat(self) -> dict:
        """{jucător: USD} de expunere nouă cerută și încă neumplută: intrările tranzacțiilor și măririle țintelor. Ocupă loc din plafon până se umplu sau se anulează; altfel două poziții ar folosi aceiași bani
        cât una se vinde și cealaltă se cumpără."""
        o: dict = {}
        for x in self.vii.values():
            if x.stare == INTRA:
                o[x.op.jucator] = o.get(x.op.jucator, 0.0) + max(x.h["usd"] - x.usd, 0.0)
        for j, pf in self.tinte:
            o[j] = o.get(j, 0.0) + self._de_marit((j, pf, "țintă"))
        return o

    def _de_marit(self, loc) -> float:
        """Cât ar mai mări poziția ordinul unei ținte, stând la bursă sau pe drum, în USD."""
        b, p, o = self.casa.bursa, self.casa.piete[loc[1]], self.casa.bursa.viu.get(loc)
        L = [m.cant - m.umplut for m in b.pe_drum.get(loc, ()) if m.fel != "anuleaza" and not m.inchide]
        return max([*L, o.rest if o is not None and not o.inchide else 0.0, 0.0]) * (p.marcaj or p.mijloc or 0.0)

    def _loc(self, op) -> tuple:
        """(câți USD mai încap pentru ea, de ce nu mai e loc). Ce s-a cerut deja și e pe drum ocupă loc: mai multe semnale vin des în aceeași secundă."""
        C = self.casa
        liber = C.loc_liber(op.jucator)
        j = C.jucatori.get(op.jucator)
        ori = j.plafon_fel(op.fel) if op.fel and j is not None else None
        if ori is None:
            return liber, None
        tin: dict = {}                                       # felul -> cât ține, cu ce e pe drum
        for x in self.vii.values():
            if x.op.jucator == op.jucator and x.op.fel:
                tin[x.op.fel] = tin.get(x.op.fel, 0.0) + (x.h["usd"] if x.stare == INTRA else x.cant * x.mediu)
        al_lui = ori * C.cont.valoare - tin.get(op.fel, 0.0)
        al_lor = j.PLAFON_NEDOVEDITE * C.cont.valoare - sum(usd for fel, usd in tin.items() if j.plafon_fel(fel) is not None)
        plin = f"un fel de semnal nedovedit încă ține la un loc cel mult {ori:g}× contul, iar locul e plin" if al_lui < 10 else \
            f"felurile de semnale nedovedite încă țin împreună cel mult {j.PLAFON_NEDOVEDITE:g}× contul, iar locul e plin" if al_lor < 10 else None
        return max(min(liber, al_lui, al_lor), 0.0), plin

    def _oportunitate(self, op, t):
        C, p = self.casa, self.casa.piete.get(op.piata)
        if p is None or not p.date_bune or op.sens not in (1, -1):
            return self._refuz("fără date bune", op if p is not None else None)
        if not C.joaca or op.piata in C.piete_oprite:
            return self._refuz("oprit din comenzi" if C.pauza is None else "așteaptă să se liniștească piața", op)
        if p.afara and not (op.finantare_socotita and p.afara.startswith("finanțare") and (p.spread_pb or math.inf) <= LIMITE_FLUX["spread_max_pb"]):
            return self._refuz("piață ieșită din comun", op)  # excepția: finanțarea mare e deja în socoteala semnalului, iar spreadul se verifică aici
        if any(x.op.jucator == op.jucator and x.op.piata == op.piata for x in self.vii.values()):
            return self._refuz("are deja o tranzacție pe piața asta", op)
        la_fel = sum(x.op.jucator == op.jucator and x.op.sens == op.sens for x in self.vii.values())      # câștigă și pierd împreună, deci fiecare ia mai puțin
        duce = self._duce(op, p, t)
        op = replace(op, usd_max=duce if op.usd_max is None else min(op.usd_max, duce))
        if C.proba_usd:
            h = convingere.de_proba(op, C.proba_usd)
        else:
            loc, plin = self._loc(op)
            if plin:
                return self._refuz(plin, op)
            h = convingere.cu_suma(op, C.cont, loc) if op.hotarat else convingere.hotaraste(op, C.cont, C.indrazneala, C.calibrare, impreuna=la_fel, loc_usd=loc)
        usd = float(h.get("usd") or 0.0)
        pret = (p.ask if op.sens > 0 else p.bid) if op.hotarat else p.mijloc      # o sumă hotărâtă e cea plătită, nu cea de la mijloc
        cant = C.bursa.rotunjit(op.piata, usd / (pret or p.marcaj)) if usd > 0 else 0.0
        jos = 10.0 if C.proba_usd else minim.MINIM           # la probă se joacă dinadins cu sume mici; contul nu deschide poziții de câțiva dolari
        if usd < jos or cant <= 0:
            return self._refuz("sub treapta bursei" if usd >= jos else h.get("motiv") or ("nu merită după costuri" if usd < 10 else f"ar fi o poziție de {usd:.0f} USD, sub cei {minim.MINIM:.0f} de la care deschide contul"), op, h)
        self.nr += 1
        x = Tranzactie(self.nr, op, h, t)
        info = {"jucator": op.jucator, "siguranta_pct": h.get("siguranta_pct"), "levier": h.get("levier"), "risc_pct": h.get("risc_pct"), "orizont_s": op.orizont_s, "de_ce": op.de_ce,
                "stop_pb": op.stop_pb, "taiat_de": h.get("taiat_de"), "fel": op.fel}
        parte, c = JOS if op.sens > 0 else SUS, p.carte
        self.vii[x.nr] = x
        if getattr(C, "captura", None) is not None:
            C.captura.noteaza(t, op.piata, op.sens, "cerere", op.jucator)
        if op.intrare == "asteptare":
            P = pasi(op.pret_max, p.pas, op.sens) if op.pret_max else (c.bb if op.sens > 0 else c.ba)
            x.t_expira = op.t_ms + op.valabil_ms
            C.bursa.asteapta(t, x.loc, self.id, op.piata, parte, P, cant, info=info)
        else:
            lim = op.pret_max or (p.ask if op.sens > 0 else p.bid) * (1 + op.sens * self._adanc(op))
            C.bursa.imediat(t, x.loc, self.id, op.piata, parte, cant, limita=pasi(lim, p.pas, op.sens), info=info, pana_la=op.t_ms + op.valabil_ms)

    # ---------- bursa răspunde ----------
    def la_ordin(self, t, loc, ev):
        x = self.vii.get(loc[2]) if isinstance(loc[2], int) else None
        if x is None:
            return self._la_ordin_tinta(t, loc, ev)
        if ev["fel"] == "umplere":
            return self._umplere(x, t, ev)
        if ev.get("respins") == ANULAT and x.stare == INTRA and t < x.t_expira:
            o = ev["ordin"]
            if self.casa.bursa.asteapta(t, x.loc, self.id, o.pf, o.parte, o.P, o.rest, info=o.info):
                return
        gata = ev["fel"] == "gata" or ev.get("pret") is None                       # „gata” = ordin imediat încheiat; confirmare fără preț = refuzat sau anulat
        if x.stare == INTRA and gata:
            if x.cant:
                self._deschisa(x, t)
            else:
                self._gata(x, t, "neumplut")

    def _umplere(self, x, t, ev):
        q, pret, s, k = ev["cant"], ev["pret"], ev["sens"], (x.op.jucator, x.op.piata)
        com = q * pret * (TAKER if ev["cum"] == LUAT else MAKER)
        x.bani -= s * q * pret + com
        x.comision += com
        if s == x.op.sens:
            if x.t_deschis is None:
                x.t_deschis, x.fin0 = t, self.casa.cont.poz[k].finantare
                p = self.casa.piete[x.op.piata]
                x.alunecare = x.op.sens * (pret / (p.mijloc or pret) - 1) * 1e4
            x.mediu = (x.mediu * x.cant + pret * q) / (x.cant + q)
            x.cant += q
            x.usd += pret * q
            b = self.casa.bursa
            if x.stare == INTRA and x.op.intrare == "asteptare" and x.loc not in b.viu and x.loc not in b.pe_drum:
                self._deschisa(x, t)                         # s-a umplut tot ordinul care aștepta
        else:
            x.cant = max(x.cant - q, 0.0)
            if x.cant * pret < 1e-6:
                x.cant = 0.0
                self._gata(x, t, x.motiv or "tinta")

    def _deschisa(self, x, t):
        """Intrarea s-a terminat: de aici pândim stopul, ținta și orizontul."""
        x.stare = TINE
        x.t_expira = (x.t_deschis or t) + int(x.op.orizont_s * 1000)
        self._pune_tinta(x, t)

    def _pune_tinta(self, x, t):
        if x.op.tinta_pb:
            p, s = self.casa.piete[x.op.piata], x.op.sens
            self.casa.bursa.asteapta(t, x.loc, self.id, x.op.piata, SUS if s > 0 else JOS, pasi(x.mediu * (1 + s * x.op.tinta_pb * 1e-4), p.pas, -s), x.cant, inchide=True, info={"jucator": x.op.jucator})

    # ---------- urmărirea ----------
    def pandeste(self, pf, t):
        """La fiecare schimbare de preț a unei piețe: stopurile (și ținta, dacă ordinul ei n-a putut sta la bursă)."""
        for x in [x for x in self.vii.values() if x.op.piata == pf and x.cant and x.stare != IESE]:
            p = self.casa.piete[pf]
            m = p.mijloc
            if not m:
                continue
            r, b = x.op.sens * (m / x.mediu - 1) * 1e4, self.casa.bursa
            rs = r if x.op.stop_pe == "mijloc" else x.op.sens * ((p.ask if x.op.sens > 0 else p.bid) / x.mediu - 1) * 1e4
            if rs <= -abs(x.op.stop_pb):
                self._iese(x, t, "stop")
            elif x.stare == TINE and x.op.tinta_pb and r >= x.op.tinta_pb and x.loc not in b.viu and x.loc not in b.pe_drum:
                self._iese(x, t, "tinta")

    def _iese(self, x, t, motiv):
        b = self.casa.bursa
        x.motiv = x.motiv or motiv
        x.stare, x.t_iesire = IESE, t
        parte = SUS if x.op.sens > 0 else JOS
        if x.loc in b.viu or x.loc in b.pe_drum:
            b.anuleaza(t, x.loc, self.id, x.op.piata, parte)
        b.imediat(t, x.loc + ("ieșire",), self.id, x.op.piata, parte, x.cant, inchide=True, info={"jucator": x.op.jucator})

    def ale_lui(self, jucator) -> dict:
        """Tranzacțiile vii ale unui jucător: piața → Tranzactie."""
        return {x.op.piata: x for x in self.vii.values() if x.op.jucator == jucator}

    def inchide(self, jucator, pf, t, motiv="cerut") -> bool:
        """Jucătorul vrea să iasă acum dintr-o tranzacție a lui. False = nu are ce închide (nimic pe piața asta, sau intrarea încă nu s-a umplut)."""
        x = self.ale_lui(jucator).get(pf)
        if x is None or not x.cant or x.stare == INTRA:
            return False
        if x.stare == TINE:
            self._iese(x, t, motiv)                          # pe o piață suspendată rămâne „iese” și se încearcă din secundă în secundă
        return True

    def secunda(self, t):
        b, piete = self.casa.bursa, self.casa.piete
        for x in list(self.vii.values()):
            p = piete[x.op.piata]
            if p.motiv == INCALZIRE and x.cant:              # după o repornire piețele își adună întâi istoria, câteva minute; registrul e bun, deci stopurile se păzesc de la început
                self.pandeste(x.op.piata, t)
            if x.stare == INTRA and t >= x.t_expira and not x.anulat:
                x.anulat = True                              # confirmarea anulării hotărăște: cu ce s-a umplut mergem mai departe, altfel se încheie „neumplut”
                b.anuleaza(t, x.loc, self.id, x.op.piata, JOS if x.op.sens > 0 else SUS)
            elif p.inghetata:
                continue                                     # piață suspendată: nu se poate ieși; când se redeschide, stopul se judecă la prețul de atunci, iar un orizont trecut se închide atunci
            elif x.stare == TINE and t >= x.t_expira:
                self._iese(x, t, "orizont")
            elif x.stare == TINE and p.date_bune and x.loc not in b.viu and x.loc not in b.pe_drum:
                self._pune_tinta(x, t)
            elif x.stare == IESE and t - x.t_iesire >= 1000 and x.loc + ("ieșire",) not in b.pe_drum:
                self._iese(x, t, x.motiv)
        self._tinte(t)

    def inchide_tot(self, t, motiv, pf=None):
        """Contul a închis tot pe loc (lichidare, renaștere) sau numai piața `pf` (contract scos de bursă): tranzacțiile se încheie la prețul la care a închis contul."""
        for x in [x for x in self.vii.values() if pf in (None, x.op.piata)]:
            if x.cant:
                p = self.casa.piete[x.op.piata]
                pret = self.casa.cont.pret_inchidere.get(x.op.piata) or p.marcaj or x.mediu
                com = x.cant * pret * TAKER
                x.bani += x.op.sens * x.cant * pret - com
                x.comision += com
                x.cant = 0.0
            self._gata(x, t, motiv)
        for k in [k for k in self.tinte if pf in (None, k[1])]:
            del self.tinte[k]

    def _gata(self, x, t, motiv):
        if self.vii.pop(x.nr, None) is None:
            return
        x.motiv = motiv
        if x.t_deschis is None and getattr(self.casa, "captura", None) is not None:
            self.casa.captura.noteaza(t, x.op.piata, x.op.sens, "neexecutat", x.op.jucator, motiv)
        poz = self.casa.cont.poz.get((x.op.jucator, x.op.piata))
        net = x.bani + (poz.finantare - x.fin0 if poz is not None else 0.0) if x.t_deschis is not None else 0.0
        rez = {"net_usd": net, "net_pb": 1e4 * net / x.usd if x.usd else 0.0, "usd": x.usd, "durata_s": (t - x.t_deschis) / 1000 if x.t_deschis else 0.0, "motiv": motiv, "alunecare_pb": x.alunecare,
               "deschisa_la": x.t_deschis, "inchisa_la": t, "siguranta_pct": x.h.get("siguranta_pct")}
        j = self.casa.jucatori.get(x.op.jucator)
        if j is not None:
            self.casa.pazeste(j, j.rezultat, x.op, rez)
        if self.la_inchis is not None:
            self.la_inchis(x, rez)

    # ---------- ținte (portofolii) ----------
    def _tinta_noua(self, c: Tinta, t):
        k = (c.jucator, c.piata)
        if c.piata not in self.casa.piete:
            return self._refuz("piață necunoscută")
        v = self.tinte.get(k)
        if getattr(self.casa, "captura", None) is not None:
            self.casa.captura.tinta(t, c, self.casa, BANDA_TINTA)
        self.tinte[k] = {"c": c, "t": t, "oprita": False, "t_ordin": v["t_ordin"] if v else 0, "cant": None}

    def _la_ordin_tinta(self, t, loc, ev):
        s = self.tinte.get(loc[:2])
        if s is not None and loc[2] == "țintă" and ev.get("respins"):
            s["t_ordin"] = 0

    def prelungeste(self, pf, ora, t):
        """De la `ora` până acum bursa nu ne-a ținut ordinele: timpul acela nu trece din așteptarea țintelor. Altfel, la întoarcere, tot ce aștepta ar fi luat imediat, cu spread cu tot."""
        for (_j, q), s in self.tinte.items():
            if q == pf:
                s["t"] += t - max(ora, s["t"])

    def renunta(self, jucator, t):
        """Jucătorul nu mai e în stare să conducă (oprit după erori): pozițiile lui din ținte se închid."""
        for (j, pf), x in list(self.casa.cont.poz.items()):
            if j == jucator and x.cant and not any(y.op.jucator == j and y.op.piata == pf for y in self.vii.values()):
                self._tinta_noua(Tinta(jucator, pf, 0.0, t, de_ce="jucătorul e oprit"), t)

    def _tinte(self, t):
        C, b = self.casa, self.casa.bursa
        for k, s in list(self.tinte.items()):
            c, p = s["c"], C.piete[k[1]]
            x = C.cont.poz.get(k)
            are, m, loc = (x.cant if x else 0.0), p.marcaj, (c.jucator, c.piata, "țintă")
            pe_drum, viu = loc in b.pe_drum, b.viu.get(loc)
            if not are and not c.usd:
                if viu is None and not pe_drum:
                    del self.tinte[k]                        # închisă și nimic pe drum
                elif viu is not None and not pe_drum:
                    b.anuleaza(t, loc, self.id, c.piata, viu.parte)      # o cerere retrasă se anulează și cât piața e oprită: la redeschidere nu mai are ce cumpăra
                continue
            if not m or not p.date_bune:
                continue
            if are and c.stop_pb and not s["oprita"] and p.mijloc and (1 if are > 0 else -1) * (p.mijloc / x.mediu - 1) * 1e4 <= -abs(c.stop_pb):
                s["oprita"] = True                           # stopul închide și ține închis până la ținta următoare
            if s["cant"] is None:
                s["cant"] = c.usd / m                        # o singură dată: altfel fiecare mișcare de preț ar cere câțiva dolari în plus sau în minus
            vrea = 0.0 if s["oprita"] or not C.joaca else s["cant"]      # cont oprit din comenzi: portofoliile se închid
            if c.piata in C.piete_oprite and abs(vrea) > abs(are):
                vrea = are                                   # piață oprită: numai micșorări
            if vrea * are >= 0 and abs(vrea) > abs(are) and abs(vrea) * m > abs(c.usd) * PESTE_CERUT:
                vrea = math.copysign(max(abs(are), abs(c.usd) / m), vrea)      # prețul a sărit cât s-a așteptat (piață redeschisă): nu se cumpără mai mulți bani decât s-au cerut
            dif = vrea - are
            if abs(dif) * m < max(c.prag_usd, BANDA_TINTA * abs(vrea) * m, p.lot * m) and not (vrea == 0 and are and abs(are) >= p.lot):
                if viu is not None and not pe_drum:
                    b.anuleaza(t, loc, self.id, c.piata, viu.parte)
                continue
            if pe_drum:
                continue
            sens = 1 if dif > 0 else -1
            parte, inch = JOS if sens > 0 else SUS, are * dif < 0
            if inch:
                dif = sens * min(abs(dif), abs(are))         # întâi se închide ce e în sens opus, apoi se deschide
            else:
                incape = C.loc_marire(loc) / m               # cât e loc acum în contul întreg; restul așteaptă să se vândă ce iese
                if abs(dif) > incape:
                    dif = sens * incape
                    if incape * m < max(10.0, p.lot * m):
                        if viu is not None and not viu.inchide:
                            b.anuleaza(t, loc, self.id, c.piata, viu.parte)
                        continue
            info = {"jucator": c.jucator, "siguranta_pct": c.siguranta_pct, "levier": c.levier, "risc_pct": c.risc_pct, "orizont_s": c.orizont_s, "stop_pb": c.stop_pb, "de_ce": c.de_ce}
            varsta = t - s["t"]
            if c.intrare == "asteptare" and not s["oprita"] and (varsta < c.valabil_ms or not c.insista):
                if varsta >= c.valabil_ms:
                    if viu is not None:
                        b.anuleaza(t, loc, self.id, c.piata, viu.parte)
                    continue
                P = p.carte.bb if sens > 0 else p.carte.ba
                if c.pret_max:
                    lim = pasi(c.pret_max, p.pas, sens)
                    P = min(P, lim) if sens > 0 else max(P, lim)
                alta = viu is not None and abs(viu.rest - abs(dif)) > max(BANDA_TINTA * abs(dif), p.lot)      # s-a făcut loc pentru mai mult; sau a rămas pentru mai puțin, și atunci se scurtează pe loc
                if viu is None or viu.parte != parte or alta and viu.rest > abs(dif) or ((viu.P != P or alta) and t - s["t_ordin"] >= REASEZARE_MS):
                    s["t_ordin"] = t
                    b.asteapta(t, loc, self.id, c.piata, parte, P, abs(dif), inchide=inch, info=info)
                continue
            if viu is not None:
                b.anuleaza(t, loc, self.id, c.piata, viu.parte)
                continue
            if t - s["t_ordin"] >= 2000:
                s["t_ordin"] = t
                lim = c.pret_max or (p.ask if sens > 0 else p.bid) * (1 + sens * 30e-4)
                b.imediat(t, loc, self.id, c.piata, parte, abs(dif), limita=pasi(lim, p.pas, sens), inchide=inch, info=info)

    # ---------- repornire ----------
    def stare(self) -> dict:
        return {"nr": self.nr, "refuzate": self.refuzate, "tinte": [{**s, "c": asdict(s["c"])} for s in self.tinte.values()],
                "vii": [{"nr": x.nr, "op": {k: v for k, v in asdict(x.op).items() if k not in x.op.NOI}, "op_noi": {k: getattr(x.op, k) for k in x.op.NOI}, "h": x.h, "t_cerut": x.t_cerut, "iese": x.motiv if x.stare == IESE else None, **{k: getattr(x, k) for k in x.PASTRATE}} for x in self.vii.values() if x.cant]}

    def reia(self, d: dict, t):
        """Ordinele nu se reiau; o tranzacție deschisă își păstrează stopul, ținta și orizontul (dacă a trecut între timp, se închide la prima secundă cu date bune)."""
        self.nr, self.refuzate = d.get("nr", 0), d.get("refuzate") or {}
        for s in d.get("tinte") or ():
            c = Tinta(**s["c"])
            if c.piata in self.casa.piete:
                self.tinte[(c.jucator, c.piata)] = {**s, "c": c}
        for v in d.get("vii") or ():
            poz = self.casa.cont.poz.get((v["op"]["jucator"], v["op"]["piata"]))
            if v["op"]["piata"] not in self.casa.piete or poz is None or not poz.cant:
                continue
            x = Tranzactie(v["nr"], convingere.Oportunitate(**v["op"], **(v.get("op_noi") or {})), v["h"], v["t_cerut"])
            for k in x.PASTRATE:
                setattr(x, k, v[k])
            self.vii[x.nr] = x
            if v.get("iese"):                                # stopul (sau orizontul) fusese atins înainte de repornire: ieșirea se duce la capăt, chiar dacă prețul s-a întors între timp
                x.stare, x.motiv = IESE, v["iese"]
                continue
            self._deschisa(x, t)
