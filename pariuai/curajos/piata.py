"""Piața vie, așa cum o vede un jucător: registrul întreg, marcajul, finanțarea, prețul Binance și fișa contractului. Jucătorii numai citesc.

Ce moștenește din `plasa.piata_vie.Piata` (aceleași formule ca în studiu): `S` spreadul obișnuit (pb), `sigma` abaterea pe un minut a reperului (pb), `baza` diferența obișnuită
marcaj / Binance (pb), `marcaj`, `finantare_ora` (fracție pe oră, + = plătește LONG), `vol24`, `pb` ultimul preț Binance adus la unitatea Kraken, `cu_binance`, `date_bune`, `motiv`, `afara`,
`carte.b` / `carte.a` {preț în pași: cantitate}, `carte.bb` / `carte.ba` cel mai bun preț în pași."""
from __future__ import annotations

import math
from collections import deque

from ..plasa.piata_vie import Piata

FARA_TABEL = [(0.0, 0.5, 0.25)]                              # contracte fără niciun tabel de marjă: socotim 2×, ca să nu ne păcălim
# Garanția în Europa, când lista bursei nu dă tabelul: 10% până la 250.000 USD pe contract, ca la clasa E; la monedele mici (nestudiate), clasa F, 20% până la 25.000 USD, iar peste, 2×
CLASA_E = [(0.0, 0.1, 0.05), (250000.0, 0.2, 0.1), (1000000.0, 0.3, 0.15), (3000000.0, 0.5, 0.25)]
CLASA_F = [(0.0, 0.2, 0.1), (25000.0, 0.5, 0.25)]


def _tabel(L) -> list:
    """[(prag USD, marja de deschidere, marja de întreținere)] din fișa bursei."""
    return [(float(x["numNonContractUnits"]), float(x["initialMargin"]), float(x["maintenanceMargin"])) for x in L or ()]


def stinsa(simbol: str, marcaj=None):
    """Un contract pe care bursa nu-l mai are: există numai cât se încheie, la ultimul marcaj știut, ce ținea contul pe el."""
    p = PiataVie(simbol, {"pas": 1.0})
    p.marcaj, p.suspendata = marcaj, True
    return p


class PiataVie(Piata):
    def __init__(self, simbol: str, sam: dict, fisa: dict | None = None):
        super().__init__(simbol, sam)
        self.clasa = sam.get("clasa") or "monede"            # monede, actiuni, marfuri, valute, indici
        self.studiata = bool(sam.get("studiata"))            # una din cele 68 din studiul plasei
        self.protectie_ms = 20                               # cât ține bursa pe loc un ordin care ia din registru („maker protection”)
        self.tabel_ue, self.tabel_general = CLASA_E if self.studiata else CLASA_F, FARA_TABEL
        if fisa:
            self.pune_fisa(fisa)
        self.ora_pret = deque(maxlen=61)                     # reperul la fiecare minut, ultima oră

    oaspete = False                                          # adăugată pe viu: fără plasă, brațe și creiere pe ea
    tacuta = False                                           # de două minute nu mai vine nimic de pe ea, nici preț, nici registru
    t_redeschisa = 0                                         # ora bursei la care s-a încheiat ultima suspendare
    marcaj_ult = None                                        # marcajul din ultimul ticker, crezut sau nu
    finantare_rea = False                                    # ultima rată primită nu era de crezut (s-a notat o dată)
    rata_de_aflat = False                                    # după o repornire, până la primul ticker: `finantare_ora` e ultima știută, nu cea de acum
    ult_tranz = None                                         # (ora bursei, numărul) ultimei tranzacții publice văzute
    ora_veche: list = []                                     # închiderile minutelor dinaintea pornirii, cel mult 60
    marcaj_ant = None                                        # marcajul crezut dinaintea celui de acum
    obs_minut = None                                         # media pe minutul încheiat a diferenței marcaj / Binance (pb)

    def incalzeste(self, marcaj: dict, binance: dict | None):
        """Și prețurile ultimei ore, ca după o pornire să se știe pe loc cât s-a mișcat piața."""
        self.ora_veche = [marcaj[m] for m in sorted(marcaj)[-60:] if marcaj[m]]
        super().incalzeste(marcaj, binance)

    def miscarea_ora(self) -> float | None:
        """Cu câte procente s-a mișcat în ultima oră; în prima oră după o pornire, lumânările de atunci țin locul minutelor care lipsesc. None = nu se știe."""
        L = [x for x in self.ora_pret if x]
        L = L if len(L) >= 55 else (self.ora_veche + L)[-61:]
        return 100 * (L[-1] / L[0] - 1) if len(L) >= 55 else None

    def minut(self):
        self.obs_minut = self._obs_s / self._obs_n if self._obs_n else None
        self.ora_pret.append(self.reper())
        super().minut()

    def pune_fisa(self, x: dict):
        """Din răspunsul public `instruments`: tabelele de marjă și fereastra de protecție."""
        self.protectie_ms = int(x.get("makerProtectionMillis") or 0)
        o = (x.get("marginSchedules") or {}).get("europa") or {}
        self.tabel_ue = _tabel(o.get("retail")) or (CLASA_E if self.studiata else CLASA_F)
        self.tabel_general = _tabel(x.get("marginLevels")) or FARA_TABEL

    @property
    def inghetata(self) -> bool:
        """Registrul pe care îl avem nu mai e cel de la bursă: piața e suspendată, abia s-a redeschis și încă nu s-a mișcat, sau a tăcut de tot. Pe el nu se cumpără și nu se vinde nimic; prețul care
        contează e marcajul."""
        return self.suspendata or self.tacuta or self.carte.ts < self.t_redeschisa

    # ---------- prețuri ----------
    @property
    def bid(self):
        return self.carte.bb * self.pas if self.carte.bb else None

    @property
    def ask(self):
        return self.carte.ba * self.pas if self.carte.ba else None

    @property
    def mijloc(self):
        c = self.carte
        return (c.bb + c.ba) * 0.5 * self.pas if c.buna else None

    @property
    def spread_pb(self):
        c = self.carte
        return (c.ba - c.bb) / (c.ba + c.bb) * 2e4 if c.buna else None

    @property
    def corect(self):
        """Prețul corect F: reperul (Binance sau marcajul) × exp(diferența obișnuită)."""
        r = self.reper()
        return r * math.exp((self.baza or 0.0) * 1e-4) if r else None

    def niveluri(self, sens: int, n: int = 10) -> list:
        """Primele n niveluri lovite de un ordin imediat (sens +1 cumpără din vânzări): [(preț USD, cantitate)]."""
        c, pas = self.carte, self.pas
        L = sorted(c.a.items())[:n] if sens > 0 else sorted(c.b.items(), reverse=True)[:n]
        return [(P * pas, q) for P, q in L]

    # ---------- marjă ----------
    def marja(self, usd: float, general: bool = False) -> tuple:
        """(marja de deschidere, marja de întreținere), ca fracții, pentru o poziție de atâția USD; toată poziția se socotește la treapta ei."""
        o = None
        for prag, im, mm in self.tabel_general if general else self.tabel_ue:
            if o is None or usd >= prag:
                o = (im, mm)
        return o
