"""[RADAR] U4 (mandatul 05, „Cine urmează?”): pagina LEGĂTURII dintre două piețe și controlul DB = API = UI al blocului.

Legătura (sursa, sensul șocului, ținta, orizontul) se citește numai din registrele `uf_*` scrise de `company/urmeaza.py`
(prognoza scrisă la emitere, rezultatul adăugat separat la scadență). Pagina arată, pe aceeași legătură:
  - starea de acum (ultima versiune a relațiilor: activă / respinsă, sensul, șansa față de frecvența obișnuită, n, zile, z);
  - istoricul versiunilor (cum s-a schimbat șansa la fiecare reantrenare, cu frecvența obișnuită lângă ea);
  - bilanțul episoadelor cu rezultat: câte au mers în sensul legăturii, invers, nemișcate, față de cât era OBIȘNUIT pentru
    ținta aceea la emitere (`uf_baze` din versiunea folosită la emitere), separat pe episoadele în care legătura era ACTIVĂ
    la emitere (`cu_relatie = 1`) și pe toate; scorul Brier al prognozei scrise față de frecvențele obișnuite, pe aceleași
    episoade;
  - episoadele favorabile lângă contraexemple (cele mai recente), cu ora emiterii, tăria șocului, șansa scrisă atunci,
    rezultatul, ora primei atingeri și randamentul țintei; cele încă în așteptare.
Sensul legăturii = `directie` din ultima versiune (dacă nu există, sensul cel mai frecvent din versiuni; altfel „sus”).

Controlul (DB = API) pentru blocul „Cine urmează?”: examenul (în timp real și cu reluare) și rândurile evenimentelor
afișate, refăcute pe ALT drum (pandas pe tabelele brute, fără funcțiile din `urmeaza.py`), comparate cu `urmeaza.sumar`;
pentru o legătură, numărul episoadelor și împărțirea favorabile / contraexemple / în așteptare renumărate în SQL.
UI = API: pagina citește înapoi ce a scris și compară cu răspunsul API.

Numai citire (conexiune read-only); nu creează tabele, nu scrie nimic, nu schimbă nicio prognoză, decizie sau setare."""
from __future__ import annotations

import json
import math
import sqlite3
import time
from pathlib import Path

import pandas as pd

H = 3_600_000
CLASE = {0: "fără mișcare", 1: "sus", 2: "jos", 3: "ordine ambiguă", 9: "indisponibil"}
TOL = 1e-9


def _con(db):
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def _are_uf(con) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = 'uf_evenimente'").fetchone() is not None


def _f(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _r(x, n=6):
    return None if x is None else round(float(x), n)


def _brier(ps, pj, clasa):
    s, j, f = float(clasa == 1), float(clasa == 2), float(clasa == 0)
    pf = max(0.0, 1.0 - ps - pj)
    return (ps - s) ** 2 + (pj - j) ** 2 + (pf - f) ** 2


# ------------------------------------------------------------------------------------------------ pagina legăturii
def legatura(db, sursa: str, sens: int, tinta: str, h: int, acum_ms: int | None = None, n: int = 12) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    t0 = time.time()
    sens, h = int(sens), int(h)
    out = {"as_of": acum, "sursa": sursa, "sens": sens, "tinta": tinta, "h": h, "exista": False}
    if not Path(db).exists():
        out["motiv"] = "baza nu există"
        return out
    con = _con(db)
    try:
        if not _are_uf(con):
            out["motiv"] = "„Cine urmează?” nu a făcut încă primul pas (tabelele uf_* lipsesc)"
            return out
        ver = [dict(x) for x in con.execute(
            "SELECT r.versiune, v.antrenat_pana, r.n, r.zile, r.p_sus, r.p_jos, r.b_sus, r.b_jos, r.abatere, r.z, r.directie, r.stare "
            "FROM uf_relatii r JOIN uf_versiuni v ON v.versiune = r.versiune WHERE r.sursa = ? AND r.sens = ? AND r.tinta = ? AND r.h = ? "
            "ORDER BY v.antrenat_pana", (sursa, sens, tinta, h))]
        ultima_v = con.execute("SELECT versiune, antrenat_pana FROM uf_versiuni ORDER BY antrenat_pana DESC LIMIT 1").fetchone()
        if ver:
            d = int(ver[-1]["directie"]) if ver[-1]["directie"] in (1, 2) else None
            if d is None:
                dd = [int(v["directie"]) for v in ver if v["directie"] in (1, 2)]
                d = max(set(dd), key=dd.count) if dd else 1
        else:
            d = 1
        for v in ver:                               # șansa și frecvența obișnuită pe sensul legăturii
            v["p_dir"] = _r(v["p_sus"] if d == 1 else v["p_jos"])
            v["b_dir"] = _r(v["b_sus"] if d == 1 else v["b_jos"])
        acum_v = ver[-1] if ver else None
        in_ultima = bool(acum_v and ultima_v and acum_v["versiune"] == ultima_v[0])
        ep = []
        for x in con.execute(
                "SELECT e.event_id, e.ts, e.t_emitere, e.z, e.rezidual_pb, e.provenienta, e.versiune_relatii, e.abtinere, e.afisate, "
                "p.p_sus, p.p_jos, p.prag_pb, p.cu_relatie, r.clasa, r.prima_ora, r.r_pb, b.b_sus, b.b_jos "
                "FROM uf_evenimente e JOIN uf_prognoze p ON p.event_id = e.event_id AND p.tinta = ? AND p.h = ? "
                "LEFT JOIN uf_rezultate r ON r.event_id = e.event_id AND r.tinta = p.tinta AND r.h = p.h "
                "LEFT JOIN uf_baze b ON b.versiune = e.versiune_relatii AND b.tinta = p.tinta AND b.h = p.h "
                "WHERE e.sursa = ? AND e.sens = ? ORDER BY e.ts DESC", (tinta, h, sursa, sens)):
            x = dict(x)
            af = json.loads(x.pop("afisate") or "[]")
            x["afisata"] = any(a.get("tinta") == tinta and int(a.get("h", -1)) == h for a in af)
            x["p_dir"] = _r(x["p_sus"] if d == 1 else x["p_jos"])
            x["b_dir"] = None if x["b_sus"] is None else _r(x["b_sus"] if d == 1 else x["b_jos"])
            x["clasa_nume"] = None if x["clasa"] is None else CLASE.get(int(x["clasa"]), str(x["clasa"]))
            x["scadenta"] = int(x["t_emitere"]) + h * H
            ep.append(x)

        def bilant(lista):
            m = [x for x in lista if x["clasa"] in (0, 1, 2)]
            nm = len(m)
            b = {"episoade": len(lista), "cu_rezultat": nm,
                 "in_sens": sum(1 for x in m if x["clasa"] == d), "invers": sum(1 for x in m if x["clasa"] not in (0, d)),
                 "fara_miscare": sum(1 for x in m if x["clasa"] == 0),
                 "ambigue": sum(1 for x in lista if x["clasa"] == 3), "indisponibile": sum(1 for x in lista if x["clasa"] == 9),
                 "in_asteptare": sum(1 for x in lista if x["clasa"] is None)}
            mb = [x for x in m if x["b_sus"] is not None]
            b["obisnuit_asteptat"] = _r(sum(x["b_dir"] for x in mb), 4) if mb else None
            b["p_scris_medie"] = _r(sum(x["p_dir"] for x in m) / nm, 4) if nm else None
            b["b_medie"] = _r(sum(x["b_dir"] for x in mb) / len(mb), 4) if mb else None
            b["frecventa_in_sens"] = _r(b["in_sens"] / nm, 4) if nm else None
            if mb:
                b["brier_scris"] = _r(sum(_brier(x["p_sus"], x["p_jos"], x["clasa"]) for x in mb) / len(mb))
                b["brier_obisnuit"] = _r(sum(_brier(x["b_sus"], x["b_jos"], x["clasa"]) for x in mb) / len(mb))
                b["cu_baza"] = len(mb)
            else:
                b["brier_scris"] = b["brier_obisnuit"] = None
                b["cu_baza"] = 0
            return b

        activ = [x for x in ep if x["cu_relatie"] == 1]
        fav = [x for x in ep if x["clasa"] == d]
        contra = [x for x in ep if x["clasa"] in (0, 1, 2) and x["clasa"] != d]
        out.update({
            "exista": bool(ver or ep), "directie": d, "directie_nume": CLASE[d],
            "acum": acum_v, "in_ultima_versiune": in_ultima,
            "ultima_versiune": None if not ultima_v else {"versiune": ultima_v[0], "antrenat_pana": ultima_v[1]},
            "versiuni": ver[::-1][:30], "nr_versiuni": len(ver),
            "activa_in_versiuni": sum(1 for v in ver if v["stare"] == "activa"),
            "bilant_activa": bilant(activ), "bilant_tot": bilant(ep),
            "favorabile": fav[:n], "contraexemple": contra[:n], "in_asteptare": [x for x in ep if x["clasa"] is None][:n],
            "nr_favorabile": len(fav), "nr_contraexemple": len(contra),
            "afisata_de": sum(1 for x in ep if x["afisata"]),
            "control": _control_legatura(con, sursa, sens, tinta, h, d, ep, ver),
            "nota": "Legătura prevede CĂ ținta se mișcă după șocul sursei, în sensul scris; reluarea istoricului nu e dovadă — "
                    "contează episoadele în timp real. Rezultatul e adăugat la scadență; prognoza scrisă nu se rescrie.",
        })
        if not out["exista"]:
            out["motiv"] = "legătura nu apare în nicio versiune și nicio prognoză"
        out["durata_s"] = round(time.time() - t0, 3)
        return out
    finally:
        con.close()


def _control_legatura(con, sursa, sens, tinta, h, d, ep, ver) -> dict:
    """Renumărarea în SQL, pe alt drum, a cifrelor paginii legăturii."""
    V = []

    def add(ce, api, db):
        ok = (api == db) if not isinstance(api, float) else (db is not None and abs(api - db) <= 1e-6)
        V.append({"ce": ce, "api": api, "db": db, "ok": bool(ok)})

    q = lambda sql, *a: con.execute(sql, a).fetchone()[0]
    add("episoade (prognoze pe legătură)", len(ep),
        q("SELECT COUNT(*) FROM uf_prognoze WHERE tinta = ? AND h = ? AND event_id IN (SELECT event_id FROM uf_evenimente WHERE sursa = ? AND sens = ?)",
          tinta, h, sursa, sens))
    add("favorabile (în sensul legăturii)", sum(1 for x in ep if x["clasa"] == d),
        q("SELECT COUNT(*) FROM uf_rezultate WHERE tinta = ? AND h = ? AND clasa = ? AND event_id IN (SELECT event_id FROM uf_evenimente WHERE sursa = ? AND sens = ?)",
          tinta, h, d, sursa, sens))
    add("contraexemple (invers sau nemișcat)", sum(1 for x in ep if x["clasa"] in (0, 1, 2) and x["clasa"] != d),
        q("SELECT COUNT(*) FROM uf_rezultate WHERE tinta = ? AND h = ? AND clasa IN (0, 1, 2) AND clasa <> ? AND event_id IN (SELECT event_id FROM uf_evenimente WHERE sursa = ? AND sens = ?)",
          tinta, h, d, sursa, sens))
    add("în așteptare (fără rezultat)", sum(1 for x in ep if x["clasa"] is None),
        q("SELECT COUNT(*) FROM uf_prognoze p WHERE p.tinta = ? AND p.h = ? AND p.event_id IN (SELECT event_id FROM uf_evenimente WHERE sursa = ? AND sens = ?) "
          "AND NOT EXISTS (SELECT 1 FROM uf_rezultate r WHERE r.event_id = p.event_id AND r.tinta = p.tinta AND r.h = p.h)", tinta, h, sursa, sens))
    add("versiuni ale legăturii", len(ver), q("SELECT COUNT(*) FROM uf_relatii WHERE sursa = ? AND sens = ? AND tinta = ? AND h = ?", sursa, sens, tinta, h))
    add("active la emitere", sum(1 for x in ep if x["cu_relatie"] == 1),
        q("SELECT COALESCE(SUM(cu_relatie), 0) FROM uf_prognoze WHERE tinta = ? AND h = ? AND event_id IN (SELECT event_id FROM uf_evenimente WHERE sursa = ? AND sens = ?)",
          tinta, h, sursa, sens))
    return {"ok": sum(v["ok"] for v in V), "n": len(V), "verificari": V}


# ------------------------------------------------------------------------------------------------ controlul blocului
def _tabele_brute(con):
    ev = pd.read_sql("SELECT event_id, ts, t_emitere, sursa, sens, rezidual_pb, provenienta, versiune_relatii, abtinere, afisate FROM uf_evenimente", con)
    pr = pd.read_sql("SELECT event_id, tinta, h, p_sus, p_jos, p_fara, cu_relatie FROM uf_prognoze", con)
    rz = pd.read_sql("SELECT event_id, tinta, h, clasa, prima_ora, r_pb FROM uf_rezultate", con)
    bz = pd.read_sql("SELECT versiune, tinta, h, b_sus, b_jos FROM uf_baze", con)
    return ev, pr, rz, bz


def _examen_pd(ev, pr, rz, bz, numai_prospectiv: bool) -> dict:
    """Examenul blocului refăcut cu pandas (alt drum decât SQL-ul din `urmeaza._examen`)."""
    e = ev[ev["provenienta"] == "shadow_prospectiv"] if numai_prospectiv else ev
    m = pr.merge(rz, on=["event_id", "tinta", "h"]).merge(e[["event_id", "versiune_relatii"]], on="event_id")
    m = m.merge(bz.rename(columns={"versiune": "versiune_relatii"}), on=["versiune_relatii", "tinta", "h"])
    m = m[m["clasa"].isin([0, 1, 2])]
    s, j, f = (m["clasa"] == 1).astype(float), (m["clasa"] == 2).astype(float), (m["clasa"] == 0).astype(float)
    br = (m["p_sus"] - s) ** 2 + (m["p_jos"] - j) ** 2 + (m["p_fara"] - f) ** 2
    bb = (m["b_sus"] - s) ** 2 + (m["b_jos"] - j) ** 2 + ((1 - m["b_sus"] - m["b_jos"]) - f) ** 2
    rel = m["cu_relatie"] == 1
    rzd = {(a, b, int(c)): int(k) for a, b, c, k in rz[["event_id", "tinta", "h", "clasa"]].itertuples(index=False)}
    af = {"afisate": 0, "in_sens": 0, "fara_miscare": 0, "invers": 0, "fara_rezultat": 0, "obisnuit_asteptat": 0.0}
    for eid, aj in e.loc[e["abtinere"] == 0, ["event_id", "afisate"]].itertuples(index=False):
        for a in json.loads(aj or "[]"):
            k = rzd.get((eid, a["tinta"], int(a["h"])))
            if k not in (0, 1, 2):
                af["fara_rezultat"] += 1
                continue
            af["afisate"] += 1
            af["obisnuit_asteptat"] += float(a["obisnuit"])
            af["in_sens" if k == int(a["directie"]) else ("fara_miscare" if k == 0 else "invers")] += 1
    zile = e["ts"] // 86_400_000
    return {"prognoze_cu_rezultat": int(len(m)), "brier_relatii": _f(br.mean()) if len(m) else None,
            "brier_frecvente": _f(bb.mean()) if len(m) else None, "cu_relatie": int(m["cu_relatie"].sum()),
            "pe_relatii": {"prognoze": int(rel.sum()), "brier_relatii": _f(br[rel].mean()) if rel.any() else None,
                           "brier_frecvente": _f(bb[rel].mean()) if rel.any() else None},
            "afisate": af, "declansatoare": int(len(e)), "abtineri": int(e["abtinere"].sum()), "zile_declansatoare": int(zile.nunique())}


def _egal(a, b, tol=1e-6) -> bool:
    """Două valori numerice egale (None / NaN = lipsă; lipsă = lipsă); M6: o valoare lipsă nu mai oprește controlul."""
    def gol(x):
        try:
            return x is None or x != x
        except Exception:                                        # noqa: BLE001
            return False
    if gol(a) or gol(b):
        return gol(a) and gol(b)
    return abs(float(a) - float(b)) <= tol


def control_bloc(db, api: dict | None = None, acum_ms: int | None = None, n: int = 14) -> dict:
    """DB = API pentru blocul „Cine urmează?”: examenul și evenimentele afișate, refăcute pe alt drum."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    t0 = time.time()
    if api is None:
        from .company import urmeaza
        api = urmeaza.sumar(db, acum_ms=acum, n=n)
    out = {"as_of": acum, "exista": False, "ok": 0, "n": 0, "verificari": []}
    if not api or not api.get("pornit") or not Path(db).exists():
        out["motiv"] = (api or {}).get("mesaj") or "„Cine urmează?” nu a pornit"
        return out
    con = _con(db)
    try:
        if not _are_uf(con):
            out["motiv"] = "tabelele uf_* lipsesc"
            return out
        ev, pr, rz, bz = _tabele_brute(con)
        V = out["verificari"]

        def add(ce, a, b, tol=1e-9):
            if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a is not None and b is not None:
                ok = abs(float(a) - float(b)) <= tol
            else:
                ok = a == b
            V.append({"ce": ce, "api": a, "db": b, "ok": bool(ok)})

        for cheie, nume in (("examen_prospectiv", "în timp real"), ("examen_tot", "cu reluare")):
            A, D = api.get(cheie) or {}, _examen_pd(ev, pr, rz, bz, cheie == "examen_prospectiv")
            for k in ("afisate", "in_sens", "invers", "fara_miscare", "fara_rezultat"):
                add(f"{nume}: ținte afișate · {k.replace('_', ' ')}", (A.get("afisate") or {}).get(k), D["afisate"][k])
            add(f"{nume}: obișnuit așteptat (Σ)", _r((A.get("afisate") or {}).get("obisnuit_asteptat"), 9), _r(D["afisate"]["obisnuit_asteptat"], 9), 1e-6)
            for k in ("declansatoare", "abtineri", "zile_declansatoare", "prognoze_cu_rezultat", "cu_relatie"):
                add(f"{nume}: {k.replace('_', ' ')}", A.get(k), D[k])
            pa, pd_ = A.get("pe_relatii") or {}, D["pe_relatii"]
            add(f"{nume}: Brier relații (pe relații)", _r(pa.get("brier_relatii"), 9), _r(pd_["brier_relatii"], 9), 1e-7)
            add(f"{nume}: Brier frecvențe (pe relații)", _r(pa.get("brier_frecvente"), 9), _r(pd_["brier_frecvente"], 9), 1e-7)
        # evenimentele din bloc: aceleași rânduri, aceleași ținte, același rezultat
        evs = api.get("evenimente") or []
        e_db = ev.sort_values(["ts", "event_id"], ascending=[False, True])
        add("evenimente în bloc", len(evs), min(len(ev), int(n)))
        rzd = {(a, b, int(c)): (int(k), int(po)) for a, b, c, k, po in rz[["event_id", "tinta", "h", "clasa", "prima_ora"]].itertuples(index=False)}
        bune = tot = 0
        for e in evs:
            tot += 1
            row = ev[ev["event_id"] == e["event_id"]]
            okr = len(row) == 1 and int(row.iloc[0]["t_emitere"]) == int(e["t_emitere"]) and row.iloc[0]["sursa"] == e["sursa"] and \
                _egal(row.iloc[0]["rezidual_pb"], e.get("rezidual_pb"))
            if okr:
                af_db = json.loads(row.iloc[0]["afisate"] or "[]")
                okr = len(af_db) == len(e.get("afisate") or [])
                for a, b in zip(e.get("afisate") or [], af_db):
                    r = rzd.get((e["event_id"], b["tinta"], int(b["h"])))
                    ra = a.get("rezultat")
                    okr &= a["tinta"] == b["tinta"] and int(a["h"]) == int(b["h"]) and abs(float(a["p"]) - float(b["p"])) <= 1e-9
                    okr &= (r is None and ra is None) or (r is not None and ra is not None and ra["clasa"] == r[0] and ra["prima_ora"] == r[1])
            bune += bool(okr)
        add("evenimente: sursă, oră, șoc, ținte, rezultat", f"{bune}/{tot}", f"{tot}/{tot}")
        if evs:
            # sumarul ia barele cele mai recente (ts DESC): ultima bară din bloc = ultima bară cu declanșator din registru
            add("evenimente: cea mai recentă bară", max(int(e["ts"]) for e in evs), int(e_db["ts"].iloc[0]))
        out.update({"exista": True, "ok": sum(v["ok"] for v in V), "n": len(V), "durata_s": round(time.time() - t0, 3)})
        return out
    finally:
        con.close()


def legaturi_afisate(api: dict) -> list:
    """Legăturile (sursă, sens, țintă, orizont) pe care blocul le arată acum: pentru navigarea în pagină."""
    out, vazut = [], set()
    for e in (api or {}).get("evenimente") or []:
        for a in e.get("afisate") or []:
            k = (e["sursa"], int(e["sens"]), a["tinta"], int(a["h"]))
            if k not in vazut:
                vazut.add(k)
                out.append({"sursa": k[0], "sens": k[1], "tinta": k[2], "h": k[3]})
    return out
