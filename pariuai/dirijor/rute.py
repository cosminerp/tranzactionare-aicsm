"""Ruta /api/dirijor. În web.py, după celelalte rute:   from .dirijor.rute import rute; rute(app, engine)

GET întoarce starea din memorie. POST primește comenzile lui Cosmin și e păzit ca un site străin, deschis în același browser, să nu poată comanda nimic: numai de pe calculatorul acesta, numai
cu adresa 127.0.0.1 / localhost și portul aplicației (un nume străin îndreptat spre 127.0.0.1 e refuzat), fără Origin străin, numai JSON și numai cu antetul X-Panou (pe care un site străin
nu îl poate pune fără voia aplicației). Nici GET nu răspunde pe un nume străin: în discuție sunt vorbele lui Cosmin."""
import json

from fastapi import Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from ..paza_web import goleste

ADRESA, MAX_OCTETI = "/api/dirijor", 65_536
ANTETE = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Cross-Origin-Resource-Policy": "same-origin"}


def _json(d, cod=200) -> Response:
    return Response(d if isinstance(d, bytes) else json.dumps(d, ensure_ascii=False).encode("utf-8"), cod, ANTETE, "application/json")


def _gazda(req) -> str | None:
    """Antetul Host, dacă e al aplicației de pe calculatorul acesta; altfel None."""
    h = req.headers.getlist("host")
    port = (req.scope.get("server") or (None, None))[1]
    return h[0] if len(h) == 1 and h[0].lower() in {f"{a}:{port}" for a in ("127.0.0.1", "localhost", "[::1]")} | ({"127.0.0.1", "localhost"} if port == 80 else set()) else None


def _local(req) -> bool:
    return (req.client.host if req.client else "") in ("127.0.0.1", "::1", "localhost")


def paza(req) -> tuple[int, str] | None:
    """De ce nu se primește comanda, sau None."""
    h = _gazda(req)
    if not _local(req):
        return 403, "Numai de pe calculatorul acesta."
    if h is None:
        return 403, "Adresă nepermisă."
    o = req.headers.getlist("origin")
    if o and (len(o) != 1 or o[0].lower() != f"http://{h.lower()}") or req.headers.get("sec-fetch-site", "same-origin") != "same-origin":
        return 403, "Cerere venită din altă pagină."
    if not req.headers.get("x-panou"):
        return 403, "Lipsește antetul paginii."
    if req.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        return 415, "Se primește numai JSON."
    return None


async def _corp(req) -> bytes | None:
    """Corpul cererii, sau None dacă e prea mare (nu se păstrează mai mult de atât, orice ar spune antetul; restul se aruncă)."""
    b, mai = b"", True
    while mai:
        m = await req.receive()
        if m["type"] != "http.request":
            return None
        b, mai = b + (m.get("body") or b""), m.get("more_body")
        if len(b) > MAX_OCTETI:
            if mai:
                await goleste(req.receive)
            return None
    return b


def _fara_infinit(x):
    raise ValueError(x)


class FaraRama:
    """De când pagina poate comanda, nu mai are voie să stea în rama altui site: altfel un click „furat” acolo ar fi o comandă adevărată a lui Cosmin."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def trimite(m):
            if m["type"] == "http.response.start":
                m = {**m, "headers": [*m.get("headers", ()), (b"x-frame-options", b"SAMEORIGIN"), (b"content-security-policy", b"frame-ancestors 'self'")]}
            await send(m)
        await self.app(scope, receive, trimite if scope["type"] == "http" else send)


def rute(app, engine):
    from .. import web_cache
    app.add_middleware(FaraRama)
    if ADRESA not in web_cache.NU_PASTRA:                    # discuția nu se servește din memoria de 15 secunde a paginilor
        web_cache.NU_PASTRA = (*web_cache.NU_PASTRA, ADRESA)

    def dirijorul():
        return getattr(engine, "_dirijor", None)

    @app.get(ADRESA)
    async def dirijor_stare(req: Request):
        if not _local(req) or _gazda(req) is None:
            return _json({"eroare": "Adresă nepermisă."}, 403)
        d = dirijorul()
        return _json(d.vezi() if d is not None else {"stare": "nepornit"})

    @app.post(ADRESA)
    async def dirijor_comanda(req: Request):
        nu = paza(req)
        if nu:
            await goleste(req.receive)
            return _json({"eroare": nu[1]}, nu[0])
        b = await _corp(req)
        if b is None:
            return _json({"eroare": "Textul e prea lung: cel mult 4.000 de semne."}, 413)
        try:
            c = json.loads(b.decode("utf-8"), parse_constant=_fara_infinit)
        except (ValueError, RecursionError):
            c = None
        if not isinstance(c, dict):
            return _json({"eroare": "Cererea nu se poate citi."}, 400)
        d = dirijorul()
        if d is None:
            return _json({"eroare": "Dirijorul nu a pornit încă."}, 409)
        from .bucla import Refuz
        try:
            return _json(await run_in_threadpool(d.comanda, c))
        except Refuz as e:
            return _json({"eroare": e.text}, e.cod)
        except Exception as e:  # noqa: BLE001 — detaliile rămân în jurnalul tehnic, nu pleacă spre pagină
            d.jurnal(f"comandă din pagină: {type(e).__name__}: {str(e)[:200]}")
            return _json({"eroare": "Nu s-a putut face acum. Mai încearcă o dată."}, 500)
