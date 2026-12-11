import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 06 — experimentul D3 (B03, regim observabil și direcția comună) rulează live în laborator.

Trei brațe noi, cu cont propriu de 10.000 USD, pe coșul D2 B04 rezidual (2 LONG + 2 SHORT la 00/06/12/18 UTC): acoperirea
BTC țintește beta +0,15 în bull, −0,15 în bear și 0 în mixt/stres, în loc de beta 0. Regimul B03: T_B = r_BTC(F)/(σ·√F),
lărgimea = proporția din universul de 40 de altcoins peste EMA(F); bull T_B > 1 și lărgime > 0,60, bear T_B < −1 și
lărgime < 0,40; stres = volatilitatea BTC pe 24 h peste percentila 90 din 60 de zile anterioare (imediat); intrare/ieșire
după două bare consecutive. F = 72 h (principal), 48 h și 120 h (sensibilitate). Controlul beta zero: exp_d2_b04_rez.
Raportul fiecărui braț relativ: ore și P&L pe regim, tranziții; la D3 și contribuția overlay-ului și costul lui.
Pe codul vechi pică: brațele D3 și regim_b03 nu există.
Rulează: python tests/test_lab_06.py"""
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_lab06_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import config  # noqa: E402
from pariuai import laborator as labmod  # noqa: E402
from pariuai.laborator import Laborator  # noqa: E402
from pariuai.store import Store  # noqa: E402

H = 3_600_000
PASSED = []
BTC = "BTC/USD:USD"
T_END = int(pd.Timestamp("2026-12-07 23:00", tz="UTC").timestamp() * 1000)  # bara 23:00 se închide la 00:00 UTC
N_HIST, N_FWD = 400, 14
A00, A01, A42, A43 = "A00/USD:USD", "A01/USD:USD", "A42/USD:USD", "A43/USD:USD"


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def serii(n=1700, seed=3, trend_de_la=None, drift=0.003, soc=False):
    rng = np.random.default_rng(seed)
    idx = np.arange(n) * H
    rb = rng.normal(0, 0.002, n)
    ra = rng.normal(0, 0.002, (n, 12))
    if trend_de_la is not None:  # tendință liniștită (zgomot mai mic), ca stresul să nu se aprindă
        rb[trend_de_la:] = rb[trend_de_la:] * 0.6 + drift
        ra[trend_de_la:] = ra[trend_de_la:] * 0.6 + drift
    if soc:
        rb[-24:] = rng.normal(0, 0.02, 24)
    btc = pd.Series(100 * np.exp(np.cumsum(rb)), index=idx)
    alt = pd.DataFrame(10 * np.exp(np.cumsum(ra, axis=0)), index=idx, columns=[f"X{i}" for i in range(12)])
    return btc, alt


def test_regim():
    assert labmod.D3_BETA == 0.15 and labmod.D3_FERESTRE == (48, 72, 120) and labmod.D3_P_W == 1440
    btc, alt = serii(trend_de_la=1600)
    r = labmod.regim_b03(btc, alt, 72)
    assert r["regim"].iloc[-1] == 1 and r["tb"].iloc[-1] > 1 and r["largime"].iloc[-1] > 0.6, r.tail(3)
    i = int(np.argmax((r["brut"].to_numpy() == 1) & (r["brut"].shift(1).to_numpy() != 1)))
    assert r["brut"].iloc[i] == 1 and r["confirmat"].iloc[i] != 1 and r["confirmat"].iloc[i] == r["confirmat"].iloc[i - 1]
    j = next(k for k in range(i + 1, len(r)) if r["brut"].iloc[k] == 1 and r["brut"].iloc[k - 1] == 1)
    assert r["confirmat"].iloc[j] == 1, r.iloc[i:j + 1]
    ok("regimul B03: tendință BTC + lărgime > 0,60 = bull; confirmat numai după două bare consecutive")

    btc, alt = serii(trend_de_la=1600, drift=-0.003)
    assert labmod.regim_b03(btc, alt, 72)["regim"].iloc[-1] == -1
    btc, alt = serii(soc=True)
    r = labmod.regim_b03(btc, alt, 72)
    assert bool(r["stres"].iloc[-1]) and r["regim"].iloc[-1] == 2 and r["v24"].iloc[-1] > r["p90"].iloc[-1]
    fr = float(r["stres"].iloc[800:-24].mean())
    assert 0.0 < fr < 0.2, fr  # fără șoc: aprins rar (percentila 90 numai din trecut)
    ok("bear simetric; stresul (volatilitatea BTC pe 24 h > percentila 90 din 60 de zile) se aprinde imediat")

    btc, alt = serii(trend_de_la=1500, seed=9)
    full = labmod.regim_b03(btc, alt, 72)
    for t in (1550, 1600, 1650, 1699):
        cut = labmod.regim_b03(btc.iloc[:t + 1], alt.iloc[:t + 1], 72)
        assert cut["regim"].iloc[-1] == full["regim"].iloc[t] and abs(cut["tb"].iloc[-1] - full["tb"].iloc[t]) < 1e-12
    ok("fără informații din viitor: regimul la t e același pe seria tăiată la t și pe seria întreagă (4 momente)")


def build_market(seed=6):
    """45 de altcoins + BTC, cu tendință comună în sus în ultimele 120 de ore (bull). Momentum: A00 > A01 > ... > A43."""
    rng = np.random.default_rng(seed)
    ts = T_END - (N_HIST - 1) * H + np.arange(N_HIST + N_FWD) * H
    n = len(ts)
    syms = [f"A{i:02d}/USD:USD" for i in range(45)] + [BTC]
    drift = {s: 0.0 for s in syms}
    drift.update({A00: 0.010, A01: 0.006, A43: -0.010, A42: -0.006})
    comun = np.where(np.arange(n) >= N_HIST - 120, 0.003, 0.0)
    rows = []
    for s in syms:
        r = rng.normal(0, 0.002, n) + drift[s] + comun
        c = 10.0 * np.exp(np.cumsum(r))
        vol = 5e6 if s in (A00, A01, A42, A43) else 1e6
        for j in range(n):
            rows.append((s, int(ts[j]), float(c[j - 1] if j else c[j]), float(c[j] * 1.0005), float(c[j] * 0.9995),
                         float(c[j]), vol / c[j]))
    return pd.DataFrame(rows, columns=["symbol", "ts", "o", "h", "l", "c", "v"])


def decided_at(cd, t):
    b = cd[cd["ts"] == t].copy()
    b["semnal"], b["semnal_rang"], b["consens"] = 0.0, 0.0, 0
    b["atr_pct"], b["vol24"], b["miscare_asteptata"], b["clasa"] = 0.01, 0.004, 0.0, "crypto"
    return b


def step(lab, st, cd, t, s):
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)",
                   list(cd[cd["ts"] == t].itertuples(index=False, name=None)))
    bar = cd[cd["ts"] == t][["symbol", "ts", "o", "h", "l", "c"]]
    lab.step(bar, decided_at(cd, t), s, {}, {x: 1.0 for x in cd["symbol"].unique()}, BTC, {}, None)


def test_d3():
    cd = build_market()
    st = Store(os.path.join(TMP, "a.db"))
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)",
                   list(cd[cd["ts"] < T_END].itertuples(index=False, name=None)))
    lab = Laborator(st)
    s = config.load()
    step(lab, st, cd, T_END, s)
    exp = {r[0]: r[1] for r in st.query("SELECT id, sursa FROM lab_strategii WHERE sursa LIKE 'experiment%'")}
    assert len(exp) == len(labmod.EXPERIMENTE) == 33, sorted(exp)  # [LAB] 09: +5 U3; 14: +4 M8; 18: +3 M12; 24: +3 U3 învățare
    assert exp["exp_d3_72"] == exp["exp_d3_48"] == exp["exp_d3_120"] == "experiment D3", exp
    ok("D3: 3 brațe noi (72 h principal; 48 h și 120 h sensibilitate), fiecare cu cont propriu de 10.000 USD")

    info = lab._d3_info(T_END, 72)
    assert info and info["regim"] == 1 and info["tb"] > 1 and info["largime"] > 0.6, info
    tinta = {A00: 1, A01: 1, A42: -1, A43: -1}
    for sid in ("exp_d2_b04_rez", "exp_d3_72", "exp_d3_48", "exp_d3_120"):
        assert {k: v["side"] for k, v in lab.state[sid]["pos"].items()} == tinta, (sid, lab.state[sid]["pos"])
    btc_px = float(cd[(cd["ts"] == T_END) & (cd["symbol"] == BTC)]["c"].iloc[0])

    def neutru(a):
        return -sum(p["side"] * p["units"] * p["last"] for p in a["pos"].values())  # beta 1 în test

    c0, d3 = lab.state["exp_d2_b04_rez"], lab.state["exp_d3_72"]
    assert abs(c0["h_units"] * btc_px - neutru(c0)) < 1.0, (c0["h_units"] * btc_px, neutru(c0))
    eq = d3["cash"] + sum(p["side"] * p["units"] * (p["last"] - p["entry"]) for p in d3["pos"].values())
    ov = d3["h_units"] * btc_px - neutru(d3)
    assert abs(ov - 0.15 * eq) < 0.02 * eq and abs(d3["d3_ov"] - ov) < 1e-6, (ov, eq, d3.get("d3_ov"))
    ok(f"bull: controlul are acoperirea beta 0, brațul D3 ține în plus +0,15 × capital în BTC ({ov:.0f} USD)")

    for k in range(1, 13):
        step(lab, st, cd, T_END + k * H, s)
    n = dict(st.query("SELECT strategie, COUNT(*) FROM lab_tranzactii WHERE strategie IN "
                      "('exp_d2_b04_rez','exp_d3_72','exp_d3_48','exp_d3_120') GROUP BY strategie"))
    assert len(set(n.get(x, 0) for x in ("exp_d2_b04_rez", "exp_d3_72", "exp_d3_48", "exp_d3_120"))) == 1, n
    rk = {r["id"]: r for r in lab.ranking(s)}
    r0, r3 = rk["exp_d2_b04_rez"], rk["exp_d3_72"]
    assert r0["regim"].get("bull", {}).get("ore") == 12 and "d3" not in r0, r0.get("regim")
    assert r3["regim"]["bull"]["ore"] == 12 and r3["regim_tranzitii"] == 0, r3["regim"]
    assert r3["d3"]["overlay_total_usd"] > 0 and r3["d3"]["regim_acum"] == "bull", r3["d3"]
    assert r3["d3"]["overlay_cost_estimat_usd"] > 0, r3["d3"]
    ok(f"după 12 ore: același număr de tranzacții în control și în cele 3 brațe D3 ({n.get('exp_d3_72', 0)}); "
       f"raportul pe regim (12 ore bull) și contribuția overlay-ului (+{r3['d3']['overlay_total_usd']:.2f} USD)")


if __name__ == "__main__":
    print("[LAB] 06 — D3: regim observabil și beta țintă în laborator")
    test_regim()
    test_d3()
    print(f"OK: {len(PASSED)} verificări")
