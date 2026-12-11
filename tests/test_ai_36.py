"""[AI] 36 — calitatea pozițiilor de studiu (U2 „pe mijloc”), rularea 41.
(1) Piețele fără volum cu cotație inutilizabilă (CHF: spread 10–17%, 0–652 USD pe 24 h; GBP: 7–9%) nu mai deschid poziții
de studiu: lumânările lor au 2 prețuri și câteva contracte pe zi, deci `features.piete_inactive` nu le prindea. Pe 24 h
(10.12): 24 din 222 de poziții, −1.722 pb fiecare, numai din spread; studiul −187,3 → −1,3 pb pe poziție fără ele.
(2) Direcția pieței pe pozițiile de studiu se ia din mijlocul cotației la t0 și t1, nu din `ret` + costuri (care iese la
stop, pe extrema barei). Rulează: python tests/test_ai_36.py"""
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

TMP = tempfile.mkdtemp(prefix="pariuai_ai36_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import brain, features  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_000_400_000 // H * H


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def test_piete_fara_volum_cu_cotatie_inutilizabila():
    rows = []
    rng = np.random.default_rng(5)
    for i in range(30):
        ts = T0 + i * H
        rows.append(("BTC/USD:USD", ts, 90000 + rng.normal() * 100, 50.0))
        rows.append(("CHF/USD:USD", ts, 1.2 if i % 7 else 1.25, 6.0))      # 2 prețuri, câteva contracte: ca pe 10.12
        rows.append(("LARG/USD:USD", ts, 3.0 + rng.normal() * 0.01, 900.0))  # spread mare de moment, dar cu volum
        rows.append(("MIC/USD:USD", ts, 0.5 + rng.normal() * 0.001, 3.0))    # volum mic, dar spread normal
    c = pd.DataFrame(rows, columns=["symbol", "ts", "c", "v"])
    tick = {"BTC/USD:USD": {"vol24": 1e9, "spread": 0.0001},
            "CHF/USD:USD": {"vol24": 624.87, "spread": 0.1538},
            "LARG/USD:USD": {"vol24": 990_000.0, "spread": 0.06},
            "MIC/USD:USD": {"vol24": 900.0, "spread": 0.004},
            "GBP/USD:USD": {"vol24": None, "spread": 0.087},
            "FARA/USD:USD": {"vol24": 5000.0, "spread": None}}
    got = features.piete_inactive(c, tick, newest=T0 + 29 * H)
    assert "CHF/USD:USD" in got, f"CHF (spread 15%, 625 USD pe 24 h) a rămas activă: {sorted(got)}"
    assert "GBP/USD:USD" in got, f"GBP (spread 8,7%, volum necunoscut) a rămas activă: {sorted(got)}"
    for s in ("BTC/USD:USD", "LARG/USD:USD", "MIC/USD:USD", "FARA/USD:USD"):
        assert s not in got, f"{s} exclusă fără motiv: {sorted(got)}"
    ok(f"piețele fără volum cu spread ≥ 5% ies din studiu: {sorted(got)}; cele cu volum sau spread normal rămân")


def _store_studiu():
    st = Store(os.path.join(TMP, "studiu.db"))
    st.execute("CREATE TABLE IF NOT EXISTS studiu_pozitii (symbol TEXT, side INTEGER, t0 INTEGER, t1 INTEGER, ret REAL, "
               "motiv TEXT, semnal REAL, consens REAL, vol24 REAL, atr_pct REAL, spread REAL, clasa TEXT, regim REAL, "
               "ora REAL, miscare REAL, trend REAL, revenire REAL, relatii REAL, stiri REAL, maestri REAL, ml REAL, "
               "kronos REAL, istoric REAL)")
    st.execute("CREATE TABLE IF NOT EXISTS spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, "
               "PRIMARY KEY (symbol, ts))")
    return st


def test_directia_pe_mijloc():
    st = _store_studiu()
    t0, t1 = T0, T0 + 6 * H
    # SHORT ieșit la stop: extrema barei a atins stopul, iar spreadul de 4% e scăzut întreg, deci `ret` + costuri
    # spune „piața a urcat” (+0,9%); mijlocul cotației a scăzut însă de la 10,00 la 9,90 (−1%): shortul a avut dreptate.
    # A doua poziție: LONG, piața a urcat și pe mijloc, și după `ret`. A treia: mijloc neschimbat (fără direcție).
    voci0 = dict(trend=-0.3, revenire=0.3, relatii=-0.3, stiri=0.0, maestri=-0.3, ml=-0.3, kronos=0.0, istoric=0.3)
    rows = [("AAA/USD:USD", -1, t0, t1, -0.0506, "stop", -0.2, 3, 0.02, 0.01, 0.04, "crypto", 0, 0, 0.0, *voci0.values()),
            ("BBB/USD:USD", 1, t0, t1, 0.0150, "timp", 0.2, 3, 0.02, 0.01, 0.001, "crypto", 0, 0, 0.0,
             *[-x for x in voci0.values()]),
            ("CCC/USD:USD", -1, t0, t1, -0.0400, "stop", -0.2, 3, 0.02, 0.01, 0.03, "crypto", 0, 0, 0.0, *voci0.values())]
    st.executemany("INSERT INTO studiu_pozitii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    q = [("AAA/USD:USD", t0, 9.80, 10.20, 0.04), ("AAA/USD:USD", t1, 9.70, 10.10, 0.04),
         ("BBB/USD:USD", t0, 1.999, 2.001, 0.001), ("BBB/USD:USD", t1, 2.039, 2.041, 0.001),
         ("CCC/USD:USD", t0, 4.94, 5.06, 0.024), ("CCC/USD:USD", t1, 4.94, 5.06, 0.024)]
    st.executemany("INSERT INTO spread_istoric (symbol, ts, bid, ask, spread) VALUES (?,?,?,?,?)", q)
    r = brain._directie_studiu(st, t1 + H, (24,), H)["24h"]
    assert r["pozitii"] == 3 and r.get("fara_miscare") == 1, r
    assert r["latura_corecta_pct"] == 100.0, f"direcția pe mijloc: ambele poziții care s-au mișcat au avut dreptate: {r}"
    assert r.get("latura_corecta_ret_pct") is not None and r["latura_corecta_ret_pct"] < 50.0, r
    assert r["short"]["corect_pct"] == 100.0 and r["long"]["corect_pct"] == 100.0, r
    assert r["surse"].get("mijloc") == 3, r["surse"]
    assert abs(r["net_mediu_pb"] - 1e4 * np.mean([-0.0506, 0.0150, -0.0400])) < 0.2, r  # netul rămâne pe toate pozițiile
    # vocile: trend, relații, maeștri, ml au spus „scade” la AAA (corect pe mijloc) și „urcă” la BBB (corect)
    assert r["voci"]["trend"]["corect_pct"] == 100.0 and r["voci"]["revenire"]["corect_pct"] == 0.0, r["voci"]
    # fără mijloc: se întoarce la `ret` + costuri, ca înainte
    st.execute("DELETE FROM spread_istoric")
    r2 = brain._directie_studiu(st, t1 + H, (24,), H)["24h"]
    assert r2["surse"].get("ret") == 3 and r2["latura_corecta_pct"] == r2["latura_corecta_ret_pct"], r2
    ok(f"direcția pe mijloc: latura corectă {r['latura_corecta_pct']}% (după `ret`: {r['latura_corecta_ret_pct']}%), "
       f"{r['fara_miscare']} poziție fără mișcare, net pe toate {r['net_mediu_pb']} pb; fără mijloc → `ret`")


if __name__ == "__main__":
    try:
        test_piete_fara_volum_cu_cotatie_inutilizabila()
        test_directia_pe_mijloc()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
