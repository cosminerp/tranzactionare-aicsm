"""Atribuția P4 a laboratorului într-un proces separat. Calculul reface tot istoricul la fiecare bară (minute întregi, crește zilnic) și
rula în firul buclei motorului. Copilul numai citește baza, într-o singură tranzacție; părintele scrie rândul, ca înainte.
Același cod (`validare_atributie._calcul`), aceleași semințe, aceleași biblioteci: rezultatul e identic bit cu bit pentru aceeași bază."""
from __future__ import annotations

import os
import pickle
import sqlite3
import subprocess
import sys
from pathlib import Path

LIMITA_S = 1500


def calculeaza(cale, acum: int, seminte: int, anterioara=None, limita_s: float = LIMITA_S):
    """→ (rezultat, cheie) ca `_calcul`; (None, None) când starea bazei e cea din `anterioara` (nimic de recalculat)."""
    r = subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "pariuai.atributie_separata"], input=pickle.dumps((str(cale), int(acum), int(seminte), anterioara)),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(Path(__file__).resolve().parents[1]), timeout=limita_s,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
    if r.returncode:
        raise RuntimeError("atribuția separată a eșuat: " + (r.stderr.decode("utf-8", "replace").strip().splitlines() or ["fără mesaj"])[-1][:200])
    return pickle.loads(r.stdout)


def _copil(cale, acum, seminte, anterioara):
    from . import validare_atributie as A
    c = sqlite3.connect(cale, timeout=30, isolation_level=None)
    try:
        c.execute("PRAGMA query_only = 1"); c.execute("BEGIN")
        if anterioara is not None:
            A._CACHE.update(cheie=anterioara, rez=None)      # aceeași stare a bazei: `_calcul` întoarce imediat (None, None)
        return A._calcul(c, acum, seminte, cale)
    finally:
        c.close()


if __name__ == "__main__":
    _iesire, sys.stdout = sys.stdout.buffer, sys.stderr      # numai rezultatul pe ieșire
    _iesire.write(pickle.dumps(_copil(*pickle.loads(sys.stdin.buffer.read()))))
    _iesire.flush()
