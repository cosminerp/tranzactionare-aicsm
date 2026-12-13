"""[LAB] U1 (rularea 31): examenul complet al „Cine urmează?” (mandatul 05 §3). Versiunea `u1-1`.

`company/urmeaza.py` scrie, înainte de rezultat, prognoza claselor țintei (sus / jos / fără mișcare la 1, 3, 6 h) după
șocul propriu al unei piețe-sursă, din relațiile învățate (`uf_prognoze`), și adaugă separat rezultatul (`uf_rezultate`).
Examenul de acolo (`urmeaza._examen`) compară relațiile numai cu frecvențele obișnuite ale țintei (`uf_baze`). Aici se
adaugă, pe ACELEAȘI momente și ținte, ce lipsea:

  Repere (fiecare învățat numai din barele cu rezultat matur înaintea antrenării versiunii de relații, aceeași fereastră
  de 60 de zile, aceeași contracție n / (n + 20) spre frecvența comună; fără viitor):
    R1 `frecvente`        frecvențele obișnuite ale țintei (`uf_baze`, cele folosite de urmeaza);
    R2 `proprie_factor`   dinamica proprie a țintei (z-ul rezidual al barei T, 3 trepte) × factorul comun (mediana pieței
                          în σ anterioare, 3 trepte): 9 celule, pe țintă;
    R3 `leadlag`          predicția `leadlag.compute` pentru bara următoare (ll_1 + ll_2 + ll_3, cunoscută la T),
                          în terțile din fereastra de antrenare;
    R4 `numai_stiri`      o poveste despre țintă recepționată în (T − 6 h, T] (da / nu), din `news`.
  Placebo (S = 200 de replici, sămânță fixă):
    P1 `momente_mutate`   aceeași prognoză (aceeași abatere față de frecvența obișnuită) pusă la o bară aleatoare a
                          aceleiași surse fără șoc (|z| < 2), în ± 7 zile, cu rezultat matur; ținta „deja mișcată” iese;
    P2 `tinte_permutate`  abaterea p − b a fiecărei ținte mutată pe altă țintă din ACEEAȘI familie (biroul din
                          `registry.birou`), la același moment; se evaluează față de frecvența obișnuită a țintei noi.
    Avantajul relațiilor (Brier R1 − Brier relații) trebuie să fie peste percentila 95 a fiecărui placebo.
  Reeșantionarea: zile întregi (toate prognozele unei zile intră sau ies împreună), 4.000 de replici, p unilateral centrat.
  Comparații multiple: (a) familia examenului = 4 repere × 3 orizonturi, Holm; (b) pe fiecare versiune de relații,
  fiecare relație activă cu rezultate = un test binomial unilateral (în sensul anunțat față de frecvența obișnuită),
  Holm și Benjamini–Hochberg în interiorul versiunii (m = toate relațiile active ale versiunii).

Metrica: Brier multiclasă (sus / jos / fără mișcare) pe prognozele cu relație (`cu_relatie = 1`; celelalte sunt identic
R1). Criteriul, fixat acum (preînregistrat în `acad_experimente`, rândul `ID`): relațiile adaugă valoare la un orizont
numai dacă, pe setul `preinregistrat` (evenimente `shadow_prospectiv` emise după `creat_la`), sunt ≥ 14 zile, Brier-ul
relațiilor e mai mic decât al FIECĂRUI reper cu p Holm ≤ 0,05 ȘI avantajul față de R1 e peste percentila 95 a ambelor
placebo; altfel „neconcludent” (sub 14 zile „insuficient”). Seturile `prospectiv` și `toate` (cu reluarea) sunt
exploratorii. Numai citire din `uf_*`, `candles`, `news`; scrie doar rândul `ID` din `acad_experimente`. Nu schimbă
nicio prognoză, relație, decizie sau tranzacție."""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import threading
import time

import numpy as np
import pandas as pd

from . import leadlag

VERSIUNE = "u1-1"
ID = "U1-cine-urmeaza-examen-complet-u1-1"
H, ZI = 3_600_000, 86_400_000
ORIZ = (1, 3, 6)
REPERE = ("frecvente", "proprie_factor", "leadlag", "numai_stiri")
K_CONTR = 20
FER_ZILE = 60
STIRI_H = 6
PLACEBO_S, PLACEBO_ZILE, SAMANTA = 200, 7, 20261211
REPLICI, ZILE_MIN, ALFA, PERC_MIN = 4000, 14, 0.05, 95.0
REGULI = {"versiune": VERSIUNE, "id": ID, "metrica": "Brier multiclasă (sus/jos/fără), prognozele cu relație",
          "repere": {"frecvente": "uf_baze", "proprie_factor": "z rezidual țintă (≤−1, mijloc, ≥1) × factor comun/σ (≤−1, mijloc, ≥1)",
                     "leadlag": "ll_1+ll_2+ll_3 la T, terțile ferestrei", "numai_stiri": f"poveste despre țintă în (T−{STIRI_H} h, T]"},
          "antrenare": f"bare cu rezultat matur înaintea versiunii, {FER_ZILE} zile, contracție n/(n+{K_CONTR}), fără ținte deja mișcate",
          "placebo": {"momente_mutate": f"bară aleatoare a sursei fără șoc (|z|<2), ±{PLACEBO_ZILE} zile, {PLACEBO_S} replici",
                      "tinte_permutate": f"abaterea p−b mutată în aceeași familie (birou), {PLACEBO_S} replici", "samanta": SAMANTA},
          "reesantionare": f"zile întregi, {REPLICI} replici, p unilateral centrat",
          "multiple": "Holm pe 4 repere × 3 orizonturi; pe versiune: binomial unilateral pe relație, Holm și BH (m = relațiile active)",
          "criteriu": f"set preînregistrat (shadow_prospectiv, emis ≥ creat_la): ≥ {ZILE_MIN} zile, Brier relații < fiecare reper "
                      f"cu p Holm ≤ {ALFA:g} și avantaj peste percentila {PERC_MIN:g} a ambelor placebo, la cel puțin un orizont"}
AMPRENTA_REGULI = hashlib.sha256(json.dumps(REGULI, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
IPOTEZA = ("Relațiile „Cine urmează?” (urmeaza-1) prevăd clasa țintei după șocul sursei mai bine decât dinamica proprie a "
           "țintei, factorii comuni, lead-lag-ul și știrile singure, și nu la fel de bine la momente mutate sau pe ținte permutate")
DDL = ("CREATE TABLE IF NOT EXISTS acad_experimente (id TEXT PRIMARY KEY, ipoteza TEXT, factor TEXT, comparatie TEXT, "
       "criteriu_abandon TEXT, creat_la INTEGER, stare TEXT, rezultat TEXT)")


def _r(x, nd=4):
    return None if x is None or not np.isfinite(x) else round(float(x), nd)


def brier(ps, pj, cl):
    """Brier multiclasă (sus, jos, fără) pentru vectori; cl ∈ {0 fără, 1 sus, 2 jos}."""
    ps, pj, cl = np.asarray(ps, float), np.asarray(pj, float), np.asarray(cl)
    pf = 1.0 - ps - pj
    return (ps - (cl == 1)) ** 2 + (pj - (cl == 2)) ** 2 + (pf - (cl == 0)) ** 2


# ------------------------------------------------------------------------------------------------ datele examenului
def _randuri(con, acum: int) -> pd.DataFrame:
    q = """SELECT p.event_id, e.ts, e.t_emitere, e.emis_la, e.sursa, e.sens, e.versiune_relatii AS versiune, e.provenienta,
                  p.tinta, p.h, p.p_sus, p.p_jos, p.cu_relatie, r.clasa, b.b_sus, b.b_jos
           FROM uf_prognoze p JOIN uf_evenimente e ON e.event_id = p.event_id
           JOIN uf_rezultate r ON r.event_id = p.event_id AND r.tinta = p.tinta AND r.h = p.h
           JOIN uf_baze b ON b.versiune = e.versiune_relatii AND b.tinta = p.tinta AND b.h = p.h
           WHERE r.clasa IN (0, 1, 2) AND e.ts + (p.h + 1) * ? <= ?"""
    return pd.read_sql(q, con, params=(H, int(acum)))


def _stiri_pe_bare(con, P, simboluri) -> np.ndarray:
    """N[t, k] = poveștile (rânduri `news`) despre simbolul k recepționate în (T − 6 h, T], T = grid[t] + 1 h."""
    T, N = len(P.grid), len(simboluri)
    out = np.zeros((T, N), dtype=np.int32)
    try:
        df = pd.read_sql("SELECT COALESCE(received_ts, avail_ts, ts) AS r, symbols FROM news WHERE COALESCE(received_ts, avail_ts, ts) > ? "
                         "AND COALESCE(received_ts, avail_ts, ts) <= ? AND symbols IS NOT NULL AND symbols <> ''",
                         con, params=(int(P.grid[0]) - STIRI_H * H, int(P.grid[-1]) + H))
    except Exception:                                    # noqa: BLE001
        return out
    if df.empty:
        return out
    col = {s: k for k, s in enumerate(simboluri)}
    g0 = int(P.grid[0])
    dif = np.zeros((T + 1, N), dtype=np.int32)
    for r, sy in zip(df["r"].to_numpy(np.int64), df["symbols"].astype(str)):
        # bara t vede știrea dacă grid[t] + H ≥ r și grid[t] + H − 6 H < r
        a = int(math.ceil((r - H - g0) / H))
        b = int(math.floor((r + (STIRI_H - 1) * H - 1 - g0) / H))
        a, b = max(a, 0), min(b, T - 1)
        if a > b:
            continue
        for s in {x.strip() for x in sy.split(",")}:
            k = col.get(s)
            if k is not None:
                dif[a, k] += 1
                dif[b + 1, k] -= 1
    return np.cumsum(dif, axis=0)[:T]


def _caracteristici(con, P, simboluri):
    """Celulele reperelor pentru fiecare (bară, țintă), cunoscute la T."""
    Tn, N = P.C.shape
    z = np.nan_to_num(P.z, nan=0.0)
    c_own = np.where(z <= -1, 0, np.where(z >= 1, 2, 1))
    m = pd.Series(P.mkt)
    sm = m.rolling(168, min_periods=48).std().shift(1).to_numpy()
    mz = np.where(np.isfinite(sm) & (sm > 0), np.nan_to_num(P.mkt) / np.where(sm > 0, sm, 1.0), 0.0)
    c_mkt = np.where(mz <= -1, 0, np.where(mz >= 1, 2, 1))
    c_pf = c_own * 3 + c_mkt[:, None]
    R = pd.DataFrame(P.r, index=P.grid, columns=simboluri)
    try:
        ll, _ = leadlag.compute(R)
        s_ll = sum(ll[f"ll_{L}"].to_numpy(float) for L in leadlag.LAGS)
    except Exception:                                    # noqa: BLE001
        s_ll = np.full((Tn, N), np.nan)
    st = _stiri_pe_bare(con, P, simboluri)
    return {"proprie_factor": c_pf.astype(np.int16), "leadlag_val": s_ll, "numai_stiri": (st > 0).astype(np.int16)}


def _celule_leadlag(val, lo, hi):
    c = np.where(val <= lo, 0, np.where(val >= hi, 2, 1))
    return np.where(np.isfinite(val), c, 1).astype(np.int16)


def _frecvente(cel, cls, ok, ncel):
    """Pe țintă și celulă: frecvențele (sus, jos), contrase spre frecvența comună a celulei. cel, cls, ok: (bare × ținte)."""
    N = cel.shape[1]
    fs, fj = np.zeros((ncel, N)), np.zeros((ncel, N))
    for c in range(ncel):
        m = ok & (cel == c)
        n = m.sum(axis=0).astype(float)
        us = (m & (cls == 1)).sum(axis=0).astype(float)
        js = (m & (cls == 2)).sum(axis=0).astype(float)
        nt = n.sum()
        bs = us.sum() / nt if nt > 0 else 1 / 3
        bj = js.sum() / nt if nt > 0 else 1 / 3
        fs[c] = (us + K_CONTR * bs) / (n + K_CONTR)
        fj[c] = (js + K_CONTR * bj) / (n + K_CONTR)
    return fs, fj


def _repere(D: pd.DataFrame, P, car, versiuni: dict) -> pd.DataFrame:
    """Probabilitățile reperelor R2–R4 pe fiecare rând, cu antrenare pe versiune (ca relațiile)."""
    poz = {int(t): i for i, t in enumerate(P.grid)}
    col = {s: k for k, s in enumerate(P.sim)}
    D = D.copy()
    D["i"] = D["ts"].map(poz)
    D["k"] = D["tinta"].map(col)
    D = D.dropna(subset=["i", "k"])
    D["i"] = D["i"].astype(int)
    D["k"] = D["k"].astype(int)
    for nume in REPERE[1:]:
        D[f"{nume}_s"] = np.nan
        D[f"{nume}_j"] = np.nan
    eticheta = {h: P.etichete(h)[0] for h in ORIZ}
    for (v, h), g in D.groupby(["versiune", "h"]):
        tv = versiuni.get(v)
        iv = poz.get(int(tv)) if tv is not None else None
        if iv is None:
            continue
        hi = iv - 1 - h
        i0 = max(0, iv - 1 - FER_ZILE * 24)
        if hi <= i0 + 24:
            continue
        cls = eticheta[h][i0:hi + 1]
        ok = (cls >= 0) & (cls <= 2) & ~P.deja[i0:hi + 1]
        ii, kk = g["i"].to_numpy(), g["k"].to_numpy()
        # R2: dinamica proprie × factorul comun
        c = car["proprie_factor"]
        fs, fj = _frecvente(c[i0:hi + 1], cls, ok, 9)
        D.loc[g.index, "proprie_factor_s"] = fs[c[ii, kk], kk]
        D.loc[g.index, "proprie_factor_j"] = fj[c[ii, kk], kk]
        # R3: lead-lag, terțile ferestrei
        val = car["leadlag_val"]
        w = val[i0:hi + 1][ok & np.isfinite(val[i0:hi + 1])]
        lo, hi_ = (np.percentile(w, [33.333, 66.667]) if w.size >= 30 else (-np.inf, np.inf))
        cw = _celule_leadlag(val[i0:hi + 1], lo, hi_)
        fs, fj = _frecvente(cw, cls, ok, 3)
        ce = _celule_leadlag(val[ii, kk], lo, hi_)
        D.loc[g.index, "leadlag_s"] = fs[ce, kk]
        D.loc[g.index, "leadlag_j"] = fj[ce, kk]
        # R4: numai știri
        c = car["numai_stiri"]
        fs, fj = _frecvente(c[i0:hi + 1], cls, ok, 2)
        D.loc[g.index, "numai_stiri_s"] = fs[c[ii, kk], kk]
        D.loc[g.index, "numai_stiri_j"] = fj[c[ii, kk], kk]
    D["frecvente_s"], D["frecvente_j"] = D["b_sus"], D["b_jos"]
    return D


# ------------------------------------------------------------------------------------------------ statistica
def _boot_zile(zi: np.ndarray, x: np.ndarray, seed: int, reps: int = REPLICI) -> dict:
    """Media lui x cu zile întregi la reeșantionare: interval 95%, p unilateral centrat pentru „media > 0”."""
    zile, inv = np.unique(zi, return_inverse=True)
    Z = len(zile)
    s = np.bincount(inv, weights=x, minlength=Z)
    n = np.bincount(inv, minlength=Z).astype(float)
    m = float(s.sum() / n.sum()) if n.sum() else float("nan")
    if Z < 2:
        return {"medie": _r(m, 5), "jos": None, "sus": None, "p": None, "zile": int(Z)}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, Z, size=(reps, Z))
    b = s[idx].sum(axis=1) / np.maximum(n[idx].sum(axis=1), 1.0)
    p = (1 + np.sum((b - m) >= m)) / (reps + 1)
    return {"medie": _r(m, 5), "jos": _r(np.percentile(b, 2.5), 5), "sus": _r(np.percentile(b, 97.5), 5), "p": _r(p, 4), "zile": int(Z)}


def holm(p: dict) -> dict:
    ch = [k for k, v in p.items() if v is not None and np.isfinite(v)]
    K, run, adj = len(ch), 0.0, {}
    for r, c in enumerate(sorted(ch, key=lambda c: (p[c], c))):
        run = max(run, min(1.0, (K - r) * p[c]))
        adj[c] = run
    return adj


def bh(pv: np.ndarray, m: int, q: float = ALFA) -> int:
    """Câte ipoteze resping Benjamini–Hochberg la q, din m (p lipsă = 1)."""
    p = np.sort(np.asarray(pv, float))
    if not len(p):
        return 0
    ok = p <= q * np.arange(1, len(p) + 1) / max(m, 1)
    return int(np.max(np.flatnonzero(ok)) + 1) if ok.any() else 0


def holm_pas(pv: np.ndarray, m: int, alfa: float = ALFA) -> int:
    """Câte ipoteze resping Holm (pas cu pas, oprire la prima nerespinsă), din m (cele fără rezultate au p = 1)."""
    hn = 0
    for r_, p_ in enumerate(np.sort(np.asarray(pv, float))):
        if p_ <= alfa / max(m - r_, 1):
            hn += 1
        else:
            break
    return hn


def _binom_sf(k, n, p0):
    """P(X ≥ k), X ~ Bin(n, p0)."""
    from scipy.stats import binom
    return float(binom.sf(k - 1, n, p0))


# ------------------------------------------------------------------------------------------------ placebo
def _placebo_momente(R: pd.DataFrame, P, seed: int) -> np.ndarray:
    """Avantajul mediu (Brier R1 − Brier relații) la momente mutate, S replici: aceeași abatere p − b pe țintă, la o bară
    aleatoare a aceleiași surse fără șoc (|z| < 2), în ± 7 zile, cu rezultatul matur al orizontului; ținta deja mișcată
    la bara mutată iese. R: rândurile cu relație ale UNUI orizont (coloanele i, k din `_repere`)."""
    out = np.full(PLACEBO_S, np.nan)
    if R.empty:
        return out
    h = int(R["h"].iloc[0])
    rng = np.random.default_rng(seed)
    col = {s: k for k, s in enumerate(P.sim)}
    cl_h = P.etichete(h)[0]
    Tn = len(P.grid)
    ev_cod, ev_ids = pd.factorize(R["event_id"])
    cand, off, nc = [], [], []
    o = 0
    for e in range(len(ev_ids)):
        g = R.iloc[np.flatnonzero(ev_cod == e)[:1]]
        j, i = col.get(g["sursa"].iloc[0]), int(g["i"].iloc[0])
        c = np.arange(max(0, i - PLACEBO_ZILE * 24), min(Tn - h - 1, i + PLACEBO_ZILE * 24) + 1)
        if j is not None and c.size:
            c = c[(c != i) & (np.abs(np.nan_to_num(P.z[c, j], nan=9.0)) < 2.0)]
        else:
            c = np.array([], dtype=int)
        cand.append(c); off.append(o); nc.append(c.size); o += c.size
    cand = np.concatenate(cand) if o else np.array([], dtype=int)
    off, nc = np.asarray(off), np.asarray(nc)
    are = nc[ev_cod] > 0
    if not are.any():
        return out
    kk = R["k"].to_numpy()[are]
    ec = ev_cod[are]
    ds = (R["p_sus"] - R["b_sus"]).to_numpy()[are]
    dj = (R["p_jos"] - R["b_jos"]).to_numpy()[are]
    bs, bj = R["b_sus"].to_numpy()[are], R["b_jos"].to_numpy()[are]
    ne = len(ev_ids)
    for s in range(PLACEBO_S):
        u = rng.random(ne)
        alege = np.where(nc > 0, off + np.minimum((u * nc).astype(int), np.maximum(nc - 1, 0)), 0)
        i2 = cand[alege[ec]] if cand.size else None
        cl = cl_h[i2, kk]
        v = (cl >= 0) & (cl <= 2) & ~P.deja[i2, kk]
        if not v.any():
            continue
        ps = np.clip(bs[v] + ds[v], 0, 1)
        pj = np.clip(bj[v] + dj[v], 0, 1 - ps)
        out[s] = float((brier(bs[v], bj[v], cl[v]) - brier(ps, pj, cl[v])).mean())
    return out


def _placebo_tinte(D: pd.DataFrame, familie: dict, seed: int) -> np.ndarray:
    """Avantajul mediu la ținte permutate: în fiecare eveniment și orizont, abaterea p − b a fiecărei ținte cu relație se
    mută pe o țintă aleatoare din ACEEAȘI familie (alta decât ea, cu rezultat), evaluată față de frecvența ei."""
    out = np.full(PLACEBO_S, np.nan)
    if D.empty or not (D["cu_relatie"] == 1).any():
        return out
    rng = np.random.default_rng(seed)
    A = D[["event_id", "h", "tinta", "p_sus", "p_jos", "b_sus", "b_jos", "clasa", "cu_relatie"]].copy()
    A["fam"] = A["tinta"].map(lambda s: familie.get(s, "?"))
    A = A.sort_values(["event_id", "h", "fam"], kind="stable").reset_index(drop=True)
    gc = A.groupby(["event_id", "h", "fam"], sort=False).ngroup().to_numpy()
    start = np.r_[0, np.flatnonzero(np.diff(gc)) + 1]
    marime = np.diff(np.r_[start, len(A)])
    rel = np.flatnonzero((A["cu_relatie"].to_numpy() == 1) & (marime[gc] >= 2))
    if rel.size == 0:
        return out
    st, n_g = start[gc[rel]], marime[gc[rel]]
    poz = rel - st
    ds = (A["p_sus"] - A["b_sus"]).to_numpy()[rel]
    dj = (A["p_jos"] - A["b_jos"]).to_numpy()[rel]
    bs_all, bj_all, cl_all = A["b_sus"].to_numpy(), A["b_jos"].to_numpy(), A["clasa"].to_numpy()
    for s in range(PLACEBO_S):
        q = np.minimum((rng.random(rel.size) * (n_g - 1)).astype(int), n_g - 2)
        q = q + (q >= poz)
        t = st + q
        bs, bj, cl = bs_all[t], bj_all[t], cl_all[t]
        ps = np.clip(bs + ds, 0, 1)
        pj = np.clip(bj + dj, 0, 1 - ps)
        out[s] = float((brier(bs, bj, cl) - brier(ps, pj, cl)).mean())
    return out


# ------------------------------------------------------------------------------------------------ examenul pe un set
def _examen_set(D: pd.DataFrame, P, familie: dict, rel_dir: pd.DataFrame, act_pe_versiune: dict, seed: int) -> dict:
    if D.empty:
        return {"stare": "fara_date"}
    zi = (D["t_emitere"].to_numpy(np.int64) // ZI)
    R = D[D["cu_relatie"] == 1]
    out = {"prognoze": int(len(D)), "cu_relatie": int(len(R)), "evenimente": int(D["event_id"].nunique()),
           "zile": int(len(np.unique(zi))), "pe_orizont": {}}
    pv = {}
    for h in ORIZ:
        g = R[R["h"] == h]
        if g.empty:
            out["pe_orizont"][str(h)] = {"n": 0}
            continue
        cl = g["clasa"].to_numpy()
        b_rel = brier(g["p_sus"], g["p_jos"], cl)
        zg = g["t_emitere"].to_numpy(np.int64) // ZI
        o = {"n": int(len(g)), "zile": int(len(np.unique(zg))), "brier_relatii": _r(b_rel.mean(), 5), "repere": {}}
        for nume in REPERE:
            ps, pj = g[f"{nume}_s"].to_numpy(float), g[f"{nume}_j"].to_numpy(float)
            v = np.isfinite(ps) & np.isfinite(pj)
            if not v.any():
                o["repere"][nume] = {"n": 0}
                continue
            d = brier(ps[v], pj[v], cl[v]) - b_rel[v]            # pozitiv = relațiile sunt mai bune
            bt = _boot_zile(zg[v], d, seed + h)
            o["repere"][nume] = {"n": int(v.sum()), "brier": _r(brier(ps[v], pj[v], cl[v]).mean(), 5), "avantaj_relatii": bt}
            pv[f"{nume}@{h}"] = bt["p"]
        # sensul anunțat de relație: în sens / invers / fără mișcare, față de frecvența obișnuită a sensului
        gd = g.merge(rel_dir, on=["versiune", "sursa", "sens", "tinta", "h"], how="left")
        dd = gd["directie"].to_numpy()
        ok = np.isfinite(dd.astype(float))
        if ok.any():
            c2, d2 = gd["clasa"].to_numpy()[ok], dd[ok].astype(int)
            obis = np.where(d2 == 1, gd["b_sus"].to_numpy()[ok], gd["b_jos"].to_numpy()[ok])
            hit = (c2 == d2).astype(float)
            o["sens_anuntat"] = {"n": int(ok.sum()), "in_sens": _r(hit.mean(), 4), "obisnuit": _r(obis.mean(), 4),
                                 "invers": _r(((c2 != d2) & (c2 != 0)).mean(), 4), "fara_miscare": _r((c2 == 0).mean(), 4),
                                 "in_sens_minus_obisnuit": _boot_zile(gd["t_emitere"].to_numpy(np.int64)[ok] // ZI, hit - obis, seed + 10 + h),
                                 # direcția însăși: în sens minus invers (0 dacă relația anunță doar că ținta se mișcă)
                                 "in_sens_minus_invers": _boot_zile(gd["t_emitere"].to_numpy(np.int64)[ok] // ZI,
                                                                    hit - ((c2 != d2) & (c2 != 0)).astype(float), seed + 20 + h)}
        out["pe_orizont"][str(h)] = o
    adj = holm(pv)
    for k, v in adj.items():
        nume, h = k.split("@")
        out["pe_orizont"][h]["repere"][nume]["p_holm"] = _r(v, 4)
    out["familie_holm"] = len(adj)
    # placebo
    real = {}
    for h in ORIZ:
        g = R[R["h"] == h]
        if not g.empty:
            real[h] = float((brier(g["b_sus"], g["b_jos"], g["clasa"]) - brier(g["p_sus"], g["p_jos"], g["clasa"])).mean())
    pm = {h: _placebo_momente(R[R["h"] == h], P, seed + 100 + h) for h in real}
    pt = {h: _placebo_tinte(D[D["h"] == h], familie, seed + 200 + h) for h in real}
    out["placebo"] = {}
    for h, x in real.items():
        a, b = pm[h], pt[h]
        out["placebo"][str(h)] = {"avantaj_real": _r(x, 5),
                                  "momente_mutate": {"medie": _r(np.nanmean(a), 5) if np.isfinite(a).any() else None,
                                                     "percentila_real": _r(100.0 * np.mean(a[np.isfinite(a)] < x), 1) if np.isfinite(a).any() else None},
                                  "tinte_permutate": {"medie": _r(np.nanmean(b), 5) if np.isfinite(b).any() else None,
                                                      "percentila_real": _r(100.0 * np.mean(b[np.isfinite(b)] < x), 1) if np.isfinite(b).any() else None}}
    # comparații multiple pe versiune: relațiile active cu rezultate
    vers = {}
    for v, g in R.merge(rel_dir, on=["versiune", "sursa", "sens", "tinta", "h"], how="inner").groupby("versiune"):
        m = int(act_pe_versiune.get(v, 0))
        ps = []
        for _, gg in g.groupby(["sursa", "sens", "tinta", "h"]):
            d = int(gg["directie"].iloc[0])
            p0 = float((gg["b_sus"] if d == 1 else gg["b_jos"]).mean())
            k = int((gg["clasa"] == d).sum())
            ps.append(_binom_sf(k, len(gg), p0))
        ps = np.asarray(ps)
        vers[v] = {"active": m, "cu_rezultate": int(len(ps)), "p_sub_005": int((ps <= ALFA).sum()), "holm": holm_pas(ps, m), "bh": bh(ps, m),
                   "asteptat_din_noroc": _r(ALFA * len(ps), 1)}
    out["pe_versiune"] = vers
    out["versiuni"] = len(vers)
    out["relatii_testate"] = int(sum(x["cu_rezultate"] for x in vers.values()))
    out["relatii_holm"] = int(sum(x["holm"] for x in vers.values()))
    out["relatii_bh"] = int(sum(x["bh"] for x in vers.values()))
    out["relatii_p005"] = int(sum(x["p_sub_005"] for x in vers.values()))
    return out


def _verdict(s: dict) -> str:
    if not s or s.get("stare") == "fara_date":
        return "fara_date"
    if s.get("zile", 0) < ZILE_MIN:
        return "insuficient"
    for h in ORIZ:
        o = s["pe_orizont"].get(str(h), {})
        rp = o.get("repere", {})
        if len(rp) < len(REPERE) or any((rp[n].get("p_holm") is None or rp[n]["p_holm"] > ALFA or
                                         (rp[n].get("avantaj_relatii") or {}).get("medie") is None or rp[n]["avantaj_relatii"]["medie"] <= 0)
                                        for n in REPERE):
            continue
        pl = s.get("placebo", {}).get(str(h), {})
        if all((pl.get(k) or {}).get("percentila_real") is not None and pl[k]["percentila_real"] >= PERC_MIN
               for k in ("momente_mutate", "tinte_permutate")):
            return f"relatiile_adauga_valoare_h{h}"
    return "neconcludent"


def calculeaza(con, acum: int, creat_la: int | None = None) -> dict:
    from .company import registry, urmeaza
    D0 = _randuri(con, acum)
    rez = {"versiune": VERSIUNE, "reguli": AMPRENTA_REGULI, "acum": int(acum), "creat_la": creat_la}
    if D0.empty:
        rez.update(stare="fara_rezultate", verdict="fara_date", prognoze=0)
        return rez
    simb = sorted(set(D0["tinta"]) | set(D0["sursa"]))
    zile = int(math.ceil((acum - int(D0["ts"].min())) / ZI)) + FER_ZILE + 12
    P = urmeaza.Piata(con, acum, simb, zile=zile)
    if P.gol:
        rez.update(stare="fara_lumanari", verdict="fara_date")
        return rez
    car = _caracteristici(con, P, P.sim)
    versiuni = {v: int(t) for v, t in con.execute("SELECT versiune, antrenat_pana FROM uf_versiuni")}
    D = _repere(D0, P, car, versiuni)
    rel_dir = pd.read_sql("SELECT versiune, sursa, sens, tinta, h, directie FROM uf_relatii WHERE stare = 'activa'", con)
    act = rel_dir.groupby("versiune").size().to_dict()
    familie = {s: registry.birou(s) or "?" for s in P.sim}
    seturi = {"toate": D, "prospectiv": D[D["provenienta"] == "shadow_prospectiv"]}
    if creat_la is not None:
        seturi["preinregistrat"] = D[(D["provenienta"] == "shadow_prospectiv") & (D["t_emitere"] >= int(creat_la))]
    for k, S in seturi.items():
        rez[k] = _examen_set(S, P, familie, rel_dir, act, SAMANTA)
    v = _verdict(rez.get("preinregistrat", {}))
    rez["verdict"] = v
    rez["date_sha"] = hashlib.sha256(f"{len(D0)}|{int(D0['t_emitere'].max())}|{int(D0['clasa'].sum())}".encode()).hexdigest()[:12]
    return rez


def _db(store):
    return getattr(store, "conn", store)


def preinregistreaza(con, acum: int) -> int:
    """Rândul `ID` din `acad_experimente`, scris O SINGURĂ DATĂ (INSERT OR IGNORE). Întoarce `creat_la`."""
    con.execute(DDL)
    con.execute("INSERT OR IGNORE INTO acad_experimente VALUES (?,?,?,?,?,?,?,NULL)",
                (ID, IPOTEZA, "relațiile urmeaza-1 (sursă, sens, țintă, orizont), prognoza scrisă înainte de rezultat",
                 f"pe aceleași momente și ținte: {', '.join(REPERE)}; placebo momente mutate și ținte permutate în familie; "
                 f"reguli {VERSIUNE} amprenta {AMPRENTA_REGULI}",
                 REGULI["criteriu"] + "; altfel neconcludent: relațiile rămân informative (se mișcă), nu direcționale",
                 int(acum), "in_desfasurare"))
    r = con.execute("SELECT creat_la FROM acad_experimente WHERE id = ?", (ID,)).fetchone()
    return int(r[0]) if r and r[0] is not None else int(acum)


_CACHE: dict = {}


def pas(store, acum: int) -> dict:
    """O dată pe bară, din laborator: preînregistrarea (o dată), apoi recalculează numai când s-au adăugat rezultate
    noi; scrie rezultatul în rândul `ID` doar când datele s-au schimbat."""
    lacat = getattr(store, "_lock", None)
    if lacat is None:
        return _pas(_db(store), acum)
    citire = store.conexiune_citire() if hasattr(store, "conexiune_citire") else None
    if citire is None:
        with lacat:
            return _pas(_db(store), acum)
    # 12.12.2026: calculul (până la 174 s) ținea toată baza ocupată; acum doar scrierile scurte sunt sub lacăt,
    # calculul citește pe conexiunea de citire (WAL: vede tot ce s-a confirmat)
    with lacat:
        con = _db(store)
        for t in ("uf_prognoze", "uf_rezultate", "uf_evenimente", "uf_baze", "uf_versiuni", "uf_relatii", "candles"):
            if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone():
                return {"stare": "fara_tabele", "lipsa": t}
        creat = preinregistreaza(con, acum)
        con.commit()
        c = con.execute("SELECT COUNT(*), MAX(scris_la) FROM uf_rezultate").fetchone()
    cheie = (id(con), c[0], c[1], creat)
    if _CACHE.get("cheie") == cheie:
        return _CACHE["rez"]
    rez = calculeaza(citire, acum, creat)
    with lacat:
        vechi = con.execute("SELECT rezultat FROM acad_experimente WHERE id = ?", (ID,)).fetchone()
        try:
            v = json.loads(vechi[0]) if vechi and vechi[0] else {}
        except Exception:                                # noqa: BLE001
            v = {}
        if v.get("date_sha") != rez.get("date_sha") or v.get("versiune") != VERSIUNE:
            con.execute("UPDATE acad_experimente SET rezultat = ? WHERE id = ?", (json.dumps(rez, ensure_ascii=False, default=str), ID))
        con.commit()
    _CACHE.update(cheie=cheie, rez=rez)
    return rez


_FUNDAL = {"fir": None, "rez": None, "pornit_la": None, "terminat_la": None, "durata_s": None, "eroare": None}


def _conexiune_calcul(store):
    """Conexiune proprie, numai citire, pentru calculul lung (memorie cache mare, închisă la sfârșit)."""
    from pathlib import Path
    c = sqlite3.connect(Path(store.path).resolve().as_uri() + "?mode=ro", uri=True, check_same_thread=False, timeout=60)
    c.execute("PRAGMA cache_size = -131072")   # 128 MB, numai pe durata calculului
    c.execute("PRAGMA temp_store = MEMORY")
    return c


def pas_fundal(store, acum: int) -> dict:
    """13.12.2026: examenul U1 nu mai rulează în calea barei. La 12.12, după repornirea de la 18:52, `pas` pe bara reluată
    a ținut bucla motorului (decizii, tranzacții, jurnal) ore întregi; paznicul buclei a arătat stiva în `calculeaza`.
    Acum: un singur calcul deodată, într-un fir propriu, pe o conexiune proprie de citire; scrierile scurte rămân sub
    lacăt. Întoarce ultimul rezultat terminat (sau starea „în calcul”), imediat. Nu schimbă nicio decizie."""
    f = _FUNDAL["fir"]
    if f is not None and f.is_alive():
        return _FUNDAL["rez"] or {"stare": "in_calcul", "pornit_la": _FUNDAL["pornit_la"]}

    def lucru():
        t0 = time.time()
        c = None
        try:
            c = _conexiune_calcul(store)
            _FUNDAL["rez"] = _pas_citire(store, c, acum)
            _FUNDAL["eroare"] = None
        except Exception as e:                           # noqa: BLE001 — umbra nu are voie să strice nimic
            _FUNDAL["eroare"] = repr(e)[:300]
        finally:
            if c is not None:
                try:
                    c.close()
                except Exception:                        # noqa: BLE001
                    pass
            _FUNDAL["terminat_la"] = time.time()
            _FUNDAL["durata_s"] = round(time.time() - t0, 1)

    _FUNDAL["pornit_la"] = time.time()
    th = threading.Thread(target=lucru, name="u1-cine-urmeaza", daemon=True)
    _FUNDAL["fir"] = th
    th.start()
    return _FUNDAL["rez"] or {"stare": "in_calcul", "pornit_la": _FUNDAL["pornit_la"]}


def _pas_citire(store, citire, acum: int) -> dict:
    """Ca `pas` cu lacăt, dar calculul pe conexiunea dată (numai citire)."""
    lacat = store._lock
    with lacat:
        con = _db(store)
        for t in ("uf_prognoze", "uf_rezultate", "uf_evenimente", "uf_baze", "uf_versiuni", "uf_relatii", "candles"):
            if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone():
                return {"stare": "fara_tabele", "lipsa": t}
        creat = preinregistreaza(con, acum)
        con.commit()
        c = con.execute("SELECT COUNT(*), MAX(scris_la) FROM uf_rezultate").fetchone()
    cheie = (id(con), c[0], c[1], creat)
    if _CACHE.get("cheie") == cheie:
        return _CACHE["rez"]
    rez = calculeaza(citire, acum, creat)
    with lacat:
        vechi = con.execute("SELECT rezultat FROM acad_experimente WHERE id = ?", (ID,)).fetchone()
        try:
            v = json.loads(vechi[0]) if vechi and vechi[0] else {}
        except Exception:                                # noqa: BLE001
            v = {}
        if v.get("date_sha") != rez.get("date_sha") or v.get("versiune") != VERSIUNE:
            con.execute("UPDATE acad_experimente SET rezultat = ? WHERE id = ?", (json.dumps(rez, ensure_ascii=False, default=str), ID))
        con.commit()
    _CACHE.update(cheie=cheie, rez=rez)
    return rez


def _pas(con, acum: int) -> dict:
    for t in ("uf_prognoze", "uf_rezultate", "uf_evenimente", "uf_baze", "uf_versiuni", "uf_relatii", "candles"):
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone():
            return {"stare": "fara_tabele", "lipsa": t}
    creat = preinregistreaza(con, acum)
    c = con.execute("SELECT COUNT(*), MAX(scris_la) FROM uf_rezultate").fetchone()
    cheie = (id(con), c[0], c[1], creat)
    if _CACHE.get("cheie") == cheie:
        return _CACHE["rez"]
    rez = calculeaza(con, acum, creat)
    vechi = con.execute("SELECT rezultat FROM acad_experimente WHERE id = ?", (ID,)).fetchone()
    try:
        v = json.loads(vechi[0]) if vechi and vechi[0] else {}
    except Exception:                                    # noqa: BLE001
        v = {}
    if v.get("date_sha") != rez.get("date_sha") or v.get("versiune") != VERSIUNE:
        con.execute("UPDATE acad_experimente SET rezultat = ? WHERE id = ?", (json.dumps(rez, ensure_ascii=False, default=str), ID))
    con.commit()
    _CACHE.update(cheie=cheie, rez=rez)
    return rez
