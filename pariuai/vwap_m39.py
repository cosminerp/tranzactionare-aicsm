"""[M39] Registrul „VWAP + trend, stop și țintă fixe” — regula unui trader de pe contracte futures, adusă pe piețele noastre.

Numai simulare, numai citire din lumânările de 1 minut; NU trimite ordine și nu atinge portofoliul aplicației.
Registru separat (vwap_m39.db). Se numără numai ce se întâmplă DUPĂ pornire; o tranzacție scrisă nu se mai schimbă.

Regula, fixată înainte de prima tranzacție:
  * VWAP-ul zilei (de la 00:00 UTC). Peste VWAP se cumpără, sub VWAP se vinde — numai în sensul trendului
    (prețul față de acum 60 de minute).
  * Verificare la fiecare 30 de minute; intrare la deschiderea minutului următor.
  * Stop la 5 mișcări tipice de un minut (măsurate în ziua dinainte), țintă la 7,5: se riscă 1 ca să se câștige 1,5.
  * Dacă același minut atinge și stopul, și ținta, se socotește stopul. Ce rămâne deschis se închide la sfârșitul zilei.
  * Puține poziții, mari: cel mult 3 odată, fiecare cât capitalul registrului (în total cel mult de 3 ori capitalul),
    dar nu mai mult decât cere un risc de 1% din capital la stop.
  * Dacă sunt mai mulți candidați decât locuri, intră cei mai depărtați de VWAP (în mișcări tipice).
  * Martor: aceleași intrări, pe partea opusă, cu aceeași mărime.
  * Cartea „limită” (din 19.12.2026): aceleași semnale, dar intrarea se face cu ordin limită la prețul de la semnal, valabil 5 minute.
    Ordinul se socotește executat numai dacă prețul TRECE de el (nu doar îl atinge); altfel se anulează și tranzacția se pierde.
    Ținta este tot ordin limită (la fel, numai dacă prețul trece de ea). Stopul și închiderea de la sfârșitul zilei rămân la piață.
    Cost: 2 pb la ordinele limită (comisionul de „maker” Kraken Futures, treapta de intrare), costul întreg la cele la piață.
"""
from __future__ import annotations

import math
import sqlite3
import threading
import time
from pathlib import Path

VERSIUNE = "vwap-m39-3"
MIN = 60_000
ZI = 86_400_000
COST = 0.00125            # pe fiecare parte, la piață, ca în restul aplicației
COST_LIMITA = 0.0002      # pe fiecare parte, la ordin limită executat
VALABIL_MIN = 5           # cât stă ordinul limită de intrare
CAPITAL = 10_000.0
K_STOP, K_TINTA = 5.0, 7.5
RISC = 0.01
MAX_POZ = 3
MAX_PIETE = 40
CARTI = ("clip", "limita", "invers", "invers_limita")
CU_LIMITA = {"limita": 1, "invers_limita": -1}      # cărțile care intră cu ordin limită și sensul lor față de semnal
NUME = {"clip": "Regula din clip, ordine la piață", "limita": "Regula din clip, ordine limită", "invers": "Pe dos, ordine la piață", "invers_limita": "Pe dos, ordine limită"}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS vwap_meta (cheie TEXT PRIMARY KEY, valoare TEXT);
CREATE TABLE IF NOT EXISTS vwap_pozitii (carte TEXT, simbol TEXT, sens INTEGER, intrare REAL, stop REAL, tinta REAL,
  notional REAL, ts_intrare INTEGER, zi INTEGER, PRIMARY KEY (carte, simbol));
CREATE TABLE IF NOT EXISTS vwap_tranzactii (id INTEGER PRIMARY KEY AUTOINCREMENT, carte TEXT, simbol TEXT, sens INTEGER,
  ts_intrare INTEGER, ts_iesire INTEGER, intrare REAL, iesire REAL, notional REAL, brut_usd REAL, cost_usd REAL,
  net_usd REAL, cum TEXT, capital_dupa REAL);
CREATE TABLE IF NOT EXISTS vwap_ordine (carte TEXT, simbol TEXT, sens INTEGER, pret REAL, pus INTEGER, expira INTEGER,
  PRIMARY KEY (carte, simbol));
"""


def _bare(cale_memorie, de_la: int, pana_la: int) -> dict[str, list]:
    cit = sqlite3.connect(f"file:{Path(cale_memorie).as_posix()}?mode=ro", uri=True, timeout=60)
    try:
        cit.execute("PRAGMA query_only=ON")
        if not cit.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='candles_1m'").fetchone():
            return {}
        top = cit.execute("SELECT symbol, COUNT(*) n FROM candles_1m WHERE ts >= ? AND ts < ? GROUP BY symbol ORDER BY n DESC, symbol LIMIT ?",
                          (de_la, pana_la, MAX_PIETE)).fetchall()
        out = {}
        for sym, _n in top:
            out[sym] = cit.execute("SELECT ts, o, h, l, c, v FROM candles_1m WHERE symbol = ? AND ts >= ? AND ts < ? AND c > 0 ORDER BY ts",
                                   (sym, de_la, pana_la)).fetchall()
        return out
    finally:
        cit.close()


class _Piata:
    """Starea unei piețe în ziua curentă: VWAP, închideri, mișcarea tipică de ieri."""
    __slots__ = ("zi", "pv", "vv", "inch", "rets", "sig", "ultim")

    def __init__(self):
        self.zi = None; self.pv = self.vv = 0.0; self.inch = []; self.rets = []; self.sig = None; self.ultim = None

    def zi_noua(self, zi):
        if len(self.rets) >= 100:
            m = sum(self.rets) / len(self.rets)
            self.sig = math.sqrt(sum((x - m) ** 2 for x in self.rets) / len(self.rets))
        else:
            self.sig = None
        self.zi = zi; self.pv = self.vv = 0.0; self.inch = []; self.rets = []


def pas(cale_memorie, cale_registru, acum_ms: int | None = None) -> dict:
    """Aduce registrul la zi, minut cu minut, de unde a rămas. Idempotent."""
    acum_ms = int(time.time() * 1000) if acum_ms is None else int(acum_ms)
    limita = acum_ms // MIN * MIN                       # numai minute încheiate
    reg = sqlite3.connect(str(cale_registru), timeout=30)
    try:
        reg.executescript(_SCHEMA)
        meta = dict(reg.execute("SELECT cheie, valoare FROM vwap_meta").fetchall())
        if "pornit_ms" not in meta:                     # nimic retroactiv: se numără numai minutele de după pornire
            for k, v in (("pornit_ms", str(limita)), ("pana_la", str(limita)), ("versiune", VERSIUNE)):
                reg.execute("INSERT INTO vwap_meta VALUES (?, ?)", (k, v))
            for c in CARTI:
                reg.execute("INSERT INTO vwap_meta VALUES (?, ?)", (f"capital_{c}", str(CAPITAL)))
            reg.commit()
            return {"tranzactii_noi": 0, "pornit": True}
        pana_la = int(meta["pana_la"])
        if limita <= pana_la:
            return {"tranzactii_noi": 0}
        de_la = (pana_la // ZI - 1) * ZI                # ziua în curs de la 00:00 și ziua dinainte (pentru mișcarea tipică)
        date = _bare(cale_memorie, de_la, limita)
        cap = {c: float(meta.get(f"capital_{c}", CAPITAL)) for c in CARTI}
        poz = {c: {} for c in CARTI}
        for c, sym, s, intr, stop, tinta, notional, ts_i, zi in reg.execute("SELECT * FROM vwap_pozitii"):
            poz[c][sym] = [int(s), intr, stop, tinta, notional, int(ts_i), int(zi)]
        ordine = {c: {} for c in CU_LIMITA}              # ordine limită de intrare, în așteptare: simbol -> [sens, preț, pus, expiră]
        for c, sym, s, pret, pus, expira in reg.execute("SELECT * FROM vwap_ordine"):
            if c in ordine:
                ordine[c][sym] = [int(s), pret, int(pus), int(expira)]
        puse = {c: int(meta.get(f"{c}_puse", 0) or 0) for c in CU_LIMITA}
        executate = {c: int(meta.get(f"{c}_executate", 0) or 0) for c in CU_LIMITA}
        st = {sym: _Piata() for sym in date}
        idx = {sym: 0 for sym in date}
        de_intrat: dict[str, tuple] = {}                # simbol -> (sens, distanța de VWAP) hotărâte la minutul dinainte
        noi = 0

        def inchide(c, sym, pret, ts, cum):
            nonlocal noi
            s, intr, _stop, _tinta, notional, ts_i, _zi = poz[c].pop(sym)
            brut = notional * s * (pret / intr - 1)
            if c in CU_LIMITA:
                cost = notional * (COST_LIMITA + (COST_LIMITA if cum == "țintă" else COST))
            else:
                cost = notional * 2 * COST
            cap[c] += brut - cost
            reg.execute("INSERT INTO vwap_tranzactii (carte, simbol, sens, ts_intrare, ts_iesire, intrare, iesire, notional, brut_usd, cost_usd, net_usd, cum, capital_dupa) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (c, sym, s, ts_i, ts, intr, pret, notional, brut, cost, brut - cost, cum, cap[c]))
            noi += 1

        minute = sorted({r[0] for rows in date.values() for r in rows})
        for ts in minute:
            activ = ts >= pana_la                       # minutele vechi doar refac starea (VWAP, închideri)
            zi = ts // ZI
            candidati = []
            for sym, rows in date.items():
                i = idx[sym]
                if i >= len(rows) or rows[i][0] != ts:
                    continue
                idx[sym] = i + 1
                _ts, o, h, l, c_, v = rows[i]
                o = o or c_; h = h or c_; l = l or c_
                p = st[sym]
                if p.zi != zi:
                    if activ and p.ultim:
                        for c in CARTI:
                            if sym in poz[c] and poz[c][sym][6] < zi:
                                inchide(c, sym, p.ultim, ts, "sfârșit de zi")
                    p.zi_noua(zi)
                if activ:
                    for c in CARTI:
                        if sym in poz[c]:
                            s, _intr, stop, tinta = poz[c][sym][:4]
                            if (l <= stop) if s > 0 else (h >= stop):
                                inchide(c, sym, stop, ts, "stop")
                            elif c in CU_LIMITA:                     # ținta e ordin limită: prețul trebuie să treacă de ea
                                if (h > tinta) if s > 0 else (l < tinta):
                                    inchide(c, sym, tinta, ts, "țintă")
                            elif (h >= tinta) if s > 0 else (l <= tinta):
                                inchide(c, sym, tinta, ts, "țintă")
                    for c in CU_LIMITA:
                        if sym not in ordine[c]:
                            continue
                        s, pret, pus, expira = ordine[c][sym]
                        if ts > expira or not p.sig:
                            del ordine[c][sym]                       # neexecutat la timp: anulat
                        elif ts > pus and ((l < pret) if s > 0 else (h > pret)):
                            del ordine[c][sym]
                            if sym not in poz[c] and len(poz[c]) < MAX_POZ and cap[c] > 0:
                                d_stop, d_tinta = K_STOP * p.sig, K_TINTA * p.sig
                                notional = min(cap[c], RISC * cap[c] / d_stop)
                                poz[c][sym] = [s, pret, pret * (1 - s * d_stop), pret * (1 + s * d_tinta), notional, ts, zi]
                                executate[c] += 1
                    if sym in de_intrat and p.sig:
                        s0, _dist = de_intrat[sym]
                        for c in ("clip", "invers"):
                            if sym in poz[c] or len(poz[c]) >= MAX_POZ or cap[c] <= 0:
                                continue
                            s = s0 if c == "clip" else -s0
                            d_stop, d_tinta = K_STOP * p.sig, K_TINTA * p.sig
                            notional = min(cap[c], RISC * cap[c] / d_stop)
                            poz[c][sym] = [s, o, o * (1 - s * d_stop), o * (1 + s * d_tinta), notional, ts, zi]
                if p.inch:
                    p.rets.append(c_ / p.inch[-1] - 1)
                p.pv += (h + l + c_) / 3 * (v or 0.0); p.vv += (v or 0.0); p.inch.append(c_); p.ultim = c_
                if ts >= pana_la - MIN and p.sig and p.vv > 0 and len(p.inch) > 60 and (ts // MIN) % 30 == 29:
                    vwap = p.pv / p.vv; vechi = p.inch[-61]
                    s = 1 if (c_ > vwap and c_ > vechi) else (-1 if (c_ < vwap and c_ < vechi) else 0)
                    if s:
                        candidati.append((abs(c_ / vwap - 1) / p.sig, sym, s, c_))
            alesi = sorted(candidati, reverse=True)[:MAX_POZ]
            de_intrat = {sym: (s, dist) for dist, sym, s, _c in alesi}   # valabil numai pentru minutul următor
            if activ:
                for _dist, sym, s, pret in alesi:
                    for c, semn in CU_LIMITA.items():
                        if sym not in poz[c] and sym not in ordine[c] and len(poz[c]) + len(ordine[c]) < MAX_POZ:
                            ordine[c][sym] = [s * semn, pret, ts, ts + VALABIL_MIN * MIN]
                            puse[c] += 1
        reg.execute("DELETE FROM vwap_pozitii")
        for c in CARTI:
            for sym, (s, intr, stop, tinta, notional, ts_i, zi) in poz[c].items():
                reg.execute("INSERT INTO vwap_pozitii VALUES (?,?,?,?,?,?,?,?,?)", (c, sym, s, intr, stop, tinta, notional, ts_i, zi))
            reg.execute("INSERT OR REPLACE INTO vwap_meta VALUES (?, ?)", (f"capital_{c}", repr(cap[c])))
        reg.execute("DELETE FROM vwap_ordine")
        for c in CU_LIMITA:
            for sym, (s, pret, pus, expira) in ordine[c].items():
                reg.execute("INSERT INTO vwap_ordine VALUES (?,?,?,?,?,?)", (c, sym, s, pret, pus, expira))
            reg.execute("INSERT OR REPLACE INTO vwap_meta VALUES (?, ?)", (f"{c}_puse", str(puse[c])))
            reg.execute("INSERT OR REPLACE INTO vwap_meta VALUES (?, ?)", (f"{c}_executate", str(executate[c])))
        reg.execute("INSERT OR REPLACE INTO vwap_meta VALUES ('pana_la', ?)", (str(limita),))
        reg.execute("INSERT OR REPLACE INTO vwap_meta VALUES ('piete', ?)", (str(len(date)),))
        reg.commit()
        return {"tranzactii_noi": noi}
    finally:
        reg.close()


def rezumat(cale_registru) -> dict:
    reg = sqlite3.connect(str(cale_registru), timeout=30)
    try:
        reg.executescript(_SCHEMA)
        meta = dict(reg.execute("SELECT cheie, valoare FROM vwap_meta").fetchall())
        out = {"versiune": VERSIUNE, "pornit": int(meta["pornit_ms"]) / 1000 if "pornit_ms" in meta else None,
               "pana_la": int(meta["pana_la"]) / 1000 if "pana_la" in meta else None, "piete": int(meta.get("piete", 0) or 0),
               "capital_initial": CAPITAL, "cost_pb": COST * 1e4, "cost_limita_pb": COST_LIMITA * 1e4, "max_pozitii": MAX_POZ,
               "valabil_min": VALABIL_MIN, "limita_puse": int(meta.get("limita_puse", 0) or 0),
               "limita_executate": int(meta.get("limita_executate", 0) or 0),
               "limita_in_asteptare": reg.execute("SELECT COUNT(*) FROM vwap_ordine").fetchone()[0], "carti": []}
        for c in CARTI:
            r = reg.execute("SELECT simbol, sens, ts_intrare, ts_iesire, intrare, iesire, notional, brut_usd, cost_usd, net_usd, cum FROM vwap_tranzactii WHERE carte = ? ORDER BY id", (c,)).fetchall()
            cap = float(meta.get(f"capital_{c}", CAPITAL))
            n = len(r)
            castig = [x[9] for x in r if x[9] > 0]; pierd = [x[9] for x in r if x[9] <= 0]
            pe_zi: dict[int, float] = {}
            for x in r:
                pe_zi[x[3] // ZI] = pe_zi.get(x[3] // ZI, 0.0) + x[9]
            z = list(pe_zi.values()); nz = len(z)
            m = sum(z) / nz if nz else 0.0
            sd = math.sqrt(sum((v - m) ** 2 for v in z) / (nz - 1)) if nz > 1 else 0.0
            t = m / (sd / math.sqrt(nz)) if nz >= 5 and sd > 0 else None
            out["carti"].append({
                "id": c, "nume": NUME[c], "capital": round(cap, 2), "total_pct": round(100 * (cap / CAPITAL - 1), 2),
                "tranzactii": n, "castigate": len(castig), "castigate_pct": round(100 * len(castig) / n, 1) if n else None,
                "castig_mediu_usd": round(sum(castig) / len(castig), 2) if castig else None,
                "pierdere_medie_usd": round(sum(pierd) / len(pierd), 2) if pierd else None,
                "brut_usd": round(sum(x[7] for x in r), 2), "cost_usd": round(sum(x[8] for x in r), 2), "net_usd": round(sum(x[9] for x in r), 2),
                "ordine_puse": int(meta.get(f"{c}_puse", 0) or 0) if c in CU_LIMITA else None,
                "ordine_executate": int(meta.get(f"{c}_executate", 0) or 0) if c in CU_LIMITA else None,
                "zile": nz, "scor_t": round(t, 2) if t is not None else None, "dovedit": bool(n >= 200 and nz >= 20 and t is not None and t >= 2.0),
                "deschise": [{"simbol": sym, "sens": s, "intrare": intr, "stop": stop, "tinta": tinta, "usd": round(notional, 2), "ts": ts_i / 1000}
                             for sym, s, intr, stop, tinta, notional, ts_i in reg.execute(
                                 "SELECT simbol, sens, intrare, stop, tinta, notional, ts_intrare FROM vwap_pozitii WHERE carte = ? ORDER BY ts_intrare", (c,))],
                "ultimele": [{"simbol": x[0], "sens": x[1], "ts": x[3] / 1000, "usd": round(x[6], 2), "brut_usd": round(x[7], 2),
                              "net_usd": round(x[9], 2), "cum": x[10]} for x in r[-8:][::-1]]})
        return out
    finally:
        reg.close()


_cache: dict = {"t": 0.0, "d": None, "fir": None, "eroare": None}
_pornire = threading.Lock()


def raspuns(cale_memorie, data_dir) -> dict:
    """Pentru pagină: întoarce imediat ultimul rezumat; aducerea la zi rulează în fundal, cel mult o dată la 2 minute."""
    cale_registru = Path(data_dir) / "vwap_m39.db"
    with _pornire:
        f = _cache["fir"]
        if time.time() - _cache["t"] >= 120 and (f is None or not f.is_alive()):
            def lucru():
                try:
                    pas(cale_memorie, cale_registru)
                    _cache["d"] = rezumat(cale_registru)
                    _cache["eroare"] = None
                except Exception as ex:  # noqa: BLE001
                    _cache["eroare"] = str(ex)[:200]
            _cache["t"] = time.time()
            _cache["fir"] = threading.Thread(target=lucru, name="vwap-m39", daemon=True)
            _cache["fir"].start()
    d = _cache["d"]
    if d is None:
        return {"se_calculeaza": True, "eroare": _cache["eroare"]}
    return dict(d, eroare=_cache["eroare"])
