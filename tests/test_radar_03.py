import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 03 — U4 (PLAN, P-URGENT): tranzacțiile din ultimele 24 h în panou (inclusiv „învățare”), cu motivul fiecăreia și,
după închidere, ce a mers și ce nu, voce cu voce; plus procentul de direcție corectă pe 24 h al fiecărei voci, live
(predicțiile verificate pe prețul mark, prima copie a barei, comparat cu ziua dinainte și cu „toate LONG”).
Rulează: python tests/test_radar_03.py"""
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar03_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_500_800_000          # o oră fixă (UTC)
NOW = T0 + 40 * H
JURNAL = ("CREATE TABLE IF NOT EXISTS jurnal_ai (ts INTEGER, symbol TEXT, semnal REAL, consens REAL, vol24 REAL, "
          "atr_pct REAL, spread REAL, clasa_cod REAL, regim REAL, ora REAL, trend REAL, revenire REAL, relatii REAL, "
          "stiri REAL, maestri REAL, ml REAL, kronos REAL, istoric REAL, price REAL, horizon INTEGER, realized REAL, "
          "evaluated INTEGER DEFAULT 0, PRIMARY KEY (ts, symbol))")


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def make_store():
    st = Store(os.path.join(TMP, "r03.db"))
    st.execute(JURNAL)
    # lumânări orare: X urcă de la 100 la 120, BTC urcă de la 50.000 la 51.000, Y coboară
    c = []
    for k in range(41):
        ts = T0 + k * H
        c.append(("X/USD:USD", ts, 0, 0, 0, 100.0 + 0.5 * k, 1))
        c.append(("BTC/USD:USD", ts, 0, 0, 0, 50_000.0 + 25.0 * k, 1))
        c.append(("Y/USD:USD", ts, 0, 0, 0, 10.0 - 0.05 * k, 1))
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", c)
    tr = [
        # 1: învățare LONG pe X, închisă cu profit (piața a urcat); vocile din jurnal_ai
        ("X/USD:USD", "long", 10.0, 3.0, T0 + 30 * H + 120_000, 115.0, 110.0, None, T0 + 36 * H + 60_000, 118.0, 30.0,
         "timp expirat", "simulare", "[învățare] LONG (crește): E_net +11.0 pb, cel mai bun LONG din 69 piețe lichide | "
         "semnal AI -0.08 (pragul 0.35)"),
        # 2: peste prag SHORT pe Y, încă deschisă; fără jurnal_ai: vocile se citesc din motiv
        ("Y/USD:USD", "short", 50.0, 2.0, T0 + 35 * H + 300_000, 8.30, 8.70, None, None, None, None, None, "simulare",
         "SHORT (scade): trend -0.18, revenire -0.39, relatii +0.17, stiri -1.00, ml -0.02 | 5 voci de acord"),
        # 3: veche (cu 3 zile înainte), apare doar ca umplutură, marcată „mai veche”
        ("X/USD:USD", "short", 1.0, 2.0, T0 - 50 * H, 90.0, 95.0, None, T0 - 44 * H, 92.0, -2.0, "stop-loss", "simulare",
         "SHORT (scade): trend -0.30 | 1 voci de acord"),
        # 4: alt mod: nu apare
        ("X/USD:USD", "long", 1.0, 2.0, T0 + 33 * H, 116.0, 110.0, None, None, None, None, None, "real", "LONG"),
    ]
    st.executemany("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, target, exit_ts, exit, pnl, "
                   "reason, mode, why) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", tr)
    # jurnal_ai pentru tranzacția 1: bara decisă (cu 1 h înainte de intrare) și una mai veche care NU trebuie folosită
    jr = "INSERT INTO jurnal_ai (ts, symbol, semnal, trend, revenire, relatii, stiri, maestri, ml, kronos, istoric) " \
         "VALUES (?,?,?,?,?,?,?,?,?,?,?)"
    st.execute(jr, (T0 + 29 * H, "X/USD:USD", -0.08, 0.30, -0.20, 0.01, 0.0, -0.06, 0.12, 0.0, 0.40))
    st.execute(jr, (T0 + 20 * H, "X/USD:USD", 0.9, -0.9, -0.9, -0.9, 0.0, -0.9, -0.9, 0.0, -0.9))
    st.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)",
               ("n1", T0 + 31 * H, "X jumps after upgrade", "t", "", "X/USD:USD,BTC/USD:USD", 0.5, "altele", 0.7,
                T0 + 31 * H, T0 + 31 * H))
    st.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)",   # XX ≠ X: nu se leagă de X
               ("n2", T0 + 31 * H, "XX token listed", "t", "", "XX/USD:USD", 0.5, "altele", 0.9, T0 + 31 * H, T0 + 31 * H))
    return st


def test_tranzactii(st):
    from pariuai import radar_tranzactii as rt
    T = rt.tranzactii_azi(st, "simulare", now_ms=NOW, preturi={"Y/USD:USD": 8.0})
    R = {r["id"]: r for r in T["randuri"]}
    assert set(R) == {1, 2, 3}, list(R)                         # modul „real” nu apare
    a, b, v = R[1], R[2], R[3]
    assert a["invatare"] and a["tip"] == "învățare" and not a["motiv"].startswith("[învățare]")
    assert not b["invatare"] and b["tip"] == "peste prag"
    assert not a["vechi"] and not b["vechi"] and v["vechi"]
    # 1: închisă, piața a urcat 115 → 118 (+2,61%), LONG a avut direcția bună
    assert not a["deschisa"] and abs(a["miscare_pct"] - 2.61) < 0.01 and a["sens_corect"] is True and a["pnl"] == 30.0
    va = {x["k"]: x for x in a["voci"]}
    assert a["voci_sursa"] == "jurnal_ai" and a["bara_decizie"] == T0 + 29 * H     # bara deciziei, nu una mai veche
    assert va["trend"]["verdict"] == "corect" and va["istoric"]["verdict"] == "corect" and va["ml"]["verdict"] == "corect"
    assert va["revenire"]["verdict"] == "gresit" and va["maestri"]["verdict"] == "gresit"
    assert va["relatii"]["verdict"] == "neutru"                 # |0,01| < 0,05
    assert "stiri" not in va and "kronos" not in va             # vocile tăcute (0) nu apar
    assert va["ansamblu"]["verdict"] == "gresit"                 # AI-ul a spus SHORT (-0,08), piața a urcat
    # BTC în aceleași ore încheiate: lumânarea 29 h (50.725) → 35 h (50.875)
    assert abs(a["btc_pct"] - 100 * (50_875 / 50_725 - 1)) < 0.01, a["btc_pct"]
    assert a["stiri_n"] == 1 and "upgrade" in a["stiri"][0]["titlu"]
    assert "a urcat 2,61%" in a["concluzie"] and "Au nimerit:" in a["concluzie"] and "Revenire" in a["concluzie"]
    ok("tranzacția de învățare închisă: motivul, rezultatul și verdictul fiecărei voci pe bara deciziei (nimerit / greșit / "
       "neutru), BTC în aceleași ore, știrile pieței")
    # 2: deschisă, verdict provizoriu pe prețul live (8,30 → 8,00: piața a scăzut, SHORT e pe direcția bună)
    vb = {x["k"]: x for x in b["voci"]}
    assert b["deschisa"] and b["voci_sursa"] == "motiv" and b["sens_corect"] is True
    assert vb["trend"]["verdict"] == "corect" and vb["relatii"]["verdict"] == "gresit" and vb["ml"]["verdict"] == "neutru"
    assert abs(b["pnl"] - 50.0 * 0.30) < 1e-9 and "Până acum" in b["concluzie"]
    # fără prețul live: închiderea ultimei lumânări încheiate la NOW (lumânarea de la 39 h, încheiată după intrare)
    T2 = rt.tranzactii_azi(st, "simulare", now_ms=NOW)
    b2 = {r["id"]: r for r in T2["randuri"]}[2]
    assert abs(b2["pret"] - (10.0 - 0.05 * 39)) < 1e-9, b2["pret"]
    # fără informații din viitor: la momentul intrării tranzacției 1 + 1 h, ea e încă deschisă, iar ieșirea nu se vede
    T3 = rt.tranzactii_azi(st, "simulare", now_ms=T0 + 32 * H, preturi={"X/USD:USD": 116.0})
    a3 = {r["id"]: r for r in T3["randuri"]}[1]
    assert a3["deschisa"] and a3["iesire_ts"] is None and a3["pnl"] == round(10.0 * 1.0, 2)
    Z = T["rezumat"]
    assert Z["n"] == 2 and Z["invatare"] == 1 and Z["peste_prag"] == 1 and Z["deschise"] == 1 and Z["inchise"] == 1
    assert Z["castigatoare"] == 1 and Z["voci"]["trend"]["corect"] == 2 and Z["voci"]["trend"]["judecate"] == 2
    ok("poziția deschisă: verdict provizoriu pe prețul de acum, vocile citite din motiv; fără viitor (ieșirea nu se vede "
       "înainte să se întâmple); rezumatul pe 24 h")


def test_directie(st):
    from pariuai import radar_tranzactii as rt
    pr, ir = [], []
    # 48 de bare × 3 piețe; mark: A urcă, B coboară, C urcă; închiderea (realized) spune invers pe C (salt bid/ask)
    for k in range(48):
        ts = T0 + k * H
        for s, m in (("A", 100.0 + k), ("B", 100.0 - k), ("C", 50.0 + 0.1 * k)):
            ir.append((ts, s, m, m, 0.001, 0.0, 0.0, 1e7))
    for k in range(48):
        ts = T0 + k * H
        for s, up in (("A", 1), ("B", -1), ("C", 1)):
            real = up * 0.01 if s != "C" else -0.001
            ev = 1 if ts + 6 * H <= NOW else 0
            pr.append((ts, s, "trend", 6, 0.3 * up, None, 1.0, real if ev else None, ev, -1))      # mereu corect (pe mark)
            pr.append((ts, s, "ml", 6, -0.2 * up if k >= 11 else 0.2 * up, None, 1.0, real if ev else None, ev, -1))
            pr.append((ts, s, "ansamblu", 6, -0.1, None, 1.0, real if ev else None, ev, -1))     # mereu SHORT
    # a doua copie a barei (repornire), cu semn opus: ignorată
    pr.append((T0 + 30 * H, "A", "trend", 6, -0.9, None, 1.0, 0.01, 1, -1))
    st.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", ir)
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, "
                   "regime) VALUES (?,?,?,?,?,?,?,?,?,?)", pr)
    D = rt.directie_voci(st, now_ms=NOW, ore=24)
    V = {v["k"]: v for v in D["voci"]}
    assert D["pana_la"] == NOW - 6 * H, D["pana_la"]              # ultima bară verificabilă la NOW
    assert D["bare"] == 24 and V["trend"]["n"] == 72, (D["bare"], V["trend"]["n"])
    assert V["trend"]["corect_pct"] == 100.0, V["trend"]          # pe mark, nu pe închiderea cu salt (C)
    assert V["trend"]["long_pct"] == 66.7 and V["trend"]["piete"] == 3
    assert V["ml"]["corect_pct"] == 0.0 and V["ml"]["corect_inainte_pct"] == 100.0, V["ml"]
    assert D["toate_long_pct"] == 66.7 and V["ansamblu"]["corect_pct"] == 33.3
    assert D["pe_mark_pct"] == 100.0
    # fără viitor: cu 5 ore mai devreme, ultima bară verificată e mai veche, iar rezultatele de după nu se folosesc
    D2 = rt.directie_voci(st, now_ms=NOW - 5 * H, ore=24)
    assert D2["pana_la"] == NOW - 11 * H
    ok("direcția corectă pe 24 h, pe voce: prima copie a barei, pe prețul mark, ziua dinainte separat, referința "
       "„toate LONG”, fără rezultate din viitor")


def test_api_ui(st):
    from pariuai.web import clean, create_app

    class Broker:
        mode = "simulare"

    class Eng:
        pass
    eng = Eng()
    eng.store, eng.broker, eng.prices, eng.s = st, Broker(), {"Y/USD:USD": 8.0}, {"mod": "simulare"}
    app = create_app(eng)
    routes = {r.path: r for r in app.routes if hasattr(r, "path")}
    assert "/api/tranzactii" in routes
    r = routes["/api/tranzactii"].endpoint()
    assert r.status_code == 200, r.body
    T = json.loads(r.body)
    assert "randuri" in T and "rezumat" in T and "directie" in T and "voci" in T["directie"]
    json.dumps(clean(T), allow_nan=False)
    ok("API: /api/tranzactii trimite tranzacțiile de azi, rezumatul și direcția vocilor pe 24 h")
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for need in ("tTrz", "tDV", "/api/tranzactii", "loadTrz", "renderDV", "Direcția corectă, pe voce", "Corect 24 h",
                 "Tranzacțiile din 24 h, voce cu voce", "referința: toate LONG", "tProbE", "tRadar"):
        assert need in html, need
    ok("panoul are cardul tranzacțiilor din 24 h (beculețele vocilor, concluzia) și cardul direcției corecte pe voce")


if __name__ == "__main__":
    t0 = time.time()
    st = None
    try:
        print("Radar 03 — tranzacțiile de azi și direcția vocilor pe 24 h:")
        st = make_store()
        test_tranzactii(st)
        test_directie(st)
        test_api_ui(st)
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI RADAR 03 AU TRECUT ({time.time() - t0:.0f}s)")
    finally:
        try:
            st.conn.close()
        except Exception:
            pass
        shutil.rmtree(TMP, ignore_errors=True)
