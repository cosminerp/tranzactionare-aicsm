"""Ce s-a scos din studiu ca să poată porni proba: scorurile pe ultimele 14 zile, spreadul obișnuit, volumul, beta, pasul de preț și perechea Binance, pe fiecare piață."""
import json
from pathlib import Path


def seminte(cale=None) -> dict:
    return json.loads((Path(cale) if cale else Path(__file__).with_name("seminte.json")).read_text(encoding="utf-8"))
