import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 41 — S4 partea 2 (mandatul 06 §2–3): fereastra de date a rețelei ținută în memorie.
Pe stație, citirea lumânărilor era 62% din pasul orar (23,6 s din 38,1 s, 97% așteptare). Acum se citesc numai ultimele
ore; partea veche se verifică printr-o sumă de control pe un rând. Verificări:
- `_pret` (ora și minut) și `tranzactionabile` dau EXACT aceleași matrice ca citirea completă, pas după pas, cu lumânări noi,
  cu o revizie în marjă, cu o completare de istoric în afara marjei (prinsă de suma de control → citire completă) și cu
  o ștergere;
- la pasul incremental se citesc puține rânduri (nu toată fereastra);
- pasul rețelei dă aceeași cifră cu și fără fereastra din memorie."""
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import neuronal, neuronal_backend as nb  # noqa: E402

H = 3_600_000
M = 60_000


def _baza(d: Path, S=15, T=24 * 26, seed=2):
    rng = np.random.default_rng(seed)
    T0 = 1_796_000_000_000 // H * H
    mid = 100 * np.exp(np.cumsum(rng.normal(0, 0.006, (T, S)), axis=0))
    db = d / "m.db"
    con = sqlite3.connect(db)
    try:
        con.execute("CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
        con.execute("CREATE TABLE candles_1m (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
        con.execute("CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts))")
        con.commit()
    finally:
        con.close()
    return db, T0, mid


def _adauga(db, T0, mid, i0, i1):
    con = sqlite3.connect(db)
    try:
        S = mid.shape[1]
        con.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)",
                        [(f"S{j}/USD:USD", T0 + i * H, mid[i, j], mid[i, j], mid[i, j], mid[i, j], 4000.0 + j)
                         for i in range(i0, i1) for j in range(S)])
        con.executemany("INSERT OR IGNORE INTO spread_istoric VALUES (?,?,?,?,?)",
                        [(f"S{j}/USD:USD", T0 + i * H, mid[i, j] * 0.999, mid[i, j] * 1.001, 0.002)
                         for i in range(i0, i1) for j in range(S)])
        con.commit()
    finally:
        con.close()


def _complet(fn):
    """Același apel cu fereastra golită (citire completă)."""
    with nb._cache_lacat:
        salvat = dict(nb._cache)
        nb._cache.clear()
    try:
        return fn()
    finally:
        with nb._cache_lacat:
            nb._cache.clear()
            nb._cache.update(salvat)


def _la_fel(a, b):
    pd.testing.assert_frame_equal(a[0], b[0], check_exact=True)
    pd.testing.assert_frame_equal(a[1], b[1], check_exact=True)


def test_ora_si_filtrul_identice_pas_dupa_pas():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        db, T0, mid = _baza(Path(t))
        _adauga(db, T0, mid, 0, 24 * 22)
        nb._cache.clear(); nb._cache_stat.clear()
        citite = []
        for k in range(24 * 22, 24 * 22 + 8):
            _adauga(db, T0, mid, k, k + 1)                      # o bară nouă
            acum = T0 + k * H
            if k == 24 * 22 + 3:                                # revizie în marjă: ultima lumânare a S0
                con = sqlite3.connect(db); con.execute("UPDATE candles SET c = c * 1.01 WHERE symbol = 'S0/USD:USD' AND ts = ?", (acum - H,)); con.commit(); con.close()
            if k == 24 * 22 + 5:                                # completare de istoric în afara marjei: piață nouă, 10 zile în urmă
                con = sqlite3.connect(db)
                con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                                [("NOU/USD:USD", acum - (240 - i) * H, 50.0 + i, 50.0, 50.0, 50.0 + i, 9000.0) for i in range(100)])
                con.commit(); con.close()
            if k == 24 * 22 + 6:                                # ștergere în afara marjei
                con = sqlite3.connect(db); con.execute("DELETE FROM candles WHERE symbol = 'S3/USD:USD' AND ts = ?", (acum - 200 * H,)); con.commit(); con.close()
            n0 = nb._cache_stat.get("candles", {}).get("randuri_citite", 0)
            a = neuronal._pret(db, acum)
            citite.append(nb._cache_stat["candles"]["randuri_citite"] - n0)
            b = _complet(lambda: neuronal._pret(db, acum))
            _la_fel(a, b)
            X, y, ts, sym = neuronal.trasaturi(*a)
            f1 = neuronal.tranzactionabile(db, a[0], a[1], ts, sym)
            f2 = _complet(lambda: neuronal.tranzactionabile(db, a[0], a[1], ts, sym))
            assert np.array_equal(f1, f2)
        st = nb.stare_cache()["candles"]
        assert st["neconcordante"] >= 2, st                     # completarea și ștergerea au fost prinse
        assert st["incrementale"] >= 4, st
        fer = 15 * 24 * 22
        assert min(citite[1:5]) < fer / 5, (citite, fer)        # incremental: o fracțiune din fereastră
    print(f"  ✔ ora + filtrul: identice cu citirea completă pe 8 pași (revizie, completare, ștergere); rânduri citite pe pas "
          f"{citite} față de ~{fer} complet; neconcordanțe prinse {st['neconcordante']}")


def test_minut_identic():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        db, T0, _ = _baza(Path(t))
        rng = np.random.default_rng(5)
        S, T = 8, 60 * 30
        mid = 100 * np.exp(np.cumsum(rng.normal(0, 0.001, (T + 60, S)), axis=0))

        def adauga(i0, i1):
            con = sqlite3.connect(db)
            con.executemany("INSERT OR REPLACE INTO candles_1m VALUES (?,?,?,?,?,?,?)",
                            [(f"S{j}/USD:USD", T0 + i * M, mid[i, j], mid[i, j], mid[i, j], mid[i, j], 10.0) for i in range(i0, i1) for j in range(S)])
            con.commit(); con.close()
        adauga(0, T)
        nb._cache.clear()
        cfg = dict(neuronal.MINUT, min_bare=10)
        for k in range(6):
            adauga(T + k * 10, T + (k + 1) * 10)
            acum = T0 + (T + (k + 1) * 10 - 1) * M
            a = neuronal._pret(db, acum, cfg)
            b = _complet(lambda: neuronal._pret(db, acum, cfg))
            _la_fel(a, b)
    print("  ✔ minut: barele de 5 minute identice cu citirea completă pe 6 pași")


def test_pasul_retelei_aceeasi_cifra():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        d = Path(t)
        db, T0, mid = _baza(d, S=25)
        _adauga(db, T0, mid, 0, 24 * 26)
        last = T0 + (24 * 26 - 1) * H
        rez = {}
        for mod in ("fereastra", "complet"):
            (d / "neuronal.pkl").unlink(missing_ok=True)
            nb._cache.clear()
            nb._ales["ora"] = {"backend": "numpy", "la": 4e18, "probe": [], "scris": 1}
            out = []
            for k in (2, 1, 0):
                if mod == "complet":
                    nb._cache.clear()
                out.append(neuronal.pas(db, d, acum_ms=last - k * H, zile_validare=5))
            rez[mod] = out
        nb._ales.clear(); nb._cache.clear()
        for a, b in zip(rez["fereastra"], rez["complet"]):
            assert a["ic_validare"] == b["ic_validare"] and a["neuroni"] == b["neuroni"] and a["randuri"] == b["randuri"], (a, b)
    print(f"  ✔ pasul rețelei: aceeași cifră cu fereastra din memorie și cu citirea completă "
          f"(IC {rez['fereastra'][-1]['ic_validare']:+.6f}, 3 pași)")


if __name__ == "__main__":
    teste = [test_ora_si_filtrul_identice_pas_dupa_pas, test_minut_identic, test_pasul_retelei_aceeasi_cifra]
    for t in teste:
        t()
    print(f"test_ai_41: OK ({len(teste)} verificări)")
