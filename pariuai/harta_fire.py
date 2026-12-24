"""Harta firelor (24.12.2026): câte secunde de procesor consumă fiecare fir al aplicației și cât așteaptă un fir până primește din nou GIL-ul.

De ce: procesul are ~35 de fire și un singur GIL. Pe calculator, bara a ajuns de la 12–21 s la minute întregi, cu procesorul la 10–20%: firele
se așteaptă unul pe altul, dar nicio cifră nu spunea care dintre ele ține GIL-ul. Acum, la fiecare fereastră de 10 minute, rândul „proces” din
`performanta` primește în `detalii`: `fire_cpu` = [[nume, secunde de procesor], …] și `gil_ms` = întârzierea mediană și maximă a unui fir care
cere GIL-ul o dată pe secundă. Numai măsură: nu oprește, nu pornește și nu schimbă nimic. Orice eroare = câmp lipsă."""
from __future__ import annotations

import os
import re
import sys
import threading
import time

PERIOADA_S = 1.0
COMUTARE_S = 0.001


def comutare_rapida() -> float:
    """Un fir care cere GIL-ul îl primește după ~1 ms, nu după 5 ms (în Windows, ceasul de 15,6 ms făcea din ele până la 15 ms). Fiecare citire
    din bază, fiecare lacăt și fiecare răspuns al paginii trece prin această așteptare. Oprire de mână: EWT_COMUTARE_MS=5."""
    try:
        s = float(os.environ.get("EWT_COMUTARE_MS", COMUTARE_S * 1000)) / 1000
        sys.setswitchinterval(min(max(s, 0.0005), 0.05))
        if os.name == "nt" and s < 0.005:
            import ctypes
            ctypes.WinDLL("winmm").timeBeginPeriod(1)      # numai pentru procesul acesta; Windows îl anulează la ieșire
    except Exception:  # noqa: BLE001 — rămâne comutarea implicită
        pass
    return sys.getswitchinterval()


def _cpu_windows(tid: int):
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenThread.restype = w.HANDLE
    k.OpenThread.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k.GetThreadTimes.argtypes = [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4
    k.CloseHandle.argtypes = [w.HANDLE]
    h = k.OpenThread(0x0800, False, int(tid))                # THREAD_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        t = [w.FILETIME() for _ in range(4)]
        if not k.GetThreadTimes(h, *map(ctypes.byref, t)):
            return None
        return sum((x.dwHighDateTime << 32 | x.dwLowDateTime) for x in t[2:]) / 1e7
    finally:
        k.CloseHandle(h)


def _cpu_linux(tid: int):
    with open(f"/proc/self/task/{int(tid)}/stat") as f:
        v = f.read().rsplit(")", 1)[1].split()
    return (int(v[11]) + int(v[12])) / os.sysconf("SC_CLK_TCK")


def cpu_fir(tid: int):
    """Secundele de procesor ale firului (id nativ), sau None."""
    try:
        return _cpu_windows(tid) if os.name == "nt" else _cpu_linux(tid)
    except Exception:  # noqa: BLE001
        return None


def nume_fir(nume: str) -> str:
    """„Thread-123 (_academie)” → „_academie”; „AnyIO worker thread”, „ThreadPoolExecutor-3_1” → fără numere: firele de același fel se adună."""
    m = re.fullmatch(r"Thread-\d+ \((.+)\)", nume or "?")
    return m.group(1) if m else re.sub(r"[-_ ]*\d+", "", nume or "?") or "?"


class Harta:
    def __init__(self):
        self._lacat = threading.Lock()
        self._vechi, self._suma, self._gil = {}, {}, []
        self._stop = threading.Event()
        self.fir = None

    def proba(self):
        acum = {}
        for t in threading.enumerate():
            if t.native_id is not None:
                c = cpu_fir(t.native_id)
                if c is not None:
                    acum[(t.native_id, t.ident)] = (nume_fir(t.name), c)
        with self._lacat:
            for k, (nume, c) in acum.items():
                d = c - self._vechi.get(k, (nume, 0.0))[1]
                if d > 0:
                    self._suma[nume] = self._suma.get(nume, 0.0) + d
            self._vechi = acum

    def _bucla(self):
        k = 0
        while True:
            t = time.perf_counter()
            if self._stop.wait(PERIOADA_S):
                return
            intarziere = (time.perf_counter() - t - PERIOADA_S) * 1000
            with self._lacat:
                if len(self._gil) < 5000:
                    self._gil.append(max(0.0, intarziere))
            k += 1
            if k % 10 == 0:
                try:
                    self.proba()
                except Exception:  # noqa: BLE001
                    pass

    def porneste(self):
        if self.fir is None:
            self.proba()
            with self._lacat:
                self._suma = {}
            self.fir = threading.Thread(target=self._bucla, name="harta-fire", daemon=True)
            self.fir.start()
        return self

    def opreste(self):
        self._stop.set()

    def ia(self, cate: int = 12) -> dict:
        """Măsurătorile de la ultima chemare; apoi se ia de la zero."""
        with self._lacat:
            suma, self._suma, gil, self._gil = self._suma, {}, sorted(self._gil), []
        r = sorted(suma.items(), key=lambda x: -x[1])
        return {"fire_cpu": [[k, round(v, 1)] for k, v in r[:cate] if v >= 0.05], "fire_cpu_total_s": round(sum(suma.values()), 1),
                "gil_ms": {"median": round(gil[len(gil) // 2], 1), "p99": round(gil[min(len(gil) - 1, int(.99 * len(gil)))], 1), "max": round(gil[-1], 1)} if gil else None,
                "comutare_ms": round(sys.getswitchinterval() * 1000, 2)}
