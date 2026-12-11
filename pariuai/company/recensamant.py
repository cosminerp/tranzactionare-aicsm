"""Mandatul 12 §1 (sesiunea principală, 11.12.2026): „cine sunt cei care lipsesc din 200?”.

Instantaneul se ia la ultima bară completă a academiei (`acad_bare`). Pentru fiecare analyst_id din registrul rolurilor
(`acad_roluri`; indicatorul de bază rămâne cei 200 inițiali = 20 de birouri × R01–R10, chiar dacă catalogul crește):

  * o SINGURĂ stare terminală de emitere la bara T: `emis_model_invatat` / `emis_doar_martor` / `nu_a_emis`, cu motivul
    individual (nu doar primul blocaj din birou). Se verifică egalitatea definite = au emis + nu au emis;
  * măsurile care se pot suprapune, separat: roluri definite, eligibile să emită acum (alimentarea), au emis cu martor,
    au emis cu model învățat, modele antrenate efectiv în ultimele 24 h (artefact scris în `acad_modele`) față de joburile
    de reantrenare programate (barele cu ora multiplu de 6 trecute prin academie), candidați în examen, pondere activă în
    politica simulată, decizii efectiv schimbate;
  * alimentarea pe birou, verificată ÎNAINTE de a declara un contract lipsă: instrument listat (fotografia motorului),
    mapare în registru (explicită sau implicită), sesiunea bursei, cotația actuală (spread cunoscut la T), continuitatea
    lumânărilor (sursă întârziată ≠ birou gol), funding (R05), știri (R06), etichete mature (modelul comun al rolului);
  * gruparea pe cauze, cu un exemplu verificat pe fiecare cauză (cifrele din care reiese);
  * universul de studiu (birou fără instrument tranzacționabil) e etichetat separat de decizia executabilă.

`sarcini(con, rez)` pune automat, pentru fiecare deficit RECUPERABIL, o sarcină cu termen și îi urmărește rezultatul la
rulările următoare (rezolvată / termen depășit). Funcția de calcul doar citește."""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from pariuai.company import academy, registry

H = 3_600_000
VERSIUNE = "recensamant-1"
MARTORI = ("ctl", "ctl-prev")
CAUZE = {   # cauza → (recuperabilă?, termenul sarcinii în ore după bară, ce o rezolvă)
    "fara_instrument_listat": (False, None, "univers de studiu: niciun contract al biroului nu e listat pe Kraken Futures; se poate studia istoric, nu se execută"),
    "sesiune_inchisa": (True, None, "bursa americană se redeschide (calendar fix); prima bară cu lumânare nouă"),
    "sursa_intarziata": (True, 2, "lumânările orare ale biroului reiau continuitatea (descărcarea motorului)"),
    "fara_cotatie_sau_spread_mare": (True, 6, "cotația bid/ask a barei anterioare sosește sau spreadul coboară sub 1%"),
    "fara_funding": (True, 12, "rata de funding din ultimele 12 h sosește (tabelul funding)"),
    "fara_stiri": (False, None, "rolul de știri tace cât nu există știri legate de birou (sursă liniștită, nu căzută)"),
    "fara_etichete_mature": (True, 6, "reantrenarea următoare are destule etichete maturizate"),
    "bara_neprocesata": (True, 2, "academia procesează bara (pasul motorului)"),
}
STARI_EMITERE = ("emis_model_invatat", "emis_doar_martor", "nu_a_emis")


def _ultima_bara(con):
    r = con.execute("SELECT MAX(ts) FROM acad_bare").fetchone()
    return int(r[0]) if r and r[0] is not None else None


def _alimentare(con, T: int) -> dict:
    """Alimentarea fiecărui birou la bara T, din aceleași trăsături ca academia (`academy._panou`)."""
    are_foto = con.execute("SELECT 1 FROM lab_scenarii_decizie WHERE ts = ? LIMIT 1", (int(T),)).fetchone()
    # ca academia: bara curentă (fără fotografie proprie încă) folosește universul ultimei fotografii (T − 1 h)
    P = academy._panou(con, T, T) if are_foto else academy._panou(con, T - academy.H, T - academy.H, extra=T)
    B = P[P["ts"] == T] if len(P) else P
    us = academy._us_deschis(T - H)                       # lumânarea T − 1 h e ultima închisă înainte de T
    ultima = {r[0]: int(r[1]) for r in con.execute(
        "SELECT symbol, MAX(ts) FROM candles WHERE ts >= ? AND ts < ? GROUP BY symbol", (T - 72 * H, T)).fetchall()}
    out = {}
    for desk in registry.BIROURI:
        D = B[B["desk"] == desk] if len(B) else B
        syms = list(D["symbol"]) if len(D) else []
        implicite = [s for s in syms if registry.baza(s) not in registry._BAZA_BIROU]
        are_pret = D["are_pret"].fillna(False).astype(bool) if len(D) else pd.Series(dtype=bool)
        sp = pd.to_numeric(D["sp0"], errors="coerce") if len(D) else pd.Series(dtype=float)
        elig = D["eligibil"].fillna(False).astype(bool) if len(D) else pd.Series(dtype=bool)
        intarz = [s for s in syms if ultima.get(s, 0) < T - 2 * H]
        out[desk] = {
            "nume": registry.BIROURI[desk], "clasa": registry.clasa(desk), "listate": len(syms), "mapare_implicita": len(implicite),
            "exemple_listate": syms[:5], "cu_pret": int(are_pret.sum()), "cu_cotatie": int(sp.notna().sum()),
            "spread_sub_1pct": int((sp < academy.SPREAD_MAX).sum()), "eligibile": int(elig.sum()),
            "cu_funding": int((elig & D["are_funding"].fillna(False).astype(bool)).sum()) if len(D) else 0,
            "stiri_24h": float(D.loc[elig, "n24"].sum()) if len(D) else 0.0,
            "lumanari_intarziate": len(intarz), "exemplu_intarziat": ({"symbol": intarz[0], "ultima_lumanare": ultima.get(intarz[0])}
                                                                    if intarz else None),
            "sesiune_us_deschisa": bool(us) if registry.clasa(desk) in ("actiuni", "indici") else None,
            "univers": "executabil" if len(syms) and desk not in registry.DOAR_CERCETARE else "studiu",
        }
    return out


def _cauza(a, desk, rol, al, stare_row, model_comun) -> tuple[str, str]:
    """Motivul individual pentru un analist care NU a emis la T (cauza din alimentare, nu din textul biroului)."""
    if al["listate"] == 0:
        return "fara_instrument_listat", f"biroul {desk} nu are niciun contract în fotografia motorului la T"
    if al["eligibile"] == 0:
        if al["sesiune_us_deschisa"] is False and al["cu_pret"] < al["listate"]:
            return "sesiune_inchisa", (f"{al['listate']} contracte listate, {al['cu_pret']} cu lumânări complete: bursa americană e închisă "
                                       "la ultima lumânare dinaintea barei")
        if al["lumanari_intarziate"]:
            ex = al["exemplu_intarziat"]
            return "sursa_intarziata", (f"{al['lumanari_intarziate']} din {al['listate']} contracte fără lumânare în ultimele 2 h "
                                        f"(ex. {ex['symbol']}, ultima la {ex['ultima_lumanare']})")
        if al["cu_pret"] == 0:
            return "sursa_intarziata", f"{al['listate']} contracte, niciunul cu 24 h de lumânări continue"
        return "fara_cotatie_sau_spread_mare", (f"{al['cu_pret']} cu preț, {al['cu_cotatie']} cu cotație la T − 1 h, "
                                                f"{al['spread_sub_1pct']} cu spread sub 1%")
    if rol == "R05" and al["cu_funding"] == 0:
        return "fara_funding", f"{al['eligibile']} eligibile, niciunul cu rată de funding în ultimele 12 h"
    if rol == "R06" and al["stiri_24h"] == 0:
        return "fara_stiri", f"{al['eligibile']} eligibile, 0 știri recepționate în 24 h (sursa liniștită; rolul reîncearcă la fiecare bară)"
    if model_comun is None and academy.ROLURI[rol][1] not in ("selectie", "cost"):
        return "fara_etichete_mature", (f"rolul {rol} nu are model comun la ultima reantrenare (minimum {academy.MIN_RANDURI} rânduri pe "
                                        f"{academy.MIN_BARE_ANTR} bare); fără frecvența de bază nu există nici martor")
    if stare_row is None or stare_row.get("actualizat_la") is None:
        return "bara_neprocesata", "analistul nu are stare scrisă de academie"
    return "fara_etichete_mature", f"academia: {stare_row.get('blocaj') or 'fără prognoză la T'}"


def calculeaza(con, acum_ms: int | None = None, T: int | None = None) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    T = int(T) if T is not None else _ultima_bara(con)
    if T is None:
        return {"exista": False, "mesaj": "academia nu a procesat încă nicio bară"}
    roluri = pd.read_sql("SELECT analyst_id, desk, rol FROM acad_roluri ORDER BY analyst_id", con)
    baza = roluri[roluri["desk"].isin(list(registry.BIROURI)) & roluri["rol"].isin(list(academy.ROLURI))]
    em = pd.read_sql("SELECT analyst_id, model, COUNT(*) AS n FROM acad_prognoze WHERE ts = ? GROUP BY analyst_id, model", con, params=(T,))
    stare = {r[0]: {"stare": r[1], "blocaj": r[2], "actualizat_la": r[3], "influenta": r[4]} for r in con.execute(
        "SELECT analyst_id, stare, blocaj, actualizat_la, influenta FROM acad_stare").fetchall()}
    T0 = (T // (academy.REANTRENARE * H)) * (academy.REANTRENARE * H)
    mod = pd.read_sql("SELECT analyst_id, model, h, antrenat_ts, scris_la FROM acad_modele WHERE antrenat_ts = ?", con, params=(T0,))
    comun = {(str(r.analyst_id).split("-")[-1], int(r.h)) for r in mod.itertuples() if r.model == "comun-g1"}
    m24 = pd.read_sql("SELECT analyst_id, model, h, antrenat_ts, scris_la FROM acad_modele WHERE scris_la >= ?", con, params=(acum - 24 * H,))
    trials = pd.read_sql("SELECT analyst_id, model, stare, generatie FROM acad_trials", con)
    al = _alimentare(con, T)
    inv = {a: set(g["model"]) - set(MARTORI) for a, g in em.groupby("analyst_id")}
    mart = {a for a, g in em.groupby("analyst_id") if set(g["model"]) & set(MARTORI)}
    lista, cauze = [], {}
    for r in baza.itertuples(index=False):
        a, desk, rol = r.analyst_id, r.desk, r.rol
        st = stare.get(a)
        hs = academy.ROLURI[rol][2]
        mc = next((h for h in hs if (rol, h) in comun), None)
        act = trials[(trials["analyst_id"] == a) & trials["stare"].isin(["in_examinare", "promovat_cercetare"])]
        if inv.get(a):
            term, motiv, cauza = "emis_model_invatat", "a emis cu " + ", ".join(sorted(inv[a])), None
        elif a in mart:
            term, cauza = "emis_doar_martor", None
            if act.empty:
                motiv = "doar martor: niciun candidat activ (toate încercările retrase sau respinse)"
            elif mc is None:
                motiv = f"doar martor: rolul nu are model învățat la reantrenarea de la T0 (etichete mature insuficiente pe h {list(hs)})"
            else:
                motiv = "doar martor: candidații activi (" + ", ".join(sorted(act["model"])) + ") nu au model antrenat pe orizonturile rolului"
        else:
            term = "nu_a_emis"
            cauza, motiv = _cauza(a, desk, rol, al[desk], st, mc)
        lista.append({"analyst_id": a, "desk": desk, "rol": rol, "nume_rol": academy.ROLURI[rol][0], "stare_emitere": term,
                      "cauza": cauza, "motiv": motiv, "eligibil_acum": cauza is None or cauza in ("fara_etichete_mature", "bara_neprocesata"),
                      "candidati_activi": sorted(act["model"]), "influenta": (st or {}).get("influenta") or "niciuna",
                      "univers": al[desk]["univers"]})
        if cauza:
            c = cauze.setdefault(cauza, {"n": 0, "recuperabila": CAUZE[cauza][0], "rezolvare": CAUZE[cauza][2], "exemplu": None, "ids": []})
            c["n"] += 1
            c["ids"].append(a)
            if c["exemplu"] is None:
                c["exemplu"] = {"analyst_id": a, "motiv": motiv, "alimentare_birou": {k: al[desk][k] for k in (
                    "listate", "cu_pret", "cu_cotatie", "spread_sub_1pct", "eligibile", "cu_funding", "stiri_24h", "lumanari_intarziate",
                    "sesiune_us_deschisa")}}
    L = pd.DataFrame(lista)
    n = {k: int((L["stare_emitere"] == k).sum()) for k in STARI_EMITERE}
    egal = int(len(L)) == n["emis_model_invatat"] + n["emis_doar_martor"] + n["nu_a_emis"]
    ex = trials[trials["stare"] == "in_examinare"]
    bare_reantr = con.execute("SELECT COUNT(*), COALESCE(SUM(antrenat), 0) FROM acad_bare WHERE scris_la >= ? AND ts % ? = 0",
                              (acum - 24 * H, academy.REANTRENARE * H)).fetchone()
    infl = int((~L["influenta"].isin(["niciuna", "", "cercetare", "experiment_virtual"])).sum())   # folosiți de politica simulată
    return {
        "exista": True, "versiune": VERSIUNE, "as_of": acum, "bara": T, "reantrenare_T0": T0,
        "indicator_baza": "cei 200 inițiali (20 de birouri × R01–R10); catalogul poate crește, indicatorul rămâne comparabil",
        "catalog_total": int(len(roluri)), "definite": int(len(L)),
        "terminal": n, "egalitate_ok": bool(egal),
        "egalitate": f"{len(L)} definite = {n['emis_model_invatat'] + n['emis_doar_martor']} au emis + {n['nu_a_emis']} nu au emis",
        "masuri": {   # se pot suprapune
            "definite": int(len(L)),
            "eligibile_acum": int(L["eligibil_acum"].sum()),
            "au_emis_cu_martor": int(len(mart & set(L["analyst_id"]))),
            "au_emis_cu_model_invatat": n["emis_model_invatat"],
            "joburi_reantrenare_24h": int(bare_reantr[0] or 0),
            "antrenari_incheiate_cu_artefact_24h": int(len(m24)),
            "roluri_cu_model_antrenat_24h": int(m24["analyst_id"].nunique()),
            "analisti_care_folosesc_model_antrenat_24h": int(sum(1 for a in L["analyst_id"] if inv.get(a))) if len(m24) else 0,
            "candidati_in_examen": int(len(ex)), "analisti_cu_candidati_in_examen": int(ex["analyst_id"].nunique()),
            "pondere_activa_in_politica_simulata": infl,
            "decizii_nota": "decisivi = fără rolul lor, coordonatorul biroului ar fi decis altfel în ultimele 24 h (acad_decizii_fara), cu ordine în contul virtual al firmei",
            "decizii_efectiv_schimbate": int(L["influenta"].astype(str).str.startswith("ordin_simulat").sum()),
        },
        "masuri_nota": ("modelele învățate ale academiei sunt pe ROL (comune birourilor, `*-Rxx` în acad_modele), deci „antrenat” se "
                        "numără pe artefacte și pe analiștii care le-au folosit efectiv la T; ultima antrenare NU se deduce din emitere"),
        "cauze": cauze, "alimentare": al, "analisti": lista,
    }


SCHEMA_SARCINI = ("CREATE TABLE IF NOT EXISTS rec_sarcini (sarcina_id TEXT PRIMARY KEY, cauza TEXT, bara INTEGER, creat_la INTEGER, termen INTEGER, "
                  "ids TEXT, stare TEXT, rezolvate INTEGER, verificat_la INTEGER, rezultat TEXT)")


def _termen(cauza, T):
    if cauza == "sesiune_inchisa":
        t = T
        while not academy._us_deschis(t) and t < T + 4 * 24 * H:
            t += H
        return t + 2 * H
    h = CAUZE[cauza][1]
    return T + (h or 6) * H


def sarcini(con, rez: dict, acum_ms: int | None = None) -> dict:
    """Câte o sarcină cu termen pe fiecare deficit recuperabil al barei; urmărirea sarcinilor deschise (scrie în `rec_sarcini`)."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    con.execute(SCHEMA_SARCINI)
    if not rez.get("exista"):
        return {"noi": 0, "inchise": 0}
    T = rez["bara"]
    emit = {x["analyst_id"] for x in rez["analisti"] if x["stare_emitere"] != "nu_a_emis"}
    inchise = 0
    for sid, cauza, bara, termen, ids in con.execute(
            "SELECT sarcina_id, cauza, bara, termen, ids FROM rec_sarcini WHERE stare = 'deschisa'").fetchall():
        ids = json.loads(ids)
        ok = [a for a in ids if a in emit] if T > bara else []
        if T > bara and len(ok) == len(ids):
            stare, rezultat = "rezolvata", f"toți cei {len(ids)} emit la bara {T}"
        elif acum > termen:
            stare, rezultat = "termen_depasit", f"{len(ok)} din {len(ids)} emit la bara {T}; cauza persistă"
        else:
            stare, rezultat = "deschisa", f"{len(ok)} din {len(ids)} emit la bara {T}"
        con.execute("UPDATE rec_sarcini SET stare = ?, rezolvate = ?, verificat_la = ?, rezultat = ? WHERE sarcina_id = ?",
                    (stare, len(ok), acum, rezultat, sid))
        inchise += stare != "deschisa"
    deschise = {r[0] for r in con.execute("SELECT cauza FROM rec_sarcini WHERE stare = 'deschisa'").fetchall()}
    noi = 0
    for cauza, c in rez["cauze"].items():
        if not c["recuperabila"] or cauza in deschise:
            continue
        con.execute("INSERT OR IGNORE INTO rec_sarcini VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (f"{cauza}:{T}", cauza, T, acum, _termen(cauza, T), json.dumps(c["ids"]), "deschisa", 0, acum, c["rezolvare"]))
        noi += 1
    con.commit()
    return {"noi": noi, "inchise": inchise}


def lista_sarcini(con, limita: int = 50) -> list:
    if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'rec_sarcini'").fetchone() is None:
        return []
    cols = ["sarcina_id", "cauza", "bara", "creat_la", "termen", "ids", "stare", "rezolvate", "verificat_la", "rezultat"]
    return [dict(zip(cols, r)) | {"ids": json.loads(r[5])} for r in con.execute(
        f"SELECT {', '.join(cols)} FROM rec_sarcini ORDER BY creat_la DESC LIMIT ?", (int(limita),)).fetchall()]


SCHEMA_INST = "CREATE TABLE IF NOT EXISTS rec_instantanee (bara INTEGER PRIMARY KEY, scris_la INTEGER, versiune TEXT, json TEXT)"
PASTRARE_ZILE = 14


def pas(con, acum_ms: int | None = None) -> dict:
    """Pasul aplicației (din `generatia.pas_periodic`): îngheață instantaneul ultimei bare complete o singură dată, apoi
    pune și urmărește sarcinile. Idempotent (cheia = bara)."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'acad_bare'").fetchone() is None:
        return {"sarit": "academia nu are încă bare"}
    con.execute(SCHEMA_INST)
    T = _ultima_bara(con)
    if T is None or con.execute("SELECT 1 FROM rec_instantanee WHERE bara = ?", (T,)).fetchone():
        return {"sarit": "instantaneul barei există"}
    rez = calculeaza(con, acum, T)
    con.execute("INSERT OR IGNORE INTO rec_instantanee VALUES (?,?,?,?)",
                (T, acum, VERSIUNE, json.dumps(rez, ensure_ascii=False, default=lambda x: x.item() if hasattr(x, "item") else str(x))))
    con.execute("DELETE FROM rec_instantanee WHERE bara < ?", (T - PASTRARE_ZILE * 24 * H,))
    s = sarcini(con, rez, acum)
    con.commit()
    return {"bara": T, "egalitate_ok": rez["egalitate_ok"], "terminal": rez["terminal"], "sarcini": s}


def citeste(con, bara: int | None = None, cauza: str | None = None, stare: str | None = None) -> dict:
    """Instantaneul înghețat (ultimul sau cel al barei cerute); filtrul `cauza`/`stare` întoarce TOATE ID-urile cu motivul lor."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'rec_instantanee'").fetchone() is None:
        return {"exista": False, "mesaj": "primul instantaneu se îngheață la următorul pas al aplicației (~5 min)"}
    r = (con.execute("SELECT json FROM rec_instantanee WHERE bara = ?", (int(bara),)).fetchone() if bara is not None
         else con.execute("SELECT json FROM rec_instantanee ORDER BY bara DESC LIMIT 1").fetchone())
    if not r:
        return {"exista": False, "mesaj": "niciun instantaneu pentru bara cerută"}
    d = json.loads(r[0])
    if cauza or stare:
        d["analisti"] = [x for x in d["analisti"] if (not cauza or x["cauza"] == cauza) and (not stare or x["stare_emitere"] == stare)]
    d["sarcini"] = lista_sarcini(con, 20)
    d["bare_disponibile"] = [x[0] for x in con.execute("SELECT bara FROM rec_instantanee ORDER BY bara DESC LIMIT 48").fetchall()]
    return d


if __name__ == "__main__":      # lucrare pe stație: instantaneul pe baza reală, numai citire, rezultatul în JSON
    import sqlite3
    import sys
    db = sys.argv[1]
    out = sys.argv[2]
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=60)
    t0 = time.time()
    r = calculeaza(con)
    r["durata_s"] = round(time.time() - t0, 1)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x))
    print(json.dumps({k: r.get(k) for k in ("bara", "egalitate", "terminal", "masuri")}, ensure_ascii=False, default=str))
