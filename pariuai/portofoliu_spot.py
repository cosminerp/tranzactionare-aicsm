"""[M27] Portofoliul SIMULAT pe piețele spot (Cosmin, 15.12.2026: „să acționăm și pe piețele astea … fără leverage … să intre în
alea 100 de decizii”). Aceeași logică de lucru ca M15, adaptată la spot:

- decizia, la fiecare oră fixă (ca barele M15), din prognoza observatorului spot pentru acel minut (orizont 60 min);
- numai LONG (pe spot fără marjă nu există vânzare în lipsă) și FĂRĂ levier: noționalul total spot e acoperit de numerar;
- intră numai dacă mișcarea mediană prognozată acoperă TOATE costurile spot: comisionul Kraken Pro (implicit nivelul 1,
  0,80 % taker pe latură, configurabil prin `spot_taxa_pb`), spreadul real și alunecarea; altfel refuz, cu motiv numărat;
- locurile: pozițiile M15 deschise + pozițiile spot ≤ 100 (completează portofoliul, nu îl dublează);
- riscul pe poziție = riscul de bază M15 (capital × buget % / 100 / 100 de locuri), stop la cuantila de 10 % a prognozei
  (cel puțin 30 pb), plafon de lichiditate 0,1 % din volumul pe 24 h;
- execuția virtuală: intrare la ASK-ul primei cotații după decizie + 2 s; ieșire la BID-ul primei cotații după 60 de minute
  sau la atingerea stopului; o cotație lipsă nu se inventează (intrare nefăcută / ieșire la prima cotație, marcată);
- registru propriu, separat de contul M15 (o greșeală aici nu poate strica contul perpetuelor), persistent la repornire.
Nicio comandă către broker: totul e simulare locală.
"""
from __future__ import annotations

import json
import math
import sqlite3
import threading
import time
from pathlib import Path

import numpy as np

VERSIUNE = "m27-spot-1"
TAXA_PB = 80.0                 # Kraken Pro nivelul 1, spot taker 0,80 % pe latură (verificat pe kraken.com/pro/fees, 15.12.2026)
ALUNECARE_PB = 3.0
STOP_MIN_PB = 30.0
LOCURI_TOTAL = 100
LICHIDITATE_FRACTIE = 0.001
NUMERAR_FRACTIE = 0.5          # fără levier: cel mult jumătate din capitalul simulat în poziții spot (restul rămâne marjă M15)
LATENTA_S = 2
ORIZONT_S = 3600
IESIRE_TOLERANTA_S = 300

SCHEMA = """
CREATE TABLE IF NOT EXISTS pozitii (id INTEGER PRIMARY KEY AUTOINCREMENT, simbol TEXT, decizie_ts INTEGER, e_long_pb REAL, q50_pb REAL,
  cost_pb REAL, risc_usd REAL, stop_pb REAL, stare TEXT, intrare_ts REAL, pret_intrare REAL, cantitate REAL, stop REAL,
  iesire_ts REAL, pret_iesire REAL, motiv_iesire TEXT, brut_usd REAL, taxe_usd REAL, net_usd REAL, versiune TEXT,
  UNIQUE (simbol, decizie_ts));
CREATE TABLE IF NOT EXISTS decizii (decizie_ts INTEGER PRIMARY KEY, piete INTEGER, alese INTEGER, refuzuri TEXT, locuri_libere INTEGER,
  capital REAL, versiune TEXT);
"""


class PortofoliuSpot:
    def __init__(self, dosar: Path, engine=None, taxa_pb: float | None = None):
        self.e = engine
        self.db = sqlite3.connect(str(Path(dosar) / "portofoliu_spot.db"), timeout=10, check_same_thread=False)
        self.db.executescript("PRAGMA journal_mode=WAL;" + SCHEMA)
        self.lacat = threading.RLock()
        self.taxa_pb = float(taxa_pb if taxa_pb is not None else (getattr(engine, "s", None) or {}).get("spot_taxa_pb", TAXA_PB))
        self.ult_decizie = int(self.db.execute("SELECT COALESCE(MAX(decizie_ts), 0) FROM decizii").fetchone()[0])

    # ---------------------------------------------------------------- contextul contului M15
    def _context(self):
        """(capital, pozițiile M15 deschise, buget %) — citite din motor; fără motor (teste): valori fixe."""
        e = self.e
        if e is None or getattr(e, "broker", None) is None:
            return 10_000.0, 0, 1.2
        try:
            eq = float(e.broker.equity(e.prices))
        except Exception:  # noqa: BLE001
            eq = float((e.s or {}).get("capital_simulare", 10_000))
        try:
            from .portofoliu_m15 import BUGET_PCT
            pct = float((e.s or {}).get("m15_buget_pct", BUGET_PCT))
        except Exception:  # noqa: BLE001
            pct = 1.2
        return eq, len(getattr(e.broker, "positions", {}) or {}), pct

    def deschise(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM pozitii WHERE stare IN ('decis', 'deschis')").fetchone()[0]

    # ---------------------------------------------------------------- decizia orară
    def decide(self, E: int, P: dict, sym: list, tickers: dict) -> dict:
        """P = prognoza observatorului spot pentru minutul E (out, calitate, …). Întoarce rezumatul deciziei."""
        from . import model_m26 as MM
        with self.lacat:
            if E <= self.ult_decizie:
                return {"stare": "deja decis"}
            eq, n_m15, pct = self._context()
            libere = max(0, LOCURI_TOTAL - n_m15 - self.deschise())
            risc_baza = eq * pct / 100.0 / LOCURI_TOTAL
            numerar = eq * NUMERAR_FRACTIE - float(self.db.execute(
                "SELECT COALESCE(SUM(cantitate * pret_intrare), 0) FROM pozitii WHERE stare = 'deschis'").fetchone()[0])
            out = np.asarray(P["out"], float)
            n = min(len(sym), out.shape[0])
            refuz, cand = {}, []

            def nu(m):
                refuz[m] = refuz.get(m, 0) + 1
            tinute = {r[0] for r in self.db.execute("SELECT simbol FROM pozitii WHERE stare IN ('decis', 'deschis')")}
            for i in range(n):
                s = sym[i]
                if s in tinute:
                    nu("poziție existentă"); continue
                if not P["calitate"][i]:
                    nu("calitatea datelor insuficientă"); continue
                t = tickers.get(s) or {}
                b, a = t.get("bid"), t.get("ask")
                if not (b and a and a >= b > 0):
                    nu("fără cotație bilaterală"); continue
                sp = (a - b) / ((a + b) / 2) * 1e4
                q50, q10 = float(out[i, MM.IE["q50"]]), float(out[i, MM.IE["q10"]])
                if not (math.isfinite(q50) and math.isfinite(q10)):
                    nu("prognoză incompletă"); continue
                cost = 2 * (self.taxa_pb + ALUNECARE_PB) + sp
                el = q50 - cost
                if q50 <= 0:
                    nu("prognoza nu e de creștere (pe spot nu există vânzare în lipsă)"); continue
                if el <= 0:
                    nu("creșterea prognozată nu acoperă costurile spot"); continue
                cand.append((el, s, q50, q10, cost, float(t.get("vol24") or 0) * ((a + b) / 2)))
            cand.sort(reverse=True)
            alese = 0
            for el, s, q50, q10, cost, vol_usd in cand:
                if alese >= libere:
                    nu("fără locuri libere în cele 100"); continue
                stop_pb = max(STOP_MIN_PB, -q10 if q10 < 0 else STOP_MIN_PB)
                unit_pb = stop_pb + cost
                notional = risc_baza / (unit_pb / 1e4)
                if vol_usd > 0:
                    notional = min(notional, LICHIDITATE_FRACTIE * vol_usd)
                if notional > numerar:
                    nu("numerar insuficient (fără levier)"); continue
                if notional < 10:
                    nu("sub noționalul minim"); continue
                self.db.execute("INSERT OR IGNORE INTO pozitii (simbol, decizie_ts, e_long_pb, q50_pb, cost_pb, risc_usd, stop_pb, stare, "
                                "cantitate, versiune) VALUES (?,?,?,?,?,?,?,?,?,?)",
                                (s, E, el, q50, cost, notional * unit_pb / 1e4, stop_pb, "decis", notional, VERSIUNE))
                numerar -= notional
                alese += 1
            self.db.execute("INSERT OR REPLACE INTO decizii VALUES (?,?,?,?,?,?,?)",
                            (E, n, alese, json.dumps(refuz, ensure_ascii=False), libere, eq, VERSIUNE))
            self.db.commit()
            self.ult_decizie = E
            return {"piete": n, "alese": alese, "refuzuri": refuz, "locuri_libere": libere}

    # ---------------------------------------------------------------- execuția virtuală
    def pas(self, sec: float, tickers: dict) -> int:
        """Intrări (prima cotație după decizie + 2 s), stopuri și ieșiri (prima cotație după 60 min). Întoarce câte s-au închis."""
        inchise = 0
        with self.lacat:
            rows = self.db.execute("SELECT id, simbol, decizie_ts, stare, pret_intrare, cantitate, stop, intrare_ts, stop_pb "
                                   "FROM pozitii WHERE stare IN ('decis', 'deschis')").fetchall()
            for pid, s, E, st, pi, q, stop, ti, stop_pb in rows:
                t = tickers.get(s) or {}
                b, a = t.get("bid"), t.get("ask")
                ok = bool(b and a and a >= b > 0)
                if st == "decis":
                    if sec < E + LATENTA_S:
                        continue
                    if sec > E + LATENTA_S + 30:
                        self.db.execute("UPDATE pozitii SET stare = 'anulat', motiv_iesire = ? WHERE id = ?",
                                        ("fără cotație executabilă la intrare (nicio intrare inventată)", pid))
                        continue
                    if not ok:
                        continue
                    cant = q / a                                    # cantitate = noțional / ask
                    self.db.execute("UPDATE pozitii SET stare = 'deschis', intrare_ts = ?, pret_intrare = ?, cantitate = ?, stop = ? "
                                    "WHERE id = ?", (sec, a, cant, a * math.exp(-stop_pb / 1e4), pid))
                    continue
                if not ok:
                    continue
                motiv = None
                if b <= stop:
                    motiv = "stop"
                elif sec >= ti + ORIZONT_S:
                    motiv = "orizont 60 min" if sec <= ti + ORIZONT_S + IESIRE_TOLERANTA_S else "orizont (prima cotație întârziată)"
                if motiv:
                    brut = q * (b - pi)
                    taxe = q * (pi + b) * (self.taxa_pb + ALUNECARE_PB) / 1e4
                    self.db.execute("UPDATE pozitii SET stare = 'inchis', iesire_ts = ?, pret_iesire = ?, motiv_iesire = ?, brut_usd = ?, "
                                    "taxe_usd = ?, net_usd = ? WHERE id = ?", (sec, b, motiv, brut, taxe, brut - taxe, pid))
                    inchise += 1
            self.db.commit()
        return inchise

    # ---------------------------------------------------------------- raport
    def raport(self) -> dict:
        with self.lacat:
            r = self.db.execute("SELECT COUNT(*), COALESCE(SUM(net_usd), 0), COALESCE(SUM(brut_usd), 0), COALESCE(SUM(taxe_usd), 0), "
                                "SUM(net_usd > 0) FROM pozitii WHERE stare = 'inchis'").fetchone()
            d = self.db.execute("SELECT decizie_ts, piete, alese, refuzuri, locuri_libere FROM decizii ORDER BY decizie_ts DESC LIMIT 1").fetchone()
            tot = self.db.execute("SELECT COALESCE(SUM(piete), 0), COALESCE(SUM(alese), 0), COUNT(*) FROM decizii").fetchone()
            anul = self.db.execute("SELECT COUNT(*) FROM pozitii WHERE stare = 'anulat'").fetchone()[0]
        n = r[0] or 0
        return dict(versiune=VERSIUNE, taxa_pb_latura=self.taxa_pb, deschise=self.deschise(), inchise=n, net_usd=round(r[1], 2),
                    brut_usd=round(r[2], 2), taxe_usd=round(r[3], 2), castigatoare=int(r[4] or 0), anulate=anul,
                    decizii_orare=tot[2], evaluari=tot[0], alese_total=tot[1],
                    ultima_decizie=dict(ts=d[0], piete=d[1], alese=d[2], refuzuri=json.loads(d[3]), locuri_libere=d[4]) if d else None,
                    verdict="nedovedit" if n < 620 else "de evaluat", nota="Simulare, fără levier, numai LONG; registru separat de contul M15.")
