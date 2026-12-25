"""Contul curajos: 10.000 USD virtuali care au voie să riște și să piardă, ca să învățăm din ei. Mai mulți „jucători” (plasa mare, direcția) lucrează pe același cont, pe datele
publice Kraken Futures și Binance, cu umpleri simulate cinstit. Nicio cheie, niciun ordin adevărat, niciun demo.

Fișierul acesta e numai paznicul din motor: ține în viață un proces separat (`python -m pariuai.curajos`). Pornește numai dacă există fișierul `CONT_CURAJOS` în rădăcina aplicației și
primul lui rând nu începe cu „0”; dacă procesul moare, îl repornește cu pauză crescătoare; dacă trăiește, dar nu mai dă semn, o spune în jurnalul aplicației, iar după cinci minute îl
repornește; dacă steagul dispare sau devine „0”, îl oprește; când aplicația se închide (chiar brusc),
conducta de intrare a procesului se închide odată cu ea și el se oprește singur, ordonat. Numai biblioteca standard: importul nu costă nimic motorul."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

STEAG = "CONT_CURAJOS"
PAUZE_S = (5, 15, 60, 300, 900)
STABIL_S = 600                     # dacă a mers atât, numărătoarea reporniilor începe de la capăt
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
    """Procesul copil: prioritate sub normal, fără fereastră, cu conducta de intrare ținută de noi (închiderea ei = oprire)."""
    Path(dosar).mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    steaguri = 0
    if os.name == "nt":
        steaguri = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0x00004000)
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


def _semn(dosar):
    """Ultimul semn de viață al procesului (`garda.py` îl scrie la 5 secunde)."""
    try:
        return (Path(dosar) / "proces.viu").stat().st_mtime_ns
    except OSError:
        return None


def supravegheaza(radacina, dosar, oprire: threading.Event, noteaza=lambda m: None, porneste=porneste_copil, pauze=PAUZE_S, pas_s=2.0, acum=time.monotonic, tacere=TACERE):
    """Bucla firului din motor. `porneste` se poate înlocui în teste."""
    p, t0, caderi, dupa, semn, tace, a_mers = None, 0.0, 0, 0.0, None, 0, False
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
                nou = _semn(dosar)
                a_mers = a_mers or nou != semn
                semn, tace = nou, 0 if nou != semn else tace + 1
                if tace == tacere[0]:
                    noteaza(f"contul curajos: procesul {'nu mai dă semn' if a_mers else 'a pornit, dar nu merge încă'} de {tace * pas_s:.0f} s; unde a rămas scrie în curajos/proces.log")
                elif tace >= tacere[1]:
                    noteaza(f"contul curajos: procesul nu a mai dat semn {tace * pas_s:.0f} s; îl opresc")
                    opreste_copil(p)
                    tace = 0
            if p is not None and not vrea:
                opreste_copil(p)
                p, caderi, dupa = None, 0, 0.0
                noteaza("contul curajos: oprit din steagul " + STEAG)
            if p is None and vrea and acum() >= dupa:
                try:
                    semn, tace, a_mers = _semn(dosar), 0, False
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
