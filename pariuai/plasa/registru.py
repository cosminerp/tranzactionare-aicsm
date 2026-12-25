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
CREATE TABLE IF NOT EXISTS numaratori (nr INTEGER PRIMARY KEY, de_la INTEGER, pana_la INTEGER, in_calcul INTEGER NOT NULL, net REAL, umpleri INTEGER, motiv TEXT);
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

    # ---------- numărătoarea ----------
    def numaratoare(self, nr: int, motiv: str, t: int) -> dict:
        """A câta numărătoare a zilelor cere protocolul. Dacă e una nouă, conturile și umbrele încep de la zero acum, iar ce a fost înainte rămâne în bază, neschimbat, la conturile cu „@1”
        (`cont@1`, `k1@1`…), cu un rând în tabelul `numaratori` care spune că nu intră în calcul și de ce. O singură tranzacție: ori se face toată, ori deloc. Întoarce {nr, de_la (ms)}."""
        acum = self.ia("numaratoare")
        g = self.ia("general")
        if acum is None:
            acum = {"nr": 1, "de_la": (g or {}).get("pornit_la") or t} if g else {"nr": nr, "de_la": t}
        if acum["nr"] >= nr:
            if self.ia("numaratoare") is None:
                self.pune("numaratoare", acum)
            self.c.execute("INSERT OR IGNORE INTO numaratori VALUES (?,?,NULL,1,NULL,NULL,NULL)", (acum["nr"], acum["de_la"]))
            return acum
        v = acum["nr"]
        self.c.execute("BEGIN IMMEDIATE")
        try:
            net = self.c.execute("SELECT net FROM minute WHERE cont='cont' ORDER BY t DESC LIMIT 1").fetchone()
            n = self.c.execute("SELECT COUNT(*) FROM umpleri WHERE cont='cont'").fetchone()[0]
            for tabel in ("umpleri", "stoc", "zile", "ore", "minute"):
                self.c.execute(f"UPDATE {tabel} SET cont = cont || ? WHERE instr(cont, '@') = 0", (f"@{v}",))
            self.c.execute("UPDATE stare SET cheie = cheie || ? WHERE instr(cheie, '@') = 0 AND (cheie = 'general' OR substr(cheie, 1, 5) = 'cont_')", (f"@{v}",))
            self.c.execute("INSERT OR REPLACE INTO numaratori VALUES (?,?,?,0,?,?,?)", (v, acum["de_la"], t, net[0] if net else None, n, motiv))
            self.c.execute("INSERT OR REPLACE INTO numaratori VALUES (?,?,NULL,1,NULL,NULL,NULL)", (nr, t))
            self.c.execute("INSERT INTO evenimente VALUES (?,?,?)", (t, "numaratoare", f"numărătoarea {nr} începe de la zero; numărătoarea {v} rămâne în bază, neluată în calcul: {motiv}"[:400]))
            acum = {"nr": nr, "de_la": t}
            self.pune("numaratoare", acum)
            self.c.execute("COMMIT")
        except BaseException:
            self.c.execute("ROLLBACK")
            raise
        return acum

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
