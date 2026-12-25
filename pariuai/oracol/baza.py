"""`date/oracol/oracol.db` (SQLite, WAL): tot ce a aflat colectorul, cu două ore: `t_produs` (când s-a întâmplat) și `t_aflat` (când am aflat noi). Timpul e în secunde epoch.

- `evenimente`: lucruri care s-au întâmplat. Același lucru nu intră de două ori (`amprenta`); o corectură e un rând nou. Nimic nu se rescrie în urmă.
- `serii` (serie, piata, t_aflat, t_produs, valoare): cifrele zilelor recente. Dedesubt stau strâns: `nume` ține perechea (serie, piață), `cifre` ține valorile. O valoare neschimbată nu se mai scrie,
  dar cel puțin o dată pe oră se scrie oricum: de aceea o valoare e bună până la următoarea.
- `pachete`: aceleași cifre, comprimate pe zile (din a treia zi în urmă), de vreo zece ori mai mici. Se răresc cu timpul: ce s-a scris la minut rămâne la minut 14 zile, apoi la 5 minute; după
  180 de zile rămâne câte o cifră pe zi, mereu. `citire.py` le citește pe amândouă la fel.
Un singur scriitor: procesul colectorului."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import zlib
from pathlib import Path

from .unelte import nr

SCHEMA = """
CREATE TABLE IF NOT EXISTS evenimente (id INTEGER PRIMARY KEY AUTOINCREMENT, t_produs REAL, t_aflat REAL NOT NULL, sursa TEXT NOT NULL, fel TEXT NOT NULL, piete TEXT NOT NULL DEFAULT '[]', sens REAL, tarie REAL,
  titlu TEXT NOT NULL, date TEXT NOT NULL DEFAULT '{}', amprenta TEXT NOT NULL UNIQUE);
CREATE INDEX IF NOT EXISTS evenimente_t ON evenimente (t_aflat);
CREATE TABLE IF NOT EXISTS nume (k INTEGER PRIMARY KEY, serie TEXT NOT NULL, piata TEXT NOT NULL, pas INTEGER NOT NULL, UNIQUE (serie, piata));
CREATE TABLE IF NOT EXISTS cifre (k INTEGER NOT NULL, t_aflat INTEGER NOT NULL, t_produs INTEGER, valoare REAL, PRIMARY KEY (k, t_aflat)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS cifre_t ON cifre (t_aflat);
CREATE TABLE IF NOT EXISTS pachete (k INTEGER NOT NULL, zi INTEGER NOT NULL, pas INTEGER NOT NULL, n INTEGER NOT NULL, date BLOB NOT NULL, PRIMARY KEY (k, zi)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS pachete_zi ON pachete (zi, pas);
CREATE VIEW IF NOT EXISTS serii AS SELECT n.serie AS serie, n.piata AS piata, c.t_aflat AS t_aflat, c.t_produs AS t_produs, c.valoare AS valoare FROM cifre c JOIN nume n ON n.k = c.k;
CREATE TABLE IF NOT EXISTS zile (zi TEXT NOT NULL, sursa TEXT NOT NULL, citiri INTEGER NOT NULL, erori INTEGER NOT NULL, evenimente INTEGER NOT NULL, cifre INTEGER NOT NULL, PRIMARY KEY (zi, sursa)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS tinute (cheie TEXT PRIMARY KEY, valoare TEXT NOT NULL);
"""
ZI = 86400
BATAIE_S = 3600                                              # o valoare neschimbată se scrie din nou cel puțin atât de des
ZILE_LIBERE = 2                                              # azi, ieri și alaltăieri stau necomprimate
RARIRE = ((14, 300), (180, ZI))                              # (după câte zile, la câte secunde)
LIMITA_OCTETI = 1_800_000_000                                # contractul cere sub 2 GB pe an: aproape de limită, rărirea a doua vine mai devreme


def amprenta(sursa: str, cheie: str) -> str:
    return hashlib.sha1(f"{sursa}|{cheie}".encode("utf-8", "replace")).hexdigest()[:20]


def impacheteaza(R: list) -> bytes:
    """[(t_aflat, t_produs, valoare)] în ordine → octeți: diferențe de timp, întârzieri și valori, pe coloane, comprimate."""
    t = [r[0] for r in R]
    return zlib.compress(json.dumps([t[0], [b - a for a, b in zip(t, t[1:])], [None if r[1] is None else r[0] - r[1] for r in R], [r[2] for r in R]], separators=(",", ":")).encode(), 6)


def despacheteaza(b: bytes) -> list:
    t0, dt, d, v = json.loads(zlib.decompress(b))
    t, out = t0, []
    for i, (x, y) in enumerate(zip(d, v)):
        t += dt[i - 1] if i else 0
        out.append((t, None if x is None else t - x, y))
    return out


def rareste(R: list, pas: int) -> list:
    """Ultima valoare din fiecare interval de `pas` secunde."""
    return list({r[0] // pas: r for r in R}.values())


class Baza:
    SINCRON = "NORMAL"                                       # testele pun OFF, ca să fie iuți

    def __init__(self, dosar):
        self.cale = Path(dosar) / "oracol.db"
        self.cale.parent.mkdir(parents=True, exist_ok=True)
        self.c = sqlite3.connect(str(self.cale), timeout=20, isolation_level=None, check_same_thread=False)
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.execute("PRAGMA synchronous=" + self.SINCRON)
        self.c.execute("PRAGMA journal_size_limit=33554432")
        self.c.executescript(SCHEMA)
        self.k = {(s, p): [k, pas] for k, s, p, pas in self.c.execute("SELECT k, serie, piata, pas FROM nume")}
        self.ult = {}                                        # k -> (t_aflat, t_produs, valoare) ultima scrisă
        for k, _pas in self.k.values():
            r = self.c.execute("SELECT t_aflat, t_produs, valoare FROM cifre WHERE k=? ORDER BY t_aflat DESC LIMIT 1", (k,)).fetchone()
            if r:
                self.ult[k] = r

    # ---------- mărunțișuri ----------
    def ia(self, cheie, implicit=None):
        r = self.c.execute("SELECT valoare FROM tinute WHERE cheie=?", (cheie,)).fetchone()
        return json.loads(r[0]) if r else implicit

    def _pune(self, cheie, val):
        self.c.execute("INSERT OR REPLACE INTO tinute VALUES (?,?)", (cheie, json.dumps(val, ensure_ascii=False)))

    def zile(self, zi) -> dict:
        return {s: [a, b, c, d] for s, a, b, c, d in self.c.execute("SELECT sursa, citiri, erori, evenimente, cifre FROM zile WHERE zi=?", (zi,))}

    def ultimele(self, n=60, de_la=None) -> list:
        c = self.c.execute("SELECT id, t_produs, t_aflat, sursa, fel, piete, sens, tarie, titlu, date FROM evenimente " + ("WHERE t_aflat >= ? " if de_la is not None else "") + "ORDER BY id DESC LIMIT ?",
                           ((de_la,) if de_la is not None else ()) + (n,))
        return [eveniment(r) for r in c.fetchall()]

    # ---------- scrierea ----------
    def scrie(self, loturi: list, tinute: dict | None = None, zile=()) -> dict:
        """O singură tranzacție. `loturi`: [(sursa, t_aflat, evenimente, cifre, pasi)]. Un eveniment = dicționar {fel, titlu, piete, sens, tarie, t_produs, cheie, date, t_aflat?}; o cifră =
        (serie, piață, t_produs sau None, valoare); `pasi`: serie -> la câte secunde se păstrează (0 = la fiecare schimbare a valorii; 1 = cifre cu dată, de exemplu una pe zi: câte una pentru
        fiecare t_produs, plus corecturile). Întoarce {"scrise": {sursa: [evenimente noi, cifre scrise]}, "noi": [id-uri]}."""
        out, noi = {}, []
        self.c.execute("BEGIN IMMEDIATE")
        ult = {}                                             # se trece în `self.ult` numai dacă tranzacția a reușit
        try:
            for sursa, t, E, C, pasi in loturi:
                o = out.setdefault(sursa, [0, 0])
                for e in E:
                    cur = self.c.execute("INSERT OR IGNORE INTO evenimente (t_produs, t_aflat, sursa, fel, piete, sens, tarie, titlu, date, amprenta) VALUES (?,?,?,?,?,?,?,?,?,?)",
                                         (e.get("t_produs"), round(e.get("t_aflat") or t, 3), sursa, e["fel"], json.dumps(e.get("piete") or [], ensure_ascii=False), e.get("sens"), e.get("tarie"), e["titlu"],
                                          json.dumps(e.get("date") or {}, ensure_ascii=False), amprenta(sursa, e["cheie"])))
                    if cur.rowcount:
                        o[0] += 1
                        noi.append(cur.lastrowid)
                R, ti = [], int(t)
                for serie, piata, tp, v in C:
                    x = self.k.get((serie, piata))
                    if x is None:
                        pas = int(pasi.get(serie, 300))
                        x = self.k[serie, piata] = [self.c.execute("INSERT INTO nume (serie, piata, pas) VALUES (?,?,?)", (serie, piata, pas)).lastrowid, pas]
                    k, pas = x
                    v = nr(v)
                    if v is None:
                        continue
                    v, tp = float(f"{v:.7g}"), None if tp is None else int(tp)
                    u = ult.get(k) or self.ult.get(k)
                    if u is not None:
                        d, la_fel = ti - u[0], v == u[2]
                        if d <= 0 or (la_fel and tp == u[1] if pas == 1 else d < .9 * pas or (la_fel and d < BATAIE_S)):
                            continue
                    R.append((k, ti, tp, v))
                    ult[k] = (ti, tp, v)
                self.c.executemany("INSERT OR IGNORE INTO cifre VALUES (?,?,?,?)", R)
                o[1] += len(R)
            for k, v in (tinute or {}).items():
                self._pune(k, v)
            self.c.executemany("INSERT OR REPLACE INTO zile VALUES (?,?,?,?,?,?)", zile)
            self.c.execute("COMMIT")
        except BaseException:
            self.c.execute("ROLLBACK")
            self.k = {(s, p): [k, pas] for k, s, p, pas in self.c.execute("SELECT k, serie, piata, pas FROM nume")}
            raise
        self.ult.update(ult)
        return {"scrise": out, "noi": noi}

    # ---------- întreținerea ----------
    def octeti(self) -> int:
        return sum(f.stat().st_size for f in (self.cale, self.cale.with_name(self.cale.name + "-wal")) if f.exists())

    def intretine(self, acum: float, cel_mult_s: float = .25) -> bool:
        """O bucată mică din treaba zilei: comprimă zilele trecute și le rărește pe cele vechi. True dacă mai e de făcut."""
        t0, azi = time.perf_counter(), int(acum) // ZI
        plin = self.octeti() > LIMITA_OCTETI
        while time.perf_counter() - t0 < cel_mult_s:
            r = self.c.execute("SELECT MIN(t_aflat) FROM cifre").fetchone()[0]
            if r is not None and r // ZI < azi - ZILE_LIBERE:
                self._comprima(r // ZI)
                continue
            for zile, pas in RARIRE:
                L = self.c.execute("SELECT k, zi, date FROM pachete WHERE zi < ? AND pas < ? LIMIT 100", (azi - (zile // 2 if plin and pas == ZI else zile), pas)).fetchall()
                if L:
                    self._rareste(L, pas)
                    break
            else:
                return False
        return True

    def _comprima(self, zi: int, cate: int = 100):
        a, b = zi * ZI, (zi + 1) * ZI
        K = [r[0] for r in self.c.execute("SELECT DISTINCT k FROM cifre WHERE t_aflat >= ? AND t_aflat < ? LIMIT ?", (a, b, cate))]
        pas = {k: p for k, p in self.k.values()}
        self.c.execute("BEGIN IMMEDIATE")
        try:
            for k in K:
                R = self.c.execute("SELECT t_aflat, t_produs, valoare FROM cifre WHERE k=? AND t_aflat >= ? AND t_aflat < ? ORDER BY t_aflat", (k, a, b)).fetchall()
                v = self.c.execute("SELECT date FROM pachete WHERE k=? AND zi=?", (k, zi)).fetchone()      # o oprire la mijloc: ce era deja se unește
                if v:
                    R = sorted({**{r[0]: r for r in despacheteaza(v[0])}, **{r[0]: tuple(r) for r in R}}.values())
                self.c.execute("INSERT OR REPLACE INTO pachete VALUES (?,?,?,?,?)", (k, zi, pas.get(k, 300) or 1, len(R), impacheteaza(R)))
                self.c.execute("DELETE FROM cifre WHERE k=? AND t_aflat >= ? AND t_aflat < ?", (k, a, b))
            self.c.execute("COMMIT")
        except BaseException:
            self.c.execute("ROLLBACK")
            raise

    def _rareste(self, L, pas):
        self.c.execute("BEGIN IMMEDIATE")
        try:
            for k, zi, b in L:
                R = rareste(despacheteaza(b), pas)
                self.c.execute("UPDATE pachete SET pas=?, n=?, date=? WHERE k=? AND zi=?", (pas, len(R), impacheteaza(R), k, zi))
            self.c.execute("COMMIT")
        except BaseException:
            self.c.execute("ROLLBACK")
            raise

    def inchide(self):
        try:
            self.c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error:
            pass
        self.c.close()


def eveniment(r) -> dict:
    """Un rând (id, t_produs, t_aflat, sursa, fel, piete, sens, tarie, titlu, date) → dicționar."""
    return {"id": r[0], "t_produs": r[1], "t_aflat": r[2], "sursa": r[3], "fel": r[4], "piete": json.loads(r[5]), "sens": r[6], "tarie": r[7], "titlu": r[8], "date": json.loads(r[9])}
