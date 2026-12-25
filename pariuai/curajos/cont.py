"""Banii contului curajos: 10.000 USD virtuali pe viață, pozițiile fiecărui jucător, marja pe poziția netă a fiecărei piețe, lichidarea simulată, viețile și autopsia.

Netul = bani (−cumpărări + vânzări − comisioane − finanțare) + poziții × prețul de marcaj. Aceeași piață poate fi ținută de doi jucători în sensuri opuse: fiecare are poziția și banii lui,
dar bursa ar vedea o singură poziție, cea netă, deci marja se socotește pe ea. Ordinele care așteaptă blochează și ele marjă, ca la bursă: se ia partea cea mai încărcată."""
from __future__ import annotations

from collections import deque

from ..plasa.conturi import TAKER

JOS, SUS = "B", "S"
GOLIT_USD = 1000.0
UNIRE_MS = 2000                                              # umplerile aceluiași jucător, pe aceeași piață și parte, la cel mult 2 s una de alta sunt o singură tranzacție
CUM = {0: "trecut prin noi", 1: "la rând", 2: "piața a trecut peste noi", 4: "luat din registru", 5: "lichidare"}


class Poz:
    """Poziția și banii unui jucător pe o piață, în viața de acum."""
    __slots__ = ("cant", "mediu", "t", "com", "fin", "bani", "comision", "finantare", "rulaj", "n", "inchise", "castigate", "realizat", "t_fin", "info")

    def __init__(self):
        self.cant = self.mediu = self.t = self.com = self.fin = 0.0      # com, fin: comisionul și finanțarea poziției deschise acum
        self.bani = self.comision = self.finantare = self.rulaj = self.realizat = 0.0
        self.n = self.inchise = self.castigate = self.t_fin = 0
        self.info = None

    def lista(self):
        return [getattr(self, k) for k in self.__slots__]

    @classmethod
    def din(cls, L):
        x = cls()
        for k, v in zip(cls.__slots__, L):
            setattr(x, k, v)
        return x


class ContCurajos:
    def __init__(self, piete: dict, capital=10000.0, la_umplere=None, la_tranzactie=None):
        self.piete, self.capital = piete, float(capital)
        self.la_umplere, self.la_tranzactie = la_umplere, la_tranzactie
        self.general = False                                 # False: tabelul de marjă european (cel mult 10×); True: tabelul general al bursei (îndrăzneala 5)
        self.nr = 0                                          # numărul umplerii, unic, nu se reia niciodată
        self.nr_tranz = 0
        self.viata_noua(1, 0)
        self.zi0 = {"valoare": self.capital, "tranzactii": 0, "comision": 0.0, "finantare": 0.0, "intrat": 0.0}
        self.pe_zi: dict = {}                                # jucător -> [netul la începutul zilei, tranzacțiile zilei]

    def viata_noua(self, nr: int, t: int):
        self.viata, self.pornita_la = nr, int(t)
        self.poz: dict = {}                                  # (jucător, piață) -> Poz
        self.net_cant: dict = {}                             # piață -> cantitatea netă, toți jucătorii
        self.ord: dict = {}                                  # piață -> [cantitatea ordinelor de cumpărare, de vânzare]
        self.im: dict = {}                                   # piață -> marja de deschidere cerută acum
        self.im_total = 0.0
        self.bani_total = 0.0
        self.valoare = self.maxim = self.capital
        self.scadere_max = 0.0                               # fracție din maxim
        self.minute: deque = deque(maxlen=1500)              # (minutul epoch, valoarea, capitalul intrat până atunci)
        self.tranzactii = self.inchideri = self.castigatoare = 0
        self._ult: dict = {}                                 # (jucător, piață, sens, ce) -> tranzacția în curs de unire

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
    def finanteaza(self, x: Poz, pf, t):
        """Finanțarea curge proporțional cu timpul, la rata orară publicată; pozitivă = plătește cine e LONG."""
        p = self.piete[pf]
        if x.cant and x.t_fin and p.marcaj:
            f = x.cant * p.marcaj * p.finantare_ora * (t - x.t_fin) / 3600000.0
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
        self.finanteaza(x, pf, t)
        usd, com = pret * cant, pret * cant * rata
        x.bani -= sens * usd + com
        self.bani_total -= sens * usd + com
        x.comision += com
        x.rulaj += usd
        x.n += 1
        inch = min(cant, abs(x.cant)) if x.cant * sens < 0 else 0.0
        if cant - inch <= 1e-9 * cant:
            inch = cant if inch else 0.0
        net, vechi = None, x.cant
        if inch:
            p = min(inch / abs(vechi), 1.0)
            net = (x.mediu - pret) * sens * inch - com * inch / cant - x.com * p + x.fin * p
            x.realizat += net
            x.com -= x.com * p
            x.fin -= x.fin * p
        x.cant += sens * cant
        rest = cant - inch
        if rest > 1e-12:
            v = abs(vechi) if not inch else 0.0
            x.mediu = (x.mediu * v + pret * rest) / (v + rest)
            x.t = (x.t * v + t * rest) / (v + rest)
            x.com += com * rest / cant
            x.info = info or x.info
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
            self._uneste(x, jucator, pf, sens, "închide", pret, inch, net, t, cum, x.info)
        if rest > 1e-12:
            self._uneste(x, jucator, pf, sens, "deschide", pret, rest, None, t, cum, info)

    def _uneste(self, x, jucator, pf, sens, ce, pret, cant, net, t, cum, info):
        """Mai multe umpleri la rând ale aceluiași ordin sau val sunt o singură tranzacție pe ecran."""
        k, u = (jucator, pf, sens, ce), None
        u = self._ult.get(k)
        if u is None or t - u["t_ult"] > UNIRE_MS:
            self.nr_tranz += 1
            self.tranzactii += 1
            i = info or {}
            u = self._ult[k] = dict(nr=self.nr_tranz, viata=self.viata, t=int(t), t_ult=t, piata=pf, sens=sens, ce=ce, pret=pret, usd=0.0, cant=0.0, net=None, jucator=jucator, cum=cum,
                                    siguranta_pct=i.get("siguranta_pct"), levier=i.get("levier"), risc_pct=i.get("risc_pct"), orizont_s=i.get("orizont_s"), de_ce=i.get("de_ce") or "")
            z = self.pe_zi.setdefault(jucator, [0.0, 0])
            z[1] += 1
            if ce == "închide":
                self.inchideri += 1
                x.inchise += 1
        inainte = (u["net"] or 0.0) > 0
        u["pret"] = (u["pret"] * u["cant"] + pret * cant) / (u["cant"] + cant)
        u["cant"] += cant
        u["usd"] += pret * cant
        u["t_ult"] = t
        if net is not None:
            u["net"] = (u["net"] or 0.0) + net
            d = int(u["net"] > 0) - int(inainte)
            self.castigatoare += d
            x.castigate += d
        if self.la_tranzactie is not None:
            self.la_tranzactie(u)

    # ---------- valoarea ----------
    def net(self, k) -> float:
        x = self.poz[k]
        return x.bani + (x.cant * (self.piete[k[1]].marcaj or x.mediu) if x.cant else 0.0)

    def net_jucator(self, jucator) -> float:
        return sum(self.net(k) for k in self.poz if k[0] == jucator)

    def evalueaza(self) -> float:
        v = self.capital + self.bani_total
        for (j, pf), x in self.poz.items():
            if x.cant:
                v += x.cant * (self.piete[pf].marcaj or x.mediu)
        self.valoare = v
        if v > self.maxim:
            self.maxim = v
        if self.maxim > 0:
            self.scadere_max = max(self.scadere_max, 1 - v / self.maxim)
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

    # ---------- închiderea forțată (lichidare, golire, renaștere) ----------
    def inchide_tot(self, t, cum, alunecare_rest=0.01):
        """Închide pe loc fiecare poziție netă, mergând pe registrul de acum; ce nu are loc în registru iese la cel mai prost nivel văzut, minus 1%. Fiecare jucător își ia partea la prețul acela."""
        for pf in [pf for pf, n in self.net_cant.items() if n] + [pf for (j, pf), x in self.poz.items() if x.cant and not self.net_cant.get(pf)]:
            p, n = self.piete[pf], self.net_cant.get(pf, 0.0)
            pret = None
            if n and p.carte.buna:
                sens = -1 if n > 0 else 1
                niv = p.niveluri(sens, 5000)
                rest, bani = abs(n), 0.0
                for pr, q in niv:
                    x = min(q, rest)
                    bani += x * pr
                    rest -= x
                    if rest <= 1e-12:
                        break
                pret = (bani + max(rest, 0.0) * niv[-1][0] * (1 + sens * alunecare_rest)) / abs(n)
            pret = pret or p.marcaj or p.mijloc
            for (j, q), x in list(self.poz.items()):
                if q == pf and x.cant:
                    self.umplere(j, pf, -1 if x.cant > 0 else 1, pret or x.mediu, abs(x.cant), t, cum, TAKER if n else 0.0, x.info)
        self.evalueaza()

    # ---------- repornire ----------
    def stare(self) -> dict:
        return {"capital": self.capital, "general": self.general, "nr": self.nr, "nr_tranz": self.nr_tranz, "viata": self.viata, "pornita_la": self.pornita_la, "poz": [[*k, *x.lista()] for k, x in self.poz.items()],
                "bani_total": self.bani_total, "maxim": self.maxim, "scadere_max": self.scadere_max, "tranzactii": self.tranzactii, "inchideri": self.inchideri, "castigatoare": self.castigatoare,
                "zi0": self.zi0, "pe_zi": self.pe_zi, "minute": [list(m) for m in self.minute]}

    def reia(self, d: dict):
        """Ordinele nu se reiau: la oprirea procesului s-ar fi retras."""
        self.capital, self.general, self.nr, self.nr_tranz, self.viata, self.pornita_la = d["capital"], d["general"], d["nr"], d["nr_tranz"], d["viata"], d["pornita_la"]
        self.poz = {(v[0], v[1]): Poz.din(v[2:]) for v in d["poz"] if v[1] in self.piete}
        self.bani_total, self.maxim, self.scadere_max = d["bani_total"], d["maxim"], d["scadere_max"]
        self.tranzactii, self.inchideri, self.castigatoare, self.zi0 = d["tranzactii"], d["inchideri"], d["castigatoare"], d["zi0"]
        self.pe_zi = {k: list(v) for k, v in d["pe_zi"].items()}
        self.minute.extend(tuple(m) for m in d["minute"])
        self.net_cant = {}
        for (_j, pf), x in self.poz.items():
            if x.cant:
                self.net_cant[pf] = self.net_cant.get(pf, 0.0) + x.cant
        self.net_cant = {pf: n for pf, n in self.net_cant.items() if abs(n) * (self.piete[pf].marcaj or 1.0) > 1e-6}
        self.reface_marja()
        self.evalueaza()
