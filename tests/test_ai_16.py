import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[AI] 16 — verificarea LIVE a vocilor și pe mijlocul cotației (bid+ask)/2, o dată pe bară.
Studiul orar și ponderile vocilor se judecau doar pe închidere (ultima tranzacție, cu saltul bid/ask). Pe 30 de zile
reale, experții reantrenați: IC 0,085 pe închidere, 0,000 pe mijloc. O măsură, nu un filtru: nu schimbă nicio decizie.
Rulează: python tests/test_ai_16.py"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_ai16_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402

from pariuai import brain as B  # noqa: E402

PASSED = []
BAR = 3_600_000
H = 6
T0 = 1_790_000_000_000 // BAR * BAR


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _store(nume, cu_cotatii=True, bare=80, piete=30, seed=5):
    """Mijlocul = mers aleator; ultima tranzacție = mijloc ± jumătate de spread (40 pb), latura la întâmplare.
    Vocea „salt” ghicește latura (prezice întoarcerea ultimei tranzacții), vocea „real” vede mersul mijlocului."""
    from pariuai import cost
    from pariuai.store import Store
    st = Store(Path(TMP) / nume)
    rng = np.random.default_rng(seed)
    mid = 100 * np.exp(np.cumsum(rng.normal(0, 0.0015, (bare + H, piete)), axis=0))
    latura = rng.choice([-1.0, 1.0], (bare + H, piete))
    sp = 0.004
    last = mid * (1 + latura * sp / 2)
    if cu_cotatii:
        st.execute(cost.SCHEMA_SPREAD)
        for j in range(piete):
            rows = [(T0 + i * BAR, float(mid[i, j] * (1 - sp / 2)), float(mid[i, j] * (1 + sp / 2)), sp)
                    for i in range(bare + H)]
            cost.salveaza_spread_istoric(st, f"P{j}/USD:USD", rows)
    rows = []
    for i in range(bare):
        for j in range(piete):
            real = float(np.log(last[i + H, j] / last[i, j]))
            fm = float(np.log(mid[i + H, j] / mid[i, j]))
            for v, s in (("salt", -latura[i, j] * 0.3), ("real", float(np.tanh(fm * 50)))):
                rows.append((T0 + i * BAR, f"P{j}/USD:USD", v, H, s, 0.0, float(last[i, j]), real, 1, 0))
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, "
                   "regime) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    return st, T0 + (bare + H - 1) * BAR


def test_saltul_se_vede_pe_mijloc():
    assert hasattr(B, "ic_live_pe_mijloc"), "lipsește verificarea live pe mijlocul cotației (rularea 16)"
    st, now = _store("a.db")
    r = B.ic_live_pe_mijloc(st, now, zile=30)
    v = r["voci"]
    assert v["salt"]["ic_inchidere"] > 0.3 and abs(v["salt"]["ic_mijloc"]) < 0.1, v["salt"]
    assert v["real"]["ic_mijloc"] > 0.8, v["real"]
    assert r["bare"] == 80 and r["orizont"] == H, r
    # candidatul „latura ultimei tranzacții”: pe închidere opus (saltul revine), pe mijloc fără nimic (aici e aleator)
    c = v[B.CANDIDAT_FLUX]
    assert c["candidat"] and c["ic_inchidere"] < -0.3 and abs(c["ic_mijloc"]) < 0.1, c
    ok(f"saltul: IC {v['salt']['ic_inchidere']:+.3f} pe închidere, {v['salt']['ic_mijloc']:+.3f} pe mijloc; "
       f"avantajul real rămâne ({v['real']['ic_mijloc']:+.3f})")


def test_fara_viitor_si_fara_cotatii():
    st, now = _store("b.db")
    # „acum” cu 20 de bare mai devreme: mijlocul de la ts + 6 h trebuie să fie ≤ acum
    r = B.ic_live_pe_mijloc(st, now - 20 * BAR, zile=30)
    assert r["bare"] == 80 - 20 and r["ultima_bara"] <= now - 20 * BAR - H * BAR, r
    gol, now2 = _store("c.db", cu_cotatii=False)
    assert B.ic_live_pe_mijloc(gol, now2, zile=30) == {}
    ok("fără viitor (doar cotații ≤ acum); fără istoric Kraken: {} și nimic nu se oprește")


def test_in_status_o_data_pe_bara():
    st, now = _store("d.db")
    br = B.Brain(st, lambda: {})
    br.learn_from_outcomes({"P0/USD:USD": (now, {})}, BAR)
    pm = br.status()["pe_mijloc_live"]
    assert pm and "eroare" not in pm and pm["voci"]["salt"]["ic_inchidere"] > 0.3, pm
    gol, now2 = _store("e.db", cu_cotatii=False)
    br2 = B.Brain(gol, lambda: {})
    br2.learn_from_outcomes({"P0/USD:USD": (now2, {})}, BAR)
    assert br2.status()["pe_mijloc_live"] == {}
    ok("în status (`pe_mijloc_live`) după fiecare bară verificată; fără cotații rămâne gol")


if __name__ == "__main__":
    try:
        for t in (test_saltul_se_vede_pe_mijloc, test_fara_viitor_si_fara_cotatii, test_in_status_o_data_pe_bara):
            t()
        print(f"OK — {len(PASSED)} verificări")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
