"""Contul curajos: 10.000 USD virtuali care au voie să riște și să piardă, ca să învățăm din ei. Mai mulți „jucători” (plasa mare, direcția) lucrează pe același cont, pe datele
publice Kraken Futures și Binance, cu umpleri simulate cinstit. Nicio cheie, niciun ordin adevărat, niciun demo.

Fișierul acesta e numai paznicul din motor: ține în viață un proces separat (`python -m pariuai.curajos`). Pornește numai dacă există fișierul `CONT_CURAJOS` în rădăcina aplicației și
primul lui rând nu începe cu „0”; dacă procesul moare, îl repornește cu pauză crescătoare; dacă trăiește, dar nu mai dă semn, o spune în jurnalul aplicației, iar după cinci minute îl
repornește, însă numai de două ori la rând: apoi îl lasă în pace și scrie de ce (o pornire foarte înceată ar fi omorâtă la nesfârșit); dacă steagul dispare sau devine „0”, îl oprește; când aplicația se
închide (chiar brusc), conducta de intrare a procesului se închide odată cu ea și el se oprește singur, ordonat. Numai biblioteca standard: importul nu costă nimic motorul."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

STEAG = "CONT_CURAJOS"
PAUZE_S = (5, 15, 60, 300, 900)
STABIL_S = 600                     # dacă a mers atât, numărătoarea repornirilor începe de la capăt
REPORNIRI_TACERE = 2               # de câte ori la rând se repornește un proces care tace
TACERE = (45, 150)                 # după câte priviri fără semn nou (una la 2 s) se avertizează, respectiv se repornește; se numără privirile, nu ceasul: după somnul calculatorului procesul are timp să-și revină


def activ(radacina, steag=STEAG) -> bool:
    """Steagul există și primul lui rând nu începe cu „0” („0”, „0 oprit până luni”)."""
    try:
        r = (Path(radacina) / steag).read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return False
    return (r[0].split() if r else [])[:1] != ["0"]


def comanda(dosar, date=None) -> list:
    return [sys.executable, "-X", "utf8", "-m", "pariuai.curajos", "--dosar", str(dosar), "--date", str(date or Path(dosar).parent), "--parinte", str(os.getpid())]


def porneste_copil(radacina, dosar, cmd=None):
    """Procesul copil: prioritate normală, fără fereastră, cu conducta de intrare ținută de noi (închiderea ei = oprire). Prioritatea se cere pe față: un copil al unui proces cu prioritate mică o moștenește, iar
    Windows poate lăsa un proces sub normal fără procesor până la vreo 4 secunde cât altele îl țin ocupat. Pe 26.12.2026, cu testele pornite alături, contul a avut 17 pauze de câte 4–7 secunde."""
    Path(dosar).mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    steaguri = 0
    if os.name == "nt":
        steaguri = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | getattr(subprocess, "NORMAL_PRIORITY_CLASS", 0x00000020)
    jurnal = Path(dosar) / "proces.log"
    try:
        if jurnal.stat().st_size > 2_000_000:
            jurnal.replace(jurnal.with_suffix(".vechi.log"))
    except OSError:
        pass
    with jurnal.open("ab") as f:
        return subprocess.Popen(cmd or comanda(dosar), cwd=str(radacina), env=env, stdin=subprocess.PIPE, stdout=f, stderr=subprocess.STDOUT, creationflags=steaguri)


def opreste_copil(p, rabdare_s=20):
    """Întâi ordonat (închidem conducta), apoi cu forța dacă nu răspunde."""
    if p is None or p.poll() is not None:
        return None if p is None else p.returncode
    try:
        p.stdin.close()
    except OSError:
        pass
    try:
        return p.wait(rabdare_s)
    except subprocess.TimeoutExpired:
        p.kill()
        return p.wait(10)


def _semn(dosar) -> tuple:
    """Ultimul semn de viață al procesului, (ora fișierului, ce scrie în el): `garda.py` îl scrie la fiecare pas al pornirii („pornire: …”) și apoi, din buclă, la 5 secunde."""
    f = Path(dosar) / "proces.viu"
    try:
        return f.stat().st_mtime_ns, f.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None, ""


def supravegheaza(radacina, dosar, oprire: threading.Event, noteaza=lambda m: None, porneste=porneste_copil, pauze=PAUZE_S, pas_s=2.0, acum=time.monotonic, tacere=TACERE):
    """Bucla firului din motor. `porneste` se poate înlocui în teste."""
    p, t0, caderi, dupa = None, 0.0, 0, 0.0
    ora, tace, viu, taceri = None, 0, False, 0               # ora ultimului semn, câte priviri au trecut de atunci, a dat vreun semn de când l-am pornit?, de câte ori la rând l-am repornit fiindcă tăcea
    try:
        while not oprire.is_set():
            vrea = activ(radacina)
            if p is not None and p.poll() is not None:
                cod = p.returncode
                caderi = 0 if acum() - t0 >= STABIL_S else caderi
                pauza = pauze[min(caderi, len(pauze) - 1)]
                caderi, dupa, p = caderi + 1, acum() + pauza, None
                noteaza(f"contul curajos: procesul s-a oprit (cod {cod}); repornesc peste {pauza} s")
            if p is not None and vrea:
                nou, text = _semn(dosar)
                viu = viu or nou != ora
                ora, tace, pas = nou, 0 if nou != ora else tace + 1, text.startswith("pornire: ")
                if taceri and not tace and not pas and acum() - t0 >= STABIL_S:
                    taceri = 0                               # bucla merge de zece minute: dacă mai tace vreodată, se numără de la capăt
                if tace in tacere:
                    ce = f"contul curajos: procesul {'a pornit, dar nu merge încă' if not viu or pas else 'nu mai dă semn'} de {tace * pas_s:.0f} s{f' (ultimul pas al pornirii: {text[9:]})' if viu and pas else ''}"
                    if tace < tacere[1]:
                        noteaza(f"{ce}; unde a rămas scrie în curajos/proces.log")
                    elif taceri < REPORNIRI_TACERE:
                        taceri += 1
                        noteaza(f"{ce}; îl opresc și îl pornesc din nou")
                        opreste_copil(p)
                    else:
                        noteaza(f"{ce}, deși l-am repornit de {taceri} ori la rând; îl las în pace, poate doar merge foarte încet. Unde a rămas scrie în curajos/proces.log")
            if p is not None and not vrea:
                opreste_copil(p)
                p, caderi, dupa, taceri = None, 0, 0.0, 0
                noteaza("contul curajos: oprit din steagul " + STEAG)
            if p is None and vrea and acum() >= dupa:
                try:
                    ora, tace, viu = _semn(dosar)[0], 0, False
                    p, t0 = porneste(radacina, dosar), acum()
                except Exception as e:  # noqa: BLE001 — motorul nu are voie să sufere
                    pauza = pauze[min(caderi, len(pauze) - 1)]
                    caderi, dupa = caderi + 1, acum() + pauza
                    noteaza(f"contul curajos: procesul nu a pornit ({type(e).__name__}: {str(e)[:120]}); reîncerc peste {pauza} s")
            oprire.wait(pas_s)
    finally:
        opreste_copil(p)


def ruleaza(engine, data_dir):
    """Chemată de motor într-un fir propriu, numai cu steagul CONT_CURAJOS."""
    from ..config import ROOT

    def noteaza(m):
        try:
            engine.store.log(m, "warn" if any(x in m for x in ("nu a pornit", "s-a oprit", "nu merge", "dă semn", "dat semn")) else "info")
        except Exception:  # noqa: BLE001
            pass
    supravegheaza(ROOT, Path(data_dir) / "curajos", engine._stop, noteaza)
