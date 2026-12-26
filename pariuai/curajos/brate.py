"""Umbrele contului curajos: conturi pe hârtie, fără limită de mesaje și fără marjă, din care se învață.
  * brațele: șase conturi cu lățime fixă, k din {1; 1,5; 2; 2,5; 3,5; 5}, pe toate piețele, ordine de 1.000 USD mutate des (ca în studiu), fără limite pe total; din ele se alege zilnic
    lățimea Bătrânului și din ele învață creierele („hrana”, un fișier pe oră);
  * Bătrânul: regula R5, pe fiecare piață lățimea cu cel mai bun scor pe 14 zile; aceeași mărime și aceleași plafoane ca plasa mare la treapta 3;
  * câte un cont pentru fiecare creier viu, cu exact regulile Bătrânului, dar cu lățimile lui, alese în fiecare minut;
  * conturile cu suprascriere (`FormatorMare.supra`): singurele care au și limita de mesaje, și garanția bursei, fiindcă tocmai ele hotărăsc câte ordine pot sta."""
from __future__ import annotations

import json
from pathlib import Path

from ..plasa.bursa import ATINS, INF, Bursa
from ..plasa.conturi import RAR, Cont
from ..plasa.formator import JOS, SUS, scor
from .cont import Garantia
from .plasa_mare import FormatorMare
from .poarta import acum

BRATE = (1.0, 1.5, 2.0, 2.5, 3.5, 5.0)
K_BATRAN = (1.0, 2.0, 3.5)                                   # lățimile dintre care alege R5
Q_BRAT = 1000.0                                              # din umpleri la 1.000 USD se pot socoti și cele la ordine mai mici; invers nu


class BursaUmbra(Bursa):
    """Ca `plasa.bursa.Bursa` (înghețată cu proba ei), cu două reguli mai aspre, aceleași ca la cont: când piața trece peste ordinul nostru fără tranzacții ne umple numai cantitatea care chiar a
    ajuns acolo, nu tot ordinul (la 1.000 USD contează); un ordin care ajunge cât registrul se reface e refuzat, fiindcă nu se știe câți stau în față."""
    __slots__ = ("anulata", "luat", "rupta")

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.luat: dict = {}                                 # preț -> cât am luat deja de la nivelul acela, cât stă piața trecută peste noi
        self.rupta = False                                   # legătura e ruptă: mesajele așteaptă, ordinele rămân la bursă (ca la cont)
        self.anulata = None                                  # după un minut de tăcere: (ora la care bursa ne-a anulat singură ordinele, până la ce oră s-a pierdut tot ce am trimis), tot ca la cont

    def _umple(self, k, q, t, fel):
        intra = getattr(self.M, "supra", 1) > 1 and self.M.P[self.pf].poz * (1 if k == JOS else -1) >= 0
        super()._umple(k, q, t, fel)
        if intra:
            self.cont.strange(t)

    def _trimite(self, A, t):
        """Cu limită de mesaje: ca la cont (`ordine.BursaCont._pleaca`), un mesaj nou ia locul celui care stă încă la rând pentru același ordin."""
        g = self.cont.poarta
        if g is None:
            return super()._trimite(A, t)
        for c in A:
            L = self.zb[c["parte"]]
            la_rand = [y for y in L if y[1]["pleaca"] > t]
            self.cont.poarta, n = None if la_rand else g, len(L)
            super()._trimite([c], t)
            self.cont.poarta = g
            if len(L) > n:                                   # altfel era sub treapta de cantitate
                if la_rand:
                    L[-1][0] = la_rand[-1][1]["pleaca"] + self.lat.ms
                c["pleaca"] = L[-1][0] - self.lat.ms
                L[-1][0] = max(L[-1][0], L[-2][0] if n else 0)
                for y in la_rand:
                    y[1] = self._anulare(c["parte"], c["pleaca"])

    def _anulare(self, k, pleaca):
        return dict(piata=self.pf, parte=k, fel="anuleaza", pret=None, cant=0.0, inchide=False, pleaca=pleaca)

    def la_rand(self, k, t) -> bool:
        """Stă la rând, la limita de mesaje, o anulare pe partea k?"""
        L = self.zb[k]
        return bool(L) and L[-1][1]["fel"] == "anuleaza" and L[-1][1]["pleaca"] > t

    def retrage(self, t, k, pe_loc, nou):
        """Ordinul de pe partea k se anulează acum sau, dacă nu mai încape, când îi vine rândul; ce s-a hotărât înainte și nu a plecat încă nu mai are rost (ca `ordine.BursaCont.retrage`)."""
        L = self.zb[k]
        la_rand = [y for y in L if y[1]["pleaca"] > t]
        ora = t if pe_loc else la_rand[-1][1]["pleaca"] if la_rand else self.cont.poarta.pleaca(t)
        if nou:
            la_rand.append([0, None, 0.0])
            L.append(la_rand[-1])
            self.cont.mesaj(t, "anuleaza")
        sosit = max((y[0] for y in L if y not in la_rand), default=0)
        for y in la_rand:
            y[0], y[1] = max(ora + self.lat.ms, sosit), self._anulare(k, ora)

    def intrerupator(self, ora, t):
        self.anulata = (self.anulata[0] if self.anulata else ora, t)

    def intoarce(self, t, tranz, bid, ask, e):
        """`bid`, `ask`: registrul de acum, din care piața lovește ce a rămas la bursă; `e`: ce vede motorul (fără preț, cât datele pieței nu sunt încă bune)."""
        for cumparare, P, *x in tranz:
            self.tranzactie(t, JOS if cumparare else SUS, P, *x)
        if self.anulata is not None:
            self._stinge(t)
        self.cotatie(t, bid, ask, e)
        self.rupta = False
        for L in self.zb.values():
            for y in L:
                y[0] = max(y[0], t)
        self.pana_la(t)

    def _stinge(self, t):
        """Ordinele nu mai sunt la bursă; motorul primește un răspuns pentru fiecare mesaj pierdut sau, dacă nu avea niciunul pe drum, unul pentru ordinul lui."""
        pana, self.anulata, n = self.anulata[1], None, {}
        for k, L in self.zb.items():
            n[k] = sum(y[0] <= pana for y in L)
            del L[:n[k]]
            if self.viu[k] is not None:
                self.viu[k] = None
                n[k] = n[k] or int(not L)
        for k, x in n.items():
            for _ in range(x):
                self.ev(t, dict(piata=self.pf, t=t, fel="confirmare", parte=k, pret=None, respins=True))

    def tranzactie(self, t, parte_grabita, P, cant, ora=None):
        if self.anulata is None or ora is not None and ora <= self.anulata[0]:
            super().tranzactie(t, parte_grabita, P, cant)

    def pana_la(self, t):
        if self.rupta:
            return
        if self.carte.ok:
            return super().pana_la(t)
        while True:
            k = min((JOS, SUS), key=lambda k: self.zb[k][0][0] if self.zb[k] else INF)
            if not self.zb[k] or self.zb[k][0][0] > t:
                return
            ta, c, _umplut = self.zb[k].pop(0)
            respins = c["fel"] != "anuleaza"
            self.viu[k] = None
            self.cont.respinse += respins
            self.ev(ta, dict(piata=self.pf, t=ta, fel="confirmare", parte=k, pret=None, respins=respins))

    def cotatie(self, t, bid, ask, e):
        self.pana_la(t)
        self.bid, self.ask = bid, ask if ask else INF
        if 0 < bid < ask and self.anulata is None:
            v, trecut = self.viu, False
            for k, reg in ((JOS, self.carte.a), (SUS, self.carte.b)):
                o = v[k]
                if o and t > o[2] and (ask <= o[0] if k == JOS else bid >= o[0]):
                    trecut, q = True, 0.0
                    for P in sorted((P for P in reg if (P <= o[0] if k == JOS else P >= o[0])), reverse=k == SUS):
                        x = min(max(reg[P] - self.luat.get(P, 0.0), 0.0), o[1] - q)
                        if x > 0:
                            self.luat[P] = self.luat.get(P, 0.0) + x
                            q += x
                    if q > 1e-12:
                        self._umple(k, q, t, ATINS)
            if not trecut and self.luat:
                self.luat.clear()
        self.ev(t, e)


class Umbra(Cont):
    """Un cont pe hârtie cu motorul extins (lățimi pe parte, locuri date după o ordine)."""

    def __init__(self, id_, nume, piete, latenta, cota, q_usd=Q_BRAT, plafon_piata=3 * Q_BRAT, plafon_parte=None, k=None, des=False, la_umplere=None):
        par = {**({} if des else RAR), "Q": float(q_usd), "plafon": float(plafon_piata), "plafon_net_usd": None, "plafon_parte_usd": None}
        super().__init__(id_, piete, latenta, par, cota, k, la_umplere)
        m = FormatorMare({pf: p.pas for pf, p in piete.items()}, par, cota)
        m.k_piata = self.motor.k_piata
        self.motor = m
        self.bursa = {pf: BursaUmbra(m, pf, p.pas, latenta, self, p.lot, p.carte) for pf, p in piete.items()}
        self.titlu, self.plafon_parte = nume, plafon_parte
        self.ordinea = {JOS: [], SUS: []}
        self.pornit_la = None                                # ms: de când măsoară
        self.garantie_usd = self.poarta_imediat = None       # numai la suprascriere: câtă garanție au voie să ceară pozițiile și ordinele lui (None = fără limită) și partea de mesaje a ordinelor imediate

    def condu(self, k_jos: dict, k_sus: dict, ordinea: dict, q_jos=None, q_sus=None):
        self.motor.k_parte = {JOS: k_jos, SUS: k_sus}
        self.motor.q_parte = {JOS: q_jos or {}, SUS: q_sus or {}}
        self.ordinea = ordinea

    def aloca(self):
        if self.plafon_parte is not None:
            self.motor.aloca(self.plafon_parte, self.ordinea, garantie=self.garantia())

    def garantia(self) -> Garantia | None:
        if self.garantie_usd is None:
            return None
        G = Garantia(self.garantie_usd, lambda pf, usd: self.piete[pf].marja(usd)[0])
        for pf, x in self.motor.ocupate.items():
            if x.poz:                                        # ordinul de ieșire nu cere nimic în plus
                G.pune(pf, x.poz * (self.motor.F(x) or 0.0))
        return G

    def strange(self, t):
        """Ca `PlasaMare.strange`: după o intrare și la fiecare secundă, ordinele care nu mai au loc se retrag pe loc, într-un lot."""
        self.aloca()
        M, plin = [], not all(self.motor.alocat.values())
        for pf, a in self.motor.strange(t):
            if a["fel"] == "anuleaza":
                M.append((pf, a["parte"]))
            else:
                self.bursa[pf]._trimite([a], t)
        noi = len(M)
        if plin and self.poarta is not None:
            M += [(pf, k) for pf, b in self.bursa.items() for k in (JOS, SUS) if b.zb[k] and (pf, k) not in M and b.la_rand(k, t)]
        n = acum(t, len(M), self.poarta, self.poarta_imediat if plin else None)
        for i, (pf, k) in enumerate(M[:max(n, noi)]):
            self.bursa[pf].retrage(t, k, i < n, i < noi)

    # ---------- timpul ----------
    def minut(self, t):
        """Finanțarea curge, iar o poziție mai veche de 24 de ore se închide imediat (regula R5)."""
        self.pornit_la = self.pornit_la or int(t)
        for pf, x in list(self.motor.ocupate.items()):
            if x.poz:
                self.finanteaza(pf, t)
                if self.piete[pf].date_bune and self.motor.iese_imediat(pf, t):
                    self.iese_imediat(pf, t)

    def incheie_ziua(self, t) -> list:
        """Rândurile zilei: (piața, net, umpleri, rulaj, comision, finanțare), numai unde s-a întâmplat ceva; începutul zilei următoare e acum."""
        R = []
        for pf, s in self.stoc.items():
            if not (s.n or self.poz(pf)):
                continue
            self.finanteaza(pf, t)
            n = self.net(pf)
            if s.n != s.n_zi0 or self.poz(pf) or n != s.net_zi0:
                R.append((pf, n - s.net_zi0, s.n - s.n_zi0, s.rulaj - s.rul_zi0, s.comision - s.com_zi0, s.finantare - s.fin_zi0))
            s.net_zi0, s.com_zi0, s.fin_zi0, s.rul_zi0, s.n_zi0, s.murdar = n, s.comision, s.finantare, s.rulaj, s.n, True
        return R

    def net_acum(self) -> float:
        return sum(self.net(pf) for pf, s in self.stoc.items() if s.n)

    # ---------- repornire ----------
    def randuri_murdare(self) -> list:
        """Rândurile de stoc schimbate de la scrierea trecută: (cont, piață, poziție, vechime, bani)."""
        R = []
        for pf, s in self.stoc.items():
            if s.murdar:
                x = self.motor.P[pf]
                R.append((self.nume, pf, x.poz, float(x.t_poz), json.dumps([getattr(s, k) for k in s.CAMPURI])))
                s.murdar = False
        return R

    def pune_stoc(self, pf, poz, t_poz, campuri, marcaj=None):
        """Reia o piață de unde a rămas; ordinele nu se reiau. O poziție pe o piață care nu mai există se uită, cu banii ei cu tot (umbra e o măsurătoare, nu un cont)."""
        if pf not in self.stoc:
            return
        x = self.motor.P[pf]
        x.poz, x.t_poz = poz, t_poz
        if poz:
            self.motor.ocupate[pf] = x
        for k, v in zip(self.stoc[pf].CAMPURI, campuri):
            setattr(self.stoc[pf], k, v)


def seminte() -> dict:
    """Ce știam despre brațe înainte de prima pornire (vezi `seminte_brate.json`)."""
    return json.loads(Path(__file__).with_name("seminte_brate.json").read_text(encoding="utf-8"))


def alege_batranul(trecut: dict) -> dict:
    """trecut: {piață: {k: {ziua: (câștig, umpleri)}}}, numai zile încheiate. Întoarce {piață: (k, scor)} unde scorul pe ultimele 14 zile e pe plus: regula R5."""
    o = {}
    for pf, u in trecut.items():
        s = {}
        for k in K_BATRAN:
            z14 = [u[k][z] for z in sorted(u.get(k) or ())[-14:]]
            s[k] = scor([x[0] for x in z14], [x[1] for x in z14])
        if s:
            k = max(s, key=lambda a: s[a])
            if s[k] > 0:
                o[pf] = (k, s[k])
    return o
