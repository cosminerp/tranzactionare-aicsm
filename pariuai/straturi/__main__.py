"""Procesul separat al straturilor: `python -m pariuai.straturi --dosar <date/straturi> --date <date> --parinte <pid>`.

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

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")                           # înainte de numpy: un singur fir de calcul

from ..conducta import asculta  # noqa: E402
from ..paza_proces import Paznic  # noqa: E402
from ..plasa.__main__ import Lacat, _parinte_viu  # noqa: E402


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--dosar", required=True)
    a.add_argument("--date")
    a.add_argument("--parinte", type=int)
    a.add_argument("--durata", type=float)
    a.add_argument("--t1", help="folderul cu barele T1, dacă sunt deja pe calculator")
    a = a.parse_args(argv)
    dosar = Path(a.dosar)
    dosar.mkdir(parents=True, exist_ok=True)
    oprire = threading.Event()
    if a.parinte:
        asculta(oprire, "straturi-parinte")                  # fără citire blocantă: vezi conducta.py
        viu = _parinte_viu(a.parinte)

        def veghe():
            while not oprire.wait(3):
                if not viu():
                    oprire.set()
        threading.Thread(target=veghe, daemon=True, name="straturi-veghe").start()
    lacat, t0 = Lacat(dosar / "lacat"), time.monotonic()
    while not lacat.incuie():
        if time.monotonic() - t0 > 40 or oprire.wait(1):
            print("alt proces ține deja straturile; ies", flush=True)
            return 3
    if os.name != "nt":
        try:
            os.nice(5)
        except OSError:
            pass
    from .proces import Proces
    urls, net, proba = None, None, os.environ.get("STRATURI_PROBA", "")      # numai pentru teste: „ws://127.0.0.1:port http://127.0.0.1:port”, servere de pe acest calculator în locul internetului
    if proba and all(x.startswith(("ws://127.0.0.1:", "http://127.0.0.1:")) for x in proba.split()):
        from ..oracol.net import Net
        from .lumanari import GAZDE
        ws, http = proba.split()
        urls, net = (ws + "/contracte", ws + "/spot"), Net(GAZDE, oprire, proba=http)
    p = Proces(dosar, a.date, net=net, urls=urls, t1=a.t1)
    p.paznic = Paznic("straturi", oprire, tacere_s=1800, memorie_mb=8000)
    p.paznic.start()
    if urls:
        p.umplere.pv = lambda t: False                       # testele nu depind de ora la care sunt rulate
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "pornit, proces", os.getpid(), f"{p.M} piețe, {len(p.jc)} contracte și {len(p.js)} perechi spot pe Binance; simțuri:",
          ", ".join(f"{c.nume} ({'are model' if (dosar / 'modele' / (c.id + '.npz')).is_file() else 'fără model'})" for c in p.trecere.simturi if c.modul is not None) or "niciunul", flush=True)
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
