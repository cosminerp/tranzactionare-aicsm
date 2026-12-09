"""[AI] 12 — frontiera frecvență–avantaj pe predicțiile NEVĂZUTE din antrenare (PLAN, „Prag și frecvență: curba
frecvență–expectanță pe predicții OOF”). Frontiera live are doar zilele de după ultima antrenare (8.12: 1,5 zile); la
fiecare reantrenare, aceeași întrebare — câte episoade pe zi și cât net ar da fiecare prag — pe lunile de predicții
nevăzute ale experților de preț, cu calibrare onestă (pliul j calibrat doar pe pliurile dinaintea lui).
O măsură, nu un filtru: nu schimbă nicio decizie, prag, tranzacție sau poziție de studiu.
Rulează: python tests/test_ai_12.py"""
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

TMP = tempfile.mkdtemp(prefix="pariuai_ai12_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import brain as B  # noqa: E402
from pariuai import config  # noqa: E402

PASSED = []
BAR = 3_600_000


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _date(seed=3, zile=60, piete=30):
    """Piețe sintetice: 5 experți de preț care văd semnul mișcării prin zgomot; 4 blocuri cronologice (3 de test)."""
    rng = np.random.default_rng(seed)
    ts = np.repeat(np.arange(zile * 24, dtype=np.int64) * BAR + 1_790_000_000_000 // BAR * BAR, piete)
    sym = np.tile([f"M{i:02d}/USD:USD" for i in range(piete)], zile * 24)
    fwd = rng.normal(0, 0.02, len(ts))
    fwd[rng.random(len(ts)) < 0.03] = 0.0                       # piețe fără tranzacții: fără verdict
    data = pd.DataFrame({"ts": ts, "symbol": sym, "fwd": fwd, "fund": 0.0001})
    oos = {}
    for v in B.RANG_EXPERTI:
        z = fwd / 0.02 * 0.8 + rng.normal(0, 1, len(ts))
        oos[v] = 1 / (1 + np.exp(-0.3 * z))
    y = (fwd > 0).astype(int)
    w = np.abs(fwd / 0.02).clip(0, 3) + 0.1
    t_un = np.sort(np.unique(ts))
    e = np.linspace(0, len(t_un), 5).astype(int)
    folds = [(ts >= t_un[e[f]]) & (ts <= t_un[min(e[f + 1], len(t_un)) - 1]) for f in range(1, 4)]
    for v in oos:   # predicțiile nevăzute există doar pe pliurile de test (ca în antrenare)
        oos[v] = np.where(np.any(folds, axis=0), oos[v], np.nan)
    return data, y, w, oos, folds


def test_frontiera_oof():
    assert hasattr(B, "studiu_oof"), "lipsește frontiera pe predicțiile nevăzute (studiu_oof)"
    data, y, w, oos, folds = _date()
    sp = {s: 0.001 for s in data["symbol"].unique()}            # spread 10 pb → cost 2×5 + 2×3 + 10 = 26 pb
    r = B.studiu_oof(data, y, w, oos, folds, 6, BAR, sp)
    assert r and len(r["reguli"]) == 2 * len(B.PRAGURI_OOF), r
    zile = r["zile"]
    for x in r["reguli"]:
        if not x["episoade_pe_zi"]:
            continue
        assert x["cost_pb"] == 26.0, x
        # net = brut − cost − funding (LONG plătește 1 pb/oră × 6 ore la rata pozitivă, SHORT încasează)
        asteptat = x["brut_pb"] - 26.0 - 6.0 * (2 * x["long_pct"] - 1)
        assert abs(x["net_pb"] - asteptat) < 0.2, (x, asteptat)
        # o piață pe o bară de 6 h fără suprapunere: cel mult 30 de piețe × 4 bare pe zi
        assert x["episoade_pe_zi"] <= 30 * 4 + 1e-9, x
    # 2 din 3 pliuri de test sunt evaluate (primul servește doar la calibrare): ~2 × 15 zile
    assert 25 <= zile <= 32, zile
    assert r["ic_bara_ansamblu"] > 0.2, r["ic_bara_ansamblu"]
    assert all(v["pas_comun"] < 0.5 for v in r["voci"].values()), r["voci"]
    n35 = next(x for x in r["reguli"] if x["regula"] == "|semnal| ≥ 0.35, consens ≥ 2")
    n10 = next(x for x in r["reguli"] if x["regula"] == "|semnal| ≥ 0.10")
    assert n10["episoade_pe_zi"] >= n35["episoade_pe_zi"], (n10, n35)
    ok(f"frontiera pe {zile} zile nevăzute: 12 reguli, cost 26 pb, net = brut − cost − funding, "
       f"episoade fără suprapunere (IC ansamblu {r['ic_bara_ansamblu']:+.3f})")


def test_calibrare_onesta():
    data, y, w, oos, folds = _date(seed=5)
    r0 = B.studiu_oof(data, y, w, oos, folds, 6, BAR, {})
    # etichetele ultimului pliu nu intră în nicio calibrare (pliul j e calibrat pe pliurile anterioare): rezultat identic
    y2 = y.copy()
    y2[folds[-1]] = 1 - y2[folds[-1]]
    assert B.studiu_oof(data, y2, w, oos, folds, 6, BAR, {}) == r0, "ultimul pliu și-a văzut propriile etichete"
    # etichetele primului pliu calibrează pliurile următoare: schimbarea lor schimbă rezultatul
    y3 = y.copy()
    y3[folds[0]] = 1 - y3[folds[0]]
    assert B.studiu_oof(data, y3, w, oos, folds, 6, BAR, {}) != r0, "primul pliu nu a calibrat nimic"
    # o voce care dă aceeași valoare pe toate piețele unei bare (treapta) e raportată ca atare
    oos4 = dict(oos)
    tr = pd.Series(oos["trend"]).groupby(data["ts"].values).transform("mean").to_numpy()
    oos4["trend"] = np.where(np.isnan(oos["trend"]), np.nan, tr)
    r4 = B.studiu_oof(data, y, w, oos4, folds, 6, BAR, {})
    assert r4["voci"]["trend"]["pas_comun"] == 1.0, r4["voci"]["trend"]
    assert r4["voci"]["ml"]["pas_comun"] < 0.5, r4["voci"]["ml"]
    # prea puține date sau un singur pliu: nimic (nu oprește antrenarea)
    assert B.studiu_oof(data, y, w, oos, folds[:1], 6, BAR, {}) == {}
    ok("calibrare onestă: etichetele pliului evaluat nu-i calibrează semnalele; treapta comună apare ca pas_comun 1,0")


def test_in_antrenare():
    from pariuai.engine import Engine
    from pariuai.exchange import SyntheticExchange
    from pariuai.store import Store
    ex = SyntheticExchange(n_crypto=22, n_stocks=2, bars=700, seed=21)
    ex.cursor = 680
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "ai12.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name("sim_ai12.json")
    eng.state_file = eng.state_file.with_name("stare_ai12.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name("lab_ai12.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    eng.train("(test)")
    so = eng.brain.studiu_oof
    assert so and "eroare" not in so, so
    assert len(so["reguli"]) == 2 * len(B.PRAGURI_OOF) and so["episoade_verificate"] > 0, so
    st = eng.brain.status()
    assert st["frontiera_oof"] == so, "frontiera nevăzută nu apare în status"
    # calibrarea folosită în decizie rămâne izotonica pe toate pliurile (măsura nu schimbă nimic)
    from sklearn.isotonic import IsotonicRegression
    assert all(isinstance(c, IsotonicRegression) for c in eng.brain.calibrators.values())
    # se păstrează la repornire (creier.pkl)
    b2 = B.Brain(eng.store, config.load)
    assert b2.studiu_oof == so, "frontiera nevăzută s-a pierdut la repornire"
    ok(f"la antrenare: {so['episoade_verificate']} episoade nevăzute pe {so['zile']} zile, în status și după repornire")


if __name__ == "__main__":
    try:
        for t in (test_frontiera_oof, test_calibrare_onesta, test_in_antrenare):
            t()
        print(f"OK — {len(PASSED)} verificări")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
