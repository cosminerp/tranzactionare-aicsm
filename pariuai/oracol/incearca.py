"""Încearcă un cititor singur, în afara aplicației, pe rețeaua adevărată; nu scrie nimic în baza colectorului. Pentru cine scrie unul nou:

    python -m pariuai.oracol.incearca cititorul_meu.py            un fișier de oriunde (forma: CONTRACT.md)
    python -m pariuai.oracol.incearca hyperliquid --de 3          unul din `cititori/`, de trei ori la rând, la ritmul lui (cel mult 60 s între citiri)

Spune ce evenimente și ce cifre au ieșit, cât a durat fiecare gazdă și ce nu e în regulă la formă."""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path

from .cititori import FELURI, Asteapta, din_modul, incarca
from .net import Net


def din_fisier(cale) -> list:
    """Cititorii dintr-un fișier din afara pachetului, ca și cum ar sta în `cititori/` (importurile relative merg)."""
    nume = f"{__package__}.cititori._incercat_{Path(cale).stem}"
    sp = importlib.util.spec_from_file_location(nume, cale)
    m = importlib.util.module_from_spec(sp)
    sys.modules[nume] = m
    sp.loader.exec_module(m)
    return din_modul(m)


def tura(c, net, repede=False) -> tuple[list, list]:
    """O tură întreagă, cu toate feliile ei."""
    E, C, c.continua = [], [], 0
    while c.continua is not None:
        time.sleep(0 if repede else min(c.continua, 15))
        c.continua = None
        e, x = c.citeste(net, time.time())
        E, C = E + [q for q in e or () if q], C + list(x or ())
    return E, C


def cusururi(c, E, C) -> list:
    """Ce nu e în regulă la forma unui cititor și a ce a întors."""
    R = [f"„{k}” lipsește" for k, v in (("id", c.id), ("nume", c.nume)) if v == "?"]
    if not 5 <= c.ritm_s <= 86400:
        R.append(f"ritm_s = {c.ritm_s}: între 5 secunde și o zi")
    for e in E:
        if e["fel"] not in FELURI:
            R.append(f"fel necunoscut: „{e['fel']}” (se adaugă în FELURI, ca să se poată spune în propoziții)")
        if any(p.startswith("PF_") or p != p.upper() for p in e["piete"]):
            R.append(f"piețele se scriu ca „BTC”, „FET”: {e['piete'][:5]}")
        if e["t_produs"] and not 1.5e9 < e["t_produs"] < time.time() + 60:
            R.append(f"t_produs nu e în secunde sau e în viitor: {e['t_produs']}")
        try:
            json.dumps(e["date"], allow_nan=False)
        except ValueError as x:
            R.append(f"date: {x}")
    for x in C:
        if len(x) != 4:
            R.append(f"o cifră are patru părți (serie, piață, t_produs sau None, valoare): {x!r}")
        elif x[0] not in c.serii:
            R.append(f"seria „{x[0]}” lipsește din `serii` (s-ar păstra la 5 minute)")
        elif x[2] and not 1.5e9 < x[2] < time.time() + 60:
            R.append(f"t_produs nu e în secunde sau e în viitor: {x!r}")
    return list(dict.fromkeys(R))


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("ce", help="un fișier .py sau id-ul unui cititor")
    ap.add_argument("--de", type=int, default=1, help="de câte ori se citește")
    ap.add_argument("--date", type=Path, help="dosarul `date` al aplicației, dacă îi trebuie")
    ap.add_argument("--proba", help="numai pentru teste: http://127.0.0.1:port")
    a = ap.parse_args(argv)
    opriti = []
    toti, rele = incarca(opriti=opriti)
    L = din_fisier(a.ce) if a.ce.endswith(".py") else [c for c in toti if c.id == a.ce]
    if not L:
        print("nu îl găsesc; există:", ", ".join(c.id for c in toti), rele or "", *(f"\noprit: {c.id}: {c.oprit}" for c in opriti))
        return 2
    comun, gresit = {}, 0
    inainte = [c for i in ("kraken_tickere", "binance_finantare") for c in toti if c.id == i]      # aduc ce le trebuie altora: contractele Kraken, simbolurile Binance
    net = Net({g: p for c in [*L, *inainte] for g, p in c.gazde.items()}, proba=a.proba)
    for c in L:
        c.comun, c.date = comun, a.date
        print(f"\n== {c.nume} ({c.id}), la {c.ritm_s} s, gazde: {', '.join(c.gazde) or 'fără rețea'}")
        for k in range(a.de):
            if k:
                time.sleep(0 if a.proba else min(60, c.ritm_s))
            t = time.perf_counter()
            try:
                try:
                    E, C = tura(c, net, bool(a.proba))
                except Asteapta:
                    for b in inainte:
                        b.comun = comun
                        b.citeste(net, time.time())
                    E, C = tura(c, net, bool(a.proba))
            except Exception as e:  # noqa: BLE001
                print(f"  eroare: {type(e).__name__}: {e}")
                gresit = 1
                continue
            print(f"  {1000 * (time.perf_counter() - t):.0f} ms: {len(E)} evenimente, {len(C)} cifre; pe ecran: {c.text!r}")
            for e in E[:12]:
                print(f"    [{e['fel']}, tărie {e['tarie']}, sens {e['sens']}] {e['titlu']}")
            for x in C[:8]:
                print("    ", x)
            for x in cusururi(c, E, C):
                print("  DE ÎNDREPTAT:", x)
                gresit = 1
    print("\ngazde:", json.dumps(net.fise(), ensure_ascii=False))
    return gresit


if __name__ == "__main__":
    raise SystemExit(main())
