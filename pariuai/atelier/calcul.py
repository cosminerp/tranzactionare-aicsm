"""Calculul unei reguli pe panou: semnalele, apoi tranzacțiile, în ordinea timpului, cu locuri numărate, cost, finanțare, stop, țintă și acoperire.

Execuția: semnalul se dă la închiderea barei g; se intră la închiderea primei bare de după care are tranzacții (prețul de deschidere al barelor Kraken e ultima tranzacție dinaintea semnalului, deci nu se poate lua);
se iese la fel, după `tine_ore`. Stopul se atinge dacă minimul (la SHORT, maximul) unei bare trece de el și se umple mai rău decât el cu o zecime din cât a fost depășit; dacă aceeași bară atinge și ținta,
se socotește stopul. Nimic nu se uită înainte: ce se hotărăște la bara g depinde numai de barele până la g.

Pe activul de bază al unui contract (vezi `panou.py`) execuția e aceeași, dar numai la orele la care el chiar s-a tranzacționat: peste noapte și în weekend se așteaptă deschiderea. Costul e cel obișnuit al contractului
Kraken, LONG plătește finanțarea lui medie (cel puțin 0,01% la 8 ore), SHORT nu primește nimic. Un stop sărit de prima oră de după o pauză se umple la cel mai rău preț al ei. O tranzacție care ar trece peste
schimbarea lunii de livrare nu se socotește."""
from __future__ import annotations

import heapq
from bisect import bisect_right

import numpy as np

from .clase import BTC, ETH, NASDAQ, SEMN_ACTIV
from .panou import Panou

ASTEPTARE_INTRARE, ASTEPTARE_IESIRE = 6, 24                  # ore: fără nicio tranzacție atâta timp, semnalul se pierde; ieșirea se socotește la ultimul preț, cu cost dublu
INCHIS_MAX = 96                                              # ore: cât poate sta închisă bursa activului de bază (un weekend cu o zi liberă în plus)
FIN_NECUNOSCUTA = 1.25e-5                                    # pe oră: atât se socotește că plătește LONG când finanțarea nu se știe; SHORT nu primește nimic
CAMPURI = ("m", "g", "intrare", "iesire", "sens", "brut", "cost", "fin", "acop", "net", "motiv")
TIMP, STOP, TINTA, SCOASA, DESCHISA = range(5)


class PreaMult(RuntimeError):
    """Regula cere prea mult calcul."""


def _tine_conditia(x, op, prag):
    with np.errstate(invalid="ignore"):
        return x < prag if op == "<" else x > prag if op == ">" else x == prag


def _loc(P: Panou, serie, U, piete):
    """Locul 0–1 al fiecărei piețe între piețele din univers, pe fiecare oră: {m: (bare, loc)}."""
    G, M, X, I = [], [], [], []
    for m in piete:
        g = P.ore(m)
        i = np.flatnonzero(U[(g + 1) // 24, m])
        x = P.serie(serie, m)[i]
        ok = np.isfinite(x)
        G.append(g[i][ok].astype("i4")), M.append(np.full(ok.sum(), m, "i2")), X.append(x[ok]), I.append(i[ok].astype("i4"))
    if not G:
        return {}
    g, mm, x, i = map(np.concatenate, (G, M, X, I))
    o = np.lexsort((mm, x, g))
    g, mm, x, i = g[o], mm[o], x[o], i[o]
    nou = np.r_[True, g[1:] != g[:-1]]
    inc = np.flatnonzero(nou)
    n = np.diff(np.r_[inc, len(g)])
    grup = np.cumsum(nou) - 1
    rang = (np.arange(len(g)) - inc[grup]).astype("f8")
    egal = np.r_[True, nou[1:] | (x[1:] != x[:-1])]          # valorile egale primesc același loc, la mijlocul lor
    ie = np.flatnonzero(egal)
    ne = np.diff(np.r_[ie, len(g)])
    rang = (rang[ie] + (ne - 1) / 2)[np.cumsum(egal) - 1]
    loc = np.where(n[grup] >= 10, rang / np.maximum(n[grup] - 1, 1), np.nan)
    o = np.argsort(mm, kind="stable")
    mm, i, loc = mm[o], i[o], loc[o]
    tai = np.searchsorted(mm, np.arange(len(P.S) + 1))
    return {m: (i[tai[m]:tai[m + 1]], loc[tai[m]:tai[m + 1]]) for m in piete}


def semnale(P: Panou, r: dict, de_la: int = 0, puls=lambda: None):
    """(g, m, sens), în ordinea orelor; la aceeași oră, întâi piața cu volum mai mare. `de_la`: numai barele de la ora asta încolo (pe viu)."""
    U = P.in_univers(r["univers"])
    piete = np.flatnonzero(U.any(0))
    piete = [int(m) for m in piete if P.t0[m] + len(P.c[m]) > de_la]
    simple = [c for c in r["cand"] if c["fata_de"] != "loc"]
    simple.sort(key=lambda c: c["fata_de"] == "procent90")   # cea mai grea, la urmă, pe cele rămase
    locuri = [(c, _loc(P, c["serie"], U, piete)) for c in r["cand"] if c["fata_de"] == "loc"]
    G, M, S = [], [], []
    for m in piete:
        puls()
        g = P.ore(m)
        i = np.flatnonzero(U[(g + 1) // 24, m] & (g >= de_la))
        for c, L in locuri:
            j, loc = L.get(m, (np.zeros(0, int), np.zeros(0)))
            i = np.intersect1d(i, j[_tine_conditia(loc, c["op"], c["prag"])], assume_unique=True)
        for c in simple:
            if not len(i):
                break
            i = i[_tine_conditia(P.fata_de(c["serie"], m, c["fata_de"], i), c["op"], c["prag"])]
        if not len(i):
            continue
        if r["directie"]:
            d = np.sign(np.nan_to_num(P.serie(r["directie"], m)[i])) * (1 if r["sens"] == "cu" else -1)
            i, d = i[d != 0], d[d != 0]
        else:
            d = np.full(len(i), 1 if r["sens"] == "LONG" else -1)
        G.append(g[i]), M.append(np.full(len(i), m, "i4")), S.append(d.astype("i1"))
    if not G:
        return np.zeros(0, int), np.zeros(0, "i4"), np.zeros(0, "i1")
    g, m, s = map(np.concatenate, (G, M, S))
    o = np.lexsort((m, -P.med[(g + 1) // 24, m], g))
    return g[o], m[o], s[o]


class Executie:
    """Prețurile de intrare și ieșire ale unei tranzacții; ține la îndemână sumele de finanțare și următoarea bară cu tranzacții ale fiecărei piețe."""

    def __init__(self, P: Panou, r: dict):
        self.P, self.r, self.H, self.memo = P, r, r["tine_ore"], {}
        self.stop, self.tinta = (r["stop_pct"] or 0) / 100, (r["tinta_pct"] or 0) / 100

    def _piata(self, m):
        x = self.memo.get(m)
        if x is None:
            P, n = self.P, len(self.P.c[m])
            i = np.where(P.v[m] > 0, np.arange(n), 10 ** 9)
            f = P.finantare_cost(m)
            x = self.memo[m] = (np.minimum.accumulate(i[::-1])[::-1], P._sume(np.where(np.isfinite(f), f, max(FIN_NECUNOSCUTA, P.fin_long.get(m, 0.0)))), P._sume(np.nan_to_num(f)), int(P.t0[m]), n)
        return x

    def alta_luna(self, m, g0, g1):
        """Între închiderile orelor g0 și g1, seria activului de bază a trecut pe altă lună de livrare."""
        L = self.P.schimbari.get(m) or ()
        k = bisect_right(L, g0)
        return k < len(L) and L[k] <= g1

    def acoperire(self, m):
        a = self.r["acoperire"]
        if a == "nimic" or self.P.S[m] == BTC and a == "btc":
            return ()
        if a == "btc":
            return ((self.P.nr[BTC], 1.0),)
        if self.P.clase[m] == "monede":
            return ((self.P.nr[BTC], .5), (self.P.nr[ETH], .5))
        nq = self.P.nr.get(NASDAQ + SEMN_ACTIV if self.P.activ[m] else NASDAQ, self.P.nr.get(NASDAQ))
        return ((nq, 1.0),) if nq is not None else ()

    def picior(self, m, s, g0, g1):
        """Câștigul unei poziții ținute între închiderile a două ore (pentru acoperire): fracție netă de finanțare și cost, separat; None dacă piața nu exista."""
        _u, fl, fs, t0, n = self._piata(m)
        a, b = g0 - t0, g1 - t0
        if a < 0 or b >= n or self.P.activ[m] and (self.alta_luna(m, g0, g1) or not (self.P.v[m][a] > 0 and self.P.v[m][b] > 0)):
            return None
        c, F = self.P.c[m], fl if s > 0 else fs
        k = self.P.cost
        return s * (float(c[b]) / float(c[a]) - 1) - s * (F[b + 1] - F[a + 1]), k[(g0 + 1) // 24, m] + k[(g1 + 1) // 24, m]

    def tranzactie(self, m, g, s):
        """Tranzacția pornită de semnalul de la bara g, sau None dacă nu s-a putut intra."""
        urm, fl, fs, t0, n = self._piata(m)
        P, i = self.P, g - t0
        if i + 1 >= n:
            return (m, g, g + 1, g + 1, s, 0., 0., 0., 0., 0., DESCHISA) if P.vii[m] else None
        e = int(urm[i + 1])
        if e > i + ASTEPTARE_INTRARE:
            return None
        c = P.c[m]
        pe = float(c[e])
        x, motiv, dublu = e + self.H, TIMP, 1
        if x >= n:
            if P.vii[m]:
                motiv, x = DESCHISA, n - 1
            else:
                motiv, x, dublu = SCOASA, n - 1, 2
        else:
            u = int(urm[x])
            if u <= x + (INCHIS_MAX if P.activ[m] else ASTEPTARE_IESIRE):
                x = u
            else:
                motiv, dublu = SCOASA, 2
        if P.activ[m] and self.alta_luna(m, t0 + e, t0 + x):
            return None                                      # hotărât din calendar, înaintea stopului și a țintei: altfel ar rămâne numai cele încheiate devreme
        px = float(c[x])
        if (self.stop or self.tinta) and x > e:
            rau, bine = (P.l[m], P.h[m]) if s > 0 else (P.h[m], P.l[m])
            a = b = 10 ** 9
            if self.stop:
                ps = pe * (1 - s * self.stop)
                y = rau[e + 1:x + 1]
                q = (y <= ps) if s > 0 else (y >= ps)
                j = int(q.argmax())
                if q[j]:
                    a = e + 1 + j
            if self.tinta:
                pt = pe * (1 + s * self.tinta)
                y = bine[e + 1:x + 1]
                q = (y > pt) if s > 0 else (y < pt)
                j = int(q.argmax())
                if q[j]:
                    b = e + 1 + j
            if a <= b and a < 10 ** 9:
                px, x, motiv, dublu = float(rau[a]) if P.activ[m] and not P.v[m][a - 1] > 0 else ps + .1 * (float(rau[a]) - ps), a, STOP, 1
            elif b < 10 ** 9:
                px, x, motiv, dublu = pt, b, TINTA, 1
        g0, g1 = t0 + e, t0 + x
        brut = s * (px / pe - 1)
        F = fl if s > 0 else fs
        fin = -s * float(F[x + 1] - F[e + 1])
        k = P.cost
        cost = float(k[(g0 + 1) // 24, m] + dublu * k[(g1 + 1) // 24, m])
        acop = 0.0
        for mm, w in self.acoperire(m):
            y = self.picior(mm, -s, g0, g1)
            if y is None:
                return None                                  # fără acoperire în ziua aceea, regula nu se poate face
            acop += w * y[0]
            cost += w * float(y[1])
        return (m, g, g0, g1, s, brut, cost, fin, acop, brut + fin + acop - cost, motiv)


def tranzactii(P: Panou, r: dict, semn=None, puls=lambda: None) -> dict:
    """Toate tranzacțiile regulii, în ordinea timpului: cel mult `cel_mult_deodata` poziții deodată și cel mult una pe același lucru (aurul are trei contracte)."""
    g, m, s = semnale(P, r) if semn is None else semn
    E, loc, ce = Executie(P, r), r["cel_mult_deodata"], P.active
    ore, inc = np.unique(g, return_index=True)
    inc = np.r_[inc, len(g)].tolist()
    ore = ore.tolist()
    m, s = m.tolist(), s.tolist()
    T, buc, cat, ocupat, k, nr, pasi = [], [], [], {}, 0, len(ore), 0                     # cat = grămadă (ora ieșirii, piața)
    while k < nr:
        pasi += 1
        if not pasi % 2000:
            puls()
        if len(T) >= 50_000:                                 # pe bucăți: un milion de tranzacții ca obiecte ar cere sute de MB
            buc.append(np.array(T, "f8"))
            T = []
        t = ore[k]
        while cat and cat[0][0] <= t:
            ocupat.pop(heapq.heappop(cat)[1], None)
        if len(cat) >= loc:                                  # plin: sare la prima oră în care se eliberează un loc
            k = int(np.searchsorted(ore, cat[0][0]))
            continue
        for q in range(inc[k], inc[k + 1]):
            if ce[m[q]] in ocupat:
                continue
            x = E.tranzactie(m[q], t, s[q])
            if x is None:
                continue
            T.append(x)
            ocupat[ce[m[q]]] = True                          # ieșirea la timp se hotărăște la g + tine_ore și se execută la prima bară de după, ca intrarea: un semnal nou din ora aceea poate lua locul
            heapq.heappush(cat, (x[3] - (x[2] - t) if x[10] == TIMP else x[3], ce[m[q]]))
            if len(cat) >= loc:
                break
        k += 1
    a = np.concatenate([*buc, np.array(T, "f8").reshape(-1, len(CAMPURI))])
    o = {c: a[:, i] for i, c in enumerate(CAMPURI)}
    for c in ("m", "g", "intrare", "iesire", "sens", "motiv"):
        o[c] = o[c].astype("i8")
    return o
