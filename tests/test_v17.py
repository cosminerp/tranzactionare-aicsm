"""Teste pentru îmbunătățirile din 7 decembrie 2026 (v1.7): acoperirea cu BTC, spread real în simulare,
ținerea pozițiilor până la 24 de bare, anunțul când robotul se oprește aproape de pierderea maximă.
Rulează: python tests/test_v17.py"""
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

TMP = tempfile.mkdtemp(prefix="pariuai_v17_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import config  # noqa: E402
from pariuai.broker import PaperBroker  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.risk import RiskGate  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def make_engine(tag):
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15, "pornit": True,
                 "mod": "simulare", "acoperire_btc": True, "notificari": False, "tinere_max_bare": 24})
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1300, seed=11)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, f"{tag}.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name(f"sim_{tag}.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name(f"stare_{tag}.json"); eng.state = eng._load_state()
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles(); eng.train("(test)")
    eng.tick(); ex.advance(1); eng.tick(); eng.on_bar()
    eng.close_all("test")  # pornim de la o carte goală, cu acoperire zero
    return eng, ex


def test_spread_fill():
    st = Store(os.path.join(TMP, "sp.db"))
    b = PaperBroker(st, 10000.0)
    b.file = b.file.with_name("sim_sp.json"); b.reset(10000.0)
    b.open("X", 1, 10.0, 100.0, 95.0, 2, "t", 50.0, spread=0.004)
    assert abs(b.positions["X"]["entry"] - 100.0 * (1 + 0.0003 + 0.002)) < 1e-9
    pnl = b.close("X", 100.0, "t", spread=0.004)
    assert pnl < -4.5, pnl  # dus-întors: spread întreg + alunecare + comisioane
    ok("simularea plătește spread-ul real (cumpără la ask, vinde la bid), nu doar comision și alunecare")


def test_hedge_book():
    eng, ex = make_engine("h1")
    btc = eng._btc()
    alt = next(m["symbol"] for m in eng.markets if m["clasa"] == "crypto" and m["symbol"] != btc)
    px_alt, px_btc = eng.prices[alt], eng.prices[btc]
    eng.betas = {alt: 1.2}
    eng.paper.open(alt, 1, 20.0, px_alt, px_alt * 0.95, 2, "t", 100.0)
    eng._hedge()
    h = eng.paper.hedges[btc]["units"]
    assert abs(h - (-20.0 * px_alt * 1.2 / px_btc)) / abs(h) < 1e-6, h
    ok(f"un LONG pe o monedă e acoperit cu un SHORT pe BTC de {abs(h) * px_btc:,.0f} USD (beta 1,2), anulând mișcarea pieței")
    n0 = eng.store.query("SELECT COUNT(*) FROM acoperire")[0][0]
    eng.prices[alt] = px_alt * 1.05; eng._hedge()
    assert eng.store.query("SELECT COUNT(*) FROM acoperire")[0][0] == n0
    ok("o mișcare mică nu reechilibrează acoperirea (fără comisioane inutile)")
    eq0 = eng.paper.equity(eng.prices)
    eng.prices[btc] = px_btc * 0.9
    assert abs(eng.paper.equity(eng.prices) - eq0 - h * (px_btc * 0.9 - eng.paper.hedges[btc]["entry"])
               + h * (px_btc - eng.paper.hedges[btc]["entry"])) < 0.02
    ok("valoarea contului include câștigul/pierderea acoperirii")
    eng.paper.close(alt, eng.prices[alt], "t")
    eng._hedge()
    assert btc not in eng.paper.hedges
    ok("când poziția se închide, acoperirea se închide și ea")
    eng.paper.open(alt, -1, 20.0, eng.prices[alt], eng.prices[alt] * 1.05, 2, "t", 100.0)
    eng._hedge()
    assert eng.paper.hedges[btc]["units"] > 0
    eng.close_all("stop zilnic")
    assert not eng.paper.hedges and not eng.paper.positions
    ok("stopul zilnic / total închide și acoperirea")
    gate = RiskGate(eng.s, 10000.0, 10000.0, 10000.0)
    book = {f"S{i}": {"side": 1, "notional": 10.0, "risk_usd": 0.0} for i in range(5)}
    book["acoperire:BTC"] = {"side": -1, "notional": 50.0, "risk_usd": 0.0}
    assert gate.size("Z", 100.0, 0.01, 50, book, None, 1, 1.0, 0.01)[0] > 0
    ok("acoperirea nu ocupă un loc din numărul maxim de poziții")


def test_hedge_off_and_real():
    eng, ex = make_engine("h2")
    btc = eng._btc()
    alt = next(m["symbol"] for m in eng.markets if m["clasa"] == "crypto" and m["symbol"] != btc)
    eng.paper.open(alt, 1, 20.0, eng.prices[alt], eng.prices[alt] * 0.95, 2, "t", 100.0)
    eng._hedge(); assert btc in eng.paper.hedges
    eng.s = {**eng.s, "acoperire_btc": False}; eng._hedge()
    assert btc not in eng.paper.hedges
    ok("butonul „Acoperire cu BTC” oprit: acoperirea existentă se închide")
    eng.s = {**eng.s, "mod": "real", "acoperire_btc": True}
    ex.has_keys = True
    if config.DOAR_SIMULARE:
        assert eng.broker is eng.paper and eng.live is None and not eng.broker.hedges
        ok("o setare reală injectată în memorie nu poate schimba brokerul simulat")
        return
    assert eng.broker.set_hedge(btc, -1.0, 100.0) == 0.0 and not eng.broker.hedges
    ok("pe bani reali acoperirea nu trimite ordine (încă nu are stop pe bursă și reconciliere proprie)")


def test_hold_and_freeze():
    eng, ex = make_engine("h3")
    eng.fast_test = False  # ieșirea pe timp e testată doar în afara modului de test rapid
    eng.s = {**eng.s, "notificari": False}
    sym = next(m["symbol"] for m in eng.markets if m["clasa"] == "crypto")
    eng.paper.open(sym, 1, 1.0, eng.prices[sym], eng.prices[sym] * 0.9, 2, "t", 10.0)
    eng.paper.positions[sym]["entry_ts"] = int(time.time() * 1000) - 13 * 3600_000
    dec = eng.decisions.assign(semnal=0.0)  # nicio intrare nouă, nicio schimbare de direcție
    eng.trade(dec, eng.recent_candles())
    assert sym in eng.paper.positions
    eng.paper.positions[sym]["entry_ts"] = int(time.time() * 1000) - 25 * 3600_000
    eng.trade(dec, eng.recent_candles())
    assert sym not in eng.paper.positions
    ok("o poziție ține până la 24 de bare (testat pe 4,5 luni: mai bine decât 12 în ambele perioade)")
    eng.state["maxim_simulare"] = eng.paper.equity(eng.prices) / 0.905
    msgs = []
    eng.say = lambda m, lvl="info", phone=False: msgs.append((m, lvl, phone))
    eng.trade(dec, eng.recent_candles()); eng.trade(dec, eng.recent_candles())
    warn = [m for m in msgs if "rearmezi" in m[0]]
    assert len(warn) == 1 and warn[0][2], msgs
    ok("aproape de pierderea maximă robotul nu mai stă blocat în tăcere: te anunță o dată, pe telefon")


if __name__ == "__main__":
    t0 = time.time()
    try:
        print("Îmbunătățirile v1.7 — teste:")
        test_spread_fill()
        test_hedge_book()
        test_hedge_off_and_real()
        test_hold_and_freeze()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI v1.7 AU TRECUT ({time.time() - t0:.0f}s)")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
