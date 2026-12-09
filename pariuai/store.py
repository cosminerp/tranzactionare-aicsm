"""Memoria aplicației: SQLite (lumânări, știri, reacții la știri, predicții, tranzacții, capital)."""
import sqlite3
import threading
import time
from pathlib import Path

import pandas as pd

from .config import DATA_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS candles (
  symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL,
  PRIMARY KEY (symbol, ts));
CREATE TABLE IF NOT EXISTS news (
  id TEXT PRIMARY KEY, ts INTEGER, title TEXT, source TEXT, url TEXT,
  symbols TEXT, sentiment REAL, category TEXT, importance REAL,
  avail_ts INTEGER, received_ts INTEGER);
CREATE TABLE IF NOT EXISTS reactions (
  news_id TEXT, symbol TEXT, category TEXT, sent_sign INTEGER, asset_class TEXT,
  r1 REAL, r24 REAL, r168 REAL, PRIMARY KEY (news_id, symbol));
CREATE TABLE IF NOT EXISTS predictions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, symbol TEXT, voice TEXT,
  horizon INTEGER, signal REAL, expected REAL, price REAL,
  realized REAL, evaluated INTEGER DEFAULT 0, regime INTEGER DEFAULT -1);
CREATE INDEX IF NOT EXISTS ix_pred_eval ON predictions(evaluated, ts);
CREATE TABLE IF NOT EXISTS trades (
  id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, side TEXT, size REAL,
  leverage REAL, entry_ts INTEGER, entry REAL, stop REAL, target REAL,
  exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT);
CREATE TABLE IF NOT EXISTS equity (ts INTEGER, mode TEXT, equity REAL, PRIMARY KEY (ts, mode));
CREATE TABLE IF NOT EXISTS models (
  version INTEGER PRIMARY KEY, ts INTEGER, status TEXT, auc REAL, sharpe REAL,
  dsr REAL, trials INTEGER, n_rows INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS log (ts INTEGER, level TEXT, msg TEXT);
CREATE TABLE IF NOT EXISTS funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));
CREATE TABLE IF NOT EXISTS inregistrari (ts INTEGER, symbol TEXT, last REAL, mark REAL, spread REAL, funding REAL,
  oi REAL, vol24 REAL, PRIMARY KEY (ts, symbol));
CREATE TABLE IF NOT EXISTS intentii (id TEXT PRIMARY KEY, ts INTEGER, symbol TEXT, side TEXT, amount REAL, type TEXT,
  price REAL, status TEXT, info TEXT);
"""


class Store:
    def __init__(self, path: Path = None):
        self.path = Path(path or DATA_DIR / "memorie.db")
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # ---------- utilitare ----------
    def execute(self, sql, params=()):
        with self._lock:
            cur = self.conn.execute(sql, params)
            self.conn.commit()
            return cur

    def executemany(self, sql, rows):
        with self._lock:
            self.conn.executemany(sql, rows)
            self.conn.commit()

    def query(self, sql, params=()) -> list:
        with self._lock:
            return self.conn.execute(sql, params).fetchall()

    def df(self, sql, params=()) -> pd.DataFrame:
        with self._lock:
            return pd.read_sql_query(sql, self.conn, params=params)

    def log(self, msg: str, level: str = "info"):
        self.execute("INSERT INTO log VALUES (?,?,?)", (int(time.time()), level, msg))
        print(time.strftime("%H:%M:%S"), level.upper(), msg, flush=True)

    # ---------- lumânări ----------
    def save_candles(self, symbol: str, rows: list):
        if rows:
            self.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)",
                             [(symbol, int(r[0]), r[1], r[2], r[3], r[4], r[5] or 0.0) for r in rows])

    def last_candle_ts(self, symbol: str):
        r = self.query("SELECT MAX(ts) FROM candles WHERE symbol=?", (symbol,))
        return r[0][0] if r and r[0][0] else None

    def candles(self, symbol: str = None, since_ts: int = None) -> pd.DataFrame:
        sql = "SELECT symbol, ts, o, h, l, c, v FROM candles"
        cond, params = [], []
        if symbol:
            cond.append("symbol=?"); params.append(symbol)
        if since_ts:
            cond.append("ts>=?"); params.append(int(since_ts))
        if cond:
            sql += " WHERE " + " AND ".join(cond)
        sql += " ORDER BY symbol, ts"
        return self.df(sql, params)
