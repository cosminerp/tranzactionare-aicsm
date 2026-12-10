"""Academia companiei: 20 de birouri × 10 roluri de analiză = 200 de posturi, fiecare cu identitate, prognoze,
versiuni de model, scor și istoric propriu. Lucrează singură, local, în umbră (nu trimite ordine, nu atinge contul).

La fiecare bară de decizie T (din `lab_scenarii_decizie`, fixată de motor la bară):
  1. fotografia: universul, cotația și trăsăturile cunoscute la T (lumânări ÎNCHISE înainte de T, ultima rată de
     funding de dinainte de T, știri RECEPȚIONATE până la T);
  2. fiecare analist activ scrie prognozele ÎNAINTE de rezultat (`acad_prognoze`, cheia conține mediul, bara, analistul,
     versiunea modelului, instrumentul, sensul și orizontul: modele concurente coexistă, reluarea nu dublează);
  3. la maturizare (eticheta din `lab_scenarii`), scorul barei se (re)calculează din prognoze ⋈ etichete: o etichetă
     întârziată intră o singură dată; stări: pending / partial / complete / expired_missing;
  4. examenul: candidat − martor pe aceleași bare, pe zile calendaristice; regulile sunt înghețate în REGULI;
     candidatul sub martor e retras și academia pornește singură ipoteza următoare (toate încercările rămân scrise).

Fără viitor: modelul folosit la bara T e antrenat la ultima bară de reantrenare T0 <= T, numai pe rânduri cu etichetă
cunoscută la T0 (ts + h + 1 bară <= T0). Reantrenarea e deterministă (barele cu ora UTC multiplu de 6), deci repornirea
aplicației reface exact aceleași modele. Nicio autoritate asupra portofoliului: influența se câștigă separat."""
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
VERSIUNE = "academie-1"
TRASATURI_V = "tr-1"          # versiunea trăsăturilor
ETICHETE_V = "lab_scenarii-1"  # etichetele: netul pe mijloc după costuri, din motorul de scenarii (M3)
H_PRINCIPAL = 6
REANTRENARE = 6               # bare
FEREASTRA_MAX_H = 30 * 24     # antrenare pe cel mult 30 de zile
SPREAD_MAX = 0.01
MIN_RANDURI = 300             # rânduri etichetate ca să existe un model comun
MIN_BARE_ANTR = 12

# Regulile examenului, înghețate ÎNAINTEA rulării (se schimbă numai cu versiune nouă; rezultatele vechi rămân pe a lor)
REGULI = {
    "versiune": "examen-1",
    "metrica": "valoarea rolului pe bară (mai mare = mai bine), candidat − martor pe aceleași bare complete",
    "min_bare_verdict_provizoriu": 48,
    "min_zile_promovare": 14,
    "alfa": 0.05,
    "corectie": "Bonferroni pe numărul de încercări ale analistului",
    "marja": {"selectie": 2.0, "cost": 0.5, "prob": 0.002},   # pb/idee; pb de eroare; puncte Brier
    "max_candidati_activi": 2,
    "expirare_eticheta_h": 48,
}

ROLURI = {
    "R01": ("Trend și momentum", "selectie", (1, 6, 24), ["r6", "r24", "r72", "trend_t"],
            "Rang relativ din pante și volatilitate", "momentum simplu (randamentul pe 24 h)"),
    "R02": ("Revenire la medie", "selectie", (6,), ["z24", "z72", "r1", "r3"],
            "Revenirea după abaterea față de media instrumentului", "scor z fix (−z pe 24 h)"),
    "R03": ("Breakout și volatilitate", "selectie", (6,), ["brk_up", "brk_dn", "d_hi", "d_lo", "volr"],
            "Șansa ca ieșirea din intervalul de 24 h să continue după costuri", "depășirea simplă a intervalului"),
    "R04": ("Microstructură și lichiditate", "cost", (6,), ["sp_pb", "vol24_pb", "volr", "lvol"],
            "Costul dus-întors estimat (pb)", "16 pb + spreadul cotat la decizie"),
    "R05": ("Funding și bază", "cost", (6,), ["f_last_pb", "f_avg8_pb", "r24"],
            "Fundingul estimat pe orizont (pb)", "ultima rată cunoscută × orizont"),
    "R06": ("Știri și evenimente", "selectie", (6,), ["n6", "s6", "n24", "s24"],
            "Reacția după știrile recepționate până la decizie", "fără eveniment = fără poziție (cash)"),
    "R07": ("Factori și valoare relativă", "selectie", (6,), ["res6", "res24", "res72", "rk24"],
            "Randamentul rămas după scoaterea mișcării biroului", "inversarea reziduului pe 24 h"),
    "R08": ("Regim de piață", "regim", (6,), ["dvol24", "adr6", "adr24", "mvol24", "amr24"],
            "Probabilitatea de stres pe birou (mișcare mare)", "frecvența de bază din antrenare"),
    "R09": ("Specialist LONG", "prob", (6,), ["r6", "r24", "z24", "d_hi", "volr", "res24", "f_last_pb", "sp_pb"],
            "Probabilitatea de net pozitiv pe LONG", "frecvența de bază din antrenare"),
    "R10": ("Specialist SHORT", "prob", (6,), ["r6", "r24", "z24", "d_lo", "volr", "res24", "f_last_pb", "sp_pb"],
            "Probabilitatea de net pozitiv pe SHORT", "inversarea semnalului LONG (1 − p LONG)"),
}
VARIANTE = [   # ipotezele generațiilor următoare; fiecare atacă o eroare măsurată
    ("fereastra48", {"fereastra_h": 48}, "inversare de regim: învață numai din ultimele 48 h"),
    ("regim", {"regim": True}, "inversare de regim: semnalul depinde de sensul pieței pe 24 h"),
    ("tare", {"ridge": 0.5}, "încredere excesivă: regularizare de 10 ori mai puternică"),
    ("fereastra24", {"fereastra_h": 24}, "inversare rapidă: învață numai din ultimele 24 h"),
    ("slab", {"ridge": 0.005}, "semnal subestimat: regularizare de 10 ori mai slabă"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS acad_roluri (analyst_id TEXT PRIMARY KEY, desk TEXT, rol TEXT, nume TEXT, tip TEXT, creat_la INTEGER);
CREATE TABLE IF NOT EXISTS acad_bare (ts INTEGER PRIMARY KEY, mediu TEXT, scris_la INTEGER, intarziere_ms INTEGER, n_univers INTEGER,
  n_eligibile INTEGER, n_prognoze INTEGER, n_analisti INTEGER, durata_ms INTEGER, antrenat INTEGER);
CREATE TABLE IF NOT EXISTS acad_prognoze (mediu TEXT, ts INTEGER, analyst_id TEXT, model TEXT, symbol TEXT, sens INTEGER, h INTEGER,
  desk TEXT, rol TEXT, tip TEXT, valoare REAL, aux REAL, ales INTEGER, scris_la INTEGER,
  PRIMARY KEY (ts, analyst_id, model, h, symbol, sens, mediu)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS acad_scor (analyst_id TEXT, model TEXT, h INTEGER, ts INTEGER, valoare REAL, aux REAL, n_prognoze INTEGER,
  n_etichete INTEGER, stare TEXT, rev INTEGER, actualizat_la INTEGER, PRIMARY KEY (analyst_id, model, h, ts)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS acad_modele (analyst_id TEXT, model TEXT, h INTEGER, antrenat_ts INTEGER, n INTEGER, bare INTEGER,
  coef TEXT, scris_la INTEGER, PRIMARY KEY (analyst_id, model, h, antrenat_ts)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS acad_trials (trial_id TEXT PRIMARY KEY, analyst_id TEXT, desk TEXT, rol TEXT, model TEXT, parinte TEXT,
  generatie INTEGER, ipoteza TEXT, motiv TEXT, spec TEXT, versiuni TEXT, seed INTEGER, creat_ts INTEGER, creat_la INTEGER,
  stare TEXT, decizie TEXT, decizie_ts INTEGER, rezultat TEXT);
CREATE TABLE IF NOT EXISTS acad_stare (analyst_id TEXT PRIMARY KEY, stare TEXT, blocaj TEXT, reincercare INTEGER, prima_prognoza INTEGER,
  ultima_prognoza INTEGER, ultimul_antrenament INTEGER, ultimul_rezultat INTEGER, ultima_eroare TEXT, n_prognoze INTEGER,
  influenta TEXT, actualizat_la INTEGER);
CREATE TABLE IF NOT EXISTS acad_evenimente (id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, scris_la INTEGER, tip TEXT,
  analyst_id TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS acad_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER);
CREATE INDEX IF NOT EXISTS ix_acad_scor_ts ON acad_scor (ts);
CREATE INDEX IF NOT EXISTS ix_acad_trials_an ON acad_trials (analyst_id);
"""


def aid(desk: str, rol: str) -> str:
    return f"{desk}-{rol}"


def migreaza(con) -> None:
    con.executescript(SCHEMA)
    acum = int(time.time() * 1000)
    con.executemany("INSERT OR IGNORE INTO acad_roluri VALUES (?,?,?,?,?,?)",
                    [(aid(d, r), d, r, f"{ROLURI[r][0]} · {registry.BIROURI[d]}", ROLURI[r][1], acum)
                     for d in registry.BIROURI for r in ROLURI])
    con.commit()


# ------------------------------------------------------------------------------------------------ fotografia la T
def _panou(con, t0: int, t1: int) -> pd.DataFrame:
    """Trăsăturile tuturor instrumentelor la fiecare bară de decizie din [t0, t1]. Rândul barei T folosește numai
    lumânări închise înainte de T (lumânarea cu ts = T − 1 h se închide la T)."""
    d = pd.read_sql("SELECT ts, symbol FROM lab_scenarii_decizie WHERE ts >= ? AND ts <= ?", con, params=(int(t0), int(t1)))
    if d.empty:
        return d
    c = pd.read_sql("SELECT symbol, ts, h AS hi, l AS lo, c, v FROM candles WHERE ts >= ? AND ts < ?", con,
                    params=(int(t0) - 100 * H, int(t1)))
    if c.empty:
        return pd.DataFrame()
    grid = np.arange(int(c["ts"].min()), int(t1), H)
    piv = lambda col: c.pivot(index="ts", columns="symbol", values=col).reindex(grid)
    C, HI, LO, V = piv("c"), piv("hi"), piv("lo"), piv("v")
    lc = np.log(C.where(C > 0))
    f = {}
    r1 = lc.diff(1)
    for k in (1, 3, 6, 24, 72):
        f[f"r{k}"] = (lc - lc.shift(k)) * 1e4
    vol = r1.rolling(24, min_periods=12).std() * 1e4
    f["vol24_pb"] = vol
    f["trend_t"] = f["r24"] / (vol * np.sqrt(24) + 1e-9)
    for k in (24, 72):
        m, s = C.rolling(k, min_periods=k // 2).mean(), C.rolling(k, min_periods=k // 2).std()
        f[f"z{k}"] = ((C - m) / (s + 1e-12)).clip(-5, 5)
    hi24, lo24 = HI.shift(1).rolling(24, min_periods=12).max(), LO.shift(1).rolling(24, min_periods=12).min()
    f["brk_up"], f["brk_dn"] = (C > hi24).astype(float).where(hi24.notna()), (C < lo24).astype(float).where(lo24.notna())
    f["d_hi"] = ((np.log(hi24) - lc) * 1e4 / (vol + 1e-9)).clip(-10, 10)
    f["d_lo"] = ((lc - np.log(lo24)) * 1e4 / (vol + 1e-9)).clip(-10, 10)
    usd = (V * C)
    f["volr"] = (usd / (usd.rolling(24, min_periods=12).mean() + 1e-9)).clip(0, 10)
    f["lvol"] = np.log1p(usd.rolling(24, min_periods=12).sum())
    P = pd.concat({k: v.stack(future_stack=True) for k, v in f.items()}, axis=1).reset_index()
    P = P.rename(columns={"level_0": "ts", "level_1": "symbol"}) if "ts" not in P else P
    P["ts"] = P["ts"].astype("int64") + H          # lumânarea cu ts = T − 1 h aparține deciziei de la T
    P = d.merge(P, on=["ts", "symbol"], how="left")
    P["are_pret"] = P["r1"].notna() & P["r24"].notna() & P["vol24_pb"].notna()
    # cotația de la decizie: spread_istoric la T, altfel spreadul înregistrat de motor la aceeași bară
    q = pd.read_sql("SELECT symbol, ts, bid, ask FROM spread_istoric WHERE ts >= ? AND ts <= ?", con, params=(int(t0), int(t1)))
    if len(q):
        q["sp0"] = np.where((q["bid"] > 0) & (q["ask"] >= q["bid"]), (q["ask"] - q["bid"]) / ((q["ask"] + q["bid"]) / 2), np.nan)
        P = P.merge(q[["symbol", "ts", "sp0"]].drop_duplicates(["symbol", "ts"]), on=["symbol", "ts"], how="left")
    else:
        P["sp0"] = np.nan
    try:
        r = pd.read_sql("SELECT symbol, ts, spread AS sp_i FROM inregistrari WHERE ts >= ? AND ts <= ?", con, params=(int(t0), int(t1)))
        r = r[pd.to_numeric(r["sp_i"], errors="coerce") > 0].drop_duplicates(["symbol", "ts"])
        P = P.merge(r, on=["symbol", "ts"], how="left")
        P["sp0"] = P["sp0"].fillna(pd.to_numeric(P["sp_i"], errors="coerce"))
        P = P.drop(columns=["sp_i"])
    except Exception:                               # noqa: BLE001
        pass
    P["sp_pb"] = P["sp0"] * 1e4
    # funding: ultima rată de DINAINTEA barei (strict), cel mult 12 h vechime; media ultimelor 8 h
    P = P.sort_values("ts").reset_index(drop=True)
    P["f_last"], P["f_avg8"] = np.nan, np.nan
    try:
        fu = pd.read_sql("SELECT symbol, ts AS tf, rate FROM funding WHERE ts >= ? AND ts < ?", con, params=(int(t0) - 12 * H, int(t1)))
        fu = fu.dropna().sort_values("tf")
        if len(fu):
            fu["avg8"] = fu.groupby("symbol")["rate"].transform(lambda s: s.rolling(8, min_periods=1).mean())
            fu["tf"] = fu["tf"].astype("int64")
            P = pd.merge_asof(P.drop(columns=["f_last", "f_avg8"]), fu, left_on="ts", right_on="tf", by="symbol",
                              direction="backward", allow_exact_matches=False, tolerance=12 * H)
            P = P.rename(columns={"rate": "f_last", "avg8": "f_avg8"}).drop(columns=["tf"])
    except Exception:                               # noqa: BLE001
        pass
    P["are_funding"] = P["f_last"].notna()
    P["f_last_pb"], P["f_avg8_pb"] = P["f_last"] * 1e4, P["f_avg8"] * 1e4      # pb pe oră
    # știri: numai cele RECEPȚIONATE până la T (prima recepție efectivă), pe instrument
    for k in ("n6", "s6", "n24", "s24"):
        P[k] = 0.0
    try:
        nw = pd.read_sql("SELECT COALESCE(received_ts, avail_ts, ts) AS tr, symbols, sentiment FROM news WHERE "
                         "COALESCE(received_ts, avail_ts, ts) >= ? AND COALESCE(received_ts, avail_ts, ts) <= ?", con,
                         params=(int(t0) - 24 * H, int(t1)))
        if len(nw):
            nw["symbol"] = nw["symbols"].fillna("").str.split(",")
            nw = nw.explode("symbol")
            nw = nw[nw["symbol"].str.contains("/", na=False)]
            nw["b"] = (np.ceil(nw["tr"] / H) * H).astype("int64")     # prima bară de decizie care o poate vedea
            g = nw.groupby(["symbol", "b"]).agg(n=("tr", "size"), s=("sentiment", "sum")).reset_index()
            bare = np.sort(P["ts"].unique())
            for sym, gg in g.groupby("symbol"):
                n = pd.Series(gg["n"].to_numpy(float), index=gg["b"]).reindex(np.arange(int(t0) - 24 * H, int(t1) + H, H), fill_value=0.0)
                s = pd.Series(gg["s"].fillna(0).to_numpy(float), index=gg["b"]).reindex(n.index, fill_value=0.0)
                m = P["symbol"] == sym
                if m.any():
                    idx = P.loc[m, "ts"]
                    for k, ser, w in (("n6", n, 6), ("s6", s, 6), ("n24", n, 24), ("s24", s, 24)):
                        P.loc[m, k] = ser.rolling(w, min_periods=1).sum().reindex(idx).to_numpy()
    except Exception:                               # noqa: BLE001
        pass
    P["desk"] = P["symbol"].map(registry.birou)
    P = P[P["desk"].notna()].copy()
    P["eligibil"] = P["are_pret"] & (P["sp0"] < SPREAD_MAX)
    E = P[P["eligibil"]]
    g = E.groupby(["ts", "desk"])
    for k in (6, 24, 72):
        P[f"res{k}"] = P[f"r{k}"] - P.set_index(["ts", "desk"]).index.map(g[f"r{k}"].mean())
    P["rk24"] = E.groupby(["ts", "desk"])["r24"].rank(pct=True).reindex(P.index) - 0.5
    gm = E.groupby("ts")
    P["mvol24"] = P["ts"].map(gm["vol24_pb"].median())
    P["mr24"] = P["ts"].map(gm["r24"].median())
    P["amr24"] = P["mr24"].abs()
    ix = P.set_index(["ts", "desk"]).index
    P["dvol24"] = ix.map(g["vol24_pb"].mean())
    P["adr6"] = np.abs(ix.map(g["r6"].mean()))
    P["adr24"] = np.abs(ix.map(g["r24"].mean()))
    return P.reset_index(drop=True)


def _etichete(con, t0: int, t1: int) -> pd.DataFrame:
    e = pd.read_sql("SELECT ts, symbol, h, fund_pb, brut_pb, net_long_pb, net_short_pb FROM lab_scenarii WHERE ts >= ? AND ts <= ? "
                    "AND net_long_pb IS NOT NULL AND net_short_pb IS NOT NULL", con, params=(int(t0), int(t1)))
    e["cost_pb"] = -(e["net_long_pb"] + e["net_short_pb"]) / 2        # costul dus-întors (brutul și fundingul se anulează)
    return e


# ------------------------------------------------------------------------------------------------ modele
def _ridge(X, y, lam):
    n, k = X.shape
    A = X.T @ X + lam * n * np.eye(k)
    A[0, 0] -= lam * n                               # interceptul nu e penalizat
    return np.linalg.solve(A + 1e-9 * np.eye(k), X.T @ y)


def _logit(X, y, lam, it=8):
    n, k = X.shape
    w = np.zeros(k)
    R = lam * n * np.eye(k); R[0, 0] = 0
    for _ in range(it):
        p = 1 / (1 + np.exp(-np.clip(X @ w, -20, 20)))
        W = np.clip(p * (1 - p), 1e-4, None)
        w = w + np.linalg.solve((X * W[:, None]).T @ X + R + 1e-9 * np.eye(k), X.T @ (y - p) - R @ w)
    return w


def _spec(model: str) -> dict:
    s = {"baza": "comun", "ridge": 0.05, "fereastra_h": None, "regim": False}
    p = model.split("-")
    s["baza"] = p[0]
    for nume, schimb, _ in VARIANTE:
        if nume in p[2:]:
            s.update(schimb)
    return s


def _matrice(D: pd.DataFrame, cols, regim: bool, stat=None):
    X = D[cols].to_numpy(float)
    X = np.where(np.isfinite(X), X, np.nan)
    if stat is None:
        mu, sd = np.nanmean(X, axis=0), np.nanstd(X, axis=0)
        mu, sd = np.where(np.isfinite(mu), mu, 0.0), np.where(np.isfinite(sd) & (sd > 1e-9), sd, 1.0)
        stat = (mu, sd)
    Z = np.clip((np.nan_to_num(X, nan=0.0) - stat[0]) / stat[1], -5, 5)
    Z = np.where(np.isnan(X), 0.0, Z)
    if regim:
        Z = np.hstack([Z, Z * np.sign(D["mr24"].fillna(0).to_numpy(float))[:, None]])
    return np.hstack([np.ones((len(Z), 1)), Z]), stat


class _Model:
    """Un model antrenat la T0 pentru (rol, model, h): coeficienții comuni și, pentru `birou`, adaptarea pe birou."""

    def __init__(self, rol, model, h, TR: pd.DataFrame):
        self.rol, self.model, self.h = rol, model, h
        self.tip, self.cols = ROLURI[rol][1], ROLURI[rol][3]
        self.spec = _spec(model)
        self.ok, self.n, self.bare, self.w, self.wd, self.baza_p, self.prag = False, 0, 0, None, {}, {}, {}
        if self.spec["fereastra_h"] and len(TR):
            TR = TR[TR["ts"] > TR["ts"].max() - self.spec["fereastra_h"] * H]
        y = self._tinta(TR)
        TR = TR[np.isfinite(y)] if len(TR) else TR
        y = y[np.isfinite(y)] if len(TR) else y
        self.n, self.bare = int(len(TR)), int(TR["ts"].nunique()) if len(TR) else 0
        if self.n < MIN_RANDURI or self.bare < MIN_BARE_ANTR:
            return
        X, self.stat = _matrice(TR, self.cols, self.spec["regim"])
        fit = (lambda A, b: _logit(A, b, self.spec["ridge"])) if self.tip in ("prob", "regim") else (lambda A, b: _ridge(A, b, self.spec["ridge"]))
        self.w = fit(X, y)
        dk = TR["desk"].to_numpy()
        for d in np.unique(dk):
            m = dk == d
            self.baza_p[d] = float(y[m].mean())
            if self.spec["baza"] == "birou" and m.sum() >= 60:
                try:
                    k = m.sum() / (m.sum() + 400.0)
                    self.wd[d] = k * fit(X[m], y[m]) + (1 - k) * self.w
                except Exception:                    # noqa: BLE001
                    pass
        self.baza = float(y.mean())
        self.ok = bool(np.all(np.isfinite(self.w)))

    def _tinta(self, TR):
        if not len(TR):
            return np.array([])
        if self.rol == "R04":
            return TR["cost_pb"].clip(0, 500).to_numpy(float)
        if self.rol == "R05":
            return TR["fund_pb"].clip(-200, 200).to_numpy(float)
        if self.rol == "R08":
            return TR["y_stres"].to_numpy(float)
        if self.rol == "R09":
            return (TR["net_long_pb"] > 0).astype(float).where(TR["net_long_pb"].notna()).to_numpy(float)
        if self.rol == "R10":
            return (TR["net_short_pb"] > 0).astype(float).where(TR["net_short_pb"].notna()).to_numpy(float)
        return TR["rel_pb"].clip(-500, 500).to_numpy(float)

    def prezice(self, D: pd.DataFrame, desk: str):
        X, _ = _matrice(D, self.cols, self.spec["regim"], self.stat)
        z = X @ self.wd.get(desk, self.w)
        return 1 / (1 + np.exp(-np.clip(z, -20, 20))) if self.tip in ("prob", "regim") else z

    def coef(self):
        return {"comun": [round(float(x), 6) for x in self.w], "birouri_adaptate": sorted(self.wd), "trasaturi": self.cols,
                "spec": self.spec, "baza": getattr(self, "baza", None)}


def _martor(rol, D: pd.DataFrame, h: int, baza: float, p_long=None):
    """Controlul simplu al fiecărui rol (regulă fixă, fără parametri învățați în afara frecvenței de bază)."""
    if rol == "R01": return D["r24"].fillna(0).to_numpy(float)
    if rol == "R02": return -D["z24"].fillna(0).to_numpy(float)
    if rol == "R03": return (D["brk_up"].fillna(0) - D["brk_dn"].fillna(0)).to_numpy(float)
    if rol == "R04": return 16.0 + D["sp_pb"].to_numpy(float)
    if rol == "R05": return (D["f_last"].fillna(0) * h * 1e4).to_numpy(float)
    if rol == "R06": return np.zeros(len(D))
    if rol == "R07": return -D["res24"].fillna(0).to_numpy(float)
    if rol == "R10" and p_long is not None: return 1.0 - p_long
    return np.full(len(D), baza)


# ------------------------------------------------------------------------------------------------ un pas al academiei
class Academie:
    def __init__(self, con, acum_ms: int):
        self.con, self.acum = con, int(acum_ms)
        self.modele, self.t_antr = {}, None

    # -- încercări (trials)
    def _trial(self, desk, rol, model, parinte, gen, ipoteza, motiv, ts):
        a = aid(desk, rol)
        tid = hashlib.sha1(f"{a}|{model}".encode()).hexdigest()[:12]
        cur = self.con.execute(
            "INSERT OR IGNORE INTO acad_trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (tid, a, desk, rol, model, parinte, gen, ipoteza, motiv, json.dumps(_spec(model)),
             json.dumps({"cod": VERSIUNE, "trasaturi": TRASATURI_V, "etichete": ETICHETE_V, "examen": REGULI["versiune"]}),
             int(tid[:6], 16), int(ts), self.acum, "in_examinare", None, None, None))
        if cur.rowcount and gen > 1:
            self._ev(ts, "ipoteza_noua", a, f"{ROLURI[rol][0]} · {registry.BIROURI[desk]}: pornește {model} — {ipoteza} ({motiv})")
        return tid

    def _ev(self, ts, tip, a, text):
        self.con.execute("INSERT INTO acad_evenimente (ts, scris_la, tip, analyst_id, text) VALUES (?,?,?,?,?)",
                         (int(ts), self.acum, tip, a, text))

    def _active(self):
        act = {}
        for a, model in self.con.execute("SELECT analyst_id, model FROM acad_trials WHERE stare = 'in_examinare'").fetchall():
            act.setdefault(a, []).append(model)
        return act

    # -- antrenare la T0 (determinist)
    def _antreneaza(self, P, E, T0):
        self.modele, self.t_antr = {}, T0
        t_min = T0 - FEREASTRA_MAX_H * H
        act = self._active()
        nevoie = {}
        for a, ms in act.items():
            desk, rol = a.split("-")
            for m in ms:
                nevoie.setdefault((rol, m), set()).add(desk)
        for rol in ROLURI:                                           # generația 1 există pentru toate rolurile
            for m in ("comun-g1", "birou-g1"):
                nevoie.setdefault((rol, m), set())
        scrise = []
        for h in (1, 6, 24):
            Eh = E[(E["h"] == h) & (E["ts"] <= T0 - (h + 1) * H) & (E["ts"] >= t_min)]
            if Eh.empty:
                continue
            TR = P[P["eligibil"]].merge(Eh, on=["ts", "symbol"], how="inner")
            if TR.empty:
                continue
            TR["rel_pb"] = TR["brut_pb"] - TR.groupby("ts")["brut_pb"].transform("mean")
            # regim: eticheta de stres pe birou, cu pragul fixat din antrenare (aceeași definiție pentru toate modelele)
            TR["abs_brut"] = TR["brut_pb"].abs()
            db = TR.groupby(["ts", "desk"]).agg(m=("abs_brut", "mean")).reset_index()
            prag = db.groupby("desk")["m"].quantile(0.67).to_dict()
            self.modele[("prag", h)] = prag
            for (rol, model), _ in nevoie.items():
                if h not in ROLURI[rol][2]:
                    continue
                if rol == "R08":
                    D = TR.drop_duplicates(["ts", "desk"]).merge(db, on=["ts", "desk"])
                    D["y_stres"] = (D["m"] > D["desk"].map(prag)).astype(float)
                    D = D[D.groupby("desk")["ts"].transform("nunique") >= 1]
                    mo = _Model(rol, model, h, D) if len(D) >= 60 and D["ts"].nunique() >= MIN_BARE_ANTR else None
                    if mo is not None and not mo.ok and len(D) >= 60:
                        mo = self._mic(rol, model, h, D)
                else:
                    mo = _Model(rol, model, h, TR[TR["are_funding"]] if rol == "R05" else TR)
                if mo is not None and mo.ok:
                    self.modele[(rol, model, h)] = mo
                    scrise.append((f"*-{rol}", model, h, int(T0), mo.n, mo.bare, json.dumps(mo.coef()), self.acum))
        self.con.executemany("INSERT OR IGNORE INTO acad_modele VALUES (?,?,?,?,?,?,?,?)", scrise)
        return len(scrise)

    def _mic(self, rol, model, h, D):
        """Regimul are un rând pe (bară, birou): pragul de rânduri e mai mic."""
        global MIN_RANDURI
        vechi, MIN_RANDURI = MIN_RANDURI, 60
        try:
            return _Model(rol, model, h, D)
        finally:
            MIN_RANDURI = vechi

    # -- prognozele unei bare
    def _bara(self, P, E, T, mediu):
        t0 = time.time()
        T0 = (T // (REANTRENARE * H)) * (REANTRENARE * H)
        antrenat = 0
        if self.t_antr != T0:
            antrenat = self._antreneaza(P, E, T0)
        B = P[P["ts"] == T]
        act = self._active()
        rows, stari, n_an = [], {}, 0
        for desk in registry.BIROURI:
            D0 = B[B["desk"] == desk]
            De = D0[D0["eligibil"]].reset_index(drop=True)
            for rol, (nume, tip, hs, cols, _, _) in ROLURI.items():
                a = aid(desk, rol)
                if D0.empty:
                    stari[a] = ("asteapta_date", "biroul nu are niciun contract listat pe Kraken Futures (sursa lipsă: instrumente tranzacționabile)")
                    continue
                if De.empty:
                    fp = int((~D0["are_pret"]).sum())
                    stari[a] = ("asteapta_date", f"{len(D0)} instrumente, niciunul utilizabil la această bară: {fp} fără lumânări orare suficiente (candles), "
                                                 f"{len(D0) - fp} fără cotație sau cu spread ≥ 1% (spread_istoric / inregistrari)")
                    continue
                Dr = De
                if rol == "R05":
                    Dr = De[De["are_funding"]].reset_index(drop=True)
                    if Dr.empty:
                        stari[a] = ("asteapta_date", "niciun instrument al biroului nu are rată de funding în ultimele 12 h (tabelul funding)")
                        continue
                if rol == "R06" and float(Dr["n24"].sum()) == 0 and not self._are_stiri(P, desk, T):
                    stari[a] = ("asteapta_date", "nicio știre legată de instrumentele biroului în ultimele 7 zile (news.symbols); rolul reîncearcă la fiecare bară")
                    continue
                emis = False
                for h in hs:
                    modele = ["ctl"] + [m for m in act.get(a, []) if (rol, m, h) in self.modele]
                    baza_m = self.modele.get((rol, "comun-g1", h))
                    if baza_m is None and tip != "selectie" and tip != "cost":
                        continue                                     # fără frecvență de bază din antrenare nu există nici martor
                    p_long = None
                    if rol == "R10":
                        ml = self.modele.get(("R09", "comun-g1", h))
                        p_long = ml.prezice(Dr, desk) if ml is not None else None
                    for model in modele:
                        if model == "ctl":
                            baza = baza_m.baza_p.get(desk, baza_m.baza) if baza_m is not None else 0.0
                            s = _martor(rol, Dr, h, baza, p_long)
                        else:
                            s = self.modele[(rol, model, h)].prezice(Dr, desk)
                        s = np.where(np.isfinite(s), s, 0.0)
                        rows += self._randuri(mediu, T, a, model, h, desk, rol, tip, Dr, s)
                        emis = True
                if emis:
                    n_an += 1
                    stari[a] = ("lucreaza", None)
                else:
                    stari[a] = ("asteapta_date", f"modelul nu are încă destule etichete maturizate (minimum {MIN_RANDURI} rânduri pe {MIN_BARE_ANTR} bare); reîncearcă la următoarea reantrenare")
        self.con.executemany("INSERT OR IGNORE INTO acad_prognoze VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        self.con.executemany(
            "INSERT INTO acad_stare (analyst_id, stare, blocaj, reincercare, influenta, actualizat_la, n_prognoze) VALUES (?,?,?,?,?,?,0) "
            "ON CONFLICT(analyst_id) DO UPDATE SET stare = excluded.stare, blocaj = excluded.blocaj, reincercare = excluded.reincercare, "
            "actualizat_la = excluded.actualizat_la", [(a, st, bl, int(T + H) if bl else None, "niciuna", self.acum) for a, (st, bl) in stari.items()])
        self.con.executemany("UPDATE acad_stare SET prima_prognoza = COALESCE(prima_prognoza, ?), ultima_prognoza = ?, "
                             "ultimul_antrenament = ? WHERE analyst_id = ?", [(int(T), int(T), int(T0), a) for a, (st, _) in stari.items() if st == "lucreaza"])
        self.con.execute("INSERT OR IGNORE INTO acad_bare VALUES (?,?,?,?,?,?,?,?,?,?)",
                         (int(T), mediu, self.acum, max(0, self.acum - int(T)), int(len(B)), int(B["eligibil"].sum()), len(rows), n_an,
                          int((time.time() - t0) * 1000), antrenat))
        return len(rows)

    def _are_stiri(self, P, desk, T):
        m = (P["desk"] == desk) & (P["ts"] <= T) & (P["ts"] > T - 7 * ZI)
        return bool(P.loc[m, "n24"].sum() > 0)

    def _randuri(self, mediu, T, a, model, h, desk, rol, tip, D, s):
        sym = D["symbol"].to_numpy()
        base = lambda sy, sens, t, v, aux, ales: (mediu, int(T), a, model, sy, int(sens), int(h), desk, rol, t, float(v),
                                                  None if aux is None else float(aux), int(ales), self.acum)
        if tip == "cost":
            return [base(sy, 0, "estimare", v, None, 0) for sy, v in zip(sym, s)]
        if tip == "regim":
            prag = self.modele.get(("prag", h), {}).get(desk)
            if prag is None:
                return []
            return [base("*", 0, "prob", float(s[0]), prag, 0)]
        if tip == "prob":
            sens = 1 if rol == "R09" else -1
            o = np.argsort(-s)
            alese = {int(i) for i in o[:2] if s[i] >= 0.55}
            r = [base(sy, sens, "prob", v, None, int(i in alese)) for i, (sy, v) in enumerate(zip(sym, s))]
            if not alese:
                r.append(base("-", 0, "abtinere", 0.0, None, 0))
            return r
        # selecție: cele mai bune k pe LONG și k pe SHORT din universul eligibil al biroului, înghețat la T
        n = len(sym)
        act = np.flatnonzero(s != 0) if rol == "R06" else np.arange(n)
        r = []
        if len(act):
            o = act[np.argsort(-s[act])]
            if n >= 2 and len(o) >= 2:
                k = 2 if len(o) >= 4 else 1
                r += [base(sym[i], 1, "idee", s[i], None, 1) for i in o[:k] if s[i] > np.median(s)]
                r += [base(sym[i], -1, "idee", s[i], None, 1) for i in o[-k:] if s[i] < np.median(s)]
            else:
                i = o[0]
                if s[i] != 0:
                    r.append(base(sym[i], 1 if s[i] > 0 else -1, "idee", s[i], None, 1))
        if not r:
            r.append(base("-", 0, "abtinere", 0.0, None, 0))
        return r

    # -- scorul barelor maturizate (idempotent; o etichetă întârziată intră o singură dată, cu revizie)
    def scoreaza(self, E, pana_la: int):
        exp = REGULI["expirare_eticheta_h"] * H
        r = self.con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'scor_de_la'").fetchone()
        de_la = int(r[0]) if r else 0
        F = pd.read_sql("SELECT ts, analyst_id, model, h, symbol, sens, rol, tip, valoare, aux, ales, desk FROM acad_prognoze "
                        "WHERE ts >= ? AND ts + h * ? <= ?", self.con, params=(de_la, H, int(pana_la)))
        if F.empty:
            return 0
        V = pd.read_sql("SELECT analyst_id, model, h, ts, stare, n_etichete, rev FROM acad_scor WHERE ts >= ?", self.con, params=(de_la,))
        cheie = ["analyst_id", "model", "h", "ts"]
        F = F.merge(E[["ts", "symbol", "h", "fund_pb", "brut_pb", "net_long_pb", "net_short_pb", "cost_pb"]], on=["ts", "symbol", "h"], how="left")
        F["are"] = F["net_long_pb"].notna()
        real = F["symbol"] != "-"
        y_l, y_s = (F["net_long_pb"] > 0).astype(float), (F["net_short_pb"] > 0).astype(float)
        net_sens = np.where(F["sens"] > 0, F["net_long_pb"], F["net_short_pb"])
        F["m"] = np.select(
            [F["rol"] == "R04", F["rol"] == "R05", F["rol"] == "R09", F["rol"] == "R10"],
            [-(F["valoare"] - F["cost_pb"]).abs(), -(F["valoare"] - F["fund_pb"]).abs(), -(F["valoare"] - y_l) ** 2, -(F["valoare"] - y_s) ** 2],
            default=net_sens)
        F["x"] = np.select(
            [F["rol"] == "R04", F["rol"] == "R05", (F["rol"] == "R09") & (F["ales"] == 1), (F["rol"] == "R10") & (F["ales"] == 1)],
            [F["valoare"] - F["cost_pb"], F["valoare"] - F["fund_pb"], F["net_long_pb"], F["net_short_pb"]], default=np.nan)
        F.loc[~F["are"], ["m", "x"]] = np.nan
        G = F[real & (F["rol"] != "R08")].groupby(cheie).agg(npr=("symbol", "size"), net=("are", "sum"), val=("m", "mean"), aux=("x", "mean"))
        A = F[~real & (F["rol"] != "R08")].groupby(cheie).size().rename("abt")      # abținerea: cash, valoare 0
        G = G.join(A, how="outer")
        G[["npr", "net"]] = G[["npr", "net"]].fillna(0).astype(int)
        G.loc[G["npr"] == 0, "val"] = 0.0
        G.loc[(G["aux"].isna()) & G.index.get_level_values("analyst_id").str.contains("-R09|-R10") & (G["net"] > 0), "aux"] = 0.0
        # regimul: eticheta de stres a biroului, pe instrumentele eligibile ale barei (cele pentru care R04 a estimat costul)
        R8 = F[F["rol"] == "R08"]
        if len(R8):
            el = F[(F["rol"] == "R04") & (F["model"] == "ctl")][["ts", "desk", "symbol", "h"]]
            eb = el.merge(E[["ts", "symbol", "h", "brut_pb"]], on=["ts", "symbol", "h"], how="left")
            eb["ab"] = eb["brut_pb"].abs()
            gb = eb.groupby(["ts", "desk", "h"]).agg(n=("symbol", "size"), k=("ab", "count"), mab=("ab", "mean")).reset_index()
            R8 = R8.merge(gb, on=["ts", "desk", "h"], how="left")
            ok = (R8["k"].fillna(0) >= np.maximum(1, R8["n"].fillna(1) // 2)) & (R8["k"].fillna(0) > 0)
            y = (R8["mab"] > R8["aux"]).astype(float)
            g8 = pd.DataFrame({"npr": 1, "net": ok.astype(int).to_numpy(), "val": np.where(ok, -(R8["valoare"] - y) ** 2, np.nan),
                               "aux": np.where(ok, y, np.nan), "abt": np.nan},
                              index=pd.MultiIndex.from_frame(R8[cheie]))
            G = pd.concat([G, g8])
        G = G.reset_index()
        varsta = self.acum - (G["ts"] + G["h"] * H)
        G["stare"] = np.where((G["net"] >= G["npr"]) & G["val"].notna(), "complete",
                     np.where((varsta > exp) & (pana_la >= self.acum - H), "expired_missing",
                     np.where((G["net"] > 0) & G["val"].notna(), "partial", "pending")))
        G = G.merge(V, on=cheie, how="left", suffixes=("", "_v"))
        final_v = G["stare_v"].isin(["complete", "expired_missing"])
        la_fel = (G["stare_v"] == G["stare"]) & (G["n_etichete"] == G["net"])
        W = G[~final_v & ~la_fel]
        rows = [(a, m, int(h), int(ts), None if st == "pending" or v != v else float(v), None if x != x else float(x), int(npr), int(net), st,
                 0 if rv != rv else int(rv) + 1, self.acum)
                for a, m, h, ts, v, x, npr, net, st, rv in zip(W["analyst_id"], W["model"], W["h"], W["ts"], W["val"], W["aux"], W["npr"],
                                                               W["net"], W["stare"], W["rev"])]
        self.con.executemany("INSERT OR REPLACE INTO acad_scor VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        # de unde reluăm data viitoare: prima bară care mai are ceva nefinal sau nematurizat
        nef = G[~G["stare"].isin(["complete", "expired_missing"])]["ts"]
        r = self.con.execute("SELECT MIN(ts) FROM acad_prognoze WHERE ts >= ? AND ts + h * ? > ?", (de_la, H, int(pana_la))).fetchone()
        cand = [int(nef.min())] if len(nef) else []
        if r and r[0] is not None:
            cand.append(int(r[0]))
        if cand:
            self.con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('scor_de_la', ?, ?)", (str(min(cand)), self.acum))
        return len(rows)

    # -- examenul: candidat − martor, verdict, ipoteza următoare
    def examineaza(self, T):
        S = pd.read_sql("SELECT s.analyst_id, s.model, s.ts, s.valoare FROM acad_scor s WHERE s.h = ? AND s.stare = 'complete' AND s.ts <= ?",
                        self.con, params=(H_PRINCIPAL, int(T)))
        if S.empty:
            return 0
        tr = pd.read_sql("SELECT trial_id, analyst_id, desk, rol, model, generatie, stare FROM acad_trials", self.con)
        n_inc = tr.groupby("analyst_id").size().to_dict()
        schimbari = 0
        piv = {a: g.pivot(index="ts", columns="model", values="valoare") for a, g in S.groupby("analyst_id")}
        for a, ta in tr.groupby("analyst_id"):
            W = piv.get(a)
            if W is None or "ctl" not in W:
                continue
            desk, rol = a.split("-")
            tip = ROLURI[rol][1]
            marja = REGULI["marja"]["selectie" if tip == "selectie" else "cost" if tip == "cost" else "prob"]
            rez = {}
            for _, t in ta[ta["stare"] == "in_examinare"].iterrows():
                if t["model"] not in W:
                    continue
                d = (W[t["model"]] - W["ctl"]).dropna()
                if d.empty:
                    continue
                zi = pd.Series(d.to_numpy(), index=(d.index // ZI)).groupby(level=0).mean()
                r = {"bare": int(len(d)), "zile": int(len(zi)), "candidat": float(W[t["model"]].reindex(d.index).mean()),
                     "martor": float(W["ctl"].reindex(d.index).mean()), "diferenta": float(d.mean()),
                     "de_la": int(d.index.min()), "pana_la": int(d.index.max()), "incercari": int(n_inc.get(a, 1)), "marja": marja}
                if len(d) >= 12:                                    # diagnostic: semnul diferenței în cele două jumătăți
                    k = len(d) // 2
                    r["jumatati"] = [float(d.iloc[:k].mean()), float(d.iloc[k:].mean())]
                if r["zile"] >= REGULI["min_zile_promovare"]:
                    rng = np.random.default_rng(int(t["trial_id"][:6], 16))
                    z = zi.to_numpy()
                    b = rng.choice(z, size=(4000, len(z)), replace=True).mean(axis=1)
                    al = REGULI["alfa"] / max(1, r["incercari"])
                    r["limita_jos"], r["limita_sus"] = float(np.quantile(b, al)), float(np.quantile(b, 1 - al))
                rez[t["trial_id"]] = (t, r)
            if not rez:
                continue
            cel_mai_bun = max(rez.values(), key=lambda x: x[1]["diferenta"])[0]["trial_id"]
            for tid, (t, r) in rez.items():
                dec = None
                if "limita_jos" in r and r["limita_jos"] > marja:
                    dec = ("promovat_cercetare", "bate martorul peste marjă, cu limita inferioară corectată peste prag")
                elif "limita_sus" in r and r["limita_sus"] < 0:
                    dec = ("respins", "sub martor, cu limita superioară sub zero")
                elif r["bare"] >= REGULI["min_bare_verdict_provizoriu"] and r["diferenta"] < 0 and (tid != cel_mai_bun or len(rez) == 1):
                    dec = ("retras", f"sub martor după {r['bare']} bare ({r['zile']} zile): {r['diferenta']:+.2f}; dovezi insuficiente pentru un verdict statistic")
                r["verdict"] = dec[0] if dec else ("dovezi_insuficiente" if r["bare"] >= REGULI["min_bare_verdict_provizoriu"] else "in_examinare")
                self.con.execute("UPDATE acad_trials SET rezultat = ? WHERE trial_id = ?", (json.dumps(r), tid))
                if dec:
                    self.con.execute("UPDATE acad_trials SET stare = ?, decizie = ?, decizie_ts = ? WHERE trial_id = ?", (dec[0], dec[1], int(T), tid))
                    self._ev(T, dec[0], a, f"{ROLURI[rol][0]} · {registry.BIROURI[desk]}: {t['model']} {dec[0].replace('_', ' ')} — candidat "
                                           f"{r['candidat']:+.2f}, martor {r['martor']:+.2f}, diferență {r['diferenta']:+.2f} pe {r['bare']} bare / {r['zile']} zile")
                    schimbari += 1
            # ipoteza următoare: un loc liber și variante neîncercate; baza = cea mai bună dintre comun/birou
            ta2 = pd.read_sql("SELECT model, stare, generatie, trial_id, rezultat FROM acad_trials WHERE analyst_id = ?", self.con, params=(a,))
            activi = int((ta2["stare"] == "in_examinare").sum())
            if activi < REGULI["max_candidati_activi"] and (ta2["stare"].isin(["retras", "respins"])).any():
                incercate = {v for m in ta2["model"] for v in m.split("-")[2:]}
                ult = ta2[ta2["stare"].isin(["retras", "respins"])].iloc[-1]
                ru = json.loads(ult["rezultat"]) if ult["rezultat"] else {}
                ordine = list(VARIANTE)
                jm = ru.get("jumatati")
                if not (jm and jm[0] * jm[1] < 0):                  # fără inversare măsurată: întâi regularizarea
                    ordine = [v for v in VARIANTE if v[0] in ("tare", "slab")] + [v for v in VARIANTE if v[0] not in ("tare", "slab")]
                urm = next((v for v in ordine if v[0] not in incercate), None)
                if urm:
                    g1 = {m: json.loads(x)["diferenta"] for m, x in zip(ta2["model"], ta2["rezultat"]) if x and m.endswith("-g1")}
                    baza = max(g1, key=g1.get).split("-")[0] if g1 else "comun"
                    gen = int(ta2["generatie"].max()) + 1
                    motiv = (f"eroarea măsurată la {ult['model']}: diferența față de martor {ru.get('diferenta', 0):+.2f}"
                             + (f", jumătăți {jm[0]:+.2f} / {jm[1]:+.2f}" if jm else ""))
                    self._trial(desk, rol, f"{baza}-g{gen}-{urm[0]}", ult["trial_id"], gen, urm[2], motiv, T + H)
                    schimbari += 1
        return schimbari


def _mediu(T, acum):
    return "shadow" if acum - T <= 2 * H else "replay"


def pas(db, acum_ms: int | None = None, max_bare: int = 600) -> dict:
    """Un pas al academiei: barele noi (în ordine cauzală), scorul barelor maturizate, examenul, pulsul. Idempotent.
    O singură instanță pe bază: rezervare cu expirare în `acad_puls`."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    real = int(time.time() * 1000)
    t_start = time.time()
    con = sqlite3.connect(Path(db), timeout=60)
    try:
        migreaza(con)
        r = con.execute("SELECT valoare, scris_la FROM acad_puls WHERE cheie = 'rezervare'").fetchone()
        if r and real - r[1] < 20 * 60_000 and r[0] != "liber":
            return {"sarit": "alt pas al academiei e în lucru"}
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('rezervare', 'ocupat', ?)", (real,))
        con.commit()
        try:
            toate = [x[0] for x in con.execute("SELECT DISTINCT ts FROM lab_scenarii_decizie WHERE ts <= ? ORDER BY ts", (acum,)).fetchall()]
        except sqlite3.OperationalError:
            toate = []
        facute = {x[0] for x in con.execute("SELECT ts FROM acad_bare").fetchall()}
        noi = [t for t in toate if t not in facute][:max_bare]
        rez = {"bare_noi": 0, "prognoze": 0, "scoruri": 0, "schimbari": 0}
        try:
            n_et = con.execute("SELECT COUNT(*) FROM lab_scenarii WHERE net_long_pb IS NOT NULL").fetchone()[0]
        except sqlite3.OperationalError:
            n_et = 0
        r = con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'etichete_vazute'").fetchone()
        if not noi and r and int(r[0]) == n_et and facute:
            p0 = con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'puls'").fetchone()
            if p0:                                  # nimic nou: doar pulsul (programul e pornit)
                pj = json.loads(p0[0]); pj["ultimul_pas"] = real; pj["durata_ms"] = int((time.time() - t_start) * 1000)
                con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('puls', ?, ?)", (json.dumps(pj), real))
                return {"nimic_nou": True, **rez}
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('etichete_vazute', ?, ?)", (str(n_et), real))
        ac = Academie(con, real)
        if toate:
            t0 = min(noi) - FEREASTRA_MAX_H * H if noi else acum - 3 * ZI
            t0 = max(t0, toate[0])
            E = _etichete(con, max(toate[0], (min(noi) if noi else acum) - FEREASTRA_MAX_H * H - 2 * ZI), acum)
            if noi:
                P = _panou(con, t0, max(noi))
                if len(P):
                    for desk in registry.BIROURI:                   # generația 1: modelul comun și adaptarea pe birou
                        for rol in ROLURI:
                            ac._trial(desk, rol, "comun-g1", None, 1, "modelul comun al rolului, învățat pe toate birourile", "generația 1", noi[0])
                            ac._trial(desk, rol, "birou-g1", None, 1, "modelul comun adaptat pe datele biroului", "generația 1", noi[0])
                    for T in noi:
                        rez["prognoze"] += ac._bara(P, E, T, _mediu(T, acum))
                        rez["bare_noi"] += 1
                        if _mediu(T, acum) == "replay" and (T // H) % REANTRENARE == REANTRENARE - 1:
                            # reluare cauzală: înaintea fiecărei reantrenări, scor și examen numai cu ce era cunoscut la T
                            rez["scoruri"] += ac.scoreaza(E[E["ts"] + E["h"] * H <= T], T)
                            rez["schimbari"] += ac.examineaza(T)
                        con.commit()
            rez["scoruri"] += ac.scoreaza(E, acum)
            rez["schimbari"] += ac.examineaza(acum)
            con.execute("UPDATE acad_stare SET ultimul_rezultat = (SELECT MAX(ts) FROM acad_scor s WHERE s.analyst_id = acad_stare.analyst_id "
                        "AND s.stare = 'complete'), n_prognoze = (SELECT COUNT(*) FROM acad_prognoze p WHERE p.analyst_id = acad_stare.analyst_id)")
        rez["durata_ms"] = int((time.time() - t_start) * 1000)
        ult = toate[-1] if toate else None
        puls = {"ultimul_pas": real, "durata_ms": rez["durata_ms"], "ultima_bara": ult, "bare_noi": rez["bare_noi"],
                "urmatoarea_bara": (ult + H) if ult else None,
                "urmatoarea_reantrenare": ((ult // (REANTRENARE * H)) + 1) * REANTRENARE * H if ult else None, "versiune": VERSIUNE}
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('puls', ?, ?)", (json.dumps(puls), real))
        return rez
    except Exception as e:                           # noqa: BLE001
        try:
            con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare', ?, ?)", (repr(e)[:500], real))
        except Exception:                            # noqa: BLE001
            pass
        raise
    finally:
        try:
            con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('rezervare', 'liber', ?)", (real,))
            con.commit()
        finally:
            con.close()
