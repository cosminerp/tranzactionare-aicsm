"""`date/curajos/curajos.db` (SQLite): umplerile, tranzacțiile, viețile, zilele și starea din care se repornește. Tot ce ține de aceeași clipă se scrie într-o singură tranzacție a bazei:
după o oprire bruscă lipsesc cel mult ultimele secunde, nimic nu apare de două ori."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS umpleri (cont TEXT NOT NULL, nr INTEGER NOT NULL, viata INTEGER, jucator TEXT, piata TEXT, t INTEGER, sens INTEGER, cum INTEGER, pret REAL, cant REAL, usd REAL, comision REAL,
  net REAL, poz_dupa REAL, marcaj REAL, bid REAL, ask REAL, PRIMARY KEY (cont, nr)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS umpleri_t ON umpleri (t);
CREATE TABLE IF NOT EXISTS tranzactii (cont TEXT NOT NULL, nr INTEGER NOT NULL, viata INTEGER, t INTEGER, jucator TEXT, piata TEXT, sens INTEGER, ce TEXT, pret REAL, usd REAL, net REAL, cum INTEGER,
  siguranta_pct REAL, levier REAL, risc_pct REAL, orizont_s REAL, de_ce TEXT, PRIMARY KEY (cont, nr)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS tranzactii_t ON tranzactii (t);
CREATE TABLE IF NOT EXISTS oportunitati (cont TEXT NOT NULL, nr INTEGER NOT NULL, viata INTEGER, jucator TEXT, piata TEXT, sens INTEGER, ceruta_la INTEGER, deschisa_la INTEGER, inchisa_la INTEGER, usd REAL,
  levier REAL, siguranta_pct REAL, risc_pct REAL, mu_pb REAL, sd_pb REAL, orizont_s REAL, stop_pb REAL, tinta_pb REAL, net_usd REAL, net_pb REAL, alunecare_pb REAL, motiv TEXT, taiat_de TEXT, de_ce TEXT,
  PRIMARY KEY (cont, nr)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pozitii_inchise (cont TEXT NOT NULL, nr INTEGER NOT NULL, viata INTEGER, jucator TEXT, piata TEXT, sens INTEGER, deschisa_la INTEGER, inchisa_la INTEGER, siguranta_pct REAL,
  net REAL, PRIMARY KEY (cont, nr)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS umpleri_umbre (cont TEXT NOT NULL, nr INTEGER NOT NULL, piata TEXT, t INTEGER, sens INTEGER, fel INTEGER, inchide INTEGER, pret REAL, cant REAL, marcaj REAL, PRIMARY KEY (cont, nr)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS umpleri_umbre_t ON umpleri_umbre (t);
CREATE TABLE IF NOT EXISTS stoc (cont TEXT NOT NULL, piata TEXT NOT NULL, poz REAL NOT NULL, t_poz REAL NOT NULL, date TEXT NOT NULL, PRIMARY KEY (cont, piata)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS zile_umbre (zi TEXT NOT NULL, cont TEXT NOT NULL, piata TEXT NOT NULL, net REAL, umpleri INTEGER, rulaj REAL, comision REAL, finantare REAL, PRIMARY KEY (zi, cont, piata)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS zile_motoare (zi TEXT NOT NULL, cont TEXT NOT NULL, jucator TEXT NOT NULL, date TEXT NOT NULL, PRIMARY KEY (zi, cont, jucator)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS casier_minute (t INTEGER NOT NULL, cont TEXT NOT NULL, date TEXT, PRIMARY KEY (t, cont)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS zile (zi TEXT NOT NULL, cont TEXT NOT NULL, jucator TEXT NOT NULL, net REAL, net_pct REAL, tranzactii INTEGER, rulaj REAL, valoare REAL, PRIMARY KEY (zi, cont, jucator)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS acoperire (zi TEXT NOT NULL, piata TEXT NOT NULL, ms_total INTEGER, ms_fara_date INTEGER, S REAL, sigma REAL, adv REAL, PRIMARY KEY (zi, piata)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS alegeri (zi TEXT NOT NULL, piata TEXT NOT NULL, k REAL, scor REAL, loc INTEGER, activ INTEGER, PRIMARY KEY (zi, piata)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS minute (t INTEGER NOT NULL, cont TEXT NOT NULL, valoare REAL, intrat REAL, tranzactii INTEGER, rulaj REAL, brut REAL, net REAL, marja REAL, PRIMARY KEY (t, cont)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS vieti (cont TEXT NOT NULL, nr INTEGER NOT NULL, de_la INTEGER, pana_la INTEGER, maxim REAL, final REAL, motiv TEXT, lectie TEXT, autopsie TEXT, PRIMARY KEY (cont, nr)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS gemeni (nr INTEGER PRIMARY KEY, t_semnal INTEGER, t_intrare INTEGER, t_iesire INTEGER, p INTEGER, abatere_pb REAL, asteptat_pb REAL, cost_pb REAL, a0 REAL, b0 REAL, a1 REAL, b1 REAL,
  comision REAL, finantare REAL, net_usd REAL, net_pb REAL, motiv TEXT, de_ce TEXT);
CREATE TABLE IF NOT EXISTS deblocari (id TEXT PRIMARY KEY, piata TEXT, data TEXT, procent REAL, usd REAL, t_semnal INTEGER, t_intrare INTEGER, t_iesire INTEGER, intarziere_s INTEGER, picioare TEXT,
  comision REAL, finantare REAL, net_usd REAL, net_pct REAL, motiv TEXT, de_ce TEXT) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS reteta_umpleri (cont TEXT NOT NULL, nr INTEGER NOT NULL, t INTEGER, piata TEXT, sens INTEGER, conduce TEXT, cu INTEGER, mu_pb REAL, varsta_s REAL, asteapta INTEGER, la_pb REAL,
  PRIMARY KEY (cont, nr)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS reteta_zile (zi TEXT NOT NULL, cont TEXT NOT NULL, piata TEXT NOT NULL, conduce TEXT NOT NULL, cu INTEGER NOT NULL, net REAL, umpleri INTEGER, PRIMARY KEY (zi, cont, piata, conduce, cu)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS reteta_perechi (zi TEXT NOT NULL, pereche TEXT NOT NULL, cu REAL, fara REAL, umpleri_cu INTEGER, umpleri_fara INTEGER, intreaga INTEGER, PRIMARY KEY (zi, pereche)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS evenimente (t INTEGER NOT NULL, fel TEXT NOT NULL, text TEXT);
CREATE TABLE IF NOT EXISTS stare (cheie TEXT PRIMARY KEY, valoare TEXT);
"""
PASTREAZA_ZILE = 60


def numar(x):
    """Pentru `json.dumps(default=…)`: un număr numpy scăpat într-o stare se scrie ca numărul lui. O scriere care pică se repetă la nesfârșit și contul nu mai ajunge deloc pe disc."""
    if hasattr(x, "tolist"):
        return x.tolist()
    raise TypeError(f"{type(x).__name__} nu se poate scrie")


class Registru:
    def __init__(self, dosar):
        self.cale = Path(dosar) / "curajos.db"
        self.cale.parent.mkdir(parents=True, exist_ok=True)
        self.c = sqlite3.connect(str(self.cale), timeout=20, isolation_level=None)
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.execute("PRAGMA synchronous=NORMAL")
        self.c.executescript(SCHEMA)
        self.randuri: dict = {}                              # tabel -> rânduri în așteptare
        self.tranz: dict = {}                                # (cont, nr) -> tranzacția, care se mai poate schimba 2 secunde

    # ---------- stare ----------
    def ia(self, cheie, implicit=None):
        r = self.c.execute("SELECT valoare FROM stare WHERE cheie=?", (cheie,)).fetchone()
        return json.loads(r[0]) if r else implicit

    def pune(self, cheie, val):
        self.c.execute("INSERT OR REPLACE INTO stare VALUES (?,?)", (cheie, json.dumps(val, ensure_ascii=False, default=numar)))

    # ---------- rânduri în așteptare ----------
    def adauga(self, tabel, *rand):
        self.randuri.setdefault(tabel, []).append(rand)

    def eveniment(self, t, fel, text=""):
        self.adauga("evenimente", int(t), fel, str(text)[:600])

    def scrie(self, stari: dict | None = None, stoc=()):
        """O singură tranzacție: rândurile noi, stocurile umbrelor atinse și stările (cheie -> valoare)."""
        if not (self.randuri or self.tranz or stari or stoc):
            return
        self.c.execute("BEGIN IMMEDIATE")
        try:
            for tabel, L in self.randuri.items():
                self.c.executemany(f"INSERT OR REPLACE INTO {tabel} VALUES ({','.join('?' * len(L[0]))})", L)
            if self.tranz:
                self.c.executemany("INSERT OR REPLACE INTO tranzactii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                   [(c, u["nr"], u["viata"], u["t"], u["jucator"], u["piata"], u["sens"], u["ce"], u["pret"], u["usd"], u["net"], u["cum"], u["siguranta_pct"], u["levier"], u["risc_pct"],
                                     u["orizont_s"], u["de_ce"]) for (c, _n), u in self.tranz.items()])
            if stoc:
                self.c.executemany("INSERT OR REPLACE INTO stoc VALUES (?,?,?,?,?)", stoc)
            for k, v in (stari or {}).items():
                self.pune(k, v)
            self.c.execute("COMMIT")
        except BaseException:
            self.c.execute("ROLLBACK")
            raise
        self.randuri.clear()
        self.tranz.clear()

    def curata(self, acum_s: int):
        """O dată pe zi: umplerile și minutele mai vechi de 60 de zile nu mai folosesc la nimic (zilele, viețile și tranzacțiile rămân)."""
        lim = acum_s - PASTREAZA_ZILE * 86400
        for tabel, unitate in (("umpleri_umbre", 1000), ("umpleri", 1000), ("reteta_umpleri", 1000), ("evenimente", 1000), ("minute", 1), ("casier_minute", 1)):
            self.c.execute(f"DELETE FROM {tabel} WHERE t<?", (lim * unitate,))

    def inchide(self):
        self.c.close()
