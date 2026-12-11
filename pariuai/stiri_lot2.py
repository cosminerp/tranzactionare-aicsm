"""Lotul 2 pentru examenul textual al grupării știrilor (M2 / mandatul 07 §2.1 și §5; culoarul Știri, rularea 35,
11.12.2026). Proba adevărată pentru „actual SAU MiniLM ≥ 0,80, apoi stiri_stare”.

De ce: pe lotul 1 (205 perechi reale, 3 etichetatori, `stiri_lot`), uniunea „actual SAU MiniLM ≥ 0,80” + `stiri_stare`
are acoperirea mai mare decât regula actuală la aceeași precizie (pe majoritate 0,822 / 0,673 față de 0,811 / 0,545),
dar combinația a fost aleasă DUPĂ ce s-au văzut similaritățile lotului 1 (rularea 34). Nu e dovadă. Dovada cere perechi
noi, etichetate fără să se vadă similaritățile, și un verdict scris ÎNAINTE de date. Acesta e modulul.

Cum (fixat la 11.12.2026 ~17:30 ora României, înainte să existe vreun titlu din fereastră pe stație examinat):
1. Fereastra: titlurile din `news` cu avail_ts ≥ T0_MS (11.12.2026 04:00 UTC; lotul 1 s-a oprit la 11.12 ~03:00 UTC),
   legate de cel puțin o piață (sau MACRO), titluri identice numărate o dată (primul recepționat). Lotul se construiește
   o singură dată, la primul ciclu al știrilor după T0 + 24 h în care ies ≥ 200 de perechi; dacă nu ies, se reîncearcă
   până la T0 + 72 h, apoi se scrie ce există (marcat „incomplet”).
2. Perechile candidate: aceeași piață (sau amândouă numai MACRO), cel mult 24 h una de alta. Straturi (exclusive, în
   ordinea asta), eșantionate cu sămânța SAMANTA:
   - „stare” (45): cel puțin 2 cuvinte de conținut comune și stări diferite (`stiri_stare`: decizie, negare,
     dezmințire, corecție) — negativele grele și corecțiile cerute de 07 §5; întâi perechile pe care
     `stiri_stare.contrazic` le desparte (candidații de contradicție), apoi restul;
   - „poveste” (70): aceeași poveste după gruparea actuală (`stiri_poveste.grupare`), cel mult 3 perechi pe poveste;
   - „doua_cuvinte” (60): ≥ 2 cuvinte comune, povești diferite (negative grele);
   - „un_cuvant” (30): exact un cuvânt comun.
   Un titlu apare în cel mult 3 perechi alese. Ce lipsește dintr-un strat se ia, în ordine, din „doua_cuvinte”,
   „un_cuvant”, „poveste”, „stare”.
3. Fișierul pentru etichetare (rapoarte\\stiri_lot2_perechi.json) are NUMAI: numărul, cele două titluri (primul
   recepționat = A), sursele și distanța în ore. Fără strat, fără similaritate, fără decizia vreunei metode. Straturile
   stau în rapoarte\\stiri_lot2_intern.json, care NU se citește înainte de etichetare.
4. Etichetarea: 3 etichetatori independenți (clasele D / C / K / A / I din `stiri_lot`), într-un modul
   `pariuai/stiri_lot2_etichete.py` (ETICHETE = {"1": "...", "2": "...", "3": "..."}, caracterul nr = clasa perechii nr;
   AMPRENTA = amprenta lotului). Similaritățile MiniLM pe lotul 2 se calculează NUMAI DUPĂ ce etichetele există (lucrarea
   `stiri_minilm_lot_2` e pusă abia atunci), deci etichetarea e oarbă prin construcție.
5. Examenul (PREREG, mai jos), pe majoritatea celor 3 (I exclus), cu pragul 0,80 fix (nicio potrivire pe lotul 2).

Numai observație: nu schimbă gruparea poveștilor, vocea știri, deciziile, ordinele sau mărimile. Influența pe ordine = 0.
Dacă verdictul e „trece”, pasul următor (alt cod, altă rulare) e uniunea în umbră în `stiri_poveste`, tot fără vocea știri.
"""
from __future__ import annotations

import hashlib
import json
import random
import time
from collections import defaultdict
from pathlib import Path

VERSIUNE = "stiri-lot2-1"
T0_MS = 1796961600000                   # 11.12.2026 04:00:00 UTC
ORA_MS = 3_600_000
MIN_FEREASTRA_MS = 24 * ORA_MS
MAX_FEREASTRA_MS = 72 * ORA_MS
DISTANTA_MAX_MS = 24 * ORA_MS
COTE = {"stare": 45, "poveste": 70, "doua_cuvinte": 60, "un_cuvant": 30}
ORDINE_COMPLETARE = ("doua_cuvinte", "un_cuvant", "poveste", "stare")
MAX_PE_POVESTE = 3
MAX_PE_ARTICOL = 3                      # un titlu apare în cel mult 3 perechi alese (diversitate)
MIN_PERECHI = 200
SAMANTA = 20261212
PERECHI_NUME = "stiri_lot2_perechi.json"
INTERN_NUME = "stiri_lot2_intern.json"
LUCRARE = "stiri_minilm_lot_2"
DATE_NUME = "stiri_minilm_lot2_date.json"
REZULTAT_NUME = "stiri_minilm_lot2.json"
EXAMEN_NUME = "stiri_lot2_examen.json"

# Preînregistrarea (scrisă înaintea datelor lotului 2; nu se schimbă după ce există etichete sau similarități).
PREREG = {
    "scris": "11.12.2026 ~17:30 ora României, culoarul Știri, rularea 35",
    "candidat": "uniune_080+stare = (regula actuală SAU MiniLM ≥ 0,80) ȘI NU stiri_stare.contrazic",
    "reper": "stare = regula actuală ȘI NU stiri_stare.contrazic (gruparea în umbră de acum)",
    "prag_minilm": 0.80,
    "etichete": "majoritatea a 3 etichetatori independenți, orbi la similarități și straturi; I exclus",
    "criterii": [
        "a) acoperirea candidatului − acoperirea reperului: limita de jos a intervalului bootstrap 95% (2.000 de "
        "reeșantionări pe perechi, sămânța 20261212) > 0",
        "b) precizia candidatului ≥ precizia reperului − 0,03",
        "c) contradicțiile reale (clasa K) unite de candidat ≤ cele unite de reper",
    ],
    "decizie": "trece numai dacă a), b) și c) sunt toate adevărate; altfel uniunea nu intră nici în umbră",
    "secundar_fara_verdict": ["actual", "minilm_080+stare", "minilm_vi+stare (prag în afara foii pe 5 părți)",
                              "coloana sintetică a lotului 1 (cunoscută: candidatul unește 3/18, reperul 2/18)"],
}
PRAG = PREREG["prag_minilm"]
MARJA_PRECIZIE = 0.03
BOOT_N = 2000
BOOT_SAMANTA = 20261212

_ultim = {"t": 0.0}


def _scrie(p: Path, d) -> None:
    from .stiri_minilm import _scrie as s
    s(Path(p), d)


def _citeste(p: Path) -> dict:
    from .stiri_minilm import _citeste as c
    return c(Path(p))


def _chei(simboluri: str) -> set:
    S = {x for x in str(simboluri or "").split(",") if x}
    ent = S - {"MACRO"}
    return ent if ent else ({"MACRO"} if "MACRO" in S else set())


def _stare_dif(sa: dict, sb: dict) -> bool:
    from .stiri_stare import contrazic
    return bool(contrazic(sa, sb)) or sa["decizie"] != sb["decizie"] or sa["are_negare"] != sb["are_negare"] \
        or sa["dezminte"] != sb["dezminte"] or sa["corectat"] != sb["corectat"]


# ---------------------------------------------------------------- construcția lotului
def titluri_fereastra(rows, t0: int, t1: int) -> list:
    """rows = (id, avail_ts, title, source, symbols) → articolele din [t0, t1), legate de o piață, în ordinea recepției,
    cu titlurile identice numărate o dată (primul)."""
    vazut, out = set(), []
    for r in sorted((r for r in rows if r[1] is not None and t0 <= int(r[1]) < t1), key=lambda r: (int(r[1]), str(r[0]))):
        tit = " ".join(str(r[2] or "").split())
        k = tit.lower()
        if not tit or not _chei(r[4]) or k in vazut:
            continue
        vazut.add(k)
        out.append({"id": str(r[0]), "ts": int(r[1]), "titlu": tit, "sursa": str(r[3] or ""), "simboluri": str(r[4] or "")})
    return out


def candidati(art: list) -> dict:
    """strat → lista de perechi (i, j, poveste) cu i recepționat înaintea lui j."""
    from .stiri_poveste import cuvinte_continut, grupare
    from .stiri_stare import contrazic, stare
    g = grupare([a["id"] for a in art], [a["ts"] for a in art], [a["titlu"] for a in art],
                [a["simboluri"] for a in art])
    pov = g["pov"]
    T = [cuvinte_continut(a["titlu"]) for a in art]
    St = [stare(a["titlu"]) for a in art]
    K = [_chei(a["simboluri"]) for a in art]
    out = {k: [] for k in COTE}
    out["stare_contra"] = []
    for j in range(len(art)):
        for i in range(j - 1, -1, -1):
            if art[j]["ts"] - art[i]["ts"] > DISTANTA_MAX_MS:
                break
            if not (K[i] & K[j]):
                continue
            com = len(T[i] & T[j])
            if com >= 2 and _stare_dif(St[i], St[j]):
                out["stare_contra" if contrazic(St[i], St[j]) else "stare"].append((i, j, pov[j]))
            elif pov[i] == pov[j]:
                out["poveste"].append((i, j, pov[j]))
            elif com >= 2:
                out["doua_cuvinte"].append((i, j, pov[j]))
            elif com == 1:
                out["un_cuvant"].append((i, j, pov[j]))
    return out


def esantion(cand: dict, art: list, seed: int = SAMANTA) -> list:
    """(strat, i, j) — cotele COTE, completarea din ORDINE_COMPLETARE, cel mult MAX_PE_POVESTE pe poveste; determinist."""
    rng = random.Random(seed)
    liste = {}
    for k in COTE:
        x = sorted(cand.get(k, []), key=lambda p: (art[p[0]]["ts"], art[p[0]]["id"], art[p[1]]["id"]))
        rng.shuffle(x)
        if k == "stare":   # întâi candidații de contradicție
            c = sorted(cand.get("stare_contra", []), key=lambda p: (art[p[0]]["ts"], art[p[0]]["id"], art[p[1]]["id"]))
            rng.shuffle(c)
            x = c + x
        liste[k] = x
    ales, folosit, pe_pov, pe_art = [], set(), defaultdict(int), defaultdict(int)

    def ia(k, n):
        luat = 0
        for p in liste[k]:
            if luat >= n:
                break
            if (p[0], p[1]) in folosit:
                continue
            if k == "poveste" and pe_pov[p[2]] >= MAX_PE_POVESTE:
                continue
            if pe_art[p[0]] >= MAX_PE_ARTICOL or pe_art[p[1]] >= MAX_PE_ARTICOL:
                continue
            folosit.add((p[0], p[1]))
            pe_art[p[0]] += 1
            pe_art[p[1]] += 1
            if k == "poveste":
                pe_pov[p[2]] += 1
            ales.append((k, p[0], p[1]))
            luat += 1
        return luat
    lipsa = 0
    for k, n in COTE.items():
        lipsa += n - ia(k, n)
    for k in ORDINE_COMPLETARE:
        if lipsa <= 0:
            break
        lipsa -= ia(k, lipsa)
    rng.shuffle(ales)
    return ales


def construieste(rows, t0: int, t1: int, seed: int = SAMANTA) -> tuple:
    """(public, intern): perechile pentru etichetare (fără strat) și straturile (pentru după etichetare)."""
    art = titluri_fereastra(rows, t0, t1)
    cand = candidati(art)
    ales = esantion(cand, art, seed)
    perechi, straturi = [], {}
    for nr, (k, i, j) in enumerate(ales, 1):
        a, b = art[i], art[j]
        perechi.append({"nr": nr, "id_a": a["id"], "id_b": b["id"], "titlu_a": a["titlu"], "titlu_b": b["titlu"],
                        "sursa_a": a["sursa"], "sursa_b": b["sursa"], "ore": round((b["ts"] - a["ts"]) / ORA_MS, 1)})
        straturi[str(nr)] = k
    amp = amprenta(perechi)
    public = {"versiune": VERSIUNE, "amprenta": amp, "fereastra_utc_ms": [t0, t1], "titluri_in_fereastra": len(art),
              "perechi": perechi, "n": len(perechi), "complet": len(perechi) >= MIN_PERECHI,
              "clase": "D duplicat / C aceeași poveste / K contradicție sau corecție / A alt eveniment / I incert",
              "nota": "pentru etichetare: fără strat, fără similaritate, fără decizia vreunei metode"}
    intern = {"versiune": VERSIUNE, "amprenta": amp, "straturi": straturi,
              "candidati": {k: len(v) for k, v in cand.items()},
              "stare_contra_alese": sum(1 for x in ales if x[0] == "stare" and (x[1], x[2]) in
                                        {(p[0], p[1]) for p in cand.get("stare_contra", [])}),
              "ales": {k: sum(1 for x in ales if x[0] == k) for k in COTE},
              "nota": "NU se citește înainte de etichetare"}
    return public, intern


def amprenta(perechi: list) -> str:
    return hashlib.sha1(json.dumps([[p["id_a"], p["id_b"], p["titlu_a"], p["titlu_b"]] for p in perechi],
                                   ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


# ---------------------------------------------------------------- etichetele și similaritățile
def etichete_lot(public: dict) -> dict | None:
    """{"1": {nr: clasa}, "2": …, "3": …} din `stiri_lot2_etichete` (dacă există și e pentru acest lot), altfel None."""
    try:
        from . import stiri_lot2_etichete as E
    except ImportError:
        return None
    if getattr(E, "AMPRENTA", None) != public.get("amprenta"):
        return {"_alt_lot": True}
    n = len(public["perechi"])
    out = {}
    for k in ("1", "2", "3"):
        s = str(E.ETICHETE.get(k, ""))
        if len(s) != n or any(c not in "DCKAI" for c in s):
            return {"_invalid": k}
        out[k] = {i + 1: s[i] for i in range(n)}
    return out


def date_minilm(public: dict) -> dict:
    from . import stiri_minilm as M
    titluri, idx = [], {}

    def ix(t):
        if t not in idx:
            idx[t] = len(titluri)
            titluri.append(t)
        return idx[t]
    perechi = [{"cheie": f"r{p['nr']}", "a": ix(p["titlu_a"]), "b": ix(p["titlu_b"])} for p in public["perechi"]]
    return {"versiune": VERSIUNE, "lucrare": LUCRARE, "model": M.MODEL, "revizie": M.REVIZIE,
            "amprenta_lot": public["amprenta"], "titluri": titluri, "perechi": perechi}


# ---------------------------------------------------------------- examenul preînregistrat
def _boot(pos, a, b, n: int = BOOT_N, seed: int = BOOT_SAMANTA) -> dict:
    import numpy as np
    pos, a, b = np.array(pos, bool), np.array(a, bool), np.array(b, bool)
    if len(pos) == 0:
        return {"delta_acoperire_i95": None, "delta_precizie_i95": None, "esantioane": 0}
    rng = np.random.default_rng(seed)
    da, dp = [], []
    for _ in range(n):
        s = rng.integers(0, len(pos), len(pos))
        P, A, B = pos[s], a[s], b[s]
        if P.sum() == 0 or A.sum() == 0 or B.sum() == 0:
            continue
        da.append((B & P).sum() / P.sum() - (A & P).sum() / P.sum())
        dp.append((B & P).sum() / B.sum() - (A & P).sum() / A.sum())
    q = lambda x: [round(float(np.percentile(x, 2.5)), 3), round(float(np.percentile(x, 97.5)), 3)] if x else None
    return {"delta_acoperire_i95": q(da), "delta_precizie_i95": q(dp), "esantioane": len(da)}


def examen(public: dict, et: dict, rez: dict) -> dict:
    """Verdictul preînregistrat (PREREG) pe majoritatea celor 3 etichetatori; metodele secundare fără verdict."""
    from . import stiri_lot as L
    from . import stiri_minilm as M
    from .stiri_stare import contrazic
    sim = {p["cheie"]: float(p["sim"]) for p in (rez.get("perechi") or []) if p.get("sim") is not None}
    per = [p for p in public["perechi"] if f"r{p['nr']}" in sim]
    if not per:
        return {"versiune": VERSIUNE, "stare": "fara_similaritati", "eroare": rez.get("eroare")}
    maj = {p["nr"]: L._vot([et[k][p["nr"]] for k in ("1", "2", "3")]) for p in per}
    act = {p["nr"]: bool(L.uneste_actual(p["titlu_a"], p["titlu_b"])) for p in per}
    con = {p["nr"]: bool(contrazic(p["titlu_a"], p["titlu_b"])) for p in per}
    s = {p["nr"]: sim[f"r{p['nr']}"] for p in per}
    reg = {
        "actual": lambda n: act[n],
        "stare": lambda n: act[n] and not con[n],
        "uniune_080+stare": lambda n: (act[n] or s[n] >= PRAG) and not con[n],
        "minilm_080+stare": lambda n: s[n] >= PRAG and not con[n],
    }
    pe = {}
    for cine in ("1", "2", "3", "majoritate"):
        cl = {n: (maj[n] if cine == "majoritate" else et[cine][n]) for n in maj}
        nrs = [p["nr"] for p in per]
        met = {k: M._scor_u([cl[n] for n in nrs], [f(n) for n in nrs]) for k, f in reg.items()}
        # MiniLM cu prag în afara foii (ca în rularea 34), numai informativ
        tup = [(f"r{n}", n, "", "", cl[n], s[n]) for n in nrs]
        pv = M._praguri_vi(tup, met["stare"]["precizie"] or M.PRECIZIE_REPER)
        met["minilm_vi+stare"] = M._scor_u([cl[n] for n in nrs],
                                           [s[n] >= pv[(n - 1) % M.PARTI] and not con[n] for n in nrs])
        pe[cine] = met
    ok = [p["nr"] for p in per if maj[p["nr"]] != "I"]
    pos = [maj[n] in ("D", "C") for n in ok]
    b = _boot(pos, [reg["stare"](n) for n in ok], [reg["uniune_080+stare"](n) for n in ok])
    c, r = pe["majoritate"]["uniune_080+stare"], pe["majoritate"]["stare"]
    a_ok = bool(b["delta_acoperire_i95"] and b["delta_acoperire_i95"][0] > 0)
    b_ok = bool(c["precizie"] is not None and r["precizie"] is not None and c["precizie"] >= r["precizie"] - MARJA_PRECIZIE)
    c_ok = c["contradictii_unite"] <= r["contradictii_unite"]
    trece = a_ok and b_ok and c_ok
    acord = {}
    for x, y in (("1", "2"), ("1", "3"), ("2", "3")):
        bx = [("U" if et[x][n] in "DC" else "S" if et[x][n] in "AK" else "I") for n in maj]
        by = [("U" if et[y][n] in "DC" else "S" if et[y][n] in "AK" else "I") for n in maj]
        z = [(u, v) for u, v in zip(bx, by) if "I" not in (u, v)]
        acord[f"{x}-{y}"] = L._kappa([u for u, _ in z], [v for _, v in z])
    from collections import Counter
    return {"versiune": VERSIUNE, "stare": "calculat", "calculat_la": int(time.time() * 1000),
            "amprenta_lot": public["amprenta"], "n": len(per), "clase_majoritate": dict(Counter(maj.values())),
            "acord_binar": acord, "prereg": PREREG, "pe_etichetator": pe, "bootstrap_candidat_vs_reper": b,
            "criterii": {"a_acoperire": a_ok, "b_precizie": b_ok, "c_contradictii": c_ok},
            "verdict": "TRECE: uniunea 0,80 + stare bate reperul pe lotul 2" if trece
            else "NU trece: uniunea 0,80 + stare nu intră nici în umbră",
            "trece": trece, "sha256_onnx": rez.get("sha256_onnx"), "influenta_pe_ordine": 0}


# ---------------------------------------------------------------- pasul din aplicație
def pas(store, rad: Path, rapoarte: Path, acum: float | None = None) -> dict:
    """Din `stiri_minilm.pas` (deci numai pe baza reală, cel mult o dată la 2 min): construiește lotul o dată, apoi
    așteaptă etichetele; cu etichetele pune lucrarea MiniLM; cu similaritățile scrie examenul o dată."""
    acum = time.time() if acum is None else acum
    if store is None or rapoarte is None:
        return {"stare": "fara_baza"}
    rapoarte = Path(rapoarte)
    acum_ms = int(acum * 1000)
    public = _citeste(rapoarte / PERECHI_NUME)
    if public.get("versiune") != VERSIUNE or not public.get("perechi"):
        if acum_ms < T0_MS + MIN_FEREASTRA_MS:
            return {"stare": "asteapta_fereastra", "construit_dupa_utc_ms": T0_MS + MIN_FEREASTRA_MS}
        t1 = min(acum_ms, T0_MS + MAX_FEREASTRA_MS)
        rows = store.query("SELECT id, avail_ts, title, source, symbols FROM news WHERE avail_ts >= ? AND avail_ts < ?",
                           (T0_MS, t1))
        public, intern = construieste(rows, T0_MS, t1)
        if public["n"] < MIN_PERECHI and acum_ms < T0_MS + MAX_FEREASTRA_MS:
            return {"stare": "prea_putine_perechi", "n": public["n"], "titluri": public["titluri_in_fereastra"]}
        public["construit_la"] = acum_ms
        _scrie(rapoarte / INTERN_NUME, intern)
        _scrie(rapoarte / PERECHI_NUME, public)
        return {"stare": "lot_construit", "n": public["n"], "amprenta": public["amprenta"]}
    et = etichete_lot(public)
    if et is None:
        return {"stare": "asteapta_etichete", "n": len(public["perechi"]), "amprenta": public["amprenta"]}
    if et.get("_alt_lot") or et.get("_invalid"):
        return {"stare": "etichete_invalide", "detaliu": "alt lot" if et.get("_alt_lot") else f"etichetatorul {et['_invalid']}"}
    rez = _citeste(rapoarte / REZULTAT_NUME)
    if not (rez.get("amprenta_lot") == public["amprenta"] and rez.get("perechi")):
        from . import stiri_minilm as M
        st = M._pune(Path(rad), LUCRARE, date_minilm(public), DATE_NUME, [DATE_NUME, REZULTAT_NUME],
                     "culoarul Știri (aplicația), rularea 35",
                     "M2 / 07 §2.1 + §5: similaritatea MiniLM pe lotul 2 (după etichetare), numai din cache", acum)
        if rez.get("eroare") and rez.get("amprenta_lot") == public["amprenta"]:
            st["eroare_lucrare"] = rez.get("eroare")
        return st
    ex = _citeste(rapoarte / EXAMEN_NUME)
    if ex.get("versiune") == VERSIUNE and ex.get("amprenta_lot") == public["amprenta"] and ex.get("stare") == "calculat":
        return {"stare": "examen_gata", "verdict": ex.get("verdict")}
    ex = examen(public, et, rez)
    _scrie(rapoarte / EXAMEN_NUME, ex)
    return {"stare": "examen_scris", "verdict": ex.get("verdict")}
