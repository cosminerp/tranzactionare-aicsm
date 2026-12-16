"""M31. Registru comun, persistent, exclusiv pentru intrările din simulare."""
import math
import sqlite3
import time
from contextlib import closing
from pathlib import Path

LIMITA = 500
SCHEMA = """CREATE TABLE IF NOT EXISTS intrari_m31 (
    id INTEGER PRIMARY KEY, zi INTEGER NOT NULL, sec REAL NOT NULL, canal TEXT NOT NULL, simbol TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS zi_m31 ON intrari_m31(zi);"""


def ocupa(db, canal, simbol, sec):
    """În tranzacția IMMEDIATE a apelantului. O eroare după rezervare nu poate crea locuri în plus."""
    zi = int(sec // 86400)
    return db.execute(
        "INSERT INTO intrari_m31(zi,sec,canal,simbol) SELECT ?,?,?,? WHERE "
        "(SELECT COUNT(*) FROM intrari_m31 WHERE zi=?) < ?",
        (zi, sec, canal, simbol, zi, LIMITA)).rowcount == 1


class Plafon:
    def __init__(self, dosar):
        self.cale = Path(dosar) / "paznic_m31.db"
        with closing(sqlite3.connect(self.cale, timeout=5)) as db:
            db.executescript(SCHEMA)

    def preia_ziua(self, store, acum=None):
        """Migrarea unică a intrărilor deja făcute azi. Acoperirile vechi se numără conservator."""
        zi = int((time.time() if acum is None else acum) // 86400)
        prag = zi * 86400
        with closing(sqlite3.connect(self.cale, timeout=5)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS migrare(zi INTEGER PRIMARY KEY)")
            if db.execute("SELECT 1 FROM migrare").fetchone():
                return
            with store._lock:
                n = store.conn.execute("SELECT COUNT(*) FROM trades WHERE mode='simulare' AND entry_ts>=?",
                                       (prag * 1000,)).fetchone()[0]
                if store.conn.execute("SELECT 1 FROM sqlite_master WHERE name='executii_cotatie'").fetchone():
                    n += store.conn.execute("SELECT COUNT(*) FROM executii_cotatie WHERE mod='simulare' "
                                            "AND ts>=? AND faza IN ('adaugare','acoperire')", (prag * 1000,)).fetchone()[0]
            spot = self.cale.parent / "m26_spot" / "portofoliu_spot.db"
            if spot.exists():
                with closing(sqlite3.connect(spot.as_uri() + "?mode=ro", uri=True)) as con:
                    n += con.execute("SELECT COUNT(*) FROM pozitii WHERE intrare_ts>=?", (prag,)).fetchone()[0]
            db.executemany("INSERT INTO intrari_m31(zi,sec,canal,simbol) VALUES (?,?,'anterior','')",
                           ((zi, prag) for _ in range(n)))
            db.execute("INSERT INTO migrare VALUES(?)", (zi,))

    def azi(self, sec=None):
        zi = int((time.time() if sec is None else sec) // 86400)
        with closing(sqlite3.connect(self.cale, timeout=2)) as db:
            return dict(db.execute("SELECT canal,COUNT(*) FROM intrari_m31 WHERE zi=? GROUP BY canal", (zi,)))

    def admite(self, canal, simbol, sec=None):
        try:
            with closing(sqlite3.connect(self.cale, timeout=3)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                return ocupa(db, canal, simbol, time.time() if sec is None else sec)
        except (sqlite3.Error, OSError, ValueError, OverflowError):
            return False


def buget(capital, inceput, varf, rezervat, zilnic, total):
    """Minimul dintre distanțele la cele două stopuri. Datele lipsă nu dau drept de risc."""
    if not all(math.isfinite(x) and x > 0 for x in (capital, inceput, varf, zilnic, total)):
        return 0.0
    if not math.isfinite(rezervat) or rezervat < 0:
        return 0.0
    return max(0., capital - max(inceput * (1 - zilnic / 100), varf * (1 - total / 100)) - rezervat)
