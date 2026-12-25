"""Registrul probei: `plasa.db` (SQLite, separat de memoria aplicației). Umplerile și poziția de după ele se scriu în aceeași tranzacție,
deci după o oprire bruscă registrul e întreg: cel mult ultimele secunde lipsesc cu totul, nimic nu apare de două ori."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .conturi import Stoc

SCHEMA = """
CREATE TABLE IF NOT EXISTS umpleri (cont TEXT NOT NULL, nr INTEGER NOT NULL, piata TEXT NOT NULL, t INTEGER NOT NULL, sens INTEGER NOT NULL, fel INTEGER NOT NULL, inchide INTEGER NOT NULL,
  pret REAL NOT NULL, cant REAL NOT NULL, usd REAL NOT NULL, comision REAL NOT NULL, poz_dupa REAL NOT NULL, marcaj REAL, bid REAL, ask REAL, reper TEXT, k REAL,
  PRIMARY KEY (cont, nr)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS umpleri_t ON umpleri (t);
CREATE TABLE IF NOT EXISTS stoc (cont TEXT NOT NULL, piata TEXT NOT NULL, poz REAL NOT NULL, t_poz REAL NOT NULL, date TEXT NOT NULL, PRIMARY KEY (cont, piata)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS zile (zi TEXT NOT NULL, cont TEXT NOT NULL, piata TEXT NOT NULL, k REAL, activ INTEGER, net REAL NOT NULL, comision REAL, finantare REAL, rulaj REAL, umpleri INTEGER,
  poz_usd REAL, PRIMARY KEY (zi, cont, piata)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS acoperire (zi TEXT NOT NULL, piata TEXT NOT NULL, ms_total INTEGER, ms_fara_date INTEGER, S REAL, sigma REAL, adv REAL, reper TEXT, resincronizari INTEGER,
  valuri INTEGER, valuri_la_cel_mai_bun INTEGER, valuri_abatere_pb REAL, PRIMARY KEY (zi, piata)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ore (ora INTEGER NOT NULL, cont TEXT NOT NULL, net REAL, umpleri INTEGER, mesaje INTEGER, max_10s INTEGER, ferestre INTEGER, peste INTEGER, lot_max_10s INTEGER,
  lot_peste INTEGER, respinse INTEGER, PRIMARY KEY (ora, cont)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS minute (t INTEGER NOT NULL, cont TEXT NOT NULL, net REAL NOT NULL, poz_usd REAL, net_usd REAL, PRIMARY KEY (t, cont)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS marimi (t INTEGER NOT NULL, piata TEXT NOT NULL, S REAL, sigma REAL, baza REAL, afara INTEGER, PRIMARY KEY (t, piata)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS alegeri (zi TEXT NOT NULL, piata TEXT NOT NULL, k REAL, scor REAL, loc INTEGER, activ INTEGER, PRIMARY KEY (zi, piata)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pasi (piata TEXT PRIMARY KEY, pas REAL NOT NULL, lot REAL);
CREATE TABLE IF NOT EXISTS evenimente (t INTEGER NOT NULL, fel TEXT NOT NULL, text TEXT);
CREATE TABLE IF NOT EXISTS stare (cheie TEXT PRIMARY KEY, valoare TEXT);
"""


class Registru:
    def __init__(self, dosar):
        self.cale = Path(dosar) / "plasa.db"
        self.cale.parent.mkdir(parents=True, exist_ok=True)
        self.c = sqlite3.connect(str(self.cale), timeout=20, isolation_level=None)
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.execute("PRAGMA synchronous=NORMAL")
        self.c.executescript(SCHEMA)
        self.umpleri: list = []                              # rânduri în așteptare, scrise împreună cu stocul
        self.evenimente: list = []

    # ---------- stare ----------
    def ia(self, cheie, implicit=None):
        r = self.c.execute("SELECT valoare FROM stare WHERE cheie=?", (cheie,)).fetchone()
        return json.loads(r[0]) if r else implicit

    def pune(self, cheie, val):
        self.c.execute("INSERT OR REPLACE INTO stare VALUES (?,?)", (cheie, json.dumps(val, ensure_ascii=False)))

    def eveniment(self, t, fel, text=""):
        self.evenimente.append((int(t), fel, text[:400]))

    # ---------- scriere ----------
    def scrie(self, conturi, extra=None):
        """O singură tranzacție: umplerile noi, stocul piețelor atinse și numărătorile."""
        murdare = [(c, pf, s) for c in conturi for pf, s in c.stoc.items() if s.murdar]
        if not (self.umpleri or self.evenimente or murdare or extra):
            return 0
        self.c.execute("BEGIN IMMEDIATE")
        try:
            n = len(self.umpleri)
            if n:
                self.c.executemany("INSERT INTO umpleri VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", self.umpleri)
            if self.evenimente:
                self.c.executemany("INSERT INTO evenimente VALUES (?,?,?)", self.evenimente)
            for c, pf, s in murdare:
                x = c.motor.P[pf]
                self.c.execute("INSERT OR REPLACE INTO stoc VALUES (?,?,?,?,?)", (c.nume, pf, x.poz, float(x.t_poz), json.dumps([getattr(s, k) for k in Stoc.CAMPURI])))
            for c in conturi:
                self.pune("cont_" + c.nume, {"nr": c.nr, "oprit": c.oprit, "respinse": c.respinse, "fel_mesaje": c.fel_mesaje, "zi_mesaje": c.zi_mesaje})
            for k, v in (extra or {}).items():
                self.pune(k, v)
            self.c.execute("COMMIT")
        except BaseException:
            self.c.execute("ROLLBACK")
            raise
        self.umpleri.clear()
        self.evenimente.clear()
        for _c, _pf, s in murdare:
            s.murdar = False
        return n

    def incarca(self, cont) -> bool:
        """Reia un cont de unde a rămas: pozițiile, banii, numerele. Ordinele deschise nu se reiau (la oprire s-ar fi retras)."""
        d = self.ia("cont_" + cont.nume)
        if not d:
            return False
        cont.nr, cont.oprit, cont.respinse = d["nr"], d.get("oprit"), d.get("respinse", 0)
        cont.fel_mesaje.update(d.get("fel_mesaje") or {})
        cont.zi_mesaje = d.get("zi_mesaje", 0)
        for pf, poz, t_poz, date in self.c.execute("SELECT piata, poz, t_poz, date FROM stoc WHERE cont=?", (cont.nume,)):
            if pf not in cont.stoc:
                continue
            x, s = cont.motor.P[pf], cont.stoc[pf]
            x.poz, x.t_poz = poz, t_poz
            for k, v in zip(Stoc.CAMPURI, json.loads(date)):
                setattr(s, k, v)
        if cont.oprit:
            cont.motor.deschide = False
        return True

    def inchide(self):
        self.c.close()


def citire(dosar):
    """Legătură numai de citire, pentru verdict și pentru ecran."""
    c = sqlite3.connect((Path(dosar) / "plasa.db").resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
    c.row_factory = sqlite3.Row
    return c
