"""`date/curajos/curajos.db` (SQLite): umplerile, tranzacțiile, viețile, zilele și starea din care se repornește. Tot ce ține de aceeași clipă se scrie într-o singură tranzacție a bazei:
după o oprire bruscă lipsesc cel mult ultimele secunde, nimic nu apare de două ori.

Pe viu scrie un fir separat (`Disc`): un disc ocupat (teste, antivirus, copii de siguranță) poate ține o scriere și secunde întregi, iar în buclă atât ar sta pe loc și ordinele. Bucla îi dă un lot gata făcut, din
care nu se mai schimbă nimic; ce se strânge până termină intră în lotul următor. Un lot care nu s-a putut scrie se întoarce și pleacă iar, cu ce s-a mai adunat."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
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


def scrie_fisier(cale: Path, text: str) -> bool:
    """Fișier temporar + înlocuire, cu câteva reîncercări (pe Windows cineva îl poate citi chiar atunci). False: pe disc a rămas cel vechi."""
    tmp = cale.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    for i in range(6):
        try:
            os.replace(tmp, cale)
            return True
        except PermissionError:
            time.sleep(0.02 * (i + 1))
    return False


class Lot:
    """Ce se scrie într-o singură tranzacție a bazei, plus fișierele: `intai` înaintea ei (fișele piețelor: o poziție scrisă are mereu piața ei pe disc), `apoi` după ce a reușit (starea pentru ecran)."""

    def __init__(self, reg, stari, stoc):
        self.randuri, self.tranz, self.puse, self.sterse, self.stoc = reg.randuri, reg.tranz, reg.puse, reg.sterse, list(stoc)
        self.stari = {**self.puse, **{k: reg.text(v) for k, v in (stari or {}).items()}}
        self.tranzactii = [(c, u["nr"], u["viata"], u["t"], u["jucator"], u["piata"], u["sens"], u["ce"], u["pret"], u["usd"], u["net"], u["cum"], u["siguranta_pct"], u["levier"], u["risc_pct"], u["orizont_s"],
                            u["de_ce"]) for (c, _n), u in self.tranz.items()]
        self.intai, self.apoi = ({n: x for n, x in reg.fisiere.items() if (n in INTAI) == ce} for ce in (True, False))

    def gol(self) -> bool:
        return not (self.randuri or self.tranz or self.stari or self.stoc or self.sterse)


class Disc(threading.Thread):
    """Firul care scrie, cu legătura lui la bază. Un singur lot odată: `gata` e aprins cât nu are nimic de făcut."""

    def __init__(self, reg):
        super().__init__(name="curajos-disc", daemon=True)
        self.reg, self.lot, self.eroare, self.greseli = reg, None, None, []
        self._treaba, self.gata = threading.Event(), threading.Event()
        self.gata.set()
        self.ms = self.ms_max = 0                            # cât a ținut ultima scriere și cea mai lungă

    def da(self, lot):
        self.lot = lot
        self.gata.clear()
        self._treaba.set()

    def run(self):
        c = None
        while True:
            self._treaba.wait()
            self._treaba.clear()
            if self.lot is None:
                break
            a = time.monotonic()
            try:
                c = c or self.reg.leaga()
                self.reg.scrie_lot(c, self.lot, self.greseli)
                self.lot = None
            except Exception as e:  # noqa: BLE001 — ajunge în buclă; lotul se întoarce tot acolo
                self.eroare = e
            self.ms = round(1000 * (time.monotonic() - a))
            self.ms_max = max(self.ms_max, self.ms)
            self.gata.set()
        if c is not None:
            c.close()


INTAI = ("fise.json",)


class Registru:
    def __init__(self, dosar):
        self.cale = Path(dosar) / "curajos.db"
        self.cale.parent.mkdir(parents=True, exist_ok=True)
        self.c = self.leaga()                                # legătura buclei: citește oricând; scrie numai cât firul nu merge
        self.c.executescript(SCHEMA)
        self.randuri: dict = {}                              # tabel -> rânduri în așteptare
        self.tranz: dict = {}                                # (cont, nr) -> tranzacția, care se mai poate schimba 2 secunde
        self.puse: dict = {}                                 # cheie -> starea (text) dată cu `pune`, nescrisă încă
        self.sterse: list = []                               # [(SQL, argumente)]: ștergerile, înaintea rândurilor din același lot
        self.fisiere: dict = {}                              # nume -> text, tot pentru lotul următor
        self.neinlocuite: dict = {}                          # nume -> de câte ori la rând nu s-a putut înlocui fișierul
        self.fir: Disc | None = None
        self.istorie = 0                                     # de câte ori s-au scris zile sau vieți: ecranul le citește din nou

    def leaga(self):
        c = sqlite3.connect(str(self.cale), timeout=20, isolation_level=None)
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        return c

    @staticmethod
    def text(val) -> str:
        return json.dumps(val, ensure_ascii=False, default=numar)

    # ---------- stare ----------
    def _pe_drum(self) -> list:
        """Loturile care nu sunt încă sigur în bază, cel mai nou întâi."""
        lot = self.fir.lot if self.fir is not None else None
        return [self] if lot is None else [self, lot]

    def ia(self, cheie, implicit=None):
        for x in self._pe_drum():
            if cheie in x.puse:
                return json.loads(x.puse[cheie])
        r = self.c.execute("SELECT valoare FROM stare WHERE cheie=?", (cheie,)).fetchone()
        return json.loads(r[0]) if r else implicit

    def pune(self, cheie, val):
        if self.fir is not None:
            self.puse[cheie] = self.text(val)
        else:
            self.c.execute("INSERT OR REPLACE INTO stare VALUES (?,?)", (cheie, self.text(val)))

    def sterge(self, tabel, conditie, *a):
        x = (f"DELETE FROM {tabel} WHERE {conditie}", a)
        if self.fir is not None:
            self.sterse.append(x)
        else:
            self.c.execute(*x)

    def stocul(self, cont) -> list:
        """[(piața, poziția, vechimea, banii)] ale unui cont pe hârtie; niciunul dacă tocmai a fost uitat."""
        if any(a == (cont,) and " stoc " in sql for x in self._pe_drum() for sql, a in x.sterse):
            return []
        return self.c.execute("SELECT piata, poz, t_poz, date FROM stoc WHERE cont=?", (cont,)).fetchall()

    # ---------- rânduri în așteptare ----------
    def adauga(self, tabel, *rand):
        self.randuri.setdefault(tabel, []).append(rand)

    def eveniment(self, t, fel, text=""):
        self.adauga("evenimente", int(t), fel, str(text)[:600])

    def fisier(self, nume, text):
        """Un fișier din dosarul contului: pe loc sau, cât merge firul, odată cu lotul următor."""
        if self.fir is not None:
            self.fisiere[nume] = text
        else:
            scrie_fisier(self.cale.with_name(nume), text)

    # ---------- scrierea ----------
    def scrie(self, stari: dict | None = None, stoc=()) -> list:
        """O singură tranzacție: rândurile noi, stocurile umbrelor atinse și stările (cheie -> valoare). Dacă merge firul, el o face; altfel, pe loc. Întoarce fișierele care nu s-au putut scrie: [(numele, eroarea)]."""
        lot, L = Lot(self, stari, stoc), []
        if self.fir is None:
            self.scrie_lot(self.c, lot, L)                   # dacă aruncă, tot ce aștepta rămâne în așteptare
        self.randuri, self.tranz, self.puse, self.sterse, self.fisiere = {}, {}, {}, [], {}
        if self.fir is not None:
            self.fir.da(lot)
        return L

    def scrie_lot(self, c, lot: Lot, greseli: list):
        self._fisierele(lot.intai, greseli)
        if not lot.gol():
            c.execute("BEGIN IMMEDIATE")
            try:
                for x in lot.sterse:
                    c.execute(*x)
                for tabel, L in lot.randuri.items():
                    c.executemany(f"INSERT OR REPLACE INTO {tabel} VALUES ({','.join('?' * len(L[0]))})", L)
                if lot.tranzactii:
                    c.executemany(f"INSERT OR REPLACE INTO tranzactii VALUES ({','.join('?' * len(lot.tranzactii[0]))})", lot.tranzactii)
                if lot.stoc:
                    c.executemany("INSERT OR REPLACE INTO stoc VALUES (?,?,?,?,?)", lot.stoc)
                if lot.stari:
                    c.executemany("INSERT OR REPLACE INTO stare VALUES (?,?)", list(lot.stari.items()))
                c.execute("COMMIT")
            except BaseException:
                if c.in_transaction:
                    c.execute("ROLLBACK")
                raise
            self.istorie += "zile" in lot.randuri or "vieti" in lot.randuri
        self._fisierele(lot.apoi, greseli)

    def _fisierele(self, L: dict, greseli: list):
        for nume, text in L.items():
            try:
                if scrie_fisier(self.cale.with_name(nume), text):
                    self.neinlocuite.pop(nume, None)
                    continue
                n = self.neinlocuite[nume] = self.neinlocuite.get(nume, 0) + 1
                if n >= 2:                                   # o dată se poate întâmpla (cineva îl citea); de la a doua oară la rând, ce se vede pe ecran e vechi
                    greseli.append((nume, PermissionError(f"nu s-a putut înlocui de {n} ori la rând; pe disc a rămas cel vechi")))
            except OSError as e:
                greseli.append((nume, e))

    # ---------- firul ----------
    def porneste_firul(self):
        self.fir = Disc(self)
        self.fir.start()

    def liber(self) -> bool:
        return self.fir is None or self.fir.gata.is_set()

    def culege(self) -> tuple:
        """Ce a ieșit din ultimul lot: (eroarea bazei sau None, [(fișierul, eroarea)]). Un lot nescris se pune la loc, înaintea celor adunate între timp."""
        f = self.fir
        if f is None:
            return None, []
        e, lot, L = f.eroare, f.lot, f.greseli[:]
        f.greseli.clear()
        f.eroare = f.lot = None
        if e is not None:
            for tabel, x in lot.randuri.items():
                self.randuri[tabel] = x + self.randuri.get(tabel, [])
            self.tranz, self.puse, self.sterse = {**lot.tranz, **self.tranz}, {**lot.puse, **self.puse}, lot.sterse + self.sterse
            self.fisiere = {**lot.intai, **self.fisiere}
        return e, L

    def opreste_firul(self, rabdare_s=60.0) -> tuple:
        """Așteaptă lotul din lucru și oprește firul; de acum bucla scrie singură. Întoarce ce spune `culege`."""
        f = self.fir
        if f is None:
            return None, []
        if not f.gata.wait(rabdare_s):
            self.fir = None
            raise TimeoutError(f"discul nu a răspuns în {rabdare_s:g} s")
        r, fisiere = self.culege(), self.fisiere
        f._treaba.set()
        f.join(10)
        self.fir, self.fisiere = None, {}
        for nume, text in fisiere.items():
            try:
                self.fisier(nume, text)
            except OSError as e:
                r[1].append((nume, e))
        return r

    def curata(self, acum_s: int):
        """O dată pe zi, numai amănuntele mai vechi de 60 de zile: umplerile una câte una și minutele dintre ore. Istoricul rămâne pentru totdeauna: zilele, viețile, tranzacțiile întregi, ce s-a întâmplat și valoarea contului la fiecare oră."""
        lim = acum_s - PASTREAZA_ZILE * 86400
        for tabel, unitate in (("umpleri_umbre", 1000), ("umpleri", 1000), ("reteta_umpleri", 1000), ("casier_minute", 1)):
            self.sterge(tabel, "t<?", lim * unitate)
        self.sterge("minute", "t<? AND t%3600!=0", lim)

    def inchide(self):
        self.opreste_firul()
        self.c.close()
