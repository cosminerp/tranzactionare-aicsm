"""Mandatul 12 §4 (sesiunea principală, 11.12.2026): compania își organizează singură birourile virtuale și departamentele.

Nașterile de analiști există deja în academie (`academy.Academie.examineaza`): la retragerea unui candidat sub martor se
creează automat ipoteza următoare, cu părinte, declanșator (eroarea măsurată) și criteriul de respingere (REGULI). Aici:

  * BIROU VIRTUAL: o misiune distinctă (același rol, pe birouri diferite: de ex. „știri pe toate piețele”) și candidați
    COMPLEMENTARI — fiecare util în propriul experiment (contribuția medie față de firmă > 0 pe ≥ 24 de bare mature,
    nemarcat duplicat) și cu corelația zilnică a contribuțiilor < 0,5 față de toți membrii deja aleși. Un candidat cu
    corelație ≥ 0,9 față de un membru e refuzat ca duplicat (motivul scris). Identitatea = amprenta membrilor: după
    repornire, aceeași unitate (nicio dublură).
  * CALIFICARE: pe zile prospective, biroul virtual (bugetul comun împărțit egal între membri) față de cel mai bun membru
    singur și față de biroul părinte (firma fără contribuții = 0), pe aceleași zile: calificat dacă limita inferioară a
    intervalului (bootstrap pe zile) e peste 0 și peste a celui mai bun membru; altfel suspendat; suspendat încă 14 zile
    sau cu membri retrași → arhivat. Ciclul: creat → activ → evaluat → calificat / suspendat / arhivat; istoric append-only.
  * DEPARTAMENT: ≥ 2 birouri virtuale calificate ale aceleiași familii; păstrat numai dacă decizia comună e mai bună decât
    traseul direct al birourilor la CIO pe aceleași zile (sau egală cu mai puține poziții = cost mai mic).

Totul în simulare; nicio unitate nu primește acces la ordine sau la capital real."""
from __future__ import annotations

import hashlib
import json
import time

import numpy as np
import pandas as pd

H = 3_600_000
ZI = 24 * H
VERSIUNE = "organizare-1"
REGULI = {"versiune": VERSIUNE, "min_bare_util": 24, "corelatie_complementar": 0.5, "corelatie_duplicat": 0.9, "min_zile_calificare": 14,
          "arhivare_dupa_zile_suspendat": 14, "max_membri": 6, "bootstrap": 2000, "alfa": 0.05}
FAMILII = {"R01": "selecție: trend", "R02": "selecție: revenire", "R03": "selecție: breakout", "R04": "cost", "R05": "funding",
           "R06": "știri", "R07": "valoare relativă", "R08": "regim", "R09": "specialist LONG", "R10": "specialist SHORT"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS org_unitati (unitate_id TEXT PRIMARY KEY, tip TEXT, parinte TEXT, misiune TEXT, membri TEXT, creat_la INTEGER,
  stare TEXT, stare_la INTEGER, motiv TEXT, rezultat TEXT);
CREATE TABLE IF NOT EXISTS org_istoric (id INTEGER PRIMARY KEY AUTOINCREMENT, unitate_id TEXT, ts INTEGER, stare TEXT, motiv TEXT);
CREATE TABLE IF NOT EXISTS org_refuzuri (zi INTEGER, misiune TEXT, candidat TEXT, motiv TEXT, PRIMARY KEY (zi, misiune, candidat)) WITHOUT ROWID;
"""


def _tabel(con, t):
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (t,)).fetchone() is not None


def _contributii(con) -> pd.DataFrame:
    """Contribuția fiecărui candidat pe fiecare bară matură: netul firmei CU el − netul firmei, pe aceleași prețuri."""
    return pd.read_sql("SELECT c.ts, c.analyst_id, c.model, c.provenienta, c.net_pb - b.net_pb AS contrib FROM inf_decizii c JOIN inf_decizii b ON "
                       "b.ts = c.ts AND b.desk = c.desk AND b.varianta = 'baza' WHERE c.varianta = 'cu' AND c.stare = 'complete' AND b.stare = 'complete'", con)


def _ci_jos(z: np.ndarray, seed: int) -> float:
    rng = np.random.default_rng(seed)
    return float(np.quantile(rng.choice(z, size=(REGULI["bootstrap"], len(z)), replace=True).mean(axis=1), REGULI["alfa"] / 2))


def _ist(con, uid, ts, stare, motiv):
    con.execute("INSERT INTO org_istoric (unitate_id, ts, stare, motiv) VALUES (?,?,?,?)", (uid, int(ts), stare, motiv))


def _stare(con, uid, stare, ts, motiv, rezultat=None):
    con.execute("UPDATE org_unitati SET stare = ?, stare_la = ?, motiv = ?, rezultat = COALESCE(?, rezultat) WHERE unitate_id = ?",
                (stare, int(ts), motiv, json.dumps(rezultat) if rezultat is not None else None, uid))
    _ist(con, uid, ts, stare, motiv)


def infiinteaza(con, acum: int, C: pd.DataFrame) -> dict:
    """Birouri virtuale noi din candidații utili și complementari ai fiecărei misiuni; refuzurile au motivul scris."""
    zi = acum // ZI
    dup = set()
    if _tabel(con, "inf_examen"):
        dup = {f"{a}|{m}" for a, m in con.execute("SELECT analyst_id, model FROM inf_examen WHERE duplicat IS NOT NULL").fetchall()}
    C = C.assign(cheie=C["analyst_id"] + "|" + C["model"], rol=C["analyst_id"].str.split("-").str[1], z=C["ts"] // ZI)
    noi, refuz = 0, []
    for rol, g in C.groupby("rol"):
        st = g.groupby("cheie").agg(n=("contrib", "size"), m=("contrib", "mean"))
        utili = st[(st["n"] >= REGULI["min_bare_util"]) & (st["m"] > 0) & ~st.index.isin(dup)].sort_values("m", ascending=False)
        if len(utili) < 2:
            continue
        Z = g[g["cheie"].isin(utili.index)].pivot_table(index="z", columns="cheie", values="contrib", aggfunc="sum")
        alesi = []
        for k in utili.index:
            if len(alesi) >= REGULI["max_membri"]:
                break
            if any(k.split("|")[0] == a.split("|")[0] for a in alesi):
                continue                                         # un analist o singură dată (versiunea lui cea mai bună)
            cor = {a: Z[[k, a]].dropna().corr().iloc[0, 1] if Z[[k, a]].dropna().shape[0] >= 5 else np.nan for a in alesi}
            mx = max([c for c in cor.values() if c == c], default=0.0)
            if mx >= REGULI["corelatie_duplicat"]:
                refuz.append((zi, FAMILII[rol], k, f"duplicat: corelație {mx:.2f} ≥ {REGULI['corelatie_duplicat']} cu un membru ales"))
            elif mx >= REGULI["corelatie_complementar"]:
                refuz.append((zi, FAMILII[rol], k, f"necomplementar: corelație {mx:.2f} ≥ {REGULI['corelatie_complementar']}"))
            else:
                alesi.append(k)
        if len(alesi) < 2:
            continue
        uid = "VB-" + rol + "-" + hashlib.sha1("|".join(sorted(alesi)).encode()).hexdigest()[:8]
        cur = con.execute("INSERT OR IGNORE INTO org_unitati VALUES (?,?,?,?,?,?,?,?,?,NULL)",
                          (uid, "birou_virtual", f"rol {rol} pe birouri diferite", f"{FAMILII[rol]} pe toate piețele (misiune distinctă de birourile pe sectoare)",
                           json.dumps(sorted(alesi)), int(acum), "creat", int(acum),
                           f"{len(alesi)} candidați utili și complementari (corelația zilnică a contribuțiilor < {REGULI['corelatie_complementar']})"))
        if cur.rowcount:
            _ist(con, uid, acum, "creat", f"membri {', '.join(sorted(alesi))}")
            noi += 1
    con.executemany("INSERT OR IGNORE INTO org_refuzuri VALUES (?,?,?,?)", refuz)
    return {"noi": noi, "refuzuri": len(refuz)}


def evalueaza(con, acum: int, C: pd.DataFrame) -> dict:
    C = C[C["provenienta"] == "shadow_prospectiv"].assign(cheie=lambda d: d["analyst_id"] + "|" + d["model"], z=lambda d: d["ts"] // ZI)
    activi = {f"{a}|{m}" for a, m in con.execute("SELECT analyst_id, model FROM acad_trials WHERE stare IN ('in_examinare', 'promovat_cercetare')")} \
        if _tabel(con, "acad_trials") else set()
    schimb = 0
    for uid, membri, creat, stare, stare_la in con.execute(
            "SELECT unitate_id, membri, creat_la, stare, stare_la FROM org_unitati WHERE tip = 'birou_virtual' AND stare != 'arhivat'").fetchall():
        mem = json.loads(membri)
        if activi and not all(m in activi for m in mem):
            _stare(con, uid, "arhivat", acum, "membri retrași de academie: misiunea nu mai are echipa cu care a fost calificată")
            schimb += 1
            continue
        Z = C[C["cheie"].isin(mem) & (C["ts"] >= creat)].pivot_table(index="z", columns="cheie", values="contrib", aggfunc="sum").dropna()
        if stare == "creat" and len(Z):
            _stare(con, uid, "activ", acum, f"prima zi cu rezultate mature după înființare ({len(Z)} zile)")
            stare, schimb = "activ", schimb + 1
        if len(Z) < REGULI["min_zile_calificare"]:
            continue
        birou = Z.mean(axis=1).to_numpy(float)
        best = Z.mean().idxmax()
        seed = int(hashlib.sha1(uid.encode()).hexdigest()[:6], 16)
        lo_b, lo_m = _ci_jos(birou, seed), _ci_jos(Z[best].to_numpy(float), seed + 1)
        rez = {"zile": int(len(Z)), "birou_pb_zi": float(birou.mean()), "ci_jos_birou": lo_b, "cel_mai_bun_membru": best,
               "membru_pb_zi": float(Z[best].mean()), "ci_jos_membru": lo_m, "parinte_pb_zi": 0.0}
        if stare in ("activ", "creat"):
            _stare(con, uid, "evaluat", acum, f"{len(Z)} zile prospective", rez)
            stare, schimb = "evaluat", schimb + 1
        if lo_b > 0 and lo_b > lo_m:
            if stare != "calificat":
                _stare(con, uid, "calificat", acum, f"limita inferioară {lo_b:+.2f} pb/zi > 0 și > cea a celui mai bun membru ({lo_m:+.2f})", rez)
                schimb += 1
        elif stare != "suspendat":
            _stare(con, uid, "suspendat", acum, f"limita inferioară {lo_b:+.2f} pb/zi nu bate 0 și cel mai bun membru ({lo_m:+.2f})", rez)
            schimb += 1
        elif acum - int(stare_la) >= REGULI["arhivare_dupa_zile_suspendat"] * ZI:
            _stare(con, uid, "arhivat", acum, f"suspendat {REGULI['arhivare_dupa_zile_suspendat']} zile fără revenire", rez)
            schimb += 1
    return {"schimbari": schimb}


def departamente(con, acum: int, C: pd.DataFrame) -> dict:
    q = con.execute("SELECT unitate_id, membri, misiune FROM org_unitati WHERE tip = 'birou_virtual' AND stare = 'calificat'").fetchall()
    fam = {}
    for uid, mem, mis in q:
        fam.setdefault(mis.split(" pe ")[0], []).append((uid, json.loads(mem)))
    noi = 0
    Cp = C[C["provenienta"] == "shadow_prospectiv"].assign(cheie=lambda d: d["analyst_id"] + "|" + d["model"], z=lambda d: d["ts"] // ZI)
    for f, bs in fam.items():
        if len(bs) < 2:
            continue
        ser = {uid: Cp[Cp["cheie"].isin(mem)].groupby("z")["contrib"].mean() for uid, mem in bs}
        D = pd.DataFrame(ser).dropna()
        if len(D) < REGULI["min_zile_calificare"]:
            continue
        comun, direct = D.mean(axis=1), D.sum(axis=1) / len(bs)
        uid = "DP-" + hashlib.sha1("|".join(sorted(b[0] for b in bs)).encode()).hexdigest()[:8]
        ok = comun.mean() > direct.mean()
        cur = con.execute("INSERT OR IGNORE INTO org_unitati VALUES (?,?,?,?,?,?,?,?,?,?)",
                          (uid, "departament", None, f"{f}: coordonează {len(bs)} birouri virtuale", json.dumps(sorted(b[0] for b in bs)), int(acum),
                           "calificat" if ok else "suspendat", int(acum),
                           "decizia comună bate traseul direct la CIO" if ok else "decizia comună nu bate traseul direct la CIO: birourile rămân directe",
                           json.dumps({"comun_pb_zi": float(comun.mean()), "direct_pb_zi": float(direct.mean()), "zile": int(len(D))})))
        if cur.rowcount:
            _ist(con, uid, acum, "creat", f"{len(bs)} birouri calificate în familia {f}")
            noi += 1
    return {"noi": noi}


def pas(con, acum: int | None = None) -> dict:
    acum = int(acum if acum is not None else time.time() * 1000)
    if not _tabel(con, "inf_decizii"):
        return {"sarit": "experimentele de influență nu există încă"}
    con.executescript(SCHEMA)
    r = con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'organizare_zi'").fetchone() if _tabel(con, "acad_puls") else None
    if r and int(r[0]) == acum // ZI:
        return {"sarit": "organizarea zilei e făcută"}
    C = _contributii(con)
    out = {"infiintare": infiinteaza(con, acum, C), "evaluare": evalueaza(con, acum, C), "departamente": departamente(con, acum, C)}
    if _tabel(con, "acad_puls"):
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('organizare_zi', ?, ?)", (str(acum // ZI), acum))
    con.commit()
    return out


def arbore(con) -> dict:
    """Arborele: birourile pe sectoare (20) → analiști → încercări (cu părinte); birourile virtuale și departamentele, cu motivul."""
    out = {"versiune": VERSIUNE, "reguli": REGULI, "unitati": [], "istoric": [], "refuzuri": [], "nasteri": {}}
    if _tabel(con, "acad_trials"):
        r = con.execute("SELECT COUNT(*), SUM(CASE WHEN generatie > 1 THEN 1 ELSE 0 END), MIN(CASE WHEN generatie > 1 THEN creat_la END) FROM acad_trials").fetchone()
        prima = con.execute("SELECT trial_id, analyst_id, model, parinte, generatie, ipoteza, motiv, creat_la FROM acad_trials WHERE generatie > 1 "
                            "ORDER BY creat_la, trial_id LIMIT 1").fetchone()
        ult = con.execute("SELECT trial_id, analyst_id, model, parinte, generatie, ipoteza, motiv, creat_la FROM acad_trials WHERE generatie > 1 "
                          "ORDER BY creat_la DESC, trial_id DESC LIMIT 1").fetchone()
        k = ("trial_id", "analyst_id", "model", "parinte", "generatie", "ipoteza", "motiv", "creat_la")
        out["nasteri"] = {"incercari": r[0], "nascute_automat": r[1] or 0, "prima": dict(zip(k, prima)) if prima else None,
                          "ultima": dict(zip(k, ult)) if ult else None,
                          "criteriu_respingere": "examenul academiei (REGULI): sub martor pe ≥ 48 de bare → retras; limita superioară sub 0 → respins"}
    if not _tabel(con, "org_unitati"):
        return out
    cols = ("unitate_id", "tip", "parinte", "misiune", "membri", "creat_la", "stare", "stare_la", "motiv", "rezultat")
    out["unitati"] = [dict(zip(cols, r)) for r in con.execute(f"SELECT {', '.join(cols)} FROM org_unitati ORDER BY creat_la DESC LIMIT 100")]
    out["istoric"] = [dict(zip(("unitate_id", "ts", "stare", "motiv"), r)) for r in con.execute(
        "SELECT unitate_id, ts, stare, motiv FROM org_istoric ORDER BY id DESC LIMIT 50")]
    out["refuzuri"] = [dict(zip(("zi", "misiune", "candidat", "motiv"), r)) for r in con.execute(
        "SELECT * FROM org_refuzuri ORDER BY zi DESC LIMIT 50")]
    return out
