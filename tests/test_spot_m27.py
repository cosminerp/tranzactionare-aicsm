"""[M27] Departamentul spot (numai observare): catalog filtrat (USD, online, volum), flux WebSocket v2 + rezerva REST, cotații
încrucișate respinse, legătura spot ↔ perpetuu, studiul de conducere pe un decalaj cunoscut, nicio legătură cu ordinele și
latența observatorului principal (195 piețe) când rulează în paralel cu observatorul spot (600 de piețe)."""
import json
import os
import sys
import tempfile
import threading
import time
from collections import deque
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
ROOT = Path(tempfile.mkdtemp(prefix="spot_"))
os.environ.update(PARIUAI_DATA=str(ROOT / "date"), AITRADING_LUCRU=str(ROOT / "lucru"))
import numpy as np
from pariuai import wsfeed_spot as W
from pariuai.companie_spot import DepartamentSpot
from pariuai.observator_m26 import Observator

ok = True


def v(c, m):
    global ok
    print(("OK " if c else "EȘUAT ") + m)
    ok &= bool(c)


PER = {"XXBTZUSD": dict(wsname="XBT/USD", altname="XBTUSD", status="online"),
       "XETHZUSD": dict(wsname="ETH/USD", altname="ETHUSD", status="online"),
       "AAPLXUSD": dict(wsname="AAPLx/USD", altname="AAPLXUSD", status="online"),
       "MICUSD": dict(wsname="MIC/USD", altname="MICUSD", status="online"),
       "XXBTZEUR": dict(wsname="XBT/EUR", altname="XBTEUR", status="online"),
       "OFFUSD": dict(wsname="OFF/USD", altname="OFFUSD", status="cancel_only")}
TK = {"XXBTZUSD": dict(v=["1", "100"], p=["1", "90000"], a=["90010"], b=["90000"], c=["90005"]),
      "XETHZUSD": dict(v=["1", "1000"], p=["1", "3000"], a=["3001"], b=["3000"], c=["3000"]),
      "AAPLXUSD": dict(v=["1", "2000"], p=["1", "230"], a=["231"], b=["230"], c=["230"]),
      "MICUSD": dict(v=["1", "10"], p=["1", "1"], a=["1.1"], b=["1"], c=["1"]),
      "XXBTZEUR": dict(v=["1", "100"], p=["1", "85000"], a=["85010"], b=["85000"], c=["85000"]),
      "OFFUSD": dict(v=["1", "1e9"], p=["1", "1"], a=["1"], b=["1"], c=["1"])}


def get(url, timeout=15):
    return PER if url.endswith("AssetPairs") else TK


cat = W.catalog(get=get)
sim = [c["simbol"] for c in cat]
v(sim == ["SPOT:XBT/USD", "SPOT:ETH/USD", "SPOT:AAPLx/USD"], f"catalog: USD, online, volum ≥ 100k, sortat după volum ({sim})")
v(cat[0]["baza"] == "BTC", "XBT → BTC")
perps = ["BTC/USD:USD", "ETH/USD:USD", "AAPLX/USD:USD"]
v([W.pereche_perp(s, perps) for s in sim] == perps, "legătura spot ↔ perpetuu pe aceeași monedă (inclusiv xStocks)")
v(W.pereche_perp("SPOT:MIC/USD", perps) is None, "fără perpetuu → doar spot")

f = W.SpotFeed(get=get)
f.reimprospateaza()
f._on_message(json.dumps({"channel": "ticker", "type": "snapshot", "data": [
    {"symbol": "BTC/USD", "bid": 90000, "ask": 90010, "last": 90005, "volume": 10, "timestamp": "1970-01-01T00:16:39.500000Z"},
    {"symbol": "ETH/USD", "bid": 3002, "ask": 3001, "last": 3000}]}), primit=1000.0)
v(f.data["SPOT:XBT/USD"]["bid"] == 90000 and f.data["SPOT:XBT/USD"]["ts_primit"] == 1000.0 and f.data["SPOT:XBT/USD"]["ts_server"] == 999.5,
  "mesaj WebSocket v2 (BTC/USD) citit; ora serverului și a recepției păstrate separat")
v(W.simbol_v2("XBT/USD") == "BTC/USD" and W.simbol_v2("AAPLx/USD") == "AAPLx/USD", "simbolurile v2: XBT → BTC, xStocks neschimbate")
v("SPOT:ETH/USD" not in f.data and f.respinse["incrucisat"] == 1, "cotație încrucișată respinsă și numărată")
f.last_msg = 0
f.ult_rest = 0
snap = f.snapshot()
v(snap["SPOT:ETH/USD"]["bid"] == 3000 and snap["SPOT:AAPLx/USD"]["ask"] == 231, "flux tăcut → rezerva REST (un apel, toate perechile)")
import pariuai.companie_spot as CS
src = Path(CS.__file__).read_text(encoding="utf-8") + Path(W.__file__).read_text(encoding="utf-8")
v(not any(x in src for x in ("create_order", "place_order", "broker", "sendorder")), "departamentul spot nu are nicio cale spre ordine")

# conducere: spotul conduce perpetuul cu un minut
r = np.random.default_rng(3)
ret = r.normal(0, 1e-3, 200)
ps = 100 * np.exp(np.cumsum(ret))
pp = 100 * np.exp(np.cumsum(np.r_[0, ret[:-1]]))
T0 = 1796083200


def fals(pret, sym):
    o = NS(lacat=threading.RLock(), ix={sym: 0}, ist=deque(maxlen=1440))
    for i, x in enumerate(pret):
        b = np.full((1, 9), np.nan)
        b[0, 3] = x
        o.ist.append((T0 + 60 * i, b))
    return o


dep = DepartamentSpot(NS(s={"m27_spot": True}, store=NS(log=None)), fals(pp, "BTC/USD:USD"), feed=NS(cat=[{"simbol": "SPOT:XBT/USD"}]))
dep.principal.sym = ["BTC/USD:USD"]
dep.obs = fals(ps, "SPOT:XBT/USD")
c = dep.conducere(150)["SPOT:XBT/USD"]
v(c["spot_conduce"] > 0.9 and abs(c["perpetuu_conduce"]) < 0.3, f"studiul de conducere vede decalajul cunoscut ({c})")

# latența observatorului principal, singur vs. în paralel cu 600 de piețe spot (secunde reale)
N_P, N_S, SECUNDE = 195, 600, int(os.environ.get("SPOT_SECUNDE", "40"))


def tick(n, pref, t, rng):
    m = 100 * np.exp(rng.normal(0, 1e-4, n))
    return {f"{pref}{i}": dict(bid=m[i] * 0.9999, ask=m[i] * 1.0001, ts_primit=t) for i in range(n)}


def ruleaza(cu_spot):
    a = Observator(ROOT / f"p_{cu_spot}")
    b = Observator(ROOT / f"s_{cu_spot}") if cu_spot else None
    rng, rng2 = np.random.default_rng(1), np.random.default_rng(2)
    stop = threading.Event()

    def spot():
        while not stop.is_set():
            t = time.time()
            b.pas(tick(N_S, "SPOT:S", t, rng2), t)
            stop.wait(max(0.0, 1 - (time.time() - t)))
    th = threading.Thread(target=spot) if cu_spot else None
    if th:
        th.start()
    dur = []
    t_end = time.time() + SECUNDE
    while time.time() < t_end:
        t = time.time()
        a.pas(tick(N_P, "P", t, rng), t)
        dur.append(time.time() - t)
        time.sleep(max(0.0, 1 - (time.time() - t)))
    stop.set()
    if th:
        th.join()
    return float(np.percentile(dur, 99)), float(max(dur))


p0, m0 = ruleaza(False)
p1, m1 = ruleaza(True)
print(f"    principal singur: p99 {p0 * 1000:.1f} ms, max {m0 * 1000:.1f} ms; cu spot 600: p99 {p1 * 1000:.1f} ms, max {m1 * 1000:.1f} ms")
v(p1 < 1.0 and m1 < 1.0, "observatorul principal rămâne sub 1 s (p99 și maxim) cu departamentul spot în paralel")
print("REZULTAT: TOATE OK" if ok else "REZULTAT: EȘUAT")
sys.exit(0 if ok else 1)
