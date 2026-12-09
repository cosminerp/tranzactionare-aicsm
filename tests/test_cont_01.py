import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[CONT] 01 — registrul contabil append-only și reconcilierea cu numerarul simulării (PLAN P0.1).

Pe codul vechi pică: `pariuai.contabilitate` nu există, iar comisioanele de intrare și fundingul scădeau numerarul fără
niciun rând scris (7.12: 10.000 + Σ P&L din trades = 9.900,06 USD, numerar 9.894,28 USD, abatere -5,78 USD).
Rulează: python tests/test_cont_01.py"""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from decimal import Decimal

TMP = tempfile.mkdtemp(prefix="pariuai_cont01_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pariuai import config  # noqa: E402
from pariuai.broker import PaperBroker  # noqa: E402
from pariuai.contabilitate import TOLERANTA_USD  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


# Datele reale ale simulării din 6–7.12.2026 (memorie.db): cele 5 tranzacții și fundingul aplicat de motor pe fiecare bară.
TRADES_712 = [
    (1, 'SPX/USD:USD', 'short', 5421.696143367266, 2.0, 1796589769261, 0.25612314, 0.2654222062391247, 1796620635191, 0.26627986, -55.79, 'stop-loss', 'simulare'),
    (2, 'COINX/USD:USD', 'short', 20.540658642507168, 2.0, 1796589769265, 90.592814, 93.05419653041355, 1796632356644, 93.12793, -53.03, 'stop-loss', 'simulare'),
    (3, 'NVDAX/USD:USD', 'short', 14.865767141995684, 2.0, 1796589769268, 140.75776, 144.16343220786436, 1796633201470, 136.921064, 56.02, 'timp expirat', 'simulare'),
    (4, 'CRCLX/USD:USD', 'short', 41.8360043958906, 2.0, 1796589769272, 44.496647, 45.70514281351666, 1796633201477, 45.223563, -31.36, 'timp expirat', 'simulare'),
    (5, 'BCH/USD:USD', 'short', 6.1101639395300795, 2.0, 1796590808458, 182.365274, 190.61285709768532, 1796634009005, 184.85544, -15.78, 'timp expirat', 'simulare'),
]
# (simbol, eticheta barei b în ms, rata funding cu eticheta b, închiderea lumânării b-1h)
FUNDING_712 = [
    ('SPX/USD:USD', 1796590800000, -9.306968093067045e-05, 0.2541),
    ('SPX/USD:USD', 1796594400000, -0.0001103056116410541, 0.2551),
    ('SPX/USD:USD', 1796598000000, -0.00011153026901071346, 0.2533),
    ('SPX/USD:USD', 1796601600000, -0.00012561616034042274, 0.2566),
    ('SPX/USD:USD', 1796605200000, -4.558653360714213e-05, 0.2562),
    ('SPX/USD:USD', 1796608800000, -4.5478940012536954e-05, 0.2563),
    ('SPX/USD:USD', 1796612400000, -2.9430934443587847e-05, 0.2607),
    ('SPX/USD:USD', 1796616000000, -4.7983278681442694e-05, 0.2595),
    ('SPX/USD:USD', 1796619600000, -6.790400230801465e-05, 0.2624),
    ('COINX/USD:USD', 1796590800000, 9.906398186126349e-06, 90.62),
    ('COINX/USD:USD', 1796594400000, -4.166147495783835e-06, 90.62),
    ('COINX/USD:USD', 1796598000000, -4.196997369039519e-06, 89.12),
    ('COINX/USD:USD', 1796601600000, -7.6269148287784264e-06, 90.02),
    ('COINX/USD:USD', 1796605200000, 8.99061456933975e-06, 90.27),
    ('COINX/USD:USD', 1796608800000, 8.935941435087642e-06, 90.15),
    ('COINX/USD:USD', 1796612400000, 1.9087960278491536e-05, 91.33),
    ('COINX/USD:USD', 1796616000000, 9.146461014458164e-06, 91.42),
    ('COINX/USD:USD', 1796619600000, 7.997002493323295e-06, 91.42),
    ('COINX/USD:USD', 1796623200000, 8.001727689211502e-06, 91.11),
    ('COINX/USD:USD', 1796626800000, 1.3092328614714827e-05, 91.11),
    ('COINX/USD:USD', 1796630400000, 1.5799353504303963e-05, 92.19),
    ('NVDAX/USD:USD', 1796590800000, 5.394230745537645e-05, 140.43),
    ('NVDAX/USD:USD', 1796594400000, 3.613219660911944e-05, 139.98),
    ('NVDAX/USD:USD', 1796598000000, 3.6215380776820324e-05, 139.58),
    ('NVDAX/USD:USD', 1796601600000, -6.106447383764829e-06, 140.04),
    ('NVDAX/USD:USD', 1796605200000, -4.951301146225873e-05, 137.93),
    ('NVDAX/USD:USD', 1796608800000, -3.817505397988241e-05, 137.98),
    ('NVDAX/USD:USD', 1796612400000, -3.8372241361069034e-05, 137.48),
    ('NVDAX/USD:USD', 1796616000000, -2.6089327040663753e-05, 137.06),
    ('NVDAX/USD:USD', 1796619600000, 1.50878980327489e-07, 136.38),
    ('NVDAX/USD:USD', 1796623200000, 1.5208738915503944e-07, 135.83),
    ('NVDAX/USD:USD', 1796626800000, -2.578629055269646e-06, 136.58),
    ('NVDAX/USD:USD', 1796630400000, -8.812139731223447e-06, 136.72),
    ('CRCLX/USD:USD', 1796590800000, -1.3084739578634043e-05, 44.49),
    ('CRCLX/USD:USD', 1796594400000, -1.597213550787459e-05, 44.41),
    ('CRCLX/USD:USD', 1796598000000, -1.608614227091166e-05, 43.87),
    ('CRCLX/USD:USD', 1796601600000, -4.6222119202626955e-05, 43.98),
    ('CRCLX/USD:USD', 1796605200000, -2.9629258921038076e-05, 44.25),
    ('CRCLX/USD:USD', 1796608800000, -4.403808487028023e-05, 44.21),
    ('CRCLX/USD:USD', 1796612400000, -4.353791094705909e-05, 44.57),
    ('CRCLX/USD:USD', 1796616000000, -3.924715689566426e-05, 44.64),
    ('CRCLX/USD:USD', 1796619600000, -4.9934808663903194e-05, 44.88),
    ('CRCLX/USD:USD', 1796623200000, -5.007376433751855e-05, 44.67),
    ('CRCLX/USD:USD', 1796626800000, -2.8617510835362597e-05, 44.99),
    ('CRCLX/USD:USD', 1796630400000, -2.3110864829902974e-05, 44.93),
    ('BCH/USD:USD', 1796594400000, 6.766218105544361e-06, 180.34),
    ('BCH/USD:USD', 1796598000000, 6.847930065517639e-06, 178.33),
    ('BCH/USD:USD', 1796601600000, 4.10720974195117e-05, 180.33),
    ('BCH/USD:USD', 1796605200000, 1.0909146740111817e-05, 179.65),
    ('BCH/USD:USD', 1796608800000, 1.0880934035057966e-05, 180.2),
    ('BCH/USD:USD', 1796612400000, -6.619105709321233e-07, 182.19),
    ('BCH/USD:USD', 1796616000000, -1.2161417024071392e-05, 182.47),
    ('BCH/USD:USD', 1796619600000, -4.186571610175049e-06, 182.53),
    ('BCH/USD:USD', 1796623200000, -4.13792939902631e-06, 184.76),
    ('BCH/USD:USD', 1796626800000, -2.177461922795651e-05, 186.13),
    ('BCH/USD:USD', 1796630400000, -2.3601631359053244e-05, 185.19),
    ('BCH/USD:USD', 1796634000000, -2.3585711367076537e-05, 184.8),
]

NUMERAR_712 = "9894.276843078109718522862544"   # simulare.json pe 8.12


def broker_nou(tag):
    st = Store(os.path.join(TMP, f"{tag}.db"))
    b = PaperBroker(st, 10000.0)
    b.file = b.file.with_name(f"sim_{tag}.json"); b.reset(10000.0)
    return st, b


def verifica(b, pas):
    r = b.reconciliaza(salveaza=False)
    assert r["ok"] and abs(r["abatere_usd"]) < 1e-6, (pas, r)
    return r


def test_fiecare_miscare_de_numerar():
    st, b = broker_nou("miscari")
    verifica(b, "pornire")
    b.open("ETH/USD:USD", 1, 2.0, 3000.0, 2900.0, 3, "test", 20.0, spread=0.0004); verifica(b, "deschidere")
    b.add("ETH/USD:USD", 1.0, 3050.0, 10.0, spread=0.0004); verifica(b, "adăugare")
    b.apply_funding("ETH/USD:USD", 0.0001, 3040.0); verifica(b, "funding poziție")
    b.set_hedge("BTC/USD:USD", -0.08, 90000.0, 0.0002); verifica(b, "acoperire deschisă")
    b.apply_funding("BTC/USD:USD", -0.00005, 90500.0); verifica(b, "funding acoperire")
    b.set_hedge("BTC/USD:USD", -0.03, 89000.0, 0.0002); verifica(b, "acoperire redusă (profit realizat)")
    b.close("ETH/USD:USD", 3100.0, "test", spread=0.0004); verifica(b, "închidere")
    b.set_hedge("BTC/USD:USD", 0.0, 89500.0, 0.0002); verifica(b, "acoperire închisă")
    tipuri = {t for (t,) in st.query("SELECT DISTINCT tip FROM jurnal_contabil")}
    for t in ("capital_initial", "comision_intrare", "comision_iesire", "pnl_realizat", "finantare",
              "acoperire_comision", "acoperire_pnl", "acoperire_finantare"):
        assert t in tipuri, (t, tipuri)
    pnl_trades = st.query("SELECT SUM(pnl) FROM trades")[0][0]
    assert abs((10000 + pnl_trades) - float(b.cash)) > 0.5  # P&L din trades nu vede comisionul de intrare și fundingul
    ok(f"fiecare mișcare de numerar are un rând: Σ registru = numerar {float(b.cash):,.4f} USD după 9 operații "
       f"(10.000 + Σ P&L trades ar da {10000 + pnl_trades:,.2f})")
    cash_inainte = float(b.cash)
    b.reset(10000.0); verifica(b, "resetare")
    assert abs(st.query("SELECT suma_usd FROM jurnal_contabil WHERE tip='resetare'")[0][0] - (10000 - cash_inainte)) < 1e-9
    ok("„Repornește simularea” lasă un rând `resetare`, registrul rămâne egal cu numerarul")


def test_append_only():
    st, b = broker_nou("append")
    b.open("SOL/USD:USD", -1, 5.0, 150.0, 155.0, 2, "test", 25.0)
    for sql in ("UPDATE jurnal_contabil SET suma_usd = 0", "DELETE FROM jurnal_contabil"):
        try:
            st.execute(sql)
        except sqlite3.DatabaseError:
            continue
        raise AssertionError(f"registrul a acceptat: {sql}")
    verifica(b, "după încercările de modificare")
    ok("registrul e append-only: UPDATE și DELETE sunt refuzate de baza de date")


def test_repornire_pastreaza_fundingul():
    st = Store(os.path.join(TMP, "repornire.db"))
    b = PaperBroker(st, 10000.0)  # fișierul implicit simulare.json din dosarul de date al testului
    b.reset(10000.0)
    b.open("XRP/USD:USD", 1, 1000.0, 2.0, 1.9, 2, "test", 100.0)
    b.apply_funding("XRP/USD:USD", 0.0003, 2.05)
    b2 = PaperBroker(st, 10000.0)  # repornirea aplicației: numerarul se citește din simulare.json
    r = b2.reconciliaza(salveaza=False)
    assert r["ok"], r
    assert float(b2.cash) == float(b.cash), (b2.cash, b.cash)
    ok("fundingul se scrie și în simulare.json: după o repornire numerarul și registrul rămân egale")


def _baza_712(tag, cu_funding=True):
    d = os.path.join(TMP, tag); os.makedirs(d, exist_ok=True)
    st = Store(os.path.join(d, "memorie.db"))
    st.executemany("INSERT INTO trades (id, symbol, side, size, leverage, entry_ts, entry, stop, exit_ts, exit, pnl, reason, mode) "
                   "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", TRADES_712)
    if cu_funding:
        st.executemany("INSERT INTO funding VALUES (?,?,?)", [(s, b, r) for s, b, r, _ in FUNDING_712])
        st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                       [(s, b - 3600_000, c, c, c, c, 1.0) for s, b, _, c in FUNDING_712])
    f = os.path.join(d, "simulare.json")
    with open(f, "w", encoding="utf-8") as fh:
        json.dump({"cash": NUMERAR_712, "positions": {}}, fh)
    return st, f


def test_cazul_din_7_12():
    st, f = _baza_712("caz712")
    vechi = 10000 + sum(t[10] for t in TRADES_712) - float(Decimal(NUMERAR_712))
    assert abs(vechi - 5.78) < 0.01, vechi
    import pariuai.broker as br
    dd = br.DATA_DIR
    try:
        br.DATA_DIR = type(dd)(os.path.dirname(f))
        b = PaperBroker(st, 10000.0)
    finally:
        br.DATA_DIR = dd
    rec = b.registru.reconstituire
    tip = b.registru.pe_tip("simulare")
    assert abs(tip["comision_intrare"] + 4.1589) < 0.0005, tip
    assert abs(tip["finantare"] + 1.6268) < 0.0005, tip
    assert rec["bare_finantare"] == len(FUNDING_712) and rec["bare_fara_date"] == 0, rec
    r = b.reconciliaza(salveaza=False)
    assert r["ok"] and abs(r["abatere_usd"]) <= TOLERANTA_USD and "diferenta_neexplicata" not in tip, (r, tip)
    ok(f"cazul 7.12: abaterea {-vechi:+.2f} USD se explică integral (comisioane de intrare {tip['comision_intrare']:+.4f}, "
       f"funding {tip['finantare']:+.4f} pe {rec['bare_finantare']} bare); reconciliere {r['abatere_usd']:+.4f} USD")


def test_fara_date_de_funding():
    st, f = _baza_712("fara_funding", cu_funding=False)
    import pariuai.broker as br
    dd = br.DATA_DIR
    try:
        br.DATA_DIR = type(dd)(os.path.dirname(f))
        b = PaperBroker(st, 10000.0)
    finally:
        br.DATA_DIR = dd
    tip = b.registru.pe_tip("simulare")
    assert abs(tip.get("diferenta_neexplicata", 0) + 1.6268) < 0.0005, tip
    assert abs(b.registru.reconstituire["diferenta_neexplicata_usd"] + 1.6268) < 0.0005
    warn = st.query("SELECT COUNT(*) FROM log WHERE level='warn' AND msg LIKE '%de investigat%'")[0][0]
    assert warn >= 1
    ok("fără datele de funding, diferența de -1,63 USD nu dispare: rând `diferenta_neexplicata` + avertisment în log")


def test_motorul_reconciliaza_la_fiecare_bara():
    from pariuai.engine import Engine
    from pariuai.exchange import SyntheticExchange
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15, "pornit": True,
                 "mod": "simulare", "acoperire_btc": True, "notificari": False, "tinere_max_bare": 24})
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1300, seed=11)
    ex.cursor = 1200
    orig = ex.tickers
    ex.tickers = lambda: {s: {**t, "funding": 0.0001} for s, t in orig().items()}  # funding nenul pe fiecare bară
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "motor.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name("sim_motor.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name("stare_motor.json"); eng.state = eng._load_state()
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles(); eng.train("(test)")
    eng.tick(); ex.advance(1); eng.tick(); eng.on_bar()
    btc = eng._btc()
    alt = next(m["symbol"] for m in eng.markets if m["clasa"] == "crypto" and m["symbol"] != btc)
    if alt not in eng.paper.positions:
        eng.paper.open(alt, 1, 20.0, eng.prices[alt], eng.prices[alt] * 0.9, 2, "test", 100.0)
    eng._hedge()
    n0 = eng.store.query("SELECT COUNT(*) FROM reconciliere")[0][0]
    for _ in range(4):
        ex.advance(1); eng.tick(); eng.on_bar()
    rec = eng.store.query("SELECT COUNT(*), SUM(ok), MAX(ABS(abatere)) FROM reconciliere")[0]
    assert rec[0] - n0 >= 4 and rec[0] == rec[1], rec
    tipuri = {t for (t,) in eng.store.query("SELECT DISTINCT tip FROM jurnal_contabil")}
    assert "finantare" in tipuri and "acoperire_finantare" in tipuri, tipuri
    snap = eng.snapshot()["contabilitate"]
    assert snap["reconciliere"]["ok"] is True and snap["inregistrari"] > 0, snap
    eng.close_all("test")
    r = eng.paper.reconciliaza(salveaza=False)
    assert r["ok"], r
    ok(f"motorul reconciliază pe fiecare bară nouă ({rec[0]} reconcilieri, toate în regulă, abatere max "
       f"{rec[2]:.2e} USD); situația apare în panou (snapshot['contabilitate'])")


if __name__ == "__main__":
    try:
        test_fiecare_miscare_de_numerar()
        test_append_only()
        test_repornire_pastreaza_fundingul()
        test_cazul_din_7_12()
        test_fara_date_de_funding()
        test_motorul_reconciliaza_la_fiecare_bara()
        print(f"\nTOATE TESTELE [CONT] 01 AU TRECUT ({len(PASSED)})")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
