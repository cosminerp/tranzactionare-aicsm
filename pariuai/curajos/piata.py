"""Piața vie, așa cum o vede un jucător: registrul întreg, tranzacțiile, marcajul, finanțarea, Binance și fișa contractului. Jucătorii numai citesc.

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
        self.tranzactii = deque(maxlen=1500)                 # (t_ms, sens al celui grăbit ±1, preț în pași, cantitate, usd, lichidare 0/1)
        self.tranz_binance = deque(maxlen=1500)              # (t_ms, sens al celui grăbit ±1, preț în unitatea Kraken, usd)
        self.ist_binance = deque(maxlen=1500)                # (t_ms, preț Binance în unitatea Kraken), la fiecare schimbare
        self.ist_carte = deque(maxlen=1500)                  # (t_ms, cel mai bun bid, cel mai bun ask) în USD, la fiecare schimbare

    obs_minut = None                                         # media pe minutul încheiat a diferenței marcaj / Binance (pb)

    def minut(self):
        self.obs_minut = self._obs_s / self._obs_n if self._obs_n else None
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

    # ---------- lichiditate ----------
    def niveluri(self, sens: int, n: int = 10) -> list:
        """Primele n niveluri lovite de un ordin imediat (sens +1 cumpără din vânzări): [(preț USD, cantitate)]."""
        c, pas = self.carte, self.pas
        L = sorted(c.a.items())[:n] if sens > 0 else sorted(c.b.items(), reverse=True)[:n]
        return [(P * pas, q) for P, q in L]

    def adancime_usd(self, sens: int, pana_la_pb: float) -> float:
        """Câți USD se pot lua imediat fără să trecem de `pana_la_pb` peste cel mai bun preț."""
        c, pas = self.carte, self.pas
        if not c.buna:
            return 0.0
        if sens > 0:
            lim = c.ba * (1 + pana_la_pb * 1e-4)
            return sum(P * q for P, q in c.a.items() if P <= lim) * pas
        lim = c.bb * (1 - pana_la_pb * 1e-4)
        return sum(P * q for P, q in c.b.items() if P >= lim) * pas

    def pret_pentru(self, sens: int, usd: float):
        """(prețul mediu, câți USD se găsesc) pentru un ordin imediat de `usd`, pe registrul de acum."""
        rest, bani, cant = usd, 0.0, 0.0
        for pret, q in self.niveluri(sens, 1000):
            x = min(rest / pret, q)
            cant += x
            bani += x * pret
            rest -= x * pret
            if rest <= 1e-9:
                break
        return (bani / cant if cant else None), usd - max(rest, 0.0)

    # ---------- marjă ----------
    def marja(self, usd: float, general: bool = False) -> tuple:
        """(marja de deschidere, marja de întreținere), ca fracții, pentru o poziție de atâția USD; toată poziția se socotește la treapta ei."""
        o = None
        for prag, im, mm in self.tabel_general if general else self.tabel_ue:
            if o is None or usd >= prag:
                o = (im, mm)
        return o
