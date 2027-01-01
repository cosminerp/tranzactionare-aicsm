"""Școala: carnetul de note al agenților încercați și examenele care urmează, pentru ecranul cu același nume. Numai citire, nicio socoteală despre piață.

Notele vin cu aplicația (`scoala_carnet.json`). Ce apare în `date/scoala/carnet.json`, scris la fel, se adaugă la ele sau le înlocuiește (aceeași zi, același nume): o notă nouă ajunge pe ecran fără instalare.
Datele fixe ale examenelor vin din aceleași fișiere; cele ale elevului și ale lui Claude se socotesc din stările lor."""
from __future__ import annotations

import math
import time
from datetime import date as Data, timedelta
from pathlib import Path

from .antrenare import pornita
from .dirijor.unelte import cate, citeste_json
from .oracol.unelte import fus_ro

VERDICTE = ("promovat", "jumatate", "picat", "neterminat")
DE_ACASA = Path(__file__).with_name("scoala_carnet.json")
NOTE_MAX, TEXT_MAX = 60, 420


def _zi(x) -> str | None:
    try:
        return Data.fromisoformat(str(x)).isoformat()
    except ValueError:
        return None


def _bune(L, cere, toate) -> list:
    """Rândurile întregi, cu textele ținute în frâu; unul stricat se sare, nu strică pagina."""
    o = []
    for x in L if isinstance(L, list) else []:
        if isinstance(x, dict) and _zi(x.get("data")) and all(isinstance(x.get(k), str) and x[k].strip() for k in cere):
            o.append({"data": _zi(x["data"]), **{k: str(x.get(k) or "").strip()[:TEXT_MAX] for k in toate}})
    return o


def _fisierele(date) -> list:
    return [d if isinstance(d, dict) else {} for d in (citeste_json(DE_ACASA), citeste_json(Path(date) / "scoala" / "carnet.json"))]


def carnetul(date) -> list:
    """Notele, cea mai nouă întâi; în aceeași zi rămâne ordinea din fișier."""
    R = {}
    for d in _fisierele(date):
        for x in _bune(d.get("carnet"), ("agent", "nota", "verdict"), ("agent", "pe", "nota", "verdict", "spune")):
            if x["verdict"] in VERDICTE:
                R[(x["data"], x["agent"])] = x
    return sorted(R.values(), key=lambda x: x["data"], reverse=True)[:NOTE_MAX]


def _pe_hartie(cine, h, cer_n, cer_zile, azi) -> dict | None:
    """Cine lucrează pe hârtie: ziua în care, la ritmul de acum, are și zilele, și tranzacțiile cerute. Fără nicio tranzacție nu se știe ritmul, deci nu se spune nimic."""
    n, zile = h.get("n"), h.get("zile")
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0 for x in (n, zile)):
        return None
    lipsa = math.ceil(max(0, cer_zile - zile, (cer_n - n) * zile / n))
    if lipsa > 120:
        return None
    ce = f"Se împlinesc {cate(int(cer_zile), 'o zi', 'zile')} de lucru pe hârtie; are deja {cate(int(n), 'o tranzacție', 'tranzacții')}." if n >= cer_n else f"La ritmul de acum, atunci strânge {cate(int(cer_n), 'o tranzacție', 'tranzacții')} pe hârtie; are {cate(int(n), 'una', 'până azi').replace(' de până azi', '').replace(' până azi', '')}."
    return {"data": (azi + timedelta(days=lipsa)).isoformat(), "cine": cine, "ce": ce + " Primește bani numai dacă e pe plus și mai bun decât la sorți."}


def urmeaza(date, acum=None) -> list:
    """Examenele de azi înainte, în ordinea datei."""
    acum = time.time() if acum is None else acum
    azi = Data(1970, 1, 1) + timedelta(days=int((acum + fus_ro(acum)) // 86400))
    R = {}
    for d in _fisierele(date):
        for x in _bune(d.get("urmeaza"), ("cine", "ce"), ("cine", "ce")):
            R[(x["data"], x["cine"])] = x
    e = (citeste_json(Path(date) / "dirijor" / "stare.json") or {}).get("elev")
    if isinstance(e, dict) and e.get("treapta") == 3 and isinstance(e.get("hartie"), dict):
        x = _pe_hartie("Elevul lui Claude", e["hartie"], 40, 7, azi)
        R.update({(x["data"], x["cine"]): x} if x else {})
    for j in (citeste_json(Path(date) / "curajos" / "stare.json") or {}).get("jucatori") or []:
        h = j.get("hartie") if isinstance(j, dict) and j.get("id") == "claude" else None
        if isinstance(h, dict):
            x = _pe_hartie("Claude", h, h.get("trebuie") or 40, h.get("zile_trebuie") or 7, azi)
            R.update({(x["data"], x["cine"]): x} if x else {})
    return sorted((x for x in R.values() if x["data"] >= azi.isoformat()), key=lambda x: (x["data"], x["cine"]))[:12]


def stare(date, acum=None) -> dict:
    return {"versiune": 1, "antrenare": pornita(date), "carnet": carnetul(date), "urmeaza": urmeaza(date, acum)}
