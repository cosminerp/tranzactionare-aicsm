"""Procesul separat al probei: `python -m pariuai.plasa --dosar <date/plasa> --parinte <pid>`.

Se oprește ordonat când: se închide conducta de intrare (aplicația s-a închis sau a murit), dispare procesul-părinte, sau trece `--durata` secunde (numai la proba scurtă).
Un singur proces pe dosar: al doilea așteaptă cel mult 40 s să se elibereze, apoi iese."""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import traceback
from pathlib import Path

from ..paza_proces import Paznic


class Lacat:
    """Fișier încuiat de sistemul de operare; se descuie singur dacă procesul moare."""
    def __init__(self, cale):
        self.f = open(cale, "a+b")

    def incuie(self) -> bool:
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False


def _parinte_viu(pid):
    """Funcție care spune dacă procesul-părinte mai trăiește. Pe Windows ține un mâner deschis, deci refolosirea numărului de proces nu înșală."""
    if os.name == "nt":
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = ctypes.c_void_p
        k.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
        h = k.OpenProcess(0x00100000, False, int(pid))       # SYNCHRONIZE
        return (lambda: k.WaitForSingleObject(h, 0) == 0x102) if h else (lambda: False)
    return lambda: os.getppid() == int(pid)


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--dosar", required=True)
    a.add_argument("--parinte", type=int)
    a.add_argument("--durata", type=float)
    a.add_argument("--fara-inregistrare", action="store_true")
    a = a.parse_args(argv)
    dosar = Path(a.dosar)
    dosar.mkdir(parents=True, exist_ok=True)
    oprire = threading.Event()
    paznic = Paznic("plasa", oprire, tacere_s=600, memorie_mb=3000)
    if a.parinte:
        def conducta():
            try:
                while os.read(0, 4096):                      # citire directă, fără tamponul lui sys.stdin (care ar ține un lacăt la închidere)
                    pass
            except OSError:
                pass
            oprire.set()
        threading.Thread(target=conducta, daemon=True, name="plasa-parinte").start()
        viu = _parinte_viu(a.parinte)

        def veghe():
            while not oprire.wait(3):
                if not viu():
                    oprire.set()
        threading.Thread(target=veghe, daemon=True, name="plasa-veghe").start()
    lacat, t0 = Lacat(dosar / "lacat"), time.monotonic()
    while not lacat.incuie():
        if time.monotonic() - t0 > 40 or oprire.wait(1):
            print("alt proces ține deja proba asta; ies", flush=True)
            return 3
    if os.name != "nt":
        try:
            os.nice(5)
        except OSError:
            pass
    from .proces import Proces
    from .protocol import incarca
    from .samanta import seminte
    prot = incarca()                                         # refuză să pornească dacă protocolul scris înainte a fost schimbat
    p = Proces(dosar, seminte(), prot, inregistreaza=not a.fara_inregistrare, cu_verdict=not a.durata)
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "pornit, proces", os.getpid(), "reluat" if p.reluat else "de la zero", flush=True)
    cod, p.paznic = 0, paznic
    paznic.start()                                           # după lacăt: de aici procesul e cel care lucrează
    try:
        p.reg.eveniment(p.ceas.ms(), "pornire", json.dumps({"pid": os.getpid(), "reluat": p.reluat, "protocol": prot["amprenta"]}))
        proba = os.environ.get("PLASA_PROBA_URL", "")        # numai pentru teste: un server de pe acest calculator, fără citiri REST
        if proba.startswith("ws://127.0.0.1:"):
            p.porneste(url_k=proba, url_b=proba, incalzire=False)
        else:
            p.porneste()
        p.ruleaza(oprire, a.durata)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        cod = 1
    finally:
        p.inchide()
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "oprit, cod", cod, flush=True)
    return cod


if __name__ == "__main__":
    c = main()
    sys.stdout.flush()
    os._exit(c)                                              # firele de rețea pot sta în citire; totul e deja scris și închis
