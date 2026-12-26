"""Lumânările Binance pentru straturi, numai citire publică, fără chei: câte o legătură websocket pentru contracte și pentru spot (lumânări la un minut), plus umplerea trecutului și a golurilor.

- **Pe viu**: din flux se citesc numai lumânările încheiate („x”: true). Ultimul cuvânt despre minutul în curs se ține nedesfăcut: dacă încheierea întârzie, minutul se ia din el. O piață fără nicio
  tranzacție într-un minut are, ca în arhivă, o lumânare goală: prețul dinainte și volum zero.
- **La pornire**: ultimele două zile la minut (REST), apoi, de la cele mai noi spre cele mai vechi, zilele care lipsesc din cele 30: din barele T1 de pe calculator dacă sunt, altfel din arhiva zilnică.
- **Ritmul**: limita REST a contractelor e de 2.400 de puncte pe minut, a spotului de 6.000; umplerea nu trece de o treime. În ferestrele P+V umplerea stă; fluxul merge.
Formatele (documentația publică, citită la 25.12.2026):
  contracte  wss://fstream.binance.com/market/stream?streams=btcusdt@kline_1m/…   (lumânările sunt la /market; cel mult 1.024 de fluxuri pe legătură, legătura se închide la 24 h)
  spot       wss://stream.binance.com:443/stream?streams=btcusdt@kline_1m/…
  {"stream","data":{"e":"kline","E","s","k":{"t","o","h","l","c","q" (volum în USD),"n" (tranzacții),"Q" (volumul cumpărătorilor grăbiți, USD),"x"}}}"""
from __future__ import annotations

import io
import json
import queue
import threading
import time
import zipfile
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ..oracol.net import Eroare, Net, Oprit, Pauza, Refuz
from ..oracol.unelte import fereastra_pv
from ..plasa import fluxuri as fx
from . import bare_vii as V

CONTRACTE_WS, SPOT_WS = "wss://fstream.binance.com/market/stream", "wss://stream.binance.com:443/stream"
F, S, A = "https://fapi.binance.com", "https://data-api.binance.vision", "https://data.binance.vision"
GAZDE = {"fapi.binance.com": .12, "data-api.binance.vision": .06, "data.binance.vision": .03}
PUNCTE_MIN = {"fapi.binance.com": 800, "data-api.binance.vision": 1500}      # cel mult atâtea pe minut, din 2.400 și 6.000
RAPOARTE_MIN = 60                                            # întrebări pe minut la /futures/data/ (limita e 1.000 la 5 minute, împărțită cu colectorul)
TACERE_S = 20.0


# ---------- fluxul ----------
class Sita:
    """Stă între firul legăturii și coadă: lasă să treacă numai lumânările încheiate; restul (de o sută de ori mai multe) nu se desface."""

    def __init__(self, coada, nume):
        self.coada, self.nume, self.neincheiate, self.t, self.sus_la, self.jos_la = coada, nume, {}, 0.0, None, None

    def put(self, x):
        if len(x) == 2:
            m = x[1]
            self.t = time.monotonic()
            if '"x":true' not in m:
                self.neincheiate[m[11:m.find("@", 11, 48)].upper()] = m
                return
        elif x[2] == "sus":
            self.sus_la, self.t = time.monotonic(), time.monotonic()
        else:
            self.sus_la, self.jos_la = None, time.monotonic()
            self.neincheiate.clear()
        self.coada.put(x)

    def viu(self, de_la_s=0.0) -> bool:
        """Legătura e sus de cel puțin atâtea secunde și nu tace."""
        t = time.monotonic()
        return self.sus_la is not None and t - self.sus_la >= de_la_s and t - self.t < TACERE_S


def desface(text) -> tuple:
    """(simbolul, minutul, încheiată, (o, h, l, c, volum USD, tranzacții, volumul cumpărătorilor grăbiți))"""
    k = (json.loads(text).get("data") or {})["k"]
    return str(k["s"]), int(k["t"]) // 60000, bool(k["x"]), (float(k["o"]), float(k["h"]), float(k["l"]), float(k["c"]), float(k["q"]), float(k["n"]), float(k["Q"]))


def fluxuri(coada, contracte, spot, url_c=CONTRACTE_WS, url_s=SPOT_WS) -> dict:
    o = {}
    for nume, L, url in (("contracte", contracte, url_c), ("spot", spot, url_s)):
        if L:
            s = Sita(coada, nume)
            o[nume] = s, fx.Flux(nume, s, url + "?streams=" + "/".join(x.lower() + "@kline_1m" for x in L), None, TACERE_S)
    return o


# ---------- citirea răspunsurilor ----------
def din_rest(d) -> tuple:
    """Răspunsul `klines` → (minute [k], [7, k] o h l c q n b)."""
    if not d:
        return np.zeros(0, "i8"), np.zeros((7, 0))
    a = np.array([[float(r[i]) for i in (0, 1, 2, 3, 4, 7, 8, 10)] for r in d])
    return _minut(a[:, 0]), a[:, 1:].T


def _minut(t):
    """Milisecunde (sau microsecunde, cum scrie arhiva spot din 2025 încoace) → minutul."""
    t = np.asarray(t, "f8")
    return (np.where(t > 1e14, t / 1000.0, t) // 60000).astype("i8")


def din_arhiva(b, coloane) -> np.ndarray:
    """Un zip cu un CSV numeric, cu sau fără antet → [rânduri, coloane]."""
    z = zipfile.ZipFile(io.BytesIO(b))
    L = z.read(z.namelist()[0]).decode("ascii", "replace").splitlines()
    L = [r.split(",") for r in (L if L and L[0][:1].isdigit() else L[1:]) if r]
    return np.array([[float(r[i]) for i in coloane] for r in L]) if L else np.zeros((0, len(coloane)))


def rapoarte_din_arhiva(b, zi) -> tuple:
    """`metrics`, o zi: (pasii de 5 minute, pozițiile deschise în contracte, conturi LONG / SHORT). Ora din fișier = ora fotografiei."""
    z = zipfile.ZipFile(io.BytesIO(b))
    P, oi, ga = [], [], []
    for r in z.read(z.namelist()[0]).decode("ascii", "replace").splitlines():
        f = r.replace('"', "").split(",")
        if len(f) < 7 or not f[0][:4].isdigit():
            continue
        t = datetime.strptime(f[0][:16], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp()
        P.append(int(t) // V.BARA)
        oi.append(float(f[2] or "nan"))
        ga.append(float(f[6] or "nan"))
    return np.array(P, "i8"), np.array(oi), np.array(ga)


def din_t1(f) -> tuple | None:
    """Un fișier `momente/b5T/<simbol>.npz`: (primul pas, {camp: [n]}, finanțarea [k, 3]) sau None. Întregii rămân cum sunt."""
    try:
        z = np.load(f, allow_pickle=False)
    except (OSError, ValueError):
        return None
    with z:
        N, d = {k.split("|")[0]: k for k in z.files}, {}

        def ia(x):
            _n, dif, tip = N[x].split("|")
            b = z[N[x]]
            a = b if b.ndim == 1 else np.ascontiguousarray(b.T).view("<" + tip).ravel()
            return np.cumsum(a.astype("i8")) if dif == "d" else a
        for x in V.TIPURI:
            if x in N:
                d[x] = ia(x).astype(V.TIPURI[x][0])
        if "ga" in d:
            d["_ga_ok"] = (d.get("oi_ok", np.ones(len(d["ga"]), "u1")) * (d["ga"] > V.FARA)).astype("u1")
        fin = np.stack([ia("fin_t") / 1000.0, ia("fin_h"), ia("fin_r")], 1) if "fin_t" in N else np.zeros((0, 3))
        return int(z[N["t0"]][0]) // 1000 // V.BARA, d, fin


# ---------- umplerea ----------
class Umplere(threading.Thread):
    """Firul care aduce trecutul. Nu atinge ferestrele: pune în coadă ce a citit, iar firul principal scrie. Cererile stau la rând: întâi golurile proaspete, apoi umplerea de la pornire."""

    def __init__(self, coada, piete, net=None, oprire=None, ceas=time.time, t1=None, zile=31):
        super().__init__(name="straturi-umplere", daemon=True)
        self.coada, self.piete, self.ceas, self.oprire = coada, piete, ceas, oprire or threading.Event()
        self.net = net or Net(GAZDE, self.oprire, ceas)
        self.t1 = Path(t1) if t1 else None
        self.zile, self.grabite, self.lucrari = zile, queue.Queue(), deque()
        self.puncte = {g: deque() for g in (*PUNCTE_MIN, "rapoarte")}
        self.facute = self.total = self.erori = 0
        self.ultima_eroare, self.prima_la = "", 0
        self.pv = fereastra_pv                               # în ferestrele deciziilor P+V umplerea tace
        self.lipsa: dict = {}                                # (fel, simbol) -> de câte ori la rând nu există

    # ---- ritmul
    def _ritm(self, cheie, cost, limita):
        q = self.puncte[cheie]
        while not self.oprire.is_set():
            t = time.monotonic()
            while q and t - q[0][0] > 60:
                q.popleft()
            if sum(c for _, c in q) + cost <= limita:
                q.append((t, cost))
                return
            self.oprire.wait(min(5.0, 60.5 - (t - q[0][0])))
        raise Oprit

    def _json(self, url, cost, rapoarte=False):
        g = url.split("/", 3)[2]
        self._ritm("rapoarte" if rapoarte else g, 1 if rapoarte else cost, RAPOARTE_MIN if rapoarte else PUNCTE_MIN[g])
        return self.net.json(url)

    @staticmethod
    def _cost(n):
        return 1 if n < 100 else 2 if n < 500 else 5 if n <= 1000 else 10

    # ---- ce se poate cere
    def minute_contract(self, j, de_la, pana):
        """Lumânările contractului pentru minutele [de_la, pana)."""
        s = self.piete[j]["binance"]
        while de_la < pana:
            n = min(1500, pana - de_la)
            m, X = din_rest(self._json(f"{F}/fapi/v1/klines?symbol={s}&interval=1m&startTime={de_la * 60000}&endTime={(de_la + n) * 60000 - 1}&limit={n}", self._cost(n)))
            self.coada.put(("minute", j, V.CONTRACT, m, X))
            de_la += n

    def minute_spot(self, j, de_la, pana):
        s = self.piete[j].get("spot")
        while s and de_la < pana:
            n = min(1000, pana - de_la)
            m, X = din_rest(self._json(f"{S}/api/v3/klines?symbol={s}&interval=1m&startTime={de_la * 60000}&endTime={(de_la + n) * 60000 - 1}&limit={n}", 2))
            self.coada.put(("minute", j, V.SPOT, m, X[[3, 4, 6]]))
            de_la += n

    def prima(self, j, n=3):
        """Ultimele n lumânări de 5 minute ale primei (contract față de indice)."""
        d = self._json(f"{F}/fapi/v1/premiumIndexKlines?symbol={self.piete[j]['binance']}&interval=5m&limit={n}", self._cost(n))
        gata = [r for r in d if int(r[6]) < self.ceas() * 1000]      # cea în curs nu se ia
        a = np.array([[float(r[i]) for i in (0, 2, 3, 4)] for r in gata]).reshape(-1, 4)
        self.coada.put(("bare", j, (a[:, 0] // 300000).astype("i8"), V.prima(a[:, 1], a[:, 2], a[:, 3])))

    def rapoarte(self, j, n=600):
        """Pozițiile deschise și raportul conturilor, ultimele n × 5 minute (cel mult 500 la o întrebare)."""
        s, o, p = self.piete[j]["binance"], {}, int(self.ceas()) // V.BARA
        for ce, camp in (("openInterestHist", "sumOpenInterest"), ("globalLongShortAccountRatio", "longShortRatio")):
            for b in range(p, p - n, -500):
                k = min(500, b - p + n)
                for r in self._json(f"{F}/futures/data/{ce}?symbol={s}&period=5m&limit={k}&startTime={(b - k + 1) * 300000}&endTime={b * 300000 + 1}", 0, rapoarte=True):
                    o.setdefault(int(r["timestamp"]) // 300000, [np.nan, np.nan])[camp == "longShortRatio"] = float(r[camp])
        if o:
            P = np.array(sorted(o), "i8")
            a = np.array([o[p] for p in P.tolist()])
            self.coada.put(("bare", j, P, V.pozitii(a[:, 0], a[:, 1])))

    def finantare(self, j, n=200):
        """Decontările din ultima lună. Durata intervalului nu vine în răspuns: e distanța până la decontarea dinainte."""
        d = self._json(f"{F}/fapi/v1/fundingRate?symbol={self.piete[j]['binance']}&limit={n}", 1)
        a = np.array([[int(r["fundingTime"]) / 1000.0, 0.0, float(r["fundingRate"])] for r in d]).reshape(-1, 3)
        if len(a) > 1:
            ore = np.rint(np.diff(a[:, 0]) / 3600)
            a[1:, 1], a[0, 1] = ore, ore[0]
            for i in np.flatnonzero(ore == 0) + 1:           # a doua din același minut (dividendul unei acțiuni) ține de același interval
                a[i, 1] = a[i - 1, 1]
        elif len(a):
            a[0, 1] = 8
        self.coada.put(("finantare", j, a))

    def zile_din_arhiva(self, j, zile):
        """Zilele întregi care lipsesc unei piețe, în ordinea timpului: prima mișcare a unei zile se socotește de la închiderea celei dinainte."""
        inchidere, dinainte = None, None
        for zi in sorted(zile):
            if self.oprire.is_set():
                return
            inchidere = self._zi_din_arhiva(j, zi, inchidere if dinainte == zi - 1 else None)
            dinainte = zi if inchidere is not None else None

    def _zi_din_arhiva(self, j, zi, inchidere=None):
        """Barele unei zile din arhiva zilnică: contractul la minut, spotul și prima la 5 minute, rapoartele. Ce nu există (404) rămâne lipsă. Întoarce ultima închidere (None = zi fără fișier)."""
        p, z, m0 = self.piete[j], time.strftime("%Y-%m-%d", time.gmtime(zi * 86400)), zi * 1440
        s, sp = p["binance"], p.get("spot")
        b = self._fisier("contract", j, f"{A}/data/futures/um/daily/klines/{s}/1m/{s}-1m-{z}.zip")
        if b is None:
            return None
        a = din_arhiva(b, (0, 1, 2, 3, 4, 7, 8, 10))
        P, i = np.full((7, 1440), np.nan), _minut(a[:, 0]) - m0
        k = (i >= 0) & (i < 1440)
        P[:, i[k]] = a[k, 1:].T
        d = V.aduna5(P[:, :, None], None if inchidere is None else np.array([inchidere]))
        ce = d.pop("_ce")
        if sp and (b := self._fisier("spot", j, f"{A}/data/spot/daily/klines/{sp}/5m/{sp}-5m-{z}.zip")):
            a = din_arhiva(b, (0, 4, 7, 10))
            X, i = np.full((3, 288), np.nan), _minut(a[:, 0]) // 5 - m0 // 5
            k = (i >= 0) & (i < 288)
            X[:, i[k]] = a[k, 1:].T
            with np.errstate(all="ignore"):
                scara = V.scara_spot(ce[:, 0] / X[0])
            d.update(V.aduna_spot(X[:, :, None], ce, np.array([scara])))
        if b := self._fisier("prima", j, f"{A}/data/futures/um/daily/premiumIndexKlines/{s}/5m/{s}-5m-{z}.zip"):
            a = din_arhiva(b, (0, 2, 3, 4))
            X, i = np.full((3, 288), np.nan), _minut(a[:, 0]) // 5 - m0 // 5
            k = (i >= 0) & (i < 288)
            X[:, i[k]] = a[k, 1:].T
            d.update({x: v[:, None] for x, v in V.prima(*X).items()})
        self.coada.put(("bare", j, np.arange(zi * 288, (zi + 1) * 288), {x: v[:, 0] for x, v in d.items()}))
        if b := self._fisier("rapoarte", j, f"{A}/data/futures/um/daily/metrics/{s}/{s}-metrics-{z}.zip"):
            pasi, oi, ga = rapoarte_din_arhiva(b, zi)
            self.coada.put(("bare", j, pasi, V.pozitii(oi, ga)))
        return float(ce[-1, 0])

    def _fisier(self, fel, j, url):
        """Octeții unui fișier din arhivă, sau None dacă nu există. După trei lipsuri la rând, felul acela nu se mai cere pentru piața aceea."""
        if self.lipsa.get((fel, j), 0) >= 3:
            return None
        try:
            b = self.net.ia(url)
        except Eroare as e:
            if "HTTP 404" not in str(e):
                raise
            self.lipsa[fel, j] = self.lipsa.get((fel, j), 0) + 1
            return None
        self.lipsa.pop((fel, j), None)
        return b

    def bare_t1(self, j):
        """Barele T1 ale pieței, dacă sunt pe calculatorul acesta."""
        r = din_t1(self.t1 / "b5T" / f"{self.piete[j]['binance']}.npz")
        if r is None:
            return False
        p0, d, fin = r
        n = len(d["ok"])
        a = max(0, n - self.zile * 288)
        self.coada.put(("bare", j, np.arange(p0 + a, p0 + n), {x: v[a:] for x, v in d.items()}))
        if len(fin):
            self.coada.put(("finantare", j, fin[fin[:, 0] > (p0 + a) * V.BARA]))
        return True

    # ---- planul
    def planuieste(self, stiut):
        """Umplerea de la pornire. `stiut` [M, zile]: din câte bare avem deja în fiecare zi (0–1), prima coloană = azi."""
        J = [j for j, p in enumerate(self.piete) if p.get("binance")]
        acum = int(self.ceas())
        m = acum // 60
        if self.t1 is not None:                              # întâi luna de pe disc (câteva secunde): simțurile nu apucă să vorbească fără trecut. Ultimele două zile vin peste ea, din minute
            self.lucrari.extend((self.bare_t1, (j,)) for j in J if (stiut[j, 2:] < .98).any())
        for j in J:
            de_la = m - V.N1 - 1 if stiut[j, 0] < .5 or stiut[j, 1] < .98 else m - 180      # cu un minut în plus: prima mișcare se socotește de la închiderea lui
            self.lucrari.append((self.minute_contract, (j, de_la, m)))
            self.lucrari.append((self.minute_spot, (j, de_la, m)))
        self.lucrari.extend((self.prima, (j, 600)) for j in J)
        self.lucrari.extend((self.finantare, (j,)) for j in J)
        self.lucrari.extend((self.rapoarte, (j,)) for j in J)
        self.lucrari.append((self._zilele_lipsa, (J, acum // 86400)))
        self.total = len(self.lucrari)

    def _zilele_lipsa(self, J, azi):
        """Zilele încă goale: se întreabă firul principal ce lipsește, abia după ce s-a scris ce a venit până acum."""
        r = queue.Queue()
        self.coada.put(("ce_lipseste", r))
        try:
            stiut = r.get(timeout=120)
        except queue.Empty:
            return
        L = [(self.zile_din_arhiva, (j, z)) for j in J if (z := [azi - k for k in range(1, self.zile) if stiut[j, k] < .98])]
        self.lucrari.extend(L)
        self.total += len(L)

    def cere(self, f, *a):
        """O lucrare grăbită (un gol proaspăt), înaintea umplerii."""
        self.grabite.put((f, a))

    def run(self):
        while not self.oprire.is_set():
            t = self.ceas()
            pv = self.pv(t)
            lucru, grabit = None, False
            try:
                lucru, grabit = self.grabite.get_nowait(), True
            except queue.Empty:
                if self.lucrari and not pv:
                    lucru = self.lucrari.popleft()
            if lucru is None:
                self.oprire.wait(.5 if not pv else 5)
                continue
            f, a = lucru
            try:
                f(*a)
                self.ultima_eroare = "" if grabit else self.ultima_eroare
            except Oprit:
                return
            except Pauza as e:                               # gazda a cerut răgaz: se reia de aici după el
                self.lucrari.appendleft(lucru)
                self.total += grabit
                self.oprire.wait(min(600.0, max(1.0, e.pana_la - self.ceas())))
                continue
            except Refuz as e:
                self.erori, self.ultima_eroare = self.erori + 1, str(e)
                self.oprire.wait(60)
            except Exception as e:  # noqa: BLE001 — o piață fără răspuns nu le oprește pe celelalte
                self.erori, self.ultima_eroare = self.erori + 1, f"{getattr(f, '__name__', '?')} {self.piete[a[0]]['binance'] if isinstance(a[0], int) else ''}: {type(e).__name__}: {str(e)[:120]}"
                self.oprire.wait(1)
            self.facute += not grabit

    @property
    def gata_pct(self) -> int:
        return 100 if not self.total else min(100, int(100 * self.facute / self.total))
