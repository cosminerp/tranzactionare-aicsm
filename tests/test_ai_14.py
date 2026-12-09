"""[AI] 14 — B01: o ieșire LA TIMP nu se face la o cotație cu spread anormal; așteaptă cel mult 2 bare.
Pe cotațiile live (`inregistrari`, 6.12 19:00 → 8.12 09:00 UTC, 178 de piețe decise), la citirea de la ~22:00 UTC
spreadul median e de 3,9 ori mai mare decât mediana pieței (2 din 2 zile). Brokerul plătește jumătate din spreadul de
acum la ieșire. Regula: spread ≥ 3 × mediana pe 14 zile și ≥ 10 pb peste ea → ieșirea la timp se amână (cel mult
2 bare). Pe aceleași date: economie mediană 42,6 pb pe ieșire amânată, pozitivă în 99% din cazuri. Stopurile nu se
amână, nicio tranzacție nu se taie.
Rulează: python tests/test_ai_14.py"""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_ai14_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import pandas as pd  # noqa: E402

from pariuai import cost  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def test_regula():
    """Pragul: de 3 ori mediana ȘI 10 pb peste ea; fără spread normal cunoscut nu se amână nimic."""
    assert hasattr(cost, "spread_anormal"), "lipsește regula de amânare a ieșirii la spread anormal (B01)"
    assert cost.spread_anormal(0.0085, 0.0020)                 # SOL/DOGE la ~22:00: 85 pb față de 20 pb
    assert not cost.spread_anormal(0.0040, 0.0020)             # de 2 ori: nu
    assert not cost.spread_anormal(0.00008, 0.00002)           # BTC: de 4 ori, dar 0,6 pb peste: nu contează
    assert cost.spread_anormal(0.0030, 0.0010)                 # exact 3 × și 20 pb peste: da
    assert not cost.spread_anormal(0.0085, None)               # piață fără istoric (după repornire): nu
    assert not cost.spread_anormal(None, 0.002) and not cost.spread_anormal(0.01, 0.0)
    assert not cost.spread_anormal(float("nan"), 0.002) and not cost.spread_anormal("x", 0.002)
    ok("regula: ≥ 3 × mediana și ≥ 10 pb peste ea; BTC (0,8 față de 0,2 pb) și piețele fără istoric nu se amână")


def motor(tag):
    ex = SyntheticExchange(n_crypto=6, n_stocks=1, bars=1300, seed=14)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, f"{tag}.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name(f"sim_{tag}.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name(f"stare_{tag}.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name(f"lab_{tag}.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    eng.s["pornit"] = False        # doar ieșirile: robotul nu deschide nimic nou în test
    eng.s["acoperire_btc"] = False
    eng.s["tinere_max_bare"] = 24
    return eng


def deschide(eng, sym, ore_tinute):
    px = eng.prices.setdefault(sym, 100.0)
    eng.paper.open(sym, -1, 10.0, px, px * 1.05, 2, "test", 50.0, spread=0.0005)
    eng.paper.positions[sym]["entry_ts"] = int(time.time() * 1000) - int(ore_tinute * H)


def ruleaza_iesirile(eng):
    decided = pd.DataFrame({"symbol": [m["symbol"] for m in eng.markets], "semnal": 0.0})
    eng.fast_test = False          # ieșirile la timp sunt oprite în modul de test rapid
    try:
        eng.trade(decided, eng.candles if hasattr(eng, "candles") else pd.DataFrame())
    finally:
        eng.fast_test = True


def test_motor():
    """Poziția ținută 24 h: la spread anormal rămâne deschisă (o numărare pe bară), după 2 bare se închide oricum;
    la spread normal se închide imediat, ca înainte; fără mediana pieței nu se amână."""
    eng = motor("am")
    sym = next(m["symbol"] for m in eng.markets if m["clasa"] == "crypto" and not m["symbol"].startswith("BTC"))
    alt = next(m["symbol"] for m in eng.markets if m["clasa"] == "crypto" and m["symbol"] not in (sym,)
               and not m["symbol"].startswith("BTC"))
    eng._spread_out = {sym: 0.0020, alt: 0.0020}
    eng.tickers = {m["symbol"]: {"spread": 0.0020, "funding": 0.0} for m in eng.markets}
    eng.tickers[sym] = {"spread": 0.0085, "funding": 0.0}       # ca la citirea de la ~22:00 UTC

    deschide(eng, sym, 24.2)
    deschide(eng, alt, 24.2)
    ruleaza_iesirile(eng)
    assert sym in eng.paper.positions, "la spread anormal (85 față de 20 pb), ieșirea la timp se amână"
    assert alt not in eng.paper.positions, "la spread normal, ieșirea la timp se face imediat, ca înainte"
    a = eng.snapshot()["amanari_iesire"]
    assert a["amanate"] == 1 and abs(a["economie_estimata_pb"] - 32.5) < 1e-6, a
    ruleaza_iesirile(eng)          # calea rapidă (știri) în aceeași bară: nu se mai numără o dată
    assert sym in eng.paper.positions and eng.amanari_iesire["amanate"] == 1, eng.amanari_iesire

    # după 2 bare peste timpul maxim se închide oricum, chiar dacă spreadul e tot anormal
    eng.paper.positions[sym]["entry_ts"] = int(time.time() * 1000) - int(26.1 * H)
    ruleaza_iesirile(eng)
    assert sym not in eng.paper.positions, "cel mult 2 bare de amânare"
    motiv = eng.store.query("SELECT reason FROM trades WHERE symbol=? ORDER BY id DESC LIMIT 1", (sym,))[0][0]
    assert motiv == "timp expirat", motiv

    # spreadul revine la normal la bara următoare: se închide
    deschide(eng, sym, 25.1)
    eng.tickers[sym] = {"spread": 0.0021, "funding": 0.0}
    ruleaza_iesirile(eng)
    assert sym not in eng.paper.positions

    # fără mediana pieței (după repornire, înainte de prima bară) nu se amână nimic
    eng._spread_out = {}
    eng.tickers[sym] = {"spread": 0.0085, "funding": 0.0}
    deschide(eng, sym, 24.2)
    ruleaza_iesirile(eng)
    assert sym not in eng.paper.positions

    # sub timpul maxim nu se închide nimic (amânarea nu schimbă ieșirile normale)
    eng._spread_out = {sym: 0.0020}
    deschide(eng, sym, 10.0)
    ruleaza_iesirile(eng)
    assert sym in eng.paper.positions
    ok(f"motorul: amânată la 85 pb (normal 20 pb, economie {a['economie_estimata_pb']} pb), închisă după 2 bare sau "
       "când spreadul revine; spread normal sau fără istoric → închisă imediat; în panou")


if __name__ == "__main__":
    try:
        test_regula()
        test_motor()
        print(f"\nToate verificările [AI] 14 au trecut ({len(PASSED)}).")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
