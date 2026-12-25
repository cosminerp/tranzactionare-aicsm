"""Ce spun opțiunile pe Bitcoin și Ethereum (Deribit, API public), la 5 minute, patru cereri mici:
- `dvol`: volatilitatea pe care o așteaptă piața pentru următoarele 30 de zile, în puncte procentuale pe an;
- `inclinare_7z`, `inclinare_30z`: cu câte puncte e mai scumpă o opțiune pe creștere decât una pe scădere, amândouă la fel de depărtate de preț (delta 25%). Minus = lumea plătește mai mult ca să se
  apere de scădere. Se calculează din volatilitatea de marcaj a tuturor opțiunilor, ca la bancă: interpolat după delta, apoi după zilele rămase.
Documentația: docs.deribit.com, get_volatility_index_data și get_book_summary_by_currency."""
from __future__ import annotations

import math
import re
from collections import defaultdict
from datetime import datetime, timezone

from ..masuri import tarie
from ..unelte import ZI, cifra, inclinare, nr, procent
from . import Citit, ev

BAZA = "https://www.deribit.com/api/v2/public/"
LUNI = {m: i + 1 for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}
NUME = re.compile(r"(?:BTC|ETH)-(\d{1,2})([A-Z]{3})(\d\d)-(\d+(?:[d.]\d+)?)-[CP]")
SALT_DVOL, SALT_INCLINARE = (5, 8, 12, 20), (3, 5, 8, 12)    # % într-o oră; puncte în 6 ore


def _n(x):
    return .5 * (1 + math.erf(x / math.sqrt(2)))


def _drept(L, x):
    """Interpolare dreaptă în [(x, y)] în ordine; în afara capetelor: None."""
    for (a, u), (b, v) in zip(L, L[1:]):
        if a <= x <= b:
            return u if a == b else u + (v - u) * (x - a) / (b - a)
    return None


def inclinari(lista: list, acum: float) -> dict:
    """{ani până la expirare: volatilitatea la delta 25% a opțiunii pe creștere minus cea pe scădere}"""
    X = defaultdict(dict)
    for o in lista:
        m, v, F = NUME.fullmatch(str(o.get("instrument_name", ""))), nr(o.get("mark_iv")), nr(o.get("underlying_price"))
        if not m or not v or not F or m[2] not in LUNI:
            continue
        T = (datetime(2000 + int(m[3]), LUNI[m[2]], int(m[1]), 8, tzinfo=timezone.utc).timestamp() - acum) / (365 * ZI)
        s, K = v / 100, float(m[4].replace("d", "."))
        if T > 1 / 365 and K > 0:
            X[T][round(_n((math.log(F / K) + s * s * T / 2) / (s * math.sqrt(T))), 6)] = v
    o = {}
    for T, D in X.items():
        L = sorted(D.items())
        sus, jos = _drept(L, .25), _drept(L, .75)
        if sus is not None and jos is not None and len(L) >= 5:
            o[T] = sus - jos
    return o


def la_zile(I: dict, zile: float):
    """Înclinarea la un număr de zile: între cele două expirări vecine; altfel cea mai apropiată, dacă nu e prea departe."""
    L, T = sorted(I.items()), zile / 365
    v = _drept(L, T)
    if v is None and L:
        t, y = min(L, key=lambda q: abs(math.log(q[0] / T)))
        v = y if .5 <= t / T <= 2 else None
    return v


class Cititor(Citit):
    id, nume, fel = "deribit", "Opțiunile pe Bitcoin și Ethereum (Deribit)", "opțiuni"
    ritm_s = 300
    gazde = {"www.deribit.com": .5}
    serii = {"dvol": 300, "inclinare_7z": 300, "inclinare_30z": 300}

    def citeste(self, net, acum):
        E, C, T = [], [], []
        for p in ("BTC", "ETH"):
            ms = int(acum * 1000)
            d = net.json(f"{BAZA}get_volatility_index_data?currency={p}&start_timestamp={ms - 4500_000}&end_timestamp={ms}&resolution=60")["result"]["data"]
            V = [(x[0] / 1000, x[4] if x[4] > 3 else 100 * x[4]) for x in d if nr(x[4])]
            if not V:
                raise ValueError(f"DVOL gol la {p}")
            t, v = V[-1]
            C.append(("dvol", p, t, v))
            a = next((y for x, y in V if x >= t - 3600), v)
            r = 100 * (v / a - 1)
            z = tarie(abs(r), SALT_DVOL)
            if z:
                E.append(ev("opțiuni", f"Volatilitatea așteptată la {p} (DVOL) {'a urcat' if r > 0 else 'a coborât'} cu {procent(abs(r), 0, False)} într-o oră, la {cifra(v, 1)}", [p], None, z, t,
                            f"dvol|{p}|{int(t) // 21600}|{int(z)}|{r > 0}", pe_scurt=f"volatilitate așteptată {'mai mare' if r > 0 else 'mai mică'}", dvol=round(v, 2), inainte=round(a, 2)))
            I = inclinari(net.json(f"{BAZA}get_book_summary_by_currency?currency={p}&kind=option")["result"], acum)
            for nume, zile in (("inclinare_7z", 7), ("inclinare_30z", 30)):
                x = la_zile(I, zile)
                if x is not None:
                    C.append((nume, p, None, x))
                    if zile == 7:
                        e = self._salt(p, x, acum)
                        E += [e] if e else []
            T.append(f"{p}: volatilitate așteptată {cifra(v, 1)}")
            lunga = la_zile(I, 30)
            if lunga is not None:
                T[-1] += ", " + inclinare(lunga)
        self.text = "; ".join(T)
        return E, C

    def _salt(self, p, x, acum):
        """Cum s-a schimbat părerea pieței în 6 ore, din istoria noastră."""
        H = [r for r in self.istoric("inclinare_7z", p, acum - 21600 - 900) if r[2] is not None and r[0] <= acum - 18000]
        if not H:
            return None
        s = x - H[0][2]
        z = tarie(abs(s), SALT_INCLINARE)
        if not z:
            return None
        return ev("opțiuni", f"Opțiunile pe {p}, la 7 zile: în 6 ore piața s-a mutat cu {cifra(abs(s), 1)} puncte spre {'creștere' if s > 0 else 'apărare la scădere'} (acum {cifra(x, 1)}, era {cifra(H[0][2], 1)})", [p],
                  1 if s > 0 else -1, z, acum, f"inclinare|{p}|{int(acum) // 21600}|{int(z)}|{s > 0}", pe_scurt=f"opțiuni mutate spre {'creștere' if s > 0 else 'apărare'}", acum_puncte=round(x, 2), inainte=round(H[0][2], 2))
