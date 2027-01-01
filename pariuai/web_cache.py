"""Pagina se încarcă instant (12.12.2026): răspunsurile GET /api/* se servesc din memorie, iar un singur fir le
recalculează în fundal, pe rând, cât timp cineva le cere.

- Prima cerere a unei adrese se calculează normal și se păstrează.
- Cererile următoare primesc imediat ultima variantă (antetul `X-Cache-Varsta` = vârsta în secunde); dacă e mai
  veche decât termenul ei, firul de fundal o recalculează (o adresă odată, ca să nu încarce stația).
- Termenul se adaptează: cel puțin `TTL_MIN` secunde și de 10 ori durata ultimului calcul; între două recalculări firul
  face o pauză cât durata ultimului calcul (stația rămâne liberă cel puțin jumătate din timp).
- O adresă se calculează o singură dată deodată: cererile simultane ale aceleiași adrese așteaptă același calcul
  (13.12: trei calcule paralele ale aceleiași pagini grele încetineau baza și bucla motorului).
- După o comandă (POST) se uită starea (/api/stare), ca butoanele să arate imediat noua setare.
- Adresele cu efecte sau proba pe loc (`/api/repornire`) nu se păstrează niciodată.
Numai citire: nu schimbă ce calculează aplicația, doar când se calculează."""
from __future__ import annotations

import asyncio
import threading
import time
import urllib.request

from starlette.requests import Request
from starlette.responses import Response

from .antrenare import pagina_citeste

TTL_MIN = 15.0
PAUZA_START = 5.0
MAX_VARSTA = 600.0          # peste 10 minute fără recalculare reușită: se calculează din nou, pe loc
ACTIV_S = 900.0             # o adresă se ține caldă cât a fost cerută în ultimele 15 minute
NU_PASTRA = ("/api/repornire", "/api/monitor/", "/api/cont-ai", "/api/plasa", "/api/laborator",
             "/api/curajos", "/api/creiere", "/api/dirijor", "/api/parcurs", "/api/oracol", "/api/atelier", "/api/straturi", "/api/scoala", "/api/bursa")   # cont-ai, plasa, laborator, curajos, creiere, dirijor, parcurs, oracol, atelier, straturi: fișiere mici, citite pe loc; memoria le-ar face doar mai vechi
ANTET = "x-incalzire"
CALDE_LA_PORNIRE = ("/api/stare", "/api/m15", "/api/capital", "/api/pnl", "/api/astazi", "/api/executie",
                    "/api/tranzactii", "/api/pozitii", "/api/radar", "/api/statie")


class Cache:
    def __init__(self):
        self.d: dict[str, dict] = {}
        self.lock = threading.Lock()
        self.port: int | None = None
        self._fir: threading.Thread | None = None
        self._stop = False
        self.lacate: dict = {}

    # ---------------------------------------------------------------- memoria
    def ia(self, cheie: str, activ=True):
        with self.lock:
            e = self.d.get(cheie)
            if activ and e is not None:
                e["cerut_la"] = time.time()
            return e

    def pune(self, cheie: str, corp: bytes, tip: str | None, durata: float, activ=True):
        with self.lock:
            vechi = self.d.get(cheie) or {}
            self.d[cheie] = {"corp": corp, "tip": tip or "application/json", "la": time.time(), "durata": durata,
                             "cerut_la": vechi.get("cerut_la", time.time() if activ else 0.)}

    def uita(self, cheie: str):
        with self.lock:
            self.d.pop(cheie, None)

    def termen(self, e: dict) -> float:
        return max(TTL_MIN, 10.0 * float(e.get("durata") or 0.0))

    # ---------------------------------------------------------------- firul de fundal
    def porneste(self, port: int | None):
        if port:
            self.port = port
        if self._fir is None or not self._fir.is_alive():
            self._fir = threading.Thread(target=self._bucla, name="web-cache", daemon=True)
            self._fir.start()

    def _de_recalculat(self) -> str | None:
        acum = time.time()
        with self.lock:
            cand = [(acum - e["la"] - self.termen(e), k) for k, e in self.d.items()
                    if acum - e.get("cerut_la", 0) < ACTIV_S and acum - e["la"] >= self.termen(e)]
        return max(cand)[1] if cand else None

    def _bucla(self):
        time.sleep(PAUZA_START)
        for k in CALDE_LA_PORNIRE:          # după o repornire, primele carduri sunt gata înainte să deschizi pagina
            if self._stop:
                return
            if k not in self.d:
                self._cere(k)
        while not self._stop:
            k = self._de_recalculat()
            if k is None:
                time.sleep(1.0)
                continue
            t0 = time.monotonic()
            self._cere(k)
            time.sleep(min(60.0, max(1.0, time.monotonic() - t0)))

    def _cere(self, cheie: str):
        if not self.port:
            return
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{self.port}{cheie}", headers={ANTET: "1"})
            urllib.request.urlopen(req, timeout=180).read()
        except Exception:                   # noqa: BLE001 — încercăm din nou la următorul termen
            with self.lock:
                e = self.d.get(cheie)
                if e is not None:
                    e["la"] = time.time() - self.termen(e) + 10.0   # pauză scurtă înainte de reîncercare


def _cheie(request: Request) -> str:
    q = request.url.query
    return request.url.path + ("?" + q if q else "")


async def _corp(resp) -> bytes:
    if hasattr(resp, "body") and resp.body is not None and not hasattr(resp, "body_iterator"):
        return resp.body
    parti = []
    async for c in resp.body_iterator:
        parti.append(c if isinstance(c, bytes) else c.encode())
    return b"".join(parti)


def instaleaza(app, port_implicit: int | None = 8765) -> Cache:
    C = Cache()
    app.state.web_cache = C

    @app.middleware("http")
    async def _cache_api(request: Request, call_next):
        cale = request.url.path
        if request.headers.get("x-om") == "1":
            pagina_citeste()                # un om e în fața paginii: antrenarea care așteaptă să fie închisă îi lasă calculatorul
        if request.method != "GET":
            resp = await call_next(request)
            if cale.startswith("/api/"):
                C.uita("/api/stare")        # comanda trebuie să se vadă imediat în starea afișată
            return resp
        if not cale.startswith("/api/") or cale.startswith(NU_PASTRA):
            return await call_next(request)
        if request.url.hostname not in ("127.0.0.1", "localhost") or not request.url.port:
            return await call_next(request)     # numai aplicația reală (testele cu TestClient văd calculul direct)
        # Monitorul deschide numai raportul selectat. Nu preîncărcăm panoul clasic.
        doar_la_cerere = request.headers.get("x-panou") == "monitor"
        if not doar_la_cerere and C.port != request.url.port:
            C.porneste(request.url.port)
        cheie = _cheie(request)
        incalzire = request.headers.get(ANTET) == "1"

        def din_memorie():
            e = C.ia(cheie, activ=not (doar_la_cerere or incalzire))
            if e is None:
                return None
            limita = min(MAX_VARSTA, C.termen(e)) if doar_la_cerere else MAX_VARSTA
            if time.time() - e["la"] < limita:
                return Response(content=e["corp"], media_type=e["tip"],
                                headers={"X-Cache-Varsta": f"{time.time() - e['la']:.0f}", "Cache-Control": "no-store"})
            return None

        if not incalzire:
            r = din_memorie()
            if r is not None:
                return r
        lk = C.lacate.setdefault(cheie, asyncio.Lock())
        async with lk:                       # un singur calcul deodată pe adresă
            if not incalzire:
                r = din_memorie()            # calculat între timp de cererea din față
                if r is not None:
                    return r
            return await _calculeaza(request, call_next, cheie)

    async def _calculeaza(request, call_next, cheie):
        t0 = time.monotonic()
        resp = await call_next(request)
        corp = await _corp(resp)
        durata = time.monotonic() - t0
        if resp.status_code == 200 and corp:          # un corp gol nu se păstrează (ar fi servit apoi ca răspuns valid)
            C.pune(cheie, corp, resp.media_type or resp.headers.get("content-type"), durata,
                   activ=request.headers.get("x-panou") != "monitor")
        hdr = {k: v for k, v in resp.headers.items() if k.lower() not in ("content-length",)}
        return Response(content=corp, status_code=resp.status_code, headers=hdr, media_type=resp.media_type)

    return C
