"""Creșterea: în fiecare noapte, singure, creierele învață din ce au (și din zilele noi strânse pe viu), își nasc copii, iar copilul care își bate părintele pe zile pe care nu le-a văzut niciunul îi ia locul,
pe viu, fără repornire. Cine pierde rămâne în arborele familiei, cu motivul. Un copil care pe viu spune prostii pleacă singur, iar părintele se întoarce.

  arhiva.py    scrisă de procesul viu: ce a văzut fiecare simț, din sfert în sfert de oră, și barele fiecărei zile încheiate. Nicio descărcare
  familia.py   cine e campionul fiecărui creier, câți copii s-au încercat de când există linia lui, ce s-a schimbat la fiecare, arborele
  dirijor.py   planul nopții și lucrătorii; tot ce e gata e scris, deci după orice oprire se reia de unde a rămas
  lucru.py     ce face un lucrător: datele, un copil care învață, judecata, punerea pe viu
  paza.py      în procesul viu: părintele se întoarce singur dacă modelul nou o ia razna

Fișierul acesta e numai paznicul din motor, cu biblioteca standard: noaptea (ora României) pornește procesul separat `python -m pariuai.straturi.crestere`, îl oprește dimineața, când se testează o instalare
sau când se închide aplicația. Merge odată cu straturile (steagul `STRATURI`); steagul lui, `STRATURI_NOAPTEA`, îl oprește dacă primul cuvânt din el e „0”."""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

STEAG = "STRATURI_NOAPTEA"
DE_LA, PANA_LA = (1, 10), (6, 30)                            # ora României
PROCESE = 6
DUPA_PORNIRE_S = 300                                         # aplicația abia pornită își umple întâi barele
PAUZE_S = (60, 300, 900, 3600)
GATA, OCUPAT, ALT_COD, NEGATA, OPRITA = 0, 3, 4, 5, 6        # cum iese procesul: noaptea s-a făcut toată; alt proces ține dosarul; s-a schimbat codul; s-a făcut ziuă și restul se reia; oprit pe drum


def activa(radacina) -> bool:
    """Pornită odată cu straturile, dacă steagul ei nu spune „0”."""
    from .. import activ
    return activ(radacina) and (not (Path(radacina) / STEAG).is_file() or activ(radacina, STEAG))


def noaptea(t) -> int | None:
    """Clipa (secunde epoch) la care se termină noaptea în care cade t; None ziua."""
    from ...oracol.unelte import fus_ro
    s = int(t + fus_ro(t)) % 86400
    a, b = (h * 3600 + m * 60 for h, m in (DE_LA, PANA_LA))
    return int(t) - s + b if a <= s < b else None


def se_instaleaza(date, t=None) -> bool:
    """Supraveghetorul rulează chiar acum testele unei versiuni noi."""
    from ...atelier import teste_in_curs
    try:
        return teste_in_curs(date, t)
    except Exception:  # noqa: BLE001 — un fișier pe jumătate scris nu e o instalare
        return False


def comanda(radacina, dosar, pana_la, procese=PROCESE) -> list:
    return [sys.executable, "-X", "utf8", "-m", "pariuai.straturi.crestere", "--dosar", str(dosar), "--radacina", str(radacina), "--parinte", str(os.getpid()), "--pana-la", str(int(pana_la)), "--procese", str(procese)]


def porneste(radacina, dosar, pana_la):
    from .. import porneste_copil
    return porneste_copil(radacina, Path(dosar) / "noapte", comanda(radacina, dosar, pana_la))


def supravegheaza(radacina, dosar, oprire: threading.Event, noteaza=lambda m: None, porneste=porneste, pas_s=5.0, acum=time.time, dupa_pornire=DUPA_PORNIRE_S, pauze=PAUZE_S):
    """Bucla firului din motor. O noapte făcută până la capăt nu se mai pornește; una întreruptă (instalare, repornire, cădere) se reia, cât mai e noapte."""
    from .. import opreste_copil
    p, caderi, dupa, facuta, dosar = None, 0, acum() + dupa_pornire, None, Path(dosar)
    try:
        while not oprire.is_set():
            t = acum()
            capat = noaptea(t)
            if p is not None and p.poll() is not None:
                cod, p = p.returncode, None
                if cod in (GATA, NEGATA):
                    facuta, caderi = capat, 0
                else:
                    pauza = pauze[min(caderi, len(pauze) - 1)]
                    caderi, dupa = caderi + 1, t + pauza
                    noteaza(f"noaptea straturilor s-a oprit (cod {cod}); o reiau peste {pauza // 60} minute" if cod not in (OCUPAT, ALT_COD) else f"noaptea straturilor așteaptă {pauza // 60} minute: " + ("alt proces ține dosarul ei" if cod == OCUPAT else "s-a schimbat codul"))
            voie = capat is not None and activa(radacina) and not se_instaleaza(dosar.parent, t)
            if p is not None and not voie:
                opreste_copil(p, 40)                         # tot ce e gata e scris; ce era pe jumătate se face din nou
                p = None
            if capat is None:
                facuta, caderi = None, 0
            if p is None and voie and t >= dupa and facuta is None and capat - t > 600:
                try:
                    p = porneste(radacina, dosar, capat)
                except Exception as e:  # noqa: BLE001 — motorul nu are voie să sufere
                    pauza = pauze[min(caderi, len(pauze) - 1)]
                    caderi, dupa = caderi + 1, t + pauza
                    noteaza(f"noaptea straturilor nu a pornit ({type(e).__name__}: {str(e)[:120]}); reîncerc peste {pauza // 60} minute")
            oprire.wait(pas_s)
    finally:
        opreste_copil(p, 40)


def ruleaza(engine, data_dir):
    """Chemată odată cu straturile (`straturi.ruleaza`), într-un fir propriu."""
    from ...config import ROOT

    def noteaza(m):
        try:
            engine.store.log(m, "warn")
        except Exception:  # noqa: BLE001
            pass
    supravegheaza(ROOT, Path(data_dir) / "straturi", engine._stop, noteaza)
