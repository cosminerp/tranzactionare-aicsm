import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 24 — M1 „fără avantaj artificial” pentru rețeaua orară (pariuai/neuronal.py):
- ținta pornește de la închiderea barei următoare: prețul barei t (care e și în intrări) nu mai intră în țintă;
- rețeaua învață și se judecă doar pe piețele pe care se tranzacționează (volum ≥ 250k USD/24 h, spread < 1%);
- pe prețuri care doar sar între bid și ask (fără niciun semnal real), rețeaua veche „prezicea” saltul, cea nouă nu;
- filtrul folosește doar trecutul; fără destule piețe tranzacționabile, învățarea continuă pe toate (nu se oprește)."""
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai import neuronal  # noqa: E402

H = 3_600_000
T0 = 1_790_000_000_000 // H * H


def _db(d: Path, lichide: int, nelichide: int, T: int = 24 * 60, seed: int = 3) -> tuple[Path, int]:
    """Prețuri fără niciun semnal: mijlocul e o plimbare la întâmplare; închiderea = ultima tranzacție, la bid sau la ask.
    Piețele nelichide: spread 2% și volum mic; cele lichide: spread 0,05% și volum mare."""
    rng = np.random.default_rng(seed)
    S = lichide + nelichide
    mid = 100 * np.exp(np.cumsum(rng.normal(0, 0.004, (T, S)), axis=0))
    jum = np.array([0.00025] * lichide + [0.01] * nelichide)
    latura = rng.choice([-1.0, 1.0], size=(T, S))
    close = mid * (1 + jum * latura)
    vol = np.array([1000.0] * lichide + [10.0] * nelichide)
    db = d / "m.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
    con.execute("CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts))")
    con.execute("CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT)")
    con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                    [(f"S{j}/USD:USD", T0 + i * H, close[i, j], close[i, j], close[i, j], close[i, j], vol[j])
                     for i in range(T) for j in range(S)])
    con.executemany("INSERT INTO spread_istoric VALUES (?,?,?,?,?)",
                    [(f"S{j}/USD:USD", T0 + i * H, mid[i, j] * (1 - jum[j]), mid[i, j] * (1 + jum[j]), 2 * jum[j])
                     for i in range(T) for j in range(S)])
    con.commit(); con.close()
    return db, T0 + (T - 1) * H


def test_tinta_fara_pretul_barei():
    d = Path(tempfile.mkdtemp())
    db, last = _db(d, 12, 0, T=24 * 25)
    c, v = neuronal._pret(db, last)
    assert int(neuronal.ORA.get("intarziere", 0)) == 1, "lipsește M1: ținta rețelei orare pornește încă de la închiderea barei t"
    X, y, ts, sym = neuronal.trasaturi(c, v)
    t = int(c.index[len(c) // 2]); s = c.columns[0]
    c2 = c.copy(); c2.loc[t, s] = c2.loc[t, s] * 1.02          # doar ultima tranzacție a barei t sare cu 2%
    X2, y2, ts2, sym2 = neuronal.trasaturi(c2, v)
    k = (ts == t) & (sym == s); k2 = (ts2 == t) & (sym2 == s)
    assert np.allclose(y[k], y2[k2]), "ținta rândului t depinde de prețul barei t"
    assert not np.allclose(X[k], X2[k2]), "intrările trebuie să vadă bara t"
    print("  ✔ ținta pornește de la închiderea barei următoare: un salt al ultimei tranzacții din bara t nu mai intră și în țintă")


def test_saltul_bid_ask_nu_mai_e_prezicere():
    d = Path(tempfile.mkdtemp())
    db, last = _db(d, 40, 20)
    assert hasattr(neuronal, "tranzactionabile"), "lipsește M1: filtrul piețelor tranzacționabile"
    rez = [neuronal.pas(db, d, acum_ms=last - k * H, zile_validare=7) for k in (2, 1, 0)]
    assert all("neuroni" in r for r in rez), rez
    r = rez[-1]
    assert r["filtru"] == "piețe tranzacționabile" and r["intarziere"] == 1, r
    assert abs(r["ic_validare"]) < 0.06, r                      # fără semnal real, fără „prezicere”
    # rețeaua veche, pe aceleași prețuri: învăța saltul bid/ask al piețelor nelichide
    vechi = {**neuronal.ORA, "intarziere": 0, "doar_tranzactionabile": False, "fisier": "vechi.pkl", "sufix": "_vechi"}
    rv = neuronal.pas(db, d, acum_ms=last, zile_validare=7, cfg=vechi)
    assert rv["ic_validare"] > 0.15, rv
    # prezicerile se fac în continuare pentru toate piețele (umbra, radarul și R2 le folosesc)
    con = sqlite3.connect(db)
    n = con.execute("SELECT COUNT(DISTINCT symbol) FROM neuronal_pred WHERE ts = ?", (last,)).fetchone()[0]
    con.close()
    assert n == 60, n
    print(f"  ✔ prețuri care doar sar în spread: IC „prezis” {rv['ic_validare']:+.3f} cu ținta veche pe toate piețele → "
          f"{r['ic_validare']:+.3f} acum ({r['filtru']}, {r['randuri']} rânduri); preziceri pentru toate cele {n} piețe")


def test_filtrul_fara_viitor_si_fara_oprire():
    d = Path(tempfile.mkdtemp())
    db, last = _db(d, 15, 15, T=24 * 30)
    c, v = neuronal._pret(db, last)
    X, y, ts, sym = neuronal.trasaturi(c, v)
    tz = neuronal.tranzactionabile(db, c, v, ts, sym)
    lich = np.array([int(str(s)[1:].split("/")[0]) < 15 for s in sym])
    pe_bare = ts >= int(c.index.min()) + 30 * H
    assert tz[pe_bare & lich].all() and not tz[pe_bare & ~lich].any(), "filtrul: lichide da, nelichide nu"
    t = int(c.index[len(c) // 2])
    c2, v2 = neuronal._pret(db, t)                              # doar datele de până la t
    X2, y2, ts2, sym2 = neuronal.trasaturi(c2, v2)
    a = dict(zip(sym[ts == t], tz[ts == t]))
    b = dict(zip(sym2[ts2 == t], neuronal.tranzactionabile(db, c2, v2, ts2, sym2)[ts2 == t]))
    assert a and a == b, "filtrul de la bara t se schimbă când se adaugă viitorul"
    d2 = Path(tempfile.mkdtemp())
    db2, last2 = _db(d2, 0, 30, seed=5)                         # nicio piață tranzacționabilă
    r = neuronal.pas(db2, d2, acum_ms=last2, zile_validare=7)
    assert "neuroni" in r and r["filtru"] == "toate piețele", r
    print("  ✔ filtrul folosește doar trecutul (aceeași alegere fără datele de după bară); fără piețe tranzacționabile, "
          "rețeaua învață mai departe pe toate")


if __name__ == "__main__":
    test_tinta_fara_pretul_barei()
    test_saltul_bid_ask_nu_mai_e_prezicere()
    test_filtrul_fara_viitor_si_fara_oprire()
    print("OK test_ai_24")
