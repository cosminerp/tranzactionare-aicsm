"""Datele de care se hrănesc simțurile făcute din bare: lista piețelor, barele de 5 minute (din arhiva T1 sau din clipa vie), orele, abaterea așteptată, factorul clasei, beta și țintele
comune tuturor creierelor.

Forma: tablouri [timp, piețe]. Rândul k al barelor = cele 5 minute care se termină la t[k]; tot ce poartă indicele k era știut la t[k] (pozițiile deschise și rapoartele: fotografia făcută cu
cel puțin un minut înainte; în arhivă, cea de la t[k] − 5 minute). Ferestrele de cel mult o zi se socotesc din barele de 5 minute care se termină la t; cele mai lungi, din orele întregi încheiate
până la t. Așa, la orice minut viu și la orice rând din istoric se face aceeași socoteală, cu aceleași funcții.

Prețul corect = ultima tranzacție a contractului de pe Binance; pe Kraken ultimul preț al monedelor mici e vechi."""
from __future__ import annotations

import datetime as _dt
import json
import os
from pathlib import Path

import numpy as np

from .. import comun as C
from . import listele, tot

PIETE_F = Path(__file__).resolve().parents[1] / "piete.json"
PROFIL_F = Path(__file__).with_name("profil.json")
BARA_S, ORA_S, SAPT_S = 300, 3600, 604800
B_ZI, H_ZI = 288, 24
INVERSE = frozenset({"PF_SOXSUSD"})                          # urcă atunci când piața ei coboară: nu intră în factor
LIPSA2, LIPSA4 = -32768, -2_000_000_000

# câmpurile unei bare, ca în arhiva T1: nume -> (tipul întreg, unitatea). Mărimile rare (volum, tranzacții, abatere) sunt logaritmate în arhivă; `desface` le întoarce.
CAMPURI = {"c": ("i4", 1e-6), "ok": ("u1", 1), "o": ("i2", 1e-5), "h": ("i2", 2e-5), "l": ("i2", 2e-5), "v": ("i2", 1 / 200), "b": ("u1", 1 / 250), "n": ("i2", 1 / 50), "s": ("i2", 1 / 100), "r1": ("i2", 1e-5),
           "v1": ("u1", 1 / 250), "b1": ("u1", 1 / 250), "vx": ("u1", 1 / 250), "m1": ("i2", 1e-5), "oi": ("i4", 1e-5), "ga": ("i2", 1 / 2000),
           "ph": ("i2", 1e-5), "pl": ("i2", 1e-5), "pc": ("i2", 1e-5), "sc": ("i2", 1e-5), "sv": ("i2", 1 / 200), "sb": ("u1", 1 / 250), "fr": ("i2", 1e-6), "fh": ("u1", 1), "fa": ("i2", 1)}
# c ln prețul la sfârșit; ok minute cu lumânare (poate fi și fără nicio tranzacție: un contract înghețat); o deschiderea față de închiderea dinainte; h, l cât de sus / jos față de închidere; v USD; b partea cumpărătorilor grăbiți; n tranzacții;
# s abaterea din minutele dinăuntru; r1, v1, b1 ultimul minut (mișcare, parte din volum, cumpărători); vx minutul cel mai plin; m1 mișcarea primului minut; oi ln pozițiile deschise (contracte);
# ga ln(conturi LONG / conturi SHORT); ph, pl, pc prima (sus, jos, sfârșit); sc ln(spot/contract); sv, sb spotul; fr ultima finanțare decontată și aflată (pe decontare), fh intervalul ei (ore), fa câte
# minute au trecut de la ea. `ta` și `tp` (conturile mari) din arhivă nu se folosesc: pe viu cer cheie.
ZERO_LIPSA = {"ok", "v", "n", "sv", "s", "fh", "o", "h", "l", "r1", "m1"}            # lipsa lor se scrie 0, ca pe viu; prețul (`c`) spune dacă piața există


# ---------- piețele ----------
def piete(cale=None) -> list:
    return C.citeste_piete(cale or PIETE_F)


def _zi(s, implicit):
    return implicit if not s else C.t_utc(s)


def fisa(P: list) -> dict:
    """Partea statică a piețelor, ca tablouri, în ordinea dată (oricare submulțime din `piete`)."""
    cl = C.clase(P)
    n = {b: i for i, b in enumerate(p["baza"] for p in P)}
    return {"simbol": [p["simbol"] for p in P], "clasa": cl, "grup": np.array([0, 1, 2, 1])[cl], "invers": np.array([p["simbol"] in INVERSE for p in P]), "spot": np.array([bool(p.get("are_spot")) for p in P]),
            "dublura": np.array(["dublura" in p for p in P]), "de_la": np.array([_zi(p.get("de_la"), 0) for p in P], np.int64), "pana_la": np.array([_zi(p.get("pana_la"), 1 << 40) for p in P], np.int64),
            "listata": np.array([_zi(p.get("listata"), 0) for p in P], np.int64), "btc": n.get("BTC", -1), "eth": n.get("ETH", -1)}


def vii(F: dict, t) -> np.ndarray:
    """[timp, piețe]: contractul exista pe Kraken în ziua aceea (de a doua zi după pornire până în ziua scoaterii)."""
    t = np.asarray(t, np.int64)[:, None]
    return (t >= F["de_la"] + C.ZI) & (t < F["pana_la"])


# ---------- întregi <-> numere ----------
def desface(nume, x) -> np.ndarray:
    """Întregii arhivei → float32 (float64 la preț), cu NaN la lipsă; volumul, tranzacțiile și abaterea ies nelogaritmate."""
    tip, u = CAMPURI[nume]
    x = np.asarray(x)
    if tip == "i4":
        y = x * u
        y[x <= LIPSA4 // 2] = np.nan
        return y if nume == "c" else y.astype("f4")
    y = x.astype("f4") * np.float32(u)
    if nume in ("v", "n", "sv", "s"):
        y = np.expm1(y)
        if nume == "s":
            y *= np.float32(1e-5)
    if tip == "i2":
        y[x == LIPSA2] = np.nan
    return y


def _q(x, scara, lo=-32767, hi=32767):
    y = np.rint(np.nan_to_num(np.asarray(x, "f8") * scara, nan=0.0, posinf=hi, neginf=lo))
    return np.clip(y, lo, hi)


# ---------- arhiva T1 ----------
def _scoate(z, k):
    """Un câmp din fișierul arhivei: octeți pe planuri, uneori diferențe (vezi date_t1.pune)."""
    _n, f, t = k.split("|")
    b = z[k]
    a = b if b.ndim == 1 else np.ascontiguousarray(b.T).view("<" + t).ravel()
    return np.cumsum(a.astype("i8")) if f == "d" else a


def finantare_la(T, ore, rata, t):
    """Pentru fiecare clipă t (secunde): ultima finanțare decontată și aflată până atunci (în milionimi, pe decontare), intervalul ei în ore și câte minute au trecut de la ea. Se află la cinci minute
    după decontare. T, ore, rata: decontările, în ordinea timpului. Aceeași funcție pentru arhivă și pe viu."""
    t = np.asarray(t, np.int64)
    n = len(t)
    fr, fh, fa = np.full(n, LIPSA2, "i2"), np.zeros(n, "u1"), np.full(n, LIPSA2, "i2")
    if not len(T):
        return fr, fh, fa
    T = np.asarray(T, "f8").astype("i8") // 60 * 60          # decontarea e trecută cu câteva milisecunde după oră
    h, r = np.asarray(ore, "f8"), np.asarray(rata, "f8")
    i = np.searchsorted(T, t - BARA_S, "right") - 1
    a = (i >= 0) & (t - T[np.maximum(i, 0)] <= 2 * C.ZI)     # nicio decontare de două zile: nu mai știm nimic
    i = i[a]
    fr[a], fh[a], fa[a] = _q(r[i], 1e6), np.clip(np.where(h[i] > 0, h[i], 8.0), 1, 24), (t[a] - T[i]) // 60
    return fr, fh, fa


def fisiere_t1(dosar, simbol, t_a, t_b) -> list:
    d = Path(dosar)
    ani = range(_dt.datetime.fromtimestamp(t_a, _dt.timezone.utc).year, _dt.datetime.fromtimestamp(t_b - 1, _dt.timezone.utc).year + 1)
    L = [d / "b5" / str(a) / f"{simbol}.npz" for a in ani]
    if t_b > C.t_utc("2026-10-01"):
        L.append(d / "b5T" / f"{simbol}.npz")
    return [f for f in L if f.exists()]


def citeste_t1(dosar, simbol, t_a, t_b, deschide=None, viu=False) -> dict | None:
    """Barele unui simbol care se termină în (t_a, t_b], în întregi. Luna de probă e refuzată fără amprenta protocolului."""
    C.pazeste([t_b - 1], deschide, viu)
    n = (t_b - t_a) // BARA_S
    t = t_a + BARA_S * (1 + np.arange(n, dtype="i8"))
    d, gasit = {k: np.full(n, LIPSA4 if tip == "i4" else LIPSA2 if tip == "i2" and k not in ZERO_LIPSA else 0, tip) for k, (tip, _u) in CAMPURI.items()}, False
    fin = []
    for f in fisiere_t1(dosar, simbol, t_a, t_b):
        with np.load(f, allow_pickle=False) as z:
            N = {k.split("|")[0]: k for k in z.files}
            i0 = (int(z[N["t0"]][0]) // 1000 - t_a) // BARA_S
            m = len(z[N["ok"]])
            a, b = max(0, -i0), min(m, n - i0)
            if b <= a:
                continue
            gasit, S, T = True, slice(a, b), slice(i0 + a, i0 + b)
            for k in CAMPURI:
                if k in N:
                    x = _scoate(z, N[k])[S]
                    if k == "ga":
                        x = np.where(x < -30000, LIPSA2, x)
                    elif k in ("ph", "pl", "pc"):
                        x = np.where(z[N["pr_ok"]][S] > 0, x, LIPSA2)
                    d[k][T] = x
            if "sc" in N:                                    # fără lumânare spot: fără volum spot
                d["sv"][T] = np.where(d["sc"][T] == LIPSA2, 0, d["sv"][T])
            if "fin_t" in N:
                fin.append(np.stack([z[N["fin_t"]] / 1000.0, z[N["fin_h"]], z[N["fin_r"]]]))
    if fin:
        x = np.concatenate(fin, 1)
        d["fr"], d["fh"], d["fa"] = finantare_la(*x[:, np.argsort(x[0], kind="stable")], t)
    return d if gasit else None


class Magazie:
    """Barele unei perioade, pe disc: un fișier .npy pe câmp, [piețe, bare], întregi, citit prin mapare. Se face o dată din arhiva T1 (`construieste`) și se citește pe felii de timp (`felie`)."""

    def __init__(self, dosar):
        self.d = Path(dosar)
        q = json.loads((self.d / "fisa.json").read_text(encoding="utf-8"))
        self.t_a, self.t_b, self.index = q["t_a"], q["t_b"], np.array(q["piete"])      # index = locul fiecărei piețe în piete.json
        P = piete()
        self.P = [P[i] for i in self.index]
        if [p["simbol"] for p in self.P] != q["simboluri"]:
            raise ValueError("magazia a fost făcută pentru altă listă de piețe")
        self.F = fisa(self.P)
        self.x = {k: np.load(self.d / f"{k}.npy", mmap_mode="r") for k in CAMPURI}
        self.n = (self.t_b - self.t_a) // BARA_S

    @staticmethod
    def construieste(dosar, t1, t_a, t_b, deschide=None, viu=False, spune=None):
        d = Path(dosar)
        d.mkdir(parents=True, exist_ok=True)
        P = piete()
        n = (t_b - t_a) // BARA_S
        ales = [i for i, p in enumerate(P) if p.get("binance") and "dublura" not in p and _zi(p.get("de_la"), 0) < t_b and _zi(p.get("pana_la"), 1 << 40) > t_a and fisiere_t1(t1, p["binance"], t_a, t_b)]
        X = {k: np.lib.format.open_memmap(d / f"{k}.npy", "w+", tip, (len(ales), n)) for k, (tip, _u) in CAMPURI.items()}
        for j, i in enumerate(ales):
            r = citeste_t1(t1, P[i]["binance"], t_a, t_b, deschide, viu)
            for k in CAMPURI:
                X[k][j] = r[k] if r is not None else (LIPSA4 if CAMPURI[k][0] == "i4" else 0 if k in ZERO_LIPSA or CAMPURI[k][0] == "u1" else LIPSA2)
            if spune and j % 50 == 49:
                spune(f"{j + 1} din {len(ales)} piețe")
        for x in X.values():
            x.flush()
        (d / "fisa.json").write_text(json.dumps({"t_a": int(t_a), "t_b": int(t_b), "piete": ales, "simboluri": [P[i]["simbol"] for i in ales]}), encoding="utf-8")
        return Magazie(d)

    def felie(self, t_de, t_pana, campuri=CAMPURI) -> dict:
        """Barele care se termină în (t_de, t_pana], ca numere [bare, piețe]; ce cade în afara magaziei e lipsă. Cheia "t" = sfârșitul fiecărei bare."""
        a, b = (t_de - self.t_a) // BARA_S, (t_pana - self.t_a) // BARA_S
        a2, b2 = min(max(a, 0), self.n), max(min(b, self.n), 0)
        o = {"t": t_de + BARA_S * (1 + np.arange(b - a, dtype="i8"))}
        for k in campuri:
            y = desface(k, np.asarray(self.x[k][:, a2:b2])).T
            if a2 != a or b2 != b:
                z = np.full((b - a, y.shape[1]), 0 if k in ZERO_LIPSA else np.nan, y.dtype)
                z[a2 - a:b2 - a] = y
                y = z
            o[k] = y
        return o


# ---------- cât de agitată e de obicei ora aceasta ----------
CAP5, CAP60 = 0.10, 0.25                                     # o săritură mai mare de atât nu strică abaterea pe zilele următoare
_PROFIL: dict = {}


def _vara(t):
    """Ora de vară la New York, pentru secunde UTC (din a doua duminică din martie până în prima din noiembrie, 2:00 ora locului)."""
    zi = np.asarray(t, np.int64) // C.ZI
    an = (np.datetime64(0, "D") + zi).astype("M8[Y]").astype(int) + 1970
    o = np.zeros(zi.shape, bool)
    for a in np.unique(an):
        m, n = C.t_utc(f"{a}-03-08") // C.ZI, C.t_utc(f"{a}-11-01") // C.ZI
        m, n = m + (6 - (m + 3) % 7) % 7, n + (6 - (n + 3) % 7) % 7
        o |= (an == a) & (np.asarray(t) >= m * C.ZI + 7 * 3600) & (np.asarray(t) < n * C.ZI + 6 * 3600)
    return o


def profil(cale=None) -> np.ndarray:
    """[3 grupuri, 2016 bare ale săptămânii] de câte ori e mai mare dispersia decât media săptămânii. Învățat numai din perioada de învățat; monedele după ora UTC, celelalte după ora de la New York."""
    k = str(cale or PROFIL_F)
    if k not in _PROFIL:
        try:
            q = np.array(json.loads(Path(k).read_text(encoding="utf-8"))["profil"], "f8")
        except OSError:
            q = np.ones((3, 672))
        x = np.repeat(q, 3, 1)
        _PROFIL[k] = x / x.mean(1, keepdims=True)
    return _PROFIL[k]


def _loc_sapt(t, grup):
    """Locul barei care se termină la t în săptămâna ei (0 = luni 00:00–00:05), pe ora grupului."""
    t = np.asarray(t, np.int64)
    if grup:
        t = t - np.where(_vara(t), 4, 5) * 3600
    return ((t - BARA_S + 3 * C.ZI) % SAPT_S) // BARA_S


def profil_la(t) -> np.ndarray:
    """[bare, 3]: profilul fiecărei bare care se termină la t."""
    q = profil()
    return np.stack([q[g][_loc_sapt(t, g)] for g in range(3)], 1)


def profil_inainte(t) -> np.ndarray:
    """[n, 3, 5]: suma profilului pe barele de după t, până la fiecare orizont."""
    q, o = profil(), np.empty((len(t), 3, C.H))
    for g in range(3):
        x = np.concatenate([[0.0], np.cumsum(np.concatenate([q[g], q[g][:B_ZI + 1]]))])
        a = _loc_sapt(np.asarray(t) + BARA_S, g)
        for j, h in enumerate(C.ORIZONTURI):
            o[:, g, j] = x[a + h // 5] - x[a]
    return o


# ---------- orele întregi ----------
CAMP_ORE = ("c", "r", "sus", "jos", "rv", "ab", "nb", "qv", "bq", "nt", "sv", "sq", "oi", "ga", "pr", "sc", "fz")
# c ln prețul la sfârșitul orei; r mișcarea orei; sus, jos vârful și groapa (ln); rv suma pătratelor mișcărilor pe 5 minute; ab suma mărimilor lor; nb bare cu tranzacții; qv, bq USD tranzacționați și
# cumpărați grăbit; nt tranzacții; sv, sq la fel pe spot; oi, ga la sfârșitul orei; pr prima medie (fără ultima bară, care se află abia după un minut); sc spotul față de contract, media orei; fz ultima finanțare, pe zi


def pe_ore(B) -> tuple:
    """Barele B (din `Magazie.felie`; prima e numai prețul dinainte) → (sfârșitul orelor [K], {câmp: [K, piețe]}). O bară stă la ora de ceas în care se termină."""
    t = B["t"]
    ora = -(-t[1:] // ORA_S) * ORA_S
    a = np.flatnonzero(np.r_[True, ora[1:] != ora[:-1]])
    z = np.r_[a[1:], len(ora)] - 1
    S = lambda x: np.add.reduceat(x, a, axis=0)
    c, ok = B["c"], np.nan_to_num(B["n"][1:]) > 0
    r5 = c[1:] - c[:-1]
    r5 = np.where(np.isfinite(r5), r5, 0.0)
    v, b, sv, sb = (np.nan_to_num(B[k][1:].astype("f8")) for k in ("v", "b", "sv", "sb"))
    with np.errstate(all="ignore"):
        med = lambda x: S(np.nan_to_num(x.astype("f8"))) / S(np.isfinite(x).astype("f8"))
        o = {"c": c[1:][z], "sus": np.fmax.reduceat(c[1:] + B["h"][1:], a, axis=0), "jos": np.fmin.reduceat(c[1:] - B["l"][1:], a, axis=0), "rv": S(np.minimum(r5 ** 2, CAP5 ** 2)), "ab": S(np.abs(r5)),
             "nb": S(ok.astype("f8")), "qv": S(v), "bq": S(v * b), "nt": S(np.nan_to_num(B["n"][1:].astype("f8"))), "sv": S(sv), "sq": S(sv * sb), "oi": B["oi"][1:][z], "ga": B["ga"][1:][z],
             "pr": med(np.where((t[1:] % ORA_S == 0)[:, None], np.nan, B["pc"][1:])), "sc": med(B["sc"][1:]), "fz": (B["fr"][1:] * 24 / np.maximum(B["fh"][1:], 1))[z]}
        o["r"] = o["c"] - np.concatenate([c[:1], o["c"][:-1]])
    o["rv"], o["ab"] = (np.where(np.isfinite(o["c"]), o[k], np.nan) for k in ("rv", "ab"))
    return ora[a], {k: o[k].astype("f8" if k in ("c", "sus", "jos") else "f4") for k in CAMP_ORE}


# ---------- ce se socotește o dată pe zi ----------
LUNA_H, SURATE, RO0, GREU0 = 672, 10, 0.6, 48.0              # 28 de zile de ore; câte surate; legătura presupusă a unei piețe noi și câte ore cântărește presupunerea
MIN_FACTOR = 3                                               # sub atâtea piețe nu există un factor al clasei
PODEA = 0.3                                                  # o piață aproape nemișcată nu cântărește în factor mai mult decât una de trei ori mai liniștită decât mijlocul clasei


def _dispersii(v7, n7, v28, n28, vr, nr):
    """Dispersia pe bară din ultimele 7 și 28 de zile, cu înlocuitori pentru piețele tinere, și cât din ea rămâne la scara orei (monedele mici sar între cumpărare și vânzare)."""
    with np.errstate(all="ignore"):
        a = np.where(n7 >= 24, v7 / n7, np.nan)
        b = np.where(n28 >= 168, v28 / n28, a)
        k = (vr + 48.0) / (nr + 48.0)                        # raportul dispersiilor, strâns spre 1 cu două zile
    return a, b, np.clip(k, 0.4, 1.5)


class Ziua:
    """Ce e la fel toată ziua UTC: cât cântărește fiecare piață în factorul clasei, beta ei față de factor, cât de legată e de el, suratele ei. Numai din orele încheiate până la 00:00."""

    def __init__(self, ot, O, F, d0):
        i = np.searchsorted(ot, d0, "right")
        a = np.searchsorted(ot, d0 - LUNA_H * ORA_S, "right")
        M, G = len(F["simbol"]), 3
        self.d0 = int(d0)
        self.beta, self.ro, self.sig = np.zeros(M), np.zeros(M), np.full(M, np.nan)
        self.W, self.w, self.sf = np.zeros((M, M), "f4"), np.zeros(M), np.ones(G)      # sf: abaterea factorului pe o oră
        self.ore = slice(a, max(i, a))                       # orele din care s-a socotit
        self.z = self.e = np.full((max(i - a, 0), M), np.nan)      # mișcările lor, în abateri: întregi și fără factor; NaN = nu se știu
        if i <= a:
            return
        r, rv, nb = O["r"][a:i].astype("f8"), O["rv"][a:i].astype("f8"), O["nb"][a:i]
        p = profil_la(ot[a:i])[:, F["grup"]] * 12
        ok = np.isfinite(rv)
        s7 = ot[a:i] > d0 - 168 * ORA_S
        v7 = np.where(ok[s7], rv[s7], 0).sum(0) / np.maximum(np.where(ok[s7], p[s7], 0).sum(0), 1e-9)
        n7 = ok[s7].sum(0)
        self.sig = np.where(n7 >= 24, np.sqrt(np.maximum(v7, 1e-10)), np.nan)          # abaterea obișnuită pe 5 minute
        plin = np.where(s7.any(), nb[s7].sum(0) / 12 / np.maximum(n7, 1), 0)           # partea barelor cu tranzacții
        viu = vii(F, [d0])[0] & np.isfinite(self.sig) & (plin >= .8) & ~F["invers"] & ~F["dublura"]
        sg = np.where(np.isfinite(self.sig), self.sig, 1.0)
        z = np.where(np.isfinite(r) & np.isfinite(self.sig), np.clip(r / (sg * 12 ** .5), -8, 8), 0.0)      # orele, în abateri
        val = np.isfinite(r) & np.isfinite(self.sig)
        f = np.zeros((len(r), G))
        for g in range(G):
            m = viu & (F["grup"] == g)
            if m.sum() >= MIN_FACTOR:
                self.w[m] = 1 / np.maximum(sg[m], PODEA * np.median(sg[m]))
                f[:, g] = ((z * sg)[:, m] * self.w[m]).sum(1) * 12 ** .5 / np.maximum((val[:, m] * self.w[m]).sum(1), 1e-9)
        sf = np.sqrt((f ** 2).mean(0))
        self.sf = np.where(sf > 0, sf, 1.0)
        F1 = f[:, F["grup"]]                                 # factorul fiecărei piețe
        x = z * sg * 12 ** .5
        are = sf[F["grup"]] > 0
        sxx, sxy, n = (np.where(val, F1, 0) ** 2).sum(0), (x * F1).sum(0), val.sum(0)
        q = np.where(are, sf[F["grup"]] ** 2, 1.0)
        b0 = np.where(F["invers"], -1, 1) * RO0 * sg * 12 ** .5 / np.sqrt(q)
        self.beta = np.where(are, np.where(np.isfinite(self.sig), np.clip((sxy + GREU0 * b0 * q) / (sxx + GREU0 * q), -4, 4), np.where(F["invers"], -1.0, 1.0)), 0.0)      # sub o zi de istorie: cât factorul
        syy = (x ** 2).sum(0)
        self.ro = np.where(are & (n >= 24), sxy / np.sqrt(np.maximum(sxx * syy, 1e-30)), 0.0)
        # suratele: piețele ale căror mișcări proprii (fără factor) au mers cel mai strâns împreună
        e = np.where(val, x - self.beta * F1, 0.0) / (sg * 12 ** .5)
        self.z, self.e = np.where(val, z, np.nan), np.where(val, e, np.nan)
        e /= np.maximum(np.sqrt((e ** 2).mean(0)), 1e-9)
        k = np.flatnonzero(viu & (n >= 168))
        if len(k) > SURATE:
            cor = (e[:, k].T @ e) / np.maximum(np.minimum(n[k][:, None], n[None]), 1)  # [surate posibile, piețe]
            cor[np.arange(len(k)), k] = -1
            cor = np.where(np.isfinite(self.sig) & (n >= 72), cor, 0)
            loc = np.argpartition(-cor, SURATE, 0)[:SURATE]
            c = np.maximum(np.take_along_axis(cor, loc, 0), 0) ** 2
            tot = c.sum(0)
            W = np.zeros((M, M), "f4")
            for j in range(SURATE):
                W[np.arange(M), k[loc[j]]] += np.where(tot > 1e-6, c[j] / np.maximum(tot, 1e-9), 0)
            self.W = W


# ---------- rândurile cerute ----------
FER = (12, B_ZI)                                             # ferestrele abaterii din bare: ora și ziua
# cât cântăresc ora, ziua, săptămâna și luna în dispersia așteptată, pe orizonturi; cât din raportul dispersiilor se aplică; scara. Potrivite pe ianuarie–iunie 2026 (perioada de învățat) și rotunjite;
# mărfurile, prea puține atunci, le împrumută pe ale monedelor. [grup] = (amestecul [5, 4], raportul [5], scara [5])
_MONEDE = (np.array([[.60, .25, .15, 0], [.60, .25, .05, .10], [.42, .40, .05, .13], [.35, .35, .05, .25], [.20, .15, .10, .55]]), np.array([.7, .9, 1.1, 1.2, 1.0]), np.array([1.16, 1.10, 1.08, 1.09, 1.05]))
_ACTIUNI = (np.array([[.80, .20, 0, 0], [.80, .20, 0, 0], [.75, .20, .05, 0], [.65, .25, .05, .05], [.30, .05, .05, .60]]), np.array([.2, .1, 0, .3, .5]), np.array([1.09, 1.06, 1.12, 1.10, 1.08]))
AMESTEC = (_MONEDE, _ACTIUNI, _MONEDE)
S_MIN = 1.5e-4                                               # abaterea pe 5 minute nu se socotește sub 1,5 pb


def _abatere(v1h, v1z, v7, v28, vr, inainte, grup):
    """Abaterea așteptată pe cele cinci orizonturi [R, coloane, 5]: amestecul dispersiilor pe bară, ori profilul barelor care urmează. grup [coloane]."""
    v7 = np.where(np.isfinite(v7), v7, v1z)
    v28 = np.where(np.isfinite(v28), v28, v7)
    A, K, S = (np.stack([AMESTEC[g][i] for g in range(3)])[grup] for i in range(3))      # [coloane, 5, 4], [coloane, 5], [coloane, 5]
    v = sum(np.maximum(x, 0)[..., None] * A[..., j] for j, x in enumerate((np.where(np.isfinite(v1h), v1h, v1z), v1z, v7, v28)))
    return S * np.sqrt(np.maximum(v * vr[..., None] ** K, S_MIN ** 2) * inainte)


def _maxim(y, w, r):
    """Maximul ultimelor w rânduri ale lui y, până la fiecare rând din r (rândurile lipsă de la început nu se pun)."""
    if len(r) > 8:
        from scipy.ndimage import maximum_filter1d           # numai la istoric; pe viu e un singur rând
        o = w // 2
        return maximum_filter1d(np.concatenate([np.full((w, y.shape[1]), -np.inf), y]), w, axis=0, origin=(w - 1) // 2 if w % 2 else o - 1 + (w % 2), mode="nearest")[np.asarray(r) + w]
    return np.stack([y[max(i + 1 - w, 0):i + 1].max(0) if i >= 0 else np.full(y.shape[1], -np.inf) for i in r])


class Cadru:
    """Tot ce trebuie ca să se socotească rândurile `r` (indici în bare; toate din aceeași zi UTC): barele [N, M] cu cel puțin o zi înainte, orele încheiate, socoteala zilei.
    Același obiect din istoric (`istoric`) și pe viu (`din_clipa`)."""

    def __init__(self, B, ot, O, F, r, Z=None):
        self.B, self.t, self.ot, self.O, self.F, self.r = B, B["t"], ot, O, F, np.atleast_1d(r)
        self.tr = self.t[self.r]
        self.M, self.R = len(F["simbol"]), len(self.r)
        self.Z = Z or Ziua(ot, O, F, (int(self.tr[0]) - 1) // C.ZI * C.ZI if len(self.tr) else 0)
        self.uh, self.inv = np.unique(np.searchsorted(ot, self.tr, "right") - 1, return_inverse=True)       # ultima oră încheiată, pe rânduri
        self._c, self._o = {}, {}
        c = B["c"]
        self.r5 = np.concatenate([np.zeros((1, self.M)), np.nan_to_num(c[1:] - c[:-1])])
        self.viu = np.isfinite(c)
        g = F["grup"]
        self.p5 = profil_la(self.t)
        # factorul claselor pe bare, cu cântarul zilei
        sg = np.where(np.isfinite(self.Z.sig), self.Z.sig, 1.0)
        x = np.clip(self.r5 / sg, -8, 8) * sg
        w = self.Z.w * self.viu
        self.f5 = np.stack([(x * w)[:, g == k].sum(1) / np.maximum(w[:, g == k].sum(1), 1e-9) for k in range(3)], 1)
        self._pune("rv", np.where(self.viu, np.minimum(self.r5 ** 2, CAP5 ** 2), 0))
        self._pune("p", np.where(self.viu, self.p5[:, g], 0))
        self._pune("n", self.viu)
        self._pune("fv", self.f5 ** 2)
        self._pune("fp", self.p5)
        self._pune("f", self.f5)
        # dispersiile pe bară: ora, ziua, săptămâna, luna
        with np.errstate(all="ignore"):
            n = self.suma("n", B_ZI)
            self.v1h, self.v1z = self.suma("rv", 12) / self.suma("p", 12), np.where(n >= B_ZI // 2, self.suma("rv", B_ZI) / self.suma("p", B_ZI), np.nan)
            ro = np.isfinite(O["rv"])
            self._pune_o("rv", np.where(ro, O["rv"], 0))
            self._pune_o("p", np.where(ro, profil_la(ot)[:, g] * 12, 0))
            self._pune_o("nh", ro)
            rh = np.isfinite(O["r"])
            self._pune_o("r2", np.where(rh, np.minimum(np.nan_to_num(O["r"]).astype("f8") ** 2, CAP60 ** 2), 0))
            n7, n28 = self.suma_o("nh", 168), self.suma_o("nh", LUNA_H)
            v7, v28 = self.suma_o("rv", 168) / np.maximum(self.suma_o("p", 168), 1e-9), self.suma_o("rv", LUNA_H) / np.maximum(self.suma_o("p", LUNA_H), 1e-9)
            self.v7, self.v28 = np.where(n7 >= 24, v7, np.nan), np.where(n28 >= 168, v28, np.nan)
            q = self.suma_o("rv", LUNA_H) / np.maximum(n28, 1)
            self.vr = np.clip((self.suma_o("r2", LUNA_H) / np.maximum(q, 1e-12) + 48) / (n28 + 48), .4, 1.5)      # cât rămâne din dispersie la scara orei
            inainte = profil_inainte(self.tr)
            self.s = _abatere(self.v1h, self.v1z, self.v7, self.v28, self.vr, inainte[:, g], g)
            # factorul: aceeași socoteală, pe drumul lui
            fo = self.fo = self.factor_ore()
            self._pune_o("fr2", fo ** 2)
            self._pune_o("fr", fo)
            po = profil_la(ot) * 12
            self._pune_o("fp", po * (fo != 0))
            self.f1h, self.f1z = self.suma("fv", 12) / self.suma("fp", 12), self.suma("fv", B_ZI) / self.suma("fp", B_ZI)
            self.f7, self.f28 = (self.suma_o("fr2", w) / np.maximum(self.suma_o("fp", w), 1e-9) for w in (168, LUNA_H))
            self.sf_g = _abatere(self.f1h, self.f1z, np.where(self.f7 > 0, self.f7, np.nan), np.where(self.f28 > 0, self.f28, np.nan), np.ones_like(self.f1h), inainte, np.arange(3))
            are = np.array([(self.Z.w[g == k] > 0).any() for k in range(3)])
            self.sf_g = np.where(are[None, :, None], self.sf_g, np.nan)
        self.sf, self.beta = self.sf_g[:, g], np.broadcast_to(self.Z.beta[None, :, None], (self.R, self.M, C.H))
        self.sf = np.where(np.isfinite(self.sf), self.sf, self.s)       # fără factor (prea puține piețe): beta = 0, iar sf nu mai contează
        self._pune("tr", np.nan_to_num(B["n"]) > 0)
        self.gata = np.isfinite(self.s).all(-1) & (self.suma("tr", 12) > 0) & (self.suma("tr", B_ZI) >= B_ZI // 2)      # destul trecut, tranzacții în ultima oră și în jumătate din barele zilei
        self.s = np.where(self.gata[..., None], self.s, np.nan)

    # ---------- ferestre ----------
    def _pune(self, nume, x):
        self._c[nume] = np.concatenate([np.zeros((1, x.shape[1])), np.cumsum(x, 0, dtype="f8")])

    def suma(self, nume, w, inapoi=0):
        """Suma a w bare, ultima cu `inapoi` bare înaintea fiecărui rând cerut [R, coloane]. nume: un câmp al barelor sau ceva pus cu `_pune`."""
        if nume not in self._c:
            self._pune(nume, np.nan_to_num(self.B[nume].astype("f8")))
        x, b = self._c[nume], np.maximum(self.r + 1 - inapoi, 0)
        return x[b] - x[np.maximum(b - w, 0)]

    def inapoi(self, x, w):
        """Valoarea lui x cu w bare înainte de fiecare rând."""
        j = self.r - w
        return np.where((j >= 0)[:, None], x[np.maximum(j, 0)], np.nan)

    def fereastra(self, x, w):
        """[R, coloane, w]: ultimele w valori ale lui x, până la fiecare rând."""
        if self.r.min() + 1 < w:
            x = np.concatenate([np.full((w, x.shape[1]), np.nan, x.dtype), x])
            return np.lib.stride_tricks.sliding_window_view(x, w, 0)[self.r + 1]
        return np.lib.stride_tricks.sliding_window_view(x, w, 0)[self.r + 1 - w]

    def extrem(self, x, w, semn=1, inapoi=0):
        """Cel mai mare (semn = 1) sau cel mai mic (−1) dintre w valori, ultima cu `inapoi` bare înaintea rândului, fără goluri [R, coloane]; NaN dacă nu e niciuna."""
        y = np.where(np.isfinite(x), semn * x, -np.inf)
        y = _maxim(y, w, self.r - inapoi)
        return np.where(np.isfinite(y), semn * y, np.nan)

    def extrem_o(self, x, w, semn=1):
        """La fel, pe orele încheiate."""
        y = np.where(np.isfinite(x), semn * x, -np.inf)
        y = _maxim(y, w, self.uh)[self.inv]
        return np.where(np.isfinite(y), semn * y, np.nan)

    def _pune_o(self, nume, x):
        self._o[nume] = np.concatenate([np.zeros((1, x.shape[1])), np.cumsum(x, 0, dtype="f8")])

    def suma_o(self, nume, w):
        """Suma ultimelor w ore încheiate [R, coloane]."""
        if nume not in self._o:
            self._pune_o(nume, np.nan_to_num(self.O[nume].astype("f8")))
        x = self._o[nume]
        return (x[self.uh + 1] - x[np.maximum(self.uh + 1 - w, 0)])[self.inv]

    def inapoi_o(self, nume, w):
        """Valoarea unui câmp al orelor la sfârșitul orei de acum w ore (w = 0: ultima încheiată)."""
        j = self.uh - w
        return np.where((j >= 0)[:, None], self.O[nume][np.maximum(j, 0)], np.nan)[self.inv]

    def fereastra_o(self, x, w):
        """[ore diferite, coloane, w]: ultimele w ore; se întoarce la rânduri cu `[self.inv]`."""
        x = np.concatenate([np.full((w, x.shape[1]), np.nan, x.dtype), x])
        return np.lib.stride_tricks.sliding_window_view(x, w, 0)[self.uh + 1]

    def drept(self, x, w, r):
        """Cât de drept a mers: corelația dintre timp și preț pe ultimele w valori ale lui x, până la rândurile r; +1 = o linie care urcă, −1 = una care coboară."""
        r = np.asarray(r)
        if r.min() + 1 < w:
            x = np.concatenate([np.full((w, x.shape[1]), np.nan, x.dtype), x])
            r = r + w
        V = np.lib.stride_tricks.sliding_window_view(x, w, 0)[r + 1 - w]
        V = V - V[..., -1:]
        z = np.arange(w) - (w - 1) / 2
        with np.errstate(all="ignore"):
            return (V @ z) / np.sqrt(np.maximum(((V - V.mean(-1, keepdims=True)) ** 2).sum(-1), 1e-18) * (z @ z))

    def ceas(self, x, ore, zile, lat):
        """Ce a făcut x (un drum pe orele încheiate [K, coloane]) în următoarele `ore` ore de ceas, în fiecare din ultimele `zile` zile: media, în erori ale ei [R, coloane]. lat [coloane] = abaterea
        obișnuită pe o oră; o zi nu trage mai mult de 4 abateri."""
        u = self.uh[:, None] - H_ZI * np.arange(1, zile + 1)
        a = np.maximum(u, 0)
        with np.errstate(all="ignore"):
            d = np.clip((x[a + ore] - x[a]) / (lat * ore ** .5), -4, 4)
        d[u < 0] = np.nan
        k = np.isfinite(d)
        n = k.sum(1)
        return np.where(n >= max(zile // 3, 4), np.where(k, d, 0).sum(1) / np.sqrt(np.maximum(n, 1)), np.nan)[self.inv]

    # ---------- mișcări ----------
    def factor_ore(self):
        """Mișcarea factorului pe orele încheiate, cu cântarul zilei [K, 3]."""
        r, g = self.O["r"].astype("f8"), self.F["grup"]
        sg = np.where(np.isfinite(self.Z.sig), self.Z.sig, 1.0) * 12 ** .5
        w = self.Z.w * np.isfinite(r)
        x = np.clip(np.nan_to_num(r) / sg, -8, 8) * sg * w
        return np.stack([x[:, g == k].sum(1) / np.maximum(w[:, g == k].sum(1), 1e-9) for k in range(3)], 1)

    def miscare(self, w):
        """Mișcarea prețului (ln) pe ultimele w bare [R, M]; NaN dacă piața nu exista atunci."""
        return self.B["c"][self.r] - self.inapoi(self.B["c"], w)

    def miscare_o(self, w):
        """De la sfârșitul orei de acum w ore până la rând."""
        return self.B["c"][self.r] - self.inapoi_o("c", w)

    def sigma(self, w):
        """Abaterea obișnuită a unei mișcări pe ultimele w bare: jumătate ziua, jumătate săptămâna, cu profilul orelor acelora."""
        v = .5 * (self.v1z + np.where(np.isfinite(self.v7), self.v7, self.v1z))
        with np.errstate(all="ignore"):
            return np.sqrt(np.maximum(v, S_MIN ** 2) * np.maximum(self.suma("p", w), .02 * w))


def factor(r, s, grup, membru):
    """Mișcarea factorului fiecărei piețe: media mișcărilor clasei, ponderată cu 1/s; o piață nu trage mai mult de 6 abateri, iar una aproape nemișcată nu cântărește mai mult decât cu s = 0,3 din
    mijlocul clasei. r, s [..., M]; grup [M] (0 monede, 1 acțiuni și indici, 2 mărfuri); membru [M] sau [..., M]: cine intră în factor. → [..., M]; 0 unde clasa are mai puțin de trei piețe."""
    f = []
    with np.errstate(all="ignore"):
        e = np.isfinite(r) & np.isfinite(s) & (s > 0) & membru
        z = np.where(e, np.clip(r, -6 * s, 6 * s), 0.0)
        for k in range(3):
            j = grup == k
            ek, sk = e[..., j], np.where(e[..., j], s[..., j], np.nan)
            destule = ek.sum(-1) >= MIN_FACTOR
            sk = np.where(destule[..., None], sk, 1.0)
            w = np.where(ek, 1 / np.maximum(sk, PODEA * np.nanmedian(sk, -1, keepdims=True)), 0.0) if j.any() else np.zeros(ek.shape)
            f.append(np.where(destule, (z[..., j] * w).sum(-1) / w.sum(-1), 0.0))
        f = np.stack(f, -1)
    return np.where(np.isfinite(f), f, 0.0)[..., grup]


def abateri(c) -> tuple:
    """Pe viu: s, beta, sf [M, 5] pentru clipa `c`, pe toate piețele din c.piete (NaN unde nu se știu). Aceeași socoteală ca la ținte."""
    q, sel = din_clipa(c)
    o = []
    for x in (q.s, q.beta, q.sf):
        y = np.full((len(c.piete), C.H), np.nan, "f4")
        y[sel] = x[-1]
        o.append(y)
    return tuple(o)


def factor_viu(r, s, clasa):
    """Pentru scorul viu: mișcarea factorului, din ce a urmat. r, s [..., M, 5] sau [..., M, 1], pe toată lista de piețe; aceeași funcție ca la ținte."""
    clasa = np.asarray(clasa)
    P = piete()
    m = np.ones(len(clasa), bool)
    if len(P) == len(clasa):
        F = fisa(P)
        m = ~F["invers"] & ~F["dublura"] & np.array([not p.get("scoasa") for p in P])
    return np.moveaxis(factor(np.moveaxis(np.asarray(r, "f8"), -1, 0), np.moveaxis(np.asarray(s, "f8"), -1, 0), np.array([0, 1, 2, 1])[clasa], m), 0, -1)


# ---------- din istoric ----------
CAMP_VIITOR = ("c", "ok", "o", "m1")


class Istoric:
    """O magazie de bare, citită zi cu zi: `zi(d0)` dă cadrul celor 96 de rânduri de 15 minute ale zilei, `viitor` barele de după ele (numai pentru ținte). Orele se fac o dată și rămân lângă bare."""

    def __init__(self, dosar):
        self.m = Magazie(dosar)
        self.F, self.index = self.m.F, self.m.index
        d = self.m.d / "ore.npz"
        if not d.exists():
            T, L = [], []
            a = self.m.t_a // ORA_S * ORA_S
            while a < self.m.t_b:
                b = min(a + 20 * C.ZI, self.m.t_b // ORA_S * ORA_S)
                if b <= a:
                    break
                t, o = pe_ore(self.m.felie(a - BARA_S, b))
                T.append(t)
                L.append(o)
                a = b
            C.scrie_npz(d, {"t": np.concatenate(T), **{k: np.concatenate([o[k] for o in L]) for k in CAMP_ORE}})
        with np.load(d) as z:
            self.ot, self.O = z["t"], {k: z[k] for k in CAMP_ORE}

    def ore(self, pana):
        """Orele încheiate până la `pana`, cât le trebuie ferestrelor de o lună."""
        i = np.searchsorted(self.ot, pana, "right")
        a = max(i - ORE_TINUTE, 0)
        return self.ot[a:i], {k: v[a:i] for k, v in self.O.items()}

    def zi(self, d0) -> Cadru:
        B = self.m.felie(d0 - C.ZI - ORA_S, d0 + C.ZI)
        r = np.flatnonzero((B["t"] > d0) & (B["t"] % C.PAS_S == 0))
        return Cadru(B, *self.ore(d0 + C.ZI), self.F, r)

    def viitor(self, d0) -> dict:
        return self.m.felie(d0, d0 + 2 * C.ZI + BARA_S, CAMP_VIITOR)


ORE_TINUTE = LUNA_H + H_ZI + 14                             # luna, ziua din care se cer rânduri și cele 12 ore dinaintea unui vârf


def tinte(q: Cadru, V: dict) -> dict:
    """Ce a urmat după fiecare rând al zilei. r0, r1, f, f1 [R, M, 5]; e1, fe1 [R, M]: mișcarea prețului și a factorului în primul minut de după t (cine intră la un minut după t câștigă r0 − e1)."""
    c, F = V["c"], q.F
    i = ((q.tr - V["t"][0]) // BARA_S).astype(int)
    n = len(c)
    ia = lambda j: np.where((j < n)[:, None], c[np.minimum(j, n - 1)], np.nan)
    viu = vii(F, q.tr)
    m = viu & ~F["invers"] & ~F["dublura"]
    p0, p1 = ia(i), ia(i + 1)
    o = {k: np.full((q.R, q.M, C.H), np.nan) for k in ("r0", "r1", "f", "f1")}
    for j, h in enumerate(C.ORIZONTURI):
        o["r0"][..., j], o["r1"][..., j] = ia(i + h // 5) - p0, ia(i + 1 + h // 5) - p1
        o["f"][..., j], o["f1"][..., j] = (factor(o[k][..., j], q.s[..., j], F["grup"], m) for k in ("r0", "r1"))
    j = np.minimum(i + 1, n - 1)
    o["e1"] = np.where((i + 1 < n)[:, None], V["o"][j] + V["m1"][j], np.nan)
    o["fe1"] = factor(o["e1"], q.s[..., 0], F["grup"], m)
    o["viu"] = viu
    return o


# ---------- pe viu ----------
_VIU: dict = {}


def _numere(b, sel, finantare) -> dict:
    """Barele clipei (întregii arhivei) → numere, numai piețele `sel`; aceleași semne pentru lipsă ca în magazie."""
    o = {"t": np.asarray(b.t, np.int64)}
    sc = np.asarray(b["sc"])[:, sel]
    pr = np.asarray(b["pr_ok"])[:, sel] > 0
    for k, (tip, _u) in CAMPURI.items():
        if k in ("fr", "fh", "fa"):
            continue
        x = sc if k == "sc" else np.asarray(b[k])[:, sel]
        if k == "ga":
            x = np.where(x < -30000, LIPSA2, x)
        elif k in ("ph", "pl", "pc"):
            x = np.where(pr, x, LIPSA2)
        elif k == "sv":
            x = np.where(sc == LIPSA2, 0, x)
        o[k] = desface(k, x.astype(tip))
    f = [finantare_la(*(finantare[i] if len(finantare[i]) else ((), (), ())), o["t"]) for i in sel]
    for j, k in enumerate(("fr", "fh", "fa")):
        o[k] = desface(k, np.stack([x[j] for x in f], 1))
    return o


_SEMNE = {"c": 3, "ok": 5, "h": 7, "l": 11, "v": 13, "b": 17, "n": 19, "sc": 23, "sv": 29, "sb": 31, "oi": 37, "ga": 41, "pc": 43, "pr_ok": 47}      # câmpurile din care se fac orele, fiecare cu greutatea lui


def _semnaturi(b, finantare, ore) -> dict:
    """{sfârșitul orei: (un număr care se schimbă când se schimbă ceva din barele ei sau din prețul de dinaintea ei, câte decontări se știu în ziua de dinaintea ei)}: pe viu barele vin și mai târziu
    (umplerea de la pornire, un gol cerut din urmă, o lumânare îndreptată), iar orele socotite înainte de ele nu mai sunt bune."""
    t = np.asarray(b.t, np.int64)
    ora = -(-t // ORA_S) * ORA_S
    a = np.flatnonzero(np.r_[True, ora[1:] != ora[:-1]])
    M = b["c"].shape[1]
    piata = np.random.default_rng(1).integers(1, 1 << 62, M, dtype=np.int64) | 1      # fiecare piață și fiecare bară cu numărul ei mare, impar: o schimbare nu mai poate fi acoperită de una opusă, la altă piață sau
    with np.errstate(over="ignore"):                                                    # în altă bară a aceleiași ore (numerele se adună rotund, modulo 2^64)
        bara = (t // BARA_S).astype(np.uint64) * np.uint64(0x9E3779B97F4A7C15)
        bara = ((bara ^ (bara >> np.uint64(29))) | np.uint64(1)).astype(np.int64)
        s = {k: np.asarray(b[k]).astype(np.int64) @ piata for k in _SEMNE}
        o = sum(np.add.reduceat(s[k] * bara * g, a) for k, g in _SEMNE.items())
        o[1:] += 53 * s["c"][a[1:] - 1]
        T = np.sort(np.concatenate([np.asarray(f[0], "f8") for f in finantare if len(f)] or [np.zeros(0)]))
        h = ora[a]
    return dict(zip(h.tolist(), zip(o.tolist(), (np.searchsorted(T, h, "right") - np.searchsorted(T, h - 90000, "right")).tolist())))


def _ore_vii(c, sel, B):
    """Orele încheiate până la clipa `c`, din ce s-a socotit deja plus ce lipsește sau s-a schimbat între timp. La minutele care nu sunt multiplu de 5, orele socotite din bare mutate sunt provizorii: se
    refac la primul multiplu de 5, tot atunci cu cele ale căror bare au venit sau s-au îndreptat după ce au fost socotite."""
    v = _VIU["ore"]                                          # {sfârșitul orei: ({câmp: [piețe]}, semnătura barelor ei; None = provizorie)}
    H = c.t // ORA_S * ORA_S
    drept = c.t % BARA_S == 0
    nevoie = range(H - (ORE_TINUTE - 1) * ORA_S, H + 1, ORA_S)
    semne = _semnaturi(c.bare(min(8640, (c.t - nevoie[0] + ORA_S) // BARA_S + 1)), c.finantare, nevoie) if drept else {}
    vechi = c.t - 28 * C.ZI                                  # decontările de acum 30 de zile ies din listă: la orele acelea nu se mai numără
    alta = lambda h, x, y: x is None or y is None or x[0] != y[0] or (h > vechi and x[1] != y[1])
    lipsa = [h for h in nevoie if h not in v or (drept and alta(h, v[h][1], semne.get(h)))]
    if lipsa:
        if lipsa[0] - ORA_S < B["t"][0]:
            B = _numere(c.bare(min(8640, (c.t - lipsa[0]) // BARA_S + 26)), sel, c.finantare)
        i = np.searchsorted(B["t"], lipsa[0] - ORA_S)        # bara care se termină când începe ora: numai prețul dinainte
        if B["t"][min(i, len(B["t"]) - 1)] > lipsa[0] - ORA_S or i >= len(B["t"]) - 1:
            i = 0
        t, o = pe_ore({k: x[i:] for k, x in B.items()})
        for j, h in enumerate(t):
            if h <= H and (int(h) not in v or v[int(h)][1] is None or int(h) in lipsa):
                v[int(h)] = ({k: o[k][j] for k in CAMP_ORE}, semne.get(int(h)))
        for h in lipsa:                                      # nici acum nu se știu (început de istorie): goale, dar nu se mai cer până nu vine ceva în barele lor
            v.setdefault(h, ({k: np.full(len(sel), 0 if k in ("nb", "qv", "bq", "nt", "sv", "sq") else np.nan) for k in CAMP_ORE}, semne.get(h)))
    for h in [h for h in v if h < nevoie[0]]:
        del v[h]
    if lipsa or _VIU.get("ot_H") != H:
        ot = np.array(sorted(v), np.int64)
        _VIU["ot"], _VIU["O"], _VIU["ot_H"] = ot, {k: np.stack([v[h][0][k] for h in ot]).astype("f8" if k in ("c", "sus", "jos") else "f4") for k in CAMP_ORE}, H
        _VIU["zi"] = None if any(h <= (c.t - 1) // C.ZI * C.ZI for h in lipsa) else _VIU.get("zi")
    return _VIU["ot"], _VIU["O"]


def din_clipa(c) -> tuple:
    """Pe viu: (cadrul cu un singur rând, c.t; [indicii piețelor lui în c.piete]). Se ține minte pentru toate simțurile aceluiași minut."""
    cheie = (len(c.piete), c.piete[0]["simbol"], c.piete[-1]["simbol"])
    if _VIU.get("cheie") != cheie:
        sel = np.array([i for i, p in enumerate(c.piete) if p.get("binance") and not p.get("scoasa")])
        _VIU.clear()
        _VIU.update(cheie=cheie, sel=sel, F=fisa([c.piete[i] for i in sel]), ore={}, zi=None, cadru=None)
    if _VIU["cadru"] is not None and _VIU["cadru"][0] == (c.t, id(c)):
        return _VIU["cadru"][1], _VIU["sel"]
    sel, F = _VIU["sel"], _VIU["F"]
    B = _numere(c.bare(B_ZI + 13), sel, c.finantare)
    ot, O = _ore_vii(c, sel, B)
    d0 = (c.t - 1) // C.ZI * C.ZI
    if _VIU["zi"] is None or _VIU["zi"].d0 != d0:
        _VIU["zi"] = Ziua(ot, O, F, d0)
    q = Cadru(B, ot, O, F, [len(B["t"]) - 1], _VIU["zi"])
    _VIU["cadru"] = ((c.t, id(c)), q)
    return q, sel


# ---------- ce învață creierele ----------
SCARA_X = 1 / 2500                                           # intrările se țin în int16; −32768 = nu se știe


def strange_x(X) -> np.ndarray:
    return np.where(np.isfinite(X), np.rint(X / SCARA_X), LIPSA2).astype("i2")


def _scurt(x):
    """Aceeași cifră, rotunjită la 11 biți (0,05%): pe disc ocupă jumătate."""
    return np.asarray(x, "f4").astype("f2").astype("f4")


def randuri_zi(ist: Istoric, d0, de_la, pana_la, pas=C.PAS_S, cu_tinte=True) -> tuple:
    """(cadrul zilei, indicii rândurilor păstrate, indicii piețelor, țintele zilei): piețele vii pe Kraken la t, cu destul trecut și cu tranzacții în ultima oră; t multiplu de `pas`, în [de_la, pana_la)."""
    q = ist.zi(d0)
    ia = (q.tr >= de_la) & (q.tr < pana_la) & (q.tr % pas == 0)
    y = tinte(q, ist.viitor(d0)) if cu_tinte else None
    return (q, *np.nonzero(q.gata & vii(q.F, q.tr) & ia[:, None]), y)


def zile(de_la, pana_la):
    """Zilele ale căror rânduri (00:15 … 24:00) ating [de_la, pana_la)."""
    return range((de_la - 1) // C.ZI * C.ZI, pana_la, C.ZI)


def scrie_tintele(dosar, ist: Istoric, de_la, pana_la, deschide=None, viu=False, spune=None):
    """Țintele comune, lună cu lună, în forma din `comun.scrie_tinte`, cu primul minut de după t alături (e1, fe1): cititorul comun îl scade singur din r0 și f."""
    C.pazeste([pana_la - 1], deschide, viu)
    strans, luna = {}, None

    def goleste():
        if strans:
            T = {k: np.concatenate(v) for k, v in strans.items()}
            strans.clear()
            C.scrie_tinte(dosar, T["t"], T["piata"], *(T[k] for k in C.TINTE), e1=T["e1"], fe1=T["fe1"], pret="ultima tranzactie Binance", piete="numai cele vii pe Kraken la t")
            if spune:
                spune(f"{luna}: {len(T['t'])} rânduri")
    for d0 in zile(de_la, pana_la):
        q, r, m, y = randuri_zi(ist, d0, de_la, pana_la)
        z = {"t": q.tr[r], "piata": ist.index[m].astype("i2"), "e1": _scurt(y["e1"][r, m]), "fe1": _scurt(y["fe1"][r, m])}
        z.update({k: _scurt((y[k] if k in y else getattr(q, k))[r, m]) for k in C.TINTE})
        for l in dict.fromkeys(C.luna(x) for x in z["t"]):   # rândul de la 00:00 al zilei următoare ține de luna lui
            if l != luna:
                goleste()
                luna = l
            a, b = C.margini_luna(l)
            k = (z["t"] >= a) & (z["t"] < b)
            for n, x in z.items():
                strans.setdefault(n, []).append(x[k])
    goleste()


def intrari_istoric(ist: Istoric, modul, de_la, pana_la, pas=C.PAS_S, deschide=None, viu=False, spune=None) -> tuple:
    """Intrările unui simț pentru toate rândurile din [de_la, pana_la), în memorie, în forma cerută de `invatare.simt`: (propriu, factor), cu rezerva la urmă. X în int16, cu scara `SCARA_X`."""
    C.pazeste([pana_la - 1], deschide, viu)
    P, G = {"t": [], "piata": [], "X": [], "ok": []}, {"t": [], "clasa": [], "X": []}
    for i, d0 in enumerate(zile(de_la, pana_la)):
        q, r, m, _y = randuri_zi(ist, d0, de_la, pana_la, pas, False)
        if not len(r):
            continue
        X, Xf, ok = tot(modul, q)
        for k, x in (("t", q.tr[r]), ("piata", ist.index[m].astype("i2")), ("X", strange_x(X[r, m])), ("ok", ok[r, m])):
            P[k].append(x)
        rr = np.unique(r)
        e = np.isfinite(Xf[rr]).any(-1)
        a, c = np.nonzero(e)
        for k, x in (("t", q.tr[rr][a]), ("clasa", c), ("X", strange_x(Xf[rr][a, c]))):
            G[k].append(x)
        if spune and i % 30 == 29:
            spune(f"{modul.ID}: {i + 1} zile")
    gol = {"t": np.zeros(0, np.int64), "piata": np.zeros(0, "i2"), "clasa": np.zeros(0, np.int64), "ok": np.zeros(0, bool)}
    L_ = listele(modul)
    for D, L in ((P, L_["propriu"]), (G, L_["factor"])):
        for k in D:
            D[k] = np.concatenate(D[k]) if D[k] else gol.get(k, np.zeros((0, len(L)), "i2"))
        D.update(scara=np.full(len(L), SCARA_X, "f4"), nume=L.cod, grup=L.grup, om=L.om)
    return P, G


# ---------- pentru mașina de noapte ----------
PAS_RAR, DES_DIN = 2700, C.t_utc("2026-01-01")               # înainte de 2026 ajunge un rând la 45 de minute: la 60–1440 de minute rândurile vecine spun aproape același lucru
T1_STATIE = "D:/AITrading_lucru/date_piata/momente"


def arhiva(dosar):
    """Unde e arhiva T1: variabila STRATURI_T1, `<dosar>/momente` sau locul ei de pe stație; None dacă nu e nicăieri."""
    for d in (os.environ.get("STRATURI_T1"), Path(dosar) / "momente", T1_STATIE):
        if d and (Path(d) / "b5").is_dir():
            return Path(d)
    return None


def istoric_simt(modul, dosar, de_la, pana_la, viu=False, spune=None) -> tuple:
    """(propriu, factor) pentru `invatare.simt`, din `<dosar>/randuri/<simț>/`. Lunile care lipsesc se socotesc din arhiva T1 (o magazie pe an, în `<dosar>/magazie/AAAA`, făcută o singură dată) și rămân
    scrise. (None, None) dacă nu există nici rânduri, nici arhivă."""
    r, ani = Path(dosar) / "randuri", {}
    for l in C.luni(de_la, min(pana_la, C.T_PROBA)):
        a, b = C.margini_luna(l)
        a, b = max(a, C.T_INCEPUT), min(b, C.T_PROBA)
        if (r / modul.ID / "propriu" / f"{l}.npz").exists() or (r / modul.ID / f"{l}.gol").exists():
            continue
        t1, an = arhiva(dosar), int(l[:4])
        if t1 is None:
            continue
        if an not in ani:
            x, y = C.margini_luna(f"{an}-01")[0], C.margini_luna(f"{an}-12")[1]
            m = Path(dosar) / "magazie" / str(an)
            if not (m / "fisa.json").exists():
                Magazie.construieste(m, t1, x - 31 * C.ZI, min(y + 3 * C.ZI, C.T_PROBA), spune=spune)
            ani = {an: Istoric(m)}                           # numai unul deschis
        P, G = intrari_istoric(ani[an], modul, a, b, C.PAS_S if a >= DES_DIN else PAS_RAR)
        if not len(P["t"]):                                  # nicio piață în luna aceea: se ține minte
            (r / modul.ID).mkdir(parents=True, exist_ok=True)
            (r / modul.ID / f"{l}.gol").write_text("", encoding="utf-8")
            continue
        for parte, D, cine in (("factor", G, "clasa"), ("propriu", P, "piata")):      # „propriu” la urmă: el spune că luna e gata
            C.scrie_randuri(r, modul.ID, parte, D["t"], D[cine], D["X"], D["nume"], D["grup"], D["om"], D.get("ok"), D["scara"])
        if spune:
            spune(f"{modul.ID} {l}: {len(P['t'])} rânduri")
    return tuple(C.citeste_randuri(r, modul.ID, p, de_la, min(pana_la, C.T_PROBA)) for p in ("propriu", "factor"))
