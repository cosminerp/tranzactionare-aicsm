"""Bursa simulată pentru proba live, câte una pe cont și piață. Nu trimite nimic nicăieri: ține în memorie ordinele pe care motorul le-ar fi pus.

Prudența:
  * un ordin (pus, mutat sau anulat) are efect abia după `latenta.ms` (250 ms, plus cât e fluxul în urmă peste 100 ms); până atunci rămâne valabil cel vechi;
  * numai post-only: dacă la sosire ar trece peste piață, bursa îl refuză;
  * umplere (fel 0) numai când o tranzacție publică trece STRICT prin prețul nostru, cel mult cantitatea tranzacționată;
  * la preț egal (fel 1) numai după ce tranzacțiile de la prețul acela au consumat toată cantitatea care stătea în față când a sosit ordinul nostru
    (anulările celor din față nu ne avansează);
  * dacă piața trece peste ordinul nostru fără tranzacții (fel 2: cel mai bun preț al părții opuse ajunge la noi), ordinul se socotește umplut tot: sunt umplerile proaste,
    pe care un ordin adevărat nu le-ar fi evitat (la fel ca în `bursa_simulata.py` din studiu).
Fără treaptă de cantitate și fără cantitatea din față, dă exact ce dă bursa simulată din studiu (vezi testul)."""
from __future__ import annotations

from .formator import JOS, SUS

INF = 1 << 62
TRECUT, EGAL, ATINS, IMEDIAT = 0, 1, 2, 4


class Latenta:
    """Cât durează până când un ordin are efect; aceeași pentru toate piețele, reînnoită de proces după întârzierea măsurată a fluxului."""
    __slots__ = ("baza", "ms")

    def __init__(self, ms: int = 250):
        self.baza = self.ms = int(ms)


class Bursa:
    __slots__ = ("M", "pf", "pas", "lot", "lat", "carte", "cont", "viu", "zb", "bid", "ask")

    def __init__(self, motor, piata, pas, latenta, cont=None, lot=0.0, carte=None):
        self.M, self.pf, self.pas, self.lat, self.cont, self.lot, self.carte = motor, piata, pas, latenta, cont, lot, carte
        self.viu = {JOS: None, SUS: None}                    # [preț în pași, rest, ora activării, inchide, cantitatea din față]
        self.zb = {JOS: [], SUS: []}                         # mesaje în zbor: [ora sosirii, ordin, umplut între timp]
        self.bid = self.ask = 0

    # ---------- motor -> bursă ----------
    def _trimite(self, A, t):
        for c in A:
            k = c["parte"]
            if self.lot and c["fel"] != "anuleaza":          # bursa primește numai multipli ai treptei de cantitate; motorul află cât a rămas din ordin
                x = self.M.P[self.pf]
                q = int(c["cant"] / self.lot + 1e-6) * self.lot
                if q <= 0:
                    x.zbor[k].pop()
                    x.cred[k] = None
                    continue
                c["cant"] = q
                P, _q, i = x.cred[k]
                x.cred[k] = (P, q, i)
            pleaca = t
            if self.cont is not None:
                self.cont.mesaj(t, c["fel"])
                if self.cont.poarta is not None:             # limita de mesaje a bursei: ce nu încape pleacă mai târziu
                    pleaca = self.cont.poarta.pleaca(t)
            self.zb[k].append([pleaca + self.lat.ms, c, 0.0])

    def ev(self, t, e):
        """Un eveniment pentru motor (dict cu 'fel', 'piata', 't'); ordinele cerute pleacă spre bursă."""
        A = self.M.la_eveniment(e)
        if A:
            self._trimite(A, t)

    def _umple(self, k, q, t, fel):
        o = self.viu[k]
        q = min(o[1], q)
        o[1] -= q
        pret, inch = o[0] * self.pas, o[3]
        if o[1] * pret <= 1e-6:
            self.viu[k] = None
        for y in self.zb[k]:
            y[2] += q
        if self.cont is not None:
            self.cont.umplere(self.pf, 1 if k == JOS else -1, pret, q, t, fel, inch)
        self.ev(t, dict(piata=self.pf, t=t, fel="umplere", parte=k, pret=pret, cant=q))

    # ---------- timpul ----------
    def pana_la(self, t):
        """Lasă mesajele în zbor să ajungă la bursă până la ora t inclusiv."""
        zb = self.zb
        while True:
            zj, zs = zb[JOS], zb[SUS]
            tj, ts = zj[0][0] if zj else INF, zs[0][0] if zs else INF
            if tj > t and ts > t:
                return
            k = JOS if tj <= ts else SUS
            ta, c, um = zb[k].pop(0)
            respins, pret = False, None
            if c["fel"] == "anuleaza":
                self.viu[k] = None
            else:
                P, rest = round(c["pret"] / self.pas), c["cant"] - um
                if (P >= self.ask if k == JOS else P <= self.bid) or rest <= 1e-12:
                    self.viu[k], respins = None, True
                    if self.cont is not None:
                        self.cont.respinse += 1
                else:
                    ca = self.carte
                    fata = 0.0 if ca is None else (ca.b if k == JOS else ca.a).get(P, 0.0)
                    self.viu[k] = [P, rest, ta, c["inchide"], fata]
                    pret = c["pret"]
            self.ev(ta, dict(piata=self.pf, t=ta, fel="confirmare", parte=k, pret=pret, respins=respins))

    # ---------- piața ----------
    def tranzactie(self, t, parte_grabita, P, cant):
        """parte_grabita: 'S' a lovit cumpărările, 'B' a lovit vânzările; prețul în pași. Întoarce cantitatea umplută la noi."""
        self.pana_la(t)
        k = JOS if parte_grabita == "S" else SUS
        o = self.viu[k]
        if not o or t <= o[2]:
            return
        if (o[0] > P) if k == JOS else (o[0] < P):
            self._umple(k, cant, t, TRECUT)
        elif o[0] == P:
            if cant <= o[4]:
                o[4] -= cant
            else:
                q, o[4] = cant - o[4], 0.0
                self._umple(k, q, t, EGAL)

    def cotatie(self, t, bid, ask, e):
        """bid, ask în pași (0 = lipsește); e = evenimentul gata făcut pentru motor, același la toate conturile."""
        self.pana_la(t)
        self.bid, self.ask = bid, ask if ask else INF
        if 0 < bid < ask:
            v = self.viu
            o = v[JOS]
            if o and t > o[2] and ask <= o[0]:
                self._umple(JOS, o[1], t, ATINS)
            o = v[SUS]
            if o and t > o[2] and bid >= o[0]:
                self._umple(SUS, o[1], t, ATINS)
        self.ev(t, e)

    def reper(self, t, e):
        self.pana_la(t)
        self.ev(t, e)

    def uita_ordinele(self):
        """Scoate tot ce era deschis sau în zbor (la ieșirea imediată și la oprire), și la bursă, și în evidența motorului."""
        x = self.M.P[self.pf]
        for k in (JOS, SUS):
            self.viu[k], x.cred[k] = None, None
            self.zb[k].clear()
            x.zbor[k].clear()


def cotatie_ev(piata, t, bid, ask, pas):
    """Evenimentul „cotatie” al motorului. Adâncimea nu contează în varianta înghețată (gol = 0), deci se dă constantă."""
    return dict(fel="cotatie", piata=piata, t=t, bid=bid * pas if bid > 0 else None, ask=ask * pas if ask > 0 else None,
                ad_bid=1.0, ad_ask=1.0, ad_med_bid=1.0, ad_med_ask=1.0)
