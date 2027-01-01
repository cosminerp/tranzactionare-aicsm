"""Memoria Dirijorului: `date/dirijor/dirijor.db` (SQLite, WAL), separată de memoria aplicației.
Tot ce vine dintr-un răspuns (textul, hotărârile, setările, ideile, lecțiile) intră într-o singură tranzacție: după o oprire bruscă e ori tot, ori nimic, deci nicio hotărâre nu se
aplică de două ori. `comenzi.json` se face mereu din baza asta; dacă fișierul lipsește sau a rămas în urmă, se scrie din nou."""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS mesaje (id INTEGER PRIMARY KEY AUTOINCREMENT, t REAL NOT NULL, cine TEXT NOT NULL, text TEXT NOT NULL, stare TEXT NOT NULL, apel INTEGER, incercari INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS mesaje_stare ON mesaje (stare);
CREATE TABLE IF NOT EXISTS hotarari (id INTEGER PRIMARY KEY AUTOINCREMENT, t REAL NOT NULL, cine TEXT NOT NULL, tip TEXT NOT NULL, valoare TEXT, ce TEXT NOT NULL, de_ce TEXT, gresit_daca TEXT,
  stare TEXT NOT NULL, motiv TEXT, apel INTEGER, cont_la REAL, viata INTEGER, reper_la REAL, cont_dupa REAL, viata_dupa INTEGER, reper_dupa REAL, masurat_la REAL);
CREATE INDEX IF NOT EXISTS hotarari_tip ON hotarari (tip, stare);
CREATE TABLE IF NOT EXISTS idei (id INTEGER PRIMARY KEY AUTOINCREMENT, t REAL NOT NULL, cine TEXT NOT NULL, titlu TEXT NOT NULL, text TEXT NOT NULL, stare TEXT NOT NULL, motiv TEXT, schimbat_la REAL NOT NULL,
  vazuta INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS lectii (id INTEGER PRIMARY KEY AUTOINCREMENT, t REAL NOT NULL, cine TEXT NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS apeluri (id INTEGER PRIMARY KEY AUTOINCREMENT, t REAL NOT NULL, fel TEXT NOT NULL, rezultat TEXT, consumat INTEGER NOT NULL DEFAULT 0, model TEXT, durata_s REAL, cost_estimat_usd REAL,
  intrare INTEGER, iesire INTEGER, nota TEXT);
CREATE INDEX IF NOT EXISTS apeluri_t ON apeluri (t);
CREATE TABLE IF NOT EXISTS setari (cheie TEXT PRIMARY KEY, valoare TEXT NOT NULL, fixat INTEGER NOT NULL DEFAULT 0, t REAL, cine TEXT);
CREATE TABLE IF NOT EXISTS rezerva (id INTEGER PRIMARY KEY AUTOINCREMENT, cod TEXT UNIQUE, nume TEXT NOT NULL, ce TEXT NOT NULL, de_ce_oprit TEXT, cifra TEXT, trezire TEXT, unde TEXT NOT NULL, verificat_la REAL, urmatoarea REAL,
  ultimul TEXT, istoric TEXT NOT NULL DEFAULT '[]', cheie TEXT, stare TEXT NOT NULL DEFAULT 'doarme', idee INTEGER, cine TEXT, oprita_la REAL);
CREATE TABLE IF NOT EXISTS simulari (id INTEGER PRIMARY KEY AUTOINCREMENT, t REAL NOT NULL, cine TEXT NOT NULL, nume TEXT NOT NULL, regula TEXT NOT NULL, cuvinte TEXT, de_ce TEXT, amprenta TEXT, stare TEXT NOT NULL, motiv TEXT, id_atelier TEXT,
  rezultat TEXT, gata_la REAL, vazuta INTEGER NOT NULL DEFAULT 0, idee INTEGER, hotarare INTEGER, rezerva INTEGER);
CREATE INDEX IF NOT EXISTS simulari_stare ON simulari (stare);
CREATE TABLE IF NOT EXISTS cutie (amprenta TEXT PRIMARY KEY, t REAL NOT NULL, fisier TEXT);
CREATE TABLE IF NOT EXISTS urme (t REAL PRIMARY KEY, cap INTEGER NOT NULL, date TEXT NOT NULL);
"""
SURSE = ("valuri", "binance", "btc_eth", "ora", "finantare", "trecut", "clasa")
IMPLICIT = {"indrazneala": 3, "piete_oprite": [], "piete_favorite": [], "campion": "automat", "viata_noua": 0, "capital_viata": 10000, "curajos_pornit": True, "creiere_pornit": True, "antrenare_cand": "inchisa", "ritm_ore": 6, "putere": "medie",
            "vii_max": 12, "surse": {k: True for k in SURSE}, "claude_pornit": True, "apeluri_max": 30, "nr": 0}


class Baza:
    """Un singur fișier, o singură legătură, un lacăt. `with baza:` = o tranzacție (se poate cuprinde una în alta; se confirmă cea din afară)."""
    SINCRON = "FULL"                                         # puține scrieri, dar fiecare e o hotărâre: rămâne și după o pană de curent (testele pun OFF, ca să fie iuți)

    def __init__(self, dosar):
        self.cale = Path(dosar) / "dirijor.db"
        self.cale.parent.mkdir(parents=True, exist_ok=True)
        self.lacat, self._adanc = threading.RLock(), 0
        self.c = sqlite3.connect(str(self.cale), timeout=10, isolation_level=None, check_same_thread=False)
        self.c.row_factory = sqlite3.Row
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.execute("PRAGMA synchronous=" + self.SINCRON)
        self.c.executescript(SCHEMA)
        self.c.execute("PRAGMA user_version=1")

    def __enter__(self):
        self.lacat.acquire()
        try:
            if self._adanc == 0:
                self.c.execute("BEGIN IMMEDIATE")
        except BaseException:
            self.lacat.release()
            raise
        self._adanc += 1
        return self

    def __exit__(self, tip, *_):
        self._adanc -= 1
        try:
            if self._adanc == 0:
                try:
                    self.c.execute("ROLLBACK" if tip else "COMMIT")
                except sqlite3.Error:
                    if self.c.in_transaction:                # disc plin sau bază ocupată: nu lăsăm tranzacția deschisă
                        self.c.execute("ROLLBACK")
                    raise
        finally:
            self.lacat.release()

    # ---------- citire și scriere ----------
    def randuri(self, sql, *p) -> list[dict]:
        with self.lacat:
            return [dict(r) for r in self.c.execute(sql, p).fetchall()]

    def rand(self, sql, *p) -> dict | None:
        with self.lacat:
            r = self.c.execute(sql, p).fetchone()
        return dict(r) if r else None

    def una(self, sql, *p):
        """Prima valoare a primului rând, sau None."""
        with self.lacat:
            r = self.c.execute(sql, p).fetchone()
        return r[0] if r else None

    def pune(self, sql, *p) -> int:
        with self.lacat:
            return self.c.execute(sql, p).lastrowid

    # ---------- setări ----------
    def setari(self) -> dict:
        d = json.loads(json.dumps(IMPLICIT))
        for r in self.randuri("SELECT cheie, valoare FROM setari"):
            d[r["cheie"]] = json.loads(r["valoare"])
        return d

    def ia(self, cheie, implicit=None):
        v = self.una("SELECT valoare FROM setari WHERE cheie=?", cheie)
        return json.loads(v) if v is not None else IMPLICIT.get(cheie, implicit)

    def seteaza(self, cheie, valoare, cine="aplicatia", t=0.0, fixat=None):
        """`fixat` None = rămâne cum era."""
        self.pune("INSERT INTO setari (cheie, valoare, fixat, t, cine) VALUES (?,?,?,?,?) ON CONFLICT (cheie) DO UPDATE SET valoare=excluded.valoare, t=excluded.t, cine=excluded.cine"
                  + ("" if fixat is None else ", fixat=excluded.fixat"), cheie, json.dumps(valoare, ensure_ascii=False), int(bool(fixat)), t, cine)

    def fixate(self) -> list[str]:
        return [r["cheie"] for r in self.randuri("SELECT cheie FROM setari WHERE fixat=1 ORDER BY cheie")]

    # ---------- discuție ----------
    def mesaj(self, cine, text, stare, t, apel=None) -> int:
        return self.pune("INSERT INTO mesaje (t, cine, text, stare, apel) VALUES (?,?,?,?,?)", t, cine, text, stare, apel)

    def inchide(self):
        with self.lacat:
            self.c.close()
