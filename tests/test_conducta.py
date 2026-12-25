"""Conducta de intrare a proceselor copil (pariuai/conducta.py): cât e deschisă, copilul poate încărca biblioteci grele; când se închide, se oprește singur.
Verificarea care a lipsit pe 25.12.2026: contul curajos nu pornea pe Windows, dar testul lui trecea, fiindcă închidea conducta el însuși."""
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
COPIL = """import sys, threading, time
from pariuai.conducta import asculta
oprire = threading.Event()
asculta(oprire, pas_s=.1)
time.sleep(.5)
import numpy, sqlite3, ssl
import pariuai.curajos.directie, pariuai.curajos.proces
print("incarcat", flush=True)
print("oprit" if oprire.wait(120) else "nu a simtit inchiderea", flush=True)
"""


def test_biblioteci_cu_conducta_deschisa():
    p = subprocess.Popen([sys.executable, "-X", "utf8", "-c", COPIL], cwd=str(RAD), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    linii, primul = [], threading.Event()

    def citeste():
        for x in p.stdout:
            linii.append(x.decode("utf-8", "replace").strip())
            primul.set()
    f = threading.Thread(target=citeste, daemon=True)
    f.start()
    try:
        assert primul.wait(180) and linii[0] == "incarcat", linii            # conducta e încă deschisă: aici se bloca
        p.stdin.write(b"ceva trimis de parinte\n")                           # ce vine prin conductă nu oprește și nu blochează
        p.stdin.flush()
        time.sleep(1)
        assert p.poll() is None and len(linii) == 1, linii
        p.stdin.close()
        assert p.wait(60) == 0
        f.join(10)
        assert linii == ["incarcat", "oprit"], linii
    finally:
        if p.poll() is None:
            p.kill()


def test_nimeni_nu_citeste_blocant():
    """Procesele noi folosesc `conducta.asculta`. Plasa adâncă e înghețată cât ține proba ei și nu încarcă numpy, de aceea rămâne cum este."""
    rele = []
    for f in (RAD / "pariuai").rglob("*.py"):
        if f.relative_to(RAD).as_posix() in ("pariuai/conducta.py", "pariuai/plasa/__main__.py"):
            continue
        if re.search(r"os\.read\(0\b", f.read_text(encoding="utf-8")):
            rele.append(f.relative_to(RAD).as_posix())
    assert not rele, rele


def main():
    n = 0
    for nume, f in list(globals().items()):
        if nume.startswith("test_") and callable(f):
            f()
            n += 1
    print(f"test_conducta: {n} teste trec")


if __name__ == "__main__":
    main()
