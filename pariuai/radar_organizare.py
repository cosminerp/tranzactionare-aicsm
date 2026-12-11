"""[RADAR] M6, ultima parte (mandatul 08 §5 și §2): birourile virtuale și departamentele în arborele generațiilor, numai citire.

Sursa: registrul organizației (`company/organizare.py`, organizare-1: org_unitati, org_istoric, org_refuzuri) și experimentele
de influență (`company/influenta.py`: inf_decizii = firma CU candidat / firma de bază, pe aceleași bare, același buget,
regulile înghețate coord-ctl-1; inf_examen).

- unitățile: birouri virtuale (VB-…) și departamente (DP-…), cu misiunea, membrii, starea, istoricul append-only, motivul,
  rezultatul calificării și refuzurile;
- CE DECIZII A SCHIMBAT COORDONAREA: pentru fiecare membru al unui birou virtual, perechile „firma cu el” / „firma fără el”
  pe aceeași bară și același birou-sector. O decizie e schimbată când diferă pozițiile (instrumentul sau sensul) sau numai
  mărimea. Pe fiecare pereche maturată: netul de bază, netul cu membrul și diferența. Biroul virtual la o bară = media
  membrilor (bugetul împărțit egal, ca în `organizare.evalueaza`). Separat: reluare / în timp real; toate barele / de la
  înființare;
- departamentele: decizia comună față de traseul direct al birourilor la CIO, zi cu zi, din aceleași contribuții;
- numărătorile 08 §2 din registru: ipoteze, născute automat, birouri virtuale (pe stare), departamente;
- fișa unui membru (`membru`): motivul nașterii, părintele, deciziile datate cu / fără, un contraexemplu, efectul în USD
  față de control (firma fără el) și următorul examen.
USD: diferența în pb din capitalul biroului, la un capital de referință de 10.000 USD (1 pb = 1 USD) — convenție de afișare,
nu sumă înregistrată în conturi. Controlul DB = API renumără cu SQL pe alt drum. Influența asupra ordinelor: zero."""
import json
import sqlite3
from pathlib import Path

H = 3_600_000
ZI = 24 * H
CAPITAL_REF = 10_000.0
CAP_TXT = f"{CAPITAL_REF:,.0f}".replace(",", ".")
VERSIUNE = "radar-org-1"
PROV = ("replay", "shadow_prospectiv")


def _ro(db):
    p = Path(db)
    if not p.exists():
        raise FileNotFoundError(f"baza nu există: {p}")
    return sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True, timeout=10)


def _tabel(con, nume) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nume,)).fetchone() is not None


def _r(x, d=2):
    return None if x is None else round(float(x), d)


def _usd(pb):
    return None if pb is None else round(float(pb) * CAPITAL_REF / 1e4, 2)


def _json(s, implicit):
    try:
        return json.loads(s) if s else implicit
    except (TypeError, ValueError):
        return implicit


def _poz(s) -> list:
    out = []
    for p in _json(s, []) or []:
        try:
            out.append({"symbol": p.get("symbol"), "sens": int(p.get("sens") or 0), "w": _r(p.get("w_cio", p.get("w_cro", 0.0)) or 0.0, 4)})
        except (AttributeError, TypeError, ValueError):
            continue
    return sorted(out, key=lambda x: (str(x["symbol"]), x["sens"]))


def _schimbare(pc: list, pb: list):
    """None = aceeași decizie; 'pozitii' = alt instrument sau alt sens; 'marime' = aceleași poziții, altă mărime."""
    if [(x["symbol"], x["sens"]) for x in pc] != [(x["symbol"], x["sens"]) for x in pb]:
        return "pozitii"
    if [x["w"] for x in pc] != [x["w"] for x in pb]:
        return "marime"
    return None


def _membri(s) -> list:
    m = _json(s, [])
    return [str(x) for x in m] if isinstance(m, list) else []


def _perechi(con, chei: list) -> list:
    """Perechile cu / bază ale membrilor (cheie = analyst_id|model), pe aceeași bară și același birou-sector."""
    if not chei or not _tabel(con, "inf_decizii"):
        return []
    q = ",".join("?" * len(chei))
    rows = con.execute(
        "SELECT c.ts, c.desk, c.analyst_id, c.model, c.decizie, b.decizie, c.pozitii, b.pozitii, c.net_pb, b.net_pb, c.stare, b.stare, "
        "c.provenienta, c.emis_la FROM inf_decizii c JOIN inf_decizii b ON b.ts = c.ts AND b.desk = c.desk AND b.varianta = 'baza' "
        f"WHERE c.varianta = 'cu' AND (c.analyst_id || '|' || c.model) IN ({q}) ORDER BY c.ts, c.desk, c.analyst_id, c.model", list(chei)).fetchall()
    out = []
    for r in rows:
        pc, pb = _poz(r[6]), _poz(r[7])
        matur = r[10] == "complete" and r[11] == "complete" and r[8] is not None and r[9] is not None
        out.append({"ts": int(r[0]), "desk": r[1], "membru": f"{r[2]}|{r[3]}", "decizie_cu": r[4], "decizie_baza": r[5],
                    "pozitii_cu": pc, "pozitii_baza": pb, "schimbare": _schimbare(pc, pb), "matur": matur,
                    "net_cu_pb": _r(r[8], 6) if matur else None, "net_baza_pb": _r(r[9], 6) if matur else None,
                    "dif_pb": _r(r[8] - r[9], 6) if matur else None, "provenienta": r[12], "emis_la": r[13]})
    return out


def _sumar(P: list, de_la=None) -> dict:
    """Numărătorile pe un set de perechi: câte, câte schimbate (pozitii / marime), câte maturate, diferența în pb și USD."""
    out = {}
    for prov in PROV + ("toate",):
        X = [p for p in P if (prov == "toate" or p["provenienta"] == prov) and (de_la is None or p["ts"] >= de_la)]
        S = [p for p in X if p["schimbare"]]
        M = [p for p in S if p["matur"]]
        dif = sum(p["dif_pb"] for p in M)
        out[prov] = {"perechi": len(X), "schimbate": len(S), "pozitii": sum(p["schimbare"] == "pozitii" for p in S),
                     "marime": sum(p["schimbare"] == "marime" for p in S), "schimbate_mature": len(M),
                     "mai_bune": sum(p["dif_pb"] > 0 for p in M), "mai_proaste": sum(p["dif_pb"] < 0 for p in M),
                     "dif_pb": _r(dif, 2), "dif_usd": _usd(dif),
                     "neschimbate_cu_diferenta": sum(1 for p in X if not p["schimbare"] and p["matur"] and abs(p["dif_pb"]) > 1e-6)}
    return out


def _bare(P: list) -> list:
    """Biroul virtual bară cu bară: media membrilor cu pereche maturată (bugetul împărțit egal) și deciziile schimbate."""
    pe = {}
    for p in P:
        pe.setdefault(p["ts"], []).append(p)
    out = []
    for ts in sorted(pe, reverse=True):
        X = pe[ts]
        M = [p for p in X if p["matur"]]
        out.append({"ts": ts, "membri": len(X), "schimbate": sum(1 for p in X if p["schimbare"]),
                    "birou_virtual_pb": _r(sum(p["dif_pb"] for p in M) / len(M), 2) if M else None,
                    "mature": len(M), "provenienta": X[0]["provenienta"]})
    return out


def _unitate(con, u: dict, refuzuri: list) -> dict:
    u = dict(u)
    u["membri"] = _membri(u.get("membri"))
    u["rezultat"] = _json(u.get("rezultat"), None)
    u["istoric"] = [{"ts": a, "stare": b, "motiv": c} for a, b, c in con.execute(
        "SELECT ts, stare, motiv FROM org_istoric WHERE unitate_id = ? ORDER BY id", (u["unitate_id"],))] if _tabel(con, "org_istoric") else []
    if u["tip"] == "birou_virtual":
        P = _perechi(con, u["membri"])
        u["coordonare"] = {"toate_barele": _sumar(P), "de_la_infiintare": _sumar(P, u.get("creat_la")),
                           "pe_membru": {m: _sumar([p for p in P if p["membru"] == m]) for m in u["membri"]}}
        B = _bare(P)
        u["_bare"] = B
        u["bare"] = {"cu_schimbari": sum(1 for b in B if b["schimbate"]), "total": len(B),
                     "birou_virtual_pb": _r(sum(b["birou_virtual_pb"] for b in B if b["birou_virtual_pb"] is not None), 2),
                     "ultimele": [b for b in B if b["schimbate"]][:12]}
        u["bare"]["birou_virtual_usd"] = _usd(u["bare"]["birou_virtual_pb"])
        S = [p for p in P if p["schimbare"]]
        u["decizii_schimbate"] = sorted(S, key=lambda p: (p["ts"], p["desk"], p["membru"]), reverse=True)[:20]
        M = [p for p in S if p["matur"]]
        u["reusita"] = max(M, key=lambda p: (p["dif_pb"], p["ts"])) if M else None
        u["contraexemplu"] = min(M, key=lambda p: (p["dif_pb"], -p["ts"])) if M else None
        u["refuzuri"] = [r for r in refuzuri if r["misiune"] and u.get("misiune", "").startswith(r["misiune"])]
    return u


def _departament(con, u: dict, vb: dict) -> dict:
    """Decizia comună a departamentului față de traseul direct al birourilor la CIO, zi cu zi, din contribuțiile membrilor."""
    zile = {}
    for b in u["membri"]:
        for x in vb.get(b, {}).get("_bare", []):
            if x["birou_virtual_pb"] is None or x["provenienta"] != "shadow_prospectiv":
                continue
            zile.setdefault(x["ts"] // ZI, {}).setdefault(b, []).append(x["birou_virtual_pb"])
    rand = []
    for z in sorted(zile):
        d = {b: sum(v) / len(v) for b, v in zile[z].items()}
        if len(d) < len(u["membri"]):
            continue
        comun = sum(d.values()) / len(d)
        direct = sum(d.values()) / len(u["membri"])
        rand.append({"zi": z * ZI, "comun_pb": _r(comun, 4), "direct_pb": _r(direct, 4), "diferit": abs(comun - direct) > 1e-9})
    u["zile"] = rand
    u["zile_diferite"] = sum(1 for r in rand if r["diferit"])
    return u


def organizare(con) -> dict:
    if not _tabel(con, "org_unitati"):
        return {"exista": False, "versiune": VERSIUNE,
                "motiv": "registrul organizației (org_unitati) nu există încă: organizarea zilei nu a rulat (are nevoie de experimentele de influență)"}
    refuzuri = [dict(zip(("zi", "misiune", "candidat", "motiv"), r)) for r in con.execute(
        "SELECT zi, misiune, candidat, motiv FROM org_refuzuri ORDER BY zi DESC, misiune, candidat LIMIT 200")] if _tabel(con, "org_refuzuri") else []
    cols = ("unitate_id", "tip", "parinte", "misiune", "membri", "creat_la", "stare", "stare_la", "motiv", "rezultat")
    U = [dict(zip(cols, r)) for r in con.execute(f"SELECT {', '.join(cols)} FROM org_unitati ORDER BY tip DESC, creat_la DESC, unitate_id")]
    vb = {}
    for u in U:
        if u["tip"] == "birou_virtual":
            x = _unitate(con, u, refuzuri)
            vb[x["unitate_id"]] = x
    dp = [_departament(con, _unitate(con, u, refuzuri), vb) for u in U if u["tip"] == "departament"]
    birouri = list(vb.values())
    for x in birouri:
        x.pop("_bare", None)
    pe_stare = {}
    for x in birouri:
        pe_stare[x["stare"]] = pe_stare.get(x["stare"], 0) + 1
    calificate_familie = {}
    for x in birouri:
        if x["stare"] == "calificat":
            f = (x.get("misiune") or "").split(" pe ")[0]
            calificate_familie[f] = calificate_familie.get(f, 0) + 1
    nast = {"incercari": 0, "nascute_automat": 0}
    if _tabel(con, "acad_trials"):
        r = con.execute("SELECT COUNT(*), SUM(CASE WHEN generatie > 1 THEN 1 ELSE 0 END) FROM acad_trials").fetchone()
        nast = {"incercari": int(r[0] or 0), "nascute_automat": int(r[1] or 0)}
    tot = {k: sum(x["coordonare"]["toate_barele"]["toate"][k] or 0 for x in birouri) for k in ("perechi", "schimbate", "schimbate_mature")}
    out = {"exista": True, "versiune": VERSIUNE, "capital_ref_usd": CAPITAL_REF,
           "birouri_virtuale": birouri, "departamente": dp, "refuzuri": refuzuri[:30],
           "numaratori": {"ipoteze_academie": nast["incercari"], "nascute_automat": nast["nascute_automat"],
                          "birouri_virtuale": len(birouri), "birouri_virtuale_pe_stare": pe_stare, "departamente": len(dp),
                          "departamente_calificate": sum(1 for d in dp if d["stare"] == "calificat"), "refuzuri": len(refuzuri),
                          **{"decizii_" + k: v for k, v in tot.items()}},
           "conditie_departament": {"text": "≥ 2 birouri virtuale calificate ale aceleiași familii; păstrat numai dacă decizia comună bate traseul direct la CIO",
                                    "calificate_pe_familie": calificate_familie},
           "nota": ("decizie schimbată = firma CU membru față de firma de bază, pe aceeași bară și același birou-sector (inf_decizii, "
                    "coord-ctl-1, același buget); diferența e netul maturat după cost, în pb din capitalul biroului; USD la "
                    f"{CAP_TXT} USD de birou (1 pb = 1 USD), convenție de afișare; biroul virtual la o bară = "
                    "media membrilor; reluarea nu e dovadă; influența asupra ordinelor: zero")}
    out["control"] = control(con, out)
    return out


def membru(con, cheie: str, n: int = 10) -> dict:
    """Fișa unui membru al unui birou virtual (cheie = analyst_id|model)."""
    if "|" not in (cheie or ""):
        return {"exista": False, "cheie": cheie, "motiv": "cheia unui membru are forma analist|model"}
    a, m = cheie.split("|", 1)
    out = {"exista": True, "cheie": cheie, "analyst_id": a, "model": m, "capital_ref_usd": CAPITAL_REF}
    t = None
    if _tabel(con, "acad_trials"):
        cols = ("trial_id", "analyst_id", "desk", "rol", "model", "parinte", "generatie", "ipoteza", "motiv", "creat_la", "stare", "decizie", "decizie_ts")
        r = con.execute(f"SELECT {', '.join(cols)} FROM acad_trials WHERE analyst_id = ? AND model = ? ORDER BY creat_la DESC LIMIT 1", (a, m)).fetchone()
        t = dict(zip(cols, r)) if r else None
        if t and t["parinte"]:
            p = con.execute("SELECT trial_id, analyst_id, model, generatie, ipoteza FROM acad_trials WHERE trial_id = ?", (t["parinte"],)).fetchone()
            t["parinte_detalii"] = dict(zip(("trial_id", "analyst_id", "model", "generatie", "ipoteza"), p)) if p else None
    out["nastere"] = t
    out["unitati"] = [u for u, s in con.execute("SELECT unitate_id, membri FROM org_unitati")
                      if cheie in _membri(s)] if _tabel(con, "org_unitati") else []
    P = _perechi(con, [cheie])
    out["efect"] = _sumar(P)
    out["control_text"] = "firma fără el: aceeași bară, același birou, același buget, coord-ctl-1 (decizia de bază din inf_decizii)"
    out["decizii"] = sorted(P, key=lambda p: (p["ts"], p["desk"]), reverse=True)[:int(n)]
    M = [p for p in P if p["schimbare"] and p["matur"]]
    out["contraexemplu"] = min(M, key=lambda p: (p["dif_pb"], -p["ts"])) if M else None
    ex = None
    if _tabel(con, "inf_examen"):
        cols = ("zi", "zile", "dif_pb_zi", "ci_jos", "ci_sus", "p", "p_holm", "duplicat", "criteriu_picat", "urmatoarea_proba", "pondere")
        r = con.execute(f"SELECT {', '.join(cols)} FROM inf_examen WHERE analyst_id = ? AND model = ? ORDER BY zi DESC LIMIT 1", (a, m)).fetchone()
        ex = dict(zip(cols, r)) if r else None
    out["examen"] = ex
    return out


def control(con, A: dict) -> dict:
    """DB = API: numărătorile renumărate cu SQL pe alt drum (fără parsarea pozițiilor, unde se poate)."""
    v = []

    def chk(nume, db, api):
        v.append({"verificare": nume, "db": db, "api": api, "ok": db == api})
    chk("birouri virtuale", con.execute("SELECT COUNT(*) FROM org_unitati WHERE tip = 'birou_virtual'").fetchone()[0], A["numaratori"]["birouri_virtuale"])
    chk("departamente", con.execute("SELECT COUNT(*) FROM org_unitati WHERE tip = 'departament'").fetchone()[0], A["numaratori"]["departamente"])
    if _tabel(con, "org_istoric"):
        chk("rânduri de istoric ale birourilor virtuale", con.execute(
            "SELECT COUNT(*) FROM org_istoric i JOIN org_unitati u ON u.unitate_id = i.unitate_id WHERE u.tip = 'birou_virtual'").fetchone()[0],
            sum(len(x["istoric"]) for x in A["birouri_virtuale"]))
    if _tabel(con, "org_refuzuri"):
        chk("refuzuri (duplicat / necomplementar)", con.execute("SELECT COUNT(*) FROM org_refuzuri").fetchone()[0], A["numaratori"]["refuzuri"])
    perechi = mature = dif = 0
    if _tabel(con, "inf_decizii"):
        for x in A["birouri_virtuale"]:
            for mbr in x["membri"]:
                a, _, m = mbr.partition("|")
                r = con.execute("SELECT COUNT(*), SUM(CASE WHEN c.stare = 'complete' AND b.stare = 'complete' AND c.net_pb IS NOT NULL AND b.net_pb IS NOT NULL "
                                "THEN 1 ELSE 0 END), SUM(CASE WHEN c.stare = 'complete' AND b.stare = 'complete' THEN c.net_pb - b.net_pb ELSE 0 END) "
                                "FROM inf_decizii c, inf_decizii b WHERE c.varianta = 'cu' AND c.analyst_id = ? AND c.model = ? AND b.varianta = 'baza' "
                                "AND b.ts = c.ts AND b.desk = c.desk", (a, m)).fetchone()
                perechi += int(r[0] or 0)
                mature += int(r[1] or 0)
                dif += float(r[2] or 0.0)
    api_per = sum(x["coordonare"]["toate_barele"]["toate"]["perechi"] for x in A["birouri_virtuale"])
    chk("perechi cu / bază ale membrilor", perechi, api_per)
    api_mat = sum(x["coordonare"]["toate_barele"]["toate"]["schimbate_mature"] for x in A["birouri_virtuale"])
    api_dif = sum(x["coordonare"]["toate_barele"]["toate"]["dif_pb"] or 0.0 for x in A["birouri_virtuale"])
    v.append({"verificare": "diferența maturată, pb (toate perechile = numai cele schimbate; toleranță 0,01)", "db": round(dif, 2),
              "api": round(api_dif, 2), "ok": abs(dif - api_dif) <= 0.01})
    nesch = sum(x["coordonare"]["toate_barele"]["toate"]["neschimbate_cu_diferenta"] for x in A["birouri_virtuale"])
    chk("decizii neschimbate cu diferență ≠ 0 (trebuie 0)", 0, nesch)
    chk("perechi mature ≥ schimbate mature", True, mature >= api_mat)
    return {"verificari": v, "ok": sum(x["ok"] for x in v), "total": len(v)}


# ------------------------------------------------------------------------------------------------ intrările din web.py
def organizare_db(db) -> dict:
    con = _ro(db)
    try:
        return organizare(con)
    finally:
        con.close()


def membru_db(db, cheie: str) -> dict:
    con = _ro(db)
    try:
        return membru(con, cheie)
    finally:
        con.close()
