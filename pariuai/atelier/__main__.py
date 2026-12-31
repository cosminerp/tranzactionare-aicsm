"""`python -m pariuai.atelier --dosar <date/atelier> [--parinte <pid>]`: face ce e la rând și iese. Un singur proces pe dosar; se oprește când se închide aplicația."""
from __future__ import annotations

import argparse
import os
import sys
import threading
import traceback
from pathlib import Path

from ..conducta import asculta
from ..paza_proces import Paznic
from ..plasa.__main__ import Lacat, _parinte_viu


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--dosar", required=True)
    a.add_argument("--parinte", type=int)
    a = a.parse_args(argv)
    dosar = Path(a.dosar)
    dosar.mkdir(parents=True, exist_ok=True)
    oprire = threading.Event()
    if a.parinte:
        asculta(oprire, "atelier-parinte")                   # fără citire blocantă: vezi conducta.py
        viu = _parinte_viu(a.parinte)

        def veghe():
            while not oprire.wait(3):
                if not viu():
                    oprire.set()
        threading.Thread(target=veghe, daemon=True, name="atelier-veghe").start()
    lacat = Lacat(dosar / "lacat")
    if not lacat.incuie():
        print("alt proces ține deja atelierul; ies", flush=True)
        return 0
    Paznic("atelier", oprire, memorie_mb=12000, dupa_oprire_s=300).start()      # fără numărătoarea trecerilor: un examen sau o învățare țin mult
    if os.name != "nt":
        try:
            os.nice(15)
        except OSError:
            pass
    try:
        from .proces import ruleaza
        return ruleaza(dosar, oprire)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
