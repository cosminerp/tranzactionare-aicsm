import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 44 — S4 partea 5 (mandatul 06 §2, rularea 46): alegerea backendului stabilă peste reporniri și sub rafale de concurență.
Pe stație (11.12): proba în 3 runde a ales numpy la 17:03 UTC (2,129 / 2,146 / 2,313 ms/lot) și numpy_bucati la 17:37 UTC
(numpy 20,8 / numpy_bucati 12,4 / einsum 18,3 ms/lot) — același cod, aceeași rețea, doar altă sarcină a procesorului; iar
fiecare repornire (~2 pe oră) refăcea proba. Acum: 7 runde scurte, decizia pe raportul față de referință în ACEEAȘI rundă
(mediana rapoartelor), iar după o repornire alegerea din ultimele 24 h se ia din `neuronal_backend`. Verificări:
- o rafală care încetinește referința în 2 runde consecutive nu mai mută antrenarea pe un backend mai lent cu 30%
  (cu 3 runde și mediana timpilor, da);
- după o repornire (memoria goală) alegerea vine din bază, fără probă; după 24 h, cu altă versiune sau cu backendul
  indisponibil → probă nouă;
- pasul rețelei după repornire: aceeași alegere, nicio probă nouă scrisă, același rezultat."""
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai import neuronal, neuronal_backend as nb  # noqa: E402

H = 3_600_000


def _retea_date(n=8000, k=6, seed=3):
    rng = np.random.default_rng(seed)
    X = rng.normal(0, 1, (n, 13))
    y = np.clip(np.tanh(X[:, 0]) + rng.normal(0, 0.5, n), -3, 3)
    net = neuronal.Retea(13, seed=seed)
    for _ in range(k - 1):
        net.adauga_neuron()
    net.a = rng.normal(0, 0.2, net.neuroni)
    net.mu, net.sd = X.mean(axis=0), X.std(axis=0) + 1e-9
    return net, net.norm(X), y


def test_rafala_pe_doua_runde_nu_muta_backendul():
    net, Z, y = _retea_date()
    vechi = dict(nb.EPOCI)
    apeluri = {"n": 0}

    def numpy_rafala(*a):                                # primele 2 runde ale referinței: procesorul ocupat de altcineva
        apeluri["n"] += 1
        if apeluri["n"] <= 2:
            time.sleep(0.25)
        return vechi["numpy"](*a)

    def mai_lent(*a):                                    # candidatul: aceleași formule, mereu cu 30% mai lent
        t = time.perf_counter()
        vechi["numpy"](*a)
        time.sleep(0.3 * (time.perf_counter() - t) + 0.002)

    try:
        nb.EPOCI["numpy"] = numpy_rafala
        nb.EPOCI["einsum"] = mai_lent
        rez = nb.proba(net, Z, y, backenduri=["numpy", "einsum"], loturi=3)
        ales = nb.decide(rez)
    finally:
        nb.EPOCI.clear(); nb.EPOCI.update(vechi)
    pe = {r["backend"]: r for r in rez}
    assert ales == "numpy", (ales, pe)
    assert pe["einsum"]["raport_median"] is not None and pe["einsum"]["raport_median"] > 1.0, pe["einsum"]
    print(f"  ✔ rafala pe 2 runde ale referinței: activ {ales}; raportul median einsum / numpy "
          f"{pe['einsum']['raport_median']:.2f} ({nb.RUNDE} runde: {pe['einsum']['raport_runde']})")


def _scrie_proba(db, sarcina, activ, ts, versiune=None):
    con = sqlite3.connect(db)
    try:
        con.executescript(nb.SCHEMA)
        for b in ("numpy", "numpy_bucati", "einsum"):
            con.execute("INSERT OR REPLACE INTO neuronal_backend VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (sarcina, b, ts, 1, "", 5.0, 1.0, 0.0, 1e-9, 1, int(b == activ), 1000, 6, versiune or nb.VERSIUNE))
        con.commit()
    finally:
        con.close()


def test_alegerea_peste_reporniri():
    net, Z, y = _retea_date(n=3000)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        db = Path(t) / "m.db"
        acum = 1_797_000_000_000
        _scrie_proba(db, "ora", "numpy_bucati", acum - 2 * H)
        orig = nb.proba
        probe = {"n": 0}

        def numara(*a, **k):
            probe["n"] += 1
            return orig(*a, **k)
        try:
            nb.proba = numara
            nb._ales.clear()                                         # repornire
            x = nb.alege("ora", net, Z, y, db=db, acum_ms=acum, loturi=2)
            assert x["backend"] == "numpy_bucati" and x.get("din_baza") == acum - 2 * H and probe["n"] == 0, x
            nb._ales.clear()                                         # după 24 h: probă nouă
            x = nb.alege("ora", net, Z, y, db=db, acum_ms=acum + 23 * H, loturi=2)
            assert probe["n"] == 1 and not x.get("din_baza"), x
            nb._ales.clear()                                         # altă versiune a codului: probă nouă
            _scrie_proba(db, "minut", "einsum", acum - H, versiune="alta")
            x = nb.alege("minut", net, Z, y, db=db, acum_ms=acum, loturi=2)
            assert probe["n"] == 2 and not x.get("din_baza"), x
            nb._ales.clear()                                         # backendul ales nu mai e disponibil: probă nouă
            _scrie_proba(db, "x", "torch_cuda", acum - H)
            x = nb.alege("x", net, Z, y, db=db, acum_ms=acum, loturi=2)
            assert probe["n"] == 3 and not x.get("din_baza"), x
            nb._ales.clear()                                         # fără bază (apelurile vechi): ca înainte, probă
            x = nb.alege("ora", net, Z, y, acum_ms=acum, loturi=2)
            assert probe["n"] == 4, x
        finally:
            nb.proba = orig
            nb._ales.clear()
    print("  ✔ după repornire alegerea vine din bază (fără probă); după 24 h / altă versiune / backend indisponibil → probă nouă")


def _db_pret(d: Path, S=25, T=24 * 26, seed=2):
    rng = np.random.default_rng(seed)
    T0 = 1_796_000_000_000 // H * H
    mid = 100 * np.exp(np.cumsum(rng.normal(0, 0.006, (T, S)), axis=0))
    db = d / "m.db"
    con = sqlite3.connect(db)
    try:
        con.execute("CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
        con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                        [(f"S{j}/USD:USD", T0 + i * H, mid[i, j], mid[i, j], mid[i, j], mid[i, j], 4000.0 + j)
                         for i in range(T) for j in range(S)])
        con.commit()
    finally:
        con.close()
    return db, T0 + (T - 1) * H


def test_pasul_dupa_repornire_pastreaza_alegerea():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        d = Path(t)
        db, last = _db_pret(d)
        try:
            nb._ales.clear(); nb._cache.clear()
            r1 = neuronal.pas(db, d, acum_ms=last - H, zile_validare=5)         # prima pornire: probă, scrisă
            con = sqlite3.connect(db)
            n1 = con.execute("SELECT COUNT(*) FROM neuronal_backend WHERE sarcina = 'ora'").fetchone()[0]
            con.close()
            net0 = (d / "neuronal.pkl").read_bytes()
            nb._ales.clear(); nb._cache.clear()                                 # repornire
            r2 = neuronal.pas(db, d, acum_ms=last, zile_validare=5)
            con = sqlite3.connect(db)
            n2 = con.execute("SELECT COUNT(*) FROM neuronal_backend WHERE sarcina = 'ora'").fetchone()[0]
            con.close()
            assert r2["backend"] == r1["backend"] and n2 == n1 and n1 >= 3, (r1.get("backend"), r2.get("backend"), n1, n2)
            # același pas cu proba refăcută (memoria și baza ignorate): aceeași cifră, în toleranță
            (d / "neuronal.pkl").write_bytes(net0)
            nb._ales["ora"] = {"backend": r1["backend"], "la": 4e18, "probe": [], "scris": 1}
            nb._cache.clear()
            r3 = neuronal.pas(db, d, acum_ms=last, zile_validare=5)
            assert r3["neuroni"] == r2["neuroni"] and abs(r3["ic_validare"] - r2["ic_validare"]) <= 1e-12, (r2, r3)
        finally:
            nb._ales.clear(); nb._cache.clear()
    print(f"  ✔ pasul după repornire: același backend ({r2['backend']}), nicio probă nouă ({n1} rânduri), aceeași cifră")


if __name__ == "__main__":
    teste = [test_rafala_pe_doua_runde_nu_muta_backendul, test_alegerea_peste_reporniri, test_pasul_dupa_repornire_pastreaza_alegerea]
    for t in teste:
        t()
    print(f"test_ai_44: OK ({len(teste)} verificări)")
