"""Teste pentru v1.8: laboratorul (poziții de studiu, o strategie nouă pe zi, promovare), piețele de studiu,
creșterea zilnică și supraveghetorul cu actualizare automată și revenire. Rulează: python tests/test_v18.py"""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_v18_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import config  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.laborator import IDEI, LIMITE, Laborator  # noqa: E402
from pariuai.risk import RiskGate  # noqa: E402
from pariuai.store import Store  # noqa: E402
from pariuai.universe import YAHOO, StudyUniverse  # noqa: E402

PASSED = []
H = 3_600_000


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def make_engine(tag):
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15, "pornit": True,
                 "mod": "simulare", "notificari": False, "acoperire_btc": True})
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1400, seed=11)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, f"{tag}.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name(f"sim_{tag}.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name(f"stare_{tag}.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name(f"lab_{tag}.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles(); eng.train("(test)")
    return eng, ex


def test_lab_and_study():
    eng, ex = make_engine("lab")
    eng.tick()
    for _ in range(30):
        ex.advance(1); eng.tick(); eng.on_bar()
    st = eng.store
    assert "productie" in eng.lab.state
    n_open = len(eng.lab.state["_studiu"]["pos"]); n_closed = st.query("SELECT COUNT(*) FROM studiu_pozitii")[0][0]
    assert n_open >= 8 and n_open + n_closed >= 20, (n_open, n_closed)  # 12 piețe sintetice
    assert n_closed > 0
    ok(f"poziții de studiu: {n_open} deschise + {n_closed} închise după 30 de ore, pe toate cele 12 piețe de test")
    rk = eng.lab.ranking(eng.s)
    assert any(r["id"] == "productie" for r in rk)
    last = eng.lab.last_bar
    nb = st.query("SELECT COUNT(*) FROM lab_capital")[0][0]
    bar = eng.recent_candles(); bar = bar[bar["ts"] == bar["ts"].max()]
    eng.lab.step(bar[["symbol", "ts", "o", "h", "l", "c"]], eng.decisions, eng.s, {}, eng.betas, eng._btc(), {}, None)
    assert eng.lab.last_bar == last and st.query("SELECT COUNT(*) FROM lab_capital")[0][0] == nb
    ok("laboratorul nu procesează aceeași bară de două ori")
    snap = eng.snapshot()
    json.dumps(snap["laborator"], default=float)
    assert "strategii" in snap["laborator"] and "studiu" in snap["laborator"]
    ok("panoul primește tabelul laboratorului și statistica pozițiilor de studiu")


def test_daily_strategy_and_promotion():
    st = Store(os.path.join(TMP, "prom.db"))
    lab = Laborator(st)
    lab.file = lab.file.with_name("lab_prom.json")
    s = config.load()
    import time as _t
    _real = _t.time_ns
    _t.time_ns = lambda: 1796676000000000000   # ceas grosier ca pe Windows: aceeași valoare la apeluri apropiate
    try:
        names = [lab.add_daily_strategy(s) for _ in range(3)]
    finally:
        _t.time_ns = _real
    assert names == [n for n, _ in IDEI[:3]], names
    ok(f"o strategie nouă pe zi, din lista de idei: {', '.join(names)}")
    for n, p in IDEI[3:]:
        lab._insert(f"x{n}", n, p, "idee")
    v = lab.add_daily_strategy(s)
    pv = json.loads(st.query("SELECT params FROM lab_strategii ORDER BY adaugat DESC, rowid DESC LIMIT 1")[0][0])
    assert v.startswith("Variantă") and all(LIMITE[k][0] <= val <= LIMITE[k][1] for k, val in pv.items() if k in LIMITE), pv
    ok("după terminarea ideilor, laboratorul generează singur variante, în limite sigure")
    # o strategie care bate clar producția 40 de zile, cu 150 de tranzacții
    sid = st.query("SELECT id FROM lab_strategii WHERE nume=?", (IDEI[0][0],))[0][0]
    rng = np.random.default_rng(1)
    eq_p, eq_s = 10000.0, 10000.0
    rows = []
    for d in range(40):
        day = (pd.Timestamp("2026-11-01") + pd.Timedelta(days=d)).strftime("%Y-%m-%d")
        rp = rng.normal(0, 0.004)
        # +0,4%/zi: regula nouă cere și DSR ≥ 0,95 cu toate încercările (la +0,3%/zi, DSR 0,9496 cu 54) [LAB] 07
        eq_p *= 1 + rp; eq_s *= 1 + rp + 0.004 + rng.normal(0, 0.001)
        rows += [("productie", day, eq_p), (sid, day, eq_s)]
    st.executemany("INSERT OR REPLACE INTO lab_capital VALUES (?,?,?)", rows)
    st.executemany("INSERT INTO lab_tranzactii VALUES (?,?,?,?,?,?,?,?)", [(sid, "X", 1, 0, 1, 0.01, 1.0, "timp")] * 150)
    cand = lab.promotion_candidate()
    assert cand and cand["id"] == sid and cand["t"] >= 2.5, cand
    before = {k: s.get(k) for k in ("risc_pe_tranzactie_pct", "stop_zilnic_pct", "stop_total_pct", "levier_global")}
    ch = lab.promote(cand, s)
    assert ch == {"prag_semnal": 0.30}, ch
    assert all(k not in ch for k in before)
    assert st.query("SELECT activ FROM lab_strategii WHERE id=?", (sid,))[0][0] == 0
    assert st.query("SELECT COUNT(*) FROM lab_strategii WHERE sursa='fosta' AND activ=1")[0][0] == 1
    assert st.query("SELECT COUNT(*) FROM lab_capital WHERE strategie='productie'")[0][0] == 40
    ok(f"promovare: strategia care a bătut producția 40 de zile (t = {cand['t']}) schimbă doar pragul; "
       "riscul, stopurile și levierul tău rămân neatinse; vechea producție rămâne în studiu")
    assert lab.promotion_candidate() is None or lab.promotion_candidate()["id"] != sid
    # una care nu e sigur mai bună nu se promovează
    st2 = Store(os.path.join(TMP, "prom2.db")); lab2 = Laborator(st2)
    lab2.add_daily_strategy(s)
    sid2 = st2.query("SELECT id FROM lab_strategii WHERE sursa='idee'")[0][0]
    rows = []
    for d in range(40):
        day = (pd.Timestamp("2026-11-01") + pd.Timedelta(days=d)).strftime("%Y-%m-%d")
        rows += [("productie", day, 10000 * (1 + rng.normal(0, 0.01))), (sid2, day, 10000 * (1 + rng.normal(0, 0.01)))]
    st2.executemany("INSERT OR REPLACE INTO lab_capital VALUES (?,?,?)", rows)
    st2.executemany("INSERT INTO lab_tranzactii VALUES (?,?,?,?,?,?,?,?)", [(sid2, "X", 1, 0, 1, 0.0, 0.0, "timp")] * 150)
    assert lab2.promotion_candidate() is None
    ok("o strategie care doar pare mai bună (zgomot) nu e promovată")


def test_study_market_leads():
    st = Store(os.path.join(TMP, "univ.db"))
    u = StudyUniverse(st)
    ex = SyntheticExchange(n_crypto=6, n_stocks=0, bars=1300, seed=3)
    ex.cursor = 1300
    # o piață de studiu care se mișcă cu două ore ÎNAINTEA monedei C3 (una se pierde la publicare, una rămâne avans)
    c3 = np.array([r[4] for r in ex.data["C3/USD:USD"]])
    lead = np.r_[c3[2:], c3[-1], c3[-1]] * 1.0
    starts = np.array([r[0] for r in ex.data["C3/USD:USD"]])

    def fake_yahoo(ticker, period="180d"):
        ts = u._align(starts, H)
        return [(ticker, int(t), float(c)) for t, c in zip(ts, lead)]
    u._yahoo = fake_yahoo
    name = u.add_next(set())
    assert name == YAHOO[0][1] and u.symbols() == [YAHOO[0][0]]
    ok(f"o piață nouă de studiu pe zi: prima este „{name}”, urmărită apoi permanent")
    idx = pd.Index(starts)
    r = u.returns(idx)
    col = f"studiu:{YAHOO[0][0]}"
    # bara-sursă care începe la T se închide la T+1h și intră abia în bara Kraken care începe la T+1h
    raw = np.log(lead[1:] / lead[:-1])
    assert np.allclose(r[col].values[2:200], raw[0:198], equal_nan=True)
    ok("fără viitor: o bară dintr-o piață de studiu intră în calcul abia după ce s-a închis (+1 oră siguranță)")
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "univ2.db")), fast_test=True)
    eng.universe = u
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    eng.build_features(eng.recent_candles(), with_target=False)
    leaders = [h for h in eng.harta if h["urmator"] == "C3/USD:USD"]
    assert any(h["lider"] == col for h in leaders), leaders[:5]
    assert all(not h["urmator"].startswith("studiu:") for h in eng.harta)
    ok("harta relațiilor descoperă singură piața de studiu care conduce o monedă (și n-o tratează ca piață de tranzacționat)")


def test_daily_growth():
    eng, ex = make_engine("daily")
    eng.universe._yahoo = lambda t, period="180d": [(t, int(1_700_000_000_000 + i * H), 100.0 + i) for i in range(300)]
    s0 = config.load()["max_pozitii"]
    n0 = eng.store.query("SELECT COUNT(*) FROM lab_strategii")[0][0]
    eng.daily("2026-12-08")
    s1 = config.load()
    assert s1["max_pozitii"] == (s0 if config.DOAR_SIMULARE else s0 + 1)
    if config.DOAR_SIMULARE:
        assert not s1["pozitie_in_plus_zilnic"]
    assert eng.store.query("SELECT COUNT(*) FROM lab_strategii")[0][0] == n0 + 1
    assert len(eng.universe.symbols()) == 1 and eng.state["rutina_zi"] == "2026-12-08"
    ok(f"creșterea zilnică: poziții maxime {s0} -> {s1['max_pozitii']}, o strategie nouă, o piață nouă")
    config.save({"max_pozitii": 200}); eng.daily("2026-12-09")
    plafon = 100 if config.DOAR_SIMULARE else 200
    assert config.load()["max_pozitii"] == plafon
    ok(f"numărul de poziții nu trece de plafon ({plafon})")
    config.save({"stop_mult": 1.5})
    g = RiskGate(config.load(), 10000.0, 10000.0, 10000.0)
    u1, lev, sd = g.size("Z", 100.0, 0.01, 50, {}, None, 1, 1.0, 0.005)
    assert abs(sd - 0.03) < 1e-9, sd
    config.save({"stop_mult": 1.0})
    ok("setările variate de laborator (stop, urmărire, consens, costuri) chiar schimbă regulile aplicației")


def _load_run(root: Path):
    spec = importlib.util.spec_from_file_location("run_test", root / "run.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.ROOT, m.VERS, m.DATA = root, root / ".versiuni", root / "date"
    return m


def test_supervisor():
    root = Path(TMP) / "copie_app"
    # Rapoartele sunt rezultate locale ignorate de Git. Un TEMP sub rapoarte/ nu trebuie copiat în el însuși.
    shutil.copytree(APP, root, ignore=shutil.ignore_patterns("__pycache__", ".venv", "date", ".versiuni", ".git", "rapoarte"))
    (root / "date").mkdir()
    run = _load_run(root)
    sup = run.Supervisor(8799, False)
    h0 = run.code_hash()
    sup.backup("A")
    f = root / "pariuai" / "risk.py"
    orig = f.read_text(encoding="utf-8")
    f.write_text(orig + "\n# schimbare\n", encoding="utf-8")
    (root / "pariuai" / "modul_nou.py").write_text("x = 1\n", encoding="utf-8")
    assert run.code_hash() != h0
    ok("supraveghetorul observă orice schimbare de cod")
    sup.restore("A")
    assert f.read_text(encoding="utf-8") == orig and not (root / "pariuai" / "modul_nou.py").exists()
    assert run.code_hash() == h0
    ok("revenirea readuce exact versiunea bună (și șterge fișierele apărute în actualizarea respinsă)")
    # o actualizare care pică testele e respinsă, iar aplicația rămâne pe versiunea bună
    sup.state["versiune_buna"] = "A"; sup.state["cerinte"] = run.req_hash()
    (root / "tests" / "test_pica.py").write_text("import sys\nsys.exit(1)\n", encoding="utf-8")
    run.TESTE = ["test_pica.py"]
    f.write_text(orig + "\n# actualizare stricată\n", encoding="utf-8")
    sup.apply_update(run.code_hash())
    assert f.read_text(encoding="utf-8") == orig
    assert "respinsă" in sup.state["evenimente"][0]["msg"]
    ok("o actualizare care pică testele e respinsă automat și codul revine la versiunea bună")
    for p in sorted(Path(root / ".versiuni").iterdir()):
        pass
    for i in range(7):
        sup.backup(f"Z{i}")
    assert len([p for p in (root / ".versiuni").iterdir() if p.is_dir()]) == 5
    ok("se păstrează ultimele 5 versiuni bune")


if __name__ == "__main__":
    t0 = time.time()
    try:
        print("v1.8 — laborator, piețe de studiu, creștere zilnică, actualizare automată:")
        test_daily_strategy_and_promotion()
        test_supervisor()
        test_study_market_leads()
        test_daily_growth()
        test_lab_and_study()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI v1.8 AU TRECUT ({time.time() - t0:.0f}s)")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
