"""Executantul de lucrări (11.12.2026, cerut de Cosmin: „infrastructura necesară pentru a opera toate modificările, eu am acces
doar la telefon”). Sesiunile programate nu au shell pe Windows; pot doar scrie fișiere. Ca să poată instala modele, descărca
greutăți și rula probe pe placa video fără nimeni la calculator, aplicația rulează ea lucrările puse într-o coadă:

  D:\\AITrading_lucru\\lucrari\\coada\\<id>.json   {"id", "script", "python", "args", "timeout_min", "descriere"}
      script  = cale RELATIVĂ în D:\\AITrading_lucru\\modele\\ (.py); orice ieșire din acest dosar e refuzată;
      python  = "sistem" (interpretorul de bază 3.12, pentru a crea medii) sau numele unui mediu din modele\\env_<nume>.
  → in_lucru\\<id>.json + jurnal\\<id>.log → gata\\<id>.json (cu codul de ieșire, durata și ultimele rânduri din jurnal)
    sau respinse\\<id>.json (cu motivul).

Reguli: o singură lucrare odată (o singură coadă pentru placa video și pentru descărcări); prioritate scăzută; procesul pornește
DETAȘAT, deci o repornire a aplicației nu-l oprește și nu-l dublează (starea e în fișiere, nu în memorie); nu pornește nimic dacă
discul D are sub 20 GB liberi; o lucrare care depășește timpul e oprită și marcată. Nu atinge date\\, contul, cheile sau setările:
lucrările rulează în afara proiectului, în D:\\AITrading_lucru."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

VERSIUNE = "lucrari-1"
REZERVA_GB = 20.0
_lock = threading.Lock()
_plock = threading.Lock()
_fir = None
WIN = os.name == "nt"


def radacina() -> Path:
    """D:\\AITrading_lucru lângă proiect (proiectul e D:\\AITrading); se poate schimba prin AITRADING_LUCRU (teste)."""
    r = os.environ.get("AITRADING_LUCRU")
    if r:
        return Path(r)
    return Path(__file__).resolve().parents[3] / "AITrading_lucru"


def _d(rad: Path, nume: str) -> Path:
    p = rad / "lucrari" / nume
    p.mkdir(parents=True, exist_ok=True)
    return p


def _scrie(p: Path, d: dict):
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _citeste(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:                                   # noqa: BLE001
        return {}


def valideaza(rad: Path, job: dict) -> tuple:
    """(comanda, motiv_refuz). Numai scripturi .py din modele\\, interpretor „sistem” sau un mediu modele\\env_<nume>."""
    modele = (rad / "modele").resolve()
    s = str(job.get("script") or "")
    if not s or s.startswith(("/", "\\")) or ":" in s:
        return None, "scriptul trebuie dat relativ la modele\\"
    f = (modele / s).resolve()
    if modele not in f.parents or f.suffix != ".py":
        return None, "scriptul trebuie să fie un .py din modele\\"
    if not f.is_file():
        return None, f"scriptul nu există: {s}"
    py = str(job.get("python") or "sistem")
    if py == "sistem":
        exe = getattr(sys, "_base_executable", None) or sys.executable
    else:
        if not py.replace("_", "").isalnum():
            return None, "nume de mediu invalid"
        exe = str(modele / f"env_{py}" / ("Scripts/python.exe" if WIN else "bin/python"))
        if not Path(exe).is_file():
            return None, f"mediul env_{py} nu există încă"
    args = [str(a) for a in (job.get("args") or [])]
    return [exe, str(f), *args], None


def _liber_gb(rad: Path) -> float:
    try:
        return shutil.disk_usage(str(rad)).free / 2**30
    except Exception:                                   # noqa: BLE001
        return 0.0


def _ruleaza(pid) -> bool:
    if not pid:
        return False
    try:
        if WIN:
            r = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}", "/NH"], capture_output=True, text=True, timeout=20,
                               creationflags=0x08000000)
            return str(int(pid)) in r.stdout
        os.kill(int(pid), 0)
        return True
    except Exception:                                   # noqa: BLE001
        return False


def _porneste(rad: Path, job: dict, cmd: list) -> int:
    """Proces detașat, cu prioritate scăzută; ieșirea în jurnal; codul de ieșire într-un fișier .cod scris de învelitoare."""
    jurnal = _d(rad, "jurnal") / f"{job['id']}.log"
    cod = _d(rad, "in_lucru") / f"{job['id']}.cod"
    env = dict(os.environ)
    env.update({"PYTHONIOENCODING": "utf-8", "TEMP": str(rad / "temp"), "TMP": str(rad / "temp"), "HF_HOME": str(rad / "modele" / "hf_cache"),
                "PIP_CACHE_DIR": str(rad / "pipcache"), "OMP_NUM_THREADS": "4", "MKL_NUM_THREADS": "4", "OPENBLAS_NUM_THREADS": "4",
                "AITRADING_LUCRU": str(rad), "AITRADING_PROIECT": str(Path(__file__).resolve().parents[2])})
    (rad / "temp").mkdir(parents=True, exist_ok=True)
    infasurare = ("import subprocess,sys,json;"
                  "c=json.loads(sys.argv[1]);f=open(sys.argv[2],'ab');"
                  "r=subprocess.call(c,stdout=f,stderr=subprocess.STDOUT);"
                  "open(sys.argv[3],'w').write(str(r))")
    exe = getattr(sys, "_base_executable", None) or sys.executable
    flags = 0
    if WIN:
        flags = 0x00000008 | 0x00000200 | 0x00004000 | 0x08000000   # DETACHED | NEW_GROUP | BELOW_NORMAL | NO_WINDOW
    p = subprocess.Popen([exe, "-c", infasurare, json.dumps(cmd), str(jurnal), str(cod)], cwd=str(rad / "modele"), env=env,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
                         close_fds=True, start_new_session=not WIN)
    return p.pid


def _coada(rad: Path) -> list:
    return sorted(_d(rad, "coada").glob("*.json"), key=lambda p: (p.stat().st_mtime, p.name))


def pas(rad: Path | None = None, acum: float | None = None) -> dict:
    """Un pas: închide lucrarea terminată (sau expirată), apoi pornește următoarea din coadă. Idempotent; sigur la repornire."""
    rad = rad or radacina()
    acum = time.time() if acum is None else acum
    with _lock:
        inl = _d(rad, "in_lucru")
        curente = sorted(inl.glob("*.json"))
        for f in curente:
            j = _citeste(f)
            codf = f.with_suffix(".cod")
            terminat = codf.exists()
            expirat = acum - float(j.get("pornit_la", acum)) > 60 * float(j.get("timeout_min", 120))
            if not terminat and not expirat and _ruleaza(j.get("pid")):
                return {"stare": "ocupat", "lucrare": j.get("id")}
            if not terminat and not expirat:
                j["cod"], j["motiv"] = None, "procesul a dispărut fără cod de ieșire"
            elif terminat:
                try:
                    j["cod"] = int(codf.read_text().strip() or -1)
                except Exception:                       # noqa: BLE001
                    j["cod"] = -1
            else:
                j["cod"], j["motiv"] = None, f"oprită: a depășit {j.get('timeout_min')} min"
                try:
                    if WIN:
                        subprocess.run(["taskkill", "/PID", str(int(j["pid"])), "/T", "/F"], capture_output=True, timeout=30,
                                       creationflags=0x08000000)
                    else:
                        os.kill(int(j["pid"]), 9)
                except Exception:                       # noqa: BLE001
                    pass
            j["terminat_la"] = acum
            j["durata_min"] = round((acum - float(j.get("pornit_la", acum))) / 60, 1)
            try:
                txt = (_d(rad, "jurnal") / f"{j['id']}.log").read_text(encoding="utf-8", errors="replace")
                j["ultimele_randuri"] = txt.splitlines()[-25:]
            except Exception:                           # noqa: BLE001
                j["ultimele_randuri"] = []
            _scrie(_d(rad, "gata") / f.name, j)
            f.unlink(missing_ok=True)
            codf.unlink(missing_ok=True)
        for f in _coada(rad):
            j = _citeste(f)
            j.setdefault("id", f.stem)
            if j["id"] != f.stem:
                j["id"] = f.stem
            if (_d(rad, "gata") / f.name).exists():
                j["motiv"] = "există deja o lucrare terminată cu același id (fără dubluri)"
                _scrie(_d(rad, "respinse") / f.name, j)
                f.unlink(missing_ok=True)
                continue
            cmd, motiv = valideaza(rad, j)
            if motiv:
                j["motiv"] = motiv
                _scrie(_d(rad, "respinse") / f.name, j)
                f.unlink(missing_ok=True)
                continue
            liber = _liber_gb(rad)
            if liber < REZERVA_GB:
                return {"stare": "asteapta_disc", "liber_gb": round(liber, 1), "lucrare": j["id"]}
            j["pornit_la"] = acum
            j["comanda"] = cmd
            j["pid"] = _porneste(rad, j, cmd)
            _scrie(inl / f.name, j)
            f.unlink(missing_ok=True)
            return {"stare": "pornit", "lucrare": j["id"], "pid": j["pid"]}
        return {"stare": "liber"}


def _bucla():
    while True:
        try:
            pas()
        except Exception:                               # noqa: BLE001
            pass
        time.sleep(60)


def porneste():
    global _fir
    if not radacina().parent.exists():
        return None
    with _plock:
        if _fir is None or not _fir.is_alive():
            _fir = threading.Thread(target=_bucla, name="lucrari", daemon=True)
            _fir.start()
    return _fir


def stare(rad: Path | None = None, n: int = 12) -> dict:
    rad = rad or radacina()
    if not (rad / "lucrari").exists():
        return {"versiune": VERSIUNE, "pornit": False, "dosar": str(rad)}
    f = lambda nume: [_citeste(p) for p in sorted((rad / "lucrari" / nume).glob("*.json"), key=lambda p: -p.stat().st_mtime)][:n]
    gata = f("gata")
    for j in gata:
        j.pop("comanda", None)
    return {"versiune": VERSIUNE, "pornit": True, "dosar": str(rad), "liber_gb": round(_liber_gb(rad), 1), "rezerva_gb": REZERVA_GB,
            "in_lucru": f("in_lucru"), "coada": f("coada"), "gata": gata, "respinse": f("respinse")}
