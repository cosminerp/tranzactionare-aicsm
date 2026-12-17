"""[M26 §2–§4] Modelele prognozei 60 → 60 și evaluatorul imuabil.

Trăsăturile (numai date disponibile la emitere: barele de minut închise din ultima oră; contextul lung marcat „ctx_”):
  r60, r15, r5           mișcarea mijlocului în ultimele 60/15/5 minute (pb)
  rv60                   volatilitatea realizată din randamentele de minut ale ultimei ore (pb)
  compresie              rv60 / ctx_sigma (amplitudinea orei față de ultimele 24 h)
  spread_pb, spread_rel  spreadul ultimelor 5 minute (pb) și raportul față de mediana pe 24 h
  activ                  fracțiunea secundelor din ultima oră cu o cotație nouă (participarea instrumentului)
  vol_rel                volumul tranzacțiilor REALE din ultima oră / media orară pe 24 h (0 dacă nu există flux de tranzacții)
  piata_r60, dispersie   mediana și dispersia r60 pe CELELALTE piețe (fără activul propriu)
  btc_r60, rel_btc       mișcarea BTC și mișcarea relativă la BTC
  lider_r15_lag          mișcarea BTC între −30 și −15 minute (E26-M18: întârzierea liderului; numai în copii)
  stiri_n, stiri_ton     povești noi credibile din ultima oră (E26-M40, ramura cu text; numai în copii)
  carte                  dezechilibrul cărții de ordine (E26-M22; numai unde e abonată; altfel lipsă)
  ctx_sigma              volatilitatea orară din ultimele 24 h (pb)
  anomalii_1h            alertele la secundă din ultima oră

Ieșiri (E26-M01/M02/M03/M09): P(salt) logistică; P(sus | salt) logistică pe salturile mature; P(sus mare) = P(salt)·P(sus|salt),
P(jos mare) = P(salt)·(1−P(sus|salt)), P(rest) = 1 − P(salt); probabilitatea de creștere simplă; cuantilele 10/50/90 ale mișcării
(regresie cuantilă, încrucișările corectate prin sortare); netul estimat pe sens = ±q50 − costul; incertitudinea = (q90 − q10)/2.

Evaluatorul (`scoruri`, `COST_PB_LATURA`, `PRAG_K`) este IMUABIL pentru candidați: configurația unui candidat nu poate atinge
costurile, pragul etichetei oficiale, permisiunile sau istoricul (`valideaza_config`). SHA-ul sursei evaluatorului se
înregistrează la fiecare generație.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import math

import numpy as np

TRASATURI = ("r60", "r15", "r5", "rv60", "compresie", "spread_pb", "spread_rel", "activ", "vol_rel", "piata_r60", "dispersie",
             "btc_r60", "rel_btc", "lider_r15_lag", "stiri_n", "stiri_ton", "carte", "ctx_sigma", "anomalii_1h")
IDX = {n: i for i, n in enumerate(TRASATURI)}
BAZA = ("r60", "r15", "r5", "rv60", "compresie", "spread_pb", "spread_rel", "activ", "vol_rel", "piata_r60", "dispersie",
        "btc_r60", "rel_btc", "ctx_sigma", "anomalii_1h")
OPTIONALE = ("lider_r15_lag", "stiri_n", "stiri_ton", "carte")
IESIRI = ("p_sus_mare", "p_jos_mare", "p_rest", "p_crestere", "q10", "q50", "q90", "net_long", "net_short", "incertitudine", "p_salt", "p_sus_dat_salt")
IE = {n: i for i, n in enumerate(IESIRI)}

# ---- evaluatorul imuabil ---------------------------------------------------------------------------------------------
COST_PB_LATURA = 8.0          # 5 pb comision + 3 pb alunecare pe latură (aceeași convenție ca registrul M21)
PRAG_K = 1.5                  # eticheta OFICIALĂ: |mișcare| ≥ max(50 pb, 1,5 × volatilitatea orară din ultimele 24 h)
PRAG_MIN_PB = 50.0
MUTABILE = {"l2", "lr", "fereastra_zile", "trasaturi", "segment", "lider", "text", "carte", "memorie", "motive"}
OPERATORI = (">", "<")
INTERZISE = {"cost", "cost_pb", "prag", "prag_k", "risc", "levier", "mod", "evaluator", "istoric", "permisiuni", "plafon"}


def prag_pb(ctx_sigma):
    return np.maximum(PRAG_MIN_PB, PRAG_K * np.nan_to_num(ctx_sigma, nan=PRAG_MIN_PB / PRAG_K))


def cost_pb(spread_pb):
    return 2 * COST_PB_LATURA + np.nan_to_num(spread_pb, nan=10.0)


def eticheta(miscare_pb, prag):
    """2 = sus mare, 0 = jos mare, 1 = rest (eticheta oficială, cu pragul înghețat la emitere)."""
    m = np.asarray(miscare_pb, float)
    return np.where(m >= prag, 2, np.where(m <= -prag, 0, 1))


def scoruri(out, cls, miscare):
    """Brier pe trei clase, pierderea logaritmică pe trei clase, Brier pe creșterea simplă (numai rândurile valide)."""
    P = np.c_[out[:, IE["p_jos_mare"]], out[:, IE["p_rest"]], out[:, IE["p_sus_mare"]]]
    Y = np.eye(3)[cls]
    brier = ((P - Y) ** 2).sum(1)
    ll = -np.log(np.clip(P[np.arange(len(cls)), cls], 1e-6, 1))
    up = (np.asarray(miscare) > 0).astype(float)
    bu = (out[:, IE["p_crestere"]] - up) ** 2
    return brier, ll, bu


def sha_evaluator() -> str:
    src = "".join(inspect.getsource(f) for f in (prag_pb, cost_pb, eticheta, scoruri)) + json.dumps(
        [COST_PB_LATURA, PRAG_K, PRAG_MIN_PB])
    return hashlib.sha256(src.encode()).hexdigest()[:16]


def valideaza_config(cfg: dict) -> list:
    """Lista încălcărilor: chei interzise, trăsături necunoscute, valori în afara limitelor de calcul."""
    err = [f"cheie interzisă: {k}" for k in cfg if k in INTERZISE]
    for k in cfg.get("schimbat", {}) or {}:
        if k not in MUTABILE:
            err.append(f"mutație nepermisă: {k}")
    for t in cfg.get("trasaturi", []):
        if t not in IDX:
            err.append(f"trăsătură necunoscută: {t}")
    for mo in cfg.get("motive") or []:
        if not (isinstance(mo, dict) and mo.get("id") and 1 <= len(mo.get("cond") or []) <= 3 and all(
                len(c) == 3 and c[0] in IDX and c[1] in OPERATORI and math.isfinite(float(c[2])) for c in mo["cond"])):
            err.append(f"motiv invalid: {mo!r}"[:120])
    if len(cfg.get("motive") or []) > 8:
        err.append("prea multe motive (cel mult 8)")
    if not (1e-4 <= float(cfg.get("l2", 1.0)) <= 1e3):
        err.append("l2 în afara limitelor")
    if not (1e-4 <= float(cfg.get("lr", 0.02)) <= 0.5):
        err.append("lr în afara limitelor")
    if not (1 <= int(cfg.get("fereastra_zile", 7)) <= 60):
        err.append("fereastra în afara limitelor")
    return err


def config_baza() -> dict:
    return dict(trasaturi=list(BAZA), l2=1.0, lr=0.005, fereastra_zile=7, segment=None, lider=None, text=False, carte=False, memorie="toata")


# ---- modelul ---------------------------------------------------------------------------------------------------------
def model_nou(cfg: dict) -> dict:
    k = len(cfg["trasaturi"]) + len(cfg.get("motive") or []) + 1
    z = [0.0] * k
    return dict(cfg=cfg, mu=[0.0] * (k - 1), var=[1.0] * (k - 1), n_scaler=0, wj=list(z), wd=list(z), wu=list(z),
                wq=[list(z), list(z), list(z)], n_upd=0, n_dir=0)


def masca_motiv(F, cond) -> np.ndarray:
    """Un „motiv” (autopsia greșelilor) = ȘI între cel mult 3 condiții pe trăsăturile de la emitere, cu praguri fixe scrise în
    configurație. Valoare lipsă = condiție neîndeplinită. Folosește numai informații disponibile în momentul prognozei."""
    F = np.asarray(F, float)
    ok = np.ones(len(F), bool)
    with np.errstate(invalid="ignore"):
        for t, op, prag in cond:
            v = F[:, IDX[t]]
            ok &= np.isfinite(v) & ((v > float(prag)) if op == ">" else (v < float(prag)))
    return ok


def _brut(cfg, F):
    """Coloanele brute ale modelului: trăsăturile alese + câte un indicator 0/1 pentru fiecare motiv confirmat (dacă există).
    Fără „motive” în configurație rezultatul e identic cu cel dinainte."""
    F = np.asarray(F, float)
    X = F[:, [IDX[t] for t in cfg["trasaturi"]]]
    mo = cfg.get("motive") or []
    if mo:
        X = np.c_[X, np.column_stack([masca_motiv(F, q["cond"]).astype(float) for q in mo])]
    return X


def _X(m, F):
    X = _brut(m["cfg"], F)
    if m["cfg"].get("lider") == "permutat":                # martorul E26-M18: același lider, ordine permutată determinist
        j = m["cfg"]["trasaturi"].index("lider_r15_lag") if "lider_r15_lag" in m["cfg"]["trasaturi"] else None
        if j is not None and len(X) > 1:
            X[:, j] = np.roll(X[:, j], 1)
    Z = (X - np.asarray(m["mu"])) / np.sqrt(np.maximum(np.asarray(m["var"]), 1e-12))
    Z = np.clip(np.nan_to_num(Z, nan=0.0, posinf=0.0, neginf=0.0), -8, 8)
    return np.c_[np.ones(len(Z)), Z]


def _sig(z):
    return 1 / (1 + np.exp(-np.clip(z, -30, 30)))


def prezice(m, F, spread_pb):
    """F: n × len(TRASATURI) (NaN = lipsă). Întoarce n × len(IESIRI)."""
    X = _X(m, F)
    pj = _sig(X @ np.asarray(m["wj"]))
    pd = _sig(X @ np.asarray(m["wd"]))
    pu = _sig(X @ np.asarray(m["wu"]))
    q = np.sort(np.c_[X @ np.asarray(m["wq"][0]), X @ np.asarray(m["wq"][1]), X @ np.asarray(m["wq"][2])], axis=1)
    c = cost_pb(spread_pb)
    out = np.zeros((len(X), len(IESIRI)))
    out[:, IE["p_sus_mare"]] = pj * pd
    out[:, IE["p_jos_mare"]] = pj * (1 - pd)
    out[:, IE["p_rest"]] = 1 - pj
    out[:, IE["p_crestere"]] = pu
    out[:, IE["q10"]], out[:, IE["q50"]], out[:, IE["q90"]] = q[:, 0], q[:, 1], q[:, 2]
    out[:, IE["net_long"]] = q[:, 1] - c
    out[:, IE["net_short"]] = -q[:, 1] - c
    out[:, IE["incertitudine"]] = (q[:, 2] - q[:, 0]) / 2
    out[:, IE["p_salt"]] = pj
    out[:, IE["p_sus_dat_salt"]] = pd
    return out


def alegere(out):
    """Alegerea virtuală: +1, −1 sau 0 (refuz). Codul refuzului: 1 = net estimat ≤ 0 pe ambele sensuri, 2 = probabilitățile
    contrazic sensul cu net pozitiv."""
    nl, ns = out[:, IE["net_long"]], out[:, IE["net_short"]]
    su, jo = out[:, IE["p_sus_mare"]], out[:, IE["p_jos_mare"]]
    a = np.where((nl > 0) & (su > jo), 1, np.where((ns > 0) & (jo > su), -1, 0)).astype(np.int8)
    motiv = np.where(a != 0, 0, np.where((nl <= 0) & (ns <= 0), 1, 2)).astype(np.int8)
    return a, motiv


def actualizeaza(m, F, miscare, prag, l2=None, lr=None):
    """E26-M41: o actualizare online cu exemplele DEJA notate (în ordinea emiterii). Scalerul se actualizează cu aceleași
    exemple, după predicție (numai trecut). Întoarce numărul de exemple folosite."""
    cfg = m["cfg"]
    l2 = cfg.get("l2", 1.0) if l2 is None else l2
    lr = cfg.get("lr", 0.02) if lr is None else lr
    F = np.asarray(F, float)
    ok = np.isfinite(miscare) & np.isfinite(prag)
    indici = np.flatnonzero(ok)
    if not len(indici):
        return 0
    # Numai extragerea coloanelor e comună. Normalizarea și pașii SGD rămân strict secvențiali.
    # Evităm două selecții de coloane, conversiile listă ↔ ndarray și concatenările pe fiecare piață.
    brut = _brut(cfg, F)
    mu, var = np.asarray(m["mu"]), np.asarray(m["var"])
    wv = {k: np.asarray(m[k]) for k in ("wj", "wu", "wd")}
    wq = np.asarray(m["wq"], dtype=float)
    x = np.ones(len(mu) + 1)
    pas_q = np.full(len(x), 0.1)
    pas_q[0] = 1.0
    n = 0
    for i in indici:
        xr = brut[i]
        z = (xr - mu) / np.sqrt(np.maximum(var, 1e-12))
        z[~np.isfinite(z)] = 0.0
        x[1:] = np.clip(z, -8, 8)
        y_j = 1.0 if abs(miscare[i]) >= prag[i] else 0.0
        y_u = 1.0 if miscare[i] > 0 else 0.0
        for key, y in (("wj", y_j), ("wu", y_u)):
            w = wv[key]
            p = float(_sig(x @ w))
            reg = l2 * 1e-3 * w
            reg[0] = 0.0
            wv[key] = w - lr * ((p - y) * x + reg)
        if y_j:
            w = wv["wd"]
            p = float(_sig(x @ w))
            reg = l2 * 1e-3 * w
            reg[0] = 0.0
            wv["wd"] = w - lr * ((p - y_u) * x + reg)
            m["n_dir"] += 1
        for j, qq in enumerate((0.1, 0.5, 0.9)):
            w = wq[j]
            pred = float(x @ w)
            g = (1.0 if miscare[i] < pred else 0.0) - qq
            wq[j] = w - 2.0 * g * x * pas_q
        # scalerul: medie și varianță cumulative (Welford), numai pe trăsăturile acestui exemplu (deja în trecut)
        m["n_scaler"] += 1
        k = m["n_scaler"]
        fin = np.isfinite(xr)
        d = np.where(fin, xr - mu, 0.0)
        mu2 = mu + d / k
        var2 = np.where(fin, var + (d * np.where(fin, xr - mu2, 0.0) - var) / k, var) if k > 1 else np.where(fin, np.maximum(d * d, 1.0), var)
        mu, var = mu2, np.maximum(var2, 1e-6)
        n += 1
    for key, w in wv.items():
        m[key] = w.tolist()
    m["wq"] = wq.tolist()
    m["mu"], m["var"] = mu.tolist(), var.tolist()
    m["n_upd"] += n
    return n


def _newton_logistic(X, y, l2, it=12):
    w = np.zeros(X.shape[1])
    R = l2 * np.eye(X.shape[1])
    R[0, 0] = 1e-6
    for _ in range(it):
        p = _sig(X @ w)
        g = X.T @ (p - y) + R @ w
        Hs = (X * (p * (1 - p))[:, None]).T @ X + R
        step = np.linalg.solve(Hs, g)
        w = w - step
        if np.abs(step).max() < 1e-6:
            break
    return w


def _cuantila(X, y, q, l2, it=25):
    """Regresie cuantilă prin cele mai mici pătrate reponderate (IRLS), cu regularizare ridge."""
    R = l2 * np.eye(X.shape[1])
    R[0, 0] = 1e-6
    w = np.linalg.solve(X.T @ X + R, X.T @ y)
    for _ in range(it):
        r = y - X @ w
        a = np.where(r >= 0, q, 1 - q) / np.maximum(np.abs(r), 1.0)
        w2 = np.linalg.solve((X * a[:, None]).T @ X + R, (X * a[:, None]).T @ y)
        if np.abs(w2 - w).max() < 1e-4:
            w = w2
            break
        w = w2
    return w


def antreneaza_lot(cfg, F, miscare, prag):
    """Antrenare pe lot (generațiile de la 6 h), vectorizată și deterministă: scaler pe datele de antrenare, logistică Newton
    pentru salt, sens condiționat și creștere, regresie cuantilă IRLS pentru 10/50/90."""
    m = model_nou(cfg)
    F = np.asarray(F, float)
    miscare = np.asarray(miscare, float)
    prag = np.asarray(prag, float)
    ok = np.isfinite(miscare) & np.isfinite(prag)
    F, miscare, prag = F[ok], miscare[ok], prag[ok]
    if len(F) < 50:
        return m
    Xr = _brut(cfg, F)
    # O coloană complet absentă păstrează media zero și varianța unu.
    # Nu schimbăm filtrele globale de avertismente din firele de instruire.
    utilizabile = np.isfinite(Xr).any(axis=0)
    mu, var = np.zeros(Xr.shape[1]), np.ones(Xr.shape[1])
    if utilizabile.any():
        valori = np.where(np.isfinite(Xr[:, utilizabile]), Xr[:, utilizabile], np.nan)
        mu[utilizabile] = np.nanmean(valori, 0)
        var[utilizabile] = np.maximum(np.nanvar(valori, 0), 1e-6)
    m["mu"], m["var"] = mu.tolist(), var.tolist()
    m["n_scaler"] = len(F)
    X = _X(m, F)
    l2 = float(cfg.get("l2", 1.0))
    yj = (np.abs(miscare) >= prag).astype(float)
    yu = (miscare > 0).astype(float)
    m["wj"] = _newton_logistic(X, yj, l2).tolist()
    m["wu"] = _newton_logistic(X, yu, l2).tolist()
    s = yj > 0
    m["wd"] = (_newton_logistic(X[s], yu[s], l2).tolist() if s.sum() >= 30 else [0.0] * X.shape[1])
    m["n_dir"] = int(s.sum())
    yc = np.clip(miscare, -2000, 2000)
    m["wq"] = [_cuantila(X, yc, q, l2).tolist() for q in (0.1, 0.5, 0.9)]
    m["n_upd"] = int(len(F))
    return m


def sanatos(m) -> bool:
    for k in ("wj", "wd", "wu", "mu", "var"):
        if not all(math.isfinite(v) for v in m[k]):
            return False
    return all(math.isfinite(v) for w in m["wq"] for v in w)


def sha_model(m) -> str:
    return hashlib.sha256(json.dumps({k: m[k] for k in ("cfg", "mu", "var", "wj", "wd", "wu", "wq")}, sort_keys=True,
                                     default=float).encode()).hexdigest()[:16]
