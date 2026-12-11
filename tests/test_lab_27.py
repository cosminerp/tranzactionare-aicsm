import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[LAB] 27 — testele nu mai pică pe Windows când directorul temporar nu se poate șterge (WinError 32).

Pe calculator, la ieșirea din `tempfile.TemporaryDirectory()`, Windows refuză uneori ștergerea unui fișier încă deschis
(baza SQLite, fișierele WAL). Testul pică atunci, deși verificările lui au trecut, iar supraveghetorul respinge toată
actualizarea și o revarsă peste versiunea bună: 19:49:57 UTC (`test_ai_31`), 20:31:23 UTC (`test_comp_02`, a luat cu ea
N3 + p4-2 [LAB], „Cine urmează?” / „Stația” și U8 [AI]).

Reparația: `TemporaryDirectory(ignore_cleanup_errors=True)` (Python ≥ 3.10) în testele [LAB] și în cele 4 de mai jos, care
nu sunt în pachetul niciunui culoar. Nu schimbă nicio verificare: numai ștergerea de la sfârșit nu mai poate pica.

Pică pe codul vechi: cele 9 fișiere au `TemporaryDirectory()` fără argument (19 apeluri)."""
import ast
import os
import shutil
import sys
import tempfile
from pathlib import Path
from unittest import mock

TESTE = Path(__file__).resolve().parent
TINTA = ["test_lab_18.py", "test_lab_19.py", "test_lab_20.py", "test_lab_21.py", "test_lab_23.py",
         "test_comp_02.py", "test_comp_03.py", "test_comp_05.py", "test_nav_01.py"]
n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n_ok += 1
    print("ok:", m)


def fara_ignorare(path: Path) -> list:
    """Liniile cu `TemporaryDirectory(...)` fără `ignore_cleanup_errors=True` (citite din fișierul de ACUM, cu ast)."""
    rele = []
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Call):
            f = n.func
            nume = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
            if nume == "TemporaryDirectory":
                bun = any(k.arg == "ignore_cleanup_errors" and isinstance(k.value, ast.Constant) and k.value.value is True
                          for k in n.keywords)
                if not bun:
                    rele.append(n.lineno)
    return rele


def blocare_windows(cale_baza: str):
    """Ca pe Windows: un fișier .db rămas deschis nu se poate șterge (PermissionError la os.unlink)."""
    orig = os.unlink

    def unlink(p, *a, **k):
        if str(p).endswith((".db", ".db-wal", ".db-shm")):
            raise PermissionError(13, "The process cannot access the file because it is being used by another process", str(p))
        return orig(p, *a, **k)
    return mock.patch("os.unlink", side_effect=unlink)


# 1) mecanismul: cu blocarea simulată, ieșirea din TemporaryDirectory() pică; cu ignore_cleanup_errors=True trece
resturi = []
eroare = None
try:
    with blocare_windows(""):
        with tempfile.TemporaryDirectory() as d:
            resturi.append(d)
            Path(d, "m.db").write_bytes(b"x")
except PermissionError as e:
    eroare = e
ok(isinstance(eroare, PermissionError), f"fără argument, ștergerea pică exact ca pe calculator ({type(eroare).__name__})")

eroare = None
try:
    with blocare_windows(""):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            resturi.append(d)
            Path(d, "m.db").write_bytes(b"x")
            Path(d, "m.db-wal").write_bytes(b"x")
except Exception as e:                                   # noqa: BLE001
    eroare = e
ok(eroare is None, "cu ignore_cleanup_errors=True, aceeași blocare nu mai face testul să pice")
for d in resturi:
    shutil.rmtree(d, ignore_errors=True)

# 2) testele [LAB] și cele 4 fără pachet în curs: toate apelurile au ignore_cleanup_errors=True
for nume in TINTA:
    p = TESTE / nume
    ok(p.exists(), f"{nume} există")
    rele = fara_ignorare(p)
    ok(not rele, f"{nume}: niciun TemporaryDirectory() fără ignore_cleanup_errors=True (liniile rămase: {rele})")

# 3) pentru celelalte culoare (informativ, nu pică: pachetele lor pot fi încă în drum)
rest = {p.name: fara_ignorare(p) for p in sorted(TESTE.glob("test_*.py")) if p.name not in TINTA and p.name != Path(__file__).name}
rest = {k: v for k, v in rest.items() if v}
print(f"  atenție, încă vulnerabile pe Windows (alte culoare): {rest or 'niciunul'}")

print(f"test_lab_27: {n_ok} verificări trecute")
