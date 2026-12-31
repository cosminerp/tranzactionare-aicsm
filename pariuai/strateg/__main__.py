"""python -m pariuai.strateg --date <date> --zi <ziua> --iesire <fișier.json> [--parinte pid]: o singură socoteală, apoi iese. Numai citire; nimic de pe rețea."""
import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")

from ..paza_proces import Paznic  # noqa: E402
from ..plasa.__main__ import _parinte_viu  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--zi", type=int, required=True)
    ap.add_argument("--iesire", required=True)
    ap.add_argument("--parinte", type=int, default=0)
    a = ap.parse_args()
    oprire = threading.Event()
    Paznic("strateg", oprire, memorie_mb=6000, dupa_oprire_s=5).start()
    if a.parinte:
        viu = _parinte_viu(a.parinte)

        def veghe():
            while viu():
                time.sleep(2)
            oprire.set()                                     # părintele a murit: socoteala nu mai folosește nimănui
        threading.Thread(target=veghe, daemon=True).start()
    from ..cont_ai import m2 as M2
    from .calcul import socoteste
    t, d = time.time(), Path(a.date) / "cont_ai"
    r = socoteste(M2.panouri(M2.istoricul(d / "model2"), d / "piete.db", a.zi), a.zi)
    f, tmp = Path(a.iesire), Path(a.iesire + ".tmp")
    try:                                                     # socoteala lui singur, zi de zi: ce era scris rămâne, zilele din fereastră se refac
        vechi = {int(z): x for z, x in json.loads(f.read_text(encoding="utf-8")).get("zile", ())}
    except (OSError, ValueError, TypeError, AttributeError):
        vechi = {}
    r["zile"] = [[z, x] for z, x in sorted({**vechi, **dict(r["zile"])}.items())][-800:]
    tmp.write_text(json.dumps(r, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    os.replace(tmp, f)
    print(f"strategul: ziua {a.zi}, {r['cate']} piețe, {time.time() - t:.0f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
