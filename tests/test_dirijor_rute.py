"""Ruta /api/dirijor, printr-un server adevărat pe 127.0.0.1: starea, comenzile lui Cosmin și paza (o pagină străină deschisă în același browser nu poate comanda și nici citi nimic).
Fără rețea, fără programul Claude (în locul lui, o punte falsă), fără fereastra de conectare. Rulare: python tests/test_dirijor_rute.py (sub 20 s)."""
import asyncio
import http.client
import json
import os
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
TMP = Path(tempfile.mkdtemp(prefix="test_dirijor_rute_"))
os.environ.update(PARIUAI_DATA=str(TMP / "date"), AITRADING_LUCRU=str(TMP / "lucru"))
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
for _s in ("pariuai.oracol", "pariuai.atelier"):             # Colectorul și Atelierul adevărate nu se pornesc aici
    sys.modules[_s] = None
import uvicorn  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from pariuai import web_cache  # noqa: E402
from pariuai.dirijor import baza, bucla, punte as P, rute as R  # noqa: E402

baza.Baza.SINCRON = "OFF"

n = 0


def ok(c, ce):
    global n
    if not c:
        print("PICAT:", ce)
        sys.exit(1)
    n += 1
    print("ok:", ce)


class Punte:
    fel, stari, intrebari = "gata", 0, []

    def starea(self, din_nou=False):
        Punte.stari += 1
        return {"fel": self.fel, "expira": time.time() + 3 * 86400, "plan": "max", "la": 0}

    def de_ce_nu(self):
        return None

    def intreaba(self, rol, q, schema, timp_max=240):
        self.intrebari.append(q)
        return {**P._gol("raspuns"), "date": {"raspuns": "Răspuns: ăâîșț <b>nu e cod</b>", "bilant": "", "hotarari": []}, "model": "Claude Opus 5.6", "consumat": True}

    def opreste(self):
        pass


# ---------- aplicația: web_cache ca în cea adevărată, plus o rută vecină ----------
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]
(TMP / "date").mkdir()
app, eng = FastAPI(), NS(markets=[{"id": "PF_SOXLUSD", "symbol": "SOXL/USD:USD"}], tickers={}, store=NS(path=None, log=lambda *a: None), _stop=threading.Event())
web_cache.instaleaza(app)


@app.get("/api/vecina")
def vecina():
    return {"ora": time.time()}


R.rute(app, eng)
ok("/api/dirijor" in web_cache.NU_PASTRA and web_cache.NU_PASTRA.count("/api/dirijor") == 1 and "/api/plasa" in web_cache.NU_PASTRA, "discuția nu se servește din memoria de 15 secunde a paginilor")
srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="error"))
threading.Thread(target=srv.run, daemon=True).start()
for _ in range(300):
    if srv.started:
        break
    time.sleep(.05)
GAZDA = f"127.0.0.1:{PORT}"
BUNE = {"Host": GAZDA, "Origin": f"http://{GAZDA}", "Content-Type": "application/json", "X-Panou": "monitor", "Sec-Fetch-Site": "same-origin"}


def cere(*a, **k):
    """O legătură tăiată de sistem (Windows, stație încărcată) nu e un răspuns: se mai întreabă, de cel mult cinci ori."""
    for i in range(5):
        try:
            return _cere(*a, **k)
        except ConnectionError:
            if i == 4:
                raise
            time.sleep(.3)


def _cere(metoda, corp=None, antete=None, cale="/api/dirijor", fara=(), dublu=()):
    """O cerere cu exact antetele date (și Host îl punem noi)."""
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=20)
    c.putrequest(metoda, cale, skip_host=True, skip_accept_encoding=True)
    b = corp if isinstance(corp, bytes) else json.dumps(corp, ensure_ascii=False).encode("utf-8") if corp is not None else b""
    for k, v in [(k, v) for k, v in {**BUNE, **(antete or {})}.items() if k not in fara] + list(dublu):
        c.putheader(k, v)
    if metoda != "GET":
        c.putheader("Content-Length", str(len(b)))
    c.endheaders(b if metoda != "GET" else None)
    r = c.getresponse()
    t, h = r.read(), {k.lower(): v for k, v in r.getheaders()}
    c.close()
    try:
        return r.status, json.loads(t), h
    except ValueError:
        return r.status, t, h


post = lambda corp, **k: cere("POST", corp, **k)
# ---------- înainte să pornească ----------
c, d, h = cere("GET")
ok(c == 200 and d == {"stare": "nepornit"} and h["cache-control"] == "no-store", "fără steagul DIRIJOR: nepornit, ca la celelalte module")
c, d, h = post({"tip": "mesaj", "text": "Salut"})
ok(c == 409 and d["eroare"] == "Dirijorul nu a pornit încă.", "o comandă înainte de pornire e refuzată pe înțeles")
# ---------- pornit ----------
(TMP / "DIRIJOR").write_text("1")
D = bucla.Dirijor(eng, TMP / "date", TMP, Punte())
eng._dirijor = D
fir = threading.Thread(target=D.ruleaza, args=(eng._stop, .05), daemon=True)
fir.start()


def pana(conditie, s=60):
    t = time.monotonic()
    while time.monotonic() - t < s:
        e = cere("GET")[1]
        if conditie(e):
            return e
        time.sleep(.03)
    print("PICAT: așteptat degeaba", json.dumps(e, ensure_ascii=False)[:1500])
    sys.exit(1)


e = pana(lambda e: e["claude"]["stare"] == "gata" and e["claude"]["model"] and e["discutie"])      # starea lui Claude și discuția se citesc una după alta: se așteaptă o poză făcută după răspuns
CONTRACT = {"claude": {"stare", "text", "model", "apeluri_azi", "apeluri_max", "ultimul_la", "urmatorul_la", "conectare_expira"}, "tinta": {"pct_zi", "masurat_24h_pct", "masurat_7z_pct", "de_la_inceput_pct_zi", "zile", "usd_zi_necesar", "usd_zi_masurat", "explicatie"},
            "setari": {"indrazneala", "piete_favorite", "piete_oprite", "putere", "surse", "curajos_pornit", "creiere_pornit", "antrenare_cand", "claude_pornit", "apeluri_max", "fixate"}, "antrenarea": {"voie"}}
ok({"versiune", "scris_la", "simulare", "claude", "tinta", "setari", "discutie", "hotarari", "idei", "lectii", "rezerva", "atelier", "nu_merge", "elev", "antrenarea"} == set(e) and all(v <= set(e[k]) for k, v in CONTRACT.items()), "GET are exact câmpurile din contract")
ok(e["claude"]["model"] == "Claude Opus 5.6" and "Conectarea expiră pe" in e["claude"]["text"] and e["claude"]["conectare_expira"] > time.time(), "cu puțin înainte să expire conectarea, se spune")
t = []
for _ in range(60):
    t0 = time.perf_counter()
    c, d, h = cere("GET")
    t.append(time.perf_counter() - t0)
ok(sorted(t)[30] < .2 and "x-cache-varsta" not in h and h["x-content-type-options"] == "nosniff" and h["cross-origin-resource-policy"] == "same-origin", f"GET din memorie: mediana {sorted(t)[30] * 1000:.1f} ms, cu tot cu server")

# ---------- comenzile ----------
c, d, h = post({"tip": "mesaj", "text": "Ce faci? ăâîșț „da” \U0001F600\nrândul doi"})
ok(c == 200 and [m for m in d["discutie"] if m["cine"] == "cosmin"][-1]["text"] == "Ce faci? ăâîșț „da” \U0001F600\nrândul doi", "mesajul intră întreg, cu diacritice și rânduri; răspunsul e starea întreagă")
e = pana(lambda e: e["discutie"][-1]["cine"] == "claude" and len(e["discutie"]) == 3)
ok("<b>" in e["discutie"][-1]["text"] and [m["stare"] for m in e["discutie"]] == ["raspuns"] * 3, "răspunsul apare singur (textul se arată ca text: „<b>” ajunge neschimbat la pagină)")
c, d, _ = post({"tip": "setare", "cheie": "indrazneala", "valoare": 5})
ok(c == 200 and d["setari"]["indrazneala"] == 5 and d["setari"]["fixate"] == ["indrazneala"] and json.loads((TMP / "date/dirijor/comenzi.json").read_text(encoding="utf-8"))["curajos"]["indrazneala"] == 5, "setarea lui Cosmin e în comenzi până se întoarce răspunsul și rămâne fixată")
c, d, _ = post({"tip": "elibereaza", "cheie": "indrazneala"})
ok(c == 200 and d["setari"]["fixate"] == [], "eliberarea")
ok(post({"tip": "setare", "cheie": "piete_favorite", "valoare": ["PF_SOXLUSD"]})[1]["setari"]["piete_favorite"] == ["PF_SOXLUSD"] and post({"tip": "setare", "cheie": "surse", "valoare": {"ora": False}})[1]["setari"]["surse"]["ora"] is False, "liste și surse")
c, d, _ = post({"tip": "idee", "text": "Plasa mai lată noaptea."})
id_ = d["idei"][0]["id"]
ok(c == 200 and d["idei"][0]["cine"] == "cosmin" and post({"tip": "idee_stare", "id": id_, "stare": "respinsa", "motiv": "m-am răzgândit"})[1]["idei"][0]["motiv"] == "m-am răzgândit", "ideea și starea ei")
r = post({"tip": "curajos", "ce": "viata_noua"})
ok(r[0] >= 400 and "hotarari" not in r[1], "contul nu se mai resetează, nici din pagină")
c, d, _ = post({"tip": "claude", "ce": "opreste"})
ok(d["claude"]["stare"] == "oprit" and d["setari"]["claude_pornit"] is False and post({"tip": "claude", "ce": "gandeste_acum"})[0] == 409 and post({"tip": "claude", "ce": "porneste"})[1]["claude"]["stare"] in ("gata", "gandeste"), "oprit și pornit")
pana(lambda e: e["claude"]["stare"] == "gata")
k = len(Punte.intrebari)
ok(post({"tip": "claude", "ce": "verifica"})[0] == 200 and post({"tip": "claude", "ce": "gandeste_acum"})[0] == 200, "verifică și gândește acum")
pana(lambda e: len(Punte.intrebari) == k + 1 and e["claude"]["stare"] == "gata")

# ---------- fereastra de conectare ----------
deschise = []
if os.name != "nt":
    ok(post({"tip": "claude", "ce": "conecteaza"})[0] == 409, "fereastra de conectare e numai pentru Windows")
vechi, bucla.NT, bucla.os.startfile = (bucla.NT, getattr(os, "startfile", None)), True, lambda *a: deschise.append(a)
ok(post({"tip": "claude", "ce": "conecteaza"}) [0] == 409 and not deschise, "fără fișierul .bat: spus pe înțeles")
(TMP / "Conecteaza_Claude.bat").write_text("@echo off")
Punte.fel = "neconectat"
post({"tip": "claude", "ce": "verifica"})
c, d, _ = post({"tip": "claude", "ce": "conecteaza", "fisier": "C:\\Windows\\System32\\calc.exe", "cmd": "& calc"})
ok(c == 200 and deschise == [(str(TMP / "Conecteaza_Claude.bat"),)] and "S-a deschis o fereastră" in d["claude"]["text"], "se deschide numai fișierul nostru; nimic din cerere nu ajunge în el")
post({"tip": "claude", "ce": "conecteaza"})
ok(len(deschise) == 1, "apăsat de două ori: o singură fereastră")
Punte.fel = "gata"
D.conect["la"] -= 10
ok(pana(lambda e: e["claude"]["stare"] == "gata"), "după conectare pagina se schimbă singură")
bucla.NT = vechi[0]
if vechi[1]:
    os.startfile = vechi[1]
else:
    del os.startfile

# ---------- cereri greșite ----------
inainte = lambda: json.dumps({k: v for k, v in cere("GET")[1].items() if k in ("setari", "discutie", "hotarari", "idei", "lectii")}, sort_keys=True)
S0 = inainte()
rele = [(400, {}), (400, {"tip": "altceva"}), (400, {"tip": ["mesaj"]}), (400, {"tip": "mesaj"}), (400, {"tip": "mesaj", "text": "a" * 4001}), (400, {"tip": "mesaj", "text": {"a": 1}}), (400, {"tip": "mesaj", "text": "parola: Electric2026"}), (400, {"tip": "idee", "text": " "}),
        (400, {"tip": "setare", "cheie": "indrazneala", "valoare": 9}), (400, {"tip": "setare", "cheie": "indrazneala", "valoare": True}), (400, {"tip": "setare", "cheie": "nr", "valoare": 1}), (400, {"tip": "setare", "cheie": {"a": 1}, "valoare": 1}), (400, {"tip": "setare", "cheie": "kraken_api_key", "valoare": "x"}),
        (400, {"tip": "elibereaza", "cheie": "altceva"}), (400, {"tip": "elibereaza"}), (400, {"tip": "idee_stare", "id": 999, "stare": "cont"}), (400, {"tip": "idee_stare", "id": id_, "stare": "x"}), (400, {"tip": "claude", "ce": "rm -rf"}), (400, {"tip": "claude"}), (400, {"tip": "curajos", "ce": "opreste"}),
        (400, b"nu e json"), (400, b"[1]"), (400, b'"x"'), (400, b""), (400, b'{"tip":"setare","cheie":"indrazneala","valoare":NaN}'), (400, b"\xff\xfe"), (400, b"[" * 60000), (413, {"tip": "mesaj", "text": "a" * 70000})]
for cod, corp in rele:
    c, d, _ = post(corp)
    ok(c == cod and isinstance(d, dict) and d["eroare"] and "Electric2026" not in d["eroare"] and "Traceback" not in d["eroare"], f"refuzat cu {cod}: {(corp if isinstance(corp, bytes) else json.dumps(corp, ensure_ascii=False).encode())[:70]!r}")
ok(inainte() == S0, "niciuna nu a schimbat ceva")

# ---------- o pagină străină, un nume străin, alt calculator ----------
bun, S0 = {"tip": "setare", "cheie": "indrazneala", "valoare": 1}, inainte()
for ce, cod, k in (("altă pagină (Origin străin)", 403, dict(antete={"Origin": "https://rau.example"})), ("Origin: null (fișier local, cadru izolat)", 403, dict(antete={"Origin": "null"})), ("alt port de pe calculator", 403, dict(antete={"Origin": "http://127.0.0.1:9999"})),
                   ("alt protocol", 403, dict(antete={"Origin": f"https://{GAZDA}"})), ("două Origin", 403, dict(dublu=[("Origin", "https://rau.example")])), ("nume străin îndreptat spre 127.0.0.1", 403, dict(antete={"Host": f"rau.example:{PORT}", "Origin": f"http://rau.example:{PORT}"})),
                   ("nume lipit de al nostru", 403, dict(antete={"Host": f"127.0.0.1.rau.example:{PORT}"})), ("alt port în Host", 403, dict(antete={"Host": "127.0.0.1:80"})), ("Host fără port", 403, dict(antete={"Host": "127.0.0.1"})), ("fără Host", 400, dict(fara=("Host",))),
                   ("fără X-Panou", 403, dict(fara=("X-Panou",))), ("formular", 415, dict(antete={"Content-Type": "application/x-www-form-urlencoded"})), ("text simplu (fetch fără voie)", 415, dict(antete={"Content-Type": "text/plain"})), ("fără Content-Type", 415, dict(fara=("Content-Type",))),
                   ("Sec-Fetch-Site: cross-site", 403, dict(antete={"Sec-Fetch-Site": "cross-site"}, fara=("Origin",))), ("Sec-Fetch-Site: same-site", 403, dict(antete={"Sec-Fetch-Site": "same-site"}))):
    c, d, h = post(bun, **k)
    ok(c == cod and (not isinstance(d, dict) or "setari" not in d) and "access-control-allow-origin" not in h, f"refuzat cu {c}: {ce}")
ok(inainte() == S0, "niciuna nu a schimbat ceva")
c, d, h = cere("OPTIONS", antete={"Origin": "https://rau.example", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "x-panou,content-type"})
ok(c == 405 and not [x for x in h if x.startswith("access-control")], "browserul întreabă întâi și nu primește voie")
ok(cere("GET", antete={"Host": f"rau.example:{PORT}"})[0] == 403 and cere("GET", antete={"Host": f"localhost:{PORT}"}, fara=("Origin", "X-Panou", "Content-Type"))[0] == 200, "nici discuția nu se poate citi printr-un nume străin; localhost merge")
ok(post(bun, antete={"Host": f"localhost:{PORT}", "Origin": f"http://localhost:{PORT}"})[0] == 200 and post({**bun, "valoare": 2}, fara=("Origin", "Sec-Fetch-Site"))[0] == 200 and post({**bun, "valoare": 3}, antete={"Content-Type": "application/json; charset=utf-8"})[0] == 200, "pagina noastră merge de pe ambele adrese")


async def direct(client, metoda="POST"):
    """Aceeași cerere, venită (după socket) de pe alt calculator."""
    corp, iesire = json.dumps(bun).encode(), []
    sc = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": metoda, "path": "/api/dirijor", "raw_path": b"/api/dirijor", "root_path": "", "scheme": "http", "query_string": b"", "client": (client, 5), "server": ("127.0.0.1", PORT),
          "headers": [(k.lower().encode(), v.encode()) for k, v in BUNE.items()]}

    async def primeste():
        return {"type": "http.request", "body": corp, "more_body": False}

    async def trimite(m):
        iesire.append(m)
    await app(sc, primeste, trimite)
    return iesire[0]["status"]
ok([asyncio.run(direct(c, m)) for c, m in (("192.168.1.20", "POST"), ("192.168.1.20", "GET"), ("127.0.0.1", "GET"))] == [403, 403, 200], "de pe alt calculator: nimic")

# ---------- vecinii ----------
c, d, h = cere("GET", cale="/api/vecina")
ok(h["x-frame-options"] == "SAMEORIGIN" and h["content-security-policy"] == "frame-ancestors 'self'" and cere("GET", cale="/nu-exista")[2]["x-frame-options"] == "SAMEORIGIN", "nicio pagină a aplicației nu se poate pune în rama altui site")
ok(c == 200 and cere("GET", cale="/api/vecina")[1] == d, "celelalte adrese se servesc ca înainte, din memoria paginilor")
eng._stop.set()
fir.join(10)
D.baza.inchide()
c, d, _ = post(bun)
ok(c == 500 and "Traceback" not in d["eroare"] and "sqlite" not in json.dumps(d).lower(), "o defecțiune dinăuntru se spune fără detalii tehnice")
srv.should_exit = True
time.sleep(.2)
shutil.rmtree(TMP, ignore_errors=True)
print(f"test_dirijor_rute: {n} verificări, toate trec")
