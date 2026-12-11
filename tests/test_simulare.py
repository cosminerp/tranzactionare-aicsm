"""Test complet pe o piață sintetică: descărcare, știri, antrenare, decizii, ordine, stopuri, învățare."""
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

TMP = tempfile.mkdtemp(prefix="pariuai_test_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pariuai import config  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.store import Store  # noqa: E402


def main():
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15})
    ex = SyntheticExchange(n_crypto=12, n_stocks=4, bars=1500)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "t.db")), fast_test=True)
    eng.news.fetch_rss = lambda: []  # fără internet în test

    t0 = time.time()
    eng.load_markets()
    eng.update_candles()
    n_c = eng.store.query("SELECT COUNT(*) FROM candles")[0][0]
    print("lumanari:", n_c)
    assert n_c == 16 * 1200

    # știri inventate pe istoric, ca să testăm memoria evenimentelor fără scurgere din viitor
    base_ts = ex.t0
    items = []
    for i in range(60):
        ts = base_ts + (100 + i * 15) * 3600_000
        good = i % 2 == 0
        items.append({"title": f"Bitcoin ETF {'inflow surge record' if good else 'outflow plunge'} {i}",
                      "source": "test", "url": "", "ts": ts, "summary": "", "sentiment": None})
    eng.news.base_to_symbol["BTC"] = "C0/USD:USD"
    added = eng.news.ingest(items)
    print("stiri adaugate:", added)
    assert added == 60
    nre = eng.news.update_reactions(eng.store.candles(), eng.classes(), eng.leaders())
    print("reactii calculate:", nre)

    eng.train("(test)")
    st = eng.brain.status()
    print("creier:", st["versiune"], "validat:", st["validat"], "ponderi:", st["ponderi"])
    assert st["versiune"] >= 1

    eng.tick()
    for step in range(30):
        ex.advance(1)
        eng.tick()
        eng.on_bar()
    snap = eng.snapshot()
    print("capital:", snap["capital"], "pozitii:", len(snap["pozitii"]), "tranzactii inchise:", snap["statistici"])
    print("oportunitati top3:", [(o["nume"], o["semnal"], o["consens"]) for o in snap["oportunitati"][:3]])
    ev = eng.store.query("SELECT COUNT(*) FROM predictions WHERE evaluated=1")[0][0]
    print("predictii evaluate (invatare din rezultate):", ev, "calibrare:", eng.brain.calib)
    assert ev > 0
    assert len(snap["oportunitati"]) > 0

    # levier: setare per piață respectată
    sym = snap["oportunitati"][0]["simbol"]
    config.save({"levier_piete": {sym: 1}})
    eng.s = config.load()
    from pariuai.risk import market_leverage
    assert market_leverage(eng.s, sym, 50) == 1

    # stop total la -10%: forțăm o pierdere și verificăm oprirea
    eng.paper.cash -= eng.paper.cash * __import__("decimal").Decimal("0.2")
    eng.tick()
    assert eng.state.get("oprit_total") is True and not config.load()["pornit"]
    assert len(eng.paper.positions) == 0
    print("stop total: OK (toate pozițiile închise, robot oprit)")
    print(f"TEST OK in {time.time()-t0:.1f}s")





def test_15_ani():
    """Memoria lungă pe date zilnice inventate (Yahoo/FRED nu sunt accesibile din mediul de test)."""
    import numpy as np, pandas as pd
    from pariuai.istoric15 import LongMemory, FRED
    st = Store(os.path.join(TMP, "lm.db"))
    lm = LongMemory(st)
    rng = np.random.default_rng(5)
    days = pd.bdate_range("2011-01-03", "2026-12-04")
    rows = []
    vix = 15 + np.cumsum(rng.normal(0, 0.8, len(days))).clip(-5, 40)
    for t in ["^GSPC", "BTC-USD", "ETH-USD", "SPY", "NVDA", "AAPL", "GLD", "^VIX"]:
        r = rng.normal(0.0003, 0.012, len(days)) - 0.0004 * np.r_[0, np.diff(vix)]  # VIX în creștere -> prețuri în scădere
        c = 100 * np.exp(np.cumsum(r))
        rows += [(t, d.strftime("%Y-%m-%d"), x, x * 1.01, x * 0.99, x, 1000.0) for d, x in zip(days, c)]
    st.executemany("INSERT INTO daily VALUES (?,?,?,?,?,?,?)", rows)
    st.executemany("INSERT INTO macro VALUES (?,?,?)", [(s, d.strftime("%Y-%m-%d"), float(v + i)) for s in FRED
                                                       for i, (d, v) in enumerate(zip(days, vix))][:len(days) * len(FRED)])
    rep = lm.train()
    print("15 ani:", {k: rep[k] for k in ("ani", "piete", "auc", "ne_noroc_pct")}, "ani testati:", len(rep["pe_ani"]))
    assert rep["ok"] and len(rep["pe_ani"]) >= 10
    mk = [{"symbol": "BTC/USD:USD", "base": "BTC", "clasa": "crypto"}, {"symbol": "NVDAX/USD:USD", "base": "NVDAX", "clasa": "actiuni"},
          {"symbol": "PEPE/USD:USD", "base": "PEPE", "clasa": "crypto"}]
    lm.refresh_signals(mk)
    print("semnale 15 ani:", {k: round(v, 2) for k, v in lm.signals.items()}, "stres:", round(lm.stress, 2))
    assert set(lm.signals) == {m["symbol"] for m in mk}




if __name__ == "__main__":
    try:
        main()
        test_15_ani()
        print("TEST 15 ANI OK")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
