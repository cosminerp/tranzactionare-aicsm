import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 20 — rețeaua care crește singură (pariuai/neuronal.py): învață un tipar ascuns în prețuri sintetice,
adaugă neuroni doar când ajută, își verifică prezicerile după 6 h, nu folosește viitorul și nu atinge tranzacțiile."""
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai import neuronal  # noqa: E402
from pariuai import engine as engine_mod  # noqa: E402

H = 3_600_000


def main():
    d = Path(tempfile.mkdtemp())
    db = d / "m.db"
    rng = np.random.default_rng(1)
    T, S = 24 * 60, 30
    r = rng.normal(0, 0.004, (T, S))
    for t in range(6, T):                      # tipar: ce a urcat în ultimele 6 h față de rest coboară în următoarea oră
        r[t] -= 0.08 * (r[t - 6:t].sum(axis=0) - r[t - 6:t].sum(axis=0).mean())
    p = 100 * np.exp(np.cumsum(r, axis=0))
    t0 = 1_790_000_000_000 // H * H
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
    con.execute("CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT)")
    con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                    [(f"S{j}/USD:USD", t0 + i * H, p[i, j], p[i, j], p[i, j], p[i, j], 1000.0) for i in range(T) for j in range(S)])
    con.commit(); con.close()
    last = t0 + (T - 1) * H
    spus = []
    rez = [neuronal.pas(db, d, lambda m, lvl="info": spus.append(m), acum_ms=last - k * H, zile_validare=7) for k in range(9, -1, -1)]
    assert all("neuroni" in x for x in rez), rez
    assert rez[-1]["ic_validare"] > 0.03, rez[-1]
    print(f"OK învață tiparul ascuns: IC pe zile nevăzute {rez[-1]['ic_validare']:+.3f}")
    n = [x["neuroni"] for x in rez]
    assert all(b - a in (0, 1) for a, b in zip(n, n[1:])) and all(b - a == x["acceptat"] for a, b, x in zip(n, n[1:], rez[1:])), n
    assert rez[-1]["incercari"] == len(rez)
    print(f"OK crește neuron cu neuron, doar când ajută: {n}, {rez[-1]['incercari']} încercări")
    assert rez[-1]["n_live_24h"] > 0 and np.isfinite(rez[-1]["ic_live_24h"]), rez[-1]
    con = sqlite3.connect(db)
    assert con.execute("SELECT COUNT(*) FROM neuronal_pred WHERE realizat IS NOT NULL").fetchone()[0] > 0
    assert con.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM neuronal_istoric").fetchone()[0] == len(rez)
    # fără viitor: prezicerea salvată pentru o oră nu se schimbă dacă ștergem tot ce urmează după ea
    ts_p = last - 9 * H
    salvat = dict(con.execute("SELECT symbol, pred FROM neuronal_pred WHERE ts = ?", (ts_p,)).fetchall())
    con.close()
    c, v = neuronal._pret(db, ts_p)
    X, y, ts, sym = neuronal.trasaturi(c, v)
    c2, v2 = neuronal._pret(db, last)
    X2, y2, ts2, sym2 = neuronal.trasaturi(c2, v2)
    a, b = X[ts == ts_p], X2[ts2 == ts_p]
    assert a.shape == b.shape and np.allclose(a, b), "intrările unei ore depind de viitor"
    assert len(salvat) == len(a)
    print("OK prezicerile se verifică după 6 h; intrările unei ore nu depind de viitor; nicio tranzacție")
    assert hasattr(engine_mod.Engine, "_neuronal") and "self._neuronal" in Path(engine_mod.__file__).read_text(encoding="utf-8")
    assert any("neuroni" in m for m in spus)
    print("OK motorul o rulează o dată pe oră și scrie în jurnal")
    print("TOATE CELE 4 VERIFICĂRI AU TRECUT")


if __name__ == "__main__":
    main()
