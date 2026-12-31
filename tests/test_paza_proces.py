"""Paznicul din fiecare proces (pariuai/paza_proces.py): bucla agățată, memoria care crește, oprirea care nu se face. Fără rețea.
Rulare: python tests/test_paza_proces.py (câteva secunde)."""
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
from pariuai import paza_proces as PZ  # noqa: E402
from pariuai.paza_proces import Paznic  # noqa: E402


def nou(**k):
    return Paznic("proba", k.pop("oprire", None), pas_s=5.0, iesi=lambda cod: None, spune=lambda m: None, **k)


def test_bucla_care_nu_mai_trece():
    p = nou(tacere_s=20)
    for _ in range(50):                                      # bucla bate: oricât
        p.bate()
        assert p.priveste() is None
    assert [p.priveste() for _ in range(3)] == [None] * 3
    cod, motiv = p.priveste()
    assert cod == PZ.COD_BLOCAT and "20 s" in motiv
    p.bate()
    assert p.priveste() is None and p.priveste() is None     # a pornit din nou: numărătoarea o ia de la capăt
    p = nou()                                                # fără prag: numai memoria și oprirea
    assert [p.priveste() for _ in range(1000)] == [None] * 1000


def test_somnul_calculatorului_nu_e_o_agatare():
    """Se numără privirile, nu ceasul: după opt ore de somn, prima privire vede tot o singură pauză."""
    p, ceas = nou(tacere_s=20), time.time
    p.bate()
    assert p.priveste() is None
    try:
        time.time = lambda: ceas() + 8 * 3600
        assert p.priveste() is None and p.priveste() is None
    finally:
        time.time = ceas


def test_memoria():
    M = iter([100, 5000, 5000, 100, 5000, None, 5000, 5000, 5000])      # o clipă peste plafon, sau o citire lipsă, nu e o scurgere
    p = nou(memorie_mb=3000, masoara=lambda: next(M))
    r = [p.priveste() for _ in range(9)]
    assert r[:8] == [None] * 8 and r[8][0] == PZ.COD_MEMORIE and "5000 MB" in r[8][1] and "3000" in r[8][1]
    m = PZ.memoria_mb()
    assert m is not None and 5 < m < 4000, m
    balast = bytearray(80 * 2**20)
    balast[::4096] = b"x" * len(balast[::4096])
    assert PZ.memoria_mb() - m > 60


def test_oprirea_care_nu_se_face():
    e = threading.Event()
    p = nou(oprire=e, tacere_s=1000, memorie_mb=1, masoara=lambda: 0, dupa_oprire_s=30)
    assert p.priveste() is None
    e.set()
    assert [p.priveste() for _ in range(5)] == [None] * 5 and p.priveste()[0] == PZ.COD_OPRIRE


COPIL = """
import sys, threading, time
sys.path.insert(0, sys.argv[1])
from pariuai.paza_proces import Paznic
fel, oprire = sys.argv[2], threading.Event()
p = Paznic("copil", oprire, tacere_s=4, memorie_mb=300 if fel.startswith("memorie") else None, dupa_oprire_s=4, pas_s=0.1)
p.start()
def bucla_agatata():
    while True: time.sleep(60)
L, t = [], time.time()
while not oprire.is_set() or fel == "memorie_surd":
    if fel == "agatat" and time.time() - t > 1: bucla_agatata()
    if fel == "sanatos" and time.time() - t > 2: break
    if fel.startswith("memorie") and len(L) < 60: L.append(bytearray(b"x" * 2**23))
    p.bate(); time.sleep(.02)
print("oprit ordonat", flush=True)
"""


def test_in_proces_adevarat():
    """Exact ce a lipsit pe 29.12.2026: procesul agățat iese singur, spune de ce și unde a rămas."""
    def copil(fel):
        t = time.time()
        r = subprocess.run([sys.executable, "-X", "utf8", "-c", COPIL, str(RAD), fel], capture_output=True, text=True, encoding="utf-8", timeout=120)
        return r.returncode, r.stdout, r.stderr, time.time() - t
    cod, out, err, _s = copil("agatat")
    assert cod == PZ.COD_BLOCAT and re.search(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d paznicul: bucla nu a mai trecut de \d+ s; procesul iese \(cod 75\) și pornește din nou$", out, re.M) and "bucla_agatata" in err, (cod, out, err)
    cod, out, err, _s = copil("memorie")                     # bucla încă trece: întâi se oprește ordonat, cu tot ce are de scris
    assert cod == 0 and "peste plafonul de 300" in out and "oprit ordonat" in out and not err, (cod, out, err)
    cod, out, err, _s = copil("memorie_surd")                # nu ascultă de oprire: iese oricum
    assert cod == PZ.COD_OPRIRE and "peste plafonul de 300" in out and "nu s-a oprit" in out, (cod, out, err)
    assert copil("sanatos")[:3] == (0, "oprit ordonat\n", "")


def test_fiecare_proces_are_paznicul_lui():
    """Un proces nou, pornit de motor, fără paznic ar putea face din nou ce a făcut plasa. Lista se face din fișiere, nu de mână."""
    P = sorted(p.parent.name for p in (RAD / "pariuai").glob("*/__main__.py"))
    lipsa = [n for n in P if not re.search(r"\bPaznic\(", (RAD / "pariuai" / n / "__main__.py").read_text(encoding="utf-8"))]
    assert {"plasa", "curajos", "oracol", "straturi", "creiere", "geometrie", "atelier", "lectii"} <= set(P) and not lipsa, lipsa
    for n, unde in (("plasa", "plasa/proces.py"), ("curajos", "curajos/flux.py"), ("oracol", "oracol/proces.py"), ("straturi", "straturi/proces.py")):
        assert "tacere_s=" in (RAD / "pariuai" / n / "__main__.py").read_text(encoding="utf-8") and re.search(r"paznic\.bate\(\)|\"paznic\", None\), \"bate\"", (RAD / "pariuai" / unde).read_text(encoding="utf-8")), n
    assert re.search(r"Paznic\(\"aplicatia\", memorie_mb=\d+\)\.start\(\)", (RAD / "run.py").read_text(encoding="utf-8"))


def main():
    for nume, f in list(globals().items()):
        if nume.startswith("test_") and callable(f):
            t = time.time()
            f()
            print(f"  {nume}: {time.time() - t:.1f} s", flush=True)
    print("test_paza_proces: totul trece")


if __name__ == "__main__":
    main()
