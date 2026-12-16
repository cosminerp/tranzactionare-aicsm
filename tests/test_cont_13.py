import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[CONT] A5 — poarta pentru bani reali numără numai tranzacțiile PRIMARE închise (protocolul, „Verdictul de promovare”:
„≥ 620 de tranzacții primare închise … nu număra hedge, fill parțial, rollover sau poziție de studiu”).

Înainte, `Engine._gate_real` număra toate închiderile din simulare: pe 10.12, 39 = 5 primare + 34 de învățare.
Testele:
1. 700 de închideri de învățare + 0 primare, 100 de zile cu avantaj: vechiul cod deschidea rândul „620” (700 ≥ 620);
   acum rândul e închis (0 primare) și poarta rămâne închisă;
2. 620 de primare + 300 de învățare + acoperiri + studiu + primare deschise: rândul trece exact la 620; laturile
   LONG / SHORT și P&L-ul lor sunt publicate separat;
3. cazul real din 10.12 (39 de închideri: 5 SHORT primare −99,94 USD, 34 de învățare): 5, nu 39;
4. modul real nu se amestecă în simulare; `why` gol / None / cu spații = primară;
5. poarta e serializabilă (JSON) și conține „cohorta”.
Pică pe codul vechi: `pariuai.contabilitate_poarta` nu există, iar poarta număra 700 / 39."""
import json
import os
import sys
import tempfile
import types

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
TMP = tempfile.mkdtemp(prefix="pariuai_cont13_")
os.environ["PARIUAI_DATA"] = TMP

from pariuai.store import Store  # noqa: E402
from pariuai.engine import Engine, ETICHETA_INVATARE  # noqa: E402

PASSED = []
T0 = pd.Timestamp("2026-09-01", tz="UTC")
INV = "[învățare] LONG (crește): E_net -11.6 pb | risc 25% din normal"


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def baza(nume, zile=100, mu=0.004):
    """Cont cu avantaj clar pe `zile` zile, BTC cu creșteri și scăderi (ca în test_lab_10), fără tranzacții."""
    st = Store(os.path.join(TMP, nume))
    r = np.random.default_rng(11).normal(mu, 0.004, zile)
    e = 10000.0 * np.cumprod(1 + r)
    eq = [(int((T0 + pd.Timedelta(days=d, hours=23)).timestamp()), "simulare", float(v)) for d, v in enumerate(e)]
    eq.append((int((T0 + pd.Timedelta(days=zile, hours=1)).timestamp()), "simulare", float(e[-1])))
    st.executemany("INSERT INTO equity VALUES (?,?,?)", eq)
    px, c = 50000.0, []
    for d in range(-1, zile + 1):
        if d >= 0:
            px *= (1 + (0.06, -0.06)[(d // 7) % 2]) ** (1 / 7)
        c.append(("BTC/USD:USD", int((T0 + pd.Timedelta(days=d, hours=23)).timestamp() * 1000), px, px, px, px, 1.0))
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", c)
    return st


def tranz(st, n, side="long", pnl=1.0, why="", mode="simulare", inchisa=True, sym="X"):
    rows = [(f"{sym}{i}/USD:USD", side, 1, 1, 1796589769261 + i, 1.0,
             (1796599769261 + i) if inchisa else None, 1.0 if inchisa else None, pnl if inchisa else None,
             "timp expirat" if inchisa else None, mode, why) for i in range(n)]
    st.executemany("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, exit_ts, exit, pnl, reason, mode, why) "
                   "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)


def poarta(st):
    return Engine._gate_real(types.SimpleNamespace(store=st, s={"capital_simulare": 10000.0}))


def rand620(g):
    r = [c for c in g["verificari"] if "620" in c["cerinta"]]
    assert len(r) == 1, g["verificari"]
    return r[0]


def test_invatarea_nu_deschide_poarta():
    st = baza("inv.db")
    tranz(st, 700, why=INV)
    g = poarta(st)
    r = rand620(g)
    assert "protocol" in r["cerinta"] and "primare" in r["cerinta"], r
    assert not r["ok"] and r["valoare"].startswith("0 primare") and "700 de învățare" in r["valoare"], r
    assert not g["trecut"], g["verificari"]
    # U7 rămâne diagnostic al întregului cont. Atribuirea și numărul sunt independente.
    rate = [c["cerinta"] for c in g["verificari"] if not c["ok"]]
    sursa = next(x for x in g["verificari"] if x.get("cod") == "SURSA_EQUITY")
    assert rate == [r["cerinta"], sursa["cerinta"]], rate
    assert g["cohorta"]["primare"] == 0 and g["cohorta"]["invatare"] == 700 and g["cohorta"]["lipsesc"] == 620
    ok("700 de închideri de învățare, 100 de zile cu avantaj: rândul „620” rămâne închis (0 primare), poarta închisă; "
       "vechiul cod număra 700 și deschidea poarta")


def test_620_primare_trec_laturile_separat():
    st = baza("prim.db")
    tranz(st, 400, "long", 2.0, sym="L")
    tranz(st, 219, "short", -1.0, "SHORT (scade): trend -0.18 | 5 voci de acord", sym="S")
    tranz(st, 300, "short", -3.0, INV, sym="I")
    tranz(st, 7, "long", inchisa=False, sym="D")                    # primare încă deschise
    # aceleași tabele ca `broker.PaperBroker` (acoperire) și `laborator` (studiu_pozitii)
    st.execute("CREATE TABLE IF NOT EXISTS acoperire (ts INTEGER, symbol TEXT, delta REAL, price REAL, pnl REAL, fee REAL, mode TEXT)")
    st.execute("CREATE TABLE IF NOT EXISTS studiu_pozitii (symbol TEXT, side INTEGER, t0 INTEGER, t1 INTEGER, ret REAL, motiv TEXT)")
    st.executemany("INSERT INTO acoperire VALUES (?,?,?,?,?,?,?)",
                   [(1796589769261 + i, "BTC/USD:USD", 0.01, 50000.0, -1.0, 0.3, "simulare") for i in range(50)])
    st.executemany("INSERT INTO studiu_pozitii (symbol, side, t0, t1, ret) VALUES (?,?,?,?,?)",
                   [(f"Z{i}/USD:USD", "long", 1, 2, 0.001) for i in range(80)])
    g = poarta(st)
    assert not rand620(g)["ok"] and g["cohorta"]["primare"] == 619 and g["cohorta"]["lipsesc"] == 1, g["cohorta"]
    tranz(st, 1, "short", -1.0, "   ", sym="T")                    # why cu spații = primară
    g = poarta(st)
    c, r = g["cohorta"], rand620(g)
    assert r["ok"] and not g["trecut"], g["verificari"]
    assert [x.get("cod") for x in g["verificari"] if not x["ok"]] == ["SURSA_EQUITY"]
    assert (c["primare"], c["primare_long"], c["primare_short"]) == (620, 400, 220), c
    assert (c["pnl_primare_long"], c["pnl_primare_short"]) == (800.0, -220.0), c
    assert (c["invatare"], c["invatare_short"], c["pnl_invatare"]) == (300, 300, -900.0), c
    assert (c["primare_deschise"], c["acoperire_ajustari"], c["studiu_pozitii"], c["inchise_total"]) == (7, 50, 80, 920), c
    assert "LONG 400: +800.00 USD" in r["valoare"] and "SHORT 220: -220.00 USD" in r["valoare"], r
    assert "300 de învățare" in r["valoare"] and "50 ajustări de acoperire" in r["valoare"] and "80 poziții de studiu" in r["valoare"]
    ok("619 primare: închis (lipsește 1); 620: rândul trece; LONG 400 (+800,00) / SHORT 220 (−220,00) publicate separat; "
       "300 de învățare, 50 de acoperiri, 80 de poziții de studiu și 7 primare deschise nu se numără")


def test_cazul_real_10_12():
    """Închiderile din simulare la 10.12 09:54 UTC (copia reală): 5 SHORT primare din 7.12 și 34 de învățare."""
    st = baza("real.db", zile=3, mu=-0.01)
    prim = [-55.79, -53.03, 56.02, -31.36, -15.78]
    for i, p in enumerate(prim):
        tranz(st, 1, "short", p, "SHORT (scade): trend -0.18, stiri -1.00 | 6 voci de acord | mișcare așteptată 1.11%",
              sym=f"P{i}_")
    inv_long = [43.31 / 17] * 17
    inv_short = [-160.57 / 17] * 17
    for i, p in enumerate(inv_long):
        tranz(st, 1, "long", p, ETICHETA_INVATARE + " LONG (crește): E_net -11.6 pb", sym=f"IL{i}_")
    for i, p in enumerate(inv_short):
        tranz(st, 1, "short", p, ETICHETA_INVATARE + " SHORT (scade): E_net -15.1 pb", sym=f"IS{i}_")
    tranz(st, 5, "short", why=INV, inchisa=False, sym="ID")
    vechi = len(st.df("SELECT exit_ts, pnl FROM trades WHERE exit_ts IS NOT NULL AND mode='simulare'"))
    g = poarta(st)
    c, r = g["cohorta"], rand620(g)
    assert vechi == 39 and c["inchise_total"] == 39
    assert (c["primare"], c["primare_long"], c["primare_short"], c["pnl_primare_short"]) == (5, 0, 5, -99.94), c
    assert (c["invatare"], c["invatare_long"], c["invatare_short"], c["invatare_deschise"]) == (34, 17, 17, 5), c
    assert abs(c["pnl_invatare"] - (-117.26)) < 0.01 and c["lipsesc"] == 615 and not r["ok"], c
    assert r["valoare"].startswith("5 primare (LONG 0: +0.00 USD / SHORT 5: -99.94 USD)"), r
    ok(f"cazul real din 10.12: poarta numără 5 primare (SHORT, −99,94 USD), nu {vechi}; 34 de învățare "
       f"(17 LONG / 17 SHORT, −117,26 USD) în afara cohortei; lipsesc 615")


def test_modul_real_separat_si_json():
    st = baza("mod.db", zile=5)
    tranz(st, 10, "long", 1.0, sym="R", mode="real")
    tranz(st, 3, "long", 1.0, None, sym="N")
    g = poarta(st)
    assert g["cohorta"]["primare"] == 3 and g["cohorta"]["mod"] == "simulare", g["cohorta"]
    from pariuai import contabilitate_poarta as CP
    assert CP.cohorta(st, "real")["primare"] == 10
    assert CP.este_invatare("  " + ETICHETA_INVATARE + " x") and not CP.este_invatare(None) and not CP.este_invatare("")
    assert CP.ETICHETA_INVATARE == ETICHETA_INVATARE
    json.dumps(g, ensure_ascii=False, allow_nan=False)
    ok("modul real nu intră în cohorta simulării (3 primare, nu 13); `why` None = primară; eticheta = cea a motorului; "
       "poarta rămâne serializabilă, cu „cohorta”")


def test_exercitiu_deschis():
    st = baza("deschis.db")
    tranz(st, 620, why="strategie primară")
    g = poarta(st)
    assert g["trecut"] and rand620(g)["ok"]
    tranz(st, 1, why=INV, inchisa=False, sym="ID")
    g = poarta(st)
    assert not g["trecut"] and rand620(g)["ok"]
    assert [x.get("cod") for x in g["verificari"] if not x["ok"]] == ["SURSA_EQUITY"]
    ok("620 primare, apoi 1 exercițiu deschis: numărul rămâne, atribuirea este blocată")


if __name__ == "__main__":
    print("[CONT] 13 — poarta pentru bani reali numără numai tranzacțiile primare")
    try:
        test_exercitiu_deschis()
        test_invatarea_nu_deschide_poarta()
        test_620_primare_trec_laturile_separat()
        test_cazul_real_10_12()
        test_modul_real_separat_si_json()
        print(f"\nTOATE TESTELE [CONT] 13 AU TRECUT ({len(PASSED)})")
    except AssertionError as e:
        import traceback
        traceback.print_exc()
        print("TEST EȘUAT:", e)
        sys.exit(1)
    except Exception as e:
        import traceback
        traceback.print_exc()
        print("EROARE:", e)
        sys.exit(1)
