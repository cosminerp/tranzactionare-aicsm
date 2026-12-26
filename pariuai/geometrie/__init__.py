"""Creierul geometric: după fiecare oră caută 48 de forme pe toate piețele Kraken Futures, pe trei ceasuri (o oră, 4 ore, o zi), le notează cu o rețea care a învățat din jumătate de milion de forme trecute, urmărește ce
iese din fiecare, iar noaptea învață din nou și dă examen pe zile nevăzute. Simulare: nu atinge niciun cont. Numai după trei examene trecute la câte 30 de zile unul de altul, cu formele alese pe viu pe plus, părerile lui ajung, ca probă mică, la Oracolul contului curajos.

  forme.py     cum arată fiecare formă (fără privit în viitor)
  invata.py    cifrele unui caz, ce a adus după costuri, rețeaua
  lucru.py     o oră de lucru și învățarea de noapte; scrie `date/geometrie/stare.json`

Fișierul acesta e numai paznicul din motor (biblioteca standard): cu steagul `GEOMETRIE` în rădăcină (primul cuvânt „0” = oprit) pornește, o dată pe oră, procesul separat `python -m pariuai.geometrie`. Tace în
ferestrele P+V și cât se testează o versiune nouă; folosește regulile și uneltele Atelierului, al cărui istoric orar îl citește."""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

STEAG = "GEOMETRIE"
ORA_S, INTARZIERE_S, LIMITA_S = 3600, 75, 10_800               # barele unei ore apar la bursă la câteva secunde după ce se încheie
PAUZE_S = (60, 300, 900, 3600)


def de_facut(d: Path, t: float) -> bool:
    """S-a încheiat o oră pe care nu a privit-o."""
    from ..atelier import are_istoric, registru
    if not are_istoric(d.parent / "atelier") or t % ORA_S < INTARZIERE_S:
        return False
    s = registru.citeste_json(d / "stare.json", {}) or {}
    return int(t // ORA_S) > int(s.get("ora_facuta") or 0)


def comanda(dosar) -> list:
    return [sys.executable, "-X", "utf8", "-m", "pariuai.geometrie", "--dosar", str(dosar), "--parinte", str(os.getpid())]


def supravegheaza(radacina, dosar, oprire: threading.Event, noteaza=lambda m: None, porneste=None, pas_s=5.0, acum=time.time):
    from ..atelier import activ, fereastra, opreste_copil, porneste_copil, teste_in_curs
    porneste = porneste or (lambda: porneste_copil(radacina, dosar, comanda(dosar)))
    p, t0, caderi, dupa, dosar = None, 0.0, 0, acum() + 90, Path(dosar)
    try:
        while not oprire.is_set():
            vrea = activ(radacina, STEAG)
            if p is not None and p.poll() is not None:
                caderi = 0 if p.returncode == 0 else caderi + 1
                if caderi:
                    dupa = acum() + PAUZE_S[min(caderi - 1, len(PAUZE_S) - 1)]
                    noteaza(f"creierul geometric s-a oprit (cod {p.returncode}); reîncerc")
                p = None
            teste = teste_in_curs(dosar.parent, acum())
            if p is not None and (not vrea or teste or acum() - t0 > LIMITA_S):
                opreste_copil(p, 40)
                p = None
            if p is None and vrea and not teste and acum() >= dupa and not fereastra(acum(), 60) and de_facut(dosar, acum()):
                try:
                    p, t0 = porneste(), acum()
                except Exception as e:  # noqa: BLE001 — motorul nu are voie să sufere
                    caderi += 1
                    dupa = acum() + PAUZE_S[min(caderi - 1, len(PAUZE_S) - 1)]
                    noteaza(f"creierul geometric nu a pornit ({type(e).__name__}: {str(e)[:120]})")
            oprire.wait(pas_s)
    finally:
        opreste_copil(p)


def ruleaza(engine, data_dir):
    """Chemată de motor într-un fir propriu, numai cu steagul GEOMETRIE."""
    from ..config import ROOT

    def noteaza(m):
        try:
            engine.store.log(m, "warn")
        except Exception:  # noqa: BLE001
            pass
    supravegheaza(ROOT, Path(data_dir) / "geometrie", engine._stop, noteaza)
