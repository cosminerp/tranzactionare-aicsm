import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[CONT] 12 — K2: CFO și CRO ai companiei (în umbră).

CFO (`company/finance.py`): contul virtual al companiei, registrul append-only `comp_registru` (brut, comision, spread,
funding pe fiecare poziție maturizată), capitalul alocat o singură dată (tranșe de 10.000 / 6), identitățile
(Σ pe birouri = total, Σ pe poziție = noțional × realizat, Σ pe ciclu = tranșa × netul ciclului).
CRO (`company/risk_control.py`): stopul zilnic / total din equity-ul companiei (înainte primea mereu 0), limitele relaxate
de pe demo nu intră, stresul comun BTC ±10% și registrul `comp_risc`.
Pe codul vechi pică: `company.finance` nu există, CRO nu vede pierderea companiei."""
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai.company import orchestration as orc, risk_control as cro  # noqa: E402
from pariuai.company import finance as cfo  # noqa: E402
from pariuai import experiment_scenarii as es  # noqa: E402

H = 3_600_000
PASSED = []


def ok(m):
    PASSED.append(m)
    print("OK", m)


def _db(T=60):
    """Ca în test_comp_01: pe crypto semnalul merge pe dos, pe acțiuni normal; plus scenarii de 1 h pentru β."""
    d = Path(tempfile.mkdtemp()); db = d / "m.db"
    con = sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, net_long_pb REAL,
      net_short_pb REAL, PRIMARY KEY (ts, symbol, h));
    CREATE TABLE lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, rang REAL, retea REAL, trend REAL, revenire REAL,
      relatii REAL, stiri REAL, maestri REAL, ml REAL, istoric REAL, exec_latura INTEGER, exec_invatare INTEGER, PRIMARY KEY (ts, symbol));
    CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));
    """)
    rng = np.random.default_rng(11)
    crypto = ["BTC", "ETH", "SOL", "XRP", "ADA", "DOGE"]
    act = ["NVDAX", "AMD", "MU", "INTC"]
    t0 = 1_790_000_000_000 // H * H
    for i in range(T):
        ts = t0 + i * H
        btc1 = float(rng.normal(0, 40))
        for b in crypto + act:
            sym = f"{b}/USD:USD"
            x = float(rng.normal(0, 0.15))
            brut = (-400.0 if b in crypto else 400.0) * x + float(rng.normal(0, 25))
            sp, fund = 0.0004, 2.0
            nl, ns = es.net_pb(100.0, 100.0 * (1 + brut / 1e4), sp, sp, fund / 1e4)
            con.execute("INSERT INTO lab_scenarii_decizie (ts, symbol, mid0, ansamblu, rang, retea) VALUES (?,?,?,?,?,?)",
                        (ts, sym, 100.0, x, x, None))
            con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)",
                        (ts, sym, 6, sp, sp, fund, brut, float(nl), float(ns)))
            b1 = btc1 if b == "BTC" else (2.0 * btc1 + float(rng.normal(0, 5)) if b == "ETH" else float(rng.normal(0, 30)))
            con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (ts, sym, 1, sp, sp, 0.0, b1, b1 - 16, -b1 - 16))
            con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", (sym, ts, 100 * (1 - sp / 2), 100 * (1 + sp / 2), sp))
    con.commit(); con.close()
    return db, t0


def test_componente_egale_cu_motorul_de_scenarii():
    """Descompunerea CFO folosește exact formulele motorului: Σ tipuri = netul, comisionul = intrare + ieșire."""
    for sens, brut, sp0, sp1, fund in ((1, 85.0, 0.0012, 0.0030, 3.5), (-1, 85.0, 0.0012, 0.0030, 3.5), (1, -240.0, 0.02, 0.01, -8.0),
                                       (-1, -240.0, 0.02, 0.01, -8.0)):
        nl, ns = es.net_pb(50.0, 50.0 * (1 + brut / 1e4), sp0, sp1, fund / 1e4)
        net = float(nl if sens > 0 else ns)
        c = cfo.componente(sens, net, brut, fund, sp0, sp1)
        assert abs(sum(c.values()) - net) < 1e-9, (c, net)
        assert abs(c["brut"] - sens * brut) < 1e-12 and abs(c["funding"] + sens * fund) < 1e-12, c
        # comisionul: 5 pb la intrare + 5 pb × (ieșire / intrare) la ieșire (ca motorul de scenarii)
        a0, a1, r = es.SLIP + sp0 / 2, es.SLIP + sp1 / 2, 1 + brut / 1e4
        e, f = (1 + a0, r * (1 - a1)) if sens > 0 else (1 - a0, r * (1 + a1))
        assert abs(c["comision"] + es.FEE * (1 + f / e) * 1e4) < 1e-9 and 9.0 < -c["comision"] < 11.0, c
        assert c["spread"] < 0, c     # jumătatea de spread + alunecarea, la intrare și la ieșire: mereu un cost
    ok("descompunerea pe poziție = motorul de scenarii (4 cazuri LONG/SHORT): Σ brut + comision + spread + funding = netul, "
       "comision ≈ 10 pb dus-întors")


def test_registrul_companiei_si_identitatile():
    db, t0 = _db()
    acum = t0 + 40 * H
    r = orc.ciclu(db, acum_ms=acum)
    assert "cfo" in r and r["cfo"]["pozitii_noi"] > 0, r
    con = sqlite3.connect(db)
    n_poz = con.execute("SELECT COUNT(*) FROM comp_portofoliu p JOIN comp_cicluri c ON c.ts = p.ts "
                        "WHERE c.evaluat_la IS NOT NULL AND p.w_cro > 0 AND p.realizat_pb IS NOT NULL").fetchone()[0]
    n_reg = con.execute("SELECT COUNT(*) FROM comp_registru").fetchone()[0]
    assert n_reg == 4 * n_poz == 4 * r["cfo"]["pozitii_noi"], (n_reg, n_poz, r)
    v = cfo.verifica(con)
    assert v["ok"], v
    assert v["birouri_egal_total"]["abatere_usd"] < 1e-9 and v["pozitie_egal_sursa"]["abatere_max_usd"] < 1e-9, v
    assert v["ciclu_egal_evaluare"]["cicluri"] > 5 and v["ciclu_egal_evaluare"]["abatere_max_usd"] < 1e-9, v
    s = cfo.situatie(con, acum)
    tot = con.execute("SELECT SUM(suma_usd) FROM comp_registru").fetchone()[0]
    assert abs(s["equity"] - (10_000 + tot)) < 0.01 and abs(sum(b["net_usd"] for b in s["pe_birou"].values()) - tot) < 0.05, s
    assert abs(sum(s["pe_tip"].values()) - tot) < 0.05 and s["pe_tip"]["comision"] < 0 and s["pe_tip"]["spread"] < 0, s
    # fără viitor: nimic din registru nu se realizează după momentul evaluării, nimic nerealizat nu intră
    assert con.execute("SELECT COUNT(*) FROM comp_registru WHERE ts_realizare > ?", (acum,)).fetchone()[0] == 0
    # append-only + idempotent
    for sql in ("UPDATE comp_registru SET suma_usd = 0", "DELETE FROM comp_registru"):
        try:
            con.execute(sql)
            raise AssertionError("comp_registru acceptă: " + sql)
        except sqlite3.DatabaseError as e:
            assert "append-only" in str(e), e
    con.close()
    r2 = orc.ciclu(db, acum_ms=acum)
    assert r2["cfo"]["pozitii_noi"] == 0, r2
    ok(f"registrul companiei: {n_poz} poziții maturizate → {n_reg} rânduri (brut, comision, spread, funding); "
       f"Σ birouri = total, Σ poziție = noțional × realizat, Σ ciclu = tranșa × netul ciclului (abatere 0); "
       f"equity {s['equity']:.2f} = 10.000 + Σ; append-only, a doua rulare 0 poziții noi")


def test_capitalul_alocat_o_singura_data():
    d = Path(tempfile.mkdtemp()); con = orc._con(d / "a.db")
    t0 = 1_790_000_000_000 // H * H
    for i in range(10):                                      # 10 cicluri la rând, fiecare cu tot capitalul propus
        con.execute("INSERT INTO comp_cicluri (ts, brut_cio, brut_cro, verdict) VALUES (?,?,?,?)", (t0 + i * H, 1.0, 1.0, "approved"))
    con.commit()
    v = cfo.verifica(con)
    assert abs(v["capital_alocat"]["max_fara_transe"] - 6.0) < 1e-9, v       # fără tranșe: de 6 ori capitalul
    assert abs(v["capital_alocat"]["max_fractie"] - 1.0) < 1e-9 and v["capital_alocat"]["ok"], v
    assert abs(cfo.expunere_deschisa(con, t0 + 9 * H) - 5 / 6) < 1e-9          # ciclurile vii înaintea barei
    assert abs(cfo.transa() - 10_000 / 6) < 1e-9
    ok("capitalul alocat o singură dată: 6 cicluri suprapuse de câte 1,0 ar fi 6,0× capitalul; cu tranșe de 10.000/6: 1,0×")


def test_cro_stop_din_equity_companiei():
    db, t0 = _db()
    acum = t0 + 40 * H
    orc.ciclu(db, acum_ms=acum)
    con = sqlite3.connect(db)
    zi0 = acum // (24 * H) * (24 * H)
    # o pierdere realizată azi, de 4% (peste stopul zilnic certificat de 3%), la 1 h înainte de bara următoare
    T = acum + H
    con.execute("INSERT INTO comp_registru VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (T - 7 * H, T - H, cfo.MODEL, "C01", "TEST/USD:USD", 1, "brut", -400.0, 1.0, 1666.67, -420.0, T))
    con.commit()
    zi_ant = con.execute("SELECT COALESCE(SUM(suma_usd), 0) FROM comp_registru WHERE ts_realizare < ?", (zi0,)).fetchone()[0]
    st = cro.stare_cont(con, T, {"stop_zilnic_pct": 100, "stop_total_pct": 100})   # demo relaxat: nu slăbește CRO
    assert st["pierdere_zi_pct"] < -3.0 and st["stop_zi"] and st["stop_zilnic_pct"] == 3.0, (st, zi_ant)
    # fără viitor: la o bară dinaintea realizării pierderii, CRO n-o vede
    st0 = cro.stare_cont(con, T - 2 * H, {})
    assert not st0["stop_zi"] and st0["pierdere_zi_pct"] > -3.0, st0
    con.close()
    r = orc.ciclu(db, acum_ms=T)
    assert r["bare_noi"] == 1, r
    con = sqlite3.connect(db)
    v, mot, brut = con.execute("SELECT verdict, motive, brut_cro FROM comp_cicluri WHERE ts = ?", (T,)).fetchone()
    assert v == "veto" and "stopul companiei" in mot and brut == 0.0, (v, mot, brut)
    rk = con.execute("SELECT equity, pierdere_zi_pct, stop_zi, stop_zilnic_pct, expunere_noua FROM comp_risc WHERE ts = ?", (T,)).fetchone()
    assert rk[2] == 1 and rk[1] < -3.0 and rk[3] == 3.0 and rk[4] == 0.0, rk
    n_risc = con.execute("SELECT COUNT(*) FROM comp_risc").fetchone()[0]
    n_cicl = con.execute("SELECT COUNT(*) FROM comp_cicluri").fetchone()[0]
    assert n_risc == n_cicl, (n_risc, n_cicl)
    # înainte de pierdere, ciclurile n-au fost blocate de stop (aceeași companie, același istoric)
    assert con.execute("SELECT COUNT(*) FROM comp_cicluri WHERE ts < ? AND motive LIKE '%stopul companiei%'", (T,)).fetchone()[0] == 0
    con.close()
    ok(f"CRO vede pierderea companiei: ziua {st['pierdere_zi_pct']:+.2f}% → stop zilnic (limita 3%, deși demo are 100%) → "
       f"veto la bara următoare, expunere 0; la bara de dinainte nu (fără viitor); comp_risc pe fiecare bară ({n_risc})")


def test_limitele_demo_nu_intra():
    assert cro.LIMITE["stop_zilnic_pct"] == 3.0 and cro.LIMITE["stop_total_pct"] == 10.0
    assert cro.limite_efective({"stop_zilnic_pct": 100.0, "stop_total_pct": 100.0}) == {"stop_zilnic_pct": 3.0, "stop_total_pct": 10.0}
    assert cro.limite_efective({"stop_zilnic_pct": 2.0, "stop_total_pct": 8.0}) == {"stop_zilnic_pct": 2.0, "stop_total_pct": 8.0}
    assert cro.limite_efective({"stop_zilnic_pct": "x", "stop_total_pct": -5}) == {"stop_zilnic_pct": 3.0, "stop_total_pct": 10.0}
    from pariuai.company.contracts import PortfolioIntent
    it = PortfolioIntent(decision_ts=1_790_000_000_000, weights={("BTC/USD:USD", 1): 0.1}, desks={("BTC/USD:USD", 1): "C01"},
                         mu_bps={("BTC/USD:USD", 1): 30.0}, gross=0.1)
    sp = {"BTC/USD:USD": 0.0002}
    assert cro.evalueaza(it, sp, it.decision_ts, -3.2, -3.2, {"stop_zilnic_pct": 100.0}).status == "veto"
    assert cro.evalueaza(it, sp, it.decision_ts, -2.5, -2.5, {"stop_zilnic_pct": 100.0}).status == "approved"
    assert cro.evalueaza(it, sp, it.decision_ts, -2.5, -2.5, {"stop_zilnic_pct": 2.0}).status == "veto"   # proprietarul, mai strict
    assert cro.evalueaza(it, sp, it.decision_ts, -0.5, -10.5, {"stop_total_pct": 100.0}).status == "veto"
    ok("limitele: demo relaxat (100%) → companie 3% / 10%; proprietarul mai strict (2% / 8%) → se aplică; "
       "pierdere −3,2% → veto, −2,5% → aprobat")


def test_stres_comun_btc():
    st = cro.stres_comun([("ETH/USD:USD", 1, 1000.0), ("XAU/USD:USD", -1, 500.0)], {"ETH/USD:USD": 1.2, "XAU/USD:USD": 0.5}, 10_000.0)
    assert abs(st["beta_net"] - 0.095) < 1e-12 and abs(st["jos_pct"] + 0.95) < 1e-9 and abs(st["sus_pct"] - 0.95) < 1e-9, st
    db, t0 = _db()
    con = sqlite3.connect(db)
    b = cro.betas(con, t0 + 59 * H, ["ETH/USD:USD", "NVDAX/USD:USD", "SOL/USD:USD"])
    assert abs(b["ETH/USD:USD"] - 2.0) < 0.15 and abs(b["NVDAX/USD:USD"]) < 0.4 and b["BTC/USD:USD"] == 1.0, b
    b0 = cro.betas(con, t0 + 20 * H, ["ETH/USD:USD", "NVDAX/USD:USD"])        # sub 48 de observații: β implicit
    assert b0["ETH/USD:USD"] == 1.0 and b0["NVDAX/USD:USD"] == 0.0, b0
    b_fut = cro.betas(con, t0 + 30 * H, ["ETH/USD:USD"])
    con.close()
    assert b_fut["ETH/USD:USD"] == 1.0, b_fut                                # doar ce era încheiat înainte de T
    ok(f"stresul comun: LONG 1.000 USD β 1,2 + SHORT 500 USD β 0,5 → β net 0,095, BTC −10% = −0,95% din equity; "
       f"β estimat ETH {b['ETH/USD:USD']:.2f} (adevărat 2,0), fără istoric β implicit")


def main():
    test_componente_egale_cu_motorul_de_scenarii()
    test_registrul_companiei_si_identitatile()
    test_capitalul_alocat_o_singura_data()
    test_cro_stop_din_equity_companiei()
    test_limitele_demo_nu_intra()
    test_stres_comun_btc()
    print(f"\nTOATE TESTELE [CONT] 12 AU TRECUT ({len(PASSED)})")


if __name__ == "__main__":
    main()
