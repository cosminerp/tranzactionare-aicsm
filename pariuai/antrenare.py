"""Butonul „Creierele se antrenează” (Dirijor și Școala), pentru tot ce se antrenează pe calculator: fabrica de creiere, straturile (noaptea și ziua), lecția de noapte a creierului geometric și lucrările de antrenare
din coadă. Pus pe „nu”, calculatorul și placa video rămân ale omului în cel mult un minut; tranzacțiile, prognozele și examenele pe viu merg mai departe. Din 1.01.2027."""
from __future__ import annotations

import json
from pathlib import Path


def pornita(date) -> bool:
    """Adevărat dacă butonul nu e pus pe „nu”. Un fișier de comenzi lipsă sau stricat înseamnă pornit, ca înainte."""
    try:
        c = json.loads((Path(date) / "dirijor" / "comenzi.json").read_text(encoding="utf-8"))
        return c["creiere"]["pornit"] is not False
    except (OSError, ValueError, KeyError, TypeError):
        return True
