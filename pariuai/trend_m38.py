"""M38 — portofoliul de trend, registru prospectiv separat (numai simulare, nu trimite niciun ordin).

Regulile sunt cele folosite de fondurile sistematice de trend și au fost fixate la 19.12.2026, ÎNAINTE de prima zi înregistrată:
  canal  : prețul iese peste maximul / sub minimul ultimelor 20 de zile → LONG / SHORT, păstrat până la ieșirea opusă
  medii  : media exponențială pe 8 zile peste / sub cea pe 32 de zile
  m14    : semnul randamentului pe 14 zile
  trend  : media celor trei (−1 … +1) — strategia urmărită
  long   : martor „mereu LONG”;   numerar: martor fără poziții
Mărimea: invers proporțională cu volatilitatea pe 20 de zile (risc egal pe piață), plafonată la 2; fiecare strategie ține tot
capitalul virtual în poziții (suma mărimilor = capitalul). Costul: 12,5 pb din suma schimbată la fiecare modificare de poziție. Finanțarea nu este inclusă.

Pe istoricul stației (6.06–18.12.2026, 168 de piețe, 135 de zile de probă) regulile au dat +13…+19 pb pe zi după cost, cu scor
statistic sub 2: promițător, nedovedit. De aceea registrul numără numai zilele de DUPĂ pornire, iar un rând scris nu se mai
schimbă. O zi se calculează numai din închideri de dinaintea ei (ponderile) și din închiderea ei (rezultatul)."""
from __future__ import annotations

import json
import math
import sqlite3
import threading
import time
from collections import defaultdict
from pathlib import Path

VERSIUNE = "trend-m38-2"
ZI = 86_400_000
COST = 0.00125
TINTA = 0.02
CAPITAL = 10_000.0
MIN_ZILE = 60
STRATEGII = ("trend", "canal", "medii", "m14", "long", "numerar")
NUME = {"trend": "Trend combinat", "canal": "Ieșire din canalul de 20 de zile", "medii": "Medii 8/32 zile",
        "m14": "Randament pe 14 zile", "long": "Martor: mereu LONG", "numerar": "Martor: numerar"}
_SCHEMA = """
CREATE TABLE IF NOT EXISTS trend_zile (strategie TEXT, zi INTEGER, capital REAL, pnl REAL, cost REAL, expunere REAL,
  piete INTEGER, lung INTEGER, scurt INTEGER, inregistrat REAL, PRIMARY KEY (strategie, zi));
CREATE TABLE IF NOT EXISTS trend_ponderi (strategie TEXT PRIMARY KEY, zi INTEGER, ponderi TEXT);
CREATE TABLE IF NOT EXISTS trend_meta (cheie TEXT PRIMARY KEY, valoare TEXT);
"""


def inchideri_zilnice(con_citire, pana_la_zi: int) -> tuple[list[int], dict[str, list]]:
    """Ultima închidere orară a fiecărei zile UTC, pentru zilele < pana_la_zi (ziua în curs nu e încheiată)."""
    d = defaultdict(dict)
    # Gruparea se face în SQLite (în C, fără să țină firele aplicației în loc): pe stație tabelul are milioane de lumânări,
    # iar citirea rând cu rând în Python dura zeci de minute. Cu MAX(ts), SQLite întoarce închiderea din ultimul rând al zilei.
    for sym, zi, c, _ in con_citire.execute(
            "SELECT symbol, ts / 86400000 AS zi, c, MAX(ts) FROM candles WHERE c > 0 AND ts < ? GROUP BY symbol, zi",
            (int(pana_la_zi) * ZI,)):
        d[sym][int(zi)] = float(c)
    zile = sorted({z for v in d.values() for z in v})
    return zile, {s: [v.get(z) for z in zile] for s, v in d.items()}


def _ewma(v, n):
    a = 2 / (n + 1); out = []; m = None
    for x in v:
        m = x if m is None else a * x + (1 - a) * m
        out.append(m)
    return out


def semnale(q: list[float], t: int) -> dict | None:
    """Semnalele la sfârșitul zilei cu indicele t, numai din q[:t+1]. q fără goluri."""
    if t < 32:
        return None
    canal = 0
    for i in range(20, t + 1):
        sus, jos = max(q[i - 20:i]), min(q[i - 20:i])
        canal = 1 if q[i] > sus else -1 if q[i] < jos else canal
    e8, e32 = _ewma(q[:t + 1], 8)[-1], _ewma(q[:t + 1], 32)[-1]
    medii = 1 if e8 > e32 else -1
    m14 = 1 if q[t] > q[t - 14] else -1 if q[t] < q[t - 14] else 0
    return {"canal": canal, "medii": medii, "m14": m14, "trend": (canal + medii + m14) / 3, "long": 1, "numerar": 0}


def ponderi_la(zile: list[int], serii: dict[str, list], t: int) -> dict[str, dict[str, float]]:
    """Ponderea fiecărei piețe (parte din capital, cu semn) pentru ziua de după indicele t, pe fiecare strategie."""
    brute = {k: {} for k in STRATEGII}
    for sym, p in serii.items():
        if sum(x is not None for x in p[:t + 1]) < MIN_ZILE or p[t] is None:
            continue
        q = list(p[:t + 1])
        prim = next((i for i, x in enumerate(q) if x is not None), None)
        if prim is None or t - prim < 32:
            continue
        q = q[prim:]
        for i in range(1, len(q)):
            if q[i] is None:
                q[i] = q[i - 1]
        r = [q[i] / q[i - 1] - 1 for i in range(max(1, len(q) - 20), len(q))]
        if len(r) < 15:
            continue
        m = sum(r) / len(r)
        sd = math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1))
        s = semnale(q, len(q) - 1)
        if not s or sd <= 0:
            continue
        for k in STRATEGII:
            w = max(-2.0, min(2.0, s[k] * TINTA / sd))
            if w:
                brute[k][sym] = w
    # 19.12, decizia lui Cosmin, înainte de prima zi înregistrată: fiecare strategie ține TOT capitalul de test în poziții
    # (suma mărimilor = capitalul). Proporțiile dintre piețe rămân cele date de volatilitate; se schimbă numai scara.
    out = {}
    for k, v in brute.items():
        total = sum(abs(w) for w in v.values())
        out[k] = {sym: w / total for sym, w in v.items()} if total > 0 else {}
    return out


def pas(cale_memorie, cale_registru, acum_ms: int | None = None) -> dict:
    """Aduce registrul la zi. Idempotent: zilele deja scrise nu se ating. Întoarce un rezumat scurt."""
    acum_ms = int(time.time() * 1000) if acum_ms is None else int(acum_ms)
    azi = acum_ms // ZI
    reg = sqlite3.connect(str(cale_registru), timeout=30)
    try:
        reg.executescript(_SCHEMA)
        meta = dict(reg.execute("SELECT cheie, valoare FROM trend_meta").fetchall())
        if "prima_zi" not in meta:                       # prima zi numărată este cea în curs la pornire; nimic retroactiv
            reg.execute("INSERT INTO trend_meta VALUES ('prima_zi', ?)", (str(azi),))
            reg.execute("INSERT INTO trend_meta VALUES ('versiune', ?)", (VERSIUNE,))
            reg.execute("INSERT INTO trend_meta VALUES ('pornit', ?)", (str(acum_ms / 1000),))
            reg.commit()
            meta["prima_zi"] = str(azi)
        prima = int(meta["prima_zi"])
        ultima = reg.execute("SELECT MAX(zi) FROM trend_zile").fetchone()[0]
        are_ponderi = reg.execute("SELECT COUNT(*) FROM trend_ponderi").fetchone()[0]
        if meta.get("versiune") != VERSIUNE:             # regulile s-au schimbat: pozițiile afișate se refac; zilele scrise rămân
            reg.execute("INSERT OR REPLACE INTO trend_meta VALUES ('versiune', ?)", (VERSIUNE,))
            reg.execute("INSERT OR REPLACE INTO trend_meta VALUES (?, ?)",
                        (f"schimbare_{VERSIUNE}", json.dumps({"de_la": meta.get("versiune"), "zile_scrise_inainte": 0 if ultima is None else int(ultima) - prima + 1, "ts": acum_ms / 1000})))
            reg.commit()
            are_ponderi = 0
        de_scris = list(range(prima if ultima is None else int(ultima) + 1, azi))     # zile încheiate, nescrise
        if not de_scris and are_ponderi:
            return {"scrise": 0, "prima_zi": prima}
        cit = sqlite3.connect(f"file:{Path(cale_memorie).as_posix()}?mode=ro", uri=True, timeout=60)
        try:
            cit.execute("PRAGMA query_only=ON")
            zile, serii = inchideri_zilnice(cit, azi)
        finally:
            cit.close()
        if not zile:
            return {"scrise": 0, "prima_zi": prima, "eroare": "fără istoric de prețuri"}
        idx = {z: i for i, z in enumerate(zile)}
        cap = {k: CAPITAL for k in STRATEGII}
        vechi = {k: {} for k in STRATEGII}
        for k, cp in reg.execute("SELECT strategie, capital FROM trend_zile WHERE zi = (SELECT MAX(zi) FROM trend_zile)"):
            cap[k] = float(cp)
        for k, zi_p, js in reg.execute("SELECT strategie, zi, ponderi FROM trend_ponderi"):
            vechi[k] = json.loads(js)
        scrise = 0
        for z in de_scris:
            if z not in idx or (z - 1) not in idx:
                continue                                 # zi fără date: nu se inventează nimic
            t = idx[z - 1]
            pond = ponderi_la(zile, serii, t)            # hotărâte la închiderea zilei z−1
            for k in STRATEGII:
                brut = cost = expunere = 0.0
                lung = scurt = 0
                for sym in set(pond[k]) | set(vechi[k]):
                    w, w0 = pond[k].get(sym, 0.0), vechi[k].get(sym, 0.0)
                    cost += COST * abs(w - w0)
                    p = serii.get(sym)
                    if w and p and p[idx[z]] is not None and p[t] is not None:
                        brut += w * (p[idx[z]] / p[t] - 1)
                    expunere += abs(w)
                    lung += w > 0
                    scurt += w < 0
                pnl = cap[k] * (brut - cost)
                cap[k] += pnl
                reg.execute("INSERT OR IGNORE INTO trend_zile VALUES (?,?,?,?,?,?,?,?,?,?)",
                            (k, z, cap[k], pnl, cap[k] * cost, expunere, len(pond[k]), lung, scurt, time.time()))
                vechi[k] = pond[k]
            scrise += 1
        # ponderile pentru ziua în curs (hotărâte la ultima închidere), ca pagina să arate pozițiile de acum
        if (azi - 1) in idx:
            acum_p = ponderi_la(zile, serii, idx[azi - 1])
            for k in STRATEGII:
                reg.execute("INSERT OR REPLACE INTO trend_ponderi VALUES (?,?,?)", (k, azi, json.dumps(acum_p[k])))
        reg.commit()
        return {"scrise": scrise, "prima_zi": prima}
    finally:
        reg.close()


def rezumat(cale_registru) -> dict:
    reg = sqlite3.connect(str(cale_registru), timeout=30)
    try:
        reg.executescript(_SCHEMA)
        meta = dict(reg.execute("SELECT cheie, valoare FROM trend_meta").fetchall())
        out = {"versiune": VERSIUNE, "prima_zi": int(meta["prima_zi"]) * 86400 if "prima_zi" in meta else None,
               "capital_initial": CAPITAL, "cost_pb": COST * 1e4, "strategii": []}
        for k in STRATEGII:
            r = reg.execute("SELECT zi, capital, pnl FROM trend_zile WHERE strategie = ? ORDER BY zi", (k,)).fetchall()
            pj = reg.execute("SELECT zi, ponderi FROM trend_ponderi WHERE strategie = ?", (k,)).fetchone()
            pond = json.loads(pj[1]) if pj else {}
            v = [x[2] / CAPITAL for x in r]
            n = len(v)
            m = sum(v) / n if n else 0.0
            sd = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1)) if n > 1 else 0.0
            mari = sorted(pond.items(), key=lambda kv: -abs(kv[1]))[:6]
            out["strategii"].append({
                "id": k, "nume": NUME[k], "zile": n, "capital": round(r[-1][1], 2) if r else CAPITAL,
                "total_pct": round(100 * ((r[-1][1] if r else CAPITAL) / CAPITAL - 1), 2),
                "ultima_zi_usd": round(r[-1][2], 2) if r else None, "zile_pe_plus": sum(x > 0 for x in v),
                "scor_t": round(m / (sd / math.sqrt(n)), 2) if n >= 5 and sd > 0 else None,
                "dovedit": bool(n >= 60 and sd > 0 and m / (sd / math.sqrt(n)) >= 2.0),
                "pozitii": len(pond), "lung": sum(w > 0 for w in pond.values()), "scurt": sum(w < 0 for w in pond.values()),
                "expunere_usd": round(sum(abs(w) for w in pond.values()) * (r[-1][1] if r else CAPITAL), 2),
                "cele_mai_mari": [{"simbol": s, "sens": 1 if w > 0 else -1, "usd": round(abs(w) * (r[-1][1] if r else CAPITAL), 2)} for s, w in mari],
                "curba": [[x[0] * 86400, round(x[1], 2)] for x in r[-120:]]})
        return out
    finally:
        reg.close()


_cache: dict = {"t": 0.0, "d": None, "fir": None, "eroare": None}
_pornire = threading.Lock()


def raspuns(cale_memorie, data_dir) -> dict:
    """Pentru pagină: întoarce imediat ultimul rezumat; aducerea la zi rulează în fundal, cel mult o dată la 10 minute."""
    cale_registru = Path(data_dir) / "trend_m38.db"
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
            _cache["fir"] = threading.Thread(target=lucru, name="trend-m38", daemon=True)
            _cache["fir"].start()
    d = _cache["d"]
    if d is None:
        return {"se_calculeaza": True, "eroare": _cache["eroare"]}
    return dict(d, eroare=_cache["eroare"])
