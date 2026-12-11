"""Mandatul 12 §6 (sesiunea principală, 11.12.2026): recepția companiei pe prima pagină — ce date au sosit, câți analiști au
emis și câți s-au antrenat, de ce au lipsit ceilalți, cine a fost creat automat, ce tranzacții simulate s-au deschis / închis,
ce lecție a schimbat efectiv o decizie și diferența de P&L net față de campion la același risc; plus cele trei verdicte,
închise SEPARAT:

  1. „sistemul funcționează autonom”: verificatorul independent (proces separat, `verificare\\ultima.json`) a trecut toate
     probele pe o observație ≥ 24 h, fără sesiunea de dezvoltare, iar pasul periodic al aplicației e viu;
  2. „sistemul și-a modificat deciziile prin învățare”: cel puțin o decizie prospectivă a unei politici învățate (candidatul
     CIO sau pol-acad cu ponderi) diferă de cea a campionului / firmei de bază pe aceeași oportunitate;
  3. „modificarea aduce avantaj economic confirmat”: criteriile mandatelor precedente — ≥ 14 zile prospective, intervalul
     bootstrap pe zile peste 0 cu corecția Holm, după costuri, cu scăderea maximă raportată.

Fiecare cifră are dovada (tabelul și interogarea); zero tranzacții sau zero promovări vin cu cauzele lor. Numai citire."""
from __future__ import annotations

import json
import time
from pathlib import Path

H = 3_600_000
ZI = 24 * H


def _t(con, n):
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (n,)).fetchone() is not None


def _q1(con, sql, p=()):
    try:
        return con.execute(sql, p).fetchone()
    except Exception:                                   # noqa: BLE001
        return None


def _verificator(rad: Path | None) -> dict | None:
    if rad is None:
        return None
    f = Path(rad) / "verificare" / "ultima.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:                                   # noqa: BLE001
        return None


def sumar(con, acum: int | None = None, rad: Path | None = None, proiect: Path | None = None) -> dict:
    acum = int(acum if acum is not None else time.time() * 1000)
    z0 = acum - ZI
    out = {"as_of": acum, "fereastra": "ultimele 24 h"}
    # 1. ce date au sosit
    d = {}
    for k, sql in (("lumanari", "SELECT COUNT(*), COUNT(DISTINCT symbol) FROM candles WHERE ts >= ?"),
                   ("stiri", "SELECT COUNT(*), COUNT(DISTINCT source) FROM news WHERE COALESCE(received_ts, ts) >= ?"),
                   ("funding", "SELECT COUNT(*), COUNT(DISTINCT symbol) FROM funding WHERE ts >= ?"),
                   ("cotatii_bid_ask", "SELECT COUNT(*), COUNT(DISTINCT symbol) FROM spread_istoric WHERE ts >= ?"),
                   ("instantanee_piata", "SELECT COUNT(*), COUNT(DISTINCT symbol) FROM inregistrari WHERE ts >= ?")):
        r = _q1(con, sql, (z0,))
        d[k] = {"randuri": r[0], "instrumente_sau_surse": r[1]} if r else None
    inc = []
    if _t(con, "pol_incidente"):
        inc = [{"id": a, "descriere": b, "deschis_la": c} for a, b, c in con.execute(
            "SELECT inc_id, descriere, deschis_la FROM pol_incidente WHERE stare = 'deschis' AND tip = 'sursa_stiri' ORDER BY deschis_la LIMIT 40")]
    d["surse_restante"] = {"n": len(inc), "exemple": inc[:5], "dovada": "pol_incidente (tip sursa_stiri, deschis)"}
    try:
        from . import surse
        d["registru_surse"] = surse.registru(con, acum, rad)["rezumat"]
    except Exception as e:                              # noqa: BLE001
        d["registru_surse"] = {"eroare": str(e)[:200]}
    out["date"] = d
    # 2. analiștii: emis / antrenat / de ce au lipsit (instantaneul înghețat)
    rec = None
    if _t(con, "rec_instantanee"):
        r = _q1(con, "SELECT json FROM rec_instantanee ORDER BY bara DESC LIMIT 1")
        rec = json.loads(r[0]) if r else None
    out["analisti"] = None if rec is None else {
        "bara": rec["bara"], "egalitate": rec["egalitate"], "terminal": rec["terminal"], "masuri": rec["masuri"],
        "cauze": {k: {"n": c["n"], "exemplu": c["exemplu"]["motiv"] if c.get("exemplu") else None, "recuperabila": c["recuperabila"]}
                  for k, c in rec["cauze"].items()}, "dovada": "rec_instantanee (company.recensamant)"}
    # 3. cine a fost creat automat
    cr = {}
    r = _q1(con, "SELECT COUNT(*) FROM acad_trials WHERE generatie > 1 AND creat_la >= ?", (z0,))
    cr["incercari_academie_24h"] = r[0] if r else None
    r = _q1(con, "SELECT COUNT(*) FROM acad_trials WHERE generatie > 1")
    cr["incercari_academie_total"] = r[0] if r else None
    r = _q1(con, "SELECT pol_id, creat_la, n_date, motiv FROM pol_versiuni WHERE rol = 'candidat' ORDER BY creat_la DESC LIMIT 1")
    cr["candidat_cio"] = dict(zip(("pol_id", "creat_la", "n_date", "motiv"), r)) if r else None
    r = _q1(con, "SELECT COUNT(*) FROM org_unitati WHERE creat_la >= ?", (z0,))
    cr["unitati_organizare_24h"] = r[0] if r else 0
    r = _q1(con, "SELECT trial_id, analyst_id, model, parinte, motiv, creat_la FROM acad_trials WHERE generatie > 1 ORDER BY creat_la DESC LIMIT 1")
    cr["ultima_nastere"] = dict(zip(("trial_id", "analyst_id", "model", "parinte", "motiv", "creat_la"), r)) if r else None
    out["creat_automat"] = cr
    # 4. tranzacții simulate deschise / închise (motorul, pe hârtie) + firma virtuală (CIO)
    tr = {}
    r = _q1(con, "SELECT COUNT(*), SUM(CASE WHEN why LIKE '%[învățare]%' THEN 1 ELSE 0 END) FROM trades WHERE entry_ts >= ? AND mode = 'simulare'", (z0,))
    tr["deschise_motor"] = {"n": r[0], "din_care_invatare": r[1] or 0} if r else None
    r = _q1(con, "SELECT COUNT(*), COALESCE(SUM(pnl), 0) FROM trades WHERE exit_ts >= ? AND mode = 'simulare'", (z0,))
    tr["inchise_motor"] = {"n": r[0], "pnl_usd": round(float(r[1]), 2)} if r else None
    r = _q1(con, "SELECT COUNT(*), SUM(CASE WHEN tinta != 'CASH' THEN 1 ELSE 0 END) FROM pol_decizii WHERE emis_la >= ? AND provenienta = 'shadow_prospectiv'", (z0,))
    tr["decizii_cio_prospective"] = {"n": r[0], "cu_pozitie": r[1] or 0} if r else None
    if _t(con, "cicluri"):
        c = _q1(con, "SELECT rezumat FROM cicluri WHERE cale = 'bara' ORDER BY ts_bara DESC LIMIT 1")
        if c and c[0]:
            pc = json.loads(c[0]).get("pe_cauza", {})
            tr["cauze_ultimul_ciclu"] = {k: v for k, v in pc.items() if v}
    out["tranzactii"] = tr
    # 5. lecția care a schimbat o decizie și diferența față de campion la același risc
    les = None
    if _t(con, "pol_decizii"):
        r = _q1(con, "SELECT b.pol_id, b.cheie, b.symbol, a.tinta, a.marime, b.tinta, b.marime, json_extract(b.stiut, '$.ajustare_lectie'), "
                     "json_extract(b.stiut, '$.celula'), b.emis_la FROM pol_decizii a JOIN pol_decizii b ON b.cheie = a.cheie AND b.symbol = a.symbol "
                     "AND b.h = a.h AND b.pol_id != a.pol_id WHERE a.pol_id = (SELECT pol_id FROM pol_versiuni WHERE rol = 'campion' "
                     "ORDER BY promovat_la DESC LIMIT 1) AND b.provenienta = 'shadow_prospectiv' AND json_extract(b.stiut, '$.ajustare_lectie') <> 0 "
                     "AND (a.tinta != b.tinta OR ROUND(a.marime) != ROUND(b.marime)) ORDER BY b.emis_la DESC LIMIT 1")
        if r:
            ra = _q1(con, "SELECT net_usd FROM pol_rezultate WHERE cheie = ? AND symbol = ? AND pol_id = (SELECT pol_id FROM pol_versiuni WHERE rol = 'campion' "
                          "ORDER BY promovat_la DESC LIMIT 1)", (r[1], r[2]))
            rb = _q1(con, "SELECT net_usd FROM pol_rezultate WHERE cheie = ? AND symbol = ? AND pol_id = ?", (r[1], r[2], r[0]))
            les = {"politica": r[0], "cheie": r[1], "piata": r[2], "campion": f"{r[3]} {r[4]:.0f} USD", "cu_lectia": f"{r[5]} {r[6]:.0f} USD",
                   "ajustare": r[7], "celula": r[8], "emis_la": r[9], "net_campion_usd": ra[0] if ra else None, "net_cu_lectia_usd": rb[0] if rb else None,
                   "diferenta_usd": (rb[0] - ra[0]) if ra and rb and ra[0] is not None and rb[0] is not None else None}
    out["lectie_care_a_schimbat"] = les or {"niciuna": True, "motiv": "nicio decizie prospectivă a candidatului cu ajustare din lecție diferită de campion încă"}
    # 6. verdictele, separat
    V = {}
    vf = _verificator(rad)
    puls = _q1(con, "SELECT scris_la FROM gen_puls WHERE cheie = 'puls'") if _t(con, "gen_puls") else None
    viu = bool(puls and acum - int(puls[0]) < 20 * 60_000)
    if vf:
        ore = vf.get("ore_observate", 0)
        ok = vf.get("trecute") == vf.get("total") and ore >= 24 and viu
        V["autonom"] = {"verdict": "DA" if ok else "ÎN PROBĂ", "ore_observate": ore, "probe_trecute": f"{vf.get('trecute')} / {vf.get('total')}",
                        "lipsesc": vf.get("lipsa"), "pas_periodic_viu": viu, "goluri": vf.get("goluri"),
                        "dovada": "verificare\\ultima.json (proces separat, numai citire) + gen_puls"}
    else:
        V["autonom"] = {"verdict": "NEVERIFICAT", "motiv": "verificatorul independent nu a scris încă un rezultat", "pas_periodic_viu": viu}
    sch = _q1(con, "SELECT COUNT(*) FROM pol_decizii a JOIN pol_decizii b ON b.cheie = a.cheie AND b.symbol = a.symbol AND b.h = a.h AND b.pol_id != a.pol_id "
                   "WHERE a.pol_id = (SELECT pol_id FROM pol_versiuni WHERE rol = 'campion' ORDER BY promovat_la DESC LIMIT 1) "
                   "AND b.provenienta = 'shadow_prospectiv' AND (a.tinta != b.tinta OR ROUND(a.marime) != ROUND(b.marime))") if _t(con, "pol_decizii") else None
    pa = _q1(con, "SELECT COUNT(*) FROM inf_pol_decizii WHERE schimbat = 1 AND provenienta = 'shadow_prospectiv'") if _t(con, "inf_pol_decizii") else None
    n_sch, n_pa = (sch[0] if sch else 0), (pa[0] if pa else 0)
    activa = _q1(con, "SELECT COUNT(*) FROM pol_versiuni WHERE rol = 'campion' AND parinte IS NOT NULL") if _t(con, "pol_versiuni") else None
    V["invatare_a_schimbat_decizii"] = {"verdict": ("DA" if (activa and activa[0]) or n_pa else "DA, ÎN UMBRĂ" if n_sch else "NU ÎNCĂ"),
                                        "precizare": ("politica activă a fost înlocuită de una învățată" if activa and activa[0] else
                                                      "candidatul învățat decide altfel decât campionul pe aceleași oportunități prospective; "
                                                      "politica activă (campionul) se schimbă numai după examenul de 14 zile"),
                                        "decizii_cio_diferite_de_campion": n_sch,
                                        "decizii_pol_acad_schimbate_de_ponderi": n_pa,
                                        "dovada": "pol_decizii (candidat vs campion, prospectiv) · inf_pol_decizii (schimbat = 1)"}
    ev = _q1(con, "SELECT valoare FROM pol_puls WHERE cheie = 'evaluare_pereche'") if _t(con, "pol_puls") else None
    evj = json.loads(ev[0]) if ev and ev[0] else {}
    evj["promovat"] = str(evj.get("verdict", "")).startswith("PROMOVAT")
    zile = None
    if _t(con, "pol_decizii"):
        r = _q1(con, "SELECT COUNT(DISTINCT ts_bara / 86400000) FROM pol_decizii WHERE provenienta = 'shadow_prospectiv'")
        zile = r[0] if r else 0
    V["avantaj_economic_confirmat"] = {"verdict": "DA" if evj.get("promovat") else "NU ÎNCĂ", "zile_prospective": zile, "necesar_zile": 14,
                                       "evaluare": evj.get("verdict") or evj.get("comparatie", {}).get("verdict"),
                                       "urmatorul_termen": evj.get("urmatorul_termen"),
                                       "criteriu": "≥ 14 zile prospective, bootstrap pe zile peste 0 cu Holm, după costuri, scăderea maximă raportată",
                                       "dovada": "pol_puls.evaluare_pereche (invatare) · inf_examen (pol-acad)"}
    # segmentele probei: fiecare versiune de cod instalată de supraveghetor în intervalul observației (o reparație = segment nou)
    try:
        sup = json.loads(((proiect or Path(__file__).resolve().parents[2]) / "date" / "supraveghetor.json").read_text(encoding="utf-8"))
        rep = _q1(con, "SELECT valoare FROM pol_puls WHERE cheie = 'reper_observatie'") if _t(con, "pol_puls") else None
        t0 = int(json.loads(rep[0]).get("pornit_la", acum - ZI)) if rep and rep[0] else acum - ZI
        ev = sorted((int(e["ts"] * 1000), e["msg"]) for e in sup.get("evenimente", []) if "instalat" in e.get("msg", "") or "merge bine" in e.get("msg", ""))
        seg, start = [], t0
        for ts, msg in ev:
            if ts <= t0 or ts > acum:
                continue
            if "instalat" in msg:
                seg.append({"de_la": start, "pana_la": ts, "ore": round((ts - start) / H, 2)})
                start = ts
        seg.append({"de_la": start, "pana_la": acum, "ore": round((acum - start) / H, 2), "cod": sup.get("cod")})
        V["autonom"]["segmente"] = seg
        V["autonom"]["segment_curent_ore"] = seg[-1]["ore"]
        V["autonom"]["nota_segmente"] = ("o actualizare de cod începe un segment nou; verdictul DA cere ≥ 24 h pe aceeași versiune "
                                         "(segmentul curent)")
        if V["autonom"].get("verdict") == "DA" and seg[-1]["ore"] < 24:
            V["autonom"]["verdict"] = "ÎN PROBĂ"
    except Exception:                                   # noqa: BLE001  (fără supraveghetor: segmentele nu se pot marca)
        pass
    out["verdicte"] = V
    # 7. raportul zilnic: erori recurente, acoperire, sursele restante, zilele prospective, următorul examen
    err = []
    for tab in ("acad_puls", "pol_puls"):
        if _t(con, tab):
            err += [{"cheie": k, "text": str(v)[:200], "la": t} for k, v, t in con.execute(
                f"SELECT cheie, valoare, scris_la FROM {tab} WHERE cheie LIKE 'eroare%' AND scris_la >= ?", (z0,))]
    out["zilnic"] = {"erori_recurente": err, "acoperire": (rec or {}).get("terminal"), "surse_restante": len(inc), "zile_prospective": zile,
                     "urmatorul_examen": evj.get("urmatorul_termen")}
    try:
        from . import examen_zilnic
        ez = examen_zilnic.ultimul(con)
        out["examen_zilnic"] = {"zi": ez.get("zi"), "concluzii": ez.get("concluzii"),
                                "tranzactii": (ez.get("tranzactii") or {}).get("contrafactual_aceleasi_intrari"),
                                "dovada": "exz_rezultate (company.examen_zilnic)"} if ez.get("exista") else {"mesaj": ez.get("mesaj")}
    except Exception as e:                              # noqa: BLE001
        out["examen_zilnic"] = {"eroare": str(e)[:200]}
    out["zero_cauze"] = []
    if tr.get("deschise_motor") and tr["deschise_motor"]["n"] == 0:
        out["zero_cauze"].append({"ce": "zero tranzacții deschise de motor în 24 h", "cauze": tr.get("cauze_ultimul_ciclu")})
    if V["avantaj_economic_confirmat"]["verdict"] != "DA":
        out["zero_cauze"].append({"ce": "zero promovări", "cauze": f"{zile} zile prospective din 14; examenul continuă automat"})
    return out
