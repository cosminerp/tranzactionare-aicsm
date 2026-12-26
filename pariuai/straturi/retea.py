"""Rețelele creierelor în straturi: forma lor, mersul înainte (numpy curat, același la învățat și pe viu) și păstrarea în .npz.

Un creier are una sau mai multe părți, fiecare cu intrările și rețelele ei. La un simț: „propriu” (mișcarea proprie a pieței, în abaterile ei) și, dacă are, „factor” (mișcarea clasei întregi).
O parte e un dicționar:
    intrari [d]     numele intrărilor, în ordinea coloanelor lui X;   grup [d]  grupul fiecăreia;   om [d]  numele pe românește, pentru ecran
    med, ab [d]     normalizarea: z = (x − med) / ab, oprit la ±taie; o intrare lipsă (NaN) devine z = 0, adică „ca de obicei”
    retele          semințe × straturi × (W [intră, iese], b [iese]): straturile ascunse cu tanh, ultimul liniar
    iesiri [2k]     „m5”…, apoi „ls5”…: media și logaritmul abaterii pe cele k orizonturi din `h` (indici în comun.ORIZONTURI)
    a, b, c, d [k]  calibrarea, pusă după media semințelor:  m = a · y_m + b;   ls = c + d · y_ls, oprit între ls_lim
Calculul întreg, așa cum îl reface și pagina:
    y = media pe semințe a ultimului strat;  m și ls ca mai sus;  apoi `aduna` pune la loc partea clasei: m = m_p + k·m_f,  ls = ½·ln(e^(2·ls_p) + k²·e^(2·ls_f)),  cu k = beta·sf/s;
    la urmă, abaterea întreagă se îndreaptă încă o dată: ls = C + D·ls (`suma` din creier; C = 0, D = 1 dacă lipsește).
Amprenta intrărilor: fiecare creier ține minte, pentru fiecare intrare, în ordine, numele și cum se scrie valoarea ei (`VALORI` al modulului: transformarea, înmulțitorul, unitatea), cu sha256 din toate.
Dacă cineva schimbă unitatea unei intrări și îi păstrează numele, creierul vechi ar merge mai departe și ar greși pe tăcute; de aceea `incarca` compară amprenta cu codul de acum și refuză."""
from __future__ import annotations

import base64
import hashlib
import importlib
import json

import numpy as np

from .comun import H, ORIZONTURI, scrie_npz

VERSIUNE = 1
TAIE = 5.0
LS_LIM = (-2.0, 2.0)                                         # abaterea spusă rămâne între s/7,4 și s·7,4
ASCUNS_MAX = (64, 32)
CAL = ("a", "b", "c", "d")


# ---------- o parte ----------
def parte(intrari, grup, med, ab, retele, h=range(H), om=None, taie=TAIE, cal=None, iesiri=None) -> dict:
    """Pune la un loc o parte și îi verifică formele."""
    h = [int(i) for i in h]
    k, d = len(h), len(intrari)
    c = {"a": np.ones(k), "b": np.zeros(k), "c": np.zeros(k), "d": np.ones(k), **(cal or {})}
    P = {"intrari": [str(x) for x in intrari], "grup": [str(x) for x in grup], "om": [str(x) for x in (om or [""] * d)], "med": np.asarray(med, "f4"), "ab": np.asarray(ab, "f4"), "taie": float(taie),
         "h": h, "iesiri": list(iesiri) if iesiri is not None else [f"{ce}{ORIZONTURI[i]}" for ce in ("m", "ls") for i in h],
         "retele": [[(np.asarray(W, "f4"), np.asarray(b, "f4")) for W, b in R] for R in retele], **{x: np.asarray(c[x], "f4") for x in CAL}}
    if not (len(P["grup"]) == len(P["om"]) == len(P["med"]) == len(P["ab"]) == d) or not (P["ab"] > 0).all():
        raise ValueError("nume, grupuri și normalizare de lungimi diferite (sau o abatere care nu e peste zero)")
    for R in P["retele"]:
        dim = [d] + [W.shape[1] for W, _ in R]
        if any(W.shape[0] != a or b.shape != (W.shape[1],) for (W, b), a in zip(R, dim)) or dim[-1] != len(P["iesiri"]):
            raise ValueError(f"straturile nu se potrivesc: {dim}")
    return P


def retea_noua(g, d, ascunse, iesiri) -> list:
    """Greutăți mici la întâmplare; ultimul strat pornește de la zero, deci o rețea nou-născută nu spune nimic."""
    n = [d, *ascunse, iesiri]
    R = [((g.standard_normal((a, b)) / np.sqrt(a)).astype("f4"), np.zeros(b, "f4")) for a, b in zip(n[:-1], n[1:])]
    R[-1] = (np.zeros_like(R[-1][0]), R[-1][1])
    return R


def grupuri(P) -> dict:
    """{grupul: [coloanele]}, în ordinea în care apar."""
    o: dict = {}
    for i, g in enumerate(P["grup"]):
        o.setdefault(g, []).append(i)
    return o


# ---------- mersul înainte ----------
def normalizeaza(P, X, scara=None):
    """X [n, d] brut (sau întregi × `scara`, cu −32768 = lipsă) → z float32, între ±taie, fără goluri."""
    X = np.asarray(X)
    if P.get("din") is not None and X.shape[-1] == P["cate"]:      # creier care vede numai o parte din intrările codului
        X, scara = X[..., P["din"]], None if scara is None else np.broadcast_to(scara, (P["cate"],))[P["din"]]
    if X.dtype.kind == "i":
        x = X.astype("f4") * np.asarray(1.0 if scara is None else scara, "f4")
        x[X == -32768] = np.nan
    else:
        x = X.astype("f4") if scara is None else X.astype("f4") * np.asarray(scara, "f4")
    z = np.clip((x - P["med"]) / P["ab"], -P["taie"], P["taie"])
    return np.nan_to_num(z, copy=False, nan=0.0)


def treci(R, z):
    for W, b in R[:-1]:
        z = np.tanh(z @ W + b)
    return z @ R[-1][0] + R[-1][1]


def brut(P, X, scara=None):
    """Media semințelor, înainte de calibrare: [n, ieșiri]."""
    z = normalizeaza(P, X, scara)
    return sum(treci(R, z) for R in P["retele"]) / len(P["retele"])


def calibreaza(P, y):
    """Din ieșirile brute [n, 2k] → (m, ls) [n, k]."""
    k = len(P["h"])
    return P["a"] * y[:, :k] + P["b"], np.clip(P["c"] + P["d"] * y[:, k:], *LS_LIM)


def spune(P, X, scara=None):
    """Ce spune o parte: (m, ls) [n, 5], cu NaN la orizonturile despre care nu vorbește."""
    m, ls = np.full((len(X), H), np.nan, "f4"), np.full((len(X), H), np.nan, "f4")
    m[:, P["h"]], ls[:, P["h"]] = calibreaza(P, brut(P, X, scara))
    return m, ls


def activari(P, x, samanta=0) -> list:
    """Pentru un singur rând: [z, stratul 1, …, ieșirea], ca să se poată desena și verifica."""
    z = normalizeaza(P, np.asarray(x)[None])
    o = [z[0]]
    R = P["retele"][samanta]
    for W, b in R[:-1]:
        z = np.tanh(z @ W + b)
        o.append(z[0])
    return [*o, (z @ R[-1][0] + R[-1][1])[0]]


def aduna(m_p, ls_p, m_f, ls_f, beta, s, sf):
    """Partea proprie + partea clasei → (m, ls) ale mișcării întregi, în unități de s. Fără o parte a clasei (None): ea rămâne „nu știu” (media 0, abaterea obișnuită)."""
    k = np.nan_to_num(np.asarray(beta, "f4") * np.asarray(sf, "f4") / np.asarray(s, "f4"), nan=0.0, posinf=0.0, neginf=0.0)
    m_f, ls_f = (0.0, 0.0) if m_f is None else (np.nan_to_num(m_f), np.nan_to_num(ls_f))
    return m_p + k * m_f, 0.5 * np.log(np.exp(2 * ls_p) + (k * np.exp(ls_f)) ** 2)


def indreapta(C, ls):
    """Abaterea întreagă, după adunarea celor două părți."""
    return np.clip(np.asarray(C["suma"]["c"], "f4") + np.asarray(C["suma"]["d"], "f4") * ls, *LS_LIM) if C.get("suma") else ls


def calculeaza(C, X, ok=None, Xf=None, clasa=None, beta=None, s=None, sf=None):
    """Creierul întreg, pentru toate piețele unui minut (sau pentru orice rânduri).
    X [n, d] intrările părții „propriu”; Xf [clase, d_f] ale părții „factor”, cu clasa [n] = rândul din Xf al fiecărei piețe; beta, s, sf [n, 5]; ok [n] sau [n, 5] = datele sunt proaspete.
    → m, ls, ok [n, 5] (0 unde ok = 0)."""
    m, ls = spune(C["parti"]["propriu"], X)
    if beta is not None:
        mf = lf = None
        if "factor" in C["parti"] and Xf is not None:
            mf, lf = (v[np.asarray(clasa)] for v in spune(C["parti"]["factor"], Xf))
        m, ls = aduna(m, ls, mf, lf, beta, s, sf)
        ls = indreapta(C, ls)
    bun = np.isfinite(m) & np.isfinite(ls)
    if ok is not None:
        ok = np.asarray(ok) != 0
        bun &= ok[:, None] if ok.ndim == 1 else ok
    return np.where(bun, m, 0).astype("f4"), np.where(bun, ls, 0).astype("f4"), bun


# ---------- amprenta intrărilor ----------
class AlteIntrari(ValueError):
    """Creierul a fost învățat din alte intrări decât cele pe care le dă codul de acum: nu se folosește, se învață din nou."""


def valori_de_acum(id_, fel="simt"):
    """`VALORI` din codul de acum: al simțului (`simturi/<id>.py`) sau al stratului 2 (`legatura.py`). None dacă modulul lipsește sau nu le scrie."""
    try:
        return getattr(importlib.import_module(f"{__package__}.simturi.{id_}" if fel == "simt" else f"{__package__}.legatura"), "VALORI", None)
    except ImportError:
        return None


def _curat(v):
    """Aceeași valoare, scrisă la fel: 1 și 1.0, listă sau tuplu."""
    if isinstance(v, (list, tuple)):
        return [_curat(x) for x in v]
    return f"{float(v):.12g}" if isinstance(v, (int, float)) and not isinstance(v, bool) else v


def fise_intrari(nume, valori) -> list:
    """[[numele, cum se scrie valoarea lui]], în ordinea intrărilor; None la cele fără unitate scrisă în VALORI."""
    return [[str(n), _curat((valori or {}).get(str(n)))] for n in nume]


def amprenta_intrarilor(fise) -> str:
    return hashlib.sha256(json.dumps(fise, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def intrari_straine(P, X, prag=4.0) -> list:
    """Intrările care, la cel puțin jumătate din rânduri, stau la peste `prag` abateri de ce a văzut creierul la învățat: a doua plasă, pentru o unitate schimbată fără să se schimbe VALORI."""
    X = np.asarray(X, "f8")
    X = X[..., P["din"]] if P.get("din") is not None and X.shape[-1] == P["cate"] else X
    with np.errstate(invalid="ignore", over="ignore"):
        z = np.abs((X - P["med"]) / P["ab"])
    are = np.isfinite(z).sum(0)
    return [n for n, a, b in zip(P["intrari"], (z > prag).sum(0), are) if b >= 5 and a >= 0.5 * b]


# ---------- creierul și păstrarea ----------
def creier(id_, fel, parti: dict, suma=None, valori=True, **meta) -> dict:
    """fel: „simt”, „legatura” sau „indoiala”. suma: {"c", "d"} [5], îndreptarea abaterii întregi. valori: {partea: VALORI} ale intrărilor lui (True = din codul de acum). meta: orice se poate scrie
    în JSON (din ce a învățat, examenul, câte variante s-au încercat)."""
    v = valori_de_acum(id_, fel) if valori is True else valori
    fise = {n: fise_intrari(P["intrari"], (v or {}).get(n)) for n, P in parti.items()}
    return {"versiune": VERSIUNE, "id": str(id_), "fel": str(fel), "parti": parti, "suma": suma, "fise": fise, "amprente": {n: amprenta_intrarilor(x) for n, x in fise.items()}, "meta": meta}


def parametri(C) -> int:
    return int(sum(W.size + b.size for P in C["parti"].values() for R in P["retele"] for W, b in R))


def _de_scris(x):
    """Numerele și tablourile numpy din fișă, ca numere obișnuite: un singur bool numpy ar pierde creierul întreg, după tot învățatul."""
    return x.tolist() if isinstance(x, (np.generic, np.ndarray)) else float(x)


def salveaza(cale, C):
    d = {"versiune": VERSIUNE, "id": np.array(C["id"]), "fel": np.array(C["fel"]), "parti": np.array(list(C["parti"])), "meta": np.array(json.dumps(C["meta"], ensure_ascii=False, default=_de_scris))}
    if C.get("suma"):
        d.update({f"suma.{x}": np.asarray(C["suma"][x], "f4") for x in ("c", "d")})
    for n, P in C["parti"].items():
        if n in (C.get("fise") or {}):
            d.update({f"{n}.fise": np.array(json.dumps(C["fise"][n], ensure_ascii=False)), f"{n}.amprenta": np.array(C["amprente"][n])})
        d.update({f"{n}.{x}": np.array(P[x], str) for x in ("intrari", "grup", "om", "iesiri")})
        d.update({f"{n}.{x}": P[x] for x in ("med", "ab", *CAL)})
        d.update({f"{n}.taie": P["taie"], f"{n}.h": np.array(P["h"]), f"{n}.forma": np.array([len(P["retele"]), len(P["retele"][0])])})
        for s, R in enumerate(P["retele"]):
            for l, (W, b) in enumerate(R):
                d[f"{n}.W{s}_{l}"], d[f"{n}.b{s}_{l}"] = W, b
    scrie_npz(cale, d)


def incarca(cale, intrari: dict | None = None, valori=True) -> dict:
    """Fără pickle. Un creier făcut pentru alte intrări e refuzat (`AlteIntrari`), nu folosit strâmb:
      intrari = {partea: [numele pe care le dă codul de azi]}: fiecare intrare a creierului trebuie să existe acolo, în aceeași ordine. Dacă el folosește numai o parte din ele, `P["din"]` ține locurile lor,
                iar `normalizeaza` și le alege singură din X întreg;
      valori  = True: amprenta lui trebuie să fie cea a lui `VALORI` din codul de acum (nume, transformare, înmulțitor, unitate, ordine); {partea: VALORI}: față de acestea; None: fără verificare (numai ca
                să te uiți într-un creier vechi, niciodată ca să hotărască ceva)."""
    with np.load(cale, allow_pickle=False) as z:
        if int(z["versiune"]) != VERSIUNE:
            raise ValueError("creier făcut pentru altă versiune")
        id_, fel, parti, fise = str(z["id"]), str(z["fel"]), {}, {}
        acum = valori_de_acum(id_, fel) if valori is True else valori
        for n in map(str, z["parti"]):
            S, L = (int(x) for x in z[f"{n}.forma"])
            P = parte(*(z[f"{n}.{x}"].tolist() for x in ("intrari", "grup")), z[f"{n}.med"], z[f"{n}.ab"], [[(z[f"{n}.W{s}_{l}"], z[f"{n}.b{s}_{l}"]) for l in range(L)] for s in range(S)],
                      h=z[f"{n}.h"], om=z[f"{n}.om"].tolist(), taie=float(z[f"{n}.taie"]), cal={x: z[f"{n}.{x}"] for x in CAL}, iesiri=z[f"{n}.iesiri"].tolist())
            if intrari and n in intrari:
                cod = [str(x) for x in intrari[n]]
                lipsa = [x for x in P["intrari"] if x not in cod]
                loc = [cod.index(x) for x in P["intrari"]] if not lipsa else []
                if lipsa or loc != sorted(loc):
                    raise AlteIntrari(f"{id_}, {n}: creierul a fost învățat din alte intrări" + (f"; codul de acum nu mai are: {', '.join(lipsa[:8])}" if lipsa else ": aceleași nume, în altă ordine"))
                if len(loc) < len(cod):
                    P["din"], P["cate"] = loc, len(cod)
            fise[n] = json.loads(str(z[f"{n}.fise"])) if f"{n}.fise" in z.files else None
            if acum is not None:
                _verifica_amprenta(id_, n, P["intrari"], fise[n], str(z[f"{n}.amprenta"]) if f"{n}.amprenta" in z.files else None, acum.get(n))
            parti[n] = P
        return {"versiune": VERSIUNE, "id": id_, "fel": fel, "parti": parti, "suma": {x: z[f"suma.{x}"] for x in ("c", "d")} if "suma.c" in z.files else None, "fise": fise,
                "amprente": {n: amprenta_intrarilor(x) for n, x in fise.items() if x is not None}, "meta": json.loads(str(z["meta"]))}


def _verifica_amprenta(id_, n, nume, fise, amprenta, valori):
    if amprenta is None:
        raise AlteIntrari(f"{id_}, {n}: creier învățat înainte de amprenta intrărilor; nu se poate ști dacă ele mai înseamnă același lucru. Se învață din nou")
    cod = fise_intrari(nume, valori)
    if amprenta != amprenta_intrarilor(fise):
        raise AlteIntrari(f"{id_}, {n}: fișierul creierului a fost schimbat (amprenta nu e a fișelor din el)")
    if amprenta != amprenta_intrarilor(cod):
        alt = [f"{a[0]} (la învățat {json.dumps(a[1], ensure_ascii=False)}, acum {json.dumps(b[1], ensure_ascii=False)})" for a, b in zip(fise, cod) if a != b]
        raise AlteIntrari(f"{id_}, {n}: {len(alt)} intrări au același nume, dar altă unitate sau altă transformare decât la învățat: {'; '.join(alt[:6])}. Creierul se învață din nou")


# ---------- pentru ecran ----------
def _b64(a):
    a = np.ascontiguousarray(a, "<f4")
    return {"forma": list(a.shape), "b64": base64.b64encode(a.tobytes()).decode("ascii")}


def pentru_ecran(C) -> dict:
    """Creierul în JSON, în forma pe care o știe deja pagina 3D (greutăți float32 în base64, pe rânduri): din el pagina reface tot calculul de mai sus."""
    parti = {}
    for n, P in C["parti"].items():
        loc = P.get("din") or range(len(P["intrari"]))       # „i” = coloana din X, cum îl dă codul
        parti[n] = {"amprenta": (C.get("amprente") or {}).get(n), "coloane": P.get("cate") or len(P["intrari"]), "intrari": [{"i": i, "nume": a, "om": o or a, "grup": g} for i, a, o, g in zip(loc, P["intrari"], P["om"], P["grup"])], "grupuri": list(grupuri(P)),
                    "med": P["med"].tolist(), "ab": P["ab"].tolist(), "taie": P["taie"], "orizonturi": [ORIZONTURI[i] for i in P["h"]], "iesiri": P["iesiri"], "ls_lim": list(LS_LIM),
                    **{x: P[x].tolist() for x in CAL}, "retele": [[[_b64(W), _b64(b)] for W, b in R] for R in P["retele"]]}
    return {"versiune": VERSIUNE, "id": C["id"], "fel": C["fel"], "parti": parti, "suma": {x: np.asarray(v).tolist() for x, v in C["suma"].items()} if C.get("suma") else None,
            "parametri": parametri(C), "meta": C["meta"]}
