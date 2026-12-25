"""Rețeta straturilor, pusă la plasa mare: cât se ține o poziție după ce ordinul s-a umplut și, când conduce un creier, de ce parte și cât de adânc stau ordinele. Regula vine din studiul ARENA
(`straturi/hotarare/`); aici numai se aplică, pe părerea scrisă de procesul straturilor în fiecare minut (`date/straturi/parere.npz`: mișcarea așteptată a fiecărei piețe, în pb).

  * părerea e de partea poziției: ordinul de ieșire se retrage, poziția așteaptă;
  * altfel ordinul de ieșire stă la cel puțin 3 jumătăți din spreadul obișnuit de prețul corect și se strânge în două ore până la ieșirea de azi;
  * o poziție a cărei ieșire a fost schimbată așa se închide imediat la 24 de ore de la prima umplere, chiar dacă a fost completată pe drum;
  * partea (numai la un creier): la câștigul așteptat al fiecărei lățimi se adaugă jumătate din părere, cu plus dacă e de partea ordinului, cu minus dacă e împotrivă.
Fără părere (fișierul lipsește sau e mai vechi de trei minute, ori piața nu are date) nimic nu se schimbă: plasa e cea de azi, bit cu bit.

Cine folosește rețeta, pe ce jumătate și cu ce rezultat hotărăște `conducere.py`."""
from __future__ import annotations

import copy
import hashlib
import math
from pathlib import Path

from ..plasa.formator import JOS
from .invatare import semnatura

SPREADURI, STRANS_MIN = 3.0, 120.0                           # din `straturi/hotarare/iesirea.py`: la câte jumătăți de spread pornește ordinul de ieșire și în câte minute ajunge la cel de azi
MU_E = 0.5                                                   # din `straturi/hotarare/plasa.py`: cât din părere intră în câștigul așteptat al unui USD umplut
O_ZI_MS = 86400000
VECHI_S, IN_FATA_S = 180, 5                                  # o părere mai veche nu se mai crede; cât poate fi ceasul celuilalt proces înaintea noastră
VERSIUNE = 1


def la_sorti(piata: str, zi: str, sare: str) -> bool:
    """Jumătatea pieței în ziua UTC dată: hotărâtă dinainte, aceeași după orice repornire, alta pentru fiecare probă (`sare`)."""
    return int(hashlib.sha256(f"{piata}|{zi}|{sare}".encode()).hexdigest(), 16) % 2 == 0


class Parerea:
    """Ce spun straturile acum: `acum` = {piața: mișcarea așteptată în pb, plus = în sus}, numai piețele despre care știu ceva; goală cât fișierul lipsește sau e vechi."""

    def __init__(self, cale, eroare=lambda unde, e: None):
        self.cale, self.eroare = Path(cale), eroare
        self.acum: dict = {}
        self.t, self.model = None, ""                        # sfârșitul minutului din care e părerea (secunde epoch) și amprenta modelului
        self._semn, self._citita = None, {}

    def citeste(self, t_ms):
        try:
            s = semnatura(self.cale)
            if s != self._semn:
                self._semn = s                               # un fișier stricat se încearcă o singură dată
                self._citita, self.t, self.model = self._ia()
        except OSError:
            self._semn = None                                # lipsește sau e chiar înlocuit: rămâne ultima citită, cât nu e veche
        except Exception as e:  # noqa: BLE001
            self.eroare("părerea straturilor", e)
        v = self.varsta_s(t_ms)
        self.acum = self._citita if v is not None and -IN_FATA_S <= v <= VECHI_S else {}

    def _ia(self) -> tuple:
        import numpy as np
        with np.load(self.cale, allow_pickle=False) as z:
            if int(z["versiune"]) != VERSIUNE:
                raise ValueError(f"altă versiune: {int(z['versiune'])}")
            piete, mu, ok = z["piete"], np.asarray(z["mu"], float), z["ok"] != 0
            if not len(piete) == len(mu) == len(ok):
                raise ValueError("lungimi diferite")
            return {str(p): float(m) for p, m, k in zip(piete, mu, ok & np.isfinite(mu)) if k}, int(z["t"]), str(z["model"]) if "model" in z.files else ""

    def varsta_s(self, t_ms) -> float | None:
        return None if self.t is None else t_ms / 1000 - self.t


class Iesirea:
    """Ieșirea rețetei, pusă la un motor (`FormatorMare.reteta`). Ține minte, pentru fiecare poziție deschisă, eticheta cu care s-a deschis: [cine conducea piața, iese după rețetă?].
    parere(piața) -> pb sau None; eticheta(piața, ora) -> eticheta unei poziții care se deschide acum."""

    def __init__(self, parere, eticheta, pornita=True):
        self.parere, self.eticheta, self.pornita = parere, eticheta, pornita
        self.P: dict = {}                                    # piața -> [eticheta, ora primei umpleri, rețeta i-a schimbat ieșirea?]

    def regula(self, piata, parte_poz: int, S: float, minute: float) -> tuple | None:
        """Pentru o poziție (1 LONG, −1 SHORT) cu vârsta dată: (așteaptă?, la câți pb de prețul corect stă cel puțin ordinul de ieșire); None = fără părere, ieșirea de azi."""
        mu = self.parere(piata)
        if mu is None:
            return None
        return (True, None) if mu * parte_poz > 0 else (False, SPREADURI * S / 2 * min(max(1 - minute / STRANS_MIN, 0.0), 1.0))

    def tinta(self, x, parte, t, T, F):
        """T = ieșirea de azi (prețul în pași, cantitatea, True). Întoarce ieșirea rețetei: None = ordinul se retrage."""
        p = self.P.get(x.nume)
        r = self.regula(x.nume, 1 if x.poz > 0 else -1, x.S, (t - x.t_poz) / 60000) if self.pornita and p is not None and p[0][1] else None
        if r is None:
            return T
        asteapta, d = r
        if asteapta:
            p[2] = True
            return None
        P = min(T[0], math.floor(F * (1 - d * 1e-4) / x.pas + 1e-6)) if parte == JOS else max(T[0], math.ceil(F * (1 + d * 1e-4) / x.pas - 1e-6))
        if P != T[0]:
            p[2] = True
        return P, T[1], T[2]

    def inainte(self, x, sens, cant, pret, t):
        """Chemată de motor la o umplere, înainte să se schimbe poziția: aici începe sau se termină una."""
        nou = x.poz + sens * cant
        if abs(nou) * pret < 1e-6:
            self.P.pop(x.nume, None)
        elif not x.poz or nou * x.poz < 0 or x.nume not in self.P:
            self.P[x.nume] = [tuple(self.eticheta(x.nume, t)), int(t), False]

    def de_inchis(self, x, t) -> float:
        """Cantitatea (cu semn) de închis imediat: 24 de ore de la prima umplere, la pozițiile cărora rețeta le-a schimbat ieșirea."""
        p = self.P.get(x.nume)
        return -x.poz if x.poz and p is not None and p[2] and t - p[1] >= O_ZI_MS else 0.0

    def reia(self, d, tinute: dict, eticheta):
        """După o repornire. tinute = {piața: de când o ținem}: ce s-a închis între timp se uită, iar o poziție fără etichetă o primește pe cea dată."""
        d = d or {}
        self.P = {pf: [tuple(d[pf][0]), int(d[pf][1]), bool(d[pf][2])] if pf in d else [eticheta, int(t0), False] for pf, t0 in tinute.items()}


def cu_parte(R, c, X, bune, simboluri, parere: dict):
    """Creierul c cu hotărârile schimbate pe piețele din `parere` ({piața: pb}); pe celelalte rămân ale lui, neatinse. Fără nicio părere e chiar el."""
    import numpy as np
    mu = np.array([parere.get(pf, 0.0) for pf in simboluri], float)
    if c.k is None or not mu.any():
        return c
    _v, rata, castig, suma = R.valori(c.model, X)
    v = rata * (castig + MU_E * (mu[:, None] * np.array([1.0, -1.0]))[..., None]) * 1e-4
    k = v.argmax(-1)
    v, u = (np.take_along_axis(a, k[..., None], -1)[..., 0] for a in (v, suma))
    sta = (v > 0) & np.asarray(bune, bool)[:, None]
    if c.stie is not None:
        sta &= np.asarray(c.stie, bool)[:, None]
    d, rand = copy.copy(c), (mu != 0)[:, None]
    d.k, d.pret, d.suma = np.where(rand, np.where(sta, k, -1), c.k), np.where(rand, np.where(sta, v / u, 0.0), c.pret), np.where(rand, u, c.suma)
    return d
