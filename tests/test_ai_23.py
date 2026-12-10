import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[AI] 23 — R2 (Cosmin, 9.12): „Rețeaua intră în decizii când cifrele o arată”, întâi în tranzacțiile de învățare.
Pe fiecare bară, pe ACELEAȘI piețe eligibile ca intrarea de învățare (spread < 1%, volum ≥ 250k USD, fără poziție),
se salvează ce ar alege E_net și ce ar alege rețeaua, pe fiecare latură (`retea_invatare`). După 6 h, poarta le compară
pe mijlocul cotației, după cost. Rețeaua alege piața intrărilor de învățare numai cu ≥ 48 de bare verificate și t ajustat
(suprapunere 6 h) ≥ 2; latura rămâne cea din U1, numărul intrărilor nu se schimbă. Pe 61 de bare live (6–9.12):
E_net LONG +16,8 / SHORT +81,1 pb, rețeaua −39,2 / −212,9 pb, deci azi poarta rămâne închisă.
Rulează: python tests/test_ai_23.py"""
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_ai23_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import brain as brain_mod  # noqa: E402
from pariuai import config  # noqa: E402
from pariuai import engine as engine_mod  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
ETICHETA = getattr(engine_mod, "ETICHETA_INVATARE", "[învățare]")


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _r2():
    lipsa = [n for n in ("inregistreaza_umbra_retea", "poarta_retea", "retea_predictii", "ordine_retea")
             if not hasattr(brain_mod, n)]
    assert not lipsa, f"lipsește R2 (rețeaua față de E_net la intrările de învățare): {lipsa}"


def _piata(store, n_bare, n_piete, informativa, t0, seed=3):
    """Prețuri pe mijloc (spread_istoric) și mark (inregistrari) pentru n_bare + 7 bare; întoarce randamentele pe 6 h."""
    rng = np.random.default_rng(seed)
    syms = [f"P{i:02d}/USD:USD" for i in range(n_piete)]
    T = n_bare + 7
    lr = rng.normal(0, 0.01, (T, n_piete))
    px = 100 * np.exp(np.cumsum(lr, axis=0))
    rows_si, rows_ir = [], []
    for k in range(T):
        ts = t0 + k * H
        for j, s in enumerate(syms):
            m = float(px[k, j])
            rows_si.append((s, ts, m * (1 - 0.0005), m * (1 + 0.0005), 0.001))
            rows_ir.append((ts, s, m * 1.01, m, 0.001, 0.0, 0.0, 1e6))   # last deliberat greșit: nu se folosește
    store.execute("CREATE TABLE IF NOT EXISTS spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, "
                  "PRIMARY KEY (symbol, ts))")
    store.executemany("INSERT OR REPLACE INTO spread_istoric VALUES (?,?,?,?,?)", rows_si)
    store.executemany("INSERT INTO inregistrari (ts, symbol, last, mark, spread, funding, oi, vol24) VALUES (?,?,?,?,?,?,?,?)",
                      rows_ir)
    fwd = np.log(px[6:] / px[:-6])   # randamentul pe 6 h de la bara k
    for k in range(n_bare):
        ts = t0 + k * H
        rel = fwd[k] - np.median(fwd[k])
        pred = rel if informativa > 0 else (-rel if informativa < 0 else rng.normal(0, 1, n_piete))
        el = rng.normal(-20, 5, n_piete)   # E_net la întâmplare față de viitor
        d = pd.DataFrame({"symbol": syms, "e_long_pb": el, "e_short_pb": -40 - el, "_sp": 0.001})
        brain_mod.inregistreaza_umbra_retea(store, ts, d, dict(zip(syms, pred)))
    return syms, fwd


def test_umbra_si_poarta():
    _r2()
    t0 = 1_796_000_000_000 // H * H
    st = Store(os.path.join(TMP, "u1.db"))
    syms, fwd = _piata(st, 60, 14, +1, t0)
    n = st.query("SELECT COUNT(*), COUNT(DISTINCT ts) FROM retea_invatare")[0]
    assert n == (60 * 4, 60), n
    # o dată pe bară: a doua scriere pe aceeași bară nu schimbă nimic
    d = pd.DataFrame({"symbol": syms, "e_long_pb": 0.0, "e_short_pb": 0.0, "_sp": 0.001})
    brain_mod.inregistreaza_umbra_retea(st, t0, d, {s: 1.0 for s in syms})
    assert st.query("SELECT COUNT(*) FROM retea_invatare")[0][0] == 240
    acum = t0 + 66 * H
    p = brain_mod.poarta_retea(st, acum)
    assert p["bare"] == 60 and p["deschisa"], p
    assert p["net_retea_pb"] > p["net_e_net_pb"] and p["t_ajustat"] >= 2, p
    # verificarea pe mijloc, nu pe mark (mark = mijloc; last e greșit cu 1% și nu intră nicăieri)
    q = st.df("SELECT ts, latura, symbol, spread FROM retea_invatare WHERE sursa = 'retea' AND latura = 1 ORDER BY ts")
    j = [syms.index(s) for s in q["symbol"]]
    asteptat = np.mean([np.expm1(fwd[k, jj]) * 1e4 - 16 - 10 for k, jj in enumerate(j)])
    assert abs(p["pe_latura"]["long"]["retea_pb"] - asteptat) < 0.06, (p["pe_latura"], asteptat)
    ok(f"rețea informativă, 60 de bare: rețeaua {p['net_retea_pb']:+.1f} pb față de E_net {p['net_e_net_pb']:+.1f} pb "
       f"(t {p['t_ajustat']:.1f}) -> poarta deschisă; netul pe mijloc după 16 pb + spread, exact")
    # fără viitor: cu „acum” la 40 de bare, doar barele cu ts + 6 h ≤ acum (35), deci închisă
    p40 = brain_mod.poarta_retea(st, t0 + 40 * H)
    assert p40["bare"] == 35 and not p40["deschisa"], p40
    ok("fără viitor: la 40 de bare intră doar cele 35 verificate (ts + 6 h ≤ acum); sub 48 -> închisă")
    # rețea inversată (ca live pe 6–9.12) sau la întâmplare: închisă
    for inf, nume in ((-1, "inversată"), (0, "la întâmplare")):
        s2 = Store(os.path.join(TMP, f"u{inf + 5}.db"))
        _piata(s2, 60, 14, inf, t0, seed=4)
        p2 = brain_mod.poarta_retea(s2, acum)
        assert p2["bare"] == 60 and not p2["deschisa"], (nume, p2)
    ok("rețea inversată sau la întâmplare, 60 de bare: poarta rămâne închisă")
    # sub 10 piețe cu prezicere: nu se compară
    s3 = Store(os.path.join(TMP, "u9.db"))
    d = pd.DataFrame({"symbol": syms[:9], "e_long_pb": 1.0, "e_short_pb": 1.0, "_sp": 0.001})
    assert brain_mod.inregistreaza_umbra_retea(s3, t0, d, {s: 0.1 for s in syms}) == 0
    ok("sub 10 piețe eligibile cu prezicere: nimic salvat")


def _engine():
    from pariuai.engine import Engine
    from pariuai.exchange import SyntheticExchange
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 10, "prag_semnal": 0.99, "pornit": True,
                 "mod": "simulare", "notificari": False, "acoperire_btc": False, "piramidare": False})
    ex = SyntheticExchange(n_crypto=16, n_stocks=2, bars=1300, seed=11)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "ai23.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name("sim_ai23.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name("stare_ai23.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name("lab_ai23.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    return eng, ex


def _invatare(eng):
    return {s: p for s, p in eng.broker.positions.items() if str(p.get("why") or "").startswith(ETICHETA)}


def test_motor():
    _r2()
    eng, ex = _engine()
    eng.tick()
    for _ in range(2):
        ex.advance(1); eng.tick(); eng.on_bar()
    dec = eng.decisions
    assert dec is not None and len(dec) >= 12, "prea puține decizii"
    newest = int(pd.to_numeric(dec["ts"]).max())
    # închidem intrarea de învățare deja deschisă ca să pornim de la zero
    for s in list(_invatare(eng)):
        eng.broker.positions.pop(s, None)
    eng.store.execute("DELETE FROM trades")
    cand = eng._cache["candles"]
    elig = eng._eligibile_invatare(dec, cand)
    assert len(elig) >= 10, f"prea puține piețe eligibile: {len(elig)}"
    # prezicerea rețelei: alte piețe decât cele alese de E_net sunt sus (C) și jos (D), ca alegerile să difere
    el = elig.set_index("symbol")["e_long_pb"].astype(float)
    es = elig.set_index("symbol")["e_short_pb"].astype(float)
    A, B = el.idxmax(), es.idxmax()
    rest = [x for x in elig["symbol"] if x not in (A, B)]
    C, D = rest[-1], rest[0]
    pred = {x: 0.01 * (i % 5 - 2) for i, x in enumerate(elig["symbol"])}
    pred.update({A: 0.0, B: 0.0, C: 0.9, D: -0.9})
    eng.store.execute("CREATE TABLE IF NOT EXISTS neuronal_pred (ts INTEGER, symbol TEXT, pred REAL, realizat REAL, "
                      "PRIMARY KEY (ts, symbol))")
    eng.store.executemany("INSERT OR REPLACE INTO neuronal_pred (ts, symbol, pred) VALUES (?,?,?)",
                          [(newest - H, s, p) for s, p in pred.items()]
                          + [(newest + H, s, -p) for s, p in pred.items()])   # una din viitor: nu are voie să fie folosită
    n = eng._umbra_retea(dec, cand, newest)
    rows = eng.store.df("SELECT latura, sursa, symbol, eligibile FROM retea_invatare WHERE ts = ?", (newest,))
    assert n == 4 and len(rows) == 4 and set(rows["eligibile"]) == {len(elig)}, rows
    g = rows.set_index(["latura", "sursa"])["symbol"]
    assert g[(1, "e_net")] == A and g[(1, "retea")] == C, g
    assert g[(-1, "e_net")] == B and g[(-1, "retea")] == D, g
    ok(f"umbra pe bară: pe aceleași {len(elig)} piețe eligibile, LONG E_net {A.split('/')[0]} / rețea {C.split('/')[0]}, "
       f"SHORT E_net {B.split('/')[0]} / rețea {D.split('/')[0]}; prezicerea din viitor (bara + 1 h, inversată) ignorată")
    gate = eng._risk_gate()
    maxlev = {m["symbol"]: m["max_levier"] for m in eng.markets}
    # poarta închisă: exact ca până acum (E_net maxim pe latura din U1)
    eng.brain.retea_poarta = {"deschisa": False, "bare": 12}
    f = {}
    assert eng._intrare_invatare(dec, cand, gate, maxlev, f, hedge=False) == 1, f
    inv = _invatare(eng)
    (s1, p1), = inv.items()
    col = "e_long_pb" if p1["side"] > 0 else "e_short_pb"
    assert abs(float(elig.set_index("symbol").loc[s1, col]) - float(elig[col].max())) < 1e-9
    assert "aleasă de rețea" not in p1["why"] and "E_net" in p1["why"], p1["why"]
    ok(f"poarta închisă: intrarea de învățare rămâne pe E_net maxim ({s1.split('/')[0]} "
       f"{'LONG' if p1['side'] > 0 else 'SHORT'}), ca înainte")
    # poarta deschisă: aceeași latură din U1 (cealaltă acum), piața aleasă de rețea
    eng.broker.positions.pop(s1, None)
    eng.store.execute("UPDATE trades SET entry_ts = entry_ts - ?", (4 * H,))
    eng.brain.retea_poarta = {"deschisa": True, "bare": 60, "dif_pb": 12.5, "t_ajustat": 2.4}
    assert {C, D} <= set(eng._eligibile_invatare(dec, cand)["symbol"])
    f = {}
    assert eng._intrare_invatare(dec, cand, gate, maxlev, f, hedge=False) == 1, f
    inv = _invatare(eng)
    (s2, p2), = inv.items()
    assert p2["side"] == -p1["side"], "latura trebuie să rămână cea din U1 (alternată)"
    assert s2 == (C if p2["side"] > 0 else D), (s2, C, D, p2["side"])   # prezicerea maximă (LONG) / minimă (SHORT)
    assert "aleasă de rețea" in p2["why"] and "E_net" in p2["why"] and p2["why"].startswith(ETICHETA), p2["why"]
    ok(f"poarta deschisă: aceeași latură din U1, piața aleasă de rețea ({s2.split('/')[0]}), "
       f"o singură intrare (numărul nu se schimbă), marcată în why")
    st = eng.brain.status()
    assert "retea_invatare" in st, list(st)
    ok("în status: creier.retea_invatare (bare, net E_net / rețea, diferența, t, poarta)")


if __name__ == "__main__":
    try:
        for name, fn in list(globals().items()):
            if name.startswith("test_") and callable(fn):
                fn()
        print(f"\nToate verificările au trecut ({len(PASSED)}).")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
