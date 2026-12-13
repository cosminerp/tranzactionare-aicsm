"""Mandatul 21 P0 — registrul prospectiv: fiecare predicție e scrisă ÎNAINTEA rezultatului, iar evaluarea punctează numai verdictul
original, prin asociere exactă (fără `decide` sau `model.predict` pe traseul de evaluare).

Bază SQLite dedicată (`date/m21/registru.db`, WAL, tranzacții scurte), separată de baza motorului. Tabelele sunt doar-adăugare
(trigger-e care refuză UPDATE/DELETE) și fiecare rând poartă SHA-256 al conținutului; citirea verifică amprenta. Trigger-ele și
SHA-urile protejează de erori accidentale, nu sunt o garanție împotriva unei modificări administrative; manifestele cohortelor sunt
arhivate separat (`date/m21/manifeste/`) și comparate la verificare.

- `cohorta21`: modelul înghețat (hash model, hash cod, configurația, ora EXACTĂ a înghețării). O schimbare de SHA sau de intrări
  înseamnă o cohortă nouă; una existentă nu se reutilizează automat.
- `pred21`: o predicție per (cohortă, strategie, orizont, instrument, moment planificat): ora reală a emiterii, ultima informație
  disponibilă, copia variabilelor și amprenta lor, probabilitatea, valorile estimate pe ambele sensuri, costul, ponderea, motivul
  abținerii și versiunea surselor. O abținere e o predicție explicită (pondere 0).
- `lipsa21`: o decizie ratată sau fără date (nu e abținere și nu primește rezultat zero). Nu se retrodatează.
- `inst21`: instantaneele cotațiilor bilaterale (ora recepției, bid/ask, adâncimea, sursa).
- `exec21`: intrarea și ieșirea virtuală a fiecărei predicții (prima cotație validă STRICT după emitere / după scadență, în
  toleranța fixată), cu starea: umplut, refuzat, lipsă cotație.
- `out21`: rezultatul net pe ambele sensuri și pentru ponderea emisă; `rev21`: revizii distincte, cu explicație (originalul rămâne).
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd

VERSIUNE = "registru-m21-1"
H = 3_600_000
FEREASTRA_EMITERE_MS = 60_000          # ipoteză operațională înghețată pentru cohortă: emiterea în cel mult 60 s după închiderea barei
TOLERANTA_COTATIE_MS = 120_000         # prima cotație bilaterală validă după momentul cerut, în cel mult 120 s
COMISION_PB, ALUNECARE_PB = 5.0, 3.0   # pe fiecare latură
STRES = 1.5
TABELE = ("cohorta21", "pred21", "lipsa21", "exec21", "out21", "rev21", "inst21", "termen21")


class Ratat(ValueError):
    """Emiterea nu mai e posibilă în fereastră (sau sursa e veche): se înregistrează lipsa, nu o predicție retrodatată."""


def ceas() -> int:
    return time.time_ns() // 1_000_000


def encode(v) -> str:
    return json.dumps(v, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def digest(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _curat(v):
    if isinstance(v, dict):
        return {str(k): _curat(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_curat(x) for x in v]
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        f = float(v)
        return round(f, 10) if math.isfinite(f) else None
    if isinstance(v, (np.bool_,)):
        return bool(v)
    return v


def deschide(cale) -> sqlite3.Connection:
    cale = Path(cale)
    cale.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(cale), timeout=15, isolation_level=None)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=15000")
    con.execute("PRAGMA synchronous=NORMAL")
    init(con)
    return con


def init(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS cohorta21 (id TEXT PRIMARY KEY, payload TEXT NOT NULL, sha TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS pred21 (k TEXT PRIMARY KEY, cohorta TEXT NOT NULL, t INTEGER NOT NULL, h INTEGER NOT NULL,
        strategie TEXT NOT NULL, simbol TEXT NOT NULL, payload TEXT NOT NULL, sha TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS ix_pred21_t ON pred21(t, h);
    CREATE TABLE IF NOT EXISTS lipsa21 (k TEXT PRIMARY KEY, cohorta TEXT NOT NULL, t INTEGER NOT NULL, h INTEGER NOT NULL,
        strategie TEXT NOT NULL, simbol TEXT NOT NULL, payload TEXT NOT NULL, sha TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS inst21 (ts INTEGER NOT NULL, simbol TEXT NOT NULL, bid REAL, ask REAL, bid_size REAL, ask_size REAL,
        mark REAL, funding_rel REAL, sursa TEXT, server_ts INTEGER, PRIMARY KEY (simbol, ts));
    CREATE TABLE IF NOT EXISTS exec21 (k TEXT NOT NULL, faza TEXT NOT NULL, payload TEXT NOT NULL, sha TEXT NOT NULL, PRIMARY KEY (k, faza));
    CREATE TABLE IF NOT EXISTS out21 (k TEXT PRIMARY KEY, payload TEXT NOT NULL, sha TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS rev21 (id INTEGER PRIMARY KEY AUTOINCREMENT, k TEXT NOT NULL, payload TEXT NOT NULL, sha TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS termen21 (k TEXT PRIMARY KEY, T INTEGER NOT NULL, payload TEXT NOT NULL, sha TEXT NOT NULL);
    """)
    for t in TABELE:
        for op in ("UPDATE", "DELETE"):
            con.execute(f"CREATE TRIGGER IF NOT EXISTS ban_{op}_{t} BEFORE {op} ON {t} BEGIN SELECT RAISE(ABORT,'registru doar adaugare'); END")


def _scrie(con, sql, args):
    con.execute("BEGIN IMMEDIATE")
    try:
        cur = con.execute(sql, args)
        con.execute("COMMIT")
        return cur.rowcount
    except Exception:
        con.execute("ROLLBACK")
        raise


# ---------------------------------------------------------------- cohorte
def cohorta(con, manifest: dict, folder_manifeste=None) -> str:
    """Cohorta = hash-ul manifestului (model, cod, configurație, ora exactă a înghețării, primul moment eligibil)."""
    m = _curat(manifest)
    for c in ("sha_model", "sha_cod", "configuratie", "inghetat_la_ms"):
        if c not in m:
            raise ValueError(f"manifest incomplet: {c}")
    m["config_sha"] = digest(encode(m["configuratie"]))
    cid = digest(encode({k: m[k] for k in ("sha_model", "sha_cod", "config_sha", "inghetat_la_ms")}))[:16]
    m["id"] = cid
    raw = encode(m)
    if not _scrie(con, "INSERT OR IGNORE INTO cohorta21 VALUES (?,?,?)", (cid, raw, digest(raw))):
        if citeste_cohorta(con, cid) != m:
            raise ValueError("cohortă conflictuală")
    if folder_manifeste is not None:
        f = Path(folder_manifeste) / f"{cid}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        if not f.exists():
            f.write_text(raw, encoding="utf-8")
    return cid


def citeste_cohorta(con, cid: str) -> dict:
    r = con.execute("SELECT payload, sha FROM cohorta21 WHERE id = ?", (cid,)).fetchone()
    if not r or digest(r[0]) != r[1]:
        raise ValueError("cohortă absentă sau modificată")
    return json.loads(r[0])


# ---------------------------------------------------------------- emitere
def cheie(cohorta_id, strategie, simbol, t, h) -> str:
    return digest(encode([cohorta_id, strategie, simbol, int(t), int(h)]))


def citeste(con, k: str) -> dict:
    r = con.execute("SELECT payload, sha FROM pred21 WHERE k = ?", (k,)).fetchone()
    if not r or digest(r[0]) != r[1]:
        raise ValueError("predicție absentă sau modificată")
    p = json.loads(r[0])
    if p["k"] != k:
        raise ValueError("cheie diferită")
    return p


def emite(con, *, cohorta_id, strategie, simbol, t, h, ultim_input, trasaturi, pondere, p=None, v_long=None, v_short=None,
          cost_pb=None, motiv=None, surse=None, context=None, now=ceas) -> str:
    """t = închiderea barei de referință (UTC ms, pe grila orizontului). `now` se injectează numai în teste."""
    at = int(now())
    c = citeste_cohorta(con, cohorta_id)
    if not all(type(v) is int for v in (t, h, ultim_input)):
        raise ValueError("tip sau unitate")
    if h not in (6, 24) or t % (h * H):
        raise ValueError("moment în afara grilei")
    if not (c["inghetat_la_ms"] < t):
        raise ValueError("moment neeligibil: nu e strict după înghețare")
    if ultim_input != t:
        raise Ratat("sursa veche: ultima bară disponibilă nu e bara închisă la momentul planificat")
    if not (t <= at <= t + c["configuratie"].get("fereastra_emitere_ms", FEREASTRA_EMITERE_MS)):
        raise Ratat("în afara ferestrei de emitere" if at > t else "emitere prematură")
    if not trasaturi:
        raise ValueError("lipsă trăsături")
    w = float(pondere)
    if not (math.isfinite(w) and -1.0 <= w <= 1.0):
        raise ValueError("pondere invalidă")
    k = cheie(cohorta_id, strategie, simbol, t, h)
    tr = _curat(trasaturi)
    pl = _curat(dict(k=k, cohorta=cohorta_id, sha_model=c["sha_model"], sha_cod=c["sha_cod"], config_sha=c["config_sha"],
                     strategie=strategie, simbol=simbol, t=t, h=h, ultim_input=ultim_input, emis=at, trasaturi=tr,
                     trasaturi_sha=digest(encode(tr)), pondere=w, sens=int(np.sign(w)), p=p, v_long=v_long, v_short=v_short,
                     cost_pb=cost_pb, motiv_abtinere=motiv if w == 0 else None, surse=surse or {}, context=context or {}))
    raw = encode(pl)
    if not _scrie(con, "INSERT OR IGNORE INTO pred21 VALUES (?,?,?,?,?,?,?,?)", (k, cohorta_id, t, h, strategie, simbol, raw, digest(raw))):
        old = citeste(con, k)
        if {**old, "emis": 0} != {**pl, "emis": 0}:
            dif = sorted(x for x in set(old) | set(pl) if x != "emis" and old.get(x) != pl.get(x))
            raise ValueError(f"predicție conflictuală ({', '.join(dif)})")
    return k


def lipsa(con, *, cohorta_id, strategie, simbol, t, h, motiv, now=ceas) -> str:
    k = cheie(cohorta_id, strategie, simbol, t, h)
    if con.execute("SELECT 1 FROM pred21 WHERE k = ?", (k,)).fetchone():
        return k                                                         # emisă la timp: nu e lipsă
    raw = encode(dict(k=k, cohorta=cohorta_id, strategie=strategie, simbol=simbol, t=int(t), h=int(h), motiv=str(motiv), detectat=int(now())))
    _scrie(con, "INSERT OR IGNORE INTO lipsa21 VALUES (?,?,?,?,?,?,?,?)", (k, cohorta_id, int(t), int(h), strategie, simbol, raw, digest(raw)))
    return k


# ---------------------------------------------------------------- jurnalul termenelor (M22 §1.3)
def jurnal_termen(con, T: int, payload: dict) -> bool:
    """Un rând per termen orar UTC: programat, început, final, durata pe etape, decalajul ceasului, cohortele eligibile, emise,
    ratate, starea și motivul. Doar adăugare; prima înregistrare a termenului rămâne."""
    k = str(int(T))
    raw = encode(_curat({**payload, "k": k, "T": int(T)}))
    return bool(_scrie(con, "INSERT OR IGNORE INTO termen21 VALUES (?,?,?,?)", (k, int(T), raw, digest(raw))))


def termene(con, de_la_ms: int = 0) -> list:
    out = []
    for k, pl, sha in con.execute("SELECT k, payload, sha FROM termen21 WHERE T >= ? ORDER BY T", (int(de_la_ms),)):
        if digest(pl) != sha:
            raise ValueError("jurnal de termene modificat")
        out.append(json.loads(pl))
    return out


def supraveghere(cale, acum_ms: int, intarziere_ms: int = 5 * 60_000, pornit_la_ms: int | None = None) -> dict:
    """Supraveghetorul INDEPENDENT al programului (rulat din alt fir decât emitentul): un fir viu poate lipsi de la toate orele
    importante. Alertă dacă termenul eligibil 00/06/12/18 nu are rând în jurnal la 5 minute după oră, sau dacă nicio oră nu a fost
    onorată în ultimele 75 de minute."""
    T6 = int(acum_ms) // (6 * H) * (6 * H)
    o = {"verificat_la": int(acum_ms), "urmatorul_termen_eligibil": T6 + 6 * H, "alerte": []}
    if not Path(cale).exists():
        o["alerte"].append("registrul M21 lipsește")
        return o
    con = sqlite3.connect(f"file:{cale}?mode=ro", uri=True, timeout=10)
    try:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'termen21'").fetchone():
            o["alerte"].append("jurnalul de termene lipsește (versiune veche a emitentului)")
            return o
        J = termene(con, int(acum_ms) - 72 * H)
        prim = con.execute("SELECT MIN(T) FROM termen21").fetchone()[0]
        coh = [json.loads(p)["inghetat_la_ms"] for (p,) in con.execute("SELECT payload FROM cohorta21")]
    finally:
        con.close()
    # termenele de dinaintea jurnalului (versiune veche) nu pot fi judecate aici: se văd în reconstrucție, nu ca alertă falsă
    start = pornit_la_ms if pornit_la_ms is not None else (prim if prim is not None else (max(coh) if coh else acum_ms))
    o["jurnal_de_la"] = prim
    on = [j for j in J if j.get("stare") == "onorat"]
    el = [j for j in on if j["T"] % (6 * H) == 0]
    o["ultimul_termen_onorat"] = on[-1]["T"] if on else None
    o["ultimul_termen_eligibil_onorat"] = el[-1]["T"] if el else None
    o["ratate_72h"] = [j["T"] for j in J if j.get("stare") == "ratat"]
    if T6 > start and acum_ms > T6 + intarziere_ms and not any(j["T"] == T6 for j in J):
        o["alerte"].append(f"termenul eligibil {T6} (00/06/12/18 UTC) nu apare în jurnal")
    elif any(j["T"] == T6 and j.get("stare") == "ratat" for j in J):
        o["alerte"].append(f"termenul eligibil {T6} a fost ratat: {next(j.get('motiv') for j in J if j['T'] == T6)}")
    if J and acum_ms - J[-1]["T"] > 75 * 60_000:
        o["alerte"].append("nicio oră onorată în ultimele 75 de minute: firul emitentului stă")
    if not J and acum_ms - start > 75 * 60_000:
        o["alerte"].append("niciun termen în jurnal de la pornire (peste 75 de minute)")
    try:
        o["indicator"] = indicator(cale, acum_ms, J)
    except Exception as ex:  # noqa: BLE001 — indicatorul nu oprește supravegherea
        o["indicator"] = {"stare": "neconfirmat", "motiv": f"indicator indisponibil: {str(ex)[:120]}"}
    return o


COTATIE_VECHE_MS = 10 * 60_000


def indicator(cale, acum_ms: int, J: list | None = None) -> dict:
    """[M23 P0.4] Indicatorul ușor publicat la pornire și la fiecare ciclu: ultima cotație, ultimul termen, versiunea fluxului,
    referința. „învechit” = cotația > 10 min sau niciun termen în 75 min; „neconfirmat” = ultimul termen eligibil onorat fără
    nicio predicție și fără nicio abținere explicită (zero termene ≠ zero ratări; un ciclu onorat fără prognoze nu e predicție).
    Starea curentă e separată de instantaneul de cercetare (registrul nu se modifică)."""
    acum_ms = int(acum_ms)
    con = sqlite3.connect(f"file:{cale}?mode=ro", uri=True, timeout=10)
    try:
        if J is None:
            J = termene(con, acum_ms - 72 * H)
        uc = con.execute("SELECT MAX(ts) FROM inst21").fetchone()[0]
        el = [j for j in J if j.get("stare") == "onorat" and j["T"] % (6 * H) == 0]
        ult = el[-1] if el else None
        acop = None
        if ult is not None:
            T = int(ult["T"])
            n_pred = con.execute("SELECT COUNT(*), COUNT(DISTINCT simbol) FROM pred21 WHERE t = ?", (T,)).fetchone()
            n_lips = con.execute("SELECT COUNT(*) FROM lipsa21 WHERE t = ?", (T,)).fetchone()[0]
            acop = {"T": T, "predictii": int(n_pred[0]), "simboluri": int(n_pred[1]), "abtineri_sau_lipsa": int(n_lips),
                    "cohorte_eligibile": len(ult.get("cohorte_eligibile") or [])}
    finally:
        con.close()
    ref = None
    try:
        rp = Path(cale).parent / "referinta_m21.json"
        if rp.exists():
            ref = (json.loads(rp.read_text(encoding="utf-8")) or {}).get("cohorta")
    except Exception:  # noqa: BLE001
        ref = None
    try:
        from .emitent_m21 import sha_flux
        versiune = sha_flux()
    except Exception:  # noqa: BLE001
        versiune = None
    o = {"ultima_cotatie_ms": uc, "ultimul_termen": J[-1]["T"] if J else None, "versiune_flux": versiune, "referinta": ref,
         "acoperire_ultimul_eligibil": acop}
    if uc is None or acum_ms - int(uc) > COTATIE_VECHE_MS:
        o["stare"], o["motiv"] = "învechit", "cotație lipsă sau mai veche de 10 minute"
    elif not J or acum_ms - int(J[-1]["T"]) > 75 * 60_000:
        o["stare"], o["motiv"] = "învechit", "niciun termen onorat în ultimele 75 de minute"
    elif acop is not None and acop["cohorte_eligibile"] and acop["predictii"] + acop["abtineri_sau_lipsa"] == 0:
        o["stare"], o["motiv"] = "neconfirmat", "ultimul termen eligibil onorat fără predicții și fără abțineri explicite"
    elif not ref:
        o["stare"], o["motiv"] = "neconfirmat", "fără referință declarată"
    else:
        o["stare"], o["motiv"] = "ok", "cotație proaspătă, termene onorate, fiecare cohortă eligibilă a prezis sau s-a abținut explicit"
    return o


# ---------------------------------------------------------------- cotații
def instantaneu(con, randuri: list) -> int:
    """randuri: (ts_receptie, simbol, bid, ask, bid_size, ask_size, mark, funding_rel, sursa, server_ts)."""
    if not randuri:
        return 0
    con.execute("BEGIN IMMEDIATE")
    try:
        n = con.executemany("INSERT OR IGNORE INTO inst21 VALUES (?,?,?,?,?,?,?,?,?,?)", randuri).rowcount
        con.execute("COMMIT")
        return n
    except Exception:
        con.execute("ROLLBACK")
        raise


def cotatie_dupa(con, simbol: str, ts: int, tol_ms: int = TOLERANTA_COTATIE_MS):
    """Prima cotație bilaterală VALIDĂ strict după `ts`, în toleranța fixată (nu cea mai apropiată în valoare absolută)."""
    r = con.execute("SELECT ts, bid, ask, bid_size, ask_size, sursa FROM inst21 WHERE simbol = ? AND ts > ? AND ts <= ? "
                    "AND bid > 0 AND ask >= bid ORDER BY ts LIMIT 1", (simbol, int(ts), int(ts) + int(tol_ms))).fetchone()
    return None if r is None else {"ts": r[0], "bid": r[1], "ask": r[2], "bid_size": r[3], "ask_size": r[4], "sursa": r[5]}


def _scrie_exec(con, k, faza, pl):
    raw = encode(_curat({**pl, "k": k, "faza": faza}))
    _scrie(con, "INSERT OR IGNORE INTO exec21 VALUES (?,?,?,?)", (k, faza, raw, digest(raw)))


def _exec(con, k, faza):
    r = con.execute("SELECT payload, sha FROM exec21 WHERE k = ? AND faza = ?", (k, faza)).fetchone()
    if r is None:
        return None
    if digest(r[0]) != r[1]:
        raise ValueError("execuție modificată")
    return json.loads(r[0])


def maturizeaza(con, finantare, now=ceas) -> dict:
    """Punctează predicțiile scadente NUMAI din registru: intrarea = prima cotație după emitere, ieșirea = prima cotație după
    intrare + H; finanțarea = ratele relative orare din (intrare, ieșire]. `finantare(simbol, de_la_ms, pana_la_ms)` întoarce lista
    ratelor sau None dacă seria e incompletă. Nicio funcție de decizie nu e apelată aici."""
    acum = int(now())
    st = {"intrari": 0, "iesiri": 0, "rezultate": 0, "lipsa_cotatie": 0, "lipsa_finantare": 0, "in_asteptare": 0}
    for (k,) in con.execute("SELECT p.k FROM pred21 p LEFT JOIN out21 o ON o.k = p.k WHERE o.k IS NULL ORDER BY p.t").fetchall():
        p = citeste(con, k)
        e = _exec(con, k, "intrare")
        if e is None:
            if acum <= p["emis"] + TOLERANTA_COTATIE_MS:
                st["in_asteptare"] += 1
                continue
            q = cotatie_dupa(con, p["simbol"], p["emis"])
            if q is None:
                _scrie_exec(con, k, "intrare", {"stare": "lipsă cotație", "cerut": p["emis"]})
                st["lipsa_cotatie"] += 1
                continue
            e = {"stare": "umplut", "cerut": p["emis"], **q}
            _scrie_exec(con, k, "intrare", e)
            st["intrari"] += 1
        if e.get("stare") != "umplut":
            continue
        tinta = int(e["ts"]) + p["h"] * H
        x = _exec(con, k, "iesire")
        if x is None:
            if acum <= tinta + TOLERANTA_COTATIE_MS:
                st["in_asteptare"] += 1
                continue
            q = cotatie_dupa(con, p["simbol"], tinta - 1)                # prima cotație la sau după scadență
            if q is None:
                _scrie_exec(con, k, "iesire", {"stare": "lipsă cotație", "cerut": tinta})
                st["lipsa_cotatie"] += 1
                continue
            x = {"stare": "umplut", "cerut": tinta, **q}
            _scrie_exec(con, k, "iesire", x)
            st["iesiri"] += 1
        if x.get("stare") != "umplut":
            continue
        rate = finantare(p["simbol"], int(e["ts"]), int(x["ts"]))
        if rate is None or len(rate) < p["h"]:
            st["lipsa_finantare"] += 1                                    # rămâne neevaluat; se reîncearcă la următoarea rulare
            continue
        m0 = (float(e["bid"]) + float(e["ask"])) / 2
        # [M22] convenția unică: costul orar pe unitate = rata orei × referința orei; în pb față de mijlocul intrării
        fin = sum(r[1] * r[2] for r in rate) / m0 if isinstance(rate[0], (tuple, list)) else sum(rate)
        r = rezultat(p, e, x, fin)
        raw = encode(_curat(r))
        _scrie(con, "INSERT OR IGNORE INTO out21 VALUES (?,?,?)", (k, raw, digest(raw)))
        st["rezultate"] += 1
    return st


def rezultat(p: dict, e: dict, x: dict, fin_rel: float) -> dict:
    """Netul în pb pe nominalul de la mijlocul intrării, pe ambele sensuri; ponderea emisă alege rezultatul (abținere = 0)."""
    b0, a0, b1, a1 = float(e["bid"]), float(e["ask"]), float(x["bid"]), float(x["ask"])
    m0, m1 = (b0 + a0) / 2, (b1 + a1) / 2
    brut = (m1 - m0) / m0 * 1e4
    fx = (COMISION_PB + ALUNECARE_PB) * 1e-4
    cost_l = ((a0 - m0) + (m1 - b1)) / m0 * 1e4 + fx * (a0 + b1) / m0 * 1e4
    cost_s = ((m0 - b0) + (a1 - m1)) / m0 * 1e4 + fx * (b0 + a1) / m0 * 1e4
    fin = fin_rel * 1e4                                                    # LONG plătește rata pozitivă
    L, S = brut - cost_l - fin, -brut - cost_s + fin
    w = float(p["pondere"])
    alege = (lambda l, s: w * l if w > 0 else (-w * s if w < 0 else 0.0))
    return {"k": p["k"], "intrare_ts": e["ts"], "iesire_ts": x["ts"], "brut_long_pb": brut, "cost_long_pb": cost_l, "cost_short_pb": cost_s,
            "finantare_long_pb": fin, "L_pb": L, "S_pb": S, "net_pb": alege(L, S),
            "net_cost50_pb": alege(brut - STRES * cost_l - fin, -brut - STRES * cost_s + fin), "pondere": w}


def revizuieste(con, k: str, payload: dict, motiv: str, now=ceas):
    """O revizie distinctă, cu explicație. Rezultatul original nu se suprascrie."""
    citeste(con, k)
    raw = encode(_curat({"k": k, "motiv": motiv, "la": int(now()), **payload}))
    _scrie(con, "INSERT INTO rev21 (k, payload, sha) VALUES (?,?,?)", (k, raw, digest(raw)))


# ---------------------------------------------------------------- integritate
def verifica(con, folder_manifeste=None) -> dict:
    """Amprenta fiecărui rând, trigger-ele doar-adăugare, legătura rezultat → predicție și manifestele arhivate."""
    prob = []
    trig = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")}
    for t in TABELE:
        for op in ("UPDATE", "DELETE"):
            if f"ban_{op}_{t}" not in trig:
                prob.append(f"lipsește protecția {op} pe {t}")
    for t, kc in (("cohorta21", "id"), ("pred21", "k"), ("lipsa21", "k"), ("exec21", "k"), ("out21", "k"), ("rev21", "k"), ("termen21", "k")):
        for k, pl, sha in con.execute(f"SELECT {kc}, payload, sha FROM {t}"):
            if digest(pl) != sha:
                prob.append(f"{t}: amprentă greșită la {str(k)[:12]}")
                continue
            d = json.loads(pl)
            if t != "cohorta21" and d.get("k") != k:
                prob.append(f"{t}: cheie diferită la {str(k)[:12]}")
    for t in ("post22", "durata22"):                                     # [M22] tabelele duratei, dacă există
        if con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (t,)).fetchone():
            for k, pl, sha in con.execute(f"SELECT k, payload, sha FROM {t}"):
                if digest(pl) != sha or json.loads(pl).get("k") != k:
                    prob.append(f"{t}: amprentă greșită la {str(k)[:12]}")
    orfane = con.execute("SELECT COUNT(*) FROM out21 o LEFT JOIN pred21 p ON p.k = o.k WHERE p.k IS NULL").fetchone()[0]
    if orfane:
        prob.append(f"{orfane} rezultate fără predicție inițială")
    if folder_manifeste is not None:
        for cid, pl in con.execute("SELECT id, payload FROM cohorta21"):
            f = Path(folder_manifeste) / f"{cid}.json"
            if not f.exists() or f.read_text(encoding="utf-8") != pl:
                prob.append(f"manifestul cohortei {cid} lipsește sau diferă de arhivă")
    return {"ok": not prob, "probleme": prob[:50]}


# ---------------------------------------------------------------- metrici prospective (numai din registru)
def _ic(z, seed=21, bloc=7, n=2000):
    z = np.asarray(z, float)
    if z.size < 3:
        return [None, None]
    rng = np.random.default_rng(seed)
    k = int(math.ceil(z.size / bloc))
    idx = ((rng.integers(0, z.size, (n, k))[:, :, None] + np.arange(bloc)) % z.size).reshape(n, -1)[:, : z.size]
    m = z[idx].mean(axis=1)
    return [round(float(np.percentile(m, 2.5)), 3), round(float(np.percentile(m, 97.5)), 3)]


def _p(z, seed=22, bloc=7, n=2000):
    z = np.asarray(z, float)
    if z.size < 3:
        return 1.0
    obs = z.mean()
    rng = np.random.default_rng(seed)
    k = int(math.ceil(z.size / bloc))
    idx = ((rng.integers(0, z.size, (n, k))[:, :, None] + np.arange(bloc)) % z.size).reshape(n, -1)[:, : z.size]
    return round(float(((z - obs)[idx].mean(axis=1) >= obs).mean()), 4)


def tabel(con) -> pd.DataFrame:
    """Predicțiile cu rezultatul lor (asociere exactă pe cheie); rândurile fără rezultat au starea lor."""
    rows = []
    for k, pl, sha in con.execute("SELECT k, payload, sha FROM pred21"):
        if digest(pl) != sha:
            raise ValueError("registru corupt: amprentă greșită")
        p = json.loads(pl)
        o = con.execute("SELECT payload, sha FROM out21 WHERE k = ?", (k,)).fetchone()
        r = {}
        if o:
            if digest(o[0]) != o[1]:
                raise ValueError("registru corupt: rezultat modificat")
            r = json.loads(o[0])
        e = _exec(con, k, "intrare")
        x = _exec(con, k, "iesire")
        stare = "maturizată" if r else ("lipsă cotație" if (e or {}).get("stare") == "lipsă cotație" or (x or {}).get("stare") == "lipsă cotație"
                                        else "în așteptare")
        tr = p.get("trasaturi") or {}
        rows.append({"k": k, "cohorta": p["cohorta"], "strategie": p["strategie"], "simbol": p["simbol"], "t": p["t"], "h": p["h"],
                     "emis": p["emis"], "pondere": p["pondere"], "stare": stare, "vol": tr.get("vol"), "beta": tr.get("beta"),
                     "m_trecut": (p.get("context") or {}).get("m_trecut"), **{c: r.get(c) for c in ("L_pb", "S_pb", "net_pb", "net_cost50_pb",
                                                                                                    "brut_long_pb", "cost_long_pb", "cost_short_pb",
                                                                                                    "finantare_long_pb")}})
    return pd.DataFrame(rows)


def _net(w, L, S):
    w = np.asarray(w, float)
    return np.where(w > 0, w * L, np.where(w < 0, -w * S, 0.0))


def evalueaza_strategie(G: pd.DataFrame, seed=7, trageri=200) -> dict:
    """G: rândurile maturizate ale unei strategii (un orizont, o cohortă), cu L/S pe fiecare (moment, activ)."""
    G = G.sort_values(["t", "simbol"]).reset_index(drop=True)
    w = G["pondere"].to_numpy(float)
    L, S = G["L_pb"].to_numpy(float), G["S_pb"].to_numpy(float)
    b = G["brut_long_pb"].to_numpy(float)
    f = G["finantare_long_pb"].to_numpy(float)
    L50, S50 = b - STRES * G["cost_long_pb"].to_numpy(float) - f, -b - STRES * G["cost_short_pb"].to_numpy(float) + f
    zi = pd.to_datetime(G["t"], unit="ms", utc=True).dt.date.to_numpy()
    t = G["t"].to_numpy()

    def zil(v):
        return pd.Series(v).groupby(zi).mean()
    net, net50 = _net(w, L, S), _net(w, L50, S50)
    poz = w != 0
    zn, z50 = zil(net), zil(net50)
    m = {"pozitii": int(poz.sum()), "abtineri": int((~poz).sum()), "zile": int(len(zn)), "zile_cu_pozitii": int(pd.Series(zi[poz]).nunique()),
         "net_mediu_pb": round(float(net[poz].mean()), 3) if poz.any() else None, "pe_decizie_zilnic_pb": round(float(zn.mean()), 3) if len(zn) else None,
         "ic95_pe_decizie_pb": _ic(zn.to_numpy()), "ic95_cost50_pb": _ic(z50.to_numpy()), "p_cost50": _p(z50.to_numpy())}
    if len(zn) >= 3:
        m["fara_cele_mai_bune_5_zile_pb"] = round(float(zn.sort_values().iloc[:-5].mean()), 3) if len(zn) > 5 else None
    # martorii, pe aceleași momente și active (aceleași cotații și aceeași finanțare)
    wt = pd.Series(w).groupby(t).transform("mean").to_numpy()
    mart = {"numerar": np.zeros(len(G)), "long": L, "short": S, "cos_expunere_neta": _net(wt, L, S),
            "expunere_constanta": _net(np.full(len(G), w.mean()), L, S)}
    mt = G["m_trecut"].to_numpy(float)
    if np.isfinite(mt).all():
        mart["directie_comuna"] = _net(np.where(mt >= 0, 1.0, -1.0), L, S)
    rng = np.random.default_rng(seed)
    gm = pd.factorize(t)[0]
    vol, beta = G["vol"].astype(float), G["beta"].astype(float)
    if vol.notna().all() and beta.notna().all():
        sc = (pd.Series(vol.rank(method="first")).groupby(t).rank(method="first") + pd.Series(beta.rank(method="first")).groupby(t).rank(method="first"))
        sc = sc.groupby(t).rank(method="first").to_numpy()
        n = pd.Series(t).groupby(t).transform("size").to_numpy()
        gr = gm * 3 + np.minimum(2, ((sc - 1) * 3 // n).astype(int))
    else:
        gr = gm

    def perm(grp):
        o = np.argsort(grp, kind="stable")
        pr = np.lexsort((rng.random(len(w)), grp))
        out = np.empty_like(w)
        out[pr] = w[o]
        return out
    mart["selectie_moment"] = np.mean([_net(perm(gm), L, S) for _ in range(trageri)], axis=0)
    mart["selectie_grup_risc"] = np.mean([_net(perm(gr), L, S) for _ in range(trageri)], axis=0)
    fd = {}
    for k, v in mart.items():
        d = (zn - zil(v)).to_numpy()
        fd[k] = {"dif_pb": round(float(d.mean()), 3) if len(d) else None, "ic95": _ic(d), "p": _p(d), "zile": int(len(d)),
                 "descriptiv": k in ("long", "short", "directie_comuna")}
    d = (zil(mart["cos_expunere_neta"]) - zil(mart["expunere_constanta"])).to_numpy()
    fd["sincronizare"] = {"dif_pb": round(float(d.mean()), 3) if len(d) else None, "ic95": _ic(d), "p": _p(d)}
    if vol.notna().all():
        s = (np.nanmedian(vol) / vol).to_numpy(float)                   # scalare cunoscută la decizie
        d = (zil(net * s) - zil(mart["cos_expunere_neta"] * s)).to_numpy()
        fd["risc_comparabil"] = {"dif_pb": round(float(d.mean()), 3) if len(d) else None, "ic95": _ic(d), "p": _p(d)}
    m["fata_de_martori"] = fd
    return m


def metrici_prospective(cale, folder_manifeste=None, cohorta: str | None = None) -> dict:
    """Pe orizont și strategie, numai din predicțiile emise la timp și maturizate. Cu `cohorta` (ID complet): numai acea cohortă,
    cu chei simple (fără amestec). Fără: cohortele multiple primesc chei „strategie@id6”. Registru corupt → excepție."""
    con = sqlite3.connect(f"file:{cale}?mode=ro", uri=True, timeout=15)
    try:
        v = verifica(con, folder_manifeste)
        if not v["ok"]:
            raise ValueError("registru corupt: " + "; ".join(v["probleme"][:5]))
        T = tabel(con)
        lip = pd.read_sql("SELECT cohorta, strategie, h, COUNT(*) AS n FROM lipsa21 GROUP BY cohorta, strategie, h", con)
    finally:
        con.close()
    out = {}
    if T.empty:
        return out
    if cohorta is not None:
        T = T[T["cohorta"] == cohorta].copy()
        lip = lip[lip["cohorta"] == cohorta]
        if T.empty:
            return out
    ncoh = T.groupby(["h", "strategie"])["cohorta"].transform("nunique")
    T["cheie_strategie"] = np.where(ncoh > 1, T["strategie"] + "@" + T["cohorta"].str[:6], T["strategie"])   # cohortele nu se amestecă
    for (h, s, co), G in T.groupby(["h", "cheie_strategie", "cohorta"]):
        o = out.setdefault(str(int(h)), {})
        L = lip[(lip["h"] == h) & (lip["strategie"] == s.split("@")[0]) & (lip["cohorta"] == co)] if len(lip) else lip
        acop = {"cohorta": co, "emise": int(len(G)), "maturizate": int((G["stare"] == "maturizată").sum()),
                "in_asteptare": int((G["stare"] == "în așteptare").sum()), "lipsa_cotatie": int((G["stare"] == "lipsă cotație").sum()),
                "ratate": int(L["n"].sum()) if len(L) else 0}
        M = G[G["stare"] == "maturizată"]
        r = evalueaza_strategie(M) if len(M) else {"pozitii": 0, "zile": 0}
        r["acoperire"] = acop
        o[s] = r
    return out
