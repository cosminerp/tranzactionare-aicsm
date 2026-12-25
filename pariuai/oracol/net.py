"""Clientul de rețea al colectorului: numai citire de date publice, politicos.

- **listă închisă de gazde** (strânsă din cititori): o adresă din afara ei nu pleacă; numai https; o trimitere mai departe (redirect) e urmată numai spre o gazdă din listă;
- **o singură cerere odată pe gazdă**, cu pauza ei minimă între cereri, pe o legătură ținută deschisă cât se poate;
- **429 / 418**: gazda stă cât cere ea (`Retry-After`), altfel 1, 2, 4… minute, cel mult o oră; nimeni nu o mai întreabă între timp;
- **401 / 403 / 451**: gazda nu vrea să fie citită. Se oprește și se vede pe ecran. Nu se încearcă alte antete sau alte drumuri; o singură întrebare pe zi arată dacă s-a răzgândit;
- nimic de-al nostru nu pleacă: nicio cheie, niciun cookie, nicio dată; antetul spune numai că e un cititor de date publice."""
from __future__ import annotations

import http.client
import json
import socket
import ssl
import threading
import time
import zlib
from collections import Counter, deque
from urllib.parse import urljoin, urlsplit

UA = "Mozilla/5.0 (compatible; cititor-date-publice/1.0)"
MAX_OCTETI, MAX_DESFACUT = 8 * 1024 * 1024, 16 * 1024 * 1024      # cât primim de la o gazdă; cât are voie să ajungă după desfacere
PAUZA_MAX_S, REFUZ_S, LEGATURA_VECHE_S, TIMP_S, TIMP_MAX_S = 3600.0, 86400.0, 70.0, 10.0, 20.0      # un singur fir de rețea: nicio gazdă nu are voie să îl țină mult


class Eroare(Exception):
    """Gazda nu a răspuns sau a răspuns altceva decât trebuia."""


class FaraRaspuns(Eroare):
    """Nici măcar un răspuns: nume negăsit, timp depășit, legătură căzută."""


class Pauza(Exception):
    """Gazda a cerut să o lăsăm în pace până la `pana_la` (secunde epoch)."""
    def __init__(self, gazda, pana_la):
        super().__init__(f"{gazda}: pauză cerută de ea")
        self.gazda, self.pana_la = gazda, pana_la


class Refuz(Exception):
    """Gazda nu vrea să fie citită (401 / 403 / 451)."""
    def __init__(self, gazda, cod, pana_la):
        super().__init__(f"{gazda} nu ne lasă să citim (HTTP {cod})")
        self.gazda, self.cod, self.pana_la = gazda, cod, pana_la


class Oprit(Exception):
    """Procesul se închide."""


class Gazda:
    """O gazdă: legătura, ritmul, pauzele și socoteala ei."""
    def __init__(self, nume, pas_s, net):
        self.nume, self.pas_s, self.net = nume, float(pas_s), net
        self.lacat = threading.Lock()
        self.urm = 0.0                                       # ceas monoton: când e voie următoarea cerere
        self.pana_la, self.sir = 0.0, 0                      # pauză cerută; de câte ori la rând
        self.refuz = None                                    # (cod, până când)
        self.leg, self.leg_t = None, 0.0
        self.cereri, self.octeti, self.coduri, self.ms, self.eroare = 0, 0, Counter(), deque(maxlen=200), None

    def _inchide(self):
        if self.leg is not None:
            try:
                self.leg.close()
            except Exception:  # noqa: BLE001
                pass
            self.leg = None

    def _o_cerere(self, metoda, cale, corp, antete, timp):
        """O cerere pe legătura ținută deschisă; dacă serverul a închis-o între timp, încă o dată pe una nouă."""
        if self.leg is not None and time.monotonic() - self.leg_t > LEGATURA_VECHE_S:
            self._inchide()
        while True:
            noua = self.leg is None
            if noua:
                self.leg = self.net.legatura(self.nume, timp)
            rupta: list = []
            paznic = threading.Timer(3 * timp, _taie, (self.leg, rupta))      # termenul întregii cereri, cu tot cu antete: o gazdă care picură nu ține firul
            paznic.daemon = True
            paznic.start()
            try:
                self.leg.timeout = timp
                if self.leg.sock is not None:
                    self.leg.sock.settimeout(timp)
                self.leg.request(metoda, self.net.cale(self.nume, cale), body=corp, headers=antete)
                r = self.leg.getresponse()
                b = _corp(r, time.monotonic() + 3 * timp)
                if rupta:                                    # ruptă de paznic: ce a apucat să vină nu e un răspuns
                    raise FaraRaspuns(f"{self.nume}: răspunsul vine prea încet")
                self.leg_t = time.monotonic()
                if r.will_close:
                    self._inchide()
                return r.status, b, r
            except Eroare:
                self._inchide()
                raise
            except (http.client.HTTPException, ConnectionError, ssl.SSLError, BrokenPipeError) as e:
                self._inchide()
                if noua or isinstance(e, http.client.IncompleteRead):
                    raise (Eroare if isinstance(e, http.client.IncompleteRead) else FaraRaspuns)(f"{self.nume}: {type(e).__name__} {str(e)[:120]}") from e
            except OSError as e:                             # nume negăsit, timp depășit, rețea căzută
                self._inchide()
                raise FaraRaspuns(f"{self.nume}: {type(e).__name__} {str(e)[:120]}") from e
            finally:
                paznic.cancel()

    def cere(self, metoda, cale, corp, antete, timp):
        with self.lacat:
            acum = self.net.ceas()
            if self.refuz and acum < self.refuz[1]:
                raise Refuz(self.nume, *self.refuz)
            if acum < self.pana_la:
                raise Pauza(self.nume, self.pana_la)
            if self.net.oprire.wait(max(0.0, self.urm - time.monotonic())):
                raise Oprit
            t = time.perf_counter()
            self.cereri += 1
            try:
                cod, b, r = self._o_cerere(metoda, cale, corp, antete, timp)
            except Eroare as e:
                self.coduri["fără răspuns"] += 1
                self.eroare = str(e)
                raise
            finally:
                self.urm = time.monotonic() + self.pas_s
            self.ms.append((time.perf_counter() - t) * 1000)
            self.octeti += len(b)
            self.coduri[cod] += 1
            if cod in (429, 418):
                self.sir += 1
                try:
                    s = float(r.getheader("Retry-After") or 0)
                except ValueError:
                    s = 0.0
                self.pana_la = self.net.ceas() + min(PAUZA_MAX_S, s if s > 0 else 60.0 * 2 ** (self.sir - 1))
                raise Pauza(self.nume, self.pana_la)
            if cod in (401, 403, 451):
                self.refuz = (cod, self.net.ceas() + REFUZ_S)
                raise Refuz(self.nume, *self.refuz)
            self.refuz = None
            if cod < 400:
                self.sir = 0
            return cod, b, r

    def fisa(self) -> dict:
        L = sorted(self.ms)
        q = lambda p: round(L[min(len(L) - 1, int(p * len(L)))]) if L else None
        return {"cereri": self.cereri, "coduri": {str(k): v for k, v in self.coduri.items()}, "ms_p50": q(.5), "ms_p95": q(.95), "kb": round(self.octeti / 1024), "pauza_pana_la": round(self.pana_la) or None,
                "refuzata": self.refuz[0] if self.refuz else None, "eroare": self.eroare}


def _taie(leg, rupta):
    """Rupe legătura din alt fir: citirea care aștepta se termină."""
    rupta.append(1)
    try:
        if leg.sock is not None:
            leg.sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def _corp(r, termen: float) -> bytes:
    """Corpul răspunsului, desfăcut dacă a venit comprimat; prea mare sau prea încet = eroare, nu memorie plină sau fir ținut în loc."""
    B, n = [], 0
    while True:
        b = r.read1(65536)                                   # cât a sosit, nu „așteaptă până se umple": o gazdă care picură se vede la termen
        if not b:
            break
        B.append(b)
        n += len(b)
        if n > MAX_OCTETI:
            raise http.client.IncompleteRead(b"", 0)
        if time.monotonic() > termen:
            raise FaraRaspuns("răspunsul vine prea încet")
    b = b"".join(B)
    if (r.getheader("Content-Encoding") or "").lower() in ("gzip", "x-gzip", "deflate"):
        d = zlib.decompressobj(47)                           # gzip sau zlib, recunoscute singure
        try:
            b = d.decompress(b, MAX_DESFACUT)
        except zlib.error as e:
            raise http.client.HTTPException(f"corp comprimat stricat ({e})") from e
        if d.unconsumed_tail:
            raise http.client.IncompleteRead(b"", 0)
    return b


class Net:
    """`gazde`: {gazda: pauza minimă în secunde între două cereri}. `proba`: numai pentru teste, un server de pe acest calculator („http://127.0.0.1:port”), care primește cererile sub /gazda/cale."""
    def __init__(self, gazde: dict, oprire=None, ceas=time.time, proba: str | None = None):
        self.oprire, self.ceas = oprire or threading.Event(), ceas
        self.proba = urlsplit(proba).netloc if proba and proba.startswith("http://127.0.0.1:") else None
        self.gazde = {g: Gazda(g, 0.0 if self.proba else p, self) for g, p in gazde.items()}
        self._tls = None

    def legatura(self, gazda, timp):
        if self.proba:
            return http.client.HTTPConnection(self.proba, timeout=timp)
        if self._tls is None:
            self._tls = ssl.create_default_context()
        return http.client.HTTPSConnection(gazda, timeout=timp, context=self._tls)

    def cale(self, gazda, cale):
        return f"/{gazda}{cale}" if self.proba else cale

    def _gazda(self, url):
        u = urlsplit(url)
        if u.scheme != "https" or u.netloc not in self.gazde:
            raise Eroare(f"adresă nepermisă: {u.scheme}://{u.netloc}")
        return self.gazde[u.netloc], (u.path or "/") + ("?" + u.query if u.query else "")

    def ia(self, url: str, antete: dict | None = None, timp: float = TIMP_S, corp=None) -> bytes:
        """Octeții unei adrese publice. `corp` (dicționar) = întrebare POST cu JSON, pentru API-urile publice care nu au altă formă (Hyperliquid)."""
        a = {"User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "gzip", "Accept-Language": "en", **(antete or {})}
        b = None
        if corp is not None:
            b, a["Content-Type"] = json.dumps(corp).encode(), "application/json"
        timp = min(timp, TIMP_MAX_S)
        for _ in range(4):
            g, cale = self._gazda(url)
            cod, x, r = g.cere("GET" if b is None else "POST", cale, b, a, timp)
            if cod in (301, 302, 303, 307, 308) and r.getheader("Location") and b is None:
                url = urljoin(url, r.getheader("Location"))
                continue
            if cod != 200:
                g.eroare = f"HTTP {cod}: {x[:120].decode('utf-8', 'replace')}"
                raise Eroare(f"{g.nume}: HTTP {cod}")
            return x
        raise Eroare("prea multe trimiteri mai departe")

    def json(self, url: str, **k):
        b = self.ia(url, **k)
        try:
            return json.loads(b)
        except ValueError as e:
            raise Eroare(f"{urlsplit(url).netloc}: răspunsul nu e JSON ({b[:60]!r})") from e

    def ragaz(self, gazde) -> float:
        """Peste câte secunde au voie să fie întrebate toate gazdele astea (0 = acum)."""
        return max([0.0] + [self.gazde[g].urm - time.monotonic() for g in gazde if g in self.gazde])

    def fise(self) -> dict:
        return {n: g.fisa() for n, g in self.gazde.items()}
