import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 01 — tipuri de strategie în laborator: experimentele D1 (acoperire × ieșire 24 h) și D2 (selecție relativă
2 LONG + 2 SHORT la 00/06/12/18 UTC, comparator B04, rangul AI, B05, control aleator), fiecare cu cont propriu de
10.000 USD, același flux și același model de execuție. Pe codul vechi laboratorul avea doar variante de parametri.
Rulează: python tests/test_lab_01.py"""
import json
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_lab01_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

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


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def build_market(seed=3):
    """45 de altcoins + BTC + un stablecoin + o acțiune. Momentum cunoscut: A00 > A01 > ... ; A43 < A42 < ...;
    A40 are cel mai mare salt, dar volum mic (în afara primelor 40); NEW are doar 100 de ore de istoric."""
    rng = np.random.default_rng(seed)
    ts = T_END - (N_HIST - 1) * H + np.arange(N_HIST + N_FWD) * H
    n = len(ts)
    syms = [f"A{i:02d}/USD:USD" for i in range(45)] + [BTC, "USDT/USD:USD", "AAPLX/USD:USD", "NEW/USD:USD"]
    drift = {s: 0.0 for s in syms}
    drift.update({"A00/USD:USD": 0.010, "A01/USD:USD": 0.006, "A43/USD:USD": -0.010, "A42/USD:USD": -0.006,
                  "A40/USD:USD": 0.030, "NEW/USD:USD": 0.030, "USDT/USD:USD": 0.0, "AAPLX/USD:USD": 0.02})
    rows = []
    for s in syms:
        r = rng.normal(0, 0.002, n) + drift[s]
        if s == "A02/USD:USD":  # sare puternic după prima rebalansare: la a treia intră în locul lui A01
            r[N_HIST + 5:] += 0.08
        if s == "USDT/USD:USD":
            r = rng.normal(0, 0.0001, n)
        c = 10.0 * np.exp(np.cumsum(r))
        vol = 1e3 if s == "A40/USD:USD" else (5e6 if s in ("A00/USD:USD", "A01/USD:USD", "A42/USD:USD",
                                                           "A43/USD:USD", "A02/USD:USD") else 1e6)
        for j in range(n):
            if s == "NEW/USD:USD" and j < n - 100:
                continue
            rows.append((s, int(ts[j]), float(c[j - 1] if j else c[j]), float(c[j] * 1.0005), float(c[j] * 0.9995),
                         float(c[j]), vol / c[j]))
    return pd.DataFrame(rows, columns=["symbol", "ts", "o", "h", "l", "c", "v"])


def decided_at(cd, t, semnal=None, rang=None):
    b = cd[cd["ts"] == t].copy()
    b["semnal"] = 0.0
    b["semnal_rang"] = 0.0
    b["consens"] = 0
    b["atr_pct"] = 0.01
    b["vol24"] = 0.004
    b["miscare_asteptata"] = 0.0
    b["clasa"] = ["actiuni" if s.startswith("AAPLX") else "crypto" for s in b["symbol"]]
    for s, v in (semnal or {}).items():
        b.loc[b["symbol"] == s, ["semnal", "consens", "miscare_asteptata"]] = [v, 4, 0.05]
    for s, v in (rang or {}).items():
        b.loc[b["symbol"] == s, "semnal_rang"] = v
    return b


def new_lab(tag, cd_hist):
    st = Store(os.path.join(TMP, f"{tag}.db"))
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", list(cd_hist.itertuples(index=False, name=None)))
    lab = Laborator(st)
    lab.file = lab.file.with_name(f"lab_{tag}.json"); lab.state = {}; lab.last_bar = None
    return lab, st


def step(lab, st, cd, t, s, semnal=None, rang=None):
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)",
                   list(cd[cd["ts"] == t].itertuples(index=False, name=None)))
    bar = cd[cd["ts"] == t][["symbol", "ts", "o", "h", "l", "c"]]
    lab.step(bar, decided_at(cd, t, semnal, rang), s, {}, {x: 1.0 for x in cd["symbol"].unique()}, BTC, {}, None)


RANG_AI = {"A10/USD:USD": 0.9, "A11/USD:USD": 0.8, "A20/USD:USD": -0.9, "A21/USD:USD": -0.8}


def test_d2_relative_selection():
    s = config.load()
    cd = build_market()
    lab, st = new_lab("d2", cd[cd["ts"] < T_END])
    step(lab, st, cd, T_END, s, rang=RANG_AI)
    exp = {r[0]: (r[1], r[2]) for r in st.query("SELECT id, sursa, params FROM lab_strategii WHERE sursa LIKE 'experiment%'")}
    assert len(exp) == len(labmod.EXPERIMENTE) == 33, sorted(exp)  # [LAB] 03: +2 D4; 04: +2 D5; 05: +2 D10; 06: +3 D3; 09: +5 U3; 14: +4 M8; 18: +3 M12; 24: +3 U3 învățare
    assert sum(v[0] == "experiment D1" for v in exp.values()) == 4 and sum(v[0] == "experiment D2" for v in exp.values()) == 5
    ok("brațe pornite odată, fiecare cu cont propriu de 10.000 USD: D1 (4 celule, cu control înghețat), D2 (5), D4 (2)")
    pos = {k: v["side"] for k, v in lab.state["exp_d2_b04_rez"]["pos"].items()}
    assert pos == {"A00/USD:USD": 1, "A01/USD:USD": 1, "A43/USD:USD": -1, "A42/USD:USD": -1}, pos
    ok("D2 comparator B04 (24 h, skip 1): 2 LONG pe cel mai puternic momentum, 2 SHORT pe cel mai slab; "
       "piața fără volum (A40), cea cu 100 de ore de istoric (NEW), stablecoinul și acțiunea rămân în afară")
    pos_ai = {k: v["side"] for k, v in lab.state["exp_d2_rang_ai"]["pos"].items()}
    assert pos_ai == {"A10/USD:USD": 1, "A11/USD:USD": 1, "A20/USD:USD": -1, "A21/USD:USD": -1}, pos_ai
    ok("D2 rangul AI: LONG pe primele 2 după semnal_rang, SHORT pe ultimele 2")
    eq = labmod.START_EQ
    rk = labmod.params_from_settings(s)["risc"]
    for sid in ("exp_d2_b04_rez", "exp_d2_rang_ai", "exp_d2_b04_brut", "exp_d2_b05", "exp_d2_aleator"):
        P = lab.state[sid]["pos"]
        assert len(P) == 4, (sid, P)
        assert all(p["risk"] <= eq * rk + 1e-6 for p in P.values())
        assert sum(p["units"] * p["entry"] for p in P.values()) <= eq * 1.0 + 1e-6
    ok("fiecare braț D2 are 4 poziții, cu riscul pe tranzacție în limita ta și expunerea brută ≤ 1×")
    al = set(lab.state["exp_d2_aleator"]["pos"])
    lab2, st2 = new_lab("d2b", cd[cd["ts"] < T_END])
    step(lab2, st2, cd, T_END, s, rang=RANG_AI)
    assert set(lab2.state["exp_d2_aleator"]["pos"]) == al
    ok("controlul aleator e reproductibil (seed 20261207 + ora)")
    # bara următoare nu e oră de rebalansare: nimic nou
    t0 = {k: v["t0"] for k, v in lab.state["exp_d2_b04_rez"]["pos"].items()}
    for k in range(1, 6):
        step(lab, st, cd, T_END + k * H, s, rang=RANG_AI)
    assert {k: v["t0"] for k, v in lab.state["exp_d2_b04_rez"]["pos"].items()} == t0
    # la 06:00 ținta rămâne aceeași: simbolurile rămase nu se închid și nu se redeschid
    step(lab, st, cd, T_END + 6 * H, s, rang=RANG_AI)
    assert {k: v["t0"] for k, v in lab.state["exp_d2_b04_rez"]["pos"].items()} == t0
    assert st.query("SELECT COUNT(*) FROM lab_tranzactii WHERE strategie='exp_d2_b04_rez'")[0][0] == 0
    ok("rebalansarea de la 06:00 cu aceeași țintă: 0 închideri, 0 redeschideri (se execută doar schimbarea)")
    for k in range(7, 13):
        step(lab, st, cd, T_END + k * H, s, rang=RANG_AI)
    pos = {k: v["side"] for k, v in lab.state["exp_d2_b04_rez"]["pos"].items()}
    assert pos == {"A02/USD:USD": 1, "A00/USD:USD": 1, "A43/USD:USD": -1, "A42/USD:USD": -1}, pos
    tr = st.query("SELECT symbol, motiv FROM lab_tranzactii WHERE strategie='exp_d2_b04_rez'")
    assert tr == [("A01/USD:USD", "rebalansare")], tr
    assert lab.state["exp_d2_b04_rez"]["pos"]["A00/USD:USD"]["t0"] == T_END
    ok("la 12:00 A02 urcă în top: iese doar A01 („rebalansare”), A02 intră, ceilalți 3 rămân cu intrarea inițială")
    rk = {r["id"]: r for r in lab.ranking(s)}
    r = rk["exp_d2_b04_rez"]
    assert r["tranzactii"] == 1 and r["long_n"] == 1 and r["short_n"] == 0 and r["cost_usd"] > 0, r
    assert "percentila_aleator" in r and "pnl_la_n_egal" in r and "top5_zile_pct" in r
    ok(f"raportul brațului: număr natural, LONG/SHORT separat, cost {r['cost_usd']:.2f} USD, P&L la număr egal, "
       "percentila față de controlul aleator, top 5 zile")


def test_d1_fixed_exit_and_frozen_control():
    s = config.load()
    cd = build_market(seed=5)
    lab, st = new_lab("d1", cd[cd["ts"] < T_END - 3 * H])
    sym = "A00/USD:USD"  # urcă 1%/oră: urmărirea se activează
    step(lab, st, cd, T_END - 3 * H, s, semnal={sym: 0.9})
    P = json.loads(st.query("SELECT params FROM lab_strategii WHERE id='exp_d1_control'")[0][0])
    assert P["prag"] == s["prag_semnal"] and P["urmarire_k"] == s["urmarire_k"] and P["acoperire"] is True, P
    config.save({"prag_semnal": 0.5})
    st_ = {x["id"]: x["p"] for x in lab.strategies(config.load())}
    assert st_["exp_d1_control"]["prag"] == P["prag"] and st_["productie"]["prag"] == 0.5
    config.save({"prag_semnal": s["prag_semnal"]})
    ok("controlul D1 e înghețat: parametrii de azi copiați la înregistrare; „Producție” urmează setările")
    for sid in ("exp_d1_control", "exp_d1_n_act", "exp_d1_h_24", "exp_d1_n_24"):
        assert sym in lab.state[sid]["pos"], sid
    st0 = {sid: lab.state[sid]["pos"][sym]["stop"] for sid in ("exp_d1_control", "exp_d1_h_24")}
    for k in range(-2, 3):
        step(lab, st, cd, T_END + k * H, s, semnal={sym: 0.9})
    assert lab.state["exp_d1_control"]["pos"][sym]["stop"] > st0["exp_d1_control"]
    assert lab.state["exp_d1_h_24"]["pos"][sym]["stop"] == st0["exp_d1_h_24"]
    ok("ieșirea actuală mută stopul după preț; ieșirea fixă 24 h păstrează stopul inițial (fără urmărire)")
    step(lab, st, cd, T_END + 3 * H, s, semnal={sym: -0.9})
    assert lab.state["exp_d1_control"]["pos"].get(sym, {"side": -1})["side"] == -1  # LONG închis (poate intra SHORT)
    assert lab.state["exp_d1_h_24"]["pos"][sym]["side"] == 1
    m = st.query("SELECT motiv FROM lab_tranzactii WHERE strategie='exp_d1_control' AND symbol=?", (sym,))
    assert m and m[0][0] in ("inversare", "stop"), m
    ok("la semnal inversat, celula cu ieșirea actuală iese; celula cu ieșire fixă 24 h ține")
    # acoperirea: celula fără acoperire nu are poziție BTC
    assert lab.state["exp_d1_n_24"]["h_units"] == 0.0 and lab.state["exp_d1_n_act"]["h_units"] == 0.0
    ok("celulele fără acoperire nu țin poziție BTC")


def test_experiments_not_auto_promoted():
    st = Store(os.path.join(TMP, "prom.db"))
    lab = Laborator(st)
    lab.file = lab.file.with_name("lab_prom.json")
    s = config.load()
    lab.ensure_experiments(s)
    assert len(lab.ensure_experiments(s)) == 0  # idempotent
    rng = np.random.default_rng(1)
    eq_p, eq_s, rows = 10000.0, 10000.0, []
    for d in range(40):
        day = (pd.Timestamp("2026-11-01") + pd.Timedelta(days=d)).strftime("%Y-%m-%d")
        rp = rng.normal(0, 0.004)
        eq_p *= 1 + rp; eq_s *= 1 + rp + 0.003 + rng.normal(0, 0.001)
        rows += [("productie", day, eq_p), ("exp_d2_rang_ai", day, eq_s)]
    st.executemany("INSERT OR REPLACE INTO lab_capital VALUES (?,?,?)", rows)
    st.executemany("INSERT INTO lab_tranzactii VALUES (?,?,?,?,?,?,?,?)", [("exp_d2_rang_ai", "X", 1, 0, 1, 0.01, 1.0, "timp")] * 150)
    c = lab.promotion_candidate()
    assert c is None or not str(c["sursa"]).startswith("experiment"), c
    ok("un braț de experiment nu se promovează automat în setări (nu are echivalent acolo); restul promovării rămâne")


if __name__ == "__main__":
    print("[LAB] 01 — tipuri de strategie în laborator (D1, D2):")
    for f in (test_d2_relative_selection, test_d1_fixed_exit_and_frozen_control, test_experiments_not_auto_promoted):
        f()
    print(f"OK: {len(PASSED)} verificări")
