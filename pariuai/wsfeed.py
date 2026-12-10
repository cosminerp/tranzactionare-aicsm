"""Flux continuu de prețuri de la Kraken Futures prin WebSocket (ticker), cu reconectare automată.
Dacă fluxul tace sau acoperă prea puține piețe, motorul revine singur la REST (rezerva)."""
import json
import threading
import time

WS_URL = "wss://futures.kraken.com/ws/v1"
WS_URL_DEMO = "wss://demo-futures.kraken.com/ws/v1"


class TickerFeed:
    def __init__(self, url: str = WS_URL):
        self.url = url
        self.id_to_symbol = {}
        self.data = {}           # simbol ccxt -> ticker
        self.last_msg = 0.0
        self.reconnects = 0
        self.connected = False
        self.last_error = ""
        self._stop = threading.Event()
        self._ws = None
        self._thread = None

    def set_markets(self, markets: list):
        self.id_to_symbol = {m["id"]: m["symbol"] for m in markets}
        if self._ws is not None and self.connected:
            self._subscribe(self._ws)

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        try:
            if self._ws:
                self._ws.close()
        except Exception:
            pass

    # ---------- conexiune ----------
    def _subscribe(self, ws):
        ids = list(self.id_to_symbol)
        for i in range(0, len(ids), 100):
            ws.send(json.dumps({"event": "subscribe", "feed": "ticker", "product_ids": ids[i:i + 100]}))

    def _run(self):
        import websocket
        backoff = 1.0
        while not self._stop.is_set():
            def on_open(ws):
                self.connected = True
                self._subscribe(ws)

            def on_message(ws, msg):
                self._on_message(msg)

            def on_close(ws, *a):
                self.connected = False

            self._ws = websocket.WebSocketApp(self.url, on_open=on_open, on_message=on_message,
                                              on_close=on_close, on_error=self._on_error)
            started = time.time()
            try:
                self._ws.run_forever(ping_interval=30, ping_timeout=10)
            except Exception as e:
                self.last_error = f"{type(e).__name__}: {e}"[:200]
            self.connected = False
            if self._stop.is_set():
                break
            self.reconnects += 1
            backoff = 1.0 if time.time() - started > 60 else min(backoff * 2, 60)  # reconectare cu pauză crescătoare
            self._stop.wait(backoff)

    def _on_error(self, ws, e):
        self.last_error = f"{type(e).__name__}: {e}"[:200]

    def _on_message(self, msg: str):
        try:
            d = json.loads(msg)
        except Exception:
            return
        if d.get("feed") not in ("ticker", "ticker_lite") or "product_id" not in d:
            return
        sym = self.id_to_symbol.get(d["product_id"])
        last = d.get("last") or d.get("markPrice")
        if not sym or not last:
            return
        mark = float(d.get("markPrice") or last)
        bid, ask = d.get("bid"), d.get("ask")
        fr = d.get("funding_rate")
        self.data[sym] = {
            "last": float(last), "mark": mark,
            "spread": max((float(ask) - float(bid)) / float(last), 0.0) if (bid and ask) else 0.0005,
            # [CONT] R6: mijlocul cotației, ca la REST (exchange.tickers): fără el, cele 61 de execuții din 8–9.12 au
            # avut mijlocul = referința (sursa „ref”), iar spreadul plătit față de mijloc nu s-a măsurat niciodată
            "mid": (float(bid) + float(ask)) / 2 if (bid and ask) else None,
            "funding": (float(fr) / mark) if (fr not in (None, "") and mark) else 0.0,
            "oi": float(d.get("openInterest") or 0),
            "vol24": float(d.get("volumeQuote") or 0),
            "change24": float(d.get("change") or 0),
            "ts": time.time(),
        }
        self.last_msg = time.time()

    # ---------- folosit de motor ----------
    def healthy(self, min_cover: float = 0.8, max_age: float = 15.0) -> bool:
        if not self.id_to_symbol or time.time() - self.last_msg > max_age:
            return False
        fresh = sum(1 for t in self.data.values() if time.time() - t["ts"] < 120)
        return fresh >= min_cover * len(self.id_to_symbol)

    def snapshot(self) -> dict:
        return {k: dict(v) for k, v in self.data.items()}

    def status(self) -> dict:
        return {"conectat": self.connected, "piete": len(self.data), "reconectari": self.reconnects,
                "ultimul_mesaj_s": round(time.time() - self.last_msg, 1) if self.last_msg else None,
                "ultima_eroare": self.last_error}
