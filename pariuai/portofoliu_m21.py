"""Mandatele 21–22 — conturile virtuale prospective. Fiecare cohortă (model înghețat) are propriul cont (`cont_<cohortă>.db`),
alimentat numai de predicțiile ei `total_logit_economic` la 24 h, emise la timp în registru. Cohorta de referință e declarată
explicit (`referinta_m21.json`, ID complet, reguli versionate) — niciodată aleasă după hash, după ultimul model afișat sau după
rezultat.

Variante simultane pe același flux de semnale (fiecare cu aceleași limite):
- „rotatie”: la fiecare termen închide tot și deschide ținta (referința);
- „diferenta”: la aceeași cotație, în același sens, cu continuitate, execută numai diferența;
- „marginal”: ca „diferenta”; la abținere păstrează dacă valoarea păstrării (fără intrarea deja plătită) depășește zona de inacțiune
  calibrată pe erorile de prognoză din registru (v_long/v_short/cost/banda cunoscute strict la decizie);
- „doua_treimi”: execuția „diferenta”, cu 2/3 din limita pe instrument (martorul experimentului M22 §5.3);
- „rang”: execuția „diferenta”; în aceeași zi și același sens, n ≥ 2: multiplicator = (2 + (2·rang − n − 1)/(n − 1))/3 din limita
  pe activ, rang crescător după scorul net emis (valoarea anticipată pe latura aleasă), egalități mediate; n = 1 → 2/3.

Mecanica (M22 §2): cumpărare la ask, vânzare la bid (spreadul e deja în preț și nu se mai scade o dată), plus 5 pb comision și 3 pb
alunecare pe latură; cantitatea rotunjită în jos la lot, nominal fix, fără compunere, niciun activ peste plafon (reducerea rămâne
numerar). Scadența e stocată pe poziție și simbol; o poziție nereconfirmată la termenul ei se închide EXACT o dată la prima cotație
validă de după scadență (oricât de târziu), fără deschideri retroactive; costurile acestor ieșiri sunt raportate separat.
Execuția e separată de decontarea finanțării: segmente de cantitate (început, final) decontate oră cu oră cu rata × referința orei;
orele nedecontate lasă rezultatul „provizoriu” și se reiau chiar după închiderea cantității.
"""
from __future__ import annotations

import json
import math
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from . import registru_m21 as rg

VERSIUNE = "portofoliu-m22-1"
H = rg.H
CAPITAL = 10_000.0
MAX_PE_ACTIV = 1 / 6
STRATEGIE = "total_logit_economic"
ORIZONT = 24
VARIANTE = ("rotatie", "diferenta", "marginal", "doua_treimi", "rang")
EXECUTIE_DIFERENTA = ("diferenta", "marginal", "doua_treimi", "rang")
BANDA_INITIALA_PB = 8.0
PROASPAT_MS = 10 * 60_000
FX = (rg.COMISION_PB + rg.ALUNECARE_PB) * 1e-4
LOT = {"PF_XBTUSD": 0.0001, "PF_ETHUSD": 0.001, "PF_SOLUSD": 0.01, "PF_XRPUSD": 1.0, "PF_DOGEUSD": 1.0, "PF_ADAUSD": 1.0}
REGULI_REFERINTA = {
    "versiune": 1,
    "R1": "Referința e cohorta desemnată explicit prin ID complet la crearea primei cohorte.",
    "R2": "Se înlocuiește numai când amprenta fluxului de predicție se schimbă (cohorta veche nu mai are voie să emită): referința "
          "trece la prima cohortă creată cu noul flux; înlocuirea se scrie în istoric. Niciodată după rezultat, hash sau afișare.",
}


def rg_contracte():
    from .colector_kraken import CONTRACTE
    return CONTRACTE


def _lot(simbol, q):
    lot = LOT.get(simbol, 1e-4)
    return math.copysign(math.floor(abs(q) / lot + 1e-9) * lot, q) if q else 0.0


def multiplicatori_rang(scoruri: dict) -> dict:
    """{simbol: (sens, scor)} → multiplicatorul față de limita pe activ, pe grupuri (aceeași zi, același sens)."""
    out = {}
    for sens in (1, -1):
        g = {s: sc for s, (w, sc) in scoruri.items() if w == sens}
        n = len(g)
        if n == 1:
            out.update({s: 2 / 3 for s in g})
        elif n >= 2:
            rang = pd.Series(g).rank(method="average")
            out.update({s: (2 + (2 * rang[s] - n - 1) / (n - 1)) / 3 for s in g})
    return out


# ---------------------------------------------------------------- referința
def fisier_referinta(folder: Path) -> Path:
    return Path(folder) / "referinta_m21.json"


def citeste_referinta(folder: Path) -> dict | None:
    f = fisier_referinta(folder)
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def desemneaza_referinta(folder: Path, cohorta_id: str, motiv: str, acum_ms: int) -> dict:
    """Scrie (sau înlocuiește conform R2) referința, cu istoric. Apelat numai de emitent la crearea cohortei."""
    f = fisier_referinta(folder)
    r = citeste_referinta(folder) or {"reguli": REGULI_REFERINTA, "istoric": []}
    if r.get("cohorta") == cohorta_id:
        return r
    r["istoric"] = (r.get("istoric") or []) + [{"cohorta": cohorta_id, "de_la_ms": int(acum_ms), "motiv": motiv,
                                                "inlocuieste": r.get("cohorta")}]
    r["cohorta"] = cohorta_id
    r["reguli"] = REGULI_REFERINTA
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(f)
    return r


# ---------------------------------------------------------------- contul
class Cont:
    def __init__(self, folder: Path, cohorta: str | None = None):
        self.folder = Path(folder)
        self.cohorta = cohorta
        self.db = self.folder / (f"cont_{cohorta}.db" if cohorta else "cont.db")
        c = self._con()
        c.close()

    def _con(self):
        self.db.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(str(self.db), timeout=15, isolation_level=None)
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA busy_timeout=15000")
        con.executescript("""
        CREATE TABLE IF NOT EXISTS tranz21 (varianta TEXT, T INTEGER, simbol TEXT, faza TEXT, qty REAL, pret REAL, mid REAL, comision REAL,
            alunecare REAL, ts_cotatie INTEGER, k_pred TEXT, motiv TEXT, PRIMARY KEY (varianta, T, simbol, faza));
        CREATE TABLE IF NOT EXISTS pas21 (varianta TEXT, T INTEGER, payload TEXT, PRIMARY KEY (varianta, T));
        CREATE TABLE IF NOT EXISTS scad21 (varianta TEXT, simbol TEXT, T INTEGER, scadenta INTEGER, k_pred TEXT, PRIMARY KEY (varianta, simbol, T));
        CREATE TABLE IF NOT EXISTS seg21 (varianta TEXT, simbol TEXT, de_la INTEGER, qty REAL, PRIMARY KEY (varianta, simbol, de_la));
        CREATE TABLE IF NOT EXISTS segf21 (varianta TEXT, simbol TEXT, de_la INTEGER, pana_la INTEGER, PRIMARY KEY (varianta, simbol, de_la));
        CREATE TABLE IF NOT EXISTS dec21 (varianta TEXT, simbol TEXT, de_la INTEGER, ora INTEGER, qty REAL, rata REAL, referinta REAL, suma_usd REAL,
            PRIMARY KEY (varianta, simbol, de_la, ora));
        CREATE TABLE IF NOT EXISTS cap21 (varianta TEXT, ts INTEGER, capital REAL, numerar REAL, latent REAL, expunere_bruta REAL, proaspat INTEGER,
            vechi TEXT, PRIMARY KEY (varianta, ts));
        """)
        for t in ("tranz21", "pas21", "scad21", "seg21", "segf21", "dec21", "cap21"):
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
        f = c.execute("SELECT COALESCE(SUM(suma_usd), 0) FROM dec21 WHERE varianta = ?", (varianta,)).fetchone()[0]
        return CAPITAL + a - f

    @staticmethod
    def scadenta(c, varianta, simbol):
        r = c.execute("SELECT MAX(scadenta) FROM scad21 WHERE varianta = ? AND simbol = ?", (varianta, simbol)).fetchone()
        return r[0] if r else None

    def _tranz(self, c, v, T, s, faza, dq, q, mid, k, motiv=None):
        px = q["ask"] if dq > 0 else q["bid"]
        com = abs(dq) * px * rg.COMISION_PB * 1e-4
        alu = abs(dq) * px * rg.ALUNECARE_PB * 1e-4
        n = c.execute("INSERT OR IGNORE INTO tranz21 VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                      (v, T, s, faza, dq, px, mid, com, alu, q["ts"], k, motiv)).rowcount
        if n:
            self._segment(c, v, s, q["ts"])
        return n, abs(dq) * abs(px - mid) + com + alu

    def _segment(self, c, v, s, ts):
        """Închide segmentul deschis al simbolului la ts și deschide unul nou cu cantitatea curentă (dacă ≠ 0)."""
        r = c.execute("SELECT s.de_la FROM seg21 s LEFT JOIN segf21 f ON f.varianta = s.varianta AND f.simbol = s.simbol AND f.de_la = s.de_la "
                      "WHERE s.varianta = ? AND s.simbol = ? AND f.de_la IS NULL", (v, s)).fetchone()
        if r is not None:
            c.execute("INSERT OR IGNORE INTO segf21 VALUES (?,?,?,?)", (v, s, r[0], max(r[0], ts)))
        q = c.execute("SELECT COALESCE(SUM(qty), 0) FROM tranz21 WHERE varianta = ? AND simbol = ?", (v, s)).fetchone()[0]
        if abs(q) > 1e-12:
            de_la = ts if r is None or ts > r[0] else r[0] + 1
            c.execute("INSERT OR IGNORE INTO seg21 VALUES (?,?,?,?)", (v, s, de_la, q))

    # ------------------------------------------------ decontarea finanțării (separată de execuție)
    def deconteaza(self, finantare, now=rg.ceas) -> dict:
        """Pentru fiecare segment (deschis sau închis), orele fixe din (început, final] încă nedecontate: suma = cantitate × rata ×
        referința orei. O oră fără rată rămâne nedecontată (provizoriu) și se reia la următorul apel."""
        acum = int(now())
        c = self._con()
        st = {"ore_decontate": 0, "ore_nedecontate": 0}
        try:
            segs = c.execute("SELECT s.varianta, s.simbol, s.de_la, s.qty, f.pana_la FROM seg21 s LEFT JOIN segf21 f ON f.varianta = s.varianta "
                             "AND f.simbol = s.simbol AND f.de_la = s.de_la").fetchall()
            for v, s, a, q, b in segs:
                fin = b if b is not None else acum
                facute = {o for (o,) in c.execute("SELECT ora FROM dec21 WHERE varianta = ? AND simbol = ? AND de_la = ?", (v, s, a))}
                cer = [t for t in range((a // H + 1) * H, fin // H * H + 1, H) if t not in facute]
                if not cer:
                    continue
                c.execute("BEGIN IMMEDIATE")
                try:
                    for t in cer:
                        r = finantare(s, t - H, t)
                        if not r:
                            st["ore_nedecontate"] += 1
                            continue
                        x = r[0]
                        rata, ref = (x[1], x[2]) if isinstance(x, (tuple, list)) else (float(x), None)
                        if ref is None:
                            st["ore_nedecontate"] += 1                     # fără referința orei nu se aproximează cu prețul final
                            continue
                        c.execute("INSERT OR IGNORE INTO dec21 VALUES (?,?,?,?,?,?,?,?)", (v, s, a, t, q, rata, ref, q * rata * ref))
                        st["ore_decontate"] += 1
                    c.execute("COMMIT")
                except Exception:
                    c.execute("ROLLBACK")
                    raise
        finally:
            c.close()
        return st

    def ore_nedecontate(self, c, acum: int) -> int:
        n = 0
        for v, s, a, b in c.execute("SELECT s.varianta, s.simbol, s.de_la, f.pana_la FROM seg21 s LEFT JOIN segf21 f ON f.varianta = s.varianta "
                                    "AND f.simbol = s.simbol AND f.de_la = s.de_la").fetchall():
            fin = b if b is not None else acum
            tot = len(range((a // H + 1) * H, fin // H * H + 1, H))
            fac = c.execute("SELECT COUNT(*) FROM dec21 WHERE varianta = ? AND simbol = ? AND de_la = ?", (v, s, a)).fetchone()[0]
            n += max(0, tot - fac)
        return n

    # ------------------------------------------------ predicțiile cohortei
    def _predictii(self, reg, T):
        P = {}
        sql = "SELECT k, payload, sha FROM pred21 WHERE t = ? AND h = ? AND strategie = ?"
        args = [T, ORIZONT, STRATEGIE]
        if self.cohorta:
            sql += " AND cohorta = ?"
            args.append(self.cohorta)
        for k, pl, sha in reg.execute(sql, args):
            if rg.digest(pl) != sha:
                raise ValueError("registru corupt")
            p = json.loads(pl)
            if self.cohorta is None and P and next(iter(P.values()))["cohorta"] != p["cohorta"]:
                raise ValueError("mai multe cohorte și niciun cont dedicat: alegerea după hash e interzisă")
            P[p["simbol"]] = p
        return P

    def restante(self, reg, now=rg.ceas) -> list:
        """Coada persistentă de reîncercări: termenele de 24 h din ultimele 48 h cu predicții și fără pasul executat (orice variantă)."""
        acum = int(now())
        T0 = (acum - 48 * H) // (24 * H) * (24 * H)
        out = []
        c = self._con()
        try:
            for T in range(T0, acum + 1, 24 * H):
                if not self._predictii(reg, T):
                    continue
                if any(not c.execute("SELECT 1 FROM pas21 WHERE varianta = ? AND T = ?", (v, T)).fetchone() for v in VARIANTE):
                    out.append(T)
        finally:
            c.close()
        return out

    # ------------------------------------------------ pasul de la termen
    def pas(self, reg, T: int, finantare=None, now=rg.ceas) -> dict:
        if T % (ORIZONT * H):
            return {}
        P = self._predictii(reg, T)
        emis = max([p["emis"] for p in P.values()], default=T)
        Q = {s: rg.cotatie_dupa(reg, s, emis) for s in rg_contracte()}
        if any(q is None for q in Q.values()) and now() <= emis + rg.TOLERANTA_COTATIE_MS:
            return {"stare": "aștept cotația de după emitere", "pana_la_ms": emis + rg.TOLERANTA_COTATIE_MS}
        mids = {s: (q["bid"] + q["ask"]) / 2 for s, q in Q.items() if q}
        scor = {s: (int(np.sign(p["pondere"])), (p.get("v_long") if p["pondere"] > 0 else p.get("v_short")) or 0.0)
                for s, p in P.items() if p["pondere"]}
        mult_rang = multiplicatori_rang(scor)
        banda = banda_inactiune(reg, self.cohorta)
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
                    note = {"divergente": [], "cohorta": self.cohorta, "pastrari_marginale": [], "refuzuri_marginale": [], "tinte": {}}
                    if v == "marginal":
                        note["banda_inactiune_pb"] = banda
                    cost_mid = 0.0
                    for s in rg_contracte():
                        q, cur, p = Q.get(s), poz.get(s, 0.0), P.get(s)
                        w = float(p["pondere"]) if p else 0.0
                        mult = 1.0 if v in ("rotatie", "diferenta", "marginal") else (2 / 3 if v == "doua_treimi" else mult_rang.get(s, 0.0))
                        if q is None:
                            note["tinte"][s] = 0.0
                            if cur:
                                note["divergente"].append(f"{s}: date expirate (nicio cotație validă), ieșire la prima cotație de după scadență")
                            if w:
                                note["divergente"].append(f"{s}: intrare ratată (fără cotație în 120 s) — nu se deschide retroactiv")
                            continue
                        if p is None and cur:
                            note["divergente"].append(f"{s}: predicție lipsă/ratată → ieșire (durata maximă 24 h)")
                        tinta = _lot(s, w * mult * CAPITAL * MAX_PE_ACTIV / mids[s])
                        continuitate = bool(prev.get("tinte", {}).get(s)) and cur and np.sign(cur) == np.sign(tinta) and p is not None
                        pasi = []
                        if v == "marginal" and not continuitate and cur and tinta == 0 and p is not None:
                            vs = p.get("v_long") if cur > 0 else p.get("v_short")
                            intrare = (p.get("cost_pb") or 16.0) / 2
                            val = (vs + intrare) if vs is not None else None
                            if val is not None and val > banda:
                                note["pastrari_marginale"].append({"simbol": s, "valoare_pastrare_pb": round(val, 2), "banda_pb": banda})
                                note["tinte"][s] = cur
                                c.execute("INSERT OR IGNORE INTO scad21 VALUES (?,?,?,?,?)", (v, s, T, T + ORIZONT * H, p["k"]))
                                continue
                            note["refuzuri_marginale"].append({"simbol": s, "valoare_pastrare_pb": None if val is None else round(val, 2), "banda_pb": banda})
                        if v in EXECUTIE_DIFERENTA and continuitate:
                            if abs(tinta - cur) > 1e-12:
                                pasi.append(("ajustare", tinta - cur))
                        else:
                            if cur:
                                pasi.append(("inchidere", -cur))
                            if tinta:
                                pasi.append(("deschidere", tinta))
                        for faza, dq in pasi:
                            _, cm = self._tranz(c, v, T, s, faza, dq, q, mids[s], p["k"] if p else None)
                            cost_mid += cm
                        note["tinte"][s] = tinta
                        if tinta:
                            c.execute("INSERT OR IGNORE INTO scad21 VALUES (?,?,?,?,?)", (v, s, T, T + ORIZONT * H, p["k"]))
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
        if finantare is not None:
            self.deconteaza(finantare, now)
        return out

    def inchide_expirate(self, reg, finantare=None, now=rg.ceas) -> dict:
        """Scadența pe poziție și simbol: o poziție nereconfirmată se închide EXACT o dată (cheia: scadența) la prima cotație validă de
        după scadență, oricât de târziu ar veni; nicio tranzacție în intervalul fără cotații, nicio deschidere retroactivă."""
        acum = int(now())
        out = {}
        c = self._con()
        try:
            for v in VARIANTE:
                inch = []
                for s, q0 in self.pozitii(c, v).items():
                    sc = self.scadenta(c, v, s)
                    if sc is None or acum <= sc + rg.TOLERANTA_COTATIE_MS:
                        continue
                    q = rg.cotatie_dupa(reg, s, sc, tol_ms=acum - sc)
                    if q is None:
                        continue
                    c.execute("BEGIN IMMEDIATE")
                    try:
                        n, _ = self._tranz(c, v, sc, s, "inchidere_scadenta", -q0, q, (q["bid"] + q["ask"]) / 2, None,
                                           f"nereconfirmată la scadență; ieșire la prima cotație validă ({q['ts'] - sc} ms după)")
                        c.execute("COMMIT")
                    except Exception:
                        c.execute("ROLLBACK")
                        raise
                    if n:
                        inch.append(s)
                if inch:
                    out[v] = inch
        finally:
            c.close()
        if finantare is not None and out:
            self.deconteaza(finantare, now)
        return out

    # ------------------------------------------------ evaluarea la lichidare
    def _evalueaza(self, c, reg, now):
        """Capitalul la lichidare cu ultima cotație a FIECĂRUI activ; evaluarea e „proaspătă” numai dacă toate cotațiile au ≤ 10 min."""
        acum = int(now())
        for v in VARIANTE:
            poz = self.pozitii(c, v)
            latent, brut, ts_min, vechi, lipsa = 0.0, 0.0, acum, [], False
            for s, q in poz.items():
                r = reg.execute("SELECT ts, bid, ask FROM inst21 WHERE simbol = ? AND ts <= ? AND bid > 0 AND ask >= bid ORDER BY ts DESC LIMIT 1",
                                (s, acum)).fetchone()
                if r is None:
                    lipsa = True
                    continue
                px = r[1] if q > 0 else r[2]
                latent += q * px - abs(q) * px * FX
                brut += abs(q) * (r[1] + r[2]) / 2
                ts_min = min(ts_min, r[0])
                if acum - r[0] > PROASPAT_MS:
                    vechi.append(s)
            if lipsa:
                continue
            cap = self.numerar(c, v) + latent
            c.execute("INSERT OR IGNORE INTO cap21 VALUES (?,?,?,?,?,?,?,?)",
                      (v, ts_min if poz else acum, cap, self.numerar(c, v), latent, brut, int(not vechi), json.dumps(vechi)))

    def evalueaza(self, reg, now=rg.ceas):
        c = self._con()
        try:
            self._evalueaza(c, reg, now)
        finally:
            c.close()

    # ------------------------------------------------ reconcilierea
    def reconciliere(self, c, v, reg=None, acum=None) -> dict:
        """Capital inițial + realizat + latent − comisioane − alunecare − finanțare decontată − costul ieșirii ipotetice = capital la
        lichidare. Spreadul e în prețurile bid/ask (afișat informativ, nu scăzut a doua oară)."""
        T = pd.read_sql("SELECT * FROM tranz21 WHERE varianta = ? ORDER BY ts_cotatie, T, faza", c, params=(v,))
        realizat, spread, iesiri_urgenta = 0.0, 0.0, 0.0
        cant, cost_mediu = {}, {}
        for r in T.itertuples(index=False):
            q0 = cant.get(r.simbol, 0.0)
            spread += abs(r.qty) * abs(r.pret - r.mid)
            if r.faza == "inchidere_scadenta":
                iesiri_urgenta += abs(r.qty) * abs(r.pret - r.mid) + r.comision + r.alunecare
            if q0 == 0 or np.sign(q0) == np.sign(r.qty):
                tot = q0 + r.qty
                cost_mediu[r.simbol] = (cost_mediu.get(r.simbol, 0.0) * q0 + r.pret * r.qty) / tot if tot else 0.0
                cant[r.simbol] = tot
            else:
                inchis = min(abs(r.qty), abs(q0)) * np.sign(q0)
                realizat += inchis * (r.pret - cost_mediu[r.simbol])
                rest = q0 + r.qty
                if abs(rest) > 1e-12 and np.sign(rest) != np.sign(q0):
                    cost_mediu[r.simbol] = r.pret
                cant[r.simbol] = rest if abs(rest) > 1e-12 else 0.0
        com, alu = (float(T["comision"].sum()), float(T["alunecare"].sum())) if len(T) else (0.0, 0.0)
        fin = c.execute("SELECT COALESCE(SUM(suma_usd), 0) FROM dec21 WHERE varianta = ?", (v,)).fetchone()[0]
        latent, iesire, disp = 0.0, 0.0, True
        for s, q in cant.items():
            if abs(q) < 1e-12:
                continue
            r = None
            if reg is not None:
                r = reg.execute("SELECT ts, bid, ask FROM inst21 WHERE simbol = ? AND ts <= ? AND bid > 0 AND ask >= bid ORDER BY ts DESC LIMIT 1",
                                (s, acum or rg.ceas())).fetchone()
            if r is None:
                disp = False
                continue
            px = r[1] if q > 0 else r[2]
            latent += q * (px - cost_mediu[s])
            iesire += abs(q) * px * FX
        cap = CAPITAL + realizat + latent - com - alu - fin - iesire
        return {"capital_initial_usd": CAPITAL, "realizat_usd": round(realizat, 2), "latent_usd": round(latent, 2) if disp else None,
                "comisioane_usd": round(com, 2), "alunecare_usd": round(alu, 2), "finantare_decontata_usd": round(fin, 2),
                "cost_iesire_ipotetica_usd": round(iesire, 2), "spread_implicit_in_pret_usd": round(spread, 2),
                "iesiri_la_scadenta_cost_usd": round(iesiri_urgenta, 2), "capital_lichidare_usd": round(cap, 2) if disp else None}

    def raport(self, reg=None, acum=None) -> dict:
        acum = int(acum or rg.ceas())
        c = self._con()
        try:
            out = {"versiune": VERSIUNE, "cohorta": self.cohorta, "strategie": STRATEGIE, "orizont_h": ORIZONT, "capital_referinta_usd": CAPITAL,
                   "ore_finantare_nedecontate": self.ore_nedecontate(c, acum)}
            out["provizoriu"] = out["ore_finantare_nedecontate"] > 0
            for v in VARIANTE:
                C = pd.read_sql("SELECT ts, capital, expunere_bruta, proaspat FROM cap21 WHERE varianta = ? ORDER BY ts", c, params=(v,))
                pas = [json.loads(p) for (p,) in c.execute("SELECT payload FROM pas21 WHERE varianta = ? ORDER BY T", (v,))]
                r = {"termene": len(pas), "tranzactii": c.execute("SELECT COUNT(*) FROM tranz21 WHERE varianta = ?", (v,)).fetchone()[0],
                     "cost_executie_usd": round(float(sum(p.get("cost_executie_usd", 0) for p in pas)), 2),
                     "divergente_risc": sum(len(p.get("divergente", [])) for p in pas),
                     "pastrari_marginale": sum(len(p.get("pastrari_marginale", [])) for p in pas),
                     "refuzuri_marginale": sum(len(p.get("refuzuri_marginale", [])) for p in pas)}
                if reg is not None:
                    r.update(self.reconciliere(c, v, reg, acum))
                elif len(C):
                    r["capital_lichidare_usd"] = round(float(C["capital"].iloc[-1]), 2)
                if len(C):
                    cap = C["capital"].to_numpy(float)
                    r["ultima_evaluare_proaspata"] = bool(C["proaspat"].iloc[-1])
                    r["scadere_maxima_intraperioada_pct"] = round(float(((np.maximum.accumulate(cap) - cap) / CAPITAL).max() * 100), 2)
                    d = C[pd.to_datetime(C["ts"], unit="ms", utc=True).dt.hour == 0]
                    if len(d):
                        cd = d.groupby(pd.to_datetime(d["ts"], unit="ms", utc=True).dt.date)["capital"].first().to_numpy(float)
                        r["scadere_maxima_la_evaluare_pct"] = round(float(((np.maximum.accumulate(cd) - cd) / CAPITAL).max() * 100), 2)
                    r["expunere_bruta_medie_pct"] = round(float(C["expunere_bruta"].mean() / CAPITAL * 100), 2)
                if r.get("capital_lichidare_usd") is not None:
                    r["variatie_usd"] = round(r["capital_lichidare_usd"] - CAPITAL, 2)
                r["pozitii"] = {s: round(q, 6) for s, q in self.pozitii(c, v).items()}
                out[v] = r
            a = out["rotatie"].get("cost_executie_usd", 0)
            for v in VARIANTE[1:]:
                b = out[v].get("cost_executie_usd", 0)
                out[v]["economie_executie_fata_de_rotatie_pct"] = round((a - b) / a * 100, 2) if a else None
            out["economie_executie_pct"] = out["diferenta"]["economie_executie_fata_de_rotatie_pct"]
            dm, dd = out["marginal"], out["diferenta"]
            out["marginal_fata_de_diferenta"] = {
                "cost_evitat_usd": round(dd.get("cost_executie_usd", 0) - dm.get("cost_executie_usd", 0), 2),
                "variatie_suplimentara_usd": (round(dm["variatie_usd"] - dd["variatie_usd"], 2) if "variatie_usd" in dm and "variatie_usd" in dd else None),
                "expunere_suplimentara_pct": (round(dm["expunere_bruta_medie_pct"] - dd["expunere_bruta_medie_pct"], 2)
                                              if "expunere_bruta_medie_pct" in dm and "expunere_bruta_medie_pct" in dd else None)}
            r1, r2 = out["rang"], out["doua_treimi"]
            out["experiment_rang_fata_de_doua_treimi"] = {"variatie_usd": (round(r1["variatie_usd"] - r2["variatie_usd"], 2)
                                                                            if "variatie_usd" in r1 and "variatie_usd" in r2 else None),
                                                          "nota": "ipoteză preînregistrată M22 §5.3; evaluare numai după 90 de zile și 620 de poziții"}
            return out
        finally:
            c.close()


def banda_inactiune(reg, cohorta=None) -> float:
    """Zona de inacțiune din erorile de prognoză ale strategiei, numai din predicțiile cohortei maturizate înainte (registru)."""
    err, zile = [], set()
    sql = ("SELECT p.payload, o.payload FROM pred21 p JOIN out21 o ON o.k = p.k WHERE p.strategie = ? AND p.h = ?"
           + (" AND p.cohorta = ?" if cohorta else ""))
    for pl, o in reg.execute(sql, (STRATEGIE, ORIZONT) + ((cohorta,) if cohorta else ())):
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
