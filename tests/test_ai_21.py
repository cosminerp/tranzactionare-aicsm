import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 21 — prețuri la minut pentru rețea (R1): colectorul de lumânări de 1 minut și rețeaua „minut”
(bare de 5 minute, prezice 60 de minute), în umbră."""
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai import neuronal  # noqa: E402
from pariuai import engine as engine_mod  # noqa: E402

M = 60_000


class Bursa:
    """Bursă de test: 1 minut, cu un tipar ascuns (ce a urcat în ultima oră față de rest coboară)."""
    def __init__(self, T, S, t0):
        rng = np.random.default_rng(3)
        r = rng.normal(0, 0.0008, (T, S))
        for t in range(60, T):
            x = r[t - 60:t].sum(axis=0)
            r[t] -= 0.02 * (x - x.mean())
        self.p = 100 * np.exp(np.cumsum(r, axis=0)); self.t0 = t0; self.S = S; self.apeluri = []
        self.acum = t0 + T * M

    def ohlcv(self, sym, tf, since=None, limit=2000):
        assert tf == "1m"
        self.apeluri.append((sym, since))
        if sym == "RAU/USD:USD":
            raise RuntimeError("piață căzută")
        j = int(sym[1:].split("/")[0])
        i0 = 0 if since is None else max(0, (since - self.t0) // M)
        i1 = min(len(self.p), (self.acum - self.t0) // M + 1)   # include și lumânarea neînchisă
        i0 = max(i0, i1 - limit)
        return [[self.t0 + i * M, self.p[i, j], self.p[i, j], self.p[i, j], self.p[i, j], 10.0] for i in range(i0, i1)]


def main():
    d = Path(tempfile.mkdtemp()); db = d / "m.db"
    sqlite3.connect(db).close()
    T, S = 1900, 20
    t0 = 1_790_000_000_000 // (5 * M) * (5 * M)
    ex = Bursa(T + 400, S, t0)
    tick = {f"S{j}/USD:USD": {"vol24": 1e6 - j, "spread": 0.0005} for j in range(S)}
    tick["LAT/USD:USD"] = {"vol24": 9e9, "spread": 0.05}       # spread mare: nu se ia
    tick["RAU/USD:USD"] = {"vol24": 8e9, "spread": 0.0005}     # dă eroare: e sărită, restul merg
    ex.acum = t0 + T * M + 20_000
    r = neuronal.colecteaza_1m(ex, db, tick, n=30, acum_ms=ex.acum)
    con = sqlite3.connect(db)
    n, mx = con.execute("SELECT COUNT(*), MAX(ts) FROM candles_1m").fetchone()
    assert r["erori"] == 1 and r["piete"] == S + 1 and n == r["lumanari_noi"] == S * T, (r, n)
    assert mx == t0 + (T - 1) * M, "lumânarea neînchisă nu se salvează"
    assert not any(s == "LAT/USD:USD" for s, _ in ex.apeluri)
    print(f"OK colectorul: {n} lumânări de 1 minut pentru {S} piețe; spread mare exclus, piața cu eroare sărită, fără lumânarea neînchisă")
    ex.apeluri.clear(); ex.acum += 7 * M
    r2 = neuronal.colecteaza_1m(ex, db, tick, n=30, acum_ms=ex.acum)
    assert r2["lumanari_noi"] == S * 7 and all(s is not None for sym, s in ex.apeluri if sym != "RAU/USD:USD"), r2
    print("OK a doua oară ia doar ce e nou (7 minute)")
    spus = []
    rez = []
    for k in range(40):                       # 40 de pași la 10 minute
        ex.acum += 10 * M
        neuronal.colecteaza_1m(ex, db, tick, n=30, acum_ms=ex.acum)
        rez.append(neuronal.pas(db, d, lambda m, lvl="info": spus.append(m), acum_ms=ex.acum, cfg=neuronal.MINUT))
    assert all("neuroni" in x for x in rez), rez[0]
    u = rez[-1]
    assert u["ic_validare"] > 0.03 and u["n_live_24h"] > 0 and u["ic_live_24h"] > 0, u
    n_p, n_v = con.execute("SELECT COUNT(*), SUM(realizat IS NOT NULL) FROM neuronal_pred_1m").fetchone()
    assert n_v > 0 and con.execute("SELECT COUNT(*) FROM neuronal_istoric_1m").fetchone()[0] == len(rez)
    assert (d / "neuronal_1m.pkl").exists() and not (d / "neuronal.pkl").exists()
    assert con.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='neuronal_pred'").fetchone()[0] == 0
    print(f"OK rețeaua la minut: {u['neuroni']} neuroni, IC nevăzut {u['ic_validare']:+.3f}, live {n_v} preziceri verificate după 60 min, IC live {u['ic_live_24h']:+.3f}")
    # fără viitor: bara de 5 minute incompletă nu intră; intrările unei bare nu se schimbă când apar date noi
    c, v = neuronal._pret(db, ex.acum, neuronal.MINUT)
    X, y, ts, sym = neuronal.trasaturi(c, v, neuronal.MINUT)
    assert int(ts.max()) + 5 * M <= ex.acum + M
    tp = int(ts.max()) - 30 * 5 * M
    c2, v2 = neuronal._pret(db, tp + 5 * M - 1, neuronal.MINUT)
    X2, y2, ts2, sym2 = neuronal.trasaturi(c2, v2, neuronal.MINUT)
    assert np.allclose(X[ts == tp], X2[ts2 == tp]) and len(X2[ts2 == tp]) == S
    print("OK fără viitor: doar bare complete; intrările unei bare nu depind de ce vine după ea")
    src = Path(engine_mod.__file__).read_text(encoding="utf-8")
    assert hasattr(engine_mod.Engine, "_neuronal_minut") and "self._neuronal_minut" in src and "cfg=neuronal.MINUT" in src
    print("OK motorul: colectare la 5 minute, pas la 10 minute")
    print("TOATE CELE 5 VERIFICĂRI AU TRECUT")


if __name__ == "__main__":
    main()
