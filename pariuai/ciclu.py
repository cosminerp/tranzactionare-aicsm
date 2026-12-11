"""Mandatul 11 §1: de ce s-a deschis sau nu fiecare piață, în fiecare ciclu de decizie (sesiunea principală, 11.12.2026).

Pentru fiecare simbol candidat al ciclului se păstrează PRIMA cauză terminală (unde s-a oprit) și, opțional, celelalte
filtre pe care le-ar fi picat, cu valorile de la acel moment. Fiecare simbol se numără o singură dată în cohorta lui.
Ieșirile anticipate ale întregului ciclu (robot oprit, stop atins, pauză) se înregistrează cu motivul, fără ca datele barei
anterioare să fie afișate drept curente. „0” înseamnă zero numărat; „necunoscut” (None) înseamnă că nu s-a putut măsura.

Tabele: `cicluri` (un rând pe ciclu) și `ciclu_cauze` (un rând pe simbol și ciclu). Se păstrează 14 zile."""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

CAUZE = ["date lipsă/vechi", "sub prag", "fără consens", "poziție existentă", "cost", "meta-model", "risc corelat", "buget",
         "marjă", "lot minim", "limită de poziții", "eroare de execuție", "deschis", "deschis (învățare)", "ciclu oprit",
         "neevaluat (după oprire)"]
SCHEMA = """
CREATE TABLE IF NOT EXISTS cicluri (ciclu_id TEXT PRIMARY KEY, ts_bara INTEGER, scris_la INTEGER, cale TEXT, analizate INTEGER,
  listate INTEGER, eligibile INTEGER, iesire_anticipata TEXT, rezumat TEXT);
CREATE TABLE IF NOT EXISTS ciclu_cauze (ciclu_id TEXT, symbol TEXT, ts_bara INTEGER, cauza TEXT, alte TEXT, valori TEXT,
  PRIMARY KEY (ciclu_id, symbol)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS ix_ciclu_cauze_c ON ciclu_cauze (ciclu_id, cauza);
CREATE INDEX IF NOT EXISTS ix_cicluri_ts ON cicluri (scris_la);
"""


def cauza_refuz(motiv: str) -> str:
    """Motivul din RiskGate.size / broker → cauza standard."""
    m = str(motiv or "").lower()
    if "corel" in m:
        return "risc corelat"
    if "număr maxim de poziții" in m:
        return "limită de poziții"
    if "bugetul de risc" in m:
        return "buget"
    if "marjă" in m or "marja" in m:
        return "marjă"
    if "cantitatea minimă" in m:
        return "lot minim"
    return "eroare de execuție"


def _num(x):
    try:
        v = float(x)
        return round(v, 4) if np.isfinite(v) else None
    except (TypeError, ValueError):
        return None


class Ciclu:
    def __init__(self, decided: pd.DataFrame, cale: str = "bara", listate: int | None = None, eligibile: int | None = None):
        self.t = int(time.time() * 1000)
        d = decided if decided is not None else pd.DataFrame()
        self.ts_bara = int(pd.to_numeric(d["ts"], errors="coerce").max()) if len(d) and "ts" in d else None
        self.cale = cale
        self.id = f"{self.ts_bara}:{self.t}:{cale}"
        self.listate, self.eligibile = listate, eligibile
        self.simboluri = list(d["symbol"]) if len(d) and "symbol" in d else []
        self.cauza: dict = {}
        self.alte: dict = {}
        self.val: dict = {}
        self.iesire = None
        cols = [c for c in ("ts", "semnal", "consens", "e_net_pb", "e_long_pb", "e_short_pb", "miscare_asteptata", "vol24") if c in d]
        for r in d[["symbol", *cols]].itertuples(index=False) if len(d) else []:
            self.val[r[0]] = {c: _num(v) for c, v in zip(cols, r[1:])}
        # date lipsă / vechi: rândul nu e al barei celei mai noi sau semnalul lipsește
        for s, v in self.val.items():
            if v.get("semnal") is None or (self.ts_bara is not None and v.get("ts") is not None and v["ts"] < self.ts_bara):
                self.marcheaza([s], "date lipsă/vechi")

    def marcheaza(self, simboluri, cauza: str, valori: dict | None = None):
        for s in simboluri:
            if s not in self.cauza:
                self.cauza[s] = cauza
            elif cauza != self.cauza[s]:
                self.alte.setdefault(s, [])
                if cauza not in self.alte[s]:
                    self.alte[s].append(cauza)
            if valori:
                self.val.setdefault(s, {}).update(valori)

    def eliminate(self, inainte, dupa, cauza: str, valori=None):
        """Simbolurile care erau în `inainte` și nu mai sunt în `dupa` au picat filtrul `cauza`."""
        rest = set(dupa)
        self.marcheaza([s for s in inainte if s not in rest], cauza, valori)

    def iesire_anticipata(self, motiv: str):
        self.iesire = motiv

    def deschis_invatare(self, sym: str):
        if sym in self.cauza and self.cauza[sym] != "deschis (învățare)":
            self.alte.setdefault(sym, []).append(self.cauza[sym])
        self.cauza[sym] = "deschis (învățare)"

    def finalizeaza(self):
        for s in self.simboluri:
            if s not in self.cauza:
                self.cauza[s] = "ciclu oprit" if self.iesire else "neevaluat (după oprire)"

    def rezumat(self) -> dict:
        n = {c: 0 for c in CAUZE}
        for c in self.cauza.values():
            n[c] = n.get(c, 0) + 1
        return {"pe_cauza": n, "total": len(self.cauza), "iesire_anticipata": self.iesire}

    def salveaza(self, store, extra: dict | None = None):
        self.finalizeaza()
        try:
            store.execute("CREATE TABLE IF NOT EXISTS cicluri (ciclu_id TEXT PRIMARY KEY, ts_bara INTEGER, scris_la INTEGER, cale TEXT, "
                          "analizate INTEGER, listate INTEGER, eligibile INTEGER, iesire_anticipata TEXT, rezumat TEXT)")
            store.execute("CREATE TABLE IF NOT EXISTS ciclu_cauze (ciclu_id TEXT, symbol TEXT, ts_bara INTEGER, cauza TEXT, alte TEXT, "
                          "valori TEXT, PRIMARY KEY (ciclu_id, symbol)) WITHOUT ROWID")
            store.execute("CREATE INDEX IF NOT EXISTS ix_ciclu_cauze_c ON ciclu_cauze (ciclu_id, cauza)")
            rz = self.rezumat()
            if extra:
                rz.update(extra)
            store.execute("INSERT OR REPLACE INTO cicluri VALUES (?,?,?,?,?,?,?,?,?)",
                          (self.id, self.ts_bara, self.t, self.cale, len(self.simboluri), self.listate, self.eligibile, self.iesire,
                           json.dumps(rz, ensure_ascii=False, default=str)))
            store.executemany("INSERT OR REPLACE INTO ciclu_cauze VALUES (?,?,?,?,?,?)",
                              [(self.id, s, self.ts_bara, c, json.dumps(self.alte.get(s, []), ensure_ascii=False),
                                json.dumps(self.val.get(s, {}), ensure_ascii=False, default=str)) for s, c in self.cauza.items()])
            if (self.t // 3_600_000) % 24 == 0:
                lim = self.t - 14 * 86_400_000
                store.execute("DELETE FROM ciclu_cauze WHERE ciclu_id IN (SELECT ciclu_id FROM cicluri WHERE scris_la < ?)", (lim,))
                store.execute("DELETE FROM cicluri WHERE scris_la < ?", (lim,))
        except Exception:                                        # noqa: BLE001 — contorul nu are voie să oprească tranzacționarea
            pass


# ------------------------------------------------------------------------------------------------ citirea (API)
def ultimul(con, cale: str | None = None) -> dict:
    q = "SELECT ciclu_id, ts_bara, scris_la, cale, analizate, listate, eligibile, iesire_anticipata, rezumat FROM cicluri "
    r = con.execute(q + ("WHERE cale = ? " if cale else "") + "ORDER BY scris_la DESC LIMIT 1", ((cale,) if cale else ())).fetchone()
    if not r:
        return {"exista": False}
    k = ("ciclu_id", "ts_bara", "scris_la", "cale", "analizate", "listate", "eligibile", "iesire_anticipata", "rezumat")
    d = dict(zip(k, r))
    d["rezumat"] = json.loads(d["rezumat"] or "{}")
    d["exista"] = True
    return d


def lista(con, ciclu_id: str, cauza: str | None = None, pagina: int = 0, pe_pagina: int = 50) -> dict:
    cond, par = "WHERE ciclu_id = ?", [ciclu_id]
    if cauza:
        cond += " AND cauza = ?"
        par.append(cauza)
    n = con.execute(f"SELECT COUNT(*) FROM ciclu_cauze {cond}", par).fetchone()[0]
    rows = con.execute(f"SELECT symbol, cauza, alte, valori FROM ciclu_cauze {cond} ORDER BY cauza, symbol LIMIT ? OFFSET ?",
                       [*par, int(pe_pagina), int(pagina) * int(pe_pagina)]).fetchall()
    return {"ciclu_id": ciclu_id, "cauza": cauza, "total": n, "pagina": pagina, "pe_pagina": pe_pagina,
            "randuri": [{"simbol": s, "cauza": c, "alte": json.loads(a or "[]"), "valori": json.loads(v or "{}")} for s, c, a, v in rows]}
