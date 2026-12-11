"""Comun pentru lucrările din D:\\AITrading_lucru\\modele (rulează prin executantul de lucrări al aplicației AITrading)."""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

LUCRU = Path(os.environ.get("AITRADING_LUCRU", r"D:\AITrading_lucru"))
PROIECT = Path(os.environ.get("AITRADING_PROIECT", r"D:\AITrading"))
MODELE = LUCRU / "modele"
MANIFEST = MODELE / "manifest_modele.json"
WIN = os.name == "nt"


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


class _Lacat:
    """Lacăt între procese pentru manifest (lucrările rulează în paralel din 11.12 05:20)."""
    def __init__(self, p: Path):
        self.p = p

    def __enter__(self):
        t = time.time()
        while True:
            try:
                self.fd = os.open(str(self.p), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                return self
            except FileExistsError:
                if time.time() - t > 60:            # lacăt rămas de la un proces mort
                    try:
                        os.unlink(str(self.p))
                    except OSError:
                        pass
                time.sleep(0.2)

    def __exit__(self, *a):
        os.close(self.fd)
        try:
            os.unlink(str(self.p))
        except OSError:
            pass


def manifest_pune(cheie: str, valoare: dict):
    with _Lacat(MANIFEST.with_suffix(".lacat")):
        _manifest_pune(cheie, valoare)


def _manifest_pune(cheie: str, valoare: dict):
    m = {}
    if MANIFEST.exists():
        try:
            m = json.loads(MANIFEST.read_text(encoding="utf-8"))
        except Exception:
            m = {}
    valoare["scris_la"] = time.strftime("%Y-%m-%d %H:%M:%S")
    m[cheie] = valoare
    tmp = MANIFEST.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, MANIFEST)


def rezultat(nume: str, d: dict):
    p = MODELE / f"rezultate_{nume}.json"
    d["scris_la"] = time.strftime("%Y-%m-%d %H:%M:%S")
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    log("rezultat scris:", p)


def python_mediu(nume: str) -> Path:
    return MODELE / f"env_{nume}" / ("Scripts/python.exe" if WIN else "bin/python")


def creeaza_mediu(nume: str, pachete: list, extra_index: list = None):
    """Mediu Python separat (nu atinge .venv-ul aplicației). Instalează numai ce lipsește."""
    py = python_mediu(nume)
    if not py.exists():
        log("creez mediul", nume)
        subprocess.check_call([sys.executable, "-m", "venv", str(MODELE / f"env_{nume}")])
    subprocess.check_call([str(py), "-m", "pip", "install", "--upgrade", "pip", "-q"])
    for grup in pachete:
        cmd = [str(py), "-m", "pip", "install", "-q", *grup]
        log("pip", " ".join(grup))
        subprocess.check_call(cmd)
    out = subprocess.run([str(py), "-m", "pip", "freeze"], capture_output=True, text=True).stdout
    manifest_pune(f"mediu_{nume}", {"python": str(py), "pachete": out.splitlines()})
    return py


def titluri(n: int = 2000):
    """Ultimele titluri primite de aplicație (numai citire)."""
    import sqlite3
    db = PROIECT / "date" / "memorie.db"
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        rows = con.execute("SELECT id, COALESCE(received_ts, avail_ts, ts), title, COALESCE(symbols,'') FROM news "
                           "WHERE title IS NOT NULL AND title <> '' ORDER BY COALESCE(received_ts, avail_ts, ts) DESC LIMIT ?", (n,)).fetchall()
    finally:
        con.close()
    return rows[::-1]
