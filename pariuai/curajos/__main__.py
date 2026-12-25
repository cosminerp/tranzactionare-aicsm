"""Procesul separat al contului curajos: `python -m pariuai.curajos --dosar <date/curajos> --date <date> --parinte <pid>`.

Se oprește ordonat când se închide conducta de intrare (aplicația s-a închis sau a murit), dispare procesul-părinte sau trece `--durata` secunde (numai la o probă scurtă).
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

from ..conducta import asculta
from ..plasa.__main__ import Lacat, _parinte_viu
from .garda import Garda


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--dosar", required=True)
    a.add_argument("--date")
    a.add_argument("--parinte", type=int)
    a.add_argument("--durata", type=float)
    a = a.parse_args(argv)
    dosar = Path(a.dosar)
    dosar.mkdir(parents=True, exist_ok=True)
    garda, oprire = Garda(dosar), threading.Event()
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
    if os.name != "nt":
        try:
            os.nice(5)
        except OSError:
            pass
    garda.pas("lacătul e al meu; încarc modulele")
    from .proces import Proces
    garda.pas("module încărcate; deschid registrul și citesc lista piețelor")
    proba = os.environ.get("CURAJOS_PROBA_URL", "")          # numai pentru teste: un server de pe acest calculator, fără nicio citire REST
    proba = proba if proba.startswith("ws://127.0.0.1:") else ""

    def fara_rest(url, timeout=0):
        raise OSError("fără REST în probă")
    p = Proces(dosar, a.date, get=fara_rest if proba else None)
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "pornit, proces", os.getpid(), "reluat" if p.reluat else "de la zero", f"{len(p.piete)} piețe", flush=True)
    cod = 0
    try:
        p.eveniment(p.ceas.ms(), "pornire", json.dumps({"pid": os.getpid(), "reluat": p.reluat, "piete": len(p.piete), "jucatori": list(p.casa.jucatori)}))
        if proba:
            p.porneste(url_k=proba, url_b=proba, incalzire=False)
        else:
            p.porneste()
        garda.pas("legăturile au pornit")
        p.garda = garda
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
