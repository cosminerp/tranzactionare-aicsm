"""[AI] 02 — scorul economic: câștigul net așteptat în pb (E_net) pentru LONG și SHORT, după comision, alunecare,
spread la intrare + spread estimat la ieșire și funding (protocol, „Scorul economic”; B01, B12). Intrările se
finanțează în ordinea E_net, fără să se elimine vreun candidat. Pe 7.12.2026 (21 de bare, 2.885 de semnale pe piețe
lichide): top 10/bară după E_net +21,2 pb net/poziție, după tăria semnalului -46,5 pb. Rulează: python tests/test_ai_02.py"""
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

TMP = tempfile.mkdtemp(prefix="pariuai_ai02_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import config  # noqa: E402
from pariuai import engine as engine_mod  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def test_formula():
    from pariuai import cost
    # exemplul din protocol: spread stabil 20 pb, 5 pb comision + 3 pb alunecare pe sens -> 36 pb dus-întors;
    # funding +1 pb/oră ținut 6 ore: LONG plătește 6 pb, SHORT încasează 6 pb
    d = pd.DataFrame({"symbol": ["A/USD:USD", "B/USD:USD"], "semnal": [-0.3, 0.2], "miscare_asteptata": [0.01, 0.002]})
    tick = {"A/USD:USD": {"spread": 0.0020, "funding": 0.0001}, "B/USD:USD": {"spread": 0.0004, "funding": None}}
    out = cost.scor_economic(d, tick, {"A/USD:USD": 0.0020, "B/USD:USD": 0.0010}, 6)
    a, b = out.iloc[0], out.iloc[1]
    assert abs(a["cost_pb"] - 36.0) < 1e-6, a["cost_pb"]
    assert abs(a["e_short_pb"] - (100 - 36 + 6)) < 1e-6, a["e_short_pb"]
    assert abs(a["e_long_pb"] - (-100 - 36 - 6)) < 1e-6, a["e_long_pb"]
    assert abs(a["e_net_pb"] - a["e_short_pb"]) < 1e-9  # semnal SHORT -> câștigul pe SHORT
    # B: spread 4 pb acum, 10 pb estimat la ieșire -> 16 + 7 = 23 pb; mișcare +20 pb -> LONG -3 pb
    assert abs(b["cost_pb"] - 23.0) < 1e-6 and abs(b["e_net_pb"] - (-3.0)) < 1e-6, (b["cost_pb"], b["e_net_pb"])
    assert list(out["symbol"]) == list(d["symbol"]) and len(out) == len(d)  # măsură, nu filtru: nu reordonează
    ok("formula: 36 pb dus-întors la spread 20 pb (exemplul din protocol), funding ±6 pb pe 6 ore, E_net pe direcția semnalului")
    # spreadul la ieșire: mediana TRECUTĂ; o cotație de după momentul deciziei nu contează
    ist = pd.DataFrame({"ts": [1, 2, 3, 99], "symbol": ["A"] * 4, "spread": [0.001, 0.003, 0.002, 0.5]})
    so = cost.spread_iesire(ist, pana_la=3)
    assert abs(so["A"] - 0.002) < 1e-12, so
    assert cost.spread_iesire(pd.DataFrame(columns=["ts", "symbol", "spread"]), 5) == {}
    ok("spreadul estimat la ieșire = mediana cotațiilor trecute (fără viitor); fără istoric -> spreadul de acum")


def _engine():
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15, "pornit": True,
                 "mod": "simulare", "notificari": False, "acoperire_btc": False})
    ex = SyntheticExchange(n_crypto=8, n_stocks=2, bars=1300, seed=5)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "ai02.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name("sim_ai02.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name("stare_ai02.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name("lab_ai02.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    return eng, ex


def test_engine_order():
    eng, ex = _engine()
    eng.tick()
    for _ in range(2):
        ex.advance(1); eng.tick(); eng.on_bar()
    dec = eng.decisions
    assert dec is not None and len(dec) >= 5, len(dec)
    for col in ("cost_pb", "e_long_pb", "e_short_pb", "e_net_pb"):
        assert col in dec.columns and dec[col].notna().all(), col
    assert (dec["cost_pb"] >= 16.0 - 1e-9).all(), dec["cost_pb"].min()  # cel puțin comision + alunecare dus-întors
    snap = eng.snapshot()
    opp = snap.get("oportunitati") or next((v for v in snap.values() if isinstance(v, list) and v and
                                            isinstance(v[0], dict) and "e_net_pb" in v[0]), [])
    assert opp and "e_net_pb" in opp[0], list(snap)[:20]
    ok(f"motorul: toate cele {len(dec)} decizii au cost_pb și E_net LONG/SHORT; apar și în panou")
    # ordinea intrărilor: A are semnalul mai tare, B câștigul net mai mare -> B se finanțează primul; amândouă rămân
    free = [s for s in dec["symbol"] if s not in eng.broker.positions][:2]
    assert len(free) == 2, free
    base = dec[dec["symbol"].isin(free)].set_index("symbol").loc[free].reset_index()
    base["semnal"] = [0.9, 0.5]
    base["consens"] = 5
    base["miscare_asteptata"] = 0.08
    base["e_net_pb"] = [10.0, 80.0]
    eng.s = dict(eng.s, piramidare=False, prag_semnal=0.15, consens_min=2, cost_x=2.0, pornit=True)
    eng.meta.size_multiplier = lambda rows: np.ones(len(rows))
    seen = []
    orig = engine_mod.RiskGate.size

    def spy(self, sym, *a, **k):
        seen.append(sym)
        return 0, "test: fără deschidere"
    engine_mod.RiskGate.size = spy
    try:
        eng.trade(base, eng._cache["candles"])
    finally:
        engine_mod.RiskGate.size = orig
    assert seen == [free[1], free[0]], (seen, free)
    assert eng.funnel.get("acopera_costurile") == 2 and eng.funnel.get("ordine"), eng.funnel
    ok(f"ordinea intrărilor după E_net: {free[1].split('/')[0]} (80 pb) înaintea lui {free[0].split('/')[0]} "
       "(semnal mai tare, 10 pb); niciun candidat eliminat")


if __name__ == "__main__":
    try:
        test_formula()
        test_engine_order()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
