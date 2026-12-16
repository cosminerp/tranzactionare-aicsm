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
CLASE = {"Spot": "currency", "Tokenizat": "tokenized_asset", "Sintetic": "synthetic_pair"}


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
    rows = citeste(SPOT + "AssetPairs" + opt)[0]["result"]
    return {k: dict(id=clasa + ":" + k, nume=r.get("wsname", k), tip=clasa, cod=r.get("altname", k),
                    marja=bool(r.get("leverage_buy") or r.get("leverage_sell")), activ=r.get("status") == "online")
            for k, r in rows.items() if r.get("aclass_base", "currency") == CLASE[clasa]}


def cotatii(clasa, instrumente):
    deriv = clasa == "Derivate"
    opt = "" if clasa == "Spot" or deriv else "?asset_class=" + CLASE[clasa]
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
        if m["tip"] != "Spot":
            params["asset_class"] = CLASE[m["tip"]]
        rows = citeste(SPOT + "OHLC?" + urlencode(params))[0]["result"]
        serie = next(v for k, v in rows.items() if k != "last")
        perechi = [(int(r[0]), float(r[4])) for r in serie[:-1]]
    valori = {t: v for t, v in perechi if t < limita and t % 3600 == 0 and math.isfinite(v) and v > 0}
    return sorted(valori.items())[-2000:]
