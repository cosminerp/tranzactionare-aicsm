"""Mandatul 12 §3 (sesiunea principală, 11.12.2026): influența acordată și retrasă automat, cu nivelul exact.

Traseul în codul de referință (verificat pe stație, 11.12): academia scrie `acad_stare.influenta = 'niciuna'` la fiecare bară
și sumarul are o notă fixă — DAR coordonatorul de birou (`coordinator.decide_ctl`, coord-ctl-1) folosește deja versiunea
„principală” a fiecărui rol (cea mai veche învățată care emite) cu pondere întreagă, CRO-ul îi aprobă pozițiile, iar
administratorul de poziții al firmei (`positions.pas`) le transformă în ordine SIMULATE în contul virtual „firma:regula-simplă”
(`pm_propuneri` → `pm_ordine` → `pm_executii`). Câmpul „niciuna” era deci greșit pentru analiștii folosiți de coordonator.
CIO-ul politicii învățate (`invatare.py`) citește numai gen-1; nicio cale nu duce de la academie la ordinele MOTORULUI. Aici:

  1. EXPERIMENTUL VIRTUAL al fiecărui candidat eligibil (încercare activă a academiei, cu model învățat care a emis la T):
     aceeași firmă (coordonatorul de control al biroului, aceleași reguli înghețate, același buget de 10% pe poziție) CU
     contribuția lui (rolul lui folosește candidatul) și FĂRĂ ea (firma așa cum e), pe aceleași bare. Fiecare variantă
     propune LONG / SHORT / CASH; netul vine din etichetele mature (`lab_scenarii`, după costuri și funding).
  2. VOTURI DUPLICATE: un candidat care decide la fel ca firma în ≥ 95% din bare nu aduce informație (duplicat al
     principalului); doi candidați ai aceluiași analist cu decizii identice în ≥ 95% din bare: numai primul contează;
     voturile rolului de știri (R06) din birouri diferite care vin din ACEEAȘI știre sunt înregistrate ca grup.
  3. PONDEREA în politica principală simulată (`pol-acad`, versionată): se acordă gradual (+0,25 la fiecare reevaluare,
     cel mult 1) numai prin criteriile prospective existente — cel puțin 14 zile calendaristice prospective pereche,
     limita inferioară a intervalului bootstrap pe zile peste 0, corecție Holm pe candidații examinați în aceeași zi.
     Fiecare schimbare are versiune, motiv, termen de reevaluare (7 zile) și revenire automată la regresie (media pe
     ultimele 7 zile prospective sub 0). Se înregistrează și barele în care ponderea s-a schimbat, dar poziția a rămas.
  4. NIVELUL în `acad_stare.influenta`, calculat: `ordin_simulat` (versiunea principală folosită de coordonator, iar fără rol
     decizia biroului se schimbă în ultimele 24 h, cu propuneri în contul virtual al firmei) / `politica_simulata` (folosit de
     coordonator fără să fi schimbat decizia în 24 h, sau pondere > 0 în pol-acad) / `experiment_virtual` / `cercetare` /
     `niciuna`. Contul motorului (hârtia aplicației) NU e atins de academie.
     Poarta de bani reali se verifică separat (modul din setări) și rămâne decizia proprietarului.

Nimic de aici nu trimite ordine și nu atinge contul; totul e simulare, cu proveniența fiecărei bare."""
from __future__ import annotations

import copy
import json
import time
import zlib

import numpy as np
import pandas as pd

from pariuai.company import coordinator as co
from pariuai.company.academy import H, ROLURI

ZI = 24 * H
HC = co.HC
VERSIUNE = "influenta-1"
REGULI = {"versiune": "influenta-1", "min_zile": 14, "alfa": 0.05, "corectie": "Holm pe candidații examinați în aceeași zi",
          "pas_pondere": 0.25, "pondere_max": 1.0, "reevaluare_zile": 7, "regresie_zile": 7, "duplicat_prag": 0.95,
          "buget": "același: 10% din capitalul biroului pe poziție, aceleași reguli înghețate (coord-ctl-1)", "bootstrap": 2000}
BACKFILL_ZILE = 7                 # la prima rulare: ultimele 7 zile ca reluare (proveniența o spune), apoi numai bare noi
MAX_BARE_PAS = 48

SCHEMA = """
CREATE TABLE IF NOT EXISTS inf_decizii (ts INTEGER, desk TEXT, analyst_id TEXT, model TEXT, varianta TEXT, decizie TEXT, pozitii TEXT,
  provenienta TEXT, net_pb REAL, n_etichete INTEGER, stare TEXT, emis_la INTEGER, PRIMARY KEY (ts, desk, analyst_id, model, varianta)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS inf_politica (versiune INTEGER PRIMARY KEY, creat_la INTEGER, parinte INTEGER, ponderi TEXT, motiv TEXT,
  reevaluare_la INTEGER, stare TEXT);
CREATE TABLE IF NOT EXISTS inf_pol_decizii (ts INTEGER, desk TEXT, versiune INTEGER, decizie TEXT, pozitii TEXT, decizie_baza TEXT, schimbat INTEGER,
  provenienta TEXT, net_pb REAL, net_baza_pb REAL, stare TEXT, emis_la INTEGER, PRIMARY KEY (ts, desk, versiune)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS inf_examen (zi INTEGER, analyst_id TEXT, model TEXT, zile INTEGER, dif_pb_zi REAL, ci_jos REAL, ci_sus REAL, p REAL,
  p_holm REAL, duplicat TEXT, criteriu_picat TEXT, urmatoarea_proba INTEGER, pondere REAL, PRIMARY KEY (zi, analyst_id, model)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS inf_duplicate (ts INTEGER, tip TEXT, cheie TEXT, membri TEXT, PRIMARY KEY (ts, tip, cheie)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS inf_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER);
"""


def _tabel(con, t):
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (t,)).fetchone() is not None


def _poz_key(poz):
    return json.dumps(sorted((p["symbol"], int(p["sens"])) for p in poz))


def _principale(con, acum: int) -> dict:
    """analyst_id -> versiunea principală folosită de coordonator (coord-ctl-1) la cea mai recentă decizie din ultimele 24 h."""
    if not _tabel(con, "acad_decizii"):
        return {}
    out = {}
    for desk, surse in con.execute("SELECT desk, surse FROM acad_decizii WHERE model = 'coord-ctl-1' AND desk != '-' AND ts BETWEEN ? AND ? ORDER BY ts",
                                   (int(acum) - ZI, int(acum))):
        try:
            for rol, m in (json.loads(surse or "{}").get("folosite") or {}).items():
                out[f"{desk}-{rol}"] = m
        except Exception:                            # noqa: BLE001
            continue
    return out


def _ponderi_active(con) -> tuple[int, dict]:
    r = con.execute("SELECT versiune, ponderi FROM inf_politica WHERE stare = 'activa' ORDER BY versiune DESC LIMIT 1").fetchone()
    if not r:
        con.execute("INSERT OR IGNORE INTO inf_politica VALUES (0, ?, NULL, '{}', ?, NULL, 'activa')",
                    (int(time.time() * 1000), "politica inițială: versiunile principale ale rolurilor, fără ponderi pentru candidați"))
        return 0, {}
    return int(r[0]), json.loads(r[1] or "{}")


def _amesteca(Ib: dict, cand: dict) -> dict:
    """Intrările politicii: valorile rolului amestecate liniar între versiunea principală (1 − Σw) și candidați (w)."""
    if not cand:
        return Ib
    I = copy.deepcopy(Ib)
    for rol, lst in cand.items() if isinstance(cand, dict) else []:
        # Examen-2 acceptă mai multe ipoteze pe rol. Suma voturilor nu poate depăși 100%.
        lst = [(ic, w) for ic, w in lst if np.isfinite(w) and w > 0]
        total = sum(w for _, w in lst)
        if total > 1:
            lst = [(ic, w / total) for ic, w in lst]
        wb = max(0.0, 1.0 - total)
        if rol in co.SELECTIE:
            t = {sy: wb * se for sy, se in Ib["voturi"].get(rol, {}).items()}
            for Ic, w in lst:
                for sy, se in Ic["voturi"].get(rol, {}).items():
                    t[sy] = t.get(sy, 0.0) + w * se
            I["voturi"][rol] = t
        elif rol in ("R09", "R10", "R04", "R05"):
            k = {"R09": "pl", "R10": "ps", "R04": "cost", "R05": "fund"}[rol]
            keys = set(Ib[k]) | {s for Ic, _ in lst for s in Ic[k]}
            I[k] = {s: wb * Ib[k].get(s, 0.0) + sum(w * Ic[k].get(s, Ib[k].get(s, 0.0)) for Ic, w in lst) for s in keys}
        elif rol == "R08" and Ib["pstres"] is not None:
            I["pstres"] = wb * Ib["pstres"] + sum(w * (Ic["pstres"] if Ic["pstres"] is not None else Ib["pstres"]) for Ic, w in lst)
    return I


def _prov(con, T, emis):
    pe = con.execute("SELECT provenienta FROM acad_emiteri WHERE ts = ? AND h = ?", (int(T), HC)).fetchone()
    p = pe[0] if pe else "provenienta_neconfirmata"
    if emis >= T + H + HC * H or p != "shadow_prospectiv":
        return "replay" if p != "tardiv" else "tardiv"
    return "shadow_prospectiv" if emis <= T + H // 2 else "tardiv"


def _stiri_duplicate(con, T, F):
    """Voturile R06 din birouri diferite care vin din aceeași știre recepționată în ultimele 24 h."""
    if not _tabel(con, "news"):
        return []
    v = F[(F["rol"] == "R06") & (F["tip"] == "idee") & (F["symbol"] != "-")][["desk", "symbol"]].drop_duplicates()
    if v["desk"].nunique() < 2:
        return []
    nw = con.execute("SELECT id, symbols FROM news WHERE COALESCE(received_ts, avail_ts, ts) BETWEEN ? AND ?", (int(T) - ZI, int(T))).fetchall()
    desk_de = dict(zip(v["symbol"], v["desk"]))
    out = []
    for nid, syms in nw:
        m = sorted({desk_de[s] for s in (syms or "").split(",") if s in desk_de})
        if len(m) >= 2:
            out.append((int(T), "aceeasi_stire", str(nid), json.dumps(m)))
    return out


def _decizii_bara(con, T, emis, ponderi, versiune):
    F = pd.read_sql("SELECT analyst_id, model, desk, rol, symbol, sens, tip, valoare, ales FROM acad_prognoze WHERE ts = ? AND h = ?",
                    con, params=(int(T), HC))
    if F.empty:
        return 0
    act = pd.read_sql("SELECT analyst_id, model FROM acad_trials WHERE stare IN ('in_examinare', 'promovat_cercetare')", con)
    prov = _prov(con, T, emis)
    rows, prow = [], []
    for desk, Fd in F.groupby("desk"):
        Ib = co._intrari(Fd, desk)
        pb = co.decide_ctl(Ib)[0]
        rows.append((int(T), desk, "-", "-", "baza", co._eticheta(pb), json.dumps(pb, ensure_ascii=False), prov, None, None, "pending", int(emis)))
        cand_pol = {}
        for a, m in act[act["analyst_id"].str.startswith(desk + "-")].itertuples(index=False):
            if m.startswith("ctl") or not ((Fd["analyst_id"] == a) & (Fd["model"] == m)).any():
                continue
            rol = a.split("-")[1]
            Fc = Fd[~((Fd["analyst_id"] == a) & (Fd["model"] != m))]
            Ic = co._intrari(Fc, desk)
            pc = co.decide_ctl(Ic)[0]
            rows.append((int(T), desk, a, m, "cu", co._eticheta(pc), json.dumps(pc, ensure_ascii=False), prov, None, None, "pending", int(emis)))
            w = float(ponderi.get(f"{a}|{m}", 0.0))
            if w > 0:
                cand_pol.setdefault(rol, []).append((Ic, w))
        Ip = _amesteca(Ib, cand_pol)
        pp = co.decide_ctl(Ip)[0]
        prow.append((int(T), desk, versiune, co._eticheta(pp), json.dumps(pp, ensure_ascii=False), co._eticheta(pb),
                     int(_poz_key(pp) != _poz_key(pb)), prov, None, None, "pending", int(emis)))
    con.executemany("INSERT OR IGNORE INTO inf_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    con.executemany("INSERT OR IGNORE INTO inf_pol_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", prow)
    con.executemany("INSERT OR IGNORE INTO inf_duplicate VALUES (?,?,?,?)", _stiri_duplicate(con, T, F))
    return len(rows)


def _maturizeaza(con, acum):
    if not _tabel(con, "lab_scenarii"):
        return 0
    n = 0
    for tab, cols in (("inf_decizii", "ts, desk, analyst_id, model, varianta"), ("inf_pol_decizii", "ts, desk, versiune")):
        pend = con.execute(f"SELECT {cols}, pozitii FROM {tab} WHERE stare != 'complete' AND ts + ? <= ?", ((HC + 1) * H, int(acum))).fetchall()
        lab_cache = {}
        for r in pend:
            T = int(r[0])
            if T not in lab_cache:
                lab_cache[T] = {sy: (a, b) for sy, a, b in con.execute(
                    "SELECT symbol, net_long_pb, net_short_pb FROM lab_scenarii WHERE ts = ? AND h = ? AND net_long_pb IS NOT NULL", (T, HC))}
            e6 = lab_cache[T]
            poz = json.loads(r[-1] or "[]")
            net, k = co._rezultat(poz, e6, cheie="w_cio")
            st = "complete" if k >= len(poz) and e6 else ("partial" if k else "pending")
            if st == "pending":
                continue
            if tab == "inf_decizii":
                con.execute("UPDATE inf_decizii SET net_pb = ?, n_etichete = ?, stare = ? WHERE ts = ? AND desk = ? AND analyst_id = ? AND model = ? "
                            "AND varianta = ?", (net, k, st, *r[:5]))
            else:
                b = con.execute("SELECT pozitii FROM inf_decizii WHERE ts = ? AND desk = ? AND varianta = 'baza'", (T, r[1])).fetchone()
                nb = co._rezultat(json.loads(b[0] or "[]"), e6, cheie="w_cio")[0] if b else None
                con.execute("UPDATE inf_pol_decizii SET net_pb = ?, net_baza_pb = ?, stare = ? WHERE ts = ? AND desk = ? AND versiune = ?",
                            (net, nb, st, *r[:3]))
            n += 1
    return n


def _pereche(con, prov=("shadow_prospectiv",), *, acum=None) -> pd.DataFrame:
    q = ("SELECT c.ts, c.desk, c.analyst_id, c.model, c.decizie AS d_cu, b.decizie AS d_baza, c.pozitii AS p_cu, b.pozitii AS p_baza, "
         "c.net_pb AS cu, b.net_pb AS baza, c.provenienta FROM inf_decizii c JOIN inf_decizii b ON b.ts = c.ts AND b.desk = c.desk AND "
         "b.varianta = 'baza' WHERE c.varianta = 'cu' AND c.stare = 'complete' AND b.stare = 'complete'")
    q += " AND b.provenienta = c.provenienta AND c.net_pb IS NOT NULL AND b.net_pb IS NOT NULL"
    params = ()
    if acum is not None:
        q += " AND c.ts <= ? AND c.emis_la <= ? AND b.emis_la <= ?"
        params = (int(acum) - (HC + 1) * H, int(acum), int(acum))
    d = pd.read_sql(q, con, params=params)
    d = d[np.isfinite(d["cu"].astype(float)) & np.isfinite(d["baza"].astype(float))]
    return d[d["provenienta"].isin(prov)] if prov else d


def _boot(dz: np.ndarray, n: int, seed: int) -> tuple[float, float, float]:
    rng = np.random.default_rng(seed)
    m = rng.choice(dz, size=(n, len(dz)), replace=True).mean(axis=1)
    return float(np.quantile(m, 0.025)), float(np.quantile(m, 0.975)), float(min(1.0, 2 * min((m <= 0).mean(), (m >= 0).mean()) + 1 / n))


def examineaza(con, acum: int) -> dict:
    """O dată pe zi: examenul fiecărui candidat (zile prospective pereche), duplicatele, ponderile și revenirile."""
    zi = acum // ZI
    if con.execute("SELECT 1 FROM inf_examen WHERE zi = ? LIMIT 1", (zi,)).fetchone():
        return {"sarit": "examenul zilei există"}
    v0, pond = _ponderi_active(con)
    princ = _principale(con, acum)
    toate = _pereche(con, prov=None, acum=acum)
    d = toate[toate["provenienta"] == "shadow_prospectiv"].copy()
    rez = []
    for (a, m), g in toate.groupby(["analyst_id", "model"]):
        dup = None
        if princ.get(a) == m:
            dup = "este deja versiunea principală a rolului în firmă (coordonatorul o folosește cu pondere întreagă)"
        elif len(g) >= 24 and (g["p_cu"] == g["p_baza"]).mean() >= REGULI["duplicat_prag"]:
            dup = "duplicat al versiunii principale (aceleași poziții în ≥ 95% din bare)"
        gp = d[(d["analyst_id"] == a) & (d["model"] == m)]
        dz = (gp.assign(z=gp["ts"] // ZI).groupby("z").apply(lambda x: (x["cu"] - x["baza"]).sum(), include_groups=False)
              if len(gp) else pd.Series(dtype=float))
        r = {"analyst_id": a, "model": m, "zile": int(len(dz)), "dif": float(dz.mean()) if len(dz) else None, "ci": (None, None), "p": None,
             "duplicat": dup, "bare_total": int(len(g)), "bare_schimbate": int((g["p_cu"] != g["p_baza"]).sum())}
        if len(dz) >= REGULI["min_zile"]:
            lo, hi, p = _boot(dz.to_numpy(float), REGULI["bootstrap"], zlib.crc32(f'{a}|{m}'.encode()))
            r["ci"], r["p"] = (lo, hi), p
        rez.append(r)
    # perechi de candidați ai aceluiași analist cu aceleași decizii: numai primul contează
    for a, g in toate.groupby("analyst_id"):
        ms = sorted(g["model"].unique())
        for i, m1 in enumerate(ms):
            for m2 in ms[i + 1:]:
                x = g[g["model"] == m1].set_index("ts")["p_cu"]
                y = g[g["model"] == m2].set_index("ts")["p_cu"]
                j = x.index.intersection(y.index)
                if len(j) >= 24 and (x[j] == y[j]).mean() >= REGULI["duplicat_prag"]:
                    for r in rez:
                        if r["analyst_id"] == a and r["model"] == m2 and not r["duplicat"]:
                            r["duplicat"] = f"vot duplicat cu {m1} (același analist, aceleași poziții în ≥ 95% din bare)"
    # Holm pe candidații cu examen în ziua aceasta
    te = sorted([r for r in rez if r["p"] is not None and not r["duplicat"]], key=lambda r: r["p"])
    k = len(te)
    mx = 0.0
    for i, r in enumerate(te):
        mx = max(mx, min(1.0, (k - i) * r["p"]))
        r["p_holm"] = mx
    nou = dict(pond)
    trec = 0
    motive = []
    for r in rez:
        cheie = f"{r['analyst_id']}|{r['model']}"
        w = float(pond.get(cheie, 0.0))
        picat, urm = None, None
        if r["duplicat"]:
            picat = r["duplicat"]
        elif r["zile"] < REGULI["min_zile"]:
            picat, urm = f"zile prospective pereche {r['zile']} din {REGULI['min_zile']}", (zi + REGULI["min_zile"] - r["zile"]) * ZI
        elif r["ci"][0] is None or r["ci"][0] <= 0:
            picat, urm = f"limita inferioară a intervalului {r['ci'][0]:+.2f} pb/zi ≤ 0", (zi + 1) * ZI
        elif r.get("p_holm", 1.0) > REGULI["alfa"]:
            picat, urm = f"p Holm {r['p_holm']:.3f} > {REGULI['alfa']}", (zi + 1) * ZI
        # regresia: ultimele 7 zile prospective sub 0 → ponderea revine cu un pas (versiune nouă, motivul scris)
        gp = d[(d["analyst_id"] == r["analyst_id"]) & (d["model"] == r["model"])]
        ult = gp[gp["ts"] >= (zi - REGULI["regresie_zile"]) * ZI]
        if w > 0 and len(ult) and (ult["cu"] - ult["baza"]).sum() < 0:
            nou[cheie] = max(0.0, w - REGULI["pas_pondere"])
            motive.append(f"revenire {cheie}: {w:.2f} → {nou[cheie]:.2f} (ultimele {REGULI['regresie_zile']} zile sub firmă)")
        elif picat is None:
            ultima = con.execute("SELECT MAX(creat_la) FROM inf_politica WHERE ponderi LIKE ?", (f'%"{cheie}"%',)).fetchone()[0]
            # Trecerea timpului nu este o nouă dovadă. Între două creșteri cerem zile noi,
            # deja mature, în care aportul pereche a rămas pozitiv.
            noi = gp[gp["ts"] > int(ultima or 0)]
            zile_noi = (noi["ts"] // ZI).nunique()
            if ultima and (zile_noi < REGULI["reevaluare_zile"] or (noi["cu"] - noi["baza"]).sum() <= 0):
                picat, urm = f"aport nou insuficient după ultima creștere ({zile_noi} zile)", (zi + 1) * ZI
            elif not ultima or acum - int(ultima) >= REGULI["reevaluare_zile"] * ZI:
                nou[cheie] = min(REGULI["pondere_max"], w + REGULI["pas_pondere"])
                motive.append(f"pondere {cheie}: {w:.2f} → {nou[cheie]:.2f} ({r['zile']} zile, IC [{r['ci'][0]:+.2f}, {r['ci'][1]:+.2f}] pb/zi, "
                              f"p Holm {r['p_holm']:.3f})")
            else:
                picat, urm = "așteaptă termenul de reevaluare al pasului anterior", int(ultima) + REGULI["reevaluare_zile"] * ZI
        trec += int(picat is None)
        con.execute("INSERT OR IGNORE INTO inf_examen VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (zi, r["analyst_id"], r["model"], r["zile"], r["dif"], r["ci"][0], r["ci"][1], r["p"], r.get("p_holm"), r["duplicat"], picat,
                     urm, float(nou.get(cheie, 0.0))))
    nou = {k: v for k, v in nou.items() if v > 0}
    if nou != pond:
        con.execute("UPDATE inf_politica SET stare = 'inlocuita' WHERE versiune = ?", (v0,))
        con.execute("INSERT INTO inf_politica VALUES (?,?,?,?,?,?, 'activa')",
                    (v0 + 1, acum, v0, json.dumps(nou), "; ".join(motive), acum + REGULI["reevaluare_zile"] * ZI))
    con.commit()
    return {"examinati": len(rez), "trec": trec, "versiune_noua": nou != pond}


def actualizeaza_nivel(con, acum: int) -> dict:
    """`acad_stare.influenta` calculat (înlocuiește constanta „niciuna”)."""
    if not _tabel(con, "acad_stare"):
        return {}
    _, pond = _ponderi_active(con)
    pol = {k.split("|")[0] for k, w in pond.items() if w > 0}
    princ = _principale(con, acum)
    decisiv = set()
    if _tabel(con, "acad_decizii_fara"):
        decisiv = {f"{d}-{r}" for d, r in con.execute("SELECT DISTINCT desk, rol FROM acad_decizii_fara WHERE model = 'coord-ctl-1' AND schimbat = 1 "
                                                       "AND ts >= ? AND rol NOT LIKE 'dublu%'", (acum - ZI,))}
    cont = set()
    if _tabel(con, "pm_propuneri") and _tabel(con, "pm_decizii"):
        cont = {r[0] for r in con.execute("SELECT DISTINCT p.desk FROM pm_propuneri p JOIN pm_decizii d ON d.decizie_id = p.decizie_id "
                                          "WHERE d.cont = 'firma:regula-simpla' AND d.ts >= ?", (acum - ZI,))}
    exp = {r[0] for r in con.execute("SELECT DISTINCT analyst_id FROM inf_decizii WHERE varianta = 'cu' AND ts >= ?", (acum - 2 * ZI,))}
    cer = {r[0] for r in con.execute("SELECT DISTINCT t.analyst_id FROM acad_trials t WHERE t.stare IN ('in_examinare', 'promovat_cercetare') "
                                     "AND t.model NOT LIKE 'ctl%' AND EXISTS (SELECT 1 FROM acad_stare s WHERE s.analyst_id = t.analyst_id "
                                     "AND s.ultima_prognoza >= ?)", (acum - 2 * ZI,))}   # încercare în examen care și emite
    niv = {}
    for (a,) in con.execute("SELECT analyst_id FROM acad_stare").fetchall():
        desk = a.split("-")[0]
        if a in princ and a in decisiv and desk in cont:
            niv[a] = f"ordin_simulat:{princ[a]}"
        elif a in princ:
            niv[a] = f"politica_simulata:{princ[a]}"
        elif a in pol:
            w = max(v for k, v in pond.items() if k.startswith(a + "|"))
            niv[a] = f"politica_simulata:pol-acad:{w:.2f}"
        elif a in exp:
            niv[a] = "experiment_virtual"
        elif a in cer:
            niv[a] = "cercetare"
        else:
            niv[a] = "niciuna"
    con.executemany("UPDATE acad_stare SET influenta = ? WHERE analyst_id = ?", [(v, a) for a, v in niv.items()])
    out = {}
    for v in niv.values():
        k = v.split(":")[0]
        out[k] = out.get(k, 0) + 1
    return out


def poarta_bani_reali() -> dict:
    try:
        from pariuai import config
        s = config.load()
        mod = s.get("mod")
    except Exception as e:                       # noqa: BLE001
        return {"inchisa": None, "motiv": f"setările nu pot fi citite: {e}"}
    return {"inchisa": mod != "real", "mod": mod, "motiv": ("nicio cale de la academie la ordinele motorului; trecerea pe capital real "
                                                           "rămâne decizia separată a proprietarului")}


def pas(con, acum: int | None = None, emis: int | None = None) -> dict:
    acum = int(acum if acum is not None else time.time() * 1000)
    emis = int(emis if emis is not None else acum)
    if not (_tabel(con, "acad_prognoze") and _tabel(con, "acad_trials") and _tabel(con, "acad_bare")):
        return {"sarit": "academia nu are încă date"}
    con.executescript(SCHEMA)
    versiune, pond = _ponderi_active(con)
    ult = con.execute("SELECT MAX(ts) FROM inf_decizii").fetchone()[0]
    jos = int(ult) if ult is not None else int(acum) - BACKFILL_ZILE * ZI
    bare = [r[0] for r in con.execute("SELECT ts FROM acad_bare WHERE ts > ? ORDER BY ts LIMIT ?", (jos, MAX_BARE_PAS)).fetchall()]
    n = 0
    for T in bare:                                    # o tranzacție scurtă pe bară: motorul nu așteaptă după cercetare
        n += _decizii_bara(con, T, emis, pond, versiune)
        con.commit()
    m = _maturizeaza(con, acum)
    con.commit()
    ex = examineaza(con, acum) if len(bare) < MAX_BARE_PAS else {"amanat": "restanță de bare: examenul zilei rulează după recuperare"}
    niv = actualizeaza_nivel(con, acum)
    con.execute("INSERT OR REPLACE INTO inf_puls VALUES ('puls', ?, ?)", (json.dumps({"bare": len(bare), "decizii": n, "maturizate": m,
                                                                                    "niveluri": niv}), acum))
    con.commit()
    return {"bare": len(bare), "decizii": n, "maturizate": m, "examen": ex, "niveluri": niv}


def sumar(con, acum: int | None = None) -> dict:
    """Pentru pagină și API: nivelul exact pe analist, politica activă, examenul, duplicatele, schimbările de pondere."""
    acum = int(acum if acum is not None else time.time() * 1000)
    if not _tabel(con, "inf_politica"):
        return {"pornit": False, "mesaj": "influența se calculează la primul pas după instalare"}
    v, pond = _ponderi_active(con)
    vers = [dict(zip(("versiune", "creat_la", "parinte", "ponderi", "motiv", "reevaluare_la", "stare"), r)) for r in con.execute(
        "SELECT * FROM inf_politica ORDER BY versiune DESC LIMIT 10")]
    zi = con.execute("SELECT MAX(zi) FROM inf_examen").fetchone()[0]
    ex = pd.read_sql("SELECT * FROM inf_examen WHERE zi = ?", con, params=(zi,)) if zi is not None else pd.DataFrame()
    niv = {r[0]: r[1] for r in con.execute("SELECT COALESCE(influenta, 'niciuna'), COUNT(*) FROM acad_stare GROUP BY 1")}
    pp = con.execute("SELECT COUNT(*), SUM(schimbat), SUM(CASE WHEN stare = 'complete' THEN 1 ELSE 0 END), SUM(net_pb), SUM(net_baza_pb) "
                     "FROM inf_pol_decizii WHERE versiune = ? AND provenienta = 'shadow_prospectiv'", (v,)).fetchone()
    exp = con.execute("SELECT COUNT(DISTINCT analyst_id || '|' || model), COUNT(*) FROM inf_decizii WHERE varianta = 'cu'").fetchone()
    picat = ex["criteriu_picat"].fillna("trece").map(lambda s: s.split(" ")[0] + " " + " ".join(s.split(" ")[1:3])).value_counts().to_dict() if len(ex) else {}
    return {
        "pornit": True, "versiune": VERSIUNE, "reguli": REGULI, "politica_activa": v, "ponderi": pond, "versiuni": vers,
        "niveluri": niv, "nivel_nota": ("nivelurile: cercetare (încercare în examen) → experiment virtual (firma cu / fără el, pe aceleași "
                                        "bare) → politică simulată (versiunea principală folosită de coordonatorul biroului, sau pondere > 0 în "
                                        "pol-acad) → ordin simulat (fără rol, decizia biroului se schimbă, iar biroul are propuneri în contul "
                                        "virtual al firmei, pm_*). Contul motorului (hârtia aplicației) nu e atins de academie."),
        "experimente": {"candidati": exp[0], "decizii": exp[1]},
        "politica_prospectiv": {"bare_birou": pp[0] or 0, "pozitie_schimbata": pp[1] or 0,
                                "pondere_schimbata_pozitie_egala": None if not pond else (pp[0] or 0) - (pp[1] or 0),
                                "maturizate": pp[2] or 0, "net_pb": pp[3], "net_firma_baza_pb": pp[4]},
        "examen_zi": zi, "examinati": int(len(ex)), "trec": int((ex["criteriu_picat"].isna()).sum()) if len(ex) else 0,
        "criterii_picate": picat,
        "candidati": ex.sort_values(["zile", "dif_pb_zi"], ascending=False).head(400).replace({np.nan: None}).to_dict("records") if len(ex) else [],
        "duplicate": {r[0]: r[1] for r in con.execute("SELECT tip, COUNT(*) FROM inf_duplicate GROUP BY 1")},
        "poarta_bani_reali": poarta_bani_reali(),
    }
