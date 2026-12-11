"""[AI] N4 — experimentul C01 din Mandatul 03 §2.2: regula simplă, coordonatorul învățat și câte o ablație pe rol, pe EXACT
aceleași oportunități, același risc și aceleași costuri.

Oportunitatea = (bara T, biroul b) pentru care ambele versiuni ale coordonatorului au o decizie maturizată (`acad_decizii`,
`complete`, T + (h + 1) h ≤ acum) și universul biroului la T are etichete (`acad_coord_x` ⋈ `lab_scenarii`, h = 6, net pe mijloc
după cost și funding). Toate variantele primesc aceeași listă, aceeași mărime pe poziție (`MARIME` = 0,10 din capitalul biroului,
fără înjumătățirea la stres, ca riscul să fie același) și aceleași etichete nete.

Variantele (configurația e înghețată în `CONFIG`, cu amprenta ei; o schimbare = versiune nouă):
  regula                 coord-ctl-1 refăcut din intrările scrise la decizie (voturile pe rol din `surse`, R04/R05/R08/R09/R10
                         din `acad_coord_x`); potrivirea cu decizia stocată se raportează;
  regula_fara_<rol>      aceeași regulă fără un rol (10 ablații); regula_dublu_R01 = R01 numărat de două ori;
  regula_grupat(…)       voturile rolurilor redundante (Spearman > 0,80 pe istoricul de antrenare) se mediază în grup:
                         un rol duplicat cu aceeași informație NU își mai dublează influența (dublu − grupat = 0 decizii);
  coordonator            coord-g1 refăcut walk-forward (aceeași țintă netă, aceeași reantrenare la 6 bare, aceleași praguri);
  coordonator_fara_<rol> trăsătura rolului scoasă și modelul reantrenat (ablație învățată, nu doar decizională);
  coordonator_familie    coeficienții comuni + o ajustare pe familie (crypto / acțiuni / mărfuri / indici) regularizată spre
                         modelul comun; sub `MIN_FAM` rânduri sau `MIN_FAM_BARE` bare ajustarea e 0 (ponderile rămân neschimbate);
  coordonator_dublu_R01 / coordonator_grupat(_dublu_R01)   proba duplicării pe modelul învățat.

Efectele, pe fiecare decizie (identitate exactă, în pb pe poziție):
  net = alegerea activului + direcția + piața la întâmplare
    activul   = net(s, d) − media universului pe aceeași direcție d
    direcția  = media universului pe d − media universului pe ambele direcții
    piața     = media universului pe ambele direcții (costul de a fi în piață la întâmplare)
  CASH       = (2 − poziții) × (−piața): ce a câștigat abținerea față de participarea la întâmplare pe ambele sensuri.
Comparațiile sunt pereche: diferența pe bară (Σ pe birouri), apoi media pe zile cu intervalul 95% (t pe mediile zilnice),
numărul de poziții și de decizii discordante. Rezultatul se scrie numai în `acad_experimente` (rândul `ID`); nu atinge deciziile,
contul, academia sau influența nimănui. Fără viitor: modelele se antrenează doar pe etichete maturizate înainte de reantrenare."""
from __future__ import annotations

import hashlib
import json
import math

import numpy as np
import pandas as pd

from .academy import ROLURI
from .coordinator import REGULI_CTL, SELECTIE, decide_ctl

H = 3_600_000
ZI = 24 * H
HC = 6
ID = "C01-regula-coordonator-ablatii"
VERSIUNE = "c01-1"
CONFIG = {"versiune": VERSIUNE, "h": HC, "marime": 0.10, "reantrenare_bare": 6, "min_randuri": 300, "min_bare": 12,
          "ridge_comun": 0.1, "ridge_familie": 1.0, "min_fam": 200, "min_fam_bare": 12, "prag_spearman": 0.80,
          "clip_pb": 500.0, "zile_verdict": 14, "duplicat": "R01", "regula": REGULI_CTL["versiune"]}
AMPRENTA = hashlib.sha256(json.dumps(CONFIG, sort_keys=True).encode()).hexdigest()[:12]
MARIME = CONFIG["marime"]
FAMILIE = {"C": "crypto", "E": "actiuni", "R": "marfuri", "I": "indici", "S": "special"}
IPOTEZA = ("Pe aceleași oportunități, coordonatorul învățat bate regula simplă; fiecare rol are contribuție ≥ 0 la decizie; "
           "ajustările pe familie regularizate spre comun ajută; un rol duplicat nu-și dublează influența")


def familie(desk: str) -> str:
    return FAMILIE.get(str(desk)[:1], "special")


# ── voturi și grupuri de roluri redundante ─────────────────────────────────────────────────────────────────────────────
def grupuri_roluri(V: pd.DataFrame, roluri, prag: float = CONFIG["prag_spearman"], doar_identice: bool = False) -> list[list[str]]:
    """V: un rând pe (ts, desk, symbol), o coloană pe rol (votul −1/0/+1). Rolurile cu corelația Spearman > prag pe istoric
    formează un grup (închidere tranzitivă); rolurile cu voturi identice (nenule) sunt mereu în același grup. Fără istoric
    (`doar_identice`, de ex. bara curentă) contează numai identitatea. Un rol fără variație rămâne singur."""
    roluri = [r for r in roluri if r in V.columns]
    par = {r: r for r in roluri}

    def rad(r):
        while par[r] != r:
            par[r] = par[par[r]]
            r = par[r]
        return r
    if len(V) >= 1:
        cols = {r: V[r].to_numpy(float) for r in roluri}
        for i, a in enumerate(roluri):
            for b in roluri[i + 1:]:
                if np.any(cols[a] != 0) and np.array_equal(cols[a], cols[b]):
                    par[rad(a)] = rad(b)
    if not doar_identice and len(V) >= 3 and len(roluri) > 1:
        C = V[roluri].astype(float).rank().corr()
        for i, a in enumerate(roluri):
            for b in roluri[i + 1:]:
                c = C.loc[a, b]
                if c == c and c > prag:
                    par[rad(a)] = rad(b)
    g = {}
    for r in roluri:
        g.setdefault(rad(r), []).append(r)
    return sorted(sorted(x) for x in g.values())


def total_voturi(voturi: dict, fara=None, dublu=None, grupuri=None) -> dict:
    """Totalul voturilor pe instrument. Cu `grupuri`: suma pe grupuri a mediei voturilor din grup (un duplicat al unui rol
    intră în grupul lui, deci media — și influența — rămâne aceeași)."""
    v = {r: d for r, d in voturi.items() if r != fara}
    if dublu and dublu in v:
        v[dublu + "#2"] = dict(v[dublu])
    if not grupuri:
        t = {}
        for d in v.values():
            for sy, se in d.items():
                t[sy] = t.get(sy, 0) + se
        return t
    grp = [list(g) for g in grupuri]
    for r in v:
        if r.endswith("#2") and r[:-2] in {x for g in grp for x in g}:
            next(g for g in grp if r[:-2] in g).append(r)
        elif not any(r in g for g in grp):
            grp.append([r])
    t = {}
    for g in grp:
        m = [r for r in g if r in v]
        if not m:
            continue
        for sy in {s for r in m for s in v[r]}:
            t[sy] = t.get(sy, 0.0) + sum(v[r].get(sy, 0) for r in m) / len(m)
    return t


# ── modelul învățat (coord-g1) cu ajustări pe familie ──────────────────────────────────────────────────────────────────
def _A(X: pd.DataFrame) -> np.ndarray:
    f = lambda c, d: pd.to_numeric(X[c], errors="coerce").fillna(d).to_numpy(float)
    return np.column_stack([np.ones(len(X)), f("voturi", 0), f("pl", 0.3) - 0.3, f("ps", 0.3) - 0.3, (f("cost", 30) - 30) / 30,
                            f("fund", 0) / 10, f("pstres", 0.33) - 0.33])


def _ridge(A, y, lam):
    k = A.shape[1]
    R = lam * np.eye(k)
    R[0, 0] = 0
    return np.linalg.solve(A.T @ A + R + 1e-9 * np.eye(k), A.T @ y)


def ajusteaza(A: np.ndarray, Y: np.ndarray, ts: np.ndarray, fam: np.ndarray | None, cfg: dict = CONFIG, stare: dict | None = None):
    """Netul așteptat pe sens (ca `coordinator._G1`, țintă netă): coeficienți comuni w și, cu `fam`, w_f = w + δ_f, δ_f prin
    ridge pe reziduuri cu penalizarea `ridge_familie` × n_f (trasă spre 0 = spre modelul comun). O familie cu mai puțin de
    `min_fam` rânduri sau `min_fam_bare` bare primește δ_f = 0: ponderile rămân neschimbate. Date insuficiente → None (CASH)."""
    if len(A) < cfg["min_randuri"] or len(np.unique(ts)) < cfg["min_bare"]:
        return None
    w, dl = {}, {}
    for sens, c in ((1, 0), (-1, 1)):
        y = np.clip(Y[:, c], -cfg["clip_pb"], cfg["clip_pb"])
        w[sens] = _ridge(A, y, cfg["ridge_comun"] * len(A))
        dl[sens] = {}
        if fam is None:
            continue
        for f in sorted(set(fam)):
            m = fam == f
            ok = int(m.sum()) >= cfg["min_fam"] and len(np.unique(ts[m])) >= cfg["min_fam_bare"]
            if stare is not None and sens == 1:
                stare.setdefault(f, [0, 0])[0 if ok else 1] += 1
            if ok:
                Af = A[m]
                dl[sens][f] = np.linalg.solve(Af.T @ Af + cfg["ridge_familie"] * len(Af) * np.eye(A.shape[1]), Af.T @ (y[m] - Af @ w[sens]))
    return w, dl


def decide(model, A: np.ndarray, simboluri, desk: str) -> list:
    """Pe fiecare sens, instrumentul cu netul așteptat cel mai mare; intră numai dacă e > 0 (altfel CASH pe acel sens)."""
    if model is None or len(A) == 0:
        return []
    w, dl = model
    f, poz = familie(desk), []
    for sens in (1, -1):
        e = A @ (w[sens] + dl[sens].get(f, 0.0))
        i = int(np.argmax(e))
        if e[i] > 0:
            poz.append({"symbol": simboluri[i], "sens": sens, "asteptat": float(e[i])})
    return poz


# ── descompunerea și comparațiile pereche ──────────────────────────────────────────────────────────────────────────────
def descompune(poz: list, univ: dict) -> dict:
    """univ: simbol → (net LONG, net SHORT) pe universul biroului la T. Pozițiile fără etichetă nu intră (nici în contor)."""
    nl = np.array([v[0] for v in univ.values()], float)
    ns = np.array([v[1] for v in univ.values()], float)
    piata = float((nl.mean() + ns.mean()) / 2) if len(nl) else 0.0
    r = {"net": 0.0, "activ": 0.0, "directie": 0.0, "piata": 0.0, "cash": 0.0, "pozitii": 0}
    for p in poz:
        e = univ.get(p["symbol"])
        if e is None:
            continue
        s = int(p["sens"])
        net = float(e[0] if s > 0 else e[1])
        med = float(nl.mean() if s > 0 else ns.mean())
        r["net"] += net
        r["activ"] += net - med
        r["directie"] += med - piata
        r["piata"] += piata
        r["pozitii"] += 1
    r["cash"] = (2 - r["pozitii"]) * (-piata)
    return r


def _t975(n: int) -> float:
    try:
        from scipy.stats import t as _t
        return float(_t.ppf(0.975, n - 1))
    except Exception:                                # noqa: BLE001
        return 1.96


def interval_zile(pe_bara: pd.Series) -> dict:
    """pe_bara: diferența pe bară (index ts). Media pe zile UTC a sumelor pe bară, intervalul 95% (t pe zile)."""
    if pe_bara.empty:
        return {"medie_zi": None, "jos": None, "sus": None, "zile": 0, "bare": 0, "t": None, "medie_bara": None, "total": 0.0}
    z = pe_bara.groupby(pe_bara.index.to_numpy() // ZI).sum()
    n, m = len(z), float(z.mean())
    out = {"medie_zi": round(m, 2), "jos": None, "sus": None, "zile": n, "bare": int(len(pe_bara)), "t": None,
           "medie_bara": round(float(pe_bara.mean()), 3), "total": round(float(pe_bara.sum()), 2)}
    if n >= 2:
        se = float(z.std(ddof=1)) / math.sqrt(n)
        h = _t975(n) * se
        out.update({"jos": round(m - h, 2), "sus": round(m + h, 2), "t": round(m / se, 2) if se > 0 else None})
    return out


def pereche(A: dict, B: dict, univ: dict, chei: list) -> dict:
    """A, B: (ts, desk) → poziții. Diferența A − B la mărimea comună, pe bară și pe zi, plus discordanțele."""
    dif, disc_p, disc_d = {}, 0, 0
    for k in chei:
        pa = {(p["symbol"], int(p["sens"])) for p in A.get(k, []) if p["symbol"] in univ[k]}
        pb = {(p["symbol"], int(p["sens"])) for p in B.get(k, []) if p["symbol"] in univ[k]}
        if pa != pb:
            disc_d += 1
            disc_p += len(pa ^ pb)
        va = sum(univ[k][s][0 if d > 0 else 1] for s, d in pa)
        vb = sum(univ[k][s][0 if d > 0 else 1] for s, d in pb)
        dif[k[0]] = dif.get(k[0], 0.0) + MARIME * (va - vb)
    s = pd.Series(dif, dtype=float).sort_index()
    return {**interval_zile(s), "pozitii_discordante": disc_p, "decizii_discordante": disc_d}


def _sumar(P: dict, univ: dict, chei: list) -> dict:
    tot = {"net": 0.0, "activ": 0.0, "directie": 0.0, "piata": 0.0, "cash": 0.0, "pozitii": 0}
    L = S = 0
    for k in chei:
        d = descompune(P.get(k, []), univ[k])
        for c in tot:
            tot[c] += d[c]
        L += sum(1 for p in P.get(k, []) if int(p["sens"]) > 0 and p["symbol"] in univ[k])
        S += sum(1 for p in P.get(k, []) if int(p["sens"]) < 0 and p["symbol"] in univ[k])
    n = max(1, tot["pozitii"])
    return {"pozitii": tot["pozitii"], "long": L, "short": S, "oportunitati": len(chei),
            "net_pb_capital": round(MARIME * tot["net"], 1),
            "pe_pozitie": {c: round(tot[c] / n, 1) for c in ("net", "activ", "directie", "piata")},
            "efecte_pb_capital": {"alegerea_activului": round(MARIME * tot["activ"], 1), "directia": round(MARIME * tot["directie"], 1),
                                  "piata_la_intamplare": round(MARIME * tot["piata"], 1), "cash_fata_de_participare": round(MARIME * tot["cash"], 1)}}


# ── încărcarea registrului și variantele ───────────────────────────────────────────────────────────────────────────────
def _date(con, acum: int):
    D = pd.read_sql("SELECT ts, desk, model, pozitii, surse, provenienta FROM acad_decizii WHERE stare = 'complete' AND desk != '-' AND h = ? "
                    "AND ts + ? <= ?", con, params=(HC, (HC + 1) * H, int(acum)))
    if D.empty:
        return None
    t0, t1 = int(D["ts"].min()), int(D["ts"].max())
    L = pd.read_sql("SELECT ts, symbol, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = ? AND ts + ? <= ? AND net_long_pb IS NOT NULL",
                    con, params=(HC, HC * H, int(acum)))
    X = pd.read_sql("SELECT ts, desk, symbol, voturi, pl, ps, cost, fund, pstres FROM acad_coord_x WHERE ts <= ?", con, params=(t1,))
    return D, L, X, t0, t1


def _voturi_lung(Ds: pd.DataFrame, X: pd.DataFrame) -> pd.DataFrame:
    """Un rând pe (ts, desk, symbol) din universul `acad_coord_x`, o coloană pe rolul de selecție (vot −1/0/+1, din `surse`)."""
    V = X[["ts", "desk", "symbol"]].copy()
    for r in SELECTIE:
        V[r] = 0.0
    idx = {(int(t), d, s): i for i, (t, d, s) in enumerate(zip(V["ts"], V["desk"], V["symbol"]))}
    M = V[list(SELECTIE)].to_numpy(float)
    for t, d, sj in zip(Ds["ts"], Ds["desk"], Ds["surse"]):
        try:
            vot = (json.loads(sj or "{}") or {}).get("voturi") or {}
        except Exception:                            # noqa: BLE001
            vot = {}
        for j, r in enumerate(SELECTIE):
            for sy, se in (vot.get(r) or {}).items():
                i = idx.get((int(t), d, sy))
                if i is not None:
                    M[i, j] = float(se)
    V[list(SELECTIE)] = M
    return V


def calculeaza(con, acum: int) -> dict:
    """Calculul complet al C01 (funcție pură pe registru; nu scrie nimic)."""
    rez = {"versiune": VERSIUNE, "amprenta_config": AMPRENTA, "config": CONFIG, "acum": int(acum), "n_decizii": 0}
    dd = _date(con, acum)
    if dd is None:
        return rez
    D, L, X, t0, t1 = dd
    rez["n_decizii"] = int(len(D))
    lab = {(int(t), s): (float(a), float(b)) for t, s, a, b in L.itertuples(index=False)}
    X = X.copy()
    X["ts"] = X["ts"].astype("int64")
    Dc, Dg = D[D["model"] == "coord-ctl-1"], D[D["model"] == "coord-g1"]
    k_ctl = {(int(t), d) for t, d in zip(Dc["ts"], Dc["desk"])}
    k_g1 = {(int(t), d) for t, d in zip(Dg["ts"], Dg["desk"])}
    univ = {}
    for (t, d), g in X[(X["ts"] >= t0) & (X["ts"] <= t1)].groupby(["ts", "desk"]):
        u = {s: lab[(int(t), s)] for s in g["symbol"] if (int(t), s) in lab}
        if u and (int(t), d) in k_ctl and (int(t), d) in k_g1:
            univ[(int(t), d)] = u
    chei = sorted(univ)
    rez["oportunitati"] = len(chei)
    if not chei:
        return rez
    prov = {(int(t), d): p for t, d, p in zip(Dc["ts"], Dc["desk"], Dc["provenienta"])}
    stoc = {m: {(int(t), d): json.loads(pj or "[]") for t, d, pj in zip(Dm["ts"], Dm["desk"], Dm["pozitii"])} for m, Dm in (("ctl", Dc), ("g1", Dg))}
    V = _voturi_lung(Dc, X)
    vot_dec = {(int(t), d): ((json.loads(sj or "{}") or {}).get("voturi") or {}) for t, d, sj in zip(Dc["ts"], Dc["desk"], Dc["surse"])}
    Xi = {k: g for k, g in X.groupby(["ts", "desk"])}

    # grupurile de roluri redundante, din istoricul de dinaintea fiecărei reantrenări (cauzal); cu duplicatul inclus
    def _grupuri(T0, cu_dublu=False):
        Vh = V[V["ts"] <= T0 - (HC + 1) * H]
        if cu_dublu:
            Vh = Vh.assign(**{CONFIG["duplicat"] + "#2": Vh[CONFIG["duplicat"]]})
            return grupuri_roluri(Vh, list(SELECTIE) + [CONFIG["duplicat"] + "#2"])
        return grupuri_roluri(Vh, list(SELECTIE))

    # ── regula simplă și variantele ei ──
    var = {"regula": {}, "regula_dublu_" + CONFIG["duplicat"]: {}, "regula_grupat": {}, "regula_grupat_dublu_" + CONFIG["duplicat"]: {}}
    for r in ROLURI:
        var["regula_fara_" + r] = {}
    potrivire_ctl = 0
    grp_cache = {}
    for k in chei:
        g = Xi.get(k)
        I = {"voturi": vot_dec.get(k, {}), "pl": {}, "ps": {}, "cost": {}, "fund": {}, "pstres": None}
        if g is not None:
            for c in ("pl", "ps", "cost", "fund"):
                I[c] = {s: float(v) for s, v in zip(g["symbol"], pd.to_numeric(g[c], errors="coerce")) if v == v}
            ps_ = pd.to_numeric(g["pstres"], errors="coerce").dropna()
            I["pstres"] = float(ps_.iloc[0]) if len(ps_) else None
        T0 = (k[0] // (CONFIG["reantrenare_bare"] * H)) * CONFIG["reantrenare_bare"] * H
        if T0 not in grp_cache:
            grp_cache[T0] = (_grupuri(T0), _grupuri(T0, True), int((V["ts"] <= T0 - (HC + 1) * H).sum()))
        gr, grd, n_ist = grp_cache[T0]
        if n_ist < 3:                                # fără istoric: numai voturile identice pe bara curentă
            Vb = V[(V["ts"] == k[0]) & (V["desk"] == k[1])]
            gr = grupuri_roluri(Vb, list(SELECTIE), doar_identice=True)
            grd = grupuri_roluri(Vb.assign(**{CONFIG["duplicat"] + "#2": Vb[CONFIG["duplicat"]]}),
                                 list(SELECTIE) + [CONFIG["duplicat"] + "#2"], doar_identice=True)

        def _ctl(fara=None, dublu=None, grupuri=None):
            I2 = dict(I)
            I2["voturi"] = {"tot": total_voturi(I["voturi"], fara=fara, dublu=dublu, grupuri=grupuri)}
            return decide_ctl(I2, fara=fara)[0]
        base = _ctl()
        var["regula"][k] = base
        potrivire_ctl += sorted((p["symbol"], p["sens"]) for p in base) == sorted((p["symbol"], p["sens"]) for p in stoc["ctl"].get(k, []))
        var["regula_dublu_" + CONFIG["duplicat"]][k] = _ctl(dublu=CONFIG["duplicat"])
        var["regula_grupat"][k] = _ctl(grupuri=gr)
        var["regula_grupat_dublu_" + CONFIG["duplicat"]][k] = _ctl(dublu=CONFIG["duplicat"], grupuri=grd)
        for r in ROLURI:
            var["regula_fara_" + r][k] = _ctl(fara=r)

    # ── coordonatorul învățat, walk-forward, și variantele lui (vectorizat: o matrice pe tot universul, felii pe oportunitate) ──
    XA = X.sort_values(["ts", "desk", "symbol"], kind="mergesort").reset_index(drop=True)
    VA = XA[["ts", "desk", "symbol"]].merge(V, on=["ts", "desk", "symbol"], how="left")
    M = VA[list(SELECTIE)].fillna(0.0).to_numpy(float)
    ny = np.array([lab.get((int(t), s), (np.nan, np.nan)) for t, s in zip(XA["ts"], XA["symbol"])], float).reshape(-1, 2)
    are = ~np.isnan(ny[:, 0])
    A0 = _A(XA)
    tsA = XA["ts"].to_numpy(np.int64)
    famA = XA["desk"].map(familie).to_numpy()
    felii = {}
    for i, (t, d) in enumerate(zip(tsA, XA["desk"])):
        a = felii.get((int(t), d))
        felii[(int(t), d)] = (i, i + 1) if a is None else (a[0], i + 1)
    symA = XA["symbol"].to_numpy()
    specs = {"coordonator": {}, "coordonator_familie": {"familie": True}, "coordonator_dublu_" + CONFIG["duplicat"]: {"dublu": True},
             "coordonator_grupat": {"grupat": True}, "coordonator_grupat_dublu_" + CONFIG["duplicat"]: {"grupat": True, "dublu": True}}
    for r in ROLURI:
        specs["coordonator_fara_" + r] = {"fara": r}
    COLI = {"R09": 2, "R10": 3, "R04": 4, "R05": 5, "R08": 6}
    jd = list(SELECTIE).index(CONFIG["duplicat"])

    def _voturi_spec(sp: dict, grupuri) -> np.ndarray:
        if not (sp.get("fara") in SELECTIE or sp.get("dublu") or sp.get("grupat")):
            return A0[:, 1]
        cols = {r: M[:, j] for j, r in enumerate(SELECTIE) if r != sp.get("fara")}
        if sp.get("dublu"):
            cols[CONFIG["duplicat"] + "#2"] = M[:, jd]
        if not sp.get("grupat"):
            return np.sum(list(cols.values()), axis=0)
        tot, rest = np.zeros(len(M)), set(cols)
        for g in grupuri or []:
            m = [r for r in g if r in cols]
            if m:
                tot += np.sum([cols[r] for r in m], axis=0) / len(m)
                rest -= set(m)
        for r in rest:
            tot += cols[r]
        return tot

    pot_g1, refit = 0, 0
    fam_stare = {}
    pe_t0 = {}
    for k in chei:
        pe_t0.setdefault((k[0] // (CONFIG["reantrenare_bare"] * H)) * CONFIG["reantrenare_bare"] * H, []).append(k)
    for nume, sp in specs.items():
        out = var.setdefault(nume, {})
        A_fix = None
        for T0, ks in sorted(pe_t0.items()):
            if sp.get("grupat"):
                gr = grp_cache.get(T0, (None, None, 0))[1 if sp.get("dublu") else 0]
                A = A0.copy(); A[:, 1] = _voturi_spec(sp, gr)
            else:
                if A_fix is None:
                    A_fix = A0.copy(); A_fix[:, 1] = _voturi_spec(sp, None)
                    if sp.get("fara") in COLI:
                        A_fix[:, COLI[sp["fara"]]] = 0.0
                A = A_fix
            tr = are & (tsA <= T0 - (HC + 1) * H)
            mdl = ajusteaza(A[tr], ny[tr], tsA[tr], famA[tr] if sp.get("familie") else None, CONFIG, fam_stare)
            refit += 1
            for k in ks:
                a, b = felii.get(k, (0, 0))
                poz = decide(mdl, A[a:b], symA[a:b], k[1])
                out[k] = poz
                if nume == "coordonator":
                    pot_g1 += sorted((p["symbol"], p["sens"]) for p in poz) == sorted((p["symbol"], p["sens"]) for p in stoc["g1"].get(k, []))
    var["regula_stocata"] = stoc["ctl"]
    var["coordonator_stocat"] = stoc["g1"]

    zile = len({t // ZI for t, _ in chei})
    rez.update({"de_la": int(chei[0][0]), "pana_la": int(chei[-1][0]), "bare": len({t for t, _ in chei}), "zile": zile,
                "birouri": len({d for _, d in chei}), "reantrenari": refit,
                "reproducere": {"regula_potrivire": round(potrivire_ctl / len(chei), 4), "coordonator_potrivire": round(pot_g1 / len(chei), 4)},
                "familii": {f: {"reantrenari_cu_ajustare": a, "reantrenari_fara_date": b} for f, (a, b) in sorted(fam_stare.items())},
                "grupuri_ultima_reantrenare": grp_cache[max(grp_cache)][0] if grp_cache else [],
                "provenienta": {p: sum(1 for k in chei if prov.get(k) == p) for p in sorted({prov.get(k) for k in chei}, key=str)}})

    def _bloc(sub: list) -> dict:
        out = {"variante": {n: _sumar(P, univ, sub) for n, P in var.items()}}
        R, G = var["regula"], var["coordonator"]
        pp = {"coordonator_minus_regula": pereche(G, R, univ, sub),
              "coordonator_stocat_minus_regula_stocata": pereche(var["coordonator_stocat"], var["regula_stocata"], univ, sub),
              "regula_minus_cash": pereche(R, {}, univ, sub), "coordonator_minus_cash": pereche(G, {}, univ, sub),
              "coordonator_familie_minus_coordonator": pereche(var["coordonator_familie"], G, univ, sub),
              "regula_dublu_minus_regula": pereche(var["regula_dublu_" + CONFIG["duplicat"]], R, univ, sub),
              "regula_grupat_dublu_minus_regula_grupat": pereche(var["regula_grupat_dublu_" + CONFIG["duplicat"]], var["regula_grupat"], univ, sub),
              "coordonator_dublu_minus_coordonator": pereche(var["coordonator_dublu_" + CONFIG["duplicat"]], G, univ, sub),
              "coordonator_grupat_dublu_minus_coordonator_grupat": pereche(var["coordonator_grupat_dublu_" + CONFIG["duplicat"]], var["coordonator_grupat"], univ, sub)}
        for r in ROLURI:   # contribuția rolului = echipa completă − echipa fără el
            pp["regula_minus_fara_" + r] = pereche(R, var["regula_fara_" + r], univ, sub)
            pp["coordonator_minus_fara_" + r] = pereche(G, var["coordonator_fara_" + r], univ, sub)
        out["perechi"] = pp
        return out
    rez["toate"] = _bloc(chei)
    rez["C01"] = _bloc([k for k in chei if k[1] == "C01"])
    pro = [k for k in chei if prov.get(k) != "replay"]
    rez["prospectiv"] = _bloc(pro) if pro else {"oportunitati": 0, "nota": "nicio decizie prospectivă maturizată încă; reluarea nu intră în examenul final"}
    pc = rez["toate"]["perechi"]["coordonator_minus_regula"]
    if zile >= CONFIG["zile_verdict"] and pc["jos"] is not None and pc["jos"] > 0:
        rez["verdict"] = "coordonatorul_bate_regula"
    elif zile >= CONFIG["zile_verdict"] and pc["sus"] is not None and pc["sus"] < 0:
        rez["verdict"] = "regula_bate_coordonatorul"
    else:
        rez["verdict"] = f"insuficient: {zile} din {CONFIG['zile_verdict']} zile; ponderile rămân neschimbate"
    return rez


def pas(con, acum: int) -> dict | None:
    """Recalculează C01 când s-au maturizat decizii noi; scrie numai rândul `ID` din `acad_experimente`."""
    for t in ("acad_experimente", "acad_decizii", "acad_coord_x", "lab_scenarii"):
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone():
            return None
    con.execute("INSERT OR IGNORE INTO acad_experimente VALUES (?,?,?,?,?,?,?,NULL)",
                (ID, IPOTEZA, "coordonatorul (regulă / învățat), fiecare rol scos pe rând, ajustarea pe familie, rolul duplicat",
                 "aceleași oportunități (bară × birou), aceeași mărime 0,10, aceleași etichete nete; cash; pereche pe bară și pe zi",
                 f"verdict după ≥ {CONFIG['zile_verdict']} zile prospective: intervalul 95% pe zile al diferenței coordonator − regulă; "
                 "un rol cu contribuție ≤ 0 rămâne cu influență zero", int(acum), "in_desfasurare"))
    n = con.execute("SELECT COUNT(*) FROM acad_decizii WHERE stare = 'complete' AND desk != '-' AND h = ? AND ts + ? <= ?",
                    (HC, (HC + 1) * H, int(acum))).fetchone()[0]
    vechi = con.execute("SELECT rezultat FROM acad_experimente WHERE id = ?", (ID,)).fetchone()
    try:
        v = json.loads(vechi[0]) if vechi and vechi[0] else {}
    except Exception:                                # noqa: BLE001
        v = {}
    if v.get("versiune") == VERSIUNE and v.get("n_decizii") == n:
        return v
    rez = calculeaza(con, acum)
    con.execute("UPDATE acad_experimente SET rezultat = ? WHERE id = ?", (json.dumps(rez, ensure_ascii=False, default=str), ID))
    con.commit()
    return rez
