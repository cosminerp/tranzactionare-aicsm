"""Orarul lucrărilor periodice (25.12.2026). Lista e fixă, scrisă aici; executantul (`lucrari.py`) întreabă o dată pe minut ce e de pus în coadă.

Fiecare lucrare ajunge în coadă O SINGURĂ DATĂ pe perioadă:
- numele ei cuprinde ziua scadenței (laborator_2027-01-02), iar ce s-a pus rămâne în date/orar_lucrari.json. O repornire nu o repetă; nici pierderea
  fișierului, fiindcă aceeași lucrare se caută și în dosarele executantului (coadă, în lucru, gata, respinse);
- dacă aplicația era oprită la ora ei, se pune la prima ocazie de după. Dacă a stat oprită mai multe perioade, numai ultima;
- pleacă numai dacă încape întreagă între două decizii P+V, numai când executantul are un loc liber și niciodată două din orar deodată;
- dacă scriptul nu e încă pe calculator, nu se pune nimic; motivul se vede la `asteapta`, în același fișier, și se încearcă mai departe.
O lucrare care a mers prost nu se reia singură: se vede în dosarul `gata` al executantului, cu ieșirea ei."""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .. import config
from . import lucrari

VERSIUNE = "orar-1"
FISIER = "orar_lucrari.json"
TZ = ZoneInfo("Europe/Bucharest")
PV_CICLU, PV_DE_LA, PV_PANA_LA = 18000, 900, 17000      # decizia P+V e la fiecare 5 ore UTC (secunda 0); între 900 și 17.000 calculatorul e liber
PASTREAZA = 24                                          # câte puneri se țin minte pentru fiecare lucrare

# zi_luna (1–28) sau zi_saptamana (0 = luni … 6 = duminică), după ora României; de_la = prima scadență
ORAR = (
    {"nume": "laborator", "zi_luna": 2, "ora": (5, 30), "de_la": "2027-01-02",
     "lucrare": {"script": "lent/laborator/laborator_lunar.py", "python": "sistem", "args": [], "resursa": "laborator", "timeout_min": 120,
                 "descriere": "Laboratorul permanent: reia metodele înghețate pe toate piețele (numai citire publică, prioritate mică)"}},
    {"nume": "inventar", "zi_saptamana": 6, "ora": (5, 30), "de_la": "2026-12-27",
     "lucrare": {"script": "lent/inventar_date.py", "python": "sistem", "args": [], "resursa": "inventar", "timeout_min": 30,
                 "descriere": "Inventarul bazelor de date (numai citire)"}},
)


def scadenta(x: dict, acum: float) -> tuple:
    """(ziua, clipa) ultimei scadențe trecute."""
    zi = datetime.fromtimestamp(acum, TZ).date()
    for k in range(70):
        d = zi - timedelta(days=k)
        if d.day == x["zi_luna"] if "zi_luna" in x else d.weekday() == x["zi_saptamana"]:
            t = datetime(d.year, d.month, d.day, *x["ora"], tzinfo=TZ).timestamp()
            if t <= acum:
                return d.isoformat(), t
    raise ValueError(f"{x['nume']}: nicio scadență în ultimele 70 de zile")


def _piedica(rad: Path, x: dict, acum: float) -> str | None:
    """De ce nu se poate pune acum."""
    if not (rad / "modele" / x["lucrare"]["script"]).is_file():
        return f"scriptul nu e pe calculator: {x['lucrare']['script']}"
    faza = acum % PV_CICLU
    if faza < PV_DE_LA or faza + 60 * x["lucrare"]["timeout_min"] > PV_PANA_LA:
        return "nu încape înaintea următoarei decizii P+V"
    ocupate = [f.stem for d in ("in_lucru", "coada") for f in lucrari._d(rad, d).glob("*.json")]
    din_orar = [n for n in ocupate if n.startswith(tuple(y["nume"] + "_" for y in ORAR))]
    if din_orar:
        return f"rulează sau așteaptă altă lucrare din orar: {din_orar[0]}"
    return "executantul nu are loc liber" if len(ocupate) >= lucrari.MAX_PARALEL else None


def pas(rad: Path | None = None, date: Path | None = None, acum: float | None = None) -> list:
    """Pune în coadă ce e scadent. Întoarce numele lucrărilor puse acum (cel mult una)."""
    rad, acum = rad or lucrari.radacina(), time.time() if acum is None else acum
    f = Path(date or config.DATA_DIR) / FISIER
    vechi = lucrari._citeste(f)
    puse = {x["nume"]: list((vechi.get("puse") or {}).get(x["nume"]) or []) for x in ORAR}
    asteapta, noi = {}, []
    for x in ORAR:
        zi, t = scadenta(x, acum)
        if zi < x["de_la"] or any(p.get("scadenta") == zi for p in puse[x["nume"]]):
            continue
        id_ = f"{x['nume']}_{zi}"
        gasita = next((d for d in ("coada", "in_lucru", "gata", "respinse") if (lucrari._d(rad, d) / f"{id_}.json").exists()), None)
        if gasita is None:
            motiv = _piedica(rad, x, acum)
            if motiv:
                asteapta[x["nume"]] = {"scadenta": zi, "motiv": motiv}
                continue
            lucrari._scrie(lucrari._d(rad, "coada") / f"{id_}.json", {"id": id_, **x["lucrare"]})      # întâi coada: o cădere aici nu pierde perioada
            noi.append(id_)
        puse[x["nume"]].append({"scadenta": zi, "id": id_, "pusa_la": datetime.fromtimestamp(acum, TZ).isoformat(timespec="seconds"),
                                "dupa_min": round((acum - t) / 60), **({"gasita_in": gasita} if gasita else {})})
    nou = {"versiune": VERSIUNE, "puse": {k: v[-PASTREAZA:] for k, v in puse.items()}, "asteapta": asteapta}
    if nou != vechi:
        f.parent.mkdir(parents=True, exist_ok=True)
        lucrari._scrie(f, nou)
    return noi


if __name__ == "__main__":                              # ultimele scadențe, pentru o verificare de mână: python -m pariuai.company.orar
    print(json.dumps({x["nume"]: scadenta(x, time.time()) for x in ORAR}, ensure_ascii=False))
