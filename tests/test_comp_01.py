import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[COMPANIE] 01 — primul flux complet, în umbră: registru -> birouri (specialiști) -> CIO -> CRO -> evidență -> evaluare.
Date sintetice: pe crypto semnalul merge PE DOS (specialistul trebuie să învețe asta), pe acțiuni merge normal."""
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai.company import orchestration as orc, registry, portfolio, risk_control  # noqa: E402
from pariuai.company.contracts import Opportunity, PortfolioIntent  # noqa: E402
from pariuai import engine as engine_mod  # noqa: E402

H = 3_600_000


def _db(T=140):
    d = Path(tempfile.mkdtemp()); db = d / "m.db"
    con = sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, net_long_pb REAL,
      net_short_pb REAL, PRIMARY KEY (ts, symbol, h));
    CREATE TABLE lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, rang REAL, retea REAL, trend REAL, revenire REAL,
      relatii REAL, stiri REAL, maestri REAL, ml REAL, istoric REAL, exec_latura INTEGER, exec_invatare INTEGER, PRIMARY KEY (ts, symbol));
    CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT);
    """)
    rng = np.random.default_rng(7)
    crypto = ["BTC", "ETH", "SOL", "XRP", "ADA", "DOGE"]          # C01: semnalul merge pe dos
    act = ["NVDAX", "AMD", "MU", "INTC"]                           # E01: semnalul merge normal
    t0 = 1_790_000_000_000 // H * H
    for i in range(T):
        ts = t0 + i * H
        for b in crypto + act + ["USDT", "XCU", "LARG"]:
            sym = f"{b}/USD:USD"
            x = float(rng.normal(0, 0.15))
            panta = -400.0 if b in crypto else 400.0
            brut = panta * x + float(rng.normal(0, 25))
            sp = 0.05 if b == "LARG" else 0.0004
            cost = 12.0
            con.execute("INSERT INTO lab_scenarii_decizie (ts, symbol, mid0, ansamblu, rang, retea) VALUES (?,?,?,?,?,?)", (ts, sym, 100.0, x, x, None))
            con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (ts, sym, 6, sp, sp, 0.0, brut, brut - cost, -brut - cost))
            if not (b == "MU" and i == T - 1):                     # la ultima bară MU nu are cotație
                con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", (sym, ts, 100 * (1 - sp / 2), 100 * (1 + sp / 2), sp))
    con.commit(); con.close()
    return db, t0, T


def main():
    # 1. registrul: instrumente reale -> birouri; monedele stabile nu sunt instrumente; puține instrumente = research_only
    assert registry.birou("BTC/USD:USD") == "C01" and registry.birou("NVDAX/USD:USD") == "E01" and registry.birou("XAU/USD:USD") == "R01"
    assert registry.birou("USDT/USD:USD") is None and registry.birou("NECUNOSCUT/USD:USD") == "C04"
    assert registry.stare("R02", 1) == "research_only" and registry.stare("C01", 10) == "shadow" and registry.stare("S01", 9) == "research_only"
    assert len(registry.BIROURI) == 20
    print("OK registrul: 20 de birouri, instrumente reale, stare după date")

    db, t0, T = _db()
    acum = t0 + (T + 8) * H
    r = orc.ciclu(db, acum_ms=acum)
    assert r["bare_noi"] == T and r["evaluate"] > 0, r
    con = sqlite3.connect(db)
    # 2. specialiștii învață pe propriile piețe: pe crypto semnalul e pe dos -> LONG-urile alese au semnal NEGATIV
    q = "SELECT AVG(d.ansamblu) FROM comp_oportunitati o JOIN lab_scenarii_decizie d ON d.ts=o.ts AND d.symbol=o.symbol WHERE o.desk=? AND o.sens=1 AND o.ts>?"
    tarziu = t0 + 80 * H
    a_crypto = con.execute(q, ("C01", tarziu)).fetchone()[0]
    a_act = con.execute(q, ("E01", tarziu)).fetchone()[0]
    assert a_crypto < -0.03 and a_act > 0.03, (a_crypto, a_act)
    net = con.execute("SELECT AVG(realizat_pb) FROM comp_oportunitati WHERE experiment=0 AND ts>?", (tarziu,)).fetchone()[0]
    assert net > 15, net
    print(f"OK specialiștii: C01 a învățat că semnalul merge pe dos (LONG la semnal mediu {a_crypto:+.2f}), E01 normal ({a_act:+.2f}); net idei {net:+.0f} pb")
    # 3. fără viitor: prima bară nu are nicio idee (niciun scenariu maturizat), iar evidența crește doar cu trecutul
    assert con.execute("SELECT COUNT(*) FROM comp_oportunitati WHERE ts < ?", (t0 + 6 * H,)).fetchone()[0] == 0
    ev = con.execute("SELECT ts, evidenta FROM comp_puls WHERE desk='C01' AND ts=?", (t0 + 50 * H,)).fetchone()
    assert ev[1] == (50 - 6 + 1) * 6, ev
    print("OK fără viitor: la bara T specialistul vede doar scenarii cu ts + 6 h <= T")
    # 4. CIO: un simbol o singură dată, capitalul o singură dată; CRO: plafoane respectate, fără cotație = blocat
    assert con.execute("SELECT MAX(n) FROM (SELECT COUNT(*) n FROM comp_portofoliu GROUP BY ts, symbol)").fetchone()[0] == 1
    assert con.execute("SELECT MAX(brut_cro) FROM comp_cicluri").fetchone()[0] <= 1.0 + 1e-9
    assert con.execute("SELECT MAX(w_cro) FROM comp_portofoliu").fetchone()[0] <= 0.10 + 1e-9
    assert con.execute("SELECT COUNT(*) FROM comp_oportunitati WHERE symbol IN ('LARG/USD:USD','USDT/USD:USD')").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM comp_oportunitati WHERE symbol='MU/USD:USD' AND ts=?", (t0 + (T - 1) * H,)).fetchone()[0] == 0
    op = lambda sym, sens, mu, desk="C01": Opportunity(desk, sym, 1, sens, 6, mu, mu - 80, mu + 80, 0.6, 50.0, 500, "t", mu <= 0, 0.0004)
    it = portfolio.aloca([op("A", 1, 30), op("A", -1, 20, "C02"), op("B", 1, -5), op("C", -1, 25)], 1)
    assert set(it.weights) == {("A", 1), ("C", -1)} and len(it.conflicts) == 1 and it.gross <= 1.0
    v = risk_control.evalueaza(it, {"A": 0.0004, "C": None}, acum_ms=1)
    assert v.status == "reduced" and set(v.approved) == {("A", 1)} and any("fără cotație" in m for m in v.reasons)
    v2 = risk_control.evalueaza(it, {"A": 0.0004, "C": 0.0004}, acum_ms=1 + 3 * H)
    assert v2.status == "veto" and not v2.approved
    mare = PortfolioIntent(1, {("A", 1): 0.9}, {("A", 1): "C01"}, {("A", 1): 30.0})
    assert abs(risk_control.evalueaza(mare, {"A": 0.0004}, 1).approved[("A", 1)] - 0.10) < 1e-9
    print("OK CIO și CRO: netting pe simbol, conflict notat, experimentele rămân pe margine, plafoane, date lipsă/vechi = blocat")
    # 5. evidență: o bară se procesează și se evaluează o singură dată; compania bate aleatorul pe datele cu tipar; nimic executat
    inainte = con.execute("SELECT COUNT(*), SUM(net_companie_pb) FROM comp_cicluri WHERE evaluat_la IS NOT NULL").fetchone()
    r2 = orc.ciclu(db, acum_ms=acum + H)
    dupa = con.execute("SELECT COUNT(*), SUM(net_companie_pb) FROM comp_cicluri WHERE evaluat_la IS NOT NULL").fetchone()
    assert r2["bare_noi"] == 0 and r2["evaluate"] == 0 and inainte == dupa
    rp = orc.raport(db)
    t = rp["total"]
    assert t["net_companie_pb_pe_bara"] > t["net_aleator_pb_pe_bara"] and t["percentila_vs_aleator"] > 0.6, t
    assert con.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 0
    st = {b["desk"]: b["stare"] for b in rp["birouri"]}
    assert st["C01"] == "shadow" and st["E01"] == "shadow" and st["R02"] == "research_only"
    print(f"OK evidență: idempotent; compania {t['net_companie_pb_pe_bara']:+.1f} pb/bară față de aleator {t['net_aleator_pb_pe_bara']:+.1f}; nicio tranzacție")
    assert hasattr(engine_mod.Engine, "_companie") and "self._companie" in Path(engine_mod.__file__).read_text(encoding="utf-8")
    print("OK motorul rulează compania o dată pe oră, în umbră")
    print("TOATE CELE 6 VERIFICĂRI AU TRECUT")


if __name__ == "__main__":
    main()
