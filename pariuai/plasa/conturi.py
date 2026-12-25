"""Conturile virtuale ale probei:
  cont             CONTUL, cel care se vede și se judecă: R5 cu lățimea aleasă zilnic, toate limitele, ordine mutate rar (5/15 pb, pauză 15 s) și limita de mesaje a bursei respectată
                   prin construcție (vezi Poarta);
  des              umbră: aceleași alegeri și limite, dar cu ordine mutate des (1/3 pb, pauză 1 s) și fără limita de mesaje; un cont adevărat nu l-ar putea urma;
  k1, k2, k3.5     umbre: R1, R2, R3 din studiu, neschimbate, pe toate piețele, fără limite pe total; din ele se alege zilnic lățimea.

Contabilitatea: bani = −cumpărări + vânzări − comisioane − finanțare; netul = bani + poziție × prețul de marcaj. Poziția e una singură, cea din motor."""
from __future__ import annotations

from collections import deque

from .bursa import IMEDIAT, Bursa
from .formator import JOS, SUS, Formator

MAKER, TAKER, ALUNECARE = 2e-4, 5e-4, 1e-4                 # comision în așteptare, comision imediat, 1 pb alunecare la ieșirea imediată
UNITATI_MESAJ, UNITATI_LIMITA = 10, 500                    # Kraken Futures: 10 unități pe ordin pus, mutat sau anulat; 500 de unități la 10 secunde
PE_LOT = 9                                                 # un lot (batchorder) costă 9 + numărul de ordine din el
RAR = dict(tol_departare_pb=5.0, tol_apropiere_pb=15.0, pauza_apropiere_ms=15000)      # din studiu: de ~7 ori mai puține mesaje


class Poarta:
    """Limita de mesaje a bursei, respectată prin construcție: în orice 10 secunde pleacă mesaje de cel mult 500 de unități; ce nu încape așteaptă, deci ajunge mai târziu.
    Mesajele hotărâte în aceeași clipă (sau care așteaptă deja) pleacă în același lot, la prețul bursei: 9 + numărul lor."""
    __slots__ = ("limita", "fereastra", "q", "suma", "asteptari", "intarziere_max", "maxim", "loturi")

    def __init__(self, limita=UNITATI_LIMITA, fereastra_ms=10000):
        self.limita, self.fereastra = limita, fereastra_ms
        self.q: deque = deque()                              # [ora plecării, unități]
        self.suma = self.asteptari = self.intarziere_max = self.maxim = self.loturi = 0

    def pleaca(self, t) -> int:
        """Ora la care poate pleca un mesaj hotărât la ora t."""
        q = self.q
        ts, cost = (q[-1][0], 1) if q and q[-1][0] >= t else (t, PE_LOT + 1)
        while True:
            while q and q[0][0] <= ts - self.fereastra:
                self.suma -= q.popleft()[1]
            if self.suma + cost <= self.limita:
                break
            ts, cost = q[0][0] + self.fereastra, PE_LOT + 1  # așteaptă să iasă din fereastră cel mai vechi lot
        if cost == 1:
            q[-1][1] += 1
        else:
            q.append([ts, cost])
            self.loturi += 1
        self.suma += cost
        self.maxim = max(self.maxim, self.suma)
        if ts > t:
            self.asteptari += 1
            self.intarziere_max = max(self.intarziere_max, ts - t)
        return ts


class Stoc:
    """Contabilitatea unei piețe într-un cont."""
    __slots__ = ("bani", "comision", "finantare", "rulaj", "n", "net_zi0", "com_zi0", "fin_zi0", "rul_zi0", "n_zi0", "t_fin", "murdar")

    def __init__(self):
        self.bani = self.comision = self.finantare = self.rulaj = 0.0
        self.n = 0
        self.net_zi0 = self.com_zi0 = self.fin_zi0 = self.rul_zi0 = 0.0
        self.n_zi0 = 0
        self.t_fin = 0
        self.murdar = False

    CAMPURI = ("bani", "comision", "finantare", "rulaj", "n", "net_zi0", "com_zi0", "fin_zi0", "rul_zi0", "n_zi0", "t_fin")


class Cont:
    def __init__(self, nume, piete: dict, latenta, param=None, cota=None, k=None, la_umplere=None, poarta=None):
        """piete: {simbol: Piata vie}. k: lățimea fixă a umbrei; None = lățimea se alege pe fiecare piață (`alege`). poarta: limita de mesaje, numai la cont."""
        self.poarta = poarta
        self.nume, self.piete, self.k_fix = nume, piete, k
        self.motor = Formator({pf: p.pas for pf, p in piete.items()}, param, cota if cota is not None else {})
        self.bursa = {pf: Bursa(self.motor, pf, p.pas, latenta, self, p.lot, p.carte) for pf, p in piete.items()}
        self.stoc = {pf: Stoc() for pf in piete}
        self.activ = {pf: k is not None for pf in piete}     # activ = are voie să deschidă poziții azi
        if k is not None:
            self.motor.k_piata = {pf: k for pf in piete}
        else:
            self.motor.k_piata = {pf: None for pf in piete}
        self.la_umplere = la_umplere
        self.nr = 0                                          # numărul de ordine al umplerii, unic pe cont, păstrat la repornire
        self.oprit = None                                    # {"t", "motiv"} după oprirea automată; nu se mai șterge singur
        self.respinse = 0
        self.fel_mesaje = {"pune": 0, "muta": 0, "anuleaza": 0}
        self._f10, self._n10, self._lot250, self._unit_lot10 = -1, 0, -1, 0
        self.ora = {"mesaje": 0, "max_10s": 0, "ferestre": 0, "peste": 0, "lot_max_10s": 0, "lot_peste": 0}
        self.zi_mesaje = 0

    # ---------- mesaje ----------
    def mesaj(self, t, fel):
        """Numără mesajele pe ferestre fixe de 10 s, în două feluri: fiecare ordin separat (10 unități) și strânse în loturi la 250 ms (9 + n unități)."""
        f = t // 10000
        if f != self._f10:
            self._inchide_fereastra()
            self._f10 = f
        q = t // 250
        if q != self._lot250:
            self._unit_lot10 += PE_LOT
            self._lot250 = q
        self._unit_lot10 += 1
        self._n10 += 1
        self.fel_mesaje[fel] += 1
        self.ora["mesaje"] += 1
        self.zi_mesaje += 1

    def _inchide_fereastra(self):
        if self._n10:
            o, u = self.ora, self._n10 * UNITATI_MESAJ
            o["ferestre"] += 1
            o["max_10s"] = max(o["max_10s"], u)
            o["peste"] += u > UNITATI_LIMITA
            o["lot_max_10s"] = max(o["lot_max_10s"], self._unit_lot10)
            o["lot_peste"] += self._unit_lot10 > UNITATI_LIMITA
        self._n10 = self._unit_lot10 = 0

    def ia_ora(self) -> dict:
        self._inchide_fereastra()
        o, self.ora = self.ora, dict.fromkeys(self.ora, 0)
        return o

    # ---------- bani ----------
    def poz(self, pf) -> float:
        return self.motor.P[pf].poz

    def finanteaza(self, pf, t):
        """Finanțarea curge proporțional cu timpul, la rata orară publicată de Kraken; pozitivă = plătește cine a cumpărat."""
        s, x, p = self.stoc[pf], self.motor.P[pf], self.piete[pf]
        if x.poz and s.t_fin and p.marcaj:
            f = x.poz * p.marcaj * p.finantare_ora * (t - s.t_fin) / 3600000.0
            if f:
                s.bani -= f
                s.finantare -= f
                s.murdar = True
        s.t_fin = t

    def umplere(self, pf, sens, pret, cant, t, fel, inchide, comision=MAKER):
        """Chemată de bursă ÎNAINTE ca motorul să afle de umplere."""
        self.finanteaza(pf, t)
        s, x = self.stoc[pf], self.motor.P[pf]
        usd = pret * cant
        com = usd * comision
        s.bani -= sens * usd + com
        s.comision += com
        s.rulaj += usd
        s.n += 1
        s.murdar = True
        self.nr += 1
        if self.la_umplere is not None:
            self.la_umplere(self, pf, sens, pret, cant, t, fel, inchide, com, x.poz + sens * cant)

    def net(self, pf) -> float:
        x = self.motor.P[pf]
        return self.stoc[pf].bani + (x.poz * (self.piete[pf].marcaj or 0.0) if x.poz else 0.0)

    def net_total(self) -> float:
        return sum(self.net(pf) for pf in self.stoc)

    def net_azi(self, pf) -> float:
        return self.net(pf) - self.stoc[pf].net_zi0

    def umpleri_azi(self, pf=None) -> int:
        return sum(s.n - s.n_zi0 for q, s in self.stoc.items() if pf is None or q == pf)

    # ---------- ieșirea imediată (poziție mai veche de 24 h sau oprire) ----------
    def iese_imediat(self, pf, t) -> bool:
        x, p, b = self.motor.P[pf], self.piete[pf], self.bursa[pf]
        cant = -x.poz
        if not cant or not p.carte.buna:
            return False
        sens = 1 if cant > 0 else -1
        pret = p.carte.pret_imediat(sens, abs(cant))
        if not pret:
            return False
        pret *= 1 + sens * ALUNECARE
        b.uita_ordinele()
        self.umplere(pf, sens, pret, abs(cant), t, IMEDIAT, True, TAKER)
        A = self.motor.la_eveniment(dict(piata=pf, t=t, fel="umplere", parte=JOS if sens > 0 else SUS, pret=pret, cant=abs(cant)))
        x.poz = 0.0 if abs(x.poz) * pret < 1e-6 else x.poz
        b._trimite(A, t)
        return True

    def opreste(self, t, motiv):
        """Oprirea automată: nu mai deschide nimic, scoate ordinele și închide imediat tot ce are. Rămâne oprit."""
        self.oprit = {"t": int(t), "motiv": motiv}
        self.motor.deschide = False
        for pf in self.piete:
            self.motor.k_piata[pf] = None
            self.activ[pf] = False
            self.bursa[pf].uita_ordinele()
            self.iese_imediat(pf, t)

    def alege(self, alegere: dict):
        """alegere: {piață: k sau None}; None = numai închideri."""
        if self.oprit:
            return
        for pf in self.piete:
            k = alegere.get(pf)
            self.motor.k_piata[pf] = k
            self.activ[pf] = k is not None

    def ordine_deschise(self) -> dict:
        """Câte ordine stau acum la bursă și suma celor de intrare, pe părți, în USD la prețul de marcaj (așa le socotește și plafonul motorului)."""
        n, usd = 0, {JOS: 0.0, SUS: 0.0}
        for pf, b in self.bursa.items():
            for k in (JOS, SUS):
                o = b.viu[k]
                if o:
                    n += 1
                    if not o[3]:
                        usd[k] += o[1] * (self.piete[pf].marcaj or o[0] * b.pas)
        return {"n": n, "cumparare_usd": round(usd[JOS], 2), "vanzare_usd": round(usd[SUS], 2)}
