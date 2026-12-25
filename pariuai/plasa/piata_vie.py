"""Starea unei piețe în timp real: registrul, marcajul, finanțarea, prețul de reper (Binance sau marcajul) și cele trei mărimi ale regulii, calculate exact ca în studiu:

  S      mediana spreadului pe ultimele 24 h, câte o citire pe minut (până la 240 de citiri proprii rămâne valoarea din studiu);
  sigma  abaterea pe 1 minut a reperului: radical din media exponențială a pătratelor (înjumătățire 30 min, cel puțin 0,5 pb, după ~6 minute);
  baza   diferența obișnuită marcaj Kraken / Binance: media exponențială (înjumătățire 60 min) a mediilor pe minut; 0 dacă reperul e chiar marcajul."""
from __future__ import annotations

import math
from collections import deque

from .carte import Carte

A30, A60 = 0.5 ** (1 / 30), 0.5 ** (1 / 60)
S_MINIM, MINUTE_S, MINIM_S = 5.0, 1440, 240                  # sub 5 pb spread obișnuit nu se deschid poziții (ca în studiu)
NEPOTRIVIRE_PB = 300.0                                       # diferență obișnuită peste 3%: perechea Binance nu e același lucru


class Abatere:
    """Abaterea pe un minut a unui preț."""
    __slots__ = ("n", "d", "ref")

    def __init__(self):
        self.n = self.d = 0.0
        self.ref = None

    def minut(self, pret):
        if pret and self.ref:
            r = 1e4 * math.log(pret / self.ref)
            self.n, self.d = A30 * self.n + r * r, A30 * self.d + 1.0
        self.ref = pret or self.ref

    def sigma(self):
        return max(math.sqrt(self.n / self.d), 0.5) if self.d > 5 else None


class Piata:
    def __init__(self, simbol: str, sam: dict):
        self.simbol = simbol
        self.pas = float(sam["pas"])
        self.zecimale = int(sam.get("zecimale") or 0)
        self.lot = 10.0 ** -self.zecimale
        self.binance = sam.get("binance")                    # perechea de pe Binance Futures (None = nu are)
        self.scara = float(sam.get("scara") or 1.0)          # 1000PEPEUSDT = 1000 de PEPE
        self.S_studiu = float(sam.get("S") or 0.0)
        self.beta = float(sam.get("beta") if sam.get("beta") is not None else 1.0)
        self.adv = float(sam.get("adv_usd") or 0.0)
        self.carte = Carte(self.pas)
        self.marcaj = None
        self.t_marcaj = 0                                    # ora (corectată) a ultimului ticker
        self.finantare_ora = 0.0                             # rata relativă pe oră
        self.vol24 = 0.0
        self.suspendata = False
        self.pb = None                                       # ultimul preț Binance, adus la unitatea Kraken
        self.t_pb = 0
        self.cu_binance = False                              # reperul folosit acum: se pornește pe marcajul Kraken; Binance după ce a mers bine un minut
        self.afara = None                                    # motivul pentru care piața e lăsată pe dinafară acum (praguri de siguranță)
        self.spread = deque(maxlen=MINUTE_S)
        self.ab_binance, self.ab_marcaj = Abatere(), Abatere()
        self._bn = self._bd = 0.0                            # baza: sumele exponențiale
        self._obs_s, self._obs_n = 0.0, 0
        self.S, self.sigma, self.baza = self.S_studiu, None, None
        self.date_bune = False                               # hotărât de proces: registru întreg, fluxuri la zi, mărimi calculate
        self.motiv = "pornire"
        self.ms_fara_date = self.ms_total = 0
        self.t_bi_bun = 0                                    # de când merge Binance fără întrerupere
        self.nb, self.ritm = 0, None                         # tranzacțiile Binance din minutul curent și media lor pe minut (~10 minute)
        self.bune: deque = deque(maxlen=48)                  # cel mai bun preț la ora bursei, pentru verificarea începutului de val
        self.val = [None, 0]                                 # partea și ora ultimei tranzacții
        self.valuri = [0, 0, 0.0]                            # valuri, începute exact la cel mai bun preț, suma abaterilor (pb)
        self.tranz_seq = None
        self.ult_tranz = None                                # ora ultimei tranzacții văzute (pentru cele recuperate după o ruptură)
        self.resinc = 0
        self.t_resinc = 0

    def reper(self):
        return self.pb if self.cu_binance else self.marcaj

    def observa_baza(self):
        """La fiecare ticker Kraken: raportul marcaj / Binance de acum intră în media minutului, numai cât Binance merge (un preț rămas în urmă ar strica media)."""
        if self.t_bi_bun and self.pb and self.marcaj:
            self._obs_s += 1e4 * math.log(self.marcaj / self.pb)
            self._obs_n += 1

    def _pune_baza(self, b):
        """b = media minutului sau None (minut fără observații: greutățile scad, ca în studiu)."""
        self._bn = A60 * self._bn + (b if b is not None else 0.0)
        self._bd = A60 * self._bd + (1.0 if b is not None else 0.0)

    def baza_binance(self):
        return self._bn / self._bd if self._bd >= 2.0 ** -6 else None

    def calculeaza(self):
        if self.cu_binance:
            self.sigma, self.baza = self.ab_binance.sigma(), self.baza_binance()
        else:
            self.sigma, self.baza = self.ab_marcaj.sigma(), 0.0
        if len(self.spread) >= MINIM_S:
            v = sorted(self.spread)
            n = len(v)
            self.S = v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])
        else:
            self.S = self.S_studiu

    def minut(self):
        """La fiecare început de minut UTC."""
        c = self.carte
        if c.buna and self.date_bune:
            self.spread.append((c.ba - c.bb) / (c.ba + c.bb) * 2e4)
        if self.t_bi_bun:
            self.ritm = float(self.nb) if self.ritm is None else self.ritm + 0.1 * (self.nb - self.ritm)
        self.nb = 0
        self.ab_binance.minut(self.pb)
        self.ab_marcaj.minut(self.marcaj if self.t_marcaj else None)      # marcajul luat din registru la repornire nu intră în calcul
        if self.binance:
            self._pune_baza(self._obs_s / self._obs_n if self._obs_n else None)
        self._obs_s, self._obs_n = 0.0, 0
        self.calculeaza()

    def incalzeste(self, marcaj: dict, binance: dict | None):
        """Din lumânările publice de 1 minut {minut: închidere} dinainte de pornire: numai pentru sigma și baza."""
        self.ab_binance, self.ab_marcaj, self._bn, self._bd = Abatere(), Abatere(), 0.0, 0.0
        bi = {m: v / self.scara for m, v in (binance or {}).items()}
        for m in range(min([*marcaj, *bi], default=0), max([*marcaj, *bi], default=-1) + 1):
            k, b = marcaj.get(m), bi.get(m)
            self.ab_marcaj.minut(k)
            self.ab_binance.minut(b)
            if self.binance:
                self._pune_baza(1e4 * math.log(k / b) if k and b else None)
        self.calculeaza()

    def nepotrivita(self) -> bool:
        """Perechea Binance stă prea departe de marcajul Kraken: nu e același lucru, deci nu poate fi reper."""
        b = self.baza_binance()
        return b is not None and abs(b) >= NEPOTRIVIRE_PB

    def reper_nou(self, viu: bool, t: int, L: dict):
        """Reperul trece pe marcajul Kraken imediat ce Binance nu mai merge și revine pe Binance după ce a mers un minut fără întrerupere. Perechea trebuie să aibă și destule
        tranzacții (cel puțin 10 pe minut, în medie; se renunță sub 6): altfel ultimul ei preț e mai vechi decât marcajul, care vine în fiecare secundă.
        Întoarce True / False dacă trebuie schimbat pe Binance / pe marcaj, None dacă rămâne."""
        self.t_bi_bun = (self.t_bi_bun or t) if viu else 0
        if self.cu_binance:
            return False if not viu or self.nepotrivita() or (self.ritm or 0.0) < L["binance_ritm_min"] * 0.6 else None
        return True if viu and t - self.t_bi_bun >= L["binance_revine_ms"] and (self.ritm or 0.0) >= L["binance_ritm_min"] and self.ab_binance.sigma() is not None \
            and self.baza_binance() is not None and not self.nepotrivita() else None

    def siguranta(self, L: dict):
        """Pragurile de siguranță: cât timp piața e ieșită din comun nu se deschide nimic pe ea (numai închideri). Se uită la spreadul median din ultimele 30 de minute și la finanțare."""
        v = sorted(list(self.spread)[-30:])
        c = self.carte
        s = v[len(v) // 2] if v else (c.ba - c.bb) / (c.ba + c.bb) * 2e4 if c.buna else None
        prag = min(L["spread_max_pb"], max(L["spread_min_pb"], L["spread_ori_obisnuit"] * (self.S or 0.0)))
        if abs(self.finantare_ora) > L["finantare_max_ora"]:
            self.afara = f"finanțare {100 * self.finantare_ora:.2f}% pe oră".replace(".", ",")
        elif s is not None and s > prag:
            self.afara = f"spread {s:.0f} pb, peste pragul de {prag:.0f}"
        else:
            self.afara = None
        return self.afara
