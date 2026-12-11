"""Radar — controlul panoului „Compania AI” (PLAN A7): DB = API = UI pe același `as_of`.

`verificare(db)` întoarce exact răspunsul `/api/academie` (company.academy_read.sumar) și, lângă el, aceleași cifre
renumărate DIRECT din registrele `acad_*`, cu interogări scrise independent (alt drum prin date: registrul barelor față
de registrul prognozelor, ceasul scrierii față de eticheta mediului, starea analiștilor față de constanta din API).
Citirea și renumărarea se fac pe aceeași stare a bazei: amprenta registrelor se ia înainte și după; dacă academia a scris
între timp, citirea se reia (cel mult 3 încercări). Panoul randează sumarul din ACEST răspuns și compară apoi ce a scris
în pagină cu cifrele API (UI = API), deci toate trei se referă la același `as_of`.

Numai citire: conexiune read-only, fără creare de tabele, fără scrieri.
"""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from .company import academy_read

H = 3_600_000
INCERCARI = 3


def _ro(db):
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def _are(con) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = 'acad_bare'").fetchone() is not None


def _amprenta(con) -> tuple:
    """Se schimbă la orice scriere a academiei: bare, puls, evenimente, scoruri, stări, încercări."""
    q = lambda s: con.execute(s).fetchone()  # noqa: E731
    return (tuple(q("SELECT COUNT(*), MAX(ts) FROM acad_bare")),
            (q("SELECT scris_la FROM acad_puls WHERE cheie = 'puls'") or [None])[0],
            q("SELECT MAX(id) FROM acad_evenimente")[0],
            q("SELECT MAX(actualizat_la) FROM acad_scor")[0],
            q("SELECT MAX(actualizat_la) FROM acad_stare")[0],
            tuple(q("SELECT COUNT(*), MAX(decizie_ts), MAX(creat_la) FROM acad_trials")))


def _db(con, acum: int) -> dict:
    """Cifrele panoului, renumărate din registre pe alt drum decât academy_read."""
    q = lambda s, *a: con.execute(s, a).fetchone()  # noqa: E731
    ub = q("SELECT MAX(ts) FROM acad_prognoze")[0]                      # API: MAX(ts) din acad_bare
    st = {r[0]: r[1] for r in con.execute("SELECT stare, COUNT(*) FROM acad_stare GROUP BY 1")}
    emis = {r[0] for r in con.execute("SELECT analyst_id FROM acad_stare WHERE prima_prognoza IS NOT NULL")}
    tr = [(r[0], r[1]) for r in con.execute("SELECT analyst_id, stare FROM acad_trials")]
    sh_tot = q("SELECT COUNT(*) FROM acad_prognoze WHERE mediu = 'shadow'")[0]
    sh_ok = q("SELECT COUNT(*) FROM acad_prognoze WHERE mediu = 'shadow' AND scris_la < ts + h * ?", H)[0]
    sh_h = [dict(h=r[0], n=r[1]) for r in con.execute(
        "SELECT h, COUNT(*) FROM acad_prognoze WHERE mediu = 'shadow' AND scris_la >= ts + h * ? GROUP BY h ORDER BY h", (H,))]
    return {
        "definiti": q("SELECT COUNT(*) FROM acad_roluri")[0],
        "au_emis_la_ultima_bara": q("SELECT COUNT(DISTINCT analyst_id) FROM acad_prognoze WHERE ts = ?", ub)[0] if ub else 0,
        "cu_model_antrenat_la_ultima_bara": q("SELECT COUNT(DISTINCT analyst_id) FROM acad_prognoze WHERE ts = ? AND model != 'ctl'", ub)[0] if ub else 0,
        "asteapta_date": st.get("asteapta_date", 0),
        "lucreaza": st.get("lucreaza", 0),
        "cu_influenta": q("SELECT COUNT(*) FROM acad_stare WHERE COALESCE(influenta, 'niciuna') NOT IN ('niciuna', '', 'cercetare', 'experiment_virtual')")[0],
        "bare": q("SELECT COUNT(DISTINCT ts) FROM acad_prognoze")[0] + q("SELECT COUNT(*) FROM acad_bare WHERE n_prognoze = 0")[0],
        "ultima_bara": max([x for x in (ub, q("SELECT MAX(ts) FROM acad_bare WHERE n_prognoze = 0")[0]) if x is not None], default=None),
        "prognoze": q("SELECT COALESCE(SUM(n_prognoze), 0) FROM acad_bare")[0],   # registrul barelor, nu numărătoarea prognozelor
        "prognoze_inainte_de_rezultat": sh_ok,
        "_shadow_total": sh_tot, "_shadow_dupa_rezultat": sh_h,
        "in_examinare": sum(1 for a, s in tr if s == "in_examinare" and a in emis),
        "in_examinare_toti": sum(1 for a, s in tr if s == "in_examinare"),
        "retrase": sum(1 for a, s in tr if s in ("retras", "respins") and a in emis),
        "promovate": sum(1 for a, s in tr if s == "promovat_cercetare" and a in emis),
        "zile_cu_rezultat": q("SELECT COUNT(DISTINCT ts / 86400000) FROM acad_scor WHERE stare = 'complete' AND h = 6")[0],
        "date_proaspete": bool(ub is not None and acum - ub <= academy_read.DATE_VECHI_MS),
    }


# cifra din panou → (eticheta, de unde o ia API-ul, cum o renumără controlul)
CIFRE = [
    ("definiti", "Posturi definite", "astazi.definiti", "COUNT(acad_roluri)"),
    ("au_emis_la_ultima_bara", "Analiști care lucrează (ultima bară)", "astazi.au_emis_la_ultima_bara",
     "analiști distincți în acad_prognoze la ultima bară (API: acad_bare.n_analisti)"),
    ("cu_model_antrenat_la_ultima_bara", "Cu model antrenat", "astazi.cu_model_antrenat_la_ultima_bara",
     "analiști cu un model ≠ martor la ultima bară din acad_prognoze"),
    ("asteapta_date", "Așteaptă date", "astazi.asteapta_date", "acad_stare = asteapta_date"),
    ("cu_influenta", "Cu influență", "astazi.cu_influenta",
     "acad_stare.influenta ≠ „niciuna” (nivel calculat de company.influenta: cercetare / experiment virtual / politică simulată)"),
    ("bare", "Bare", "astazi.bare", "bare distincte în acad_prognoze + barele fără prognoze (API: COUNT acad_bare)"),
    ("ultima_bara", "Ultima bară", "astazi.ultima_bara", "MAX(ts) din acad_prognoze și barele fără prognoze (API: MAX acad_bare)"),
    ("prognoze", "Prognoze", "astazi.prognoze", "Σ acad_bare.n_prognoze (API: COUNT acad_prognoze)"),
    ("prognoze_inainte_de_rezultat", "Scrise înainte de rezultat", "astazi.prognoze_inainte_de_rezultat",
     "după ceas: mediu shadow ȘI scris_la < bara + orizontul (API: eticheta mediu = shadow)"),
    ("in_examinare", "Încercări în examen", "astazi.incercari.in_examinare",
     "acad_trials în examen, ale analiștilor care au emis"),
    ("retrase", "Încercări retrase", "astazi.incercari.retras+respins", "acad_trials retras / respins, ale analiștilor care au emis"),
    ("promovate", "Încercări promovate", "astazi.incercari.promovat_cercetare", "acad_trials promovat_cercetare"),
    ("zile_cu_rezultat", "Zile cu rezultat", "astazi.zile_cu_rezultat", "zile distincte cu scor complet la h 6"),
    ("date_proaspete", "Date proaspete", "astazi.date_proaspete", "as_of − ultima bară ≤ 2 h 20 min"),
    ("lucreaza_roluri", "Σ „lucrează” pe roluri", "Σ roluri[].lucreaza", "acad_stare = lucreaza"),
    ("lucreaza_birouri", "Σ „lucrează” pe birouri", "Σ birouri[].lucreaza", "acad_stare = lucreaza"),
    ("asteapta_birouri", "Σ „așteaptă” pe birouri", "Σ birouri[].asteapta", "acad_stare = asteapta_date"),
    ("examen_birouri", "Σ „în examen” pe birourile care lucrează", "Σ birouri[lucreaza > 0].in_examinare",
     "acad_trials în examen, ale analiștilor care au emis"),
]


def _api(S: dict) -> dict:
    A = S.get("astazi") or {}
    tr = A.get("incercari") or {}
    br = S.get("birouri") or []
    return {
        "definiti": A.get("definiti"), "au_emis_la_ultima_bara": A.get("au_emis_la_ultima_bara"),
        "cu_model_antrenat_la_ultima_bara": A.get("cu_model_antrenat_la_ultima_bara"),
        "asteapta_date": A.get("asteapta_date"), "cu_influenta": A.get("cu_influenta"), "bare": A.get("bare"),
        "ultima_bara": A.get("ultima_bara"), "prognoze": A.get("prognoze"),
        "prognoze_inainte_de_rezultat": A.get("prognoze_inainte_de_rezultat"),
        "in_examinare": tr.get("in_examinare", 0), "retrase": tr.get("retras", 0) + tr.get("respins", 0),
        "promovate": tr.get("promovat_cercetare", 0), "zile_cu_rezultat": A.get("zile_cu_rezultat"),
        "date_proaspete": A.get("date_proaspete"),
        "lucreaza_roluri": sum(r.get("lucreaza", 0) for r in S.get("roluri") or []),
        "lucreaza_birouri": sum(b.get("lucreaza", 0) for b in br),
        "asteapta_birouri": sum(b.get("asteapta", 0) for b in br),
        "examen_birouri": sum(b.get("in_examinare", 0) for b in br if b.get("lucreaza")),
    }


def _db_pt(D: dict, cheie: str):
    return {"lucreaza_roluri": D["lucreaza"], "lucreaza_birouri": D["lucreaza"], "asteapta_birouri": D["asteapta_date"],
            "examen_birouri": D["in_examinare"]}.get(cheie, D.get(cheie))


def verificare(db, acum_ms: int | None = None) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    con = _ro(db)
    try:
        if not _are(con):
            S = academy_read.sumar(db, acum)
            return {"as_of": acum, "sumar": S, "control": None}
        for k in range(1, INCERCARI + 1):
            a0 = _amprenta(con)
            S = academy_read.sumar(db, acum)          # exact răspunsul /api/academie, cu același as_of
            D = _db(con, acum)
            a1 = _amprenta(con)
            if a0 == a1:
                break
        stabila = a0 == a1
        rez = (con.execute("SELECT valoare, scris_la FROM acad_puls WHERE cheie = 'rezervare'").fetchone() or [None, None])
    finally:
        con.close()
    if not S.get("pornita"):
        return {"as_of": acum, "sumar": S, "control": None}
    P = _api(S)
    ver = []
    for cheie, et, din_api, cum in CIFRE:
        a, d = P.get(cheie), _db_pt(D, cheie)
        ver.append({"cheie": cheie, "cifra": et, "api": a, "db": d, "egal": a == d, "api_din": din_api, "db_cum": cum,
                    "diferenta": (a - d) if isinstance(a, (int, float)) and isinstance(d, (int, float))
                    and not isinstance(a, bool) and not isinstance(d, bool) else None})
    dif = [v for v in ver if not v["egal"]]
    note = []
    if D["_shadow_dupa_rezultat"]:
        n = sum(x["n"] for x in D["_shadow_dupa_rezultat"])
        hs = ", ".join(f"h {x['h']}: {x['n']}" for x in D["_shadow_dupa_rezultat"])
        note.append(f"{n} din {D['_shadow_total']} prognoze etichetate „shadow” (înainte de rezultat) au fost scrise după ce "
                    f"rezultatul lor era cunoscut ({hs}): eticheta mediului se pune la 2 h de la bară, nu la bară + orizont.")
    if D["in_examinare_toti"] != D["in_examinare"]:
        note.append(f"„În examen”: {D['in_examinare']} ale analiștilor care lucrează (cifra din panou) + "
                    f"{D['in_examinare_toti'] - D['in_examinare']} ale celor care așteaptă date (fără prognoze, deci fără rezultat).")
    return {"as_of": acum, "sumar": S, "control": {
        "as_of": acum, "stabila": stabila, "citiri": k, "academia_scria": bool(rez[0] == "ocupat" and rez[1] and acum - rez[1] < 20 * 60_000),
        "n": len(ver), "n_egale": len(ver) - len(dif), "verificari": ver,
        "diferente": [{"cifra": v["cifra"], "api": v["api"], "db": v["db"], "diferenta": v["diferenta"], "db_cum": v["db_cum"]} for v in dif],
        "note": note, "shadow_dupa_rezultat": D["_shadow_dupa_rezultat"], "shadow_total": D["_shadow_total"],
        "in_examinare_toti": D["in_examinare_toti"]}}
