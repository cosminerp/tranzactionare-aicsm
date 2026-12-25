"""Piața vie, așa cum o vede un jucător: registrul întreg, marcajul, finanțarea, prețul Binance și fișa contractului. Jucătorii numai citesc.

Ce moștenește din `plasa.piata_vie.Piata` (aceleași formule ca în studiu): `S` spreadul obișnuit (pb), `sigma` abaterea pe un minut a reperului (pb), `baza` diferența obișnuită
marcaj / Binance (pb), `marcaj`, `finantare_ora` (fracție pe oră, + = plătește LONG), `vol24`, `pb` ultimul preț Binance adus la unitatea Kraken, `cu_binance`, `date_bune`, `motiv`, `afara`,
`carte.b` / `carte.a` {preț în pași: cantitate}, `carte.bb` / `carte.ba` cel mai bun preț în pași."""
from __future__ import annotations

import math
from collections import deque

from ..plasa.piata_vie import Piata

FARA_TABEL = [(0.0, 0.5, 0.25)]                              # contracte fără tabel de marjă european: socotim 2×, ca să nu ne păcălim


def _tabel(L) -> list:
    """[(prag USD, marja de deschidere, marja de întreținere)] din fișa bursei."""
    return [(float(x["numNonContractUnits"]), float(x["initialMargin"]), float(x["maintenanceMargin"])) for x in L or ()]


class PiataVie(Piata):
    def __init__(self, simbol: str, sam: dict, fisa: dict | None = None):
        super().__init__(simbol, sam)
        self.clasa = sam.get("clasa") or "monede"            # monede, actiuni, marfuri, valute, indici
        self.studiata = bool(sam.get("studiata"))            # una din cele 68 din studiul plasei
        self.protectie_ms = 20                               # cât ține bursa pe loc un ordin care ia din registru („maker protection”)
        self.tabel_ue, self.tabel_general = FARA_TABEL, FARA_TABEL
        if fisa:
            self.pune_fisa(fisa)
        self.ora_pret = deque(maxlen=61)                     # reperul la fiecare minut, ultima oră

    oaspete = False                                          # adăugată pe viu: fără plasă, brațe și creiere pe ea
    marcaj_ult = None                                        # marcajul din ultimul ticker, crezut sau nu
    finantare_rea = False                                    # ultima rată primită nu era de crezut (s-a notat o dată)
    ult_tranz = None                                         # (ora bursei, numărul) ultimei tranzacții publice văzute
    marcaj_ant = None                                        # marcajul crezut dinaintea celui de acum
    obs_minut = None                                         # media pe minutul încheiat a diferenței marcaj / Binance (pb)

    def minut(self):
        self.obs_minut = self._obs_s / self._obs_n if self._obs_n else None
        self.ora_pret.append(self.reper())
        super().minut()

    def pune_fisa(self, x: dict):
        """Din răspunsul public `instruments`: tabelele de marjă și fereastra de protecție."""
        self.protectie_ms = int(x.get("makerProtectionMillis") or 0)
        o = (x.get("marginSchedules") or {}).get("europa") or {}
        self.tabel_ue = _tabel(o.get("retail")) or FARA_TABEL
        self.tabel_general = _tabel(x.get("marginLevels")) or FARA_TABEL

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
