"""Registrul Contului AI: numai adăugări. Fiecare rând poartă SHA-256 peste rândul dinainte; baza refuză modificarea, ștergerea și scrierea altundeva decât la coadă.
Pozițiile, capitalul și cărțile-umbră nu se țin nicăieri altundeva: se refac din rânduri (cont.py)."""
import hashlib
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS evenimente (nr INTEGER PRIMARY KEY, la INTEGER NOT NULL, tip TEXT NOT NULL, date TEXT NOT NULL, prec TEXT NOT NULL, sha TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS fara_modificari BEFORE UPDATE ON evenimente BEGIN SELECT RAISE(ABORT, 'registrul contului nu se modifică'); END;
CREATE TRIGGER IF NOT EXISTS fara_stergeri BEFORE DELETE ON evenimente BEGIN SELECT RAISE(ABORT, 'registrul contului nu se șterge'); END;
CREATE TRIGGER IF NOT EXISTS numai_la_coada BEFORE INSERT ON evenimente WHEN NEW.nr != (SELECT COALESCE(MAX(nr), 0) + 1 FROM evenimente)
  BEGIN SELECT RAISE(ABORT, 'în registrul contului se scrie numai la coadă'); END;
"""


def canon(d) -> str:
    """O singură scriere posibilă pentru aceleași date; NaN și infinit sunt refuzate."""
    return json.dumps(d, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sigiliu(prec, nr, la, tip, text) -> str:
    return hashlib.sha256("\n".join((prec, str(nr), str(la), tip, text)).encode("utf-8")).hexdigest()


class Registru:
    def __init__(self, cale):
        self.cale = str(cale)
        with self._deschide() as c:
            c.executescript(SCHEMA)

    def _deschide(self):
        return closing(sqlite3.connect(self.cale, timeout=30, isolation_level=None))

    def scrie(self, la: int, evenimente: list) -> int:
        """Adaugă [(tip, date), ...] într-o singură tranzacție: ori toate, ori niciunul. Întoarce numărul ultimului rând."""
        with self._deschide() as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                r = c.execute("SELECT nr, sha FROM evenimente ORDER BY nr DESC LIMIT 1").fetchone(); nr, prec = r or (0, "")
                for tip, date in evenimente:
                    nr += 1; text = canon(date); sha = sigiliu(prec, nr, int(la), tip, text)
                    c.execute("INSERT INTO evenimente VALUES (?,?,?,?,?,?)", (nr, int(la), tip, text, prec, sha)); prec = sha
                c.execute("COMMIT")
            except BaseException:
                c.execute("ROLLBACK")
                raise
        return nr

    def ultimul(self) -> int:
        with self._deschide() as c:
            return c.execute("SELECT COALESCE(MAX(nr), 0) FROM evenimente").fetchone()[0]

    def ultima_amprenta(self):
        """Regula cu care s-a scris ultima dată, fără să se citească tot registrul; None la un registru gol."""
        with self._deschide() as c:
            r = c.execute("SELECT date FROM evenimente WHERE tip IN ('start', 'versiune') ORDER BY nr DESC LIMIT 1").fetchone()
        return json.loads(r[0]).get("amprenta") if r else None

    def copie(self, cale):
        """Copia întreagă, făcută o singură dată, înainte ca altă regulă să scrie în registru: drumul înapoi."""
        if not Path(cale).exists():
            tmp = Path(f"{cale}.tmp"); tmp.unlink(missing_ok=True)
            with self._deschide() as a, closing(sqlite3.connect(str(tmp))) as b:
                a.backup(b)
            os.replace(tmp, cale)

    def citeste(self, dupa: int = 0) -> list:
        """[(nr, la, tip, date)] în ordine, cu lanțul verificat pe rândurile citite."""
        with self._deschide() as c:
            prec = "" if not dupa else c.execute("SELECT sha FROM evenimente WHERE nr = ?", (dupa,)).fetchone()[0]
            o = []
            for nr, la, tip, text, p, sha in c.execute("SELECT nr, la, tip, date, prec, sha FROM evenimente WHERE nr > ? ORDER BY nr", (dupa,)):
                if nr != dupa + len(o) + 1 or p != prec or sha != sigiliu(prec, nr, la, tip, text):
                    raise RuntimeError(f"registrul contului a fost modificat la rândul {nr}")
                o.append((nr, la, tip, json.loads(text))); prec = sha
        return o
