"""Memoria aplicației: SQLite (lumânări, știri, reacții la știri, predicții, tranzacții, capital)."""
import collections
import os
import sqlite3
import sys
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
CREATE INDEX IF NOT EXISTS ix_pred_ts ON predictions(ts);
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


class Lacat:
    """RLock-ul bazei de date, cu măsură: cine îl ține și cât (12.12.2026: interfața aștepta 30+ s după lacăt).
    Se comportă exact ca threading.RLock (with / acquire / release); în plus: `owner` (firul care îl ține) și ținerile
    lungi (≥ PRAG_S) cu locul din cod care a luat lacătul, într-o listă scurtă citită de /api/statie și de jurnal."""
    PRAG_S = 2.0

    def __init__(self):
        self._l = threading.RLock()
        self.owner = None
        self._adanc = 0
        self._t0 = 0.0
        self._loc = ""
        self.lungi = collections.deque(maxlen=50)
        self.asteptari = collections.deque(maxlen=50)
        self._de_raportat = []

    @staticmethod
    def _apelant():
        f = sys._getframe(2)
        while f is not None and (f.f_code.co_filename.endswith("store.py") or f.f_code.co_name in ("__enter__", "acquire")):
            f = f.f_back
        if f is None:
            return "?"
        return f"{os.path.basename(f.f_code.co_filename)}:{f.f_lineno} {f.f_code.co_name}"

    def acquire(self, blocking=True, timeout=-1):
        t = time.monotonic()
        ok = self._l.acquire(blocking, timeout)
        if ok:
            if self._adanc == 0:
                self.owner = threading.get_ident()
                self._t0 = time.monotonic()
                self._loc = self._apelant()
                w = self._t0 - t
                if w >= self.PRAG_S:
                    self.asteptari.append((time.time(), round(w, 2), self._loc))
            self._adanc += 1
        return ok

    def release(self):
        self._adanc -= 1
        if self._adanc == 0:
            d = time.monotonic() - self._t0
            if d >= self.PRAG_S:
                self.lungi.append((time.time(), round(d, 2), self._loc))
            self.owner = None
        self._l.release()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *a):
        self.release()

    def _is_owned(self):
        return self.owner == threading.get_ident()

    def locked(self):
        return self.owner is not None


class Store:
    PAGINI_WAL = 10_000            # 40 MB

    def __init__(self, path: Path = None):
        self.path = Path(path or DATA_DIR / "memorie.db")
        self._lock = Lacat()
        self._tl = threading.local()
        self._jurnal_simulare = None
        self.conn = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        self.conn.execute("PRAGMA journal_mode=WAL")
        # Mutarea jurnalului WAL în bază (după fiecare 1.000 de pagini, cu tot ce s-a adunat cât citea altcineva) cădea pe o scriere
        # oarecare de aici, cu lacătul ținut. Conexiunile fără lacăt o fac la 1.000 de pagini; aceasta numai dacă ele nu apucă.
        self.conn.execute(f"PRAGMA wal_autocheckpoint={self.PAGINI_WAL}")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # ---------- utilitare ----------
    # 24.12.2026. SQLite are un singur scriitor. Cât scrie altcineva (academia, rețelele, catalogul, pe conexiunile lor),
    # o scriere de aici aștepta până la 30 s CU lacătul aplicației ținut: toate firele, inclusiv verificarea stopurilor,
    # stăteau după ea, iar vina apărea la scrieri de un rând (`salveaza_spread_istoric`). Acum fiecare încercare ține
    # lacătul cel mult INCERCARE_MS; între încercări lacătul e liber. Așteptarea totală și eroarea finală rămân aceleași.
    INCERCARE_MS = 30
    PAUZA_MAX_S = 0.05

    def _scrie(self, operatie):
        """`operatie(conexiune)` + confirmarea ei. Se execută o singură dată: o încercare refuzată de SQLite n-a scris nimic."""
        inceput, pauza = time.monotonic(), 0.002
        while True:
            with self._lock:
                stop = getattr(self, "_in_stop_simulat", False)
                if stop or self._lock._adanc > 1:      # secțiune deja rezervată de apelant: exact ca înainte
                    rez = operatie(self.conn)
                    if not stop:
                        self.conn.commit()
                    return rez
                self._inchide_ramasa()
                asteptare = int(self.conn.execute("PRAGMA busy_timeout").fetchone()[0])
                self.conn.execute(f"PRAGMA busy_timeout={min(self.INCERCARE_MS, asteptare)}")
                try:
                    rez = operatie(self.conn)
                    self.conn.commit()
                    return rez
                except sqlite3.OperationalError as ex:
                    if getattr(ex, "sqlite_errorcode", 0) & 255 != sqlite3.SQLITE_BUSY:
                        self._inchide_ramasa()
                        raise
                    if self.conn.in_transaction:       # înainte rămânea deschisă și bloca și scrierile următoare
                        self.conn.rollback()
                    if (time.monotonic() - inceput) * 1000 >= asteptare:
                        raise
                except BaseException:                  # ex. cheie dublă: ce s-a scris până la ea se confirmă, ca înainte
                    self._inchide_ramasa()
                    raise
                finally:
                    self.conn.execute(f"PRAGMA busy_timeout={asteptare}")
            time.sleep(pauza)
            pauza = min(2 * pauza, self.PAUZA_MAX_S)

    def _inchide_ramasa(self):
        """O tranzacție rămasă deschisă pe conexiunea principală (scriere întreruptă de „database is locked”) fixează
        instantaneul la prima citire: orice scriere următoare e refuzată pe loc și stopurile simulate nu se mai pot executa
        (reprodus 24.12). Confirmarea ei e exact ce făcea până acum următoarea scriere reușită."""
        if self.conn.in_transaction:
            self.conn.commit()

    def scrie(self, operatie):
        """Mai multe instrucțiuni într-o singură tranzacție scurtă: `operatie(conexiune)`. Dacă baza e ocupată se reia de la capăt, deci
        operația nu are voie să schimbe nimic în afara bazei."""
        return self._scrie(operatie)

    def execute(self, sql, params=()):
        return self._scrie(lambda c: c.execute(sql, params))

    def incearca_stop_simulat(self, operatie):
        """Rezervă scrierea înainte de a modifica poziția. Nu așteaptă zeci de secunde."""
        if not self._lock.acquire(timeout=.015):
            return False
        try:
            if self.conn.in_transaction:
                if self._lock._adanc > 1:
                    return False
                self._inchide_ramasa()
            timeout = int(self.conn.execute("PRAGMA busy_timeout").fetchone()[0])
            self.conn.execute("PRAGMA busy_timeout=35")
            try:
                try:
                    self.conn.execute("BEGIN IMMEDIATE")
                except sqlite3.OperationalError as ex:
                    if getattr(ex,"sqlite_errorcode",0) & 255 in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):
                        return False
                    raise
                self._in_stop_simulat = True
                self._salvare_m32 = None
                try:
                    operatie()
                    if self._salvare_m32 is not None:
                        self._salvare_m32.pregateste()
                    self.conn.commit()
                except BaseException:
                    self.conn.rollback()
                    if self._salvare_m32 is not None:
                        self._salvare_m32.anuleaza()
                    raise
                else:
                    if self._salvare_m32 is not None:
                        self._salvare_m32.confirma()
                finally:
                    self._salvare_m32 = None
                    self._in_stop_simulat = False
                return True
            finally:
                self.conn.execute(f"PRAGMA busy_timeout={timeout}")
        finally:
            self._lock.release()

    def executemany(self, sql, rows):
        rows = rows if isinstance(rows, (list, tuple)) else list(rows)      # pregătirea rândurilor nu ține lacătul
        self._scrie(lambda c: c.executemany(sql, rows))

    LOT_SCRIERE = 500
    LOT_S = 0.05

    def scrie_loturi(self, sql, rows, lot: int = None) -> int:
        """Multe rânduri, în tranzacții scurte: între loturi pot trece stopurile și celelalte fire. Un lot se încheie după `lot` rânduri
        sau după LOT_S secunde, oricare vine întâi: cu alte fire ocupate, un rând poate costa de zeci de ori mai mult. Aceleași rânduri,
        în aceeași ordine, deci același conținut; numai pentru scrieri care se pot relua (INSERT OR IGNORE / REPLACE pe cheie)."""
        rows = rows if isinstance(rows, (list, tuple)) else list(rows)
        lot, i = int(lot or self.LOT_SCRIERE), 0
        while i < len(rows):
            if i:
                time.sleep(0.001)
            i += self._scrie(lambda c, de_la=i: self._un_lot(c, sql, rows, de_la, lot))
        return len(rows)

    def _un_lot(self, c, sql, rows, de_la: int, lot: int) -> int:
        scrise, inceput = 0, time.monotonic()

        def pe_rand():
            nonlocal scrise
            for r in rows[de_la:de_la + lot]:
                yield r
                scrise += 1                                 # se ajunge aici după ce rândul a fost scris
                if time.monotonic() - inceput > self.LOT_S:
                    return
        c.executemany(sql, pe_rand())
        return scrise

    # 13.12.2026: citirile pe conexiune separată NUMAI în firele paginii (cererile web și încălzitorul cache-ului). Bucla
    # motorului și firele de fundal rămân pe conexiunea principală, ca înainte de 12.12: pe conexiunea separată, o citire
    # mare (`daily`, `uf_relatii`) a ținut bucla ore întregi (stivele paznicului, 02:39 și 03:58).
    # 13.12 seara: și firul reacțiilor la știri (citește 400 de zile de lumânări, ~2 mil. rânduri): sub lacăt ținea baza până la
    # 279 s (paznicul, 21:28) și bucla rata stopurile. Firul doar citește lumânările; scrierile lui merg tot pe lacăt.
    PREFIXE_FIRE_CITIRE = ("AnyIO worker", "web-cache", "pariuai-reactii", "analiza-piete", "control-pozitii", "pariuai-stiri",
                            "statistici-monitor", "pariuai-antrenare-minut", "pariuai-academie-periodica",
                            # 24.12: firele fără nume citeau cu lacătul comun ținut (cotațiile orare, piețele de studiu, istoricul zilnic)
                            "istoric15-", "piete-studiu", "rutina-zilnica", "spread-orar", "antrenare-creier")

    @classmethod
    def _fir_de_citire(cls) -> bool:
        return threading.current_thread().name.startswith(cls.PREFIXE_FIRE_CITIRE)

    def _conexiune_fir(self):
        c = getattr(self._tl, "c", None)
        if c is None:
            try:
                c = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
                c.execute("PRAGMA query_only = 1")
            except sqlite3.Error:
                return None
            self._tl.c = c
        return c

    def _citire(self):
        """Conexiunea de citire a firului curent (numai citire, WAL: vede tot ce s-a confirmat, fără să aștepte lacătul
        scrierilor). None = citirea trebuie să meargă pe conexiunea principală, sub lacăt (ca înainte):
        - firul curent ține lacătul (poate citi propriile scrieri neconfirmate);
        - nimeni nu ține lacătul, dar conexiunea principală are o tranzacție deschisă (scriere fără lacăt, neconfirmată)."""
        if not self._fir_de_citire():
            return None
        own = self._lock.owner
        if own == threading.get_ident():
            return None
        if own is None and self.conn.in_transaction:
            return None
        if str(self.path) == ":memory:":
            return None
        return self._conexiune_fir()

    def conexiune_citire(self):
        """Conexiunea de citire a firului curent pentru rapoarte care doar citesc (fără lacăt); None = nu există
        (bază în memorie / firul ține deja lacătul): apelantul folosește conexiunea principală sub lacăt."""
        if self._lock.owner == threading.get_ident() or str(self.path) == ":memory:" or not self._fir_de_citire():
            return None
        return self._conexiune_fir()

    def query(self, sql, params=()) -> list:
        c = self._citire()
        if c is not None and sql.lstrip()[:6].upper() in ("SELECT", "WITH S", "WITH R", "PRAGMA", "EXPLAI"):
            try:
                return c.execute(sql, params).fetchall()
            except sqlite3.OperationalError:
                pass                     # schema nouă / bază blocată: varianta sigură, sub lacăt
        with self._lock:
            return self.conn.execute(sql, params).fetchall()

    def df(self, sql, params=()) -> pd.DataFrame:
        c = self._citire()
        if c is not None and sql.lstrip()[:6].upper() in ("SELECT", "WITH S", "WITH R"):
            try:
                return pd.read_sql_query(sql, c, params=params)
            except Exception:            # noqa: BLE001 — varianta sigură, sub lacăt
                pass
        with self._lock:
            return pd.read_sql_query(sql, self.conn, params=params)

    def log(self, msg: str, level: str = "info"):
        rand = (int(time.time()), level, msg)
        if self._jurnal_simulare is None:
            self.execute("INSERT INTO log VALUES (?,?,?)", rand)
        else:
            # Un diagnostic despre baza ocupată nu trebuie să blocheze din nou motorul.
            self._jurnal_simulare.append(rand)
        try:
            print(time.strftime("%H:%M:%S"), level.upper(), msg, flush=True)
        except (OSError,ValueError):
            pass

    def goleste_jurnal_simulare(self):
        # Un singur consumator. Nu scoatem nimic înainte de confirmarea salvării.
        q = self._jurnal_simulare
        if not q:
            return
        lot = list(q)[:100]
        from contextlib import closing
        with closing(sqlite3.connect(self.path,timeout=.1)) as db, db:
            db.executemany("INSERT INTO log VALUES (?,?,?)",lot)
        for rand in lot:
            if q and q[0] is rand:
                q.popleft()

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
