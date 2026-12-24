"""24.12.2026. Harta firelor: secundele de procesor ajung la firul care le-a consumat, iar măsura nu schimbă nimic în rest."""
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
T = tempfile.mkdtemp(prefix="harta_")
os.environ["PARIUAI_DATA"] = T
from pariuai import contabilitate_performanta as cp  # noqa: E402
from pariuai import harta_fire as H  # noqa: E402
from pariuai.store import Store  # noqa: E402

n = 0


def ok(c, m):
    global n
    assert c, m
    n += 1
    print("ok:", m)


ok([H.nume_fir(x) for x in ("Thread-123 (_academie)", "pariuai-stiri", "ThreadPoolExecutor-3_1", "m26-observator", "MainThread")]
   == ["_academie", "pariuai-stiri", "ThreadPoolExecutor", "m-observator", "MainThread"], "firele de același fel se adună sub același nume")

gata = threading.Event()


def _greu():
    x = 0
    while time.thread_time() < 0.8:
        x += 1
    gata.wait(10)


h = H.Harta()
h.proba()
h.ia()
fire = [threading.Thread(target=_greu, daemon=True), threading.Thread(target=gata.wait, args=(10,), daemon=True, name="fara-treaba")]
[f.start() for f in fire]
t0 = time.time()
while time.time() - t0 < 20:                      # calculator ocupat: așteptăm timpul de procesor, nu ceasul
    h.proba()
    if h._suma.get("_greu", 0) >= 0.7:
        break
    time.sleep(.1)
r = h.ia()
gata.set()
cpu = dict(map(tuple, r["fire_cpu"]))
ok(0.7 <= cpu["_greu"] <= 1.2 and cpu.get("fara-treaba", 0) < 0.1, f"timpul de procesor e al firului care a lucrat: {cpu}")
ok(h.ia()["fire_cpu"] == [] or "_greu" not in dict(map(tuple, h.ia()["fire_cpu"])), "după citire, fereastra pornește de la zero")
ok(json.loads(json.dumps(r)) == r, "se scrie în `detalii` ca JSON")

vechi = sys.getswitchinterval()
ok(abs(H.comutare_rapida() - .001) < 1e-9, "comutarea firelor: 1 ms")
with patch.dict(os.environ, EWT_COMUTARE_MS="5"):
    ok(abs(H.comutare_rapida() - .005) < 1e-9, "EWT_COMUTARE_MS=5 readuce valoarea dinainte")
with patch.dict(os.environ, EWT_COMUTARE_MS="abc"):
    ok(abs(H.comutare_rapida() - .005) < 1e-9, "o valoare greșită nu schimbă nimic")
sys.setswitchinterval(vechi)
with patch.object(H, "_cpu_linux", side_effect=OSError), patch.object(H, "_cpu_windows", side_effect=OSError):
    h.proba()
    ok(H.cpu_fir(1) is None and h.ia()["fire_cpu"] == [], "fără acces la contoare: câmp gol, nicio eroare")

# legătura cu cronometrul buclei: rândul „proces” primește harta; fără ea, rândul e cel vechi
st = Store(Path(T) / "memorie.db")
c = cp.Cronometru(st)
ok("fire_cpu" not in c.proba_proces(), "fără hartă: rândul „proces” neschimbat")
c.harta = H.Harta().porneste()
t0 = time.time()
while not c.harta._gil and time.time() - t0 < 20:    # prima măsurătoare vine după ~1 s, mai târziu pe un calculator ocupat
    time.sleep(.1)
d = c.proba_proces()
ok({"cpu_pct", "ram_mb", "fire", "db_mb", "fire_cpu", "gil_ms", "comutare_ms"} <= set(d) and d["gil_ms"]["max"] >= 0, f"cu hartă: {d['gil_ms']}")
c.scrie(fortat=True)
ok("fire_cpu" in json.loads(st.query("SELECT detalii FROM performanta WHERE pas='proces'")[0][0]) and "proces" in cp.raport(st), "ajunge în `performanta`, iar raportul vechi îl citește")
c.harta.opreste()
e = NS(store=st, s={"mod": "simulare"}, tick=lambda: None, on_bar=lambda: None, trade=lambda: None, check_important_news=lambda: None, update_candles=lambda: None, build_features=lambda: None, fast_test=True)
ok(cp.instaleaza(e).harta is None, "în testele rapide harta nu pornește niciun fir")
ok(st.conn.execute("PRAGMA wal_autocheckpoint").fetchone()[0] == Store.PAGINI_WAL and st._conexiune_fir().execute("PRAGMA wal_autocheckpoint").fetchone()[0] == 1000,
   "mutarea jurnalului WAL: întâi conexiunile fără lacăt, cea principală numai la 40 MB")
st.conn.close()
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
