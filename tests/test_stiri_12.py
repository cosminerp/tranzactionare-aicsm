import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 12 — cererile GDELT au limita lor de timp (10.12.2026, rularea 15, reparația).
Pe calculator, la 10.12 între 08:03 și 08:13, toate cele 6 cereri GDELT au căzut cu ReadTimeout după 6–7 s (limita
fluxurilor RSS, (5, 10) s, încă la conectarea TLS); arhiva GDELT mergea cu 30 s.
Acum: GDELT (20, 45) s; celelalte surse rămân la (5, 10) s.
Rulează: python tests/test_stiri_12.py"""
import json
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri12_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai import stiri_surse as ss  # noqa: E402
from pariuai import stiri_gdelt as sg  # noqa: E402


def test_limita_gdelt():
    vechi = ss.descarca
    vazute = {}

    def fals(url, timeout=ss.TIMEOUT):
        vazute["gdelt" if "gdeltproject" in url else "rss"] = timeout
        if "gdeltproject" in url:
            return 200, json.dumps({"articles": []}).encode(), "application/json"
        return 200, b"<rss><channel></channel></rss>", "application/rss+xml"

    ss.descarca = fals
    try:
        c = ss.Cititor()
        g = sg.Rotatie().surse(["TAO", "IOTX", "KAS"], now=1000.0)
        assert len(g) == 1
        items, chei = c.citeste(g + [("CoinDesk", "https://feeds.feedburner.com/CoinDesk", 120, None)], termen_s=5)
        assert len(chei) == 2, chei
        assert tuple(vazute["gdelt"]) == tuple(sg.TIMEOUT) and sg.TIMEOUT[0] >= 20 and sg.TIMEOUT[1] >= 30, vazute
        assert tuple(vazute["rss"]) == tuple(ss.TIMEOUT) == (5, 10), vazute  # celelalte surse: neschimbat
        k = sg.cheie(g[0][1])
        assert c.stare[k]["reusite"] == 1 and c.stare[k]["eroare"] == "", c.stare[k]
    finally:
        ss.descarca = vechi
    print("OK   GDELT are limita (20, 45) s; fluxurile RSS rămân la (5, 10) s")


if __name__ == "__main__":
    test_limita_gdelt()
    print("\n1/1 verificări trecute")
