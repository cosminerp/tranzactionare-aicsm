import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[AI] 17 — U1 (P-URGENT, Cosmin 8.12): tranzacții zilnice în contul principal, doar în simulare. Când nicio candidată
nu trece pragul, intră cea mai bună piață după E_net (măsurat de la mijlocul cotației), pe piețe lichide (spread < 1%,
volum ≥ 250k USD), alternând LONG și SHORT, cel mult una la 3 ore și până la 8 intrări pe 24 h, cu 25% din riscul
normal (limitele lui Cosmin neschimbate). Marcate „[învățare]” în `why`; ies la stop sau după orizontul de 6 bare.
Pe 6.12 19:00 → 8.12 12:00: 0 intrări din 7.12 08:00; regula, reluată pe aceleași 42 de bare: 8 intrări/zi, 4 LONG +
4 SHORT. Rulează: python tests/test_ai_17.py"""
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_ai17_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402

from pariuai import config  # noqa: E402
from pariuai import engine as engine_mod  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
ETICHETA = getattr(engine_mod, "ETICHETA_INVATARE", "[învățare]")


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _engine():
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 10, "prag_semnal": 0.99, "pornit": True,
                 "mod": "simulare", "notificari": False, "acoperire_btc": False, "piramidare": False})
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1300, seed=11)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "ai17.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name("sim_ai17.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name("stare_ai17.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name("lab_ai17.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    return eng, ex


def _invatare(eng):
    return {s: p for s, p in eng.broker.positions.items() if str(p.get("why") or "").startswith(ETICHETA)}


def _muta_inapoi(eng, ore):
    """Mută toate intrările din registru cu `ore` în urmă (ca și cum ar fi trecut timpul)."""
    eng.store.execute("UPDATE trades SET entry_ts = entry_ts - ?", (int(ore * H),))
    for p in eng.broker.positions.values():
        p["entry_ts"] -= int(ore * H)


def test_intrare_si_ritm():
    eng, ex = _engine()
    eng.tick()
    for _ in range(2):
        ex.advance(1); eng.tick(); eng.on_bar()
    dec = eng.decisions
    assert dec is not None and len(dec) >= 6 and float(dec["semnal"].abs().max()) < 0.99, "pragul de test nu e atins"
    inv = _invatare(eng)
    assert len(inv) == 1, f"lipsește intrarea de învățare (U1): poziții {list(eng.broker.positions)}, " \
                          f"pâlnia {eng.funnel}"
    sym, p = next(iter(inv.items()))
    eq = 10000.0
    assert 0 < p["risk_usd"] <= eq * 0.0025 * 1.0001, p["risk_usd"]  # 25% din riscul de 1%
    row = eng.store.query("SELECT side, why, mode FROM trades WHERE symbol = ?", (sym,))[-1]
    assert row[1].startswith(ETICHETA) and row[2] == "simulare" and "E_net" in row[1], row
    r = dec.set_index("symbol").loc[sym]
    side1 = p["side"]
    col = "e_long_pb" if side1 > 0 else "e_short_pb"
    # la egalitate (0 LONG, 0 SHORT în 24 h) latura e cea cu E_net maxim; piața e cea mai bună pe latura ei
    best_side = 1 if dec["e_long_pb"].max() >= dec["e_short_pb"].max() else -1
    assert side1 == best_side, (side1, best_side)
    assert abs(float(r[col]) - float(dec[col].max())) < 1e-9, (float(r[col]), float(dec[col].max()))
    ok(f"nimic peste prag -> o intrare de învățare: {sym.split('/')[0]} {'LONG' if side1 > 0 else 'SHORT'}, "
       f"E_net maxim pe latura ei ({float(r[col]):+.1f} pb), risc {p['risk_usd']:.2f} USD ≤ 0,25%, marcată în registru")
    # a doua bară, la o oră: nu încă (cel mult una la 3 ore)
    n0 = len(eng.broker.positions)
    eng.trade(dec, eng._cache["candles"])
    assert len(eng.broker.positions) == n0 and f"{engine_mod.INVATARE_PAS_ORE} h" in str(eng.funnel.get("invatare")), eng.funnel
    # după 3 ore: a doua intrare, pe cealaltă latură (LONG și SHORT, nu doar direcția modelului)
    _muta_inapoi(eng, 3)
    eng.trade(dec, eng._cache["candles"])
    inv = _invatare(eng)
    assert len(inv) == 2, (list(inv), eng.funnel)
    sym2 = [s for s in inv if s != sym][0]
    assert inv[sym2]["side"] == -side1, (inv[sym2]["side"], side1)
    ok(f"ritmul: nimic la 1 h după prima; la 3 h a doua, pe latura opusă ({sym2.split('/')[0]} "
       f"{'LONG' if -side1 > 0 else 'SHORT'})")
    # ținta pe 24 h: cu 8 intrări în ultimele 24 h nu mai intră nimic
    _muta_inapoi(eng, 3)
    now = int(time.time() * 1000)
    for i in range(engine_mod.INVATARE_TINTA_ZI - 2):
        eng.store.execute("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, mode, why) "
                          "VALUES (?,?,?,?,?,?,?,?,?)", ("X/USD:USD", "long", 1, 1, now - 5 * H - i * 60_000, 1, 0.9, "simulare",
                                                          "LONG (crește): test"))
    n0 = len(eng.broker.positions)
    eng.trade(dec, eng._cache["candles"])
    assert len(eng.broker.positions) == n0 and "ținta" in str(eng.funnel.get("invatare")), eng.funnel
    ok("ținta: cu 8 intrări în ultimele 24 h (inclusiv cele peste prag) nu mai intră nimic")
    # mod real: nimic, niciodată
    eng.store.execute("DELETE FROM trades WHERE symbol = 'X/USD:USD'")
    _muta_inapoi(eng, 24)
    gate = eng._risk_gate()
    maxlev = {m["symbol"]: m["max_levier"] for m in eng.markets}
    s_sim = eng.s
    eng.s = dict(s_sim, mod="real")
    f = {}
    n0 = len(eng.broker.positions)
    assert eng._intrare_invatare(dec, eng._cache["candles"], gate, maxlev, f) == 0 and len(eng.broker.positions) == n0
    eng.s = s_sim
    ok("mod real: nicio intrare de învățare (doar simularea)")
    return eng, dec


def test_iesire(eng, dec):
    # poziția de învățare: nu iese la „schimbare direcție”; iese după 6 bare. Una normală, la fel de veche, rămâne (24 h).
    inv = _invatare(eng)
    sym = sorted(inv)[0]
    side = inv[sym]["side"]
    altul = [s for s in dec["symbol"] if s not in eng.broker.positions][0]
    eng.broker.open(altul, 1, 1.0, float(eng.prices.get(altul) or 1.0), 0.0001, 1, "LONG (crește): test", 1.0)
    now = int(time.time() * 1000)
    for s_ in eng.broker.positions:
        eng.broker.positions[s_]["entry_ts"] = now - 2 * H
    d2 = dec.copy()
    d2.loc[d2["symbol"] == sym, "semnal"] = -0.9 * side
    eng.s = dict(eng.s, prag_semnal=0.99)
    eng.trade(d2, eng._cache["candles"])
    assert sym in eng.broker.positions, "învățarea a ieșit la schimbare direcție"
    for s_ in eng.broker.positions:
        eng.broker.positions[s_]["entry_ts"] = now - int(6.5 * H)
    eng.fast_test = False
    try:
        eng.trade(dec, eng._cache["candles"])
    finally:
        eng.fast_test = True
    assert sym not in eng.broker.positions, "învățarea nu a ieșit după 6 bare"
    assert altul in eng.broker.positions, "poziția normală a ieșit înainte de 24 h"
    reason = eng.store.query("SELECT reason FROM trades WHERE symbol = ? AND exit_ts IS NOT NULL", (sym,))
    assert reason and reason[-1][0] == "timp expirat", reason
    ok("ieșirea: învățarea nu iese la schimbare direcție (semnal opus 0,9), iese după 6 bare; cea normală rămâne")


def test_peste_prag_fara_invatare():
    eng, ex = _engine()
    eng.tick()
    for _ in range(2):
        ex.advance(1); eng.tick(); eng.on_bar()
    for s_ in list(eng.broker.positions):
        eng.broker.close(s_, float(eng.prices.get(s_) or eng.broker.positions[s_]["entry"]), "test")
    eng.store.execute("DELETE FROM trades")
    dec = eng.decisions
    free = list(dec["symbol"][:2])
    base = dec[dec["symbol"].isin(free)].copy()
    base["semnal"] = [0.9, 0.5]
    base["consens"] = 5
    base["miscare_asteptata"] = 0.08
    eng.s = dict(eng.s, prag_semnal=0.15, consens_min=2, cost_x=2.0)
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
    assert sorted(seen) == sorted(free) and not _invatare(eng), (seen, free)
    ok("cu candidate peste prag nu se adaugă nicio intrare de învățare (doar cele 2 candidate ajung la risc)")


if __name__ == "__main__":
    try:
        e, d = test_intrare_si_ritm()
        test_iesire(e, d)
        test_peste_prag_fara_invatare()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
