import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 03 — experimentul D4 (B06, funding și bază) rulează live în laborator.

Două brațe noi, cu cont propriu de 10.000 USD, același coș 2 LONG + 2 SHORT la 00/06/12/18 UTC ca D2:
rangul B04 rezidual scalat în [-1, 1] plus un supliment de ±1.
  - „funding singur” (ablația cerută de protocol): z_168(funding) > 1,5 → -1 (SHORT), < -1,5 → +1 (LONG);
  - „funding și bază”: în plus z_168(bază) > 1 și baza în scădere pe 3 h (simetric pentru LONG).
Baza = 10.000·ln(mijlocul cotației perp / indexul spot Kraken), salvată de laborator la fiecare bară.
Comparatorul „aceeași bază de preț fără supliment” e brațul D2 B04 rezidual.
Pe codul vechi pică: brațele D4 nu există, cotațiile nu au indexul, iar laboratorul nu păstrează baza.
Rulează: python tests/test_lab_03.py"""
import os
import sys
import tempfile

import numpy as np
import pandas as pd

TMP = tempfile.mkdtemp(prefix="pariuai_lab03_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pariuai import config  # noqa: E402
from pariuai import laborator as labmod  # noqa: E402
from pariuai.laborator import Laborator  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
BTC = "BTC/USD:USD"
A = [f"A{i}/USD:USD" for i in range(12)]
T = int(pd.Timestamp("2026-11-30 23:00", tz="UTC").timestamp() * 1000)  # bara care se închide la 00:00 UTC
START = T - 17 * 24 * H
A5, A6, A7 = A[5], A[6], A[7]


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _magazin(path):
    st = Store(path)
    rng = np.random.default_rng(3)
    rows, fr, bz = [], [], []
    for i, s in enumerate(A + [BTC]):
        px = 10.0 if s != BTC else 60000.0
        for t in range(START, T + 1, H):
            g = (i - 5.5) * 0.002 if (s != BTC and t > T - 30 * H) else 0.0
            px *= float(np.exp(g + 0.004 * rng.standard_normal()))
            usd = 1e8 if s == BTC else (20 - i) * 1e5
            rows.append((s, t, px, px * 1.002, px * 0.998, px, usd / px))
        # funding orar (eticheta = ora la care rata e cunoscută), cu variație, până la închiderea barei T
        for t in range(START + H, T + 2 * H, H):
            fr.append((s, t, 1e-5 + 2e-6 * rng.standard_normal()))
        # baza perp–index din trecut (cum ar fi salvat-o laboratorul la fiecare bară)
        for t in range(T - 171 * H, T, H):
            b = 2.0 * rng.standard_normal()
            if t == T - 3 * H:
                b = {A5: -30.0, A6: 10.0}.get(s, b)
            bz.append((t, s, 100.0 * np.exp(b / 1e4), 100.0))
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    st.executemany("INSERT OR REPLACE INTO funding VALUES (?,?,?)", fr)
    # bara T: A5 cu funding foarte negativ, A6 foarte pozitiv; A7: rată foarte mare dar abia la ora T+2 (viitor)
    st.executemany("INSERT OR REPLACE INTO funding VALUES (?,?,?)",
                   [(A5, T + H, -2e-4), (A6, T + H, 2e-4), (A7, T + 2 * H, 5e-4)])
    return st, bz


def _tickers(st, bz_now):
    b = st.df("SELECT symbol, c FROM candles WHERE ts=?", (T,)).set_index("symbol")["c"]
    return {s: {"last": float(px), "mid": float(px), "index": float(px) / np.exp(bz_now.get(s, 0.0) / 1e4)}
            for s, px in b.items()}


def _pas(lab, st, s, tickers):
    b = st.df("SELECT symbol, ts, o, h, l, c FROM candles WHERE ts=?", (T,))
    D = pd.DataFrame({"symbol": b["symbol"], "ts": T, "c": b["c"], "vol24": 0.004, "atr_pct": 0.004,
                      "clasa": "crypto", "semnal": 0.0, "consens": 0, "miscare_asteptata": 0.0, "semnal_rang": 0.0})
    lab.step(b, D, s, {}, {}, BTC, {}, None, tickers=tickers)


def _lab(tag, bz_now):
    st, bz = _magazin(os.path.join(TMP, f"{tag}.db"))
    lab = Laborator(st)
    lab.file = lab.file.with_name(f"lab_{tag}.json")
    st.executemany("INSERT OR IGNORE INTO lab_baza VALUES (?,?,?,?)", bz)
    _pas(lab, st, config.load(), _tickers(st, bz_now))
    return lab, st


def test_d4_bratele_si_suplimentul():
    # A5: funding negativ extrem, baza joasă (z < -1) și în urcare pe 3 h (-30 → -20 pb): LONG în ambele brațe D4.
    # A6: funding pozitiv extrem, baza sus (z > 1), dar în urcare pe 3 h (10 → 20 pb): SHORT doar în „funding singur”.
    lab, st = _lab("a", {A5: -20.0, A6: 20.0})
    exp = {r[0]: r[1] for r in st.query("SELECT id, sursa FROM lab_strategii WHERE sursa LIKE 'experiment%'")}
    assert len(exp) == len(labmod.EXPERIMENTE) == 33, sorted(exp)  # [LAB] 04: +2 D5; 05: +2 D10; 06: +3 D3; 09: +5 U3; 14: +4 M8; 18: +3 M12; 24: +3 U3 învățare
    assert exp["exp_d4_fund"] == exp["exp_d4_fund_baza"] == "experiment D4", exp
    assert sum(v == "experiment D2" for v in exp.values()) == 5 and sum(v == "experiment D1" for v in exp.values()) == 4
    ok("D4: 2 brațe noi pornite, fiecare cu cont propriu de 10.000 USD (funding singur; funding și bază)")
    n = st.query("SELECT COUNT(*) FROM lab_baza WHERE ts=?", (T,))[0][0]
    assert n == len(A) + 1, n
    ok(f"baza perp–index a barei se salvează din cotații ({n} piețe)")
    R = lab.clasament(T, pd.DataFrame(), BTC)
    assert R.loc[A5, "z_funding"] < -1.5 and R.loc[A6, "z_funding"] > 1.5, R[["z_funding"]]
    assert abs(R.loc[A7, "z_funding"]) < 5 and R.loc[A7, "d4_fund"] == R.loc[A7, "d4_fund_baza"]
    ok("z_funding din rata cunoscută la închiderea barei; rata de la ora următoare (A7) nu e folosită")
    pos = lambda sid: {k: v["side"] for k, v in lab.state[sid]["pos"].items()}  # noqa: E731
    base, f, fb = pos("exp_d2_b04_rez"), pos("exp_d4_fund"), pos("exp_d4_fund_baza")
    assert A5 not in base and A6 not in base, base
    assert f.get(A5) == 1 and f.get(A6) == -1 and len(f) == 4, f
    ok("funding singur: A5 (funding negativ extrem) urcă în LONG, A6 (pozitiv extrem) coboară în SHORT")
    assert fb.get(A5) == 1 and A6 not in fb and len(fb) == 4, fb
    shorts_base = {k for k, v in base.items() if v < 0}
    assert {k for k, v in fb.items() if v < 0} == shorts_base, (fb, base)
    ok("funding și bază: A5 LONG (baza joasă și în urcare); A6 nu e SHORT, baza ei crește pe 3 h")
    rk = {r["id"]: r for r in lab.ranking(config.load())}
    r = rk["exp_d4_fund"]
    assert r["intrari_cos"] == 4 and "funding_usd" in r and r["sursa"] == "experiment D4", r
    ok("raportul brațului: intrări în coș și funding încasat/plătit, separat de cost")


def test_baza_comprimata_si_fara_index():
    # A6: baza sus (z > 1) și în scădere pe 3 h (10 → 8 pb): SHORT în ambele brațe D4.
    lab, st = _lab("b", {A5: -20.0, A6: 8.0})
    fb = {k: v["side"] for k, v in lab.state["exp_d4_fund_baza"]["pos"].items()}
    assert fb.get(A6) == -1 and fb.get(A5) == 1, fb
    ok("funding și bază: A6 SHORT când funding e extrem, baza e sus și scade pe 3 h")
    # fără index în cotații (fluxul de rezervă) nu se salvează nimic și brațul rămâne pe funding + preț, fără eroare
    st2, _bz = _magazin(os.path.join(TMP, "c.db"))
    lab2 = Laborator(st2)
    lab2.file = lab2.file.with_name("lab_c.json")
    tk = {s: {"last": 1.0, "mid": 1.0, "index": 0.0} for s in A + [BTC]}
    _pas(lab2, st2, config.load(), tk)
    assert st2.query("SELECT COUNT(*) FROM lab_baza")[0][0] == 0
    fb2 = {k: v["side"] for k, v in lab2.state["exp_d4_fund_baza"]["pos"].items()}
    b2 = {k: v["side"] for k, v in lab2.state["exp_d2_b04_rez"]["pos"].items()}
    assert fb2 == b2 and len(fb2) == 4, (fb2, b2)
    ok("fără index: nicio bază salvată, „funding și bază” nu are supliment (ținta = B04 rezidual), fără eroare")


def test_cotatii_cu_index():
    from pariuai.exchange import KrakenExchange

    class _C:
        def fetch_tickers(self):
            return {"ETH/USD:USD": {"last": 3000.0, "bid": 2999.0, "ask": 3001.0, "quoteVolume": 1e6,
                                    "info": {"markPrice": "3000.5", "indexPrice": "2998.0", "fundingRate": "0.3"}},
                    "OLD/USD:USD": {"last": 2.0, "info": {}}}

    ex = KrakenExchange.__new__(KrakenExchange)
    ex.ccxt = _C()
    t = ex.tickers()
    assert t["ETH/USD:USD"]["index"] == 2998.0 and t["ETH/USD:USD"]["mid"] == 3000.0, t
    assert t["OLD/USD:USD"]["index"] == 0.0 and t["OLD/USD:USD"]["mid"] == 2.0
    ok("cotațiile Kraken aduc indexul spot și mijlocul cotației (0 când lipsesc)")


if __name__ == "__main__":
    print("[LAB] 03 — D4: funding și bază în laborator")
    for fn in (test_d4_bratele_si_suplimentul, test_baza_comprimata_si_fara_index, test_cotatii_cu_index):
        fn()
    print(f"OK: {len(PASSED)} verificări")
