"""Lecții retrospective din contractele Kraken. Nu deschide poziții.

La închiderea t cunoaștem variația ultimei ore. Lăsăm o oră întreagă,
apoi măsurăm sensul variației dintre t+1h și t+2h. Nu presupunem că
prețurile de închidere s-ar fi putut obține. Scorurile sunt pe istoric
reconstituit, care poate include corecții ulterioare ale bursei.
"""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from zipfile import BadZipFile

import numpy as np

from pariuai.atelier.panou import INCEPUT, Panou

ORA = 3600
SAPTAMANA = 7 * 24 * ORA
GRUPE = ("sub −1%", "−1% până sub 0%", "neschimbat", "peste 0% până la 1%", "peste 1%")


def _intrari(date, pana_s):
    """Doar intrările Curajos din aceeași oră. Absența nu dovedește o respingere."""
    cale = date / "curajos" / "curajos.db"
    if not cale.is_file():
        return None
    # SQLite poate crea fișiere laterale și la deschiderea read-only a unei
    # baze WAL închise. Dacă jurnalul există, citim numai cu ambele fișiere.
    wal = Path(str(cale) + "-wal")
    if wal.exists() and not Path(str(cale) + "-shm").exists():
        return None
    uri = cale.resolve().as_uri() + "?mode=ro"
    if not wal.exists():
        uri += "&immutable=1"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=.2)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            randuri = db.execute(
                "SELECT t,piata,sens FROM tranzactii WHERE cont='curajos' "
                "AND ce='deschide' AND t>=? AND t<=?",
                ((pana_s - SAPTAMANA) * 1000, pana_s * 1000))
            intrari = {}
            for ms, piata, sens in randuri:
                ora = int(ms) // (ORA * 1000) * ORA
                if sens in (-1, 1):
                    intrari.setdefault((piata, ora), set()).add(sens)
            return intrari
    except (OSError, sqlite3.Error, TypeError, ValueError):
        return None


def _probabilitati(trecut):
    # Martorul folosește toate piețele fără să știe variația ultimei ore.
    total = trecut.sum(axis=1, keepdims=True)
    martor = (total + 1.) / (total.sum(axis=2, keepdims=True) + 3.)
    # În grupele mici, 20 de observații echivalente cu martorul.
    model = (trecut + 20 * martor) / (trecut.sum(axis=2, keepdims=True) + 20)
    return model, martor


def _invata(n):
    # n[t, grupa, sens] reunește TOATE piețele de la t. Nu lăsăm rezultatul
    # unei piețe să intre în predicția alteia la aceeași oră. Inclusiv
    # rezultatele încheiate exact la t vor fi folosite abia la ora următoare.
    trecut = np.zeros_like(n)
    np.cumsum(n[:-3], axis=0, out=trecut[3:])
    model, martor = _probabilitati(trecut)
    probe = n * (trecut.sum(axis=(1, 2), keepdims=True) > 0)
    nr = int(probe.sum())

    def brier(p):
        if not nr:
            return None
        eroare = 1 - 2 * p + np.square(p).sum(axis=2, keepdims=True)
        return round(float((probe * eroare).sum() / nr), 8)

    # Modelul pentru următoarea oră poate învăța din toate etichetele mature.
    total = n.sum(axis=0, keepdims=True)
    final, _ = _probabilitati(total)
    grupe = [dict(ultima_ora=nume, n=int(total[0, i].sum()),
                  p_jos=round(float(p[0]), 6), p_plat=round(float(p[1]), 6),
                  p_sus=round(float(p[2]), 6))
             for i, (nume, p) in enumerate(zip(GRUPE, final[0]))]
    return dict(model=grupe, probe=nr, brier=brier(model), brier_martor=brier(martor))


def _numara(panou, pana_s, intrari):
    limita = max(0, min(panou.ora_max, pana_s // ORA - INCEPUT))
    n = np.zeros((limita + 1, len(GRUPE), 3), dtype=np.int32)
    piete = disponibile = excluse = ultima = 0
    exemple = []
    for m, piata in enumerate(panou.S):
        # Nu filtrăm după lista de azi a piețelor încă active. Eliminăm numai
        # seriile artificiale care țin locul unor contracte.
        inceput = int(panou.t0[m])
        if panou.activ[m] or inceput >= limita:
            continue
        c = panou.c[m][:limita - inceput].astype(np.float64)
        v = panou.v[m][:len(c)]
        disponibile += 1
        # La împachetare prețul unei ore lipsă se poate copia din trecut.
        bune = np.isfinite(c) & (c > 0) & np.isfinite(v) & (v > 0)
        i = np.flatnonzero(bune[:-3] & bune[1:-2] & bune[2:-1] & bune[3:])
        excluse += max(0, len(c) - 3) - len(i)
        if not len(i):
            continue
        piete += 1
        t = inceput + i + 2
        ultima = max(ultima, int(t[-1]) + 2)
        delta = c[i+1] - c[i]
        grupa = 2 + np.sign(delta).astype(int) * (1 + (np.abs(delta) > .01 * c[i]))
        viitor = c[i+3] - c[i+2]
        sens = np.sign(viitor).astype(int) + 1
        n[t, grupa, sens] += 1  # t este unic în cadrul pieței
        # Selecția de mai jos privește exclusiv exemplele din raport.
        secunde = (INCEPUT + t) * ORA
        for j in np.flatnonzero((secunde >= pana_s - SAPTAMANA) & (sens != 1)):
            ora = int(secunde[j])
            if intrari is None:
                urma = "registru indisponibil"
            else:
                directii = intrari.get((piata, ora), set())
                if (int(sens[j]) - 1) in directii:
                    continue
                urma = "intrare în sens opus" if directii else "fără intrare consemnată"
            pct = float(viitor[j] / c[i[j]+2] * 100)
            exemple.append(dict(piata=piata, t=ora, pct=round(pct, 6), urma=urma))
    exemple.sort(key=lambda e: (-abs(e["pct"]), -e["t"], e["piata"]))
    return n, dict(cazuri=int(n.sum()), piete=piete, piete_total=disponibile,
                   ferestre_excluse=excluse, exemple=exemple[:6],
                   pana_la=(INCEPUT + ultima) * ORA if ultima else None)


def analiza(date: Path, pana_s: int) -> dict:
    """Citește arhiva locală, fără descărcări și fără a modifica registrul."""
    date, pana_s = Path(date), int(pana_s)
    gol = dict(stare="asteapta", sursa=None, cazuri=0, piete=0, piete_total=0,
               ferestre_excluse=0, pana_la=None, model=[], probe=0, brier=None,
               brier_martor=None, exemple=[], provizoriu=True,
               text="Lipsește arhiva orară Kraken din Geometrie sau Atelier.")
    intrari = _intrari(date, pana_s)
    ales = None
    for nume in ("geometrie", "atelier"):
        dosar = date / nume / "panou"
        if not any(dosar.glob("baza_*.npz")):
            continue
        try:
            n, rez = _numara(Panou(dosar), pana_s, intrari)
        except (OSError, ValueError, BadZipFile, EOFError, IndexError, KeyError, TypeError):
            gol.update(stare="indisponibil", text="Arhiva Kraken nu a putut fi citită.")
            continue
        rez["sursa"] = f"Kraken · {nume}/panou"
        if ales is None or (rez["pana_la"] or 0) > (ales[1]["pana_la"] or 0):
            ales = n, rez
        if rez["pana_la"] == pana_s // ORA * ORA:
            break
    if ales is None:
        return gol
    n, rez = ales
    if not rez["cazuri"]:
        return dict(gol, **rez, stare="asteapta",
                    text="Nu sunt încă patru ore încheiate consecutive cu preț și volum valide.")
    text = ("Istoric provizoriu, fără execuții sau profit estimat. Variații brute între "
            "orele t+1 și t+2. Exemplele acoperă ultimele 7 zile. ")
    if intrari is None:
        text += "Registrul Curajos este indisponibil. Nu știm dacă s-a intrat."
    else:
        text += ("Comparăm doar intrările Curajos din prima oră după t. "
                 "Absența unei intrări nu dovedește că ocazia a fost respinsă.")
    if rez["pana_la"] < pana_s // ORA * ORA:
        text += " Ultimele ore lipsesc din arhivă."
    return dict(rez, **_invata(n), stare="gata", provizoriu=True, text=text)
