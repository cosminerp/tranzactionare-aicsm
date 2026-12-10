"""Teste pentru componentele care învață singure (fără reguli puse de mână)."""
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

TMP = tempfile.mkdtemp(prefix="pariuai_ai_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import leadlag  # noqa: E402
from pariuai.brain import Brain, VOCI  # noqa: E402
from pariuai.exchange import TokenBucket  # noqa: E402
from pariuai.meta import MetaModel  # noqa: E402
from pariuai.regime import RegimeModel  # noqa: E402
from pariuai.store import Store  # noqa: E402
from pariuai import config  # noqa: E402

OK = []


def ok(m):
    OK.append(m); print("  ✔", m)


def test_leadlag():
    rng = np.random.default_rng(3)
    H = 3_600_000
    n = 24 * 60
    idx = np.arange(n) * H + 1_700_000_000_000 // 86_400_000 * 86_400_000
    lead = rng.normal(0, 0.01, n)
    foll = 0.6 * np.r_[0, lead[:-1]] + rng.normal(0, 0.006, n)  # C1 repetă mișcarea lui C0 cu o oră întârziere
    noise = {f"N{i}": rng.normal(0, 0.01, n) for i in range(6)}
    R = pd.DataFrame({"C0": lead, "C1": foll, **noise}, index=idx)
    out, harta = leadlag.compute(R)
    top = [h for h in harta if h["urmator"] == "C1"]
    assert top and top[0]["lider"] == "C0" and top[0]["corelatie"] > 0.3, top[:3]
    ok("harta relațiilor descoperă singură cine conduce (C0 -> C1 cu o oră întârziere), fără să i se spună")
    f = out["ll_1"]["C1"]
    nxt = R["C1"].shift(-1)
    valid = f.notna()
    c = np.corrcoef(f[valid].values[:-1], nxt[valid].values[:-1])[0, 1]
    assert c > 0.3, c
    ok(f"predicția din relații anticipează mișcarea următoare (corelație {c:.2f}) pe zile nefolosite la învățare")
    first_day = idx < idx[0] + 8 * 86_400_000
    assert f[first_day].isna().all()
    ok("fără viitor: în primele zile, când nu există istoric anterior, harta nu dă nicio predicție")


def test_regime():
    rng = np.random.default_rng(1)
    rows = []
    for t in range(1500):
        state = (t // 300) % 3
        mu, vol = [(0.002, 0.005), (-0.002, 0.006), (0.0, 0.02)][state]
        for sym in range(8):
            r24 = rng.normal(mu * 24, vol * 3)
            rows.append({"ts": t, "symbol": sym, "lead_r24": mu * 24 + rng.normal(0, 0.002), "lead_r72": mu * 72,
                         "vol24": vol, "r24": r24, "vol_ratio": 1 + (state == 2)})
    df = pd.DataFrame(rows)
    rm = RegimeModel()
    info = rm.fit(df, n=3)
    lab = rm.predict(df)
    purity = np.mean([pd.Series(lab.values[i * 300:(i + 1) * 300]).value_counts(normalize=True).iloc[0] for i in range(5)])
    assert purity > 0.9, purity
    names = {v["nume"] for v in info.values()}
    assert "volatil" in names, names
    ok(f"regimurile pieței sunt descoperite din date (puritate {purity:.0%}) și primesc nume din caracteristicile lor")


def test_meta():
    st = Store(os.path.join(TMP, "meta.db"))
    mm = MetaModel(st)
    rng = np.random.default_rng(2)
    rows = []
    for i in range(4000):
        cons = rng.integers(1, 7)
        sem = rng.choice([-1, 1]) * rng.uniform(0.2, 0.8)
        edge = 0.004 if cons >= 4 else -0.004  # primul creier are dreptate doar când multe voci sunt de acord
        realized = np.sign(sem) * edge + rng.normal(0, 0.006)
        rows.append((i * 3_600_000, "S", float(sem), float(cons), 0.01, 0.01, 0.0005, 0.0, 1.0, float(i % 24), float(sem),
                     0.0, 0.0, 0.0, 0.0, float(sem), 0.0, 0.0, 100.0, 6, float(realized), 1))
    st.executemany("INSERT INTO jurnal_ai VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    rep = mm.train(6)
    assert mm.active, rep
    probe = pd.DataFrame({"semnal": [0.5, 0.5], "consens": [6, 2], "vol24": 0.01, "atr_pct": 0.01, "spread": 0.0005,
                          "clasa_cod": 0, "regim": 1, "ora": 12, "trend": 0.5, "revenire": 0, "relatii": 0, "stiri": 0,
                          "ml": 0.5, "kronos": 0, "istoric": 0})
    mult = mm.size_multiplier(probe)
    assert mult[0] > mult[1] and mult[1] == 0, mult
    ok(f"al doilea creier a învățat din decizii trecute când are primul dreptate (câștig mediu "
       f"{rep['castig_mediu_fara_pct']}% -> {rep['castig_mediu_cu_pct']}%) și refuză semnalele slabe")


def test_brain_weights_and_drift():
    st = Store(os.path.join(TMP, "brain.db"))
    b = Brain(st, config.load)
    H = 3_600_000
    good, bad = "trend", "revenire"
    preds, closes = [], {}
    rng = np.random.default_rng(4)
    price = {f"S{i}": 100.0 for i in range(5)}
    series = {s: {} for s in price}
    for t in range(400):
        ts = t * H
        for s in price:
            r = rng.normal(0, 0.01)
            price[s] *= np.exp(r)
            series[s][ts] = price[s]
    for t in range(380):
        ts = t * H
        for s in price:
            fut = np.log(series[s][ts + 6 * H] / series[s][ts])
            regime = 0 if t < 190 else 1
            sig_good = np.sign(fut) * 0.6 if regime == 0 else -np.sign(fut) * 0.6  # bun în regimul 0, rău în 1
            sig_bad = -sig_good
            for v, val in ((good, sig_good), (bad, sig_bad)):
                preds.append((ts, s, v, 6, float(val), None, series[s][ts], regime))
            preds.append((ts, s, "ansamblu", 6, float(sig_good), float(sig_good) * 0.01, series[s][ts], regime))
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, regime) "
                   "VALUES (?,?,?,?,?,?,?,?)", preds)
    closes = {s: (max(series[s]), series[s]) for s in series}
    b.learn_from_outcomes(closes, H)
    w0, w1 = b.weights_regime.get(0, {}), b.weights_regime.get(1, {})
    assert w0.get(good, 0) > w0.get(bad, 1) and w1.get(bad, 0) > w1.get(good, 1), (w0, w1)
    ok("ponderile vocilor se adaptează singure PE REGIM: aceeași voce e urmată într-un regim și ignorată în altul")
    assert b.struggling
    ok("detectorul de schimbare (Page-Hinkley) observă când ansamblul începe să greșească constant și reduce riscul")
    assert all(abs(sum(w.values()) - 1) < 1e-9 for w in [b.weights, w0, w1])
    ok("ponderile rămân o distribuție validă (însumează 100%, minim 10% împărțit egal)")


def test_bucket():
    tb = TokenBucket(capacity=100, refill_per_s=10, reserve=0.3)
    tb.take(60, exit_order=False)          # 100 -> 40
    t0 = time.time(); tb.take(30, exit_order=True); fast = time.time() - t0  # ieșirile pot coborî sub rezervă
    t0 = time.time(); tb.take(20, exit_order=False); slow = time.time() - t0  # intrările așteaptă rezerva de 30%
    assert fast < 0.05 and slow > 0.5, (fast, slow)
    ok("bugetul API: 30% rămâne mereu pentru ieșiri și stopuri; intrările așteaptă, ieșirile trec imediat")


def main():
    print("Componentele AI — teste:")
    test_leadlag()
    test_regime()
    test_meta()
    test_brain_weights_and_drift()
    test_bucket()
    print(f"\nTOATE CELE {len(OK)} VERIFICĂRI AI AU TRECUT")


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
