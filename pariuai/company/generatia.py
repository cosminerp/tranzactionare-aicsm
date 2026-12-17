"""Prima generație de specialiști (mandatul 08 M4–M6, mandatul 09 §B; sesiunea principală, 11.12.2026). Versiunea `gen-1`.

Patru specialiști în UMBRĂ emit ÎNAINTE de rezultat, pe aceleași fotografii ca „Cine urmează?” (uf_evenimente /
uf_prognoze / uf_baze, aceleași bare și aceleași praguri θ), din aceeași coadă (`pas` din coordonator, după „Cine
urmează?” și registrul greșelilor) și cu aceleași date. Influența asupra ordinelor și a contului real = ZERO: nimic de
aici nu trimite ordine; contul real rămâne decizia distinctă a proprietarului.

  activitate  P(ținta atinge pragul ±θ în h ore, în ORICE sens). Reperul scris în `ref_r2` este R1 = frecvența obișnuită
              a țintei (uf_baze; numele coloanei e istoric). R2 din examen (validare_urmeaza `proprie_factor`: z-ul
              rezidual al țintei × factorul comun) e ALT predictor și se compară separat (lucrarea `r2_comparatie`, mandatul 10 §2.4).
  directie    P(sus | mișcare). Evaluat pe TOATE oportunitățile (și abținerile): Brier condiționat pe rezultatele cu
              mișcare. Propune un sens numai cu marjă; altfel se abține. NU inversează automat un semnal care pierde.
  stire_noua  emite la PRIMA recepție a unei povești (stiri_poveste cu polaritate, stiri_stare: aprobat / respins /
              amânat), chiar dacă prețul încă nu s-a mișcat: P(activitate) pe piețele numite. Tonul NU e direcție.
              Candidatul Qwen rămâne „indisponibil” cât timp extragerea nu are rezultat validat.
  executie    P(mai există avantaj la prima cotație executabilă după emitere), pentru fiecare afirmație afișată de
              firmă și fiecare propunere a specialistului de direcție; comparat cu intrarea întârziată cu o bară
              (comision + alunecare 16 pb, spreadul median, funding).

Reguli: fără viitor (antrenare numai pe rezultatele mature în timpul pieței: ts + (h + 1) h ≤ momentul emiterii);
reantrenare o dată pe zi; o emitere = o cheie (candidat, cheie, simbol, h) → reluarea aceluiași eveniment sau repornirea
lasă o singură instanță (INSERT OR IGNORE); un singur planificator acordă locurile (pilot: 4 locuri, cel mult 2
descendenți pe părinte); proveniența: `shadow_prospectiv` numai dacă emiterea are loc în 30 de minute de la T, altfel
`replay` (reluarea nu e dovadă). Orizontul principal preînregistrat: h = 3 (1 și 6 sunt exploratorii)."""
from __future__ import annotations

import hashlib
import json
import time

import numpy as np
import pandas as pd

H = 3_600_000
ZI = 24 * H
VERSIUNE = "gen-1"
REGULI = {"versiune": VERSIUNE, "orizont_principal": 3, "orizonturi": [1, 3, 6], "locuri": 4, "max_descendenti": 2,
          "prospectiv_ms": 30 * 60_000, "fereastra_antrenare_zile": 30, "reantrenare_ms": ZI, "min_antrenare": 200,
          "max_evenimente_pas": 40, "max_stiri_pas": 200, "cost_fix_pb": 16.0, "spread_implicit": 0.0005,
          "marja_directie": 0.10, "prag_activitate": 0.50, "lambda": 1.0, "theta_min": 0.003, "fereastra_vol": 168}
PREINREGISTRARE = ("Orizontul principal h = 3 (fixat la 11.12.2026, înainte de orice rezultat al generației); h = 1 și 6 sunt "
                   "exploratorii. Metrici: Brier și calibrare (activitate, direcție), acoperire, întârziere, net USD/zi pe "
                   "aceleași oportunități, rotație, scădere maximă; valoarea unui specialist = diferența la excluderea lui. "
                   "Examen numai pe emiteri prospective, pe blocuri de zile.")

SPECIALISTI = [
    {"cand_id": "G1-ACT", "familie": "activitate", "parinte": "R1",
     "ipoteza": "Mișcarea țintei după șocul sursei (în orice sens) se prezice mai bine decât frecvența ei obișnuită (R1) și decât "
                "dinamica ei proprie × factorul comun (R2, din examen) din "
                "pragul θ, mărimea șocului, factorul comun și mișcarea proprie a țintei în bara declanșatorului.",
     "criteriu": "respins dacă Brier(activitate) ≥ min(Brier R1, Brier R2) pe h = 3, pe ≥ 10 zile prospective, sau dacă excluderea lui nu "
                 "schimbă netul organizației"},
    {"cand_id": "G1-DIR", "familie": "directie", "parinte": "Cine urmează? (uf-relații)",
     "ipoteza": "Condiționat de mișcare, sensul se prezice mai bine decât raportul relației (fluxul existent) din sensul "
                "sursei, factorul comun și mișcarea proprie a țintei.",
     "criteriu": "respins dacă Brier condiționat ≥ cel al fluxului pe h = 3, pe ≥ 10 zile prospective, sau netul propunerilor "
                 "după cost ≤ 0"},
    {"cand_id": "G1-STI", "familie": "stire_noua", "parinte": "vocea știri (prima poveste)",
     "ipoteza": "La prima recepție a unei povești, piețele numite se mișcă peste pragul lor obișnuit mai des decât R1, iar "
                "starea faptului (aprobat / respins / amânat, negare, corecție) schimbă probabilitatea.",
     "criteriu": "respins dacă Brier(activitate) ≥ Brier(R1 al știrilor) pe aceleași piețe și ore, pe ≥ 10 zile prospective"},
    {"cand_id": "G1-EXE", "familie": "executie", "parinte": "registrul greșelilor (mișcare consumată)",
     "ipoteza": "Avantajul unei afirmații se mai poate prinde la prima cotație executabilă numai dacă ținta nu și-a "
                "consumat deja mișcarea în bara declanșatorului; o întârziere de o bară îl pierde.",
     "criteriu": "respins dacă Brier(avantaj) ≥ frecvența obișnuită a avantajului sau dacă filtrarea după el nu "
                 "îmbunătățește netul afirmațiilor după cost"},
]
QWEN = {"cand_id": "G1-STI-QWEN", "familie": "stire_noua", "parinte": "G1-STI",
        "ipoteza": "Extragerea faptului cu Qwen3-4B (entitate, stare, referință textuală verificată) îmbunătățește specialistul "
                   "de știri față de reperul pe reguli (stiri_stare).",
        "criteriu": "indisponibil până când extragerea trece testele (JSON valid, referință verificată, negații corecte)"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS gen_candidati (cand_id TEXT PRIMARY KEY, familie TEXT, parinte TEXT, generatie INTEGER, ipoteza TEXT,
  versiune_date TEXT, versiune_model TEXT, semnatura TEXT UNIQUE, resurse TEXT, stare TEXT, cohorta TEXT, criteriu_respingere TEXT,
  seed INTEGER, creat_la INTEGER, stare_la INTEGER, motiv TEXT);
CREATE TABLE IF NOT EXISTS gen_locuri (loc INTEGER PRIMARY KEY, cand_id TEXT UNIQUE, acordat_la INTEGER);
CREATE TABLE IF NOT EXISTS gen_emisii (cand_id TEXT, cheie TEXT, symbol TEXT, h INTEGER, ts_bara INTEGER, t_receptie INTEGER, emis_la INTEGER,
  provenienta TEXT, p REAL, ref_r2 REAL, ref_flux REAL, sens INTEGER, actiune TEXT, cunoscut TEXT, model_ts INTEGER,
  PRIMARY KEY (cand_id, cheie, symbol, h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS gen_rezultate (cand_id TEXT, cheie TEXT, symbol TEXT, h INTEGER, matur_la INTEGER, y INTEGER, clasa INTEGER,
  r_pb REAL, net_pb REAL, net_intarziat_pb REAL, scris_la INTEGER, PRIMARY KEY (cand_id, cheie, symbol, h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS gen_modele (cand_id TEXT, h INTEGER, antrenat_ts INTEGER, n INTEGER, coef TEXT, scris_la INTEGER,
  PRIMARY KEY (cand_id, h, antrenat_ts)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS gen_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER);
CREATE INDEX IF NOT EXISTS ix_gen_em_ts ON gen_emisii (cand_id, ts_bara);
"""


# ------------------------------------------------------------------------------------------------ registrul candidaților
def semnatura(spec: dict) -> str:
    """Semnătura stabilă a ipotezei: familie, ipoteză, versiunea modelului și a regulilor (fără ID și fără timp)."""
    s = json.dumps({"familie": spec["familie"], "ipoteza": spec["ipoteza"], "model": VERSIUNE,
                    "reguli": {k: REGULI[k] for k in sorted(REGULI)}}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def _tabel(con, nume) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nume,)).fetchone() is not None


def _qwen_valid(con) -> tuple:
    """Qwen e disponibil numai dacă extragerea are un rezultat validat (scris de executantul de lucrări)."""
    try:
        import os
        from pathlib import Path
        p = Path(os.environ.get("AITRADING_LUCRU") or Path(__file__).resolve().parents[3] / "AITrading_lucru") / "modele" / "rezultate_qwen.json"
        if not p.exists():
            return False, "nicio rulare a extragerii Qwen încă"
        d = json.loads(p.read_text(encoding="utf-8"))
        if d.get("stare") != "gata":
            return False, f"extragerea Qwen: {d.get('motiv') or d.get('stare')}"
        def frac(x):
            a, b = str(x).split("/")
            return int(a) / max(int(b), 1)
        ok = frac(d["json_valid"]) >= 0.98 and frac(d["referinta_valida"]) >= 0.95 and frac(d["tip_corect_pe_test"]) >= 0.8
        return ok, (f"model {d.get('depozit')}@{str(d.get('revizie'))[:12]} {d.get('fisier')}; JSON {d['json_valid']}, referință "
                    f"{d['referinta_valida']}, tip {d['tip_corect_pe_test']}" + ("" if ok else " — sub pragul de trecere"))
    except Exception as e:                                       # noqa: BLE001
        return False, f"rezultatul Qwen nu se poate citi: {repr(e)[:120]}"


def inregistreaza(con, acum: int) -> None:
    """Candidații primei generații (idempotent): aceeași semnătură = același candidat, chiar după repornire."""
    for s in SPECIALISTI + [QWEN]:
        con.execute("INSERT OR IGNORE INTO gen_candidati VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (s["cand_id"], s["familie"], s["parinte"], 1, s["ipoteza"], "uf_* + news + candles (fotografia de la T)",
                     VERSIUNE, semnatura(s), "procesor, < 2 s pe pas", "propus", "G1-pilot", s["criteriu"], 7, int(acum), int(acum), None))
    ok, motiv = _qwen_valid(con)
    st = con.execute("SELECT stare FROM gen_candidati WHERE cand_id = ?", (QWEN["cand_id"],)).fetchone()[0]
    if not ok and st != "indisponibil":
        con.execute("UPDATE gen_candidati SET stare = 'indisponibil', stare_la = ?, motiv = ? WHERE cand_id = ?", (int(acum), motiv, QWEN["cand_id"]))
    elif ok and st == "indisponibil":
        con.execute("UPDATE gen_candidati SET stare = 'propus', stare_la = ?, motiv = ? WHERE cand_id = ?", (int(acum), motiv, QWEN["cand_id"]))
    else:
        con.execute("UPDATE gen_candidati SET motiv = ? WHERE cand_id = ?", (motiv, QWEN["cand_id"]))


def planifica(con, acum: int) -> list:
    """Singurul planificator de locuri: acordă locurile libere candidaților propuși, în ordinea înregistrării, cel mult
    REGULI['locuri'] simultan și cel mult REGULI['max_descendenti'] descendenți activi pe același părinte."""
    ocupate = {r[0] for r in con.execute("SELECT cand_id FROM gen_locuri")}
    liber = [i for i in range(REGULI["locuri"]) if con.execute("SELECT 1 FROM gen_locuri WHERE loc = ?", (i,)).fetchone() is None]
    propusi = con.execute("SELECT cand_id, parinte FROM gen_candidati WHERE stare = 'propus' ORDER BY creat_la, cand_id").fetchall()
    for cid, par in propusi:
        if not liber or cid in ocupate:
            continue
        n_par = con.execute("SELECT COUNT(*) FROM gen_candidati c JOIN gen_locuri l ON l.cand_id = c.cand_id WHERE c.parinte = ?", (par,)).fetchone()[0]
        if n_par >= REGULI["max_descendenti"]:
            continue
        loc = liber.pop(0)
        con.execute("INSERT INTO gen_locuri VALUES (?,?,?)", (loc, cid, int(acum)))
        con.execute("UPDATE gen_candidati SET stare = 'activ_umbra', stare_la = ? WHERE cand_id = ?", (int(acum), cid))
        ocupate.add(cid)
    return sorted(ocupate)


# ------------------------------------------------------------------------------------------------ modelul comun (logistic)
def _logit(p):
    p = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def _fit(X, y, lam=1.0, it=25):
    """Regresie logistică cu penalizare L2 (Newton); fără dependențe în plus."""
    X = np.column_stack([np.ones(len(X)), X])
    w = np.zeros(X.shape[1])
    R = lam * np.eye(X.shape[1])
    R[0, 0] = 0
    for _ in range(it):
        p = 1 / (1 + np.exp(-np.clip(X @ w, -30, 30)))
        g = X.T @ (p - y) + R @ w
        Hs = (X * (p * (1 - p))[:, None]).T @ X + R
        try:
            d = np.linalg.solve(Hs, g)
        except np.linalg.LinAlgError:
            break
        w -= d
        if np.abs(d).max() < 1e-6:
            break
    return w


def _prob(w, X):
    X = np.column_stack([np.ones(len(X)), X])
    return 1 / (1 + np.exp(-np.clip(X @ np.asarray(w), -30, 30)))


# ------------------------------------------------------------------------------------------------ fotografiile comune
def _inchideri(con, simboluri, momente) -> dict:
    """Închiderile (c) la momentele cerute, pentru simbolurile cerute: {(symbol, ts): c}."""
    if not simboluri or not momente:
        return {}
    qs, qt = ",".join("?" * len(simboluri)), ",".join("?" * len(momente))
    d = con.execute(f"SELECT symbol, ts, c FROM candles WHERE symbol IN ({qs}) AND ts IN ({qt})", [*simboluri, *[int(x) for x in momente]]).fetchall()
    return {(s, int(t)): float(c) for s, t, c in d}


def _randuri_uf(con, evenimente: pd.DataFrame) -> pd.DataFrame:
    """Rândurile (eveniment, țintă, h) cu tot ce se știa la T: fluxul, R1, pragul, șocul sursei, factorul, mișcarea țintei."""
    if evenimente.empty:
        return pd.DataFrame()
    ids = list(evenimente["event_id"])
    q = ",".join("?" * len(ids))
    p = pd.read_sql(f"SELECT event_id, tinta, h, p_sus, p_jos, p_fara, prag_pb FROM uf_prognoze WHERE event_id IN ({q})", con, params=ids)
    if p.empty:
        return p
    p = p.merge(evenimente[["event_id", "ts", "t_emitere", "sursa", "sens", "z", "factor_pb", "versiune_relatii", "provenienta"]], on="event_id")
    vers = sorted(set(p["versiune_relatii"].dropna()))
    if vers:
        qv = ",".join("?" * len(vers))
        b = pd.read_sql(f"SELECT versiune AS versiune_relatii, tinta, h, b_sus, b_jos FROM uf_baze WHERE versiune IN ({qv})", con, params=vers)
        p = p.merge(b, on=["versiune_relatii", "tinta", "h"], how="left")
    else:
        p["b_sus"], p["b_jos"] = np.nan, np.nan
    p["b_sus"] = p["b_sus"].fillna(p["p_sus"])
    p["b_jos"] = p["b_jos"].fillna(p["p_jos"])
    # mișcarea proprie a țintei în bara declanșatorului (cunoscută la T = ts + 1 h), în unități de prag
    momente = sorted(set(p["ts"]) | set(p["ts"] - H))
    cl = _inchideri(con, sorted(set(p["tinta"])), momente)
    r = [(cl.get((t, int(ts))), cl.get((t, int(ts) - H))) for t, ts in zip(p["tinta"], p["ts"])]
    p["mt_pb"] = [((a / b - 1) * 1e4) if a and b else 0.0 for a, b in r]
    return p


def _num(p: pd.DataFrame) -> pd.DataFrame:
    p = p.copy()
    for c in ("p_sus", "p_jos", "b_sus", "b_jos", "prag_pb", "z", "factor_pb", "mt_pb", "sens", "h", "d"):
        if c in p:
            p[c] = pd.to_numeric(p[c], errors="coerce").fillna(0.0).astype(float)
    return p


def _arr(*cols) -> np.ndarray:
    return np.nan_to_num(np.column_stack([np.asarray(c, dtype=float) for c in cols]), nan=0.0, posinf=0.0, neginf=0.0)


def _X_activ(p: pd.DataFrame) -> np.ndarray:
    p = _num(p)
    a0 = (p["b_sus"] + p["b_jos"]).clip(0.01, 0.99)
    a1 = (p["p_sus"] + p["p_jos"]).clip(0.01, 0.99)
    return _arr(*[_logit(a0), _logit(a1), np.abs(p["mt_pb"]) / p["prag_pb"].clip(lower=1), np.log(p["prag_pb"].clip(lower=1)),
                            np.abs(p["z"]), np.abs(p["factor_pb"]) / 100.0])


def _X_dir(p: pd.DataFrame) -> np.ndarray:
    p = _num(p)
    f = (p["p_sus"] / (p["p_sus"] + p["p_jos"]).clip(lower=1e-6)).clip(0.01, 0.99)
    b = (p["b_sus"] / (p["b_sus"] + p["b_jos"]).clip(lower=1e-6)).clip(0.01, 0.99)
    return _arr(*[_logit(f), _logit(b), p["sens"].astype(float), (p["mt_pb"] / p["prag_pb"].clip(lower=1)).clip(-5, 5),
                            np.sign(p["factor_pb"]) * np.minimum(np.abs(p["factor_pb"]) / 100.0, 3)])


def _X_exe(p: pd.DataFrame) -> np.ndarray:
    p = _num(p)
    d = p["d"].astype(float)
    return _arr(*[(d * p["mt_pb"] / p["prag_pb"].clip(lower=1)).clip(-5, 5), np.abs(p["mt_pb"]) / p["prag_pb"].clip(lower=1),
                            np.log(p["prag_pb"].clip(lower=1)), np.abs(p["z"]), p["h"].astype(float)])


def _antrenare(con, cand_id: str, h: int, la_ms: int, construieste) -> list | None:
    """Coeficienții valabili la `la_ms`: ultimul model antrenat cu cel mult o zi înainte; altfel antrenează acum, NUMAI pe
    rândurile mature în timpul pieței (ts + (h + 1) h ≤ la_ms) din ultimele REGULI['fereastra_antrenare_zile'] zile."""
    t_ant = (int(la_ms) // REGULI["reantrenare_ms"]) * REGULI["reantrenare_ms"]
    r = con.execute("SELECT coef FROM gen_modele WHERE cand_id = ? AND h = ? AND antrenat_ts = ?", (cand_id, h, t_ant)).fetchone()
    if r:
        return json.loads(r[0]) if r[0] else None
    X, y = construieste(t_ant, h)
    w = None
    if X is not None and len(y) >= REGULI["min_antrenare"] and 0 < y.mean() < 1:
        w = _fit(X, y, REGULI["lambda"]).tolist()
    con.execute("INSERT OR REPLACE INTO gen_modele VALUES (?,?,?,?,?,?)", (cand_id, h, t_ant, int(0 if y is None else len(y)),
                                                                        json.dumps(w) if w else None, int(time.time() * 1000)))
    return w


def _istoric_uf(con, t_ant: int, h: int) -> pd.DataFrame:
    t0 = t_ant - REGULI["fereastra_antrenare_zile"] * ZI
    ev = pd.read_sql("SELECT event_id, ts, t_emitere, sursa, sens, z, factor_pb, versiune_relatii, provenienta FROM uf_evenimente "
                     "WHERE ts >= ? AND ts + ? <= ?", con, params=(t0, (h + 1) * H, t_ant))
    if ev.empty:
        return pd.DataFrame()
    p = _randuri_uf(con, ev)
    if p.empty:
        return p
    p = p[p["h"] == h]
    ids = sorted(set(p["event_id"]))
    q = ",".join("?" * len(ids))
    rz = pd.read_sql(f"SELECT event_id, tinta, h, clasa, prima_ora, r_pb FROM uf_rezultate WHERE h = ? AND event_id IN ({q})", con, params=[h, *ids])
    return p.merge(rz, on=["event_id", "tinta", "h"])


# ------------------------------------------------------------------------------------------------ costul (aceleași reguli)
def _spread(con, simboluri, pana_la: int) -> dict:
    if not simboluri or not _tabel(con, "inregistrari"):
        return {}
    q = ",".join("?" * len(simboluri))
    d = pd.read_sql(f"SELECT symbol, spread FROM inregistrari WHERE spread >= 0 AND ts <= ? AND ts >= ? AND symbol IN ({q})", con,
                    params=[int(pana_la), int(pana_la) - 14 * ZI, *simboluri])
    return d.groupby("symbol")["spread"].median().to_dict() if not d.empty else {}


def _funding(con, sym: str, t0: int, t1: int) -> float:
    """Fundingul plătit de o poziție LONG între t0 și t1 (fracție; SHORT primește semnul opus), din ratele orare înregistrate."""
    if not _tabel(con, "funding"):
        return 0.0
    r = con.execute("SELECT SUM(rate) FROM funding WHERE symbol = ? AND ts > ? AND ts <= ?", (sym, int(t0), int(t1))).fetchone()[0]
    return float(r or 0.0)


# ------------------------------------------------------------------------------------------------ specialiștii
def _prov(ts_bara: int, emis: int) -> str:
    return "shadow_prospectiv" if int(emis) <= int(ts_bara) + H + REGULI["prospectiv_ms"] else "replay"


def _noi_uf(con, cand_id: str, n: int) -> pd.DataFrame:
    """Evenimentele încă neprocesate de specialist: ÎNTÂI cele proaspete (bara declanșatorului în ultimele 2 ore: altfel
    emiterea prospectivă ar aștepta după reluarea istoricului), apoi restanța, de la cel mai vechi."""
    sel = ("SELECT e.event_id, e.ts, e.t_emitere, e.sursa, e.sens, e.z, e.factor_pb, e.versiune_relatii, e.provenienta, e.afisate "
           "FROM uf_evenimente e WHERE NOT EXISTS (SELECT 1 FROM gen_emisii g WHERE g.cand_id = ? AND g.cheie = e.event_id) ")
    ult = con.execute("SELECT MAX(ts) FROM uf_evenimente").fetchone()[0] or 0
    noi = pd.read_sql(sel + "AND e.ts >= ? ORDER BY e.ts DESC LIMIT ?", con, params=(cand_id, int(ult) - 2 * H, int(n)))
    rest = pd.read_sql(sel + "AND e.ts < ? ORDER BY e.ts LIMIT ?", con, params=(cand_id, int(ult) - 2 * H, max(int(n) - len(noi), 0)))
    return pd.concat([noi, rest], ignore_index=True) if len(rest) else noi


def _scrie(con, rows: list) -> int:
    con.executemany("INSERT OR IGNORE INTO gen_emisii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


def specialist_activitate(con, emis: int, cand_id="G1-ACT") -> int:
    ev = _noi_uf(con, cand_id, REGULI["max_evenimente_pas"])
    if ev.empty:
        return 0
    p = _randuri_uf(con, ev)
    rows = []
    for (eid, h), g in p.groupby(["event_id", "h"]):
        T = int(g["ts"].iloc[0]) + H

        def construieste(t_ant, hh):
            d = _istoric_uf(con, t_ant, hh)
            d = d[d["clasa"].isin([0, 1, 2, 3])] if not d.empty else d
            return (_X_activ(d), d["clasa"].isin([1, 2, 3]).astype(float).to_numpy()) if not d.empty else (None, None)
        w = _antrenare(con, cand_id, int(h), T, construieste)
        r2 = (g["b_sus"] + g["b_jos"]).clip(0, 1).to_numpy()
        flux = (g["p_sus"] + g["p_jos"]).clip(0, 1).to_numpy()
        pr = _prob(w, _X_activ(g)) if w else r2
        for i, x in enumerate(g.itertuples(index=False)):
            cun = {"r1": round(float(r2[i]), 4), "flux": round(float(flux[i]), 4), "prag_pb": round(float(x.prag_pb), 1),
                   "miscare_tinta_pb": round(float(x.mt_pb), 1), "z_sursa": round(float(x.z), 2), "factor_pb": round(float(x.factor_pb), 1),
                   "model": "logistic" if w else "R1 (model încă neantrenat)"}
            rows.append((cand_id, eid, x.tinta, int(h), int(x.ts), T, int(emis), _prov(int(x.ts), emis), float(pr[i]), float(r2[i]), float(flux[i]),
                         0, "semnal_activitate" if pr[i] >= REGULI["prag_activitate"] else "abtinere", json.dumps(cun), None))
    for eid in set(ev["event_id"]) - set(p["event_id"] if not p.empty else []):
        rows.append((cand_id, eid, "-", 0, int(ev.loc[ev["event_id"] == eid, "ts"].iloc[0]), None, int(emis), "replay", None, None, None, 0, "fara_tinte", "{}", None))
    return _scrie(con, rows)


def specialist_directie(con, emis: int, cand_id="G1-DIR") -> int:
    ev = _noi_uf(con, cand_id, REGULI["max_evenimente_pas"])
    if ev.empty:
        return 0
    p = _randuri_uf(con, ev)
    rows = []
    for (eid, h), g in p.groupby(["event_id", "h"]):
        T = int(g["ts"].iloc[0]) + H

        def construieste(t_ant, hh):
            d = _istoric_uf(con, t_ant, hh)
            d = d[d["clasa"].isin([1, 2])] if not d.empty else d
            return (_X_dir(d), (d["clasa"] == 1).astype(float).to_numpy()) if not d.empty else (None, None)
        w = _antrenare(con, cand_id, int(h), T, construieste)
        flux = (g["p_sus"] / (g["p_sus"] + g["p_jos"]).clip(lower=1e-6)).to_numpy()
        r2 = (g["b_sus"] / (g["b_sus"] + g["b_jos"]).clip(lower=1e-6)).to_numpy()
        act = (g["p_sus"] + g["p_jos"]).to_numpy()
        q = _prob(w, _X_dir(g)) if w else flux
        for i, x in enumerate(g.itertuples(index=False)):
            sens = 1 if q[i] >= 0.5 + REGULI["marja_directie"] else (-1 if q[i] <= 0.5 - REGULI["marja_directie"] else 0)
            actiune = "propune_long" if sens == 1 and act[i] >= REGULI["prag_activitate"] else (
                "propune_short" if sens == -1 and act[i] >= REGULI["prag_activitate"] else "abtinere")
            cun = {"flux_sus": round(float(flux[i]), 4), "r2_sus": round(float(r2[i]), 4), "activitate_flux": round(float(act[i]), 4),
                   "sens_sursa": int(x.sens), "miscare_tinta_pb": round(float(x.mt_pb), 1), "factor_pb": round(float(x.factor_pb), 1),
                   "model": "logistic" if w else "flux (model încă neantrenat)"}
            rows.append((cand_id, eid, x.tinta, int(h), int(x.ts), T, int(emis), _prov(int(x.ts), emis), float(q[i]), float(r2[i]), float(flux[i]),
                         sens if actiune != "abtinere" else 0, actiune, json.dumps(cun), None))
    for eid in set(ev["event_id"]) - set(p["event_id"] if not p.empty else []):
        rows.append((cand_id, eid, "-", 0, int(ev.loc[ev["event_id"] == eid, "ts"].iloc[0]), None, int(emis), "replay", None, None, None, 0, "fara_tinte", "{}", None))
    return _scrie(con, rows)


def specialist_executie(con, emis: int, cand_id="G1-EXE") -> int:
    """Pe afirmațiile afișate ale firmei (uf_evenimente.afisate): mai există avantaj la prima cotație executabilă?"""
    ev = _noi_uf(con, cand_id, REGULI["max_evenimente_pas"])
    if ev.empty:
        return 0
    rows = []
    af = []
    for e in ev.itertuples(index=False):
        try:
            lst = json.loads(e.afisate or "[]")
        except ValueError:
            lst = []
        if not lst:
            rows.append((cand_id, e.event_id, "-", 0, int(e.ts), int(e.ts) + H, int(emis), _prov(int(e.ts), emis), None, None, None, 0,
                         "nimic_de_executat", "{}", None))
        for a in lst:
            af.append({"event_id": e.event_id, "tinta": a.get("tinta"), "h": int(a.get("h")), "d": int(a.get("directie"))})
    if af:
        A = pd.DataFrame(af)
        p = _randuri_uf(con, ev[ev["event_id"].isin(A["event_id"])])
        p = A.merge(p, on=["event_id", "tinta", "h"])
        for (eid, h), g in p.groupby(["event_id", "h"]):
            T = int(g["ts"].iloc[0]) + H                 # modelul valabil la momentul ACESTUI eveniment (nu al lotului)

            def construieste(t_ant, hh):
                d = _istoric_uf(con, t_ant, hh)
                if d.empty:
                    return None, None
                d = d[d["clasa"].isin([0, 1, 2])].copy()
                d["d"] = np.where(d["p_sus"] >= d["p_jos"], 1, -1)
                y = (d["d"] * d["r_pb"] - REGULI["cost_fix_pb"] - REGULI["spread_implicit"] * 1e4 > 0).astype(float).to_numpy()
                return _X_exe(d), y
            w = _antrenare(con, cand_id, int(h), T, construieste)
            pr = _prob(w, _X_exe(g)) if w else np.full(len(g), np.nan)
            for i, x in enumerate(g.itertuples(index=False)):
                consumat = float(x.d * x.mt_pb / max(x.prag_pb, 1))
                cun = {"sens_afirmatie": int(x.d), "miscare_tinta_in_bara_pb": round(float(x.mt_pb), 1), "fractie_prag_consumata": round(consumat, 2),
                       "prima_cotatie": "închiderea barei declanșatorului (T)", "intarziat": "închiderea barei următoare (T + 1 h)",
                       "model": "logistic" if w else "neantrenat"}
                pv = None if np.isnan(pr[i]) else float(pr[i])
                act = "executa" if (pv is not None and pv >= 0.5) else ("nu_executa" if pv is not None else "abtinere")
                rows.append((cand_id, x.event_id, x.tinta, int(h), int(x.ts), int(x.ts) + H, int(emis), _prov(int(x.ts), emis), pv, None, None,
                             int(x.d) if act == "executa" else 0, act, json.dumps(cun), None))
    return _scrie(con, rows)


def _povesti_noi(con, acum: int, n: int) -> pd.DataFrame:
    """Prima recepție a fiecărei povești (stiri_poveste cu polaritate), numai pentru știrile ne-procesate de specialist."""
    from .. import stiri_poveste
    ult = con.execute("SELECT MAX(t_receptie) FROM gen_emisii WHERE cand_id = 'G1-STI'").fetchone()[0] or (int(acum) - 3 * ZI)
    d = pd.read_sql("SELECT id, COALESCE(received_ts, avail_ts, ts) AS tr, title, COALESCE(symbols, '') AS symbols FROM news "
                    "WHERE COALESCE(received_ts, avail_ts, ts) >= ? AND COALESCE(received_ts, avail_ts, ts) <= ? "
                    "ORDER BY COALESCE(received_ts, avail_ts, ts)", con, params=(int(ult) - ZI, int(acum)))
    if d.empty:
        return d
    pov = stiri_poveste.povesti(list(d["id"]), list(d["tr"]), list(d["title"]), list(d["symbols"]), polaritate=True)
    d["poveste"] = pov
    d = d[(d["poveste"] == d["id"]) & (d["tr"] > int(ult))]
    return d.head(n)


_CACHE_R2_STIRI: dict = {}


def _r2_stire(con, sym: str, h: int, T: int) -> float | None:
    """R2 pentru știri, cu ACEEAȘI definiție a pragului ca rezultatul știrii: frecvența atingerii ±θ (vol. orară a 168 h
    anterioare × √h, minimum 30 pb) în h ore, la orice oră din cele 30 de zile dinaintea lui T. Numai trecutul; cache pe zi."""
    k = (sym, int(h), int(T) // ZI)
    if k in _CACHE_R2_STIRI:
        return _CACHE_R2_STIRI[k]
    c = pd.read_sql("SELECT ts, h AS hi, l AS lo, c FROM candles WHERE symbol = ? AND ts >= ? AND ts < ? ORDER BY ts", con,
                    params=(sym, int(T) - 30 * ZI - REGULI["fereastra_vol"] * H, int(T)))
    v = None
    if len(c) >= REGULI["fereastra_vol"] + 48:
        cc, hi, lo = c["c"].to_numpy(float), c["hi"].to_numpy(float), c["lo"].to_numpy(float)
        vol = pd.Series(np.log(cc)).diff().rolling(REGULI["fereastra_vol"], min_periods=48).std().to_numpy()
        n = len(cc)
        atins = []
        for i in range(REGULI["fereastra_vol"], n - h):
            if not np.isfinite(vol[i]):
                continue
            th = max(REGULI["theta_min"], vol[i] * np.sqrt(h))
            atins.append(hi[i + 1:i + 1 + h].max() >= cc[i] * (1 + th) or lo[i + 1:i + 1 + h].min() <= cc[i] * (1 - th))
        if len(atins) >= 100:
            v = float(np.mean(atins))
    if len(_CACHE_R2_STIRI) > 5000:
        _CACHE_R2_STIRI.clear()
    _CACHE_R2_STIRI[k] = v
    return v


def specialist_stire(con, emis: int, acum: int, cand_id="G1-STI") -> int:
    if not _tabel(con, "news"):
        return 0
    from .. import stiri_stare
    d = _povesti_noi(con, acum, REGULI["max_stiri_pas"])
    if d.empty:
        return 0
    univ = {r[0] for r in con.execute("SELECT DISTINCT tinta FROM uf_baze")}
    rows = []
    for x in d.itertuples(index=False):
        sym = [s for s in str(x.symbols).split(",") if s and s != "MACRO" and s in univ]
        st = stiri_stare.stare(str(x.title))
        T = (int(x.tr) // H + 1) * H                     # prima bară care se închide după recepție: de acolo se măsoară
        if not sym:
            rows.append((cand_id, str(x.id), "-", 0, T - H, int(x.tr), int(emis), _prov(T - H, emis), None, None, None, 0, "fara_piata_in_univers",
                         json.dumps({"titlu": str(x.title)[:200]}, ensure_ascii=False), None))
            continue
        for s in sym[:5]:
            for h in REGULI["orizonturi"]:
                r2 = _r2_stire(con, s, h, T)
                if r2 is None:
                    continue
                aj = 0.0
                if st["decizie"] in ("aproba", "respinge"):
                    aj += 0.05
                if st["corectat"] or st["dezminte"]:
                    aj += 0.03
                if st["previziune"] or st["relatare"]:
                    aj -= 0.02
                p = float(np.clip(r2 + aj, 0.01, 0.99))
                cun = {"titlu": str(x.title)[:200], "entitate": s, "entitate_validata": "simbol numit de sursa știrii și prezent în universul-pilot",
                       "stare": {"decizie": st["decizie"], "negare": st["are_negare"], "corectie": st["corectat"], "dezmintire": st["dezminte"],
                                 "previziune": st["previziune"], "relatare": st["relatare"]},
                       "extragere": "reperul pe reguli (stiri_stare); Qwen indisponibil până la validare", "r2": round(r2, 4),
                       "model": "R2 + ajustare fixă după starea faptului (preînregistrată; se înlocuiește cu modelul antrenat după 200 de povești mature)"}
                rows.append((cand_id, str(x.id), s, int(h), T - H, int(x.tr), int(emis), _prov(T - H, emis), p, float(r2), None, 0,
                             "semnal_activitate" if p >= REGULI["prag_activitate"] else "abtinere", json.dumps(cun, ensure_ascii=False), None))
    return _scrie(con, rows)


# ------------------------------------------------------------------------------------------------ maturizarea și evaluarea
def _maturizeaza_uf(con, acum: int) -> int:
    """Rezultatele (aceleași ca în „Cine urmează?”) pentru emisiile pe evenimente uf; netul după cost, la intrare și întârziat."""
    n = 0
    for cid in ("G1-ACT", "G1-DIR", "G1-EXE"):
        d = pd.read_sql("SELECT g.cand_id, g.cheie, g.symbol, g.h, g.ts_bara, g.sens, g.actiune, r.clasa, r.r_pb FROM gen_emisii g "
                        "JOIN uf_rezultate r ON r.event_id = g.cheie AND r.tinta = g.symbol AND r.h = g.h "
                        "WHERE g.cand_id = ? AND NOT EXISTS (SELECT 1 FROM gen_rezultate x WHERE x.cand_id = g.cand_id AND x.cheie = g.cheie "
                        "AND x.symbol = g.symbol AND x.h = g.h) LIMIT 20000", con, params=(cid,))
        if d.empty:
            continue
        sp = _spread(con, sorted(set(d["symbol"])), int(acum))
        cl = _inchideri(con, sorted(set(d["symbol"])), sorted(set(d["ts_bara"] + H) | set(d["ts_bara"] + 2 * H) | set(d["ts_bara"] + H + d["h"] * H)))
        rows = []
        for x in d.itertuples(index=False):
            T = int(x.ts_bara) + H
            if cid == "G1-ACT":
                y = None if x.clasa == 9 else int(x.clasa in (1, 2, 3))
            elif cid == "G1-DIR":
                y = int(x.clasa == 1) if x.clasa in (1, 2) else None
            else:
                y = None
            cost = REGULI["cost_fix_pb"] + sp.get(x.symbol, REGULI["spread_implicit"]) * 1e4
            net = net_i = None
            sens = int(x.sens or 0)
            if sens and x.clasa != 9:
                c0, c1, ce = cl.get((x.symbol, T)), cl.get((x.symbol, T + H)), cl.get((x.symbol, T + int(x.h) * H))
                fu = _funding(con, x.symbol, T, T + int(x.h) * H)
                if c0 and ce:
                    net = sens * (ce / c0 - 1) * 1e4 - cost - sens * fu * 1e4
                if c1 and ce and int(x.h) > 1:
                    net_i = sens * (ce / c1 - 1) * 1e4 - cost - sens * _funding(con, x.symbol, T + H, T + int(x.h) * H) * 1e4
                if cid == "G1-EXE":
                    y = int(net is not None and net > 0)
            rows.append((x.cand_id, x.cheie, x.symbol, int(x.h), T + int(x.h) * H, y, int(x.clasa), float(x.r_pb) if x.r_pb is not None else None,
                         net, net_i, int(acum)))
        con.executemany("INSERT OR IGNORE INTO gen_rezultate VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        con.commit()  # fiecare specialist este idempotent, următorul calculează fără rezervare
        n += len(rows)
    return n


def _maturizeaza_stiri(con, acum: int) -> int:
    """Rezultatul știrilor: prima atingere a pragului ±θ (vol. orară a celor 168 h anterioare × √h, minimum 30 pb) în h ore
    după prima bară închisă după recepție; ambele praguri în aceeași oră = ambiguu (clasa 3); lumânări lipsă = 9."""
    d = pd.read_sql("SELECT cheie, symbol, h, ts_bara FROM gen_emisii g WHERE cand_id = 'G1-STI' AND h > 0 AND ts_bara + (h + 1) * ? <= ? "
                    "AND NOT EXISTS (SELECT 1 FROM gen_rezultate x WHERE x.cand_id = g.cand_id AND x.cheie = g.cheie AND x.symbol = g.symbol AND x.h = g.h) "
                    "LIMIT 3000", con, params=(H, int(acum)))
    rows = []
    for (sym, tb), g in d.groupby(["symbol", "ts_bara"]):
        T = int(tb) + H
        c = pd.read_sql("SELECT ts, h AS hi, l AS lo, c FROM candles WHERE symbol = ? AND ts >= ? AND ts < ? ORDER BY ts", con,
                        params=(sym, T - (REGULI["fereastra_vol"] + 1) * H, T + 6 * H))
        trec = c[c["ts"] < T]
        fut = c[c["ts"] >= T]
        for x in g.itertuples(index=False):
            h = int(x.h)
            cls, r = 9, None
            if len(trec) >= 48 and len(fut) >= h:
                ref = float(trec["c"].iloc[-1])
                vol = float(np.log(trec["c"]).diff().std())
                th = max(REGULI["theta_min"], vol * np.sqrt(h))
                cls = 0
                for b in fut.head(h).itertuples(index=False):
                    up, dn = b.hi >= ref * (1 + th), b.lo <= ref * (1 - th)
                    if up and dn:
                        cls = 3
                        break
                    if up or dn:
                        cls = 1 if up else 2
                        break
                r = (float(fut["c"].iloc[h - 1]) / ref - 1) * 1e4
            rows.append(("G1-STI", x.cheie, x.symbol, h, T + h * H, None if cls == 9 else int(cls in (1, 2, 3)), cls, r, None, None, int(acum)))
    con.executemany("INSERT OR IGNORE INTO gen_rezultate VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


def _brier(p, y):
    p, y = np.asarray(p, float), np.asarray(y, float)
    return float(np.mean((p - y) ** 2)) if len(p) else None


def evaluare(con, provenienta: str | None = None) -> dict:
    """Aceleași statistici pe agregate. Nu materializăm în pandas un milion de observații."""
    out = {}
    for spec in SPECIALISTI:
        cid = spec["cand_id"]
        conditie = " AND g.provenienta=?" if provenienta else ""
        par = [cid, provenienta] if provenienta else [cid]
        # Ziua și proveniența rămân explicite pentru numărarea acoperirii.
        sql = """WITH date AS (
            SELECT g.ts_bara/86400000 zi, g.provenienta src, g.h h, g.p p, g.ref_r2 a, g.ref_flux b,
                   g.actiune='abtinere' abst, (g.actiune GLOB 'propune*' OR g.actiune='executa') pr,
                   r.y y, r.net_pb net, r.net_intarziat_pb intarziat
            FROM gen_emisii g LEFT JOIN gen_rezultate r
            ON r.cand_id=g.cand_id AND r.cheie=g.cheie AND r.symbol=g.symbol AND r.h=g.h
            WHERE g.cand_id=? AND g.h>0""" + conditie + """)
            SELECT zi,src,h,CASE WHEN p IS NULL OR y IS NULL THEN -1 WHEN p<=.2 THEN 0
                WHEN p<=.4 THEN 1 WHEN p<=.6 THEN 2 WHEN p<=.8 THEN 3 ELSE 4 END,
                COUNT(*),COUNT(y),SUM(abst),SUM(pr),COUNT(CASE WHEN pr THEN net END),
                SUM(CASE WHEN pr THEN net END),COUNT(CASE WHEN pr AND net IS NOT NULL THEN intarziat END),
                SUM(CASE WHEN pr AND net IS NOT NULL THEN intarziat END),
                SUM(p),SUM(y),SUM((p-y)*(p-y)),COUNT(a),SUM((a-y)*(a-y)),COUNT(b),SUM((b-y)*(b-y))
            FROM date GROUP BY 1,2,3,4"""
        grupe, zile, surse = {}, set(), {}
        total = gata = abt = prop = mat = ni = 0
        net = intarz = 0.
        for zi, src, h, k, n, m, ab, pr, ok, val, cnt, val_i, ps, ys, err, na, ea, nb, eb in con.execute(sql, par):
            zile.add(zi)
            surse[src] = surse.get(src, 0) + n
            total += n
            gata += m
            abt += ab or 0
            prop += pr or 0
            mat += ok
            net += val or 0.
            ni += cnt
            intarz += val_i or 0.
            if k < 0:
                continue
            a = grupe.setdefault(h, np.zeros((5, 8)))
            a[k] += [n, ps, ys, err, na, ea or 0., nb, eb or 0.]
        e = dict(emisii=total, mature=gata, in_asteptare=total-gata, provenienta=surse)
        if total:
            e.update(zile=len(zile), pe_orizont={}, abtineri=abt)
            for h, a in sorted(grupe.items()):
                n, _, y, err, na, ea, nb, eb = a.sum(axis=0).tolist()
                v = dict(n=int(n), brier=round(err/n,4), rata=round(y/n,4))
                if na==n:
                    v["brier_r2"]=round(ea/n,4)
                if nb==n:
                    v["brier_flux"]=round(eb/n,4)
                labels = ("(-0.001, 0.2]", "(0.2, 0.4]", "(0.4, 0.6]", "(0.6, 0.8]", "(0.8, 1.0]")
                v["calibrare"] = [dict(interval=labels[j],n=int(r[0]),p_medie=round(float(r[1]/r[0]),3),
                                        observat=round(float(r[2]/r[0]),3)) for j,r in enumerate(a) if r[0]]
                e["pe_orizont"][h] = v
            if prop:
                e["propuneri"]=dict(n=prop,mature=mat,net_mediu_pb=round(net/mat,1) if mat else None,
                    net_intarziat_mediu_pb=round(intarz/ni,1) if ni else None,usd_la_1000=round(net*.1,2))
        out[cid] = e
    return out


def directie_inversa(con) -> dict:
    """Reia înregistrările „direcție inversă” din registrul greșelilor și caută condiții CUNOSCUTE LA EMITERE care le
    deosebesc de afirmațiile corecte. Raport, nu regulă: semnalul pierzător nu se inversează automat."""
    try:
        from . import registru_erori
    except Exception:                                            # noqa: BLE001
        return {}
    acum = con.execute("SELECT MAX(t_emitere) FROM uf_evenimente").fetchone()[0]
    if not acum:
        return {}
    m = registru_erori.afirmatii(con, int(acum) + 7 * ZI, 30)
    if m is None or m.empty:
        return {}
    m = m[m["clasa_eroare"].isin(["directie_inversa", "corect", "miscare_consumata", "cost_peste_avantaj"])].copy()
    ev = pd.read_sql("SELECT event_id, z, factor_pb, sens FROM uf_evenimente", con)
    m = m.merge(ev, on="event_id", how="left")
    cl = _inchideri(con, sorted(set(m["tinta"])), sorted(set(m["ts"]) | set(m["ts"] - H)))
    m["mt"] = [((cl.get((t, int(s))) or 0) / (cl.get((t, int(s) - H)) or 1) - 1) * 1e4 if cl.get((t, int(s) - H)) else 0.0 for t, s in zip(m["tinta"], m["ts"])]
    m["acelasi_sens_cu_tinta"] = np.sign(m["mt"]) == m["d"]
    m["sursa_si_afirmatie_acelasi_sens"] = m["sens"] == m["d"]
    m["ora"] = (m["ts"] // H) % 24
    inv = m["clasa_eroare"] == "directie_inversa"
    rez = {"n_inversa": int(inv.sum()), "n_restul": int((~inv).sum())}
    for col in ("acelasi_sens_cu_tinta", "sursa_si_afirmatie_acelasi_sens"):
        rez[col] = {"inversa": round(float(m.loc[inv, col].mean()), 3) if inv.any() else None,
                    "restul": round(float(m.loc[~inv, col].mean()), 3) if (~inv).any() else None}
    rez["z_median"] = {"inversa": round(float(m.loc[inv, "z"].abs().median()), 2) if inv.any() else None,
                       "restul": round(float(m.loc[~inv, "z"].abs().median()), 2) if (~inv).any() else None}
    rez["pe_orizont_pct_inversa"] = {int(h): round(float((g["clasa_eroare"] == "directie_inversa").mean()) * 100, 1) for h, g in m.groupby("h")}
    rez["nota"] = "condiții cunoscute la emitere; diferențele sunt ipoteze pentru generația următoare, nu reguli și nu inversări automate"
    return rez


# ------------------------------------------------------------------------------------------------ pasul și citirea
def pas(con, acum: int, emis: int) -> dict:
    t0 = time.time()
    con.executescript(SCHEMA)
    inregistreaza(con, emis)
    activi = planifica(con, emis)
    con.commit()
    n = {}
    if "G1-ACT" in activi:
        n["G1-ACT"] = specialist_activitate(con, emis)
        con.commit()
    if "G1-DIR" in activi:
        n["G1-DIR"] = specialist_directie(con, emis)
        con.commit()
    if "G1-STI" in activi:
        n["G1-STI"] = specialist_stire(con, emis, acum)
        con.commit()
    if "G1-EXE" in activi:
        n["G1-EXE"] = specialist_executie(con, emis)
        con.commit()
    con.commit()
    mat = _maturizeaza_uf(con, acum)
    con.commit()
    mat += _maturizeaza_stiri(con, acum)
    con.commit()
    puls = {"versiune": VERSIUNE, "ultimul_pas": int(emis), "emise_acum": n, "maturizate_acum": mat, "activi": activi,
            "durata_ms": int((time.time() - t0) * 1000)}
    con.execute("INSERT OR REPLACE INTO gen_puls VALUES ('puls', ?, ?)", (json.dumps(puls), int(emis)))
    con.commit()  # eliberăm singurul scriitor ÎNAINTE de evaluarea completă
    zi_curenta = int(emis) // ZI
    r = con.execute("SELECT valoare, scris_la FROM gen_puls WHERE cheie = 'evaluare'").fetchone()
    if r is None or json.loads(r[0]).get("zi") != zi_curenta or (mat and int(emis) - int(r[1]) >= H):
        # evaluarea automată la maturizare (cel mult o dată pe oră; zilnic oricum)
        ev = {"zi": zi_curenta, "toate": evaluare(con), "prospectiv": evaluare(con, "shadow_prospectiv"), "scris_la": int(emis)}
        con.execute("INSERT OR REPLACE INTO gen_puls VALUES ('evaluare', ?, ?)", (json.dumps(ev, default=str), int(emis)))
    con.commit()
    r = con.execute("SELECT valoare FROM gen_puls WHERE cheie = 'duplicare'").fetchone()
    if (r is None or json.loads(r[0]).get("zi") != zi_curenta) and not n.get("G1-ACT"):
        # o dată pe zi, după ce restanța e prinsă: testul de duplicare a campionului și raportul „direcție inversă”
        try:
            dpl = {"zi": zi_curenta, "rezultate": [duplicare_campion(con, c) for c in ("G1-ACT", "G1-DIR", "G1-EXE")], "scris_la": int(emis)}
            dpl["identic"] = all(x.get("identic", True) for x in dpl["rezultate"])
        except Exception as e:                                   # noqa: BLE001
            con.rollback()
            dpl = {"zi": zi_curenta, "eroare": repr(e)[:300], "identic": False, "scris_la": int(emis)}
        con.execute("INSERT OR REPLACE INTO gen_puls VALUES ('duplicare', ?, ?)", (json.dumps(dpl, default=str), int(emis)))
        con.commit()
        try:
            con.execute("INSERT OR REPLACE INTO gen_puls VALUES ('directie_inversa', ?, ?)", (json.dumps(directie_inversa(con), default=str), int(emis)))
        except Exception:                                        # noqa: BLE001
            con.rollback()
        con.commit()
    return puls


def stare(con) -> dict:
    """Pentru panou: arborele generației, candidații, evaluarea, prima emitere prospectivă, zilele disponibile."""
    if not _tabel(con, "gen_candidati"):
        return {"versiune": VERSIUNE, "pornit": False}
    cand = pd.read_sql("SELECT c.*, l.loc FROM gen_candidati c LEFT JOIN gen_locuri l ON l.cand_id = c.cand_id ORDER BY c.creat_la, c.cand_id", con)
    cnt = {r[0]: {"emisii": r[1], "prospective": r[2], "prima_prospectiva": r[3]} for r in con.execute(
        "SELECT cand_id, COUNT(*), SUM(provenienta = 'shadow_prospectiv'), MIN(CASE WHEN provenienta = 'shadow_prospectiv' THEN emis_la END) "
        "FROM gen_emisii WHERE h > 0 GROUP BY cand_id")}
    zile = con.execute("SELECT COUNT(DISTINCT ts_bara / ?) FROM gen_emisii WHERE provenienta = 'shadow_prospectiv'", (ZI,)).fetchone()[0]
    prima = con.execute("SELECT MIN(emis_la) FROM gen_emisii WHERE provenienta = 'shadow_prospectiv'").fetchone()[0]
    g = lambda k: json.loads((con.execute("SELECT valoare FROM gen_puls WHERE cheie = ?", (k,)).fetchone() or ["{}"])[0])
    noduri = [{"id": "R1", "nume": "reperul R1 (frecvența obișnuită a țintei, uf_baze)", "tip": "reper"},
              {"id": "Cine urmează? (uf-relații)", "nume": "„Cine urmează?” — relațiile existente", "tip": "reper"},
              {"id": "vocea știri (prima poveste)", "nume": "vocea știri existentă", "tip": "reper"},
              {"id": "registrul greșelilor (mișcare consumată)", "nume": "registrul greșelilor (erori-1)", "tip": "reper"}]
    for x in cand.itertuples(index=False):
        noduri.append({"id": x.cand_id, "parinte": x.parinte, "familie": x.familie, "generatie": int(x.generatie), "stare": x.stare,
                       "loc": None if pd.isna(x.loc) else int(x.loc), "ipoteza": x.ipoteza, "criteriu": x.criteriu_respingere,
                       "semnatura": x.semnatura, "cohorta": x.cohorta, "versiune": x.versiune_model, "motiv": x.motiv, **cnt.get(x.cand_id, {})})
    return {"versiune": VERSIUNE, "pornit": True, "preinregistrare": PREINREGISTRARE, "orizont_principal": REGULI["orizont_principal"],
            "arbore": noduri, "zile_prospective": int(zile or 0), "prima_emitere_prospectiva": prima, "puls": g("puls"), "evaluare": g("evaluare"),
            "influenta_ordine": "zero (umbră); contul real = decizia distinctă a proprietarului"}


def eveniment(con, cheie: str | None = None) -> dict:
    """Un eveniment real: ce știa fiecare specialist la emitere, ce a propus sau dacă s-a abținut, ce a schimbat în poziția
    aprobată (nimic: umbră) și ce s-a observat la termen; observațiile în așteptare separat de cele mature."""
    if not _tabel(con, "gen_emisii"):
        return {}
    if not cheie:
        r = con.execute("SELECT cheie FROM gen_emisii WHERE cand_id = 'G1-ACT' AND h > 0 ORDER BY (provenienta = 'shadow_prospectiv') DESC, "
                        "ts_bara DESC LIMIT 1").fetchone()
        if not r:
            return {}
        cheie = r[0]
    d = pd.read_sql("SELECT g.*, r.y, r.clasa, r.r_pb, r.net_pb, r.net_intarziat_pb, r.matur_la FROM gen_emisii g LEFT JOIN gen_rezultate r "
                    "ON r.cand_id = g.cand_id AND r.cheie = g.cheie AND r.symbol = g.symbol AND r.h = g.h WHERE g.cheie = ? ORDER BY g.cand_id, g.symbol, g.h",
                    con, params=(cheie,))
    ev = con.execute("SELECT event_id, ts, t_emitere, sursa, sens, z, r_pb, provenienta, afisate, abtinere, motiv FROM uf_evenimente WHERE event_id = ?", (cheie,)).fetchone()
    cols = ["event_id", "ts", "t_emitere", "sursa", "sens", "z", "r_pb", "provenienta", "afisate", "abtinere", "motiv"]
    sp = []
    for cid, g in d.groupby("cand_id"):
        it = []
        for x in g.itertuples(index=False):
            it.append({"tinta": x.symbol, "h": int(x.h), "p": None if pd.isna(x.p) else round(float(x.p), 4),
                       "r2": None if pd.isna(x.ref_r2) else round(float(x.ref_r2), 4), "flux": None if pd.isna(x.ref_flux) else round(float(x.ref_flux), 4),
                       "actiune": x.actiune, "sens": int(x.sens or 0), "provenienta": x.provenienta, "emis_la": int(x.emis_la),
                       "cunoscut": json.loads(x.cunoscut or "{}"), "matur": not pd.isna(x.y) or not pd.isna(x.clasa),
                       "rezultat": None if pd.isna(x.clasa) else {"clasa": int(x.clasa), "y": None if pd.isna(x.y) else int(x.y),
                                                                     "r_pb": None if pd.isna(x.r_pb) else round(float(x.r_pb), 1),
                                                                     "net_pb": None if pd.isna(x.net_pb) else round(float(x.net_pb), 1),
                                                                     "net_intarziat_pb": None if pd.isna(x.net_intarziat_pb) else round(float(x.net_intarziat_pb), 1)}})
        sp.append({"cand_id": cid, "mature": [i for i in it if i["matur"]], "in_asteptare": [i for i in it if not i["matur"]],
                   "propuneri": sum(1 for i in it if i["actiune"].startswith("propune") or i["actiune"] == "executa"),
                   "abtineri": sum(1 for i in it if i["actiune"] == "abtinere")})
    return {"cheie": cheie, "eveniment": dict(zip(cols, ev)) if ev else None, "specialisti": sp,
            "schimbare_pozitie_aprobata": "niciuna: specialiștii sunt în umbră, influența asupra ordinelor = 0"}


# ------------------------------------------------------------------------------------------------ citirea pentru panou
def _ro(db):
    from .urmeaza import _ro as ro
    return ro(db)


def sumar_db(db) -> dict:
    con = _ro(db)
    try:
        d = stare(con)
        if d.get("pornit"):
            d["evenimente_recente"] = [{"cheie": k, "ts": t, "provenienta": p, "sursa": s} for k, t, p, s in con.execute(
                "SELECT g.cheie, g.ts_bara, MAX(g.provenienta), e.sursa FROM gen_emisii g JOIN uf_evenimente e ON e.event_id = g.cheie "
                "WHERE g.cand_id = 'G1-ACT' AND g.h > 0 GROUP BY g.cheie ORDER BY g.ts_bara DESC LIMIT 40")]
            r = con.execute("SELECT valoare FROM gen_puls WHERE cheie = 'duplicare'").fetchone()
            d["duplicare"] = json.loads(r[0]) if r else None
            r = con.execute("SELECT valoare FROM gen_puls WHERE cheie = 'directie_inversa'").fetchone()
            d["directie_inversa"] = json.loads(r[0]) if r else None
        return d
    finally:
        con.close()


def eveniment_db(db, cheie: str | None = None) -> dict:
    con = _ro(db)
    try:
        return eveniment(con, cheie)
    finally:
        con.close()


# ------------------------------------------------------------------------------------------------ testul de duplicare
def duplicare_campion(con, cand_id: str = "G1-ACT", n_ev: int = 10) -> dict:
    """Testul de duplicare a campionului (mandatul 09 §B), înainte de orice descendent: același specialist, sub alt ID,
    pe ACELEAȘI evenimente, trebuie să dea aceleași probabilități, aceleași acțiuni (expunerea / ordinele propuse) și
    același net (P&L contrafactual). Rulează într-un SAVEPOINT și se anulează: nu lasă nicio urmă în registre."""
    fn = {"G1-ACT": specialist_activitate, "G1-DIR": specialist_directie, "G1-EXE": specialist_executie}.get(cand_id)
    if fn is None:
        return {"cand_id": cand_id, "stare": "nu se aplică"}
    ev = [r[0] for r in con.execute("SELECT DISTINCT cheie FROM gen_emisii WHERE cand_id = ? AND h > 0 ORDER BY ts_bara DESC LIMIT ?", (cand_id, int(n_ev)))]
    if not ev:
        return {"cand_id": cand_id, "stare": "fără emisii încă"}
    dup = cand_id + "-DUP"
    con.commit()
    con.execute("SAVEPOINT duplicare")
    try:
        q = ",".join("?" * len(ev))
        # dublura vede numai aceleași evenimente; modelele ei se antrenează din aceleași date, la aceleași momente
        # Reantrenarea dublurii scrie exclusiv în tabele temporare. Nu rezervă baza motorului.
        for tabel in ("gen_emisii","gen_modele"):
            ddl=con.execute("SELECT sql FROM main.sqlite_master WHERE type='table' AND name=?",(tabel,)).fetchone()[0]
            con.execute(ddl.replace("CREATE TABLE", "CREATE TEMP TABLE", 1))
        con.execute(f"CREATE TEMP TABLE _gen_ascunse AS SELECT event_id FROM uf_evenimente WHERE event_id NOT IN ({q})", ev)
        con.execute("INSERT INTO gen_emisii SELECT ?, event_id, '-', 0, 0, NULL, 0, 'test', NULL, NULL, NULL, 0, 'ascuns', '{}', NULL FROM _gen_ascunse", (dup,))
        while fn(con, 0, cand_id=dup):
            pass
        a = pd.read_sql("SELECT cheie, symbol, h, p, sens, actiune FROM main.gen_emisii WHERE cand_id = ? AND h > 0 AND cheie IN (%s)" % q, con, params=[cand_id, *ev])
        b = pd.read_sql("SELECT cheie, symbol, h, p, sens, actiune FROM gen_emisii WHERE cand_id = ? AND h > 0 AND cheie IN (%s)" % q, con, params=[dup, *ev])
        m = a.merge(b, on=["cheie", "symbol", "h"], how="outer", suffixes=("", "_dup"), indicator=True)
        same = m["_merge"] == "both"
        dp = (m.loc[same, "p"].fillna(-1) - m.loc[same, "p_dup"].fillna(-1)).abs()
        rez = {"cand_id": cand_id, "evenimente": len(ev), "randuri": int(len(a)), "randuri_dublura": int(len(b)),
               "lipsa_una_din_parti": int((~same).sum()), "dif_max_p": float(dp.max()) if len(dp) else 0.0,
               "actiuni_diferite": int((m.loc[same, "actiune"] != m.loc[same, "actiune_dup"]).sum()),
               "sensuri_diferite": int((m.loc[same, "sens"] != m.loc[same, "sens_dup"]).sum())}
        rez["identic"] = rez["lipsa_una_din_parti"] == 0 and rez["dif_max_p"] < 1e-9 and rez["actiuni_diferite"] == 0 and rez["sensuri_diferite"] == 0
        rez["nota"] = ("expunerea (sens × acțiune) și P&L-ul contrafactual decurg numai din aceste coloane: identice ⇒ identice; "
                       "dublura nu e numărată ca vot al doilea (aceeași semnătură = un singur candidat)")
    finally:
        con.execute("ROLLBACK TO duplicare")
        con.execute("RELEASE duplicare")
        con.execute("DROP TABLE IF EXISTS temp._gen_ascunse")
    return rez



def pas_periodic(db, interval_ms: int = 4 * 60_000) -> dict:
    """Pasul propriu al generației și al învățării, la ~5 minute, din motor (mandatul 10 §4: firma lucrează fără sesiunea
    de dezvoltare). Academia cheamă coordonatorul numai la bare noi (o dată pe oră): fără acest pas, recuperarea restanței și
    emiterea prospectivă ar aștepta ora următoare. Idempotent (cheile emisiilor și ale deciziilor), cu conexiune proprie."""
    import sqlite3
    from pathlib import Path
    acum = int(time.time() * 1000)
    con = sqlite3.connect(Path(db), timeout=60)
    try:
        if _tabel(con, "gen_puls"):
            r = con.execute("SELECT scris_la FROM gen_puls WHERE cheie = 'puls'").fetchone()
            if r and acum - int(r[0]) < interval_ms:
                return {"sarit": "pas recent"}
        out = {}
        for nume, f in (("generatia", lambda: pas(con, acum, acum)), ("invatare", None), ("recensamant", None), ("influenta", None), ("organizare", None), ("examen_zilnic", None),
                         ("raport_astazi", None), ("reanaliza", None)):
            try:
                if nume == "generatia":
                    out[nume] = f()
                elif nume == "invatare":
                    from . import invatare
                    out[nume] = invatare.pas(con, acum, acum)
                elif nume == "recensamant":                      # mandatul 12 §1: cine lipsește din 200 (instantaneu pe bară)
                    from . import recensamant
                    out[nume] = recensamant.pas(con, acum)
                elif nume == "influenta":                        # mandatul 12 §3: influența acordată și retrasă automat
                    from . import influenta
                    out[nume] = influenta.pas(con, acum, acum)
                elif nume == "organizare":                       # mandatul 12 §4: birouri virtuale și departamente (o dată pe zi)
                    from . import organizare
                    out[nume] = organizare.pas(con, acum)
                elif nume == "examen_zilnic":                    # examenul zilnic al minții: voci × orizonturi, costuri, ieșiri
                    from . import examen_zilnic
                    out[nume] = examen_zilnic.pas(con, acum)
                elif nume == "raport_astazi":                    # mandatul 13 §1: „Astăzi”, reconciliat cu registrul (o dată pe oră)
                    from .. import raport_astazi
                    out[nume] = raport_astazi.pas(con, acum)
                else:                                            # mandatul 15 §5: fiecare tranzacție închisă e reanalizată
                    from . import reanaliza
                    out[nume] = reanaliza.pas(con, acum)
                    try:                                         # mandatul 16 §8: efectul fiecărei ajustări după maturizare
                        from .. import reevaluare_m16
                        out["efecte_m16"] = reevaluare_m16.masoara_efecte(con)
                    except Exception as e2:                      # noqa: BLE001
                        out["efecte_m16"] = {"eroare": repr(e2)[:200]}
            except Exception as e:                               # noqa: BLE001
                con.rollback()
                if _tabel(con, "acad_puls"):
                    con.execute("INSERT OR REPLACE INTO acad_puls VALUES (?, ?, ?)", (f"eroare_{nume}", repr(e)[:500], acum))
                    con.commit()
                out[nume] = {"eroare": repr(e)[:300]}
        return out
    finally:
        con.close()
