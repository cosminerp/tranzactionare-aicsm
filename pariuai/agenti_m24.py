"""M24 · B — registrul unic al agenților: roluri ale birourilor (academia), stare, încercări, candidați ai generațiilor, versiunile
modelelor, vocile din brain.py, rețeaua neuronală și sursele derivate ale candidatului M24.

Fiecare rând separă AGENTUL (versiunea, părintele, originea) de ROLUL pe care îl joacă. Câmpuri: rol, versiune, părinte, origine,
pondere, disponibilitate, cazuri comparabile, schimbări de decizie, USD cu / fără, delta și interval. O observație lipsă rămâne
None (niciodată 0), cu motivul. Unde un rol nu poate fi eliminat dintr-o cale, se scrie unde se oprește măsurarea.
Numai citire pe baza motorului; rezultatul se scrie în date/m24/agenti.json (fișier lateral, reversibil prin ștergere).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

VOCI_BRAIN = ["trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric"]
OPRIRI = {
    "R04": "costul de execuție intră în decizia coord-ctl-1 numai ca informație (I['cost']); fără test de eliminare complet: costurile reale rămân în evaluare",
    "R05": "finanțarea intră în decizia coord-ctl-1 numai ca informație (I['fund']); fără test de eliminare complet: finanțarea reală rămâne în evaluare",
}


def _are(c, t):
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone() is not None


def _bani_generatie(c, cid: str) -> dict:
    """Banii standardizați ai unui candidat de generație: fiecare emisie cu sens (±1) la orizontul de 6 h, pe scenariul de intrare
    la ts_bara + 2 h (decizia la închiderea barei, intrarea amânată o oră), 500 USD; numerarul = 0. Abținerile nu se adună."""
    H = 3_600_000
    pa = {a: n for a, n in c.execute("SELECT COALESCE(actiune, '—'), COUNT(*) FROM gen_emisii WHERE cand_id = ? AND h = 6 GROUP BY actiune", (cid,))}
    rows = c.execute("SELECT e.ts_bara, CASE WHEN e.sens = 1 THEN s.net_long_pb ELSE s.net_short_pb END FROM gen_emisii e JOIN lab_scenarii s "
                     "ON s.symbol = e.symbol AND s.h = 6 AND s.ts = e.ts_bara + ? WHERE e.cand_id = ? AND e.h = 6 AND e.sens IN (1, -1) "
                     "AND COALESCE(e.actiune, '') NOT IN ('abtinere', 'abținere', 'refuz', 'cash', 'nimic')", (2 * H, cid)).fetchall()
    v = [(t, x) for t, x in rows if x is not None]
    if not v:
        return {"pe_actiune": pa, "intrari": 0, "usd": None}
    zile = {}
    for t, x in v:
        zile[t // (24 * H)] = zile.get(t // (24 * H), 0.0) + x * 500 / 1e4
    iv = None
    try:
        from .control_m24 import interval_zile
        iv = interval_zile({str(k): z for k, z in zile.items()})
    except Exception:  # noqa: BLE001
        iv = None
    return {"pe_actiune": pa, "intrari": len(v), "usd": round(sum(x for _, x in v) * 500 / 1e4, 4), "interval_95": iv}


def construieste(c, control: dict | None, m24: dict | None, acum_ms: int | None = None) -> dict:
    """c: conexiune numai-citire la baza motorului; control: control.json (roluri cu USD cu/fără); m24: raportul invata_m24."""
    acum_ms = int(acum_ms or time.time() * 1000)
    rows = []
    roluri_usd = ((control or {}).get("roluri") or {}).get("agenti") or {}
    if _are(c, "acad_roluri"):
        st = {}
        if _are(c, "acad_stare"):
            for r in c.execute("SELECT analyst_id, stare, blocaj, ultima_prognoza, ultimul_antrenament, n_prognoze, ultima_eroare FROM acad_stare"):
                st[r[0]] = r[1:]
        ver = {}
        if _are(c, "acad_trials"):
            for a, model, parinte, gen, stare in c.execute("SELECT analyst_id, model, parinte, generatie, stare FROM acad_trials ORDER BY creat_la"):
                ver[a] = (model, parinte, gen, stare)
        mod = {}
        if _are(c, "acad_modele"):
            for a, m, ts in c.execute("SELECT analyst_id, model, MAX(antrenat_ts) FROM acad_modele GROUP BY analyst_id"):
                mod[a] = (m, ts)
        for a, desk, rol, nume, tip, creat in c.execute("SELECT analyst_id, desk, rol, nume, tip, creat_la FROM acad_roluri"):
            s = st.get(a)
            u = roluri_usd.get(a) or {}
            serii = u.get("serii") or {}
            per = sum(x.get("perechi", 0) for x in serii.values())
            dl = [x.get("delta_usd") for x in serii.values() if x.get("delta_usd") is not None]
            pc = [x.get("post_cro_delta_usd") for x in serii.values() if x.get("post_cro_delta_usd") is not None]
            row = {"agent": a, "tip_agent": "analist academie", "rol": rol, "birou": desk, "nume": nume, "categorie": tip,
                   "versiune": (ver.get(a) or mod.get(a) or (None,))[0], "parinte": (ver.get(a) or (None, None))[1],
                   "generatie": (ver.get(a) or (None, None, None))[2], "origine": "academie", "creat_la": creat,
                   "pondere": "vot egal în coord-ctl-1 (1 vot)" if rol in ("R01", "R02", "R03", "R06", "R07") else None,
                   "disponibil": None if s is None else s[0] in ("lucreaza", "activ", "ok"), "stare": None if s is None else s[0],
                   "motiv_indisponibil": None if s is None else (s[1] or s[5]),
                   "ultima_prognoza": None if s is None else s[2], "ultimul_antrenament": None if s is None else s[3],
                   "cazuri_comparabile": per or None, "schimbari": sum(x.get("modificate", 0) for x in serii.values()) if serii else None,
                   "usd_cu": sum(x["cu_usd"] for x in serii.values() if x.get("cu_usd") is not None) if per else None,
                   "usd_fara": sum(x["fara_usd"] for x in serii.values() if x.get("fara_usd") is not None) if per else None,
                   "delta_usd_pre_cro": sum(dl) if dl else None, "delta_usd_post_cro": sum(pc) if pc else None,
                   "interval_95": next((x.get("interval_95_delta_usd") for x in serii.values() if x.get("interval_95_delta_usd")), None),
                   "unde_se_opreste": OPRIRI.get(rol) or u.get("motiv"),
                   "fara_emisie": u.get("fara_emisie")}
            if not per and row["unde_se_opreste"] is None:
                row["motiv_fara_usd"] = "fără perechi complete (cu/fără rol) maturizate" if a in roluri_usd else "rolul nu apare în deciziile pereche"
            rows.append(row)
    if _are(c, "gen_candidati"):
        for cid, fam, par, gen, ver_m, stare, coh, motiv, creat in c.execute(
                "SELECT cand_id, familie, parinte, generatie, versiune_model, stare, cohorta, motiv, creat_la FROM gen_candidati"):
            ec = _bani_generatie(c, cid) if _are(c, "gen_emisii") and _are(c, "lab_scenarii") else None
            rows.append({"agent": cid, "tip_agent": "candidat generație", "rol": fam, "versiune": ver_m, "parinte": par, "generatie": gen,
                         "origine": "generatia", "cohorta": coh, "creat_la": creat, "stare": stare,
                         "disponibil": stare not in ("respins", "retras", "indisponibil"),
                         "cazuri_comparabile": (ec or {}).get("intrari"), "pe_actiune": (ec or {}).get("pe_actiune"),
                         "usd_cu": (ec or {}).get("usd"), "usd_fara": 0.0 if ec and ec.get("usd") is not None else None,
                         "delta_usd_vs_numerar": (ec or {}).get("usd"), "delta_usd_pre_cro": None,
                         "interval_95": (ec or {}).get("interval_95"),
                         "motiv_fara_usd": None if ec and ec.get("usd") is not None else "fără emisii cu sens la 6 h potrivite cu scenariile maturizate",
                         "nota": "emisiile cu sens la 6 h, intrare la T+1h (convenția scenariilor), 500 USD/sens, comparat cu numerarul; fără CRO",
                         "motiv": motiv})
    voci = (m24 or {}).get("voci") or {}
    for v in VOCI_BRAIN + ["retea", "rang"]:
        x = voci.get(v) or {}
        rows.append({"agent": f"voce:{v}", "tip_agent": "voce brain" if v in VOCI_BRAIN else "sursă derivată", "rol": "sursă de semnal",
                     "versiune": (m24 or {}).get("politica"), "origine": "brain.py" if v in VOCI_BRAIN else ("neuronal.py" if v == "retea" else "rang (din voci)"),
                     "pondere": "ponderile regimului în creier.pkl (nu în bază)" if v in VOCI_BRAIN else None,
                     "cazuri_comparabile": x.get("termene_cu_date"), "schimbari": x.get("schimbari"),
                     "delta_usd_coloana_m24": x.get("usd"), "delta_usd_sursa_totala": x.get("usd_total"),
                     "nota": "coloana = numai coloana din modelul M24; sursa totală = și căile derivate care o reutilizează (rang, rețea); valorile marginale nu sunt aditive",
                     "motiv_fara_usd": None if x.get("usd") is not None else "fără termene decontate cu date pentru această sursă"})
    if _are(c, "neuronal_istoric"):
        r = c.execute("SELECT ts, neuroni, acceptat, ic_validare, ic_live_24h, n_live_24h FROM neuronal_istoric ORDER BY ts DESC LIMIT 1").fetchone()
        if r:
            rows.append({"agent": "retea-neuronala", "tip_agent": "model", "rol": "voce retea", "versiune": f"{r[1]} neuroni @ {r[0]}",
                         "origine": "neuronal.py", "disponibil": bool(r[2]), "ic_validare": r[3], "ic_live_24h": r[4], "cazuri_comparabile": r[5],
                         "motiv_fara_usd": "efectul în bani: vezi voce:retea (candidatul M24)"})
    return {"calculat_la": acum_ms, "agenti": rows, "numar": len(rows),
            "cu_usd": sum(1 for r in rows if any(r.get(k) is not None for k in ("delta_usd_pre_cro", "delta_usd_coloana_m24", "delta_usd_vs_numerar"))),
            "nota": "USD standardizați: roluri la 1.000 USD/birou, surse la 500 USD/sens (candidatul M24). Nu se adună cu soldul M15."}


def scrie(db, dosar, m24_raport=None) -> dict:
    from contextlib import closing
    from .invata_m24 import ro
    d = Path(dosar)
    ctl = None
    try:
        ctl = json.loads((d / "control.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        ctl = None
    with closing(ro(db)) as c:
        o = construieste(c, ctl, m24_raport)
    tmp = d / "agenti.json.tmp"
    tmp.write_text(json.dumps(o, ensure_ascii=False, default=str), encoding="utf-8")
    tmp.replace(d / "agenti.json")
    return o
