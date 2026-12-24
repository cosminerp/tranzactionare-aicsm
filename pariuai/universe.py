"""Piețele de studiu: în fiecare zi se adaugă o piață nouă, urmărită apoi permanent, oră de oră.
Nu se tranzacționează (nu există pe Kraken Futures); servesc ca informație: harta relațiilor caută singură dacă mișcarea
lor (aur, petrol, dolar, indici, acțiuni, monede de pe piața spot) vine ÎNAINTEA piețelor pe care le tranzacționăm.

Fără viitor: o bară dintr-o piață de studiu intră în calcul abia la bara Kraken de DUPĂ închiderea ei (o oră de siguranță,
pentru întârzierile de publicare)."""
import time

import numpy as np
import pandas as pd

H = 3_600_000

# ordinea în care intră (cele mai informative întâi); după ele urmează monedele de pe Kraken spot, după volum
YAHOO = [
    ("^GSPC", "S&P 500"), ("^IXIC", "Nasdaq"), ("^VIX", "VIX (frica pieței)"), ("DX-Y.NYB", "Dolarul (DXY)"),
    ("GC=F", "Aur"), ("CL=F", "Petrol WTI"), ("^TNX", "Dobânda SUA la 10 ani"), ("EURUSD=X", "EUR/USD"),
    ("JPY=X", "USD/JPY"), ("^N225", "Nikkei 225"), ("^GDAXI", "DAX"), ("^HSI", "Hang Seng"), ("NVDA", "Nvidia"),
    ("MSTR", "Strategy (MSTR)"), ("COIN", "Coinbase"), ("TSLA", "Tesla"), ("SI=F", "Argint"), ("HG=F", "Cupru"),
    ("NG=F", "Gaze naturale"), ("^RUT", "Russell 2000"), ("TLT", "Obligațiuni SUA 20 ani"), ("HYG", "Obligațiuni risc mare"),
    ("IBIT", "ETF Bitcoin (BlackRock)"), ("SMH", "Semiconductori"), ("XLF", "Bănci SUA"), ("GBPUSD=X", "GBP/USD"),
    ("AUDUSD=X", "AUD/USD"), ("^STOXX50E", "Euro Stoxx 50"), ("000001.SS", "Shanghai"), ("BZ=F", "Petrol Brent"),
]


class StudyUniverse:
    def __init__(self, store):
        self.store = store
        store.execute("""CREATE TABLE IF NOT EXISTS studiu_piete (symbol TEXT PRIMARY KEY, sursa TEXT, nume TEXT,
                         adaugat INTEGER, ultima INTEGER, eroare TEXT)""")
        store.execute("CREATE TABLE IF NOT EXISTS candles_studiu (symbol TEXT, ts INTEGER, c REAL, PRIMARY KEY (symbol, ts))")
        self._spot = None

    def symbols(self) -> list:
        return [r[0] for r in self.store.query("SELECT symbol FROM studiu_piete WHERE eroare IS NULL ORDER BY adaugat")]

    def listing(self) -> list:
        return [{"simbol": s, "sursa": src, "nume": n, "adaugat": a}
                for s, src, n, a in self.store.query("SELECT symbol, sursa, nume, adaugat FROM studiu_piete "
                                                     "WHERE eroare IS NULL ORDER BY adaugat DESC")]

    # ---------- surse ----------
    @staticmethod
    def _align(start_ms: np.ndarray, dur_ms: int) -> np.ndarray:
        """Bara Kraken în care valoarea e sigur cunoscută: cea care începe după închiderea barei-sursă (+ o oră)."""
        close = start_ms + dur_ms
        return (np.ceil(close / H) * H).astype(np.int64)

    def _yahoo(self, ticker: str, period: str = "180d") -> list:
        import yfinance as yf
        h = yf.Ticker(ticker).history(period=period, interval="1h", auto_adjust=True)
        if h is None or h.empty:
            return []
        idx = h.index.tz_convert("UTC") if h.index.tz is not None else h.index.tz_localize("UTC")
        # milisecunde indiferent de rezoluția indexului (pandas 3 / yfinance pot da secunde sau microsecunde, nu nanosecunde)
        start = np.asarray(idx.as_unit("ms").asi8, dtype=np.int64)
        ts = self._align(start, H)
        now = int(time.time() * 1000)
        ok = (start + H) <= now  # doar bare închise
        return [(ticker, int(t), float(c)) for t, c, k in zip(ts, h["Close"].values, ok) if k and c == c]

    def _kraken_spot(self, symbol: str, since: int = None) -> list:
        import ccxt
        if self._spot is None:
            self._spot = ccxt.kraken({"enableRateLimit": True, "timeout": 20000})
        rows = self._spot.fetch_ohlcv(symbol, "1h", since=since, limit=720)
        now = int(time.time() * 1000)
        out = []
        for r in rows:
            if r[0] + H <= now:
                out.append((f"spot:{symbol}", int(self._align(np.array([r[0]]), H)[0]), float(r[4])))
        return out

    def _spot_candidates(self, futures_bases: set) -> list:
        import ccxt
        if self._spot is None:
            self._spot = ccxt.kraken({"enableRateLimit": True, "timeout": 20000})
        mk = self._spot.load_markets()
        tick = self._spot.fetch_tickers()
        cands = []
        for sym, m in mk.items():
            if m.get("quote") != "USD" or not m.get("spot") or not m.get("active", True):
                continue
            base = (m.get("base") or "").upper()
            if base in futures_bases or base in ("USDT", "USDC", "DAI", "EUR", "GBP"):
                continue
            vol = float((tick.get(sym) or {}).get("quoteVolume") or 0)
            cands.append((vol, sym))
        return [s for v, s in sorted(cands, reverse=True) if v > 50_000]

    # ---------- o piață nouă pe zi ----------
    def add_next(self, futures_bases: set) -> str:
        have = {r[0] for r in self.store.query("SELECT symbol FROM studiu_piete")}
        queue = [("yahoo", t, n) for t, n in YAHOO if t not in have]
        if not queue:
            try:
                queue = [("kraken_spot", f"spot:{s}", f"{s} (Kraken spot)") for s in self._spot_candidates(futures_bases)
                         if f"spot:{s}" not in have]
            except Exception:
                queue = []
        for src, sym, name in queue[:3]:  # dacă o sursă nu răspunde, încearcă următoarea piață
            try:
                rows = self._yahoo(sym) if src == "yahoo" else self._kraken_spot(sym.split(":", 1)[1])
                if len(rows) < 100:
                    raise ValueError(f"doar {len(rows)} bare")
                self.store.executemany("INSERT OR REPLACE INTO candles_studiu VALUES (?,?,?)", rows)
                self.store.execute("INSERT OR REPLACE INTO studiu_piete VALUES (?,?,?,?,?,NULL)",
                                   (sym, src, name, int(time.time()), max(r[1] for r in rows)))
                return name
            except Exception as e:
                self.store.execute("INSERT OR REPLACE INTO studiu_piete VALUES (?,?,?,?,NULL,?)",
                                   (sym, src, name, int(time.time()), str(e)[:200]))
        return ""

    def update_all(self):
        """Ora de ora: ultimele bare pentru fiecare piață de studiu."""
        for sym, src, last in self.store.query("SELECT symbol, sursa, ultima FROM studiu_piete WHERE eroare IS NULL"):
            try:
                rows = self._yahoo(sym, "5d") if src == "yahoo" else self._kraken_spot(sym.split(":", 1)[1], (last or 0) - 3 * H)
                if rows:
                    self.store.executemany("INSERT OR REPLACE INTO candles_studiu VALUES (?,?,?)", rows)
                    self.store.execute("UPDATE studiu_piete SET ultima=? WHERE symbol=?", (max(r[1] for r in rows), sym))
            except Exception:
                continue
            time.sleep(0.5)
        self._sterge_vechi(int(time.time() * 1000) - 400 * 86400_000)

    def _sterge_vechi(self, limita: int) -> int:
        """Aceleași rânduri ca `DELETE … WHERE ts < limita`, dar cheia tabelului e (symbol, ts): ștergerea numai după `ts` citea
        tot tabelul cu lacătul și cu dreptul de scriere ținute, în fiecare oră. Acum: o citire, apoi numai piețele cu bare vechi."""
        n = 0
        for (sym,) in self.store.query("SELECT DISTINCT symbol FROM candles_studiu WHERE ts < ?", (int(limita),)):
            n += self.store.execute("DELETE FROM candles_studiu WHERE symbol IS ? AND ts < ?", (sym, int(limita))).rowcount
        return n

    def returns(self, index: pd.Index) -> pd.DataFrame:
        """Randamentele orare ale piețelor de studiu, aliniate pe barele Kraken (index = ts). Lipsă = NaN."""
        syms = self.symbols()
        if not syms or len(index) == 0:
            return pd.DataFrame(index=index)
        d = self.store.df("SELECT symbol, ts, c FROM candles_studiu WHERE ts >= ? AND ts <= ?",
                          (int(index.min()) - 3 * H, int(index.max())))
        d = d[d["symbol"].isin(syms)]
        if d.empty:
            return pd.DataFrame(index=index)
        piv = d.pivot_table(index="ts", columns="symbol", values="c", aggfunc="last").sort_index()
        piv = piv.reindex(piv.index.union(index)).ffill(limit=3)  # piețele închise (noaptea, weekend) nu se mișcă
        r = np.log(piv).diff().reindex(index)
        r.columns = [f"studiu:{c}" for c in r.columns]
        return r
