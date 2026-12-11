"""Validarea statistică a laboratorului (protocol, secțiunile C „Validarea statistică” și „Deflated Sharpe”).

1. Registrul tuturor încercărilor (tabelul `lab_incercari`): fiecare variantă încercată, inclusiv cele slabe și cele
   măsurate doar pe setul de dezvoltare, intră în N pentru Deflated Sharpe. Brațele live se adaugă singure.
   M9 (rularea 25): N-ul din DSR e registrul comun al întregii aplicații (`validare_registru`, `n_dsr`).
2. Profitul zilnic cu încredere de 95%: R_d = E_d / E_(d-1) − 1 pe zile UTC; limita inferioară unilaterală 95% a mediei
   prin bootstrap staționar (Politis–Romano, bloc mediu 5 zile, 10.000 de replici; sensibilitate 2 și 10) și prin HAC
   (Bartlett, L = 5).
3. Deflated Sharpe (Bailey și López de Prado): PSR față de SR* al maximului a N încercări sub ipoteza nulă.
4. Comparații multiple față de producție, pe diferența pereche de randament zilnic: Hansen SPA (p consistent) și Holm
   (α = 0,05), cu bootstrap staționar sincron pe zile (aceleași zile pentru toate variantele).
5. PBO prin CSCV: 8 blocuri contigue, 70 de jumătăți IS, câștigătorul IS după Sharpe, rangul lui OOS.
Regula de promovare (`verdict`): după trierea veche (30 de zile, 100 de tranzacții, t ≥ 2,5), o strategie trece numai
dacă trece Holm sau SPA, are limita inferioară 95% a câștigului zilnic net peste zero (bootstrap și HAC) și DSR ≥ 0,95
cu toate încercările. Numai calcul pe trecut: nimic din viitor."""
import json
import math
import time
from itertools import combinations

import numpy as np
import pandas as pd

START_EQ = 10000.0
ALFA, DSR_MIN, BLOC, REPLICI = 0.05, 0.95, 5, 10_000
SEED = 20261207
EULER = 0.5772156649015329
MIN_ZILE_RAPORT = 5      # sub atâtea zile, limitele și DSR nu se raportează (prea puține observații)
MIN_COMPARABILE = 5      # s_trials din Sharpe-urile live doar cu cel puțin atâtea brațe pe aceleași zile

# ---------- încercările făcute înainte de registru (jurnalele LAB și AI, 8.12.2026; set de dezvoltare, exploratoriu) ----------
# (id, data, culoar, experiment, nume, set, metrica, valoare, n, verdict). Toate intră în N pentru DSR, și cele slabe.
_D, _C = "dezvoltare", "capital 90 de zile"
INCERCARI_ISTORICE = [
    ("lab01_b04_rez", "2026-12-08", "LAB", "D2", "B04 rezidual 2+2", _D + " 167 zile", "USD/tranzacție", -9.09, 1353, "comparator"),
    ("lab01_b04_brut", "2026-12-08", "LAB", "D2", "B04 brut 2+2", _D + " 167 zile", "USD/tranzacție", -9.12, 1369, "slabă"),
    ("lab01_b05", "2026-12-08", "LAB", "D2", "B05 reversia șocului 3 h", _D + " 167 zile", "USD/tranzacție", -5.73, 2421, "slabă"),
    ("lab01_aleator", "2026-12-08", "LAB", "D2", "control aleator (20 de seed-uri)", _D + " 167 zile", "USD/tranzacție", -6.70, 2538, "control"),
    ("lab02_b04_rez", "2026-12-08", "LAB", "D2", "B04 rezidual, reluare cu capital", _C, "rezultat %", -20.4, 805, "comparator"),
    ("lab02_b04_brut", "2026-12-08", "LAB", "D2", "B04 brut, reluare cu capital", _C, "rezultat %", -24.5, 793, "slabă"),
    ("lab02_b05", "2026-12-08", "LAB", "D2", "B05, reluare cu capital", _C, "rezultat %", -41.7, 1255, "slabă"),
    ("lab02_ml", "2026-12-08", "LAB", "D2", "coș 2+2 după vocea ml", "live 5 rebalansări", "pb/poziție", -26.7, 20, "fără concluzie"),
    ("lab03_b04_fund", "2026-12-08", "LAB", "D4", "B04 + funding singur", _D + " 170 zile", "pb/zi", -100.9, 2040, "slabă"),
    ("lab03_b05_fund", "2026-12-08", "LAB", "D4", "B05 + funding singur", _D + " 170 zile", "pb/zi", -79.9, 2431, "slabă"),
    ("lab03_b04_fund_comp", "2026-12-08", "LAB", "D4", "B04 + funding + compresia fundingului", _D + " 170 zile", "pb/zi", -51.6, 1581, "egală"),
    ("lab03_fund", "2026-12-08", "LAB", "D4", "funding singur, fără preț", _D + " 170 zile", "pb/zi", -93.7, 2278, "slabă"),
    ("lab03_b04_fund_cap", "2026-12-08", "LAB", "D4", "B04 + funding singur, reluare cu capital", _C, "rezultat %", -37.3, 1105, "slabă"),
] + [
    (f"lab04_{u}_{'c' if c else 'f'}_{str(p).replace('.', '')}", "2026-12-08", "LAB", "D5",
     f"SHORT după salt, prag {p}, {'top 40' if u == 'top40' else 'toate altcoins'}, {'cu' if c else 'fără'} confirmare",
     _D + " 167 zile", "pb net/eveniment", v, n, "exploratoriu")
    for (p, u, c, v, n) in [(1.5, "top40", 1, 12.7, 34), (1.5, "top40", 0, -1.7, 601), (1.5, "toate", 1, -55.5, 121),
                            (1.5, "toate", 0, -25.9, 2184), (2, "top40", 1, 51.6, 26), (2, "top40", 0, -2.8, 459),
                            (2, "toate", 1, 0.0, 83), (2, "toate", 0, -19.5, 1562), (3, "top40", 1, 106.8, 14),
                            (3, "top40", 0, -2.6, 267), (3, "toate", 1, -17.7, 44), (3, "toate", 0, -14.1, 820)]
] + [
    ("lab04_b07_cap", "2026-12-08", "LAB", "D5", "B07, reluare cu capital", _C, "rezultat %", -22.54, 829, "egală"),
    ("lab04_salt_cap", "2026-12-08", "LAB", "D5", "salt fără confirmare, reluare cu capital", _C, "rezultat %", -26.96, 961, "slabă"),
    ("lab05_stop", "2026-12-08", "LAB", "D10", "mărime după stop", _C, "rezultat %", -19.18, 811, "control"),
    ("lab05_stop_vol", "2026-12-08", "LAB", "D10", "mărime după stop, scalată la vol 0,5%/zi", _C, "rezultat %", -8.62, 815, "MDD înjumătățit"),
    ("lab05_plafon_rest", "2026-12-08", "LAB", "D10", "plafon de grup ca spațiu rămas", "2 zile", "tranzacții", 17, 17, "respinsă: taie o tranzacție"),
    ("lab06_d3_72", "2026-12-08", "LAB", "D3", "overlay de regim 72 h", _D + " 142 zile", "pb/zi", -0.04, 109, "slabă"),
    ("lab06_d3_48", "2026-12-08", "LAB", "D3", "overlay de regim 48 h", _D + " 142 zile", "pb/zi", -1.14, 135, "slabă"),
    ("lab06_d3_120", "2026-12-08", "LAB", "D3", "overlay de regim 120 h", _D + " 142 zile", "pb/zi", -0.36, 125, "slabă"),
    ("lab06_d3_72_fara_hist", "2026-12-08", "LAB", "D3", "overlay 72 h fără histerezis", _D + " 142 zile", "pb/zi", -0.99, 172, "slabă"),
    ("lab06_d3_72_fara_stres", "2026-12-08", "LAB", "D3", "overlay 72 h fără stres", _D + " 142 zile", "pb/zi", 2.40, 66, "exploratoriu"),
    ("lab06_d3_72_cap", "2026-12-08", "LAB", "D3", "D3 72 h, reluare cu capital", _C, "rezultat %", -17.03, 800, "nu trece Holm"),
    ("lab06_d3_48_cap", "2026-12-08", "LAB", "D3", "D3 48 h, reluare cu capital", _C, "rezultat %", -18.13, 800, "nu trece Holm"),
    ("lab06_d3_120_cap", "2026-12-08", "LAB", "D3", "D3 120 h, reluare cu capital", _C, "rezultat %", -17.08, 800, "nu trece Holm"),
    # culoarul AI: reguli de decizie încercate pe aceleași ferestre (jurnalul de propuneri, 8.12)
    ("ai_prag_015", "2026-12-08", "AI", "frontiera", "prag 0,15 + consens", "walk-forward 8 ferestre", "pb/episod", -29.3, 0, "slabă"),
    ("ai_prag_020", "2026-12-08", "AI", "frontiera", "prag 0,20 + consens", "walk-forward 8 ferestre", "pb/episod", -34.7, 0, "slabă"),
    ("ai_prag_025", "2026-12-08", "AI", "frontiera", "prag 0,25 + consens", "walk-forward 8 ferestre", "pb/episod", 11.2, 0, "mediana negativă"),
    ("ai_prag_035", "2026-12-08", "AI", "frontiera", "prag 0,35 + consens (producția)", "walk-forward 8 ferestre", "pb/episod", 30.5, 0, "producția"),
    ("ai_prag_018", "2026-12-08", "AI", "frontiera", "prag 0,18 (o zi)", "o zi live", "nimerit %", 60.2, 3916, "retrasă"),
    ("ai_rang_top10", "2026-12-08", "AI", "rang", "rang, top 10/bară după |semnal|", "walk-forward 8 ferestre", "pb", -16.2, 0, "exploratoriu"),
    ("ai_rang_prag", "2026-12-08", "AI", "rang", "rang la prag 0,35", "walk-forward 8 ferestre", "pb", -25.9, 0, "slabă"),
    ("ai_cir_prag", "2026-12-08", "AI", "rang", "izotonica centrată CIR la prag 0,35", "walk-forward 8 ferestre", "pb", 12.0, 0, "exploratoriu"),
    ("ai_enet_top5", "2026-12-08", "AI", "E_net", "ordonare după E_net, top 5", "21 de bare", "pb/poziție", 37.7, 0, "exploratoriu"),
    ("ai_enet_top10", "2026-12-08", "AI", "E_net", "ordonare după E_net, top 10", "21 de bare", "pb/poziție", 21.2, 0, "exploratoriu"),
    ("ai_top2_enet", "2026-12-08", "AI", "E_net", "top 2/bară după E_net", "26 de bare", "pb/episod", 44.0, 0, "exploratoriu"),
    ("ai_top1_enet", "2026-12-08", "AI", "E_net", "top 1/bară după E_net", "26 de bare", "pb/episod", 195.0, 0, "exploratoriu"),
    ("ai_enet_poz", "2026-12-08", "AI", "E_net", "E_net > 0", "26 de bare", "pb/episod", 8.0, 0, "exploratoriu"),
    ("ai_familie_pret", "2026-12-08", "AI", "voci", "o familie de preț (ponderi 0,25)", "walk-forward 8 ferestre", "IC", 0.1019, 0, "exploratoriu"),
]


def asigura_registru(store):
    """Creează registrul și adaugă o singură dată încercările de dinainte (idempotent)."""
    store.execute("""CREATE TABLE IF NOT EXISTS lab_incercari (id TEXT PRIMARY KEY, ts INTEGER, culoar TEXT,
                     experiment TEXT, nume TEXT, set_date TEXT, metrica TEXT, valoare REAL, n INTEGER,
                     sharpe_zi REAL, zile INTEGER, verdict TEXT)""")
    ts = int(time.time())
    store.executemany("INSERT OR IGNORE INTO lab_incercari VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                      [(i, ts, cu, ex, nu, se, me, float(va), int(n), None, None, ve)
                       for (i, _d, cu, ex, nu, se, me, va, n, ve) in INCERCARI_ISTORICE])


def inregistreaza(store, iid, culoar, experiment, nume, set_date, metrica, valoare, n=0, verdict="", sharpe_zi=None,
                  zile=None):
    """O încercare nouă (sau actualizarea uneia existente) în registru."""
    asigura_registru(store)
    store.execute("INSERT OR REPLACE INTO lab_incercari VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                  (str(iid), int(time.time()), culoar, experiment, nume, set_date, metrica,
                   None if valoare is None else float(valoare), int(n or 0),
                   None if sharpe_zi is None else float(sharpe_zi), None if zile is None else int(zile), verdict))


def n_incercari(store) -> int:
    asigura_registru(store)
    return int(store.query("SELECT COUNT(*) FROM lab_incercari")[0][0])


def n_dsr(store) -> int:
    """M9 (rularea 25): N pentru DSR = registrul comun al TUTUROR încercărilor aplicației (laborator, academie, companie,
    rețele, creier; `validare_registru.n_comun`), niciodată sub registrul laboratorului. Regula devine numai mai strictă."""
    n = n_incercari(store)
    try:
        from . import validare_registru
        return max(n, int(validare_registru.n_comun(store)["n"]))
    except Exception:
        return n


# ---------- serii zilnice ----------
def randamente_zilnice(eq: pd.Series, start: float = START_EQ) -> pd.Series:
    """R_d = E_d / E_(d-1) − 1; prima zi față de capitalul de pornire (ca în raportul brațelor)."""
    e = eq.astype(float).dropna()
    if e.empty:
        return pd.Series(dtype=float)
    r = e.pct_change()
    r.iloc[0] = float(e.iloc[0]) / start - 1.0
    return r


def matrice_zilnica(store, ids=None) -> pd.DataFrame:
    """Zile × strategii: randamentele zilnice nete din `lab_capital` (numai zilele observate; nu se umple cu zero)."""
    eq = store.df("SELECT strategie, zi, equity FROM lab_capital ORDER BY zi")
    if eq.empty:
        return pd.DataFrame()
    piv = eq.pivot(index="zi", columns="strategie", values="equity").sort_index()
    if ids is not None:
        piv = piv[[c for c in ids if c in piv.columns]]
    return pd.DataFrame({c: randamente_zilnice(piv[c].dropna()) for c in piv.columns}).reindex(piv.index)


# ---------- bootstrap staționar (Politis–Romano), sincron pe zile ----------
def indici_stationari(T: int, reps: int, bloc: float = BLOC, rng=None) -> np.ndarray:
    """reps × T indici: blocuri de lungime geometrică (medie `bloc`), circular. Aceleași rânduri pentru toate seriile."""
    rng = rng if rng is not None else np.random.default_rng(SEED)
    p = 1.0 / max(float(bloc), 1.0)
    nou = rng.random((reps, T)) < p
    nou[:, 0] = True
    start = rng.integers(0, T, size=(reps, T))
    poz = np.arange(T)
    ultim = np.maximum.accumulate(np.where(nou, poz, 0), axis=1)
    s0 = np.take_along_axis(start, ultim, axis=1)
    return (s0 + (poz - ultim)) % T


def medii_bootstrap(X: np.ndarray, reps: int = REPLICI, bloc: float = BLOC, seed: int = SEED, bucata: int = 2000) -> np.ndarray:
    """Mediile bootstrap (reps × K) ale coloanelor lui X (T × K), cu aceleași blocuri de zile pentru toate coloanele."""
    X = np.asarray(X, float)
    if X.ndim == 1:
        X = X[:, None]
    T, K = X.shape
    rng = np.random.default_rng(seed)
    out = np.empty((reps, K))
    for a in range(0, reps, bucata):
        b = min(reps, a + bucata)
        idx = indici_stationari(T, b - a, bloc, rng)
        for k in range(K):
            out[a:b, k] = X[idx, k].mean(axis=1)
    return out


def lcb_bootstrap(x, bloc: float = BLOC, reps: int = REPLICI, seed: int = SEED) -> float:
    """Limita inferioară unilaterală 95%: percentila 5% a mediei bootstrap staționar."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 2:
        return float("nan")
    return float(np.percentile(medii_bootstrap(x, reps, bloc, seed)[:, 0], 5))


def lcb_hac(x, L: int = 5) -> float:
    """LCB = medie − 1,645·√(Ω/T), Ω = γ0 + 2Σ(1 − k/(L+1))γk (Bartlett), autocovarianțe pe zile."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    T = len(x)
    if T < 2:
        return float("nan")
    m = x.mean()
    u = x - m
    om = float(u @ u) / T
    for k in range(1, min(L, T - 1) + 1):
        om += 2 * (1 - k / (L + 1)) * float(u[k:] @ u[:-k]) / T
    return float(m - 1.645 * math.sqrt(max(om, 0.0) / T))


# ---------- Deflated Sharpe ----------
def _phi(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _phi_inv(p):
    from scipy.stats import norm
    return float(norm.ppf(p))


def sharpe_zi(x) -> float:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 2:
        return float("nan")
    s = float(x.std(ddof=1))
    return float(x.mean() / s) if s > 0 else float("nan")


def psr(x, sr_ref: float = 0.0) -> float:
    """PSR = Φ((SR − SR*)·√(T−1) / √(1 − g3·SR + (g4 − 1)·SR²/4)), g4 Pearson (normală = 3)."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    T = len(x)
    sr = sharpe_zi(x)
    if T < 3 or not np.isfinite(sr):
        return float("nan")
    u = x - x.mean()
    m2 = float((u ** 2).mean())
    g3 = float((u ** 3).mean()) / m2 ** 1.5 if m2 > 0 else 0.0
    g4 = float((u ** 4).mean()) / m2 ** 2 if m2 > 0 else 3.0
    den = 1.0 - g3 * sr + (g4 - 1.0) * sr * sr / 4.0
    if den <= 0:
        return float("nan")
    return _phi((sr - sr_ref) * math.sqrt(T - 1) / math.sqrt(den))


def sr_prag(n: int, s_trials: float) -> float:
    """SR* ≈ s_trials·[(1−γ)Φ⁻¹(1−1/N) + γΦ⁻¹(1−1/(N·e))]; la N = 1, SR* = 0."""
    if n <= 1 or not np.isfinite(s_trials) or s_trials <= 0:
        return 0.0
    return float(s_trials * ((1 - EULER) * _phi_inv(1 - 1.0 / n) + EULER * _phi_inv(1 - 1.0 / (n * math.e))))


def dsr(x, n: int, s_trials: float = None) -> dict:
    """DSR cu N încercări. s_trials lipsă: deviația unui Sharpe zilnic sub nul, 1/√T (aproximare conservatoare)."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    T = len(x)
    s_ok = s_trials is not None and np.isfinite(s_trials) and s_trials > 0
    s = float(s_trials) if s_ok else (1.0 / math.sqrt(T) if T > 0 else float("nan"))
    ref = sr_prag(int(n), s)
    return {"dsr": psr(x, ref), "sr_zi": sharpe_zi(x), "sr_prag": ref, "n": int(n), "s_trials": s,
            "s_trials_sursa": "brațe live comparabile" if s_ok else "1/√T"}


def n_efectiv(M: pd.DataFrame) -> float:
    """(Σλ)²/Σλ² pe valorile proprii ale corelației (aproximare a numărului de dimensiuni, nu încercări independente)."""
    M = M.dropna(axis=1, how="any")
    M = M.loc[:, M.std() > 0]
    if M.shape[1] < 2 or M.shape[0] < 3:
        return float(M.shape[1])
    lam = np.clip(np.linalg.eigvalsh(np.corrcoef(M.to_numpy(float).T)), 0, None)
    return float(lam.sum() ** 2 / (lam ** 2).sum()) if (lam ** 2).sum() > 0 else float(M.shape[1])


def p_sharpe_maxim(M: pd.DataFrame, sr_obs: float, reps: int = 2000, bloc: float = BLOC, seed: int = SEED) -> float:
    """Verificarea separată: fiecare serie centrată la zero, aceleași blocuri de zile pentru toate încercările; fracția
    replicilor în care Sharpe-ul maxim ≥ Sharpe-ul observat."""
    X = M.dropna(axis=0, how="any").to_numpy(float)
    if X.shape[0] < 3 or X.shape[1] < 1 or not np.isfinite(sr_obs):
        return float("nan")
    X = X - X.mean(axis=0)
    T = X.shape[0]
    rng = np.random.default_rng(seed)
    idx = indici_stationari(T, reps, bloc, rng)
    mx = np.full(reps, -np.inf)
    for k in range(X.shape[1]):
        Y = X[idx, k]
        sd = Y.std(axis=1, ddof=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            sr = np.where(sd > 0, Y.mean(axis=1) / sd, -np.inf)
        mx = np.maximum(mx, sr)
    return float((mx >= sr_obs).mean())


# ---------- comparații multiple: Hansen SPA și Holm ----------
def _p_individual(x: np.ndarray, reps: int, bloc: float, seed: int, B: np.ndarray = None) -> tuple:
    """t studentizat și p unilateral (H0: media ≤ 0) prin bootstrap staționar centrat."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    T = len(x)
    if T < 3:
        return float("nan"), 1.0
    if B is None:
        B = medii_bootstrap(x, reps, bloc, seed)[:, 0]
    om = math.sqrt(T) * float(B.std(ddof=1))
    if not om > 0:
        return float("nan"), 1.0
    t = math.sqrt(T) * float(x.mean()) / om
    return t, float((math.sqrt(T) * (B - x.mean()) / om >= t).mean())


def spa_holm(Dif: pd.DataFrame, reps: int = REPLICI, bloc: float = BLOC, seed: int = SEED, alfa: float = ALFA) -> dict:
    """Dif: zile × variante, diferența de randament zilnic față de producție (pozitiv = varianta e mai bună).
    SPA Hansen (p consistent, statistica studentizată) pentru H0 „nicio variantă nu e mai bună”, pe zilele comune
    tuturor variantelor (aceleași blocuri de zile pentru toate). Pentru fiecare variantă, p unilateral pe zilele ei
    (bootstrap centrat), ajustat Holm pe toată familia."""
    cols = list(Dif.columns)
    K = len(cols)
    tk, pk = {}, {}
    plin = Dif.shape[0] >= 3 and bool(Dif.notna().all().all())
    Bp = medii_bootstrap(Dif.to_numpy(float), reps, bloc, seed) if plin and K else None  # aceleași zile: o singură trecere
    for j, c in enumerate(cols):
        tk[c], pk[c] = _p_individual(Dif[c].to_numpy(float), reps, bloc, seed, None if Bp is None else Bp[:, j])
    # Holm: p sortate crescător, p_adj(i) = max_{j ≤ i} min(1, (K − j + 1)·p_(j))
    adj, run = {}, 0.0
    for r, c in enumerate(sorted(cols, key=lambda c: (pk[c], c))):
        run = max(run, min(1.0, (K - r) * pk[c]))
        adj[c] = run
    D = Dif.dropna(axis=0, how="any")
    T = D.shape[0]
    spa_p, best = float("nan"), None
    if T >= 3 and K:
        X = D.to_numpy(float)
        m = X.mean(axis=0)
        B = Bp if Bp is not None else medii_bootstrap(X, reps, bloc, seed)
        om = np.sqrt(T) * B.std(axis=0, ddof=1)
        om = np.where(om > 0, om, np.nan)
        t = np.sqrt(T) * m / om
        if np.isfinite(t).any():
            best = cols[int(np.nanargmax(t))]
            # p consistent: variantele foarte proaste (d̄ < −√(ω²/T·2 log log T)) își păstrează media sub nul
            ll = math.log(math.log(T)) if T > math.e else 0.0
            prag = np.sqrt(np.nan_to_num(om) ** 2 / T * 2 * max(ll, 0.0))
            mu_c = np.where(m < -prag, m, 0.0)
            t_obs = max(0.0, float(np.nanmax(t)))
            with np.errstate(invalid="ignore"):
                Ts = np.nanmax(np.sqrt(T) * (B - m + mu_c) / om, axis=1)
            Ts = np.maximum(np.nan_to_num(Ts, nan=0.0), 0.0)
            spa_p = float((Ts >= t_obs).mean()) if t_obs > 0 else 1.0
    return {"spa_p": spa_p, "familie": K, "zile_comune": int(T), "cel_mai_bun": best,
            "t": {c: (round(float(tk[c]), 3) if np.isfinite(tk[c]) else None) for c in cols},
            "p": {c: float(pk[c]) for c in cols}, "holm_p": {c: float(adj[c]) for c in cols},
            "holm_trece": {c: bool(adj[c] <= alfa) for c in cols}}


# ---------- PBO prin CSCV ----------
def pbo_cscv(M: pd.DataFrame, S: int = 8) -> dict:
    """Probabilitatea de supraînvățare la selecție: zile × variante pe exact aceleași zile, S blocuri contigue,
    toate jumătățile IS de S/2 blocuri; λ = logit(rang OOS / (N + 1)) al câștigătorului IS; PBO = P(λ ≤ 0).
    Egalitățile: rang mediu."""
    X = M.dropna(axis=0, how="any")
    X = X.loc[:, X.std() > 0]
    T, N = X.shape
    if N < 2 or T < 2 * S:
        return {"pbo": None, "variante": int(N), "zile": int(T), "nota": f"insuficient: {T} zile comune, {N} variante "
                                                                           f"(trebuie ≥ {2 * S} zile și ≥ 2 variante)"}
    A = X.to_numpy(float)
    blocuri = np.array_split(np.arange(T), S)
    lam = []
    for comb in combinations(range(S), S // 2):
        iis = np.concatenate([blocuri[i] for i in comb])
        oos = np.concatenate([blocuri[i] for i in range(S) if i not in comb])
        sr_is = A[iis].mean(0) / A[iis].std(0, ddof=1)
        sr_oos = A[oos].mean(0) / A[oos].std(0, ddof=1)
        w = int(np.nanargmax(sr_is))
        r = float(pd.Series(sr_oos).rank(method="average").iloc[w])
        om = r / (N + 1)
        lam.append(math.log(om / (1 - om)))
    lam = np.array(lam)
    return {"pbo": round(float((lam <= 0).mean()), 3), "variante": int(N), "zile": int(T), "combinatii": len(lam),
            "lambda_median": round(float(np.median(lam)), 3), "nota": "diagnostic; cele 70 de observații se suprapun"}


# ---------- verdictul de promovare și raportul orar ----------
def _s_trials(M: pd.DataFrame, T_min: int) -> float:
    """Deviația Sharpe-urilor zilnice ale brațelor live pe aceleași zile (cel puțin MIN_COMPARABILE)."""
    X = M.loc[:, M.notna().all()]  # brațele care au toate zilele candidatului
    if X.shape[0] < max(T_min, 3):
        return None
    sr = [sharpe_zi(X[c]) for c in X.columns]
    sr = [s for s in sr if np.isfinite(s)]
    return float(np.std(sr, ddof=1)) if len(sr) >= MIN_COMPARABILE else None


def verdict(store, cand: str, familie: list, bench: str = "productie", reps: int = REPLICI) -> dict:
    """Validarea unei strategii triate: Holm sau SPA pe familie, LCB 95% > 0 (bootstrap staționar și HAC), DSR ≥ 0,95
    cu toate încercările din registru. Întoarce cifrele și motivele de respingere."""
    M = matrice_zilnica(store)
    sincron_live(store, M)
    return verdict_matrice(M, cand, familie, n_dsr(store), bench, reps)


def verdict_matrice(M: pd.DataFrame, cand: str, familie: list, n: int, bench: str = "productie",
                    reps: int = REPLICI) -> dict:
    """Același verdict pe o matrice zile × strategii de randamente zilnice, cu N încercări date."""
    fam = [f for f in dict.fromkeys(list(familie) + [cand]) if f != bench]
    out = {"strategie": cand, "familie": len(fam), "trece": False, "motive": []}
    if cand not in M or bench not in M:
        out["motive"].append("lipsesc randamentele zilnice")
        return out
    Dif = pd.DataFrame({f: M[f] - M[bench] for f in fam if f in M})
    sh = spa_holm(Dif, reps=reps)
    x = M[cand].dropna().to_numpy(float)
    n = max(int(n), len(fam))
    live = M.drop(columns=[bench], errors="ignore")
    s_tr = _s_trials(live.loc[M[cand].dropna().index], len(x))
    d = dsr(x, n, s_tr)
    lb5, lh5 = lcb_bootstrap(x, BLOC, reps), lcb_hac(x, 5)
    lb2, lb10 = lcb_bootstrap(x, 2, reps), lcb_bootstrap(x, 10, reps)
    holm_ok = bool(sh["holm_trece"].get(cand, False))
    spa_ok = bool(sh["spa_p"] <= ALFA and sh.get("cel_mai_bun") == cand)
    out.update({"zile": int(len(x)), "spa_p": round(sh["spa_p"], 4) if np.isfinite(sh["spa_p"]) else None,
                "p_individual": round(sh["p"].get(cand, 1.0), 4), "holm_p": round(sh["holm_p"].get(cand, 1.0), 4),
                "lcb95_zi_pct": round(lb5 * 100, 4), "lcb95_hac_zi_pct": round(lh5 * 100, 4),
                "lcb95_bloc2_pct": round(lb2 * 100, 4), "lcb95_bloc10_pct": round(lb10 * 100, 4),
                "fragil": bool(min(lb2, lb10, lb5) <= 0 < max(lb2, lb10, lb5)),
                "dsr": round(d["dsr"], 4) if np.isfinite(d["dsr"]) else None, "sr_zi": round(d["sr_zi"], 4),
                "sr_prag": round(d["sr_prag"], 4), "n_incercari": n, "s_trials": round(d["s_trials"], 4),
                "s_trials_sursa": d["s_trials_sursa"], "n_efectiv": round(n_efectiv(live), 2),
                "p_sharpe_maxim": round(p_sharpe_maxim(live.loc[M[cand].dropna().index].loc[:, lambda z: z.notna().all()],
                                                       d["sr_zi"], reps=2000), 4)})
    if not (holm_ok or spa_ok):
        out["motive"].append(f"nu trece Holm (p ajustat {out['holm_p']}) și nici SPA (p {out['spa_p']})")
    if not (lb5 > 0 and lh5 > 0):
        out["motive"].append(f"limita inferioară 95% a câștigului zilnic nu e peste zero "
                             f"(bootstrap {out['lcb95_zi_pct']}%, HAC {out['lcb95_hac_zi_pct']}%)")
    if not (np.isfinite(d["dsr"]) and d["dsr"] >= DSR_MIN):
        out["motive"].append(f"DSR {out['dsr']} < 0,95 cu {n} încercări")
    out["trece"] = not out["motive"]
    return out


def sincron_live(store, M: pd.DataFrame = None):
    """Fiecare braț live (și cele retrase) e o încercare în registru de la prima zi cu rezultat, cu Sharpe-ul lui zilnic
    când are destule zile. Un braț abia înregistrat, fără nicio zi observată, nu a produs încă un rezultat."""
    asigura_registru(store)
    M = matrice_zilnica(store) if M is None else M
    st = store.df("SELECT id, nume, sursa, activ FROM lab_strategii")
    for r in st.itertuples(index=False):
        x = M[r.id].dropna() if r.id in M else pd.Series(dtype=float)
        if x.empty:
            continue
        sr = sharpe_zi(x) if len(x) >= MIN_ZILE_RAPORT else None
        rez = (float(np.prod(1 + x.to_numpy(float))) - 1) * 100 if len(x) else None
        culoar = "LAB" if str(r.sursa).startswith("experiment") or r.sursa in ("idee", "variantă", "productie", "fosta") else str(r.sursa)
        store.execute("INSERT OR REPLACE INTO lab_incercari VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                      ("live:" + r.id, int(time.time()), culoar, str(r.sursa), r.nume, "live", "rezultat %", rez,
                       0, sr if sr is None or np.isfinite(sr) else None, int(len(x)),
                       "activ" if int(r.activ) else "retras"))


def raport(store, reps: int = REPLICI) -> dict:
    """Raportul orar al validării: registrul (N brut și efectiv), pe braț LCB 95% (bootstrap și HAC), Sharpe zilnic și
    DSR cu toate încercările; PBO pe brațele live cu aceleași zile. Brațele live se trec în registru (cu Sharpe-ul lor)."""
    t0 = time.time()
    M = matrice_zilnica(store)
    sincron_live(store, M)
    n_lab = n_incercari(store)
    out = _raport_rest(store, M, n_dsr(store), reps, t0)
    out["n_lab"] = n_lab                    # M9: N-ul vechi (numai registrul laboratorului), pentru comparație
    try:
        from . import validare_registru
        out["registru_comun"] = validare_registru.n_comun(store)
    except Exception as e:
        out["registru_comun"] = {"eroare": str(e)[:120]}
    return out


def _raport_rest(store, M, n, reps, t0):
    pe_culoar = {c: int(k) for c, k in store.query("SELECT culoar, COUNT(*) FROM lab_incercari GROUP BY culoar")}
    brate = {}
    for c in M.columns:
        x = M[c].dropna()
        if len(x) < MIN_ZILE_RAPORT:
            brate[c] = {"zile": int(len(x)), "nota": f"sub {MIN_ZILE_RAPORT} zile"}
            continue
        v = x.to_numpy(float)
        s_tr = _s_trials(M.loc[x.index], len(v))
        d = dsr(v, n, s_tr)
        brate[c] = {"zile": int(len(v)), "medie_zi_pct": round(float(v.mean()) * 100, 4),
                    "lcb95_zi_pct": round(lcb_bootstrap(v, BLOC, reps) * 100, 4),
                    "lcb95_hac_zi_pct": round(lcb_hac(v, 5) * 100, 4),
                    "sr_zi": round(d["sr_zi"], 4) if np.isfinite(d["sr_zi"]) else None,
                    "dsr": round(d["dsr"], 4) if np.isfinite(d["dsr"]) else None, "sr_prag": round(d["sr_prag"], 4)}
    try:  # U7: pe fiecare braț cu destule zile, ce condiții ale porții statistice lipsesc și în câte zile s-ar deschide
        from . import validare_poarta
        btc = validare_poarta.btc_din_store(store)
        for c, b in brate.items():
            if "nota" not in b:
                b["poarta"] = validare_poarta.pe_brat(M[c].dropna(), btc, n)
    except Exception as e:
        for b in brate.values():
            b.setdefault("poarta", {"eroare": str(e)[:120]})
    live = M.drop(columns=["productie"], errors="ignore")
    return {"n_incercari": n, "pe_culoar": pe_culoar, "n_efectiv_live": round(n_efectiv(live), 2),
            "zile_observate": int(len(M)), "pbo": pbo_cscv(live), "brate": brate,
            "regula": "Holm sau SPA (bootstrap staționar, bloc 5 zile) + LCB 95% zilnic > 0 (bootstrap și HAC) + "
                      "DSR ≥ 0,95 cu toate încercările; la 30 de zile doar triere",
            "durata_s": round(time.time() - t0, 3)}


def registru(store) -> list:
    asigura_registru(store)
    d = store.df("SELECT * FROM lab_incercari ORDER BY ts, id")
    return json.loads(d.to_json(orient="records", force_ascii=False))
