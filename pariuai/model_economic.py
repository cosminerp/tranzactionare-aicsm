"""Mandatul 17 §4 — modelul care decide dacă merită plătit costul intrării.

Ce învață: mișcarea direcțională pe orizont (fără costuri), din informația cunoscută LA DECIZIE: vocile salvate în `predictions`
la bara deciziei (aceleași ca în `lab_scenarii_decizie`), rețeaua neuronală, spreadul de la decizie, rata de finanțare curentă și
trăsăturile lumânărilor închise (randament 6 h / 24 h, volatilitatea pe 24 h). Ținta vine din `lab_scenarii` (eticheta netă
executabilă a laboratorului, cu spreadul de la intrare și de la ieșire, comisioane, alunecare și finanțare):
    direcție = (net_long − net_short) / 2,   costul efectiv = −(net_long + net_short) / 2.
Netul estimat al unei intrări = |direcția prognozată| − costul estimat la decizie (comisioane + alunecare dus-întors + spreadul
de la decizie, ieșirea presupusă la același spread). Nu se scad costurile de două ori: ținta direcției e fără costuri.

Validarea (praguri înghețate înaintea evaluării, nu se ajustează pe rezultat):
- antrenare cronologică, test pe ziua următoare, cu purjarea ferestrelor suprapuse (orizontul) înaintea zilei de test;
- intrările testate = |prognoză| > MULT_COST × costul estimat (costul +50%);
- modelul e „valid” numai dacă: ≥ MIN_ZILE zile de test, ≥ MIN_N intrări, netul mediu realizat (după costuri) > 0, limita
  inferioară 95% din bootstrap pe ZILE > 0, net mediu pozitiv la stres +50%, iar decila superioară a prognozei aduce mai mult decât cea inferioară (ordonare);
- altfel: „fără avantaj confirmat” — contul economic se abține; modelul se reantrenează zilnic pe datele noi.
Două modele: referința simplă (Ridge pe ansamblu + spread) și candidatul (LightGBM, dacă e instalat). Se folosește cel valid cu
netul cel mai bun; dacă nu e niciunul valid, niciunul nu decide nimic.

Numai simulare și cercetare: modelul nu atinge contul principal de învățare și nicio limită a proprietarului."""
from __future__ import annotations

import io
import json
import math
import pickle
import time

import numpy as np
import pandas as pd

VERSIUNE = "model-economic-m20-1"
MULT_COST = 1.5          # intrare numai dacă mișcarea prognozată acoperă costul estimat + 50%
MIN_ZILE = 3
MIN_N = 50
BOOT = 1000
COST_FIX_PB = 2 * 5 + 2 * 3     # comision 5 pb pe latură + alunecare 3 pb pe latură
VOCI = ["ansamblu", "rang", "retea", "trend", "revenire", "relatii", "stiri", "maestri", "ml", "istoric"]
FEAT = VOCI + ["sp0", "fund_rata", "r6", "r24", "vol24"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS m17_model (versiune TEXT, antrenat_la INTEGER PRIMARY KEY, h INTEGER, stare TEXT, ales TEXT, metrici TEXT,
  blob BLOB);
"""


def migreaza(con):
    con.executescript(SCHEMA)


def _t(con, n) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (n,)).fetchone() is not None


# ---------------------------------------------------------------- trăsăturile (aceleași la antrenare și la decizie)
def trasaturi_lumanari(C: pd.DataFrame) -> pd.DataFrame:
    """Din lumânările orare: trăsăturile disponibile la ÎNCHIDEREA barei (ts_dec = ts + 1 h)."""
    C = C.sort_values(["symbol", "ts"]).copy()
    C["lr"] = C.groupby("symbol")["c"].transform(lambda s: np.log(s.astype(float)).diff())
    g = C.groupby("symbol")["lr"]
    C["r6"] = g.transform(lambda s: s.rolling(6).sum())
    C["r24"] = g.transform(lambda s: s.rolling(24).sum())
    C["vol24"] = g.transform(lambda s: s.rolling(24).std())
    C["ts_dec"] = C["ts"] + 3_600_000
    return C[["symbol", "ts_dec", "r6", "r24", "vol24"]]


def date_antrenare(con, h: int, acum: int | None = None) -> pd.DataFrame:
    if not (_t(con, "lab_scenarii") and _t(con, "lab_scenarii_decizie") and _t(con, "candles")):
        return pd.DataFrame()
    S = pd.read_sql("SELECT ts, symbol, sp0, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = ? AND net_long_pb IS NOT NULL", con,
                    params=(int(h),))
    if S.empty:
        return S
    D = pd.read_sql("SELECT ts, symbol, " + ", ".join(VOCI) + " FROM lab_scenarii_decizie", con)
    t0 = int(S["ts"].min()) - 30 * 3_600_000
    C = pd.read_sql("SELECT symbol, ts, c FROM candles WHERE ts >= ?", con, params=(t0,))
    S["inchidere"] = S["ts"] + 3_600_000
    X = S.merge(D, on=["ts", "symbol"], how="inner").merge(trasaturi_lumanari(C), left_on=["symbol", "inchidere"], right_on=["symbol", "ts_dec"],
                                                          how="left")
    if _t(con, "funding"):
        F = pd.read_sql("SELECT symbol, ts, rate AS fund_rata FROM funding WHERE ts >= ?", con, params=(t0,)).sort_values("ts")
        X = pd.merge_asof(X.sort_values("ts"), F, on="ts", by="symbol", direction="backward")
    else:
        X["fund_rata"] = 0.0
    X["dir"] = (X["net_long_pb"] - X["net_short_pb"]) / 2
    X["cost_real"] = -(X["net_long_pb"] + X["net_short_pb"]) / 2
    X["cost_est"] = COST_FIX_PB + X["sp0"].astype(float) * 1e4
    X["zi"] = pd.to_datetime(X["inchidere"], unit="ms").dt.date
    if acum is not None:
        X = X[X["inchidere"] + int(h) * 3_600_000 <= int(acum)]          # numai etichete mature (fără informație din viitor)
    return X.dropna(subset=["dir"]).reset_index(drop=True)


def trasaturi_live(con, ts: int, simboluri: list, tickers: dict) -> pd.DataFrame:
    """Trăsăturile la bara `ts`, din aceleași surse ca la antrenare (predictions, neuronal_pred, lumânări, finanțare)."""
    X = pd.DataFrame({"symbol": list(simboluri)})
    X["ts"] = int(ts)
    if _t(con, "predictions"):
        p = pd.read_sql("SELECT symbol, voice, signal FROM predictions WHERE ts = ?", con, params=(int(ts),))
        if len(p):
            w = p.drop_duplicates(["symbol", "voice"]).pivot(index="symbol", columns="voice", values="signal")
            for col, voce in [("ansamblu", "ansamblu"), ("rang", "ansamblu_rang")] + [(v, v) for v in VOCI[3:]]:
                X[col] = X["symbol"].map(w[voce]) if voce in w.columns else np.nan
    if _t(con, "neuronal_pred"):
        n = pd.read_sql("SELECT symbol, pred FROM neuronal_pred WHERE ts = ?", con, params=(int(ts),))
        X["retea"] = X["symbol"].map(n.drop_duplicates("symbol").set_index("symbol")["pred"]) if len(n) else np.nan
    C = pd.read_sql("SELECT symbol, ts, c FROM candles WHERE ts >= ? AND ts <= ?", con, params=(int(ts) - 30 * 3_600_000, int(ts)))
    if len(C):
        L = trasaturi_lumanari(C)
        L = L[L["ts_dec"] == int(ts) + 3_600_000].set_index("symbol")
        for c in ("r6", "r24", "vol24"):
            X[c] = X["symbol"].map(L[c]) if len(L) else np.nan
    X["sp0"] = [float((tickers.get(s) or {}).get("spread") or np.nan) for s in X["symbol"]]
    X["fund_rata"] = [float((tickers.get(s) or {}).get("funding") or 0.0) for s in X["symbol"]]
    for c in FEAT:
        if c not in X:
            X[c] = np.nan
    X["cost_est"] = COST_FIX_PB + X["sp0"].astype(float) * 1e4
    return X


# ---------------------------------------------------------------- modelele
def _fit(kind: str, tr: pd.DataFrame):
    y = tr["dir"].clip(tr["dir"].quantile(0.01), tr["dir"].quantile(0.99))
    if kind == "ridge":
        from sklearn.linear_model import Ridge
        cols = ["ansamblu", "sp0"]
        return Ridge(alpha=10.0).fit(tr[cols].fillna(0.0), y), cols
    import lightgbm as lgb
    m = lgb.LGBMRegressor(n_estimators=200, learning_rate=0.03, num_leaves=7, min_child_samples=200, subsample=0.8, subsample_freq=1,
                          colsample_bytree=0.8, reg_lambda=10.0, verbose=-1, n_jobs=1)
    return m.fit(tr[FEAT], y), FEAT


def _predict(model, cols, X: pd.DataFrame) -> np.ndarray:
    Z = X[cols]
    if cols != FEAT:
        Z = Z.fillna(0.0)
    return np.asarray(model.predict(Z), dtype=float)


def _modele_disponibile() -> list:
    k = ["ridge"]
    try:
        import lightgbm  # noqa: F401
        k.append("lgbm")
    except Exception:  # noqa: BLE001
        pass
    return k


def valideaza(X: pd.DataFrame, h: int, kind: str, seed: int = 17) -> dict:
    """Walk-forward pe zile: antrenare pe ce s-a maturizat înaintea zilei de test minus orizontul (purjare), test pe ziua întreagă."""
    zile = sorted(X["zi"].unique())
    T = []
    for k in range(2, len(zile)):
        t0 = int(pd.Timestamp(zile[k]).value // 10**6)
        tr = X[X["ts"] + 3_600_000 < t0 - int(h) * 3_600_000]
        te = X[X["zi"] == zile[k]].copy()
        if len(tr) < 1500 or te.empty:
            continue
        m, cols = _fit(kind, tr)
        te["p"] = _predict(m, cols, te)
        T.append(te)
    if not T:
        return {"model": kind, "valid": False, "motiv": "date insuficiente pentru validarea cronologică"}
    T = pd.concat(T)
    T["net"] = np.where(T["p"] > 0, T["net_long_pb"], T["net_short_pb"])
    sel = T[T["p"].abs() > MULT_COST * T["cost_est"]]
    from scipy.stats import spearmanr
    ic = spearmanr(T["p"], T["dir"]).correlation
    T["pnet"] = T["p"].abs() - T["cost_est"]
    T["dec"] = pd.qcut(T["pnet"].rank(method="first"), 10, labels=False)
    dec = T.groupby("dec")["net"].mean()
    out = {"model": kind, "zile_test": int(T["zi"].nunique()), "randuri_test": int(len(T)), "ic_spearman": round(float(ic), 4) if ic == ic else None,
           "decila_sus_pb": round(float(dec.iloc[-1]), 2), "decila_jos_pb": round(float(dec.iloc[0]), 2),
           "intrari": int(len(sel)), "zile_cu_intrari": int(sel["zi"].nunique()) if len(sel) else 0}
    brut = {"net": -1.0, "plus50": -1.0, "inf": -1.0, "sus": float(dec.iloc[-1]), "jos": float(dec.iloc[0])}
    if len(sel):
        rng = np.random.default_rng(seed)
        grupe = [g["net"].to_numpy(float) for _, g in sel.groupby("zi")]
        b = [np.concatenate([grupe[i] for i in rng.integers(0, len(grupe), len(grupe))]).mean() for _ in range(BOOT)]
        out.update({"net_mediu_pb": round(float(sel["net"].mean()), 2), "ic95_inf_pb": round(float(np.percentile(b, 2.5)), 2),
                    "ic95_sup_pb": round(float(np.percentile(b, 97.5)), 2),
                    "net_cost_plus50_pb": round(float((sel["net"] - 0.5 * sel["cost_real"]).mean()), 2),
                    "pe_zile_pb": {str(z): round(float(g["net"].mean()), 1) for z, g in sel.groupby("zi")}})
        brut.update(net=float(sel["net"].mean()), plus50=float((sel["net"] - 0.5 * sel["cost_real"]).mean()), inf=float(np.percentile(b, 2.5)))
    # M20: decizia pe valorile NEROTUNJITE (rotunjirea e numai pentru afișare; lângă zero ar putea schimba verdictul)
    out["valid"] = bool(out["zile_cu_intrari"] >= MIN_ZILE and out["intrari"] >= MIN_N and brut["net"] > 0 and brut["plus50"] > 0
                        and brut["inf"] > 0 and brut["sus"] > brut["jos"])
    if not out["valid"]:
        motive = []
        if out["zile_cu_intrari"] < MIN_ZILE or out["intrari"] < MIN_N:
            motive.append(f"prea puține intrări testate ({out['intrari']} în {out['zile_cu_intrari']} zile)")
        if out.get("net_mediu_pb", -1) <= 0:
            motive.append(f"netul mediu pe date nevăzute {out.get('net_mediu_pb')} pb ≤ 0")
        elif out.get("ic95_inf_pb", -1) <= 0:
            motive.append(f"limita inferioară 95% pe zile {out.get('ic95_inf_pb')} pb ≤ 0")
        if out.get("net_cost_plus50_pb", -1) <= 0:
            motive.append("net nepozitiv sau absent la stres de cost +50%")
        if out["decila_sus_pb"] <= out["decila_jos_pb"]:
            motive.append("scorurile nu ordonează rezultatul (decila de sus nu bate decila de jos)")
        out["motiv"] = "; ".join(motive)
    return out


def antreneaza(con, h: int = 6, acum: int | None = None) -> dict:
    """Validează referința și candidatul; păstrează în `m17_model` metricile (mereu) și modelul ales (numai dacă e valid)."""
    migreaza(con)
    acum = int(acum if acum is not None else time.time() * 1000)
    X = date_antrenare(con, h, acum)
    rez = {"versiune": VERSIUNE, "h": h, "acum": acum, "randuri": int(len(X)), "zile": int(X["zi"].nunique()) if len(X) else 0,
           "praguri": {"mult_cost": MULT_COST, "min_zile": MIN_ZILE, "min_intrari": MIN_N}, "modele": {}}
    if len(X) < 3000 or rez["zile"] < MIN_ZILE + 2:
        rez["stare"] = "fara_avantaj_confirmat"
        rez["motiv"] = f"date insuficiente ({len(X)} rânduri în {rez['zile']} zile)"
        blob = None
        ales = None
    else:
        for kind in _modele_disponibile():
            try:
                rez["modele"][kind] = valideaza(X, h, kind)
            except Exception as e:  # noqa: BLE001
                rez["modele"][kind] = {"model": kind, "valid": False, "motiv": f"eroare: {e}"}
        valide = [k for k, v in rez["modele"].items() if v.get("valid")]
        ales = max(valide, key=lambda k: rez["modele"][k].get("net_mediu_pb", -1e9)) if valide else None
        blob = None
        if ales:
            m, cols = _fit(ales, X)
            buf = io.BytesIO()
            pickle.dump({"model": m, "cols": cols, "kind": ales}, buf)
            blob = buf.getvalue()
            rez["stare"] = "valid"
            rez["ales"] = ales
        else:
            rez["stare"] = "fara_avantaj_confirmat"
            rez["motiv"] = "niciun model nu trece validarea pe date nevăzute: " + " | ".join(
                f"{k}: {v.get('motiv', '')}" for k, v in rez["modele"].items())
    con.execute("INSERT OR REPLACE INTO m17_model VALUES (?,?,?,?,?,?,?)", (VERSIUNE, acum, int(h), rez["stare"], ales,
                                                                           json.dumps(rez, ensure_ascii=False, default=str), blob))
    con.commit()
    return rez


def ultimul(con) -> dict | None:
    migreaza(con)
    r = con.execute("SELECT antrenat_la, stare, ales, metrici FROM m17_model ORDER BY antrenat_la DESC LIMIT 1").fetchone()
    if not r:
        return None
    return {"antrenat_la": r[0], "stare": r[1], "ales": r[2], "metrici": json.loads(r[3] or "{}")}


def incarca(con):
    migreaza(con)
    r = con.execute("SELECT versiune, stare, blob FROM m17_model ORDER BY antrenat_la DESC LIMIT 1").fetchone()
    if not r or r[0] != VERSIUNE or r[1] != "valid" or not r[2]:
        return None
    return pickle.loads(r[2])


def prezice(con, ts: int, simboluri: list, tickers: dict, model=None) -> pd.DataFrame:
    """Prognoza pe bara `ts`: direcția (pb), sensul, costul estimat, netul estimat și netul la cost +50%; gol dacă nu e model valid."""
    M = model if model is not None else incarca(con)
    if M is None or not simboluri:
        return pd.DataFrame()
    X = trasaturi_live(con, ts, simboluri, tickers)
    X["p"] = _predict(M["model"], M["cols"], X)
    X["sens"] = np.where(X["p"] > 0, 1, -1)
    X["net_est_pb"] = X["p"].abs() - X["cost_est"]
    X["net_robust_pb"] = X["p"].abs() - MULT_COST * X["cost_est"]
    return X[["symbol", "p", "sens", "cost_est", "net_est_pb", "net_robust_pb"]]
