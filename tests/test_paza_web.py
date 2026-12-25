"""Paza cererilor care schimbă ceva (pariuai/paza_web.py), pe aplicația adevărată (create_app) și pe un server adevărat pe 127.0.0.1, cu un motor de carton care numai notează ce i s-a cerut.
O pagină străină deschisă în același browser nu poate închide poziții, schimba setări sau șterge cheia; paginile aplicației și scripturile locale merg ca înainte. Fără rețea.
Rulare: python tests/test_paza_web.py (sub 15 s)."""
import asyncio
import http.client
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace as NS

RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
TMP = Path(tempfile.mkdtemp(prefix="test_paza_web_"))
os.environ.update(PARIUAI_DATA=str(TMP / "date"), AITRADING_LUCRU=str(TMP / "lucru"), EWT_SIMULARE="1")
(TMP / "date").mkdir()
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
import uvicorn  # noqa: E402
from pariuai import paza_web  # noqa: E402
from pariuai.web import create_app  # noqa: E402

n, cerute = 0, []


def ok(c, ce):
    global n
    if not c:
        print("PICAT:", ce)
        sys.exit(1)
    n += 1
    print("ok:", ce)


with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]
app = create_app(NS(s={"mod": "simulare"}, state={}, markets=[], tickers={}, store=NS(path=str(TMP / "date" / "memorie.db"), log=lambda *a: None), close_all=cerute.append, say=lambda *a: None))
srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="error"))
threading.Thread(target=srv.run, daemon=True).start()
for _ in range(600):
    if srv.started:
        break
    time.sleep(.05)
GAZDA, TOT = f"127.0.0.1:{PORT}", b'{"tip":"inchide_tot"}'


def cere(*a, **k):
    """O legătură tăiată de sistem (Windows, stație încărcată) nu e un răspuns: se mai întreabă, de cel mult cinci ori."""
    for i in range(5):
        try:
            return _cere(*a, **k)
        except ConnectionError:
            if i == 4:
                raise
            time.sleep(.3)


def _cere(metoda="POST", cale="/api/actiune", corp=TOT, gazda=GAZDA, **antete):
    """O cerere cu exact antetele date; `Origin=[a, b]` = antetul pus de două ori. (cod, ajuns la motor)"""
    c, k = http.client.HTTPConnection("127.0.0.1", PORT, timeout=30), len(cerute)
    c.putrequest(metoda, cale, skip_host=True, skip_accept_encoding=True)
    for nume, v in {"Host": gazda, "Content-Length": str(len(corp)), **{a.replace("_", "-"): v for a, v in antete.items()}}.items():
        for x in v if isinstance(v, list) else [v]:
            c.putheader(nume, x)
    c.endheaders(corp)
    r = c.getresponse()
    b = r.read()
    c.close()
    cere.corp = b
    return r.status, len(cerute) > k


# ---------- ce trece ca înainte ----------
ok(cere() == (200, True), "fără antete de browser (script local, supraveghetor, teste): trece ca înainte")
for ce, k in (("pagina deschisă la 127.0.0.1", {}), ("pagina deschisă la localhost", dict(gazda=f"localhost:{PORT}"))):
    ok(cere(Origin=f"http://{k.get('gazda', GAZDA)}", Sec_Fetch_Site="same-origin", Content_Type="application/json", **k) == (200, True), ce)
ok(cere(Sec_Fetch_Site="same-origin") == (200, True) and cere(Sec_Fetch_Site="none") == (200, True) and cere(Origin=f"HTTP://LocalHost:{PORT}", gazda=f"LocalHost:{PORT}") == (200, True), "numai Sec-Fetch-Site, din pagina noastră sau de la om; litere mari")
ok(cere(corp=b'{"tip":"altceva"}')[0] == 400 and "necunoscut" in cere.corp.decode(), "refuzurile rutelor rămân ale lor")

# ---------- ce se oprește ----------
strain = {"Origin": "https://rau.example", "Sec-Fetch-Site": "cross-site", "Content-Type": "text/plain;charset=UTF-8"}
for ce, k in (("fetch no-cors text/plain dintr-o pagină străină (cazul găsit de audit)", {a.replace("-", "_"): v for a, v in strain.items()}), ("numai Origin străin (browser vechi)", dict(Origin="https://rau.example")), ("Origin: null (fișier local, cadru izolat)", dict(Origin="null")),
              ("alt port de pe calculator", dict(Origin="http://127.0.0.1:5000")), ("alt protocol", dict(Origin=f"https://{GAZDA}")), ("nume lipit de al nostru", dict(Origin=f"http://{GAZDA}.rau.example")), ("Origin gol", dict(Origin="")),
              ("Origin pus de două ori", dict(Origin=[f"http://{GAZDA}", "https://rau.example"])), ("Sec-Fetch-Site: cross-site, fără Origin", dict(Sec_Fetch_Site="cross-site")), ("Sec-Fetch-Site: same-site", dict(Sec_Fetch_Site="same-site")),
              ("Sec-Fetch-Site necunoscut", dict(Sec_Fetch_Site="altceva")), ("un nume străin îndreptat spre 127.0.0.1", dict(gazda=f"rau.example:{PORT}", Origin=f"http://rau.example:{PORT}", Sec_Fetch_Site="same-origin")), ("același, fără Origin", dict(gazda=f"rau.example:{PORT}")),
              ("nume care începe ca al nostru", dict(gazda=f"127.0.0.1.rau.example:{PORT}")), ("„testserver” pe serverul adevărat", dict(gazda="testserver"))):
    ok(cere(**k) == (403, False) and json.loads(cere.corp)["eroare"], "403, nimic la motor: " + ce)
rute = sorted({(m, r.path) for r in app.routes for m in getattr(r, "methods", None) or () if m not in ("GET", "HEAD")})
ok({("POST", "/api/actiune"), ("POST", "/api/setari"), ("POST", "/api/astra/cheie"), ("DELETE", "/api/astra/cheie")} <= set(rute), "rutele care schimbă ceva: " + ", ".join(f"{m} {c}" for m, c in rute))
inainte = sorted((f.name, f.read_bytes()) for f in (TMP / "date").rglob("*") if f.is_file())
for m, c in rute + [("PUT", "/api/setari"), ("PATCH", "/api/actiune"), ("post", "/api/actiune"), ("POST", "/nu-exista")]:
    ok(cere(m, c, b'{"risc_pe_tranzactie_pct":1,"mod":"real"}', **{a.replace("-", "_"): v for a, v in strain.items()}) == (403, False), f"nicio rută nu e uitată: {m} {c}")
ok(inainte == sorted((f.name, f.read_bytes()) for f in (TMP / "date").rglob("*") if f.is_file()), "niciun fișier de date nu s-a schimbat")

# un refuz ajunge la cel care a cerut și când corpul e mare: serverul îl citește și îl aruncă, nu taie legătura (pe Windows clientul ar vedea numai „connection reset”)
for marime in (70_000, 900_000):
    try:
        r = _cere(corp=b"x" * marime, Origin="https://rau.example")
    except ConnectionError as e:
        r = type(e).__name__
    ok(r == (403, False) and "altă pagină" in cere.corp.decode(), f"refuz citibil la un corp de {marime} de octeți")

# ---------- citirea nu se schimbă ----------
ok(cere("GET", "/", b"", Origin="https://rau.example", Sec_Fetch_Site="cross-site")[0] == 200 and cere("GET", "/arhiva", b"")[0] == 200 and cere("GET", "/api/cont-ai", b"")[0] == 200, "GET merge ca înainte (o legătură din altă parte deschide pagina)")
ok(cere("OPTIONS", "/api/actiune", b"", Origin="https://rau.example", Access_Control_Request_Method="POST")[0] == 405, "browserul întreabă întâi și nu primește voie")


async def direct(server, gazda, **antete):
    """Clientul de teste (starlette) nu trece prin rețea: serverul lui se numește „testserver”. Pe stație nu e instalat, deci cererea se face de mână."""
    iesire = []
    sc = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "path": "/api/actiune", "raw_path": b"/api/actiune", "root_path": "", "scheme": "http", "query_string": b"", "client": ("testclient", 5), "server": server,
          "headers": [(b"host", gazda.encode())] + [(a.replace("_", "-").lower().encode(), v.encode()) for a, v in antete.items()], "app": app, "state": {}}

    async def primeste():
        return {"type": "http.request", "body": TOT, "more_body": False}

    async def trimite(m):
        iesire.append(m)
    await app(sc, primeste, trimite)
    return iesire[0]["status"]
ok(asyncio.run(direct(("testserver", 80), "testserver")) == 200 and asyncio.run(direct(("testserver", 80), "testserver", Origin="http://testserver")) == 200, "clientul de teste merge ca înainte")
ok(asyncio.run(direct(("testserver", 80), "testserver", Origin="https://rau.example")) == 403 and asyncio.run(direct(("127.0.0.1", 8765), "testserver")) == 403, "dar numele lui nu deschide aplicația adevărată")
ok(paza_web.de_ce_nu({"type": "websocket", "headers": []}) is None and paza_web.de_ce_nu({"type": "lifespan"}) is None, "pornirea și oprirea serverului nu trec prin pază")

# ---------- paginile aplicației cer numai de la ele însele ----------
rele = [(f.name, m) for f in (RAD / "pariuai/static").rglob("*") if f.suffix in (".html", ".js") for m in re.findall(r"(?:fetch|post)\(\s*[`'\"](https?:[^`'\"]+)", f.read_text(encoding="utf-8"))]
ok(not rele, f"nicio pagină nu trimite spre o adresă întreagă {rele}")
srv.should_exit = True
time.sleep(.3)
shutil.rmtree(TMP, ignore_errors=True)
print(f"test_paza_web: {n} verificări, toate trec")
