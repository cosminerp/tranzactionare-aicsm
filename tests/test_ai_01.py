"""[AI] 01 — piețele fără volum / cu cotație veche nu mai intră în pozițiile de studiu și în laborator (P0.3, B01/B12).
Pe date reale (7.12.2026): GBP și CHF aveau volum 0 și spread 8–10%; 22 din 122 de poziții de studiu erau acolo,
0% nimerite, -9,97% în medie numai din spread. Rulează: python tests/test_ai_01.py"""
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
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_ai01_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import config, features  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def test_detector():
    t0 = 1_796_000_000_000 // H * H
    rows = []
    rng = np.random.default_rng(1)
    for i in range(30):
        ts = t0 + i * H
        rows.append(("BTC/USD:USD", ts, 90000 + rng.normal() * 100, 50.0))
        rows.append(("GBP/USD:USD", ts, 1.3297, 0.0))           # cotație veche, volum zero
        rows.append(("USDT/USD:USD", ts, 1.0 + rng.normal() * 1e-4, 0.0))  # se mișcă, dar volum zero
        rows.append(("STALE/USD:USD", ts, 5.0, 12.0))            # volum, dar prețul nu s-a mișcat o zi
        if i >= 28:
            rows.append(("NOU/USD:USD", ts, 2.0, 0.0))           # listat acum 2 ore: fără verdict încă
    c = pd.DataFrame(rows, columns=["symbol", "ts", "c", "v"])
    tick = {"BTC/USD:USD": {"vol24": 1e9}, "CHF/USD:USD": {"vol24": 0.0}, "ETH/USD:USD": {"vol24": None}}
    got = features.piete_inactive(c, tick)
    assert got == {"GBP/USD:USD", "USDT/USD:USD", "STALE/USD:USD", "CHF/USD:USD"}, got
    ok(f"detectorul: {sorted(got)} inactive; BTC, piața nou listată și cea fără volum raportat rămân")
    # fără viitor: o bară de după `newest` nu schimbă verdictul
    later = pd.DataFrame([("GBP/USD:USD", t0 + 40 * H, 1.40, 1000.0)], columns=["symbol", "ts", "c", "v"])
    got2 = features.piete_inactive(pd.concat([c, later]), {}, newest=t0 + 29 * H)
    assert "GBP/USD:USD" in got2, got2
    ok("verdictul folosește doar barele închise până la momentul deciziei")


def test_engine_study_skips_dead_market():
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15, "pornit": True,
                 "mod": "simulare", "notificari": False, "acoperire_btc": True})
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1400, seed=11)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "ai01.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name("sim_ai01.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name("stare_ai01.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name("lab_ai01.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles(); eng.train("(test)")
    syms = sorted(m["symbol"] for m in eng.markets)
    dead = syms[1]
    orig = ex.tickers

    def tickers():
        t = orig()
        if dead in t:
            t[dead] = dict(t[dead], vol24=0.0)
        return t
    ex.tickers = tickers
    seen = []
    step = eng.lab.step

    def spy(bar, decided, *a, **k):
        seen.append(set(decided["symbol"]))
        return step(bar, decided, *a, **k)
    eng.lab.step = spy
    eng.tick()
    for _ in range(12):
        ex.advance(1); eng.tick(); eng.on_bar()
    assert seen, "laboratorul nu a primit nicio bară"
    assert all(dead not in s for s in seen), dead
    assert all(len(s) >= len(syms) - 2 for s in seen), [len(s) for s in seen]  # celelalte piețe rămân în studiu
    assert dead not in eng.lab.state.get("_studiu", {}).get("pos", {})
    n_dead = eng.store.query("SELECT COUNT(*) FROM studiu_pozitii WHERE symbol=?", (dead,))[0][0]
    assert n_dead == 0, n_dead
    assert eng.catalog.get("inactive_excluse_studiu", 0) >= 1, eng.catalog
    assert dead in set(eng.decisions["symbol"]) if eng.decisions is not None and len(eng.decisions) else True
    ok(f"motorul: {dead} (volum 0) lipsește din studiu și laborator în {len(seen)} bare; celelalte {len(syms) - 1} rămân")


if __name__ == "__main__":
    try:
        test_detector()
        test_engine_study_skips_dead_market()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
