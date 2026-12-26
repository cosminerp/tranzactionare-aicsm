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

[25.12.2026] Kraken închide fluxul de mai sus la 1 martie 2027. Îi ia locul fluxul unificat (spot + derivate), `WS_URL_NOU`, cu mesajele din
WebSocket v2. `TickerFeed` le vorbește pe amândouă (după adresă) și dă mai departe exact aceleași structuri. Ce diferă la cel nou, văzut pe viu
(sonda din 25.12.2026, 190 de piețe):
- tickerul vine, ca la cel vechi, cel mult o dată pe secundă și piață, dar numai dacă s-a schimbat ceva. Pe o conexiune vie (heartbeat la fiecare
  secundă) tăcerea înseamnă deci „neschimbat”. Nu e luat de bun: fiecare citire REST verifică perechile tăcute, iar cotația lor se socotește
  proaspătă numai cât timp verificarea iese (≥ 90% la fel). `event_trigger` e refuzat la derivate;
- are mark, finanțare, contracte deschise și volum în USD, deși documentația nu le pomenește. Dacă lipsesc, vin din ultima citire REST a motorului;
- mesajele pot veni târziu: ora primirii pare proaspătă, cotația e veche. Ora serverului o arată (`_ceas`): cotația primește vârsta adevărată, iar
  peste TARZIU_MAX_S fluxul nu mai e bun. Cartea de ordine (5 din 6 mesaje) are conexiunea ei, ca să nu țină cotațiile în loc;
- „trade” nu are instantaneu la derivate: ce s-a tranzacționat cât conexiunea a fost căzută nu se mai află. `trade_id` spune câte lipsesc;
- cartea nu are secvență, ci sumă de control CRC32 pe primele 10 niveluri.
`FluxDublu` ține fluxul nou ca principal și îl pornește pe cel vechi numai când cel nou nu e bun; motorul vede tot o singură față.
"""
import collections
import json
import re
import select
import threading
import time
import zlib
from datetime import datetime
from pathlib import Path
from types import MappingProxyType

WS_URL = "wss://futures.kraken.com/ws/v1"                    # dispare la 1 martie 2027
WS_URL_DEMO = "wss://demo-futures.kraken.com/ws/v1"
VECHI_PANA = 1803254400                                      # 22 februarie 2027: cu o săptămână înainte de închidere, steagul „vechi” nu mai contează
WS_URL_NOU = "wss://uws.kraken.com/v2/public"                # docs.kraken.com/exchange/api-reference/unified-websocket
VECHI_PANA_LA = 1_803_859_200                                # 2027-03-01 00:00 UTC
CEAS_VIITOR_S = 5.0          # ora serverului cu mai mult de 5 s înaintea ceasului local = ceas imposibil
NIVELURI_CARTE = 5
RASPUNS_S = 30.0             # un server care primește conexiunea și apoi nu mai spune nimic ar ține firul blocat pentru totdeauna
# fluxul nou
ADANCIME = 10                # nivelurile cerute; suma de control e pe primele 10
PING_S = 25.0                # documentația cere cel puțin un ping la 60 s
TACUT_MAX_S = 15.0           # heartbeat-ul vine la ~1 s: 15 s fără niciun mesaj = conexiune moartă
CONFLARE_S = 0.2             # din rafala unei piețe se prelucrează cel mult un mesaj la 0,2 s, mereu și ultimul (fluxul vechi dădea unul pe secundă)
TACERE_S = 3.0               # o pereche e „tăcută” la o citire REST dacă n-a avut mesaje în cele 3 s dinaintea ei
TACERE_MIN, TACERE_BUN = 20, .9
TARZIU_S, TARZIU_MAX_S = 2.0, 5.0   # peste 2 s de întârziere cotația primește vârsta adevărată; peste 5 s fluxul nu mai e bun
CADERI_MAX, CADERI_IN_S = 3, 1800.0  # de la 3 căderi în 30 de minute se preferă fluxul vechi, cât există
REST_MAX_S = 300.0           # mark, finanțare și volum mai vechi de atât nu se mai folosesc
DEPARTE = .02                # mijlocul fluxului la peste 2% de REST: altă piață, altă unitate sau flux rămas în urmă


def _num(x):
    try:
        return float(x) if x not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _ora(x):
    """Secunde UTC dintr-o oră RFC3339 („2023-09-25T09:04:31.742648Z”), sau None."""
    try:
        return datetime.fromisoformat(x).timestamp()
    except (TypeError, ValueError):
        return None


def suma_carte(asks: list, bids: list) -> int:
    """CRC32 din documentația v2: primele 10 asks (crescător), apoi 10 bids (descrescător), textul prețului și al cantității fără punct și
    fără zerourile din față. `asks`, `bids`: [(preț, cantitate)] ca text, exact cum au venit."""
    t = "".join(x.replace(".", "").lstrip("0") for p, q in (*asks[:10], *bids[:10]) for x in (p, q))
    return zlib.crc32(t.encode())


class TickerFeed:
    def __init__(self, url: str = WS_URL, tranzactii: bool = True, numai_carte: bool = False):
        self.url = url
        self.nou = "/v2" in url          # protocolul fluxului unificat
        self.numai_carte = numai_carte
        self._cartea = None              # [flux nou] al doilea TickerFeed, numai cu cartea de ordine, pe conexiunea lui
        self._req = 0
        self.sistem = None               # starea anunțată de Kraken: online, maintenance, …
        self.anunturi = []               # urgențe și întrețineri anunțate de Kraken, ca text
        self.abonari = {"bune": 0, "refuzate": 0, "ultimele_refuzuri": []}
        self.conflate = 0
        self.ping_ms = None
        self._amanate, self._prelucrat = {}, {}      # id -> (mesajul, ora primirii) neprelucrat încă; id -> ora ultimei prelucrări
        self._viu = self._srv = 0.0                  # ora ultimului mesaj de orice fel; cea mai mare oră a serverului văzută
        self._dif = [0, float("inf"), float("inf")]  # [fereastra de 5 min, cea mai mică (ora primirii − ora serverului) în ea, în cea dinainte]
        self._intarzieri = collections.deque(maxlen=3)   # [secunda, întârzierea celui mai puțin întârziat mesaj din ea]
        self.cotatii_tarzii = 0                      # cotații venite cu peste TARZIU_S întârziere
        self.caderi = collections.deque(maxlen=50)   # orele la care s-a rupt conexiunea
        self._cauza = None                           # de ce am închis noi conexiunea de acum
        self._ult_trz = {}                           # simbol -> ultimul trade_id văzut
        self._pe_conexiune = set()                   # piețele care au primit cotația pe conexiunea de acum
        self._rest, self._conf = {}, {}              # simbol -> citirea REST folosită; simbol -> (ora, ora serverului) la care REST a confirmat cotația
        self._indoielnice = set()                    # tăcute, dar diferite de REST la ultima verificare
        self._tacere = collections.deque(maxlen=20)  # (la fel, diferite) printre perechile tăcute, pe citiri REST
        self._departe = (0, 0, 0.0)                  # la ultima citire REST: piețe la peste DEPARTE, câte s-au comparat, ora
        self._rest_ult = 0.0                         # ora ultimei citiri REST folosite
        self._sume = [0, 0]                          # sume de control ale cărții: bune, greșite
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
        vechi, self.id_to_symbol = self.id_to_symbol, {m["id"]: m["symbol"] for m in markets}
        if self._cartea:
            self._cartea.set_markets(markets)
        if self._ws is None or not self.connected or self.numai_carte:
            return
        if not self.nou:
            self._subscribe(self._ws)
            return
        scoase = [i for i in vechi if i not in self.id_to_symbol]       # fluxul nou refuză o a doua abonare: se cere numai diferența
        with self._lock:
            for i in scoase:
                self.data.pop(vechi[i], None)
                self._pe_conexiune.discard(vechi[i])
        self._aboneaza(self._ws, "unsubscribe", scoase)
        self._aboneaza(self._ws, "subscribe", [i for i in self.id_to_symbol if i not in vechi])

    def set_carte(self, ids: list):
        """Piețele pentru care se ține cartea de ordine (puține: costă procesor)."""
        noi, vechi = set(ids) & set(self.id_to_symbol), self.carte_ids
        if self.nou and not self.numai_carte:
            self.carte_ids = noi
            if noi and self._cartea is None:
                self._cartea = TickerFeed(self.url, tranzactii=False, numai_carte=True)
                self._cartea.set_markets([{"id": i, "symbol": s} for i, s in self.id_to_symbol.items()])
                self._cartea.set_carte(noi)
                if self._thread is not None:
                    self._cartea.start()
            elif self._cartea:
                self._cartea.set_carte(noi)
            return
        if noi != vechi:
            self.carte_ids = noi
            if self._ws is not None and self.connected:
                if self.nou and vechi - noi:
                    self._cere(self._ws, "unsubscribe", "book", sorted(vechi - noi))
                    with self._lock:
                        for i in vechi - noi:
                            self.carte.pop(self.id_to_symbol.get(i), None)
                self._subscribe_carte(self._ws, sorted(noi - vechi if self.nou else noi))

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True, name="flux-kraken-carte" if self.numai_carte else "flux-kraken-nou" if self.nou else "flux-kraken-vechi")
            self._thread.start()
            if self._cartea:
                self._cartea.start()

    def stop(self):
        self._stop.set()
        if self._cartea:
            self._cartea.stop()
        try:
            if self._ws:
                self._ws.close()
        except Exception:
            pass

    # ---------- conexiune ----------
    def _cere(self, ws, ce: str, canal: str, ids: list):
        """O cerere de (dez)abonare, în limba fluxului."""
        if not self.nou:
            ws.send(json.dumps({"event": ce, "feed": canal, "product_ids": list(ids)}))
            return
        p = {"channel": canal, "asset_class": "derivatives", "symbol": list(ids)}
        if canal == "book":
            p["depth"] = ADANCIME
        if ce == "subscribe":
            p["snapshot"] = True
        self._req += 1
        ws.send(json.dumps({"method": ce, "params": p, "req_id": self._req}))

    def _aboneaza(self, ws, ce: str, ids: list):
        for i in range(0, len(ids), 100):
            self._cere(ws, ce, "ticker", ids[i:i + 100])
            if self.tranzactii_on:
                self._cere(ws, ce, "trade", ids[i:i + 100])

    def _subscribe(self, ws):
        if not self.numai_carte:
            self._aboneaza(ws, "subscribe", list(self.id_to_symbol))
        if self.carte_ids and (self.numai_carte or not self.nou):
            self._subscribe_carte(ws, sorted(self.carte_ids))

    def _subscribe_carte(self, ws, ids):
        if ids:
            self._cere(ws, "subscribe", "book", ids)

    def _run(self):
        import websocket
        websocket.setdefaulttimeout(RASPUNS_S)
        backoff = 1.0
        while not self._stop.is_set():
            deschisa = []

            def on_open(ws):
                deschisa.append(1)
                self._cauza = None
                with self._lock:
                    self.carte = {}          # starea cărții se reface din instantaneul de după abonare
                    self._pe_conexiune, self._amanate, self._prelucrat, self._sume = set(), {}, {}, [0, 0]
                    self.abonari = {"bune": 0, "refuzate": 0, "ultimele_refuzuri": []}
                    self._intarzieri.clear()
                self._viu, self._dif = time.time(), [0, float("inf"), float("inf")]
                self.connected = True
                self._subscribe(ws)
                if self.nou:
                    threading.Thread(target=self._puls, args=(ws,), daemon=True, name="flux-kraken-puls").start()

            def on_message(ws, msg):
                self._on_message(msg)

            def on_close(ws, *a):
                self.connected = False

            self._ws = websocket.WebSocketApp(self.url, on_open=on_open, on_message=on_message,
                                              on_close=on_close, on_error=self._on_error)
            started = time.time()
            try:
                # verificarea UTF-8 a bibliotecii, scrisă în Python, costa ~100 µs de GIL pe mesaj (prelucrarea noastră: 10); json o face oricum.
                # La fluxul nou pulsul îl ține `_puls` (ping-ul din documentație, tăcerea, întârzierea), nu biblioteca: ea a tăiat o conexiune care încă
                # primea mesaje, fiindcă răspunsul la ping nu venise în 10 s. `ping_timeout` rămâne cât așteaptă ea un mesaj înainte să vadă un `close()`
                self._ws.run_forever(ping_interval=0 if self.nou else 30, ping_timeout=10, skip_utf8_validation=True)
            except Exception as e:
                self.last_error = f"{type(e).__name__}: {e}"[:200]
            self.connected = False
            if self._stop.is_set():
                break
            if deschisa:                           # o conexiune care nici n-a pornit nu e o cădere (ex. internetul întrerupt)
                self.caderi.append(time.time())
            self.reconnects += 1
            backoff = 1.0 if time.time() - started > 60 else min(backoff * 2, 60)  # reconectare cu pauză crescătoare
            self._stop.wait(backoff)

    def _on_error(self, ws, e):
        self.last_error = self._cauza or f"{type(e).__name__}: {e}"[:200]

    def _puls(self, ws):
        """[flux nou] Ping-ul cerut de documentație și închiderea unei conexiuni care tace sau rămâne în urmă un minut (reconectarea o face `_run`)."""
        ultim = la_timp = time.time()
        while not self._stop.wait(2) and self._ws is ws and self.connected:
            acum, tarziu = time.time(), self.intarziere()
            try:
                if tarziu <= TARZIU_MAX_S or self.ocupat():
                    la_timp = acum
                if acum - self._viu > TACUT_MAX_S or acum - la_timp > 60:
                    self.last_error = self._cauza = f"niciun mesaj de {acum - self._viu:.0f} s" if acum - self._viu > TACUT_MAX_S else f"mesajele veneau cu {tarziu:.0f} s întârziere"
                    ws.close()
                    return
                if acum - ultim >= PING_S:
                    self._req += 1
                    ultim, self._ping = acum, (self._req, acum)
                    ws.send(json.dumps({"method": "ping", "req_id": self._req}))
            except Exception as e:  # noqa: BLE001 — conexiunea s-a închis între timp
                self.last_error = f"{type(e).__name__}: {e}"[:200]
                return

    def _on_message(self, msg, primit: float | None = None):
        primit = time.time() if primit is None else primit
        if self.nou:
            return self._primeste_nou(msg.encode() if isinstance(msg, str) else msg, primit)
        try:
            d = json.loads(msg)
        except Exception:
            return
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
        self._pune(sym, primit, t_srv, last, bid, ask, _num(d.get("bid_size")), _num(d.get("ask_size")), {
            "mark": mark,
            "funding": (fr / mark) if (fr is not None and mark) else 0.0,
            "funding_cunoscut": fr is not None and bool(mark),
            "oi": float(d.get("openInterest") or 0),
            "vol24": float(d.get("volumeQuote") or 0),
            "change24": float(d.get("change") or 0)})

    def _pune(self, sym, primit, t_srv, last, bid, ask, bs, as_, rest: dict):
        """Cotația verificată, în structura pe care o citesc consumatorii. `primit` = ora la care a venit sau, dacă a venit târziu, trebuia să vină."""
        with self._lock:
            prev = self.data.get(sym)
            if prev is not None and t_srv is not None and prev.get("ts_server") is not None and t_srv < prev["ts_server"]:
                self.respinse["regresiv"] += 1
                return
            ts_ev = t_srv if t_srv is not None else primit
            schimbat_cot = prev is None or (bid, ask) != (prev.get("bid"), prev.get("ask"))
            schimbat_last = prev is None or last != prev.get("last")
            x = {
                "last": last, **rest,
                "spread": max((ask - bid) / last, 0.0) if bid is not None else 0.0005,
                # [CONT] R6: mijlocul cotației, ca la REST (exchange.tickers)
                "mid": (bid + ask) / 2 if bid is not None else None,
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
                x.update(bid=bid, ask=ask, bid_size=bs, ask_size=as_)
                self._extremele(sym, bid, ask, bs, as_)
            self.data[sym] = x
            self.last_msg = primit

    def _extremele(self, sym, bid, ask, bs, as_):
        for ext in self._extreme.values():                  # extremele fiecărui consumator, atomic (sub lacăt)
            e = ext.get(sym)
            if e is None:
                ext[sym] = {"bid_max": bid, "bid_max_size": bs, "ask_min": ask, "ask_min_size": as_}
            else:
                if bid > e["bid_max"]:
                    e.update(bid_max=bid, bid_max_size=bs)
                if ask < e["ask_min"]:
                    e.update(ask_min=ask, ask_min_size=as_)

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

    # ---------- fluxul nou (WebSocket v2, `asset_class: derivatives`) ----------
    def _primeste_nou(self, b: bytes, primit: float):
        """Un mesaj de pe fluxul nou. În rafală, cotația aceleiași piețe se prelucrează cel mult o dată la CONFLARE_S; ultimul mesaj nu se pierde:
        îl prelucrează mesajul următor sau primul consumator care citește."""
        self._viu = primit
        if self.data:
            self.last_msg = primit                             # și heartbeat-ul spune că ce știm e valabil
        if b.startswith(b'{"channel":"ticker","type":"update"') and b.count(b'"symbol":"') == 1:
            i = b.index(b'"symbol":"') + 10
            id_ = b[i:b.index(b'"', i)]
            if primit - self._prelucrat.get(id_, 0.0) < CONFLARE_S:
                self._amanate[id_] = (b, primit)
                self.conflate += 1
                return
            self._amanate.pop(id_, None)
            self._prelucrat[id_] = primit
        self._prelucreaza(b, primit)

    def _goleste_amanate(self):
        for id_ in list(self._amanate):
            m = self._amanate.pop(id_, None)
            if m is not None:
                self._prelucrat[id_] = m[1]
                self._prelucreaza(*m)

    def _prelucreaza(self, b: bytes, primit: float):
        try:                                                   # la carte, textul numerelor intră în suma de control, deci rămâne text
            d = json.loads(b, parse_float=str, parse_int=str) if re.search(rb'"channel"\s*:\s*"book"', b[:80]) else json.loads(b)
            canal, date = d.get("channel"), d.get("data") or []
            if canal == "ticker":
                for x in date:
                    self._ticker_nou(x, primit, d.get("type") == "snapshot")
            elif canal == "trade":
                self._tranzactii_noi(date, primit)
            elif canal == "book":
                for x in date:
                    self._carte_noua(x, d.get("type") == "snapshot", primit)
            elif canal == "status":
                x = date[0] if date else {}
                self.sistem = x.get("futures_exchange") or x.get("system") or self.sistem
                self.anunturi = [str(a)[:300] for k in ("emergency", "upcoming_maintenance") for a in x.get(k) or []][:5]
            elif d.get("method") == "pong":
                if d.get("req_id") == getattr(self, "_ping", (None,))[0]:
                    self.ping_ms = round((primit - self._ping[1]) * 1000, 1)
            elif d.get("method") == "subscribe" or d.get("error"):
                if d.get("success"):
                    self.abonari["bune"] += 1
                else:
                    self._refuz(d)
        except (ValueError, TypeError, KeyError, AttributeError, IndexError) as e:
            self.respinse["neinteles"] = self.respinse.get("neinteles", 0) + 1
            self.last_error = f"mesaj neînțeles: {type(e).__name__}: {e}"[:200]

    def _refuz(self, d: dict):
        """O abonare refuzată, ex. o piață care nu există pe fluxul nou; celelalte merg mai departe."""
        piata = d.get("symbol") or (d.get("result") or {}).get("symbol") or "?"
        self.abonari["refuzate"] += 1
        self.abonari["ultimele_refuzuri"] = (self.abonari["ultimele_refuzuri"] + [f"{piata}: {d.get('error')}"[:120]])[-8:]

    def _ticker_nou(self, x: dict, primit: float, instantaneu: bool = False):
        sym = self.id_to_symbol.get(x.get("symbol"))
        if not sym:
            return
        r = self._rest.get(sym)
        r = r if r and primit - (r.get("ts_primit") or 0) <= REST_MAX_S else {}
        mark, fr = _num(x.get("mark")), _num(x.get("funding_rate"))
        last = _num(x.get("last")) or mark or _num(r.get("mark")) or _num(r.get("last"))
        if not last or last <= 0:
            self.respinse["lipsa_pret"] += 1
            return
        t_srv = _ora(x.get("timestamp"))
        if t_srv is not None and t_srv > primit + CEAS_VIITOR_S:
            self.respinse["ceas_imposibil"] += 1
            return
        bid, ask = _num(x.get("bid")), _num(x.get("ask"))
        if not bid or not ask:                                 # o parte goală a cărții: fără cotație bilaterală
            bid = ask = None
        elif bid <= 0 or ask <= 0 or bid > ask:
            self.respinse["incrucisat"] += 1
            return
        tarziu = self._ceas(t_srv, primit)
        tarziu = tarziu if tarziu > TARZIU_S and not instantaneu else 0.0      # instantaneul are ora ultimei schimbări, dar spune cum e acum
        self.cotatii_tarzii += tarziu > 0
        self._pe_conexiune.add(sym)
        self._indoielnice.discard(sym)
        self._conf.pop(sym, None)
        mark = mark or _num(r.get("mark")) or last
        cunoscut = fr is not None or bool(r.get("funding_cunoscut"))
        funding = fr / mark if fr is not None else (_num(r.get("funding")) or 0.0) if cunoscut else 0.0
        self._pune(sym, primit - tarziu, t_srv, last, bid, ask, _num(x.get("bid_qty")), _num(x.get("ask_qty")), {
            "mark": mark, "funding": funding, "funding_cunoscut": cunoscut,
            "oi": _num(x.get("open_interest")) or _num(r.get("oi")) or 0.0,
            "vol24": _num(x.get("volume_quote")) or _num(r.get("vol24")) or (_num(x.get("volume")) or 0.0) * (_num(x.get("vwap")) or last),
            "change24": _num(x.get("change_pct")) or 0.0})

    def _ceas(self, t_srv, primit) -> float:
        """Cu câte secunde a venit mesajul mai târziu decât cel mai rapid din ultimele 5–10 minute: așa se scad singure diferența de ceas și drumul."""
        if not t_srv:
            return 0.0
        d, sec, D = primit - t_srv, int(primit), self._dif
        if sec // 300 > D[0]:
            D[:] = sec // 300, float("inf"), D[1]
        D[1] = min(D[1], d)
        tarziu, L = d - min(D[1], D[2]), self._intarzieri
        self._srv = max(self._srv, t_srv)
        if L and L[-1][0] == sec:
            L[-1][1] = min(L[-1][1], tarziu)
        else:
            L.append([sec, tarziu])
        return tarziu

    def intarziere(self) -> float:
        """[flux nou] Cu câte secunde vin mesajele în urmă, de 3 secunde încoace. Mesajele vin în ordine: unul la timp arată că nu așteaptă altele."""
        L = list(self._intarzieri)
        return min(x for _, x in L) if len(L) == 3 else 0.0

    def ocupat(self) -> bool:
        """Întârzierea e a noastră? Da, dacă datele au sosit și firul fluxului nu apucă să le citească: socketul are mereu ceva de citit."""
        try:
            for _ in range(5):
                if not select.select([self._ws.sock.sock], [], [], 0)[0]:
                    return False
                time.sleep(.02)
            return self.connected
        except Exception:  # noqa: BLE001 — conexiunea s-a închis între timp
            return False

    def impaca(self, rest: dict, ceruta_la: float = 0.0):
        """Leagă fluxul de ultima citire REST a motorului (simbol -> ticker; `ceruta_la` = ora la care a plecat cererea, deci cotațiile ei nu sunt
        mai vechi de atât). 1. O ține la îndemână pentru câmpurile care ar lipsi dintr-un mesaj. 2. Pentru perechile tăcute compară bid/ask: la
        fel = cotația e confirmată la ora cererii; diferit = se ia cotația REST, mai nouă. 3. Ține socoteala: dacă sub 90% dintre cele tăcute
        sunt la fel, tăcerea nu mai trece drept „neschimbat”."""
        if not self.nou or not rest:
            return
        self._goleste_amanate()
        in_urma = self.intarziere() > TARZIU_S                 # atunci diferența vine din întârziere, nu din tăcere
        fel = diferit = comparate = departe = 0
        with self._lock:
            for sym in self.id_to_symbol.values():
                r = rest.get(sym)
                t = (r or {}).get("ts_primit") or (r or {}).get("ts")
                if not t or t <= (self._rest.get(sym) or {}).get("ts_primit", 0.0):
                    continue
                self._rest[sym], self._rest_ult = dict(r, ts_primit=t), max(self._rest_ult, t)
                x = self.data.get(sym)
                if x is None:
                    continue
                b, a = _num(r.get("bid")), _num(r.get("ask"))
                la = min(ceruta_la or t - TACERE_S, t)
                a_tacut = sym in self._pe_conexiune and x["ts_primit"] < la - TACERE_S      # altfel citirea REST poate fi mai veche decât mesajul
                if not x.get("mid"):
                    continue
                if not b or not a or b > a:                    # REST nu mai are cotație pe ambele părți (ex. piață suspendată): nici a noastră nu mai e sigură
                    if a_tacut:
                        self._indoielnice.add(sym)
                    continue
                comparate += 1
                departe += abs(x["mid"] / ((b + a) / 2) - 1) > DEPARTE
                if not a_tacut:
                    continue
                if abs(b / x["bid"] - 1) < 1e-9 and abs(a / x["ask"] - 1) < 1e-9:
                    fel += 1
                    self._indoielnice.discard(sym)
                else:
                    diferit += 1
                    self._indoielnice.add(sym)
                    bs, as_ = _num(r.get("bid_size")), _num(r.get("ask_size"))
                    x.update(bid=b, ask=a, bid_size=bs, ask_size=as_, mid=(a + b) / 2, spread=max((a - b) / x["last"], 0.0), ts_cotatie=la)
                    self._extremele(sym, b, a, bs, as_)
                self._conf[sym] = (la, la - min(self._dif[1:]) if self._srv else 0.0)
            if comparate:
                self._departe = (departe, comparate, time.time())
            if (fel or diferit) and not in_urma:
                self._tacere.append((fel, diferit))

    def tacere(self) -> tuple:
        """(perechi tăcute la fel cu REST, câte au fost verificate) pe ultimele 20 de citiri."""
        fel = sum(a for a, _ in self._tacere)
        return fel, fel + sum(b for _, b in self._tacere)

    def _neschimbat(self) -> bool:
        fel, n = self.tacere()
        return n >= TACERE_MIN and fel >= TACERE_BUN * n

    def _la_zi(self) -> dict:
        """[flux nou, sub lacăt] simbol -> (ora recepției, ora serverului) până la care cotația e sigur neschimbată."""
        if not self.nou:
            return {}
        tarziu = self.intarziere()
        viu = (self._viu - (tarziu if tarziu > TARZIU_S else 0.0), self._srv) if self.connected and self._neschimbat() else None
        out = {}
        for sym, x in self.data.items():
            c = self._conf.get(sym, (0.0, 0.0))
            # tăcerea contează numai la piețele pe care REST încă le arată: una scoasă de la tranzacționare tace și ea
            if (viu and sym in self._pe_conexiune and sym not in self._indoielnice
                    and (self._rest.get(sym) or {}).get("ts_primit", 0.0) >= self._rest_ult - 60):
                c = (max(c[0], viu[0]), max(c[1], viu[1]))
            if c[0] > x["ts_primit"]:
                out[sym] = (c[0], max(c[1], x.get("ts_server") or 0.0) or None)
        return out

    def _copii(self) -> dict:
        """[sub lacăt] Copia cotațiilor, cu orele aduse la zi."""
        zi = self._la_zi()
        return {k: dict(v, ts=zi[k][0], ts_primit=zi[k][0], ts_server=zi[k][1]) if k in zi else dict(v) for k, v in self.data.items()}

    def _tranzactii_noi(self, date: list, primit: float):
        pe_piata = {}
        for t in date:
            tm = _ora(t.get("timestamp"))
            if tm:
                pe_piata.setdefault(t.get("symbol"), []).append(
                    {"uid": f"v2:{t.get('trade_id')}", "seq": t.get("trade_id"), "time": round(tm * 1000), "price": t.get("price"), "qty": t.get("qty"), "side": t.get("side")})
                self._ceas(tm if tm <= primit + CEAS_VIITOR_S else None, primit)
        for id_, L in pe_piata.items():
            for k in sorted(t["seq"] for t in L if isinstance(t["seq"], int)):     # numărătoare fără salturi pe fiecare piață: un salt = tranzacții pierdute
                ult = self._ult_trz.get(id_)
                self.goluri_tranz += max(k - ult - 1, 0) if ult else 0
                self._ult_trz[id_] = max(k, ult or 0)
            self._on_trade({"feed": "trade_snapshot", "product_id": id_, "trades": L}, primit)

    def _carte_noua(self, x: dict, instantaneu: bool, primit: float):
        id_ = x.get("symbol")
        sym = self.id_to_symbol.get(id_)
        if not sym or id_ not in self.carte_ids:
            return
        with self._lock:
            if instantaneu:
                self.carte[sym] = {"bids": {}, "asks": {}, "text": {}, "seq": 0, "ts": None, "primit": primit}
            c = self.carte.get(sym)
            if c is None:
                return
            for parte in ("bids", "asks"):
                L = c[parte]
                for n in x.get(parte) or []:
                    px, q = float(n["price"]), float(n["qty"])
                    if q <= 0:
                        L.pop(px, None)
                    else:
                        L[px] = q
                        c["text"][parte, px] = (n["price"], n["qty"])
                if len(L) > ADANCIME:                          # serverul nu trimite ștergerea nivelurilor ieșite din adâncimea cerută
                    for px in sorted(L, reverse=parte == "bids")[ADANCIME:]:
                        L.pop(px)
            tm = _ora(x.get("timestamp"))
            self._ceas(tm, primit)
            c.update(ts=round(tm * 1000) if tm else None, primit=primit)
            c["text"] = {k: v for k, v in c["text"].items() if k[1] in c[k[0]]}
            suma = suma_carte([c["text"]["asks", p] for p in sorted(c["asks"])], [c["text"]["bids", p] for p in sorted(c["bids"], reverse=True)])
            bun = x.get("checksum") is None or int(x["checksum"]) == suma
            self._sume[0 if bun else 1] += 1
            # dacă nicio sumă nu iese (alt format la derivate decât în documentație), rămâne verificarea bid < ask din `dezechilibru_carte`
            if bun or (self._sume[0] == 0 and self._sume[1] > 5):
                return
            self.goluri_carte += 1
            self.carte.pop(sym, None)
        try:
            self._cere(self._ws, "unsubscribe", "book", [id_])
            self._cere(self._ws, "subscribe", "book", [id_])
        except Exception:  # noqa: BLE001 — conexiunea s-a închis: cartea se reface la reconectare
            pass

    def de_ce_nu(self) -> str | None:
        """Motivul pentru care fluxul nu e bun acum, sau None. Pentru jurnal și pentru alegerea dintre fluxuri."""
        if not self.connected:
            return "neconectat" + (f" ({self.last_error})" if self.last_error else "")
        if not self.healthy():
            d, n, _ = self._departe
            if self._abatut():
                return f"{d} din {n} piețe sunt la peste {DEPARTE:.0%} de prețul REST"
            if self.nou and self.intarziere() > TARZIU_MAX_S:
                return f"mesajele vin cu {self.intarziere():.0f} s întârziere"
            ab = self.abonari
            return (f"cotații proaspete pe {self._proaspete()} din {len(self.id_to_symbol)} piețe, ultimul mesaj acum {min(time.time() - self.last_msg, 9999):.0f} s"
                    + (f", {ab['refuzate']} abonări refuzate ({'; '.join(ab['ultimele_refuzuri'][-2:])})" if ab["refuzate"] else "")
                    + (f", starea Kraken: {'; '.join([str(self.sistem), *self.anunturi])}" if self.sistem not in (None, "online") or self.anunturi else ""))
        return None

    def nesigur(self) -> str | None:
        """[flux nou] Motiv de a prefera fluxul vechi, cât există: cotația se schimbă fără să fim anunțați sau conexiunea cade des."""
        (fel, n), k = self.tacere(), self.caderi_recente()
        if not self.nou:
            return None
        if n >= TACERE_MIN and fel < TACERE_BUN * n:
            return f"numai {fel} din {n} perechi tăcute aveau bid/ask-ul la zi"
        return f"{k} căderi în ultimele {CADERI_IN_S / 60:.0f} de minute (ultima: {self.last_error or 'închisă de server'})" if k >= CADERI_MAX else None

    def caderi_recente(self) -> int:
        return sum(time.time() - t < CADERI_IN_S for t in list(self.caderi))

    def _abatut(self) -> bool:
        d, n, la = self._departe
        return n >= 20 and d > .2 * n and time.time() - la < 90

    def _proaspete(self) -> int:
        acum = time.time()
        with self._lock:
            zi = self._la_zi()
            return sum(1 for k, t in self.data.items() if acum - (zi[k][0] if k in zi else t["ts"]) < 120)

    # ---------- folosit de motor ----------
    def healthy(self, min_cover: float = 0.8, max_age: float = 15.0) -> bool:
        if not self.id_to_symbol or time.time() - self.last_msg > max_age or self._abatut() or (self.nou and self.intarziere() > TARZIU_MAX_S):
            return False
        return self._proaspete() >= min_cover * len(self.id_to_symbol)

    def snapshot(self, consumator: str = "motor") -> dict:
        """Copia stării pentru un consumator, cu extremele LUI de la instantaneul lui anterior; numai ale lui se resetează."""
        self._goleste_amanate()
        with self._lock:
            ext = self._extreme.setdefault(consumator, {})
            out = {}
            for k, x in self._copii().items():
                if "bid" in x:
                    e = ext.get(k) or {"bid_max": x["bid"], "bid_max_size": x.get("bid_size"),
                                       "ask_min": x["ask"], "ask_min_size": x.get("ask_size")}
                    x.update(e)
                out[k] = x
            self._extreme[consumator] = {}
            return out

    def vedere(self) -> MappingProxyType:
        """Copie imuabilă a stării curente (fără extreme, fără reset) pentru consumatorii care doar citesc."""
        self._goleste_amanate()
        with self._lock:
            return MappingProxyType({k: MappingProxyType(v) for k, v in self._copii().items()})

    def ia_tranzactii(self) -> dict:
        """Tranzacțiile reale primite de la ultima citire (golește lista)."""
        with self._lock:
            out, self.tranzactii = self.tranzactii, {}
            return out

    def uita_tranzactii(self, inainte_de_ms: float):
        """Un flux pe care nu-l citește nimeni nu adună tranzacții la nesfârșit."""
        with self._lock:
            self.tranzactii = {s: v for s, L in self.tranzactii.items() if (v := [t for t in L if t[0] >= inainte_de_ms])}

    def dezechilibru_carte(self, n: int = NIVELURI_CARTE) -> dict:
        """(volum bid − volum ask) / (bid + ask) pe primele n niveluri, numai pentru cărțile întregi."""
        if self._cartea:
            return self._cartea.dezechilibru_carte(n)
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
        d = {"conectat": self.connected, "piete": len(self.data), "reconectari": self.reconnects,
             "ultimul_mesaj_s": round(time.time() - self.last_msg, 1) if self.last_msg else None,
             "ultima_eroare": self.last_error, "respinse": dict(self.respinse),
             "carte": len(self.carte), "goluri_carte": self.goluri_carte}
        if self.nou:
            (fel, n), c = self.tacere(), self._cartea
            d.update(sistem=self.sistem, anunturi=list(self.anunturi), abonari=dict(self.abonari), tacute_verificate=n, tacute_la_fel=fel, departe_de_rest=self._departe[0], conflate=self.conflate,
                     ping_ms=self.ping_ms, intarziere_s=round(self.intarziere(), 2), cotatii_tarzii=self.cotatii_tarzii, caderi_30min=self.caderi_recente(), tranzactii_pierdute=self.goluri_tranz, sume_carte=list(self._sume))
            if c:
                d.update(carte=len(c.carte), goluri_carte=c.goluri_carte, sume_carte=list(c._sume), conexiunea_cartii={
                    k: v for k, v in c.status().items() if k in ("conectat", "reconectari", "ultima_eroare", "intarziere_s", "abonari")})
        return d


class FluxDublu:
    """Fluxul Kraken nou ca principal, cel vechi ca rezervă până la 1 martie 2027. Motorul vede un singur `TickerFeed`: aceleași metode, aceleași
    structuri. Principalul rămâne pornit și cât e rău, ca să se poată reface; rezerva pornește numai atunci. Schimbările se scriu în jurnal."""
    RABDARE_S, STABIL_S = 15.0, 60.0        # cât poate fi rău principalul până pornește rezerva; cât trebuie să fie iar bun ca să revenim la el

    def __init__(self, fabrici: dict, alegere=lambda: "nou", rest=None, jurnal=None, vechi_pana_la: float = VECHI_PANA_LA):
        self._fabrici, self._alegere, self._rest_motor, self._jurnal, self._limita = fabrici, alegere, rest, jurnal, vechi_pana_la
        self._piete, self._carte_ids, self._fluxuri = [], [], {}
        self._principal = self._activ_nume = self._aleg(time.time())
        self._bun_de = self._rau_de = None
        self._scris = None                   # ultima situație scrisă în jurnal, ca să nu se repete
        self._rupta = (None, 0, 0.0)         # (principalul, câte reconectări i s-au scris în jurnal, când)
        self.comutari, self.eroare = 0, None
        self._livrat, self._dupa_comutare = {}, False
        self._stop, self._fir = threading.Event(), None
        self._porneste(self._principal, start=False)

    # ---------- alegerea ----------
    def _aleg(self, acum: float) -> str:
        return "vechi" if self._alegere() == "vechi" and acum < self._limita else "nou"

    def _spune(self, cheie, mesaj, nivel="info"):
        if cheie == self._scris:
            return
        self._scris = cheie
        self._scrie(mesaj, nivel)

    def _scrie(self, mesaj, nivel):
        if self._jurnal:
            try:
                self._jurnal("Fluxul de prețuri Kraken: " + mesaj, nivel)
            except Exception:  # noqa: BLE001 — jurnalul nu oprește prețurile
                pass

    def _porneste(self, nume: str, start: bool = True):
        f = self._fluxuri.get(nume)
        if f is None:
            f = self._fluxuri[nume] = self._fabrici[nume]()
            f.set_markets(self._piete)
            f.set_carte(self._carte_ids)
        if start:
            f.start()
        return f

    def _comuta(self, nume: str):
        self._activ_nume, self._dupa_comutare = nume, True
        self.comutari += 1

    def pas(self, acum: float | None = None):
        """O dată pe secundă: leagă fluxul nou de REST, judecă principalul, pornește sau oprește rezerva."""
        acum = time.time() if acum is None else acum
        pr = self._aleg(acum)
        if pr != self._principal:
            self._principal, self._bun_de, self._rau_de = pr, None, None
        p, (rest, ceruta_la) = self._porneste(pr), self._rest_motor() if self._rest_motor else (None, 0.0)
        for nume, f in list(self._fluxuri.items()):
            f.impaca(rest, ceruta_la)
            if nume != self._activ_nume:
                f.uita_tranzactii((acum - 120) * 1000)
        alt = "vechi" if pr == "nou" and acum < self._limita else None
        if self._rupta[0] is not p:
            self._rupta = (p, p.reconnects, 0.0)
        elif p.reconnects > self._rupta[1] and p.connected and acum - self._rupta[2] >= 600:       # cel mult un rând la 10 minute
            self._rupta = (p, p.reconnects, acum)
            self._scrie(f"{self._nume(pr)} s-a reconectat după o cădere ({p.last_error or 'închisă de server'}); căderi în ultimele 30 de minute: {p.caderi_recente()}, "
                        f"tranzacții pierdute de la pornire: {p.goluri_tranz}.", "info")
        motiv = p.de_ce_nu() or (p.nesigur() if alt else None)
        if motiv is None:
            self._rau_de = None
            self._bun_de = acum if self._bun_de is None else self._bun_de
            if self._activ_nume != pr and (acum - self._bun_de >= self.STABIL_S or not self.activ.healthy()):
                self._comuta(pr)
            if self._activ_nume == pr:
                self._spune(("bun", pr), f"{self._nume(pr)}, {len(p.id_to_symbol)} de piețe, merge.")
                for nume in [x for x in self._fluxuri if x != pr]:
                    self._fluxuri.pop(nume).stop()
            return
        self._bun_de = None
        self._rau_de = acum if self._rau_de is None else self._rau_de
        if acum - self._rau_de < self.RABDARE_S:
            return
        if self._activ_nume == pr and p.ocupat():              # nu fluxul e de vină, iar rezerva ar aduce și mai multe mesaje de citit
            self._spune(("ocupat", pr), f"{self._nume(pr)}: {motiv}, fiindcă procesul aplicației e ocupat și nu apucă să le citească. Până își revine, contează prețurile REST.", "warn")
            return
        if alt is None:
            cauza = "" if pr == "vechi" or acum < self._limita else ", iar cel vechi nu mai există din 1 martie 2027"
            self._spune(("rau", pr), f"{self._nume(pr)} nu e bun: {motiv}{cauza}. Rămân prețurile REST ale motorului; încerc mai departe.", "warn")
            return
        if self._activ_nume != alt:
            r = self._porneste(alt)
            self._spune(("pornesc", alt), f"{self._nume(pr)} nu e bun: {motiv}. Pornesc rezerva, {self._nume(alt)}.", "warn")
            if r.healthy():
                self._comuta(alt)
                self._spune(("rezerva", alt), f"prețurile vin acum din rezervă ({self._nume(alt)}). Revin la {self._nume(pr)} după {self.STABIL_S:.0f} s bune.", "warn")

    @staticmethod
    def _nume(x):
        return "fluxul nou (uws.kraken.com)" if x == "nou" else "fluxul vechi (se închide la 1 martie 2027)"

    def _bucla(self):
        while not self._stop.wait(1):
            try:
                self.pas()
                self.eroare = None
            except Exception as e:  # noqa: BLE001
                self.eroare = f"{type(e).__name__}: {e}"[:200]
                self._spune(("eroare", self.eroare), "supravegherea fluxurilor a dat o eroare: " + self.eroare, "warn")

    # ---------- aceeași față ca TickerFeed ----------
    @property
    def activ(self) -> TickerFeed:
        return self._fluxuri[self._activ_nume]

    def __getattr__(self, k):
        if k.startswith("_"):
            raise AttributeError(k)
        return getattr(self.activ, k)

    def set_markets(self, markets: list):
        self._piete = markets
        for f in list(self._fluxuri.values()):
            f.set_markets(markets)

    def set_carte(self, ids: list):
        self._carte_ids = list(ids)
        for f in list(self._fluxuri.values()):
            f.set_carte(ids)

    def start(self):
        if self._fir is None:
            self._porneste(self._principal)
            self._fir = threading.Thread(target=self._bucla, daemon=True, name="flux-kraken-paza")
            self._fir.start()

    def stop(self):
        self._stop.set()
        for f in list(self._fluxuri.values()):
            f.stop()

    def healthy(self, *a, **k) -> bool:
        return self.activ.healthy(*a, **k)

    def snapshot(self, consumator: str = "motor") -> dict:
        return self.activ.snapshot(consumator)

    def vedere(self) -> MappingProxyType:
        return self.activ.vedere()

    def dezechilibru_carte(self, n: int = NIVELURI_CARTE) -> dict:
        return self.activ.dezechilibru_carte(n)

    def ia_tranzactii(self) -> dict:
        """După o comutare, instantaneul celuilalt flux repetă tranzacții deja date: rămân numai cele de după ultima livrată pe fiecare piață."""
        prima, self._dupa_comutare = self._dupa_comutare, False
        out = {}
        for sym, L in self.activ.ia_tranzactii().items():
            if prima:
                L = [t for t in L if t[0] > self._livrat.get(sym, 0)]
            if L:
                out[sym] = L
                self._livrat[sym] = max(self._livrat.get(sym, 0), max(t[0] for t in L))
        return out

    def status(self) -> dict:
        return dict(self.activ.status(), flux=self._activ_nume, principal=self._principal, comutari=self.comutari, eroare_paza=self.eroare,
                    rezerva_pornita=len(self._fluxuri) > 1, principal_de_ce_nu=self._fluxuri[self._principal].de_ce_nu())


def flux_kraken(rest=None, jurnal=None, steag=None) -> FluxDublu:
    """Fluxul motorului. `rest` = funcție care dă (ultima citire REST, ora la care a fost cerută). `steag` = fișierul FLUX_KRAKEN din rădăcina aplicației: dacă începe cu „vechi”, se folosește numai fluxul vechi (până la
    1 martie 2027); altfel sau fără el, cel nou cu rezervă. Se citește din mers, fără repornire."""
    def alegere():
        if time.time() >= VECHI_PANA:
            return "nou"
        try:                                                   # oricum l-ar fi scris Windows: UTF-8 cu sau fără semn la început, UTF-16
            return "vechi" if Path(steag).read_bytes().replace(b"\0", b"").lstrip(b"\xef\xbb\xbf\xff\xfe \r\n").lower().startswith(b"vechi") else "nou"
        except (OSError, TypeError):
            return "nou"
    return FluxDublu({"nou": lambda: TickerFeed(WS_URL_NOU), "vechi": lambda: TickerFeed(WS_URL)}, alegere, rest, jurnal)
