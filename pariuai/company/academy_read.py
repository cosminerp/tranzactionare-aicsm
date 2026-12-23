"""Citirea academiei pentru panou: numai SELECT pe o conexiune read-only (fără creare / migrare de tabele, fără scrieri).
Toate răspunsurile poartă același `as_of` (momentul citirii) și perioada la care se referă fiecare număr."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from . import registry
from .academy import H, H_PRINCIPAL, REGULI, ROLURI, VERSIUNE

DATE_VECHI_MS = 2 * H + 20 * 60_000      # ultima bară mai veche de atât = „date întârziate”, chiar dacă programul răspunde


def _ro(db):
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def _are(con) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = 'acad_bare'").fetchone() is not None


def _j(x):
    try:
        return json.loads(x) if x else None
    except Exception:                    # noqa: BLE001
        return None


def _trial(r) -> dict:
    d = dict(r)
    d["rezultat"] = _j(d.get("rezultat"))
    d["spec"] = _j(d.get("spec"))
    d["versiuni"] = _j(d.get("versiuni"))
    return d


def _nota_influenta(con) -> str:
    """Mandatul 12 §3: nota din stare calculată (înlocuiește textul fix)."""
    niv = {}
    for (v,) in con.execute("SELECT COALESCE(influenta, 'niciuna') FROM acad_stare").fetchall():
        k = str(v).split(":")[0]
        niv[k] = niv.get(k, 0) + 1
    txt = (f"{niv.get('ordin_simulat', 0)} analiști decisivi în ordinele simulate ale contului virtual al firmei (versiunea principală, "
           f"coordonatorul ar decide altfel fără ei) · {niv.get('politica_simulata', 0)} folosiți de politica simulată fără să fi schimbat "
           f"decizia în 24 h · {niv.get('experiment_virtual', 0)} în experiment virtual · {niv.get('cercetare', 0)} numai în cercetare · "
           f"{niv.get('niciuna', 0)} fără influență. Contul motorului nu e atins de academie; ponderile noi în pol-acad se acordă gradual "
           "numai după ≥ 14 zile prospective pereche cu limita inferioară peste 0 (Holm)")
    return txt + "."


def _emisii_ultima(con, ts):
    """Numără autorii cu prognoze persistate, o singură dată pe bară și birou."""
    if ts is None:
        return {}
    rows = con.execute("""
        SELECT desk, COUNT(*), SUM(are_model) FROM (
            SELECT desk, analyst_id,
                   MAX(CASE WHEN model NOT IN ('ctl', 'ctl-prev') THEN 1 ELSE 0 END) AS are_model
            FROM acad_prognoze WHERE ts = ?
            GROUP BY analyst_id, desk
        ) GROUP BY desk
    """, (ts,))
    return {desk: {"emise": n, "cu_model": m, "numai_martor": n - m} for desk, n, m in rows}


def sumar(db, acum_ms: int | None = None) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    con = _ro(db)
    try:
        if not _are(con):
            return {"as_of": acum, "pornita": False, "mesaj": "Academia nu a făcut încă primul pas (pornește la primul ciclu al motorului)."}
        puls = _j((con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'puls'").fetchone() or [None])[0]) or {}
        er = con.execute("SELECT valoare, scris_la FROM acad_puls WHERE cheie = 'eroare'").fetchone()
        ub = con.execute("SELECT * FROM acad_bare ORDER BY ts DESC LIMIT 1").fetchone()
        n_bare, prima = con.execute("SELECT COUNT(*), MIN(ts) FROM acad_bare").fetchone()
        st = {r[0]: r[1] for r in con.execute("SELECT stare, COUNT(*) FROM acad_stare GROUP BY 1")}
        definiti = con.execute("SELECT COUNT(*) FROM acad_roluri").fetchone()[0]
        au_emis = con.execute("SELECT COUNT(*) FROM acad_stare WHERE prima_prognoza IS NOT NULL").fetchone()[0]
        emisii = _emisii_ultima(con, ub["ts"] if ub else None)
        la_ultima = sum(b["emise"] for b in emisii.values())
        antrenati = sum(b["cu_model"] for b in emisii.values())
        if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'acad_emiteri'").fetchone():
            prov = {r[0]: r[1] for r in con.execute("SELECT COALESCE(e.provenienta, 'provenienta_neconfirmata'), COUNT(*) FROM acad_prognoze p "
                                                    "LEFT JOIN acad_emiteri e ON e.ts = p.ts AND e.h = p.h GROUP BY 1")}
        else:
            prov = {"provenienta_neconfirmata": con.execute("SELECT COUNT(*) FROM acad_prognoze").fetchone()[0]}
        tr = {r[0]: r[1] for r in con.execute("SELECT t.stare, COUNT(*) FROM acad_trials t JOIN acad_stare s ON s.analyst_id = t.analyst_id "
                                              "WHERE s.prima_prognoza IS NOT NULL GROUP BY 1")}   # numai ale analiștilor care au emis
        modele = con.execute("SELECT COUNT(*) FROM (SELECT DISTINCT analyst_id, model, h FROM acad_modele)").fetchone()[0]
        sc = {r[0]: r[1] for r in con.execute("SELECT stare, COUNT(*) FROM acad_scor GROUP BY 1")}
        zile = con.execute("SELECT COUNT(DISTINCT ts / 86400000) FROM acad_scor WHERE stare = 'complete' AND h = ?", (H_PRINCIPAL,)).fetchone()[0]
        ult_ev = con.execute("SELECT * FROM acad_evenimente WHERE tip IN ('retras','respins','promovat_cercetare') ORDER BY id DESC LIMIT 1").fetchone()
        invatat = None
        if ult_ev:
            t = con.execute("SELECT * FROM acad_trials WHERE analyst_id = ? AND stare = ? ORDER BY decizie_ts DESC LIMIT 1",
                            (ult_ev["analyst_id"], ult_ev["tip"])).fetchone()
            urm = con.execute("SELECT * FROM acad_trials WHERE analyst_id = ? AND stare = 'in_examinare' AND generatie > 1 ORDER BY creat_ts DESC, generatie DESC LIMIT 1",
                              (ult_ev["analyst_id"],)).fetchone() if t else None
            invatat = {"eveniment": dict(ult_ev), "incercare": _trial(t) if t else None, "urmatoarea": _trial(urm) if urm else None}
        # pe roluri: câți lucrează și cum stau candidații în examinare față de martor (aceleași bare)
        roluri = []
        for rol, (nume, tip, hs, cols, ce, martor) in ROLURI.items():
            rr = con.execute("SELECT stare, rezultat FROM acad_trials WHERE rol = ?", (rol,)).fetchall()
            ex = [_j(x["rezultat"]) for x in rr if x["stare"] == "in_examinare" and x["rezultat"]]
            peste = sum(1 for x in ex if x and x.get("diferenta", 0) > 0)
            roluri.append({"rol": rol, "nume": nume, "tip": tip, "ce_produce": ce, "martor": martor,
                           "lucreaza": con.execute("SELECT COUNT(*) FROM acad_stare WHERE stare = 'lucreaza' AND analyst_id LIKE ?", (f"%-{rol}",)).fetchone()[0],
                           "in_examinare": len(ex),
                           "retrase": sum(1 for x in rr if x["stare"] in ("retras", "respins")),
                           "promovate": sum(1 for x in rr if x["stare"] == "promovat_cercetare"),
                           "candidati_peste_martor": peste, "candidati_cu_rezultat": len(ex)})
        birouri = []
        for desk, nume in registry.BIROURI.items():
            s = {r[0]: r[1] for r in con.execute("SELECT stare, COUNT(*) FROM acad_stare WHERE analyst_id LIKE ? GROUP BY 1", (f"{desk}-%",))}
            bl = con.execute("SELECT blocaj FROM acad_stare WHERE analyst_id LIKE ? AND blocaj IS NOT NULL LIMIT 1", (f"{desk}-%",)).fetchone()
            n_i = con.execute("SELECT COUNT(DISTINCT symbol) FROM acad_prognoze WHERE ts = ? AND desk = ? AND symbol NOT IN ('-','*')", (ub["ts"], desk)).fetchone()[0] if ub else 0
            birouri.append({"desk": desk, "nume": nume,
                            "emisii_ultima": emisii.get(desk, {"emise": 0, "cu_model": 0, "numai_martor": 0}) if ub else None,
                            "definite": 10, "lucreaza": s.get("lucreaza", 0), "asteapta": s.get("asteapta_date", 0),
                            "instrumente_la_ultima_bara": n_i, "blocaj": bl[0] if bl else None,
                            "retrase": con.execute("SELECT COUNT(*) FROM acad_trials WHERE desk = ? AND stare IN ('retras','respins')", (desk,)).fetchone()[0],
                            "in_examinare": con.execute("SELECT COUNT(*) FROM acad_trials WHERE desk = ? AND stare = 'in_examinare'", (desk,)).fetchone()[0]})
        varsta = (acum - ub["ts"]) if ub else None
        return {
            "as_of": acum, "pornita": True, "versiune": VERSIUNE, "reguli": REGULI,
            "astazi": {
                "autori_declarati": ub["n_analisti"] if ub else None,
                "definiti": definiti, "au_emis_vreodata": au_emis, "au_emis_la_ultima_bara": la_ultima, "cu_model_antrenat_la_ultima_bara": antrenati,
                "asteapta_date": st.get("asteapta_date", 0),
                "cu_influenta": con.execute("SELECT COUNT(*) FROM acad_stare WHERE COALESCE(influenta, 'niciuna') NOT IN ('niciuna', '', 'cercetare', 'experiment_virtual')").fetchone()[0],
                "provenienta": prov, "doar_martor_la_ultima_bara": la_ultima - antrenati,
                "influenta_niveluri": {r[0]: r[1] for r in con.execute("SELECT COALESCE(influenta, 'niciuna'), COUNT(*) FROM acad_stare GROUP BY 1")},
                "influenta_nota": _nota_influenta(con),
                "ultima_bara": ub["ts"] if ub else None, "ultima_bara_mediu": ub["mediu"] if ub else None,
                "ultima_bara_scrisa_la": ub["scris_la"] if ub else None, "intarziere_bara_ms": ub["intarziere_ms"] if ub else None,
                "varsta_date_ms": varsta, "date_proaspete": bool(varsta is not None and 0 <= varsta <= DATE_VECHI_MS),
                "ultimul_pas": puls.get("ultimul_pas"), "durata_pas_ms": puls.get("durata_ms"),
                "program_pornit": bool(puls.get("ultimul_pas") and 0 <= acum - puls["ultimul_pas"] < 20 * 60_000),
                "urmatoarea_bara": puls.get("urmatoarea_bara"), "urmatoarea_reantrenare": puls.get("urmatoarea_reantrenare"),
                "urmatorul_job": ("prognozele barei următoare, imediat ce motorul îi fixează fotografia" if varsta is not None and varsta <= DATE_VECHI_MS
                                  else "așteaptă o bară nouă de la motor (datele sunt întârziate)"),
                "ultima_eroare": {"text": er[0], "la": er[1]} if er else None,
                "bare": n_bare, "prima_bara": prima, "zile_cu_rezultat": zile,
                "prognoze": con.execute("SELECT COUNT(*) FROM acad_prognoze").fetchone()[0],
                "prognoze_inainte_de_rezultat": con.execute("SELECT COUNT(*) FROM acad_prognoze WHERE mediu = 'shadow'").fetchone()[0],
                "prognoze_inainte_de_rezultat_nota": "numărătoarea veche (eticheta mediului); cifra certificată e provenienta.shadow_prospectiv",
                "modele_antrenate": modele, "scoruri": sc, "incercari": tr,
            },
            "invatat": invatat, "roluri": roluri, "birouri": birouri,
        }
    finally:
        con.close()


def birou(db, desk: str, acum_ms: int | None = None) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    if desk not in registry.BIROURI:
        return {"as_of": acum, "eroare": "birou necunoscut"}
    con = _ro(db)
    try:
        if not _are(con):
            return {"as_of": acum, "pornita": False}
        ub = con.execute("SELECT MAX(ts) FROM acad_bare").fetchone()[0]
        an = []
        for rol, (nume, tip, hs, cols, ce, martor) in ROLURI.items():
            a = f"{desk}-{rol}"
            s = con.execute("SELECT * FROM acad_stare WHERE analyst_id = ?", (a,)).fetchone()
            tr = [_trial(x) for x in con.execute("SELECT * FROM acad_trials WHERE analyst_id = ? ORDER BY generatie, creat_ts", (a,))]
            act = [t for t in tr if t["stare"] == "in_examinare"]
            idei = [dict(x) for x in con.execute(
                "SELECT model, symbol, sens, h, tip, valoare, ales FROM acad_prognoze WHERE ts = ? AND analyst_id = ? AND h = ? AND "
                "(tip IN ('idee','abtinere') OR ales = 1 OR symbol = '*') ORDER BY model, sens DESC", (ub, a, H_PRINCIPAL))] if ub else []
            an.append({"analyst_id": a, "rol": rol, "nume": nume, "tip": tip, "ce_produce": ce, "martor": martor,
                       "stare": s["stare"] if s else "definit", "blocaj": s["blocaj"] if s else None, "reincercare": s["reincercare"] if s else None,
                       "ultima_prognoza": s["ultima_prognoza"] if s else None, "ultimul_rezultat": s["ultimul_rezultat"] if s else None,
                       "generatie": max([t["generatie"] for t in tr], default=0), "incercari": len(tr),
                       "active": [{"model": t["model"], "rezultat": t["rezultat"]} for t in act], "idei_ultima_bara": idei})
        inst = [r[0] for r in con.execute("SELECT DISTINCT symbol FROM acad_prognoze WHERE ts = ? AND desk = ? AND symbol NOT IN ('-','*')", (ub, desk))] if ub else []
        return {"as_of": acum, "pornita": True, "desk": desk, "nume": registry.BIROURI[desk], "ultima_bara": ub, "instrumente_eligibile": inst, "analisti": an}
    finally:
        con.close()


def analist(db, analyst_id: str, acum_ms: int | None = None) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    con = _ro(db)
    try:
        if not _are(con):
            return {"as_of": acum, "pornita": False}
        r = con.execute("SELECT * FROM acad_roluri WHERE analyst_id = ?", (analyst_id,)).fetchone()
        if not r:
            return {"as_of": acum, "eroare": "analist necunoscut"}
        rol = r["rol"]
        nume, tip, hs, cols, ce, martor = ROLURI[rol]
        s = con.execute("SELECT * FROM acad_stare WHERE analyst_id = ?", (analyst_id,)).fetchone()
        tr = [_trial(x) for x in con.execute("SELECT * FROM acad_trials WHERE analyst_id = ? ORDER BY generatie, creat_ts", (analyst_id,))]
        # curbele pe intervalul comun: valoarea pe bară a fiecărui model față de martor (h principal)
        curbe = {}
        for m, ts, v in con.execute("SELECT model, ts, valoare FROM acad_scor WHERE analyst_id = ? AND h = ? AND stare = 'complete' ORDER BY ts",
                                    (analyst_id, H_PRINCIPAL)):
            curbe.setdefault(m, []).append([ts, v])
        # un lanț complet: cea mai recentă bară cu rezultat — ce a anticipat, ce s-a întâmplat
        ex = con.execute("SELECT MAX(ts) FROM acad_scor WHERE analyst_id = ? AND h = ? AND stare = 'complete' AND n_prognoze > 0", (analyst_id, H_PRINCIPAL)).fetchone()[0]
        exemplu = None
        if ex:
            pr = [dict(x) for x in con.execute(
                "SELECT p.model, p.symbol, p.sens, p.tip, p.valoare, p.aux, p.ales, p.scris_la, p.mediu, e.net_long_pb, e.net_short_pb, e.brut_pb, e.fund_pb "
                "FROM acad_prognoze p LEFT JOIN lab_scenarii e ON e.ts = p.ts AND e.symbol = p.symbol AND e.h = p.h "
                "WHERE p.ts = ? AND p.analyst_id = ? AND p.h = ? AND (p.tip IN ('idee','abtinere') OR p.ales = 1 OR p.symbol = '*' OR p.tip = 'estimare') "
                "ORDER BY p.model, p.sens DESC LIMIT 60", (ex, analyst_id, H_PRINCIPAL))]
            scor = [dict(x) for x in con.execute("SELECT model, valoare, aux, n_prognoze, n_etichete, stare, rev FROM acad_scor WHERE ts = ? AND analyst_id = ? AND h = ?",
                                                 (ex, analyst_id, H_PRINCIPAL))]
            exemplu = {"ts": ex, "maturizat_la": ex + H_PRINCIPAL * H, "prognoze": pr, "scor": scor}
        acum_pr = None
        ub = con.execute("SELECT MAX(ts) FROM acad_prognoze WHERE analyst_id = ?", (analyst_id,)).fetchone()[0]
        if ub:
            acum_pr = {"ts": ub, "prognoze": [dict(x) for x in con.execute(
                "SELECT model, symbol, sens, h, tip, valoare, ales, scris_la, mediu FROM acad_prognoze WHERE ts = ? AND analyst_id = ? AND "
                "(tip IN ('idee','abtinere') OR ales = 1 OR symbol = '*') ORDER BY h, model, sens DESC LIMIT 80", (ub, analyst_id))]}
        mod = [dict(x) for x in con.execute("SELECT model, h, antrenat_ts, n, bare FROM acad_modele WHERE analyst_id = ? ORDER BY antrenat_ts DESC LIMIT 12", (f"*-{rol}",))]
        ev = [dict(x) for x in con.execute("SELECT ts, tip, text FROM acad_evenimente WHERE analyst_id = ? ORDER BY id DESC LIMIT 30", (analyst_id,))]
        return {"as_of": acum, "pornita": True, "analyst_id": analyst_id, "desk": r["desk"], "birou": registry.BIROURI[r["desk"]], "rol": rol, "nume": nume,
                "tip": tip, "ce_observa": cols, "ce_produce": ce, "martor": martor, "orizonturi": list(hs),
                "unitate": {"selectie": "net pb pe idee (după costuri); abținerea = 0", "cost": "−eroarea absolută, pb", "regim": "−scorul Brier",
                            "prob": "−scorul Brier"}[tip],
                "stare": dict(s) if s else {"stare": "definit"}, "incercari": tr, "curbe": curbe, "exemplu": exemplu, "acum": acum_pr,
                "modele": mod, "evenimente": ev,
                "contributie_cu_fara": "indisponibilă: coordonatorul de birou nu folosește încă analiștii (nicio influență acordată)"}
    finally:
        con.close()


def evenimente(db, pagina: int = 0, pe_pagina: int = 50, acum_ms: int | None = None) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    con = _ro(db)
    try:
        if not _are(con):
            return {"as_of": acum, "pornita": False, "evenimente": []}
        pe_pagina = max(1, min(int(pe_pagina), 200))
        n = con.execute("SELECT COUNT(*) FROM acad_evenimente").fetchone()[0]
        ev = [dict(x) for x in con.execute("SELECT id, ts, scris_la, tip, analyst_id, text FROM acad_evenimente ORDER BY id DESC LIMIT ? OFFSET ?",
                                           (pe_pagina, max(0, int(pagina)) * pe_pagina))]
        return {"as_of": acum, "pornita": True, "total": n, "pagina": int(pagina), "pe_pagina": pe_pagina, "evenimente": ev}
    finally:
        con.close()


def _dec(r) -> dict:
    d = dict(r)
    for k in ("pozitii", "motive", "surse", "refuzat", "cro_motive", "comparatie"):
        d[k] = _j(d.get(k))
    return d


def decizie(db, desk: str, acum_ms: int | None = None) -> dict:
    """Ultima decizie a biroului (LONG / SHORT / CASH), cu cei zece analiști, CIO / CRO și rezultatul sau starea «în
    maturizare»; ultima decizie deja maturizată; registrul virtual al fiecărei versiuni; contribuția cu / fără rol."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    con = _ro(db)
    try:
        if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'acad_decizii'").fetchone() is None:
            return {"as_of": acum, "pornita": False, "mesaj": "Coordonatorul de birou nu a făcut încă primul pas."}
        if desk not in registry.BIROURI:
            return {"as_of": acum, "eroare": "birou necunoscut"}
        ult = con.execute("SELECT MAX(ts) FROM acad_decizii WHERE desk = ?", (desk,)).fetchone()[0]
        if ult is None:
            return {"as_of": acum, "pornita": True, "desk": desk, "nume": registry.BIROURI[desk], "ultima": None,
                    "mesaj": "Biroul nu are încă prognoze ale analiștilor, deci nici decizie."}
        acum_d = [_dec(x) for x in con.execute("SELECT * FROM acad_decizii WHERE desk = ? AND ts = ? ORDER BY model", (desk, ult))]
        mat = con.execute("SELECT MAX(ts) FROM acad_decizii WHERE desk = ? AND stare = 'complete' AND model = 'coord-ctl-1'", (desk,)).fetchone()[0]
        mat_d = [_dec(x) for x in con.execute("SELECT * FROM acad_decizii WHERE desk = ? AND ts = ? ORDER BY model", (desk, mat))] if mat else []
        intr = con.execute("SELECT MAX(ts) FROM acad_decizii WHERE desk = ? AND stare = 'complete' AND decizie != 'CASH'", (desk,)).fetchone()[0]
        intr_d = [_dec(x) for x in con.execute("SELECT * FROM acad_decizii WHERE desk = ? AND ts = ? ORDER BY model", (desk, intr))] if intr else []
        registre = []
        for m in ("coord-ctl-1", "coord-g1"):
            r = con.execute("SELECT COUNT(*), SUM(decizie != 'CASH'), SUM(net_pb), MIN(ts), MAX(ts), COUNT(DISTINCT ts / 86400000), SUM(contrafactual_pb), "
                            "SUM(cro = 'veto'), SUM(provenienta = 'shadow_prospectiv') FROM acad_decizii WHERE desk = ? AND model = ? AND stare = 'complete'", (desk, m)).fetchone()
            zile = [x[0] for x in con.execute("SELECT SUM(net_pb) FROM acad_decizii WHERE desk = ? AND model = ? AND stare = 'complete' GROUP BY ts / 86400000", (desk, m))]
            registre.append({"model": m, "decizii_maturizate": r[0], "intrari": r[1] or 0, "net_pb_total": r[2] or 0.0, "de_la": r[3], "pana_la": r[4], "zile": r[5],
                             "contrafactual_refuzate_pb": r[6], "veto_cro": r[7] or 0, "prospective": r[8] or 0,
                             "cea_mai_slaba_zi_pb": min(zile) if zile else None,
                             "in_maturizare": con.execute("SELECT COUNT(*) FROM acad_decizii WHERE desk = ? AND model = ? AND stare != 'complete'", (desk, m)).fetchone()[0]})
        contrib = []
        for rol, sch, n, d in con.execute(
                "SELECT f.rol, SUM(f.schimbat), COUNT(*), SUM(CASE WHEN f.schimbat = 1 THEN d.net_pb - f.net_pb END) FROM acad_decizii_fara f "
                "JOIN acad_decizii d ON d.ts = f.ts AND d.desk = f.desk AND d.model = f.model AND d.h = 6 "
                "WHERE f.desk = ? AND d.stare = 'complete' AND f.net_pb IS NOT NULL GROUP BY f.rol ORDER BY f.rol", (desk,)):
            contrib.append({"rol": rol, "nume": ROLURI[rol][0] if rol in ROLURI else "control: rolul R01 numărat de două ori",
                            "decizii_schimbate": sch or 0, "din": n, "efect_net_pb": d})
        exp = [dict(x) for x in con.execute("SELECT id, ipoteza, factor, comparatie, criteriu_abandon, stare, creat_la FROM acad_experimente ORDER BY id")]
        er = con.execute("SELECT valoare, scris_la FROM acad_puls WHERE cheie = 'eroare_coordonator'").fetchone()
        return {"as_of": acum, "pornita": True, "desk": desk, "nume": registry.BIROURI[desk], "unitate": "pb din capitalul virtual al biroului (scor pe cohortă; pozițiile de 6 h lansate din oră în oră se suprapun, deci suma NU e randament de cont)",
                "equity": "indisponibil: registrul contabil cu capital unic nu există încă", "ultima": acum_d, "ultima_maturizata": mat_d, "ultima_intrare": intr_d,
                "registre": registre, "contributii": contrib, "experimente": exp, "ultima_eroare": {"text": er[0], "la": er[1]} if er else None}
    finally:
        con.close()
