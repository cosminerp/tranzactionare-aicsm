import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 31 — academia nu mai pică cu „database is locked” când motorul scrie în timpul pasului.

Pe calculator (10.12, 11:05 → 12:13 UTC): 0 pași compleți ai academiei, 3 erori „database is locked” la 2–13 s de la
pornire (nu după cele 60 s de așteptare). Cauza: `_semnaturi` fără etichete noi rula un executemany gol, care deschidea o
tranzacție amânată; citirile panoului fixau instantaneul, motorul scria între timp, iar prima scriere a academiei
(`_trial`) trebuia ridicată de la citire la scriere -> SQLITE_BUSY_SNAPSHOT, imediat, fără așteptare.

Verifică (bază sintetică, WAL, ca pe calculator): o scriere din altă conexiune în timpul citirii panoului (ca motorul)
reușește în < 2 s și pasul academiei se termină: bara nouă e emisă, pulsul are pasul complet, rezervarea e eliberată.
Pică pe codul vechi („database is locked”)."""
import json
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _acad_sintetic import H, T0, baza  # noqa: E402
from pariuai.company import academy  # noqa: E402

n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n_ok += 1
    print("ok:", m)


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    db = Path(d) / "a.db"
    con, et = baza(db, np.random.default_rng(3))
    ok(con.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower() == "wal", "baza e în WAL, ca memorie.db de pe calculator")
    T1 = T0 + 60 * H
    et(T1)                                       # etichetele maturizate până la T1; nu se mai adaugă altele
    con.close()

    a1 = T1 + 5 * 60_000
    academy.pas(db, acum_ms=a1, emis_ms=a1)      # primul pas: barele până la T1 (+ bara curentă)
    c = sqlite3.connect(db)
    bare1 = {r[0] for r in c.execute("SELECT ts FROM acad_bare")}
    c.close()
    ok(len(bare1) > 0, f"primul pas a scris {len(bare1)} bare")

    # al doilea pas: o bară nouă, fără etichete noi (exact cazul de pe calculator); „motorul” scrie în timpul panoului
    orig = academy._panou
    stare = {"scris": False, "eroare": None, "durata": None}

    def panou_cu_motor(*a, **k):
        P = orig(*a, **k)
        t = time.time()
        m = sqlite3.connect(db, timeout=2)
        try:
            m.execute("CREATE TABLE IF NOT EXISTS _motor (x REAL)")
            m.execute("INSERT INTO _motor VALUES (?)", (t,))
            m.commit()
            stare["scris"] = True
        except sqlite3.OperationalError as e:
            stare["eroare"] = repr(e)
        finally:
            stare["durata"] = time.time() - t
            m.close()
        return P

    academy._panou = panou_cu_motor
    a2 = T1 + H + 5 * 60_000
    err = None
    t0 = time.time()
    try:
        r = academy.pas(db, acum_ms=a2, emis_ms=a2)
    except sqlite3.OperationalError as e:
        err, r = repr(e), {}
    finally:
        academy._panou = orig
    print(f"  pasul 2: {time.time() - t0:.1f} s; scrierea motorului: {stare}")
    ok(stare["scris"] and stare["durata"] < 2.0,
       f"motorul scrie în timpul citirii panoului fără să aștepte ({stare['durata']:.2f} s): academia nu ține blocarea cât citește")
    ok(err is None, f"pasul academiei se termină după scrierea motorului (înainte: {err or 'database is locked'})")
    ok(r.get("bare_noi", 0) >= 1, f"bara nouă e procesată ({r.get('bare_noi')})")

    c = sqlite3.connect(db)
    bare2 = {x[0] for x in c.execute("SELECT ts FROM acad_bare")}
    ok(len(bare2 - bare1) >= 1, f"bara nouă e în acad_bare ({sorted(bare2 - bare1)})")
    em = c.execute("SELECT provenienta, emis_la FROM acad_emiteri WHERE ts = ? AND h = 6", (max(bare2),)).fetchone()
    ok(em is not None and em[1] == a2, f"prognoza barei noi e emisă la pasul 2 ({em})")
    puls = json.loads(c.execute("SELECT valoare FROM acad_puls WHERE cheie = 'puls'").fetchone()[0])
    ok(puls["ultimul_pas_complet"] == a2, "pulsul arată pasul complet de la 2")
    ok(c.execute("SELECT valoare FROM acad_puls WHERE cheie = 'rezervare'").fetchone()[0] == "liber", "rezervarea e eliberată")
    ok(c.execute("SELECT COUNT(*) FROM acad_puls WHERE cheie IN ('eroare', 'eroare_e1')").fetchone()[0] == 0,
       "nicio eroare în acad_puls (nici a academiei, nici a E1)")
    # al treilea pas, „nimic nou”: tot fără blocare, durează puțin
    t0 = time.time()
    r3 = academy.pas(db, acum_ms=a2 + 60_000, emis_ms=a2 + 60_000)
    ok(r3.get("nimic_nou") is True, f"pasul fără nimic nou trece ({time.time() - t0:.2f} s)")
    c.close()

print(f"test_ai_31: {n_ok} verificări trecute")
