"""„Cine urmează?” (mandatul 05): când o piață A face o mișcare proprie mare, firma spune ÎNAINTE de rezultat care piețe B
sunt candidate să urmeze, în ce sens, în cât timp și cu ce probabilitate — sau „nimeni cu probabilitate suficientă”.
La termen află singură ce s-a întâmplat și își reface relațiile numai din rezultate mature. În umbră; nu trimite ordine.

Definiții înghețate (REGULI, versiunea `urmeaza-1`; se schimbă numai cu versiune nouă):
  bara t         lumânarea orară deschisă la t; se închide (și devine cunoscută) la t + 1 h = momentul T al prognozei;
  factorul comun mediana randamentelor orare ale pieței-pilot; beta fiecărei piețe din cele 168 h de DINAINTE;
  șoc            mișcarea reziduală (randament − beta × factor) de cel puțin 2,5 volatilități anterioare și ≥ 40 pb;
  „urmează”      prima atingere, în 1 / 3 / 6 h după T, a pragului ±θ față de închiderea de la T, cu θ = volatilitatea
                 reziduală anterioară × √h (minimum 30 pb), fixat la emitere. Clase: sus, jos, fără mișcare; separat:
                 ambele praguri în aceeași oră (ordine ambiguă), rezultat indisponibil (lumânare lipsă sau feed înghețat),
                 „deja se mișcase” (ținta avea ea însăși un șoc în bara declanșatorului — nu mai e țintă);
  relație        (sursă, sensul șocului, țintă, orizont): frecvența claselor țintei după șocurile sursei, trasă spre
                 frecvența ei obișnuită (n / (n + 20)); activă numai cu ≥ 15 episoade în ≥ 8 zile, abatere ≥ 8 puncte și
                 |z| ≥ 3 față de frecvența obișnuită; altfel rămâne scrisă ca respinsă. Fereastră: 60 de zile, numai
                 episoade cu rezultat matur la data antrenării; reantrenare la 24 de bare.
Prognoza scrisă nu se mai rescrie: rezultatul se adaugă separat (`uf_rezultate`). Reperul pe aceleași momente și ținte:
frecvențele obișnuite ale țintei (`uf_baze`)."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import registry

H = 3_600_000
ZI = 24 * H
REGULI = {"versiune": "urmeaza-1", "prag_soc_z": 2.5, "soc_min": 0.004, "prag_deja_z": 2.0, "fereastra_beta": 168, "min_beta": 72,
          "orizonturi": [1, 3, 6], "theta_min": 0.003, "fereastra_relatii_zile": 60, "reantrenare_bare": 24, "k_contractie": 20,
          "min_episoade": 15, "min_zile": 8, "min_abatere": 0.08, "min_z": 3.0, "p_afisare": 0.40, "max_tinte_afisate": 3,
          "prospectiv_ms": 30 * 60_000, "birouri_pilot": ["C01", "C02", "C03", "C04"], "min_lumanari": 1000}
CLASE = {0: "fără mișcare", 1: "sus", 2: "jos", 3: "ordine ambiguă", 9: "indisponibil"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS uf_evenimente (event_id TEXT PRIMARY KEY, ts INTEGER, t_emitere INTEGER, sursa TEXT, sens INTEGER, z REAL, r_pb REAL,
  factor_pb REAL, rezidual_pb REAL, emis_la INTEGER, provenienta TEXT, versiune_relatii TEXT, n_universe INTEGER, n_tinte INTEGER, n_deja INTEGER,
  n_fara_date INTEGER, afisate TEXT, abtinere INTEGER, motiv TEXT, stiri TEXT, explicatie TEXT);
CREATE TABLE IF NOT EXISTS uf_prognoze (event_id TEXT, tinta TEXT, h INTEGER, p_sus REAL, p_jos REAL, p_fara REAL, prag_pb REAL, ref REAL,
  cu_relatie INTEGER, PRIMARY KEY (event_id, tinta, h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS uf_rezultate (event_id TEXT, tinta TEXT, h INTEGER, clasa INTEGER, prima_ora INTEGER, r_pb REAL, scris_la INTEGER,
  PRIMARY KEY (event_id, tinta, h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS uf_relatii (versiune TEXT, sursa TEXT, sens INTEGER, tinta TEXT, h INTEGER, n INTEGER, zile INTEGER, p_sus REAL,
  p_jos REAL, b_sus REAL, b_jos REAL, abatere REAL, z REAL, directie INTEGER, stare TEXT, PRIMARY KEY (versiune, sursa, sens, tinta, h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS uf_baze (versiune TEXT, tinta TEXT, h INTEGER, b_sus REAL, b_jos REAL, n INTEGER, PRIMARY KEY (versiune, tinta, h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS uf_versiuni (versiune TEXT PRIMARY KEY, antrenat_pana INTEGER, de_la INTEGER, piete INTEGER, candidati INTEGER, active INTEGER,
  respinse INTEGER, expira_la INTEGER, creat_la INTEGER, schimbari TEXT);
CREATE TABLE IF NOT EXISTS uf_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER);
CREATE INDEX IF NOT EXISTS ix_uf_ev_ts ON uf_evenimente (ts);
"""


# ------------------------------------------------------------------------------------------------ datele, fără viitor
class Piata:
    """Matricele orare ale universului-pilot. Toate mărimile de la bara t folosesc numai lumânări ≤ t (cunoscute la
    T = t + 1 h); pragurile și beta folosesc numai trecutul strict."""

    def __init__(self, con, pana_la_ms: int, simboluri=None, zile: int = 75):
        R = REGULI
        t1 = (int(pana_la_ms) // H) * H
        t0 = t1 - zile * ZI
        c = pd.read_sql("SELECT symbol, ts, o, h AS hi, l AS lo, c, v FROM candles WHERE ts >= ? AND ts + ? <= ?", con, params=(t0, H, int(pana_la_ms)))
        self.gol = c.empty
        if self.gol:
            return
        if simboluri is None:
            nr = c.groupby("symbol").size()
            simboluri = sorted(s for s in nr.index if registry.birou(s) in R["birouri_pilot"] and nr[s] >= min(R["min_lumanari"], 0.6 * (t1 - t0) / H))
        c = c[c["symbol"].isin(simboluri)]
        self.sim = list(simboluri)
        self.grid = np.arange(int(c["ts"].min()), int(c["ts"].max()) + H, H)
        piv = lambda col: c.pivot(index="ts", columns="symbol", values=col).reindex(index=self.grid, columns=self.sim)
        C, HI, LO, O, V = piv("c"), piv("hi"), piv("lo"), piv("o"), piv("v")
        # feed înghețat: lumânare fără nicio tranzacție și fără nicio mișcare — altă stare decât „randament zero”
        inghetat = (V.fillna(0) <= 0) & (HI == LO)
        C, HI, LO = C.mask(inghetat), HI.mask(inghetat), LO.mask(inghetat)
        self.C, self.HI, self.LO = C.to_numpy(float), HI.to_numpy(float), LO.to_numpy(float)
        r = np.log(C / C.shift(1))
        ok = r.notna().sum(axis=1) >= max(3, len(self.sim) // 4)
        mkt = r.median(axis=1).where(ok)
        w, mp = R["fereastra_beta"], R["min_beta"]
        beta = (r.rolling(w, min_periods=mp).cov(mkt).div(mkt.rolling(w, min_periods=mp).var(), axis=0)).shift(1).clip(-3, 5)
        if len(self.sim) < 4:
            beta = beta * 0.0
        beta = beta.fillna(1.0 if len(self.sim) >= 4 else 0.0)
        rez = r.sub(beta.mul(mkt.fillna(0.0), axis=0))
        vol_ant = rez.rolling(w, min_periods=mp).std().shift(1)          # volatilitatea de DINAINTEA barei (pentru șoc)
        vol_acum = rez.rolling(w, min_periods=mp).std()                  # cunoscută la T (pentru pragul țintei)
        self.r, self.mkt, self.beta, self.rez = r.to_numpy(float), mkt.to_numpy(float), beta.to_numpy(float), rez.to_numpy(float)
        self.z = (rez / vol_ant).to_numpy(float)
        self.vol = vol_acum.to_numpy(float)
        self.soc = (np.abs(self.z) >= R["prag_soc_z"]) & (np.abs(self.rez) >= R["soc_min"])
        self.deja = np.abs(np.nan_to_num(self.z)) >= R["prag_deja_z"]
        self._et = {}

    def theta(self, h):
        return np.maximum(REGULI["theta_min"], self.vol * np.sqrt(h))

    def etichete(self, h):
        """(clasa, prima oră a atingerii, randamentul la orizont) pentru fiecare (bară, piață). Barele al căror orizont
        nu e încă în date rămân −1 (nematurizate)."""
        if h in self._et:
            return self._et[h]
        T, N = self.C.shape
        th, ref = self.theta(h), self.C
        cl = np.zeros((T, N), dtype=np.int8)
        prima = np.zeros((T, N), dtype=np.int8)
        nerez = np.isfinite(ref) & np.isfinite(th)
        cl[~nerez] = 9
        for k in range(1, h + 1):
            hi = np.full((T, N), np.nan); lo = np.full((T, N), np.nan)
            hi[:-k], lo[:-k] = self.HI[k:], self.LO[k:]
            are = np.isfinite(hi) & np.isfinite(lo)
            sus, jos = are & (hi >= ref * (1 + th)), are & (lo <= ref * (1 - th))
            m = nerez & ~are
            cl[m] = 9
            for cond, cod in ((sus & jos, 3), (sus & ~jos, 1), (jos & ~sus, 2)):
                m2 = nerez & are & cond
                cl[m2] = cod; prima[m2] = k
            nerez &= are & ~sus & ~jos
        rh = np.full((T, N), np.nan)
        rh[:-h] = np.log(self.C[h:] / self.C[:-h])
        cl[T - h:] = -1                                   # orizontul nu e încă în date
        self._et[h] = (cl, prima, rh)
        return self._et[h]


def _antreneaza(P: Piata, i_pana: int, versiune: str):
    """Relațiile și frecvențele obișnuite din barele cu rezultat MATUR la bara i_pana (inclusiv), fereastră de 60 de zile."""
    R = REGULI
    rel, baze = [], []
    i0 = max(0, i_pana - R["fereastra_relatii_zile"] * 24)
    zi = P.grid // ZI
    for h in R["orizonturi"]:
        cl, _, _ = P.etichete(h)
        hi = i_pana - h                                   # ultima bară al cărei orizont s-a încheiat până la i_pana
        if hi <= i0 + 100:
            continue
        L = cl[i0:hi + 1]
        val = (L >= 0) & (L <= 2)
        n_b = val.sum(axis=0)
        b_sus = np.where(n_b > 0, ((L == 1) & val).sum(axis=0) / np.maximum(n_b, 1), np.nan)
        b_jos = np.where(n_b > 0, ((L == 2) & val).sum(axis=0) / np.maximum(n_b, 1), np.nan)
        baze += [(versiune, s, h, float(b_sus[j]), float(b_jos[j]), int(n_b[j])) for j, s in enumerate(P.sim) if n_b[j] >= 100]
        soc, z, deja, zl = P.soc[i0:hi + 1], P.z[i0:hi + 1], P.deja[i0:hi + 1], zi[i0:hi + 1]
        for j, src in enumerate(P.sim):
            for sens in (1, -1):
                E = soc[:, j] & (np.sign(z[:, j]) == sens)
                if E.sum() < R["min_episoade"]:
                    continue
                nz = len(np.unique(zl[E]))
                v = val[E] & ~deja[E]
                n = v.sum(axis=0)
                us, js = ((L[E] == 1) & v).sum(axis=0), ((L[E] == 2) & v).sum(axis=0)
                for i, tg in enumerate(P.sim):
                    if i == j or n[i] < R["min_episoade"] or not np.isfinite(b_sus[i]):
                        continue
                    k = R["k_contractie"]
                    ps, pj = (us[i] + k * b_sus[i]) / (n[i] + k), (js[i] + k * b_jos[i]) / (n[i] + k)
                    cand = []
                    for d, obs, b in ((1, us[i] / n[i], b_sus[i]), (2, js[i] / n[i], b_jos[i])):
                        se = np.sqrt(max(b * (1 - b), 1e-6) / n[i])
                        cand.append((abs(obs - b), d, (obs - b) / se, (ps if d == 1 else pj) - b))
                    _, d, zz, ab = max(cand)
                    activa = nz >= R["min_zile"] and abs(ab) >= R["min_abatere"] and abs(zz) >= R["min_z"]
                    rel.append((versiune, src, sens, tg, h, int(n[i]), int(nz), float(ps), float(pj), float(b_sus[i]), float(b_jos[i]), float(ab), float(zz),
                                int(d), "activa" if activa else "respinsa"))
    return rel, baze


def _stiri(con, simbol, t0, t1):
    """Poveștile despre piață RECEPȚIONATE în (t0, t1] — zece preluări ale aceluiași comunicat sunt o singură poveste."""
    try:
        rows = con.execute("SELECT id, COALESCE(received_ts, avail_ts, ts), title, symbols FROM news WHERE COALESCE(received_ts, avail_ts, ts) > ? "
                           "AND COALESCE(received_ts, avail_ts, ts) <= ? AND symbols LIKE ? ORDER BY 2", (int(t0), int(t1), f"%{simbol}%")).fetchall()
    except sqlite3.OperationalError:
        return []
    if not rows:
        return []
    try:
        from .. import stiri_poveste
        pv = stiri_poveste.povesti([r[0] for r in rows], [r[1] for r in rows], [r[2] or "" for r in rows], [r[3] or "" for r in rows])
    except Exception:                                    # noqa: BLE001
        pv = list(range(len(rows)))
    out, vazut = [], {}
    for r, p in zip(rows, pv):
        if p in vazut:
            vazut[p]["preluari"] += 1
            continue
        vazut[p] = {"id": r[0], "primit_la": r[1], "titlu": (r[2] or "")[:140], "preluari": 1}
        out.append(vazut[p])
    return out


def _prov(t_emitere, emis):
    return "shadow_prospectiv" if emis <= t_emitere + REGULI["prospectiv_ms"] else "replay"


def pas(con, acum: int, emis: int, zile_reluare: int = 14, simboluri=None, max_bare: int | None = None) -> dict:
    """Barele închise noi, în ordine: (re)antrenează relațiile la calendar, emite prognozele declanșatoarelor, apoi
    adaugă rezultatele maturizate. Idempotent (INSERT OR IGNORE; ultima bară făcută e în `uf_puls`)."""
    con.executescript(SCHEMA)
    R = REGULI
    t_start = time.time()
    P = Piata(con, acum, simboluri)
    if P.gol or len(P.sim) < 2:
        return {"bare": 0, "motiv": "fără lumânări pentru universul-pilot"}
    r = con.execute("SELECT valoare FROM uf_puls WHERE cheie = 'ultima_bara'").fetchone()
    ult = int(r[0]) if r else int(P.grid[-1]) - zile_reluare * ZI
    idx = np.flatnonzero(P.grid > ult)
    idx = idx[idx >= R["min_beta"] + 24]
    if max_bare:                                          # reluarea se face în tranșe: tranzacții scurte, motorul nu așteaptă
        idx = idx[:int(max_bare)]
    rv = con.execute("SELECT versiune, antrenat_pana FROM uf_versiuni ORDER BY antrenat_pana DESC LIMIT 1").fetchone()
    versiune, antr = (rv[0], rv[1]) if rv else (None, None)
    rel_mem, baze_mem = None, None
    n_ev = n_pr = 0

    def incarca(v):
        rel = {}
        for src, sens, tg, h, ps, pj, d, ab in con.execute("SELECT sursa, sens, tinta, h, p_sus, p_jos, directie, abatere FROM uf_relatii WHERE versiune = ? AND stare = 'activa'", (v,)):
            rel.setdefault((src, sens), {})[(tg, h)] = (ps, pj, d, ab)
        bz = {(tg, h): (a, b) for tg, h, a, b in con.execute("SELECT tinta, h, b_sus, b_jos FROM uf_baze WHERE versiune = ?", (v,))}
        return rel, bz

    for i in idx:
        t = int(P.grid[i]); T = t + H
        if antr is None or t - antr >= R["reantrenare_bare"] * H:
            v_nou = f"rel-{t}"
            rel, baze = _antreneaza(P, i - 1, v_nou)        # numai rezultate mature înaintea barei curente
            vechi_act = {(a, b, c, d) for a, b, c, d in con.execute("SELECT sursa, sens, tinta, h FROM uf_relatii WHERE versiune = ? AND stare = 'activa'", (versiune,))} if versiune else set()
            noi_act = {(x[1], x[2], x[3], x[4]) for x in rel if x[14] == "activa"}
            con.executemany("INSERT OR IGNORE INTO uf_relatii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rel)
            con.executemany("INSERT OR IGNORE INTO uf_baze VALUES (?,?,?,?,?,?)", baze)
            sch = {"aparute": len(noi_act - vechi_act), "disparute": len(vechi_act - noi_act), "pastrate": len(noi_act & vechi_act),
                   "exemple_aparute": [list(x) for x in sorted(noi_act - vechi_act)[:5]], "exemple_disparute": [list(x) for x in sorted(vechi_act - noi_act)[:5]]}
            con.execute("INSERT OR IGNORE INTO uf_versiuni VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (v_nou, t, int(P.grid[max(0, i - 1 - R["fereastra_relatii_zile"] * 24)]), len(P.sim), len(rel), len(noi_act), len(rel) - len(noi_act),
                         t + R["reantrenare_bare"] * H, int(emis), json.dumps(sch)))
            versiune, antr, rel_mem = v_nou, t, None
        if rel_mem is None:
            rel_mem, baze_mem = incarca(versiune)
        # declanșatoarele barei: șocurile reziduale
        for j in np.flatnonzero(P.soc[i]):
            src, sens = P.sim[j], int(np.sign(P.z[i, j]))
            eid = f"{t}:{src}:{sens}"
            if con.execute("SELECT 1 FROM uf_evenimente WHERE event_id = ?", (eid,)).fetchone():
                continue
            are_date = np.isfinite(P.C[i]) & np.isfinite(P.vol[i])
            tinte = [k for k in range(len(P.sim)) if k != j and are_date[k] and not P.deja[i, k]]
            n_deja = int(sum(1 for k in range(len(P.sim)) if k != j and are_date[k] and P.deja[i, k]))
            rs = rel_mem.get((src, sens), {})
            rows, cand = [], []
            for k in tinte:
                tg = P.sim[k]
                for h in R["orizonturi"]:
                    b = baze_mem.get((tg, h))
                    if b is None:
                        continue
                    x = rs.get((tg, h))
                    ps, pj = (x[0], x[1]) if x else b
                    rows.append((eid, tg, h, float(ps), float(pj), float(max(0.0, 1 - ps - pj)), float(P.theta(h)[i, k] * 1e4), float(P.C[i, k]), int(bool(x))))
                    if x:
                        cand.append({"tinta": tg, "h": h, "directie": int(x[2]), "p": float(ps if x[2] == 1 else pj), "obisnuit": float(b[0] if x[2] == 1 else b[1]),
                                     "abatere": float(x[3]), "prag_pb": float(P.theta(h)[i, k] * 1e4)})
            # pe ecran: cel mult trei ținte (cea mai bună relație a fiecăreia), numai cu probabilitate suficientă
            best = {}
            for c in sorted(cand, key=lambda c: -abs(c["abatere"])):
                if c["p"] >= R["p_afisare"] and c["tinta"] not in best:
                    best[c["tinta"]] = c
            afis = list(best.values())[:R["max_tinte_afisate"]]
            motiv = None
            if not afis:
                motiv = ("nicio relație activă nu pornește din această piață pe acest sens" if not cand else
                         f"{len(cand)} relații active, dar niciuna nu dă țintei cel puțin {R['p_afisare']:.0%} șansă") + " → nimeni cu probabilitate suficientă"
            st = _stiri(con, src, T - 6 * H, T)
            expl = "știre cunoscută înaintea închiderii barei (asociere, nu cauză dovedită)" if st else "cauză necunoscută la momentul emiterii"
            con.execute("INSERT OR IGNORE INTO uf_evenimente VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (eid, t, T, src, sens, float(P.z[i, j]), float(P.r[i, j] * 1e4), float(P.beta[i, j] * np.nan_to_num(P.mkt[i]) * 1e4), float(P.rez[i, j] * 1e4),
                         int(emis), _prov(T, emis), versiune, len(P.sim), len(tinte), n_deja, int((~are_date).sum()), json.dumps(afis, ensure_ascii=False),
                         int(not afis), motiv, json.dumps(st, ensure_ascii=False), expl))
            con.executemany("INSERT OR IGNORE INTO uf_prognoze VALUES (?,?,?,?,?,?,?,?,?)", rows)
            n_ev += 1; n_pr += len(rows)
        con.execute("INSERT OR REPLACE INTO uf_puls VALUES ('ultima_bara', ?, ?)", (str(t), int(emis)))
        con.commit()                                      # o bară = o tranzacție scurtă
    # rezultatele maturizate: se ADAUGĂ (prognoza nu se rescrie)
    n_rez = 0
    poz = {int(t): k for k, t in enumerate(P.grid)}
    col = {s: k for k, s in enumerate(P.sim)}
    for h in R["orizonturi"]:
        cl, prima, rh = P.etichete(h)
        cer = con.execute("SELECT p.event_id, p.tinta, e.ts FROM uf_prognoze p JOIN uf_evenimente e ON e.event_id = p.event_id "
                          "LEFT JOIN uf_rezultate r ON r.event_id = p.event_id AND r.tinta = p.tinta AND r.h = p.h "
                          "WHERE p.h = ? AND r.event_id IS NULL AND e.ts + ? <= ?", (h, (h + 1) * H, int(acum))).fetchall()
        out = []
        for eid, tg, ts in cer:
            i, k = poz.get(int(ts)), col.get(tg)
            if i is None or k is None or cl[i, k] < 0:
                continue
            out.append((eid, tg, h, int(cl[i, k]), int(prima[i, k]), None if not np.isfinite(rh[i, k]) else float(rh[i, k] * 1e4), int(emis)))
        con.executemany("INSERT OR IGNORE INTO uf_rezultate VALUES (?,?,?,?,?,?,?)", out)
        n_rez += len(out)
    rez = {"bare": int(len(idx)), "evenimente": n_ev, "prognoze": n_pr, "rezultate": n_rez, "piete": len(P.sim), "versiune_relatii": versiune,
           "durata_ms": int((time.time() - t_start) * 1000)}
    con.execute("INSERT OR REPLACE INTO uf_puls VALUES ('puls', ?, ?)", (json.dumps({**rez, "ultimul_pas": int(emis)}), int(emis)))
    con.commit()
    return rez


# ------------------------------------------------------------------------------------------------ citirea pentru panou
def _ro(db):
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def _examen(con, numai_prospectiv: bool):
    """Pe aceleași momente și ținte: Brier multiclasă al relațiilor față de frecvențele obișnuite; precizia țintelor afișate."""
    w = "AND e.provenienta = 'shadow_prospectiv'" if numai_prospectiv else ""
    r = con.execute(f"""
      SELECT COUNT(*), COUNT(DISTINCT e.event_id), COUNT(DISTINCT e.ts / 86400000),
        AVG((p.p_sus - (r.clasa = 1)) * (p.p_sus - (r.clasa = 1)) + (p.p_jos - (r.clasa = 2)) * (p.p_jos - (r.clasa = 2)) + (p.p_fara - (r.clasa = 0)) * (p.p_fara - (r.clasa = 0))),
        AVG((b.b_sus - (r.clasa = 1)) * (b.b_sus - (r.clasa = 1)) + (b.b_jos - (r.clasa = 2)) * (b.b_jos - (r.clasa = 2)) + ((1 - b.b_sus - b.b_jos) - (r.clasa = 0)) * ((1 - b.b_sus - b.b_jos) - (r.clasa = 0))),
        SUM(p.cu_relatie)
      FROM uf_prognoze p JOIN uf_rezultate r ON r.event_id = p.event_id AND r.tinta = p.tinta AND r.h = p.h
      JOIN uf_evenimente e ON e.event_id = p.event_id JOIN uf_baze b ON b.versiune = e.versiune_relatii AND b.tinta = p.tinta AND b.h = p.h
      WHERE r.clasa IN (0, 1, 2) {w}""").fetchone()
    rr = con.execute(f"""
      SELECT COUNT(*), AVG((p.p_sus - (r.clasa = 1)) * (p.p_sus - (r.clasa = 1)) + (p.p_jos - (r.clasa = 2)) * (p.p_jos - (r.clasa = 2)) + (p.p_fara - (r.clasa = 0)) * (p.p_fara - (r.clasa = 0))),
        AVG((b.b_sus - (r.clasa = 1)) * (b.b_sus - (r.clasa = 1)) + (b.b_jos - (r.clasa = 2)) * (b.b_jos - (r.clasa = 2)) + ((1 - b.b_sus - b.b_jos) - (r.clasa = 0)) * ((1 - b.b_sus - b.b_jos) - (r.clasa = 0)))
      FROM uf_prognoze p JOIN uf_rezultate r ON r.event_id = p.event_id AND r.tinta = p.tinta AND r.h = p.h
      JOIN uf_evenimente e ON e.event_id = p.event_id JOIN uf_baze b ON b.versiune = e.versiune_relatii AND b.tinta = p.tinta AND b.h = p.h
      WHERE r.clasa IN (0, 1, 2) AND p.cu_relatie = 1 {w}""").fetchone()
    # țintele afișate: câte au mers în sensul anunțat, câte nu s-au mișcat (alarmă falsă), câte au mers invers
    af = {"afisate": 0, "in_sens": 0, "fara_miscare": 0, "invers": 0, "fara_rezultat": 0, "obisnuit_asteptat": 0.0}
    for eid, aj in con.execute(f"SELECT e.event_id, e.afisate FROM uf_evenimente e WHERE e.abtinere = 0 {w}"):
        for a in json.loads(aj or "[]"):
            x = con.execute("SELECT clasa FROM uf_rezultate WHERE event_id = ? AND tinta = ? AND h = ?", (eid, a["tinta"], a["h"])).fetchone()
            if x is None or x[0] not in (0, 1, 2):
                af["fara_rezultat"] += 1
                continue
            af["afisate"] += 1
            af["obisnuit_asteptat"] += a["obisnuit"]
            af["in_sens" if x[0] == a["directie"] else ("fara_miscare" if x[0] == 0 else "invers")] += 1
    ev = con.execute(f"SELECT COUNT(*), SUM(abtinere), COUNT(DISTINCT ts / 86400000) FROM uf_evenimente e WHERE 1 = 1 {w}").fetchone()
    return {"prognoze_cu_rezultat": r[0], "evenimente": r[1], "zile": r[2], "brier_relatii": r[3], "brier_frecvente": r[4], "cu_relatie": r[5] or 0,
            "pe_relatii": {"prognoze": rr[0], "brier_relatii": rr[1], "brier_frecvente": rr[2]}, "afisate": af,
            "declansatoare": ev[0], "abtineri": ev[1] or 0, "zile_declansatoare": ev[2]}


def sumar(db, acum_ms: int | None = None, n: int = 40) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    con = _ro(db)
    try:
        if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'uf_evenimente'").fetchone() is None:
            return {"as_of": acum, "pornit": False, "mesaj": "„Cine urmează?” nu a făcut încă primul pas."}
        puls = json.loads((con.execute("SELECT valoare FROM uf_puls WHERE cheie = 'puls'").fetchone() or ["{}"])[0])
        v = con.execute("SELECT * FROM uf_versiuni ORDER BY antrenat_pana DESC LIMIT 1").fetchone()
        ev = []
        for e in con.execute("SELECT * FROM uf_evenimente ORDER BY ts DESC, ABS(z) DESC LIMIT ?", (int(n),)):
            d = dict(e)
            d["afisate"], d["stiri"] = json.loads(d["afisate"] or "[]"), json.loads(d["stiri"] or "[]")
            for a in d["afisate"]:
                x = con.execute("SELECT clasa, prima_ora, r_pb FROM uf_rezultate WHERE event_id = ? AND tinta = ? AND h = ?", (d["event_id"], a["tinta"], a["h"])).fetchone()
                a["rezultat"] = None if x is None else {"clasa": x[0], "nume": CLASE.get(x[0]), "prima_ora": x[1], "r_pb": x[2]}
                a["scadenta"] = d["t_emitere"] + a["h"] * H
            ev.append(d)
        urm = con.execute("SELECT MIN(e.t_emitere + p.h * ?) FROM uf_prognoze p JOIN uf_evenimente e ON e.event_id = p.event_id LEFT JOIN uf_rezultate r "
                          "ON r.event_id = p.event_id AND r.tinta = p.tinta AND r.h = p.h WHERE r.event_id IS NULL", (H,)).fetchone()[0]
        return {"as_of": acum, "pornit": True, "reguli": REGULI, "puls": puls,
                "versiune_relatii": dict(v) if v else None, "schimbari": json.loads(v["schimbari"]) if v and v["schimbari"] else None,
                "examen_tot": _examen(con, False), "examen_prospectiv": _examen(con, True),
                "ultima_prognoza": con.execute("SELECT MAX(t_emitere) FROM uf_evenimente").fetchone()[0], "urmatoarea_maturizare": urm,
                "zile_prospective": con.execute("SELECT COUNT(DISTINCT ts / 86400000) FROM uf_evenimente WHERE provenienta = 'shadow_prospectiv'").fetchone()[0],
                "evenimente": ev,
                "registru_erori": json.loads((con.execute("SELECT valoare FROM uf_puls WHERE cheie = 'registru_erori'").fetchone() or ["{}"])[0]),
                "sesiune": _sesiune(con),
                "nota": "Universul-pilot: piețele crypto lichide (birourile C01–C04; tokenurile pre-IPO SPCXX / OPENAIX sunt în birouri de acțiuni). "
                        "Acțiunile tokenizate intră numai cu calendarul de sesiune verificat și cu o versiune nouă a regulilor. "
                        "Reluarea istoricului nu e dovadă; examenul care contează e cel prospectiv."}
    finally:
        con.close()


def _sesiune(con) -> dict:
    """[AI] U5: fotografia verificării calendarului de sesiune (`sesiune.pas`), fără profilul pe simboluri."""
    try:
        from .. import sesiune
        d = sesiune.citeste(con)
    except Exception:                                    # noqa: BLE001
        return {}
    return {k: d.get(k) for k in ("versiune", "as_of", "verdict", "motiv", "simboluri", "zile_bursa", "criterii_rezultat", "incadrare")} if d else {}


def eveniment(db, event_id: str, acum_ms: int | None = None) -> dict:
    con = _ro(db)
    try:
        return eveniment_con(con, event_id, acum_ms)
    finally:
        con.close()


def eveniment_con(con, event_id: str, acum_ms: int | None = None) -> dict:
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    vechi, con.row_factory = con.row_factory, sqlite3.Row
    try:
        e = con.execute("SELECT * FROM uf_evenimente WHERE event_id = ?", (event_id,)).fetchone()
        if not e:
            return {"as_of": acum, "eroare": "eveniment necunoscut"}
        d = dict(e)
        d["afisate"], d["stiri"] = json.loads(d["afisate"] or "[]"), json.loads(d["stiri"] or "[]")
        rel = [dict(x) for x in con.execute(
            "SELECT p.tinta, p.h, p.p_sus, p.p_jos, p.p_fara, p.prag_pb, p.cu_relatie, r.clasa, r.prima_ora, r.r_pb, b.b_sus, b.b_jos FROM uf_prognoze p "
            "LEFT JOIN uf_rezultate r ON r.event_id = p.event_id AND r.tinta = p.tinta AND r.h = p.h "
            "LEFT JOIN uf_baze b ON b.versiune = ? AND b.tinta = p.tinta AND b.h = p.h WHERE p.event_id = ? AND p.cu_relatie = 1 ORDER BY p.h, p.tinta", (d["versiune_relatii"], event_id))]
        # cine s-a mișcat efectiv primul (toate țintele, orizontul de 6 h): pentru cazurile ratate
        miscate = [dict(x) for x in con.execute(
            "SELECT r.tinta, r.clasa, r.prima_ora, r.r_pb, p.cu_relatie FROM uf_rezultate r JOIN uf_prognoze p ON p.event_id = r.event_id AND p.tinta = r.tinta AND p.h = r.h "
            "WHERE r.event_id = ? AND r.h = 6 AND r.clasa IN (1, 2, 3) ORDER BY r.prima_ora, ABS(r.r_pb) DESC LIMIT 8", (event_id,))]
        st = {x[0]: x[1] for x in con.execute("SELECT clasa, COUNT(*) FROM uf_rezultate WHERE event_id = ? AND h = 6 GROUP BY 1", (event_id,))}
        return {"as_of": acum, "eveniment": d, "relatii_folosite": rel, "primele_miscate_6h": miscate,
                "egalitate_la_prima_ora": len({m["prima_ora"] for m in miscate[:2]}) == 1 and len(miscate) >= 2,
                "clase_6h": {CLASE.get(k, str(k)): v for k, v in st.items()}, "maturizat_6h": bool(st), "scadenta_6h": d["t_emitere"] + 6 * H}
    finally:
        con.row_factory = vechi


def relatie(db, sursa: str, sens: int, tinta: str, h: int, acum_ms: int | None = None, n: int = 12) -> dict:
    """Legătura dintre două piețe: istoricul versiunilor și episoadele prognozate — cele favorabile lângă contraexemple."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    con = _ro(db)
    try:
        ver = [dict(x) for x in con.execute("SELECT r.versiune, v.antrenat_pana, r.n, r.zile, r.p_sus, r.p_jos, r.b_sus, r.b_jos, r.abatere, r.z, r.directie, r.stare "
                                            "FROM uf_relatii r JOIN uf_versiuni v ON v.versiune = r.versiune WHERE r.sursa = ? AND r.sens = ? AND r.tinta = ? AND r.h = ? "
                                            "ORDER BY v.antrenat_pana DESC LIMIT 30", (sursa, int(sens), tinta, int(h)))]
        ep = [dict(x) for x in con.execute(
            "SELECT e.event_id, e.ts, e.t_emitere, e.z, e.provenienta, p.p_sus, p.p_jos, p.cu_relatie, r.clasa, r.prima_ora, r.r_pb FROM uf_evenimente e "
            "JOIN uf_prognoze p ON p.event_id = e.event_id AND p.tinta = ? AND p.h = ? LEFT JOIN uf_rezultate r ON r.event_id = e.event_id AND r.tinta = p.tinta AND r.h = p.h "
            "WHERE e.sursa = ? AND e.sens = ? ORDER BY e.ts DESC LIMIT 200", (tinta, int(h), sursa, int(sens)))]
        d = ver[0]["directie"] if ver else None
        fav = [x for x in ep if x["clasa"] == d][:n]
        contra = [x for x in ep if x["clasa"] in (0, 1, 2) and x["clasa"] != d][:n]
        return {"as_of": acum, "sursa": sursa, "sens": int(sens), "tinta": tinta, "h": int(h), "versiuni": ver, "episoade": len(ep),
                "favorabile": fav, "contraexemple": contra, "in_asteptare": [x for x in ep if x["clasa"] is None][:n]}
    finally:
        con.close()


def amprenta(con, t_emitere_pana: int) -> str:
    """Amprenta tuturor prognozelor emise până la un moment (proba de invariabilitate: datele de după T nu o pot schimba)."""
    r = con.execute("SELECT p.event_id, p.tinta, p.h, ROUND(p.p_sus, 9), ROUND(p.p_jos, 9), ROUND(p.prag_pb, 6), p.cu_relatie FROM uf_prognoze p "
                    "JOIN uf_evenimente e ON e.event_id = p.event_id WHERE e.t_emitere <= ? ORDER BY 1, 2, 3", (int(t_emitere_pana),)).fetchall()
    return hashlib.sha1(repr([tuple(x) for x in r]).encode()).hexdigest()
