"""Ce au în comun creierele în straturi: orizonturile, simțurile, împărțirea timpului, forma fișierelor și lacătul lunii de probă.

Timpul `t` (secunde UTC) = sfârșitul ultimului minut închis; pe grila de învățat, multiplu de 15 minute. Piața = indicele din `piete.json`.

Ținte (un fișier pe lună, `<dosar>/AAAA-LL.npz`), pentru fiecare (t, piață), pe cele cinci orizonturi:
    r0    ln(prețul corect la t+h / la t)              r1   același, cu intrarea la t + 5 minute
    s     abaterea așteptată pe orizont, știută la t   beta față de factorul clasei
    f     mișcarea factorului (media clasei)           sf   abaterea așteptată a factorului, știută la t
  Rețelele învață y = (r0 − beta·f)/s și, separat, f/sf; `retea.aduna` le pune la loc. NaN = nu se știe.
  Primul minut nu se plătește: prețul de la t e o tranzacție, uneori pe partea cumpărării, alteori pe a vânzării, iar săritura înapoi (câțiva pb) pare câștig la 5 și 15 minute, deși nimeni nu
  o poate încasa. De aceea lângă ținte stau e1 și fe1 (mișcarea prețului și a factorului în minutul de după t, `<dosar>/primul_minut/AAAA-LL.npz`), iar `citeste_tinte` dă, peste tot, r0 − e1 și
  f − fe1: ce câștigă cine intră la un minut după t.
Ieșirile unui creier (`<dosar>/<creier>/AAAA-LL.npz`):
    m     media așteptată, în unități de s, strânsă până când „spune 5 pb” înseamnă 5 pb
    ls    ln(abaterea așteptată / s)                    ok   1 = are date proaspete (altfel m și ls nu înseamnă nimic)
    invatat_pana   ultima secundă din care a învățat modelul care a dat rândul (sfârșitul ultimei ținte, deci t + h). Cititorul refuză un rând pe care modelul l-a văzut.

Lacătul: rândurile de la 23.11.2026 stau în fișiere separate (`AAAA-LL_proba.npz`), cele de la 24.12.2026 în `AAAA-LL_viu.npz`. Cititorii le refuză fără `deschide=<amprenta protocolului>`,
respectiv `viu=True`; iar o țintă care se termină în luna de probă e NaN și în fișierele obișnuite (ultimele 24 de ore dinaintea ei)."""
from __future__ import annotations

import calendar
import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np

VERSIUNE = 1
ORIZONTURI = (5, 15, 60, 240, 1440)                          # minute
H = len(ORIZONTURI)
H_S = np.array(ORIZONTURI, np.int64) * 60                    # aceleași, în secunde
INTARZIERE_S = 300                                           # r1: intrarea cu 5 minute mai târziu
PAS_S = 900                                                  # grila de învățat
SIMTURI = ("grafic", "ordine", "burse", "multime", "evenimente", "lume")
SIMTURI_OM = {"grafic": "Graficul", "ordine": "Ordinele", "burse": "Celelalte burse", "multime": "Banii mulțimii", "evenimente": "Știri și evenimente", "lume": "Lumea"}
ORIZONTURI_SIMT = {"ordine": (0, 1, 2), "lume": (2, 3, 4)}   # indicii orizonturilor despre care are voie să vorbească; ceilalți, despre toate
LEGATURI = {"legatura_scurta": (0, 1, 2), "legatura_lunga": (3, 4)}
STRAT2 = (*LEGATURI, "indoiala")
PRIMITE = "primite"                                          # grupul intrărilor de rezervă ale unui simț: numai un copil cu gena `cu` le vede, și numai pe cele numite acolo
CLASE = ("moneda", "actiune", "marfa", "indice")
ZI = 86400


def t_utc(zi: str) -> int:
    """„2026-11-23” sau „2026-11-23 15:30” → secunde UTC."""
    return calendar.timegm(time.strptime(zi, "%Y-%m-%d %H:%M" if " " in zi else "%Y-%m-%d"))


# ---------- împărțirea timpului (din contract; nimeni nu o schimbă) ----------
T_INCEPUT, T_ALEGERE, T_HOTARARE, T_PROBA, T_VIU = (t_utc(z) for z in ("2024-01-01", "2026-07-01", "2026-10-15", "2026-11-23", "2026-12-24"))
PERIOADE = {"invatat": (T_INCEPUT, T_ALEGERE), "alegere": (T_ALEGERE, T_HOTARARE), "hotarare": (T_HOTARARE, T_PROBA), "proba": (T_PROBA, T_VIU)}      # [de la, până la)
PROTOCOL = Path(__file__).with_name("protocol.json")


class Sigilat(PermissionError):
    """Cineva a cerut date din luna de probă (sau de după 24.12.2026) fără să aibă voie."""


def amprenta(cale=None):
    """Amprenta protocolului înghețat (pe conținut, nu pe sfârșiturile de rând); None cât timp protocolul nu e scris."""
    try:
        return hashlib.sha256(Path(cale or PROTOCOL).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    except OSError:
        return None


def pazeste(t, deschide=None, viu=False, protocol=None):
    """Refuză orice t ≥ 23.11.2026 fără amprenta protocolului și orice t ≥ 24.12.2026 fără `viu=True` (numai pe stație: datele de după 24.12 sunt numai pentru viu)."""
    t = np.asarray(t, np.int64)
    if not t.size or t.max() < T_PROBA:
        return
    if bool(((t >= T_PROBA) & (t < T_VIU)).any()):
        a = amprenta(protocol)
        if deschide is None or a is None or str(deschide) != a:
            raise Sigilat("luna de probă (23.11–23.12.2026) e închisă; se deschide o singură dată, pentru creierul întreg, înghețat, cu deschide=<amprenta protocolului>")
    if t.max() >= T_VIU and not viu:
        raise Sigilat("de la 24.12.2026 datele sunt numai pentru viu")


def _deschide_o_data(dosar: Path, a: str):
    """Luna de probă se deschide pentru un singur protocol. Primul rămâne scris lângă date; altul e refuzat."""
    f = dosar / "LUNA_DESCHISA.json"
    try:
        with open(f, "x", encoding="utf-8") as h:
            json.dump({"protocol": a, "la": int(time.time())}, h)
    except FileExistsError:
        if json.loads(f.read_text(encoding="utf-8")).get("protocol") != a:
            raise Sigilat("luna de probă a fost deja deschisă, pentru alt protocol; a doua oară nu se mai deschide") from None


# ---------- timpul și rândurile ----------
def luna(t) -> str:
    return time.strftime("%Y-%m", time.gmtime(int(t)))


def margini_luna(l: str) -> tuple:
    a, m = int(l[:4]), int(l[5:7])
    return calendar.timegm((a, m, 1, 0, 0, 0)), calendar.timegm((a + m // 12, m % 12 + 1, 1, 0, 0, 0))


def luni(de_la, pana_la) -> list:
    """Lunile atinse de [de_la, pana_la)."""
    o, t = [], int(de_la)
    while t < pana_la:
        o.append(luna(t))
        t = margini_luna(o[-1])[1]
    return o


def cheie(t, piata):
    """Un singur număr pentru (t, piață), crescător în timp: pentru sortat și potrivit."""
    return np.asarray(t, np.int64) // 60 * 4096 + np.asarray(piata, np.int64)


def aliniaza(t, piata, t2, piata2):
    """Pentru fiecare rând (t, piata): locul lui în (t2, piata2), sau −1 dacă lipsește de acolo."""
    k, k2 = cheie(t, piata), cheie(t2, piata2)
    if not len(k2):
        return np.full(len(k), -1)
    o = None if (np.diff(k2) > 0).all() else np.argsort(k2, kind="stable")
    s = k2 if o is None else k2[o]
    i = np.minimum(np.searchsorted(s, k), len(s) - 1)
    return np.where(s[i] == k, i if o is None else o[i], -1)


# ---------- fișierele ----------
def inlocuieste(tmp, cale, incercari=20):
    """os.replace, cu răbdare pe Windows (un cititor poate ține fișierul o clipă)."""
    for n in range(incercari):
        try:
            return os.replace(tmp, cale)
        except PermissionError:
            if n == incercari - 1:
                raise
            time.sleep(0.1)


def scrie_npz(cale, d: dict):
    cale = Path(cale)
    cale.parent.mkdir(parents=True, exist_ok=True)
    tmp = cale.with_name(cale.name + ".tmp")
    with open(tmp, "wb") as f:
        np.savez_compressed(f, **d)
    inlocuieste(tmp, cale)


def _bucati(t):
    """Rândurile pe fișiere: {(luna, coada): masca}. Luna de probă și zilele vii stau separat."""
    z = np.where(t < T_PROBA, 0, np.where(t < T_VIU, 1, 2))
    um, inv = np.unique(t // ZI, return_inverse=True)
    l = np.array([luna(x * ZI) for x in um])[inv]
    return {(str(a), c): (l == a) & (z == i) for a in np.unique(l) for i, c in enumerate(("", "_proba", "_viu")) if ((l == a) & (z == i)).any()}


def _scrie(dosar, t, piata, campuri: dict, meta: dict, fixe=lambda q: {}) -> list:
    t, piata = np.asarray(t, np.int64), np.asarray(piata)
    k = cheie(t, piata)
    if (np.diff(k) <= 0).any():
        o = np.argsort(k, kind="stable")
        if (np.diff(k[o]) == 0).any():
            raise ValueError("același (t, piață) apare de două ori")
        t, piata, campuri = t[o], piata[o], {c: v[o] for c, v in campuri.items()}
    scrise = []
    for (l, coada), q in _bucati(t).items():
        f = Path(dosar) / f"{l}{coada}.npz"
        scrie_npz(f, {"versiune": VERSIUNE, "t": t[q], "piata": piata[q].astype("i2"), "meta": np.array(json.dumps(meta, ensure_ascii=False)), **{c: v[q] for c, v in campuri.items()}, **fixe(q)})
        scrise.append(f)
    return scrise


def _fisiere(dosar, radacina, de_la, pana_la, deschide, viu, protocol) -> list:
    """Fișierele care ating [de_la, pana_la). Cele sigilate se ating numai cu voie; altfel perioada cerută e refuzată, nu tăiată pe tăcute."""
    dosar = Path(dosar)
    if pana_la > T_VIU:
        pazeste([pana_la - 1], None, viu, protocol)
    if de_la < T_VIU and pana_la > T_PROBA:                  # perioada trece și prin luna de probă, oricât de departe ar merge
        pazeste([T_PROBA], deschide, viu, protocol)
        _deschide_o_data(Path(radacina), str(deschide))
    F = [dosar / f"{l}{c}.npz" for l in luni(de_la, pana_la) for c in ("", "_proba", "_viu")]
    return [f for f in F if f.exists() and (not f.stem.endswith("_proba") or (de_la < T_VIU and pana_la > T_PROBA)) and (not f.stem.endswith("_viu") or pana_la > T_VIU)]


def _citeste(dosar, radacina, de_la, pana_la, campuri, h, deschide, viu, protocol) -> dict:
    """Întâi numără rândurile, apoi umple tablouri gata făcute: nu ține în memorie de două ori aceleași date."""
    h = list(range(H)) if h is None else list(h)
    F, plan, n = _fisiere(dosar, radacina, int(de_la), int(pana_la), deschide, viu, protocol), [], 0
    for f in F:
        with np.load(f, allow_pickle=False) as z:
            if "versiune" in z.files and int(z["versiune"]) != VERSIUNE:
                raise ValueError(f"{f.name}: altă versiune a formei")
            t = z["t"]
            pazeste(t, deschide if f.stem.endswith("_proba") else None, viu, protocol)      # un rând sigilat rătăcit într-un fișier obișnuit
            q = np.flatnonzero((t >= de_la) & (t < pana_la))
            if len(q):
                plan.append((f, slice(q[0], q[-1] + 1) if q[-1] - q[0] + 1 == len(q) else q, n, n + len(q)))
                n += len(q)
    D = {"t": np.empty(n, np.int64), "piata": np.empty(n, "i2")}
    for f, q, a, b in plan:
        with np.load(f, allow_pickle=False) as z:
            for c in ("t", "piata"):
                D[c][a:b] = z[c][q]
            for c in campuri:
                x = z[c][q]
                x = x if x.ndim == 1 else x[:, h]
                if c not in D:
                    D[c] = np.empty((n, *x.shape[1:]), "f4" if x.dtype.kind == "f" else x.dtype)
                D[c][a:b] = x
    for c in campuri:
        D.setdefault(c, np.empty((0, len(h)), "f4"))
    D["orizonturi"] = [ORIZONTURI[i] for i in h]
    return D


def _pe_orizont(x, n, tip, nume):
    x = np.asarray(x, tip)
    if x.shape == (n,):
        x = np.repeat(x[:, None], H, 1)
    if x.shape != (n, H):
        raise ValueError(f"{nume}: aștept forma ({n}, {H}), am primit {x.shape}")
    return x


TINTE = ("r0", "r1", "s", "beta", "f", "sf")


def scrie_tinte(dosar, t, piata, r0, r1, s, beta, f, sf, e1=None, fe1=None, **meta) -> list:
    """Fiecare câmp: [n, 5] sau [n]; e1, fe1 [n]: primul minut. Țintele care se termină după începutul lunii de probă se șterg din fișierele obișnuite."""
    t = np.asarray(t, np.int64)
    d = {c: _pe_orizont(x, len(t), "f4", c).copy() for c, x in zip(TINTE, (r0, r1, s, beta, f, sf))}
    _sterge_ce_trece(t, d)
    if e1 is not None:
        _scrie(Path(dosar) / "primul_minut", t, piata, {"e1": np.asarray(e1, "f4"), "fe1": np.zeros(len(t), "f4") if fe1 is None else np.asarray(fe1, "f4")}, meta)
    return _scrie(dosar, t, piata, d, meta)


def _sterge_ce_trece(t, d, h=None):
    """O țintă pusă înainte de 23.11 dar terminată după ea ar arăta prețuri din luna închisă: devine NaN."""
    hs = H_S if h is None else H_S[list(h)]
    for c, plus in (("r0", 0), ("f", 0), ("r1", INTARZIERE_S)):
        if c in d:
            d[c][(t[:, None] < T_PROBA) & (t[:, None] + hs + plus > T_PROBA)] = np.nan


def citeste_tinte(dosar, de_la=T_INCEPUT, pana_la=T_PROBA, campuri=TINTE, h=None, deschide=None, viu=False, protocol=None, primul_minut=True) -> dict:
    """{"t", "piata", câmpurile cerute [n, len(h)] float32, "orizonturi"}, în ordinea timpului. h = indicii orizonturilor (implicit toate).
    r0 și f sunt fără primul minut de după t. Unde el lipsește de pe disc e eroare, nu tăcere; primul_minut=False le dă întregi (numai pentru comparații)."""
    D = _citeste(dosar, dosar, de_la, pana_la, campuri, h, deschide, viu, protocol)
    if deschide is None:
        _sterge_ce_trece(D["t"], D, h)
    if primul_minut and len(D["t"]) and ("r0" in campuri or "f" in campuri):
        P = _citeste(Path(dosar) / "primul_minut", dosar, de_la, pana_la, ("e1", "fe1"), h, deschide, viu, protocol)
        i = None if len(P["t"]) == len(D["t"]) and np.array_equal(P["t"], D["t"]) and np.array_equal(P["piata"], D["piata"]) else aliniaza(D["t"], D["piata"], P["t"], P["piata"])
        if i is not None and (i < 0).mean() > 0.01:
            raise ValueError(f"{dosar}: lipsește primul minut (primul_minut/) la {100 * (i < 0).mean():.0f}% din rânduri; fără el, săritura ultimei tranzacții pare câștig")
        for c, e in (("r0", "e1"), ("f", "fe1")):
            if c in D:
                x = P[e] if i is None else np.where(i >= 0, P[e][np.maximum(i, 0)], np.nan)
                D[c] -= x[:, None]
    return D


def y_propriu(T, ce="r0"):
    """Mișcarea proprie a pieței, fără factorul clasei, în abateri: ce învață rețeaua „propriu”."""
    return (T[ce] - T["beta"] * T["f"]) / T["s"]


def y_factor(T):
    """Mișcarea factorului clasei, în abaterile lui: ce învață rețeaua „factor”."""
    return T["f"] / T["sf"]


def scrie_iesiri(dosar, creier: str, t, piata, m, ls, ok, invatat_pana, **meta) -> list:
    """Ce a spus un creier, numai din modele care nu au văzut rândul. invatat_pana: secunda până la care a învățat modelul fiecărui rând (un număr sau [n]); scrie în `meta` câte variante s-au
    încercat (`incercari`)."""
    t = np.asarray(t, np.int64)
    p = np.broadcast_to(np.asarray(invatat_pana, np.int64), t.shape)
    if (p > t).any():
        raise ValueError(f"{int((p > t).sum())} rânduri sunt date de un model care a învățat și din timpul lor")
    ok = _pe_orizont(ok, len(t), "u1", "ok") != 0
    m, ls = _pe_orizont(m, len(t), "f4", "m"), _pe_orizont(ls, len(t), "f4", "ls")
    ok &= np.isfinite(m) & np.isfinite(ls)
    d = {"m": np.where(ok, m, 0).astype("f2"), "ls": np.where(ok, ls, 0).astype("f2"), "ok": ok.astype("u1"), "invatat_pana": p.copy()}
    return _scrie(Path(dosar) / creier, t, piata, d, {"creier": creier, **meta})


def citeste_iesiri(dosar, creier: str, de_la=T_INCEPUT, pana_la=T_PROBA, h=None, deschide=None, viu=False, protocol=None) -> dict:
    """{"t", "piata", "m", "ls", "ok" [n, len(h)]}: m și ls sunt 0 unde ok = 0; folosește masca, nu zeroul."""
    D = _citeste(Path(dosar) / creier, dosar, de_la, pana_la, ("m", "ls", "ok", "invatat_pana"), h, deschide, viu, protocol)
    if len(D["t"]) and (D["invatat_pana"] > D["t"]).any():
        raise ValueError(f"{creier}: are rânduri date de un model care a învățat și din timpul lor")
    return D


# ---------- rândurile de învățat ale fiecărui creier ----------
def bucati_timp(de_la, pana_la) -> list:
    """[de_la, pana_la) tăiat pe luni și la marginile lunii de probă și ale viului: fiecare bucată e fie obișnuită, fie sigilată, fie vie."""
    m = sorted({int(de_la), int(pana_la), *(x for l in luni(de_la, pana_la) for x in margini_luna(l) if de_la < x < pana_la), *(x for x in (T_PROBA, T_VIU) if de_la < x < pana_la)})
    return list(zip(m[:-1], m[1:]))


def ca_int16(X):
    """X float (NaN = lipsă) → (int16 cu −32768 = lipsă, scara [d])."""
    X = np.asarray(X, "f4")
    with np.errstate(invalid="ignore"):
        mare = np.nan_to_num(np.nanmax(np.abs(np.where(np.isfinite(X), X, np.nan)), 0), nan=0.0) if len(X) else np.zeros(X.shape[1])
    sc = np.where(mare > 0, mare / 32000, 1.0).astype("f4")
    q = np.rint(X / sc)
    return np.where(np.isfinite(q), q, -32768).astype("i2"), sc


def scrie_randuri(dosar, creier: str, parte: str, t, cine, X, nume, grup, om=None, ok=None, scara=None, **meta) -> list:
    """Rândurile din care învață un creier, pe luni: `<dosar>/<creier>/<parte>/AAAA-LL.npz`. parte = „propriu” (cine = piața) sau „factor” (cine = clasa). X [n, d]: float32 cu NaN sau int16 cu scară.
    De aici le ia noaptea; zilele noi se adaugă scriind din nou luna lor."""
    t, X = np.asarray(t, np.int64), np.asarray(X)
    X, scara = ca_int16(X) if X.dtype.kind == "f" else (X, np.ones(X.shape[1]) if scara is None else scara)
    d = {"X": X, **({} if ok is None else {"ok": np.asarray(ok).astype("u1")})}
    fix = {"scara": np.asarray(scara, "f4"), "nume": np.array(list(nume), str), "grup": np.array(list(grup), str), "om": np.array(list(om or [""] * len(nume)), str)}
    return _scrie(Path(dosar) / creier / parte, t, cine, d, {"creier": creier, "parte": parte, **meta}, lambda q: fix)


def citeste_randuri(dosar, creier: str, parte: str = "propriu", de_la=T_INCEPUT, pana_la=T_PROBA, deschide=None, viu=False, protocol=None):
    """Inversul lui `scrie_randuri`, gata pentru `invatare.simt`: {"t", "piata" (sau "clasa"), "X" int16, "scara", "nume", "grup", "om", "ok"}; None dacă nu există nimic. Toate lunile trebuie să aibă
    aceleași intrări, în aceeași ordine."""
    F = [f for a, b in bucati_timp(de_la, pana_la) if (b <= T_PROBA or a >= T_VIU or deschide is not None) and (a < T_VIU or viu)
         for f in _fisiere(Path(dosar) / creier / parte, dosar, a, b, deschide, viu, protocol)]
    F, plan, n, nume, sc = sorted(set(F)), [], 0, None, None
    for f in F:
        with np.load(f, allow_pickle=False) as z:
            t = z["t"]
            q = (t >= de_la) & (t < pana_la)
            pazeste(t, deschide if f.stem.endswith("_proba") else None, viu, protocol)
            if nume is not None and list(z["nume"]) != nume:
                raise ValueError(f"{f.name}: alte intrări decât lunile dinainte")
            if q.any():
                nume, grup, om = list(map(str, z["nume"])), list(map(str, z["grup"])), list(map(str, z["om"]))
                sc = z["scara"] if sc is None else np.maximum(sc, z["scara"])
                plan.append((f, q, n, n + int(q.sum())))
                n += int(q.sum())
    if not n:
        return None
    D = {"t": np.empty(n, np.int64), "cine": np.empty(n, "i2"), "X": np.empty((n, len(nume)), "i2"), "ok": np.ones(n, "u1")}
    for f, q, a, b in plan:
        with np.load(f, allow_pickle=False) as z:
            x, k = z["X"][q], z["scara"]
            D["t"][a:b], D["cine"][a:b] = z["t"][q], z["piata"][q]
            D["X"][a:b] = x if np.array_equal(k, sc) else np.where(x == -32768, -32768, np.rint(x * (k / sc))).astype("i2")
            if "ok" in z.files:
                D["ok"][a:b] = z["ok"][q]
    D["piata" if parte != "factor" else "clasa"] = D.pop("cine")
    return {**D, "scara": sc, "nume": nume, "grup": grup, "om": om}


# ---------- piețele ----------
def citeste_piete(cale) -> list:
    """Lista piețelor, verificată: ordinea ei e indicele folosit peste tot. „scoasa”: 1 la cele care nu se mai tranzacționează (au rămas pentru învățat)."""
    L = json.loads(Path(cale).read_text(encoding="utf-8"))
    L = L.get("piete") if isinstance(L, dict) else L
    for i, p in enumerate(L):
        if not isinstance(p.get("simbol"), str) or p.get("clasa") not in CLASE:
            raise ValueError(f"piața {i}: lipsește simbolul sau clasa ({p})")
    if len({p["simbol"] for p in L}) != len(L) or len(L) >= 4096:
        raise ValueError("o piață apare de două ori sau sunt prea multe")
    return L


def clase(piete) -> np.ndarray:
    """Indicele clasei fiecărei piețe, în CLASE."""
    return np.array([CLASE.index(p["clasa"]) for p in piete])
