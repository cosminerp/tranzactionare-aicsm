"""Precizia vocilor pe context (R8) într-un proces separat. Se calculează la fiecare bară, ÎNAINTEA deciziei, din ultimele zile de predicții
(~590.000 de rânduri pe 24.12.2026) și rula în firul motorului: cât calcula, se bătea pe GIL cu celelalte ~35 de fire. Copilul numai citește baza;
același cod (`brain.precizie_context`), aceleași date, deci același tabel, bit cu bit. Dacă nu merge, motorul îl calculează singur, ca înainte."""
from __future__ import annotations

import os
import pickle
import sqlite3
import subprocess
import sys
from pathlib import Path

LIMITA_S = 120


class _Citire:
    """Partea din `Store` de care are nevoie calculul, pe o singură tranzacție de citire."""
    def __init__(self, con):
        self.con = con

    def query(self, sql, params=()):
        return self.con.execute(sql, params).fetchall()

    def df(self, sql, params=()):
        import pandas as pd
        return pd.read_sql_query(sql, self.con, params=params)


def calculeaza(cale, t_ms: int, clase: dict, orizont: int, limita_s: float = LIMITA_S) -> dict:
    r = subprocess.run([sys.executable, "-B", "-X", "utf8", "-m", "pariuai.context_separat"], input=pickle.dumps((str(cale), int(t_ms), dict(clase or {}), int(orizont))),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(Path(__file__).resolve().parents[1]), timeout=limita_s,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
    if r.returncode:
        raise RuntimeError("contextul separat a eșuat: " + (r.stderr.decode("utf-8", "replace").strip().splitlines() or ["fără mesaj"])[-1][:200])
    return pickle.loads(r.stdout)


def _copil(cale, t_ms, clase, orizont) -> dict:
    from .brain import precizie_context
    c = sqlite3.connect(Path(cale).resolve().as_uri() + "?mode=ro", uri=True, timeout=30, isolation_level=None)
    try:
        c.execute("BEGIN")
        return precizie_context(_Citire(c), t_ms, clase, orizont)
    finally:
        c.close()


if __name__ == "__main__":
    _iesire, sys.stdout = sys.stdout.buffer, sys.stderr      # numai rezultatul pe ieșire
    _iesire.write(pickle.dumps(_copil(*pickle.loads(sys.stdin.buffer.read()))))
    _iesire.flush()
