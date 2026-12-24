"""Memoria lungă: 15 ani de piețe (zilnic) + macro (dobânzi, VIX, dolar, stres de credit).
Învață cum s-au mișcat piețele în regimuri diferite (2011-2026: QE, 2018, COVID, inflația 2022, AI 2023-2026)
și dă AI-ului o a șasea voce: direcția probabilă pe 5 zile pentru fiecare piață Kraken cu istoric lung."""
import io
import math
import sqlite3
import time
from contextlib import closing, nullcontext
from pathlib import Path

import numpy as np
import pandas as pd
import requests

START = "2011-01-01"
CONTEXT = {"^GSPC": "S&P 500", "^IXIC": "Nasdaq", "^VIX": "VIX", "GC=F": "aur", "CL=F": "petrol",
           "DX-Y.NYB": "dolar", "^TNX": "dobândă 10 ani"}
FRED = {"VIXCLS": "vix", "DGS10": "y10", "DGS2": "y2", "T10Y2Y": "curba", "DFF": "fed",
        "DTWEXBGS": "dolar", "BAMLH0A0HYM2": "credit", "T10YIE": "inflatie_asteptata"}
STOCK_MAP = {"SPY": "SPY", "QQQ": "QQQ", "GLD": "GLD", "AAPL": "AAPL", "NVDA": "NVDA", "TSLA": "TSLA",
             "GOOGL": "GOOGL", "GOOG": "GOOGL", "MSFT": "MSFT", "AMZN": "AMZN", "META": "META", "MSTR": "MSTR",
             "HOOD": "HOOD", "COIN": "COIN", "CRCL": "CRCL", "NFLX": "NFLX", "AMD": "AMD", "PLTR": "PLTR"}
FEATS = ["d1", "d5", "d20", "d60", "d120", "d250", "dvol20", "dvol60", "ma50", "ma200", "dd250", "drsi",
         "m_vix", "m_vix_ch", "m_y10_ch", "m_curba", "m_fed_ch", "m_dolar_ch", "m_credit", "m_credit_ch",
         "m_infl", "spx20", "btc20", "e_crypto",
         "dbrk20", "dbrk55", "dtsm250", "dtsm60", "xs_d20", "xs_d120"]
HORIZON = 5


def yahoo_for(base: str, clasa: str):
    b = base.upper()
    if clasa == "crypto":
        b = {"XBT": "BTC"}.get(b, b)
        return f"{b}-USD"
    core = b[:-1] if b.endswith("X") and b[:-1] in STOCK_MAP else b
    return STOCK_MAP.get(core)


class LongMemory:
    def __init__(self, store):
        self.store = store
        store.execute("CREATE TABLE IF NOT EXISTS daily (ticker TEXT, d TEXT, o REAL, h REAL, l REAL, c REAL, v REAL, "
                      "PRIMARY KEY (ticker, d))")
        store.execute("CREATE TABLE IF NOT EXISTS macro (serie TEXT, d TEXT, val REAL, PRIMARY KEY (serie, d))")
        store.execute("CREATE TABLE IF NOT EXISTS macro_sursa (serie TEXT PRIMARY KEY, sursa TEXT)")  # fed / yahoo
        self.model = None
        self.iso = None        # calibrare pe anii nevăzuți: un model fără putere de predicție dă semnale aproape de 0
        self.report = {}
        self.signals = {}      # simbol Kraken -> semnal -1..1 (direcție probabilă pe 5 zile)
        self.stress = 0.0      # 0..1, cât de tensionată e piața acum față de ultimii 15 ani
        self.last_update = 0
        self._load()

    def _load(self):
        import pickle
        from .config import DATA_DIR
        p = DATA_DIR / "memorie_lunga.pkl"
        if p.exists():
            try:
                st = pickle.loads(p.read_bytes())
                # model vechi (alte trăsături sau fără calibrare): se reînvață, nu se folosește greșit
                if st.get("feats") == FEATS and st.get("iso") is not None:
                    self.model, self.report, self.iso = st["model"], st["report"], st["iso"]
            except Exception:
                pass

    def _save(self):
        import pickle
        from .config import DATA_DIR
        p = DATA_DIR / "memorie_lunga.pkl"
        tmp = p.with_suffix(".tmp")
        tmp.write_bytes(pickle.dumps({"model": self.model, "report": self.report, "feats": FEATS, "iso": self.iso}))
        tmp.replace(p)

    # ---------- descărcare ----------
    def download_yahoo(self, tickers: list, progress=None):
        import yfinance as yf
        done = 0
        for t in tickers:
            last = self.store.query("SELECT MAX(d) FROM daily WHERE ticker=?", (t,))[0][0]
            start = (pd.Timestamp(last) - pd.Timedelta(days=10)).strftime("%Y-%m-%d") if last else START
            for attempt in range(3):
                try:
                    h = yf.Ticker(t).history(start=start, interval="1d", auto_adjust=True)
                    if h is not None and not h.empty:
                        rows = [(t, idx.strftime("%Y-%m-%d"), float(r["Open"]), float(r["High"]), float(r["Low"]),
                                 float(r["Close"]), float(r.get("Volume", 0) or 0)) for idx, r in h.iterrows()]
                        self.store.scrie_loturi("INSERT OR REPLACE INTO daily VALUES (?,?,?,?,?,?,?)", rows)
                    break
                except Exception:
                    time.sleep(5 * (attempt + 1))  # Yahoo limitează cererile prea dese
            done += 1
            if progress:
                progress(done, len(tickers))
            time.sleep(1.0)

    def _serie_macro(self, sid, rows, sursa):
        """Publică o serie și sursa atomic. Pregătirea nu blochează scrierile motorului."""
        if not rows or any(k != sid for k, _, _ in rows):
            raise ValueError("serie macro incompletă")
        path = getattr(self.store, "path", None)
        separat = path is not None and str(path) != ":memory:"
        conexiune = (closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=rw", uri=True, timeout=15))
                     if separat else nullcontext(self.store.conn))
        with (nullcontext() if separat else self.store._lock), conexiune as c:
            if c.in_transaction:
                raise RuntimeError("tranzacție deja deschisă")
            with c:
                c.execute("CREATE TEMP TABLE IF NOT EXISTS lot_macro(d TEXT PRIMARY KEY, val REAL) WITHOUT ROWID")
                c.execute("DELETE FROM temp.lot_macro")
                c.executemany("INSERT OR REPLACE INTO temp.lot_macro VALUES (?,?)", ((d, v) for _, d, v in rows))
            # Diferența se calculează în SQLite. Nu rescriem 15 ani când s-a schimbat o zi.
            with c:
                c.execute("BEGIN IMMEDIATE")
                c.execute("DELETE FROM macro WHERE serie=? AND d NOT IN (SELECT d FROM temp.lot_macro)", (sid,))
                c.execute("""INSERT INTO macro(serie,d,val) SELECT ?,d,val FROM temp.lot_macro WHERE 1
                             ON CONFLICT(serie,d) DO UPDATE SET val=excluded.val WHERE macro.val IS NOT excluded.val""", (sid,))
                c.execute("""INSERT INTO macro_sursa VALUES (?,?) ON CONFLICT(serie) DO UPDATE SET sursa=excluded.sursa
                             WHERE macro_sursa.sursa IS NOT excluded.sursa""", (sid, sursa))

    def download_fred(self) -> dict:
        """Seriile macro de la Fed. Întoarce {serie: motiv} pentru cele care nu au putut fi descărcate
        (înainte eșecul era tăcut: tabelul macro rămânea gol și regulile care depind de el nu funcționau)."""
        failed = {}
        for sid in FRED:
            try:
                r = requests.get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}", timeout=60,
                                 headers={"User-Agent": "Mozilla/5.0 PariuAI"})
                r.raise_for_status()
                df = pd.read_csv(io.StringIO(r.text))
                dcol = df.columns[0]
                if sid not in df.columns:
                    raise ValueError(f"răspuns neașteptat ({', '.join(map(str, df.columns[:3]))})")
                df = df[df[dcol].astype(str) >= START]
                vals = pd.to_numeric(df[sid], errors="coerce")
                rows = [(sid, str(d)[:10], float(v)) for d, v in zip(df[dcol], vals) if v == v]
                if not rows:
                    raise ValueError("nicio valoare")
                self._serie_macro(sid, rows, "fed")
            except Exception as e:
                failed[sid] = str(e)[:120]
                self.fallback_macro_yahoo(sid)
                continue
            time.sleep(0.5)
        return failed

    # serie Fed -> serie Yahoo pe aceeași scară (VIX și dobânda la 10 ani: identice ca nivel; dolarul: DXY în loc de
    # indicele larg al Fed, folosit doar ca variație procentuală, deci comparabil)
    YAHOO_PENTRU_FRED = {"VIXCLS": "^VIX", "DGS10": "^TNX", "DTWEXBGS": "DX-Y.NYB"}

    def fallback_macro_yahoo(self, sid: str) -> int:
        """Când Fed nu răspunde, VIX, dobânda la 10 ani și dolarul se iau din istoricul Yahoo deja descărcat.
        O serie nu amestecă niciodată sursele (DXY și indicele Fed au niveluri diferite): datele Fed recente
        se păstrează; altfel seria e înlocuită integral cu cea din Yahoo."""
        t = self.YAHOO_PENTRU_FRED.get(sid)
        if not t:
            return 0
        rows = self.store.query("SELECT d, c FROM daily WHERE ticker=? AND c IS NOT NULL ORDER BY d", (t,))
        if not rows:
            return 0
        src = self.store.query("SELECT sursa FROM macro_sursa WHERE serie=?", (sid,))
        last = self.store.query("SELECT MAX(d) FROM macro WHERE serie=?", (sid,))[0][0]
        if src and src[0][0] == "fed" and last and pd.Timestamp(last) >= pd.Timestamp.now("UTC").tz_localize(None) - pd.Timedelta(days=7):
            return 0
        self._serie_macro(sid, [(sid, d, float(c)) for d, c in rows], "yahoo")
        return len(rows)

    # ---------- trăsături zilnice ----------
    def _panel(self):
        from .kraken_public_m31 import istoric_local
        d = istoric_local(self.store, "zilnice")
        if d.empty:
            return None
        d["d"] = pd.to_datetime(d["d"])
        C = d.pivot_table(index="d", columns="ticker", values="c").sort_index()
        m = istoric_local(self.store, "macro")
        M = None
        if not m.empty:
            m["d"] = pd.to_datetime(m["d"])
            M = m.pivot_table(index="d", columns="serie", values="val").sort_index()
            # macro publicat a doua zi: folosim valoarea de IERI ca să nu vedem viitorul
            M = M.reindex(C.index.union(M.index)).ffill().shift(1).reindex(C.index)
        return C, M

    def features(self, with_target=True) -> pd.DataFrame:
        """Fiecare piață își calculează indicatorii pe propriile zile de tranzacționare (acțiunile nu au weekend,
        crypto are), apoi totul se aliniază pe calendar. Macro: valoarea de IERI (publicată după închidere)."""
        P = self._panel()
        if P is None:
            return pd.DataFrame()
        C, M = P
        parts = []
        spx = btc = None
        per = {}
        for t in C.columns:
            c = C[t].dropna()
            if len(c) < 60:
                continue
            lc = np.log(c); r = lc.diff()
            f = pd.DataFrame(index=c.index)
            for n in (1, 5, 20, 60, 120, 250):
                f[f"d{n}"] = lc.diff(n)
            f["dvol20"] = r.rolling(20, min_periods=10).std()
            f["dvol60"] = r.rolling(60, min_periods=30).std()
            f["ma50"] = c / c.rolling(50, min_periods=25).mean() - 1
            f["ma200"] = c / c.rolling(200, min_periods=100).mean() - 1
            f["dd250"] = c / c.rolling(250, min_periods=60).max() - 1
            dd = c.diff()
            up = dd.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
            dn = (-dd.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
            f["drsi"] = 1 - 1 / (1 + up / dn.replace(0, np.nan))
            # maeștrii, pe zile: Turtles (canal 20/55 de zile), AQR (momentum 12 luni raportat la volatilitate)
            for n in (20, 55):
                hi, lo = c.rolling(n, min_periods=n).max().shift(1), c.rolling(n, min_periods=n).min().shift(1)
                f[f"dbrk{n}"] = ((c > hi).astype(float) - (c < lo).astype(float)).where(hi.notna())
            f["dtsm250"] = f["d250"] / (f["dvol60"] * math.sqrt(250))
            f["dtsm60"] = f["d60"] / (f["dvol60"] * math.sqrt(60))
            if with_target:
                f["fwd"] = lc.shift(-HORIZON) - lc  # următoarele 5 zile de tranzacționare ale pieței respective
                f["fwd_n"] = f["fwd"] / (f["dvol20"] * math.sqrt(HORIZON))
            f["c"] = c
            f["e_crypto"] = float(t.endswith("-USD"))
            per[t] = f
        if not per:
            return pd.DataFrame()
        if "^GSPC" in per:
            spx = per["^GSPC"]["d20"]
        if "BTC-USD" in per:
            btc = per["BTC-USD"]["d20"]
        cal = C.index
        # momentum relativ (Jegadeesh-Titman): locul fiecărei piețe între toate, pe 1 și 6 luni, în aceeași zi
        for k in ("d20", "d120"):
            R = pd.DataFrame({t: f[k] for t, f in per.items()}).reindex(cal).rank(axis=1, pct=True)
            for t, f in per.items():
                f[f"xs_{k}"] = R[t].reindex(f.index)
        macro = pd.DataFrame(index=cal)
        if M is not None:
            g = lambda k: M[k] if k in M else pd.Series(np.nan, index=cal)
            macro["m_vix"] = g("VIXCLS"); macro["m_vix_ch"] = g("VIXCLS").diff(20)
            macro["m_y10_ch"] = g("DGS10").diff(20); macro["m_curba"] = g("T10Y2Y")
            macro["m_fed_ch"] = g("DFF").diff(60); macro["m_dolar_ch"] = np.log(g("DTWEXBGS")).diff(20)
            macro["m_credit"] = g("BAMLH0A0HYM2"); macro["m_credit_ch"] = g("BAMLH0A0HYM2").diff(20)
            macro["m_infl"] = g("T10YIE")
        for k in ("m_vix", "m_vix_ch", "m_y10_ch", "m_curba", "m_fed_ch", "m_dolar_ch", "m_credit", "m_credit_ch", "m_infl"):
            if k not in macro:
                macro[k] = np.nan
        # S&P și BTC: ultima valoare cunoscută la acea dată (în weekend, S&P rămâne cea de vineri)
        macro["spx20"] = spx.reindex(cal).ffill() if spx is not None else np.nan
        macro["btc20"] = btc.reindex(cal).ffill() if btc is not None else np.nan
        for t, f in per.items():
            if t in ("^VIX", "^TNX"):
                continue
            f = f.join(macro, how="left")
            f["ticker"] = t
            parts.append(f.reset_index().rename(columns={"index": "d", f.index.name or "d": "d"}))
        df = pd.concat(parts, ignore_index=True)
        return df.replace([np.inf, -np.inf], np.nan)

    # ---------- învățare walk-forward pe 15 ani ----------
    def train(self) -> dict:
        import lightgbm as lgb
        from sklearn.metrics import roc_auc_score
        from .brain import deflated_sharpe, sharpe
        df = self.features(True).dropna(subset=["fwd", "fwd_n", "dvol20"])
        if len(df) < 5000:
            return {"ok": False, "motiv": f"istoric insuficient ({len(df)} zile x piețe)"}
        params = dict(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=300, subsample=0.7,
                      subsample_freq=1, colsample_bytree=0.7, reg_lambda=10.0, verbose=-1)
        X, y = df[FEATS].astype(float), (df["fwd"] > 0).astype(int)
        w = df["fwd_n"].abs().clip(0, 3) + 0.1
        years = sorted(df["d"].dt.year.unique())
        first_test = years[0] + 4  # primii 4 ani doar învață
        oos = pd.Series(np.nan, index=df.index)
        for yr in [y_ for y_ in years if y_ >= first_test]:
            tr = df["d"] < pd.Timestamp(f"{yr}-01-01") - pd.Timedelta(days=HORIZON + 2)  # purjare
            te = df["d"].dt.year == yr
            if tr.sum() < 3000 or te.sum() < 100:
                continue
            m = lgb.LGBMClassifier(**params); m.fit(X[tr], y[tr], sample_weight=w[tr])
            oos[te] = m.predict_proba(X[te])[:, 1]
        mask = oos.notna()
        sub = df[mask].copy()
        sub["p"] = oos[mask]
        sub["pos"] = np.where((sub["p"] - 0.5).abs() > 0.03, np.sign(sub["p"] - 0.5), 0)
        sub["pnl"] = sub["pos"] * sub["fwd"] - sub["pos"].abs() * 0.001
        per_year = []
        for yr, g in sub.groupby(sub["d"].dt.year):
            days = g[g["d"].isin(np.sort(g["d"].unique())[::HORIZON])]
            rets = days[days["pos"] != 0].groupby("d")["pnl"].mean()
            per_year.append({"an": int(yr), "directie_corecta_pct": round(100 * float(((g["p"] > 0.5) == (g["fwd"] > 0)).mean()), 1),
                             "randament_strategie_pct": round(100 * float(rets.sum()), 1)})
        sample = sub[sub["d"].isin(np.sort(sub["d"].unique())[::HORIZON])]
        port = sample[sample["pos"] != 0].groupby("d")["pnl"].mean().values
        sr = sharpe(port)
        # calibrare pe predicțiile din anii nevăzuți (ca la experții creierului): AUC 0,50 => semnal aproape 0
        from sklearn.isotonic import IsotonicRegression
        self.iso = IsotonicRegression(y_min=0.02, y_max=0.98, out_of_bounds="clip").fit(
            oos[mask].values, y[mask].values, sample_weight=w[mask].values)
        self.model = lgb.LGBMClassifier(**params); self.model.fit(X, y, sample_weight=w)
        imp = sorted(zip(FEATS, self.model.feature_importances_), key=lambda t: -t[1])[:8]
        self.report = {"ok": True, "ani": f"{years[0]}-{years[-1]}", "piete": int(df['ticker'].nunique()),
                       "auc": round(float(roc_auc_score(y[mask], oos[mask])), 3), "sharpe": round(sr, 3),
                       "ne_noroc_pct": round(100 * deflated_sharpe(sr, port, 3, 0.0), 0), "pe_ani": per_year,
                       "conteaza_cel_mai_mult": [k for k, _ in imp], "ts": int(time.time())}
        self._save()
        return self.report

    # ---------- semnale pentru azi ----------
    def refresh_signals(self, markets: list):
        if self.model is None:
            return
        df = self.features(False)
        if df.empty:
            return
        last = df.sort_values("d").groupby("ticker").tail(1)
        last = last[last["d"] >= last["d"].max() - pd.Timedelta(days=4)]
        p = self.model.predict_proba(last[FEATS].astype(float))[:, 1]
        if self.iso is not None:
            p = self.iso.predict(p)
        by_ticker = dict(zip(last["ticker"], np.clip((2 * p - 1) * 2.5, -1, 1)))
        out = {}
        btc = by_ticker.get("BTC-USD", 0.0); spy = by_ticker.get("SPY", by_ticker.get("^GSPC", 0.0))
        for m in markets:
            t = yahoo_for(m["base"], m["clasa"])
            if t in by_ticker:
                out[m["symbol"]] = float(by_ticker[t])
            elif m["clasa"] == "crypto":
                out[m["symbol"]] = 0.5 * float(btc)  # altcoin fără istoric lung: jumătate din semnalul BTC
            else:
                out[m["symbol"]] = 0.5 * float(spy)
        self.signals = out
        # stresul pieței: unde e VIX și spread-ul de credit acum față de ultimii 15 ani
        m = self.store.df("SELECT serie, d, val FROM macro WHERE serie IN ('VIXCLS','BAMLH0A0HYM2') ORDER BY d")
        if not m.empty:
            pct = []
            for sid, g in m.groupby("serie"):
                v = g["val"].values
                pct.append(float((v < v[-1]).mean()))
            self.stress = float(np.mean(pct))
        self.last_update = time.time()

    def risk_scale(self) -> float:
        """Când tensiunea e în top 10% din ultimii 15 ani (ca în 2020 sau 2022), riscul scade."""
        return 0.6 if self.stress >= 0.9 else 1.0

    def tickers_for(self, markets: list) -> list:
        ts = set(CONTEXT) | {"BTC-USD", "ETH-USD", "SPY", "QQQ", "GLD"}
        for m in markets:
            t = yahoo_for(m["base"], m["clasa"])
            if t:
                ts.add(t)
        # păstrăm crypto doar pentru monedele mari (altfel prea multe cereri la Yahoo)
        majors = {"BTC", "ETH", "SOL", "XRP", "DOGE", "ADA", "LTC", "LINK", "AVAX", "DOT", "BCH", "XLM", "TRX",
                  "UNI", "ATOM", "ETC", "FIL", "NEAR", "APT", "SUI", "TON", "SHIB", "PEPE", "AAVE", "XMR"}
        return sorted(t for t in ts if not t.endswith("-USD") or t[:-4] in majors)

    def status(self) -> dict:
        return {"raport": self.report, "stres_piata_pct": round(self.stress * 100), "piete_cu_semnal": len(self.signals),
                "actualizat": int(self.last_update)}
