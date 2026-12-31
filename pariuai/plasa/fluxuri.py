"""Datele publice, numai citire: Kraken Futures (registru, tranzacții, ticker, puls) și Binance Futures (tranzacții agregate), prin WebSocket, plus câteva citiri REST publice
(ceasul, lumânări de 1 minut pentru încălzire, lista instrumentelor). Fără chei, fără autentificare, fără ordine.

Fiecare flux are firul lui, care numai primește textul și îl pune într-o coadă comună; toată prelucrarea se face în bucla procesului, în ordinea sosirii.
Formatele (documentația publică, citită la 25.12.2026):
  Kraken   wss://futures.kraken.com/ws/v1 — {"event":"subscribe","feed":"book|trade|ticker|heartbeat","product_ids":[…]}; `book_snapshot` + `book` (seq, timestamp ms),
           `trade_snapshot` + `trade` (uid, seq, time ms, side = partea grăbită), `ticker` cel mult unul pe secundă. Kraken anunță că închide acest flux la 1 martie 2027.
  Binance  wss://fstream.binance.com/market/stream?streams=btcusdt@aggTrade/… — {"stream","data":{"s","p","q","T","E","m"}}. Adresele vechi, fără /market, nu mai trimit aggTrade din 23.04.2026."""
from __future__ import annotations

import http.client
import json
import queue
import random
import socket
import threading
import time
import urllib.request
from collections import deque
from datetime import datetime

KRAKEN_WS = "wss://futures.kraken.com/ws/v1"
BINANCE_WS = "wss://fstream.binance.com/market/stream"
KRAKEN_REST = "https://futures.kraken.com/derivatives/api/v3/"
KRAKEN_GRAFIC = "https://futures.kraken.com/api/charts/v1/"
BINANCE_REST = "https://fapi.binance.com/fapi/v1/"
PERMISE = (KRAKEN_REST, KRAKEN_GRAFIC, BINANCE_REST)
TACERE_S = 6.0                 # Kraken trimite puls și ticker în fiecare secundă: 6 s fără niciun mesaj = legătură moartă
TACERE_BINANCE_S = 15.0
PING_S = 25.0
TREZIRE_S = 1.0                # pe o legătură tăcută, firul se uită atât de des dacă are ceva de trimis
LINISTE = ("WebSocketTimeoutException", "TimeoutError", "timeout")


class Ceas:
    """Ora UTC în milisecunde, dintr-un ceas care nu sare (perf_counter), corectată după ora serverului Kraken."""
    def __init__(self):
        self._w, self._p = time.time(), time.perf_counter()
        self.corectie = 0.0                                  # ms: ora Kraken − ora calculatorului
        self.corectie_binance = 0.0                          # ms: ora Binance − ora calculatorului
        self.eroare_ms = None                                # jumătate din durata celei mai scurte citiri
        self.masurat_la = 0
        self._ult = 0

    def brut(self) -> float:
        return (self._w + time.perf_counter() - self._p) * 1000.0

    def ms(self) -> int:
        t = int(self.brut() + self.corectie)
        if t < self._ult:
            t = self._ult                                    # niciodată înapoi
        self._ult = t
        return t

    def masoara(self, citiri=5, get=None):
        """Mai multe citiri scurte pe aceeași legătură; prima (care o deschide) nu contează, dintre celelalte contează cea mai rapidă. True dacă s-a putut măsura ora Kraken."""
        bun = False
        for care, url, scoate in (("corectie", KRAKEN_REST + "tickers/PF_XBTUSD", lambda d: _ora_iso(d["serverTime"])),
                                  ("corectie_binance", BINANCE_REST + "time", lambda d: float(d["serverTime"]))):
            cea, leg = None, None if get else _Legatura(url)
            for i in range(citiri + 1):
                try:
                    a = self.brut()
                    d = get(url, 5) if get else leg.citeste()
                    b = self.brut()
                    x = (b - a, scoate(d) - (a + b) / 2)
                    if i:
                        cea = x if cea is None or x[0] < cea[0] else cea
                except Exception:  # noqa: BLE001 — fără citire rămâne corecția veche
                    break
            if leg:
                leg.inchide()
            if cea and care == "corectie":
                bun, e = True, round(cea[0] / 2, 1)
                if self.eroare_ms is None or e <= max(60.0, 1.5 * self.eroare_ms) or time.time() - self.masurat_la > 7200:      # o citire lentă nu strică una bună
                    self.corectie, self.eroare_ms, self.masurat_la = cea[1], e, int(time.time())
            elif cea and (cea[0] < 400 or not self.corectie_binance):
                self.corectie_binance = cea[1]
        return bun


class _Legatura:
    """O legătură HTTPS ținută deschisă pentru câteva citiri publice la rând."""
    def __init__(self, url):
        if not url.startswith(PERMISE):
            raise ValueError("sursă nepermisă")
        self.gazda, self.cale = url[8:].split("/", 1)
        self.c = http.client.HTTPSConnection(self.gazda, timeout=5)

    def citeste(self):
        self.c.request("GET", "/" + self.cale, headers={"Connection": "keep-alive"})
        r = self.c.getresponse()
        d = r.read()
        if r.status != 200:
            raise ConnectionError(f"HTTP {r.status}")
        return json.loads(d)

    def inchide(self):
        self.c.close()


def _ora_iso(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000.0


def citeste(url: str, timeout: float = 12.0):
    """Numai GET la adresele publice de mai sus; fără chei, fără trimiteri mai departe."""
    if not url.startswith(PERMISE):
        raise ValueError("sursă nepermisă")
    with urllib.request.urlopen(url, timeout=timeout) as f:
        return json.loads(f.read(32 * 1024 * 1024))


def lumanari_kraken(simbol: str, de_la_s: int, pana_s: int, get=citeste) -> dict:
    """Închiderile pe minut ale prețului de marcaj: {minutul epoch: preț}."""
    d = get(f"{KRAKEN_GRAFIC}mark/{simbol}/1m?from={int(de_la_s)}&to={int(pana_s)}")
    return {int(c["time"]) // 60000: float(c["close"]) for c in d.get("candles") or () if int(c["time"]) // 1000 + 60 <= pana_s}


def lumanari_binance(simbol: str, n: int, pana_s: int, get=citeste) -> dict:
    d = get(f"{BINANCE_REST}klines?symbol={simbol}&interval=1m&limit={int(n)}")
    return {int(c[0]) // 60000: float(c[4]) for c in d if int(c[0]) // 1000 + 60 <= pana_s}


class Flux(threading.Thread):
    """Un fir, o legătură. Pune în coadă (nume, text) la fiecare mesaj și (nume, None, "sus"|"jos", motiv) la schimbarea legăturii."""
    def __init__(self, nume, coada, url, la_deschidere=None, tacere_s=TACERE_S, creeaza=None):
        super().__init__(name=f"plasa-{nume}", daemon=True)
        self.nume, self.coada, self.url, self.la_deschidere, self.tacere_s = nume, coada, url, la_deschidere, tacere_s
        self.creeaza = creeaza
        self.oprire = threading.Event()
        self.de_trimis = deque()                             # cererile de pe alte fire: le trimite firul legăturii, între două mesaje
        self.ws = None
        self.sus = False
        self.reconectari = 0
        self.mesaje = 0
        self.octeti = 0
        self.ultima_eroare = ""

    def trimite(self, d: dict) -> bool:
        """True dacă cererea a plecat sau pleacă îndată. Scrie numai firul legăturii: același canal TLS nu se citește și nu se scrie din două fire deodată (pe 29.12.2026 bucla a rămas agățată aici două zile)."""
        ws = self.ws
        if ws is None or not self.sus:
            return False
        if threading.current_thread() is not self and self.is_alive():
            self.de_trimis.append(d)
            return True
        try:
            ws.send(json.dumps(d))
            return True
        except Exception as e:  # noqa: BLE001
            self.ultima_eroare = f"{type(e).__name__}: {e}"[:200]
            return False

    def opreste(self):
        self.oprire.set()
        self.rupe("oprire")

    def rupe(self, motiv: str):
        """Taie legătura acum (trezește și firul care așteaptă un mesaj); dacă nu e oprire, firul se leagă din nou singur."""
        self.ultima_eroare = motiv
        ws = self.ws
        try:
            s = getattr(ws, "sock", None)
            if s is not None:
                s.shutdown(socket.SHUT_RDWR)
            elif ws is not None:
                ws.close()
        except Exception:  # noqa: BLE001
            pass

    def _deschide(self):
        if self.creeaza is not None:
            return self.creeaza(self.url)
        import websocket
        return websocket.create_connection(self.url, timeout=15, enable_multithread=True, skip_utf8_validation=True)      # verificarea UTF-8 e octet cu octet, în Python

    def run(self):
        pauza, prima = 1.0, True
        while not self.oprire.is_set():
            t0, motiv = time.monotonic(), "închis"
            try:
                self.ws = ws = self._deschide()
                ws.settimeout(min(self.tacere_s, TREZIRE_S))
                self.de_trimis.clear()                       # ce s-a cerut pe legătura veche nu mai are rost: la deschidere se cere totul din nou
                self.sus = True
                if not prima:
                    self.reconectari += 1
                prima = False
                self.coada.put((self.nume, None, "sus", ""))
                if self.la_deschidere:
                    self.la_deschidere(self)
                ping = auzit = time.monotonic()
                pune, primeste = self.coada.put, ws.recv
                while not self.oprire.is_set():
                    try:
                        m = primeste()
                    except Exception as e:  # noqa: BLE001 — liniștea dintre mesaje; un mesaj venit pe jumătate rămâne în bibliotecă și se continuă
                        if type(e).__name__ not in LINISTE or time.monotonic() - auzit > self.tacere_s:
                            raise
                        m = None
                    if m:
                        self.mesaje += 1
                        self.octeti += len(m)
                        pune((self.nume, m))
                    elif m is not None:
                        raise ConnectionError("legătura s-a închis")
                    while self.de_trimis:
                        ws.send(json.dumps(self.de_trimis.popleft()))
                    acum = time.monotonic()
                    if m:
                        auzit = acum
                    if acum - ping > PING_S:
                        ws.ping()
                        ping = acum
            except Exception as e:  # noqa: BLE001
                motiv = f"{type(e).__name__}: {e}"[:200]
                self.ultima_eroare = motiv
            self.sus = False
            try:
                if self.ws is not None:
                    self.ws.close(timeout=1)
            except Exception:  # noqa: BLE001
                pass
            self.ws = None
            self.coada.put((self.nume, None, "jos", motiv))
            pauza = 1.0 if time.monotonic() - t0 > 60 else min(pauza * 2, 60.0)
            self.oprire.wait(pauza * random.uniform(0.8, 1.2))


def flux_kraken(coada, simboluri, url=KRAKEN_WS, creeaza=None) -> Flux:
    simboluri = list(simboluri)

    def aboneaza(f: Flux):
        f.trimite({"event": "subscribe", "feed": "heartbeat"})
        for feed in ("ticker", "trade", "book"):
            for i in range(0, len(simboluri), 40):
                f.trimite({"event": "subscribe", "feed": feed, "product_ids": simboluri[i:i + 40]})
    return Flux("K", coada, url, aboneaza, TACERE_S, creeaza)


def flux_binance(coada, perechi, url=BINANCE_WS, creeaza=None) -> Flux:
    return Flux("B", coada, url + "?streams=" + "/".join(p.lower() + "@aggTrade" for p in perechi), None, TACERE_BINANCE_S, creeaza)


def coada_noua():
    return queue.SimpleQueue()
