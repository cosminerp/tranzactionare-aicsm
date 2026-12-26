"""Simțurile: primul strat de creiere. Fiecare are fișierul lui, cu intrările lui (`intrari(c)` pe viu, `din_cadru(q)` pentru oricâte rânduri: aceeași socoteală) și numele lor pe românește.

Rezerva: pe lângă intrările obișnuite (`PROPRIU`, `din_cadru`), un simț poate avea câteva gata scrise (`REZERVA`, `rezerva(q, X)`), pe care un copil le primește prin gena `cu`. Stau mereu după cele obișnuite,
în grupul `comun.PRIMITE`. Cine vrea tot ce dă codul întreabă `toate`, `listele`, `tot`; `INTRARI` și `din_cadru` rămân cele obișnuite, deci un creier fără gena aceasta nu simte nimic.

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

    def si(self, alta) -> "Lista":
        """Lista aceasta, urmată de alta."""
        o = Lista()
        o.cod, o.grup, o.om = self.cod + alta.cod, self.grup + alta.grup, self.om + alta.om
        return o

    def aduna(self, D: dict, forma) -> np.ndarray:
        """{cod: tablou care se întinde la `forma`} → [*forma, d] float32; ce nu e finit devine NaN („nu știu”)."""
        if set(D) != set(self.cod):
            raise ValueError(f"intrări lipsă sau în plus: {sorted(set(D) ^ set(self.cod))}")
        X = np.empty((*forma, len(self)), "f4")
        for i, k in enumerate(self.cod):
            X[..., i] = D[k]
        X[~np.isfinite(X)] = np.nan
        return np.clip(X, -MARGINE, MARGINE, out=X)


def toate(modul) -> dict | None:
    """{partea: [numele]}: tot ce dă codul unui simț, cu rezerva la urmă. Cu lista aceasta se încarcă un creier (`retea.incarca`), iar coloanele lui se iau din `tot`."""
    I, r = getattr(modul, "INTRARI", None), getattr(modul, "REZERVA", None)
    return I if r is None else {**I, "propriu": [*I["propriu"], *r.cod]}


def listele(modul) -> dict:
    """{partea: Lista}, la fel."""
    L, r = modul.LISTE, getattr(modul, "REZERVA", None)
    return L if r is None else {**L, "propriu": L["propriu"].si(r)}


def tot(modul, q) -> tuple:
    """`din_cadru`, cu rezerva lipită după intrările obișnuite: (X [R, M, …], Xf, ok)."""
    X, Xf, ok = modul.din_cadru(q)
    return (X if getattr(modul, "REZERVA", None) is None else np.concatenate([X, modul.rezerva(q, X)], -1)), Xf, ok


def suma_pe(e, w) -> np.ndarray:
    """[ore − w + 1, piețe]: suma a w ore la rând, de la fiecare oră încolo, în abateri (împărțită la rădăcina lui w); NaN dacă lipsește vreuna."""
    k, nul = np.isfinite(e), np.zeros((1, e.shape[1]))
    s, n = (np.cumsum(np.concatenate([nul, x]), 0) for x in (np.where(k, np.nan_to_num(e), 0.0), k))
    return np.where(n[w:] - n[:-w] == w, s[w:] - s[:-w], np.nan) / w ** .5 if len(e) >= w else np.zeros((0, e.shape[1]))


def obiceiul(x, y, taie=6.0, taie_y=8.0) -> np.ndarray:
    """[piețe]: cu cât a mers y după x, de obicei, la fiecare piață (panta din orele date [ore, piețe], NaN = nu se știe), față de cât merge la toate. O piață cu puține ore e trasă spre celelalte."""
    if not len(x):
        return np.zeros(x.shape[1])
    k = np.isfinite(x) & np.isfinite(y)
    x, y = np.where(k, np.clip(np.nan_to_num(x), -taie, taie), 0.0), np.where(k, np.clip(np.nan_to_num(y), -taie_y, taie_y), 0.0)
    xy, xx = (x * y).sum(0), (x * x).sum(0)
    e = xx > 0
    if not e.any():
        return np.zeros(x.shape[1])
    b0, greu = xy[e].sum() / xx[e].sum(), 2 * np.median(xx[e])
    return np.where(e, (xy + greu * b0) / (xx + greu) - b0, 0.0)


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


def pe_viu(modul, c) -> dict:
    """Drumul comun de pe viu: clipa → cadrul → intrările, întinse pe toată lista de piețe. „rezerva” [M, …] = coloanele de rezervă, alături, nu în X."""
    from . import bare
    q, sel = bare.din_clipa(c)
    X, Xf, ok = tot(modul, q)
    M, n = len(c.piete), len(modul.INTRARI["propriu"])
    Y, bun = np.full((M, X.shape[-1]), np.nan, "f4"), np.zeros(M, bool)
    Y[sel], bun[sel] = X[-1], ok[-1]
    return {"X": Y[:, :n], "ok": bun, "Xf": Xf[-1], **({"rezerva": Y[:, n:]} if Y.shape[1] > n else {})}
