import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[CONT] 02 — situația P&L pe zi și pe săptămână din registrul contabil (PLAN P0.2) și execuțiile cu mijlocul cotației.

Pe codul vechi pică: `pariuai.contabilitate_pnl` nu există, brokerul nu salvează mijlocul cotației la execuție (spreadul
și alunecarea nu se pot separa de câștigul brut), iar panoul arăta doar Σ trades.pnl (-99,94 USD), fără comisioanele de
intrare și fundingul (net real -105,72 USD). Include cazurile de regresie din protocol (D): piață plată = cost complet,
simetrie LONG/SHORT. Rulează: python tests/test_cont_02.py"""
import math
import os
import random
import shutil
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timezone

TMP = tempfile.mkdtemp(prefix="pariuai_cont02_")
os.environ["PARIUAI_DATA"] = TMP
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from pariuai.broker import FEE_RATE, SLIPPAGE, PaperBroker  # noqa: E402
from pariuai.contabilitate import Registru  # noqa: E402
from pariuai.contabilitate_pnl import SituatiePnL, descompune_tranzactie, situatie, text_scurt  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
FEE, SLIP = float(FEE_RATE), float(SLIPPAGE)


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def broker_nou(nume, mijloc=None):
    d = tempfile.mkdtemp(dir=TMP)
    st = Store(os.path.join(d, "memorie.db"))
    b = PaperBroker(st, 10000.0)
    b.file = type(b.file)(os.path.join(d, "simulare.json"))
    if mijloc is not None:
        b.mijloc_fn = mijloc
    return st, b


def azi(st, mod="simulare"):
    s = SituatiePnL(st, mod, 10000.0).situatie(2, 1)
    return s, s["zile"][-1]


def test_descompunere_pura():
    # LONG: mijloc 100 → 110; cumpără la 101, vinde la 109 (cost 1 pe unitate la fiecare capăt)
    L = descompune_tranzactie(1, 10, 101, 109, 10, 10, -1.05, -0.2, beta=0.5, r_btc=0.04)
    assert abs(L["brut_fill"] - 80) < 1e-9 and abs(L["brut_mijloc"] - 100) < 1e-9, L
    assert abs(L["spread_alunecare"] + 20) < 1e-9 and abs(L["factor"] - 20) < 1e-9 and abs(L["selectie"] - 80) < 1e-9, L
    assert abs(L["net"] - (80 - 1.05 - 0.2)) < 1e-9, L
    # SHORT, aceeași mișcare: vinde la 99, cumpără la 111 → brut și factor cu semn opus, același cost
    S = descompune_tranzactie(-1, 10, 99, 111, 10, 10, -1.05, 0.2, beta=0.5, r_btc=0.04)
    assert abs(S["brut_mijloc"] + 100) < 1e-9 and abs(S["factor"] + 20) < 1e-9 and abs(S["selectie"] + 80) < 1e-9, S
    assert abs(S["spread_alunecare"] - L["spread_alunecare"]) < 1e-9, S
    ok("descompunerea: brut la fill = brut la mijloc + spread; brut la mijloc = factor + selecție; SHORT = −LONG")


def test_piata_plata_cost_complet_si_simetrie():
    nets = {}
    for side in (1, -1):
        st, b = broker_nou(f"plata{side}", mijloc=lambda s: 100.0)
        b.open("ETH/USD:USD", side, 10, 100.0, 90 if side > 0 else 110, 2, "test", 50, spread=0.001)
        b.close("ETH/USD:USD", 100.0, "test", spread=0.001)
        cash = float(b.cash)
        s, z = azi(st)
        L = z["linii"]
        costuri = [r[0] for r in st.query("SELECT cost_usd FROM executii")]
        assert len(costuri) == 2 and all(c > 0 for c in costuri), costuri
        asteptat_exec = 2 * 10 * 100.0 * (SLIP + 0.0005)
        assert abs(sum(costuri) - asteptat_exec) < 1e-9, (sum(costuri), asteptat_exec)
        assert abs(L["brut_mijloc"]) < 0.005, L                     # piață plată: nimic câștigat la mijloc
        assert abs(L["spread_alunecare"] + asteptat_exec) < 0.005, L
        assert abs(L["net_realizat"] - (cash - 10000.0)) < 0.005, (L, cash)
        assert abs(L["net_realizat"] - (L["spread_alunecare"] + L["comisioane"])) < 0.005, L   # tot netul = cost
        assert z["control"]["ok"] and s["control_ok"], z["control"]
        assert z["pe_sens"]["LONG" if side > 0 else "SHORT"]["inchise"] == 1, z["pe_sens"]
        nets[side] = cash - 10000.0
    assert nets[1] < 0 and abs(nets[1] - nets[-1]) < 1e-9, nets       # simetrie LONG/SHORT pe piață plată
    ok(f"piață plată = cost complet ({nets[1]:+.4f} USD), simetrie LONG/SHORT; execuțiile au mijlocul cotației")


def test_saltul_ultimei_tranzactii_merge_la_cost():
    # ultima tranzacție a fost la ask (100,5), mijlocul e 100,2 și nu se mișcă: brutul la mijloc e 0, nu o pierdere
    st, b = broker_nou("salt", mijloc=lambda s: 100.2)
    b.open("SOL/USD:USD", 1, 10, 100.5, 95, 2, "test", 50, spread=0.002)
    b.close("SOL/USD:USD", 99.9, "test", spread=0.002)
    rows = st.query("SELECT faza, sursa_mijloc, cost_usd, cost_model_usd FROM executii ORDER BY rowid")
    assert [r[0] for r in rows] == ["intrare", "iesire"] and all(r[1] == "cotatie" for r in rows), rows
    assert rows[0][2] > rows[0][3], rows   # la intrare: față de mijloc costă mai mult decât față de ultima tranzacție
    s, z = azi(st)
    assert abs(z["linii"]["brut_mijloc"]) < 0.005, z["linii"]
    assert z["linii"]["spread_alunecare"] < -0.5 and z["control"]["ok"], z
    ok("saltul ultimei tranzacții față de mijloc intră la cost (spread), nu în câștigul brut")


def test_executii_append_only_si_mijloc_absurd():
    st, b = broker_nou("ao", mijloc=lambda s: 1e9)     # mijloc absurd (> 5% de referință) → se folosește referința
    b.open("ADA/USD:USD", -1, 100, 0.5, 0.55, 2, "test", 5, spread=0.001)
    r = st.query("SELECT sursa_mijloc, mijloc, pret_ref FROM executii")[0]
    assert r[0] == "ref" and r[1] == r[2], r
    for sql in ("UPDATE executii SET cost_usd=0", "DELETE FROM executii"):
        try:
            st.execute(sql)
            raise AssertionError("executii trebuie să fie append-only: " + sql)
        except sqlite3.DatabaseError:
            pass
    ok("execuțiile sunt append-only; un mijloc absurd nu strică situația (se folosește referința)")


def test_funding_acoperire_identitate():
    # [CONT] M10/V4: mijlocul urmează cotația (ca în motor, din același ticker); execuția pornește de la el
    cot = {"BTC/USD:USD": 50000.0, "XRP/USD:USD": 2.0}
    st, b = broker_nou("fa", mijloc=lambda s: cot.get(s))
    b.open("XRP/USD:USD", 1, 1000, 2.0, 1.8, 2, "test", 50, spread=0.001)
    b.set_hedge("BTC/USD:USD", -0.04, 50000.0, 0.0002)
    b.apply_funding("XRP/USD:USD", 0.0001, 2.0)
    b.apply_funding("BTC/USD:USD", 0.0001, 50000.0)
    cot["BTC/USD:USD"] = 49000.0
    b.set_hedge("BTC/USD:USD", 0.0, 49000.0, 0.0002)
    cot["XRP/USD:USD"] = 2.1
    b.close("XRP/USD:USD", 2.1, "test", spread=0.001)
    s, z = azi(st)
    L = z["linii"]
    assert abs(L["net_realizat"] - (float(b.cash) - 10000.0)) < 0.005, (L, b.cash)
    suma = L["brut_mijloc"] + L["spread_alunecare"] + L["comisioane"] + L["finantare"] + L["acoperire"] + L["ajustari"]
    assert abs(suma - L["net_realizat"]) < 0.011 and z["control"]["ok"], (suma, L)
    assert L["finantare"] < 0 and L["acoperire"] > 0, L          # long plătește fundingul; shortul BTC câștigă la scădere
    assert st.query("SELECT COUNT(*) FROM executii WHERE faza='acoperire'")[0][0] == 2
    assert abs(L["brut_mijloc"] - 1000 * (2.1 - 2.0)) < 0.005, L   # mijlocul 2,0 → 2,1: brut la mijloc 100 USD
    ok("funding + acoperire + execuții: liniile situației însumează exact netul realizat = numerarul")


def _db_istoric():
    """O bază cu tranzacții închise în două zile, fără execuții (ca înainte de 8.12), cu lumânări și spread orar."""
    d = tempfile.mkdtemp(dir=TMP)
    st = Store(os.path.join(d, "memorie.db"))
    reg = Registru(st)
    st.execute("CREATE TABLE IF NOT EXISTS spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, "
               "PRIMARY KEY (symbol, ts))")
    zi0 = int(datetime(2026, 12, 7, tzinfo=timezone.utc).timestamp() * 1000)   # luni
    rnd = random.Random(7)
    # 400 de ore de lumânări înainte de zi0 + 48 după: ALT = 2 × BTC (beta 2)
    btc, alt = 50000.0, 10.0
    rows = []
    for k in range(-400, 48):
        rb = rnd.gauss(0, 0.004)
        btc *= math.exp(rb); alt *= math.exp(2 * rb)
        rows += [("BTC/USD:USD", zi0 + k * H, btc, btc, btc, btc, 1.0), ("ALT/USD:USD", zi0 + k * H, alt, alt, alt, alt, 1.0)]
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    st.executemany("INSERT INTO spread_istoric VALUES (?,?,?,?,?)",
                   [("ALT/USD:USD", zi0 + k * H, 0, 0, 0.002) for k in range(-5, 48)])
    reg.inregistreaza("simulare", "capital_initial", 10000.0, ts=zi0 - 10 * H)
    tr = [  # (id, side, size, entry_ts, entry, exit_ts, exit)  — 1 tranzacție în ziua 1, 2 în ziua 2
        (1, "long", 100, zi0 + 2 * H, 10.0, zi0 + 5 * H, 10.5),
        (2, "short", 100, zi0 + 3 * H, 10.0, zi0 + 26 * H, 9.8),
        (3, "long", 50, zi0 + 25 * H, 10.0, zi0 + 30 * H, 9.9),
    ]
    for tid, side, q, ets, e, xts, x in tr:
        st.execute("INSERT INTO trades (id, symbol, side, size, leverage, entry_ts, entry, exit_ts, exit, pnl, mode) "
                   "VALUES (?,?,?,?,?,?,?,?,?,?,?)", (tid, "ALT/USD:USD", side, q, 2, ets, e, xts, x, 0, "simulare"))
        sd = 1 if side == "long" else -1
        reg.inregistreaza("simulare", "comision_intrare", -e * q * FEE, "ALT/USD:USD", tid, ts=ets)
        reg.inregistreaza("simulare", "pnl_realizat", sd * q * (x - e), "ALT/USD:USD", tid, ts=xts)
        reg.inregistreaza("simulare", "comision_iesire", -x * q * FEE, "ALT/USD:USD", tid, ts=xts)
        reg.inregistreaza("simulare", "finantare", -0.01 * sd, "ALT/USD:USD", tid, ts=xts)
    sold = reg.sold("simulare")[0]
    st.executemany("INSERT INTO equity VALUES (?,?,?)",
                   [((zi0 - 1000) // 1000, "simulare", 10000.0), ((zi0 + 23 * H) // 1000, "simulare", 10003.0),
                    ((zi0 + 40 * H) // 1000, "simulare", sold)])
    return st, zi0


def test_zile_saptamana_variatie_pe_cauze():
    st, zi0 = _db_istoric()
    sp = SituatiePnL(st, "simulare", 10000.0)
    sit = sp.situatie(2, 1, acum_ms=zi0 + 47 * H)
    z1, z2 = sit["zile"]
    assert (z1["inchise"], z2["inchise"]) == (1, 2), (z1["inchise"], z2["inchise"])
    for z in (z1, z2):
        assert z["control"]["ok"], z["control"]
        L = z["linii"]
        assert abs(L["factor"] + L["selectie"] - L["brut_mijloc"]) < 0.011, L
        assert abs(L["net_realizat"] + L["nerealizat"] - L["variatie_capital"]) < 0.011, L
    # săptămâna (luni 7.12) = suma celor două zile
    w = sit["saptamani"][-1]["linii"]
    for k in ("brut_mijloc", "factor", "spread_alunecare", "comisioane", "finantare", "net_realizat", "variatie_capital"):
        assert abs(w[k] - z1["linii"][k] - z2["linii"][k]) < 0.011, (k, w[k], z1["linii"][k], z2["linii"][k])
    v = z2["variatie"]
    assert abs(v["rest"]) < 1e-6 and abs(v["explicat"] - v["total"]) < 0.011, v
    ti = v["tranzactii_inchise"]
    assert (ti["inainte"], ti["acum"]) == (1, 2), ti
    m0 = z1["net_pe_tranzactie"]
    assert abs(ti["efect_numar"] - (2 - 1) * m0) < 0.011, (ti, m0)
    assert v["cauza_principala"] in v["cauze"], v
    # mijlocul estimat din spreadul orar (0,2%): cost = q × ref × (alunecare + spread/2) la fiecare capăt
    t1 = sit["tranzactii"][-1] if sit["tranzactii"][-1]["id"] == 1 else [t for t in sit["tranzactii"] if t["id"] == 1][0]
    ref_in = 10.0 / (1 + (SLIP + 0.001))
    assert t1["estimat"] and abs(t1["cost_intrare"] - 100 * (10.0 - ref_in)) < 1e-3, t1
    assert sit["estimate"] == 3 and sit["control_ok"], sit["estimate"]
    assert "net realizat" in text_scurt(sit)
    ok(f"zi și săptămână: control ok, săptămâna = Σ zile, variația explicată pe cauze (Δ {v['total']:+.2f} USD, "
       f"rest {v['rest']}), efectul numărului de tranzacții; mijloc estimat la {sit['estimate']} tranzacții vechi")


def test_beta_fara_viitor():
    st, zi0 = _db_istoric()
    sp = SituatiePnL(st, "simulare", 10000.0)
    b1 = sp.beta("ALT/USD:USD", zi0 + 2 * H, "BTC/USD:USD")
    assert abs(b1 - 2.0) < 1e-6, b1
    # bara care conține intrarea și orele de după se schimbă complet: beta trebuie să rămână aceeași
    st.execute("UPDATE candles SET c = c * (1 + 0.05 * ((ts / 3600000) % 3)) WHERE symbol='ALT/USD:USD' AND ts >= ?",
               (zi0 + 2 * H,))
    b2 = SituatiePnL(st, "simulare", 10000.0).beta("ALT/USD:USD", zi0 + 2 * H, "BTC/USD:USD")
    assert abs(b2 - b1) < 1e-12, (b1, b2)
    ok(f"β față de BTC numai din cele 336 h dinaintea intrării (β = {b1:.3f}, neschimbată de datele de după)")


def test_panou_si_cache():
    st, b = broker_nou("cache", mijloc=lambda s: 100.0)
    v1 = situatie(st, "simulare", 10000.0)
    b.open("ETH/USD:USD", 1, 1, 100.0, 90, 2, "test", 5, spread=0.001)
    v2 = situatie(st, "simulare", 10000.0)
    assert v1 is v2   # cache 60 s: panoul nu recalculează la fiecare cerere
    web = open(os.path.join(ROOT, "pariuai", "web.py"), encoding="utf-8").read()
    html = open(os.path.join(ROOT, "pariuai", "static", "index.html"), encoding="utf-8").read()
    eng = open(os.path.join(ROOT, "pariuai", "engine.py"), encoding="utf-8").read()
    assert '"/api/pnl"' in web and "loadPnl" in html and 'id="tPnl"' in html, "cardul / endpointul lipsesc"
    assert "mijloc_fn" in eng, "motorul nu dă mijlocul cotației brokerului"
    ok("panoul: /api/pnl (cache 60 s), cardul „Situația P&L”; motorul dă mijlocul cotației la execuție")


if __name__ == "__main__":
    print("[CONT] 02 — situația P&L")
    try:
        for f in (test_descompunere_pura, test_piata_plata_cost_complet_si_simetrie, test_saltul_ultimei_tranzactii_merge_la_cost,
                  test_executii_append_only_si_mijloc_absurd, test_funding_acoperire_identitate,
                  test_zile_saptamana_variatie_pe_cauze, test_beta_fara_viitor, test_panou_si_cache):
            f()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"OK: {len(PASSED)} teste")
