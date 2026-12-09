import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[AI] 15 — studiul pe predicțiile nevăzute se face și pe mijlocul cotației (bid+ask)/2, nu doar pe ultima tranzacție.
Prețul ultimei tranzacții sare între bid și ask; un expert care ghicește latura ultimei tranzacții pare că prezice
prețul (pe 59,5 zile reale: IC 0,097 pe închidere, 0,020 pe mijloc), dar nu se poate câștiga nimic din asta după spread.
O măsură, nu un filtru: nu schimbă nicio decizie, prag, tranzacție sau poziție de studiu.
Rulează: python tests/test_ai_15.py"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_ai15_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import brain as B  # noqa: E402

PASSED = []
BAR = 3_600_000
T0 = 1_790_000_000_000 // BAR * BAR


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _piata(seed, zile=60, piete=30, salt=True):
    """Mijlocul cotației = mers aleator. Ultima tranzacție = mijloc ± jumătate de spread (30 pb), latura la întâmplare.
    salt=True: experții văd latura ultimei tranzacții (ghicesc saltul înapoi), nu mersul mijlocului.
    salt=False: experții văd mișcarea viitoare a mijlocului."""
    rng = np.random.default_rng(seed)
    n_t = zile * 24
    ts_u = T0 + np.arange(n_t, dtype=np.int64) * BAR
    syms = [f"M{i:02d}/USD:USD" for i in range(piete)]
    mid = 100 * np.exp(np.cumsum(rng.normal(0, 0.004, (n_t, piete)), axis=0))
    latura = rng.choice([-1.0, 1.0], size=(n_t, piete))
    close = mid * (1 + latura * 0.0015)
    H = 6
    fwd_c = np.full((n_t, piete), np.nan)
    fwd_c[:-H] = np.log(close[H:] / close[:-H])
    fwd_m = np.full((n_t, piete), np.nan)
    fwd_m[:-H] = np.log(mid[H:] / mid[:-H])
    keep = np.isfinite(fwd_c)
    ts = np.repeat(ts_u, piete).reshape(n_t, piete)[keep]
    sym = np.tile(syms, n_t).reshape(n_t, piete)[keep]
    fwd = fwd_c[keep]
    data = pd.DataFrame({"ts": ts, "symbol": sym, "fwd": fwd, "fund": 0.0001})
    vede = (-latura[keep] * 3.0) if salt else (fwd_m[keep] / 0.01 * 3.0)
    oos = {}
    for v in B.RANG_EXPERTI:
        z = vede + rng.normal(0, 1, len(ts))
        oos[v] = 1 / (1 + np.exp(-0.3 * z))
    y = (fwd > 0).astype(int)
    w = np.abs(fwd / 0.01).clip(0, 3) + 0.1
    t_un = np.sort(np.unique(ts))
    e = np.linspace(0, len(t_un), 5).astype(int)
    folds = [(ts >= t_un[e[f]]) & (ts <= t_un[min(e[f + 1], len(t_un)) - 1]) for f in range(1, 4)]
    for v in oos:
        oos[v] = np.where(np.any(folds, axis=0), oos[v], np.nan)
    mids = pd.DataFrame(mid, index=ts_u, columns=syms)
    return data, y, w, oos, folds, mids


def test_saltul_se_vede():
    data, y, w, oos, folds, mids = _piata(7, salt=True)
    sp = {s: 0.003 for s in data["symbol"].unique()}            # spread 30 pb → cost 2×5 + 2×3 + 30 = 46 pb
    try:
        r = B.studiu_oof(data, y, w, oos, folds, 6, BAR, sp, mids)
    except TypeError as ex:
        raise AssertionError(f"lipsește verificarea pe mijlocul cotației: {ex}")
    pm = r.get("pe_mijloc")
    assert pm and "eroare" not in pm, f"lipsește verificarea pe mijlocul cotației: {r.get('pe_mijloc')}"
    ic_c, ic_m = pm["ic_bara_ansamblu_inchidere"], pm["ic_bara_ansamblu_mijloc"]
    assert ic_c > 0.08, pm                                      # pe ultima tranzacție pare un expert foarte bun …
    assert abs(ic_m) < 0.05, pm                                 # … dar mijlocul nu se mișcă după el
    assert pm["partea_din_salt_pct"] >= 80, pm
    top = next(x for x in pm["reguli"] if x["regula"].startswith("top 3"))
    assert top["brut_inchidere_pb"] > 10 and abs(top["brut_mijloc_pb"]) < 5, top
    # net pe mijloc = brut pe mijloc − cost − funding (LONG plătește 1 pb/oră × 6 ore, SHORT încasează)
    for x in pm["reguli"]:
        if x["episoade"] and x["brut_mijloc_pb"] is not None and not x["regula"].startswith("top"):
            assert x["net_mijloc_pb"] < x["brut_mijloc_pb"] - 46.0 + 6.0 + 0.1, x
    # restul studiului (cel de până acum) e identic cu sau fără mijloc: e doar o măsură în plus
    r0 = B.studiu_oof(data, y, w, oos, folds, 6, BAR, sp)
    assert {k: v for k, v in r.items() if k != "pe_mijloc"} == r0 and "pe_mijloc" not in r0
    ok(f"saltul bid/ask se vede: IC {ic_c:+.3f} pe închidere, {ic_m:+.3f} pe mijloc "
       f"({pm['partea_din_salt_pct']:.0f}% din salt); top 3 brut {top['brut_inchidere_pb']:+.1f} → "
       f"{top['brut_mijloc_pb']:+.1f} pb")


def test_avantaj_real_ramane():
    data, y, w, oos, folds, mids = _piata(11, salt=False)
    r = B.studiu_oof(data, y, w, oos, folds, 6, BAR, {}, mids)
    pm = r["pe_mijloc"]
    assert pm["ic_bara_ansamblu_mijloc"] > 0.2, pm             # un avantaj pe mijloc rămâne pe mijloc
    assert pm["ic_bara_ansamblu_mijloc"] >= pm["ic_bara_ansamblu_inchidere"] - 0.02, pm
    assert pm["partea_din_salt_pct"] <= 10, pm
    ok(f"avantajul real rămâne: IC {pm['ic_bara_ansamblu_inchidere']:+.3f} pe închidere, "
       f"{pm['ic_bara_ansamblu_mijloc']:+.3f} pe mijloc")


def test_aliniere_si_lipsuri():
    syms = ["A/USD:USD", "B/USD:USD"]
    idx = T0 + np.arange(10, dtype=np.int64) * BAR
    mids = pd.DataFrame({"A/USD:USD": np.arange(1, 11, dtype=float), "B/USD:USD": np.nan}, index=idx)
    f = B._fwd_mijloc(np.array([idx[0], idx[3], idx[7], idx[0]]), np.array(["A/USD:USD"] * 3 + ["B/USD:USD"]),
                      mids, 2, BAR)
    # ln(mijloc la ts + 2 bare / mijloc la ts); după ultima cotație sau fără cotație: lipsă, nu zero
    assert abs(f[0] - np.log(3 / 1)) < 1e-12 and abs(f[1] - np.log(6 / 4)) < 1e-12, f
    assert np.isnan(f[2]) or abs(f[2] - np.log(10 / 8)) < 1e-12
    assert np.isnan(f[3]), f
    assert np.isnan(B._fwd_mijloc(np.array([idx[9]]), np.array(["A/USD:USD"]), mids, 2, BAR))[0]
    assert np.isnan(B._fwd_mijloc(np.array([idx[0]]), np.array(["A/USD:USD"]), None, 2, BAR)).all()
    assert set(syms) >= set(mids.columns)
    ok("alinierea: mijlocul de la închiderea barei ts și de la ts + orizont; fără cotație → lipsă, nu zero")


def test_in_antrenare():
    from pariuai import cost
    from pariuai.engine import Engine
    from pariuai.exchange import SyntheticExchange
    from pariuai.store import Store
    ex = SyntheticExchange(n_crypto=22, n_stocks=2, bars=700, seed=23)
    ex.cursor = 680
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "ai15.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name("sim_ai15.json")
    eng.state_file = eng.state_file.with_name("stare_ai15.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name("lab_ai15.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    # fără tabel sau fără cotații: nimic de citit, antrenarea merge ca înainte (fără verificarea pe mijloc)
    gol = B.Brain(Store(os.path.join(TMP, "ai15_gol.db")), lambda: {})
    assert gol._mijloace(0) is None
    eng.store.execute(cost.SCHEMA_SPREAD)
    assert eng.brain._mijloace(0) is None
    # cu istoricul Kraken (mijlocul = închiderea, fără salt): verificarea pe mijloc dă exact aceleași IC
    c = eng.store.candles()
    for sym, g in c.groupby("symbol"):
        rows = [(int(t), float(x) * 0.9995, float(x) * 1.0005, 0.001) for t, x in zip(g["ts"], g["c"])]
        cost.salveaza_spread_istoric(eng.store, sym, rows)
    m = eng.brain._mijloace(0)
    assert m is not None and m.shape[1] == c["symbol"].nunique(), None if m is None else m.shape
    eng.train("(test)")
    so = eng.brain.studiu_oof
    pm = so.get("pe_mijloc")
    assert pm and "eroare" not in pm, so.get("pe_mijloc")
    assert pm["randuri"] > 0 and len(pm["reguli"]) == len(B.PRAGURI_OOF) + 1, pm
    assert abs(pm["ic_bara_ansamblu_mijloc"] - pm["ic_bara_ansamblu_inchidere"]) < 1e-3, pm
    assert eng.brain.status()["frontiera_oof"]["pe_mijloc"] == pm
    from sklearn.isotonic import IsotonicRegression
    assert all(isinstance(x, IsotonicRegression) for x in eng.brain.calibrators.values())
    ok(f"la antrenare: {pm['randuri']} rânduri verificate pe mijloc, în status; fără istoric, nimic nu se oprește")


if __name__ == "__main__":
    try:
        for t in (test_saltul_se_vede, test_avantaj_real_ramane, test_aliniere_si_lipsuri, test_in_antrenare):
            t()
        print(f"OK — {len(PASSED)} verificări")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
