import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 26 — M1 „fără avantaj artificial” pentru experți (pariuai/features.py, pariuai/brain.py):
- eticheta experților pornește de la închiderea barei următoare: fwd = ln(c[t+1+h] / c[t+1]); prețul barei t, care e
  și în intrări (r1, r3...), nu mai intră în etichetă;
- pe prețuri care doar sar între bid și ask (fără niciun semnal real), eticheta veche „se lega” de r1 (saltul revine),
  cea nouă nu;
- purjarea la antrenare acoperă bara în plus: nicio etichetă din antrenare nu se termină în perioada de test;
- trăsăturile (intrările) sunt identice cu sau fără etichetă: eticheta nu intră în ce vede AI-ul la decizie."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import brain, features  # noqa: E402

H = 3_600_000
T0 = 1_790_000_000_000 // H * H
ORIZONT = 6


def ok(m):
    print("  OK", m)


def _lumanari(piete: int = 8, T: int = 24 * 40, seed: int = 5) -> pd.DataFrame:
    """Fără semnal: mijlocul e o plimbare la întâmplare; închiderea = ultima tranzacție, la bid sau la ask (spread 1%)."""
    rng = np.random.default_rng(seed)
    mid = 100 * np.exp(np.cumsum(rng.normal(0, 0.003, (T, piete)), axis=0))
    close = mid * (1 + 0.005 * rng.choice([-1.0, 1.0], size=(T, piete)))
    rows = []
    for j in range(piete):
        sym = f"C{j}/USD:USD"
        for i in range(T):
            c = float(close[i, j])
            rows.append((sym, T0 + i * H, c, c * 1.002, c * 0.998, c, 1000.0))
    return pd.DataFrame(rows, columns=["symbol", "ts", "o", "h", "l", "c", "v"])


def test_eticheta_de_la_bara_urmatoare():
    C = _lumanari()
    cls = {s: "crypto" for s in C.symbol.unique()}
    df = features.build(C, cls, ORIZONT, with_target=True)
    W = C.pivot_table(index="ts", columns="symbol", values="c").sort_index()
    asteptat = np.log(W.shift(-(ORIZONT + 1)) / W.shift(-1)).stack(future_stack=True).rename("e").reset_index()
    m = df.merge(asteptat, on=["ts", "symbol"])
    vechi = np.log(W.shift(-ORIZONT) / W).stack(future_stack=True).rename("v").reset_index()
    m = m.merge(vechi, on=["ts", "symbol"])
    f, e = m["fwd"].to_numpy(float), m["e"].to_numpy(float)
    assert np.isfinite(e).sum() > 1000
    assert getattr(features, "INTARZIERE_ETICHETA", 0) == 1 and np.allclose(f[np.isfinite(e)], e[np.isfinite(e)]), \
        "lipsește M1: eticheta experților pornește încă de la închiderea barei t (prețul care e și în intrări)"
    # ultimele orizont + 1 bare nu au viitor: fără etichetă (nu zero)
    ult = m[m["ts"] > m["ts"].max() - (ORIZONT + 1) * H]
    assert ult["fwd"].isna().all() and ult["fwd_norm"].isna().all()
    # normalizarea: aceeași formulă, pe noua etichetă
    z = m.dropna(subset=["fwd", "fwd_norm", "vol24"])
    assert np.allclose(z["fwd_norm"], z["fwd"] / (z["vol24"].astype(float) * np.sqrt(ORIZONT)), rtol=1e-4, atol=1e-6)
    # legătura falsă cu ultima mișcare (saltul bid/ask revine): mare cu eticheta veche, ~0 acum
    z = m.dropna(subset=["fwd", "v", "r1"])
    c_vechi = float(np.corrcoef(z["r1"].astype(float), z["v"])[0, 1])
    c_nou = float(np.corrcoef(z["r1"].astype(float), z["fwd"])[0, 1])
    assert c_vechi < -0.3 and abs(c_nou) < 0.05, (c_vechi, c_nou)
    ok(f"eticheta = ln(c[t+7]/c[t+1]) pe {int(np.isfinite(e).sum())} rânduri; corelația falsă cu r1 "
       f"(salt bid/ask, fără semnal) {c_vechi:+.3f} → {c_nou:+.3f}")


def test_purjarea_acopera_bara_in_plus():
    assert hasattr(brain, "purjare_ms"), "lipsește brain.purjare_ms (purjarea pentru eticheta de la bara următoare)"
    emb = brain.purjare_ms(ORIZONT, H)
    assert emb == (ORIZONT + 1) * H
    # ca în Brain.train: rândurile de antrenare au ts < început_test − purjare; eticheta lor se termină la
    # ts + (orizont + 1) bare, deci strict înainte de prima bară de test
    t_start = T0 + 500 * H
    ts_tr = np.arange(T0, t_start, H)
    ts_tr = ts_tr[ts_tr < t_start - emb]
    sfarsit = ts_tr + (ORIZONT + features.INTARZIERE_ETICHETA) * H
    assert sfarsit.max() < t_start and sfarsit.max() == t_start - H
    # cu purjarea veche (orizont × bară), ultima etichetă din antrenare s-ar fi terminat chiar la început_test
    vechi = np.arange(T0, t_start, H)
    vechi = vechi[vechi < t_start - ORIZONT * H] + (ORIZONT + 1) * H
    assert vechi.max() == t_start
    ok(f"purjarea: {ORIZONT + 1} bare; ultima etichetă din antrenare se termină cu 1 bară înaintea testului")


def test_intrarile_nu_depind_de_eticheta():
    C = _lumanari(piete=5, T=24 * 20, seed=9)
    cls = {s: "crypto" for s in C.symbol.unique()}
    a = features.build(C, cls, ORIZONT, with_target=True)
    b = features.build(C, cls, ORIZONT, with_target=False)
    assert "fwd" not in b.columns and "fwd_norm" not in b.columns
    cols = [c for c in features.FEATURES if c in b.columns]
    x = a.set_index(["ts", "symbol"])[cols].sort_index()
    y = b.set_index(["ts", "symbol"])[cols].sort_index()
    assert x.shape == y.shape and np.allclose(x.to_numpy(float), y.to_numpy(float), equal_nan=True)
    # fără viitor: trăsăturile la bara k sunt aceleași și când lumânările se opresc la k
    k = int(np.sort(C.ts.unique())[300])
    p = features.build(C[C.ts <= k], cls, ORIZONT, with_target=False).set_index(["ts", "symbol"])[cols]
    assert np.allclose(y.loc[k].to_numpy(float), p.loc[k].to_numpy(float), equal_nan=True, rtol=1e-4, atol=1e-6)
    ok(f"{len(cols)} trăsături identice cu și fără etichetă, și cu lumânările tăiate la bara deciziei")


if __name__ == "__main__":
    test_eticheta_de_la_bara_urmatoare()
    test_purjarea_acopera_bara_in_plus()
    test_intrarile_nu_depind_de_eticheta()
    print("test_ai_26: toate verificările au trecut")
