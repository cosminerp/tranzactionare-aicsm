"""M42 — încasarea finanțării, registru prospectiv separat (numai simulare, nu trimite niciun ordin).

De unde vine (studiul din 21.12.2026, cercetare/strategii/): pe 6,5 luni de istoric al stației, singurul câștig care a ținut și
pe creștere (iun.–oct., piața +43%), și pe prăbușire (oct.–dec., piața −48%) a fost finanțarea încasată de partea mai puțin
aglomerată a contractelor perpetue: ~0,2% pe zi înainte de cost, prețul ≈ 0. Cu ieșire numai când avantajul dispare de tot
(histerezis), după cost: +0,11%/zi pe descoperire (t 1,35) și +0,05%/zi pe perioada nevăzută (t 0,44). Pe plus în ambele,
statistic NEDOVEDIT — de aceea registrul numără numai zilele de DUPĂ pornire, iar un rând scris nu se mai schimbă.

Regulile (fixate înainte de prima zi înregistrată):
  histerezis : la închiderea zilei, piețele se ordonează după finanțarea medie a zilei; SHORT intră în primele 10% (longurile
               plătesc), LONG în ultimele 10% (shorturile plătesc); poziția iese abia când piața părăsește primele / ultimele 30%
  zilnic     : martor fără histerezis — SHORT primele 20%, LONG ultimele 20%, refăcut în fiecare zi (aceeași idee, rotație mare)
  numerar    : martor fără poziții
Ponderi egale; suma mărimilor = capitalul de test. Costul fiecărei piețe = 2×5 pb comision + 2×3 pb alunecare + spreadul ei median
pe cele 14 zile dinainte, plătit pe suma schimbată (jumătate la intrare, jumătate la ieșire). Finanțarea se încasează / plătește
oră cu oră (LONG plătește rata pozitivă). Piețele fără preț, finanțare sau spread măsurat nu intră (nu se ghicește costul).
O zi se calculează numai din date de dinaintea ei (ponderile) și din ziua ei (prețul de închidere și ratele orare)."""
from __future__ import annotations

import json
import math
import sqlite3
import statistics
import threading
import time
from collections import defaultdict
from pathlib import Path

VERSIUNE = "finantare-m42-1"
ZI = 86_400_000
H = 3_600_000
CAPITAL = 10_000.0
COST_FIX = 0.0016                    # 2×5 pb comision + 2×3 pb alunecare, dus-întors
ZILE_SPREAD = 14
STRATEGII = ("histerezis", "zilnic", "numerar")
NUME = {"histerezis": "Încasează finanțarea (iese numai când avantajul dispare)",
        "zilnic": "Martor: aceeași idee, refăcută zilnic", "numerar": "Martor: numerar"}
_SCHEMA = """
CREATE TABLE IF NOT EXISTS fin_zile (strategie TEXT, zi INTEGER, capital REAL, pnl REAL, pret REAL, finantare REAL, cost REAL,
  piete INTEGER, lung INTEGER, scurt INTEGER, inregistrat REAL, PRIMARY KEY (strategie, zi));
CREATE TABLE IF NOT EXISTS fin_ponderi (strategie TEXT, zi INTEGER, ponderi TEXT, PRIMARY KEY (strategie, zi));
CREATE TABLE IF NOT EXISTS fin_meta (cheie TEXT PRIMARY KEY, valoare TEXT);
"""


def _rang(valori: dict[str, float]) -> dict[str, float]:
    """Rangul procentual (0 … 1] al fiecărei piețe; egalitățile primesc rangul mediu."""
    s = sorted(valori.items(), key=lambda kv: kv[1]); n = len(s); out = {}; i = 0
    while i < n:
        j = i
        while j + 1 < n and s[j + 1][1] == s[i][1]: j += 1
        r = ((i + 1) + (j + 1)) / 2 / n
        for k in range(i, j + 1): out[s[k][0]] = r
        i = j + 1
    return out


def decide(strategie: str, fin_medie: dict[str, float], anterior: dict[str, float]) -> dict[str, float]:
    """Ponderile pentru ziua următoare, din finanțarea medie a zilei încheiate și pozițiile de până acum."""
    if strategie == "numerar" or not fin_medie: return {}
    r = _rang(fin_medie); semn = {}
    if strategie == "zilnic":
        for s, x in r.items():
            if x >= 0.8: semn[s] = -1
            elif x <= 0.2: semn[s] = 1
    else:
        for s, x in r.items():
            cur = 1 if anterior.get(s, 0) > 0 else -1 if anterior.get(s, 0) < 0 else 0
            if cur == -1 and x < 0.7: cur = 0
            if cur == 1 and x > 0.3: cur = 0
            if x >= 0.9: cur = -1
            elif x <= 0.1: cur = 1
            if cur: semn[s] = cur
    n = len(semn)
    return {s: v / n for s, v in semn.items()} if n else {}


def _date(cit, de_la_zi: int, pana_la_zi: int):
    """Închiderile zilnice, ratele orare și spreadurile pentru zilele [de_la_zi − 15, pana_la_zi)."""
    z0 = de_la_zi - ZILE_SPREAD - 1
    inch = defaultdict(dict)
    for s, zi, c, _ in cit.execute("SELECT symbol, ts / 86400000 AS zi, c, MAX(ts) FROM candles WHERE c > 0 AND ts >= ? AND ts < ? GROUP BY symbol, zi",
                                   (z0 * ZI, pana_la_zi * ZI)):
        inch[s][int(zi)] = float(c)
    fin = defaultdict(lambda: defaultdict(dict))
    for s, ts, r in cit.execute("SELECT symbol, ts, rate FROM funding WHERE rate IS NOT NULL AND ts >= ? AND ts < ?", (z0 * ZI, pana_la_zi * ZI)):
        fin[int(ts) // ZI][s][int(ts)] = float(r)
    spr = defaultdict(lambda: defaultdict(list))
    try:
        for s, ts, sp in cit.execute("SELECT symbol, ts, spread FROM spread_istoric WHERE spread > 0 AND spread < 0.5 AND ts >= ? AND ts < ?",
                                     (z0 * ZI, pana_la_zi * ZI)):
            spr[int(ts) // ZI][s].append(float(sp))
    except sqlite3.Error:
        pass
    return inch, fin, spr


def _cost(spr, zi: int) -> dict[str, float]:
    """Costul dus-întors al fiecărei piețe pentru ziua `zi`: spreadul median din cele 14 zile dinainte + partea fixă."""
    v = defaultdict(list)
    for z in range(zi - ZILE_SPREAD, zi):
        for s, xs in spr.get(z, {}).items(): v[s].extend(xs)
    return {s: COST_FIX + statistics.median(xs) for s, xs in v.items() if xs}


def _fin_medie(fin, inch, cost, zi: int) -> dict[str, float]:
    """Finanțarea medie orară a zilei `zi`, numai pentru piețele cu preț la închiderea ei și cost cunoscut."""
    out = {}
    for s, ore in fin.get(zi, {}).items():
        if len(ore) >= 12 and inch.get(s, {}).get(zi) and s in cost:
            out[s] = sum(ore.values()) / len(ore)
    return out


def pas(cale_memorie, cale_registru, acum_ms: int | None = None) -> dict:
    """Aduce registrul la zi. Idempotent: zilele deja scrise nu se ating."""
    acum_ms = int(time.time() * 1000) if acum_ms is None else int(acum_ms)
    azi = acum_ms // ZI
    reg = sqlite3.connect(str(cale_registru), timeout=30)
    try:
        reg.executescript(_SCHEMA)
        meta = dict(reg.execute("SELECT cheie, valoare FROM fin_meta").fetchall())
        if "prima_zi" not in meta:                       # prima zi numărată: ziua în curs la pornire; nimic retroactiv
            reg.executemany("INSERT INTO fin_meta VALUES (?,?)", [("prima_zi", str(azi)), ("versiune", VERSIUNE), ("pornit", str(acum_ms / 1000))])
            reg.commit(); meta["prima_zi"] = str(azi)
        prima = int(meta["prima_zi"])
        ultima = reg.execute("SELECT MAX(zi) FROM fin_zile").fetchone()[0]
        de_scris = list(range(prima if ultima is None else int(ultima) + 1, azi))
        are_azi = reg.execute("SELECT COUNT(*) FROM fin_ponderi WHERE zi = ?", (azi,)).fetchone()[0]
        if not de_scris and are_azi:
            return {"scrise": 0, "prima_zi": prima}
        cit = sqlite3.connect(f"file:{Path(cale_memorie).as_posix()}?mode=ro", uri=True, timeout=60)
        try:
            cit.execute("PRAGMA query_only=ON")
            inch, fin, spr = _date(cit, min(de_scris + [azi]), azi)
        finally:
            cit.close()
        def ponderi(k, zi):
            """Ponderile valabile în ziua `zi` (hotărâte la închiderea zilei zi−1); se scriu o singură dată."""
            r = reg.execute("SELECT ponderi FROM fin_ponderi WHERE strategie = ? AND zi = ?", (k, zi)).fetchone()
            if r: return json.loads(r[0])
            ant = reg.execute("SELECT ponderi FROM fin_ponderi WHERE strategie = ? AND zi = ?", (k, zi - 1)).fetchone()
            p = decide(k, _fin_medie(fin, inch, _cost(spr, zi - 1), zi - 1), json.loads(ant[0]) if ant else {})
            reg.execute("INSERT OR IGNORE INTO fin_ponderi VALUES (?,?,?)", (k, zi, json.dumps(p)))
            return p
        cap = {k: CAPITAL for k in STRATEGII}
        for k, cp in reg.execute("SELECT strategie, capital FROM fin_zile WHERE zi = (SELECT MAX(zi) FROM fin_zile)"):
            cap[k] = float(cp)
        scrise = 0
        for z in de_scris:
            cost = _cost(spr, z)
            for k in STRATEGII:
                w = ponderi(k, z)
                ant = reg.execute("SELECT ponderi FROM fin_ponderi WHERE strategie = ? AND zi = ?", (k, z - 1)).fetchone()
                w0 = json.loads(ant[0]) if ant else {}
                pret = fn = cst = 0.0; lung = scurt = 0
                for s in set(w) | set(w0):
                    x, x0 = w.get(s, 0.0), w0.get(s, 0.0)
                    cst += abs(x - x0) * cost.get(s, COST_FIX + 0.005) / 2
                    p0, p1 = inch.get(s, {}).get(z - 1), inch.get(s, {}).get(z)
                    if x and p0 and p1: pret += x * (p1 / p0 - 1)
                    if x: fn -= x * sum(fin.get(z, {}).get(s, {}).values())
                    lung += x > 0; scurt += x < 0
                pnl = cap[k] * (pret + fn - cst)
                cap[k] += pnl
                reg.execute("INSERT OR IGNORE INTO fin_zile VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (k, z, cap[k], pnl, cap[k] * pret, cap[k] * fn, cap[k] * cst, len(w), lung, scurt, time.time()))
            scrise += 1
        for k in STRATEGII:                              # pozițiile de azi (hotărâte la închiderea de ieri), pentru pagină
            ponderi(k, azi)
        reg.commit()
        return {"scrise": scrise, "prima_zi": prima}
    finally:
        reg.close()


def rezumat(cale_registru) -> dict:
    reg = sqlite3.connect(str(cale_registru), timeout=30)
    try:
        reg.executescript(_SCHEMA)
        meta = dict(reg.execute("SELECT cheie, valoare FROM fin_meta").fetchall())
        out = {"versiune": VERSIUNE, "prima_zi": int(meta["prima_zi"]) * 86400 if "prima_zi" in meta else None,
               "capital_initial": CAPITAL, "cost_fix_pb": COST_FIX * 1e4, "strategii": []}
        for k in STRATEGII:
            r = reg.execute("SELECT zi, capital, pnl, pret, finantare, cost FROM fin_zile WHERE strategie = ? ORDER BY zi", (k,)).fetchall()
            pj = reg.execute("SELECT zi, ponderi FROM fin_ponderi WHERE strategie = ? ORDER BY zi DESC LIMIT 1", (k,)).fetchone()
            pond = json.loads(pj[1]) if pj else {}
            v = [x[2] / CAPITAL for x in r]; n = len(v)
            m = sum(v) / n if n else 0.0
            sd = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1)) if n > 1 else 0.0
            cap = r[-1][1] if r else CAPITAL
            out["strategii"].append({
                "id": k, "nume": NUME[k], "zile": n, "capital": round(cap, 2), "total_pct": round(100 * (cap / CAPITAL - 1), 2),
                "pret_usd": round(sum(x[3] for x in r), 2), "finantare_usd": round(sum(x[4] for x in r), 2), "cost_usd": round(sum(x[5] for x in r), 2),
                "ultima_zi_usd": round(r[-1][2], 2) if r else None, "zile_pe_plus": sum(x > 0 for x in v),
                "scor_t": round(m / (sd / math.sqrt(n)), 2) if n >= 5 and sd > 0 else None,
                "dovedit": bool(n >= 60 and sd > 0 and m / (sd / math.sqrt(n)) >= 2.0),
                "pozitii": len(pond), "lung": sum(w > 0 for w in pond.values()), "scurt": sum(w < 0 for w in pond.values())})
        return out
    finally:
        reg.close()


_cache: dict = {"t": 0.0, "d": None, "fir": None, "eroare": None}
_pornire = threading.Lock()


def raspuns(cale_memorie, data_dir) -> dict:
    """Pentru pagină: întoarce imediat ultimul rezumat; aducerea la zi rulează în fundal, cel mult o dată la 10 minute."""
    cale_registru = Path(data_dir) / "finantare_m42.db"
    with _pornire:
        f = _cache["fir"]
        if time.time() - _cache["t"] >= 600 and (f is None or not f.is_alive()):
            def lucru():
                try:
                    pas(cale_memorie, cale_registru)
                    _cache["d"] = rezumat(cale_registru)
                    _cache["eroare"] = None
                except Exception as ex:  # noqa: BLE001
                    _cache["eroare"] = str(ex)[:200]
            _cache["t"] = time.time()
            _cache["fir"] = threading.Thread(target=lucru, name="finantare-m42", daemon=True)
            _cache["fir"].start()
    d = _cache["d"]
    if d is None:
        return {"se_calculeaza": True, "eroare": _cache["eroare"]}
    return dict(d, eroare=_cache["eroare"])
