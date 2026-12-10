import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 29 — K1, specialistul generația 2: fundingul așteptat din rata VĂZUTĂ la decizie și cu transmisia ÎNVĂȚATĂ pe trepte
de |rată| (nu constanta 0,72 de pe 3,5 zile).

Pe 62 de zile reale, ratele obișnuite trec ~0,7–0,78 în fundingul plătit pe 6 h, iar cele extreme (> 10 pb/h) se întorc
repede (~0,34). Verifică: (1) transmisia învățată recunoaște rata persistentă (≈ 1) și vârful de o oră (≈ 1/6) și prezice
fundingul mai bine decât 0,72; (2) fără viitor: ratele de la T încolo nu schimbă transmisia de la T; (3) rata de la decizie
vine din `inregistrari` (tickerul văzut atunci), iar fără înregistrare rămâne ultima etichetă < ts; (4) ciclul candidatului
folosește transmisia: o idee LONG pe un vârf de funding de o oră nu mai e umflată la 0,72 × 6 ore, iar transmisia apare în
`prag_detalii`."""
import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai.company import desks  # noqa: E402
from pariuai.company import orchestration as orc  # noqa: E402

H = 3_600_000
C01 = ["BTC", "ETH", "SOL", "XRP", "BNB", "DOGE", "ADA", "TRX", "LTC", "BCH"]
VARF = ("SOL", "DOGE", "ADA", "TRX")       # vârf de funding de o oră (−30 pb/h) la fiecare 8 ore, apoi 0
VARF_RATA = -0.003
NORMAL_RATA = 0.00005                      # 0,5 pb/h, persistentă
ZILE_FUNDING = 40
BARE = 40


def _rata(b, lab):
    if b in VARF:
        return VARF_RATA if (lab // H) % 8 == 0 else 0.0
    return NORMAL_RATA


def _db(tmp: Path, fara_inreg_la=None):
    db = tmp / "m.db"
    con = sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, net_long_pb REAL,
      net_short_pb REAL, PRIMARY KEY (ts, symbol, h));
    CREATE TABLE lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, rang REAL, retea REAL, trend REAL, revenire REAL,
      relatii REAL, stiri REAL, maestri REAL, ml REAL, istoric REAL, exec_latura INTEGER, exec_invatare INTEGER, PRIMARY KEY (ts, symbol));
    CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE inregistrari (ts INTEGER, symbol TEXT, last REAL, mark REAL, spread REAL, funding REAL, oi REAL, vol24 REAL);
    CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT);
    """)
    rng = np.random.default_rng(11)
    t0 = 1_790_000_000_000 // (24 * H) * (24 * H)          # prima bară de decizie
    sp = 0.0004
    for i in range(-ZILE_FUNDING * 24, BARE + 30):
        lab = t0 + i * H
        for b in C01:
            con.execute("INSERT INTO funding VALUES (?,?,?)", (f"{b}/USD:USD", lab, _rata(b, lab)))
    for i in range(BARE):
        ts = t0 + i * H
        for b in C01:
            sym = f"{b}/USD:USD"
            v = rng.normal(0, 0.15, 10)
            con.execute("INSERT INTO lab_scenarii_decizie VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (ts, sym, 100.0, *map(float, v), 0, 0))
            con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", (sym, ts, 100 * (1 - sp / 2), 100 * (1 + sp / 2), sp))
            if fara_inreg_la is None or ts != fara_inreg_la:
                # tickerul de la decizia barei ts arată rata cu eticheta ts + 1 (ca pe calculator: 99,1% din perechi)
                con.execute("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", (ts, sym, 100.0, 100.0, sp, _rata(b, ts + H), 0, 1e6))
            for h in (1, 6, 24):
                brut = float(rng.normal(0, 40 * np.sqrt(h)))
                f = sum(_rata(b, ts + k * H) for k in range(1, h + 1)) * 1e4
                c = 16.0 + sp * 1e4
                con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (ts, sym, h, sp, sp, f, brut, brut - c - f, -brut - c + f))
    con.commit(); con.close()
    return db, t0


def main():
    assert hasattr(desks, "transmisie_invatata"), "lipsește K1 r28: transmisia fundingului nu se învață (desks.transmisie_invatata)"
    tmp = Path(tempfile.mkdtemp())
    try:
        db, t0 = _db(tmp)
        con = sqlite3.connect(db)
        f = pd.read_sql("SELECT symbol, ts, rate FROM funding", con)
        F = f.pivot_table(index="ts", columns="symbol", values="rate", aggfunc="last").sort_index()

        # 1. transmisia: persistentă ≈ 1, vârful de o oră ≈ 1/6 (la 6 h); prezice mai bine decât 0,72
        T = t0 + 30 * H
        tr = desks.transmisie_invatata(F, 6, T)
        assert tr[0] is not None and tr[0] > 0.95, tr
        assert tr[3] is not None and 0.1 < tr[3] < 0.25, tr
        k = F.ffill().shift(-1)
        y = F.fillna(0).rolling(6).sum().shift(-6)
        sel = (k.index >= T) & (k.index <= T + 6 * H)
        kk, yy = k[sel].to_numpy().ravel(), y[sel].to_numpy().ravel()
        ok = np.isfinite(kk) & np.isfinite(yy) & (kk != 0)
        nou = desks.funding_estimat_pb(kk[ok], 6, tr)
        vechi = desks.funding_estimat_pb(kk[ok], 6)
        e_nou, e_vechi = np.abs(nou - yy[ok] * 1e4).mean(), np.abs(vechi - yy[ok] * 1e4).mean()
        assert e_nou < 0.5 * e_vechi, (e_nou, e_vechi)
        print(f"OK transmisia învățată: rata persistentă {tr[0]:.2f}, vârful de o oră {tr[3]:.2f} (la 6 h); eroarea fundingului "
              f"pe orele următoare {e_vechi:.1f} → {e_nou:.1f} pb")

        # 2. fără viitor: ratele de la T încolo, schimbate -> aceeași transmisie la T
        F2 = F.copy()
        F2.loc[F2.index >= T] = np.random.default_rng(5).normal(0, 0.004, F2.loc[F2.index >= T].shape)
        assert desks.transmisie_invatata(F2, 6, T) == tr, "transmisia de la T depinde de ratele de după T"
        F3 = F.copy(); F3.loc[F3.index == T - H] = 0.01
        assert desks.transmisie_invatata(F3, 6, T) != tr, "ultima etichetă cunoscută (T − 1 h) trebuie să conteze"
        print("OK fără viitor: ratele de la T încolo nu schimbă transmisia de la T")

        # 3. rata de la decizie: din `inregistrari`; fără înregistrare, ultima etichetă < ts
        con.close()
        (tmp / "b").mkdir()
        db_b, _ = _db(tmp / "b", fara_inreg_la=t0 + 23 * H)
        cb = sqlite3.connect(db_b)
        p = orc._panel_v2(cb, t0 + (BARE - 1) * H)
        sol = p[p["symbol"] == "SOL/USD:USD"].set_index("ts")["rata"]
        assert sol.loc[t0 + 23 * H] == 0.0 and sol.loc[t0 + 15 * H] == VARF_RATA, (sol.loc[t0 + 23 * H], sol.loc[t0 + 15 * H])
        assert sol.loc[t0 + 7 * H] == VARF_RATA and sol.loc[t0 + 8 * H] == 0.0
        btc = p[p["symbol"] == "BTC/USD:USD"]["rata"]
        assert np.allclose(btc, NORMAL_RATA)
        cb.close()
        print("OK rata de la decizie: tickerul din `inregistrari` (vârful vizibil la bara dinaintea lui); fără înregistrare, "
              "ultima etichetă de dinaintea barei")

        # 4. ciclul candidatului folosește transmisia: LONG pe vârful de o oră nu mai e umflat la 0,72 × 6 h
        acum = t0 + (BARE + 30) * H
        con = orc._con(db)
        toate = [r[0] for r in con.execute("SELECT DISTINCT ts FROM lab_scenarii_decizie ORDER BY ts").fetchall()]
        orc.ciclu_v2(con, toate, acum)
        det = json.loads(con.execute("SELECT prag_detalii FROM comp_candidati_cicluri WHERE model = 'specialist-v2-h6' "
                                     "ORDER BY ts DESC LIMIT 1").fetchone()[0])
        assert "transmisie" in det and det["transmisie"]["3"] is not None and det["transmisie"]["3"] < 0.25, det
        varf = [t for t in toate if ((t + H) // H) % 8 == 0 and t >= t0 + 20 * H]
        fp = con.execute("SELECT funding_pb FROM comp_candidati WHERE model = 'specialist-v2-h6' AND symbol = 'SOL/USD:USD' "
                         "AND sens = 1 AND ts IN (%s)" % ",".join(map(str, varf))).fetchall()
        assert fp, "nicio idee LONG pe SOL la vârfurile de funding"
        fp = np.array([x[0] for x in fp], dtype=float)
        real = -VARF_RATA * 1e4                      # LONG încasează o singură oră de vârf în 6 h: 30 pb
        assert np.all(np.abs(fp - real) < 10), (fp, real)
        con.close()
        print(f"OK ciclul candidatului: LONG pe vârful de o oră, fundingul așteptat {fp.mean():+.1f} pb (realizat +{real:.0f}; "
              f"cu 0,72 × 6 h ar fi fost +{-VARF_RATA * 6e4 * desks.FUNDING_TRANSMIS:.0f})")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
    print("TOATE TESTELE [AI] 29 AU TRECUT")
