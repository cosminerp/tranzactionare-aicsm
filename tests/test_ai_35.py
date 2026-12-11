import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] rularea 39: testele cu baze SQLite în directoare temporare nu mai pică pe Windows la ștergerea directorului.

Pe calculator, două actualizări au fost respinse fără ca vreo verificare să pice. Eroarea a apărut la curățarea
`tempfile.TemporaryDirectory()`: «PermissionError: [WinError 32] … m.db / a.db». Cazurile: 19:49:57 UTC (`test_ai_31`)
și 20:31:23 UTC (`test_comp_02`). Pe Windows, fișierul `.db` poate fi ținut încă câteva clipe de alt proces (scanarea
antivirus a unui fișier abia scris) sau de un handle neeliberat. Pe Linux ștergerea merge, de aceea în cloud nu se vede.
Reparația: `TemporaryDirectory(ignore_cleanup_errors=True)` (Python ≥ 3.10) în toate testele care țin baze în directoare
temporare. Nicio verificare nu se schimbă. Directorul rămas în %TEMP% e șters de Windows mai târziu.
1) static: testele [AI] cu baze în TemporaryDirectory folosesc ignore_cleanup_errors=True (celelalte: doar
   avertisment, ca să nu respingă actualizările altor culoare);
2) dinamic: cu blocarea Windows simulată (os.unlink → WinError 32 pe *.db din directorul temporar), forma veche pică,
   iar forma nouă trece și păstrează conținutul bazei până la ieșire."""
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ok_n = 0


def ok(cond, msg):
    global ok_n
    if not cond:
        print("PICAT:", msg)
        sys.exit(1)
    ok_n += 1
    print("ok:", msg)


CUNOSCUTE = ("test_ai_27", "test_ai_30", "test_ai_31", "test_ai_32")   # testele culoarului [AI]; celelalte 9 (test_comp_02/03/05,
# test_lab_18/19/20/21/23, test_nav_01) le repară pachetul [LAB] r29 (`lab_gata\rularea29\`, test_lab_27): aici doar avertisment
FARA = re.compile(r"TemporaryDirectory\(\s*\)")

# 1) static
for nume in CUNOSCUTE:
    p = ROOT / "tests" / f"{nume}.py"
    if not p.exists():                       # alt culoar l-a scos: nimic de verificat
        print("info: lipsește", p.name)
        continue
    src = p.read_text(encoding="utf-8")
    ok(not FARA.search(src), f"{p.name}: fiecare TemporaryDirectory are ignore_cleanup_errors=True")
noi = []
for p in sorted((ROOT / "tests").glob("test_*.py")):
    if p.stem in CUNOSCUTE or p.name == Path(__file__).name:
        continue
    if FARA.search(p.read_text(encoding="utf-8", errors="replace")):
        noi.append(p.name)
if noi:
    print("ATENȚIE (nu pică): TemporaryDirectory() fără ignore_cleanup_errors=True în", ", ".join(noi),
          "— pe Windows poate respinge o actualizare cu WinError 32 la ștergere.")

# 2) dinamic: blocarea Windows simulată
_unlink_real = os.unlink
_remove_real = os.remove


def _blocat(path, *a, **k):
    if str(path).endswith(".db"):
        e = PermissionError(13, "The process cannot access the file because it is being used by another process")
        e.winerror = 32
        raise e
    return _unlink_real(path, *a, **k)


def _scenariu(**kw):
    with tempfile.TemporaryDirectory(**kw) as d:
        db = Path(d) / "m.db"
        con = sqlite3.connect(db)
        con.execute("CREATE TABLE t (x INTEGER)")
        con.executemany("INSERT INTO t VALUES (?)", [(i,) for i in range(100)])
        con.commit()
        con.close()
        con = sqlite3.connect(db)
        n = con.execute("SELECT COUNT(*) FROM t").fetchone()[0]
        con.close()
        os.unlink = os.remove = _blocat      # de aici încolo fișierul e „ținut” de alt proces, ca pe Windows
    return n, d


d = None
try:
    try:
        _scenariu()
        vechi = "trece"
    except PermissionError:
        vechi = "pică"
    finally:
        os.unlink, os.remove = _unlink_real, _remove_real
    ok(vechi == "pică", f"forma veche TemporaryDirectory() pică la ștergere cu fișierul blocat ({vechi})")
    try:
        n, d = _scenariu(ignore_cleanup_errors=True)
        nou = "trece"
    except PermissionError:
        n, d, nou = None, None, "pică"
    finally:
        os.unlink, os.remove = _unlink_real, _remove_real
    ok(nou == "trece" and n == 100, f"forma nouă trece cu fișierul blocat și baza avea cele 100 de rânduri ({nou}, {n})")
finally:
    os.unlink, os.remove = _unlink_real, _remove_real
    if d and os.path.isdir(d):
        shutil.rmtree(d, ignore_errors=True)

print(f"TOATE TESTELE AU TRECUT ({ok_n})")
