"""Simțul „Știri și evenimente”: ce s-a anunțat despre o monedă, de când și cât de tare; ce deblocări și ce cifre economice mari sunt aproape.

Tot ce intră vine din evenimentele Colectorului (`oracol.db`), cu ora la care le-am aflat: anunțurile burselor, deblocările, calendarul economic, știrile aplicației. Aceeași formă au și cele din
istoric (`citeste_istoric`): listele oficiale ale burselor, trecute prin chiar cititorul viu, plus întârzierea lui măsurată. De aici încolo drumul e unul singur, pentru învățat și pentru viu:
    F = fapte(evenimente, piete)      →      propriu(F, t, piata) → X, ok      și      factor(F, t) → Xf
Un fapt se vede de la secunda la care l-am aflat, niciodată mai devreme. Un anunț aflat târziu (peste 10 minute) nu intră în fereastra de 2 ore, iar vârsta lui e cea adevărată: nimeni nu îl crede nou.

Faptele despre o monedă sunt rare (câteva sute în doi ani și jumătate), iar rețeaua taie orice intrare la 5 abateri: la un lucru atât de rar, orice tărie ar ieși la fel. De aceea fiecare fel de fapt are
coloana lui, da sau nu, pe ferestre una în alta (2 ore, o zi, 7 zile); tăria rămâne într-o singură coloană, `ult_impuls`.

`ok` = 1 numai unde este un eveniment: un anunț despre monedă în ultimele 7 zile, o deblocare mare în următoarele 7 zile sau în ultimele 3, o cifră economică mare în 24 de ore sau abia dată. În rest simțul nu are
nimic de zis, iar masca o spune.

ȘTIRILE: le strâng de la 6 decembrie 2026, încă nu învăț din ele. Nicio știre primită pe viu nu e mai veche, deci toate cad în luna de probă, care e închisă. Coloanele lor există și se umplu pe viu;
un creier învățat fără ele le ține mute (`invatare.norme`: o intrare care nu s-a mișcat cât s-a învățat rămâne zero și pe viu). Când luna se deschide și s-au adunat destule, mașina de noapte le învață ca pe oricare
alta. Studiul lor (25.12.2026): nicio știre nu bate singură costul."""
from __future__ import annotations

import gzip
import hashlib
import json
import time
from pathlib import Path

import numpy as np

ID = "evenimente"
CE = "anunțuri de listare și de scoatere, deblocări, calendar economic; știrile: le strâng de la 6 decembrie, încă nu învăț din ele"
BARE = 0
VERSIUNE = 1
MIN, ORA, ZI = 60, 3600, 86400

# ---------- numele intrărilor: (grupul, numele, pe românește) ----------
_PROPRIU = (
    ("listări", "lst_cor_2h", "anunțată la Upbit (Coreea) în ultimele 2 ore"), ("listări", "lst_cor_24h", "anunțată la Upbit în ultima zi"), ("listări", "lst_cor_7z", "anunțată la Upbit în ultimele 7 zile"),
    ("listări", "lst_alt_2h", "listare la altă bursă mare, ultimele 2 ore"), ("listări", "lst_alt_24h", "listare la altă bursă mare, ultima zi"), ("listări", "lst_alt_7z", "listare la altă bursă mare, ultimele 7 zile"),
    ("scoateri", "sct_2h", "scoatere anunțată în ultimele 2 ore"), ("scoateri", "sct_24h", "scoatere anunțată în ultima zi"), ("scoateri", "sct_7z", "scoatere anunțată în ultimele 7 zile"),
    ("scoateri", "sct_mon_24h", "scoasă chiar moneda, nu numai contractul, ultima zi"), ("scoateri", "sct_mon_7z", "scoasă chiar moneda, nu numai contractul, ultimele 7 zile"),
    ("supraveghere", "spv_24h", "pusă la supraveghere la Upbit în ultima zi"), ("supraveghere", "spv_7z", "pusă la supraveghere la Upbit în ultimele 7 zile"),
    ("tehnice", "teh_24h", "depuneri oprite sau schimbări de rețea la Upbit, ultima zi"),
    ("ultimul", "ult_impuls", "ultimul anunț: sensul și tăria, stinse cu vârsta"),
    ("burse", "brs_listari", "câte listări s-au anunțat azi, la toate monedele"), ("burse", "brs_scoateri", "câte scoateri s-au anunțat azi, la toate monedele"),
    ("deblocări", "dbl_7z", "o deblocare mare în următoarele 7 zile"), ("deblocări", "dbl_3z", "o deblocare mare în următoarele 3 zile"), ("deblocări", "dbl_dupa_3z", "o deblocare mare în ultimele 3 zile"),
    ("deblocări", "dbl_procent", "cât din circulație se deblochează"),
    ("calendar", "cal_apropiere", "cât de aproape e o cifră economică mare (100% = acum)"), ("calendar", "cal_dupa", "cât de curând s-a dat o cifră economică mare (100% = acum)"), ("calendar", "cal_fed", "hotărârea Fed, aproape"),
    ("calendar", "cal_inflatie", "inflația din SUA, aproape"), ("calendar", "cal_munca", "locurile de muncă din SUA, aproape"), ("calendar", "cal_optiuni", "expirarea opțiunilor, aproape"),
    ("știri", "sti_15m", "știri despre ea în 15 minute, față de obicei"), ("știri", "sti_1h", "știri despre ea într-o oră, față de obicei"), ("știri", "sti_6h", "știri despre ea în 6 ore, față de obicei"),
    ("știri", "sti_24h", "știri despre ea într-o zi, față de obicei"), ("știri", "sti_ton_6h", "tonul știrilor din 6 ore"), ("știri", "sti_ton_24h", "tonul știrilor din ultima zi"),
    ("știri", "sti_prospetime", "cât de proaspătă e ultima știre"),
    ("clasa", "e_moneda", "e monedă, nu acțiune sau marfă"))
_FACTOR = (
    *(x for x in _PROPRIU if x[0] == "calendar"),
    ("burse", "brs_listari", "câte listări s-au anunțat azi"), ("burse", "brs_scoateri", "câte scoateri s-au anunțat azi"), ("burse", "brs_mari", "listări minus scoateri azi la Binance, Upbit și Coinbase, după tărie"),
    ("știri", "sti_piata_1h", "câte știri au venit într-o oră, față de obicei"), ("știri", "sti_piata_ton", "tonul tuturor știrilor din 6 ore"),
    ("clasa", "cls_moneda", "rândul monedelor"), ("clasa", "cls_actiune", "rândul acțiunilor"), ("clasa", "cls_marfa", "rândul mărfurilor"), ("clasa", "cls_indice", "rândul indicilor"))
INTRARI = {"propriu": [x[1] for x in _PROPRIU], "factor": [x[1] for x in _FACTOR]}
GRUP = {"propriu": [x[0] for x in _PROPRIU], "factor": [x[0] for x in _FACTOR]}
OM = {"propriu": [x[2] for x in _PROPRIU], "factor": [x[2] for x in _FACTOR]}
IX = {p: {n: i for i, n in enumerate(L)} for p, L in INTRARI.items()}
STIRI = {p: [i for i, g in enumerate(G) if g == "știri"] for p, G in GRUP.items()}


def _valoare(n):
    """Cum se scrie pe ecran cifra unei intrări (formele, în VIU.md)."""
    if n in ("brs_listari", "brs_scoateri"):
        return ["ln1p", 1, "monede"]
    if n in ("brs_mari", "ult_impuls"):
        return ["lin", 15, "puncte"] if n == "brs_mari" else ["lin", 5, "din 5"]
    if n == "dbl_procent":
        return ["ln1p", 1, "%"]
    if "ton" in n or n.startswith("cal_") or n == "sti_prospetime":
        return ["lin", 100, "%"]
    return ["exp", 1, "× cât de obicei"] if n.startswith("sti_") else ["da_nu"]


VALORI = {p: {n: _valoare(n) for n in L} for p, L in INTRARI.items()}

# ---------- anunțurile ----------
# Numai ce are istoric: Bithumb și Robinhood se citesc pe viu, dar nu știm din trecut ce înseamnă. La fel supravegherile Binance: din lista lor de azi au dispărut cele mai vechi, a rămas una.
# Fără sens pentru monedă, deci lăsate deoparte: „altul”, perechile adăugate sau scoase, ora schimbată a unei listări știute, supravegherea prelungită, contractele pe acțiuni.
BURSE = ("binance", "upbit", "okx", "bybit", "kucoin", "coinbase")
LST, SCT, SPV, TEH = range(4)
FEL = {"spot_krw": LST, "spot_alt": LST, "spot": LST, "lansare": LST, "perp": LST, "alpha": LST, "scoate": SCT, "scoate_perp": SCT, "suprav": SPV, "suspenda": TEH, "retea": TEH, "suprav_gata": TEH}
NUMAI_UPBIT = (SPV, TEH)
SENS = (1, -1, -1, 0)
# ce ține fiecare anunț: ce este (da sau nu), sensul cu tăria lui, cu cât s-a aflat mai târziu, și încă o dată ce este, numai dacă e noutate (pentru fereastra de 2 ore)
COR, ALT, SCOS, MON, SUP, TEHN, SENSUL, TARZIU, COR_NOU, ALT_NOU, SCOS_NOU, NV = range(12)
# tăria 0–5, ca la cititorul viu; scrisă aici ca o schimbare de acolo să nu schimbe pe tăcute ce a învățat creierul
TARIE = {"spot_krw": 5, "spot_alt": 3, "spot": 3, "lansare": 4, "perp": 2.5, "alpha": 2.5, "scoate": 3.5, "scoate_perp": 3, "suprav": 3, "suspenda": 1.5, "retea": 2, "suprav_gata": 2}
MARI = {("binance", "spot"): 5, ("binance", "scoate"): 5, ("binance", "perp"): 3.5, ("binance", "scoate_perp"): 4, ("upbit", "scoate"): 5, ("coinbase", "spot"): 4, ("coinbase", "scoate"): 4, ("kucoin", "spot"): 2,
        ("kucoin", "scoate"): 2.5}
CALENDAR = ("fed", "cpi", "munca", "optiuni")                # ce are istoric; restul listei (prețurile de producător, punctele LUMII) se vede numai pe viu, deci nu intră
TARZIU_S = 600                                               # un anunț aflat cu peste 10 minute întârziere e știut, dar nu e o noutate
ZILE_DEBLOCARE, ZILE_DUPA = 7, 3
ORE_FAPTE, ORE_STIRI = 15 * 24, 8 * 24                       # cât în urmă se uită pe viu (la știri, o zi peste cele 7 din care iese obiceiul)
_LAT = 1 << 33                                               # cheia (piață, secundă) într-un singur întreg


class _Sir:
    """Fapte pe piață, în ordinea (piață, timp), cu sume adunate: suma oricărei ferestre se ia din două căutări, la fel pentru un minut viu și pentru milioane de rânduri."""

    def __init__(self, m, t, V):
        m, t = np.asarray(m, np.int64), np.asarray(t, np.int64)          # V [n, coloane]
        k = m * _LAT + t
        o = np.lexsort((*V.T, k))                            # la aceeași secundă ordinea vine din valori, nu din ordinea sosirii
        self.k, self.V, self.S = k[o], V[o], np.zeros((len(k) + 1, V.shape[1]))
        np.cumsum(V[o], 0, out=self.S[1:])

    def pana(self, m, t):
        return np.searchsorted(self.k, m * _LAT + t, "right")

    def suma(self, m, t, w):
        """Σ valorilor din (t − w, t], [n, coloane]"""
        return self.S[self.pana(m, t)] - self.S[self.pana(m, t - w)]

    def ultimul(self, m, t, w):
        """(există în (t − w, t], vârsta în secunde, valorile lui)"""
        b = self.pana(m, t)
        da = b > self.pana(m, t - w)
        j = np.maximum(b - 1, 0)
        if not len(self.k):
            return da, np.zeros(len(b)), np.zeros((len(b), self.V.shape[1]))
        return da, np.where(da, m * _LAT + t - self.k[j], 0), np.where(da[:, None], self.V[j], 0.0)


def _aflat(e):
    """(secunda de la care se știe, cu cât s-a aflat mai târziu de 10 minute sau 0). Rotunjite întâi la milisecundă, ca în baza Colectorului."""
    a = round(float(e["t_aflat"]), 3)
    d = a - round(float(e["t_produs"]), 3) if e.get("t_produs") is not None else 0.0
    return int(np.ceil(a)), np.ceil(round(d, 3)) if d > TARZIU_S else 0.0


def fapte(E, piete) -> dict:
    """Evenimentele Colectorului (dicționare ca din `oracol.citire.evenimente`), așezate pe piețe. Ce nu e pe lista noastră de piețe contează numai la „câte s-au anunțat azi”."""
    loc = {p["baza"]: i for i, p in enumerate(piete)}
    A, B, D, C, S, G = [], [], {}, {}, [], []
    for e in E:
        fel, d = e["fel"], e["date"]
        if fel == "anunț":
            ce, b = d.get("ce"), d.get("bursa")
            f = FEL.get(ce)
            if f is None or b not in BURSE or (f in NUMAI_UPBIT and b != "upbit"):
                continue
            (t, tarziu), g = _aflat(e), MARI.get((b, ce), TARIE[ce])      # numere întregi și jumătăți: sumele lor sunt exacte, deci aceleași oricât trecut e în spate
            fel_ = [f == LST and b == "upbit", f == LST and b != "upbit", f == SCT]
            v = [*fel_, ce == "scoate", f == SPV, f == TEH, SENS[f] * g, tarziu, *(x and not tarziu for x in fel_)]
            for x in e["piete"]:
                if f != TEH:
                    B.append((t, float(f == LST), float(f != LST), g * SENS[f] * (b in ("binance", "upbit", "coinbase"))))
                if x in loc:
                    A.append((loc[x], t, f != TEH, v))
        elif fel == "calendar" and d.get("ce") == "deblocare":
            for x in e["piete"]:
                if x in loc:
                    k = loc[x], int(d["t_punct"])
                    D[k] = min(D.get(k, (np.inf,))[0], _aflat(e)[0]), float(d["procent"])
        elif fel == "calendar" and d.get("ce") in CALENDAR:
            k = CALENDAR.index(d["ce"]), int(d["t_punct"])
            C[k] = min(C.get(k, np.inf), _aflat(e)[0])
        elif fel == "știre" and e["sursa"] == "stiri":
            t, g = _aflat(e)[0], max(float(e.get("tarie") or 0), 1.0) / 5
            v = [1.0, g, g * float(e.get("sens") or 0)]
            G.append((t, v))
            S += [(loc[x], t, v) for x in e["piete"] if x in loc]
    sir = lambda L, n: _Sir([x[0] for x in L], [x[1] for x in L], np.array([x[-1] for x in L], float).reshape(-1, n))
    return {"anunturi": sir(A, NV), "cu_sens": sir([x for x in A if x[2]], NV), "burse": sir([(0, x[0], x[1:]) for x in B], 3),
            "deblocari": [(m, T, st, g) for (m, T), (st, g) in sorted(D.items())], "calendar": [(i, T, st) for (i, T), st in sorted(C.items())],
            "stiri": sir(S, 3), "stiri_toate": sir([(0, t, v) for t, v in G], 3), "stiri_de_la": min((t for t, _ in G), default=None)}


# ---------- calculul, unul singur ----------
def _puncte(k, L, w):
    """Puncte știute dinainte: L = [(cheie, momentul T, știut din, greutate)], pe rândurile k = cheie·_LAT + t.
    → [n, 4]: cât de aproape e următorul (0 = la w secunde sau mai mult, aproape 1 = acum) și Σ greutăților lor; la fel pentru cele din ultimele w secunde (1 = chiar acum).
    Un punct nu se vede înainte să fie știut."""
    u, inv = np.unique(k, return_inverse=True)
    o = np.zeros((len(u), 4))
    for c, T, stiut, g in L:
        b = c * _LAT
        for de, la, i, semn in ((max(T - w + 1, stiut), T, 0, 1), (max(T, stiut), T + w, 2, -1)):
            if de < la:
                q = slice(*np.searchsorted(u, (b + de, b + la)))
                o[q, i] = np.maximum(o[q, i], 1 - semn * (b + T - u[q]) / w)
                o[q, i + 1] += g
    return o[inv.reshape(-1)]


def _calendar(F, t):
    """[n, 6]: aproape, abia dată (Fed, inflație, locuri de muncă), apoi fiecare în parte (înainte sau după), apoi expirarea opțiunilor."""
    u, inv = np.unique(t, return_inverse=True)
    o = np.zeros((len(u), 6))
    for i, ce in enumerate(CALENDAR):
        L = [(0, T, st, 1.0) for c, T, st in F["calendar"] if c == i]
        if ce == "optiuni":                                  # cele de trimestru sunt de vreo două ori mai mari
            mare = [x for x in L if time.gmtime(x[1]).tm_mon % 3 == 0]
            o[:, 5] = np.maximum(_puncte(u, mare, ZI)[:, ::2].max(1), _puncte(u, [x for x in L if x not in mare], ZI)[:, ::2].max(1) / 2)
        else:
            p = _puncte(u, L, ZI)
            o[:, 0], o[:, 1], o[:, 2 + i] = np.maximum(o[:, 0], p[:, 0]), np.maximum(o[:, 1], p[:, 2]), p[:, ::2].max(1)
    return o[inv.reshape(-1)]


def _fata_de_obicei(S, m, t, w, de_la):
    """ln((1 + câte au venit în fereastră) / (1 + câte vin de obicei)), obiceiul = ultimele 7 zile (sau câte avem, cel puțin una); NaN dacă nu știm obiceiul."""
    if de_la is None:
        return np.full(len(t), np.nan)
    are = np.minimum(t - de_la, 7 * ZI)
    n, u = S.suma(m, t, w)[:, 0], S.suma(m, t, 7 * ZI)[:, 0]
    return np.where(are >= ZI, np.log1p(n) - np.log1p(u * w / np.maximum(are, 1)), np.nan)


def _ton(S, m, t, w):
    s = S.suma(m, t, w)
    return s[:, 2] / (0.2 + s[:, 1])


def _deblocari(F, m, t):
    """[n, 3]: Σ procentelor deblocărilor mari din următoarele 7 zile, din următoarele 3, din ultimele 3."""
    k = m * _LAT + t
    a = _puncte(k, F["deblocari"], ZILE_DEBLOCARE * ZI)[:, 1]
    b = _puncte(k, F["deblocari"], ZILE_DUPA * ZI)
    return np.stack([a, b[:, 1], b[:, 3]], 1)


def _ok(z7, z1, d, cal):
    """Unde simțul are ceva de zis; aceeași regulă și la alegerea rândurilor de învățat."""
    return (z7[:, [COR, ALT, SCOS, SUP]].sum(1) > 0) | (z1[:, TEHN] > 0) | (d.max(1) > 0) | (cal[:, :2].max(1) > 0)


def propriu(F, t, piata, moneda) -> tuple:
    """t [n] secunde, piata [n] indici în lista piețelor, moneda [n] = e monedă. → X [n, d] float32, ok [n]"""
    t, m = np.asarray(t, np.int64), np.asarray(piata, np.int64)
    X, ix = np.zeros((len(t), len(INTRARI["propriu"]))), IX["propriu"]
    A = F["anunturi"]
    h2, z1, z7 = (A.suma(m, t, w) for w in (2 * ORA, ZI, 7 * ZI))
    for n, v, f in (("lst_cor_2h", h2, COR_NOU), ("lst_cor_24h", z1, COR), ("lst_cor_7z", z7, COR), ("lst_alt_2h", h2, ALT_NOU), ("lst_alt_24h", z1, ALT), ("lst_alt_7z", z7, ALT), ("sct_2h", h2, SCOS_NOU),
                    ("sct_24h", z1, SCOS), ("sct_7z", z7, SCOS), ("sct_mon_24h", z1, MON), ("sct_mon_7z", z7, MON), ("spv_24h", z1, SUP), ("spv_7z", z7, SUP), ("teh_24h", z1, TEHN)):
        X[:, ix[n]] = v[:, f] > 0
    da, varsta, v = F["cu_sens"].ultimul(m, t, 7 * ZI)
    X[:, ix["ult_impuls"]] = np.where(da, v[:, SENSUL] / 5 * np.maximum(1 - np.log1p((varsta + v[:, TARZIU]) / 60) / np.log1p(7 * 1440), 0), 0.0)
    b = F["burse"].suma(np.zeros_like(m), t, ZI)
    X[:, ix["brs_listari"]], X[:, ix["brs_scoateri"]] = np.log1p(b[:, 0]), np.log1p(b[:, 1])
    d = _deblocari(F, m, t)
    X[:, ix["dbl_7z"]], X[:, ix["dbl_3z"]], X[:, ix["dbl_dupa_3z"]], X[:, ix["dbl_procent"]] = d[:, 0] > 0, d[:, 1] > 0, d[:, 2] > 0, np.log1p(d[:, 0] + d[:, 2])
    cal = _calendar(F, t)
    X[:, ix["cal_apropiere"]:ix["cal_optiuni"] + 1] = cal
    S, dl = F["stiri"], F["stiri_de_la"]
    for n, w in (("sti_15m", 15 * MIN), ("sti_1h", ORA), ("sti_6h", 6 * ORA), ("sti_24h", ZI)):
        X[:, ix[n]] = _fata_de_obicei(S, m, t, w, dl)
    da, varsta, _ = S.ultimul(m, t, 3 * ZI)
    X[:, ix["sti_ton_6h"]], X[:, ix["sti_ton_24h"]] = _ton(S, m, t, 6 * ORA), _ton(S, m, t, ZI)
    X[:, ix["sti_prospetime"]] = np.where(da, 1 - np.log1p(varsta / 60) / np.log1p(3 * 1440), 0.0)
    if dl is None:
        X[:, STIRI["propriu"]] = np.nan
    X[:, ix["e_moneda"]] = moneda
    return X.astype("f4"), _ok(z7, z1, d, cal)


def factor(F, t, clase=4) -> np.ndarray:
    """[n, clase, d_f] float32: ce e la fel pentru toate piețele unei clase."""
    t = np.asarray(t, np.int64)
    o, ix = np.zeros((len(t), len(INTRARI["factor"]))), IX["factor"]
    o[:, ix["cal_apropiere"]:ix["cal_optiuni"] + 1] = _calendar(F, t)
    z = np.zeros(len(t), np.int64)
    b = F["burse"].suma(z, t, ZI)
    o[:, ix["brs_listari"]], o[:, ix["brs_scoateri"]], o[:, ix["brs_mari"]] = np.log1p(b[:, 0]), np.log1p(b[:, 1]), b[:, 2] / 15
    o[:, ix["sti_piata_1h"]] = _fata_de_obicei(F["stiri_toate"], z, t, ORA, F["stiri_de_la"])
    o[:, ix["sti_piata_ton"]] = np.nan if F["stiri_de_la"] is None else _ton(F["stiri_toate"], z, t, 6 * ORA)
    X = np.repeat(o[:, None], clase, 1)
    X[:, np.arange(clase), ix["cls_moneda"] + np.arange(clase)] = 1
    return X.astype("f4")


def intrari(c) -> dict:
    """Pe viu: ce se știa la c.t, pentru toate piețele (forma din VIU.md)."""
    E = c.oracol.evenimente(ore=ORE_FAPTE, feluri=("anunț", "calendar")) + c.oracol.evenimente(ore=ORE_STIRI, feluri=("știre",))
    F, t = fapte(E, c.piete), np.full(c.M, c.t, np.int64)
    X, ok = propriu(F, t, np.arange(c.M), np.asarray(c.clasa) == 0)
    return {"X": X, "ok": ok, "Xf": factor(F, t[:1])[0]}


# ---------- istoricul ----------
def clasificarea() -> str:
    """Amprenta regulilor care împart anunțurile pe feluri: istoricul și viul trebuie să fie făcute cu aceleași."""
    return hashlib.sha256((Path(__file__).parents[2] / "oracol" / "cititori" / "_clasificare_anunturi.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def scrie_istoric(cale, E, **despre):
    """Evenimentele din trecut, fără titluri: numai ce folosește simțul."""
    R = [[e["sursa"], e["fel"], e["piete"], e.get("sens"), e.get("tarie"), e.get("t_produs"), e["t_aflat"], {k: e["date"][k] for k in ("ce", "bursa", "t_punct", "procent") if k in e["date"]}] for e in sorted(E, key=lambda e: (e["t_aflat"], e["sursa"]))]
    cale = Path(cale)
    cale.parent.mkdir(parents=True, exist_ok=True)
    corp = json.dumps({"versiune": VERSIUNE, "despre": despre, "evenimente": R}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with open(cale, "wb") as f, gzip.GzipFile("", "wb", 9, f, 0) as g:
        g.write(corp)


def citeste_istoric(cale) -> list:
    with gzip.open(cale, "rt", encoding="utf-8") as f:
        d = json.load(f)
    if d["versiune"] != VERSIUNE:
        raise ValueError("istoric scris pentru altă versiune a simțului")
    if d["despre"].get("clasificare", clasificarea()) != clasificarea():
        raise ValueError("istoricul e făcut cu alte reguli de împărțit anunțurile decât cele de acum: trebuie refăcut (livrare/istoric_evenimente.py)")
    return [dict(zip(("sursa", "fel", "piete", "sens", "tarie", "t_produs", "t_aflat", "date"), r)) for r in d["evenimente"]]


def randuri(F, t, piata) -> np.ndarray:
    """Care rânduri ale grilei au ceva de zis (`ok`), fără să facă toate intrările: pentru alegerea rândurilor de învățat."""
    t, m = np.asarray(t, np.int64), np.asarray(piata, np.int64)
    A = F["anunturi"]
    return _ok(A.suma(m, t, 7 * ZI), A.suma(m, t, ZI), _deblocari(F, m, t), _calendar(F, t))


SCARA_X, LIPSA = 1 / 2500, -32768                            # la învățat intrările se țin în int16
ISTORIC = "evenimente_istoric.json.gz"                       # până la 24.12.2026, ora 0; de acolo încolo vorbește baza Colectorului


def pentru_invatat(F, t, piata, clasa) -> tuple:
    """Rândurile grilei (t, piața), în ordinea lor din ținte → (propriu, factor), în forma cerută de `invatare.simt`. Rămân numai rândurile unde simțul are ceva de zis; clasele, la toate clipele.
    clasa [piețe]: din `comun.clase(piete)`."""
    def strange(X):
        return np.where(np.isfinite(X), np.clip(np.rint(X / SCARA_X), -32767, 32767), LIPSA).astype("i2")

    t, piata, clasa = np.asarray(t, np.int64), np.asarray(piata), np.asarray(clasa)
    r, X = [], []
    for a in range(0, len(t), 500_000):
        q = a + np.flatnonzero(randuri(F, t[a:a + 500_000], piata[a:a + 500_000]))
        x, ok = propriu(F, t[q], piata[q], clasa[piata[q]] == 0)
        assert ok.all()
        r.append(q)
        X.append(strange(x))
    r = np.concatenate(r)
    u = np.unique(t * 8 + clasa[piata])
    tf, cf = u // 8, (u % 8).astype("i2")
    ore, i = np.unique(tf, return_inverse=True)
    com = {p: {"scara": np.full(len(L), SCARA_X, "f4"), "nume": L, "grup": GRUP[p], "om": OM[p]} for p, L in INTRARI.items()}
    return ({"t": t[r], "piata": piata[r], "X": np.concatenate(X), "ok": np.ones(len(r), "u1"), **com["propriu"]},
            {"t": tf, "clasa": cf, "X": strange(factor(F, ore)[i.reshape(-1), cf]), **com["factor"]})


def istoric(dosar, de_la, pana_la, viu=False) -> tuple:
    """Pentru mașina de noapte: rândurile de învățat, făcute de fiecare dată cu codul de azi, din `<dosar>/evenimente_istoric.json.gz` și, de unde se termină el, din baza Colectorului
    (`oracol/`, lângă `<dosar>`). Rândurile sunt cele din `<dosar>/tinte`."""
    from .. import comun as C
    from ...oracol import citire
    dosar = Path(dosar)
    E, piete = citeste_istoric(dosar / ISTORIC), C.citeste_piete(dosar / "piete.json")
    F, clasa, parti = fapte(E + citire.evenimente(C.T_VIU, pana_la, dosar.parent / "oracol", 10 ** 7), piete), C.clase(piete), []
    for a, b in C.bucati_timp(de_la, pana_la):               # lună cu lună
        if a < C.T_PROBA or a >= C.T_VIU:
            T = C.citeste_tinte(dosar / "tinte", a, b, ("s",), [0], viu=viu)
            if len(T["t"]):
                parti.append(pentru_invatat(F, T["t"], T["piata"], clasa))
    if not parti:
        return None, None
    return tuple({k: np.concatenate([x[k] for x in L]) if isinstance(v, np.ndarray) and k != "scara" else v for k, v in L[0].items()} for L in zip(*parti))
