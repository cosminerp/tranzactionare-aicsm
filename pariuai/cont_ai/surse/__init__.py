"""Registrul surselor. O sursă = o funcție pură `tinte(date, zi, carte) → răspuns`, pusă în MODULE; restul (nume, familie, parte de risc, stare, dovadă) stă în fise.py.
date: ce întoarce date.pregateste(); zi = ziua UTC în care se execută (numai bare închise, ultima = zi − 1); carte = {"ponderi": ponderile de acum ale cărții-umbră, "gol": cartea e goală}.
Răspuns: {"fel": "tinta", "ponderi": {PF_: pondere cu semn}, "pastrate": ponderile primite} · {"fel": "transa", "ponderi": …, "tine": zile} · {"fel": "pastreaza"}; opțional "motive": {PF_: text}.
O sursă fără modul (formatorul de piață) are numai locul ei: starea și câștigul vin din fișierul pe care îl scrie motorul ei."""
import importlib
import json
from pathlib import Path

MODULE = {"trend_btc_eth": "trend", "trend_saptamanal": "trend", "finantare": "finantare", "model": "model_a", "model2": "model2"}


def descriere(dosar_date=None) -> dict:
    """{id: fișa sursei}; starea și mărimea se pot schimba fără instalare, din date/cont_ai/surse.json: {"model": "in_cont", "model2": {"stare": "in_cont", "reducere": 0.5}} (reducere: jumătate din mărime, restul rămâne neinvestit). O valoare greșită nu schimbă nimic."""
    from ..cont import FEL
    from ..fise import FISE
    S = {x["id"]: {"reducere": 1.0, "reguli": "", **x} for x in FISE["surse"]}
    f = Path(dosar_date) / "surse.json" if dosar_date else None
    if f and f.exists():
        try:
            alt = json.loads(f.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            alt = {}
        for k, v in alt.items() if isinstance(alt, dict) else ():
            v = v if isinstance(v, dict) else {"stare": v}; q = v.get("reducere")
            if k in S and v.get("stare") in FEL and not (S[k].get("alaturi") and v["stare"] == "in_cont"):      # un exercițiu alăturat intră în cont numai printr-o versiune nouă, după verdict
                S[k] = {**S[k], "stare": v["stare"]}
            if k in S and isinstance(q, (int, float)) and not isinstance(q, bool) and 0 < q <= 1:
                S[k] = {**S[k], "reducere": float(q)}
    return S


def calculeaza(id_, date, zi, carte) -> dict:
    m = importlib.import_module("." + MODULE[id_], __package__)
    return m.SURSE[id_](date, zi, carte)
