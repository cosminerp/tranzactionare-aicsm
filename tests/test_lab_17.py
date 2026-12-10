import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[LAB] 17 — K3 (A4) pentru compania v1: manifestul barei la T și maturizarea cu stări (pending / partial / complete /
expired_missing), ca `academy.scoreaza`. Bara nu se mai închide la primele rezultate: eticheta întârziată (ADA, +2,05 pb
în portofoliu) intră o singură dată, iar o bară finală nu se mai rescrie.

Pe codul vechi pică: `_evalueaza` închidea bara (evaluat_la) la primele etichete și ADA nu mai intra niciodată."""
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai.company import orchestration as orc  # noqa: E402

H = 3_600_000
T0 = 1_796_000_000_000 // H * H
UNIV = ["BTC", "ETH", "SOL", "XRP", "ADA", "DOGE", "LINK", "DOT", "AVAX", "LTC"]
LAB = """
CREATE TABLE IF NOT EXISTS lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL,
  net_long_pb REAL, net_short_pb REAL, PRIMARY KEY (ts, symbol, h));
CREATE TABLE IF NOT EXISTS lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, rang REAL, retea REAL,
  trend REAL, revenire REAL, relatii REAL, stiri REAL, maestri REAL, ml REAL, istoric REAL, exec_latura INTEGER,
  exec_invatare INTEGER, PRIMARY KEY (ts, symbol));
CREATE TABLE IF NOT EXISTS spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));
CREATE TABLE IF NOT EXISTS comp_manifest (ts INTEGER, symbol TEXT, desk TEXT, sp0 REAL, ansamblu REAL, eligibil INTEGER,
  scris_la INTEGER, PRIMARY KEY (ts, symbol));
"""


def ok(m):
    print("OK", m)


def _sym(b):
    return f"{b}/USD:USD"


def _eticheta(con, ts, b, brut, cost=12.0):
    con.execute("INSERT OR REPLACE INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)",
                (ts, _sym(b), 6, 0.0004, 0.0004, 0.0, brut, brut - cost, -brut - cost))


def _bara(con, ts, pozitii, fara=(), scris_la=None):
    """O bară scrisă ca de `orchestration._bara`: fotografia deciziei, manifestul la T, portofoliul (ponderile CRO) și
    ciclul; plus etichetele h = 6 pentru tot universul, mai puțin `fara`."""
    for i, b in enumerate(UNIV):
        a = (i - 4.5) / 10.0
        con.execute("INSERT INTO lab_scenarii_decizie (ts, symbol, mid0, ansamblu, rang) VALUES (?,?,?,?,?)", (ts, _sym(b), 100.0, a, a))
        con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", (_sym(b), ts, 99.98, 100.02, 0.0004))
        con.execute("INSERT INTO comp_manifest VALUES (?,?,?,?,?,?,?)", (ts, _sym(b), "C01", 0.0004, a, 1, scris_la or ts + 60_000))
        if b not in fara:
            _eticheta(con, ts, b, 10.0 * (i - 4.5))
    for b, sens, w in pozitii:
        con.execute("INSERT INTO comp_portofoliu VALUES (?,?,?,?,?,?,?,NULL)", (ts, _sym(b), sens, "C01", 20.0, w, w))
        con.execute("INSERT INTO comp_oportunitati VALUES (?,?,?,?,6,20,-50,90,0.6,40,100,'t',0,0.0004,NULL,1)", (ts, "C01", _sym(b), sens))
    brut = float(sum(w for _, _, w in pozitii))
    con.execute("INSERT INTO comp_cicluri (ts, brut_cio, brut_cro, verdict, motive, conflicte, motiv_cio, limite, n_eligibile, scris_la) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)", (ts, brut, brut, "approved", "[]", "[]", "test", "v", len(UNIV), ts + 60_000))
    con.commit()


def _db():
    db = Path(tempfile.mkdtemp()) / "m.db"
    con = orc._con(db)
    con.executescript(LAB)
    return db, con


def test_ada_intarziata():
    db, con = _db()
    T = T0
    # ADA LONG (w 0,10) și BTC SHORT (w 0,10); eticheta ADA sosește cu ~6 h întârziere (următoarea descărcare Kraken)
    _bara(con, T, [("ADA", 1, 0.10), ("BTC", -1, 0.10)], fara=("ADA",))
    btc = -(10.0 * (0 - 4.5)) - 12.0                                   # net_short BTC = +33 pb
    n = orc._evalueaza(con, T + 7 * H)
    c = con.execute("SELECT net_companie_pb, evaluat_la FROM comp_cicluri WHERE ts = ?", (T,)).fetchone()
    assert c[1] is None, f"bara s-a închis la primele rezultate (evaluat_la = {c[1]}), fără eticheta ADA"
    st = con.execute("SELECT stare, n_pozitii, n_etichete, rev FROM comp_maturizare WHERE ts = ?", (T,)).fetchone()
    assert st == ("partial", 2, 1, 0) and n == 1, (st, n)
    assert abs(c[0] - 0.10 * btc) < 1e-9, c
    assert con.execute("SELECT realizat_pb FROM comp_portofoliu WHERE ts = ? AND symbol = ?", (T, _sym("ADA"))).fetchone()[0] is None
    ok(f"T + 7 h: bara e „partial” (1 din 2 etichete), cifra provizorie {c[0]:+.2f} pb, evaluat_la NULL")
    # sosește eticheta ADA: net_long = +20,5 pb -> +2,05 pb în portofoliu
    con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (T, _sym("ADA"), 6, 0.0004, 0.0004, 0.0, 32.5, 20.5, -44.5))
    con.commit()
    n = orc._evalueaza(con, T + 13 * H)
    c = con.execute("SELECT net_companie_pb, evaluat_la, net_generatie_pb, net_aleator_pb FROM comp_cicluri WHERE ts = ?", (T,)).fetchone()
    st = con.execute("SELECT stare, n_pozitii, n_etichete, rev, manifest FROM comp_maturizare WHERE ts = ?", (T,)).fetchone()
    assert n == 1 and st == ("complete", 2, 2, 1, "la T"), (n, st)
    assert abs(c[0] - (0.10 * btc + 2.05)) < 1e-9 and c[1] == T + 13 * H, c
    assert c[2] is not None and c[3] is not None
    assert con.execute("SELECT realizat_pb FROM comp_portofoliu WHERE ts = ? AND symbol = ?", (T, _sym("ADA"))).fetchone()[0] == 20.5
    assert con.execute("SELECT realizat_pb FROM comp_oportunitati WHERE ts = ? AND symbol = ?", (T, _sym("ADA"))).fetchone()[0] == 20.5
    ok(f"T + 13 h: eticheta ADA intră (+2,05 pb), bara devine „complete”: {c[0]:+.2f} pb, rev 1")
    # o singură dată: o nouă evaluare nu schimbă nimic, nici dacă eticheta din scenarii s-ar schimba ulterior
    inainte = con.execute("SELECT * FROM comp_cicluri WHERE ts = ?", (T,)).fetchone()
    assert orc._evalueaza(con, T + 14 * H) == 0
    con.execute("UPDATE lab_scenarii SET net_long_pb = 999 WHERE ts = ? AND symbol = ?", (T, _sym("ADA")))
    con.commit()
    assert orc._evalueaza(con, T + 20 * H) == 0
    assert con.execute("SELECT * FROM comp_cicluri WHERE ts = ?", (T,)).fetchone() == inainte
    assert con.execute("SELECT realizat_pb FROM comp_portofoliu WHERE ts = ? AND symbol = ?", (T, _sym("ADA"))).fetchone()[0] == 20.5
    ok("eticheta intră o singură dată: o bară finală nu se mai rescrie")
    con.close()


def test_expired_si_pending():
    db, con = _db()
    T1, T2 = T0, T0 + H
    _bara(con, T1, [("XRP", 1, 0.10), ("ETH", -1, 0.05)], fara=("XRP",))     # XRP nu primește niciodată eticheta
    _bara(con, T2, [("SOL", 1, 0.10)], fara=tuple(UNIV))                    # T2: nicio etichetă (descărcarea lipsește)
    orc._evalueaza(con, T2 + 7 * H)
    st = dict(con.execute("SELECT ts, stare FROM comp_maturizare").fetchall())
    assert st == {T1: "partial", T2: "pending"}, st
    assert con.execute("SELECT COUNT(*) FROM comp_cicluri WHERE evaluat_la IS NOT NULL").fetchone()[0] == 0
    # 48 h după maturizare: finale, cu ce există
    acum = T2 + (6 + 49) * H
    orc._evalueaza(con, acum)
    r1 = con.execute("SELECT stare, n_pozitii, n_etichete FROM comp_maturizare WHERE ts = ?", (T1,)).fetchone()
    r2 = con.execute("SELECT stare FROM comp_maturizare WHERE ts = ?", (T2,)).fetchone()
    c1 = con.execute("SELECT net_companie_pb, evaluat_la FROM comp_cicluri WHERE ts = ?", (T1,)).fetchone()
    c2 = con.execute("SELECT net_companie_pb, evaluat_la FROM comp_cicluri WHERE ts = ?", (T2,)).fetchone()
    assert r1 == ("expired_missing", 2, 1) and r2 == ("expired_missing",), (r1, r2)
    eth = -(10.0 * (1 - 4.5)) - 12.0
    assert abs(c1[0] - 0.05 * eth) < 1e-9 and c1[1] == acum and c2 == (None, acum), (c1, c2)
    m = orc.raport(db)["maturizare"]
    assert m["stari"]["expired_missing"] == 2 and m["pozitii_fara_eticheta_la_final"] == 2 and m["manifest_la_T"] == 2, m
    ok("după 48 h: „expired_missing”, final cu ce există; bara fără nicio etichetă se închide fără rezultat; raportul le numără")
    con.close()


def test_manifest_in_flux():
    """Prin `ciclu`: manifestul se scrie la T (universul eligibil = n_eligibile), iar fără întârzieri totul e „complete”."""
    db, con = _db()
    rng = np.random.default_rng(5)
    NB = 30
    for i in range(NB):
        ts = T0 + i * H
        for b in UNIV + ["LARG"]:
            x = float(rng.normal(0, 0.15)); sp = 0.05 if b == "LARG" else 0.0004
            brut = -400.0 * x + float(rng.normal(0, 25))
            con.execute("INSERT INTO lab_scenarii_decizie (ts, symbol, mid0, ansamblu, rang) VALUES (?,?,?,?,?)", (ts, _sym(b), 100.0, x, x))
            con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", (_sym(b), ts, 100 * (1 - sp / 2), 100 * (1 + sp / 2), sp))
            con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (ts, _sym(b), 6, sp, sp, 0.0, brut, brut - 12, -brut - 12))
    con.commit(); con.close()
    r = orc.ciclu(db, acum_ms=T0 + (NB + 8) * H)
    con = sqlite3.connect(db)
    assert r["bare_noi"] == NB, r
    man = dict(con.execute("SELECT ts, SUM(eligibil) FROM comp_manifest GROUP BY ts").fetchall())
    el = dict(con.execute("SELECT ts, n_eligibile FROM comp_cicluri").fetchall())
    assert len(man) == NB and man == el, (len(man), man, el)
    assert con.execute("SELECT COUNT(*) FROM comp_manifest WHERE symbol = ? AND eligibil = 1", (_sym("LARG"),)).fetchone()[0] == 0
    st = dict(con.execute("SELECT stare, COUNT(*) FROM comp_maturizare GROUP BY stare").fetchall())
    assert st == {"complete": NB}, st
    assert con.execute("SELECT COUNT(*) FROM comp_portofoliu WHERE w_cro > 0 AND realizat_pb IS NULL").fetchone()[0] == 0
    assert orc.ciclu(db, acum_ms=T0 + (NB + 9) * H)["evaluate"] == 0
    ok(f"manifestul la T pe toate cele {NB} de bare (universul eligibil = n_eligibile, piața cu spread 5% în afara lui); toate „complete”; idempotent")
    con.close()


def test_migrare():
    """Barele închise de codul vechi: cifrele rămân; cele cu o poziție fără rezultat se redeschid și eticheta intră o dată."""
    db, con = _db()
    T1, T2 = T0, T0 + H
    _bara(con, T1, [("BTC", -1, 0.10)])
    _bara(con, T2, [("ADA", 1, 0.10), ("BTC", -1, 0.10)], fara=("ADA",))
    btc = -(10.0 * (0 - 4.5)) - 12.0
    # cum le lăsa codul vechi: închise la prima evaluare, ADA fără rezultat
    con.execute("UPDATE comp_portofoliu SET realizat_pb = ? WHERE symbol = ?", (btc, _sym("BTC")))
    con.execute("UPDATE comp_cicluri SET net_companie_pb = ?, net_generatie_pb = 1.5, net_aleator_pb = -2.5, aleator_p = 0.7, "
                "evaluat_la = ? WHERE ts IN (?, ?)", (0.10 * btc, T2 + 7 * H, T1, T2))
    con.commit()
    vechi1 = con.execute("SELECT * FROM comp_cicluri WHERE ts = ?", (T1,)).fetchone()
    orc._evalueaza(con, T2 + 8 * H)
    st = dict(con.execute("SELECT ts, stare FROM comp_maturizare").fetchall())
    assert st == {T1: "complete", T2: "partial"}, st
    assert con.execute("SELECT * FROM comp_cicluri WHERE ts = ?", (T1,)).fetchone() == vechi1
    _eticheta(con, T2, "ADA", 32.5)                                      # net_long 20,5
    con.commit()
    orc._evalueaza(con, T2 + 14 * H)
    c = con.execute("SELECT net_companie_pb, evaluat_la FROM comp_cicluri WHERE ts = ?", (T2,)).fetchone()
    assert con.execute("SELECT stare, manifest FROM comp_maturizare WHERE ts = ?", (T2,)).fetchone() == ("complete", "la T")
    assert abs(c[0] - (0.10 * btc + 2.05)) < 1e-9 and c[1] == T2 + 14 * H, c
    assert con.execute("SELECT * FROM comp_cicluri WHERE ts = ?", (T1,)).fetchone() == vechi1
    ok("migrarea: barele vechi complete rămân neatinse; cea cu ADA fără rezultat se redeschide și ADA intră (+2,05 pb)")
    con.close()


def main():
    test_ada_intarziata()
    test_expired_si_pending()
    test_manifest_in_flux()
    test_migrare()
    print("TOATE CELE 4 VERIFICĂRI K3 AU TRECUT")


if __name__ == "__main__":
    main()
