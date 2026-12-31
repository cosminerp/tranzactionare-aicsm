"""Procesul separat al colectorului: `python -m pariuai.oracol --dosar <date/oracol> --date <date> --parinte <pid>`.

Se oprește ordonat când se închide conducta de intrare (aplicația s-a închis sau a murit), dispare procesul-părinte sau trece `--durata` secunde (numai la o probă scurtă).
Un singur proces pe dosar: al doilea așteaptă cel mult 40 s să se elibereze, apoi iese."""
from __future__ import annotations

import argparse
import os
import sys
import threading
import time
import traceback
from pathlib import Path

from ..conducta import asculta
from ..paza_proces import Paznic
from ..plasa.__main__ import Lacat, _parinte_viu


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
        asculta(oprire, "oracol-parinte")                    # fără citire blocantă: vezi conducta.py
        viu = _parinte_viu(a.parinte)

        def veghe():
            while not oprire.wait(3):
                if not viu():
                    oprire.set()
        threading.Thread(target=veghe, daemon=True, name="oracol-veghe").start()
    lacat, t0 = Lacat(dosar / "lacat"), time.monotonic()
    while not lacat.incuie():
        if time.monotonic() - t0 > 40 or oprire.wait(1):
            print("alt proces ține deja colectorul; ies", flush=True)
            return 3
    if os.name != "nt":
        try:
            os.nice(5)
        except OSError:
            pass
    from .proces import Proces
    proba = os.environ.get("ORACOL_PROBA_URL", "")           # numai pentru teste: un server de pe acest calculator în locul internetului
    p = Proces(dosar, a.date, proba=proba if proba.startswith("http://127.0.0.1:") else None)
    p.paznic = Paznic("oracol", oprire, tacere_s=1800, memorie_mb=4000)
    p.paznic.start()
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "pornit, proces", os.getpid(), f"{len(p.randuri)} cititori", *(f"| nu se încarcă {n}: {e}" for n, e in p.rele), flush=True)
    cod = 0
    try:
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
    os._exit(c)                                              # firele de rețea pot sta într-o cerere; totul e deja scris și închis
