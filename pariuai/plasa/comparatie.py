"""Simulatorul studiului pe tranzacțiile zilelor live, din înregistrare, ca să se vadă dacă umplerile live seamănă cu ce promitea studiul.

Pentru fiecare zi încheiată: aceleași piețe, aceeași lățime, același spread obișnuit și aceeași abatere pe care le-a folosit contul; numai tranzacțiile din timpul în care și proba
avea date bune. Rezultatele stau în `simulator.db`, separat de registrul probei, ca să nu se încurce scrierile."""
from __future__ import annotations

import json
import math
import sqlite3
from bisect import bisect_right
from pathlib import Path

from .inregistrare import PRIN_REGISTRU, citeste
from .piata_vie import S_MINIM
from .simulator_studiu import StareSim, simuleaza, valuri

SCHEMA = """
CREATE TABLE IF NOT EXISTS sim_umpleri (zi TEXT, piata TEXT, t INTEGER, sens INTEGER, fel INTEGER, inchide INTEGER, pret REAL, cant REAL, usd REAL);
CREATE INDEX IF NOT EXISTS sim_umpleri_zi ON sim_umpleri (zi, piata);
CREATE TABLE IF NOT EXISTS sim_zile (zi TEXT NOT NULL, piata TEXT NOT NULL, k REAL, net REAL, umpleri INTEGER, rulaj REAL, PRIMARY KEY (zi, piata)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS sim_stare (piata TEXT PRIMARY KEY, date TEXT);
"""
MIN = 60000


def deschide(dosar, nr: int = 1):
    """nr = a câta numărătoare a probei; fiecare are fișierul ei, cel vechi rămâne pe disc."""
    c = sqlite3.connect(str(Path(dosar) / ("simulator.db" if nr == 1 else f"simulator_{nr}.db")), timeout=30, isolation_level=None)
    c.executescript(SCHEMA)
    return c


def aduna(fisiere, de_la: int = 0) -> dict:
    """Din înregistrarea unei zile, pe piață: tranzacțiile din timpul cu date bune și, la fiecare minut, marcajul, reperul Binance și rata de finanțare.
    `de_la` (ms): începutul numărătorii; tranzacțiile dinainte nu intră, fiindcă nici contul nu le-a avut."""
    o: dict = {}
    for f in fisiere:
        for e in citeste(f):
            fel, t, pf = e[0], e[1], e[2]
            x = o.get(pf)
            if x is None:
                x = o[pf] = {"tr": [], "min": {}, "mk": 0.0, "bi": 0.0, "rata": 0.0, "bun": True}
            if fel == "Q":
                continue
            m = t // MIN
            if m not in x["min"]:
                x["min"][m] = (x["mk"], x["bi"], x["rata"])  # ce se știa la începutul minutului
            if fel == "T":
                _f, _t, _pf, parte, P, q, lag, tip = e
                if x["bun"] and tip in PRIN_REGISTRU and x["mk"] > 0 and t >= de_la:
                    x["tr"].append((t - lag, parte, P, q, x["mk"]))
            elif fel == "M":
                x["mk"], x["rata"] = e[3], e[4]
            elif fel == "B":
                x["bi"] = e[3]
            elif fel == "N":
                x["bun"] = bool(e[3])
            elif fel == "A":
                x["mk"], x["bi"], x["rata"], x["bun"] = e[5] or x["mk"], e[6] or x["bi"], e[7], bool(e[8])
    for x in o.values():
        x["tr"].sort(key=lambda a: a[0])
    return o


def minute_zi(x, zi0, marimi, k, cu_binance, activ):
    """Rândurile pe minut pentru simulator. marimi: [(t s, S, sigma, pe dinafară)] în ordine."""
    T = [m[0] for m in marimi]
    o, v, b, r, ant = [], 0.0, 0.0, 0.0, None
    prim = min(x["min"], default=0)
    linii = []
    for i in range(1441):
        m = zi0 // MIN + i
        if m in x["min"]:
            v, b, r = x["min"][m]
        linii.append((m * MIN, v if m >= prim else 0.0, b, r))
    for i in range(1440):
        t, v, b, r = linii[i]
        j = bisect_right(T, t // 1000) - 1
        S, sg, afara = marimi[j][1:4] if j >= 0 else (0.0, None, 0)
        w = min(max(5.0, S / 2 + k * sg), 400.0) if activ and not afara and sg and S and S >= S_MINIM and v > 0 else 0.0
        ref = b if cu_binance and b else v
        soc = 0
        if ant and ref and sg:
            rd = abs(1e4 * math.log(ref / ant))
            soc = int(rd > 4 * sg and rd > 5)
        ant = ref or ant
        o.append((t, v, w, (S or 0.0) / 2 or 30.0, 1 - soc, r if t % 3600000 == 0 else 0.0, linii[i + 1][1] or v))
    return o


def ziua(dosar, zi: str, reg, c=None, de_la: int = 0) -> dict:
    """Rulează simulatorul pe o zi încheiată. reg = legătura de citire la plasa.db. Întoarce {piata: net}."""
    import calendar
    import time
    dosar = Path(dosar)
    fis = sorted((dosar / "flux" / zi).glob("*.txt.gz"))
    if not fis:
        return {}
    gata = c is None
    c = c or deschide(dosar)
    zi0 = calendar.timegm(time.strptime(zi, "%Y-%m-%d")) * 1000
    alese = {r[0]: r[1] for r in reg.execute("SELECT piata, k FROM alegeri WHERE zi=? AND activ=1", (zi,))}
    aco = {r[0]: (r[1], r[2]) for r in reg.execute("SELECT piata, adv, reper FROM acoperire WHERE zi=?", (zi,))}
    pasi = {r[0]: r[1] for r in reg.execute("SELECT piata, pas FROM pasi")}
    mar: dict = {}
    for t, pf, S, sg, afara in reg.execute("SELECT t, piata, S, sigma, afara FROM marimi WHERE t>=? AND t<? ORDER BY t", (zi0 // 1000 - 900, zi0 // 1000 + 86400)):
        mar.setdefault(pf, []).append((t, S, sg, afara))
    stari = {pf: json.loads(d) for pf, d in c.execute("SELECT piata, date FROM sim_stare")}
    X, net, R, Z, G = aduna(fis, de_la), {}, [], [], []
    for pf, x in X.items():
        if pf not in alese and not (stari.get(pf) or {}).get("pos"):
            continue
        d = stari.get(pf) or {}
        coada = [tuple(v) for v in d.pop("coada", ())]       # ultimele tranzacții de ieri: marcajul de acum o secundă la primele tranzacții de azi
        s = StareSim(d)
        k = alese.get(pf) or 1.0
        adv, reper = aco.get(pf, (0.0, "M"))
        tr = valuri(x["tr"])
        zile, U = simuleaza(s, coada + tr, minute_zi(x, zi0, mar.get(pf) or [], k, reper == "B", pf in alese), pasi[pf], adv or 0.0)
        net[pf] = zile[0] if zile else 0.0
        R += [(zi, pf, int(t), sens, fel, inch, pret, q, pret * q) for t, sens, fel, pret, q, inch in U]
        Z.append((zi, pf, k, net[pf], len(U), sum(u[3] * u[4] for u in U)))
        G.append((pf, json.dumps({**s.dict(), "coada": tr[-60:]})))
    c.execute("BEGIN IMMEDIATE")
    c.execute("DELETE FROM sim_umpleri WHERE zi=?", (zi,))
    c.executemany("INSERT INTO sim_umpleri VALUES (?,?,?,?,?,?,?,?,?)", R)
    c.executemany("INSERT OR REPLACE INTO sim_zile VALUES (?,?,?,?,?,?)", Z)
    c.executemany("INSERT OR REPLACE INTO sim_stare VALUES (?,?)", G)
    c.execute("COMMIT")
    if gata:
        c.close()
    return net


def asemanare(reg, sim, zile: list, cont="cont", fereastra_ms=10000) -> dict:
    """Compară intrările contului cu cele ale simulatorului, pe aceleași zile și piețe."""
    if not zile:
        return {}
    q = ",".join("?" * len(zile))
    A = [r[0] for r in sim.execute(f"SELECT DISTINCT zi || piata FROM sim_zile WHERE zi IN ({q})", zile)]
    if not A:
        return {}
    pe = set(A)
    import time
    zi = lambda t: time.strftime("%Y-%m-%d", time.gmtime(t // 1000))
    L, S = {}, {}
    n_l = n_s = 0
    usd_l = usd_s = 0.0
    for pf, t, sens, usd in reg.execute("SELECT piata, t, sens, usd FROM umpleri WHERE cont=? AND inchide=0 ORDER BY t", (cont,)):
        if zi(t) + pf in pe:
            L.setdefault((pf, sens), []).append(t)
            n_l, usd_l = n_l + 1, usd_l + usd
    gasit = 0.0
    for pf, t, sens, usd in sim.execute(f"SELECT piata, t, sens, usd FROM sim_umpleri WHERE inchide=0 AND zi IN ({q}) ORDER BY t", zile):
        n_s, usd_s = n_s + 1, usd_s + usd
        T = L.get((pf, sens)) or []
        i = bisect_right(T, t - fereastra_ms)
        gasit += usd if i < len(T) and T[i] <= t + fereastra_ms else 0.0
    net_s, rul_s = sim.execute(f"SELECT COALESCE(SUM(net),0), COALESCE(SUM(rulaj),0) FROM sim_zile WHERE zi IN ({q})", zile).fetchone()
    net_l, rul_l = reg.execute(f"SELECT COALESCE(SUM(net),0), COALESCE(SUM(rulaj),0) FROM zile WHERE cont=? AND zi IN ({q})", (cont, *zile)).fetchone()
    imp = lambda a, b: round(a / b, 3) if b else None
    return {"zile": len(zile), "intrari_live": n_l, "intrari_simulator": n_s, "suma_live_usd": round(usd_l, 2), "suma_simulator_usd": round(usd_s, 2), "raport_suma": imp(usd_l, usd_s),
            "regasite_live": imp(gasit, usd_s), "net_live_usd": round(net_l, 2), "net_simulator_usd": round(net_s, 2), "raport_net": imp(net_l, net_s) if net_s > 0 else None,
            "pb_pe_usd_live": imp(1e4 * net_l, rul_l), "pb_pe_usd_simulator": imp(1e4 * net_s, rul_s)}
