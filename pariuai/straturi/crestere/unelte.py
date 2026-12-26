"""Uneltele nopții care nu au nevoie de numpy: fișiere, memorie, disc, prioritate, viața procesului mare, amprenta codului. Numai biblioteca standard, ca procesul mare să pornească într-o clipă."""
from __future__ import annotations

import ast
import hashlib
import json
import os
import shutil
import time
from pathlib import Path

NT = os.name == "nt"
ZI = 86400
PV0, PV_CICLU, PV_INAINTE, PV_DUPA = 1798074000, 18000, 180, 900      # deciziile P+V: din 5 în 5 ore; liniște de la 3 minute înainte până la 15 după
PACHET = Path(__file__).resolve().parents[1]                 # pariuai/straturi


def aproape_de_pv(t=None) -> bool:
    s = ((time.time() if t is None else t) - PV0) % PV_CICLU
    return s <= PV_DUPA or s >= PV_CICLU - PV_INAINTE


TACE = True                                                  # False numai la probe, unde nu e nicio decizie P+V de ocolit


PRETURI = None                                               # `date/curajos/parcurs.json`: acolo scrie contul curajos cât de târziu ajung la el prețurile
TARZIU_MS, BINE_MS, RABDARE_S = 700, 400, 600
_P = {"vazut": -1e9, "rau": False, "de": 0.0}


def preturi_tarzii(acum=time.monotonic) -> bool:
    """Prețurile Binance ajung târziu la contul curajos? Atunci tăcem până își revin, dar cel mult RABDARE_S la rând: dacă întârzie și fără noi, nu noi le ținem în loc."""
    t = acum()
    if t - _P["vazut"] > 2:
        ms, _P["vazut"] = None, t
        try:
            if PRETURI and time.time() - os.path.getmtime(PRETURI) < 90:
                ms = next(float(s.get("intarziere_ms") or 0) if s.get("stare") == "vie" else 1e9 for s in citeste(PRETURI)["surse"] if s.get("id") == "binance")
        except (OSError, TypeError, ValueError, KeyError, AttributeError, StopIteration):
            pass
        rau = ms is not None and ms > (BINE_MS if _P["rau"] else TARZIU_MS)
        if rau and not _P["rau"]:
            _P["de"] = t
        _P["rau"] = rau
    return _P["rau"] and t - _P["de"] < RABDARE_S


def respira():
    """Chemată des de tot ce muncește: doarme în ferestrele P+V și cât timp întârzie prețurile contului curajos."""
    while TACE and (aproape_de_pv() or preturi_tarzii()):
        time.sleep(2)


# ---------- fișiere ----------
def inlocuieste(a, b, incercari=40):
    for n in range(incercari):                               # pe Windows un cititor poate ține fișierul o clipă
        try:
            return os.replace(a, b)
        except PermissionError:
            if n == incercari - 1:
                raise
            time.sleep(0.25)


def citeste(cale, implicit=None):
    for n in range(10):
        try:
            return json.loads(Path(cale).read_text(encoding="utf-8"))
        except PermissionError:                              # pe Windows, cât e înlocuit sau îl ține un antivirus: o clipă
            time.sleep(0.1)
        except (OSError, ValueError):
            break
    return implicit


def scrie(cale, d, frumos=False):
    c = Path(cale)
    c.parent.mkdir(parents=True, exist_ok=True)
    t = c.with_name(c.name + ".tmp")
    t.write_text(json.dumps(d, ensure_ascii=False, indent=1 if frumos else None, separators=None if frumos else (",", ":"), default=float), encoding="utf-8")
    inlocuieste(t, c)


def copiaza(a, b):
    """Un fișier pus dintr-odată: cine îl citește vede ori pe cel vechi, ori pe cel nou, niciodată jumătate."""
    b = Path(b)
    b.parent.mkdir(parents=True, exist_ok=True)
    t = b.with_name(b.name + ".tmp")
    shutil.copyfile(a, t)
    inlocuieste(t, b)


def sterge(*cai):
    for c in cai:
        c = Path(c)
        if c.is_dir():
            shutil.rmtree(c, ignore_errors=True)
        else:
            try:
                c.unlink()
            except OSError:
                pass


def dosar_gol(d) -> Path:
    """Un dosar nou, gol. Pe Windows cel vechi poate mai sta o clipă în mâna altcuiva."""
    d = Path(d)
    for _ in range(40):
        shutil.rmtree(d, ignore_errors=True)
        try:
            d.mkdir(parents=True)
            return d
        except OSError:
            time.sleep(0.25)
    d.mkdir(parents=True, exist_ok=True)
    return d


def sha(cale) -> str | None:
    try:
        return hashlib.sha256(Path(cale).read_bytes()).hexdigest()
    except OSError:
        return None


# ---------- amprenta codului ----------
def _fara_vorbe(text: str) -> str:
    """Codul fără comentarii și fără textele de la început: o explicație rescrisă nu schimbă ce se socotește."""
    a = ast.parse(text)
    for n in ast.walk(a):
        b = getattr(n, "body", None)
        if isinstance(b, list) and b and isinstance(b[0], ast.Expr) and isinstance(b[0].value, ast.Constant) and isinstance(b[0].value.value, str):
            n.body = b[1:] or [ast.Pass()]
    return ast.dump(a)


def amprenta_cod(nume, pachet=PACHET) -> str:
    """Amprenta fișierelor date (față de pariuai/straturi): .py pe înțeles, celelalte pe conținut."""
    h = hashlib.sha256()
    for n in nume:
        b = (Path(pachet) / n).read_bytes()
        h.update(n.encode() + b"\0" + (_fara_vorbe(b.decode("utf-8")).encode() if n.endswith(".py") else b.replace(b"\r\n", b"\n")) + b"\0")
    return h.hexdigest()[:16]


BAZA = ("comun.py", "piete.json", "simturi/__init__.py", "simturi/bare.py", "simturi/profil.json")


def amprenta_randurilor(simt=None, pachet=PACHET) -> str:
    """De ce cod depind țintele (fără `simt`) sau rândurile de învățat ale unui simț: dacă se schimbă, ele se fac din nou."""
    return amprenta_cod((*BAZA, *([f"simturi/{simt}.py"] if simt else [])), pachet)


def amprenta_pachetului(pachet=PACHET) -> str:
    """Tot codul straturilor: un lucrător pornit chiar când se instalează o versiune nouă nu amestecă bucăți din amândouă."""
    return amprenta_cod(sorted(f.relative_to(pachet).as_posix() for f in Path(pachet).rglob("*.py") if "__pycache__" not in f.parts), pachet)


# ---------- calculatorul ----------
def prioritate_mica():
    """Sub normal, nu cea mai mică: pe un calculator plin, un proces cu prioritatea cea mai mică poate aștepta oricât."""
    try:
        if NT:
            import ctypes
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.GetCurrentProcess.restype = ctypes.c_void_p
            k.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
            k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)
        else:
            os.nice(10)
    except (OSError, AttributeError):
        pass


def memorie_gb() -> float:
    """Memoria liberă acum."""
    try:
        if NT:
            import ctypes

            class M(ctypes.Structure):
                _fields_ = [("n", ctypes.c_uint32), ("proc", ctypes.c_uint32)] + [(x, ctypes.c_uint64) for x in ("tot", "liber", "tp", "lp", "tv", "lv", "le")]
            m = M()
            m.n = ctypes.sizeof(M)
            ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(m))
            return m.liber / 2 ** 30
        with open("/proc/meminfo") as f:
            return next(int(r.split()[1]) for r in f if r.startswith("MemAvailable")) / 2 ** 20
    except Exception:  # noqa: BLE001
        return 1e9


def disc_gb(cale) -> float:
    try:
        return shutil.disk_usage(cale).free / 2 ** 30
    except OSError:
        return 1e9


def varf_gb():
    """Cea mai multă memorie ținută de procesul acesta."""
    try:
        if NT:
            import ctypes

            class P(ctypes.Structure):
                _fields_ = [("cb", ctypes.c_uint32), ("pf", ctypes.c_uint32)] + [(x, ctypes.c_size_t) for x in ("varf", "acum", "a", "b", "c", "d", "e", "f")]
            p, k = P(), ctypes.WinDLL("kernel32")
            p.cb = ctypes.sizeof(P)
            k.GetCurrentProcess.restype = ctypes.c_void_p
            k.K32GetProcessMemoryInfo.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32)
            k.K32GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(p), p.cb)
            return round(p.varf / 2 ** 30, 2)
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2 ** 20, 2)
    except Exception:  # noqa: BLE001
        return None


def parintele_viu(pid):
    """→ viu(): mai trăiește procesul mare? Pe Windows se ține un mâner pe el (numerele proceselor se refolosesc, mânerul nu)."""
    if not NT:
        return lambda: os.getppid() == int(pid)
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.argtypes, k.OpenProcess.restype = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32), ctypes.c_void_p
    k.WaitForSingleObject.argtypes, k.WaitForSingleObject.restype = (ctypes.c_void_p, ctypes.c_uint32), ctypes.c_uint32
    h = k.OpenProcess(0x00100000, 0, int(pid))               # SYNCHRONIZE
    if h:
        return lambda: k.WaitForSingleObject(h, 0) != 0      # 0 = s-a încheiat
    mort = ctypes.get_last_error() == 87                     # nu mai există; altă greșeală: nu avem voie să-l privim, deci nu hotărâm nimic după el
    return lambda: not mort
