"""Regresii la integrarea monitorului (15.12.2026), fiecare pentru un defect găsit sau o cerință verificată:

1. memoria web nu păstrează un corp gol (pe stație, /api/m25 a fost servit cu 0 octeți din memorie);
2. fișierele de stare JSON se servesc citite întregi (nu FileResponse), iar unul gol dă 503, nu 200 gol;
3. contribuțiile medianei: sumă exactă și cu trăsături lipsă (NaN) și cu liderul permutat; lot restaurat → indisponibile;
4. aceeași intrare deterministă, cu și fără monitorul citit la fiecare secundă: decizii, etichete și checkpoint identice;
5. pagina: stările traduse (fără „fara date”), rândul Observatorului M26 în „Ce învață”, delimitarea din Portofoliu,
   „Contribuții indisponibile”, legătura către Generații M26 pe pagina corectă.
"""
import hashlib
import json
import math
import os
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace as NS

os.environ.setdefault("PARIUAI_DATA", tempfile.mkdtemp(prefix="pariuai_monint_"))
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from pariuai import model_m26 as mm, monitor  # noqa: E402
from pariuai.observator_m26 import Observator  # noqa: E402

OK = []


def check(n, c, i=""):
    OK.append(bool(c))
    print(("OK  " if c else "EȘEC") + " " + n + " " + str(i)[:300])


# 1–2. memoria web și fișierele JSON, pe un server real (memoria e activă numai pe 127.0.0.1 cu port)
import uvicorn  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.responses import Response  # noqa: E402

from pariuai import web_cache  # noqa: E402

web_cache.CALDE_LA_PORNIRE = ()
web_cache.PAUZA_START = 0.0
app = FastAPI()
C = web_cache.instaleaza(app)
STARE = {"gol": True}


@app.get("/api/fisier")
def fisier():
    return Response(content=b"" if STARE["gol"] else b'{"a":1}', media_type="application/json")


with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
threading.Thread(target=srv.run, daemon=True).start()
for _ in range(100):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=.2).close()
        break
    except OSError:
        time.sleep(.1)
u = f"http://127.0.0.1:{port}/api/fisier"
b1 = urllib.request.urlopen(u).read()
STARE["gol"] = False
b2 = urllib.request.urlopen(u).read()
check("memoria web nu păstrează un corp gol: cererea următoare vede conținutul", b1 == b"" and b2 == b'{"a":1}' and "/api/fisier" in C.d, (b1, b2))
srv.should_exit = True

from pariuai.web import create_app  # noqa: E402
from pariuai import config  # noqa: E402

(config.DATA_DIR / "m25").mkdir(parents=True, exist_ok=True)
f25 = config.DATA_DIR / "m25" / "stare_m25.json"
f25.write_text('{"calculat_la": 1, "continuare": {"versiune": "m25-continuare-2"}}', encoding="utf-8")
ep = {r.path: r.endpoint for r in create_app(NS()).routes if hasattr(r, "path")}
r = ep["/api/m25"]()                                    # funcția rutei direct (fără httpx, disponibil și pe stație)
ok1 = r.status_code == 200 and json.loads(r.body)["continuare"]["versiune"] == "m25-continuare-2" and r.headers.get("cache-control") == "no-cache"
f25.write_bytes(b"")
r2 = ep["/api/m25"]()
check("fișierele de stare se servesc citite întregi; un fișier gol dă 503, nu un 200 gol", ok1 and r2.status_code == 503, r2.status_code)


# 3. contribuțiile medianei
def obs_cu_istoric(d, cfg=None):
    o = Observator(d)
    if cfg:
        o.stare_ckpt["model"] = mm.model_nou(cfg)
    t = 1_800_000_000 + 60
    o.set_catalog(["AAA", "BBB", "BTC/USD:USD"], t - 9000)
    rng = np.random.default_rng(4)
    for i in range(-130, 0):
        b = o._bara_goala(3)
        b[:, :4] = 100 * np.exp(rng.normal(0, .002, 3))[:, None]
        b[:, 4:7] = [.0002, 45, 60]
        b[1, :4] = np.nan if i > -50 else b[1, :4]        # o piață fără date în ultima oră → trăsături lipsă
        o.ist.append((t + i * 60, b))
    m = o.stare_ckpt["model"]
    k = len(m["wq"][0])
    for j in range(3):
        m["wq"][j] = list(np.random.default_rng(j).normal(0, 3, k))   # cuantile care se încrucișează
    return o, t


cfg = dict(mm.config_baza(), trasaturi=list(mm.BAZA) + ["lider_r15_lag"], lider="permutat")
if True:                                                    # mkdtemp: pe Windows, bazele SQLite deschise nu se pot șterge la ieșire
    d = tempfile.mkdtemp(prefix="monint_c_")
    o, t = obs_cu_istoric(d, cfg)
    o._t = t
    o._prognoza(t)
    P = o.prog[t]
    c = monitor._contributii(P)
    sume = [abs(c[i]["baza"] + c[i]["rest"] + sum(c[i]["factori"].values()) - P["out"][i, mm.IE["q50"]]) for i in c]
    check("contribuțiile însumează mediana și cu lider permutat și cu cuantile încrucișate", c and max(sume) < 1e-4, sume)
    F2 = P["F"].copy()
    F2[:, mm.IDX["r60"]] = np.nan
    P2 = dict(P, F=F2, out=mm.prezice(o.stare_ckpt["model"], F2, F2[:, mm.IDX["spread_pb"]]))
    P2["monitor_model"] = P["monitor_model"]
    c2 = monitor._contributii(P2)
    check("cu o trăsătură lipsă (NaN) suma rămâne exactă", c2 and all(abs(c2[i]["baza"] + c2[i]["rest"] + sum(c2[i]["factori"].values())
                                                                          - P2["out"][i, mm.IE["q50"]]) < 1e-4 for i in c2))
    lot = monitor._lot((o.sym, P))
    check("piața fără date: refuz „date insuficiente” fără contribuții; ponderile nu apar în răspuns",
          lot["randuri"][1]["motiv"] == 3 and "mediana" not in lot["randuri"][1] and "wq" not in json.dumps(lot) and lot["permutat"])
    o.meta.close()
    o2 = Observator(d)                                     # repornire: lotul se reîncarcă de pe disc, fără parametrii de la emitere
    P3 = o2.prog.get(t)
    l3 = monitor._lot((o2.sym, P3))
    check("după repornire: lotul vechi păstrează decizia, fără contribuții (indisponibile), restul fișei accesibil",
          P3 is not None and all(r.get("mediana") is None for r in l3["randuri"]) and l3["randuri"][0]["sens"] == lot["randuri"][0]["sens"]
          and l3["randuri"][0]["q50"] == lot["randuri"][0]["q50"])
    o2.meta.close()


# 4. cu și fără monitor: aceleași decizii, etichete, checkpoint
def ruleaza(cu_monitor):
    d = tempfile.mkdtemp(prefix="monint_")
    o = Observator(d)
    rng = np.random.default_rng(9)
    p = {s: 100.0 for s in ("AAA", "BBB", "BTC/USD:USD")}
    T0 = 1_800_000_000 // 3600 * 3600
    m = monitor.Monitor(NS(_m26=NS(obs=o, fir=NS(th=NS(is_alive=lambda: True), eroare=None), erori={}, lucru=None), s={"mod": "simulare"}, state={}))
    for t in range(T0, T0 + 2 * 3600 + 120):
        for s in p:
            p[s] *= math.exp(float(rng.normal(0, .0006)))
        o.pas({s: dict(bid=v * .9999, ask=v * 1.0001, last=v, ts=t, ts_server=t) for s, v in p.items()}, t)
        if cu_monitor:
            m.t0 = None
            m.puls()
            m.piete()
    h = hashlib.sha256()
    for f in sorted((Path(d) / "zi").glob("*.db")):
        c = sqlite3.connect(f)
        for row in c.execute("SELECT minut, f, o, alegere FROM prognoza ORDER BY minut"):
            h.update(repr(row).encode())
        for row in c.execute("SELECT minut, blob FROM eticheta ORDER BY minut"):
            h.update(repr(row).encode())
    return h.hexdigest(), o.stare_ckpt["sha"], o.stare_ckpt["n_up"]


a, b = ruleaza(False), ruleaza(True)
check("cu și fără monitor (citit la fiecare secundă): prognoze, etichete, checkpoint și actualizări identice", a == b and a[2] > 0, (a, b))

# 5. pagina
js = (ROOT / "pariuai/static/monitor.js").read_text(encoding="utf-8")
check("stările se afișează în română (fără „fara date”, „warn”)", "fara_date:'fără date'" in js and "warn:'avertisment'" in js)
check("„Ce învață” include Observatorul M26, cu legătură corectă la Generații M26",
      "Observator M26 · secundă → oră" in js and 'href="#modele/variante"' in js and "link('variante'" not in js)
check("Portofoliu delimitează execuțiile, semnalele și alegerile virtuale M26", "alegerile M26 (Piețe) sunt virtuale" in js)
check("lotul fără parametri: „Contribuții indisponibile”", "Contribuții indisponibile" in js)
print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
