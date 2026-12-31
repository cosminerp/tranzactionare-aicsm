"""Paznicul din fiecare proces separat al aplicației: dacă bucla nu mai trece, dacă memoria crește peste plafon sau dacă i s-a cerut oprirea și nu se oprește, procesul iese singur, iar motorul îl pornește din nou.

De ce există: pe 29 decembrie 2026 proba plasei adânci s-a agățat într-o trimitere pe rețea. Mesajele bursei s-au adunat în coadă două zile, până la 55 GB, calculatorul a rămas fără memorie și a trebuit repornit.
Motorul nu o putea ajuta: își pornise între timp alt proces, iar cel agățat ținea mai departe lacătul. De aici, paza stă în procesul însuși, pe un fir al ei, și nu depinde de nimeni.

    paznic = Paznic("plasa", oprire, tacere_s=600, memorie_mb=3000)
    paznic.start()
    …în buclă, la fiecare trecere: paznic.bate()

Tăcerea se numără în priviri, nu în ore: după ce calculatorul a dormit, un proces sănătos nu e luat drept agățat. Numai biblioteca standard."""
from __future__ import annotations

import faulthandler
import os
import sys
import threading
import time

COD_BLOCAT, COD_MEMORIE, COD_OPRIRE = 75, 76, 77
LA_RAND = 3                                                  # de câte ori la rând trebuie văzută memoria peste plafon


def memoria_mb() -> float | None:
    """Memoria luată de procesul acesta, MB: pe Windows cea promisă lui (și ce e mutat pe disc), pe Linux cea folosită. None dacă nu se poate citi."""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class _PMC(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
            k32 = ctypes.WinDLL("kernel32")
            k32.GetCurrentProcess.restype = wintypes.HANDLE
            f = k32.K32GetProcessMemoryInfo
            f.argtypes, f.restype = [wintypes.HANDLE, ctypes.POINTER(_PMC), wintypes.DWORD], wintypes.BOOL
            c = _PMC()
            c.cb = ctypes.sizeof(_PMC)
            return c.PagefileUsage / 2**20 if f(k32.GetCurrentProcess(), ctypes.byref(c), c.cb) else None
        with open("/proc/self/statm") as h:
            return int(h.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 2**20
    except Exception:  # noqa: BLE001 — paza nu are voie să strice ce păzește
        return None


class Paznic(threading.Thread):
    def __init__(self, nume, oprire: threading.Event | None = None, tacere_s: float | None = None, memorie_mb: float | None = None, dupa_oprire_s: float = 90.0, pas_s: float = 5.0, iesi=os._exit, masoara=memoria_mb, spune=None):
        super().__init__(name=f"{nume}-paznic", daemon=True)
        self.oprire, self.tacere_s, self.memorie_mb, self.dupa_oprire_s, self.pas_s, self.iesi, self.masoara = oprire, tacere_s, memorie_mb, dupa_oprire_s, pas_s, iesi, masoara
        self.spune = spune or (lambda m: print(time.strftime("%Y-%m-%d %H:%M:%S"), m, flush=True))
        self.batai, self._vazute, self._tace, self._se_opreste, self._mult = 0, 0, 0, 0, 0

    def bate(self):
        """Din bucla procesului, la fiecare trecere."""
        self.batai += 1

    def priveste(self) -> tuple[int, str] | None:
        """O privire. (codul, motivul) dacă procesul trebuie să iasă, altfel None."""
        if self.oprire is not None and self.oprire.is_set():
            self._se_opreste += 1
            return (COD_OPRIRE, f"i s-a cerut să se oprească acum {self._se_opreste * self.pas_s:.0f} s și nu s-a oprit") if self._se_opreste * self.pas_s >= self.dupa_oprire_s else None
        if self.tacere_s is not None:
            self._tace, self._vazute = (0 if self.batai != self._vazute else self._tace + 1), self.batai
            if self._tace * self.pas_s >= self.tacere_s:
                return COD_BLOCAT, f"bucla nu a mai trecut de {self._tace * self.pas_s:.0f} s"
        if self.memorie_mb is not None:
            m = self.masoara()
            self._mult = self._mult + 1 if m is not None and m > self.memorie_mb else 0
            if self._mult >= LA_RAND:
                return COD_MEMORIE, f"ține {m:.0f} MB de memorie, peste plafonul de {self.memorie_mb:.0f}"
        return None

    def run(self):
        while True:
            time.sleep(self.pas_s)
            try:
                r = self.priveste()
            except Exception:  # noqa: BLE001
                continue
            if r is None:
                continue
            cod, motiv = r
            try:
                self.spune(f"paznicul: {motiv}; procesul iese (cod {cod}) și pornește din nou")
            except Exception:  # noqa: BLE001
                pass
            if cod == COD_MEMORIE and self.oprire is not None:
                self.memorie_mb = None                       # bucla încă trece: întâi ordonat, cu tot ce are de scris; dacă nu reușește, iese la privirea de după `dupa_oprire_s`
                self.oprire.set()
                continue
            try:
                faulthandler.dump_traceback(file=sys.stderr, all_threads=True)      # în proces.log: unde a rămas fiecare fir
            except Exception:  # noqa: BLE001
                pass
            self.iesi(cod)
            return
