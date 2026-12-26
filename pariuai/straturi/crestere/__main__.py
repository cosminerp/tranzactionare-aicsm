"""`python -m pariuai.straturi.crestere --dosar <date/straturi> --radacina <aplicația> --parinte <pid> --pana-la <secunde epoch>`: noaptea. Cu `--lucrator <sarcina.json>`: unul din lucrătorii ei."""
import os

for _v in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):      # un singur fir pe proces; înainte de numpy
    os.environ.setdefault(_v, "1")

import argparse  # noqa: E402
import sys  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402


def main(argv=None) -> int:
    a = argparse.ArgumentParser(description="Creșterea creierelor în straturi, noaptea")
    a.add_argument("--dosar")
    a.add_argument("--radacina", default=str(Path(__file__).resolve().parents[3]))
    a.add_argument("--parinte", type=int)
    a.add_argument("--pana-la", type=float)
    a.add_argument("--procese", type=int, default=6)
    a.add_argument("--rezerva", type=float, default=8.0, help="GB de memorie lăsați aplicației")
    a.add_argument("--disc", type=float, default=8.0, help="GB liberi pe disc sub care se oprește")
    a.add_argument("--proba", help="numai pentru probe: un .json cu piețe, trimestre, gene")
    a.add_argument("--lucrator")
    x = a.parse_args(argv)
    if x.lucrator:
        from .lucru import lucreaza
        return lucreaza(x.lucrator)
    from ...conducta import asculta
    from ...plasa.__main__ import Lacat
    from . import OCUPAT
    from .dirijor import Dirijor
    from .unelte import citeste, parintele_viu
    N, oprire = Path(x.dosar) / "noapte", threading.Event()
    N.mkdir(parents=True, exist_ok=True)
    lacat = Lacat(N / "LACAT")
    if not lacat.incuie():
        print("alt proces ține deja noaptea straturilor; ies", flush=True)
        return OCUPAT
    viu = lambda: True
    if x.parinte:
        asculta(oprire, "noaptea-parinte")                   # fără citire blocantă: vezi conducta.py
        viu = parintele_viu(x.parinte)
    try:
        return Dirijor(x.dosar, x.radacina, x.pana_la or time.time() + 5 * 3600, x.procese, x.rezerva, x.disc, lambda: not oprire.is_set() and viu(), proba=citeste(x.proba) if x.proba else None).ruleaza()
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    c = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(c)
