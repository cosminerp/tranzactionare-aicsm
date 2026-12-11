import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 27 — M12 pasul (a): rețeaua de levier, în umbră (pariuai/levier.py, apelată din engine._neuronal):
- multiplicatorul riscului e Kelly fracționat în unități de risc, tăiat la [0; 3]; fără avantaj = 0 („nu intra”);
- pe scenarii virtuale cu avantaj real pe o voce, rețeaua dă mărime mai mare acolo unde vocea e de acord cu latura și
  bate mărimea fixă pe date nevăzute;
- fără viitor: multiplicatorii scriși pentru o bară nu se schimbă dacă rezultatele scenariilor încheiate DUPĂ decizia
  acelei bare sunt altele (antrenarea folosește doar ce se știa la decizie);
- multiplicatorii scriși se verifică după 6 h pe rezultatul scenariului (realizat_pb, realizat_r = net / risc);
- pasul orar al aplicației (engine._neuronal) apelează și rețeaua de levier; o eroare a ei nu oprește nimic."""
import shutil
import sqlite3
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai import levier  # noqa: E402

H = 3_600_000
T0 = 1_790_000_000_000 // H * H
NB, PRIMA_DEC = 150, 30
SYMS = ["BTC/USD:USD"] + [f"S{i:02d}/USD:USD" for i in range(40)]


def ok(m):
    print("  OK", m)


def _db(cale: Path, seed: int = 3):
    rng = np.random.default_rng(seed)
    con = sqlite3.connect(cale)
    con.executescript("""
    CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE inregistrari (ts INTEGER, symbol TEXT, last REAL, mark REAL, spread REAL, funding REAL, oi REAL,
      vol24 REAL, PRIMARY KEY (ts, symbol));
    CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL,
      net_long_pb REAL, net_short_pb REAL, PRIMARY KEY (ts, symbol, h)) WITHOUT ROWID;
    CREATE TABLE lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, rang REAL, retea REAL,
      trend REAL, revenire REAL, relatii REAL, stiri REAL, maestri REAL, ml REAL, istoric REAL, exec_latura INTEGER,
      exec_invatare INTEGER, PRIMARY KEY (ts, symbol)) WITHOUT ROWID;""")
    cnd, inr, fund, dec, sc = [], [], [], [], []
    for s in SYMS:
        p = 100.0 * np.exp(np.cumsum(rng.normal(0, 0.01, NB)))
        for k in range(NB):
            t = T0 + k * H
            cnd.append((s, t, p[k], p[k] * 1.004, p[k] * 0.996, p[k], 5000.0))
            inr.append((t + H, s, p[k], p[k], 0.001, 0.0, 0.0, 1e6))
            fund.append((s, t + H, 0.00001))
    last_bar = T0 + (NB - 1) * H
    for k in range(PRIMA_DEC, NB):
        t = T0 + k * H
        for s in SYMS:
            v = rng.uniform(-0.3, 0.3, 10)
            dec.append((t, s, 100.0, *map(float, v), 0, 0))
            if t + 6 * H <= last_bar + H:   # scenariul e încheiat doar după 6 h
                brut = 90.0 * np.sign(v[3]) + rng.normal(0, 120)   # vocea „trend” (v[3]) are avantaj real
                sc.append((t, s, 6, 0.001, 0.001, 0.0, brut, brut - 25.0, -brut - 25.0))
    con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", cnd)
    con.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", inr)
    con.executemany("INSERT INTO funding VALUES (?,?,?)", fund)
    con.executemany("INSERT INTO lab_scenarii_decizie VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", dec)
    con.executemany("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", sc)
    con.commit()
    con.close()
    return last_bar + H + 120_000   # „acum”: la 2 minute după închiderea ultimei bare


def _umbra(cale: Path):
    con = sqlite3.connect(cale)
    try:
        return con.execute("SELECT ts, symbol, latura, mult, mu_r FROM levier_umbra ORDER BY ts, symbol, latura").fetchall()
    finally:
        con.close()


def test_multiplicatorul_kelly():
    m = levier.multiplicator([-0.5, 0.0, 0.04, 0.02, 1.0], 1.0)
    assert np.allclose(m, [0.0, 0.0, 1.0, 0.5, 3.0]), m
    assert levier.crestere([0, 0], [-3, 2]) == 0.0
    ok("multiplicatorul: fără avantaj 0, μ 0,04 R / σ² 1 → 1 (riscul de acum), plafonat la 3")


def test_umbra_fara_viitor_si_verificare():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        a_dir, b_dir = tmp / "a", tmp / "b"
        a_dir.mkdir(); b_dir.mkdir()
        db_a = a_dir / "m.db"
        acum = _db(db_a)
        db_b = b_dir / "m.db"
        shutil.copy(db_a, db_b)
        bare = levier._bare_de_scris(db_a, acum)
        assert len(bare) == 12 and bare[-1] == T0 + (NB - 1) * H, bare
        prag_cunoscut = min(bare) + H
        # în copia B, rezultatele scenariilor încheiate DUPĂ decizia primei bare noi sunt inversate (alt „viitor”)
        con = sqlite3.connect(db_b)
        n_inv = con.execute("UPDATE lab_scenarii SET net_long_pb = -net_long_pb, net_short_pb = -net_short_pb, "
                            "brut_pb = -brut_pb WHERE ts + ? > ?", (6 * H, prag_cunoscut)).rowcount
        con.commit(); con.close()
        assert n_inv > 0
        ra = levier.pas(db_a, a_dir, acum_ms=acum)
        rb = levier.pas(db_b, b_dir, acum_ms=acum)
        assert "eroare" not in ra and "sarit" not in ra, ra
        assert ra["date_pana_la"] == prag_cunoscut and ra["bare_scrise"] == 12
        ua, ub = _umbra(db_a), _umbra(db_b)
        assert len(ua) == 12 * len(SYMS) * 2, len(ua)
        assert ua == ub, "multiplicatorii depind de rezultate necunoscute la decizie"
        ok(f"fără viitor: {len(ua)} multiplicatori identici când {n_inv} rezultate de după decizie sunt inversate")
        m = np.array([r[3] for r in ua])
        assert m.min() >= 0.0 and m.max() <= levier.MULT_MAX
        # avantajul real (vocea trend de acord cu latura) primește mărime mai mare
        con = sqlite3.connect(db_a)
        tr = dict(((t, s), v) for t, s, v in con.execute("SELECT ts, symbol, trend FROM lab_scenarii_decizie"))
        con.close()
        acord = np.array([np.sign(tr[(r[0], r[1])]) == r[2] for r in ua])
        assert m[acord].mean() > m[~acord].mean() + 0.3, (m[acord].mean(), m[~acord].mean())
        assert ra["g_validare"] > ra["g_fix"], ra
        ok(f"multiplicator mediu {m[acord].mean():.2f} cu vocea de acord față de {m[~acord].mean():.2f}; creșterea pe "
           f"date nevăzute {ra['g_validare'] * 1e4:+.1f} pb față de fix {ra['g_fix'] * 1e4:+.1f} pb")
        # nicio bară nouă: pasul nu rescrie nimic; verificarea după 6 h completează rezultatele
        r2 = levier.pas(db_a, a_dir, acum_ms=acum + H)
        assert r2.get("sarit") and r2["verificate_acum"] > 0, r2
        con = sqlite3.connect(db_a)
        v = con.execute("SELECT u.realizat_pb, u.realizat_r, u.risc_pb, s.net_long_pb, s.net_short_pb, u.latura "
                        "FROM levier_umbra u JOIN lab_scenarii s ON s.ts = u.ts AND s.symbol = u.symbol AND s.h = 6 "
                        "WHERE u.realizat_pb IS NOT NULL").fetchall()
        n_ist = con.execute("SELECT COUNT(*) FROM levier_istoric").fetchone()[0]
        con.close()
        assert len(v) == r2["verificate_acum"] and n_ist == 1
        for real, rr, risc, nl, ns, lat in v:
            assert real == (nl if lat == 1 else ns)
            assert abs(rr - np.clip(real / risc, -levier.R_MAX, levier.R_MAX)) < 1e-9
        rep = r2["live"]
        assert rep["verificate"] == len(v) and rep["long"]["n"] + rep["short"]["n"] == len(v)
        ok(f"verificare după 6 h: {len(v)} multiplicatori cu rezultatul lor; raport fix {rep['fix_r']:+.3f} R, rețea "
           f"{rep['retea_r']:+.3f} R")


def test_pasul_orar_apeleaza_reteaua_de_levier():
    from pariuai import engine, neuronal
    apeluri = []
    vechi_n, vechi_l = neuronal.pas, levier.pas
    try:
        neuronal.pas = lambda *a, **k: apeluri.append("neuronal")

        def _strica(*a, **k):
            apeluri.append("levier")
            raise RuntimeError("test")
        levier.pas = _strica
        jurnal = []
        fals = types.SimpleNamespace(store=types.SimpleNamespace(path=Path("x.db"), log=lambda m, l="info": jurnal.append(m)),
                                     say=lambda *a, **k: None)
        engine.Engine._neuronal(fals)
    finally:
        neuronal.pas, levier.pas = vechi_n, vechi_l
    assert apeluri == ["neuronal", "levier"], apeluri
    assert any("Rețeaua de levier" in m for m in jurnal), jurnal
    ok("pasul orar: rețeaua care crește singură, apoi rețeaua de levier; eroarea ei doar se notează")


if __name__ == "__main__":
    test_multiplicatorul_kelly()
    test_umbra_fara_viitor_si_verificare()
    test_pasul_orar_apeleaza_reteaua_de_levier()
    print("test_ai_27: toate verificările au trecut")
