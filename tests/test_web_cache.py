import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""web_cache (12.12.2026): a doua cerere a unei pagini grele vine instant din memorie, firul de fundal o
recalculează după termen, o comandă POST face starea să se recalculeze imediat, /api/repornire nu se păstrează,
iar altă gazdă (TestClient din teste) vede mereu calculul direct."""
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import uvicorn  # noqa: E402
from fastapi import FastAPI  # noqa: E402

from pariuai import web_cache  # noqa: E402

n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


web_cache.TTL_MIN = 1.0
web_cache.PAUZA_START = 0.0
web_cache.CALDE_LA_PORNIRE = ()
STARE = {"v": 0, "calcule": 0, "rep": 0}
app = FastAPI()
C = web_cache.instaleaza(app)


@app.get("/api/greu")
def greu():
    STARE["calcule"] += 1
    time.sleep(0.6)
    return {"v": STARE["v"], "calcule": STARE["calcule"]}


GREU2 = {"calcule": 0}


@app.get("/api/greu2")
def greu2():
    GREU2["calcule"] += 1
    time.sleep(0.8)
    return {"calcule": GREU2["calcule"]}


@app.get("/api/stare")
def stare():
    return {"v": STARE["v"]}


@app.get("/api/repornire")
def repornire():
    STARE["rep"] += 1
    return {"rep": STARE["rep"]}


@app.post("/api/setari")
def setari():
    STARE["v"] += 1
    return {"ok": True}


s = socket.socket()
s.bind(("127.0.0.1", 0))
port = s.getsockname()[1]
s.close()
srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
th = threading.Thread(target=srv.run, daemon=True)
th.start()
for _ in range(100):
    if srv.started:
        break
    time.sleep(0.05)


def get(p, cu_antet=False):
    t0 = time.monotonic()
    r = urllib.request.urlopen(f"http://127.0.0.1:{port}{p}", timeout=30)
    import json
    return json.loads(r.read()), time.monotonic() - t0, r.headers.get("X-Cache-Varsta")


try:
    a, t1, h1 = get("/api/greu")
    ok(t1 >= 0.5 and h1 is None, f"prima cerere calculată ({t1:.2f} s)")
    b, t2, h2 = get("/api/greu")
    ok(t2 < 1.0 and h2 is not None and b == a, f"a doua cerere din memorie, instant ({t2:.3f} s)")
    for _ in range(60):                         # termen max(1 s, 4 × durata) → recalculare în fundal (răbdare pe o stație încărcată)
        time.sleep(0.5)
        c, t3, _ = get("/api/greu")
        if c["calcule"] >= 2:
            break
    ok(t3 < 1.0 and c["calcule"] >= 2, f"recalculată în fundal, servită instant ({c}, {t3:.3f} s)")

    get("/api/stare")
    s1, _, h = get("/api/stare")
    ok(h is not None and s1["v"] == 0, "starea din memorie")
    urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/setari", data=b"{}", method="POST"), timeout=10).read()
    s2, _, h = get("/api/stare")
    ok(s2["v"] == 1 and h is None, "după comandă (POST), starea se recalculează imediat")

    r1, _, _ = get("/api/repornire")
    r2, _, h = get("/api/repornire")
    ok(r2["rep"] == r1["rep"] + 1 and h is None, "/api/repornire nu se păstrează")

    # 13.12: cereri simultane ale aceleiași adrese noi → un singur calcul
    rez3 = []
    fire = [threading.Thread(target=lambda: rez3.append(get("/api/greu2")[0])) for _ in range(3)]
    for f in fire:
        f.start()
    for f in fire:
        f.join(20)
    ok(len(rez3) == 3 and GREU2["calcule"] == 1, f"trei cereri simultane, un singur calcul ({GREU2['calcule']})")

    import json as _j

    def get_gazda(p, gazda):
        r = urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{p}", headers={"Host": gazda}), timeout=30)
        return _j.loads(r.read()), r.headers.get("X-Cache-Varsta")
    C._stop = True                      # firul de fundal oprit: numărătoarea de calcule nu mai e atinsă din altă parte
    time.sleep(1.5)
    x1, h1 = get_gazda("/api/greu", "testserver")
    x2, h = get_gazda("/api/greu", "testserver")
    ok(h1 is None and h is None and x2["calcule"] > x1["calcule"], "altă gazdă decât 127.0.0.1 (ca TestClient) vede calculul direct")
finally:
    C._stop = True
    srv.should_exit = True
    th.join(5)
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
