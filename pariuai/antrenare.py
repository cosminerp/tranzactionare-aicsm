"""Când se antrenează calculatorul: „acum nu”, „cât e pagina închisă” sau „mereu” (Dirijor și Școala). Pentru tot ce învață aici: fabrica de creiere, straturile (noaptea și ziua), lecția de noapte a
creierului geometric și lucrările de antrenare din coadă. Hotărârea lui Cosmin stă la Dirijor; el scrie în comenzi.json, la cel mult 30 de secunde, dacă acum e voie, iar ceilalți citesc numai de acolo (`pornita`).

Pagina e deschisă cât cere date: ascunsă sau închisă, nu mai cere nimic. Abia după trei minute de tăcere se socotește închisă: deschisă, cere ceva cel puțin o dată pe minut,
iar o reîncărcare sau o clipă pe altă fereastră nu înseamnă că omul a plecat. Imediat după o pornire se socotește deschisă, ca aplicația să-și umple întâi barele. Tranzacțiile, prognozele și examenele pe viu merg mereu. Din 1.01.2027."""
from __future__ import annotations

import json
import time
from pathlib import Path

LINISTE_S = 180
CAND = ("nu", "inchisa", "mereu")
_vazuta = [time.time()]                                      # ultima citire făcută de pagină; la pornire, ora pornirii


def pagina_citeste(t=None):
    """Chemată la fiecare cerere a paginii."""
    _vazuta[0] = time.time() if t is None else t


def pagina_deschisa(t=None) -> bool:
    return 0 <= (time.time() if t is None else t) - _vazuta[0] < LINISTE_S


def e_voie(pornit, cand, t=None) -> bool:
    """Hotărârea omului și pagina, la un loc."""
    return bool(pornit) and (cand == "mereu" or not pagina_deschisa(t))


def pornita(date) -> bool:
    """Adevărat dacă acum e voie. Un fișier de comenzi lipsă sau stricat înseamnă da, ca înainte."""
    try:
        c = json.loads((Path(date) / "dirijor" / "comenzi.json").read_text(encoding="utf-8"))
        return c["creiere"]["pornit"] is not False
    except (OSError, ValueError, KeyError, TypeError):
        return True
