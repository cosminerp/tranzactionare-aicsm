"""Procesul separat al fabricii: `python -m pariuai.creiere --dosar <date/creiere> --date <date> --parinte <pid>`.

Se oprește ordonat când se închide conducta de intrare (aplicația s-a închis sau a murit), dispare procesul-părinte sau trece `--durata` secunde (numai la o probă scurtă).
Un singur proces pe dosar: al doilea așteaptă cel mult 40 s să se elibereze, apoi iese. O naștere în curs se pierde la oprire; se reia la pornirea următoare."""
from __future__ import annotations

import argparse
import os
import sys
import threading
import time
import traceback
from pathlib import Path

from ..conducta import asculta
from ..plasa.__main__ import Lacat, _parinte_viu


def prioritate_mica():
    """Antrenarea lucrează numai cu ce rămâne liber din procesor."""
    try:
        if os.name == "nt":
            import ctypes
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.GetCurrentProcess.restype = ctypes.c_void_p
            k.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
            k.SetPriorityClass(k.GetCurrentProcess(), 0x00000040)      # IDLE_PRIORITY_CLASS
        else:
            os.nice(15)
    except (OSError, AttributeError):
        pass


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--dosar", required=True)
    a.add_argument("--date")
    a.add_argument("--parinte", type=int)
    a.add_argument("--durata", type=float)
    a = a.parse_args(argv)
    dosar = Path(a.dosar)
    dosar.mkdir(parents=True, exist_ok=True)
    oprire = threading.Event()
    if a.parinte:
        asculta(oprire, "creiere-parinte")                   # fără citire blocantă: vezi conducta.py
        viu = _parinte_viu(a.parinte)

        def veghe():
            while not oprire.wait(3):
                if not viu():
                    oprire.set()
        threading.Thread(target=veghe, daemon=True, name="creiere-veghe").start()
    lacat, t0 = Lacat(dosar / "lacat"), time.monotonic()
    while not lacat.incuie():
        if time.monotonic() - t0 > 40 or oprire.wait(1):
            print("alt proces ține deja fabrica; ies", flush=True)
            return 3
    prioritate_mica()
    from .fabrica import Fabrica
    f = Fabrica(dosar, a.date, noteaza=lambda m: print(m, flush=True), procese=True)
    f.noteaza(f"pornit, proces {os.getpid()}, {len(f.vii())} vii, sămânță: {', '.join(f.hrana.parti) or 'nu este'}")
    cod = 0
    try:
        f.ruleaza(oprire, a.durata)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        cod = 1
    f.noteaza(f"oprit, cod {cod}")
    return cod


if __name__ == "__main__":
    c = main()
    sys.stdout.flush()
    os._exit(c)
