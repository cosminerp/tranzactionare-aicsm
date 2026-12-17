"""Legătura cu Kraken Futures (prin ccxt) + o bursă sintetică folosită doar la teste."""
import time
from decimal import Decimal

import numpy as np

ECHITATI = {
    "AAPL", "NVDA", "TSLA", "GOOGL", "GOOG", "SPY", "QQQ", "GLD", "HOOD", "MSTR", "CRCL", "MSFT",
    "AMZN", "META", "COIN", "NFLX", "AMD", "PLTR", "AVGO", "ORCL", "INTC", "BABA", "IWM", "DIA",
    "UBER", "SHOP", "JPM", "V", "MA", "DIS", "PYPL", "SLV", "TLT", "ARKK", "SMCI", "MU", "TSM",
}
TRADITIONALE = {
    "EUR", "GBP", "JPY", "CHF", "AUD", "CAD", "XAU", "XAG", "WTI", "BRENT", "NDX", "DJI",
    "GOLD", "SILVER", "OIL", "NATGAS", "US500", "US100", "US30", "DAX", "FTSE", "NIKKEI", "COPPER",
}


# Pe Kraken, „SPX” este moneda SPX6900 (preț sub 1 USD), nu indicele S&P 500 (acela e US500): rămâne crypto.
def asset_class(base: str) -> str:
    b = (base or "").upper()
    if b.endswith("X") and b[:-1] in ECHITATI:
        return "actiuni"
    if b in ECHITATI:
        return "actiuni"
    if b in TRADITIONALE:
        return "traditional"
    return "crypto"


class TokenBucket:
    """Bugetul API Kraken pentru derivate: 500 de puncte la 10 secunde. Intrările pot folosi doar 70%;
    30% rămâne mereu pentru ieșiri, stopuri și anulări (ca robotul să poată închide tot oricând)."""

    def __init__(self, capacity=500.0, refill_per_s=50.0, reserve=0.30):
        import threading
        self.capacity, self.refill, self.reserve = capacity, refill_per_s, reserve
        self.tokens, self.t = capacity, time.time()
        self.lock = threading.Lock()

    def take(self, cost: float, exit_order: bool) -> None:
        floor = 0.0 if exit_order else self.capacity * self.reserve
        while True:
            with self.lock:
                now = time.time()
                self.tokens = min(self.capacity, self.tokens + (now - self.t) * self.refill)
                self.t = now
                if self.tokens - cost >= floor:
                    self.tokens -= cost
                    return
                wait = (cost + floor - self.tokens) / self.refill
            time.sleep(min(max(wait, 0.05), 2.0))


class KrakenExchange:
    """Kraken Futures. Datele publice nu cer chei; ordinele reale cer chei API."""

    def __init__(self, api_key: str = "", secret: str = "", demo: bool = False):
        import ccxt
        self.ccxt = ccxt.krakenfutures({
            "apiKey": api_key or None,
            "secret": secret or None,
            "enableRateLimit": True,
            "rateLimit": 120,  # datele publice nu consumă din bugetul de ordine al Kraken
            "timeout": 20000,
        })
        if demo:
            self.ccxt.set_sandbox_mode(True)
        self.has_keys = bool(api_key and secret)
        self._markets = None
        self.bucket = TokenBucket()
        self.store = None  # setat de motor: fiecare ordin e scris în jurnal ÎNAINTE de trimitere

    # ---------- public ----------
    def markets(self) -> list:
        if self._markets is None:
            raw = self.ccxt.load_markets()
            out = []
            for sym, m in raw.items():
                if not m.get("swap") or not m.get("active", True) or not m.get("linear"):
                    continue
                info = m.get("info") or {}
                max_lev = None
                try:
                    lv = info.get("marginLevels") or []
                    im = float(lv[0].get("initialMargin")) if lv else None
                    max_lev = round(1.0 / im) if im else None
                except Exception:
                    pass
                prec = (m.get("precision") or {}).get("amount")
                lim = ((m.get("limits") or {}).get("amount") or {}).get("min")
                out.append({
                    "symbol": sym, "id": m["id"], "base": m["base"],
                    "clasa": asset_class(m["base"]),
                    "max_levier": max_lev or 50,
                    # [M15 §2] fără reguli de marjă publicate, levierul NU e presupus 50×: profilul nou folosește 1×
                    "levier_cunoscut": max_lev is not None,
                    "contract": float(m.get("contractSize") or 1),
                    "pas_cantitate": float(prec) if prec and float(prec) < 1e6 else None,
                    "min_cantitate": float(lim) if lim else None,
                })
            self._markets = out
        return self._markets

    def tickers(self) -> dict:
        raw = self.ccxt.fetch_tickers()
        primit = time.time()
        out = {}
        for sym, t in raw.items():
            info = t.get("info") or {}
            last = t.get("last") or t.get("close")
            if not last:
                continue
            fr = info.get("fundingRate")
            mark = float(info.get("markPrice") or last)
            bid, ask = t.get("bid"), t.get("ask")
            spread = (float(ask) - float(bid)) / float(last) if (bid and ask) else 0.0005
            out[sym] = {
                # [M15 §2] cotația bilaterală explicită: fără bid / ask, spreadul de 0,0005 e o valoare implicită, nu o cotație
                "cotatie_bilaterala": bool(bid and ask),
                "bid": float(bid) if bid else None, "ask": float(ask) if ask else None,
                "spread": max(spread, 0.0),
                "last": float(last),
                "mark": mark,
                "funding": (float(fr) / mark) if (fr not in (None, "") and mark) else 0.0,
                "funding_cunoscut": fr not in (None,"") and bool(mark),
                "bid_size": info.get("bidSize") or t.get("bidVolume"),
                "ask_size": info.get("askSize") or t.get("askVolume"),
                "oi": float(info.get("openInterest") or 0),
                "vol24": float(t.get("quoteVolume") or info.get("volumeQuote") or 0),
                "change24": float(t.get("percentage") or 0),
                # [LAB] D4 (B06): baza perp–index = ln(mijlocul cotației / indexul spot Kraken)
                "mid": (float(bid) + float(ask)) / 2 if (bid and ask) else float(last),
                "index": float(info.get("indexPrice") or t.get("indexPrice") or 0),
                # [M26 §1] ora serverului (ccxt „timestamp”) separată de ora recepției; alegerea pe pereche le compară separat
                "ts": primit, "ts_primit": primit,
                "ts_server": (float(t["timestamp"]) / 1000.0) if t.get("timestamp") else None,
                "sursa_cotatie": "rest",
            }
        return out

    def ohlcv(self, symbol: str, timeframe: str, since_ms: int = None, limit: int = 2000) -> list:
        return self.ccxt.fetch_ohlcv(symbol, timeframe, since=since_ms, limit=limit)

    def funding_history(self, symbol: str, since_ms: int) -> list:
        """Istoricul ratei de finanțare (funding), public: [(ts, rată)]."""
        out = []
        for f in self.ccxt.fetch_funding_rate_history(symbol, since=since_ms):
            if f.get("timestamp") and f.get("fundingRate") is not None:
                out.append((int(f["timestamp"]), float(f["fundingRate"])))
        return out

    def spread_history(self, market_id: str, since_s: int, interval: int = 3600, max_pagini: int = 5) -> list:
        """[AI] P0.3: cea mai bună cotație bid/ask din oră în oră (Kraken Futures Charts, analytics „spreads”; public,
        fără chei) → [(ts_ms, bid, ask, spread)]. Paginare cât timp Kraken spune „more”."""
        import requests
        from .cost import parse_spreads
        url = f"https://futures.kraken.com/api/charts/v1/analytics/{market_id}/spreads"
        out, since = [], int(since_s)
        for _ in range(int(max_pagini)):
            r = requests.get(url, params={"since": since, "interval": int(interval)}, timeout=20)
            r.raise_for_status()
            rows, more = parse_spreads(r.json())
            out.extend(rows)
            if not more or not rows:
                break
            since = int(rows[-1][0] // 1000) + int(interval)
        return out

    # ---------- privat (bani reali) ----------
    def balance_usd(self) -> float:
        """Valoarea contului de derivate (toate colateralele + profitul/pierderea nerealizată), în USD.
        Atenție: câmpul „total USD” din ccxt arată doar cantitatea de USD depusă, fără pozițiile deschise."""
        b = self.ccxt.fetch_balance()
        flex = (((b.get("info") or {}).get("accounts") or {}).get("flex") or {})
        for k in ("portfolioValue", "marginEquity", "balanceValue"):
            if flex.get(k) not in (None, ""):
                return float(flex[k])
        tot = b.get("total") or {}
        return float(tot.get("USD") or tot.get("USDC") or tot.get("USDT") or 0)

    def positions(self) -> list:
        return self.ccxt.fetch_positions()

    def set_leverage(self, symbol: str, lev: int):
        try:
            self.ccxt.set_leverage(lev, symbol)
        except Exception:
            pass  # unele conturi folosesc marjă încrucișată fără preferință de levier

    def amount(self, symbol: str, units: float) -> float:
        return float(self.ccxt.amount_to_precision(symbol, units))

    def place_orders(self, orders: list) -> list:
        """orders: [{symbol, side, amount, type('market'|'stop'), price?, reduce_only?, id?}] — trimise în lot.
        Fiecare ordin are un ID propriu (cliOrdId), ca să poată fi regăsit dacă răspunsul bursei se pierde.
        Stopurile se declanșează pe prețul de marcaj (mark), nu pe ultima tranzacție, ca să nu fie atinse de un vârf izolat."""
        import uuid
        reqs = []
        for o in orders:
            params = {"cliOrdId": o.get("id") or str(uuid.uuid4())}
            if o.get("reduce_only"):
                params["reduceOnly"] = True
            if o.get("type") == "stop":
                params.update({"stopPrice": o["price"], "triggerSignal": "mark", "reduceOnly": True})
            reqs.append({"symbol": o["symbol"], "type": "market", "side": o["side"], "amount": o["amount"], "params": params})
        results = []
        for i in range(0, len(reqs), 40):  # lot de max 40 => cost 49 din bugetul de 500/10s
            chunk = reqs[i:i + 40]
            exit_only = all(r["params"].get("reduceOnly") for r in chunk)
            if getattr(self, "bucket", None):
                self.bucket.take(9 + len(chunk), exit_only)
            self._journal(chunk, "trimis")
            try:
                out = self.ccxt.create_orders(chunk)
            except Exception as e:
                self._journal(chunk, "rezultat necunoscut", str(e)[:200])  # se verifică pe bursă înainte de orice retrimitere
                raise
            self._journal(chunk, "răspuns primit", None, out)
            results += out
        return results

    def _journal(self, chunk, status, info=None, out=None):
        st = getattr(self, "store", None)
        if st is None:
            return
        rows = []
        for i, r in enumerate(chunk):
            o = (out[i] if out and i < len(out) else {}) or {}
            rows.append((r["params"].get("cliOrdId"), int(time.time() * 1000), r["symbol"], r["side"], float(r["amount"]),
                         "stop" if "stopPrice" in r["params"] else "market", r["params"].get("stopPrice"),
                         str(o.get("status") or status), info))
        try:
            st.executemany("INSERT OR REPLACE INTO intentii VALUES (?,?,?,?,?,?,?,?,?)", rows)
        except Exception:
            pass

    def position_size(self, symbol: str) -> float:
        for p in self.ccxt.fetch_positions([symbol]):
            if p.get("symbol") == symbol:
                return float(p.get("contracts") or 0) * (1 if (p.get("side") or "long") == "long" else -1)
        return 0.0

    def cancel_all(self):
        try:
            self.ccxt.cancel_all_orders()
        except Exception:
            pass

    def heartbeat(self, seconds: int = 90):
        """Dead man's switch: dacă aplicația cade, Kraken anulează ordinele după `seconds`."""
        self.ccxt.cancel_all_orders_after(seconds * 1000)


class SyntheticExchange:
    """Piață inventată, DOAR pentru testele automate (nu e folosită în aplicație)."""

    def __init__(self, n_crypto=12, n_stocks=4, bars=1500, seed=7):
        rng = np.random.default_rng(seed)
        self.t0 = int(time.time() // 3600 * 3600 - bars * 3600) * 1000
        self._m, self.data = [], {}
        leader = np.cumsum(rng.normal(0, 0.008, bars))
        bases = [f"C{i}" for i in range(n_crypto)] + [f"{s}X" for s in ["AAPL", "NVDA", "TSLA", "SPY"][:n_stocks]]
        for i, b in enumerate(bases):
            beta = 0.6 + 0.6 * rng.random()
            mom = np.zeros(bars)
            noise = rng.normal(0, 0.006, bars)
            for t in range(1, bars):  # un pic de inerție ca să existe ceva de învățat
                mom[t] = 0.15 * mom[t - 1] + noise[t]
            lr = beta * np.diff(np.r_[0, leader]) + mom
            close = 100 * np.exp(np.cumsum(lr))
            rows = []
            for t in range(bars):
                c = close[t]; o = close[t - 1] if t else c
                h = max(o, c) * (1 + abs(rng.normal(0, 0.002))); l = min(o, c) * (1 - abs(rng.normal(0, 0.002)))
                rows.append([self.t0 + t * 3600_000, o, h, l, c, float(rng.integers(100, 1000))])
            sym = f"{b}/USD:USD"
            self.data[sym] = rows
            self._m.append({"symbol": sym, "id": f"PF_{b}USD", "base": b, "clasa": asset_class(b),
                            "max_levier": 50, "contract": 1.0})
        self.cursor = bars  # câte bare sunt „vizibile”
        self.has_keys = False

    def markets(self):
        return self._m

    def advance(self, n=1):
        self.cursor = min(self.cursor + n, len(next(iter(self.data.values()))))

    def tickers(self):
        out = {}
        for s, rows in self.data.items():
            r = rows[self.cursor - 1]
            out[s] = {"last": r[4], "mark": r[4], "funding": 0.0, "oi": 0.0, "vol24": 1e6, "change24": 0.0, "spread": 0.0002,
                      "bid": r[4] * 0.9999, "ask": r[4] * 1.0001, "mid": r[4], "cotatie_bilaterala": True}
        return out

    def ohlcv(self, symbol, timeframe, since_ms=None, limit=2000):
        rows = self.data[symbol][: self.cursor]
        if since_ms:
            rows = [r for r in rows if r[0] >= since_ms]
        return rows[-limit:]

    def amount(self, symbol, units):
        return float(Decimal(str(units)).quantize(Decimal("0.0001")))
