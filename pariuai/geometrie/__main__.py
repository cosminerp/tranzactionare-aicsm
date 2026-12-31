"""`python -m pariuai.geometrie --dosar <date/geometrie> [--parinte <pid>]`: ora de geometrie, apoi, noaptea, învățarea. Face ce e la rând și iese."""
from __future__ import annotations

import argparse
import os
import sys
import threading
import traceback
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

from ..conducta import asculta  # noqa: E402
from ..paza_proces import Paznic  # noqa: E402
from ..plasa.__main__ import Lacat, _parinte_viu  # noqa: E402


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--dosar", required=True)
    a.add_argument("--parinte", type=int)
    a = a.parse_args(argv)
    d, oprire = Path(a.dosar), threading.Event()
    d.mkdir(parents=True, exist_ok=True)
    if a.parinte:
        asculta(oprire, "geometrie-parinte")
        viu = _parinte_viu(a.parinte)

        def veghe():
            while not oprire.wait(3):
                if not viu():
                    oprire.set()
        threading.Thread(target=veghe, daemon=True, name="geometrie-veghe").start()
    lacat = Lacat(d / "lacat")
    if not lacat.incuie():
        return 0
    Paznic("geometrie", oprire, memorie_mb=12000, dupa_oprire_s=300).start()      # fără numărătoarea trecerilor: un examen sau o învățare țin mult
    try:
        from ..atelier.aduce import Oprit, Retea
        from .lucru import Geometru
        try:
            Geometru(d, Retea(oprire=oprire), oprire=oprire).lucreaza()
        except Oprit:
            print("oprit pe drum; reiau la pornirea următoare", flush=True)
        return 0
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
