"""[AI] A1b — experimentul E1 „cost sau selecție?” pe deciziile coordonatorilor de birou (`acad_decizii`).

Întrebarea: coordonatorul câștigă (sau pierde) pentru că ALEGE instrumente mai bune, sau doar din cost și funding?
Pentru fiecare poziție maturizată (sens s, mărime w, bara T, biroul b) netul realizat pe mijloc după costuri (`lab_scenarii`,
h = 6) se descompune exact în:
    mișcare = s × randamentul pe mijloc        funding = −s × fundingul plătit pe orizont
    cost    = net − mișcare − funding  (spreadul la intrare și ieșire, alunecarea, comisioanele; negativ = plătit)
și se compară, pe aceleași bare, cu:
    aleator        un instrument tras din universul biroului înghețat la T (`acad_coord_x` cu etichetă), FĂRĂ înlocuire
                   între pozițiile aceleiași decizii, același sens, aceeași mărime; SEMINTE traiectorii întregi, fiecare
                   cu sămânța fixată pe (sămânță, bară, birou, model) — o bară nouă nu schimbă tragerile vechi;
    cost/funding   instrumentul biroului cu povara cea mai mică la decizie (R04 + s × R05, cunoscute la T), fără voturi;
    cash           0.
Avantajul selecției = model − aleator, pe componente, cu intervalul 95% pe blocuri de zile calendaristice (media zilnică;
`pe_pozitie` = media simplă pe poziții, pentru comparație).
Verdictul urmează criteriul înregistrat în `acad_experimente`: după ≥ 30 de zile, intervalul sub 0 → „abandonat”.
Rezultatul (JSON) se scrie numai în `acad_experimente.rezultat` (și `stare` la verdict); nu atinge deciziile, contul sau
academia. Fără viitor: intră doar deciziile cu T + (h + 1) h ≤ acum, cu starea `complete`."""
from __future__ import annotations

import json
import math
import zlib

import numpy as np
import pandas as pd

H = 3_600_000
ZI = 24 * H
HC = 6
SEMINTE = 200
ID = "E1-cost-sau-selectie"
VERSIUNE = "e1-1"
ZILE_VERDICT = 30
COMPONENTE = ("net", "miscare", "cost", "funding")


def descompune(sens: int, brut_pb: float, fund_pb: float, net_pb: float) -> dict:
    """Netul pe sens = mișcare + cost + funding (identitate exactă; cost și funding cu semnul efectului asupra netului)."""
    mis = sens * float(brut_pb)
    fun = -sens * float(fund_pb)
    return {"net": float(net_pb), "miscare": mis, "cost": float(net_pb) - mis - fun, "funding": fun}


def _t975(n: int) -> float:
    try:
        from scipy.stats import t as _t
        return float(_t.ppf(0.975, n - 1))
    except Exception:                                # noqa: BLE001
        return 1.96


def interval_zile(dif: np.ndarray, ts: np.ndarray) -> dict:
    """Media pe zile calendaristice a diferenței pe poziție și intervalul 95% (t pe mediile zilnice)."""
    if len(dif) == 0:
        return {"medie": None, "jos": None, "sus": None, "zile": 0, "t": None, "pe_pozitie": None}
    dif = np.asarray(dif, float)
    z = pd.Series(dif).groupby(np.asarray(ts) // ZI).mean()
    n, m, pp = len(z), float(z.mean()), round(float(dif.mean()), 2)
    if n < 2:
        return {"medie": round(m, 2), "jos": None, "sus": None, "zile": n, "t": None, "pe_pozitie": pp}
    se = float(z.std(ddof=1)) / math.sqrt(n)
    h = _t975(n) * se
    return {"medie": round(m, 2), "jos": round(m - h, 2), "sus": round(m + h, 2), "zile": n,
            "t": round(m / se, 2) if se > 0 else None, "pe_pozitie": pp}


def _samanta(ts: int, desk: str, model: str) -> list[int]:
    return [int(ts) // H, zlib.crc32(desk.encode()), zlib.crc32(model.encode())]


def trage_aleator(m: int, k: int, ts: int, desk: str, model: str, seminte: int = SEMINTE) -> np.ndarray:
    """(seminte × k) indici în universul de m instrumente, fără înlocuire pe rând (cu înlocuire doar dacă k > m)."""
    rng = np.random.default_rng(_samanta(ts, desk, model))
    if k <= m:
        return np.argsort(rng.random((seminte, m)), axis=1)[:, :k]
    return rng.integers(0, m, size=(seminte, k))


def _date(con, acum: int):
    D = pd.read_sql("SELECT ts, desk, model, pozitii FROM acad_decizii WHERE stare = 'complete' AND desk != '-' AND h = ? AND ts + ? <= ?",
                    con, params=(HC, (HC + 1) * H, int(acum)))
    if D.empty:
        return D, None, None
    t0, t1 = int(D["ts"].min()), int(D["ts"].max())
    L = pd.read_sql("SELECT ts, symbol, brut_pb, fund_pb, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = ? AND ts >= ? AND ts <= ? "
                    "AND ts + ? <= ?", con, params=(HC, t0, t1, HC * H, int(acum)))
    X = pd.read_sql("SELECT ts, desk, symbol, cost, fund FROM acad_coord_x WHERE ts >= ? AND ts <= ?", con, params=(t0, t1))
    return D, L, X


def calculeaza(con, acum: int, seminte: int = SEMINTE) -> dict:
    """Calculul complet al E1 (funcție pură pe registru; nu scrie nimic)."""
    D, L, X = _date(con, acum)
    rez = {"versiune": VERSIUNE, "acum": int(acum), "h": HC, "seminte": seminte, "n_decizii": int(len(D)), "modele": {}}
    if D.empty or L is None or L.empty:
        return rez
    lab = {(int(t), s): (b, f, nl, ns) for t, s, b, f, nl, ns in L.itertuples(index=False)}
    X = X[[(int(t), s) in lab for t, s in zip(X["ts"], X["symbol"])]]
    univ = {(int(t), d): g.sort_values("symbol") for (t, d), g in X.groupby(["ts", "desk"])}
    randuri = []
    for model, Dm in D.groupby("model"):
        P, R, CF, TR = [], [], [], []
        for ts, desk, pj in zip(Dm["ts"], Dm["desk"], Dm["pozitii"]):
            poz = [p for p in json.loads(pj or "[]") if float(p.get("w_cro", 0) or 0) > 0 and (int(ts), p["symbol"]) in lab]
            g = univ.get((int(ts), desk))
            if not poz or g is None or g.empty:
                continue
            sy = g["symbol"].tolist()
            E = np.array([lab[(int(ts), s)] for s in sy], float)          # brut, fund, nl, ns
            idx = trage_aleator(len(sy), len(poz), int(ts), desk, model, seminte)
            cst = pd.to_numeric(g["cost"], errors="coerce")
            cst = cst.fillna(cst.median() if cst.notna().any() else 0.0).to_numpy(float)
            fnd = pd.to_numeric(g["fund"], errors="coerce").fillna(0.0).to_numpy(float)
            for q, p in enumerate(poz):
                s, w = int(p["sens"]), float(p["w_cro"])
                b, f, nl, ns = lab[(int(ts), p["symbol"])]
                P.append({"ts": int(ts), "desk": desk, "symbol": p["symbol"], "sens": s, "w": w, "n_univers": len(sy),
                          **descompune(s, b, f, nl if s > 0 else ns)})
                ales = E[idx[:, q]]                                        # seminte × 4
                net_r = np.where(s > 0, ales[:, 2], ales[:, 3])
                R.append(np.column_stack([net_r, s * ales[:, 0], net_r - s * ales[:, 0] + s * ales[:, 1], -s * ales[:, 1]]))
                j = int(np.lexsort((np.array(sy), cst + s * fnd))[0])        # povara minimă la decizie (egalitate: simbolul)
                cb, cf_, cnl, cns = E[j]
                CF.append(descompune(s, cb, cf_, cnl if s > 0 else cns))
        if not P:
            continue
        P = pd.DataFrame(P)
        R = np.stack(R, axis=1)                                           # seminte × poziții × 4 (net, mișcare, cost, funding)
        CF = pd.DataFrame(CF)
        ts = P["ts"].to_numpy()
        w = P["w"].to_numpy(float)
        m = {"pozitii": int(len(P)), "decizii": int(P.groupby(["ts", "desk"]).ngroups), "zile": int(len(np.unique(ts // ZI))),
             "de_la": int(ts.min()), "pana_la": int(ts.max()), "pozitii_cu_alternativa": int((P["n_univers"] > 1).sum())}
        comp = {}
        for i, c in enumerate(COMPONENTE):
            mr = R[:, :, i].mean(axis=0)
            comp[c] = {"model": round(float(P[c].mean()), 2), "aleator": round(float(mr.mean()), 2),
                       "cost_funding": round(float(CF[c].mean()), 2),
                       "model_minus_aleator": interval_zile(P[c].to_numpy(float) - mr, ts),
                       "model_minus_cost_funding": interval_zile(P[c].to_numpy(float) - CF[c].to_numpy(float), ts)}
        m["pe_componente"] = comp
        m["fata_de_cash"] = interval_zile(P["net"].to_numpy(float), ts)
        tot = float((w * P["net"].to_numpy(float)).sum())
        tr = (R[:, :, 0] * w).sum(axis=1)
        m["traiectorie"] = {"model_pb": round(tot, 1), "aleator_medie_pb": round(float(tr.mean()), 1),
                            "aleator_p5_pb": round(float(np.quantile(tr, 0.05)), 1), "aleator_p95_pb": round(float(np.quantile(tr, 0.95)), 1),
                            "percentila": round(float((tr < tot).mean() * 100), 1),
                            "cost_funding_pb": round(float((w * CF["net"].to_numpy(float)).sum()), 1)}
        dif = {c: comp[c]["model_minus_aleator"]["medie"] or 0.0 for c in COMPONENTE[1:]}
        m["sursa_diferentei"] = max(dif, key=lambda c: abs(dif[c]))
        pe_sens = {}
        for s, gi in P.groupby("sens"):
            ii = gi.index.to_numpy()
            pe_sens["LONG" if s > 0 else "SHORT"] = {"pozitii": int(len(gi)), **{c: [round(float(gi[c].mean()), 1),
                                                     round(float(R[:, ii, k].mean()), 1)] for k, c in enumerate(COMPONENTE)}}
        m["pe_sens_model_aleator"] = pe_sens
        # eroarea măsurată cea mai mare: (birou, sens, componentă) cu cea mai mare pierdere Σ w × componentă
        pier = []
        for (dk, s), gi in P.groupby(["desk", "sens"]):
            for c in ("miscare", "cost", "funding"):
                pier.append((float((gi["w"] * gi[c]).sum()), dk, "LONG" if s > 0 else "SHORT", c, int(len(gi))))
        pier.sort()
        m["pierderi_principale"] = [{"desk": dk, "sens": sn, "componenta": c, "pb": round(v, 1), "pozitii": n} for v, dk, sn, c, n in pier[:3] if v < 0]
        a = comp["net"]["model_minus_aleator"]
        if m["zile"] >= ZILE_VERDICT and a["sus"] is not None and a["sus"] < 0:
            m["verdict"] = "abandon: avantajul selecției are intervalul 95% pe zile sub 0"
        elif m["zile"] >= ZILE_VERDICT and a["jos"] is not None and a["jos"] > 0:
            m["verdict"] = "selectia_ajuta: intervalul 95% pe zile peste 0"
        else:
            m["verdict"] = f"in_desfasurare: {m['zile']} din {ZILE_VERDICT} zile"
        rez["modele"][model] = m
    return rez


def pas(con, acum: int, seminte: int = SEMINTE) -> dict | None:
    """Recalculează E1 când s-au maturizat decizii noi și scrie rezultatul în `acad_experimente` (numai rândul E1)."""
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='acad_experimente'").fetchone():
        return None
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='acad_decizii'").fetchone():
        return None
    vechi = con.execute("SELECT rezultat FROM acad_experimente WHERE id = ?", (ID,)).fetchone()
    if vechi is None:
        return None
    n = con.execute("SELECT COUNT(*) FROM acad_decizii WHERE stare = 'complete' AND desk != '-' AND h = ? AND ts + ? <= ?",
                    (HC, (HC + 1) * H, int(acum))).fetchone()[0]
    try:
        v = json.loads(vechi[0]) if vechi[0] else {}
    except Exception:                                # noqa: BLE001
        v = {}
    if v.get("versiune") == VERSIUNE and v.get("n_decizii") == n:
        return v
    rez = calculeaza(con, acum, seminte)
    stare = "in_desfasurare"
    ctl = rez["modele"].get("coord-ctl-1") or {}
    if str(ctl.get("verdict", "")).startswith("abandon"):
        stare = "abandonat"
    con.execute("UPDATE acad_experimente SET rezultat = ?, stare = ? WHERE id = ?", (json.dumps(rez, ensure_ascii=False), stare, ID))
    con.commit()
    return rez
