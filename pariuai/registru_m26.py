"""[M26] Registrul economic compact și durabil (audit 15.12 §1).

Partițiile zilnice (`m26/zi/AAAA-LL-ZZ.db`) sunt telemetrie brută: se curăță după `pastreaza_zile`. Rezultatele economice
(execuțiile virtuale ale cohortei 00, cu toate reviziile) trebuie să rămână pe toată durata experimentului (≥ 90 de zile
prospective, ≥ 620 de poziții) și a auditului. De aceea:
- `importa_zi` copiază rândurile `economic` ale unei partiții în `m26/registru_economic.db` (INSERT OR IGNORE pe
  (forecast_id, revizie): import repetabil, fără suprascriere), apoi VERIFICĂ: același număr de rânduri și aceeași amprentă
  (sha256 pe rândurile sortate) în partiție și în registru pentru acea zi; rezultatul se scrie în `import_log`;
- o partiție brută se șterge numai după un import verificat (`Partitii.sterge_vechi`);
- `randuri` citește registrul ∪ partițiile încă neimportate (deduplicat pe cheie) — rapoartele văd toată istoria.
Nimic nu se reconstruiește: ce lipsește rămâne lipsă și e numărat.
"""
from __future__ import annotations

import hashlib
import sqlite3
import time
from contextlib import closing
from pathlib import Path

COLOANE = ("forecast_id", "revizie", "simbol", "emitted_at", "first_executable_at", "label_end", "iesire_la", "alegere",
           "net_long", "net_short", "net_ales", "r60", "finantare", "costs", "data_quality", "version_id", "disponibil_la")
FISIER = "registru_economic.db"
SCHEMA = """
CREATE TABLE IF NOT EXISTS economic (forecast_id TEXT, revizie INTEGER, simbol TEXT, emitted_at INTEGER,
    first_executable_at REAL, label_end INTEGER, iesire_la REAL, alegere INTEGER, net_long REAL, net_short REAL,
    net_ales REAL, r60 REAL, finantare TEXT, costs TEXT, data_quality TEXT, version_id TEXT, disponibil_la REAL,
    sursa_zi TEXT, importat_la INTEGER, PRIMARY KEY (forecast_id, revizie));
CREATE INDEX IF NOT EXISTS ix_reg_emis ON economic(emitted_at);
CREATE TABLE IF NOT EXISTS import_log (zi TEXT, ts INTEGER, randuri_partitie INTEGER, randuri_registru INTEGER,
    amprenta_partitie TEXT, amprenta_registru TEXT, ok INTEGER, PRIMARY KEY (zi, ts));
CREATE TRIGGER IF NOT EXISTS economic_fara_modificare BEFORE UPDATE ON economic
    BEGIN SELECT RAISE(ABORT, 'registrul economic M26 e append-only'); END;
CREATE TRIGGER IF NOT EXISTS economic_fara_stergere BEFORE DELETE ON economic
    BEGIN SELECT RAISE(ABORT, 'registrul economic M26 e append-only'); END;
"""


def _con(dosar) -> sqlite3.Connection:
    c = sqlite3.connect(str(Path(dosar) / FISIER), timeout=30)
    c.executescript("PRAGMA journal_mode=WAL;" + SCHEMA)
    return c


def _amprenta(rows) -> str:
    h = hashlib.sha256()
    for r in sorted(rows, key=lambda x: (str(x[0]), int(x[1]))):
        h.update(repr(tuple(r)).encode("utf-8"))
    return h.hexdigest()[:24]


def importa_zi(dosar, f_partitie: Path) -> dict:
    """Importă și verifică o partiție. Idempotent. Întoarce {ok, randuri, amprenta, motiv}."""
    f_partitie = Path(f_partitie)
    zi = f_partitie.stem
    try:
        with closing(sqlite3.connect(f_partitie.as_uri() + "?mode=ro", uri=True, timeout=30)) as p:
            if not p.execute("SELECT 1 FROM sqlite_master WHERE name='economic'").fetchone():
                return {"ok": True, "randuri": 0, "zi": zi, "motiv": "partiție fără tabel economic"}
            rows = p.execute("SELECT " + ",".join(COLOANE) + " FROM economic").fetchall()
    except sqlite3.Error as e:
        return {"ok": False, "randuri": 0, "zi": zi, "motiv": f"partiția nu poate fi citită: {e}"}
    acum = int(time.time() * 1000)
    with closing(_con(dosar)) as r:
        r.executemany("INSERT OR IGNORE INTO economic VALUES (" + ",".join("?" * (len(COLOANE) + 2)) + ")",
                      [tuple(x) + (zi, acum) for x in rows])
        r.commit()
        chei = [(x[0], x[1]) for x in rows]
        inreg = []
        for i in range(0, len(chei), 400):
            bloc = chei[i:i + 400]
            q = " OR ".join("(forecast_id=? AND revizie=?)" for _ in bloc)
            par = [v for k in bloc for v in k]
            inreg += r.execute("SELECT " + ",".join(COLOANE) + " FROM economic WHERE " + q, par).fetchall() if bloc else []
        ap, ar = _amprenta(rows), _amprenta(inreg)
        ok = len(inreg) == len(rows) and ap == ar
        r.execute("INSERT OR REPLACE INTO import_log VALUES (?,?,?,?,?,?,?)", (zi, acum, len(rows), len(inreg), ap, ar, int(ok)))
        r.commit()
    return {"ok": ok, "randuri": len(rows), "zi": zi, "amprenta": ap,
            "motiv": None if ok else f"verificare eșuată: {len(rows)} rânduri în partiție, {len(inreg)} în registru"}


def importa_toate(dosar) -> dict:
    zile = sorted((Path(dosar) / "zi").glob("*.db"))
    rez = [importa_zi(dosar, f) for f in zile]
    return {"zile": len(rez), "randuri": sum(x["randuri"] for x in rez), "esecuri": [x for x in rez if not x["ok"]]}


def randuri(dosar, coloane=COLOANE) -> list[tuple]:
    """Toate rândurile economice: registrul durabil ∪ partițiile (cele încă neimportate sau importate parțial), fără dubluri."""
    out, vazut = [], set()
    sel = ",".join(coloane)
    f = Path(dosar) / FISIER
    if f.exists():
        with closing(sqlite3.connect(f.as_uri() + "?mode=ro", uri=True, timeout=30)) as r:
            for x in r.execute(f"SELECT forecast_id, revizie, {sel} FROM economic"):
                vazut.add((x[0], x[1]))
                out.append(tuple(x[2:]))
    for p in sorted((Path(dosar) / "zi").glob("*.db")):
        try:
            with closing(sqlite3.connect(p.as_uri() + "?mode=ro", uri=True, timeout=30)) as c:
                if not c.execute("SELECT 1 FROM sqlite_master WHERE name='economic'").fetchone():
                    continue
                for x in c.execute(f"SELECT forecast_id, revizie, {sel} FROM economic"):
                    if (x[0], x[1]) not in vazut:
                        vazut.add((x[0], x[1]))
                        out.append(tuple(x[2:]))
        except sqlite3.Error:
            continue
    return out


def ultima_revizie(rows_cu_cheie: list[tuple]) -> list[tuple]:
    """rows = (forecast_id, revizie, ...) → numai ultima revizie pe forecast_id."""
    best = {}
    for r in rows_cu_cheie:
        if r[0] not in best or r[1] > best[r[0]][1]:
            best[r[0]] = r
    return list(best.values())
