"""Flux continuu de prețuri de la Kraken Futures prin WebSocket, cu reconectare automată.
Dacă fluxul tace sau acoperă prea puține piețe, motorul revine singur la REST (rezerva).

[M26 §1] Ce s-a schimbat:
- fiecare mesaj ticker are ora serverului („time”, ms) separată de ora recepției; mesajele regresive (ora serverului mai mică decât
  a ultimului mesaj acceptat pentru aceeași piață), cotațiile încrucișate (bid > ask), prețurile lipsă și ceasul imposibil
  (ora serverului cu mult în viitor) se resping și se numără;
- vârsta fluxului, a cotației (ultima schimbare bid/ask) și a ultimei tranzacții (ultima schimbare a prețului „last”, sau
  ultima tranzacție reală din fluxul „trade” când e abonat) se păstrează separat;
- extremele (cel mai mare bid / cel mai mic ask) se țin PE CONSUMATOR: `snapshot(consumator)` resetează numai extremele acelui
  consumator, atomic, sub lacăt. Motorul și observatorul M26 nu-și mai fură unul altuia extremele;
- `vedere()` dă o copie imuabilă (MappingProxyType) a stării curente, fără să atingă extremele;
- fluxul „trade” (tranzacții reale cu ora și cantitatea lor) pentru toate piețele, cu deduplicare pe uid și refacere după
  întrerupere (instantaneul de la abonare); fluxul „book” numai pentru o listă mică de piețe (`set_carte`), cu verificarea
  secvenței și reabonare la gol. Ordinea din interiorul secundei nu se inventează: mesajele au ora lor.
"""
import json
import threading
import time
from types import MappingProxyType

WS_URL = "wss://futures.kraken.com/ws/v1"
WS_URL_DEMO = "wss://demo-futures.kraken.com/ws/v1"
CEAS_VIITOR_S = 5.0          # ora serverului cu mai mult de 5 s înaintea ceasului local = ceas imposibil
NIVELURI_CARTE = 5


def _num(x):
    try:
        return float(x) if x not in (None, "") else None
    except (TypeError, ValueError):
        return None


class TickerFeed:
    def __init__(self, url: str = WS_URL, tranzactii: bool = True):
        self.url = url
        self.id_to_symbol = {}
        self.data = {}           # simbol ccxt -> ticker
        self.last_msg = 0.0
        self.reconnects = 0
        self.connected = False
        self.last_error = ""
        self._lock = threading.Lock()
        self._extreme = {}       # consumator -> simbol -> extremele de la ultimul instantaneu al ACELUI consumator
        self.respinse = {"regresiv": 0, "incrucisat": 0, "lipsa_pret": 0, "ceas_imposibil": 0}
        self.tranzactii_on = tranzactii
        self._uid = {}           # simbol -> uid-urile tranzacțiilor văzute recent (deduplicare după reconectare)
        self.tranzactii = {}     # simbol -> listă (time_ms, primit_s, pret, cantitate, sens), golită de consumator
        self.carte_ids = set()
        self.carte = {}          # simbol -> {"bids": {pret: cant}, "asks": {...}, "seq": int, "ts": ms}
        self.goluri_carte = 0
        self.goluri_tranz = 0
        self._stop = threading.Event()
        self._ws = None
        self._thread = None

    def set_markets(self, markets: list):
        self.id_to_symbol = {m["id"]: m["symbol"] for m in markets}
        if self._ws is not None and self.connected:
            self._subscribe(self._ws)

    def set_carte(self, ids: list):
        """Piețele pentru care se ține cartea de ordine (puține: costă procesor)."""
        noi = set(ids) & set(self.id_to_symbol)
        if noi != self.carte_ids:
            self.carte_ids = noi
            if self._ws is not None and self.connected:
                self._subscribe_carte(self._ws, sorted(noi))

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
            if self.tranzactii_on:
                ws.send(json.dumps({"event": "subscribe", "feed": "trade", "product_ids": ids[i:i + 100]}))
        if self.carte_ids:
            self._subscribe_carte(ws, sorted(self.carte_ids))

    def _subscribe_carte(self, ws, ids):
        if ids:
            ws.send(json.dumps({"event": "subscribe", "feed": "book", "product_ids": list(ids)}))

    def _run(self):
        import websocket
        backoff = 1.0
        while not self._stop.is_set():
            def on_open(ws):
                self.connected = True
                with self._lock:
                    self.carte = {}          # starea cărții se reface din instantaneul de după abonare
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

    def _on_message(self, msg: str, primit: float | None = None):
        try:
            d = json.loads(msg)
        except Exception:
            return
        primit = time.time() if primit is None else primit
        feed = d.get("feed")
        if feed in ("trade", "trade_snapshot"):
            return self._on_trade(d, primit)
        if feed in ("book", "book_snapshot"):
            return self._on_book(d, primit)
        if feed not in ("ticker", "ticker_lite") or "product_id" not in d:
            return
        sym = self.id_to_symbol.get(d["product_id"])
        if not sym:
            return
        last = _num(d.get("last")) or _num(d.get("markPrice"))
        if not last or last <= 0:
            self.respinse["lipsa_pret"] += 1
            return
        t_srv = _num(d.get("time"))
        t_srv = t_srv / 1000.0 if t_srv else None
        if t_srv is not None and t_srv > primit + CEAS_VIITOR_S:
            self.respinse["ceas_imposibil"] += 1
            return
        bid, ask = _num(d.get("bid")), _num(d.get("ask"))
        if bid is not None and ask is not None and (bid <= 0 or ask <= 0 or bid > ask):
            self.respinse["incrucisat"] += 1
            return
        if bid is None or ask is None:
            bid = ask = None
        mark = _num(d.get("markPrice")) or last
        fr = _num(d.get("funding_rate"))
        with self._lock:
            prev = self.data.get(sym)
            if prev is not None and t_srv is not None and prev.get("ts_server") is not None and t_srv < prev["ts_server"]:
                self.respinse["regresiv"] += 1
                return
            ts_ev = t_srv if t_srv is not None else primit
            schimbat_cot = prev is None or (bid, ask) != (prev.get("bid"), prev.get("ask"))
            schimbat_last = prev is None or last != prev.get("last")
            x = {
                "last": last, "mark": mark,
                "spread": max((ask - bid) / last, 0.0) if bid is not None else 0.0005,
                # [CONT] R6: mijlocul cotației, ca la REST (exchange.tickers)
                "mid": (bid + ask) / 2 if bid is not None else None,
                "funding": (fr / mark) if (fr is not None and mark) else 0.0,
                "funding_cunoscut": fr is not None and bool(mark),
                "oi": float(d.get("openInterest") or 0),
                "vol24": float(d.get("volumeQuote") or 0),
                "change24": float(d.get("change") or 0),
                "ts": primit,                                  # ora recepției (compatibilitate)
                "ts_primit": primit, "ts_server": t_srv,       # [M26] ora serverului separată (None dacă lipsește)
                "ts_cotatie": ts_ev if schimbat_cot else prev.get("ts_cotatie", ts_ev),
                "ts_last": ts_ev if schimbat_last else prev.get("ts_last", ts_ev),
                "cotatie_bilaterala": bid is not None,
                "sursa_cotatie": "ws",
            }
            if prev is not None and prev.get("ts_tranzactie") is not None:
                x["ts_tranzactie"] = prev["ts_tranzactie"]
            if bid is not None:
                bs, as_ = _num(d.get("bid_size")), _num(d.get("ask_size"))
                x.update(bid=bid, ask=ask, bid_size=bs, ask_size=as_)
                for ext in self._extreme.values():                  # extremele fiecărui consumator, atomic
                    e = ext.get(sym)
                    if e is None:
                        ext[sym] = {"bid_max": bid, "bid_max_size": bs, "ask_min": ask, "ask_min_size": as_}
                    else:
                        if bid > e["bid_max"]:
                            e.update(bid_max=bid, bid_max_size=bs)
                        if ask < e["ask_min"]:
                            e.update(ask_min=ask, ask_min_size=as_)
            self.data[sym] = x
            self.last_msg = primit

    def _on_trade(self, d, primit):
        sym = self.id_to_symbol.get(d.get("product_id"))
        if not sym:
            return
        L = d.get("trades") if d.get("feed") == "trade_snapshot" else [d]
        with self._lock:
            vazute = self._uid.setdefault(sym, {})
            lista = self.tranzactii.setdefault(sym, [])
            for t in sorted(L or [], key=lambda z: (z.get("time") or 0, z.get("seq") or 0)):
                uid = t.get("uid") or f"{t.get('seq')}:{t.get('time')}"
                if uid in vazute:
                    continue
                px, q, tm = _num(t.get("price")), _num(t.get("qty")), _num(t.get("time"))
                if not px or px <= 0 or q is None or q <= 0 or not tm or tm / 1000 > primit + CEAS_VIITOR_S:
                    continue
                vazute[uid] = tm
                lista.append((int(tm), primit, px, q, 1 if t.get("side") == "buy" else -1))
                x = self.data.get(sym)
                if x is not None and (x.get("ts_tranzactie") or 0) < tm / 1000:
                    x["ts_tranzactie"] = tm / 1000
            if len(vazute) > 5000:                               # păstrăm cele mai noi uid-uri
                for k in sorted(vazute, key=vazute.get)[:2500]:
                    vazute.pop(k, None)
            if len(lista) > 20000:
                del lista[:-20000]

    def _on_book(self, d, primit):
        sym = self.id_to_symbol.get(d.get("product_id"))
        if not sym:
            return
        with self._lock:
            if d.get("feed") == "book_snapshot":
                self.carte[sym] = {"bids": {float(x["price"]): float(x["qty"]) for x in d.get("bids") or []},
                                   "asks": {float(x["price"]): float(x["qty"]) for x in d.get("asks") or []},
                                   "seq": int(d.get("seq") or 0), "ts": d.get("timestamp"), "primit": primit}
                return
            c = self.carte.get(sym)
            seq = int(d.get("seq") or 0)
            if c is None:
                return
            if seq != c["seq"] + 1:                          # gol de secvență: cartea nu mai e de încredere
                self.goluri_carte += 1
                self.carte.pop(sym, None)
                if self._ws is not None and self.connected:
                    try:
                        self._ws.send(json.dumps({"event": "unsubscribe", "feed": "book", "product_ids": [d["product_id"]]}))
                        self._ws.send(json.dumps({"event": "subscribe", "feed": "book", "product_ids": [d["product_id"]]}))
                    except Exception:  # noqa: BLE001
                        pass
                return
            parte = c["bids"] if d.get("side") == "buy" else c["asks"]
            px, q = float(d["price"]), float(d.get("qty") or 0)
            if q <= 0:
                parte.pop(px, None)
            else:
                parte[px] = q
            c.update(seq=seq, ts=d.get("timestamp"), primit=primit)

    # ---------- folosit de motor ----------
    def healthy(self, min_cover: float = 0.8, max_age: float = 15.0) -> bool:
        if not self.id_to_symbol or time.time() - self.last_msg > max_age:
            return False
        acum = time.time()
        fresh = sum(1 for t in list(self.data.values()) if acum - t["ts"] < 120)
        return fresh >= min_cover * len(self.id_to_symbol)

    def snapshot(self, consumator: str = "motor") -> dict:
        """Copia stării pentru un consumator, cu extremele LUI de la instantaneul lui anterior; numai ale lui se resetează."""
        with self._lock:
            ext = self._extreme.setdefault(consumator, {})
            out = {}
            for k, v in self.data.items():
                x = dict(v)
                if "bid" in x:
                    e = ext.get(k) or {"bid_max": x["bid"], "bid_max_size": x.get("bid_size"),
                                       "ask_min": x["ask"], "ask_min_size": x.get("ask_size")}
                    x.update(e)
                out[k] = x
            self._extreme[consumator] = {}
            return out

    def vedere(self) -> MappingProxyType:
        """Copie imuabilă a stării curente (fără extreme, fără reset) pentru consumatorii care doar citesc."""
        with self._lock:
            return MappingProxyType({k: MappingProxyType(dict(v)) for k, v in self.data.items()})

    def ia_tranzactii(self) -> dict:
        """Tranzacțiile reale primite de la ultima citire (golește lista)."""
        with self._lock:
            out, self.tranzactii = self.tranzactii, {}
            return out

    def dezechilibru_carte(self, n: int = NIVELURI_CARTE) -> dict:
        """(volum bid − volum ask) / (bid + ask) pe primele n niveluri, numai pentru cărțile întregi."""
        out = {}
        with self._lock:
            for s, c in self.carte.items():
                b = sorted(c["bids"].items(), reverse=True)[:n]
                a = sorted(c["asks"].items())[:n]
                vb, va = sum(q for _, q in b), sum(q for _, q in a)
                if vb + va > 0 and b and a and b[0][0] < a[0][0]:
                    out[s] = {"dezechilibru": (vb - va) / (vb + va), "ts": c.get("ts"), "primit": c.get("primit")}
        return out

    def status(self) -> dict:
        return {"conectat": self.connected, "piete": len(self.data), "reconectari": self.reconnects,
                "ultimul_mesaj_s": round(time.time() - self.last_msg, 1) if self.last_msg else None,
                "ultima_eroare": self.last_error, "respinse": dict(self.respinse),
                "carte": len(self.carte), "goluri_carte": self.goluri_carte}
