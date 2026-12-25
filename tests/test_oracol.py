import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""25.12.2026. Colectorul (pariuai/oracol): clientul de rețea politicos, baza cu două ore, citirea pentru celelalte module, gazda cititorilor, starea pentru ecran, paznicul din motor.
Internetul e un server fals de pe aceeași mașină; ceasul e fals peste tot unde contează."""
import gzip
import socket
import json
import math
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RAD = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAD))
T, n = Path(tempfile.mkdtemp(prefix="oracol_")), 0
os.environ["PARIUAI_DATA"] = str(T / "date_nefolosite")
import pariuai.oracol as O  # noqa: E402
from pariuai.oracol import baza as B, citire as R, unelte as U  # noqa: E402
from pariuai.oracol.cititori import Asteapta, Citit, DinModul, ev, incarca  # noqa: E402
from pariuai.oracol.net import Eroare, FaraRaspuns, Net, Oprit, Pauza, Refuz  # noqa: E402
from pariuai.oracol.proces import Proces  # noqa: E402

B.Baza.SINCRON = "OFF"


def ok(c, m, *v):
    global n
    assert c, m + "".join(f"\n  {x!r}" for x in v)
    n += 1
    print("ok:", m, flush=True)


def pana(f, sec, ce):
    t = time.monotonic()
    while time.monotonic() - t < sec:
        try:
            v = f()
            if v:
                return v
        except (OSError, ValueError, KeyError, sqlite3.Error):
            pass
        time.sleep(.05)
    raise AssertionError("a expirat așteptarea: " + ce)


def prinde(f):
    try:
        return f()
    except Exception as e:  # noqa: BLE001
        return e


# ---------- internetul fals ----------
LUME, CERERI, LEGATURI = {}, [], set()


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        g, _, cale = self.path[1:].partition("/")
        CERERI.append((g, "/" + cale, time.monotonic()))
        LEGATURI.add(self.client_address)
        r = LUME.get(g, (404, "", {}))
        r = r("/" + cale) if callable(r) else r
        cod, b, a = r if isinstance(r, tuple) else (200, r, {})
        b = b if isinstance(b, bytes) else b.encode() if isinstance(b, str) else json.dumps(b).encode()
        self.send_response(cod)
        for k, v in a.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
        if a.get("X-Taie"):
            self.close_connection = True

    def log_message(self, *a):
        pass


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
srv.daemon_threads, srv.handle_error = True, lambda *a: None      # clientul are voie să închidă la mijloc
threading.Thread(target=srv.serve_forever, daemon=True).start()
PROBA = f"http://127.0.0.1:{srv.server_address[1]}"
cate_cereri = lambda g: sum(x[0] == g for x in CERERI)
copil = None
try:
    # ---------- 1. rețeaua ----------
    ceas = [1000.0]
    LUME["a.ro"] = lambda c: {"cale": c}
    N = Net({"a.ro": .5, "b.ro": 0, "c.ro": 0, "mare.ro": 0}, ceas=lambda: ceas[0], proba=PROBA)
    ok(N.json("https://a.ro/x?y=1") == {"cale": "/x?y=1"}, "o adresă din listă se citește")
    ok([type(prinde(lambda u=u: N.ia(u))) for u in ("https://altceva.ro/x", "http://a.ro/x", "https://a.ro.rau.com/", "https://u:p@a.ro/", "file:///etc/passwd")] == [Eroare] * 5 and cate_cereri("altceva.ro") == 0,
       "orice adresă din afara listei, sau fără https, nu pleacă")
    N.gazde["a.ro"].pas_s = .3
    t = time.monotonic()
    for _ in range(3):
        N.ia("https://a.ro/r")
    ok(time.monotonic() - t >= .55, "între două cereri la aceeași gazdă stă pauza ei")
    N.gazde["a.ro"].pas_s = 0
    ok(len({x for x in LEGATURI}) == 1, "aceeași legătură ținută deschisă", LEGATURI)
    LUME["a.ro"] = lambda c: (200, "1", {"X-Taie": "da"})
    N.ia("https://a.ro/1")
    ok(N.json("https://a.ro/2") == 1 and N.gazde["a.ro"].coduri == {200: 6}, "serverul închide legătura între cereri: se reia pe una nouă, fără eroare", N.gazde["a.ro"].coduri)
    LUME["a.ro"] = lambda c: (302, "", {"Location": "https://b.ro/tinta"}) if c == "/muta" else (302, "", {"Location": "https://altceva.ro/"}) if c == "/afara" else (200, gzip.compress(b'{"z": 1}'), {"Content-Encoding": "gzip"})
    LUME["b.ro"] = lambda c: {"aici": c}
    ok(N.json("https://a.ro/muta") == {"aici": "/tinta"} and isinstance(prinde(lambda: N.ia("https://a.ro/afara")), Eroare) and N.json("https://a.ro/z") == {"z": 1}, "trimiterile merg numai spre gazde din listă; corpul comprimat se desface")
    LUME["b.ro"] = (429, "prea des", {"Retry-After": "90"})
    e, k = prinde(lambda: N.ia("https://b.ro/")), cate_cereri("b.ro")
    ok(isinstance(e, Pauza) and e.pana_la == 1090 and isinstance(prinde(lambda: N.ia("https://b.ro/")), Pauza) and cate_cereri("b.ro") == k, "429: gazda e lăsată în pace cât cere ea, fără nicio cerere între timp")
    LUME["b.ro"] = (429, "", {})
    ceas[0] = 1091
    a = prinde(lambda: N.ia("https://b.ro/")).pana_la - ceas[0]
    ceas[0] = 5000
    b = prinde(lambda: N.ia("https://b.ro/")).pana_la - ceas[0]
    LUME["b.ro"] = "bine"
    ceas[0] = 9000
    N.ia("https://b.ro/")
    ok((a, b) == (120, 240) and N.gazde["b.ro"].sir == 0, "fără termen cerut, pauza se dublează de fiecare dată; o citire bună o ia de la capăt", a, b)
    LUME["c.ro"] = (403, "nu", {})
    e, k = prinde(lambda: N.ia("https://c.ro/")), cate_cereri("c.ro")
    ok(isinstance(e, Refuz) and e.cod == 403 and isinstance(prinde(lambda: N.ia("https://c.ro/")), Refuz) and cate_cereri("c.ro") == k, "403: nu se mai întreabă")
    ceas[0] += 86401
    ok(isinstance(prinde(lambda: N.ia("https://c.ro/")), Refuz) and cate_cereri("c.ro") == k + 1, "decât o singură dată pe zi")
    LUME["b.ro"] = "nu e json"
    ok("nu e JSON" in str(prinde(lambda: N.json("https://b.ro/"))) and "HTTP 404" in str(prinde(lambda: N.ia("https://mare.ro/nimic"))), "un răspuns greșit e o eroare cu nume")
    from pariuai.oracol import net as NM
    vechi, NM.MAX_OCTETI, NM.MAX_DESFACUT = (NM.MAX_OCTETI, NM.MAX_DESFACUT), 1000, 4000
    LUME["mare.ro"] = "x" * 5000
    e1 = prinde(lambda: N.ia("https://mare.ro/"))
    LUME["mare.ro"] = (200, gzip.compress(b"0" * 100000), {"Content-Encoding": "gzip"})
    e2 = prinde(lambda: N.ia("https://mare.ro/"))
    NM.MAX_OCTETI, NM.MAX_DESFACUT = vechi
    ok(isinstance(e1, Eroare) and isinstance(e2, Eroare), "un răspuns uriaș, chiar și ascuns într-o arhivă mică, nu umple memoria")
    ok(NM.MAX_OCTETI <= 8 << 20 and NM.MAX_DESFACUT <= 16 << 20, "limitele de mărime rămân mici")
    pic = socket.create_server(("127.0.0.1", 0))             # o gazdă care picură chiar antetele, câte un octet: cererea se rupe la de trei ori timpul ei

    def picura():
        c, _ = pic.accept()
        try:
            c.recv(65536)
            for o in b"HTTP/1.1 200 OK\r\nX: " + b"a" * 400:
                c.sendall(bytes([o]))
                time.sleep(.05)
        except OSError:
            pass
        c.close()
    threading.Thread(target=picura, daemon=True).start()
    n2 = NM.Net({"picura.ro": 0.0}, proba=f"http://127.0.0.1:{pic.getsockname()[1]}")
    t = time.monotonic()
    n2.gazde["picura.ro"].leg = n2.legatura("picura.ro", .3)
    e = prinde(lambda: n2.ia("https://picura.ro/", timp=.3))
    pic.close()
    ok(isinstance(e, Eroare) and time.monotonic() - t < 4, "o gazdă care picură antetele nu ține firul", e, time.monotonic() - t)
    vechi = NM.time.monotonic                                # un server care picură: citirea se lasă după de trei ori timpul ei
    LUME["mare.ro"] = "x" * 900000
    salt = [0.0]
    NM.time = type("T", (), {"monotonic": staticmethod(lambda: (salt.__setitem__(0, salt[0] + 20), vechi() + salt[0])[1]), "time": time.time, "perf_counter": time.perf_counter})
    e1 = prinde(lambda: N.ia("https://mare.ro/"))
    NM.time = time
    N2 = Net({"a.ro": 0}, proba="http://127.0.0.1:1")
    e2 = prinde(lambda: N2.ia("https://a.ro/", timp=2))
    ok(isinstance(e1, FaraRaspuns) and "prea încet" in str(e1) and isinstance(e2, FaraRaspuns) and N2.gazde["a.ro"].coduri == {"fără răspuns": 1}, "o gazdă care nu răspunde, sau răspunde picurat, nu ține firul de rețea", e1, e2)
    f = N.fise()
    ok(f["c.ro"]["refuzata"] == 403 and f["b.ro"]["coduri"]["429"] == 3 and f["a.ro"]["ms_p50"] is not None, "fișa fiecărei gazde, pentru raport", f)
    N.gazde["a.ro"].pas_s = 30
    N.ia("https://a.ro/z")
    threading.Timer(.2, N.oprire.set).start()
    t = time.monotonic()
    ok(isinstance(prinde(lambda: N.ia("https://a.ro/z")), Oprit) and time.monotonic() - t < 5, "la închidere, cine așteaptă la rând pleacă imediat")

    # ---------- 2. baza: două ore, fără dubluri, fără rescriere ----------
    b, t0 = B.Baza(T / "b"), 1798300000.0
    x = ev("anunț", "FET intră pe Binance", ["FET", "FET"], sens=3, tarie=9, t_produs=t0 - 5, cheie="1", pe_scurt="un anunț")
    ok(x["sens"] == 1 and x["tarie"] == 5 and x["piete"] == ["FET"], "un eveniment își ține cifrele între margini", x)
    o = b.scrie([("binance", t0, [x, x], [("s1", "BTC", t0 - 1, 5.0)], {"s1": 60})])
    o2 = b.scrie([("binance", t0 + 60, [dict(x, titlu="altfel spus")], [], {}), ("alta", t0 + 60, [x], [], {})])
    L = R.dupa(0, dosar=T / "b")
    ok(o["scrise"] == {"binance": [1, 1]} and o2["scrise"] == {"binance": [0, 0], "alta": [1, 0]} and [(e["sursa"], e["t_produs"], e["t_aflat"], e["titlu"]) for e in L] ==
       [("binance", t0 - 5, t0, "FET intră pe Binance"), ("alta", t0 - 5, t0 + 60, "FET intră pe Binance")], "același lucru nu intră de două ori din aceeași sursă și nu se rescrie; cele două ore stau separat", L)
    ok([e["id"] for e in R.dupa(L[0]["id"], dosar=T / "b")] == [L[1]["id"]] == [R.ultimul_id(T / "b")] and R.dupa(0, 1, T / "b") == L[:1] and R.evenimente(t0, t0 + 60, T / "b") == L[:1], "`dupa` dă numai ce e nou, în ordine")
    C = [("minut", 60, t0 + 1 + 60 * k, 100.0 + k % 7) for k in range(30)] + [("rar", 300, t0 + 2 + 60 * k, float(k)) for k in range(30)] + [("schimbare", 0, t0 + 3 + 60 * k, float(k // 20)) for k in range(90)]
    for s, pas, t, v in C:
        b.scrie([("x", t, [], [(s, "BTC", None, v)], {s: pas})])
    for zi, t, v in ((1, t0, 5), (1, t0 + 600, 5), (2, t0 + 700, 5), (2, t0 + 800, 6), (2, t0 + 90000, 6)):
        b.scrie([("x", t, [], [("cu_data", "BTC", 86400 * zi, v)], {"cu_data": 1})])
    S = lambda s: [(round(t - t0), v) for t, _, v in R.serie(s, "BTC", 0, dosar=T / "b")]
    ok(len(S("minut")) == 30 and S("rar") == [(2, 0), (302, 5), (602, 10), (902, 15), (1202, 20), (1502, 25)], "fiecare serie la pasul ei", S("rar"))
    ok(S("schimbare") == [(3, 0), (1203, 1), (2403, 2), (3603, 3), (4803, 4)], "o valoare neschimbată nu se mai scrie", S("schimbare"))
    ok(S("cu_data") == [(0, 5), (700, 5), (800, 6)], "cifrele cu dată: una pe zi, plus corectura", S("cu_data"))
    ok([R.la("schimbare", "BTC", t0 + z, dosar=T / "b") for z in (2, 3, 1202.9, 1203, 1e6)] == [None, 0, 0, 1, 4] and R.la("schimbare", "BTC", t0 + 1e6, T / "b", cel_mult_s=3600) is None
       and R.la("cu_data", "BTC", t0 + 750, T / "b", cu_ora=True) == (5, t0 + 700, 172800), "`la`: numai ce se aflase până atunci", [R.la("schimbare", "BTC", t0 + z, dosar=T / "b") for z in (2, 3, 1202.9, 1203, 1e6)])
    ok(sqlite3.connect(T / "b" / "oracol.db").execute("SELECT serie, piata, t_aflat, t_produs, valoare FROM serii WHERE serie='s1'").fetchall() == [("s1", "BTC", int(t0), int(t0) - 1, 5.0)], "tabela `serii` din contract se citește direct")
    ok(isinstance(prinde(lambda: b.scrie([("x", t0, [dict(x, cheie="n")], [("noua", "BTC", None, 1.0)], {}), ("y", t0, [{"fel": "x"}], [], {})])), KeyError) and len(R.dupa(0, dosar=T / "b")) == 2 and R.la("noua", "BTC", t0 + 1, T / "b") is None,
       "o scriere stricată la mijloc nu lasă nimic pe jumătate")
    b.scrie([("x", t0, [], [("noua", "BTC", None, 1.0), ("noua", "ETH", None, float("nan")), ("noua", "SOL", None, None)], {})])
    ok(R.la("noua", "BTC", t0 + 1, T / "b") == 1 and R.la("noua", "ETH", t0 + 1, T / "b") is None, "și baza merge mai departe; ce nu e cifră nu intră")

    # ---------- 3. comprimarea și rărirea ----------
    b2, z0 = B.Baza(T / "c"), 20800 * 86400
    b2.c.execute("BEGIN")
    for zi in (0, 1, 2, 30, 31):
        for k in range(0, 86400, 600 if zi > 2 else 60):
            t, i = z0 + zi * 86400 + k, k // 60
            for s, pas in (("m", 60), ("c", 300)):
                key = b2.k.setdefault((s, "BTC"), [None, pas])
                if key[0] is None:
                    key[0] = b2.c.execute("INSERT INTO nume (serie, piata, pas) VALUES (?,?,?)", (s, "BTC", pas)).lastrowid
                if s == "m" or k % 300 == 0:
                    b2.c.execute("INSERT INTO cifre VALUES (?,?,?,?)", (key[0], t, t - 2, round(100 + math.sin(i / 50) * 3 + zi, 3)))
    b2.c.execute("COMMIT")
    tot = {s: R.serie(s, "BTC", 0, dosar=T / "c") for s in ("m", "c")}
    marime = b2.c.execute("SELECT COUNT(*) FROM cifre").fetchone()[0]
    acum = z0 + 3 * 86400 + 5000
    while b2.intretine(acum):
        pass
    ok(b2.c.execute("SELECT COUNT(*), MIN(t_aflat) FROM cifre").fetchone()[1] == z0 + 86400 and {s: R.serie(s, "BTC", 0, dosar=T / "c") for s in tot} == tot, "o zi mai veche de două zile se comprimă, iar citirea dă exact aceleași cifre")
    (np, oct_), = b2.c.execute("SELECT SUM(n), SUM(LENGTH(date)) FROM pachete").fetchall()
    ok(np == 1440 + 288 and oct_ / np < 6, f"comprimat: {oct_ / np:.1f} octeți pe cifră")
    ok(R.serie("m", "BTC", z0 + 86000, z0 + 86700, T / "c") == [r for r in tot["m"] if z0 + 86000 <= r[0] < z0 + 86700] and R.la("m", "BTC", z0 + 90, T / "c") == tot["m"][1][2] and R.la("m", "BTC", z0 - 1, T / "c") is None, "un interval peste miezul nopții și „ultima aflată” merg și în zilele comprimate")
    acum = z0 + 20 * 86400
    while b2.intretine(acum):
        pass
    m = [r for r in R.serie("m", "BTC", 0, dosar=T / "c") if r[0] < z0 + 3 * 86400]
    ok(len(m) == 3 * 288 and set(m) <= set(tot["m"]) and [r for r in R.serie("c", "BTC", 0, dosar=T / "c")] == tot["c"], "după 14 zile, ce era la minut rămâne la 5 minute; ce era la 5 minute rămâne întreg", len(m))
    acum = z0 + 200 * 86400
    while b2.intretine(acum):
        pass
    ok([len([r for r in R.serie(s, "BTC", 0, dosar=T / "c") if r[0] < z0 + 3 * 86400]) for s in ("m", "c")] == [3, 3] and b2.c.execute("SELECT COUNT(*) FROM cifre").fetchone()[0] == 0, "după 180 de zile rămâne o cifră pe zi")
    b2.inchide()

    # ---------- 4. citirea fără bază, cu bază stricată ----------
    ok((R.dupa(0, dosar=T / "nu"), R.serie("a", "b", 0, dosar=T / "nu"), R.la("a", "b", dosar=T / "nu"), R.rezumat(dosar=T / "nu"), R.ultimul_id(T / "nu")) == ([], [], None, "", 0) and not (T / "nu").exists(), "fără bază: nimic aflat, nicio eroare, nimic creat")
    (T / "rau").mkdir()
    (T / "rau" / "oracol.db").write_bytes(b"nu sunt o baza de date" * 100)
    ok(R.dupa(0, dosar=T / "rau") == [] and R.rezumat(dosar=T / "rau") == "", "o bază stricată: la fel")
    ok(R._cale(None) == T / "date_nefolosite" / "oracol" / "oracol.db", "implicit: date/oracol al aplicației")

    # ---------- 5. rezumatul pentru Claude ----------
    r, t = B.Baza(T / "r"), 1798300000.0
    for k in range(60):
        r.scrie([("stiri", t - 6000 + 60 * k, [ev("știre", f"BTC: „Titlul numărul {k} despre o întâmplare oarecare din lume”", ["BTC"], .1, 1.5, t - 7000, k)], [], {})])
    r.scrie([("binance", t - 3000, [ev("anunț", "Binance scoate FET", ["FET"], -1, 4, t - 3010, "a"), ev("calendar", "Azi la 15:30: inflația din SUA", [], None, 4, None, "b"), ev("sentiment", "slab", [], None, 1, None, "c")], [], {}),
             ("k", t - 90000, [], [("frica_lacomie", "TOATE", t - 90000, 10.0)], {"frica_lacomie": 1}), ("k", t - 21600, [], [("kraken_pret", "BTC", None, 48000.0), ("kraken_pret", "FET", None, .8)], {"kraken_pret": 60})])
    r.scrie([("k", t - 60, [], [("kraken_pret", "BTC", None, 48960.0), ("kraken_pozitii", "BTC", None, 1.1e8), ("kraken_finantare", "BTC", None, 1.25e-5), ("frica_lacomie", "TOATE", t - 60, 13.0)], {"kraken_pret": 60, "frica_lacomie": 1})])
    z = R.rezumat(6, None, 3000, T / "r", t)
    L = z.split("\n")
    ok(L[0] == "Oracolul, ultimele 6 ore: 63 de întâmplări din două surse." and "Binance scoate FET (anunț, tărie 4 din 5, spre SHORT)" in L[1] + L[2] and "toată piața: Azi la 15:30" in L[1] + L[2] and sum("Titlul" in x for x in L) == 3, "rezumatul: cele mai tari întâi, cel mult trei de același fel", z)
    ok("- BTC: preț 48.960 (+2,0%); poziții deschise pe Kraken 110 de milioane USD" in z and "finanțare +0,0013% pe oră" in z and "- Teamă și lăcomie: 13 din 100 (ieri 10)" in z, "și ce s-a schimbat în cifre", z)
    z = R.rezumat(6, ["FET"], 3000, T / "r", t)
    ok("Titlul" not in z and "FET: Binance scoate FET" in z and "inflația" in z and "slab" not in z and "- FET: preț 0,8" in z and "BTC:" not in z, "numai despre piețele cerute, plus ce privește toată piața", z)
    ok(all(len(R.rezumat(6, None, m, T / "r", t)) <= m for m in (200, 500, 1000)) and R.rezumat(6, None, 3000, T / "r", t + 1e7) == "", "încape în cât i se dă; dacă nu se știe nimic nou, e gol")
    r.scrie([("upbit", t - 30, [ev("anunț", "Upbit listează KAITO", ["KAITO"], 1, 2, t - 40000, "k")], [], {})])
    ok("- 17:46 (petrecut 06:40) KAITO: Upbit listează KAITO (anunț, tărie 2 din 5, spre LONG)" in R.rezumat(6, ["KAITO"], 3000, T / "r", t), "ce am aflat târziu își spune ora adevărată", R.rezumat(6, ["KAITO"], 3000, T / "r", t))
    r.scrie([("bithumb", t - 20, [ev("anunț", "Upbit listează KAITO", ["KAITO"], 1, 2, t - 100, "alta sursa")], [], {})])
    ok(R.rezumat(6, ["KAITO"], 3000, T / "r", t).count("Upbit listează KAITO") == 1 and U.inclinare(.01).endswith("costă la fel") and U.inclinare(-4) == "apărarea la scădere costă cu 4,0 puncte mai mult", "același lucru aflat din două locuri se spune o dată", R.rezumat(6, ["KAITO"], 3000, T / "r", t))
    r.inchide()

    # ---------- 6. gazda cititorilor ----------
    class Bun(Citit):
        id, nume, fel, ritm_s, usor = "bun", "Cel bun", "piață", 60, True
        gazde, serii = {"bun.ro": 0}, {"v": 60}

        def citeste(self, net, acum):
            d = net.json("https://bun.ro/")
            self.tine["de_cate_ori"] = self.tine.get("de_cate_ori", 0) + 1
            self.text = f"a {self.tine['de_cate_ori']}-a oară"
            return [ev("volum", "FET: volum mare", ["FET"], 1, 3, acum - 2, int(acum), pe_scurt="un volum de 5 ori mai mare")], [("v", "FET", acum - 2, d["v"])]

    class Rau(Citit):
        id, nume, ritm_s = "rau", "Cel rău", 60

        def citeste(self, net, acum):
            raise RuntimeError("m-am stricat")

    class Greu(Citit):
        id, nume, ritm_s, gazde = "greu", "Cel greu", 60, {"greu.ro": 0}

        def citeste(self, net, acum):
            net.ia("https://greu.ro/")
            return [ev("anunț", "FET: un anunț", ["FET"], .5, 4, acum - 1, int(acum)), ev("anunț", "FET: alt anunț", ["FET"], None, 2, acum - 1, -int(acum))], []

    LUME["bun.ro"], LUME["greu.ro"], ceas = {"v": 7}, "da", [1798074000.0 + 3 * 18000 + 5000]
    P = Proces(T / "date" / "oracol", T / "date", [Greu(), Rau(), Bun()], [("strambat", "SyntaxError: ceva")], ceas=lambda: ceas[0], proba=PROBA)
    ok([r.c.id for r in P.randuri] == ["bun", "greu", "rau"] and all(x.c.date == T / "date" for x in P.randuri), "cititorii ușori pornesc primii")
    bun, greu, rau = P.randuri
    ok([P.o_citire(x) for x in P.randuri] == [True, True, False] and P.scrie_lotul()["scrise"] == {"bun": [1, 1], "greu": [2, 0]}, "un cititor stricat nu îi oprește pe ceilalți")
    d = P.scrie_stare()
    s = {x["id"]: x for x in d["surse"]}
    ok(set(d) >= {"versiune", "scris_la", "stare", "surse", "ultimele", "azi", "piete_fierbinti"} and d["stare"] == "merge" and d["azi"] == {"evenimente": 3, "cifre": 1, "surse_vii": 2, "surse_total": 4}
       and set(s["bun"]) >= {"id", "nume", "fel", "stare", "ultima_la", "azi", "intarziere_s", "text"} and (s["bun"]["stare"], s["bun"]["azi"], s["bun"]["intarziere_s"], s["bun"]["text"]) == ("vie", 1, 2.0, "a 1-a oară")
       and set(d["ultimele"][0]) == {"id", "t", "t_produs", "sursa", "fel", "piete", "sens", "tarie", "titlu"} and d["ultimele"][0]["t"] == ceas[0], "starea are exact forma din contract", d)
    ok(s["rau"]["eroare"] == "RuntimeError: m-am stricat" and s["strambat"]["stare"] == "oprita", "cel căzut și cel care nu se poate încărca se văd, cu motivul", s["rau"], s["strambat"])
    ok(d["piete_fierbinti"] == [{"piata": "FET", "nr": 3, "sens": .72, "text": "două anunțuri de bursă și un volum de 5 ori mai mare"}], "piața fierbinte, cu o propoziție", d["piete_fierbinti"])
    ok(json.loads((T / "date/oracol/stare.json").read_text(encoding="utf-8")) == json.loads(json.dumps(d)) and not list((T / "date/oracol").glob("*.tmp")), "fișierul e întreg")
    urm = []
    for _ in range(9):
        ceas[0] = rau.urm
        P.o_citire(rau)
        urm.append(round(rau.urm - ceas[0]))
    P.scrie_lotul()
    s = {x["id"]: x for x in P.scrie_stare()["surse"]}
    ok(urm == [60, 60, 60, 120, 240, 480, 960, 1920, 3600] and s["rau"]["stare"] == "cazuta" and s["rau"]["erori_azi"] == 10, "după cinci căderi la rând se întreabă tot mai rar, cel mult la o oră", urm)
    LUME["greu.ro"] = (429, "", {"Retry-After": "600"})
    ok(not P.o_citire(greu) and greu.urm == ceas[0] + 601 and {x["id"]: x for x in P.scrie_stare()["surse"]}["greu"]["stare"] == "tace", "gazda a cerut pauză: sursa tace până atunci și nu se socotește căzută")
    ceas[0] += 700
    LUME["greu.ro"] = (403, "", {})
    ok(not P.o_citire(greu) and {x["id"]: x for x in P.scrie_stare()["surse"]}["greu"]["stare"] == "refuzata", "403 se vede pe ecran ca refuz")
    ceas[0] = 1798074000.0 + 5 * 18000 - 100
    P.o_citire(bun)
    ok(U.fereastra_pv(ceas[0]) and bun.urm == ceas[0] + 120, "în fereastra P+V, cititorii ușori merg la jumătate de ritm")
    P.inchide()
    ceas[0] += 2000
    P = Proces(T / "date" / "oracol", T / "date", [Bun()], ceas=lambda: ceas[0], proba=PROBA)
    P.o_citire(P.randuri[0])
    P.scrie_lotul()
    ok(P.randuri[0].c.text == "a 3-a oară" and P.azi["bun"][0] == 2, "după o repornire cititorul își amintește ce ținea minte, iar socoteala zilei continuă", P.randuri[0].c.text, P.azi)
    ceas[0] += 86400
    P.o_citire(P.randuri[0])
    P.scrie_lotul()
    ok(P.azi == {"bun": [1, 0, 1, 1]}, "la miezul nopții (ora României) numărătoarea o ia de la capăt", P.azi)
    # un singur fir de rețea, întâi cine are termenul mai apropiat; scrierea în loturi
    LUME["greu.ro"] = "da"
    P.inchide()
    P = Proces(T / "fire", T / "date", [Bun(), Greu()], ceas=lambda: 1798074000.0 + 7 * 18000 + 100, proba=PROBA)
    k = cate_cereri("greu.ro")
    fire0 = threading.active_count()
    P.porneste()
    pana(lambda: (P.scrie_lotul() or True) and P.azi.get("bun"), 10, "prima citire")
    ok(cate_cereri("greu.ro") == k and "greu" not in P.azi, "în fereastra P+V merg numai cititorii ușori")
    ok(list(P.fire) == ["retea"] and len([f for f in threading.enumerate() if f.name.startswith("oracol-")]) == 1, "un singur fir de rețea pentru toți cititorii", threading.enumerate())
    P.inchide()
    ok(not any(f.is_alive() for f in P.fire.values()), "la închidere firul se oprește")

    class Lung(Citit):
        id, nume, ritm_s, gazde, serii = "lung", "Cel lung", 300, {"greu.ro": 0}, {"w": 60}
        felii = 0

        def citeste(self, net, acum):
            self.felii += 1
            self.continua = 5 if self.felii % 3 else None
            return [], [("w", f"M{self.felii}", None, 1.0)]
    ceas[0] = 1798074000.0 + 9 * 18000 + 5000
    lu, bu = Lung(), Bun()
    bu.ritm_s = 15
    P = Proces(T / "ordine", T / "date", [lu, bu, Rau()], ceas=lambda: ceas[0], proba=PROBA)
    sir, scrieri, scrie = [], [], P.scrie_lotul
    P.scrie_lotul = lambda: scrieri.append(ceas[0]) or scrie()
    for _ in range(40):
        x, somn = P.urmatorul(ceas[0])
        if x is None:
            ceas[0] = round(ceas[0] + somn, 2)
        else:
            sir.append((x.c.id, round(ceas[0] - 1798074000.0 - 9 * 18000 - 5000)))
            P.o_citire(x)
    ok(sir[:7] == [("bun", 0), ("rau", 0), ("lung", 0), ("lung", 5), ("lung", 10), ("bun", 15), ("bun", 30)] and all(0 < somn <= 5.01 for somn in [P.urmatorul(ceas[0])[1]] if somn), "întâi cel cu termenul mai apropiat; o tură lungă merge în felii printre ceilalți", sir)
    scrie()
    ok(P.azi["lung"] == [1, 0, 0, 3], "trei felii = o citire", P.azi)
    P.t_scris, P.t_stare, bu.citeste = ceas[0], ceas[0], lambda net, acum: ([], [("v", "FET", None, acum)])
    P.grabit.clear()
    P.pas()
    P.o_citire(P.randuri[0])
    k = len(scrieri)
    P.pas()
    a = len(scrieri) - k
    ceas[0] += 10
    P.pas()
    b = len(scrieri) - k
    P.randuri[0].c.citeste = lambda net, acum: ([ev("anunț", "FET: unul nou", ["FET"], 1, 4, acum, "nou")], [])
    P.o_citire(P.randuri[0])
    P.pas()
    ok((a, b, len(scrieri) - k) == (0, 1, 2) and R.dupa(0, 10, T / "ordine")[-1]["titlu"] == "FET: unul nou", "cifrele se scriu în loturi, la zece secunde; un eveniment, imediat", a, b, len(scrieri) - k)
    ceas[0] -= 50000
    P.urmatorul(ceas[0])
    ok(max(x.urm - ceas[0] for x in P.randuri) <= 300, "dacă ceasul calculatorului e dat înapoi, cititorii nu așteaptă ore întregi")
    P.inchide()

    # nimic nu omoară singurul fir de rețea
    class Stramb(Citit):
        id, nume, ritm_s = "stramb", "Cel strâmb", 60

        def citeste(self, net, acum):
            self.text = 12
            return [], []
    P = Proces(T / "stramb", T / "date", [Stramb(), Bun()], ceas=lambda: 1798074000.0 + 11 * 18000 + 5000, proba=PROBA)
    P.porneste()
    pana(lambda: P.scrie_lotul().get("scrise", {}).get("bun") and P.randuri[1].eroare, 10, "firul merge mai departe")
    ok(P.fire["retea"].is_alive() and "TypeError" in P.randuri[1].eroare, "un cititor greșit scris nu omoară firul de rețea", P.randuri[1].eroare)
    P.inchide()

    # internetul căzut: pauzele nu se lungesc; o singură gazdă căzută: da
    class Net0(Citit):
        ritm_s, gazde = 60, {"a.ro": 0}

        def __init__(self, id_):
            super().__init__()
            self.id = self.nume = id_
            self.cade = True

        def citeste(self, net, acum):
            if self.cade:
                raise FaraRaspuns("a.ro: timeout")
            return [], []
    c1, c2 = Net0("unu"), Net0("doi")
    P = Proces(T / "cazut", T / "date", [c1, c2], ceas=lambda: ceas[0], proba=PROBA)
    x1, x2 = P.randuri
    for _ in range(30):
        ceas[0] = max(ceas[0], x1.urm, x2.urm)
        P.o_citire(x1), P.o_citire(x2)
    ok(max(x1.urm, x2.urm) - ceas[0] == 60 and x1.eroare == "fără internet" and x1.rau == 4, "fără internet: se încearcă din minut în minut, ca totul să pornească repede când revine", x1.rau, x1.eroare)
    x1.c.cade = False
    for _ in range(9):
        ceas[0] = x1.urm
        P.o_citire(x1), P.o_citire(x2)
    ok(x1.rau == 0 and x2.rau > 5 and x2.urm - ceas[0] > 600, "dacă numai o gazdă tace, ea e întrebată tot mai rar", x2.rau, x2.urm - ceas[0])
    P.inchide()
    mare = ev("știre", "x" * 280, [f"PIATA{i}" for i in range(12)], 1, 1, 1, "z")
    P = Proces(T / "mare", T / "date", [Bun()], ceas=lambda: ceas[0], proba=PROBA)
    P.baza.scrie([("s", ceas[0], [dict(mare, cheie=str(i), titlu="ș" * 1600) for i in range(200)], [], {})])
    P.scrie_stare()
    ok((T / "mare/stare.json").stat().st_size <= 150_000, "starea rămâne sub 150 KB orice ar veni")
    P.inchide()

    # un cititor care are nevoie de altul, și unul care citește la o clipă anume
    class Dupa(Citit):
        id, nume, ritm_s, faza = "dupa", "După altul", 300, 45

        def citeste(self, net, acum):
            if not self.comun.get("contracte"):
                raise Asteapta(10)
            return [], []
    ceas[0] = 1798300000.0 + 7
    P = Proces(T / "faza", T / "date", [Dupa()], ceas=lambda: ceas[0], proba=PROBA)
    x = P.randuri[0]
    ok(not P.o_citire(x) and x.urm == ceas[0] + 10 and x.rau == 0 and not P.scrie_lotul(), "cine așteaptă alt cititor nu e socotit căzut și e întrebat din nou repede")
    x.c.comun["contracte"] = {"BTC"}
    ok(P.o_citire(x) and x.urm % 300 == 45 and 0 < x.urm - ceas[0] <= 300, "un cititor cu fază merge mereu la aceeași clipă din ritmul lui", x.urm)
    P.inchide()

    # un cititor simplu, cu numele puse direct în modul
    class M:
        id, nume, ritm_s, gazde = "simplu", "Simplu", 300, ("bun.ro",)

        @staticmethod
        def citeste(net, acum):
            return [], [("w", "BTC", None, 1.0)]
    c = DinModul(M)
    ok((c.id, c.ritm_s, c.citeste(None, 0)) == ("simplu", 300, ([], [("w", "BTC", None, 1.0)])) and not incarca()[1], "forma simplă din contract merge și ea; toți cititorii livrați se încarcă")

    # ---------- 7. paznicul din motor ----------
    r = T / "aplicatie"
    r.mkdir()
    ok([(r / "ORACOL").write_text(x, encoding=e) and O.activ(r) for x, e in (("1", "utf-8"), ("0", "utf-8"), ("0 oprit până luni", "utf-8-sig"), ("da\n0", "utf-8"))] == [True, False, False, True] and not O.activ(T / "nu"), "steagul ORACOL: prezent = pornit, „0” = oprit")

    class Fals:
        def __init__(self): self.returncode, self.stdin = None, open(os.devnull, "wb")
        def poll(self): return self.returncode
        def wait(self, s=None): self.returncode = 0 if self.returncode is None else self.returncode; return self.returncode
        def kill(self): self.returncode = -9
    pornite, vorbe, opr, timp = [], [], threading.Event(), [0.0]
    (r / "ORACOL").write_text("1")
    f = threading.Thread(target=O.supravegheaza, args=(r, T / "x", opr, vorbe.append, lambda *a: pornite.append(Fals()) or pornite[-1], (5, 15), .01, lambda: timp[0]), daemon=True)
    f.start()
    pana(lambda: len(pornite) == 1, 10, "pornirea")
    pornite[0].returncode = 1
    pana(lambda: vorbe, 10, "vestea căderii")
    timp[0] = 6
    pana(lambda: len(pornite) == 2, 10, "repornirea")
    (r / "ORACOL").write_text("0")
    pana(lambda: pornite[1].returncode == 0, 10, "oprirea din steag")
    (r / "ORACOL").write_text("1")
    pana(lambda: len(pornite) == 3, 10, "pornirea din nou")
    opr.set()
    f.join(10)
    ok(not f.is_alive() and pornite[2].returncode == 0 and vorbe == ["oracolul: procesul s-a oprit (cod 1); repornesc peste 5 s", "oracolul: oprit din steagul ORACOL"], "paznicul: repornește după o cădere, oprește din steag, închide odată cu aplicația", vorbe)

    # ---------- 8. procesul adevărat, pe internetul fals ----------
    os.environ["ORACOL_PROBA_URL"] = PROBA
    LUME["api.alternative.me"] = {"data": [{"value": "13", "timestamp": str(int(time.time()) // 86400 * 86400)}, {"value": "10", "timestamp": "1797984000"}]}
    LUME["api.kraken.com"] = (403, "", {})
    dd = T / "viu"
    (dd / "oracol").mkdir(parents=True)
    copil = O.porneste_copil(RAD, dd / "oracol")
    d = pana(lambda: (x := json.loads((dd / "oracol/stare.json").read_text(encoding="utf-8"))) and any(s["id"] == "frica_lacomie" and s["stare"] == "vie" for s in x["surse"]) and any(s["stare"] == "refuzata" for s in x["surse"]) and x
             if not U.fereastra_pv(time.time()) else json.loads((dd / "oracol/stare.json").read_text(encoding="utf-8")), 40, "starea scrisă de proces")
    ok(copil.poll() is None and not copil.stdin.closed and d["proces"]["pornit_la"] > 1.7e9, "starea e scrisă cu conducta încă deschisă: pornirea nu așteaptă după ea")      # pe Windows, contul curajos se bloca aici (25.12)
    copil.stdin.write(b"ceva trimis de parinte\n")
    copil.stdin.flush()
    la = d["scris_la"]
    pana(lambda: json.loads((dd / "oracol/stare.json").read_text(encoding="utf-8"))["scris_la"] > la, 40, "starea se scrie mai departe")
    ok(copil.poll() is None, "ce vine prin conductă nu îl oprește și nu îl blochează")
    ok(len(d["surse"]) >= 24 and d["proces"]["memorie_mb"] < 200 and (U.fereastra_pv(time.time()) or R.la("frica_lacomie", "TOATE", dosar=dd / "oracol") == 13), f"procesul separat citește, scrie și se vede ({d['proces']['memorie_mb']} MB)", d["proces"])
    al_doilea = O.porneste_copil(RAD, dd / "oracol", O.comanda(dd / "oracol") + ["--durata", "1"])
    t = time.monotonic()
    cod = O.opreste_copil(copil, 20)
    ok(cod == 0 and time.monotonic() - t < 19, "aplicația se închide: procesul se oprește singur, ordonat", cod)
    copil = al_doilea
    ok(al_doilea.wait(45) == 0 and "oprit, cod 0" in (dd / "oracol/proces.log").read_text(encoding="utf-8"), "un al doilea proces așteaptă să se elibereze dosarul, apoi lucrează singur")
    print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
finally:
    if copil is not None and copil.poll() is None:
        copil.kill()
        copil.wait(10)
    srv.shutdown()
    shutil.rmtree(T, ignore_errors=True)
