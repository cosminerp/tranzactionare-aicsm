"""Contul curajos: 10.000 USD virtuali care au voie să riște și să piardă, ca să învățăm din ei. Mai mulți „jucători” (plasa mare, direcția, vânătorul) lucrează pe același cont, pe datele
publice Kraken Futures și Binance, cu umpleri simulate cinstit. Nicio cheie, niciun ordin adevărat, niciun demo.

Fișierul acesta e numai paznicul din motor: ține în viață un proces separat (`python -m pariuai.curajos`). Pornește numai dacă există fișierul `CONT_CURAJOS` în rădăcina aplicației și
primul lui rând nu începe cu „0”; dacă procesul moare, îl repornește cu pauză crescătoare; dacă steagul dispare sau devine „0”, îl oprește; când aplicația se închide (chiar brusc),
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


def supravegheaza(radacina, dosar, oprire: threading.Event, noteaza=lambda m: None, porneste=porneste_copil, pauze=PAUZE_S, pas_s=2.0, acum=time.monotonic):
    """Bucla firului din motor. `porneste` se poate înlocui în teste."""
    p, t0, caderi, dupa = None, 0.0, 0, 0.0
    try:
        while not oprire.is_set():
            vrea = activ(radacina)
            if p is not None and p.poll() is not None:
                cod = p.returncode
                caderi = 0 if acum() - t0 >= STABIL_S else caderi
                pauza = pauze[min(caderi, len(pauze) - 1)]
                caderi, dupa, p = caderi + 1, acum() + pauza, None
                noteaza(f"contul curajos: procesul s-a oprit (cod {cod}); repornesc peste {pauza} s")
            if p is not None and not vrea:
                opreste_copil(p)
                p, caderi, dupa = None, 0, 0.0
                noteaza("contul curajos: oprit din steagul " + STEAG)
            if p is None and vrea and acum() >= dupa:
                try:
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
            engine.store.log(m, "warn" if "nu a pornit" in m or "s-a oprit" in m else "info")
        except Exception:  # noqa: BLE001
            pass
    supravegheaza(ROOT, Path(data_dir) / "curajos", engine._stop, noteaza)
