"""Examenul EVENIMENTULUI și al STĂRII din extracția structurată, pe lotul etichetat orb (mandatul 07 §2.3 + §5; culoarul
Știri, rularea 41, 12.12.2026).

De ce: rularea 40 a examinat Qwen3-4B numai pe TIP (fapt / previziune / negare / altul) și DECIZIE: „nu trece” (TIP 0,756,
inversiuni 13, dovada 0,949). 07 §2.3 cere însă și evenimentul și starea anunțat / confirmat / corectat — câmpurile care ar
lega o știre de `uf_evenimente` (ce fel de eveniment, s-a produs sau e doar anunțat). Lucrarea de pe stație le-a scos deja
pe toate cele 295 de titluri (`rapoarte\\stiri_qwen_extr.json`), dar fără etichete nu se putea spune dacă sunt corecte.
Aplicația are deja o regulă pentru eveniment, folosită în vocea știri: `news.categorize` (hack / reglementare /
etf_institutional / macro / rezultate / listare / parteneriat / lansare / altele, cu ponderile `news.IMPORTANTA`).

1. Etichetele: `stiri_extragere_etichete2` — 3 etichetatori orbi (numai titlul + ghidul), înghețate înaintea oricărei citiri
   a ieșirii Qwen pe titlu și înaintea regulilor pe lot. Referința = majoritatea (≥ 2 din 3); titlurile fără majoritate
   (3 etichete diferite) sunt scoase din numitor și numărate separat.
2. EVENIMENT, nivelul grosier = taxonomia aplicației (`GRUPA`, fixată înainte): listare + delistare → listare;
   reglementare + juridic → reglementare; etf → etf_institutional; achizitie + parteneriat → parteneriat; pret + altul →
   altele; hack, rezultate, lansare, macro neschimbate. Reperul = `news.categorize(titlu)`, regula folosită azi.
   Nivelul fin (13 clase) e raportat numai pentru Qwen (regulile nu au clasele fine).
3. STARE: reperul pe reguli (fixat înainte) = „corectat” dacă `stiri_stare` vede corecția; altfel din `stiri_extragere.
   reguli`: P → anunțat, F / N → confirmat (regulile nu spun niciodată „necunoscut”). Reperul trivial „mereu confirmat”
   e raportat alături.
4. ENTITATEA: descriptiv (fără verdict): Qwen „se potrivește” cu un etichetator dacă un șir normalizat îl conține pe
   celălalt; acordul etichetatorilor între ei, la fel.

Trecerea NU dă influență: e o propunere pentru sesiunea principală (eveniment: categoria Qwen în umbră lângă
`news.categorize`; stare: legarea de `uf_evenimente` numai pentru „confirmat”). Tonul pozitiv nu înseamnă LONG; nimic de
aici nu ajunge la direcție, decizii, ordine sau mărimi. Influența pe ordine = 0. Numai citire; scrie un singur raport.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import time
from collections import Counter
from pathlib import Path

VERSIUNE = "stiri-extr-2"
EXAMEN_NUME = "stiri_qwen_examen_ev.json"
REZULTAT_NUME = "stiri_qwen_extr.json"
BOOTSTRAP = 2000
SAMANTA = 20261212

# codul etichetei fine → clasa grosieră a aplicației (`news.CATEGORII` + „altele”)
GRUPA = {"L": "listare", "D": "listare", "R": "reglementare", "J": "reglementare", "E": "etf_institutional",
         "H": "hack", "Z": "rezultate", "Q": "parteneriat", "T": "parteneriat", "N": "lansare", "M": "macro",
         "P": "altele", "A": "altele"}
ST_NUME = {"a": "anuntat", "c": "confirmat", "k": "corectat", "n": "necunoscut"}

PREREG = {
    "scris": "12.12.2026 ~17:15 ora României, rularea 41: după înghețarea etichetelor (17:09, sha256 bdfd2e5a6afe) și "
             "înainte de a citi pe titlu ieșirea Qwen (eveniment / stare / entitate) sau regulile pe lot. Văzut înainte: "
             "numai numărătorile agregate ale lui Qwen din `stiri_qwen_examen.json` (r40)",
    "referinta": "majoritatea (≥ 2 din 3) a celor 3 etichetatori orbi; titlurile fără majoritate scoase din numitor",
    "eveniment": {
        "nivel": "grosier = taxonomia `news.categorize` (GRUPA)",
        "reper": "news.categorize(titlu)",
        "trece_daca": {
            "e1": "acuratețea lui Qwen ≥ 0,80",
            "e2": "Qwen − reguli: limita de jos a intervalului bootstrap 95% (2.000 de reeșantionări pe titluri) > 0",
            "e3": "macro-F1 Qwen (clasele prezente în majoritate) ≥ macro-F1 reguli",
        },
    },
    "stare": {
        "reper": "corectat dacă stiri_stare.corectat; altfel TIP-ul regulilor: P → anuntat, F / N → confirmat",
        "trece_daca": {
            "s1": "acuratețea lui Qwen ≥ 0,80",
            "s2": "Qwen − reguli: limita de jos a intervalului bootstrap 95% > 0",
            "s3": "precizia lui „confirmat” la Qwen ≥ 0,90 (un anunț / zvon luat drept faptă împlinită e eroarea care "
                  "ar declanșa greșit)",
        },
    },
    "verdict": "câte un verdict pe câmp, numai pe rezultatul Qwen „gata”; „trece” = toate criteriile câmpului. Trecerea "
               "NU dă influență: e o propunere pentru sesiunea principală, în umbră, cu examenul prospectiv separat",
}

_cache = {}


# ------------------------------------------------------------------------------------------------ etichetele
def etichete():
    """(titluri, {etichetator: (EV, ST, ENT)}) sau None dacă modulele lipsesc / nu se potrivesc cu lotul."""
    try:
        from . import stiri_extragere as X
        from . import stiri_extragere_etichete2 as E2
    except Exception:                                   # noqa: BLE001
        return None
    et1 = X.etichete()
    if et1 is None:
        return None
    tit = et1[0]
    if X.amprenta(tit) != E2.AMPRENTA:
        return None
    n = len(tit)
    pe = {k: (E2.ETICHETE_EV[k], E2.ETICHETE_ST[k], list(E2.ETICHETE_ENT[k])) for k in sorted(E2.ETICHETE_EV)}
    if len(pe) < 3 or any(len(a) != n or len(b) != n or len(c) != n for a, b, c in pe.values()):
        return None
    return tit, pe


def majoritate(coloane) -> list:
    """Eticheta cu ≥ 2 voturi pe fiecare poziție, altfel None."""
    out = []
    for i in range(len(coloane[0])):
        v, c = Counter(col[i] for col in coloane).most_common(1)[0]
        out.append(v if c >= 2 else None)
    return out


def kappa_fleiss(coloane, categorii) -> float:
    from .stiri_extragere import kappa_fleiss as kf
    return kf(coloane, categorii)


# ------------------------------------------------------------------------------------------------ reperele pe reguli
def reguli_ev(titlu: str) -> str:
    from .news import categorize
    return categorize(titlu)


def reguli_st(titlu: str) -> str:
    from .stiri_extragere import reguli
    from .stiri_stare import stare
    if stare(titlu)["corectat"]:
        return "k"
    return "a" if reguli(titlu)[0] == "P" else "c"


# ------------------------------------------------------------------------------------------------ măsurile
def _acur(ref, x) -> tuple:
    idx = [i for i, r in enumerate(ref) if r is not None]
    ok = sum(ref[i] == x[i] for i in idx)
    return ok, len(idx)


def _macro_f1(ref, x) -> float:
    idx = [i for i, r in enumerate(ref) if r is not None]
    clase = sorted({ref[i] for i in idx})
    f = []
    for c in clase:
        tp = sum(ref[i] == c and x[i] == c for i in idx)
        fp = sum(ref[i] != c and x[i] == c for i in idx)
        fn = sum(ref[i] == c and x[i] != c for i in idx)
        f.append(2 * tp / max(2 * tp + fp + fn, 1))
    return round(sum(f) / max(len(f), 1), 4)


def _pe_clasa(ref, x) -> dict:
    idx = [i for i, r in enumerate(ref) if r is not None]
    out = {}
    for c in sorted({ref[i] for i in idx} | {x[i] for i in idx}):
        tp = sum(ref[i] == c and x[i] == c for i in idx)
        out[c] = {"majoritate": sum(ref[i] == c for i in idx), "prezis": sum(x[i] == c for i in idx), "corect": tp}
    return out


def _confuzii(ref, x, k=12) -> dict:
    return dict(Counter(f"{ref[i]}>{x[i]}" for i in range(len(ref)) if ref[i] is not None and ref[i] != x[i])
                .most_common(k))


def _bootstrap(ref, a, b, reps=BOOTSTRAP, seed=SAMANTA) -> list:
    """Interval 95% pentru acuratețe(a) − acuratețe(b), reeșantionând titlurile cu majoritate."""
    x = [int(r == u) - int(r == v) for r, u, v in zip(ref, a, b) if r is not None]
    n = len(x)
    if not n:
        return [0.0, 0.0]
    rng = random.Random(seed)
    m = sorted(sum(x[rng.randrange(n)] for _ in range(n)) / n for _ in range(reps))
    return [round(m[int(0.025 * reps)], 4), round(m[int(0.975 * reps) - 1], 4)]


def _scor(ref, x) -> dict:
    ok, n = _acur(ref, x)
    return {"n": n, "corect": ok, "acuratete": round(ok / max(n, 1), 4), "macro_f1": _macro_f1(ref, x),
            "pe_clasa": _pe_clasa(ref, x), "confuzii": _confuzii(ref, x)}


def _norm_ent(s) -> str:
    s = (s or "").replace("’", "'").replace("‘", "'").lower()
    s = re.sub(r"[^\w$&.' -]+", " ", s)
    s = re.sub(r"'s\b", "", s)
    return re.sub(r"\s+", " ", s).strip(" .'-")


def potrivire_ent(a, b) -> bool:
    """Două entități se potrivesc dacă, normalizate, una o conține pe cealaltă (amândouă „necunoscut” = potrivire)."""
    x, y = _norm_ent(a), _norm_ent(b)
    if not x or not y:
        return False
    if x == "necunoscut" or y == "necunoscut":
        return x == y
    return x in y or y in x


# ------------------------------------------------------------------------------------------------ examenul
def examen(rez: dict, et=None) -> dict:
    et = et or etichete()
    if et is None:
        return {"versiune": VERSIUNE, "stare": "fara_etichete"}
    tit, pe = et
    n = len(tit)
    from .stiri_extragere import amprenta
    k3 = sorted(pe)
    ev_fin = [pe[k][0] for k in k3]
    ev_gros = [[GRUPA[c] for c in col] for col in ev_fin]
    st_col = [pe[k][1] for k in k3]
    m_ev = majoritate(ev_gros)
    m_evf = majoritate(ev_fin)
    m_st = majoritate(st_col)
    out = {"versiune": VERSIUNE, "stare": "calculat", "amprenta_lot": amprenta(tit), "n_titluri": n, "prereg": PREREG,
           "calculat_la": int(time.time()),
           "acord": {"eveniment_fin_fleiss": round(kappa_fleiss(ev_fin, sorted(GRUPA)), 3),
                     "eveniment_grosier_fleiss": round(kappa_fleiss(ev_gros, sorted(set(GRUPA.values()))), 3),
                     "stare_fleiss": round(kappa_fleiss(st_col, "ackn"), 3),
                     "fara_majoritate": {"eveniment_grosier": sum(x is None for x in m_ev),
                                         "eveniment_fin": sum(x is None for x in m_evf),
                                         "stare": sum(x is None for x in m_st)},
                     "unanime": {"eveniment_grosier": sum(len(set(c[i] for c in ev_gros)) == 1 for i in range(n)),
                                 "stare": sum(len(set(c[i] for c in st_col)) == 1 for i in range(n))},
                     "majoritate_eveniment": dict(Counter(x for x in m_ev if x).most_common()),
                     "majoritate_eveniment_fin": dict(Counter(x for x in m_evf if x).most_common()),
                     "majoritate_stare": dict(Counter(ST_NUME[x] for x in m_st if x).most_common())}}
    r_ev = [reguli_ev(t) for _, t in tit]
    r_st = [reguli_st(t) for _, t in tit]
    out["reguli"] = {"eveniment": _scor(m_ev, r_ev), "stare": _scor(m_st, r_st),
                     "stare_mereu_confirmat": _scor(m_st, ["c"] * n)["acuratete"]}
    out["etichetatori_fata_de_ceilalti"] = {}
    for j, k in enumerate(k3):
        alti = [c for jj, c in enumerate(ev_gros) if jj != j]
        alti_st = [c for jj, c in enumerate(st_col) if jj != j]
        ref_e = [alti[0][i] if alti[0][i] == alti[1][i] else None for i in range(n)]
        ref_s = [alti_st[0][i] if alti_st[0][i] == alti_st[1][i] else None for i in range(n)]
        out["etichetatori_fata_de_ceilalti"][k] = {"eveniment": _scor(ref_e, ev_gros[j])["acuratete"],
                                                   "stare": _scor(ref_s, st_col[j])["acuratete"]}
    q = {str(r.get("id")): r for r in (rez.get("rezultate") or [])}
    if not q:
        out["stare"] = "fara_iesire_qwen"
        out["verdict"] = {"eveniment": "nedecis", "stare": "nedecis"}
        return out
    from .stiri_extragere_etichete2 import EV_COD, ST_COD
    ok_json = [bool(q.get(i_, {}).get("json_ok")) for i_, _ in tit]
    q_evf = [EV_COD.get(q[i_].get("eveniment"), "?") if ok_json[j] else "?" for j, (i_, _) in enumerate(tit)]
    q_ev = [GRUPA.get(c, "?") for c in q_evf]
    q_st = [ST_COD.get(q[i_].get("stare"), "?") if ok_json[j] else "?" for j, (i_, _) in enumerate(tit)]
    s_ev, s_st = _scor(m_ev, q_ev), _scor(m_st, q_st)
    out["qwen_rulare"] = {k: rez.get(k) for k in ("stare", "model", "sha256", "varianta", "terminat_la",
                                                   "versiune_script")}
    out["qwen"] = {"eveniment": s_ev, "eveniment_fin": _scor(m_evf, q_evf), "stare": s_st,
                   "json_valid": round(sum(ok_json) / max(n, 1), 4)}
    out["qwen_pe_etichetator"] = {k: {"eveniment": _scor(ev_gros[j], q_ev)["acuratete"],
                                      "stare": _scor(list(st_col[j]), q_st)["acuratete"]} for j, k in enumerate(k3)}
    out["reguli_pe_etichetator"] = {k: {"eveniment": _scor(ev_gros[j], r_ev)["acuratete"],
                                        "stare": _scor(list(st_col[j]), r_st)["acuratete"]} for j, k in enumerate(k3)}
    iv_ev = _bootstrap(m_ev, q_ev, r_ev)
    iv_st = _bootstrap(m_st, q_st, r_st)
    out["qwen_minus_reguli"] = {
        "eveniment": {"delta": round(s_ev["acuratete"] - out["reguli"]["eveniment"]["acuratete"], 4), "ic95": iv_ev},
        "stare": {"delta": round(s_st["acuratete"] - out["reguli"]["stare"]["acuratete"], 4), "ic95": iv_st}}
    conf_q = [i for i in range(n) if q_st[i] == "c" and m_st[i] is not None]
    prec_c = sum(m_st[i] == "c" for i in conf_q) / max(len(conf_q), 1)
    conf_r = [i for i in range(n) if r_st[i] == "c" and m_st[i] is not None]
    out["precizie_confirmat"] = {"qwen": round(prec_c, 4), "qwen_n": len(conf_q),
                                 "anuntat_luat_confirmat_qwen": sum(m_st[i] == "a" for i in conf_q),
                                 "reguli": round(sum(m_st[i] == "c" for i in conf_r) / max(len(conf_r), 1), 4),
                                 "reguli_n": len(conf_r),
                                 "anuntat_luat_confirmat_reguli": sum(m_st[i] == "a" for i in conf_r)}
    # entitatea (descriptiv)
    ent = {k: pe[k][2] for k in k3}
    q_ent = [q[i_].get("entitate") if ok_json[j] else None for j, (i_, _) in enumerate(tit)]
    pot = [sum(potrivire_ent(q_ent[i], ent[k][i]) for k in k3) for i in range(n)]
    acord_et = [sum(potrivire_ent(ent[a][i], ent[b][i]) for a, b in ((k3[0], k3[1]), (k3[0], k3[2]), (k3[1], k3[2])))
                for i in range(n)]
    out["entitate"] = {"qwen_cu_majoritatea": round(sum(p >= 2 for p in pot) / max(n, 1), 4),
                       "qwen_cu_cel_putin_unul": round(sum(p >= 1 for p in pot) / max(n, 1), 4),
                       "etichetatori_perechi": round(sum(acord_et) / max(3 * n, 1), 4),
                       "qwen_necunoscut": sum(_norm_ent(x) == "necunoscut" for x in q_ent)}
    crit_ev = {"e1": s_ev["acuratete"] >= 0.80, "e2": iv_ev[0] > 0,
               "e3": s_ev["macro_f1"] >= out["reguli"]["eveniment"]["macro_f1"]}
    crit_st = {"s1": s_st["acuratete"] >= 0.80, "s2": iv_st[0] > 0, "s3": prec_c >= 0.90}
    out["criterii"] = {"eveniment": crit_ev, "stare": crit_st}
    if rez.get("stare") != "gata":
        out["stare"] = "partial"
        out["verdict"] = {"eveniment": "nedecis (rezultat parțial)", "stare": "nedecis (rezultat parțial)"}
    else:
        out["verdict"] = {"eveniment": "trece" if all(crit_ev.values()) else "nu trece",
                          "stare": "trece" if all(crit_st.values()) else "nu trece"}
    out["exemple_erori"] = {
        "eveniment": [{"titlu": tit[i][1], "majoritate": m_ev[i], "qwen": q_ev[i], "qwen_fin": q_evf[i],
                       "reguli": r_ev[i]} for i in range(n) if m_ev[i] is not None and q_ev[i] != m_ev[i]][:25],
        "stare": [{"titlu": tit[i][1], "majoritate": ST_NUME.get(m_st[i]), "qwen": ST_NUME.get(q_st[i], q_st[i]),
                   "reguli": ST_NUME.get(r_st[i])} for i in range(n) if m_st[i] is not None and q_st[i] != m_st[i]][:25]}
    return out


# ------------------------------------------------------------------------------------------------ pasul
def _citeste(p: Path) -> dict:
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:                                   # noqa: BLE001
        return {}


def _scrie(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def pas(store=None, rad: Path | None = None, rapoarte: Path | None = None, acum: float | None = None) -> dict:
    """Din `stiri_minilm.pas` (după `stiri_extragere.pas`, numai pe baza reală): când rezultatul Qwen al lotului există,
    scrie examenul o singură dată pe rezultat (cheia = sha256 pe rezultate + versiunea). Nu pune nicio lucrare."""
    if rapoarte is None:
        return {"stare": "nu_e_baza_aplicatiei"}
    rapoarte = Path(rapoarte)
    et = etichete()
    if et is None:
        return {"stare": "fara_etichete"}
    from .stiri_extragere import amprenta
    rez = _citeste(rapoarte / REZULTAT_NUME)
    if rez.get("amprenta_lot") != amprenta(et[0]) or not rez.get("rezultate"):
        return {"stare": "fara_rezultat_qwen"}
    if rez.get("stare") not in ("gata", "partial"):
        return {"stare": "rezultat_" + str(rez.get("stare"))}
    cheie = VERSIUNE + ":" + str(rez.get("stare")) + ":" + hashlib.sha256(
        json.dumps(rez.get("rezultate"), sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    ex = _citeste(rapoarte / EXAMEN_NUME)
    if ex.get("cheie_rezultat") == cheie:
        return {"stare": "examen_gata", "verdict": ex.get("verdict")}
    ex = examen(rez, et)
    ex["cheie_rezultat"] = cheie
    _scrie(rapoarte / EXAMEN_NUME, ex)
    return {"stare": "examen_scris", "verdict": ex.get("verdict")}
