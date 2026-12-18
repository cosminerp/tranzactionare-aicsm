"""M35 în motorul real (bursa sintetică): cu direcția nedovedită, un semnal „toate scad” nu mai deschide numai SHORT „cu avantaj”."""
import io
import os
import shutil
import sys
import tempfile
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
H = 3_600_000
SEC = 1796803200
T = SEC * 1000


def ruleaza(cu_istoric: str | None, selectiv: bool = False, slab: bool = False):
    from test_ai_17 import _engine, TMP
    from pariuai.company import academy
    from pariuai.cost import scor_economic
    try:
        with redirect_stdout(io.StringIO()):
            e, ex = _engine()
            e.s = dict(e.s, profil_m15=True, orizont_bare=6, tinere_max_bare=24, mod="simulare", pornit=True, acoperire_btc=False)
            e.tick()
            e.fast_test = False
            if selectiv:
                e.paper.selectiv = True          # modul de pe stație: intră numai pe „avantaj”, restul în umbră
                # …și calea adaptivă M32 (firul de control viu), care cere altfel avantaj după stres pentru orice intrare
                import threading
                import time as _t
                stop_fir = threading.Event()
                e._fir_control = threading.Thread(target=stop_fir.wait, daemon=True)
                e._fir_control.start()
                e.control = {}
                e._ultim_control = _t.monotonic() + 3600
            dd, bb = [], []
            for m in e.markets:
                sym = m["symbol"]
                e.tickers[sym] = dict(bid=99.98, ask=100.02, spread=.0004, vol24=10_000_000, mid=100, funding=0, ts=SEC, last=100.)
                e.prices[sym] = 100.
                # „slab”: mișcarea așteptată e sub costuri, ca pe stație — nicio piață nu are avantaj după stres
                dd.append(dict(symbol=sym, ts=T, miscare_asteptata=0.0005 if slab else 0.01, semnal=-0.5, atr_pct=.02, vol24=.002))
                bb.extend(dict(symbol=sym, ts=T + i * H, c=100.) for i in range(-240, 0))
            if cu_istoric:
                con = e.store.conn
                con.execute("CREATE TABLE IF NOT EXISTS lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL)")
                col = [r[1] for r in con.execute("PRAGMA table_info(lab_scenarii_decizie)")]
                assert {"ts", "symbol", "mid0", "ansamblu"} <= set(col), col
                rows = []
                for i in range(30):
                    p = 100.0
                    for h in range(-7 * 24, 0):
                        sus = (h // 48) % 2 == 0                       # două zile urcă, două scad
                        p *= 1.002 if sus else 0.998
                        # „nedovedit”: mereu „scade”; „dovedit”: semnalul chiar vede direcția următoarelor ore
                        viitor_sus = ((h + 3) // 48) % 2 == 0
                        sem = -0.1 if cu_istoric == "nedovedit" else (0.1 if viitor_sus else -0.1)
                        rows.append((T + h * H, f"X{i}", p, sem))
                con.executemany("INSERT INTO lab_scenarii_decizie (ts, symbol, mid0, ansamblu) VALUES (?,?,?,?)", rows)
                con.commit()
            with patch("time.time", return_value=SEC), patch.object(academy, "_us_deschis", return_value=True):
                e._trade_impl(scor_economic(pd.DataFrame(dd), e.tickers, None, 6), pd.DataFrame(bb), None, None)
            poz = list(e.broker.positions.values())
            if selectiv:
                assert getattr(e, "alocare_m32", None) is not None, "calea adaptivă M32 nu a fost parcursă"
                assert all((p.get("leverage") or 1) == 1 for p in poz), "exercițiile nu folosesc levier"
            return (Counter(int(p["side"]) for p in poz), sum("[avantaj]" in str(p.get("why")) for p in poz),
                    dict(getattr(e.portofoliu if hasattr(e, "portofoliu") else e, "dovada", None) or {}), len(poz))
    finally:
        shutil.rmtree(TMP, ignore_errors=True)


def caz(nume):
    import json
    import subprocess
    r = subprocess.run([sys.executable, __file__, nume], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
                       env=dict(os.environ, PYTHONPATH=str(ROOT), EWT_SIMULARE="1", PYTHONIOENCODING="utf-8"))
    assert r.returncode == 0, r.stderr[-1500:]
    d = json.loads(r.stdout.strip().splitlines()[-1])
    return Counter({int(k): v for k, v in d["sens"].items()}), d["avantaj"], d["n"]


def main():
    if len(sys.argv) > 1:
        import json
        with tempfile.TemporaryDirectory() as work:
            os.environ["AITRADING_LUCRU"] = work
            parti = sys.argv[1].split("+")
            s, av, _, n = ruleaza(None if parti[0] == "fara" else parti[0], selectiv="selectiv" in parti, slab="slab" in parti)
        print(json.dumps(dict(sens=dict(s), avantaj=av, n=n)))
        return
    s0, av0, n0 = caz("fara")
    assert n0 >= 5 and s0[1] == 0 and av0 == n0, ("fără istoric regula nu blochează", s0, av0, n0)
    s1, av1, n1 = caz("nedovedit")
    assert n1 >= 5 and av1 == 0, ("nedovedit: niciun „avantaj”", s1, av1, n1)
    assert s1[1] > 0 and s1[-1] > 0 and abs(s1[1] - s1[-1]) <= 2, ("nedovedit: sensuri echilibrate", s1)
    s2, av2, n2 = caz("dovedit")
    assert n2 >= 5 and s2[1] == 0 and av2 == n2, ("dovedit: decizia rămâne a AI-ului", s2, av2, n2)
    # modul selectiv (cel de pe stație): cu direcția nedovedită rămân exercițiile de învățare, echilibrate, fără „avantaj”
    s3, av3, n3 = caz("nedovedit+selectiv")
    assert av3 == 0 and n3 >= 5, ("selectiv nedovedit: exerciții, niciun „avantaj”", s3, av3, n3)
    assert s3[1] > 0 and s3[-1] > 0 and abs(s3[1] - s3[-1]) <= 2, ("selectiv nedovedit: sensuri echilibrate", s3)
    # cazul real de pe stație (18.12): nicio piață cu avantaj după stres; calea adaptivă M32 respingea toate exercițiile
    s4, av4, n4 = caz("nedovedit+selectiv+slab")
    assert av4 == 0 and n4 >= 5, ("selectiv, semnal slab: exercițiile trebuie să intre", s4, av4, n4)
    assert s4[1] > 0 and s4[-1] > 0 and abs(s4[1] - s4[-1]) <= 2, ("selectiv, semnal slab: sensuri echilibrate", s4)
    print(f"OK test_portofoliu_m35: fără istoric {dict(s0)}, nedovedit {dict(s1)}, dovedit {dict(s2)}, selectiv nedovedit {dict(s3)}, selectiv slab {dict(s4)}")


if __name__ == "__main__":
    main()
