"""Antrenarea lunară a modelului 2, în proces separat (python -m pariuai.cont_ai.antrenare <intrare.json> <iesire.json>), noaptea, cu prioritatea cea mai mică. Coduri de ieșire: 0 gata, 1 eroare."""
import json
import os
import sys
from pathlib import Path

from . import m2


def main(intrare, iesire) -> int:
    if hasattr(os, "nice"):
        os.nice(15)
    a = json.loads(Path(intrare).read_text(encoding="utf-8")); r = m2.antreneaza(a["dosar"], a["db"], a["zi"], a["luna"], fire=1)
    tmp = Path(iesire).with_suffix(".tmp"); tmp.write_text(json.dumps(r, ensure_ascii=False, allow_nan=False), encoding="utf-8"); tmp.replace(iesire); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
