"""Procesul separat al contului curajos: `python -m pariuai.curajos --dosar <date/curajos> --date <date> --parinte <pid>`.

Se oprește ordonat când se închide conducta de intrare (aplicația s-a închis sau a murit), dispare procesul-părinte sau trece `--durata` secunde (numai la o probă scurtă).
Un singur proces pe dosar: al doilea așteaptă cel mult 40 s să se elibereze, apoi iese."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

from ..conducta import asculta
from ..paza_proces import Paznic
from ..plasa.__main__ import Lacat, _parinte_viu
from .garda import Garda


def porneste_lectii(p):
    """Un proces de cercetare separat. Nu reține conducta de viață a contului."""
    try:
        if not (p.date / "lectii" / "activ").is_file():
            return None
        date = str(p.date.resolve())
        optiuni = subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        return subprocess.Popen(
            [sys.executable, "-m", "pariuai.lectii", "--date", date, "--parinte", str(os.getpid())],
            cwd=Path(__file__).resolve().parents[2],
            env=dict(os.environ, PARIUAI_DATA=date, EWT_SIMULARE="1"),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=optiuni)
    except Exception as e:
        p.eroare("pornirea lecțiilor", e)
        return None


def tine_lectiile(p, oprire, pauza=600.0):
    """Pe firul lui: dacă procesul lecțiilor moare, îl pornește din nou, cel mult o dată la zece minute. Contul nu așteaptă niciodată după el."""
    def bucla():
        while not oprire.is_set():
            lectii = porneste_lectii(p)
            if lectii is None:
                return
            while lectii.poll() is None:
                if oprire.wait(min(5.0, pauza)):
                    return
            print(time.strftime("%Y-%m-%d %H:%M:%S"), f"procesul lecțiilor a ieșit cu codul {lectii.returncode}; îl pornesc din nou peste {pauza / 60:.0f} minute", flush=True)
            oprire.wait(pauza)
    fir = threading.Thread(target=bucla, daemon=True, name="curajos-lectii")
    fir.start()
    return fir


def prioritatea() -> str:
    """Ne luăm prioritatea normală, oricum am fi fost porniți, și spunem ce a rămas: se scrie la pornire, ca să se vadă."""
    if os.name != "nt":
        return f"nice {os.nice(0)}"
    try:
        import ctypes
        k = ctypes.WinDLL("kernel32")
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass.argtypes, k.GetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32], [ctypes.c_void_p]
        k.SetPriorityClass(k.GetCurrentProcess(), 0x20)
        x = k.GetPriorityClass(k.GetCurrentProcess())
        return {0x20: "normală", 0x40: "numai când calculatorul e liber", 0x4000: "sub normal", 0x8000: "peste normal", 0x80: "mare"}.get(x, hex(x))
    except Exception as e:  # noqa: BLE001 — numai de spus
        return f"nu se știe ({type(e).__name__})"


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--dosar", required=True)
    a.add_argument("--date")
    a.add_argument("--parinte", type=int)
    a.add_argument("--durata", type=float)
    a = a.parse_args(argv)
    dosar = Path(a.dosar)
    dosar.mkdir(parents=True, exist_ok=True)
    garda, oprire, prioritate = Garda(dosar), threading.Event(), prioritatea()
    if a.parinte:
        asculta(oprire, "curajos-parinte")                   # fără citire blocantă: vezi conducta.py
        viu = _parinte_viu(a.parinte)

        def veghe():
            while not oprire.wait(3):
                if not viu():
                    oprire.set()
        threading.Thread(target=veghe, daemon=True, name="curajos-veghe").start()
    lacat, t0 = Lacat(dosar / "lacat"), time.monotonic()
    while not lacat.incuie():
        if time.monotonic() - t0 > 40 or oprire.wait(1):
            print("alt proces ține deja contul curajos; ies", flush=True)
            return 3
    garda.pas("lacătul e al meu; încarc modulele")
    from .proces import Proces
    garda.pas("module încărcate; deschid registrul")
    proba = os.environ.get("CURAJOS_PROBA_URL", "")          # numai pentru teste: un server de pe acest calculator, fără nicio citire REST
    proba = proba if proba.startswith("ws://127.0.0.1:") else ""

    def fara_rest(url, timeout=0):
        raise OSError("fără REST în probă")
    p = Proces(dosar, a.date, get=fara_rest if proba else None, pas=garda.pas)
    p.paznic = Paznic("curajos", oprire, tacere_s=900, memorie_mb=4000)
    p.paznic.start()
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "pornit, proces", os.getpid(), "reluat" if p.reluat else "de la zero", f"{len(p.piete)} piețe", flush=True)
    cod = 0
    try:
        p.eveniment(p.ceas.ms(), "pornire", json.dumps({"pid": os.getpid(), "prioritate": prioritate, "reluat": p.reluat, "piete": len(p.piete), "jucatori": list(p.casa.jucatori)}))
        if proba:
            p.porneste(url_k=proba, url_b=proba, incalzire=False)
        else:
            p.porneste()
        garda.pas("legăturile au pornit")
        p.garda = garda
        tine_lectiile(p, oprire)
        p.ruleaza(oprire, a.durata)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        cod = 1
    finally:
        p.inchide()                                          # și oprirea e sub pază: dacă se blochează, se vede unde
        garda.gata()
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "oprit, cod", cod, flush=True)
    return cod


if __name__ == "__main__":
    c = main()
    sys.stdout.flush()
    os._exit(c)                                              # firele de rețea pot sta în citire; totul e deja scris și închis
