"""Direcția lentă (cererea lui Cosmin, 23.12): trendul săptămânal pe cele mai lichide 40 de piețe Kraken, LONG și SHORT, cu bani virtuali.

Regula vine din testul pe tot istoricul (`cercetare/lent`, protocol fixat înainte de date) și NU se reglează aici:
  semnal  : media semnelor randamentului pe 2, 4, 8 și 16 săptămâni încheiate
  univers : minimum 26 de săptămâni de istoric, volum median pe 8 săptămâni ≥ 500.000 USD, primele 40 după volum
  mărime  : 1/N din capital, micșorată la volatilitatea săptămânală de 10%; expunere totală cel mult 1, fără levier
  moment  : o dată pe săptămână, după închiderea de joi 00:00 UTC; o săptămână nescrisă în 12 ore rămâne „ratată”, nu se reface
Intrarea și ieșirea se socotesc la cotația de atunci, cu jumătate de spread + 8 pb pe latură și finanțare presupusă de 10% pe an pe LONG.
Numai date publice de preț. Niciun ordin, nicio cheie; contul de simulare și alegerile motorului nu sunt atinse."""
from __future__ import annotations

import json
import sqlite3
import statistics
import threading
import time
from contextlib import closing
from pathlib import Path

VERSIUNE = "directia-lenta-1"
W = 604_800                       # săptămâna; epoca Unix începe joi, la fel ca lumânările săptămânale Kraken
CAPITAL = 10_000.0
TAXA_PB, FIN_LONG, UNIVERS, VOL_MIN = 8.0, .10, 40, 5e5
FEREASTRA = 12 * 3600
FISIER_DB, FISIER_JSON = "directia_lenta.db", "directia_lenta.json"
STAB = frozenset("USDT USDC DAI USDG PYUSD USDS USDD TUSD USDP EURT EURC EURQ USDQ USDR EUROP AUDX USD1 RLUSD USDE UST USTC GBP EUR AUD CAD CHF JPY ZGBP ZEUR ZAUD ZCAD ZJPY TBTC "
                 "WBTC PAXG XAUT USAT USDUC AUSD MUSD BUSD FDUSD KUSD".split())
_SCHEMA = """
CREATE TABLE IF NOT EXISTS saptamani (s0 INTEGER PRIMARY KEY, stare TEXT, scris_la INTEGER, capital REAL, piete INTEGER, btc REAL, motiv TEXT);
CREATE TABLE IF NOT EXISTS pozitii (s0 INTEGER, perechea TEXT, moneda TEXT, pondere REAL, trend REAL, pret_in REAL, spread_pb REAL, cost_usd REAL, pret_out REAL, brut_usd REAL, net_usd REAL, inchis_la INTEGER,
  PRIMARY KEY (s0, perechea));
"""


def _citeste(cale):
    from .kraken_public_m31 import SPOT, citeste
    return citeste(SPOT + cale)[0]["result"]


def perechi(citeste=_citeste) -> dict:
    out = {}
    for k, v in citeste("AssetPairs").items():
        b, _, q = (v.get("wsname") or "").partition("/")
        if q == "USD" and b not in STAB and v.get("aclass_base", "currency") == "currency" and v.get("status", "online") == "online":
            out[k] = {"XBT": "BTC", "XDG": "DOGE"}.get(b, b)
    return out


def lumanari(cheie, citeste=_citeste) -> dict:
    """{început de săptămână: (închidere, volum în USD)}"""
    r = citeste(f"OHLC?pair={cheie}&interval=10080")
    return {int(x[0]): (float(x[4]), float(x[5]) * float(x[6])) for x in next(v for n, v in r.items() if n != "last") if float(x[4]) > 0}


def tinte(D: dict, t: int) -> dict:
    """Ponderile după închiderea săptămânii care a început la t; folosește numai lumânări cu început ≤ t."""
    S = []
    for s, b in D.items():
        if t not in b or sum(x <= t for x in b) < 26:
            continue
        rs = [b[t - k * W][0] / b[t - (k + 1) * W][0] - 1 for k in range(12) if t - k * W in b and t - (k + 1) * W in b]
        if len(rs) < 10:
            continue
        v, sd = statistics.median(b[t - k * W][1] if t - k * W in b else 0.0 for k in range(8)), statistics.pstdev(rs)
        if v < VOL_MIN or sd <= 0:
            continue
        z = [b[t][0] / b[t - k * W][0] if t - k * W in b else None for k in (2, 4, 8, 16)]
        S.append((v, s, sd, 0.0 if z[3] is None else sum((x > 1) - (x < 1) for x in z if x) / sum(x is not None for x in z)))
    S = sorted(S, reverse=True)[:UNIVERS]
    return {s: {"trend": tr, "pondere": tr * min(1.0, .10 / sd) / len(S)} for _, s, sd, tr in S} if len(S) >= 5 else {}


def cotatii(citeste=_citeste) -> dict:
    out = {}
    for k, v in citeste("Ticker").items():
        a, b = float(v["a"][0]), float(v["b"][0])
        if 0 < b <= a:
            out[k] = ((a + b) / 2, (a - b) / ((a + b) / 2) * 1e4)
    return out


def _deschisa(c):
    return c.execute("SELECT s0, capital, scris_la FROM saptamani WHERE stare = 'scrisă' ORDER BY s0 DESC LIMIT 1").fetchone()


def _rezultat(p, pret, acum, scris):
    brut = p["valoare"] * (pret / p["pret_in"] - 1)
    return brut, brut - p["cost_usd"] - max(p["valoare"], 0) * FIN_LONG * (acum - scris) / (365 * 86400)


def _pozitii(c, s0, capital):
    return {r[0]: {"moneda": r[1], "valoare": r[2] * capital, "trend": r[3], "pret_in": r[4], "cost_usd": r[5]} for r in
            c.execute("SELECT perechea, moneda, pondere, trend, pret_in, cost_usd FROM pozitii WHERE s0 = ? AND inchis_la IS NULL", (s0,))}


def reechilibreaza(db, D, nume, q, s0, acum) -> int:
    """Închide săptămâna veche și scrie noile poziții, într-o singură tranzacție. Costul se ia pe suma schimbată, la spreadul de acum."""
    T = {s: x for s, x in tinte(D, s0 - W).items() if s in q and x["pondere"]}
    with closing(sqlite3.connect(db, timeout=30)) as c, c:
        c.executescript(_SCHEMA)
        if c.execute("SELECT 1 FROM saptamani WHERE s0 = ?", (s0,)).fetchone():
            return 0
        v = _deschisa(c)
        capital, vechi = (v[1], _pozitii(c, v[0], v[1])) if v else (CAPITAL, {})
        ramase = {}
        for s, p in vechi.items():
            if s not in q:                                 # piață fără cotație: se închide la ultimul preț de intrare știut, marcat ca atare prin brut 0
                q = {**q, s: (p["pret_in"], 100.0)}
            brut, net = _rezultat(p, q[s][0], acum, v[2])
            ramase[s] = p["valoare"] + brut
            c.execute("UPDATE pozitii SET pret_out = ?, brut_usd = ?, net_usd = ?, inchis_la = ? WHERE s0 = ? AND perechea = ?", (q[s][0], brut, net, acum, v[0], s))
            capital += net
        iesiri = 0.0
        for s in set(ramase) - set(T):                     # ieșirea completă costă și ea; se pune pe poziția care se închide
            k = abs(ramase[s]) * (TAXA_PB + q[s][1] / 2) * 1e-4
            iesiri += k
            c.execute("UPDATE pozitii SET net_usd = net_usd - ? WHERE s0 = ? AND perechea = ?", (k, v[0], s))
        capital -= iesiri
        btc = next((q[k][0] for k, n in nume.items() if n == "BTC" and k in q), None)
        c.execute("INSERT INTO saptamani VALUES (?,?,?,?,?,?,?)", (s0, "scrisă", acum, capital, len(T), btc, None))
        c.executemany("INSERT INTO pozitii (s0, perechea, moneda, pondere, trend, pret_in, spread_pb, cost_usd) VALUES (?,?,?,?,?,?,?,?)",
                      [(s0, s, nume.get(s, s), x["pondere"], x["trend"], q[s][0], q[s][1], abs(x["pondere"] * capital - ramase.get(s, 0.0)) * (TAXA_PB + q[s][1] / 2) * 1e-4) for s, x in T.items()])
    return len(T)


def rezumat(db, q, acum) -> dict:
    o = {"versiune": VERSIUNE, "as_of": acum, "capital_initial": CAPITAL, "urmatoarea": (acum // W + 1) * W}
    f = Path(__file__).with_name("directia_lenta_istoric.json")
    o["istoric"] = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    with closing(sqlite3.connect(db, timeout=30)) as c:
        c.executescript(_SCHEMA)
        v = _deschisa(c)
        o["saptamani"] = [dict(zip(("s0", "stare", "capital", "piete", "motiv"), r)) for r in c.execute("SELECT s0, stare, capital, piete, motiv FROM saptamani ORDER BY s0 DESC LIMIT 60")]
        n, plus, net = c.execute("SELECT COUNT(*), SUM(net_usd > 0), SUM(net_usd) FROM pozitii WHERE inchis_la IS NOT NULL").fetchone()
        o["inchise"] = {"n": n, "plus": plus or 0, "net_usd": round(net or 0, 2)}
        o["pozitii"] = []
        if v:
            for s, p in _pozitii(c, v[0], v[1]).items():
                x = _rezultat(p, q[s][0], acum, v[2])[1] if s in q else None
                o["pozitii"].append({"moneda": p["moneda"], "sens": "LONG" if p["valoare"] > 0 else "SHORT", "valoare_usd": round(abs(p["valoare"]), 2), "trend": round(p["trend"], 2), "pret_in": p["pret_in"],
                                     "pret_acum": q[s][0] if s in q else None, "net_usd": None if x is None else round(x, 2)})
            o["pozitii"].sort(key=lambda x: -(x["net_usd"] or 0))
            d = [x["net_usd"] for x in o["pozitii"] if x["net_usd"] is not None]
            o.update(scris_la=v[2], capital=round(v[1] + sum(d), 2), deschise_net_usd=round(sum(d), 2), expunere_pct=round(100 * sum(x["valoare_usd"] for x in o["pozitii"]) / v[1], 1), fara_pret=len(o["pozitii"]) - len(d))
    o["stare"] = "lucrează" if v else "așteaptă prima închidere de săptămână"
    return o


def scrie(f, o):
    tmp = Path(f).with_suffix(".tmp")
    tmp.write_text(json.dumps(o, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)


def pas(db, acum, citeste=_citeste, dormi=time.sleep, prima=None) -> dict:
    """Un pas: dacă a început o săptămână nouă, o scrie; altfel numai reevaluează la cotațiile de acum."""
    s0 = acum // W * W
    with closing(sqlite3.connect(db, timeout=30)) as c, c:
        c.executescript(_SCHEMA)
        gata = c.execute("SELECT 1 FROM saptamani WHERE s0 = ?", (s0,)).fetchone()
        are = c.execute("SELECT 1 FROM saptamani LIMIT 1").fetchone()
        if not gata and acum - s0 > FEREASTRA:
            if are:
                c.execute("INSERT INTO saptamani VALUES (?,?,?,?,?,?,?)", (s0, "ratată", acum, None, 0, None, "aplicația nu a lucrat în primele 12 ore"))
            gata = True                                     # înainte de prima săptămână scrisă nu se recuperează nimic
    if not gata and acum - s0 >= 120:
        nume = perechi(citeste)
        D, lipsa = {}, 0
        for k in nume:
            try:
                D[k] = lumanari(k, citeste)
            except Exception:  # noqa: BLE001 — o piață fără răspuns se numără; peste 5% lipsă nu se decide
                lipsa += 1
            dormi(1.5)
        if lipsa > .05 * max(len(nume), 1):
            raise RuntimeError(f"{lipsa} din {len(nume)} piețe fără istoric; se reia")
        reechilibreaza(db, D, nume, cotatii(citeste), s0, int(acum if prima else time.time()))
    return rezumat(db, cotatii(citeste), int(acum if prima else time.time()))


def raspuns(data_dir) -> dict:
    f = Path(data_dir) / FISIER_JSON
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"versiune": VERSIUNE, "stare": "oprit sau la prima pornire"}
    except (OSError, ValueError) as ex:
        return {"versiune": VERSIUNE, "stare": "indisponibil", "motiv": type(ex).__name__}


def ruleaza(engine, data_dir, perioada_s: float = 300.0, oprire: threading.Event | None = None):
    """Pornit de motor numai cu steagul DIRECTIA_LENTA. Reevaluare la 5 minute; erorile merg numai în jurnalul local."""
    db, vazute = Path(data_dir) / FISIER_DB, {}
    while not (oprire and oprire.is_set()):
        try:
            scrie(Path(data_dir) / FISIER_JSON, pas(db, int(time.time())))
        except Exception as ex:  # noqa: BLE001
            k = f"{type(ex).__name__}: {str(ex)[:160]}"
            if time.time() - vazute.get(k, 0) > 1800:
                vazute[k] = time.time()
                try:
                    engine.store.log(f"direcția lentă: {k}", "warn")
                except Exception:  # noqa: BLE001
                    pass
        oprire.wait(perioada_s) if oprire else time.sleep(perioada_s)
