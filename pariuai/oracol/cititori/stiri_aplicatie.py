"""Știrile pe care aplicația le are deja, din baza ei (`memorie.db`, tabela `news`), numai citire: niciun drum în plus pe internet. Se citesc numai rândurile noi, după numărul lor.
La prima pornire vin și știrile din ultima zi, cu ora la care le-a primit aplicația."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from ..unelte import curata, moneda, nr
from . import Citit, ev

CAMPURI = "rowid, id, ts, title, source, url, symbols, sentiment, category, importance, received_ts"
VECHI_S = 120                                                # primită mai demult de atât: rămâne ora primirii de atunci, ca nimeni să nu o creadă nouă
CATEGORII = {"hack": "atac", "reglementare": "reguli", "etf_institutional": "fonduri", "macro": "economie", "rezultate": "rezultate", "listare": "listare", "parteneriat": "parteneriat", "lansare": "lansare",
             "mentenanta": "întreținere", "marja": "marjă"}


class Cititor(Citit):
    id, nume, fel = "stiri", "Știrile aplicației", "știri"
    ritm_s, usor = 15, True

    def citeste(self, net, acum):
        f = Path(self.date or ".") / "memorie.db"
        if not f.is_file():
            raise FileNotFoundError("baza aplicației nu există încă")
        with closing(sqlite3.connect(f.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)) as c:
            maxim = c.execute("SELECT MAX(rowid) FROM news").fetchone()[0] or 0
            u = self.tine.get("rand")
            if u is None or maxim < u:                       # prima pornire, sau baza a fost refăcută și numerele au luat-o de la capăt
                u = self._inceput(c, maxim, max((acum - 86400) * 1000, self.tine.get("primita", 0)))
            R = c.execute(f"SELECT {CAMPURI} FROM news WHERE rowid > ? ORDER BY rowid LIMIT 400", (u,)).fetchall()
        E = []
        for nr_, nid, ts, titlu, sursa, url, simb, ton, cat, imp, primita in R:
            u = nr_
            if not titlu:
                continue
            primita = primita or ts
            self.tine["primita"] = max(self.tine.get("primita", 0), primita or 0)
            piete = [moneda(s.split("/")[0]) for s in (simb or "").split(",") if s and s != "MACRO"]
            veche = primita and acum - primita / 1000 > VECHI_S
            E.append(ev("știre", f"{', '.join(piete[:4]) or 'Economie'}: „{curata(titlu, 200)}” ({curata(sursa, 40)})", piete, ton, 5 * (nr(imp) or 0), ts / 1000 if ts else None, nid,
                        primita / 1000 if veche else None, categorie=CATEGORII.get(cat, "altele"), adresa=url or None, id_stire=nid, publicatia=curata(sursa, 80)))
        self.tine["rand"] = max(u, maxim) if len(R) < 400 else u
        if E:
            self.text = E[-1]["titlu"]
        return E, []

    @staticmethod
    def _inceput(c, maxim, de_la_ms):
        """Ultimul rând primit înainte de `de_la_ms`, căutat din urmă în bucăți: tabela n-are index după ora primirii."""
        u = maxim
        while u > 0:
            a = max(0, u - 2000)
            r = c.execute("SELECT MAX(rowid) FROM news WHERE rowid > ? AND rowid <= ? AND received_ts < ?", (a, u, de_la_ms)).fetchone()[0]
            if r is not None:
                return r
            u = a
        return 0
