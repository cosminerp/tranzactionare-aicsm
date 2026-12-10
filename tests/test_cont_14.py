import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[CONT] 14 — A8, pasul 1: măsurătorile pe stație și controlul C12 („Stopurile verificate la timp”).

Stopurile se verifică în `Engine.tick`, în aceeași buclă cu bara, știrile și reacțiile. Pe 10.12 08:15:58–08:24:44 UTC
`tick` a picat de 75 de ori la rând (Kraken 503): 8,8 minute fără verificarea stopurilor, cu 4 poziții deschise (XAU,
XRP, AAPLX, SOL), nemarcate de niciun control. Nimic nu măsura durata pașilor (p50/p95), latența deciziei, CPU sau RAM.
Pe codul vechi testul pică: `contabilitate_performanta` nu există, iar `equity` primea un rând numai dacă bucla nimerea
primele 3 secunde ale minutului (59 din 1.180 de minute lipseau în 24 h). Rulează: python tests/test_cont_14.py"""
import json
import os
import shutil
import sys
import tempfile
import threading
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_cont14_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai.store import Store  # noqa: E402

PASSED = []
T0 = 1796890558.0          # 10.12.2026 08:15:58 UTC (primul tick eșuat de pe stație)


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


class Ceas:
    def __init__(self, t):
        self.t = float(t)

    def __call__(self):
        return self.t


def _store(nume):
    return Store(os.path.join(TMP, nume))


def test_cronometrul_si_golurile():
    from pariuai import contabilitate_performanta as cp
    st = _store("c1.db")
    ceas = Ceas(T0 - 300)
    c = cp.Cronometru(st, ceas=ceas)
    # 5 minute normale: tick la 2,1 s, 4 poziții deschise
    for _ in range(140):
        ceas.t += 2.1
        c.tick_terminat(True, 4, 35.0)
    assert not c._goluri
    # bara ține bucla 75 s: gol „bucla ocupată: bara”
    c.inregistreaza("bara", 75_000.0)
    ceas.t += 77.0
    c.tick_terminat(True, 4, 40.0)
    g = c.ultimul_gol
    assert g and g["cauza"] == "bucla ocupată: bara" and abs(g["s"] - 77.0) < 1e-9 and g["pasi_s"] == {"bara": 75.0}, g
    # fără poziții: bucla se măsoară, stopurile nu
    n_st = len(c._probe["stopuri"])
    ceas.t += 2.0; c.tick_terminat(True, 0, 30.0)   # poziția s-a închis în acest tick: intervalul încă se numără
    ceas.t += 2.0; c.tick_terminat(True, 0, 30.0)
    assert len(c._probe["stopuri"]) == n_st + 1 and len(c._probe["bucla"]) == 142, (len(c._probe["stopuri"]),)
    ok("cronometrul: intervalul dintre verificările reușite = bucla; cu poziții = stopuri; bara de 75 s = gol cu cauza ei")
    # p95 exact pe fereastră și histograma unită în raport (±9%)
    rows = c.randuri()
    st_row = [r for r in rows if r[1] == "stopuri"][0]
    vals = c._probe["stopuri"]
    assert abs(st_row[5] - cp.cuantila(vals, 0.95)) < 1e-9 and st_row[7] == 77_000.0
    hist = json.loads(st_row[9])
    q = cp.cuantila_hist(hist, 0.5, st_row[7])
    assert abs(q / cp.cuantila(vals, 0.5) - 1) < 0.10, (q, cp.cuantila(vals, 0.5))
    ok(f"fereastra: p50/p95/p99/max exacte ({st_row[4]:.0f} / {st_row[5]:.0f} / {st_row[6]:.0f} / {st_row[7]:.0f} ms), "
       f"histograma dă mediana la ±10% ({q:.0f} ms)")


def test_intreruperea_feedului_10_12():
    """Cazul real: 75 de tick-uri eșuate la ~7 s (2 s așteptare + 5 s după eroare), 4 poziții, apoi revenirea."""
    from pariuai import contabilitate_performanta as cp
    st = _store("c2.db")
    ceas = Ceas(T0 - 60)
    c = cp.Cronometru(st, ceas=ceas)
    for _ in range(28):
        ceas.t += 2.1
        c.tick_terminat(True, 4, 30.0)
    ultim_ok = ceas.t
    ceas.t = T0
    for i in range(75):
        c.tick_terminat(False, 4, 180.0)       # 503 Service Unavailable
        c.inregistreaza("stiri", 400.0)
        ceas.t = T0 + (i + 1) * (526.0 / 75)
    ceas.t = T0 + 527.0
    c.tick_terminat(True, 4, 900.0)
    g = c.ultimul_gol
    assert g["cauza"] == "tick eșuat" and g["tick_esuate"] == 75 and g["pozitii"] == 4, g
    assert abs(g["s"] - (T0 + 527.0 - ultim_ok)) < 0.06 and g["s"] > 8.5 * 60, g
    assert g["neexplicat_s"] == 0.0, g   # 75 × (5 s pauza după eroare + 2 s așteptarea buclei) + știrile = tot golul
    n = c.scrie(acum=T0 + 1200.0)
    assert n >= 4, n
    assert c.scrie(acum=T0 + 1201.0) == 0                    # aceeași fereastră: nu se scrie de două ori
    rows = st.query("SELECT pas, n, erori FROM performanta")
    d = {p: (nn, e) for p, nn, e in rows}
    assert d["tick"][1] == 75 and "proces" in d and "stopuri" in d, d
    det = st.query("SELECT detalii FROM performanta WHERE pas='proces'")[0][0]
    pr = json.loads(det)
    assert pr["db_mb"] is not None and pr["fire"] >= 1 and "cpu_pct" in pr, pr
    ok(f"10.12 08:15:58–08:24:44: gol de {g['s']:.0f} s (8,8 min), 4 poziții, cauza „tick eșuat ×75” (vechi: nemarcat); "
       f"rândurile ferestrei scrise o dată ({n}), proba procesului {pr}")
    return st, g


def test_c12_in_testarea_controalelor():
    from pariuai import contabilitate_controale as cc
    from pariuai import contabilitate_performanta as cp
    st = _store("c3.db")
    t = cc.TesterControale(st)
    rez = t.testeaza("simulare", {"mod": "simulare"}, {}, {}, {}, acum_ms=int((T0 + 3600) * 1000))
    assert len(rez["controale"]) == 12 and all(r["control"] != "C12" for r in rez["controale"])
    ok("fără măsurători (baza unui test, prima fereastră după instalare): tot 12 controale, C12 nu apare")
    ceas = Ceas(T0 - 60)
    c = cp.Cronometru(st, ceas=ceas)
    for _ in range(28):
        ceas.t += 2.1
        c.tick_terminat(True, 4, 30.0)
    for i in range(75):
        c.tick_terminat(False, 4, 180.0)
        ceas.t = T0 + (i + 1) * 7.0
    ceas.t = T0 + 527.0
    c.tick_terminat(True, 4, 900.0)
    for _ in range(100):
        ceas.t += 2.1
        c.tick_terminat(True, 4, 30.0)
    c.inregistreaza("decizie_dupa_inchidere", 9_500.0)
    c.inregistreaza("bara", 8_000.0)
    c.scrie(acum=T0 + 1800.0)
    rez = t.testeaza("simulare", {"mod": "simulare"}, {}, {}, {}, acum_ms=int((T0 + 3600) * 1000))
    c12 = [r for r in rez["controale"] if r["control"] == "C12"]
    assert len(rez["controale"]) == 13 and c12, [r["control"] for r in rez["controale"]]
    c12 = c12[0]
    assert c12["rezultat"] == "deficiență" and c12["exceptii"] == 1, c12
    assert "tick eșuat ×75" in c12["detalii"][0] and "4 poziții" in c12["detalii"][0], c12["detalii"]
    cf = c12["cifra"]
    assert cf["goluri"] == 1 and cf["stopuri_max_s"] > 520 and cf["tick_esuate"] == 75 and cf["prag_s"] == 60.0, cf
    assert abs(cf["decizie_dupa_inchidere_p50_s"] - 9.5) < 1.0, cf
    row = st.query("SELECT rezultat, exceptii FROM controale_test WHERE control='C12'")
    assert row and row[0][0] == "deficiență", row
    loguri = [m for (m,) in st.query("SELECT msg FROM log WHERE level='warn'") if "C12" in m]
    assert len(loguri) == 1, loguri
    ok(f"C12: deficiență 1/{c12['populatie']} — {c12['detalii'][0]}; p50 stopuri {cf['stopuri_p50_s']} s, "
       f"p95 {cf['stopuri_p95_s']} s; decizia la {cf['decizie_dupa_inchidere_p50_s']} s după bară; o dată în log")
    # bucla ocupată de bară: deficiență de proiectare (stopurile stau în același fir cu bara)
    st2 = _store("c4.db")
    ceas2 = Ceas(T0)
    c2 = cp.Cronometru(st2, ceas=ceas2)
    c2.tick_terminat(True, 2, 30.0)
    c2.inregistreaza("bara", 70_000.0)
    ceas2.t += 72.0
    c2.tick_terminat(True, 2, 30.0)
    c2.scrie(acum=T0 + 900.0)
    r2 = cc.TesterControale(st2).testeaza("simulare", {"mod": "simulare"}, {}, {}, {}, acum_ms=int((T0 + 1000) * 1000))
    c12b = [r for r in r2["controale"] if r["control"] == "C12"][0]
    assert c12b["rezultat"] == "deficiență de proiectare" and "bucla ocupată: bara" in c12b["detalii"][0], c12b
    ok("bara de 70 s cu 2 poziții: „deficiență de proiectare” (stopurile în același fir cu bara)")


def test_repornirea():
    from pariuai import contabilitate_performanta as cp
    st = _store("c5.db")
    ceas = Ceas(T0)
    c = cp.Cronometru(st, ceas=ceas)
    c.tick_terminat(True, 3, 50.0, ultim_equity_s=T0 - 300)     # procesul anterior: ultimul minut acum 5 minute
    g = c.ultimul_gol
    assert g and g["cauza"] == "repornire" and abs(g["s"] - 240.0) < 1e-9 and g["pozitii"] == 3, g
    c2 = cp.Cronometru(st, ceas=Ceas(T0))
    c2.tick_terminat(True, 3, 50.0, ultim_equity_s=T0 - 100)    # repornire scurtă (≤ 60 s + minutul din equity): nu
    c3 = cp.Cronometru(st, ceas=Ceas(T0))
    c3.tick_terminat(True, 0, 50.0, ultim_equity_s=T0 - 3000)   # fără poziții: nimic de verificat
    assert c2.ultimul_gol is None and c3.ultimul_gol is None
    ok("repornirea cu 3 poziții: gol de 240 s (limita de jos din ultimul minut `equity`); repornire scurtă / fără poziții: nu")


def _engine():
    from pariuai import config
    from pariuai.engine import Engine
    from pariuai.exchange import SyntheticExchange
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15, "pornit": True,
                 "mod": "simulare", "notificari": False, "acoperire_btc": False})
    ex = SyntheticExchange(n_crypto=6, n_stocks=2, bars=1300, seed=7)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "eng.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name("sim_c14.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name("stare_c14.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name("lab_c14.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    return eng, ex


def test_motorul_cronometrat_si_equity_pe_minut():
    from pariuai import contabilitate_performanta as cp
    from pariuai import engine as engine_mod
    eng, ex = _engine()
    # equity: un rând în fiecare minut, chiar dacă bucla nu nimerește primele 3 secunde
    real_time = engine_mod.time

    class _T:
        def __init__(self, t):
            self.t = t

        def time(self):
            return self.t

        def __getattr__(self, k):
            return getattr(real_time, k)
    minut = (int(real_time.time()) // 60 + 5) * 60
    shim = _T(minut + 30.0)
    engine_mod.time = shim
    try:
        eng.tick()
        shim.t = minut + 45.0; eng.tick()
        shim.t = minut + 64.0; eng.tick()
    finally:
        engine_mod.time = real_time
    eq = [r[0] for r in eng.store.query("SELECT ts FROM equity WHERE ts >= ? ORDER BY ts", (minut,))]
    assert eq == [minut, minut + 60], eq
    ok("equity: un rând pe minut și la secunda 30 / 64 (vechi: niciunul, bucla nu era în primele 3 s)")
    # cronometrul pe motorul real: transparent, numai în firul buclei
    c = cp.instaleaza(eng)
    assert cp.instaleaza(eng) is c
    eng._funded_bar = None
    eng.tick()
    for _ in range(2):
        ex.advance(1); eng.tick(); eng.on_bar()
    assert eng.decisions is not None and len(eng.decisions) >= 3
    for pas in ("tick", "bucla", "bara", "tranzactionare"):
        assert pas in c._probe and c._probe[pas], (pas, list(c._probe))
    # prima bară după pornire (_funded_bar None) nu intră în latența deciziei; a doua da (fast_test: bara e veche)
    assert len(c._probe.get("decizie_dupa_inchidere", [])) == 1, c._probe.get("decizie_dupa_inchidere")
    assert len(c._probe.get("bara_pana_la_decizie", [])) == 1
    n_tick = len(c._probe["tick"])
    out = []
    th = threading.Thread(target=lambda: out.append(eng.tick()))
    th.start(); th.join()
    assert len(c._probe["tick"]) == n_tick                      # alt fir: neschimbat, nemăsurat
    # excepțiile trec neschimbate, iar tick-ul eșuat e numărat
    orig = ex.tickers

    def _503():
        raise RuntimeError("krakenfutures GET .../tickers 503 Service Unavailable")
    ex.tickers = _503
    eng.feed = None
    try:
        eng.tick()
        raise AssertionError("excepția trebuia să treacă")
    except RuntimeError as e:
        assert "503" in str(e)
    finally:
        ex.tickers = orig
    assert c._erori.get("tick") == 1
    n = c.scrie(fortat=True)
    pasi = {p for (p,) in eng.store.query("SELECT pas FROM performanta")}
    assert n >= 5 and {"tick", "bara", "proces"} <= pasi, (n, pasi)
    ok(f"motorul real: tick / bara / tranzacționare / latența deciziei măsurate în firul buclei, alt fir nemăsurat, "
       f"excepția trece; {n} rânduri în `performanta` ({sorted(pasi)})")


def test_schema_documentata():
    from pariuai import contabilitate_schema as cs
    from pariuai import contabilitate_performanta as cp
    st = _store("c6.db")
    st.execute(cp.SCHEMA)
    cols = [r[1] for r in st.query("PRAGMA table_info(performanta)")]
    doc = [c[0] for c in cs.TABELE["performanta"]["coloane"]]
    assert cols == doc, (cols, doc)
    ok("`performanta` descris în SCHEMA_DATE (12 coloane, în ordinea din bază)")


if __name__ == "__main__":
    print("[CONT] 14 — A8: măsurătorile pe stație și C12 (stopurile verificate la timp)")
    try:
        test_cronometrul_si_golurile()
        test_intreruperea_feedului_10_12()
        test_c12_in_testarea_controalelor()
        test_repornirea()
        test_motorul_cronometrat_si_equity_pe_minut()
        test_schema_documentata()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"OK — {len(PASSED)} verificări")
