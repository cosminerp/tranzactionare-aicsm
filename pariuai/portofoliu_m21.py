"""Mandatul 21 §3–§4 — contul virtual M21: același flux de semnale `total_logit_economic` la 24 h, executat în două variante simultane.

- „rotatie”: la fiecare termen închide tot și deschide ținta (referința);
- „diferenta”: la aceeași cotație, dacă noua predicție e în același sens și poziția vine din predicția termenului anterior, păstrează
  cantitatea comună și execută numai diferența; altfel închide integral și deschide.
- „marginal” (§4.3): ca „diferenta”, iar când noua predicție se abține dar valoarea anticipată a păstrării în sensul curent (fără
  costul intrării, deja plătit) depășește zona de inacțiune calibrată pe erorile de prognoză, păstrează poziția (marcat explicit
  „păstrare marginală”, pe baza predicției noi de la T — nu o prelungire artificială). Nu dublează costurile deja plătite.

Nominal de referință fix (10.000 USD virtual pe variantă, fără compunere), cel mult 1/6 pe activ, cantitatea recalculată la fiecare
termen din mijlocul cotației și rotunjită la lotul contractului. Prețuri executabile: cumpărare la ask, vânzare la bid, plus 5 pb
comision și 3 pb alunecare pe latură; finanțarea relativă orară pe deținere. Fiecare (variantă, termen) e o singură modificare
atomică, protejată de reîncercări duplicate. O predicție ratată sau lipsă → ieșire integrală (durata maximă: o predicție de 24 h nu
devine poziție de 48 h). Fără cotație validă → nicio tranzacție, marcat „date expirate” (divergență impusă de risc, raportată).
Contul e separat de contul principal de exerciții și de politica M17 „economic”. Nicio legătură cu ordinele reale.
"""
from __future__ import annotations

import json
import math
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from . import registru_m21 as rg

VERSIUNE = "portofoliu-m21-1"
H = rg.H
CAPITAL = 10_000.0
MAX_PE_ACTIV = 1 / 6
STRATEGIE = "total_logit_economic"
ORIZONT = 24
VARIANTE = ("rotatie", "diferenta", "marginal")
BANDA_INITIALA_PB = 8.0               # zona de inacțiune până la 20 de rezultate (apoi calibrată pe erorile de prognoză din registru)
FX = (rg.COMISION_PB + rg.ALUNECARE_PB) * 1e-4
LOT = {"PF_XBTUSD": 0.0001, "PF_ETHUSD": 0.001, "PF_SOLUSD": 0.01, "PF_XRPUSD": 1.0, "PF_DOGEUSD": 1.0, "PF_ADAUSD": 1.0}


def _lot(simbol, q):
    lot = LOT.get(simbol, 1e-4)
    return math.copysign(math.floor(abs(q) / lot + 1e-9) * lot, q) if q else 0.0


class Cont:
    def __init__(self, folder: Path):
        self.db = Path(folder) / "cont.db"
        con = self._con()
        con.close()

    def _con(self):
        self.db.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(str(self.db), timeout=15, isolation_level=None)
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA busy_timeout=15000")
        con.executescript("""
        CREATE TABLE IF NOT EXISTS tranz21 (varianta TEXT, T INTEGER, simbol TEXT, faza TEXT, qty REAL, pret REAL, mid REAL, comision REAL,
            alunecare REAL, ts_cotatie INTEGER, k_pred TEXT, motiv TEXT, PRIMARY KEY (varianta, T, simbol, faza));
        CREATE TABLE IF NOT EXISTS pas21 (varianta TEXT, T INTEGER, payload TEXT, PRIMARY KEY (varianta, T));
        CREATE TABLE IF NOT EXISTS fin21 (varianta TEXT, simbol TEXT, de_la INTEGER, pana_la INTEGER, qty REAL, cost_usd REAL,
            PRIMARY KEY (varianta, simbol, pana_la));
        CREATE TABLE IF NOT EXISTS cap21 (varianta TEXT, ts INTEGER, capital REAL, numerar REAL, latent REAL, expunere_bruta REAL,
            PRIMARY KEY (varianta, ts));
        """)
        for t in ("tranz21", "pas21", "fin21", "cap21"):
            for op in ("UPDATE", "DELETE"):
                con.execute(f"CREATE TRIGGER IF NOT EXISTS ban_{op}_{t} BEFORE {op} ON {t} BEGIN SELECT RAISE(ABORT,'doar adaugare'); END")
        return con

    # ------------------------------------------------ stare
    @staticmethod
    def pozitii(c, varianta) -> dict:
        return {s: q for s, q in c.execute("SELECT simbol, SUM(qty) FROM tranz21 WHERE varianta = ? GROUP BY simbol", (varianta,))
                if abs(q or 0) > 1e-12}

    @staticmethod
    def numerar(c, varianta) -> float:
        a = c.execute("SELECT COALESCE(SUM(-qty * pret - comision - alunecare), 0) FROM tranz21 WHERE varianta = ?", (varianta,)).fetchone()[0]
        f = c.execute("SELECT COALESCE(SUM(cost_usd), 0) FROM fin21 WHERE varianta = ?", (varianta,)).fetchone()[0]
        return CAPITAL + a - f

    def _ultima_finantare(self, c, varianta, simbol):
        r = c.execute("SELECT MAX(pana_la) FROM fin21 WHERE varianta = ? AND simbol = ?", (varianta, simbol)).fetchone()[0]
        r2 = c.execute("SELECT MAX(ts_cotatie) FROM tranz21 WHERE varianta = ? AND simbol = ?", (varianta, simbol)).fetchone()[0]
        return max(r or 0, r2 or 0)

    def _acumuleaza_finantare(self, c, varianta, poz, pana_la, mids, finantare) -> list:
        lipsa = []
        for s, q in poz.items():
            de_la = self._ultima_finantare(c, varianta, s)
            if pana_la // H <= de_la // H:
                continue
            rate = finantare(s, de_la, pana_la)
            if rate is None:
                lipsa.append(s)
                continue
            c.execute("INSERT OR IGNORE INTO fin21 VALUES (?,?,?,?,?,?)", (varianta, s, de_la, pana_la, q, q * mids[s] * sum(rate)))
        return lipsa

    # ------------------------------------------------ pasul de la termen
    def pas(self, reg, T: int, finantare, now=rg.ceas) -> dict:
        if T % (ORIZONT * H):
            return {}
        P = {}
        coh = None
        for k, pl, sha in reg.execute("SELECT k, payload, sha FROM pred21 WHERE t = ? AND h = ? AND strategie = ? ORDER BY cohorta", (T, ORIZONT, STRATEGIE)):
            if rg.digest(pl) != sha:
                raise ValueError("registru corupt")
            p = json.loads(pl)
            coh = coh or p["cohorta"]                                      # o singură cohortă (prima) alimentează contul
            if p["cohorta"] == coh:
                P[p["simbol"]] = p
        emis = max([p["emis"] for p in P.values()], default=T)
        Q = {s: rg.cotatie_dupa(reg, s, emis) for s in rg_contracte()}
        if any(q is None for q in Q.values()) and now() <= emis + rg.TOLERANTA_COTATIE_MS:
            return {"stare": "aștept cotația de după emitere"}
        out = {}
        c = self._con()
        try:
            for v in VARIANTE:
                if c.execute("SELECT 1 FROM pas21 WHERE varianta = ? AND T = ?", (v, T)).fetchone():
                    out[v] = "deja executat"
                    continue
                c.execute("BEGIN IMMEDIATE")
                try:
                    poz = self.pozitii(c, v)
                    prev = c.execute("SELECT payload FROM pas21 WHERE varianta = ? AND T = ?", (v, T - ORIZONT * H)).fetchone()
                    prev = json.loads(prev[0]) if prev else {}
                    mids = {s: (q["bid"] + q["ask"]) / 2 for s, q in Q.items() if q}
                    note = {"divergente": [], "cohorta": coh, "pastrari_marginale": []}
                    if v == "marginal":
                        note["banda_inactiune_pb"] = banda = banda_inactiune(reg)
                    note["finantare_lipsa"] = self._acumuleaza_finantare(c, v, {s: x for s, x in poz.items() if s in mids},
                                                                         max(q["ts"] for q in Q.values() if q) if mids else T, mids, finantare)
                    cost_mid = 0.0
                    for s in rg_contracte():
                        q, cur, p = Q.get(s), poz.get(s, 0.0), P.get(s)
                        if q is None:
                            if cur:
                                note["divergente"].append(f"{s}: date expirate (nicio cotație validă), poziția rămâne până la prima cotație")
                            continue
                        w = float(p["pondere"]) if p else 0.0
                        if p is None and cur:
                            note["divergente"].append(f"{s}: predicție lipsă/ratată → ieșire (durata maximă 24 h)")
                        tinta = _lot(s, w * CAPITAL * MAX_PE_ACTIV / mids[s])
                        continuitate = bool(prev.get("tinte", {}).get(s)) and cur and np.sign(cur) == np.sign(tinta) and p is not None
                        pasi = []
                        if v == "marginal" and not continuitate and cur and tinta == 0 and p is not None:
                            vs = p.get("v_long") if cur > 0 else p.get("v_short")
                            intrare = (p.get("cost_pb") or 16.0) / 2
                            if vs is not None and vs + intrare > banda:
                                note["pastrari_marginale"].append({"simbol": s, "valoare_pastrare_pb": round(vs + intrare, 2)})
                                continue
                        if v in ("diferenta", "marginal") and continuitate:
                            if abs(tinta - cur) > 1e-12:
                                pasi.append(("ajustare", tinta - cur))
                        else:
                            if cur:
                                pasi.append(("inchidere", -cur))
                            if tinta:
                                pasi.append(("deschidere", tinta))
                        for faza, dq in pasi:
                            px = q["ask"] if dq > 0 else q["bid"]
                            com = abs(dq) * px * rg.COMISION_PB * 1e-4
                            alu = abs(dq) * px * rg.ALUNECARE_PB * 1e-4
                            cost_mid += abs(dq) * abs(px - mids[s]) + com + alu
                            c.execute("INSERT INTO tranz21 VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                      (v, T, s, faza, dq, px, mids[s], com, alu, q["ts"], p["k"] if p else None, None))
                    note["tinte"] = {s: _lot(s, float(P[s]["pondere"]) * CAPITAL * MAX_PE_ACTIV / mids[s]) if s in P and s in mids else 0.0
                                     for s in rg_contracte()}
                    for x in note["pastrari_marginale"]:
                        note["tinte"][x["simbol"]] = poz.get(x["simbol"], 0.0)
                    note["cost_executie_usd"] = round(cost_mid, 4)
                    c.execute("INSERT INTO pas21 VALUES (?,?,?)", (v, T, json.dumps(note, ensure_ascii=False)))
                    c.execute("COMMIT")
                    out[v] = note
                except Exception:
                    c.execute("ROLLBACK")
                    raise
            self._evalueaza(c, reg, now)
        finally:
            c.close()
        return out

    def inchide_expirate(self, reg, finantare, now=rg.ceas) -> dict:
        """Durata maximă: o poziție care nu a fost reconfirmată la termenul ei (stație oprită, cotație lipsă) se închide integral la
        prima cotație validă (cel mult 120 s vechime). Nu se inventează tranzacții pentru intervalul ratat."""
        acum = int(now())
        T = acum // H * H
        out = {}
        c = self._con()
        try:
            for v in VARIANTE:
                ult = c.execute("SELECT MAX(T) FROM pas21 WHERE varianta = ?", (v,)).fetchone()[0]
                poz = self.pozitii(c, v)
                if not poz or (ult is not None and acum <= ult + ORIZONT * H + 2 * rg.TOLERANTA_COTATIE_MS):
                    continue
                c.execute("BEGIN IMMEDIATE")
                try:
                    inch = []
                    for s, q0 in poz.items():
                        r = reg.execute("SELECT ts, bid, ask FROM inst21 WHERE simbol = ? AND ts <= ? AND ts > ? AND bid > 0 AND ask >= bid "
                                        "ORDER BY ts DESC LIMIT 1", (s, acum, acum - rg.TOLERANTA_COTATIE_MS)).fetchone()
                        if r is None:
                            continue
                        mid = (r[1] + r[2]) / 2
                        self._acumuleaza_finantare(c, v, {s: q0}, r[0], {s: mid}, finantare)
                        px = r[1] if q0 > 0 else r[2]
                        c.execute("INSERT OR IGNORE INTO tranz21 VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                  (v, T, s, "inchidere_durata_maxima", -q0, px, mid, abs(q0) * px * rg.COMISION_PB * 1e-4,
                                   abs(q0) * px * rg.ALUNECARE_PB * 1e-4, r[0], None, "predicția nu a fost reconfirmată la termen"))
                        inch.append(s)
                    c.execute("COMMIT")
                    out[v] = inch
                except Exception:
                    c.execute("ROLLBACK")
                    raise
        finally:
            c.close()
        return out

    # ------------------------------------------------ evaluarea la lichidare
    def _evalueaza(self, c, reg, now):
        acum = int(now())
        for v in VARIANTE:
            poz = self.pozitii(c, v)
            latent, brut, ok, ts = 0.0, 0.0, True, 0
            for s, q in poz.items():
                r = reg.execute("SELECT ts, bid, ask FROM inst21 WHERE simbol = ? AND ts <= ? AND bid > 0 AND ask >= bid ORDER BY ts DESC LIMIT 1",
                                (s, acum)).fetchone()
                if r is None:
                    ok = False
                    continue
                px = r[1] if q > 0 else r[2]
                latent += q * px - abs(q) * px * FX                       # valoarea la lichidare, cu costul închiderii
                brut += abs(q) * (r[1] + r[2]) / 2
                ts = max(ts, r[0])
            if ok:
                cap = self.numerar(c, v) + latent
                c.execute("INSERT OR IGNORE INTO cap21 VALUES (?,?,?,?,?,?)", (v, ts or acum, cap, self.numerar(c, v), latent, brut))

    def evalueaza(self, reg, now=rg.ceas):
        c = self._con()
        try:
            self._evalueaza(c, reg, now)
        finally:
            c.close()

    # ------------------------------------------------ raport
    def raport(self) -> dict:
        c = self._con()
        try:
            out = {"versiune": VERSIUNE, "capital_referinta_usd": CAPITAL, "strategie": STRATEGIE, "orizont_h": ORIZONT}
            for v in VARIANTE:
                C = pd.read_sql("SELECT ts, capital, expunere_bruta FROM cap21 WHERE varianta = ? ORDER BY ts", c, params=(v,))
                Tz = pd.read_sql("SELECT * FROM tranz21 WHERE varianta = ? ORDER BY T, faza", c, params=(v,))
                F = c.execute("SELECT COALESCE(SUM(cost_usd), 0) FROM fin21 WHERE varianta = ?", (v,)).fetchone()[0]
                pas = [json.loads(p) for (p,) in c.execute("SELECT payload FROM pas21 WHERE varianta = ? ORDER BY T", (v,))]
                cost = float(sum(p.get("cost_executie_usd", 0) for p in pas))
                r = {"termene": len(pas), "tranzactii": int(len(Tz)), "finantare_usd": round(F, 2), "cost_executie_usd": round(cost, 2),
                     "divergente_risc": sum(len(p.get("divergente", [])) for p in pas)}
                if len(C):
                    cap = C["capital"].to_numpy(float)
                    r["capital_lichidare_usd"] = round(float(cap[-1]), 2)
                    r["variatie_usd"] = round(float(cap[-1] - CAPITAL), 2)
                    r["scadere_maxima_intraperioada_pct"] = round(float(((np.maximum.accumulate(cap) - cap) / CAPITAL).max() * 100), 2)
                    d = C[pd.to_datetime(C["ts"], unit="ms", utc=True).dt.hour == 0]
                    if len(d):
                        cd = d.groupby(pd.to_datetime(d["ts"], unit="ms", utc=True).dt.date)["capital"].first().to_numpy(float)
                        r["scadere_maxima_la_evaluare_pct"] = round(float(((np.maximum.accumulate(cd) - cd) / CAPITAL).max() * 100), 2)
                    r["expunere_bruta_medie_pct"] = round(float(C["expunere_bruta"].mean() / CAPITAL * 100), 2)
                    r["ultima_evaluare"] = int(C["ts"].iloc[-1])
                if len(Tz):
                    Tz["pnl_mid"] = -Tz["qty"] * Tz["mid"]
                    r["pe_simbol_tranzactii"] = Tz.groupby("simbol").size().to_dict()
                r["latent_usd"] = None
                poz = self.pozitii(c, v)
                r["pozitii"] = {s: round(q, 6) for s, q in poz.items()}
                out[v] = r
            a, b = out["rotatie"].get("cost_executie_usd", 0), out["diferenta"].get("cost_executie_usd", 0)
            out["economie_executie_usd"] = round(a - b, 2)
            out["economie_executie_pct"] = round((a - b) / a * 100, 2) if a else None
            mg = out["marginal"].get("cost_executie_usd", 0)
            out["marginal_economie_executie_pct"] = round((a - mg) / a * 100, 2) if a else None
            # rotația evitată, pierderea de oportunitate și expunerea suplimentară a variantei marginale față de „diferenta”
            out["marginal_fata_de_diferenta"] = {
                "cost_evitat_usd": round(b - mg, 2),
                "variatie_suplimentara_usd": (round(out["marginal"]["variatie_usd"] - out["diferenta"]["variatie_usd"], 2)
                                              if "variatie_usd" in out["marginal"] and "variatie_usd" in out["diferenta"] else None),
                "expunere_suplimentara_pct": (round(out["marginal"]["expunere_bruta_medie_pct"] - out["diferenta"]["expunere_bruta_medie_pct"], 2)
                                              if "expunere_bruta_medie_pct" in out["marginal"] and "expunere_bruta_medie_pct" in out["diferenta"] else None)}
            return out
        finally:
            c.close()


def banda_inactiune(reg) -> float:
    """Zona de inacțiune din erorile de prognoză ale strategiei (registru): abaterea standard a (rezultat net − valoarea anticipată pe
    latura emisă), împărțită la rădăcina numărului de zile independente. Până la 20 de rezultate: banda inițială preînregistrată."""
    err, zile = [], set()
    for pl, o in reg.execute("SELECT p.payload, o.payload FROM pred21 p JOIN out21 o ON o.k = p.k WHERE p.strategie = ? AND p.h = ?",
                             (STRATEGIE, ORIZONT)):
        p, r = json.loads(pl), json.loads(o)
        w = p.get("pondere") or 0
        v = p.get("v_long") if w > 0 else (p.get("v_short") if w < 0 else None)
        if v is None:
            continue
        err.append(r["net_pb"] / abs(w) - v)
        zile.add(p["t"] // (24 * H))
    if len(err) < 20:
        return BANDA_INITIALA_PB
    return round(float(np.std(err, ddof=1) / math.sqrt(max(1, len(zile)))), 3)


def rg_contracte():
    from .colector_kraken import CONTRACTE
    return CONTRACTE
