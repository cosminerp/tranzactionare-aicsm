"""[RADAR] Pagina CEO, partea a treia (MANDAT_04 §6, PLAN P5 + N7): clic pe un birou.

„La clic pe un birou arată ultima ipoteză, martorul, zilele prospective mature și decizia de promovare sau respingere.”
N7: „pe fiecare birou — ce a învățat, ce variantă conduce, pe câte zile, avantajul net după costuri față de campion și
martor, incertitudinea, ultima modificare reală de model, următoarea evaluare și câte observații mature lipsesc.”

Două blocuri, ca în prima vedere (fiecare cu sursa, perioada și ora):
  1. specialistul biroului (`comp_trials` + `comp_trial_evaluari`, examenul firmei): campionul și candidații, ultima
     evaluare zilnică (net / idee după costuri, costul, diferența față de regula simplă, aleator și CASH, cu limita de jos
     și p corectat Holm), verdictul și motivul, zilele mature din 14 și ziua următoarei evaluări; avantajul fiecărui
     candidat față de campion e diferența lor față de ACELAȘI martor (regula simplă), pe perioadele scrise;
  2. academia biroului (`acad_trials`, `acad_scor`, `acad_modele`): pe fiecare din cele 10 roluri — martorul, varianta
     care conduce (cea mai bună diferență față de martor dintre candidații în examen, sau campionul promovat), pe câte bare
     / zile mature, diferența față de martor și față de campion (pe aceleași bare complete), incertitudinea (eroarea
     standard pe zile și jumătățile), ultima reantrenare reală a modelului, ultima ipoteză (cu eroarea care a pornit-o),
     ultima decizie (retras / respins / promovat / regresie) și ce lipsește: bare până la verdictul provizoriu (48) și
     zile mature până la promovare (14); următoarea evaluare = următoarea bară a academiei.
Cifrele „acum” se recalculează din scorurile mature (`acad_scor`, stare = complete), pe aceleași bare pentru candidat
și martor; rezultatul scris la ultima examinare (`acad_trials.rezultat`) se arată lângă ele, cu intervalul lui.
Controlul DB = API: diferența scrisă, refăcută din `acad_scor` pe intervalul ei; încercările pe stări numărate pe alt drum
(`analyst_id` față de `desk` + `rol`); ultima evaluare a specialistului = MAX(zi) în SQL.
Conexiune read-only: nu scrie, nu creează tabele, nu schimbă decizii, mărimi, limite, setări sau poziții; nu citește chei."""
from __future__ import annotations

import json
import math
import sqlite3
import time
from pathlib import Path

import numpy as np

ORA = 3_600_000
ZI = 24 * ORA
H = 6
MIN_BARE = 48            # = academy.REGULI["min_bare_verdict_provizoriu"]
MIN_ZILE = 14            # = academy.REGULI["min_zile_promovare"]
MIN_ZILE_FIRMA = 14      # verdictul specialistului: „x/14 zile”
TOL = 1e-6
DECISE = ("retras", "respins", "promovat_cercetare", "regresie")


def _reguli():
    try:
        from .company.academy import REGULI, ROLURI
        return REGULI, ROLURI
    except Exception:                                    # noqa: BLE001
        return {"min_bare_verdict_provizoriu": MIN_BARE, "min_zile_promovare": MIN_ZILE, "marja": {}}, {}


def _birouri():
    try:
        from .company.registry import BIROURI
        return dict(BIROURI)
    except Exception:                                    # noqa: BLE001
        return {}


def _con(db):
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=10)
    con.isolation_level = None
    con.row_factory = sqlite3.Row
    return con


def _tabele(con) -> set:
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _f(x, implicit=None):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return implicit
    return v if math.isfinite(v) else implicit


def _r(x, n=2):
    v = _f(x)
    return None if v is None else round(v, n)


def _j(s, implicit=None):
    try:
        v = json.loads(s) if isinstance(s, str) else s
    except Exception:                                    # noqa: BLE001
        return implicit
    return implicit if v is None else v


def _ziua(ms) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(int(ms) / 1000))


# ---------------------------------------------------------------- academia: scorurile mature, aceleași bare
def _scoruri(con, analyst_id: str, pana_la: int) -> dict:
    """{model: {ts: valoare}} pe scorurile complete (h = 6) cu ts ≤ pana_la."""
    out: dict = {}
    for r in con.execute("SELECT model, ts, valoare FROM acad_scor WHERE analyst_id = ? AND h = ? AND stare = 'complete' AND ts <= ?",
                         (analyst_id, H, int(pana_la))):
        v = _f(r["valoare"])
        if v is not None:
            out.setdefault(r["model"], {})[int(r["ts"])] = v
    return out


def _dif(S: dict, a: str, b: str, de_la=None, pana_la=None) -> dict | None:
    """a − b pe barele complete comune (opțional în [de_la, pana_la]); media, zilele, eroarea standard pe zile, jumătățile."""
    A, B = S.get(a) or {}, S.get(b) or {}
    ts = sorted(t for t in A.keys() & B.keys() if (de_la is None or t >= de_la) and (pana_la is None or t <= pana_la))
    if not ts:
        return None
    d = np.array([A[t] - B[t] for t in ts], dtype=float)
    zile: dict = {}
    for t, x in zip(ts, d):
        zile.setdefault(t // ZI, []).append(x)
    pz = np.array([np.mean(v) for v in zile.values()], dtype=float)
    se = float(np.std(pz, ddof=1) / math.sqrt(len(pz))) if len(pz) >= 2 else None
    k = len(d) // 2
    return {"bare": int(len(d)), "zile": int(len(pz)), "dif": float(d.mean()),
            "a": float(np.mean([A[t] for t in ts])), "b": float(np.mean([B[t] for t in ts])),
            "se_zi": se, "int95": [float(d.mean() - 1.96 * se), float(d.mean() + 1.96 * se)] if se is not None else None,
            "jumatati": [float(d[:k].mean()), float(d[k:].mean())] if len(d) >= 12 else None,
            "de_la": int(ts[0]), "pana_la": int(ts[-1])}


def _rol(con, desk: str, rol: str, def_rol, reguli: dict, acum: int, urm_bara) -> dict:
    a = f"{desk}-{rol}"
    nume, tip, _hs, _cols, ce, martor = def_rol
    tr = [dict(x) for x in con.execute("SELECT * FROM acad_trials WHERE analyst_id = ? ORDER BY creat_ts, generatie, trial_id", (a,))]
    for t in tr:
        t["rezultat"] = _j(t.get("rezultat"))
        t["spec"] = _j(t.get("spec"))
    st = {}
    for t in tr:
        st[t["stare"]] = st.get(t["stare"], 0) + 1
    marja = _f(t["rezultat"].get("marja")) if tr and isinstance(tr[-1].get("rezultat"), dict) else None
    if marja is None:
        m = reguli.get("marja") or {}
        marja = _f(m.get("selectie" if tip == "selectie" else "cost" if tip == "cost" else "prob"))
    S = _scoruri(con, a, acum)
    ref = "ctl"
    if rol == "R10" and con.execute("SELECT 1 FROM acad_scor WHERE analyst_id = ? AND model = 'ctl-prev' LIMIT 1", (a,)).fetchone():
        ref = "ctl-prev"                               # ca în academy.examineaza: reperul SHORT e prevalența (nu inversarea LONG)
    campion = next((t for t in reversed(tr) if t["stare"] == "promovat_cercetare"), None)
    activi = [t for t in tr if t["stare"] == "in_examinare"]
    live = {}
    for t in activi + ([campion] if campion else []):
        live[t["trial_id"]] = _dif(S, t["model"], ref)
    cu = [t for t in activi if live.get(t["trial_id"])]
    conduce = campion if campion else (max(cu, key=lambda t: live[t["trial_id"]]["dif"]) if cu else None)
    if campion and cu:                                 # un candidat care bate campionul pe aceleași bare conduce
        best = max(cu, key=lambda t: live[t["trial_id"]]["dif"])
        vs = _dif(S, best["model"], campion["model"])
        if vs and vs["dif"] > 0:
            conduce = best
    L = live.get(conduce["trial_id"]) if conduce else None
    fata_campion = None
    if conduce and campion and conduce is not campion:
        fata_campion = _dif(S, conduce["model"], campion["model"])
    ultima_ip = max(tr, key=lambda t: (t["creat_ts"] or 0, t["generatie"] or 0)) if tr else None
    dec = [t for t in tr if t["stare"] in DECISE and t.get("decizie_ts")]
    ultima_dec = max(dec, key=lambda t: t["decizie_ts"]) if dec else None
    antr = None
    if conduce:
        r = con.execute("SELECT MAX(antrenat_ts), COUNT(*), MAX(n) FROM acad_modele WHERE analyst_id IN (?, ?) AND model = ? AND h = ?",
                        (a, f"*-{rol}", conduce["model"], H)).fetchone()
        if r and r[0]:
            antr = {"ultima": int(r[0]), "reantrenari": int(r[1]), "n_max": int(r[2] or 0)}
    invatat = [{"model": t["model"], "stare": t["stare"], "dif": _r((t["rezultat"] or {}).get("diferenta"), 2),
                "bare": (t["rezultat"] or {}).get("bare"), "ipoteza": t["ipoteza"], "decizie": t.get("decizie"), "la": t.get("decizie_ts")}
               for t in dec]
    bare = L["bare"] if L else 0
    zile = L["zile"] if L else 0
    min_b, min_z = int(reguli.get("min_bare_verdict_provizoriu", MIN_BARE)), int(reguli.get("min_zile_promovare", MIN_ZILE))
    scris = (conduce or {}).get("rezultat") or None
    stare = ("promovat (campion de cercetare)" if conduce is campion and campion else
             "fără candidat cu rezultat" if not conduce else
             ("verdict provizoriu posibil" if bare >= min_b else "în examen") + (" · promovarea se poate judeca" if zile >= min_z else ""))
    martor_lipsa = None
    if not S:
        bl = None
        if "acad_stare" in _tabele(con):
            x = con.execute("SELECT stare, blocaj FROM acad_stare WHERE analyst_id = ?", (a,)).fetchone()
            bl = (x["blocaj"] or x["stare"]) if x else None
        martor_lipsa = "niciun scor matur încă pentru acest analist" + (f" ({bl})" if bl else "") + ": nimic de comparat cu martorul"
    elif not (S.get(ref) or {}):
        martor_lipsa = f"reperul examenului ({ref}) nu are încă scoruri mature: diferența nu se poate calcula"
    return {
        "analyst_id": a, "rol": rol, "nume": nume, "tip": tip, "unitate": "pb" if tip in ("selectie", "cost") else "Brier", "ce_produce": ce, "martor": martor, "marja": _r(marja, 4),
        "reper": ref, "reper_lipsa": martor_lipsa,
        "conduce": None if not conduce else {
            "trial_id": conduce["trial_id"], "model": conduce["model"], "generatie": conduce["generatie"], "stare": conduce["stare"],
            "ipoteza": conduce["ipoteza"], "creat_ts": conduce["creat_ts"],
            "fata_martor": None if not L else {k: (_r(v, 4) if isinstance(v, float) else v) for k, v in L.items() if k not in ("int95", "jumatati")}
                           | {"int95": [_r(x, 4) for x in L["int95"]] if L.get("int95") else None,
                              "jumatati": [_r(x, 4) for x in L["jumatati"]] if L.get("jumatati") else None},
            "peste_marja": bool(L and marja is not None and L["dif"] > marja),
            "fata_campion": None if not fata_campion else {"dif": _r(fata_campion["dif"], 4), "bare": fata_campion["bare"], "zile": fata_campion["zile"],
                                                          "campion": campion["model"]},
            "scris": None if not scris else {k: scris.get(k) for k in ("bare", "zile", "candidat", "martor", "diferenta", "de_la", "pana_la",
                                                                      "jumatati", "limita_jos", "limita_sus", "verdict", "incercari")},
        },
        "candidati": [{"model": t["model"], "generatie": t["generatie"], "ipoteza": t["ipoteza"],
                       "dif": _r(live[t["trial_id"]]["dif"], 4) if live.get(t["trial_id"]) else None,
                       "bare": live[t["trial_id"]]["bare"] if live.get(t["trial_id"]) else 0,
                       "zile": live[t["trial_id"]]["zile"] if live.get(t["trial_id"]) else 0,
                       "se_zi": _r(live[t["trial_id"]]["se_zi"], 4) if live.get(t["trial_id"]) else None} for t in activi],
        "campion": None if not campion else {"model": campion["model"], "promovat_la": campion.get("decizie_ts"), "decizie": campion.get("decizie")},
        "ultima_modificare_model": antr,
        "ultima_ipoteza": None if not ultima_ip else {"model": ultima_ip["model"], "generatie": ultima_ip["generatie"], "ipoteza": ultima_ip["ipoteza"],
                                                      "motiv": ultima_ip["motiv"], "creat_ts": ultima_ip["creat_ts"], "stare": ultima_ip["stare"]},
        "ultima_decizie": None if not ultima_dec else {"model": ultima_dec["model"], "stare": ultima_dec["stare"], "decizie": ultima_dec["decizie"],
                                                       "la": ultima_dec["decizie_ts"]},
        "incercari": len(tr), "stari": st, "invatat": invatat[-6:],
        "lipsesc": {"bare_verdict": max(0, min_b - bare), "zile_promovare": max(0, min_z - zile), "min_bare": min_b, "min_zile": min_z},
        "urmatoarea_evaluare": urm_bara, "stare": stare,
    }


def _academie(con, desk: str, acum: int) -> dict:
    tab = _tabele(con)
    if not {"acad_trials", "acad_scor"} <= tab:
        return {"exista": False, "motiv": "lipsă: academia nu are încă registrele acad_trials / acad_scor"}
    reguli, roluri = _reguli()
    puls = _j((con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'puls'").fetchone() or [None])[0], {}) if "acad_puls" in tab else {}
    urm = puls.get("urmatoarea_bara")
    R = [_rol(con, desk, rol, d, reguli, acum, urm) for rol, d in roluri.items()]
    if not any(r["incercari"] for r in R):
        return {"exista": False, "motiv": f"lipsă: niciun analist al biroului {desk} nu are încercări în acad_trials", "roluri": R}
    cond = [r for r in R if r["conduce"] and r["conduce"]["fata_martor"]]
    return {"exista": True, "roluri": R, "urmatoarea_bara": urm, "urmatoarea_reantrenare": puls.get("urmatoarea_reantrenare"),
            "reguli": {"versiune": reguli.get("versiune"), "min_bare": reguli.get("min_bare_verdict_provizoriu"),
                       "min_zile": reguli.get("min_zile_promovare"), "alfa": reguli.get("alfa"), "corectie": reguli.get("corectie")},
            "rezumat": {"roluri_cu_rezultat": len(cond), "peste_martor": sum(1 for r in cond if r["conduce"]["fata_martor"]["dif"] > 0),
                        "peste_marja": sum(1 for r in cond if r["conduce"]["peste_marja"]),
                        "campioni": sum(1 for r in R if r["campion"]),
                        "retrase": sum(r["stari"].get("retras", 0) for r in R), "respinse": sum(r["stari"].get("respins", 0) for r in R),
                        "promovate": sum(r["stari"].get("promovat_cercetare", 0) for r in R),
                        "zile_max": max((r["conduce"]["fata_martor"]["zile"] for r in cond), default=0)},
            "sursa": "acad_trials · acad_scor (h = 6, complete) · acad_modele · acad_puls"}


# ---------------------------------------------------------------- specialistul biroului (examenul firmei)
def _specialist(con, desk: str, acum: int) -> dict:
    tab = _tabele(con)
    if not {"comp_trials", "comp_trial_evaluari"} <= tab:
        return {"exista": False, "motiv": "lipsă: registrele comp_trials / comp_trial_evaluari nu există"}
    T = [dict(r) for r in con.execute("SELECT * FROM comp_trials WHERE desk = ? ORDER BY CASE rol WHEN 'campion' THEN 0 ELSE 1 END, inregistrat_la, trial_id", (desk,))]
    if not T:
        return {"exista": False, "motiv": f"lipsă: biroul {desk} nu are încercări înregistrate în comp_trials (nu e în examenul firmei)"}
    out = []
    for t in T:
        e = con.execute("SELECT * FROM comp_trial_evaluari WHERE trial_id = ? ORDER BY zi DESC LIMIT 1", (t["trial_id"],)).fetchone()
        m = _j(e["metrici"], {}) if e else {}
        cmp_ = {}
        for k in ("simplu", "aleator", "cash"):
            x = m.get(k) or {}
            if x:
                cmp_[k] = {"dif": _r(x.get("dif"), 2), "lim_jos": _r(x.get("lim_jos"), 2), "p_holm": _r(x.get("p_holm"), 3),
                           "net_martor_pb": _r(x.get("net_martor_pb"), 2), "percentila": _r(x.get("percentila"), 1)}
        zile = int(e["zile"]) if e else 0
        out.append({"trial_id": t["trial_id"], "rol": t["rol"], "model": t["model"], "ipoteza": t["ipoteza"], "de_la": t["de_la"],
                    "inregistrat_la": t["inregistrat_la"], "parinte": t["parent_trial"], "seed": t["seed"], "cod_sha": t["cod_sha"],
                    "evaluare": None if not e else {
                        "zi": e["zi"], "calculat_la": e["calculat_la"], "de_la": e["de_la"], "pana_la": e["pana_la"], "zile": zile,
                        "bare": e["bare"], "idei": e["idei"], "net_pb_idee": _r(m.get("net_pb_idee"), 2), "net_pb_bara": _r(m.get("net_pb_bara"), 2),
                        "cost_pb": _r(m.get("cost_pb"), 2), "long": m.get("long"), "short": m.get("short"), "fata_de": cmp_,
                        "verdict": e["verdict"], "motiv": e["motiv"]},
                    "lipsesc_zile": max(0, MIN_ZILE_FIRMA - zile),
                    "urmatoarea_evaluare": None if not e else int(e["calculat_la"]) + ZI})
    camp = next((x for x in out if x["rol"] == "campion"), None)
    for x in out:                                      # avantajul față de campion: diferența față de același martor (regula simplă)
        x["fata_campion"] = None
        if camp and x is not camp and x["evaluare"] and camp["evaluare"]:
            a, b = (x["evaluare"]["fata_de"].get("simplu") or {}), (camp["evaluare"]["fata_de"].get("simplu") or {})
            if a.get("dif") is not None and b.get("dif") is not None:
                x["fata_campion"] = {"dif_pb": _r(a["dif"] - b["dif"], 2),
                                     "net_pb_idee": _r((x["evaluare"]["net_pb_idee"] or 0) - (camp["evaluare"]["net_pb_idee"] or 0), 2),
                                     "aceeasi_perioada": x["evaluare"]["de_la"] == camp["evaluare"]["de_la"] and x["evaluare"]["pana_la"] == camp["evaluare"]["pana_la"]}
    cu = [x for x in out if x["evaluare"] and (x["evaluare"]["fata_de"].get("simplu") or {}).get("dif") is not None]
    conduce = max(cu, key=lambda x: x["evaluare"]["fata_de"]["simplu"]["dif"]) if cu else None
    return {"exista": True, "incercari": out, "conduce": conduce["trial_id"] if conduce else None,
            "sursa": "comp_trials · comp_trial_evaluari (ultima zi evaluată; net pe mijloc după costuri, pb)"}


# ---------------------------------------------------------------- lista și fișa
def lista(db, acum_ms: int | None = None) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    B = _birouri()
    try:
        con = _con(db)
    except Exception as e:                             # noqa: BLE001
        return {"as_of": acum, "exista": False, "motiv": f"lipsă: baza nu se poate deschide ({e})"}
    try:
        tab = _tabele(con)
        if not ({"acad_trials"} <= tab or {"comp_trials"} <= tab):
            return {"as_of": acum, "exista": False, "motiv": "lipsă: nici academia, nici examenul firmei nu au registre"}
        st, best, ev = {}, {}, {}
        if "acad_trials" in tab:
            for r in con.execute("SELECT desk, stare, COUNT(*) FROM acad_trials GROUP BY desk, stare"):
                st.setdefault(r[0], {})[r[1]] = r[2]
            for r in con.execute("SELECT desk, rezultat FROM acad_trials WHERE stare IN ('in_examinare','promovat_cercetare') AND rezultat IS NOT NULL"):
                d = _f((_j(r[1], {}) or {}).get("diferenta"))
                z = (_j(r[1], {}) or {}).get("zile") or 0
                if d is not None:
                    b = best.setdefault(r[0], {"dif_max": d, "peste": 0, "zile_max": z})
                    b["dif_max"] = max(b["dif_max"], d)
                    b["zile_max"] = max(b["zile_max"], z)
                    b["peste"] += d > 0
        if {"comp_trials", "comp_trial_evaluari"} <= tab:
            for r in con.execute("SELECT t.desk, e.zile, e.verdict FROM comp_trials t JOIN comp_trial_evaluari e ON e.trial_id = t.trial_id "
                                 "WHERE t.rol = 'campion' AND e.zi = (SELECT MAX(zi) FROM comp_trial_evaluari WHERE trial_id = t.trial_id)"):
                ev[r[0]] = {"zile": r[1], "verdict": r[2]}
        out = []
        for d, nume in B.items():
            s = st.get(d, {})
            out.append({"desk": d, "nume": nume, "incercari": sum(s.values()), "in_examinare": s.get("in_examinare", 0),
                        "retrase": s.get("retras", 0) + s.get("respins", 0), "promovate": s.get("promovat_cercetare", 0),
                        "dif_max": _r((best.get(d) or {}).get("dif_max"), 2), "candidati_peste_martor": (best.get(d) or {}).get("peste", 0),
                        "zile_max": (best.get(d) or {}).get("zile_max", 0), "specialist": ev.get(d)})
        return {"as_of": acum, "exista": True, "birouri": out, "sursa": "acad_trials (desk, stare, rezultat scris) · comp_trial_evaluari (campionul)"}
    finally:
        con.close()


def _control(con, desk: str, A: dict, S: dict) -> dict:
    V = []
    if A.get("exista"):
        for r in A["roluri"]:
            n = con.execute("SELECT COUNT(*) FROM acad_trials WHERE desk = ? AND rol = ?", (desk, r["rol"])).fetchone()[0]
            V.append({"cifra": f"{r['rol']} încercări", "db": n, "api": r["incercari"], "ok": n == r["incercari"]})
            c = r["conduce"]
            if c and c["scris"] and c["scris"].get("de_la") is not None and c["scris"].get("diferenta") is not None:
                q = con.execute(
                    "SELECT AVG(a.valoare - b.valoare), COUNT(*) FROM acad_scor a JOIN acad_scor b ON b.analyst_id = a.analyst_id AND b.h = a.h "
                    "AND b.ts = a.ts AND b.model = ? AND b.stare = 'complete' WHERE a.analyst_id = ? AND a.model = ? AND a.h = ? AND "
                    "a.stare = 'complete' AND a.ts BETWEEN ? AND ?",
                    ("ctl-prev" if r["rol"] == "R10" and con.execute("SELECT 1 FROM acad_scor WHERE analyst_id = ? AND model = 'ctl-prev' LIMIT 1",
                                                                     (r["analyst_id"],)).fetchone() else "ctl",
                     r["analyst_id"], c["model"], H, int(c["scris"]["de_la"]), int(c["scris"]["pana_la"]))).fetchone()
                db_d, db_n = _f(q[0]), int(q[1] or 0)
                ok = db_d is not None and abs(db_d - float(c["scris"]["diferenta"])) <= 1e-6 and db_n == int(c["scris"]["bare"])
                V.append({"cifra": f"{r['rol']} {c['model']}: diferența scrisă, refăcută din acad_scor", "db": _r(db_d, 4), "api": _r(c["scris"]["diferenta"], 4),
                          "bare_db": db_n, "bare_api": c["scris"]["bare"], "ok": ok})
    if S.get("exista"):
        for x in S["incercari"]:
            z = con.execute("SELECT MAX(zi) FROM comp_trial_evaluari WHERE trial_id = ?", (x["trial_id"],)).fetchone()[0]
            api = (x["evaluare"] or {}).get("zi")
            V.append({"cifra": f"specialist {x['model']}: ultima zi evaluată", "db": z, "api": api, "ok": z == api})
    return {"ok": sum(1 for v in V if v["ok"]), "total": len(V), "verificari": V}


def fisa(db, desk: str, acum_ms: int | None = None) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    B = _birouri()
    desk = (desk or "").strip().upper()
    if desk not in B:
        return {"as_of": acum, "exista": False, "motiv": f"birou necunoscut: {desk or '—'}"}
    try:
        con = _con(db)
    except Exception as e:                             # noqa: BLE001
        return {"as_of": acum, "exista": False, "desk": desk, "motiv": f"lipsă: baza nu se poate deschide ({e})"}
    try:
        con.execute("BEGIN")                           # o singură fotografie a bazei pe tot răspunsul
        A = _academie(con, desk, acum)
        S = _specialist(con, desk, acum)
        K = _control(con, desk, A, S)
        con.execute("COMMIT")
    finally:
        con.close()
    try:
        from .company.registry import MIN_INSTRUMENTE    # noqa: F401
    except Exception:                                  # noqa: BLE001
        pass
    return {"as_of": acum, "exista": bool(A.get("exista") or S.get("exista")), "desk": desk, "nume": B[desk],
            "academie": A, "specialist": S, "control": K,
            "nota": "Umbră: nimic din fișă nu trimite ordine și nu schimbă contul. Avantajul = diferența pe aceleași bare complete; "
                    "promovarea cere ≥ 14 zile mature și limita inferioară corectată peste marjă."}
