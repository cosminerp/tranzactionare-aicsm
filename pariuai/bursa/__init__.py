"""Contul „Bursa”, pe hârtie: 10.000 USD pe tot ce se ține la o bursă obișnuită: indici din 45 de țări, sectoare, aur, argint, petrol, gaz, cereale, obligațiuni, valute. Cerut de Cosmin la 1.01.2027: „să se antreneze și pe companii și pe
future-uri și pe absolut orice, și pe comodități, pe tot”. Nu e pe Kraken fiindcă acolo un LONG pe companii și fonduri costă circa 15% pe an numai ca să fie ținut, iar asta mănâncă tot câștigul; la o bursă obișnuită costă puțin.

  fonduri.py   ce ține și cum se numește
  yahoo.py     prețurile zilnice, publice și gratuite; numai citire
  calcul.py    ce se vede în fiecare seară, ce spun rețelele și trendul, cât s-ar ține; aceleași funcții ca în studiu
  cont.py      contul: o zi odată, cu costuri, dobândă și împrumut
  invata.py    cum învață o rețea: direct banii rămași după costuri, din 1993 până ieri
  echipa.py    echipa de rețele: cel mult patru noi pe zi, fiecare în locul celei mai vechi
  lucru.py     seara de lucru, lecția și starea pentru ecran

E un exercițiu, nu o regulă promovată: la examenul pe 2023–2026 a picat (0,23 față de 0,5 cerut), iar rețeaua singură, 0,36, își dă examenul din nou pe zile care încă n-au venit. Totul, cu regulile scrise dinainte:
cercetare/orchestrator/tot/PROTOCOL.md. Niciun ordin nu pleacă nicăieri.

Fișierul acesta e numai paznicul din motor: în zilele de bursă, la 22:15 UTC, pornește un proces scurt (circa două minute), iar dacă prețurile nu sunt gata încearcă din nou. Cât e voie antrenarea pe calculator (`antrenare.pornita`),
pornește și lecțiile, câte una, cu prioritate mică; când nu mai e voie, lecția începută se oprește pe loc. Steagul `BURSA` lipsă sau care începe cu „0” oprește tot."""
from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

STEAG, ORA_UTC, DUPA_PORNIRE_S, REIA_S, RABDARE_S, LECTIE_S = "BURSA", 22 * 3600 + 900, 240, 1800, 1500, 3600
GATA, LIPSA = 0, 3


def prag(t: float) -> float:
    """Ultima seară de bursă încheiată până la clipa t: 22:15 UTC, de luni până vineri."""
    p = (t - ORA_UTC) // 86400 * 86400 + ORA_UTC
    while int(p // 86400 + 3) % 7 > 4:                       # 1.01.1970 a fost joi
        p -= 86400
    return p


def urmatoarea(t: float) -> float:
    p = prag(t) + 86400
    while prag(p) != p:
        p += 86400
    return p


def facuta(dosar) -> float:
    try:
        return (Path(dosar) / "stare.json").stat().st_mtime
    except OSError:
        return 0.0


def porneste(radacina, dosar, lectie=False):
    from ..straturi import porneste_copil
    return porneste_copil(radacina, dosar, [sys.executable, "-X", "utf8", "-m", "pariuai.bursa", "--dosar", str(dosar), "--parinte", str(os.getpid()), *(["--lectie"] if lectie else [])])


def supravegheaza(radacina, dosar, oprire: threading.Event, noteaza=lambda m: None, porneste=porneste, pas_s=10.0, acum=time.time, dupa_pornire=DUPA_PORNIRE_S):
    """Un singur proces odată: seara are întâietate, lecția așteaptă după ea."""
    from ..antrenare import pornita
    from ..straturi import opreste_copil
    from ..straturi.crestere import se_instaleaza
    from . import echipa
    dosar, p, lectie, din, dupa, dupa_l = Path(dosar), None, False, 0.0, acum() + dupa_pornire, acum() + dupa_pornire
    try:
        while not oprire.is_set():
            t = acum()
            if p is not None and lectie and p.poll() is None and (not pornita(dosar.parent) or facuta(dosar) < prag(t) and t >= dupa or se_instaleaza(dosar.parent, t)):
                opreste_copil(p, 2)                          # calculatorul e din nou al omului (sau vine seara): rețeaua începută se face altă dată
                p, dupa_l = None, t + 60
            if p is not None and (p.poll() is not None or t - din > (LECTIE_S if lectie else RABDARE_S)):
                cod = p.returncode if p.poll() is not None else opreste_copil(p, 10)
                if lectie:
                    dupa_l = t + (30 if cod == GATA else REIA_S)
                    if cod not in (GATA, LIPSA):
                        noteaza(f"contul Bursa: lecția s-a oprit cu codul {cod}; reîncerc peste {REIA_S // 60} minute")
                elif cod != GATA:
                    dupa = t + REIA_S
                    if cod != LIPSA:
                        noteaza(f"contul Bursa: socoteala s-a oprit cu codul {cod}; reîncerc peste {REIA_S // 60} minute")
                p = None
            if p is None and t >= dupa and facuta(dosar) < prag(t) and not se_instaleaza(dosar.parent, t):
                try:
                    p, lectie, din, dupa = porneste(radacina, dosar), False, t, t + 60
                except Exception as e:  # noqa: BLE001 — motorul nu are voie să sufere
                    dupa = t + REIA_S
                    noteaza(f"contul Bursa nu a pornit ({type(e).__name__}: {str(e)[:120]}); reîncerc peste {REIA_S // 60} minute")
            elif p is None and t >= dupa_l and (dosar / "istoric.npz").is_file() and pornita(dosar.parent) and echipa.azi(dosar, t) < echipa.PE_ZI and not se_instaleaza(dosar.parent, t):
                try:
                    p, lectie, din = porneste(radacina, dosar, True), True, t
                except Exception as e:  # noqa: BLE001
                    dupa_l = t + REIA_S
                    noteaza(f"contul Bursa: lecția nu a pornit ({type(e).__name__}: {str(e)[:120]}); reîncerc peste {REIA_S // 60} minute")
            oprire.wait(pas_s)
    finally:
        opreste_copil(p, 10)


def ruleaza(engine, data_dir):
    from ..config import ROOT

    def noteaza(m):
        try:
            engine.store.log(m, "warn")
        except Exception:  # noqa: BLE001
            pass
    supravegheaza(ROOT, Path(data_dir) / "bursa", engine._stop, noteaza)
