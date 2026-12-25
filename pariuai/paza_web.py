"""Paza cererilor care schimbă ceva (POST, PUT, PATCH, DELETE), pentru toate rutele deodată. În web.py, chiar înainte de `return app`: un singur rând.

O pagină străină deschisă în același browser poate trimite cereri spre 127.0.0.1 fără să citească răspunsul („închide tot” ar fi ajuns la motor). Browserul spune însă singur, în antete pe care pagina
nu le poate schimba, de unde vine cererea: `Origin` și `Sec-Fetch-Site`. Dacă vreunul arată altă pagină, cererea se oprește aici, înaintea oricărei rute. Cererile fără antetele acestea (scripturile
locale, supraveghetorul, testele) trec ca înainte. `Host` trebuie să fie calculatorul acesta: un nume străin îndreptat spre 127.0.0.1 ar trece altfel drept „aceeași pagină”."""
from __future__ import annotations

import asyncio
import json
import re

CITIRE = ("GET", "HEAD", "OPTIONS")
LOCALE = ("127.0.0.1", "localhost", "[::1]")


def de_ce_nu(scope) -> str | None:
    """Motivul pentru care cererea se oprește, sau None."""
    if scope["type"] != "http" or scope["method"] in CITIRE:
        return None
    a = lambda nume: [v.decode("latin-1").strip().lower() for k, v in scope["headers"] if k.lower() == nume]
    gazda, origine, loc = a(b"host"), a(b"origin"), a(b"sec-fetch-site")
    nume, port = scope.get("server") or (None, None)
    # „testserver” e numele clientului de teste, care nu trece prin rețea; pe serverul adevărat nu e primit
    bune = LOCALE + (("testserver",) if nume == "testserver" else ())
    if len(gazda) != 1 or re.sub(r":\d+$", "", gazda[0]) not in bune:
        return "Adresă nepermisă."
    if origine and (len(origine) != 1 or origine[0] not in {f"http://{x}:{port}" for x in bune} | ({f"http://{x}" for x in bune} if port in (80, None) else set())):
        return "Cerere venită din altă pagină."
    if any(x not in ("same-origin", "none") for x in loc):
        return "Cerere venită din altă pagină."
    return None


async def goleste(receive, limita=1 << 20, secunde=3):
    """Citește și aruncă restul unei cereri refuzate (cel mult 1 MB, cel mult 3 secunde). Fără asta, pe Windows, cine a trimis-o vede „legătura a fost tăiată” în locul motivului: serverul închide cu date necitite."""
    try:
        async with asyncio.timeout(secunde):
            n = 0
            while n <= limita:
                m = await receive()
                if m["type"] != "http.request" or not m.get("more_body"):
                    return
                n += len(m.get("body") or b"")
    except TimeoutError:
        pass


class PazaWeb:
    """Strat ASGI: se adaugă ultimul, ca să fie primul care vede cererea (nici memoria paginilor nu o mai află)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        motiv = de_ce_nu(scope)
        if motiv is None:
            return await self.app(scope, receive, send)
        await goleste(receive)
        corp = json.dumps({"eroare": motiv}, ensure_ascii=False).encode("utf-8")
        await send({"type": "http.response.start", "status": 403, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(corp)).encode()), (b"cache-control", b"no-store")]})
        await send({"type": "http.response.body", "body": corp})


def instaleaza(app):
    app.add_middleware(PazaWeb)
