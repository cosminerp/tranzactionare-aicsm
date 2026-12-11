import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 04 — experimentul D5 (B07, SHORT după salt eșuat) rulează live în laborator.

Două brațe noi, cu cont propriu de 10.000 USD, pe coșul D2 B04 rezidual (2 LONG + 2 SHORT la 00/06/12/18 UTC):
  - „b07”: salt 3 h > 2σ√3 la t-1, z_168(log volum USD) > 2, ΔOI 3 h > 0, închiderea t sub minimul barei t-1;
  - „salt” (ablația): același salt la t, fără confirmare.
La orice oră, evenimentul intră SHORT în locul shortului cel mai slab din coș, cu același risc, 6 h sau stopul comun;
maximum un eveniment pe simbol în 24 h. Comparatorul pereche: shortul înlocuit, pe aceeași fereastră.
Pe codul vechi pică: brațele D5 nu există.
Rulează: python tests/test_lab_04.py"""
import os
import sys
import tempfile

import numpy as np
import pandas as pd

TMP = tempfile.mkdtemp(prefix="pariuai_lab04_")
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
# A3: salt eșuat complet (b07). A4: salt fără confirmare la t. A5: salt chiar la t (ablația „salt”).
# A6: salt eșuat, dar OI în scădere. A7: salt eșuat, fără OI. A8: salt eșuat, spreadul de acum peste P75.
A3, A4, A5, A6, A7, A8, A9 = A[3], A[4], A[5], A[6], A[7], A[8], A[9]
SALT_T1 = {A3: 0.94, A4: 1.0, A6: 0.94, A7: 0.94, A8: 0.94}  # bara t după saltul de la t-3..t-1


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _magazin(path):
    st = Store(path)
    rng = np.random.default_rng(4)
    rows, ir = [], []
    for i, s in enumerate(A + [BTC]):
        px = 10.0 if s != BTC else 60000.0
        for t in range(START, T + 1, H):
            o = px
            g = (i - 5.5) * 0.0005 if (s != BTC and t > T - 30 * H) else 0.0
            px *= float(np.exp(g + 0.004 * rng.standard_normal()))
            usd = (1e8 if s == BTC else (20 - i) * 1e5) * float(np.exp(0.2 * rng.standard_normal()))
            if s in SALT_T1 and T - 3 * H <= t <= T - H:
                px = o * 1.04
                usd *= 30 if t == T - H else 1
            if s in SALT_T1 and t == T:
                px = o * SALT_T1[s]
                usd *= 0.3 if s == A4 else 1  # A4: volum mic la t, deci nici ablația „salt” nu îl prinde
            if s == A5 and T - 2 * H <= t <= T:
                px = o * 1.04
                usd *= 30 if t == T else 1
            rows.append((s, t, o, max(o, px) * 1.002, min(o, px) * 0.998, px, usd / px))
        if s == A7 or s == BTC:
            continue
        for t in range(T - 169 * H, T + 1, H):  # instantaneele de la închiderea fiecărei bare (ca `inregistrari`)
            oi = 1000.0
            if s in (A3, A4, A5, A8):
                oi = 1000.0 + (t - (T - 169 * H)) / H  # OI în creștere
            elif s == A6:
                oi = 2000.0 - (t - (T - 169 * H)) / H  # OI în scădere
            sp = 0.05 if (s == A8 and t == T) else 0.001 * (1 + 0.1 * rng.standard_normal())
            ir.append((t, s, px, px, sp, 0.0, oi, 1e6))
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    st.executemany("INSERT OR REPLACE INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", ir)
    return st


def _pas(lab, st, s, t):
    b = st.df("SELECT symbol, ts, o, h, l, c FROM candles WHERE ts=?", (t,))
    D = pd.DataFrame({"symbol": b["symbol"], "ts": t, "c": b["c"], "vol24": 0.004, "atr_pct": 0.004,
                      "clasa": "crypto", "semnal": 0.0, "consens": 0, "miscare_asteptata": 0.0, "semnal_rang": 0.0})
    lab.step(b, D, s, {}, {}, BTC, {}, None)
    return b, D


def _plat(st, t):
    """Bara t cu prețuri neschimbate față de bara anterioară (plat), pentru toate piețele."""
    prev = st.df("SELECT symbol, c FROM candles WHERE ts=?", (t - H,))
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)",
                   [(s, t, c, c, c, c, 1e4) for s, c in zip(prev["symbol"], prev["c"])])


def pos(lab, sid):
    return {k: v["side"] for k, v in lab.state[sid]["pos"].items()}


def test_d5():
    st = _magazin(os.path.join(TMP, "a.db"))
    # o bară din viitor (T+1 h) cu salt uriaș pe A9 nu are voie să conteze la decizia barei T
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", [(A9, T + H, 10, 20, 10, 20, 1e9)])
    lab = Laborator(st)
    s = config.load()
    b, D = _pas(lab, st, s, T)
    exp = {r[0]: r[1] for r in st.query("SELECT id, sursa FROM lab_strategii WHERE sursa LIKE 'experiment%'")}
    assert len(exp) == len(labmod.EXPERIMENTE) == 33, sorted(exp)  # [LAB] 05: +2 D10; 06: +3 D3; 09: +5 U3; 14: +4 M8; 18: +3 M12; 24: +3 U3 învățare
    assert exp["exp_d5_b07"] == exp["exp_d5_salt"] == "experiment D5", exp
    ok("D5: 2 brațe noi pornite, fiecare cu cont propriu de 10.000 USD (salt eșuat; același salt fără confirmare)")

    R = lab.clasament(T, D.set_index("symbol"), BTC)
    b07 = set(R.index[R["d5_b07"] > 0])
    salt = set(R.index[R["d5_salt"] > 0])
    assert b07 == {A3}, (b07, R.loc[[A3, A4, A6, A7, A8], ["d5_z3", "d5_zvol", "d5_doi"]])
    ok("B07 doar pe A3: A4 fără confirmare, A6 cu OI în scădere, A7 fără OI, A8 cu spreadul peste P75 — respinse")
    assert salt == {A5}, (salt, R.loc[[A3, A5], ["d5_z3", "d5_zvol", "d5_doi"]])
    assert A9 not in b07 | salt
    ok("ablația „salt” doar pe A5 (salt cu volum la t); bara din viitor (A9, T+1 h) nu e folosită")

    base, d5, sa = pos(lab, "exp_d2_b04_rez"), pos(lab, "exp_d5_b07"), pos(lab, "exp_d5_salt")
    assert len(base) == 4 and A3 not in [k for k, v in base.items() if v < 0], base
    acc = lab.state["exp_d5_b07"]
    ev = acc["pos"][A3]
    assert d5[A3] == -1 and ev["ev"] == 1, d5
    sh_base = sorted((k for k, v in base.items() if v < 0), key=lambda k: R.loc[k, "b04_rez"])
    assert ev["ev_vs"] == sh_base[-1] and sh_base[-1] not in d5 and d5.get(sh_base[0]) == -1, (ev, base, d5)
    tr = st.df("SELECT symbol, motiv FROM lab_tranzactii WHERE strategie='exp_d5_b07'")
    assert set(tr.loc[tr["motiv"] == "D5 înlocuit", "symbol"]) == {sh_base[-1]}, tr
    assert (base.get(A3) == 1) == (set(tr.loc[tr["motiv"] == "D5 inversare", "symbol"]) == {A3}), (base, tr)
    ok(f"A3 intră SHORT în locul shortului cel mai slab din coș ({sh_base[-1].split('/')[0]}), cu același risc")
    assert abs(ev["risk"] - lab.state["exp_d2_b04_rez"]["pos"][sh_base[-1]]["risk"]) < 1e-6, ev
    assert sa.get(A5) == -1 and lab.state["exp_d5_salt"]["pos"][A5]["ev"] == 1, sa

    # 6 bare plate: rebalansarea de la 06:00 nu atinge evenimentul, care se închide după 6 h
    for k in range(1, 7):
        _plat(st, T + k * H)
        _pas(lab, st, s, T + k * H)
        if k == 5:  # bara care se închide la 06:00 UTC: rebalansare
            p5 = pos(lab, "exp_d5_b07")
            assert p5.get(A3) == -1 and sum(1 for v in p5.values() if v < 0) == 2, p5
    assert A3 not in pos(lab, "exp_d5_b07")
    tr = st.df("SELECT symbol, motiv, t0, t1 FROM lab_tranzactii WHERE strategie='exp_d5_b07' AND symbol=?", (A3,))
    last = tr.iloc[-1]
    assert last["motiv"] == "D5 6 h" and int(last["t1"]) - int(last["t0"]) == 6 * H, tr
    ok("evenimentul ocupă locul shortului înlocuit la rebalansare și se închide după 6 h")
    d5ev = lab.state["exp_d5_b07"]["d5_ev"]
    assert len(d5ev) == 1 and d5ev[0][2] == A3 and d5ev[0][3] == sh_base[-1] and d5ev[0][5] is not None, d5ev
    rk = {r["id"]: r for r in lab.ranking(s)}
    r5 = rk["exp_d5_b07"]["d5"]
    assert r5["inchise"] == 1 and r5["incremental_pb"] is not None and r5["squeeze_max_pb"] is not None, r5
    assert "d5" not in rk["exp_d2_b04_rez"]
    ok(f"raportul D5: câștig incremental față de shortul înlocuit ({r5['incremental_pb']} pb), squeeze maxim")

    # maximum un eveniment pe simbol în 24 h: A3 din nou semnalat la T+6 h nu mai intră; A9 (nou) intră
    t6 = T + 6 * H
    R6 = lab.clasament(t6, D.set_index("symbol"), BTC).copy()
    R6.loc[[A3, A9], "d5_b07"] = 1.0
    R6.loc[[A3, A9], "d5_z3"] = 5.0
    lab._rank_cache = (t6, R6)
    b6 = st.df("SELECT symbol, ts, o, h, l, c FROM candles WHERE ts=?", (t6,)).set_index("symbol")
    lab._bar = b6
    acc = lab.state["exp_d5_b07"]
    strat = [x for x in lab.strategies(s) if x["id"] == "exp_d5_b07"][0]
    lab._d5_evenimente("exp_d5_b07", acc, strat["p"], b6, D.set_index("symbol"), t6, {}, BTC, 0.0)
    p6 = pos(lab, "exp_d5_b07")
    assert A3 not in p6 and p6.get(A9) == -1, p6
    ok("maximum un eveniment pe simbol în 24 h (A3 ignorat la +6 h), un simbol nou intră")


if __name__ == "__main__":
    print("[LAB] 04 — D5: SHORT după salt eșuat în laborator")
    test_d5()
    print(f"OK: {len(PASSED)} verificări")
