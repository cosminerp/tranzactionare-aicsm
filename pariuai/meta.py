"""Al doilea creier (meta-labeling, López de Prado): învață din PROPRIILE decizii ale AI-ului.
Pentru fiecare semnal din trecut știe dacă ar fi adus profit după costuri. Învață când primul creier are
dreptate și când greșește (în ce regim, la ce volatilitate, cu ce consens) și decide:
intru sau nu, și cât de mare să fie poziția."""
import time

import numpy as np
import pandas as pd

from .config import DATA_DIR

COLS = ["semnal_abs", "consens", "vol24", "atr_pct", "spread", "clasa_cod", "regim", "ora",
        "trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric", "acord_ml"]
MIN_SAMPLES = 3000


class MetaModel:
    def __init__(self, store):
        self.store = store
        store.execute("""CREATE TABLE IF NOT EXISTS jurnal_ai (
            ts INTEGER, symbol TEXT, semnal REAL, consens REAL, vol24 REAL, atr_pct REAL, spread REAL,
            clasa_cod REAL, regim REAL, ora REAL, trend REAL, revenire REAL, relatii REAL, stiri REAL, maestri REAL, ml REAL,
            kronos REAL, istoric REAL, price REAL, horizon INTEGER, realized REAL, evaluated INTEGER DEFAULT 0,
            PRIMARY KEY (ts, symbol))""")
        cols = {r[1] for r in store.query("PRAGMA table_info(jurnal_ai)")}
        if "maestri" not in cols:  # baza de date dintr-o versiune mai veche: adăugăm coloana, nu pierdem jurnalul
            store.execute("ALTER TABLE jurnal_ai ADD COLUMN maestri REAL DEFAULT 0")
        self.model = None
        self.active = False
        self.report = {}
        self._load()

    def _load(self):
        import pickle
        p = DATA_DIR / "meta.pkl"
        if p.exists():
            try:
                st = pickle.loads(p.read_bytes())
                self.model, self.active, self.report = st["model"], st["active"], st["report"]
            except Exception:
                pass

    def _save(self):
        import pickle
        p = DATA_DIR / "meta.pkl"
        tmp = p.with_suffix(".tmp")
        tmp.write_bytes(pickle.dumps({"model": self.model, "active": self.active, "report": self.report}))
        tmp.replace(p)

    @staticmethod
    def _frame(d: pd.DataFrame) -> pd.DataFrame:
        X = pd.DataFrame({
            "semnal_abs": d["semnal"].abs(), "consens": d["consens"], "vol24": d["vol24"], "atr_pct": d["atr_pct"],
            "spread": d["spread"], "clasa_cod": d["clasa_cod"], "regim": d["regim"], "ora": d["ora"]})
        sgn = np.sign(d["semnal"])
        for v in ("trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric"):
            X[v] = (d[v] if v in d else 0.0) * sgn  # cât de mult susține fiecare voce direcția aleasă
        X["acord_ml"] = (np.sign(d["ml"]) == sgn).astype(float)
        return X[COLS].astype(float)

    def log(self, decided: pd.DataFrame, regime, spreads: dict, horizon: int):
        rows = []
        for r in decided.itertuples(index=False):
            if abs(r.semnal) < 0.05:
                continue
            ts = int(r.ts)
            rows.append((ts, r.symbol, float(r.semnal), float(r.consens), float(r.vol24 or 0), float(r.atr_pct or 0),
                         float(spreads.get(r.symbol, 0.0005)), float({"crypto": 0, "actiuni": 1}.get(r.clasa, 2)),
                         float(regime if regime is not None else -1), float(pd.Timestamp(ts, unit="ms").hour),
                         float(r.trend), float(r.revenire), float(r.relatii), float(r.stiri), float(r.maestri), float(r.ml),
                         float(r.kronos), float(r.istoric), float(r.c), horizon))
        if rows:
            self.store.executemany("INSERT OR IGNORE INTO jurnal_ai (ts, symbol, semnal, consens, vol24, atr_pct, spread, "
                                   "clasa_cod, regim, ora, trend, revenire, relatii, stiri, maestri, ml, kronos, istoric, price, horizon) "
                                   "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)

    def evaluate(self, closes: dict, bar_ms: int):
        now = max((t for t, _ in closes.values()), default=0)
        pend = self.store.df("SELECT ts, symbol, horizon, price FROM jurnal_ai WHERE evaluated=0 AND ts + horizon * ? <= ?",
                             (bar_ms, now))
        upd = []
        for r in pend.itertuples(index=False):
            ser = closes.get(r.symbol)
            if ser is None:
                continue
            p1 = ser[1].get(int(r.ts + r.horizon * bar_ms))
            if p1 is not None and r.price:
                upd.append((float(np.log(p1 / r.price)), int(r.ts), r.symbol))
        if upd:
            self.store.executemany("UPDATE jurnal_ai SET realized=?, evaluated=1 WHERE ts=? AND symbol=?", upd)

    def train(self, horizon: int) -> dict:
        """Învață doar dacă are destule decizii proprii; se activează doar dacă îmbunătățește rezultatul pe date nevăzute."""
        import lightgbm as lgb
        from sklearn.metrics import roc_auc_score
        d = self.store.df("SELECT * FROM jurnal_ai WHERE evaluated=1 ORDER BY ts")
        if len(d) < MIN_SAMPLES or d["ts"].nunique() < 7 * 24:
            self.report = {"stare": f"adună decizii: {len(d)}/{MIN_SAMPLES}"}
            self._save()
            return self.report
        cost = 0.001 + d["spread"]
        net = np.sign(d["semnal"]) * d["realized"] - cost
        y = (net > 0).astype(int)
        X = self._frame(d)
        ts = np.sort(d["ts"].unique())
        cut = ts[int(len(ts) * 0.75)]
        bar = int(np.median(np.diff(ts))) if len(ts) > 1 else 3600_000
        tr = d["ts"] < cut - horizon * bar  # purjare
        te = d["ts"] >= cut
        params = dict(n_estimators=200, learning_rate=0.03, num_leaves=15, min_child_samples=100, subsample=0.8,
                      subsample_freq=1, colsample_bytree=0.8, reg_lambda=5.0, verbose=-1)
        m = lgb.LGBMClassifier(**params).fit(X[tr], y[tr])
        p = m.predict_proba(X[te])[:, 1]
        auc = float(roc_auc_score(y[te], p)) if y[te].nunique() > 1 else 0.5
        base = float(net[te].mean())
        taken = net[te][p >= 0.5]
        lift = float(taken.mean() - base) if len(taken) >= 30 else 0.0
        self.active = auc > 0.52 and lift > 0
        self.model = lgb.LGBMClassifier(**params).fit(X, y)
        self.report = {"stare": "activ" if self.active else "în probă (nu îmbunătățește încă)", "decizii": int(len(d)),
                       "auc": round(auc, 3), "castig_mediu_fara_pct": round(base * 100, 3),
                       "castig_mediu_cu_pct": round(float(taken.mean()) * 100, 3) if len(taken) else None,
                       "ts": int(time.time())}
        self._save()
        return self.report

    def size_multiplier(self, rows: pd.DataFrame) -> np.ndarray:
        """1.0 = mărime normală; 0 = nu intra. Fără model activ, nu schimbă nimic."""
        if not self.active or self.model is None or rows.empty:
            return np.ones(len(rows))
        p = self.model.predict_proba(self._frame(rows))[:, 1]
        return np.where(p < 0.5, 0.0, np.clip((p - 0.5) * 4 + 0.5, 0.5, 1.5))
