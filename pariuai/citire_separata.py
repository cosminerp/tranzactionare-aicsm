"""Citirile grele ale paginii „Decizii și dovezi”, într-un proces separat. În aplicația pornită, un calcul de o secundă aștepta la rând după
motor și trecea de un minut (măsurat 23.12, 20:05). Procesul copil numai citește bazele; părintele primește JSON și îl ține scurt timp."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

TTL = {"lista": 30.0, "relatii": 60.0, "prognoze": 600.0}
LIMITA_S = 60
_cache: dict = {}
_lacate: dict = {}
_paza = threading.Lock()


def _executa(f, a):
    if f == "prognoze":
        from . import prognoze_pozitii
        return prognoze_pozitii.calculeaza(*a)
    from .company import fise_decizii
    return {"lista": fise_decizii.lista, "relatii": fise_decizii.relatii}[f](*a)


def _porneste(f, a) -> dict:
    r = subprocess.run([sys.executable, "-X", "utf8", "-m", "pariuai.citire_separata"], input=json.dumps([f, a]).encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       cwd=str(Path(__file__).resolve().parents[1]), timeout=LIMITA_S, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
    if r.returncode:
        raise RuntimeError("citirea separată a eșuat: " + (r.stderr.decode("utf-8", "replace").strip().splitlines() or ["fără mesaj"])[-1][:200])
    return json.loads(r.stdout)


def cere(f: str, *a) -> dict:
    """Rezultatul recent sau unul nou; cererile identice care vin deodată așteaptă același calcul."""
    a = [str(x) if isinstance(x, Path) else x for x in a]
    k = json.dumps([f, a])
    v = _cache.get(k)
    if v and time.time() - v[0] < TTL[f]:
        return v[1]
    with _paza:
        lacat = _lacate.setdefault(k, threading.Lock())
    with lacat:
        v = _cache.get(k)
        if v and time.time() - v[0] < TTL[f]:
            return v[1]
        r = _porneste(f, a)
        with _paza:
            if len(_cache) >= 60:
                for x in sorted(_cache, key=lambda x: _cache[x][0])[:30]:
                    _cache.pop(x, None); _lacate.pop(x, None)
            _cache[k] = (time.time(), r)
        return r


if __name__ == "__main__":
    _f, _a = json.loads(sys.stdin.buffer.read())
    sys.stdout.buffer.write(json.dumps(_executa(_f, _a), ensure_ascii=False).encode("utf-8"))
