"""Panoul orar al Atelierului: toate piețele Kraken Futures din 22.03.2022, și cele scoase între timp, plus seriile regulilor, socotite numai din ce se știa la închiderea orei.

Pe disc (`date/atelier/panou/`): `baza_*.npz` (istoricul, nu se mai schimbă) și `coada.npz` (ce s-a adunat de atunci, rescris o dată pe zi). Bara `g` ține de la ora g la g+1 (ore de la 22.03.2022 00:00 UTC);
semnalul ei se dă la g+1. Zilnicele (prima, poziții deschise, conturi LONG, lichidări, agresori, finanțarea estimată) ale zilei d se folosesc de la 02:00 UTC în ziua d+1:
până atunci le aducem și pe viu.

`activ_*.npz` (poate lipsi) are istoricul activului de bază al câtorva contracte listate de curând: aur, argint, S&P 500, Nasdaq. Fiecare e o piață separată, „PF_XAUUSD*”, numai pentru clasele metale și indici
și numai până în prima zi în care contractul Kraken are 50.000 USD pe zi: nu se amestecă nicăieri cu barele contractului, nu are volum sau finanțare și nu se tranzacționează pe viu."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import numpy as np

from .acoperire import fisiere
from .clase import BTC, CU_ACTIV, SEMN_ACTIV, activul, in_clasa
from .limbaj import NUMAI_CONTRACT

INCEPUT = 457_752                                            # 22.03.2022 00:00 UTC, în ore de la 1970
PAS_HL, PAS_V, PAS_FIN, LIPSA = 5e-5, 1 / 2000, 1e-9, -2 ** 31
ZILNICE = ("spread", "fin_zi", "oi", "raport_long", "prima", "lichidari", "agresor")
LUNA, MIN_ISTORIC = 720, 240                                 # ore
MEMORIE_SERII = 250_000_000                                  # octeți
TRECERE_USD, INCALZIRE_ZILE = 50_000, 10                     # de la atâta volum pe zi vorbește contractul, nu activul de bază; o piață intră în univers abia după 10 zile de date
FIN_REALA_DIN = 32_793                                       # prima oră cu finanțare Kraken adevărată (17.12.2025 09:00); înainte, estimarea zilnică din Binance


def ora_acum(t=None) -> int:
    """Ora UTC în curs, în numărătoarea panoului."""
    return int((time.time() if t is None else t) // 3600) - INCEPUT


def _stramb(x):
    """Șir pe 4 octeți (float32 sau int32) -> octeți ușor de strâns: diferențe întregi, apoi octeții de același rang la un loc."""
    return np.diff(x.view("<i4"), prepend=np.int32(0)).astype("<i4").view("u1").reshape(-1, 4).T.copy()


def _drept(b, tip):
    return np.cumsum(b.T.copy().view("<i4").ravel(), dtype="<i4").view(tip).copy()


def scrie(cale, S, clase, vii, t0, c, h, l, vol, fin, zilnice, zi0=0, impartiri=None):
    """Un pachet de piețe. `c`…`fin` = liste de șiruri pe ore, câte unul de piață; `vol` în unități; orele fără date sunt NaN. `zilnice` = zile × piețe, prima zi = zi0."""
    n = [len(x) for x in c]
    C, H, L, V, F = [], [], [], [], []
    for a, b, d, v, f in zip(c, h, l, vol, fin):
        a = np.asarray(a, "f4")
        i = np.maximum.accumulate(np.where(np.isfinite(a), np.arange(len(a)), 0))
        plin = a[i]
        with np.errstate(all="ignore"):
            C.append(plin)
            H.append(np.clip(np.nan_to_num(np.round(np.log(np.asarray(b, "f8") / plin) / PAS_HL)), 0, 65535).astype("<u2"))
            L.append(np.clip(np.nan_to_num(np.round(np.log(plin / np.asarray(d, "f8")) / PAS_HL)), 0, 65535).astype("<u2"))
            V.append(np.round(np.log1p(np.nan_to_num(np.asarray(v, "f8") * plin)) / PAS_V).astype("<u2"))
            f = np.asarray(f, "f8")
            F.append(np.where(np.isfinite(f), np.clip(np.round(np.nan_to_num(f) / PAS_FIN), -2e9, 2e9), LIPSA).astype("<i4"))
    g = lambda q, tip: np.concatenate(q) if q else np.zeros(0, tip)  # noqa: E731
    tmp = Path(str(cale) + ".tmp")
    with open(tmp, "wb") as f:
        np.savez_compressed(f, S=np.array(S, "U32"), clase=np.array(clase, "U12"), vii=np.array(vii, bool), t0=np.array(t0, "i4"), n=np.array(n, "i4"), c=_stramb(g(C, "f4").astype("<f4")), h=g(H, "u2"), l=g(L, "u2"), v=g(V, "u2"),
                            fin=_stramb(g(F, "i4")), zi0=np.int32(zi0), impartiri=np.array(json.dumps(impartiri or {})), **{"z_" + k: np.asarray(zilnice[k], "f4") for k in ZILNICE})
    for k in range(40):                                      # pe Windows fișierul poate fi ținut deschis o clipă de un cititor
        try:
            return os.replace(tmp, cale)
        except PermissionError:
            if k == 39:
                raise
            time.sleep(0.25)


def _citeste(cale) -> dict:
    with np.load(cale, allow_pickle=False) as z:
        d = {k: z[k] for k in z.files}
    d["c"], d["fin"] = _drept(d["c"], "<f4"), _drept(d["fin"], "<i4")
    a = np.r_[0, np.cumsum(d["n"])]
    d["felii"] = [slice(int(a[i]), int(a[i + 1])) for i in range(len(d["S"]))]
    return d


def impartire(r: float) -> float | None:
    """Raportul unei împărțiri de acțiuni, dacă saltul de preț arată ca una (2:1, 3:1, 8:1, 1:10…); altfel None."""
    if .6 < r < 1.45 or not r > 0:
        return None
    w = min((w for q in (1.5, 2, 3, 4, 5, 6, 7, 8, 10, 15, 20, 25, 30, 40, 50) for w in (q, 1 / q)), key=lambda w: abs(r / w - 1))
    return w if abs(r / w - 1) < (.12 if max(w, 1 / w) >= 5 else .06) else None


class Panou:
    """Tot panoul în memorie (sub 400 MB). `m` = numărul pieței; șirurile pe ore ale ei încep la ora t0[m]."""

    def __init__(self, dosar):
        dosar = Path(dosar)
        baze = sorted(dosar.glob("baza_*.npz"))
        if not baze:
            raise FileNotFoundError("lipsește istoricul Atelierului (panou/baza_*.npz)")
        self.dosar, self.fisiere = dosar, [f for f in [*baze, dosar / "coada.npz"] if f.is_file()]
        self.istoric = fisiere(dosar)
        B = [_citeste(f) for f in self.fisiere]
        P: dict[str, dict] = {}
        for b in B:
            for i, s in enumerate(b["S"].tolist()):
                P.setdefault(s, {"buc": []})["buc"].append((b, i))
        self.S = sorted(P)
        self.nr = {s: m for m, s in enumerate(self.S)}
        self.clase = [str(P[s]["buc"][-1][0]["clase"][P[s]["buc"][-1][1]]) for s in self.S]
        self.vii = np.array([bool(P[s]["buc"][-1][0]["vii"][P[s]["buc"][-1][1]]) for s in self.S])
        self.t0 = np.zeros(len(self.S), int)
        self.c, self.h, self.l, self.v, self.fin = ([None] * len(self.S) for _ in range(5))
        self.impartiri = {k: v for k, v in json.loads(str(B[-1]["impartiri"])).items()}
        self.baza_pana = max(int((b["t0"] + b["n"]).max()) for b in B[:len(baze)])
        for m, s in enumerate(self.S):
            self._pune(m, [self._bucata(b, i) for b, i in P[s]["buc"]])
        self.ora_max = int(max(t + len(c) for t, c in zip(self.t0, self.c)))            # prima oră fără date
        self.zile = self.ora_max // 24 + 2
        self.zi = {k: np.full((self.zile, len(self.S)), np.nan, "f4") for k in ZILNICE}
        for b in B:
            j = np.array([self.nr[s] for s in b["S"].tolist()], int)
            for k in ZILNICE:
                x, z0 = b["z_" + k], int(b["zi0"])
                q = min(len(x), self.zile - z0)
                if q > 0 and len(j):
                    y = self.zi[k][z0:z0 + q]
                    y[:, j] = np.where(np.isfinite(x[:q]), x[:q], y[:, j])
        self.activ, self.inloc, self.schimbari = np.zeros(len(self.S), bool), {}, {}      # care piețe sunt active de bază; {activul: contractul lui}; {activul: orele la care seria trece pe altă lună de livrare}
        for f in sorted(dosar.glob("activ_*.npz")):
            self._activele(_citeste(f))
            self.fisiere.append(f)
        self._universul()
        self._memorie, self._octeti = {}, 0

    def _activele(self, b):
        """Activele de bază dintr-un fișier: `S` = contractele cărora le țin locul, volumul = 1 la orele cu tranzacții, `impartiri` = orele de trecere pe altă lună de livrare."""
        luni = json.loads(str(b["impartiri"]))
        for i, s in enumerate(b["S"].tolist()):
            if s in self.nr and s + SEMN_ACTIV not in self.nr:
                r = self.nr[s]
                m = self.piata_noua(s + SEMN_ACTIV, self.clase[r])
                self.vii[m], self.activ[m], self.inloc[m], self.schimbari[m] = False, True, r, sorted(luni.get(s, []))
                self._pune(m, [self._bucata(b, i)])

    @staticmethod
    def _bucata(b, i):
        f = b["felii"][i]
        c = b["c"][f]
        fin = b["fin"][f]
        return int(b["t0"][i]), c, (c * np.exp(b["h"][f] * PAS_HL)).astype("f4"), (c * np.exp(-(b["l"][f] * PAS_HL))).astype("f4"), np.expm1(b["v"][f] * PAS_V).astype("f4"), np.where(fin == LIPSA, np.nan, fin * PAS_FIN).astype("f4")

    @staticmethod
    def _lipeste(buc):
        """Lipește bucățile unei piețe (ora de început, c, h, l, volum USD, finanțare); bucata nouă le rescrie pe cele vechi unde are date, golurile se umplu cu ultimul preț și volum zero."""
        if len(buc) == 1:
            return buc[0]
        t0 = min(b[0] for b in buc)
        n = max(b[0] + len(b[1]) for b in buc) - t0
        q = [np.full(n, np.nan, "f4") for _ in range(5)]
        for b in buc:
            a = b[0] - t0
            are = np.isfinite(b[1])
            for k, (x, y) in enumerate(zip(q, b[1:])):
                z = x[a:a + len(y)]
                z[:] = np.where(np.isfinite(y) if k == 4 else are, y, z)
        gol = ~np.isfinite(q[0])
        q[0] = q[0][np.maximum.accumulate(np.where(gol, 0, np.arange(n)))]
        for x in q[1:3]:
            x[gol] = q[0][gol]
        q[3] = np.nan_to_num(q[3])
        return (t0, *q)

    def _pune(self, m, buc):
        x = self._lipeste(buc)
        for g, r in self.impartiri.get(self.S[m], ()):       # acțiunile împărțite: prețurile de dinainte, aduse la unitățile de azi
            k = min(max(g - x[0], 0), len(x[1]))
            for y in x[1:4]:
                y[:k] /= r
        self.t0[m] = x[0]
        for lista, y in zip((self.c, self.h, self.l, self.v, self.fin), x[1:]):
            lista[m] = y

    # ---------- date noi ----------
    def piata_noua(self, s, clasa_):
        self.S.append(s)
        self.nr[s] = len(self.S) - 1
        self.clase.append(clasa_)
        self.vii, self.activ = np.r_[self.vii, True], np.r_[self.activ, False]
        self.t0 = np.r_[self.t0, 0]
        for lista in (self.c, self.h, self.l, self.v, self.fin):
            lista.append(np.zeros(0, "f4"))
        self.zi = {k: np.hstack([x, np.full((len(x), 1), np.nan, "f4")]) for k, x in self.zi.items()}
        return self.nr[s]

    def adauga(self, m, g0, c, h, l, v_usd, fin=None):
        """Bare noi de la ora g0 (NaN = lipsă). Întoarce raportul împărțirii (8 = una veche face cât opt noi) dacă s-a văzut una, altfel None."""
        c, h, l, v_usd = (np.asarray(x, "f4").copy() for x in (c, h, l, v_usd))
        nou = (int(g0), c, h, l, v_usd, np.full(len(c), np.nan, "f4") if fin is None else np.asarray(fin, "f4"))
        r = None
        for g, w in self.impartiri.get(self.S[m], ()):       # bursa dă barele vechi în unitățile lor vechi: o zi luată din nou nu trebuie să pară o a doua împărțire
            for y in (c, h, l):
                y[:max(g - int(g0), 0)] /= w
        if len(self.c[m]):
            k = int(g0) - 1 - int(self.t0[m])
            prim = np.flatnonzero(np.isfinite(c))
            if self.clase[m] in ("actiuni", "indici") and len(prim) and 0 <= k:
                r = impartire(float(self.c[m][min(k, len(self.c[m]) - 1)]) / float(c[prim[0]]))
            if r:
                self.impartiri.setdefault(self.S[m], []).append([int(g0), r])
                for y in (self.c[m], self.h[m], self.l[m]):
                    y /= r
            x = self._lipeste([(int(self.t0[m]), self.c[m], self.h[m], self.l[m], self.v[m], self.fin[m]), nou])
        else:
            x = self._lipeste([nou, nou])
        self.t0[m] = x[0]
        for lista, y in zip((self.c, self.h, self.l, self.v, self.fin), x[1:]):
            lista[m] = y
        return r

    def intinde(self, m, ora):
        """Piața trăiește, dar nu a mai avut tranzacții până la `ora`: același preț, volum zero."""
        n = ora - int(self.t0[m]) - len(self.c[m])
        if n > 0 and len(self.c[m]):
            p = np.full(n, self.c[m][-1], "f4")
            for lista, y in ((self.c, p), (self.h, p), (self.l, p), (self.v, np.zeros(n, "f4")), (self.fin, np.full(n, np.nan, "f4"))):
                lista[m] = np.r_[lista[m], y]

    def aseaza(self):
        """După date noi: capătul istoricului, zilnicele și universul se refac, iar seriile socotite se uită."""
        self.ora_max = int(max(t + len(c) for t, c in zip(self.t0, self.c)))
        z = self.ora_max // 24 + 2
        if z > self.zile:
            self.zi = {k: np.vstack([x, np.full((z - self.zile, x.shape[1]), np.nan, "f4")]) for k, x in self.zi.items()}
            self.zile = z
        self._memorie, self._octeti = {}, 0
        self._universul()

    def scrie_coada(self):
        """Tot ce e după istoricul fix (cu o zi suprapusă), într-un singur fișier. Când trece de 200 de zile, coada devine și ea istoric fix și se începe alta."""
        a0 = max(self.baza_pana - 24, 0)
        M = [m for m in range(len(self.S)) if self.t0[m] + len(self.c[m]) > a0 and not self.activ[m]]
        f = [max(a0 - int(self.t0[m]), 0) for m in M]
        z0 = a0 // 24 - 2

        def cum_a_venit(x, m, k):                            # pe disc prețurile stau în unitățile în care le-a dat bursa; împărțirile se aplică la fiecare încărcare
            y = x[m][k:].copy()
            for g, r in self.impartiri.get(self.S[m], ()):
                y[:max(g - int(self.t0[m]) - k, 0)] *= r
            return y
        C, H, L = ([cum_a_venit(x, m, k) for m, k in zip(M, f)] for x in (self.c, self.h, self.l))
        with np.errstate(all="ignore"):
            plina = self.ora_max - self.baza_pana > 200 * 24
            scrie(self.dosar / (f"baza_{len(list(self.dosar.glob('baza_*.npz'))) + 1}.npz" if plina else "coada.npz"), [self.S[m] for m in M], [self.clase[m] for m in M], [bool(self.vii[m]) for m in M], [int(self.t0[m]) + k for m, k in zip(M, f)], C, H, L,
                  [self.v[m][k:] / c for m, k, c in zip(M, f, C)], [self.fin[m][k:] for m, k in zip(M, f)],
                  {k: x[z0:, M] for k, x in self.zi.items()}, z0, self.impartiri)
        if plina:
            (self.dosar / "coada.npz").unlink(missing_ok=True)
            self.baza_pana, self.istoric = self.ora_max, fisiere(self.dosar)

    # ---------- universul ----------
    def _universul(self):
        import pandas as pd
        N, Z = len(self.S), self.zile
        usd = np.full((Z, N), np.nan, "f8")
        for m in range(N):
            a = int(self.t0[m])
            z = (a + np.arange(len(self.v[m]))) // 24
            s = np.bincount(z - z[0], self.v[m])
            usd[z[0]:z[0] + len(s), m] = s
        self.usd_zi = usd
        r = pd.DataFrame(usd).rolling(30, min_periods=10)
        self.med = np.nan_to_num(r.median().shift(1).to_numpy("f8"))                     # pe rândul zilei D: mediana zilelor D−30…D−1
        monede = np.array([k == "monede" for k in self.clase])
        x = np.where(monede & (self.med >= 25_000), self.med, -1.0)
        o = np.argsort(-x, axis=1, kind="stable")
        self.loc = np.full((Z, N), 9999, "i4")
        np.put_along_axis(self.loc, o, np.broadcast_to(np.arange(1, N + 1), (Z, N)), axis=1)
        self.loc[x < 0] = 9999
        s = self.zi["spread"]                                # spreadul zilei; unde lipsește, mijlocia piețelor din ziua aceea, apoi 7,8 pb
        with np.errstate(all="ignore"):
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                mij = np.nanmedian(s, axis=1)
        i = np.maximum.accumulate(np.where(np.isfinite(mij), np.arange(Z), 0))
        s = pd.DataFrame(s).ffill(limit=30).to_numpy("f4")
        s = np.where(np.isfinite(s), s, np.where(np.isfinite(mij[i]), mij[i], 7.8)[:, None])
        self.cost = ((6.0 + np.clip(s, 0, 400) / 2) / 1e4).astype("f8")                  # pe o latură: 5 pb comision + jumătate de spread + 1 pb alunecare
        self.active = [activul(x) for x in self.S]
        self.fin_long = {}
        azi = min(self.ora_max // 24, Z - 1)
        for m, r in self.inloc.items():                      # activul de bază: în univers cu volumul de azi al contractului, la costul și finanțarea lui obișnuite, numai înaintea contractului
            z = np.flatnonzero(self.med[:, r] >= TRECERE_USD)
            pana = int(z[0]) if len(z) else Z
            self.med[:, m] = 0
            self.med[int(self.t0[m]) // 24 + INCALZIRE_ZILE:pana, m] = self.med[azi, r]
            x = self.zi["spread"][pana:, r]
            x = x[np.isfinite(x)]
            self.cost[:, m] = (6.0 + (float(np.median(x)) if len(x) else 7.8) / 2) / 1e4
            f = self.fin[r][max(pana * 24 - int(self.t0[r]), 0):]
            f = f[np.isfinite(f)]
            self.fin_long[m] = float(f.mean()) if len(f) else 0.0

    def in_univers(self, u: dict) -> np.ndarray:
        """zile × piețe: piața e în universul regulii în ziua aceea (după zilele încheiate înaintea ei)."""
        N = len(self.S)
        ok = np.zeros((self.zile, N), bool)
        cl = u["clasa"]
        for m in range(N):
            k = self.clase[m]
            if k == "monede" and cl in ("toate", "mari", "mici"):
                ok[:, m] = (self.loc[:, m] <= (20 if cl == "mari" else 100)) & (self.loc[:, m] > (20 if cl == "mici" else 0))
            elif in_clasa(cl, k, 1) and (cl in CU_ACTIV or not self.activ[m]):
                ok[:, m] = True
        ok &= self.med >= u["volum_min_usd"]
        if cl in CU_ACTIV:                                   # un singur contract pe același lucru în fiecare zi: cel Kraken cu volum mai mare; fără el, activul de bază
            for a in set(self.active):
                j = [m for m in range(N) if self.active[m] == a and ok[:, m].any()]
                if len(j) > 1:
                    x = np.where(ok[:, j], self.med[:, j] * np.where(self.activ[j], 1e-9, 1.0), -1.0)
                    ok[:, j] &= np.arange(len(j)) == x.argmax(axis=1)[:, None]
        if ok.sum(1).max(initial=0) > u["cel_mult_piete"]:
            x = np.where(ok, self.med, -1.0)
            o = np.argsort(-x, axis=1, kind="stable")
            r = np.empty_like(o)
            np.put_along_axis(r, o, np.broadcast_to(np.arange(N), o.shape), axis=1)
            ok &= r < u["cel_mult_piete"]
        return ok

    # ---------- seriile ----------
    def _tine(self, cheie, f):
        x = self._memorie.get(cheie)
        if x is None:
            x = f()
            self._octeti += x.nbytes
            if self._octeti > MEMORIE_SERII:                 # o simulare folosește câteva serii; restul se poate socoti din nou
                self._memorie.clear()
                self._octeti = x.nbytes
            self._memorie[cheie] = x
        return x

    def ore(self, m):
        return int(self.t0[m]) + np.arange(len(self.c[m]))

    def _zilnic(self, x, m, intarziere=2):
        """O coloană zilnică, pe orele pieței: ultima zi încheiată, știută cu `intarziere` ore după miezul nopții UTC."""
        k = (self.ore(m) + 1 - intarziere) // 24 - 1
        return np.where(k >= 0, x[np.maximum(k, 0)], np.nan).astype("f4")

    def _sume(self, x):
        return np.r_[0.0, np.cumsum(np.asarray(x, "f8"))]

    def randamente(self, m):
        def f():
            r = np.zeros(len(self.c[m]))
            r[1:] = np.diff(np.log(self.c[m].astype("f8")))
            return r
        return self._tine(("r", m), f)

    def _abatere(self, m, w, minim):
        """Abaterea mișcărilor pe oră din ultimele w ore, până la bara fiecăreia inclusiv."""
        r = self.randamente(m)
        a, b = self._sume(r), self._sume(r * r)
        i = np.arange(1, len(r) + 1)
        j = np.maximum(i - w, 0)
        n = i - j
        v = (b[i] - b[j]) / n - ((a[i] - a[j]) / n) ** 2
        return np.where(n >= minim, np.sqrt(np.maximum(v, 0)), np.nan)

    def finantare_cost(self, m):
        """Cât plătește LONG în fiecare oră; unde nu se știe: 0,01% la 8 ore. (La SHORT, necunoscutul nu aduce nimic: vezi calcul.)"""
        def f():
            x = self.fin[m]
            e = self.zi["fin_zi"][np.minimum(self.ore(m) // 24, self.zile - 1), m] / 24
            return np.where(np.isfinite(x), x, e).astype("f4")
        return self._tine(("fc", m), f)

    def piata(self):
        """Partea monedelor (primele 100) care au urcat în 24 de ore, pe fiecare oră."""
        def f():
            sus, toate = np.zeros(self.ora_max), np.zeros(self.ora_max)
            for m in range(len(self.S)):
                if self.clase[m] != "monede" or not (self.loc[:, m] <= 100).any():
                    continue
                g = self.ore(m)
                x = self.serie("pret_schimbare_24h", m)
                ok = np.isfinite(x) & (self.loc[(g + 1) // 24, m] <= 100)
                sus[g[ok]] += x[ok] > 0
                toate[g[ok]] += 1
            return np.where(toate >= 10, sus / np.maximum(toate, 1), np.nan).astype("f4")
        return self._tine("piata", f)

    def _global(self, x, t0, m):
        g = self.ore(m) - t0
        y = np.full(len(g), np.nan, "f4")
        ok = (g >= 0) & (g < len(x))
        y[ok] = x[g[ok]]
        return y

    def serie(self, nume: str, m: int) -> np.ndarray:
        return self._tine((nume, m), lambda: self._serie(nume, m).astype("f4"))

    def _serie(self, nume, m):  # noqa: C901 — o listă, câte un rând de serie
        c, n = self.c[m], len(self.c[m])
        i = np.arange(n)
        if self.activ[m] and nume.startswith(NUMAI_CONTRACT):
            return np.full(n, np.nan)                        # volumul, finanțarea și vârsta sunt ale contractului, nu ale activului de bază
        with np.errstate(all="ignore"):
            if nume.startswith("pret_schimbare_"):
                x = nume.rsplit("_", 1)[1]
                w = int(x[:-1]) * (24 if x[-1] == "z" else 1)
                y = np.full(n, np.nan)
                y[w:] = c[w:].astype("f8") / c[:-w] - 1 if n > w else 0
                return y
            if nume.startswith("pret_abateri_"):
                w = int(nume.rsplit("_", 1)[1][:-1])
                y = np.full(n, np.nan)
                if n > w:
                    y[w:] = np.abs(np.log(c[w:].astype("f8") / c[:-w])) / np.maximum(self._abatere(m, LUNA, MIN_ISTORIC)[:-w] * w ** .5, 1e-9)
                return y
            if nume in ("volum_1h_raport", "volum_24h_raport"):
                w = 1 if nume == "volum_1h_raport" else 24
                a, e = self._sume(self.v[m]), i + 1
                acum = (a[e] - a[np.maximum(e - w, 0)]) / w
                j, k = np.maximum(e - w - LUNA, 0), np.maximum(e - w, 0)
                return np.where(k - j >= MIN_ISTORIC, acum / np.maximum((a[k] - a[j]) / np.maximum(k - j, 1), 1.0), np.nan)
            if nume == "volatilitate_24h":
                return self._abatere(m, 24, 24) * 24 ** .5
            if nume == "volatilitate_raport":
                y = np.full(n, np.nan)
                if n > 24:
                    y[24:] = self._abatere(m, 24, 24)[24:] / np.maximum(self._abatere(m, LUNA, MIN_ISTORIC)[:-24], 1e-9)
                return y
            if nume.startswith("distanta_"):
                import pandas as pd
                fel, z = nume.split("_")[1:]
                w = int(z[:-1]) * 24
                s = pd.Series(self.h[m] if fel == "max" else self.l[m]).rolling(w, min_periods=w)
                return c / (s.max() if fel == "max" else s.min()).to_numpy() - 1
            if nume.startswith("finantare_"):
                e = self.zi["fin_zi"][:, m].astype("f8")
                real = self.fin[m].astype("f8")
                w = {"acum": 1, "24h": 24, "7z": 168}[nume.split("_")[1]]
                if w == 168:
                    s = np.r_[0.0, np.cumsum(np.nan_to_num(e))]
                    cate = np.r_[0, np.cumsum(np.isfinite(e))]
                    k = np.arange(1, len(e) + 1)
                    j = np.maximum(k - 7, 0)
                    e = np.where(cate[k] - cate[j] == 7, s[k] - s[j], np.nan)
                est = self._zilnic(e / 24 if w == 1 else e, m, 0)                          # finanțările zilei se știu pe măsură ce se plătesc
                s, q = self._sume(np.nan_to_num(real)), np.r_[0, np.cumsum(np.isfinite(real))]
                j = np.maximum(i + 1 - w, 0)
                adev = np.where(q[i + 1] - q[j] >= .9 * w, (s[i + 1] - s[j]) * w / np.maximum(q[i + 1] - q[j], 1), np.nan)
                return np.where(np.isfinite(adev), adev, est)
            if nume == "prima" or nume == "raport_long":
                return self._zilnic(self.zi[nume][:, m], m)
            if nume.startswith("pozitii_deschise_"):
                o = self.zi["oi"][:, m].astype("f8")
                w = 1 if nume.endswith("24h") else 7
                y = np.full(len(o), np.nan)
                y[w:] = np.where(o[:-w] > 0, o[w:] / o[:-w] - 1, np.nan)
                return self._zilnic(y, m)
            if nume == "lichidari_raport":
                import pandas as pd
                x = pd.Series(self.zi["lichidari"][:, m].astype("f8"))
                return self._zilnic((x / x.rolling(30, min_periods=20).mean().shift(1).clip(lower=1e-12)).to_numpy(), m)
            if nume == "agresori_net":
                g = self.ore(m)
                u = np.bincount(g // 24, self.v[m] / np.maximum(c, 1e-30), minlength=self.zile)[:self.zile]
                return self._zilnic(np.clip(np.where(u > 0, self.zi["agresor"][:, m] / np.maximum(u, 1e-30), np.nan), -1, 1), m)
            if nume.startswith("btc_schimbare_"):
                b = self.nr[BTC]
                return self._global(self.serie("pret" + nume[3:], b), int(self.t0[b]), m)
            if nume == "piete_care_urca_24h":
                return self._global(self.piata(), 0, m)
            if nume == "varsta_zile":
                return i / 24 + (1000 if self.t0[m] < 72 else 0)                          # cele de la începutul istoricului sunt mai vechi decât se vede
            if nume == "ora":
                return (self.ore(m) + 1) % 24
            if nume == "ziua":
                return ((self.ore(m) + 1) // 24 + 1) % 7                                  # 22.03.2022 a fost marți
        raise KeyError(nume)

    def fata_de(self, serie: str, m: int, fel: str, unde: np.ndarray) -> np.ndarray:
        """Seria comparată cu trecutul ei, numai la barele `unde` (numere de bare ale pieței)."""
        x = self.serie(serie, m)
        if fel == "valoare":
            return x[unde]
        if fel == "z30":
            ok = np.isfinite(x)
            y = np.where(ok, x, 0).astype("f8")
            a, b, q = self._sume(y), self._sume(y * y), np.r_[0, np.cumsum(ok)]
            i, j = unde + 1, np.maximum(unde + 1 - LUNA, 0)
            n = np.maximum(q[i] - q[j], 1)
            med = (a[i] - a[j]) / n
            s = np.sqrt(np.maximum((b[i] - b[j]) / n - med ** 2, 0))
            return np.where((n >= MIN_ISTORIC) & (s > 1e-12), (x[unde] - med) / np.maximum(s, 1e-12), np.nan)
        y = np.full(len(unde), np.nan)                       # procent90: locul între valorile din ultimele 90 de zile, luate din 8 în 8 ore
        for a in range(0, len(unde), 20_000):
            u = unde[a:a + 20_000]
            j = u[:, None] - 8 * np.arange(1, 271)[None, :]
            v = np.where(j >= 0, x[np.maximum(j, 0)], np.nan)
            q = np.isfinite(v).sum(1)
            with np.errstate(invalid="ignore"):
                y[a:a + 20_000] = np.where((q >= 90) & np.isfinite(x[u]), ((v < x[u][:, None]).sum(1) + .5 * (v == x[u][:, None]).sum(1)) / np.maximum(q, 1), np.nan)
        return y

    def cu_istoric(self) -> list:
        """Seriile care au destule date în panoul de acum."""
        from .limbaj import SERII
        fara = {n for n, z in (("prima", "prima"), ("pozitii_deschise_schimbare_24h", "oi"), ("pozitii_deschise_schimbare_7z", "oi"), ("raport_long", "raport_long"), ("lichidari_raport", "lichidari"), ("agresori_net", "agresor"))
                if np.isfinite(self.zi[z]).sum() < 5000}
        return [s for s in SERII if s not in fara]
