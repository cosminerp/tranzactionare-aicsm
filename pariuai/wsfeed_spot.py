"""[M27] Piețele spot Kraken, NUMAI pentru observare și învățare (Cosmin, 15.12.2026: „le facem loc și lor … poate sunt
interconectate cu cele 195”). Nimic de aici nu ajunge la motor, la ordine sau la cont.

- catalogul: perechile spot online cotate în USD, din API-ul public Kraken (fără chei), cu volum 24 h ≥ VOLUM_MIN_USD
  (lichiditatea minimă: sub ea cotația e mai mult zgomot decât informație); se reîmprospătează o dată pe zi;
- prețurile: WebSocket v2 public (canalul „ticker”), cu reconectare și pauză crescătoare; rezerva: un singur apel REST
  „Ticker” pentru toate perechile, la cel mult 5 s, cât timp fluxul tace;
- fiecare cotație are ora recepției (`ts_primit`); cotațiile încrucișate sau fără preț se resping și se numără;
- simbolurile au prefixul „SPOT:” (de ex. „SPOT:BTC/USD”), ca să nu se confunde niciodată cu contractele perpetue;
- `pereche_perp(simbol_spot, perps)` leagă o pereche spot de contractul perpetuu cu aceeași monedă (baza interconectării).
"""
from __future__ import annotations

import json
import threading
import time
import urllib.request

WS_URL = "wss://ws.kraken.com/v2"
REST = "https://api.kraken.com/0/public"
VOLUM_MIN_USD = 100_000.0
PREFIX = "SPOT:"
_ALIAS = {"XBT": "BTC", "XDG": "DOGE"}


def _get(url: str, timeout: float = 15.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "ElectricWallTAI/observare"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read().decode("utf-8"))
    if d.get("error"):
        raise RuntimeError("; ".join(d["error"]))
    return d.get("result") or {}


def baza(wsname: str) -> str:
    b = wsname.split("/")[0].upper()
    return _ALIAS.get(b, b)


def simbol_v2(wsname: str) -> str:
    """WebSocket v2 folosește BTC/USD (v1 și AssetPairs: XBT/USD); baza păstrează majusculele/minusculele originale (AAPLx)."""
    b, q = wsname.split("/")
    return f"{_ALIAS.get(b.upper(), b)}/{q}"


def _ts(x):
    """RFC 3339 (v2) → secunde epoch; None dacă lipsește sau e invalid."""
    if not x:
        return None
    try:
        from datetime import datetime
        return datetime.fromisoformat(str(x).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def catalog(volum_min: float = VOLUM_MIN_USD, get=_get) -> list[dict]:
    """[{simbol, wsname, altname, baza, volum_usd}] — perechi spot online cotate în USD, peste pragul de volum."""
    perechi = get(f"{REST}/AssetPairs")
    alese = {k: v for k, v in perechi.items() if v.get("status", "online") == "online" and v.get("wsname")
             and v["wsname"].upper().endswith("/USD") and not k.endswith(".d")}
    tk = get(f"{REST}/Ticker")
    out = []
    for k, v in alese.items():
        t = tk.get(k) or tk.get(v.get("altname", "")) or {}
        try:
            vol = float(t["v"][1]) * float(t["p"][1])         # volum 24 h × VWAP 24 h = USD
        except Exception:  # noqa: BLE001
            continue
        if vol >= volum_min:
            out.append(dict(simbol=PREFIX + v["wsname"], wsname=v["wsname"], altname=v.get("altname", k), cheie=k,
                            baza=baza(v["wsname"]), volum_usd=round(vol)))
    return sorted(out, key=lambda x: -x["volum_usd"])


def pereche_perp(simbol_spot: str, perps) -> str | None:
    """Contractul perpetuu cu aceeași monedă de bază (BTC/USD spot → BTC/USD:USD), sau None."""
    b = baza(simbol_spot[len(PREFIX):] if simbol_spot.startswith(PREFIX) else simbol_spot)
    for p in perps:
        if p.split("/")[0].upper() == b:
            return p
    return None


class SpotFeed:
    def __init__(self, url: str = WS_URL, volum_min: float = VOLUM_MIN_USD, get=_get):
        self.url, self.volum_min, self._get = url, volum_min, get
        self.cat: list[dict] = []
        self.ws2sym: dict[str, str] = {}
        self.key2sym: dict[str, str] = {}
        self.data: dict[str, dict] = {}
        self.respinse = {"incrucisat": 0, "lipsa_pret": 0}
        self.last_msg = 0.0
        self.ult_rest = 0.0
        self.ult_catalog = 0.0
        self.reconnects = 0
        self.connected = False
        self.last_error = ""
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._ws = None
        self._thread = None

    # ---------- catalog ----------
    def reimprospateaza(self) -> int:
        cat = catalog(self.volum_min, self._get)
        with self._lock:
            self.cat = cat
            self.ws2sym = {simbol_v2(c["wsname"]): c["simbol"] for c in cat}
            self.key2sym = {**{c["cheie"]: c["simbol"] for c in cat}, **{c["altname"]: c["simbol"] for c in cat}}
            self.data = {k: v for k, v in self.data.items() if k in set(self.ws2sym.values())}
        self.ult_catalog = time.time()
        if self._ws is not None and self.connected:
            self._subscribe(self._ws)
        return len(cat)

    # ---------- conexiune ----------
    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="spot-feed", daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        try:
            if self._ws:
                self._ws.close()
        except Exception:  # noqa: BLE001
            pass

    def _subscribe(self, ws):
        ids = sorted(self.ws2sym)
        for i in range(0, len(ids), 100):
            # event_trigger „bbo”: o actualizare la fiecare schimbare a celui mai bun bid/ask (implicit ar fi doar la tranzacții)
            ws.send(json.dumps({"method": "subscribe", "params": {"channel": "ticker", "symbol": ids[i:i + 100],
                                                                   "event_trigger": "bbo", "snapshot": True}}))

    def _run(self):
        import websocket
        websocket.setdefaulttimeout(30)                        # ca în wsfeed: fără el, un server mut la conectare blochează firul
        backoff = 1.0
        while not self._stop.is_set():
            if not self.cat or time.time() - self.ult_catalog > 86400:
                try:
                    self.reimprospateaza()
                except Exception as e:  # noqa: BLE001
                    self.last_error = f"catalog: {type(e).__name__}: {e}"[:200]
                    self._stop.wait(min(backoff * 5, 300))
                    backoff = min(backoff * 2, 60)
                    continue

            def on_open(ws):
                self.connected = True
                self._subscribe(ws)

            def on_close(ws, *a):
                self.connected = False

            self._ws = websocket.WebSocketApp(self.url, on_open=on_open, on_message=lambda ws, m: self._on_message(m),
                                              on_close=on_close, on_error=lambda ws, e: setattr(self, "last_error", str(e)[:200]))
            t0 = time.time()
            try:
                # [25.12] fără verificarea UTF-8 a bibliotecii, scrisă în Python (~100 µs de GIL pe mesaj); json o face oricum
                self._ws.run_forever(ping_interval=30, ping_timeout=10, skip_utf8_validation=True)
            except Exception as e:  # noqa: BLE001
                self.last_error = f"{type(e).__name__}: {e}"[:200]
            self.connected = False
            if self._stop.is_set():
                break
            self.reconnects += 1
            backoff = 1.0 if time.time() - t0 > 60 else min(backoff * 2, 60)
            self._stop.wait(backoff)

    def _pune(self, sym: str, bid, ask, last, vol, primit: float, ts_server=None):
        try:
            bid, ask = float(bid), float(ask)
        except (TypeError, ValueError):
            self.respinse["lipsa_pret"] += 1
            return
        if bid <= 0 or ask <= 0:
            self.respinse["lipsa_pret"] += 1
            return
        if bid > ask:
            self.respinse["incrucisat"] += 1
            return
        self.last_error = ""  # Ultima eroare nu descrie un flux recuperat.
        x = self.data.setdefault(sym, {})
        x.update(bid=bid, ask=ask, last=float(last) if last else x.get("last"), vol24=vol, ts_primit=primit, ts=primit)
        if ts_server is not None and ts_server <= primit + 5:          # ceasul imposibil (în viitor) nu se folosește
            x["ts_server"] = ts_server

    def _on_message(self, msg: str, primit: float | None = None):
        try:
            d = json.loads(msg)
        except Exception:  # noqa: BLE001
            return
        if d.get("channel") != "ticker":
            return
        primit = time.time() if primit is None else primit
        with self._lock:
            for t in d.get("data") or []:
                sym = self.ws2sym.get(t.get("symbol"))
                if sym:
                    self._pune(sym, t.get("bid"), t.get("ask"), t.get("last"), t.get("volume"), primit, _ts(t.get("timestamp")))
            self.last_msg = primit

    def _rest(self):
        """Rezerva: un apel pentru toate perechile, cel mult o dată la 5 s, numai cât timp fluxul tace."""
        if time.time() - self.ult_rest < 5:
            return
        self.ult_rest = time.time()
        try:
            tk = self._get(f"{REST}/Ticker")
        except Exception as e:  # noqa: BLE001
            self.last_error = f"rest: {e}"[:200]
            return
        primit = time.time()
        with self._lock:
            for k, t in tk.items():
                sym = self.key2sym.get(k)
                if sym:
                    self._pune(sym, (t.get("b") or [None])[0], (t.get("a") or [None])[0], (t.get("c") or [None])[0],
                               (t.get("v") or [None, None])[1], primit)

    # ---------- consumatorul (observatorul spot) ----------
    def healthy(self, max_age: float = 15.0) -> bool:
        return bool(self.ws2sym) and time.time() - self.last_msg < max_age

    def snapshot(self) -> dict:
        if not self.healthy():
            self._rest()
        with self._lock:
            return {k: dict(v) for k, v in self.data.items()}

    def stare(self) -> dict:
        return dict(piete=len(self.ws2sym), cu_cotatie=len(self.data), conectat=self.connected, reconectari=self.reconnects,
                    varsta_flux_s=round(time.time() - self.last_msg, 1) if self.last_msg else None, respinse=dict(self.respinse),
                    eroare=self.last_error or None, volum_min_usd=self.volum_min,
                    catalog_actualizat=self.ult_catalog or None)
