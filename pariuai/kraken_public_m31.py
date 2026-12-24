"""M31. Exclusiv citire publică. Fără client de broker, configurări de cont sau autentificare."""
import json
import math
import time
import urllib.request
from email.utils import parsedate_to_datetime
from urllib.parse import quote, urlencode

SPOT = "https://api.kraken.com/0/public/"
FUT = "https://futures.kraken.com/derivatives/api/v3/"
CHART = "https://futures.kraken.com/api/charts/v1/trade/"
CLASE = {"Spot": "currency", "Tokenizat": "tokenized_asset", "Bitnomial": "currency"}


class FaraRedirectionare(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def citeste(url):
    if not url.startswith((SPOT, FUT, CHART)):
        raise ValueError("sursă nepermisă")
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), FaraRedirectionare())
    with client.open(url, timeout=12) as r:
        stamp = parsedate_to_datetime(r.headers["Date"]).timestamp()
        d = json.loads(r.read(16 * 1024 * 1024))
    if d.get("error") or d.get("result") == "error":
        raise ValueError("Kraken nu a furnizat seria")
    return d, stamp


def catalog(clasa):
    if clasa == "Derivate":
        rows = citeste(FUT + "instruments")[0]["instruments"]
        return {r["symbol"]: dict(id=r["symbol"], nume=r["symbol"], tip=clasa, marja=bool(r.get("marginLevels")),
                activ=bool(r.get("tradeable")) and not r.get("isExpired"), cod=r["symbol"]) for r in rows}
    opt = "" if clasa == "Spot" else "?aclass_base=" + CLASE[clasa]
    if clasa == "Bitnomial":
        opt += "&execution_venue=bitnomial_exchange"
    rows = citeste(SPOT + "AssetPairs" + opt)[0]["result"]
    return {k: dict(id=clasa + ":" + k, nume=r.get("wsname", k), tip=clasa, cod=r.get("altname", k),
                    marja=bool(r.get("leverage_buy") or r.get("leverage_sell")), activ=r.get("status") == "online")
            for k, r in rows.items() if r.get("aclass_base", "currency") == CLASE[clasa]}


def cotatii(clasa, instrumente):
    deriv = clasa == "Derivate"
    opt = "" if clasa == "Spot" or deriv else "?asset_class=" + CLASE[clasa]
    if clasa == "Bitnomial":
        opt = "?execution_venue=bitnomial_exchange"
    data, ts = citeste(FUT + "tickers" if deriv else SPOT + "Ticker" + opt)
    rows = {r["symbol"]: r for r in data["tickers"]} if deriv else data["result"]
    iesire = []
    for k, meta in instrumente.items():
        m = dict(meta)
        iesire.append(m)
        t = rows.get(k) or rows.get(m["cod"])
        if not t:
            continue
        try:
            if deriv:
                bid, ask = float(t["bid"]), float(t["ask"])
                volum = float(t.get("volumeQuote") or 0)
                m["activ"] = m["activ"] and not t.get("suspended") and not t.get("postOnly")
                m["usd"] = t.get("pair", "").endswith(":USD") and k.startswith(("PF_", "FF_"))
            else:
                bid, ask = float(t["b"][0]), float(t["a"][0])
                volum = float(t["v"][1]) * float(t["p"][1])
                m["usd"] = m["nume"].endswith("/USD") and clasa == "Spot"
            if not (0 < bid <= ask and math.isfinite(ask) and math.isfinite(volum) and volum >= 0):
                continue
            mid = (bid + ask) / 2
            m.update(mid=mid, bid=bid, ask=ask, spread=(ask - bid) / mid * 1e4, vol=volum, ts=ts)
        except (TypeError, KeyError, ValueError, IndexError):
            continue
    return iesire


def lot_vechi(cod, de_la, pana):
    """Pagină de istoric public, cu limită superioară exclusivă."""
    date = citeste(CHART + quote(cod, safe="") + "/1h?" + urlencode({"from": de_la, "to": pana}))[0]
    out = {}
    for r in date["candles"]:
        t, c = int(r["time"]) // 1000, float(r["close"])
        if de_la <= t < pana and t % 3600 == 0 and math.isfinite(c) and c > 0:
            out[t] = c
    return sorted(out.items())


def istoric(m, acum=None):
    """Începutul barei în secunde UTC. Nu dăm modelului ultima lumânare în formare."""
    limita = int((time.time() if acum is None else acum) // 3600) * 3600
    if m["tip"] == "Derivate":
        rows = citeste(CHART + quote(m["cod"], safe="") + "/1h")[0]["candles"]
        perechi = [(int(r["time"]) // 1000, float(r["close"])) for r in rows]
    else:
        params = dict(pair=m["cod"], interval=60)
        if m["tip"] == "Tokenizat":
            params["asset_class"] = CLASE[m["tip"]]
        rows = citeste(SPOT + "OHLC?" + urlencode(params))[0]["result"]
        serie = next(v for k, v in rows.items() if k != "last")
        perechi = [(int(r[0]), float(r[4])) for r in serie[:-1]]
    valori = {t: v for t, v in perechi if t < limita and t % 3600 == 0 and math.isfinite(v) and v > 0}
    return sorted(valori.items())[-2000:]


# Citirile voluminoase nu concurează cu firele Python ale motorului la fiecare rând SQLite.
SELECTII = {
    "control_btc": "SELECT symbol, ts, c FROM candles WHERE ts >= ? AND ts < ? AND c IS NOT NULL",
    "profil_iesire": "SELECT ts, symbol, spread FROM inregistrari WHERE ts >= ? AND ts <= ?",
    "clasament_lab": "SELECT symbol, ts, l, c, v FROM candles WHERE ts > ? AND ts <= ?",
    "prognoze_virtuale": "SELECT id, ts, symbol, voice, signal FROM predictions WHERE horizon = ? AND ts >= ? "
                         "AND ts <= ? ORDER BY id",
    "scenarii_virtuale": "SELECT ts, symbol, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = ? "
                         "AND ts >= ? AND ts <= ?",
    "zilnice": "SELECT ticker, d, h, l, c FROM daily",
    "macro": "SELECT serie, d, val FROM macro",
    "voci_pret": "SELECT id, ts, symbol, voice, signal, horizon, price, realized FROM predictions WHERE evaluated=1 "
                 "AND realized IS NOT NULL AND realized != 0 AND ts >= ? ORDER BY id",
    "bid_ask": "SELECT symbol, ts, bid, ask FROM spread_istoric WHERE ts >= ? AND ts <= ?",
    "pret_interval": "SELECT symbol, ts, bid, ask FROM spread_istoric WHERE ts BETWEEN ? AND ?",
    "mark_interval": "SELECT ts, symbol, mark, spread FROM inregistrari WHERE ts BETWEEN ? AND ?",
    "voci_semnal": "SELECT id, ts, symbol, voice, signal, horizon, realized FROM predictions WHERE evaluated=1 "
                 "AND realized IS NOT NULL AND ts >= ? AND ts <= ? ORDER BY id",
    "context": "SELECT ts, symbol, voice, signal, horizon, realized, regime FROM predictions WHERE evaluated=1 "
                 "AND realized IS NOT NULL AND horizon=? AND ts >= ? AND ts + horizon * ? <= ? ORDER BY id",
    "pret_context": "SELECT symbol, ts, c FROM candles WHERE ts BETWEEN ? AND ?",
    "bid_ask_recent": "SELECT symbol, ts, bid, ask FROM spread_istoric WHERE ts >= ?",
    "spread_medie": "SELECT symbol, spread FROM inregistrari WHERE spread >= 0",
    "lumanari": "SELECT symbol,ts,o,h,l,c,v FROM candles WHERE ts>=? ORDER BY symbol,ts",
    "spread": "SELECT symbol,ts,spread FROM spread_istoric WHERE ts>=?",
    "cotatii": "SELECT ts,symbol,spread FROM inregistrari WHERE ts>=?",
    "finantare": "SELECT symbol,ts,rate FROM funding WHERE ts>=?",
}


def istoric_local(store, tip, param=()):
    if getattr(store, "izolare_istoric", False) is True:
        return cadru_local(store.path, tip, *param)
    return store.df(SELECTII[tip], param) if param else store.df(SELECTII[tip])


def cadru_local(cale, tip, *param):
    import os
    import subprocess
    import sys
    if tip not in SELECTII:
        raise ValueError("serie locală necunoscută")
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", __file__, str(cale), tip, *map(str, map(int, param))],
                       stdout=subprocess.PIPE, check=True, timeout=45,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
    return despacheteaza(r.stdout)


# 24.12.2026. Copilul trimitea rândurile ca JSON; motorul le desfăcea și refăcea tabelul cu GIL-ul ținut (0,5–4 s pe citire, timp în
# care niciun alt fir nu merge, nici controlul stopurilor). Acum coloanele de numere vin ca octeți, iar textul ca listă de valori
# distincte + numere de ordine. Coloanele amestecate (lipsuri, tipuri diferite) trec tot prin JSON și prin aceeași deducere pandas.
def impacheteaza(nume, randuri) -> bytes:
    """Numai biblioteca standard: rulează în procesul copil."""
    from array import array
    antet, corpuri = [], []
    for j, n in enumerate(nume):
        col = [r[j] for r in randuri]
        tipuri = set(map(type, col))
        if tipuri == {int}:
            fel, corp = "q", array("q", col).tobytes()
        elif tipuri == {float}:
            if not math.isfinite(max(map(abs, col))):
                raise ValueError("valoare infinită")          # ca `allow_nan=False` până acum
            fel, corp = "d", array("d", col).tobytes()
        elif tipuri == {str}:
            distincte = dict.fromkeys(col)
            for k, v in enumerate(distincte):
                distincte[v] = k
            fel, corp = list(distincte), array("i", map(distincte.__getitem__, col)).tobytes()
        else:
            fel, corp = "j", json.dumps(col, separators=(",", ":"), allow_nan=False).encode("utf-8")
        antet.append([n, fel, len(corp)])
        corpuri.append(corp)
    a = json.dumps([len(randuri), antet]).encode("utf-8")
    return b"".join([len(a).to_bytes(8, "little"), a, *corpuri])


def despacheteaza(date: bytes):
    import numpy as np
    import pandas as pd
    la = 8 + int.from_bytes(date[:8], "little")
    n, antet = json.loads(date[8:la])
    if not n:
        return pd.DataFrame.from_records([], columns=[a[0] for a in antet])
    coloane = []
    for nume, fel, lung in antet:
        if fel == "j":
            v = pd.DataFrame.from_records([[x] for x in json.loads(date[la:la + lung])], columns=[nume])[nume]
        elif isinstance(fel, list):
            v = pd.DataFrame.from_records([[x] for x in fel], columns=[nume])[nume].take(np.frombuffer(date, "i4", n, la)).reset_index(drop=True)
        else:
            v = pd.Series(np.frombuffer(date, {"q": "i8", "d": "f8"}[fel], n, la).copy())
        coloane.append(v)
        la += lung
    t = pd.concat(coloane, axis=1, keys=range(len(coloane)))
    t.columns = [a[0] for a in antet]
    return t


if __name__ == "__main__":
    import sqlite3
    import sys
    from contextlib import closing
    from pathlib import Path
    fisier, tip, *param = sys.argv[1:]
    with closing(sqlite3.connect(Path(fisier).resolve().as_uri() + "?mode=ro", uri=True, timeout=4)) as db:
        cursor = db.execute(SELECTII[tip], tuple(map(int, param)))
        rezultat = impacheteaza([c[0] for c in cursor.description], cursor.fetchall())
    sys.stdout.buffer.write(rezultat)
