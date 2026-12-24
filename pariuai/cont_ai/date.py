"""Datele zilnice ale surselor, într-o bază proprie care se poate șterge oricând (se reface singură): lumânări Kraken, fișele contractelor, finanțarea publică Binance.
Se cere numai ce lipsește, cu pauză între cereri și numai până la ora dată; ce s-a adus rămâne, deci o întrerupere nu pierde nimic."""
import json
import math
import sqlite3
import statistics
import time
import urllib.request
from contextlib import closing

from ..model_zilnic import univers
from .regula import P, ZI

START, PAGINA, PAUZA_S, LIPSA_MAX = 1_646_092_800, 1_900, 1.2, .05      # 01.03.2022, înaintea primelor contracte PF_
BINANCE = "https://fapi.binance.com/fapi/v1/"
SCHEMA = """
CREATE TABLE IF NOT EXISTS bare (sim TEXT, zi INTEGER, o REAL, h REAL, l REAL, c REAL, usd REAL, PRIMARY KEY (sim, zi)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS cerut (sim TEXT PRIMARY KEY, zi INTEGER);
CREATE TABLE IF NOT EXISTS fin (sim TEXT, zi INTEGER, rata REAL, n INTEGER, PRIMARY KEY (sim, zi)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS fin_cerut (sim TEXT PRIMARY KEY, zi INTEGER);
"""


class PreaTarziu(Exception):
    """S-a terminat fereastra de lucru a orei; se continuă la ora următoare de unde a rămas."""


def deschide(db):
    c = sqlite3.connect(str(db), timeout=30); c.executescript(SCHEMA)
    return closing(c)


def _kraken(cale):
    from ..kraken_public_m31 import CHART, FUT, citeste
    return citeste((CHART if "/1d?" in cale else FUT) + cale)[0]


def _binance(cale):
    """Numai citire publică, fără cheie."""
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(BINANCE + cale, timeout=12) as r:
        return json.loads(r.read(16 * 1024 * 1024))


def contracte(citeste=_kraken) -> dict:
    """Fișele perpetuelor PF_ (pasul de preț și de cantitate, starea, eventual data scoaterii)"""
    cheie = ("tickSize", "contractValueTradePrecision", "tradeable", "isExpired", "lastTradingTime", "delistingDate", "expiryDate")
    return {x["symbol"]: {k: x[k] for k in cheie if k in x} for x in citeste("instruments")["instruments"] if str(x.get("symbol", "")).startswith("PF_")}


def _bare(sim, de_la, zi, citeste, dormi):
    """barele închise [(zi, o, h, l, c, volum USD)] din [de_la, zi)"""
    b, t, lim = {}, de_la * ZI, zi * ZI
    while t < lim:
        capat = min(t + PAGINA * ZI, lim); d = citeste(f"{sim}/1d?from={t}&to={capat}"); L = d.get("candles") or []
        for x in L:
            s = int(x["time"]) // 1000; o, h, l, c, v = (float(x[k]) for k in ("open", "high", "low", "close", "volume"))
            if s % ZI == 0 and s < lim and all(math.isfinite(y) and y > 0 for y in (o, h, l, c)) and math.isfinite(v) and v >= 0:
                b[s // ZI] = (s // ZI, o, h, l, c, v * c)
        ult = max((int(x["time"]) // 1000 for x in L), default=0) + ZI; t = ult if d.get("more_candles") and t < ult < capat else capat
        if t < lim:
            dormi(PAUZA_S)
    return [b[k] for k in sorted(b)]


def lumanari(db, zi, simboluri, pana_la, citeste=_kraken, dormi=time.sleep, ceas=time.time):
    """Aduce la zi barele până la zi − 1. Peste 5% piețe fără răspuns = nu se decide."""
    lipsa = []
    with deschide(db) as c:
        for s in simboluri:
            r = c.execute("SELECT zi FROM cerut WHERE sim = ?", (s,)).fetchone(); de = r[0] if r else START // ZI
            if de >= zi:
                continue
            if ceas() >= pana_la:
                raise PreaTarziu(f"lumânări: s-a ajuns la {s}")
            try:
                L = _bare(s, de, zi, citeste, dormi)
            except PreaTarziu:
                raise
            except Exception:  # noqa: BLE001 — se numără; peste prag nu se decide
                lipsa.append(s); dormi(PAUZA_S); continue
            u = L[-1][0] if L else de - 1
            with c:
                c.executemany("INSERT OR REPLACE INTO bare VALUES (?,?,?,?,?,?,?)", [(s, *x) for x in L]); c.execute("INSERT OR REPLACE INTO cerut VALUES (?,?)", (s, max(min(u + 1, zi), de)))      # o bară încă nepublicată se cere din nou
            dormi(PAUZA_S)
        n = c.execute(f"SELECT COUNT(*) FROM bare WHERE zi = ? AND sim IN ({','.join('?' * len(simboluri))})", (zi - 1, *simboluri)).fetchone()[0]
    if len(lipsa) > LIPSA_MAX * max(len(simboluri), 1):
        raise RuntimeError(f"{len(lipsa)} din {len(simboluri)} piețe fără istoric; se reia")
    if 2 * n < len(simboluri):
        raise RuntimeError("bara de ieri lipsește la peste jumătate din piețe; se reia")
    return lipsa


def contracte_binance(preturi, citeste=_binance) -> dict:
    """{PF_…: contractul Binance al aceleiași monede}. Numai contracte care se tranzacționează și au prețul la cel mult 5% de cel Kraken: cele scoase publică mai departe o finanțare fixă."""
    T, o = {x["symbol"]: x for x in citeste("ticker/24hr")}, {}
    for s, p in preturi.items():
        for pre, k in (("", 1.0), ("1000", 1e3), ("10000", 1e4), ("1000000", 1e6), ("1M", 1e6)):
            x = T.get(pre + univers.moneda(s) + "USDT")
            if x and float(x.get("quoteVolume") or 0) > 0 and abs(float(x["lastPrice"]) / k / p - 1) <= P["binance_pret"]:
                o[s] = x["symbol"]; break
    return o


def finantare(db, zi, simboluri, harta, pana_la, citeste=_binance, dormi=time.sleep, ceas=time.time, zile=9):
    """Suma plăților Binance din (zi 00:00, zi+1 00:00], fracție plătită de LONG, pentru ultimele zile lipsă; harta = contracte_binance(). Întoarce textul erorii sau None; o eroare nu oprește celelalte surse."""
    greseli = 0
    with deschide(db) as c:
        for s in simboluri:
            b = harta.get(s); r = c.execute("SELECT zi FROM fin_cerut WHERE sim = ?", (s,)).fetchone(); de = max(r[0] if r else 0, zi - zile)
            if b is None or de >= zi:
                continue
            if ceas() >= pana_la:
                raise PreaTarziu(f"finanțare: s-a ajuns la {s}")
            try:
                L = citeste(f"fundingRate?symbol={b}&startTime={de * ZI * 1000 + 60_000}&limit=1000")
            except Exception as ex:  # noqa: BLE001
                greseli += 1
                if greseli > 5:
                    return f"Binance nu răspunde ({type(ex).__name__})"
                dormi(PAUZA_S); continue
            S = {}
            for x in L:                                       # plata de la 00:00 aparține zilei care se încheie
                z = (int(x["fundingTime"]) // 1000 + 30 - 60) // ZI; a = S.setdefault(z, [0.0, 0]); a[0] += float(x["fundingRate"]); a[1] += 1
            with c:
                c.executemany("INSERT OR REPLACE INTO fin VALUES (?,?,?,?)", [(s, z, a[0], a[1]) for z, a in S.items() if de <= z < zi]); c.execute("INSERT OR REPLACE INTO fin_cerut VALUES (?,?)", (s, max(S, default=de - 1) + 1 if S and max(S) < zi - 1 else zi if S else de))
            dormi(.3)
    return None


def pregateste(db, zi, spreaduri, fise, cotate) -> dict:
    """Tot ce văd sursele: numai bare cu ziua < zi. `eligibile` = regulile de intrare ale contului (volum, spread, fără scoatere anunțată)."""
    from .plan import e_scoasa
    B, F = {}, {}
    with deschide(db) as c:
        for s, *x in c.execute("SELECT sim, zi, o, h, l, c, usd FROM bare WHERE zi < ? ORDER BY sim, zi", (zi,)):
            B.setdefault(s, []).append(tuple(x))
        for s, z, r in c.execute("SELECT sim, zi, rata FROM fin WHERE zi < ? AND zi >= ?", (zi, zi - 10)):
            F.setdefault(s, {})[z] = r
    monede = [s for s in sorted(B) if univers.motiv(s) is None and s in fise and not e_scoasa(s, fise[s], zi)]; piete = {}
    for s in B:
        u = [x for x in B[s] if x[0] >= zi - 30]; c = [x[4] for x in B[s] if x[0] >= zi - 61]; r = [b / a - 1 for a, b in zip(c, c[1:])]
        piete[s] = {"volum": statistics.median(x[5] for x in u) if len(u) >= 20 else 0.0, "vol": statistics.stdev(r) if len(r) >= 20 else None, "inchidere": B[s][-1][4]}
    el = [s for s in monede if B[s][-1][0] == zi - 1 and piete[s]["volum"] >= P["volum_min_usd"] and spreaduri.get(s, 1e9) <= P["spread_max_pb"]]
    return {"bare": B, "monede": monede, "eligibile": el, "cotate": set(cotate), "finantare": F, "piete": piete, "regim": regim(B.get("PF_XBTUSD", []))}


def regim(btc) -> dict:
    """Unde e piața acum: Bitcoin față de acum 30 de zile, peste +10% urcare, sub −10% coborâre, altfel lateral; și de când e așa."""
    def f(i):
        x = btc[i][4] / btc[i - 30][4] - 1
        return "urcare" if x > .10 else "coborare" if x < -.10 else "lateral"
    if len(btc) < 32:
        return {"acum": None, "de_la": None}
    i = len(btc) - 1; a = f(i)
    while i > 30 and f(i - 1) == a:
        i -= 1
    return {"acum": a, "de_la": (btc[i][0] + 1) * ZI * 1000}
