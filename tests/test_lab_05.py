import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 05 — experimentul D10 (B19, dimensionare după volatilitate) rulează live în laborator.

Două brațe noi, cu cont propriu de 10.000 USD, cu aceleași semnale și stopuri (coșul D2 B04 rezidual, 2 LONG + 2 SHORT
la 00/06/12/18 UTC); diferă doar mărimea:
  - „stop” (controlul): N = ρ·E / (distanța stopului + costul ieșirii + gap), ρ = 0,5%;
  - „stop_vol”: aceeași mărime, apoi × min(1; 0,5% / σ_p zilnic), σ_p din covarianța EWMA orară (72 h) × 24, cu BTC.
Ambele: brut ≤ 2× și risc pe grup corelat (ρ ≥ 0,70, complete linkage, același sens) ≤ 0,5%, împărțit între membrii
grupului din țintă, ca niciun simbol din țintă să nu fie tăiat. Raportul: scăderea pe equity orar, ES 95% pe zile,
Sharpe zilnic, expunerea brută medie, costul pe capital.
Pe codul vechi pică: brațele D10 nu există.
Rulează: python tests/test_lab_05.py"""
import math
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_lab05_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import config  # noqa: E402
from pariuai import laborator as labmod  # noqa: E402
from pariuai.laborator import Laborator  # noqa: E402
from pariuai.risk import stop_distance  # noqa: E402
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


def build_market(seed=5):
    """45 de altcoins + BTC. Momentum cunoscut: A00 > A01 > ... > A42 > A43. A00 și A01 au un factor comun
    (corelație ≈ 0,9): un singur grup corelat, același sens LONG."""
    rng = np.random.default_rng(seed)
    ts = T_END - (N_HIST - 1) * H + np.arange(N_HIST + N_FWD) * H
    n = len(ts)
    syms = [f"A{i:02d}/USD:USD" for i in range(45)] + [BTC]
    drift = {s: 0.0 for s in syms}
    drift.update({A00: 0.010, A01: 0.006, A43: -0.010, A42: -0.006})
    f = rng.normal(0, 0.006, n)
    rows = []
    for s in syms:
        r = rng.normal(0, 0.002, n) + drift[s] + (f if s in (A00, A01) else 0.0)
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


def test_functii():
    # covarianța EWMA: ponderea scade la jumătate la fiecare 72 de ore, medie zero, normalizată
    x = pd.DataFrame({"a": [0.01, -0.02, 0.03], "b": [0.0, 0.01, -0.01]})
    cov = labmod._cov_ewma(x, hl=1.0)
    w = np.array([0.25, 0.5, 1.0]) / 1.75
    assert abs(cov.loc["a", "a"] - float((w * x["a"] ** 2).sum())) < 1e-15, cov
    assert abs(cov.loc["a", "b"] - float((w * x["a"] * x["b"]).sum())) < 1e-15, cov
    assert labmod.D10_HL == 72 and labmod.D10_VOL_TINTA == 0.005 and labmod.D10_RHO == 0.70
    # grupurile: complete linkage la ρ ≥ 0,70
    rng = np.random.default_rng(1)
    f = rng.normal(size=400)
    lr = pd.DataFrame({"x": f + 0.3 * rng.normal(size=400), "y": f + 0.3 * rng.normal(size=400),
                       "z": rng.normal(size=400)})
    g = labmod._grupuri(lr)
    assert g["x"] == g["y"] != g["z"], g
    ok("covarianța EWMA (timp de înjumătățire, medie zero) și grupurile corelate (ρ ≥ 0,70) calculate corect")


def test_d10():
    cd = build_market()
    st = Store(os.path.join(TMP, "a.db"))
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)",
                   list(cd[cd["ts"] < T_END].itertuples(index=False, name=None)))
    lab = Laborator(st)
    s = config.load()
    step(lab, st, cd, T_END, s)
    exp = {r[0]: r[1] for r in st.query("SELECT id, sursa FROM lab_strategii WHERE sursa LIKE 'experiment%'")}
    assert len(exp) == len(labmod.EXPERIMENTE) == 33, sorted(exp)  # [LAB] 06: +3 D3; 09: +5 U3; 14: +4 M8; 18: +3 M12; 24: +3 U3 învățare
    assert exp["exp_d10_stop"] == exp["exp_d10_vol"] == "experiment D10", exp
    ok("D10: 2 brațe noi pornite, fiecare cu cont propriu de 10.000 USD (mărime după stop; aceeași, scalată la σ_p)")

    pos = {sid: {k: v["side"] for k, v in lab.state[sid]["pos"].items()}
           for sid in ("exp_d2_b04_rez", "exp_d10_stop", "exp_d10_vol")}
    tinta = {A00: 1, A01: 1, A42: -1, A43: -1}
    assert pos["exp_d2_b04_rez"] == pos["exp_d10_stop"] == pos["exp_d10_vol"] == tinta, pos
    ok("aceleași semnale: cele două brațe D10 țin exact coșul D2 B04 rezidual (A00, A01 LONG; A42, A43 SHORT)")

    R = lab.clasament(T_END, decided_at(cd, T_END).set_index("symbol"), BTC)
    assert R.loc[A00, "grup"] == R.loc[A01, "grup"] and R.loc[A43, "grup"] != R.loc[A00, "grup"], R["grup"]
    P = [x for x in lab.strategies(s) if x["id"] == "exp_d10_stop"][0]["p"]
    rk = P["risc"]
    sd = stop_distance(0.01, 0.004, 6, P["stop_mult"])
    dist = sd + labmod.FEE + labmod.SLIP + 0.0005 / 2 + labmod.D10_GAP
    ps, pv = lab.state["exp_d10_stop"]["pos"], lab.state["exp_d10_vol"]["pos"]
    n_stop = rk * labmod.START_EQ / dist
    for sym in (A42, A43):  # singuri în grupul lor: riscul întreg 0,5%, cu cost și gap în distanță
        assert abs(ps[sym]["units"] * ps[sym]["entry"] - n_stop) / n_stop < 1e-3, (sym, ps[sym], n_stop)
        assert abs(ps[sym]["risk"] - rk * labmod.START_EQ) < 0.06, ps[sym]
    ok(f"mărimea după stop: N = ρ·E/(stop + cost + gap) = {n_stop:.0f} USD, risc {rk * 100:.2f}% pe poziție")
    rg = ps[A00]["risk"] + ps[A01]["risk"]
    assert abs(rg - labmod.D10_RISC_GRUP * labmod.START_EQ) < 0.06 and abs(ps[A00]["risk"] - ps[A01]["risk"]) < 0.06, \
        (ps[A00], ps[A01])
    assert lab.state["exp_d10_stop"].get("d10_grup") == 2, lab.state["exp_d10_stop"]
    ok(f"grupul corelat A00 + A01 (același sens): riscul {rg:.1f} USD = 0,5%, împărțit în două, ambele intră")

    a = lab.state["exp_d10_vol"]
    scala, sig = a["d10_scala_s"], a["d10_sigma_s"]
    assert a["d10_n"] == 1 and 0 < scala < 1 and abs(scala - min(1.0, labmod.D10_VOL_TINTA / sig)) < 1e-12, a
    # σ_p independent: țintă la mărimea după stop, acoperirea BTC h = −Σ w·β, covarianța EWMA din lumânări
    C = st.df("SELECT symbol, ts, c FROM candles WHERE ts > ? AND ts <= ?", (T_END - 360 * H, T_END)).pivot_table(
        index="ts", columns="symbol", values="c")
    lr = np.log(C).diff().iloc[-336:]
    gf = {A00: 0.5, A01: 0.5, A42: 1.0, A43: 1.0}
    w = pd.Series({k: tinta[k] * n_stop / labmod.START_EQ for k in tinta})
    w[BTC] = -float((w * R.loc[list(tinta), "beta"]).sum())
    x = lr[list(w.index)].fillna(0.0).to_numpy()
    ww = 0.5 ** (np.arange(len(x))[::-1] / 72.0)
    S = (x * (ww / ww.sum())[:, None]).T @ x
    sig2 = math.sqrt(24 * float(w.to_numpy() @ S @ w.to_numpy()))
    assert abs(sig2 - sig) / sig < 1e-9, (sig, sig2)
    for sym in tinta:
        r = (pv[sym]["units"] * pv[sym]["entry"]) / (ps[sym]["units"] * ps[sym]["entry"])
        assert abs(r - min(scala, gf[sym]) / gf[sym]) < 1e-6, (sym, r, scala)
    ok(f"scalarea la volatilitate: σ_p = {sig * 100:.2f}%/zi → × {scala:.3f} pe fiecare poziție (țintă 0,5%/zi)")

    brut = sum(p["units"] * p["entry"] for p in ps.values())
    assert brut <= labmod.D10_BRUT * labmod.START_EQ, brut
    for k in range(1, 13):
        step(lab, st, cd, T_END + k * H, s)
    n = dict(st.query("SELECT strategie, COUNT(*) FROM lab_tranzactii WHERE strategie LIKE 'exp_d10%' "
                      "GROUP BY strategie"))
    assert set(lab.state["exp_d10_stop"]["pos"]) == set(lab.state["exp_d10_vol"]["pos"]), lab.state["exp_d10_vol"]["pos"]
    assert n.get("exp_d10_stop", 0) == n.get("exp_d10_vol", 0), n
    ok(f"după 12 ore: aceleași poziții și același număr de tranzacții în ambele brațe ({n.get('exp_d10_stop', 0)})")

    rk_ = {r["id"]: r for r in lab.ranking(s)}
    rs, rv = rk_["exp_d10_stop"], rk_["exp_d10_vol"]
    for key in ("scadere_max_orara_pct", "es95_zi_pct", "sharpe_zi", "expunere_medie", "cost_pe_capital_pct", "d10"):
        assert key in rs and key in rv, (key, rs)
    assert rv["d10"]["rebalansari_scalate"] == 3 and rv["d10"]["scala_medie"] is not None, rv["d10"]
    assert rs["d10"]["rebalansari_scalate"] == 0 and rs["d10"]["taieri_grup"] >= 2, rs["d10"]
    assert 0 < rv["expunere_medie"] < rs["expunere_medie"] <= labmod.D10_BRUT, (rv["expunere_medie"], rs["expunere_medie"])
    assert "d10" not in rk_["exp_d2_b04_rez"] and rk_["exp_d2_b04_rez"]["expunere_medie"] is not None
    ok(f"raportul: expunere brută medie {rs['expunere_medie']}× (stop) față de {rv['expunere_medie']}× (scalat), "
       f"scăderea pe equity orar, ES 95% pe zile, Sharpe zilnic, cost pe capital")


if __name__ == "__main__":
    print("[LAB] 05 — D10: dimensionare după volatilitate în laborator")
    test_functii()
    test_d10()
    print(f"OK: {len(PASSED)} verificări")
