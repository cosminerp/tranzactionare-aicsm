import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 02 — un braț al laboratorului nu mai amuțește pentru totdeauna la 9% sub maxim.

De la 90% din stopul total (9% sub maxim) laboratorul nu mai deschide nimic. Fără poziții deschise, capitalul nu mai
poate nici crește, nici scădea până la stopul total de 10% (care reia contul a doua zi), deci brațul rămânea mut pentru
totdeauna. În reluarea pe 90 de zile a brațelor D2 (lumânări Kraken, același model de execuție), toate amuțeau după
13–29 de zile. Acum: stop total notat, pauză până a doua zi, apoi brațul tranzacționează din nou.
Pe codul vechi pică: brațul la -9,5% fără poziții nu notează nimic și nu mai deschide nimic.
Rulează: python tests/test_lab_02.py"""
import os
import sys
import tempfile
import time

import numpy as np
import pandas as pd

TMP = tempfile.mkdtemp(prefix="pariuai_lab02_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pariuai import config  # noqa: E402
from pariuai.laborator import Laborator  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
BTC = "BTC/USD:USD"
A = [f"A{i}/USD:USD" for i in range(12)]
T = int(pd.Timestamp("2026-11-30 23:00", tz="UTC").timestamp() * 1000)  # bara care se închide la 00:00 UTC
START = T - 17 * 24 * H


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _magazin(path, pana_la):
    st = Store(path)
    rng = np.random.default_rng(3)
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


def _pas(lab, st, ts, s):
    b = st.df("SELECT symbol, ts, o, h, l, c FROM candles WHERE ts=?", (ts,))
    D = pd.DataFrame({"symbol": b["symbol"], "ts": ts, "c": b["c"], "vol24": 0.004, "atr_pct": 0.004,
                      "clasa": "crypto", "semnal": 0.0, "consens": 0, "miscare_asteptata": 0.0, "semnal_rang": 0.0})
    lab.step(b, D, s, {}, {}, BTC, {}, None)


def test_bratul_nu_amuteste():
    st = _magazin(os.path.join(TMP, "b.db"), T + 24 * H)
    lab = Laborator(st)
    lab.file = lab.file.with_name("lab_b.json")
    s = config.load()
    _pas(lab, st, T - H, s)
    ids = {r[0] for r in st.query("SELECT id FROM lab_strategii")}
    sid, alt = "exp_d2_b04_brut", "exp_d2_b04_rez"
    assert sid in ids and alt in ids, ids
    acc = lab.state[sid]
    acc.update({"cash": 9050.0, "peak": 10000.0, "pos": {}, "h_units": 0.0})
    _pas(lab, st, T, s)  # 00:00 UTC: oră de rebalansare
    acc = lab.state[sid]
    assert not acc["pos"] and acc["stop_total"] == 1 and acc["pauza"] == "2026-12-02", acc
    assert abs(acc["peak"] - 9050.0) < 1e-6, acc["peak"]
    assert len(lab.state[alt]["pos"]) == 4, lab.state[alt]
    ok("brațul la -9,5% fără poziții: stop total notat (1), pauză până a doua zi, maximul reluat de la 9.050 USD; "
       "celelalte brațe nu sunt atinse (B04 rezidual deschide 2 LONG + 2 SHORT)")
    # un braț la -9,5% care încă are poziții: regula nouă nu-l atinge (pozițiile își urmează stopurile)
    b2 = lab.state[alt]
    n_poz = len(b2["pos"])
    b2["cash"] -= 950.0
    b2["peak"] = max(b2["peak"], 10000.0)
    for k in range(1, 25):
        _pas(lab, st, T + k * H, s)
        if k == 1:
            assert lab.state[alt]["stop_total"] == 0 and len(lab.state[alt]["pos"]) <= n_poz, lab.state[alt]
    acc = lab.state[sid]
    assert acc["pauza"] is None and len(acc["pos"]) == 4, acc
    assert sum(p["side"] for p in acc["pos"].values()) == 0
    ok("a doua zi la 00:00 UTC brațul tranzacționează din nou: 2 LONG + 2 SHORT (pe codul vechi: 0 pentru totdeauna)")
    ok("brațul care la -9,5% încă are poziții nu e atins de regula nouă: pozițiile își urmează stopurile și ieșirile")
    rk = {r["id"]: r for r in lab.ranking(s)}
    assert rk[sid]["stopuri_totale"] == 1 and rk["exp_d2_b05"]["stopuri_totale"] == 0, rk[sid]
    ok("raportul fiecărui braț arată câte stopuri totale a avut (aici: 1 la B04 brut, 0 la B05)")


if __name__ == "__main__":
    t0 = time.time()
    print("[LAB] 02 — brațele laboratorului nu mai amuțesc la 9% sub maxim:")
    test_bratul_nu_amuteste()
    print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI [LAB] 02 AU TRECUT ({time.time() - t0:.0f}s)")
