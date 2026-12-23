"""[Mandat 30 h · H07–H10] Fișa unei decizii și relațiile observate din companie. Numai SELECT, pe o conexiune read-only.

Trei surse, ținute separat (nu se adună între ele):
  birou  — decizia orară a unui birou (acad_decizii): zece roluri → coordonator → CIO → CRO → scor virtual
  firma  — politica firmei virtuale (pol_decizii, versiunea principală)
  motor  — contul de simulare al motorului (m19_decizii → m15_intentii → m43_legatura → trades)

Reguli: orice cifră poartă ID-ul rândului din care vine; ce nu e scris în bază apare „lipsă”; un refuz fără rezultat observabil are
„efect necunoscut”; cu `la` (momentul citirii) mai vechi decât rezultatul, rezultatul NU apare — nici măcar că ar exista."""
from __future__ import annotations

import json
import time
import unicodedata

from . import registry
from .academy import H, ROLURI
from .academy_read import _j, _ro

HC = 6                                        # orizontul principal al birourilor (ore)
MATUR_MS = (HC + 1) * H
CTL = "coord-ctl-1"
SURSE = {"birou": "Birou (umbră)", "firma": "Firma virtuală", "motor": "Contul de simulare"}
NECUNOSCUT = "efect necunoscut"
MAX_CITITE = 20_000                           # plafonul de rânduri citite la o cerere; dacă e atins, răspunsul o spune


def fold(x) -> str:
    """Text fără diacritice și cu litere mici: „Știri” se găsește cu „stiri”."""
    return "".join(c for c in unicodedata.normalize("NFD", str(x or "")) if unicodedata.category(c) != "Mn").lower()


def _are(con, *t) -> bool:
    return con.execute(f"SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name IN ({','.join('?' * len(t))})", t).fetchone()[0] == len(t)


def _sens(s) -> str:
    return "LONG" if (s or 0) > 0 else "SHORT" if (s or 0) < 0 else "—"


def _scurt(s) -> str:
    return str(s or "—").split("/")[0].split(":")[0]


def _r(x, n=2):
    return None if x is None else round(float(x), n)


def _motiv_birou(motive, refuzat, cro) -> str:
    t = fold(" ".join(motive or []))
    if "cro a blocat" in t or cro == "veto":
        return "veto CRO"
    if "specialistul de sens" in t and "cash" in t:
        return "specialistul de sens sub prag"
    if "net asteptat" in t:
        return "net așteptat ≤ 0"
    if "niciun instrument" in t:
        return "voturi insuficiente"
    return "alt motiv" if t else "motiv neînregistrat"


# ---- listele -----------------------------------------------------------------------------------------------------------------------------
def _lista_birou(con, de, pana, acum, birou, versiune):
    if not _are(con, "acad_decizii"):
        return [], False
    q, p = "SELECT * FROM acad_decizii WHERE ts >= ? AND ts <= ? AND desk != '-' AND emis_la <= ?", [de, pana, acum]
    if birou:
        q += " AND desk = ?"; p.append(birou)
    if versiune:
        q += " AND model = ?"; p.append(versiune)
    out = []
    rows = con.execute(q + " ORDER BY ts DESC, desk, model LIMIT ?", (*p, MAX_CITITE)).fetchall()
    for r in rows:
        poz, ref, mot = _j(r["pozitii"]) or [], _j(r["refuzat"]) or [], _j(r["motive"]) or []
        ap = [x for x in poz if (x.get("w_cro") or 0) > 0]
        cap = (ap or poz or ref or [{}])[0]
        matur = r["stare"] == "complete" and (r["actualizat_la"] or 0) <= acum
        intr = bool(ap)
        out.append({"id": f"birou~{r['ts']}~{r['desk']}~{r['model']}", "sursa": "birou", "ts": r["ts"], "emis_la": r["emis_la"], "birou": r["desk"],
                    "birou_nume": registry.BIROURI.get(r["desk"]), "instrument": _scurt(cap.get("symbol")), "sens": _sens(cap.get("sens")),
                    "tip": "intrare" if intr else "refuz", "versiune": r["model"], "motiv": "aprobat" if intr else _motiv_birou(mot, ref, r["cro"]),
                    "maturitate": "matur" if matur else "în așteptare",
                    "rezultat": _r(r["net_pb"] if intr else (r["contrafactual_pb"] if ref else None)) if matur else None, "unitate": "pb",
                    "efect": None if not matur else ("rezultat" if intr else "ce ar fi făcut candidatul refuzat" if ref else NECUNOSCUT)})
    return out, len(rows) >= MAX_CITITE


def _campion(con) -> str:
    r = con.execute("SELECT pol_id FROM pol_versiuni WHERE rol = 'campion' ORDER BY promovat_la DESC LIMIT 1").fetchone() if _are(con, "pol_versiuni") else None
    return r[0] if r else "pol-0"


def _lista_firma(con, de, pana, acum, birou, versiune):
    if not _are(con, "pol_decizii", "pol_rezultate"):
        return [], False
    pol = versiune or _campion(con)
    rows = con.execute("SELECT d.*, r.net_pb, r.net_usd, r.scris_la FROM pol_decizii d LEFT JOIN pol_rezultate r ON r.pol_id = d.pol_id AND r.cheie = d.cheie "
                       "AND r.symbol = d.symbol AND r.h = d.h WHERE d.pol_id = ? AND d.ts_bara >= ? AND d.ts_bara <= ? AND d.emis_la <= ? "
                       "ORDER BY d.ts_bara DESC LIMIT ?", (pol, de, pana, acum, MAX_CITITE)).fetchall()
    out = []
    for r in rows:
        b = registry.birou(r["symbol"])
        if birou and b != birou:
            continue
        intr = r["tinta"] not in (None, "CASH") and not r["veto"]
        matur = r["scris_la"] is not None and r["scris_la"] <= acum
        fara = matur and intr and r["net_pb"] is None
        out.append({"id": f"firma~{r['pol_id']}~{r['cheie']}~{r['symbol']}~{r['h']}", "sursa": "firma", "ts": r["ts_bara"], "emis_la": r["emis_la"], "birou": b,
                    "birou_nume": registry.BIROURI.get(b), "instrument": _scurt(r["symbol"]), "sens": r["tinta"] if r["tinta"] in ("LONG", "SHORT") else "—",
                    "tip": "intrare" if intr else "refuz", "versiune": r["pol_id"],
                    "motiv": "aprobat" if intr else ("veto CRO" if r["veto"] else "avantaj estimat sub cost"), "maturitate": "matur" if matur else "în așteptare",
                    "rezultat": _r(r["net_pb"]) if matur and intr else None, "unitate": "pb", "efect": None if not matur else "fără net înregistrat" if fara else "rezultat" if intr else NECUNOSCUT})
    return out, len(rows) >= MAX_CITITE


_M = ("SELECT m.*, i.cheie AS i_cheie, i.ts AS i_ts, i.stare AS i_stare, i.trade_id AS i_trade, i.tip AS i_tip, i.risc_usd, t.exit_ts, t.pnl, t.entry_ts, t.reason "
      "FROM m19_decizii m LEFT JOIN m15_intentii i ON i.cheie = m.simbol || ':' || m.bara_ts || ':' || m.sens AND i.ts >= m.ts "
      "LEFT JOIN trades t ON t.id = i.trade_id ")


def _motor_rand(r, acum):
    b = registry.birou(r["simbol"])
    intr = r["i_trade"] is not None and (r["i_ts"] or 0) <= acum
    matur = intr and r["exit_ts"] is not None and r["exit_ts"] <= acum
    e = r["e_long_pb"] if (r["sens"] or 0) > 0 else r["e_short_pb"]
    mot = r["i_tip"] or "deschis" if intr else "estimare indisponibilă" if e is None else "estimare netă ≤ 0" if e <= 0 else "neales de portofoliu"
    return {"id": f"motor~{r['simbol']}~{r['bara_ts']}~{r['ts']}", "sursa": "motor", "ts": r["bara_ts"], "emis_la": r["ts"], "birou": b, "birou_nume": registry.BIROURI.get(b),
            "instrument": _scurt(r["simbol"]), "sens": _sens(r["sens"]), "tip": "intrare" if intr else "refuz", "versiune": r["versiune"], "motiv": mot,
            "maturitate": "matur" if matur else "în așteptare" if intr else "fără rezultat urmărit", "rezultat": _r(r["pnl"]) if matur else None, "unitate": "USD virtuali",
            "efect": "rezultat" if matur else None if intr else NECUNOSCUT, "estimare_pb": _r(e)}


def _lista_motor(con, de, pana, acum, birou, versiune):
    if not _are(con, "m19_decizii", "m15_intentii", "trades"):
        return [], False
    q, p = _M + "WHERE m.bara_ts >= ? AND m.bara_ts <= ? AND m.ts <= ?", [de, pana, acum]
    if versiune:
        q += " AND m.versiune = ?"; p.append(versiune)
    rows = con.execute(q + " ORDER BY m.bara_ts DESC, m.ts DESC, m.simbol LIMIT ?", (*p, MAX_CITITE)).fetchall()
    pe = {}
    for r in rows:                             # o singură decizie pe bară și instrument: ultima estimare dinaintea intenției, altfel ultima
        k = (r["simbol"], r["bara_ts"])
        if k not in pe or (pe[k]["tip"] == "refuz" and r["i_trade"] is not None):
            pe[k] = _motor_rand(r, acum)
    return [x for x in pe.values() if not birou or x["birou"] == birou], len(rows) >= MAX_CITITE


def lista(db, sursa="birou", ore=24, birou=None, sens=None, versiune=None, tip=None, maturitate=None, motiv=None, instrument=None, q=None, pagina=0, pe_pagina=50,
          acum_ms=None) -> dict:
    """Deciziile unei surse, cu filtre combinate. Toate totalurile vin din aceeași fotografie a bazei (o singură tranzacție de citire)."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    if sursa not in SURSE:
        return {"as_of": acum, "eroare": "sursă necunoscută", "randuri": []}
    ore = max(1, min(int(ore), 24 * 14)); pe_pagina = max(1, min(int(pe_pagina), 200)); pagina = max(0, int(pagina))
    con = _ro(db)
    try:
        con.execute("BEGIN")
        f = {"birou": _lista_birou, "firma": _lista_firma, "motor": _lista_motor}[sursa]
        R, plafon = f(con, acum - ore * H, acum, acum, birou or None, versiune or None)
        optiuni = {k: sorted({x[k] for x in R if x.get(k)}) for k in ("birou", "versiune", "motiv", "maturitate", "sens")}
        cauta = fold(q).split()
        ales = [x for x in R if (not sens or x["sens"] == sens) and (not tip or x["tip"] == tip) and (not maturitate or x["maturitate"] == maturitate)
                and (not motiv or x["motiv"] == motiv) and (not instrument or x["instrument"].lower() == str(instrument).lower())]
        if cauta:
            ales = [x for x in ales if all(c in fold(" ".join(str(x.get(k) or "") for k in ("instrument", "birou", "birou_nume", "sens", "tip", "motiv", "versiune"))) for c in cauta)]
        ales.sort(key=lambda x: (-(x["ts"] or 0), x["tip"] != "intrare", x["birou"] or "", x["instrument"]))
        ult = max((x["ts"] for x in R), default=None)
        return {"as_of": acum, "sursa": sursa, "sursa_nume": SURSE[sursa], "ore": ore, "total": len(ales), "total_nefiltrat": len(R), "plafon_atins": plafon,
                "intrari": sum(x["tip"] == "intrare" for x in ales), "refuzuri": sum(x["tip"] == "refuz" for x in ales), "mature": sum(x["maturitate"] == "matur" for x in ales),
                "ultima_decizie": ult, "pagina": pagina, "pe_pagina": pe_pagina, "optiuni": optiuni, "randuri": ales[pagina * pe_pagina:(pagina + 1) * pe_pagina]}
    finally:
        con.close()


# ---- fișa --------------------------------------------------------------------------------------------------------------------------------
def _veriga(nume, id_=None, la=None, detaliu=None, lipsa=None, asteapta=False):
    return {"veriga": nume, "stare": "prezentă" if id_ else "în așteptare" if asteapta else "lipsă", "id": id_, "la": la, "detaliu": detaliu if id_ else lipsa}


def _fisa_birou(con, parti, acum):
    ts, desk, model = int(parti[0]), parti[1], parti[2]
    r = con.execute("SELECT * FROM acad_decizii WHERE ts = ? AND desk = ? AND model = ? AND h = ?", (ts, desk, model, HC)).fetchone()
    if r is None:
        return None
    baza = f"{ts}:{desk}:{model}"
    poz, ref, mot, sur = _j(r["pozitii"]) or [], _j(r["refuzat"]) or [], _j(r["motive"]) or [], _j(r["surse"]) or {}
    ap = [x for x in poz if (x.get("w_cro") or 0) > 0]
    c = (ap or poz or ref or [{}])[0]
    sy, se = c.get("symbol"), int(c.get("sens") or 0)
    fol = sur.get("folosite") or {}
    F = {}
    for x in con.execute("SELECT analyst_id, model, rol, symbol, sens, tip, valoare, scris_la FROM acad_prognoze WHERE ts = ? AND desk = ? AND h = ? AND symbol IN (?, '-', '*')",
                         (ts, desk, HC, sy or "-")):
        if fol.get(x["rol"]) == x["model"] and (x["symbol"] == sy or x["symbol"] in ("-", "*")):
            F.setdefault(x["rol"], []).append(x)
    stiut, pro, contra, cand = [], [], [], [f.get("scris_la") for v in F.values() for f in map(dict, v) if f.get("scris_la")]
    for rol, mdl in sorted(fol.items()):
        nume, tipr = ROLURI[rol][0], ROLURI[rol][1]
        v = (sur.get("voturi") or {}).get(rol, {}).get(sy) if sy else None
        id_ = f"acad_prognoze {ts}:{desk}-{rol}:{mdl}"
        x = F.get(rol, [])
        val = next((f["valoare"] for f in x if f["symbol"] == sy), None)
        text = {"selectie": (f"votează {_sens(v)}" if v else "nu votează acest instrument"),
                "cost": f"{_r(val, 1)} pb" if val is not None else "fără valoare", "regim": f"probabilitate de stres {_r((sur.get('pstres') or 0) * 100, 0):.0f}%" if sur.get("pstres") is not None else "fără valoare",
                "prob": f"{_r(val * 100, 0):.0f}% șansă de net pozitiv" if val is not None and tipr == "prob" else "fără estimare pentru acest instrument"}[tipr]
        stiut.append({"rol": rol, "nume": nume, "analist": f"{desk}-{rol}", "versiune": mdl, "martor": mdl in ("ctl", "ctl-prev"), "valoare": text, "id": id_,
                      "la": max((f["scris_la"] for f in x if f["scris_la"]), default=None)})
        if v:
            (pro if v * se > 0 else contra).append(f"{rol} {nume}: {text}")
    p = c.get("p"); rolp = "R09" if se > 0 else "R10"
    if p is not None:
        (pro if p >= .5 else contra).append(f"{rolp} {ROLURI[rolp][0]}: {p * 100:.0f}% șansă de net pozitiv")
    for m in mot:
        if ("CASH" in m or "CRO" in m) and (not sy or _scurt(sy) in m):
            contra.append(m)
    sch = [{"rol": x["rol"], "nume": ROLURI[x["rol"]][0] if x["rol"] in ROLURI else "martor: R01 numărat de două ori", "fara_el": x["decizie"], "id": f"acad_decizii_fara {baza}:{x['rol']}"}
           for x in con.execute("SELECT rol, decizie FROM acad_decizii_fara WHERE ts = ? AND desk = ? AND model = ? AND schimbat = 1 ORDER BY rol", (ts, desk, model))] if _are(con, "acad_decizii_fara") else []
    matur = r["stare"] == "complete" and (r["actualizat_la"] or 0) <= acum
    rez = {"stare": "în așteptare", "matur_la": ts + MATUR_MS}
    if matur and ap:
        rez = {"stare": "matur", "la": r["actualizat_la"], "net": _r(r["net_pb"]), "unitate": "pb din capitalul virtual al biroului", "id": f"acad_decizii {baza}"}
    elif matur and ref:
        rez = {"stare": "matur", "la": r["actualizat_la"], "contrafactual": _r(r["contrafactual_pb"]), "unitate": "pb din capitalul virtual al biroului", "id": f"acad_decizii {baza}",
               "explicatie": ("Refuzul a evitat o pierdere." if (r["contrafactual_pb"] or 0) < 0 else "Refuzul a ratat un câștig." if (r["contrafactual_pb"] or 0) > 0 else "Refuzul nu a schimbat nimic.")}
    elif matur:
        rez = {"stare": NECUNOSCUT, "explicatie": "Nu a existat un candidat, deci nu există un rezultat de comparat."}
    lectie = []
    if matur and _are(con, "acad_scor"):
        for rol, mdl in sorted(fol.items()):
            s = con.execute("SELECT valoare, aux, actualizat_la FROM acad_scor WHERE analyst_id = ? AND model = ? AND h = ? AND ts = ? AND stare = 'complete'", (f"{desk}-{rol}", mdl, HC, ts)).fetchone()
            if s and (s[2] or 0) <= acum and s[0] is not None:
                a = con.execute("SELECT antrenat_ts, scris_la FROM acad_modele WHERE analyst_id = ? AND model = ? AND h = ? AND antrenat_ts >= ? AND scris_la <= ? ORDER BY antrenat_ts LIMIT 1",
                                (f"*-{rol}", mdl, HC, ts + MATUR_MS, acum)).fetchone() if _are(con, "acad_modele") else None
                lectie.append({"rol": rol, "scor": _r(s[0], 3), "id": f"acad_scor {desk}-{rol}:{mdl}:{HC}:{ts}", "reantrenat_la": a[1] if a else None})
    lant = [_veriga("prognozele rolurilor", f"{len(F)} roluri · acad_prognoze {ts}:{desk}" if F else None, max(cand, default=None), f"{len(F)} din {len(fol)} roluri au rând pentru instrument sau pentru tot biroul", "nicio prognoză găsită"),
            _veriga("propunerea coordonatorului", r["snapshot_id"] and f"acad_decizii {baza}", r["emis_la"], r["decizie"]),
            _veriga("alocarea CIO", f"acad_decizii {baza} · w_cio" if c.get("w_cio") is not None else None, r["emis_la"], f"{(c.get('w_cio') or 0) * 100:.0f}% din capitalul virtual" + ("" if ap else " (propus, neexecutat)"), "fără candidat, deci fără alocare"),
            _veriga("verdictul CRO", r["cro"] and f"acad_decizii {baza} · cro", r["emis_la"], f"{r['cro']}" + ("; " + "; ".join(_j(r["cro_motive"]) or []) if _j(r["cro_motive"]) else ""), "lipsă"),
            _veriga("rezultatul CFO", rez.get("id") if matur and (ap or ref) else None, r["actualizat_la"] if matur else None, "scor net după costuri", NECUNOSCUT if matur else "nu s-a maturizat", not matur),
            _veriga("lecția", lectie[0]["id"] if lectie else None, None, f"{len(lectie)} roluri notate", "nu există încă o notă scrisă", not matur)]
    return {"ts": ts, "emis_la": r["emis_la"], "birou": desk, "birou_nume": registry.BIROURI.get(desk), "instrument": _scurt(sy), "sens": _sens(se), "tip": "intrare" if ap else "refuz",
            "decizie": r["decizie"], "versiune": model, "motive": mot, "stiut": stiut,
            "previziune": {"orizont_h": HC, "sens": _sens(se), "asteptat_pb": _r(c.get("asteptat")), "probabilitate": _r(p, 4), "calibrare": "probabilitate brută a modelului; fără calibrare separată înregistrată" if p is not None else "nu există"},
            "cost": {"total_pb": _r(c.get("cost")), "finantare_pb": _r(c.get("fund"))}, "pro": pro, "contra": contra, "schimbat_de": sch, "rezultat": rez, "lectie": lectie, "lant": lant,
            "influenta": "Scor în umbră: nu a trimis niciun ordin și nu a atins contul de simulare."}


def _fisa_firma(con, parti, acum):
    pol, cheie, sy, h = parti[0], "~".join(parti[1:-2]), parti[-2], int(parti[-1])
    r = con.execute("SELECT * FROM pol_decizii WHERE pol_id = ? AND cheie = ? AND symbol = ? AND h = ?", (pol, cheie, sy, h)).fetchone()
    if r is None:
        return None
    k = f"{pol}:{cheie}:{sy}:{h}"
    z = con.execute("SELECT * FROM pol_rezultate WHERE pol_id = ? AND cheie = ? AND symbol = ? AND h = ? AND scris_la <= ?", (pol, cheie, sy, h, acum)).fetchone()
    st = _j(r["stiut"]) or {}; intr = r["tinta"] not in (None, "CASH") and not r["veto"]; b = registry.birou(sy)
    rez = {"stare": "în așteptare", "matur_la": (r["ts_intrare"] or r["emis_la"] or r["ts_bara"]) + h * H}
    if z and intr and z["net_pb"] is None:
        rez = {"stare": NECUNOSCUT, "la": z["scris_la"], "explicatie": "Decizia s-a maturizat, dar netul nu a putut fi calculat (preț sau finanțare lipsă)."}
    elif z and intr:
        rez = {"stare": "matur", "la": z["scris_la"], "net": _r(z["net_pb"]), "net_usd": _r(z["net_usd"]), "unitate": "pb", "id": f"pol_rezultate {k}"}
    elif z:
        rez = {"stare": NECUNOSCUT, "explicatie": "Firma nu a luat poziție; netul unui candidat refuzat nu e înregistrat aici."}
    les = con.execute("SELECT lectie_id, creat_la, text FROM pol_lectii WHERE conditie = ? AND creat_la <= ? ORDER BY creat_la DESC LIMIT 1", (str(st.get("celula")), acum)).fetchone() \
        if st.get("celula") is not None and _are(con, "pol_lectii") else None
    simplu = [{"nume": a, "valoare": v if isinstance(v, (int, float, str, bool)) else json.dumps(v, ensure_ascii=False)[:160], "id": f"pol_decizii {k} · stiut"} for a, v in st.items() if v is not None][:24]
    contra = ([f"Veto CRO: {r['veto']}"] if r["veto"] else []) + ([f"avantajul estimat {_r(r['avantaj_pb'])} pb nu acoperă pragul"] if not intr and not r["veto"] else [])
    lant = [_veriga("prognoza", f"pol_decizii {k}", r["emis_la"], f"p(mișcare) {_r(r['p_miscare'], 3)}, p(sus) {_r(r['p_sus'], 3)}"), _veriga("ținta CIO", f"pol_decizii {k} · tinta", r["emis_la"], f"{r['tinta']} {_r(r['marime'])} USD"),
            _veriga("verdictul CRO", f"pol_decizii {k} · veto", r["emis_la"], r["veto"] or "aprobat (fără veto)"),
            _veriga("rezultatul CFO", rez.get("id"), rez.get("la"), "net după costuri", NECUNOSCUT if z else "nu s-a maturizat", not z),
            _veriga("lecția", f"pol_lectii {les['lectie_id']}" if les else None, les["creat_la"] if les else None, les["text"] if les else None, "nicio lecție pentru acest tip de caz")]
    return {"ts": r["ts_bara"], "emis_la": r["emis_la"], "birou": b, "birou_nume": registry.BIROURI.get(b), "instrument": _scurt(sy), "sens": r["tinta"] if r["tinta"] in ("LONG", "SHORT") else "—",
            "tip": "intrare" if intr else "refuz", "decizie": r["tinta"], "versiune": pol, "motive": contra, "stiut": simplu,
            "previziune": {"orizont_h": h, "sens": r["tinta"], "asteptat_pb": _r(r["avantaj_pb"]), "probabilitate": _r(r["p_sus"], 4), "calibrare": "probabilitatea de urcare a modelului firmei"},
            "cost": {"total_pb": _r(r["cost_pb"]), "finantare_pb": None}, "pro": [f"avantaj estimat {_r(r['avantaj_pb'])} pb"] if (r["avantaj_pb"] or 0) > 0 else [], "contra": contra, "schimbat_de": [],
            "rezultat": rez, "lectie": [{"text": les["text"], "id": f"pol_lectii {les['lectie_id']}"}] if les else [], "lant": lant, "influenta": "Contul virtual al firmei. Contul de simulare al motorului nu e atins."}


def _fisa_motor(con, parti, acum):
    sy, bara, ts = parti[0], int(parti[1]), int(parti[2])
    r = con.execute(_M + "WHERE m.bara_ts = ? AND m.simbol = ? AND m.ts = ?", (bara, sy, ts)).fetchone()
    if r is None:
        return None
    x = _motor_rand(r, acum); intr = x["tip"] == "intrare"; matur = x["maturitate"] == "matur"; ch = r["i_cheie"] if intr else None
    e = con.execute("SELECT * FROM m23_enet WHERE cheie = ?", (ch,)).fetchone() if ch and _are(con, "m23_enet") else None
    l = con.execute("SELECT * FROM m43_legatura WHERE cheie = ?", (ch,)).fetchone() if ch and _are(con, "m43_legatura") else None
    c = con.execute("SELECT * FROM rean_cazuri WHERE trade_id = ? AND activ = 1 AND actualizat <= ?", (r["i_trade"], acum)).fetchone() if matur and _are(con, "rean_cazuri") else None
    k = f"{sy}:{bara}:{ts}"; el, es = _r(r["e_long_pb"]), _r(r["e_short_pb"]); est = x["estimare_pb"]
    stiut = [{"nume": "estimarea netă LONG", "valoare": f"{el} pb" if el is not None else "lipsă", "id": f"m19_decizii {k}", "la": r["ts"]},
             {"nume": "estimarea netă SHORT", "valoare": f"{es} pb" if es is not None else "lipsă", "id": f"m19_decizii {k}", "la": r["ts"]},
             {"nume": "starea estimării", "valoare": r["eticheta"], "id": f"m19_decizii {k}", "la": r["ts"]}]
    if e:
        stiut += [{"nume": n, "valoare": f"{_r(e[col])} pb", "id": f"m23_enet {ch}", "la": e["ts"]} for n, col in (("mișcarea estimată", "miscare_pb"), ("comisioane", "taxe_pb"), ("spread", "spread_pb"), ("finanțare", "finantare_pb")) if e[col] is not None]
    rez = {"stare": "în așteptare"} if intr else {"stare": NECUNOSCUT, "explicatie": "Piața refuzată nu a fost urmărită în contul de simulare. Registrul de oportunități o măsoară separat."}
    if matur:
        rez = {"stare": "matur", "la": r["exit_ts"], "net_usd": _r(c["net_usd"] if c else r["pnl"]), "unitate": "USD virtuali", "id": f"rean_cazuri {r['i_trade']}" if c else f"trades {r['i_trade']}", "motiv_iesire": r["reason"]}
    pro = [f"estimarea netă {_sens(r['sens'])} este pozitivă: {est} pb"] if (est or 0) > 0 else []
    contra = [f"estimarea netă {_sens(r['sens'])} este {est} pb, deci nu acoperă costurile"] if est is not None and est <= 0 else []
    if intr and est is not None and est <= 0:
        contra.append(f"a fost deschisă totuși ca „{r['i_tip']}”")
    verd = _j(c["cauze"]) if c else None
    lant = [_veriga("estimarea proprie", f"m19_decizii {k}", r["ts"], f"LONG {el} / SHORT {es} pb"), _veriga("intenția", f"m15_intentii {ch}" if ch else None, r["i_ts"] if intr else None, f"{r['i_tip']} · risc {_r(r['risc_usd'])} USD" if intr else None, "refuz: fără intenție"),
            _veriga("legătura exactă", f"m43_legatura {ch}" if l else None, l["ts"] if l else None, "aceeași cheie de la estimare la tranzacție", "refuz: fără tranzacție" if not intr else "decizie dinaintea legăturii exacte (21.12 seara)"),
            _veriga("execuția", f"trades {r['i_trade']}" if intr else None, r["entry_ts"] if intr else None, "ordin virtual executat", "refuz: fără ordin"),
            _veriga("rezultatul", rez.get("id"), rez.get("la"), rez.get("motiv_iesire"), "nu s-a închis" if intr else NECUNOSCUT, intr and not matur),
            _veriga("lecția", f"rean_cazuri {r['i_trade']}" if c else None, c["actualizat"] if c else None, c["verdict"] if c else None, "fără lecție: refuzul nu are rezultat urmărit" if not intr else "fără caz analizat", intr and not matur)]
    return {"ts": bara, "emis_la": r["ts"], "birou": x["birou"], "birou_nume": x["birou_nume"], "instrument": x["instrument"], "sens": x["sens"], "tip": x["tip"], "decizie": _sens(r["sens"]) if intr else "REFUZ",
            "versiune": r["versiune"], "motive": [x["motiv"]], "stiut": stiut, "previziune": {"orizont_h": HC, "sens": _sens(r["sens"]), "asteptat_pb": est, "probabilitate": None, "calibrare": "nu există"},
            "cost": {"total_pb": _r(sum(abs(e[q] or 0) for q in ("taxe_pb", "spread_pb"))) if e else None, "finantare_pb": _r(e["finantare_pb"]) if e else None}, "pro": pro, "contra": contra, "schimbat_de": [],
            "rezultat": rez, "lectie": [{"text": c["verdict"], "cauze": verd if isinstance(verd, (list, dict)) else None, "id": f"rean_cazuri {r['i_trade']}"}] if c else [], "lant": lant,
            "influenta": "Contul de simulare al motorului, cu bani virtuali."}


def fisa(db, id_: str, la: str | None = None, acum_ms: int | None = None) -> dict:
    """O decizie, cu tot ce se știa atunci. la='emitere' o arată exact cum era în clipa scrierii: fără rezultat, fără lecție."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    s, *p = str(id_ or "").split("~")
    f = {"birou": (_fisa_birou, 3), "firma": (_fisa_firma, 4), "motor": (_fisa_motor, 3)}.get(s)
    if f is None or len(p) < f[1]:
        return {"as_of": acum, "eroare": "decizie necunoscută"}
    con = _ro(db)
    try:
        con.execute("BEGIN")
        x = f[0](con, p, acum)
        if x is not None and la == "emitere":
            x = f[0](con, p, int(x["emis_la"] or x["ts"]))
        if x is None:
            return {"as_of": acum, "eroare": "decizie necunoscută"}
        lips = [v["veriga"] for v in x["lant"] if v["stare"] == "lipsă"]
        return {"as_of": acum, "vazut_la": int(x["emis_la"] or x["ts"]) if la == "emitere" else acum, "la_emitere": la == "emitere", "id": id_, "sursa": s, "sursa_nume": SURSE[s], **x, "verigi_lipsa": lips, "lant_complet": not lips}
    except (ValueError, IndexError):
        return {"as_of": acum, "eroare": "decizie necunoscută"}
    finally:
        con.close()


# ---- relațiile din companie --------------------------------------------------------------------------------------------------------------
def relatii(db, ore: int = 24, acum_ms: int | None = None) -> dict:
    """Pentru fiecare analist: relația configurată (rol definit), observată (a emis), consumată (coordonatorul i-a folosit prognoza) și
    decisivă (fără el decizia ar fi fost alta), fiecare cu ID-ul ultimului eveniment. Nicio relație nu e dedusă din desen."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000); de = acum - int(ore) * H
    con = _ro(db)
    try:
        if not _are(con, "acad_roluri", "acad_stare", "acad_decizii", "acad_decizii_fara"):
            return {"as_of": acum, "pornita": False, "analisti": [], "birouri": []}
        con.execute("BEGIN")
        A = {r["analyst_id"]: {"analist": r["analyst_id"], "birou": r["desk"], "rol": r["rol"], "nume": str(r["nume"] or "").split(" · ")[0], "responsabil": f"coordonatorul biroului {r['desk']}", "destinatar": f"decizia biroului {r['desk']}", "configurata": True,
                               "observata": False, "consumata": 0, "decisiva": 0} for r in con.execute("SELECT * FROM acad_roluri ORDER BY analyst_id")}
        for s in con.execute("SELECT analyst_id, stare, blocaj, ultima_prognoza, ultimul_rezultat FROM acad_stare"):
            a = A.get(s["analyst_id"])
            if a:
                u = s["ultima_prognoza"]
                a.update(stare=s["stare"], blocaj=s["blocaj"], ultima_emitere=u, ultimul_rezultat=s["ultimul_rezultat"], observata=bool(u and de <= u <= acum), observata_id=f"acad_prognoze {u}:{s['analyst_id']}" if u else None)
        B = {}
        for r in con.execute("SELECT ts, desk, decizie, surse, cro, stare, pozitii FROM acad_decizii WHERE ts >= ? AND ts <= ? AND model = ? AND desk != '-' ORDER BY ts", (de, acum, CTL)):
            b = B.setdefault(r["desk"], {"birou": r["desk"], "nume": registry.BIROURI.get(r["desk"]), "decizii": 0, "intrari": 0, "veto_cro": 0, "mature": 0})
            b["decizii"] += 1; b["intrari"] += r["decizie"] != "CASH"; b["veto_cro"] += r["cro"] == "veto"; b["mature"] += r["stare"] == "complete"; b["ultima_decizie"] = r["ts"]; b["ultima_id"] = f"birou~{r['ts']}~{r['desk']}~{CTL}"
            for rol, mdl in ((_j(r["surse"]) or {}).get("folosite") or {}).items():
                a = A.get(f"{r['desk']}-{rol}")
                if a:
                    a["consumata"] += 1; a["consumata_id"] = f"birou~{r['ts']}~{r['desk']}~{CTL}"; a["model"] = mdl; a["martor"] = mdl in ("ctl", "ctl-prev")
        for r in con.execute("SELECT ts, desk, rol FROM acad_decizii_fara WHERE ts >= ? AND ts <= ? AND model = ? AND schimbat = 1 ORDER BY ts", (de, acum, CTL)):
            a = A.get(f"{r['desk']}-{r['rol']}")
            if a:
                a["decisiva"] += 1; a["decisiva_id"] = f"birou~{r['ts']}~{r['desk']}~{CTL}"
        L = list(A.values())
        for d, nume in registry.BIROURI.items():
            B.setdefault(d, {"birou": d, "nume": nume, "decizii": 0, "intrari": 0, "veto_cro": 0, "mature": 0, "ultima_decizie": None, "lipsa": f"nicio decizie în ultimele {int(ore)} h"})
        rol = {}
        for a in L:
            z = rol.setdefault(a["rol"], {"rol": a["rol"], "nume": a["nume"], "definiti": 0, "au_emis": 0, "folositi": 0, "folositi_ca_martor": 0, "au_schimbat": 0, "decizii_schimbate": 0})
            z["definiti"] += 1; z["au_emis"] += a["observata"]; z["folositi"] += a["consumata"] > 0; z["folositi_ca_martor"] += bool(a["consumata"] and a.get("martor")); z["au_schimbat"] += a["decisiva"] > 0; z["decizii_schimbate"] += a["decisiva"]
        return {"as_of": acum, "pornita": True, "ore": int(ore), "analisti": L, "birouri": sorted(B.values(), key=lambda b: b["birou"]), "roluri": sorted(rol.values(), key=lambda z: z["rol"]),
                "totaluri": {"definiti": len(L), "au_emis": sum(a["observata"] for a in L), "folositi": sum(a["consumata"] > 0 for a in L), "folositi_ca_martor": sum(bool(a["consumata"] and a.get("martor")) for a in L),
                             "au_schimbat_o_decizie": sum(a["decisiva"] > 0 for a in L), "decizii": sum(b["decizii"] for b in B.values()), "intrari": sum(b["intrari"] for b in B.values()), "veto_cro": sum(b["veto_cro"] for b in B.values()),
                             "birouri_cu_decizii": sum(b["decizii"] > 0 for b in B.values()), "birouri": len(registry.BIROURI)}}
    finally:
        con.close()
