import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[AI] 19 — controlul C3 (găsit de [CONT], 8.12): pierderea reală la stop a unei poziții noi trebuie să fie riscul
declarat, nu mai mult. Înainte, mărimea se făcea doar pe distanța până la stop: comisioanele, alunecarea și jumătatea de
spread de la intrare și de la ieșire veneau peste. La NATGAS (intrarea de învățare din 8.12, spread 0,59%) stopul ar fi
costat 35,67 USD față de 24,74 USD declarați (1,44×); la cele 5 SHORT din 6.12, 1,10–1,17×. Acum mărimea se face pe
stop + costul execuției (`cost_pb` din scorul economic), iar `risk_usd` e pierderea reală la stop. Numărul intrărilor
nu se schimbă. Rulează: python tests/test_ai_19.py"""
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_ai19_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402

from pariuai import config, cost  # noqa: E402
from pariuai import engine as engine_mod  # noqa: E402
from pariuai.contabilitate_controale import TesterControale  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.risk import RiskGate  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
ETICHETA = getattr(engine_mod, "ETICHETA_INVATARE", "[învățare]")
EQ = 10000.0


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _engine(nume):
    config.save({"capital_simulare": EQ, "levier_global": 3, "max_pozitii": 10, "prag_semnal": 0.99, "pornit": True,
                 "mod": "simulare", "notificari": False, "acoperire_btc": False, "piramidare": False})
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1300, seed=11)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, f"{nume}.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name(f"sim_{nume}.json"); eng.paper.reset(EQ)
    eng.state_file = eng.state_file.with_name(f"stare_{nume}.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name(f"lab_{nume}.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    eng.tick()
    for _ in range(2):
        ex.advance(1); eng.tick(); eng.on_bar()
    for s_ in list(eng.broker.positions):  # pornim de la un cont fără poziții și fără intrări în 24 h
        eng.broker.close(s_, float(eng.prices.get(s_) or eng.broker.positions[s_]["entry"]), "test")
    eng.store.execute("DELETE FROM trades")
    return eng


def _cu_spread(eng, dec, spread):
    """Toate piețele cu același spread (ca NATGAS pe 8.12), iar scorul economic recalculat cu el."""
    for sym in dec["symbol"]:
        eng.tickers.setdefault(sym, {})["spread"] = spread
    return cost.scor_economic(dec, eng.tickers, {}, 6)


def _c3(eng, spread):
    """Controlul C3 al Contabilității, exact cum rulează pe bară, pe pozițiile deschise (spreadul de ieșire = `spread`)."""
    t = TesterControale(eng.store)
    t._spread = lambda simbol: spread
    return t._c3("simulare", {}, {}, eng.broker.positions, {}, [], int(time.time() * 1000))


def test_invatare_natgas():
    eng = _engine("ai19a")
    spr = 0.0059
    dec = _cu_spread(eng, eng.decisions, spr)
    eng.trade(dec, eng._cache["candles"])
    inv = {s: p for s, p in eng.broker.positions.items() if str(p.get("why") or "").startswith(ETICHETA)}
    assert len(inv) == 1, f"intrarea de învățare nu s-a deschis: {eng.funnel.get('invatare')}"
    sym, p = next(iter(inv.items()))
    rez = _c3(eng, spr)
    x = rez["cifra"]["deschise"][0]["x"]
    pierdere = rez["cifra"]["deschise"][0]["pierdere_usd"]
    assert x <= 1.02, (f"pierderea reală la stop e {x:.2f} × riscul declarat ({pierdere:.2f} față de "
                       f"{p['risk_usd']:.2f} USD): costul execuției nu intră în mărime")
    assert rez["rezultat"] == "eficient", rez
    assert pierdere <= EQ * 0.0025 * 1.02, pierdere  # 25% din riscul de 1%, cu tot cu costuri
    assert 0 < p["risk_usd"] <= EQ * 0.0025 * 1.0001, p["risk_usd"]
    ok(f"învățare la spread 0,59% ({sym.split('/')[0]}): pierderea la stop {pierdere:.2f} USD = {x:.3f} × riscul declarat "
       f"{p['risk_usd']:.2f} USD (≤ 0,25% din cont); C3 „{rez['rezultat']}”")
    return eng


def test_peste_prag():
    eng = _engine("ai19b")
    spr = 0.004
    dec = _cu_spread(eng, eng.decisions, spr)
    free = list(dec["symbol"][:2])
    base = dec[dec["symbol"].isin(free)].copy()
    base["semnal"] = [0.9, 0.5]
    base["consens"] = 5
    base["miscare_asteptata"] = 0.08
    base = cost.scor_economic(base, eng.tickers, {}, 6)
    eng.s = dict(eng.s, prag_semnal=0.15, consens_min=2, cost_x=2.0)
    eng.meta.size_multiplier = lambda rows: np.ones(len(rows))
    eng.trade(base, eng._cache["candles"])
    deschise = [s for s in free if s in eng.broker.positions]
    assert len(deschise) == 2, (deschise, eng.funnel)  # aceleași 2 intrări ca înainte: niciuna tăiată
    rez = _c3(eng, spr)
    xs = [d["x"] for d in rez["cifra"]["deschise"]]
    assert xs and max(xs) <= 1.02, f"pierderea la stop față de riscul declarat: {xs}"
    for s_ in deschise:
        p = eng.broker.positions[s_]
        assert p["risk_usd"] <= EQ * 0.01 * 1.0001, p["risk_usd"]
        assert p["size"] * abs(p["entry"] - p["stop"]) <= EQ * 0.01 * 1.10  # C7 (riscul până la stop) rămâne eficient
    ok(f"peste prag, spread 0,4%: 2 din 2 intrări deschise; pierderea la stop {min(xs):.3f}–{max(xs):.3f} × riscul "
       f"declarat (≤ 1% din cont)")


def test_riskgate():
    s = {"max_pozitii": 10, "levier_global": 3, "risc_pe_tranzactie_pct": 1.0, "stop_zilnic_pct": 3.0, "stop_total_pct": 10.0}
    g = RiskGate(s, EQ, EQ, EQ)
    u0, lev, sd = g.size("Z", 100.0, 0.01, 50, {}, None, 1)
    assert abs(u0 * 100.0 * sd - 100.0) < 1e-6, u0  # fără cost: exact ca înainte (laboratorul și celelalte apeluri)
    u1, _, sd1 = g.size("Z", 100.0, 0.01, 50, {}, None, 1, cost_frac=0.0075)
    assert sd1 == sd and abs(u1 * 100.0 * (sd + 0.0075) - 100.0) < 1e-6, (u1, u0)
    u2, _, _ = g.size("Z", 100.0, 0.01, 50, {}, None, 1, cost_frac=float("nan"))
    assert abs(u2 - u0) < 1e-12  # cost necunoscut: ca înainte, nu blochează intrarea
    # bugetul zilei și refuzurile nu se schimbă: același risc în USD, doar mai puține unități
    near = {"B": {"side": 1, "risk_usd": 295.0, "notional": 1000}}
    assert g.size("Z", 100.0, 0.01, 50, near, None, 1)[0] == g.size("Z", 100.0, 0.01, 50, near, None, 1, cost_frac=0.0075)[0] == 0
    ok(f"RiskGate: fără cost aceleași unități ({u0:.2f}); cu 75 pb cost {u1:.2f} unități, pierderea la stop = 100 USD; "
       f"refuzurile de buget neschimbate")


if __name__ == "__main__":
    try:
        test_invatare_natgas()
        test_peste_prag()
        test_riskgate()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
