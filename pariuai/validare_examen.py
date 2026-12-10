"""[LAB] A3 — examenul 2 al academiei (`examen-2`): martori separați, fereastră finală sigilată, costuri adverse înghețate
și intervale pereche pe blocuri de zile. Numai citește registrul academiei (`acad_trials`, `acad_scor`, `acad_prognoze`) și
etichetele (`lab_scenarii`); scrie doar în tabelele lui (`lab_examen2`, `lab_examen2_sigiliu`). Nu acordă influență, nu
schimbă starea încercărilor și nici regulile `examen-1` (rezultatele vechi rămân pe versiunea lor).

Pentru fiecare încercare activă (candidat) a unui analist, față de martorul rolului (`ctl`; la R10 `ctl-prev`, ca examen-1):
  (d) intervalul pereche: diferența candidat − martor pe aceleași bare complete, medie pe zi, bootstrap staționar pe blocuri
      de zile (lungimea medie 5), aceleași blocuri pentru amândoi; p-ul (H0: diferența ≤ marjă) e corectat Holm pe TOATE
      încercările analistului (și cele retrase, cu p = 1);
  (a) martorii separați, cu traiectorii întregi (fiecare replică = o alegere aleatoare pe FIECARE bară, apoi media pe
      fereastră) și seed-uri fixate (aceleași pentru toți analiștii unui birou, pe bară: numere aleatoare comune):
      - selecție: aceleași sensuri și ponderi, instrumente trase fără înlocuire din universul eligibil al biroului înghețat
        la T (instrumentele pentru care R04 a estimat costul la T);
      - direcție: aceleași instrumente, sensul tras la întâmplare;
      - intrare: cash (0) și, la rolurile de probabilitate (R09/R10), regula simplă „participă mereu” (primele 2 după
        probabilitate, fără pragul de 0,55);
  (c) costurile adverse: spreadul și alunecarea × 1,5 și × 2 (comisionul rămâne), recalculate din cotațiile etichetei;
      la 1,5× candidatul trebuie să rămână peste martor (cu marja) și peste cash; 2× se raportează (stres);
  (b) fereastra finală sigilată: primele 14 zile cu bare complete ale încercării = dezvoltarea; următoarele 7 = fereastra
      sigilată. Nicio cifră din ea nu se calculează până când dezvoltarea trece TOATE condițiile și fereastra s-a maturizat;
      atunci e consultată o singură dată (`lab_examen2_sigiliu`, INSERT OR IGNORE: a doua consultare citește rezultatul
      scris, nu-l recalculează).
Fără viitor: o bară intră numai când are scorul `complete` (eticheta a sosit), iar fereastra sigilată nu se citește înainte."""
from __future__ import annotations

import hashlib
import json
import math

import numpy as np
import pandas as pd

from .experiment_scenarii import FEE, SLIP

H = 3_600_000
ZI = 24 * H
VERSIUNE = "examen-2"
SEED = 20261210
ROLURI_ECON = ("R01", "R02", "R03", "R06", "R07", "R09", "R10")   # roluri cu idei (instrument + sens) -> bani
ROLURI_PROB = ("R09", "R10")
SENS_PROB = {"R09": 1, "R10": -1}

# Regulile examenului 2, înghețate ÎNAINTEA rulării; amprenta lor e verificată de test (o schimbare cere versiune nouă)
REGULI_2 = {
    "versiune": VERSIUNE,
    "orizont_h": 6,
    "metrica": "valoarea rolului pe bară din acad_scor (ca examen-1); la rolurile cu idei și netul ideilor recalculat",
    "martori": {
        "rol": "regula fixă a rolului (ctl; R10: ctl-prev), pe aceleași bare complete",
        "selectie": "aceleași sensuri și ponderi, instrumente aleatoare fără înlocuire din universul biroului înghețat la T",
        "directie": "aceleași instrumente, sens aleator",
        "intrare": "cash (0); la R09/R10 și «participă mereu» (primele 2 după probabilitate, fără prag)",
    },
    "replici_martori": 500,
    "bootstrap": 2000,
    "bloc_zile_medie": 5,
    "alfa": 0.05,
    "corectie": "Holm pe toate încercările analistului (cele retrase intră cu p = 1); martorii: toți obligatorii (intersecție-uniune)",
    "costuri_adverse": [1.5, 2.0],
    "cost_obligatoriu": 1.5,
    "zile_dezvoltare": 14,
    "zile_sigilate": 7,
    "maturizare_sigiliu_h": 54,
    "marja": {"selectie": 2.0, "cost": 0.5, "prob": 0.002},
}
AMPRENTA = hashlib.sha1(json.dumps(REGULI_2, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]

SCHEMA = ("CREATE TABLE IF NOT EXISTS lab_examen2 (trial_id TEXT PRIMARY KEY, analyst_id TEXT, model TEXT, rol TEXT, "
          "versiune TEXT, amprenta TEXT, calculat_la INTEGER, pana_la INTEGER, zile_dezvoltare INTEGER, verdict TEXT, "
          "rezultat TEXT)",
          "CREATE TABLE IF NOT EXISTS lab_examen2_sigiliu (trial_id TEXT PRIMARY KEY, analyst_id TEXT, model TEXT, "
          "versiune TEXT, amprenta TEXT, consultat_la INTEGER, de_la INTEGER, pana_la INTEGER, verdict TEXT, rezultat TEXT)")


def _df(src, sql, params=()):
    if hasattr(src, "df"):
        return src.df(sql, params)
    return pd.read_sql_query(sql, src, params=params)


def _exec(src, sql, params=()):
    if hasattr(src, "execute") and hasattr(src, "df"):
        return src.execute(sql, params)
    cur = src.execute(sql, params)
    src.commit()
    return cur


def _many(src, sql, rows):
    if hasattr(src, "executemany") and hasattr(src, "df"):
        return src.executemany(sql, rows)
    src.executemany(sql, rows)
    src.commit()


def asigura(src) -> None:
    for s in SCHEMA:
        _exec(src, s)


def _f(x, nd=2):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, nd) if math.isfinite(x) else None


# ------------------------------------------------------------------------------------------------ costurile adverse
def net_k(brut_pb, sp0, sp1, fund_pb, k: float):
    """Netul LONG și SHORT (pb) cu spreadul și alunecarea înmulțite cu k; comisionul rămâne. La k = 1 e exact
    `experiment_scenarii.net_pb` (mijlocul de intrare normat la 1)."""
    m1 = 1.0 + np.asarray(brut_pb, float) / 1e4
    sp0, sp1 = np.asarray(sp0, float) * k, np.asarray(sp1, float) * k
    fr = np.asarray(fund_pb, float) / 1e4
    s = SLIP * k
    e_l, f_l = 1.0 + s + sp0 / 2, m1 * (1 - s - sp1 / 2)
    e_s, f_s = 1.0 - s - sp0 / 2, m1 * (1 + s + sp1 / 2)
    nl = (f_l - e_l) / e_l - FEE - FEE * f_l / e_l - fr
    ns = (e_s - f_s) / e_s - FEE - FEE * f_s / e_s + fr
    return nl * 1e4, ns * 1e4


# ------------------------------------------------------------------------------------------------ statistica
def bootstrap_zile(z: np.ndarray, seed: int, marja: float = 0.0, B: int = None, L: float = None) -> dict:
    """Bootstrap staționar (Politis–Romano) pe seria zilnică `z` (diferența pereche, deci aceleași blocuri de zile pentru
    candidat și martor), circular, lungimea medie a blocului L zile. Întoarce media, limitele unilaterale la alfa și p-ul
    testului H0: media ≤ marja (bootstrap centrat)."""
    B = int(B or REGULI_2["bootstrap"])
    L = float(L or REGULI_2["bloc_zile_medie"])
    z = np.asarray(z, float)
    n = len(z)
    if n < 2:
        return {"zile": n, "medie": _f(z.mean()) if n else None, "lim_jos": None, "lim_sus": None, "p": 1.0}
    rng = np.random.default_rng(seed)
    nou = rng.random((B, n)) < 1.0 / L
    start = rng.integers(0, n, size=(B, n))
    idx = np.empty((B, n), dtype=np.int64)
    idx[:, 0] = start[:, 0]
    for j in range(1, n):
        idx[:, j] = np.where(nou[:, j], start[:, j], (idx[:, j - 1] + 1) % n)
    m = z[idx].mean(axis=1)
    mu = float(z.mean())
    a = REGULI_2["alfa"]
    p = (1 + int(np.sum(m - mu >= mu - marja))) / (B + 1)
    return {"zile": n, "medie": mu, "lim_jos": float(np.quantile(m, a)), "lim_sus": float(np.quantile(m, 1 - a)), "p": float(p)}


def holm(p: dict, m: int) -> dict:
    """p-urile ajustate Holm (step-down) pentru încercările din `p`, din `m` încercări în total (celelalte cu p = 1)."""
    ch = sorted(p.items(), key=lambda kv: kv[1])
    m = max(int(m), len(ch))
    out, prec = {}, 0.0
    for i, (k, v) in enumerate(ch):
        prec = max(prec, min(1.0, (m - i) * float(v)))
        out[k] = prec
    return out


def _zilnic(ts: np.ndarray, v: np.ndarray) -> np.ndarray:
    s = pd.Series(np.asarray(v, float), index=np.asarray(ts, np.int64) // ZI)
    return s.groupby(level=0).mean().to_numpy(float)


def _ponderi(ts: np.ndarray) -> np.ndarray:
    """Ponderea fiecărei bare = 1 / (zile × bare în ziua ei): media traiectoriei = media mediilor zilnice."""
    zi = np.asarray(ts, np.int64) // ZI
    c = pd.Series(zi).map(pd.Series(zi).value_counts()).to_numpy(float)
    return 1.0 / (len(np.unique(zi)) * c)


# ------------------------------------------------------------------------------------------------ datele
def _date(src, acum: int, t_min: int):
    h6 = 6 * H
    S = _df(src, "SELECT analyst_id, model, ts, valoare FROM acad_scor WHERE h = 6 AND stare = 'complete' AND ts >= ? "
                 "AND ts + ? <= ?", (int(t_min), h6, int(acum)))
    rol_in = ",".join(f"'{r}'" for r in ROLURI_ECON)
    P = _df(src, f"SELECT ts, analyst_id, model, symbol, sens, rol, tip, valoare, ales, desk FROM acad_prognoze WHERE h = 6 "
                 f"AND rol IN ({rol_in}) AND ts >= ? AND ts + ? <= ?", (int(t_min), h6, int(acum)))
    P = P.drop_duplicates(["ts", "analyst_id", "model", "symbol", "sens"])
    U = _df(src, "SELECT ts, desk, symbol FROM acad_prognoze WHERE h = 6 AND rol = 'R04' AND model = 'ctl' AND ts >= ? "
                 "AND ts + ? <= ?", (int(t_min), h6, int(acum))).drop_duplicates(["ts", "desk", "symbol"])
    L = _df(src, "SELECT ts, symbol, sp0, sp1, fund_pb, brut_pb, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = 6 "
                 "AND ts >= ? AND ts + ? <= ? AND net_long_pb IS NOT NULL AND net_short_pb IS NOT NULL",
            (int(t_min), h6, int(acum)))
    for k in REGULI_2["costuri_adverse"]:
        nl, ns = net_k(L["brut_pb"], L["sp0"], L["sp1"], L["fund_pb"], k)
        L[f"nl_{k}"], L[f"ns_{k}"] = nl, ns
    return S, P, U, L


def _idei(P: pd.DataFrame, L: pd.DataFrame) -> pd.DataFrame:
    """Ideile (instrument + sens) ale fiecărui (analist, model, bară); abținerea = niciuna (cash)."""
    I = P[(P["tip"] == "idee") | ((P["tip"] == "prob") & (P["ales"] == 1))].copy()
    I["sens"] = np.where(I["tip"] == "prob", I["rol"].map(SENS_PROB).fillna(0), I["sens"]).astype(int)
    I = I.merge(L.drop(columns=["sp0", "sp1", "fund_pb", "brut_pb"]), on=["ts", "symbol"], how="left")
    return I


def _valori(I: pd.DataFrame, bare: pd.DataFrame) -> pd.DataFrame:
    """Valoarea economică pe (analist, model, bară) la costul 1×, 1,5×, 2×: media netului ideilor în sensul lor; cash = 0.
    `bare`: toate (analist, model, ts) emise (cu idei sau abținere). complet = toate ideile au etichetă."""
    cheie = ["analyst_id", "model", "ts"]
    out = bare[cheie].drop_duplicates().copy()
    if I.empty:
        for c in ("v1", "v1.5", "v2.0", "n", "nL", "nS", "vL", "vS"):
            out[c] = 0.0
        out["complet"] = True
        return out
    J = I.copy()
    J["are"] = J["net_long_pb"].notna()
    J["x1"] = np.where(J["sens"] > 0, J["net_long_pb"], J["net_short_pb"])
    for k in REGULI_2["costuri_adverse"]:
        J[f"x{k}"] = np.where(J["sens"] > 0, J[f"nl_{k}"], J[f"ns_{k}"])
    J["xL"] = np.where(J["sens"] > 0, J["x1"], np.nan)
    J["xS"] = np.where(J["sens"] < 0, J["x1"], np.nan)
    g = J.groupby(cheie).agg(n=("symbol", "size"), are=("are", "sum"), v1=("x1", "mean"), v15=("x1.5", "mean"),
                             v2=("x2.0", "mean"), nL=("xL", "count"), nS=("xS", "count"), vL=("xL", "sum"),
                             vS=("xS", "sum")).reset_index()
    g = g.rename(columns={"v15": "v1.5", "v2": "v2.0"})
    out = out.merge(g, on=cheie, how="left")
    out["complet"] = out["n"].isna() | (out["are"] >= out["n"])
    for c in ("v1", "v1.5", "v2.0", "n", "nL", "nS", "vL", "vS"):
        out[c] = out[c].fillna(0.0)
    return out


class _Martori:
    """Numerele aleatoare comune pe (birou, bară): permutările universului și biții de sens, cu seed fix."""

    def __init__(self, U: pd.DataFrame, L: pd.DataFrame):
        self.R = int(REGULI_2["replici_martori"])
        Uu = U.merge(L[["ts", "symbol", "net_long_pb", "net_short_pb"]], on=["ts", "symbol"], how="inner")
        self.univ = {k: (g["net_long_pb"].to_numpy(float), g["net_short_pb"].to_numpy(float))
                     for k, g in Uu.sort_values("symbol").groupby(["desk", "ts"])}
        self.n_univ = U.groupby(["desk", "ts"]).size().to_dict()
        self._sel, self._bit = {}, {}
        self.nr_birou = {}

    def _nr(self, desk):
        return self.nr_birou.setdefault(desk, int(hashlib.sha1(desk.encode()).hexdigest()[:6], 16))

    def selectie(self, desk, ts, kL, kS):
        """Vectorul de R valori ale martorului de selecție (aceleași sensuri: kL LONG, kS SHORT), sau None."""
        ch = (desk, int(ts), int(kL), int(kS))
        if ch not in self._sel:
            u = self.univ.get((desk, int(ts)))
            k = kL + kS
            if u is None or k == 0 or len(u[0]) <= k:          # fără alegere (universul = ideile): martorul ar fi identic
                self._sel[ch] = None
            else:
                rng = np.random.default_rng([SEED, 1, self._nr(desk), int(ts) // H])
                perm = np.argsort(rng.random((self.R, len(u[0]))), axis=1)[:, :k]
                self._sel[ch] = (u[0][perm[:, :kL]].sum(axis=1) + u[1][perm[:, kL:]].sum(axis=1)) / k
        return self._sel[ch]

    def biti(self, desk, ts):
        ch = (desk, int(ts))
        if ch not in self._bit:
            rng = np.random.default_rng([SEED, 2, self._nr(desk), int(ts) // H])
            self._bit[ch] = (rng.random((self.R, 8)) < 0.5).astype(float)
        return self._bit[ch]


# ------------------------------------------------------------------------------------------------ examenul
def _ferestre(zile_complete: np.ndarray) -> tuple:
    zd, zs = REGULI_2["zile_dezvoltare"], REGULI_2["zile_sigilate"]
    z = np.sort(np.unique(zile_complete))
    return set(z[:zd].tolist()), set(z[zd:zd + zs].tolist()), z


def examineaza(src, acum: int, sigiliu_existent: dict = None) -> tuple:
    """Calculează examenul 2 pe registrul de acum. Întoarce (rânduri lab_examen2, consultări noi ale sigiliului, sumar)."""
    acum = int(acum)
    sigiliu_existent = sigiliu_existent or {}
    tr = _df(src, "SELECT trial_id, analyst_id, desk, rol, model, generatie, stare, creat_ts FROM acad_trials")
    if tr.empty:
        return [], [], {"incercari": 0}
    n_inc = tr.groupby("analyst_id").size().to_dict()
    act = tr[tr["stare"].isin(["in_examinare", "promovat_cercetare"])].copy()
    if act.empty:
        return [], [], {"incercari": 0}
    t_min = max(int(act["creat_ts"].min()) - 6 * H, acum - 60 * ZI)
    S, P, U, L = _date(src, acum, t_min)
    I = _idei(P, L)
    V = _valori(I, P)
    Vi = V.set_index(["analyst_id", "model", "ts"]).sort_index()
    M = _Martori(U, L)
    # „participă mereu” la R09/R10: primele 2 după probabilitate, fără prag
    PP = P[P["tip"] == "prob"].sort_values("valoare", ascending=False).groupby(["analyst_id", "model", "ts"]).head(2)
    PP = PP.assign(sens=PP["rol"].map(SENS_PROB).astype(int)).merge(L[["ts", "symbol", "net_long_pb", "net_short_pb"]],
                                                                   on=["ts", "symbol"], how="left")
    PP["x"] = np.where(PP["sens"] > 0, PP["net_long_pb"], PP["net_short_pb"])
    part = PP.groupby(["analyst_id", "model", "ts"]).agg(v=("x", "mean"), ok=("x", "count"), n=("x", "size"))
    part = part[part["ok"] == part["n"]]["v"]
    I = I.reset_index(drop=True)
    Ii = (I["net_long_pb"].to_numpy(float), I["net_short_pb"].to_numpy(float),
          {(a, m, int(t)): p for (a, m, t), p in I.groupby(["analyst_id", "model", "ts"]).indices.items()})
    piv = {a: g.pivot_table(index="ts", columns="model", values="valoare", aggfunc="first") for a, g in S.groupby("analyst_id")}
    alfa = REGULI_2["alfa"]
    rez, p_an = {}, {}
    for _, t in act.iterrows():
        a, rol, desk, model = t["analyst_id"], t["rol"], t["desk"], t["model"]
        W = piv.get(a)
        if W is not None and rol == "R10":
            W = W.drop(columns=["ctl"], errors="ignore").rename(columns={"ctl-prev": "ctl"})
        ctl_m = "ctl-prev" if rol == "R10" else "ctl"
        if W is None or "ctl" not in W or model not in W:
            continue
        d_all = (W[model] - W["ctl"]).dropna()
        d_all = d_all[d_all.index >= int(t["creat_ts"])]
        if d_all.empty:
            continue
        dev, sig, zile = _ferestre(d_all.index.to_numpy(np.int64) // ZI)
        zi_bar = d_all.index.to_numpy(np.int64) // ZI
        d = d_all[np.isin(zi_bar, list(dev))]                 # NUMAI dezvoltarea; fereastra sigilată nu se citește aici
        tip = "selectie" if rol in ROLURI_ECON and rol not in ROLURI_PROB else ("prob" if rol in ROLURI_PROB else
                                                                               ("cost" if rol in ("R04", "R05") else "prob"))
        marja = REGULI_2["marja"]["selectie" if tip == "selectie" else "cost" if tip == "cost" else "prob"]
        seed = int(hashlib.sha1(f"{t['trial_id']}|{VERSIUNE}".encode()).hexdigest()[:8], 16)
        bt = bootstrap_zile(_zilnic(d.index, d.to_numpy()), seed, marja)
        r = {"trial_id": t["trial_id"], "analyst_id": a, "model": model, "rol": rol, "tip": tip, "marja": marja,
             "fereastra": {"zile_dezvoltare": len(dev), "zile_sigilate_disponibile": len(sig),
                           "dezvoltare": [int(min(dev)) * ZI, (int(max(dev)) + 1) * ZI] if dev else None},
             "rol_martor": {"bare": int(len(d)), "candidat": _f(W[model].reindex(d.index).mean(), 4),
                            "martor": _f(W["ctl"].reindex(d.index).mean(), 4), "diferenta": _f(bt["medie"], 4),
                            "lim_jos": _f(bt["lim_jos"], 4), "lim_sus": _f(bt["lim_sus"], 4), "p": _f(bt["p"], 4)}}
        p_an.setdefault(a, {})[t["trial_id"]] = bt["p"]
        if rol in ROLURI_ECON:
            r["economic"] = _economic(t, d.index.to_numpy(np.int64), Vi, Ii, M, part, ctl_m, seed, marja)
        rez[t["trial_id"]] = (t, r, d_all, dev, sig, zile)
    # Holm pe analist, apoi verdictul
    rows, noi_sig, sumar = [], [], {"incercari": 0, "verdicte": {}}
    for a, pv in p_an.items():
        adj = holm(pv, n_inc.get(a, len(pv)))
        for tid, pa in adj.items():
            rez[tid][1]["rol_martor"]["p_holm"] = _f(pa, 4)
    for tid, (t, r, d_all, dev, sig, zile) in rez.items():
        r["conditii"] = _conditii(r, alfa)
        gata = len(dev) >= REGULI_2["zile_dezvoltare"]
        trece = gata and all(r["conditii"].values())
        if not gata:
            verdict = f"in_examinare ({len(dev)}/{REGULI_2['zile_dezvoltare']} zile)"
        elif not trece:
            verdict = "nu_trece_dezvoltarea"
        else:
            verdict = "trece_dezvoltarea_asteapta_sigiliul"
        # (b) fereastra sigilată: consultată o singură dată, numai după ce dezvoltarea a trecut și fereastra s-a maturizat
        if tid in sigiliu_existent:
            r["sigiliu"] = sigiliu_existent[tid]
            verdict = sigiliu_existent[tid].get("verdict", verdict)
        elif trece and len(sig) >= REGULI_2["zile_sigilate"]:
            sf = (max(sig) + 1) * ZI
            if acum >= sf + REGULI_2["maturizare_sigiliu_h"] * H or (zile > max(sig)).any():
                s = _sigiliu(t, r, d_all, sig, Vi, M)
                noi_sig.append((tid, t["analyst_id"], t["model"], VERSIUNE, AMPRENTA, acum, int(min(sig)) * ZI, sf,
                                s["verdict"], json.dumps(s, ensure_ascii=False)))
                r["sigiliu"] = s
                verdict = s["verdict"]
        else:
            r["sigiliu"] = {"stare": "sigilat (necitit)"}
        r["verdict"] = verdict
        sumar["incercari"] += 1
        sumar["verdicte"][verdict.split(" (")[0]] = sumar["verdicte"].get(verdict.split(" (")[0], 0) + 1
        rows.append((tid, t["analyst_id"], t["model"], t["rol"], VERSIUNE, AMPRENTA, acum, acum, len(dev), verdict,
                     json.dumps(r, ensure_ascii=False)))
    sumar.update(_sumar([x[1] for x in rez.values()]))
    return rows, noi_sig, sumar


def _economic(t, bare: np.ndarray, Vi, Ii, M: _Martori, part, ctl_m: str, seed: int, marja: float) -> dict:
    """Candidatul față de martorii separați (selecție, direcție, intrare) și la costurile adverse, pe barele dezvoltării."""
    a, model, desk, rol = t["analyst_id"], t["model"], t["desk"], t["rol"]
    out = {}
    try:
        C = Vi.loc[(a, model)].reindex(bare)
        K = Vi.loc[(a, ctl_m)].reindex(bare)
    except KeyError:
        return {"lipsa": "fără idei în registru"}
    ok = C["complet"].fillna(False).astype(bool).to_numpy() & K["complet"].fillna(False).astype(bool).to_numpy()
    b = bare[ok]
    if len(b) == 0:
        return {"lipsa": "nicio bară completă"}
    C, K = C.loc[b], K.loc[b]
    w = _ponderi(b)
    zl = lambda v: _zilnic(b, v)
    cand = float(np.sum(w * C["v1"].to_numpy()))
    out["bare"] = int(len(b))
    out["candidat_pb"] = _f(cand)
    out["martor_rol_pb"] = _f(np.sum(w * K["v1"].to_numpy()))
    out["participare_pct"] = _f(100 * float((C["n"] > 0).mean()), 1)
    nL, nS = float(C["nL"].sum()), float(C["nS"].sum())
    out["LONG"] = {"idei": int(nL), "net_pb": _f(C["vL"].sum() / nL) if nL else None}
    out["SHORT"] = {"idei": int(nS), "net_pb": _f(C["vS"].sum() / nS) if nS else None}
    # intrarea: cash
    bc = bootstrap_zile(zl(C["v1"].to_numpy()), seed + 1, 0.0)
    out["cash"] = {"lim_jos": _f(bc["lim_jos"]), "p": _f(bc["p"], 4)}
    # martorii de selecție și direcție, cu traiectorii întregi
    sel = np.zeros(M.R)
    dire = np.zeros(M.R)
    n_sel = 0
    for i, ts in enumerate(b):
        kL, kS = int(C["nL"].iat[i]), int(C["nS"].iat[i])
        if kL + kS == 0:
            continue                                           # abținere: martorul stă și el în cash pe bara aceea
        v = M.selectie(desk, ts, kL, kS)
        if v is None:                                          # universul nu are destule instrumente etichetate
            sel += w[i] * C["v1"].iat[i]
        else:
            sel += w[i] * v
            n_sel += 1
        poz = Ii[2].get((a, model, int(ts)))
        if poz is None:
            continue
        nl, ns = Ii[0][poz], Ii[1][poz]
        bits = M.biti(desk, ts)[:, :len(nl)]
        dire += w[i] * (ns.mean() + bits @ (nl - ns) / len(nl))
    R, eps = M.R, 1e-9                                         # egalitatea numerică = nu-l bate (conservator)
    out["selectie"] = {"martor_pb": _f(sel.mean()), "bare_cu_alegere": n_sel, "aplicabil": n_sel > 0,
                       "percentila": _f(100.0 * np.mean(sel < cand - eps), 1) if n_sel else None,
                       "p": _f((1 + int(np.sum(sel >= cand - eps))) / (R + 1), 4) if n_sel else None}
    out["directie"] = {"martor_pb": _f(dire.mean()), "percentila": _f(100.0 * np.mean(dire < cand - eps), 1),
                       "p": _f((1 + int(np.sum(dire >= cand - eps))) / (R + 1), 4)}
    if rol in ROLURI_PROB:
        pv = part.reindex(pd.MultiIndex.from_arrays([[a] * len(b), [model] * len(b), b]))
        if pv.notna().all():
            bp = bootstrap_zile(zl(C["v1"].to_numpy() - pv.to_numpy(float)), seed + 2, 0.0)
            out["participare_mereu"] = {"martor_pb": _f(np.sum(w * pv.to_numpy(float))), "dif_lim_jos": _f(bp["lim_jos"]),
                                        "p": _f(bp["p"], 4)}
    # costurile adverse (spread + alunecare)
    for k in REGULI_2["costuri_adverse"]:
        c, m = C[f"v{k}"].to_numpy(), K[f"v{k}"].to_numpy()
        bd = bootstrap_zile(zl(c - m), seed + 3, marja if rol not in ROLURI_PROB else 0.0)
        b0 = bootstrap_zile(zl(c), seed + 4, 0.0)
        out[f"cost_{k}x"] = {"candidat_pb": _f(np.sum(w * c)), "martor_rol_pb": _f(np.sum(w * m)),
                             "dif_lim_jos": _f(bd["lim_jos"]), "cand_lim_jos": _f(b0["lim_jos"]), "p_dif": _f(bd["p"], 4),
                             "p_cash": _f(b0["p"], 4)}
    return out


def _conditii(r: dict, alfa: float) -> dict:
    """Toate condițiile dezvoltării (intersecție-uniune: fiecare la alfa, toate obligatorii)."""
    c = {"rol_holm": (r["rol_martor"].get("p_holm") or 1.0) <= alfa}
    e = r.get("economic")
    if e is not None:
        if "lipsa" in e:
            c["economic"] = False
            return c
        if e["selectie"]["aplicabil"]:                         # biroul cu un singur instrument nu are ce alege
            c["selectie"] = (e["selectie"]["p"] or 1.0) <= alfa
        c["directie"] = (e["directie"]["p"] or 1.0) <= alfa
        c["cash"] = (e["cash"]["p"] or 1.0) <= alfa
        k = REGULI_2["cost_obligatoriu"]
        ck = e.get(f"cost_{k}x") or {}
        c[f"cost_{k}x"] = (ck.get("p_dif") or 1.0) <= alfa and (ck.get("p_cash") or 1.0) <= alfa
        if r["rol"] in ROLURI_PROB:
            c["participare"] = ((e.get("participare_mereu") or {}).get("p") or 1.0) <= alfa
    return c


def _sigiliu(t, r: dict, d_all: pd.Series, sig: set, Vi, M: _Martori) -> dict:
    """Singura consultare a ferestrei sigilate: confirmă semnul pe date nefolosite la dezvoltare."""
    zi = d_all.index.to_numpy(np.int64) // ZI
    d = d_all[np.isin(zi, list(sig))]
    s = {"versiune": VERSIUNE, "amprenta": AMPRENTA, "bare": int(len(d)), "zile": len(sig),
         "diferenta_rol": _f(_zilnic(d.index, d.to_numpy()).mean() if len(d) else float("nan"), 4)}
    ok = len(d) > 0 and (s["diferenta_rol"] or 0) > 0
    if t["rol"] in ROLURI_ECON:
        try:
            C = Vi.loc[(t["analyst_id"], t["model"])].reindex(d.index.to_numpy(np.int64))
            C = C[C["complet"].fillna(False).astype(bool)]
            b = C.index.to_numpy(np.int64)
            w = _ponderi(b)
            cand = float(np.sum(w * C["v1"].to_numpy()))
            sel = 0.0
            for i, ts in enumerate(b):
                kL, kS = int(C["nL"].iat[i]), int(C["nS"].iat[i])
                v = M.selectie(t["desk"], ts, kL, kS) if kL + kS else None
                sel += w[i] * (float(v.mean()) if v is not None else C["v1"].iat[i] if kL + kS else 0.0)
            s.update({"candidat_pb": _f(cand), "martor_selectie_pb": _f(sel)})
            ok = ok and cand > 0 and cand > sel
        except KeyError:
            ok = False
    s["verdict"] = "promovabil_examen2" if ok else "respins_la_sigiliu"
    return s


def _sumar(rs: list) -> dict:
    """Cifrele raportului: câte candidate trec fiecare martor (pe dezvoltarea de până acum), pe rol, LONG și SHORT."""
    ec = [r for r in rs if isinstance(r.get("economic"), dict) and "lipsa" not in r["economic"]]
    peste_rol = [r for r in rs if (r["rol_martor"].get("diferenta") or 0) > 0]
    eco_peste = [r for r in ec if (r["rol_martor"].get("diferenta") or 0) > 0]
    k = REGULI_2["cost_obligatoriu"]
    f = lambda xs, cond: sum(1 for r in xs if cond(r))
    out = {
        "amprenta": AMPRENTA,
        "peste_martorul_rolului": len(peste_rol),
        "peste_martorul_rolului_dintre_cele_cu_idei": len(eco_peste),
        "cu_idei": len(ec),
        "din_ele_cu_selectie_posibila": f(eco_peste, lambda r: r["economic"]["selectie"]["aplicabil"]),
        "din_ele_peste_selectia_aleatoare_p95": f(eco_peste, lambda r: (r["economic"]["selectie"]["percentila"] or 0) >= 95),
        "din_ele_peste_directia_aleatoare_p95": f(eco_peste, lambda r: (r["economic"]["directie"]["percentila"] or 0) >= 95),
        "din_ele_cu_net_pozitiv": f(eco_peste, lambda r: (r["economic"]["candidat_pb"] or 0) > 0),
        f"din_ele_peste_martor_la_{k}x": f(eco_peste, lambda r: ((r["economic"].get(f"cost_{k}x") or {}).get("candidat_pb") or 0)
                                         > ((r["economic"].get(f"cost_{k}x") or {}).get("martor_rol_pb") or 0)),
        "din_ele_peste_martor_la_2.0x": f(eco_peste, lambda r: ((r["economic"].get("cost_2.0x") or {}).get("candidat_pb") or 0)
                                         > ((r["economic"].get("cost_2.0x") or {}).get("martor_rol_pb") or 0)),
        "trec_toate_conditiile_pana_acum": f(rs, lambda r: all(r.get("conditii", {}).values())),
    }
    if ec:
        pc = np.array([r["economic"]["selectie"]["percentila"] for r in ec if r["economic"]["selectie"]["aplicabil"]], float)
        out["percentila_selectie_mediana"] = _f(np.median(pc), 1) if len(pc) else None
        pdz = np.array([r["economic"]["directie"]["percentila"] or 0 for r in ec], float)
        out["percentila_directie_mediana"] = _f(np.median(pdz), 1)
        for lat in ("LONG", "SHORT"):
            n = sum(r["economic"][lat]["idei"] for r in ec)
            s = sum((r["economic"][lat]["net_pb"] or 0) * r["economic"][lat]["idei"] for r in ec)
            out[lat] = {"idei": int(n), "net_pb": _f(s / n) if n else None}
    top = sorted(ec, key=lambda r: -(r["economic"]["selectie"]["percentila"] or 0))[:5]
    out["top5_selectie"] = [{"analist": r["analyst_id"], "model": r["model"], "candidat_pb": r["economic"]["candidat_pb"],
                             "martor_selectie_pb": r["economic"]["selectie"]["martor_pb"],
                             "percentila": r["economic"]["selectie"]["percentila"],
                             "zile": r["fereastra"]["zile_dezvoltare"]} for r in top]
    return out


# ------------------------------------------------------------------------------------------------ pasul și raportul
_CACHE = {"semnatura": None, "sumar": None}


def pas(src, acum: int, forta: bool = False) -> dict:
    """O dată pe bară (din laborator): recalculează examenul numai când scorurile academiei s-au schimbat."""
    try:
        sg = (str(getattr(src, "path", id(src))),
              *_df(src, "SELECT COUNT(*) AS n, MAX(actualizat_la) AS t FROM acad_scor WHERE h = 6").iloc[0].tolist())
    except Exception:                                          # noqa: BLE001 — academia încă n-a creat registrul
        return {"stare": "academia nu are încă registrul de scoruri"}
    if not forta and _CACHE["semnatura"] == sg and _CACHE["sumar"] is not None:
        return _CACHE["sumar"]
    asigura(src)
    ex = {r["trial_id"]: json.loads(r["rezultat"]) for _, r in
          _df(src, "SELECT trial_id, rezultat FROM lab_examen2_sigiliu").iterrows()}
    rows, noi, sumar = examineaza(src, acum, ex)
    if noi:
        _many(src, "INSERT OR IGNORE INTO lab_examen2_sigiliu VALUES (?,?,?,?,?,?,?,?,?,?)", noi)
    if rows:
        _many(src, "INSERT OR REPLACE INTO lab_examen2 VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
    sumar = {"versiune": VERSIUNE, "calculat_la": int(acum), "sigilii_consultate": len(ex) + len(noi), **sumar}
    _CACHE.update(semnatura=sg, sumar=sumar)
    return sumar
