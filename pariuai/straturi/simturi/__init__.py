"""Simțurile: primul strat de creiere. Fiecare are fișierul lui, cu intrările lui (`intrari(c)` pe viu, `din_cadru(q)` pentru oricâte rânduri: aceeași socoteală) și numele lor pe românește.

Aici stă numai ce au în comun: lista intrărilor (cod, grup, numele pentru ecran), uneltele de scris coloanele și drumul de la clipa vie la intrări."""
from __future__ import annotations

import numpy as np

CLASE_GRUP = (0, 1, 2, 1)                                    # moneda, actiune, marfa, indice → grupul factorului (indicii merg cu acțiunile)
# Ceasul de 4 ore: după 0, 4, 8, 12, 16, 20 UTC, ce s-a depărtat încet de surate se întoarce în vreo oră; în rest, mai nimic (văzut pe ianuarie–iunie 2026). Se stinge cu e la CEAS_MIN minute.
CEAS_S, CEAS_MIN = 14400, 40.0
MARGINE = 12.0                                               # nicio intrare nu trece de atâtea unități; rețeaua o strânge apoi la ±5 abateri


class Lista:
    """Intrările unei părți, în ordine: `cod`, `grup`, `om` (numele pentru ecran)."""

    def __init__(self, *grupuri):
        self.cod, self.grup, self.om = [], [], []
        for g, L in grupuri:
            for cod, om in L:
                self.cod.append(cod)
                self.grup.append(g)
                self.om.append(om)
        if len(set(self.cod)) != len(self.cod):
            raise ValueError("două intrări cu același nume")

    def __len__(self):
        return len(self.cod)

    def aduna(self, D: dict, forma) -> np.ndarray:
        """{cod: tablou care se întinde la `forma`} → [*forma, d] float32; ce nu e finit devine NaN („nu știu”)."""
        if set(D) != set(self.cod):
            raise ValueError(f"intrări lipsă sau în plus: {sorted(set(D) ^ set(self.cod))}")
        X = np.empty((*forma, len(self)), "f4")
        for i, k in enumerate(self.cod):
            X[..., i] = D[k]
        X[~np.isfinite(X)] = np.nan
        return np.clip(X, -MARGINE, MARGINE, out=X)


def semn_ln(x):
    """Semnul păstrat, mărimea strânsă logaritmic: 0 rămâne 0, 1 → 0,7, 100 → 4,6."""
    return np.sign(x) * np.log1p(np.abs(x))


def raport_ln(a, b, limita=4.0):
    """ln(a / b), între ±limita; NaN unde unul nu e peste zero."""
    with np.errstate(all="ignore"):
        y = np.log(np.where(a > 0, a, np.nan) / np.where(b > 0, b, np.nan))
    return np.clip(y, -limita, limita)


def ceasul(t, minute) -> np.ndarray:
    """Cât din întoarcerea de după ora fixă (la fiecare 4 ore, de la 0:00 UTC) cade în următoarele `minute`: 1 chiar la ora fixă, aproape 0 la mijlocul celor 4 ore, crește iar înainte de următoarea."""
    u, k, n = np.asarray(t, np.int64) % CEAS_S / 60, CEAS_MIN, CEAS_S / 60
    e = lambda x: np.exp(-x / k)
    return (e(u) - e(np.minimum(u + minute, n)) + 1 - e(np.maximum(u + minute - n, 0))) / (1 - e(minute))


def pe_clase(x):
    """[..., 3 grupuri] → [..., 4 clase]."""
    return x[..., list(CLASE_GRUP)]


def media_clasei(q, x, mijloc=False):
    """Media (sau mijlocul) piețelor din factorul fiecărui grup [R, 3]; NaN unde nu e nimeni."""
    o = np.full((len(x), 3), np.nan)
    for g in range(3):
        m = (q.F["grup"] == g) & (q.Z.w > 0)
        if m.sum() >= 3:
            y = x[:, m]
            k = np.isfinite(y)
            if mijloc:
                y = np.where(k.any(1)[:, None], y, 0)
                o[:, g] = np.nanmedian(y, 1)
            else:
                o[:, g] = np.where(k, y, 0).sum(1) / np.maximum(k.sum(1), 1)
    return o


def pe_viu(din_cadru, c) -> dict:
    """Drumul comun de pe viu: clipa → cadrul → intrările, întinse pe toată lista de piețe."""
    from . import bare
    q, sel = bare.din_clipa(c)
    X, Xf, ok = din_cadru(q)
    M = len(c.piete)
    Y, bun = np.full((M, X.shape[-1]), np.nan, "f4"), np.zeros(M, bool)
    Y[sel], bun[sel] = X[-1], ok[-1]
    return {"X": Y, "ok": bun, "Xf": Xf[-1]}
