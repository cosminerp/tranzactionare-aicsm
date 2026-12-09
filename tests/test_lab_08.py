import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 08 — umbra „execuție la mijloc”: fiecare tranzacție a laboratorului e recalculată, pereche, cu umplerea la
mijlocul cotației (bid+ask)/2 ± jumătate de spread, în loc de ultima tranzacție (închiderea barei) ± jumătate de spread.

De ce: închiderea unei lumânări cade pe bid sau pe ask. Un braț care alege piețele după închidere (B05, rangul AI)
câștigă în simulare o parte din saltul bid/ask, care în realitate nu se poate încasa (propunerea [AI] 14:12; pe 60 de
zile, B05: +3,7 pb pe poziție numai din salt, t 5,0). Banii brațelor nu se schimbă; umbra e doar raport.
Pe codul vechi pică: tabelul `lab_mijloc` și raportul `mijloc` din clasament lipsesc.
Rulează: python tests/test_lab_08.py"""
import os
import sys
import tempfile

import numpy as np
import pandas as pd

TMP = tempfile.mkdtemp(prefix="pariuai_lab08_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pariuai import config  # noqa: E402
from pariuai.laborator import FEE, SLIP, Laborator  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
BTC = "BTC/USD:USD"
A = [f"A{i}/USD:USD" for i in range(12)]
T = int(pd.Timestamp("2026-11-30 23:00", tz="UTC").timestamp() * 1000)  # bara care se închide la 00:00 UTC
START = T - 17 * 24 * H
SALT = 0.002  # închiderea e cu 20 pb peste mijloc (ultima tranzacție la ask)
SID = "exp_d2_b04_rez"


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _magazin(path, pana_la):
    st = Store(path)
    rng = np.random.default_rng(8)
    rows = []
    for i, s in enumerate(A + [BTC]):
        px = 10.0 if s != BTC else 60000.0
        for t in range(START, pana_la + 1, H):
            g = (i - 5.5) * 0.002 if (s != BTC and t > T - 30 * H) else 0.0
            px *= float(np.exp(g + 0.004 * rng.standard_normal()))
            usd = 1e8 if s == BTC else (20 - i) * 1e5
            rows.append((s, t, px, px * 1.002, px * 0.998, px, usd / px))
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    return st


def _cotatii(b, salt):
    return {s: {"mid": float(c) / (1.0 + salt), "last": float(c), "spread": 0.0005} for s, c in zip(b["symbol"], b["c"])}


def _pas(lab, st, ts, s, salt=None):
    b = st.df("SELECT symbol, ts, o, h, l, c FROM candles WHERE ts=?", (ts,))
    D = pd.DataFrame({"symbol": b["symbol"], "ts": ts, "c": b["c"], "vol24": 0.004, "atr_pct": 0.004,
                      "clasa": "crypto", "semnal": 0.0, "consens": 0, "miscare_asteptata": 0.0, "semnal_rang": 0.0})
    lab.step(b, D, s, {}, {}, BTC, {}, None, tickers=None if salt is None else _cotatii(b, salt))
    return b.set_index("symbol")


def test_intrare_si_iesire_pereche():
    st = _magazin(os.path.join(TMP, "a.db"), T + 2 * H)
    lab = Laborator(st)
    lab.file = lab.file.with_name("lab_a.json")
    s = config.load()
    _pas(lab, st, T - H, s, SALT)
    b = _pas(lab, st, T, s, SALT)  # 00:00 UTC: rebalansare, închiderea cu 20 pb peste mijloc
    pos = lab.state[SID]["pos"]
    assert len(pos) == 4, pos
    for sym, p in pos.items():
        c = float(b.loc[sym, "c"])
        exp_e = c * (1 + p["side"] * (SLIP + 0.0005 / 2))
        exp_m = c / (1 + SALT) * (1 + p["side"] * (SLIP + 0.0005 / 2))
        assert abs(p["entry"] - exp_e) < 1e-9 * c and abs(p["mij0"] - exp_m) < 1e-9 * c, (sym, p)
    ok("intrarea reală rămâne la închidere ± cost; intrarea pereche e la mijloc ± același cost")

    b1 = _pas(lab, st, T + H, s, 0.0)  # bara următoare: închiderea = mijlocul
    acc = lab.state[SID]
    cash0 = acc["cash"]
    lo = next(k for k, p in acc["pos"].items() if p["side"] > 0)
    sh = next(k for k, p in acc["pos"].items() if p["side"] < 0)
    p_lo, p_sh = dict(acc["pos"][lo]), dict(acc["pos"][sh])
    lab._close(SID, acc, lo, float(b1.loc[lo, "c"]), T + H, "rebalansare", {})
    stop_px = p_sh["entry"] * 1.01
    lab._close(SID, acc, sh, stop_px, T + H, "stop", {})
    m = st.df("SELECT * FROM lab_mijloc WHERE strategie=? ORDER BY symbol", (SID,)).set_index("symbol")
    assert set(m.index) == {lo, sh}, m
    tr = st.df("SELECT symbol, pnl FROM lab_tranzactii WHERE strategie=?", (SID,)).set_index("symbol")["pnl"]
    for sym, p in ((lo, p_lo), (sh, p_sh)):
        assert abs(m.loc[sym, "pnl"] - tr[sym]) < 1e-9, (sym, m.loc[sym], tr[sym])
        # ieșirea e aceeași (mijlocul = închiderea; la stop, nivelul stopului), deci diferența e doar intrarea
        dif = p["side"] * p["units"] * (p["entry"] - p["mij0"])
        assert abs((m.loc[sym, "pnl_mijloc"] - m.loc[sym, "pnl"]) - dif) < 1e-6, (sym, dif, m.loc[sym])
    assert m.loc[lo, "pnl_mijloc"] > m.loc[lo, "pnl"] and m.loc[sh, "pnl_mijloc"] < m.loc[sh, "pnl"], m
    assert abs(acc["cash"] - cash0 - float(tr.sum())) < 1e-6, "umbra nu atinge banii brațului"
    ok("ieșirea pereche: la închidere → mijlocul, la stop → același nivel; LONG câștigă saltul, SHORT îl pierde")

    # o poziție deschisă înainte de umbră (fără „mij0”) nu se numără
    other = next(k for k in acc["pos"])
    del acc["pos"][other]["mij0"]
    lab._close(SID, acc, other, float(b1.loc[other, "c"]), T + H, "rebalansare", {})
    assert st.df("SELECT COUNT(*) AS n FROM lab_mijloc WHERE strategie=?", (SID,))["n"].iloc[0] == 2
    assert int(acc.get("mij_lipsa", 0)) == 0, acc.get("mij_lipsa")
    ok("pozițiile vechi (deschise înainte de umbră) nu intră în umbră și nu sunt numărate lipsă")

    rk = {r["id"]: r for r in lab.ranking(s)}
    mj = rk[SID]["mijloc"]
    assert mj["tranzactii"] == 2, mj
    assert abs(mj["salt_usd"] - float((m["pnl"] - m["pnl_mijloc"]).sum())) < 0.01, mj
    assert mj["salt_long_pb"] < 0 < mj["salt_short_pb"], mj
    assert rk["exp_d2_aleator"]["mijloc"] is None or rk["exp_d2_aleator"]["mijloc"]["tranzactii"] >= 0
    ok(f"clasamentul arată umbra pe braț: {mj['tranzactii']} tranzacții, salt {mj['salt_usd']} USD")


def test_umbra_nu_schimba_tranzactiile():
    """Aceleași lumânări, cu și fără cotații: aceleași tranzacții, același P&L, aceiași bani pe fiecare braț."""
    res = {}
    for nume, salt in (("cu", SALT), ("fara", None)):
        st = _magazin(os.path.join(TMP, f"{nume}.db"), T + 30 * H)
        lab = Laborator(st)
        lab.file = lab.file.with_name(f"lab_{nume}.json")
        s = config.load()
        for k in range(-1, 31):
            _pas(lab, st, T + k * H, s, salt)
        tr = st.df("SELECT strategie, symbol, side, t0, t1, ret, pnl, motiv FROM lab_tranzactii "
                   "ORDER BY strategie, t1, symbol")
        cash = {k: round(v["cash"], 9) for k, v in lab.state.items() if isinstance(v, dict) and "cash" in v}
        n_mij = int(st.df("SELECT COUNT(*) AS n FROM lab_mijloc")["n"].iloc[0])
        lipsa = sum(int(v.get("mij_lipsa", 0) or 0) for v in lab.state.values() if isinstance(v, dict))
        res[nume] = (tr, cash, n_mij, lipsa)
    (tr1, c1, n1, l1), (tr2, c2, n2, l2) = res["cu"], res["fara"]
    assert len(tr1) > 0 and len(tr1) == len(tr2), (len(tr1), len(tr2))
    pd.testing.assert_frame_equal(tr1.reset_index(drop=True), tr2.reset_index(drop=True))
    assert c1 == c2, "banii brațelor diferă"
    assert n1 > 0 and l1 == 0, (n1, l1)
    assert n2 == 0 and l2 == len(tr2), (n2, l2, len(tr2))
    ok(f"cu și fără cotații: aceleași {len(tr1)} tranzacții și aceiași bani; umbra are {n1} rânduri, fără cotații 0")


if __name__ == "__main__":
    print("[LAB] 08 — umbra „execuție la mijloc”")
    test_intrare_si_iesire_pereche()
    test_umbra_nu_schimba_tranzactiile()
    print(f"OK: {len(PASSED)} verificări")
