"""[RADAR] M6 partea a doua (mandatul 08 §5): arborele generațiilor în pagina companiei, numai citire.

Din registrul generației (`company/generatia.py`: gen_candidati, gen_locuri, gen_emisii, gen_rezultate, gen_puls):
- arborele: reperele (rădăcinile) și candidații, fiecare sub părintele lui, cu generația, starea și locul;
- locurile de calcul: câte acordă planificatorul unic (generatia.REGULI["locuri"]), câte sunt ocupate și de cine, câte
  libere, cel mult câți descendenți pe părinte;
- ipotezele în așteptare: propuse, în coadă, indisponibile, suspendate (cu motivul);
- numărătorile cerute separat de 08 §2: ipoteze (semnături distincte), agenți unici, procese active, birouri, departamente;
- contribuția la rezultat, pe fiecare agent: propunerile mature × 1.000 USD fiecare, după cost, față de control
  (abținerea = CASH = 0 USD) și varianta „întârziat o bară”; separat reluare / prospectiv. Agenții fără ordine (activitate,
  știre nouă) au efect pe portofoliu 0 USD (umbră); pentru ei contează Brier față de reper. Rezultatele cohortelor
  suprapuse NU se adună.
La clic pe un agent (`agent`): motivul nașterii, părintele, predicțiile datate, un contraexemplu, efectul în USD față de
control și următorul examen (criteriul cere ≥ 10 zile prospective).
Controlul DB = API: numărătorile renumărate cu SQL pe alt drum. Influența asupra ordinelor: zero."""
import json
import sqlite3
from pathlib import Path

H = 3_600_000
ZI = 24 * H
USD_PROPUNERE = 1000.0
ZILE_EXAMEN = 10                       # criteriile de respingere din gen-1: „pe ≥ 10 zile prospective”
H_PRINCIPAL = 3
ASTEPTARE = ("propus", "in_coada", "în_coadă", "indisponibil", "suspendat")
NUME = {"G1-ACT": "Activitate", "G1-DIR": "Direcție", "G1-STI": "Știre nouă", "G1-EXE": "Execuție", "G1-STI-QWEN": "Știre nouă cu Qwen"}
FARA_ORDINE = {"activitate", "stire_noua"}


def _ro(db):
    p = Path(db)
    if not p.exists():
        raise FileNotFoundError(f"baza nu există: {p}")
    return sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True, timeout=10)


def _tabel(con, nume) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nume,)).fetchone() is not None


def _r(x, d=2):
    return None if x is None else round(float(x), d)


def _reguli():
    try:
        from .company import generatia
        return {"locuri": int(generatia.REGULI["locuri"]), "max_descendenti": int(generatia.REGULI["max_descendenti"]),
                "orizont_principal": int(generatia.REGULI["orizont_principal"]), "versiune": generatia.VERSIUNE}
    except Exception:                                            # noqa: BLE001
        return {"locuri": 4, "max_descendenti": 2, "orizont_principal": H_PRINCIPAL, "versiune": "?"}


def _contributie(con, cid: str, h: int) -> dict:
    """Propunerile mature × 1.000 USD după cost (control = abținere = 0 USD), separat pe proveniență; Brier pe h față de reper."""
    out = {}
    for prov in ("replay", "shadow_prospectiv"):
        r = con.execute(
            "SELECT COUNT(*), SUM(r.net_pb IS NOT NULL), SUM(r.net_pb), SUM(r.net_intarziat_pb), SUM(r.net_intarziat_pb IS NOT NULL) "
            "FROM gen_emisii g LEFT JOIN gen_rezultate r ON r.cand_id = g.cand_id AND r.cheie = g.cheie AND r.symbol = g.symbol AND r.h = g.h "
            "WHERE g.cand_id = ? AND g.h > 0 AND g.provenienta = ? AND (g.actiune LIKE 'propune%' OR g.actiune = 'executa')", (cid, prov)).fetchone()
        b = con.execute(
            "SELECT COUNT(*), SUM((g.p - r.y) * (g.p - r.y)), SUM(CASE WHEN g.ref_r2 IS NOT NULL THEN (g.ref_r2 - r.y) * (g.ref_r2 - r.y) END), "
            "SUM(g.ref_r2 IS NOT NULL) FROM gen_emisii g JOIN gen_rezultate r ON r.cand_id = g.cand_id AND r.cheie = g.cheie AND r.symbol = g.symbol "
            "AND r.h = g.h WHERE g.cand_id = ? AND g.h = ? AND g.provenienta = ? AND r.y IS NOT NULL AND g.p IS NOT NULL", (cid, int(h), prov)).fetchone()
        out[prov] = {"propuneri": int(r[0] or 0), "mature": int(r[1] or 0),
                     "usd": _r((r[2] or 0.0) * USD_PROPUNERE / 1e4, 2), "control_usd": 0.0,
                     "intarziat_usd": _r((r[3] or 0.0) * USD_PROPUNERE / 1e4, 2) if r[4] else None,
                     "brier_n": int(b[0] or 0), "brier": _r(b[1] / b[0], 4) if b[0] else None,
                     "brier_reper": _r(b[2] / b[3], 4) if b[0] and b[3] == b[0] else None}
    return out


def arbore(con) -> dict:
    R = _reguli()
    if not _tabel(con, "gen_candidati"):
        return {"exista": False, "reguli": R, "motiv": "registrul generației (gen_candidati) nu există încă: generația nu a făcut primul pas"}
    cand = con.execute("SELECT c.cand_id, c.familie, c.parinte, c.generatie, c.ipoteza, c.semnatura, c.stare, c.cohorta, c.criteriu_respingere, "
                       "c.creat_la, c.stare_la, c.motiv, l.loc, l.acordat_la FROM gen_candidati c LEFT JOIN gen_locuri l ON l.cand_id = c.cand_id "
                       "ORDER BY c.generatie, c.creat_la, c.cand_id").fetchall()
    ids = {c[0] for c in cand}
    em = {k: (n, p, m) for k, n, p, m in con.execute(
        "SELECT g.cand_id, COUNT(*), SUM(g.provenienta = 'shadow_prospectiv'), SUM(r.cand_id IS NOT NULL) FROM gen_emisii g "
        "LEFT JOIN gen_rezultate r ON r.cand_id = g.cand_id AND r.cheie = g.cheie AND r.symbol = g.symbol AND r.h = g.h "
        "WHERE g.h > 0 GROUP BY g.cand_id")} if _tabel(con, "gen_emisii") else {}
    zile = {k: z for k, z in con.execute("SELECT cand_id, COUNT(DISTINCT ts_bara / ?) FROM gen_emisii WHERE h > 0 AND provenienta = 'shadow_prospectiv' "
                                         "GROUP BY cand_id", (ZI,))} if _tabel(con, "gen_emisii") else {}
    noduri = []
    radacini = []
    for c in cand:
        if c[2] not in ids and c[2] not in radacini:
            radacini.append(c[2])
    for r in radacini:
        noduri.append({"id": r, "tip": "reper", "parinte": None, "nivel": 0})
    nivel = {r: 0 for r in radacini}
    for _ in range(len(cand) + 1):                       # părinții candidați apar înaintea copiilor
        for c in cand:
            if c[0] not in nivel and c[2] in nivel:
                nivel[c[0]] = nivel[c[2]] + 1
    for c in cand:
        n, p, m = em.get(c[0], (0, 0, 0))
        nod = {"id": c[0], "nume": NUME.get(c[0], c[0]), "tip": "agent", "familie": c[1], "parinte": c[2], "generatie": int(c[3] or 0),
               "stare": c[6], "loc": c[12], "loc_acordat_la": c[13], "creat_la": c[9], "stare_la": c[10], "motiv": c[11],
               "semnatura": c[5], "cohorta": c[7], "nivel": nivel.get(c[0], 1), "emisii": int(n or 0), "prospective": int(p or 0),
               "mature": int(m or 0), "zile_prospective": int(zile.get(c[0], 0)), "fara_ordine": c[1] in FARA_ORDINE}
        if _tabel(con, "gen_emisii"):
            nod["contributie"] = _contributie(con, c[0], R["orizont_principal"])
        noduri.append(nod)
    # ordinea de afișare: fiecare copil imediat sub părintele lui (parcurgere în adâncime)
    copii = {}
    for x in noduri:
        copii.setdefault(x["parinte"], []).append(x)
    ordine = []

    def _dfs(pid):
        for x in copii.get(pid, []):
            ordine.append(x)
            _dfs(x["id"])
    _dfs(None)
    for x in noduri:                                   # orice nod rămas (ciclu în date) nu se pierde
        if x not in ordine:
            ordine.append(x)
    loc = con.execute("SELECT loc, cand_id, acordat_la FROM gen_locuri ORDER BY loc").fetchall() if _tabel(con, "gen_locuri") else []
    asteapta = [{"id": c[0], "nume": NUME.get(c[0], c[0]), "stare": c[6], "parinte": c[2], "motiv": c[11], "ipoteza": c[4]}
                for c in cand if (c[6] or "") in ASTEPTARE]
    birouri = 0
    if _tabel(con, "comp_instrumente"):
        birouri = con.execute("SELECT COUNT(DISTINCT desk) FROM comp_instrumente").fetchone()[0] or 0
    puls = {}
    if _tabel(con, "gen_puls"):
        r = con.execute("SELECT valoare FROM gen_puls WHERE cheie = 'puls'").fetchone()
        try:
            puls = json.loads(r[0]) if r else {}
        except ValueError:
            puls = {}
    activi = [c[0] for c in cand if c[6] == "activ_umbra"]
    vb = dp = 0                                          # 08 §2: din registrul organizației (organizare-1), nu scrise fix
    if _tabel(con, "org_unitati"):
        vb, dp = con.execute("SELECT SUM(tip = 'birou_virtual'), SUM(tip = 'departament') FROM org_unitati").fetchone()
        vb, dp = int(vb or 0), int(dp or 0)
    out = {"exista": True, "reguli": R, "noduri": ordine,
           "locuri": {"total": R["locuri"], "ocupate": len(loc), "libere": max(R["locuri"] - len(loc), 0), "max_descendenti": R["max_descendenti"],
                      "lista": [{"loc": int(a), "cand_id": b, "acordat_la": c} for a, b, c in loc]},
           "in_asteptare": asteapta,
           "numaratori": {"ipoteze": len({c[5] for c in cand}), "agenti_unici": len(cand), "activi_umbra": len(activi),
                          "procese_active": 1 if puls.get("ultimul_pas") else 0, "birouri": int(birouri), "birouri_virtuale": vb, "departamente": dp,
                          "generatii": len({int(c[3] or 0) for c in cand})},
           "ultimul_pas": puls.get("ultimul_pas"),
           "nota": ("un agent = o politică versionată evaluată în lotul comun (pasul periodic al generației, un singur proces); "
                    "contribuția = propunerile mature × 1.000 USD după cost față de control (abținere = 0 USD); cohortele suprapuse nu se adună; "
                    "influența asupra ordinelor: zero (umbră)")}
    out["control"] = control(con, out)
    return out


def agent(con, cand_id: str, n: int = 8) -> dict:
    """Fișa unui agent: motivul nașterii, părintele, predicțiile datate, un contraexemplu, efectul în USD față de
    control și următorul examen."""
    R = _reguli()
    h = R["orizont_principal"]
    if not _tabel(con, "gen_candidati"):
        return {"exista": False, "motiv": "registrul generației nu există încă"}
    c = con.execute("SELECT cand_id, familie, parinte, generatie, ipoteza, versiune_date, versiune_model, semnatura, resurse, stare, cohorta, "
                    "criteriu_respingere, seed, creat_la, stare_la, motiv FROM gen_candidati WHERE cand_id = ?", (cand_id,)).fetchone()
    if not c:
        return {"exista": False, "cand_id": cand_id, "motiv": "agent necunoscut în gen_candidati"}
    loc = con.execute("SELECT loc, acordat_la FROM gen_locuri WHERE cand_id = ?", (cand_id,)).fetchone() if _tabel(con, "gen_locuri") else None
    copii = [r[0] for r in con.execute("SELECT cand_id FROM gen_candidati WHERE parinte = ? ORDER BY creat_la, cand_id", (cand_id,))]
    out = {"exista": True, "cand_id": c[0], "nume": NUME.get(c[0], c[0]), "familie": c[1], "parinte": c[2], "generatie": c[3],
           "nastere": {"ipoteza": c[4], "date": c[5], "model": c[6], "semnatura": c[7], "resurse": c[8], "cohorta": c[10],
                       "criteriu_respingere": c[11], "seed": c[12], "creat_la": c[13]},
           "stare": c[9], "stare_la": c[14], "motiv": c[15], "loc": None if not loc else {"loc": loc[0], "acordat_la": loc[1]},
           "copii": copii, "orizont_principal": h}
    if not _tabel(con, "gen_emisii"):
        out.update({"predictii": [], "contraexemplu": None})
        return out
    sel = ("SELECT g.cheie, g.symbol, g.h, g.p, g.ref_r2, g.ref_flux, g.actiune, g.sens, g.emis_la, g.ts_bara, g.provenienta, "
           "r.y, r.clasa, r.r_pb, r.net_pb, r.matur_la FROM gen_emisii g LEFT JOIN gen_rezultate r ON r.cand_id = g.cand_id "
           "AND r.cheie = g.cheie AND r.symbol = g.symbol AND r.h = g.h WHERE g.cand_id = ? AND g.h = ? AND g.p IS NOT NULL ")

    def rand(x):
        return {"cheie": x[0], "symbol": x[1], "h": int(x[2]), "p": _r(x[3], 4), "reper": _r(x[4] if x[4] is not None else x[5], 4),
                "actiune": x[6], "sens": int(x[7] or 0), "emis_la": int(x[8]), "ts_bara": int(x[9]), "provenienta": x[10],
                "matur": x[12] is not None, "y": None if x[11] is None else int(x[11]), "clasa": x[12],
                "r_pb": _r(x[13], 1), "net_pb": _r(x[14], 1), "matur_la": x[15]}
    out["predictii"] = [rand(x) for x in con.execute(sel + "ORDER BY g.emis_la DESC, g.ts_bara DESC, g.cheie, g.symbol LIMIT ?", (cand_id, h, int(n)))]
    # contraexemplul: pentru agenții cu propuneri, propunerea maturată cu cel mai prost net; altfel rândul matur cu eroarea
    # pătratică maximă (prognoză sigură pe mișcare, fără mișcare — sau invers); la egalitate, cel mai recent
    x = con.execute(sel + "AND (g.actiune LIKE 'propune%' OR g.actiune = 'executa') AND r.net_pb IS NOT NULL "
                    "ORDER BY r.net_pb ASC, g.emis_la DESC LIMIT 1", (cand_id, h)).fetchone()
    regula = "propunerea maturată cu cel mai prost net după cost"
    if x is None:
        x = con.execute(sel + "AND r.y IS NOT NULL ORDER BY (g.p - r.y) * (g.p - r.y) DESC, g.emis_la DESC LIMIT 1", (cand_id, h)).fetchone()
        regula = "rândul matur cu eroarea maximă (prognoza cea mai departe de ce s-a întâmplat)"
    out["contraexemplu"] = None if x is None else {**rand(x), "regula": regula}
    ctr = _contributie(con, cand_id, h)
    out["efect"] = {**ctr, "control": "abținere (CASH) pe aceleași oportunități = 0 USD", "usd_pe_propunere": USD_PROPUNERE,
                    "fara_ordine": c[1] in FARA_ORDINE,
                    "nota": ("agent fără ordine: efectul pe portofoliu e 0 USD (umbră); valoarea lui se judecă prin Brier față de reper"
                             if c[1] in FARA_ORDINE else "propunerile mature × 1.000 USD după cost, comparate cu abținerea; umbră, fără ordine reale")}
    z = con.execute("SELECT COUNT(DISTINCT ts_bara / ?), MIN(ts_bara) FROM gen_emisii WHERE cand_id = ? AND h > 0 AND provenienta = 'shadow_prospectiv'",
                    (ZI, cand_id)).fetchone()
    zp, prima = int(z[0] or 0), z[1]
    out["examen"] = {"zile_prospective": zp, "zile_cerute": ZILE_EXAMEN, "lipsesc": max(ZILE_EXAMEN - zp, 0),
                     "cel_mai_devreme": (int(prima) // ZI + ZILE_EXAMEN) * ZI if prima is not None else None,
                     "criteriu": c[11],
                     "text": ("examenul se poate face acum (≥ 10 zile prospective)" if zp >= ZILE_EXAMEN else
                              (f"lipsesc {ZILE_EXAMEN - zp} zile prospective" if prima is not None else "nicio emitere prospectivă încă"))}
    if c[9] == "indisponibil":
        out["examen"]["text"] = "nu intră la examen cât timp e indisponibil: " + (c[15] or "")
    return out


def control(con, A: dict) -> dict:
    """DB = API: numărătorile arborelui renumărate cu SQL pe alt drum."""
    v = []

    def chk(nume, db, api):
        v.append({"verificare": nume, "db": db, "api": api, "ok": db == api})
    agenti = [x for x in A["noduri"] if x["tip"] == "agent"]
    chk("agenți în registru", con.execute("SELECT COUNT(*) FROM gen_candidati").fetchone()[0], len(agenti))
    chk("ipoteze distincte (semnături)", con.execute("SELECT COUNT(DISTINCT semnatura) FROM gen_candidati").fetchone()[0], A["numaratori"]["ipoteze"])
    chk("locuri ocupate", con.execute("SELECT COUNT(*) FROM gen_locuri").fetchone()[0] if _tabel(con, "gen_locuri") else 0, A["locuri"]["ocupate"])
    chk("activi în umbră", con.execute("SELECT COUNT(*) FROM gen_candidati WHERE stare = 'activ_umbra'").fetchone()[0], A["numaratori"]["activi_umbra"])
    q = ",".join("?" * len(ASTEPTARE))
    chk("ipoteze în așteptare", con.execute(f"SELECT COUNT(*) FROM gen_candidati WHERE stare IN ({q})", ASTEPTARE).fetchone()[0], len(A["in_asteptare"]))
    if _tabel(con, "gen_emisii"):
        chk("emisii (h > 0), toți agenții", con.execute("SELECT COUNT(*) FROM gen_emisii WHERE h > 0").fetchone()[0], sum(x["emisii"] for x in agenti))
        chk("emisii mature, toți agenții", con.execute("SELECT COUNT(*) FROM gen_rezultate WHERE h > 0").fetchone()[0], sum(x["mature"] for x in agenti))
        chk("propuneri, toți agenții", con.execute("SELECT COUNT(*) FROM gen_emisii WHERE h > 0 AND (actiune LIKE 'propune%' OR actiune = 'executa')").fetchone()[0],
            sum(x["contributie"][p]["propuneri"] for x in agenti for p in ("replay", "shadow_prospectiv")))
    if _tabel(con, "org_unitati"):
        chk("birouri virtuale (org_unitati)", con.execute("SELECT COUNT(*) FROM org_unitati WHERE tip = 'birou_virtual'").fetchone()[0],
            A["numaratori"]["birouri_virtuale"])
        chk("departamente (org_unitati)", con.execute("SELECT COUNT(*) FROM org_unitati WHERE tip = 'departament'").fetchone()[0],
            A["numaratori"]["departamente"])
    chk("părinți existenți (fiecare agent are rădăcina în arbore)", len(agenti),
        sum(1 for x in agenti if any(y["id"] == x["parinte"] for y in A["noduri"])))
    return {"verificari": v, "ok": sum(x["ok"] for x in v), "total": len(v)}


# ------------------------------------------------------------------------------------------------ intrările din web.py
def arbore_db(db) -> dict:
    con = _ro(db)
    try:
        return arbore(con)
    finally:
        con.close()


def agent_db(db, cand_id: str) -> dict:
    con = _ro(db)
    try:
        return agent(con, cand_id)
    finally:
        con.close()
