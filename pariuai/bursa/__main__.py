"""python -m pariuai.bursa --dosar <date/bursa> [--parinte pid] [--lectie]: o seară de lucru sau, cu --lectie, o rețea nouă; apoi iese. 0 = gata, 3 = prețurile nu sunt încă toate (sau nu are din ce învăța)."""
import argparse
import os
import sys
import threading
import time

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

from ..paza_proces import Paznic  # noqa: E402
from ..plasa.__main__ import _parinte_viu  # noqa: E402
from . import GATA, LIPSA, urmatoarea  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dosar", required=True)
    ap.add_argument("--parinte", type=int, default=0)
    ap.add_argument("--lectie", action="store_true")
    a = ap.parse_args()
    oprire = threading.Event()
    Paznic("bursa", oprire, memorie_mb=3000, dupa_oprire_s=20).start()
    if a.parinte:
        viu = _parinte_viu(a.parinte)

        def veghe():
            while viu():
                time.sleep(2)
            oprire.set()
        threading.Thread(target=veghe, daemon=True).start()
    from . import lucru, yahoo
    spune = lambda m: print(time.strftime("%Y-%m-%d %H:%M:%S"), m, flush=True)
    t = time.time()
    if a.lectie:
        r = lucru.lectia(a.dosar, t, oprire=oprire.is_set)
        spune(f"o rețea nouă: numărul {r['nr']}, învățată până la {r['pana_la']}, {time.time() - t:.0f} s" if r else "lecția nu s-a făcut: oprită sau fără istoric")
        return GATA if r else LIPSA
    try:
        e = lucru.seara(a.dosar, t, urmatoarea=urmatoarea(t), oprire=oprire.is_set, noteaza=spune)
    except (lucru.Lipsa, yahoo.Refuzat) as ex:
        spune(f"se reia mai târziu: {ex}")
        return LIPSA
    spune(f"gata: ziua {e['zi']}, {e['cont']['valoare']} USD, {e['cont']['pozitii']} poziții, {len(e['ordine'])} schimbări mâine, {time.time() - t:.0f} s")
    return GATA


if __name__ == "__main__":
    sys.exit(main())
