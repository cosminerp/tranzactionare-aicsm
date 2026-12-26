"""Banii contului curajos: 10.000 USD virtuali pe viață, pozițiile fiecărui jucător, marja pe poziția netă a fiecărei piețe, lichidarea simulată, viețile și autopsia.

Netul = bani (−cumpărări + vânzări − comisioane − finanțare) + poziții × prețul de marcaj. Aceeași piață poate fi ținută de doi jucători în sensuri opuse: fiecare are poziția și banii lui,
dar bursa ar vedea o singură poziție, cea netă, deci marja se socotește pe ea. Ordinele care așteaptă blochează și ele marjă, ca la bursă: se ia partea cea mai încărcată."""
from __future__ import annotations

import math
from collections import deque

from ..plasa.conturi import TAKER

JOS, SUS = "B", "S"
GOLIT_USD = 1000.0                                           # la 10.000 USD; la alt capital, tot a zecea parte din el (`ContCurajos.golit`)
UNIRE_MS = 2000                                              # umplerile aceluiași jucător, pe aceeași piață și parte, la cel mult 2 s una de alta sunt o singură tranzacție


class Poz:
    """Poziția și banii unui jucător pe o piață, în viața de acum."""
    __slots__ = ("cant", "mediu", "t", "com", "fin", "bani", "comision", "finantare", "rulaj", "n", "inchise", "castigate", "t_fin", "info",
                 "net_poz", "sig_s", "sig_u", "t0")          # poziția de acum: netul bucăților închise deja, siguranța arătată la deschidere (sumă ponderată cu USD, USD), ora primei umpleri

    def __init__(self):
        self.cant = self.mediu = self.t = self.com = self.fin = 0.0      # com, fin: comisionul și finanțarea poziției deschise acum
        self.bani = self.comision = self.finantare = self.rulaj = 0.0
        self.n = self.inchise = self.castigate = self.t_fin = 0
        self.info = None
        self.net_poz = self.sig_s = self.sig_u = 0.0
        self.t0 = 0

    def lista(self):
        return [getattr(self, k) for k in self.__slots__]

    @classmethod
    def din(cls, L):
        x = cls()
        for k, v in zip(cls.__slots__, L):
            setattr(x, k, v)
        return x


class Garantia:
    """Garanția pe care o cere bursa în Europa, pe fiecare contract: max(|poziția + cumpărările|, |poziția − vânzările|) × rata lui. Aici se strâng pozițiile și ordinele care rămân oricum; apoi fiecare ordin de
    intrare își ia partea, cât mai încape până la limită. Sumele în USD; rata(piață, usd) = fracția cerută."""

    def __init__(self, limita, rata):
        self.limita, self.rata, self.tot = limita, rata, 0.0
        self.p: dict = {}                                    # piață -> [poziția netă, cumpărări, vânzări]

    @staticmethod
    def expus(x) -> float:
        return max(abs(x[0] + x[1]), abs(x[0] - x[2]))

    def _cere(self, pf, x) -> float:
        usd = self.expus(x)
        return usd * self.rata(pf, usd)

    def pune(self, pf, net, cumparari=0.0, vanzari=0.0):
        x = self.p.setdefault(pf, [0.0, 0.0, 0.0])
        self.tot -= self._cere(pf, x)
        x[0], x[1], x[2] = x[0] + net, x[1] + cumparari, x[2] + vanzari
        self.tot += self._cere(pf, x)

    def ia(self, pf, parte, usd, minim=0.0) -> float:
        """Cât din ordinul acesta de intrare încape; 0 dacă nici minimul. Ce întoarce e luat."""
        x, i = self.p.setdefault(pf, [0.0, 0.0, 0.0]), 1 if parte == JOS else 2
        acum = self._cere(pf, x)
        x[i] += usd
        loc = self.limita - self.tot + acum - self._cere(pf, x)
        if loc < 0:                                          # peste limită cu −loc USD de garanție: ordinul se scurtează cu cât trebuie
            q = usd + loc / self.rata(pf, self.expus(x))
            x[i] += (q if q >= minim else 0.0) - usd
            usd = q if q >= minim else 0.0
        self.tot += self._cere(pf, x) - acum
        return usd


class ContCurajos:
    def __init__(self, piete: dict, capital=10000.0, la_umplere=None, la_tranzactie=None, la_pozitie=None):
        self.piete, self.capital = piete, float(capital)
        self.la_umplere, self.la_tranzactie, self.la_pozitie = la_umplere, la_tranzactie, la_pozitie
        self.general = False                                 # False: tabelul de marjă european (cel mult 10×); True: tabelul general al bursei (îndrăzneala 5)
        self.bursa = None                                    # `ordine.BursaCont`, pusă de casă: ce am luat deja dintr-un nivel nu se mai poate lua o dată la închiderea forțată
        self.nr = 0                                          # numărul umplerii, unic, nu se reia niciodată
        self.nr_tranz = 0                                    # la fel, al tranzacției
        self.intrat = self.capital                           # câți bani virtuali s-au pus în total; netul peste toate viețile = valoarea − intrat
        self.rulaj_tot = 0.0
        self.vechi: dict = {}                                # jucător -> netul din viețile încheiate
        self.scadere_max = 0.0                               # cea mai mare scădere față de maximul unei vieți (fracție), peste toate viețile: o golire nu se șterge de pe ecran
        self.ora_rea = 0.0                                   # cel mai prost net pe 60 de minute, tot peste toate viețile
        self.minute: deque = deque(maxlen=1500)              # (minutul epoch, valoarea, intrat, tranzacții, rulaj), ultimele 25 de ore
        self.pe_zi: dict = {}                                # jucător -> [netul la începutul zilei, tranzacțiile zilei]
        self._porneste(1, 0)
        self.incepe_ziua()

    @property
    def golit(self) -> float:
        """Sub atâția bani viața e încheiată: a zecea parte din capitalul ei."""
        return self.capital / 10

    def viata_noua(self, t: int, capital=None):
        """După `inchide_tot`: ce a mai rămas se completează la capitalul de pornire, același sau altul (`capital`, ales de Cosmin)."""
        dif, self.capital = float(capital or self.capital) - self.capital, float(capital or self.capital)
        self.intrat += self.capital - self.valoare
        if dif:                                              # cu alți bani: procentele zilei și ale celor 24 de ore se socotesc de acum din capitalul nou; netul lor rămâne același
            self.zi0 = {**self.zi0, "valoare": self.zi0["valoare"] + dif, "intrat": self.zi0["intrat"] + dif}
            self.minute = deque(((m, v + dif, i + dif, *r) for m, v, i, *r in self.minute), maxlen=self.minute.maxlen)
        for j in {k[0] for k in self.poz}:
            self.vechi[j] = self.vechi.get(j, 0.0) + self.net_jucator(j)
        self._porneste(self.viata + 1, t)

    def _porneste(self, nr: int, t: int):
        self.viata, self.pornita_la = nr, int(t)
        self.poz: dict = {}                                  # (jucător, piață) -> Poz
        self.net_cant: dict = {}                             # piață -> cantitatea netă, toți jucătorii
        self.ord: dict = {}                                  # piață -> [cantitatea ordinelor de cumpărare, de vânzare]
        self.im: dict = {}                                   # piață -> marja de deschidere cerută acum
        self.im_total = 0.0
        self.bani_total = 0.0
        self.valoare = self.maxim = self.capital
        self.tranzactii = self.inchideri = self.castigatoare = 0
        self.pret_inchidere: dict = {}                       # piață -> prețul la care s-a închis tot, pe loc
        self._ult: dict = {}                                 # (jucător, piață, sens, ce) -> tranzacția în curs de unire

    def incepe_ziua(self):
        self.zi0 = {"valoare": self.valoare, "intrat": self.intrat, "tranzactii": self.nr_tranz, "rulaj": self.rulaj_tot}
        self.pe_zi = {j: [self.net_total(j), 0] for j in {k[0] for k in self.poz} | set(self.vechi)}

    # ---------- marja ----------
    def _cere(self, pf, cumparari=0.0, vanzari=0.0) -> float:
        p = self.piete[pf]
        m = p.marcaj or p.mijloc or 0.0
        n, o = self.net_cant.get(pf, 0.0), self.ord.get(pf) or (0.0, 0.0)
        usd = max(abs(n + o[0] + cumparari), abs(n - o[1] - vanzari)) * m
        return usd * p.marja(usd, self.general)[0]

    def _reface(self, pf):
        v = self._cere(pf)
        self.im_total += v - self.im.get(pf, 0.0)
        if v:
            self.im[pf] = v
        else:
            self.im.pop(pf, None)

    def ordin_schimbat(self, pf, parte, dq):
        o = self.ord.setdefault(pf, [0.0, 0.0])
        i = 0 if parte == JOS else 1
        o[i] = max(o[i] + dq, 0.0) if abs(o[i] + dq) > 1e-9 else 0.0
        self._reface(pf)

    def incape(self, pf, parte, cant, _pret=None) -> bool:
        """Marja ajunge și pentru încă atât pe partea asta?"""
        nou = self._cere(pf, cant if parte == JOS else 0.0, cant if parte == SUS else 0.0)
        return nou <= self.im.get(pf, 0.0) + 1e-9 or self.im_total - self.im.get(pf, 0.0) + nou <= self.valoare

    def cat_incape(self, pf, parte, cant, pret) -> float:
        if self.incape(pf, parte, cant):
            return cant
        jos, sus = 0.0, cant                                 # marja crește odată cu cantitatea: înjumătățire
        for _ in range(30):
            m = (jos + sus) / 2
            jos, sus = (m, sus) if self.incape(pf, parte, m) else (jos, m)
        return jos

    def garantia_rea(self) -> float:
        """Cazul rău: pozițiile și ordinele de pe amândouă părțile, adunate, ca și cum s-ar umple toate."""
        s = 0.0
        for pf in set(self.net_cant) | set(self.ord):
            p, o = self.piete[pf], self.ord.get(pf) or (0.0, 0.0)
            usd = (abs(self.net_cant.get(pf, 0.0)) + o[0] + o[1]) * (p.marcaj or p.mijloc or 0.0)
            s += usd * p.marja(usd, self.general)[0]
        return s

    @property
    def marja_libera(self) -> float:
        return max(self.valoare - self.im_total, 0.0)

    def levier_max(self, pf) -> float:
        return 1.0 / self.piete[pf].marja(0.0, self.general)[0]

    def intretinere(self) -> float:
        s = 0.0
        for pf, n in self.net_cant.items():
            if n:
                p = self.piete[pf]
                usd = abs(n) * (p.marcaj or 0.0)
                s += usd * p.marja(usd, self.general)[1]
        return s

    # ---------- bani ----------
    def finanteaza(self, x: Poz, pf, t, oricum=False):
        """Finanțarea curge proporțional cu timpul, la rata orară publicată; pozitivă = plătește cine e LONG. După o repornire, până vine prima rată, timpul trecut rămâne de plătit; numai o umplere (`oricum`)
        îl plătește pe loc, la ultima rată știută dinainte."""
        p = self.piete[pf]
        if p.rata_de_aflat and x.cant and x.t_fin and not oricum:
            return
        if x.cant and x.t_fin and p.marcaj:
            f = x.cant * p.marcaj * p.finantare_ora * (t - x.t_fin) / 3600000.0
            f = f if math.isfinite(f) else 0.0               # un NaN intrat aici ar strica banii pentru totdeauna
            x.bani -= f
            x.finantare -= f
            x.fin -= f
            self.bani_total -= f
        x.t_fin = t

    def umplere(self, jucator, pf, sens, pret, cant, t, cum, rata, info=None):
        """Chemată de bursă la fiecare umplere, înainte să afle jucătorul."""
        k = (jucator, pf)
        x = self.poz.get(k)
        if x is None:
            x = self.poz[k] = Poz()
        self.finanteaza(x, pf, t, oricum=True)
        usd, com = pret * cant, pret * cant * rata
        x.bani -= sens * usd + com
        self.bani_total -= sens * usd + com
        x.comision += com
        x.rulaj += usd
        self.rulaj_tot += usd
        x.n += 1
        inch = min(cant, abs(x.cant)) if x.cant * sens < 0 else 0.0
        if cant - inch <= 1e-9 * cant:
            inch = cant if inch else 0.0
        net, vechi, info_inch = None, x.cant, x.info
        if inch:
            p = min(inch / abs(vechi), 1.0)
            net = (x.mediu - pret) * sens * inch - com * inch / cant - x.com * p + x.fin * p
            x.com -= x.com * p
            x.fin -= x.fin * p
            x.net_poz += net
        x.cant += sens * cant
        rest = cant - inch
        if inch and (rest > 1e-12 or abs(x.cant) * pret < 1e-6):
            self._incheie(x, jucator, pf, -sens, t)          # a ajuns la zero; dacă a trecut pe partea cealaltă, de aici începe alta
        if rest > 1e-12:
            v = abs(vechi) if not inch else 0.0
            if not v:
                x.t0 = t
            x.mediu = (x.mediu * v + pret * rest) / (v + rest)
            x.t = (x.t * v + t * rest) / (v + rest)
            x.com += com * rest / cant
            x.info = info or x.info
            if x.info and x.info.get("siguranta_pct") is not None:
                x.sig_s += x.info["siguranta_pct"] * pret * rest
                x.sig_u += pret * rest
        if abs(x.cant) * pret < 1e-6:
            x.cant = x.com = x.fin = 0.0
        self.net_cant[pf] = n = self.net_cant.get(pf, 0.0) + sens * cant
        if abs(n) * pret < 1e-6:
            del self.net_cant[pf]
        self._reface(pf)
        self.nr += 1
        if self.la_umplere is not None:
            self.la_umplere(dict(nr=self.nr, viata=self.viata, jucator=jucator, piata=pf, t=int(t), sens=sens, cum=cum, pret=pret, cant=cant, usd=usd, comision=com, net=net, poz_dupa=x.cant, info=info))
        if inch:
            self._uneste(jucator, pf, sens, "închide", pret, inch, net, t, cum, info_inch)
        if rest > 1e-12:
            self._uneste(jucator, pf, sens, "deschide", pret, rest, None, t, cum, info)

    def _incheie(self, x, jucator, pf, sens, t):
        """O poziție a ajuns la zero: un singur rezultat, în câte bucăți s-ar fi închis, cu netul adunat al tuturor (comisioanele și finanțarea sunt în el). Din el ies „câte ies pe plus” și
        verificarea siguranței."""
        bun = x.net_poz > 0
        self.inchideri += 1
        self.castigatoare += bun
        x.inchise += 1
        x.castigate += bun
        if self.la_pozitie is not None:
            self.la_pozitie(dict(nr=self.nr + 1, viata=self.viata, jucator=jucator, piata=pf, sens=sens, deschisa_la=int(x.t0), inchisa_la=int(t), siguranta_pct=x.sig_s / x.sig_u if x.sig_u else None, net=x.net_poz))
        x.net_poz = x.sig_s = x.sig_u = 0.0

    def _uneste(self, jucator, pf, sens, ce, pret, cant, net, t, cum, info):
        """Mai multe umpleri la rând ale aceluiași ordin sau val sunt o singură tranzacție pe ecran."""
        k, u = (jucator, pf, sens, ce), None
        u = self._ult.get(k)
        if u is None or t - u["t_ult"] > UNIRE_MS:
            self.nr_tranz += 1
            self.tranzactii += 1
            i = info or {}
            u = self._ult[k] = dict(nr=self.nr_tranz, viata=self.viata, t=int(t), t_ult=t, piata=pf, sens=sens, ce=ce, pret=pret, usd=0.0, cant=0.0, net=None, jucator=jucator, cum=cum,
                                    siguranta_pct=i.get("siguranta_pct"), levier=i.get("levier"), risc_pct=i.get("risc_pct"), orizont_s=i.get("orizont_s"), de_ce=i.get("de_ce") or "")
            z = self.pe_zi.setdefault(jucator, [0.0, 0])     # jucător nou azi: netul lui de la începutul zilei e zero
            z[1] += 1
        u["pret"] = (u["pret"] * u["cant"] + pret * cant) / (u["cant"] + cant)
        u["cant"] += cant
        u["usd"] += pret * cant
        u["t_ult"] = t
        if info and info.get("risc_pb") and self.valoare > 0:
            u["risc_pct"] = round(u["usd"] * info["risc_pb"] / 100 / self.valoare, 3)
        if net is not None:
            u["net"] = (u["net"] or 0.0) + net
        if self.la_tranzactie is not None:
            self.la_tranzactie(u)

    # ---------- valoarea ----------
    def net(self, k) -> float:
        x = self.poz[k]
        return x.bani + (x.cant * (self.piete[k[1]].marcaj or x.mediu) if x.cant else 0.0)

    def net_jucator(self, jucator) -> float:
        """În viața de acum."""
        return sum(self.net(k) for k in self.poz if k[0] == jucator)

    def net_total(self, jucator) -> float:
        """Peste toate viețile."""
        return self.vechi.get(jucator, 0.0) + self.net_jucator(jucator)

    def inseamna_minutul(self, minut: int):
        """Valoarea la fiecare minut, din care ies netul pe 24 de ore și cea mai proastă oră."""
        self.minute.append((minut, self.valoare, self.intrat, self.nr_tranz, self.rulaj_tot))
        self.ora_rea = min(self.ora_rea, self.net_ora(minut))

    def net_ora(self, minut: int, de_la_ms: int = 0) -> float:
        """Netul pe ultimele 60 de minute, peste vieți (dar nu mai devreme de `de_la_ms`)."""
        net = vechi = self.valoare - self.intrat
        for m, v, i, *_ in reversed(self.minute):
            if minut - m > 60 or m * 60000 < de_la_ms:
                break
            vechi = v - i
        return net - vechi

    def acum_24h(self, minut: int):
        """(valoarea, intrat, tranzacții, rulaj) de acum 24 de ore sau de la primul minut pe care îl avem."""
        for m, *v in self.minute:
            if minut - m <= 1440:
                return v
        return [self.valoare, self.intrat, self.nr_tranz, self.rulaj_tot]

    def judecata(self, pret: dict) -> tuple:
        """(valoarea, marja de întreținere) dacă piețele din `pret` ar avea prețul dat, iar celelalte marcajul de acum. Nu schimbă nimic."""
        v, mm = self.capital + self.bani_total, 0.0
        for (_j, pf), x in self.poz.items():
            if x.cant:
                v += x.cant * (pret.get(pf) or self.piete[pf].marcaj or x.mediu)
        for pf, n in self.net_cant.items():
            usd = abs(n) * (pret.get(pf) or self.piete[pf].marcaj or 0.0)
            mm += usd * self.piete[pf].marja(usd, self.general)[1]
        return v, mm

    def evalueaza(self) -> float:
        """Valoarea la marcajele de acum. Maximul și scăderea maximă se mută numai cât confirmă și tickerul dinainte al fiecărei piețe (după o repornire: abia de la al doilea ticker): un marcaj
        greșit o secundă nu lasă urme pe ecran."""
        v = jos = sus = self.capital + self.bani_total
        confirmat = True
        for (j, pf), x in self.poz.items():
            if x.cant:
                p = self.piete[pf]
                m = p.marcaj or x.mediu
                u, ant = x.cant * m, x.cant * (p.marcaj_ant or m)
                v += u
                jos += min(u, ant)
                sus += max(u, ant)
                confirmat = confirmat and p.marcaj_ant is not None
        self.valoare = v
        if confirmat:
            self.maxim = max(self.maxim, jos)
            self.scadere_max = max(self.scadere_max, 1 - sus / self.maxim)
        return v

    def reface_marja(self):
        """La un minut: prețurile s-au mișcat, marja cerută se socotește din nou pe toate piețele."""
        for pf in set(self.im) | set(self.net_cant):
            self._reface(pf)

    def expunere(self) -> dict:
        brut = net = 0.0
        n = 0
        for (j, pf), x in self.poz.items():
            if x.cant:
                u = x.cant * (self.piete[pf].marcaj or x.mediu)
                brut += abs(u)
                net += u
                n += 1
        la_bursa = sum(abs(q) * (self.piete[pf].marcaj or 0.0) for pf, q in self.net_cant.items())
        return {"pozitii": n, "brut": brut, "net": net, "la_bursa": la_bursa}

    # ---------- închiderea forțată (lichidare, golire, renaștere, contract scos de bursă) ----------
    def inchide_tot(self, t, cum):
        """Contul întreg, pe loc, piață cu piață."""
        self.pret_inchidere = {}
        for pf in dict.fromkeys(pf for (_j, pf), x in self.poz.items() if x.cant):
            self.inchide_piata(pf, t, cum)
        self.evalueaza()

    def inchide_piata(self, pf, t, cum, alunecare_rest=0.01):
        """Închide pe loc poziția netă de pe o piață, mergând pe registrul de acum; ce nu are loc în registru iese la cel mai prost nivel văzut, minus 1%. Fiecare jucător își ia partea la prețul acela.
        Fără registru sau cu el înghețat (piață suspendată): la marcaj, mai prost cu un spread obișnuit întreg."""
        p, n, pret = self.piete[pf], self.net_cant.get(pf, 0.0), None
        if n and p.carte.buna and not p.inghetata:
            sens = -1 if n > 0 else 1
            niv, B, parte = p.niveluri(sens, 5000), self.bursa, JOS if n > 0 else SUS
            rest, bani = abs(n), 0.0
            for pr, q in niv:
                x = min(q if B is None else B.disponibil(pf, parte, round(pr / p.pas), q, t), rest)
                if B is not None and x > 0:
                    B._consuma(pf, parte, round(pr / p.pas), x, t)
                bani += x * pr
                rest -= x
                if rest <= 1e-12:
                    break
            pret = (bani + max(rest, 0.0) * niv[-1][0] * (1 + sens * alunecare_rest)) / abs(n)
        if pret is None and (p.marcaj or p.mijloc):
            pret = (p.marcaj or p.mijloc) * (1 + (-1 if n > 0 else 1 if n else 0) * (p.S or 20.0) * 1e-4)
        self.pret_inchidere[pf] = pret
        for (j, q), x in list(self.poz.items()):
            if q == pf and x.cant:
                self.umplere(j, pf, -1 if x.cant > 0 else 1, pret or x.mediu, abs(x.cant), t, cum, TAKER if n else 0.0, x.info)

    # ---------- repornire ----------
    def stare(self) -> dict:
        return {**{k: getattr(self, k) for k in self.PASTRATE}, "poz": [[*k, *x.lista()] for k, x in self.poz.items()]}

    PASTRATE = ("capital", "general", "nr", "nr_tranz", "intrat", "rulaj_tot", "vechi", "viata", "pornita_la", "bani_total", "maxim", "scadere_max", "ora_rea", "tranzactii", "inchideri", "castigatoare",
                "zi0", "pe_zi")

    @staticmethod
    def piete_tinute(d: dict) -> set:
        """Piețele pe care starea scrisă are poziții deschise."""
        return {v[1] for v in d["poz"] if Poz.din(v[2:]).cant}

    def reia(self, d: dict, _marcaje=None):
        """Ordinele nu se reiau: la oprirea procesului s-ar fi retras. Fiecare piață ținută trebuie să fie în `piete`: de cele scoase de bursă are grijă `Casa.reia`."""
        for k in self.PASTRATE:
            if k in d:
                setattr(self, k, d[k])
        self.poz = {(v[0], v[1]): Poz.din(v[2:]) for v in d["poz"]}
        self.net_cant = {}
        for (_j, pf), x in self.poz.items():
            if x.cant:
                self.net_cant[pf] = self.net_cant.get(pf, 0.0) + x.cant
        self.net_cant = {pf: n for pf, n in self.net_cant.items() if abs(n) * (self.piete[pf].marcaj or 1.0) > 1e-6}
        self.reface_marja()
        self.evalueaza()
