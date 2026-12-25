"""Fabrica de creiere: rețele neuronale mici care învață, minut cu minut, unde merită să stea ordinele „plasei adânci”, și care dau naștere la altele. Numai bani virtuali, numai numpy.

    intrari.py   ce vede un creier (aceleași funcții pentru istoric și pentru viu)
    hrana.py     din ce învață: câștigul fiecărei lățimi, minut cu minut, în fișiere orare
    retea.py     rețelele: calcul, antrenare, moștenirea greutăților, păstrare
    examen.py    cât ar fi adus un creier în zile pe care nu le-a văzut, față de Bătrânul
    fabrica.py   nașteri, examen, dosarul viu, campionul, pensionări, comenzile Dirijorului

Fișierul acesta e numai paznicul din motor: ține în viață un proces separat (`python -m pariuai.creiere`), cu prioritate mică. Pornește numai dacă există fișierul `CREIERE` în rădăcina
aplicației și primul lui rând nu începe cu „0”; dacă procesul moare, îl repornește cu pauză crescătoare; dacă steagul dispare sau devine „0”, îl oprește; când aplicația se închide (chiar
brusc), conducta de intrare a procesului se închide odată cu ea și el se oprește singur, ordonat. Numai biblioteca standard: importul nu costă nimic motorul."""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

from ..plasa import PAUZE_S, STABIL_S, opreste_copil
from ..plasa import porneste_copil as _porneste

STEAG = "CREIERE"


def activ(radacina, steag=STEAG) -> bool:
    """Steagul există și primul lui rând nu începe cu „0” („0”, „0 oprit până luni”)."""
    try:
        r = (Path(radacina) / steag).read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return False
    return (r[0].split() if r else [])[:1] != ["0"]


def comanda(dosar, date=None) -> list:
    return [sys.executable, "-X", "utf8", "-m", "pariuai.creiere", "--dosar", str(dosar), "--date", str(date or Path(dosar).parent), "--parinte", str(os.getpid())]


def porneste_copil(radacina, dosar, cmd=None):
    return _porneste(radacina, dosar, cmd or comanda(dosar))


def supravegheaza(radacina, dosar, oprire: threading.Event, noteaza=lambda m: None, porneste=porneste_copil, pauze=PAUZE_S, pas_s=2.0, acum=time.monotonic, rabdare_s=40):
    """Bucla firului din motor. `porneste` se poate înlocui în teste. La oprire așteptăm mai mult decât la celelalte: o naștere în curs nu se poate întrerupe la jumătate de pas."""
    p, t0, caderi, dupa = None, 0.0, 0, 0.0
    try:
        while not oprire.is_set():
            vrea = activ(radacina)
            if p is not None and p.poll() is not None:
                cod = p.returncode
                caderi = 0 if acum() - t0 >= STABIL_S else caderi
                pauza = pauze[min(caderi, len(pauze) - 1)]
                caderi, dupa, p = caderi + 1, acum() + pauza, None
                noteaza(f"creierele: procesul s-a oprit (cod {cod}); repornesc peste {pauza} s")
            if p is not None and not vrea:
                opreste_copil(p, rabdare_s)
                p, caderi, dupa = None, 0, 0.0
                noteaza("creierele: oprite din steagul " + STEAG)
            if p is None and vrea and acum() >= dupa:
                try:
                    p, t0 = porneste(radacina, dosar), acum()
                except Exception as e:  # noqa: BLE001 — motorul nu are voie să sufere
                    pauza = pauze[min(caderi, len(pauze) - 1)]
                    caderi, dupa = caderi + 1, acum() + pauza
                    noteaza(f"creierele: procesul nu a pornit ({type(e).__name__}: {str(e)[:120]}); reîncerc peste {pauza} s")
            oprire.wait(pas_s)
    finally:
        opreste_copil(p, 10)


def ruleaza(engine, data_dir):
    """Chemată de motor într-un fir propriu, numai cu steagul CREIERE."""
    from ..config import ROOT

    def noteaza(m):
        try:
            engine.store.log(m, "warn" if "nu a pornit" in m or "s-a oprit" in m else "info")
        except Exception:  # noqa: BLE001
            pass
    supravegheaza(ROOT, Path(data_dir) / "creiere", engine._stop, noteaza)
