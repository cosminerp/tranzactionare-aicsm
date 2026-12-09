"""Teste pentru v1.9: panoul nou (ca la Radar BVB) — beculețe pe fiecare piață, capitalul pe ore și pe zile, de ce
tranzacționează sau nu, știri indexate, probabilitatea măsurată — și repararea piețelor de studiu cu pandas 3.
Rulează: python tests/test_v19.py"""
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_v19_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import config  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.store import Store  # noqa: E402
from pariuai.universe import StudyUniverse  # noqa: E402

PASSED = []
H = 3_600_000


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def test_study_market_timestamps():
    """Cu pandas 3, indexul de la Yahoo poate fi în microsecunde: orele trebuie să rămână în milisecunde reale."""
    import yfinance as yf
    now = pd.Timestamp.now(tz="UTC").floor("h")
    for unit in ("us", "s", "ns"):
        idx = pd.date_range(end=now - pd.Timedelta(hours=2), periods=150, freq="h").tz_convert("America/New_York").as_unit(unit)
        hist = pd.DataFrame({"Close": np.linspace(100, 110, 150)}, index=idx)

        class T:
            def __init__(self, *a, **k):
                pass

            def history(self, **k):
                return hist
        real = yf.Ticker
        yf.Ticker = T
        try:
            rows = StudyUniverse(Store(os.path.join(TMP, f"u_{unit}.db")))._yahoo("^GSPC")
        finally:
            yf.Ticker = real
        ts = [r[1] for r in rows]
        assert len(ts) == 150 and len(set(ts)) == 150, (unit, len(ts), len(set(ts)))
        assert min(ts) > 1_600_000_000_000, (unit, min(ts))  # milisecunde, nu secunde
        assert all(t % H == 0 for t in ts)
        first_close_ms = int(idx[0].tz_convert("UTC").timestamp() * 1000) + H
        assert ts[0] >= first_close_ms, "o bară de studiu intră doar după ce s-a închis"
    ok("piețele de studiu (Yahoo) păstrează ora corectă cu orice rezoluție de timp (pandas 2 și 3)")


def test_windows_output():
    """Pe Windows, supraveghetorul rulează testele cu ieșirea capturată (cp1252): diacriticele nu au voie să le oprească."""
    import subprocess
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8",)}
    env["PYTHONIOENCODING"] = "cp1252"
    code = f"import sys; sys.path.insert(0, {str(APP)!r}); import pariuai; print('verificări ț ș ✔ — poziții'); sys.exit(0)"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, env=env)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-300:]
    assert "ț ș ✔" in r.stdout.decode("utf-8")
    ok("testele și aplicația scriu diacritice fără erori și când ieșirea e capturată pe Windows (cp1252)")


def test_lab_ids_coarse_clock():
    """Pe Windows ceasul are rezoluție grosieră: strategiile adăugate în aceeași clipă trebuie să rămână toate."""
    from pariuai import laborator as labmod
    from pariuai.laborator import IDEI, Laborator
    st = Store(os.path.join(TMP, "ids.db"))
    lab = Laborator(st)
    lab.file = lab.file.with_name("lab_ids.json")
    real = labmod.time.time_ns
    labmod.time.time_ns = lambda: 1_796_000_000_000_000_000  # același moment pentru toate
    try:
        names = [lab.add_daily_strategy(config.load()) for _ in range(3)]
    finally:
        labmod.time.time_ns = real
    rows = [r[0] for r in st.query("SELECT nume FROM lab_strategii WHERE sursa='idee' ORDER BY id")]
    assert names == [n for n, _ in IDEI[:3]] and sorted(rows) == sorted(names), (names, rows)
    ok("laboratorul nu pierde strategii când ceasul are rezoluție grosieră (Windows)")


def make_engine(tag):
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15, "pornit": True,
                 "mod": "simulare", "notificari": False, "acoperire_btc": True})
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1400, seed=7)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, f"{tag}.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name(f"sim_{tag}.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name(f"stare_{tag}.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name(f"lab_{tag}.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles(); eng.train("(test)")
    return eng, ex


def test_panel():
    from pariuai import panou
    from pariuai.web import clean, create_app
    eng, ex = make_engine("panou")
    sym = "C2/USD:USD"
    now = int(time.time() * 1000)
    eng.tick()
    for _ in range(12):
        ex.advance(1); eng.tick(); eng.on_bar()
    # știrea „apare” cu 2 ore înainte de ultima bară a bursei de test (care are propriul ceas)
    t_n = int(eng.last_bar_ts) - 2 * H
    eng.store.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      ("test-opinie", t_n, "Analyst says C2 will rally to new highs", "t", "", sym, 0.6, "altele", 0.5, t_n, now))
    eng._lights = (0.0, None)
    # beculețele se calculează și se salvează pe fiecare bară nouă
    n = eng.store.query("SELECT COUNT(*), COUNT(DISTINCT ts) FROM beculete")[0]
    assert n[0] >= 12 * 10 and n[1] >= 10, n
    R = panou.radar(eng)
    assert len(R["piete"]) >= 10
    keys = {b["k"] for b in R["piete"][0]["beculete"]}
    for k in ("trend", "revenire", "relatii", "stiri", "maestri", "ml", "sr", "volum", "funding", "oi", "lideri", "opinii", "stiri24"):
        assert k in keys, k
    r0 = R["piete"][0]
    assert r0["verzi"] == sum(1 for b in r0["beculete"] if b["v"] > 0) and r0["verdict"]
    assert abs(R["piete"][0]["semnal"]) >= abs(R["piete"][-1]["semnal"])
    c2 = next(r for r in R["piete"] if r["simbol"] == sym)
    op = next(b for b in c2["beculete"] if b["k"] == "opinii")
    assert op["v"] == 1 and "Analyst" in op["text"], op
    ok(f"radarul: {len(R['piete'])} piețe × {len(keys)} beculețe (vocile AI + suport/rezistență, volum, finanțare, "
       "interes deschis, lideri, opinii, știri), salvate pe fiecare bară")
    D = R["de_ce"]
    assert D["rezumat"] and len(D["motive"]) >= 3 and all(m["motiv"] for m in D["motive"])
    assert "studiu_deschise" in D["invatare"]
    ok("„De ce tranzacționează sau nu”: rezumat în cuvinte + motivul pentru fiecare semnal puternic")
    t_e = int(time.time()) // 60 * 60  # capitalul se salvează o dată pe minut; aici, 2 zile de minute simulate
    eng.store.executemany("INSERT OR REPLACE INTO equity VALUES (?,?,?)",
                          [(t_e - i * 60, "simulare", 10000 + 30 * np.sin(i / 50)) for i in range(0, 2 * 1440, 7)])
    C = panou.capital(eng)
    assert C["ore"] and all(len(x) == 5 and x[2] >= x[3] for x in C["ore"])
    assert len(C["zile"]) >= 2 and "pnl" in C["zile"][0] and len(C["ore"]) >= 47
    ok(f"capitalul pe ore ({len(C['ore'])} ore, cu maxim/minim) și pe zile")
    P = panou.piata(eng, sym)
    assert len(P["lumanari"]) > 100 and P["radar"] and P["radar"]["simbol"] == sym
    assert any(s["titlu"].startswith("Analyst says C2") and s["opinie"] and s["opinie"]["directie"] == 1 for s in P["stiri"])
    assert P["semnale"]
    ok("detaliul pieței: lumânări, știrile ei (cu opinia citită), arborele de beculețe, semnalul AI în timp")
    N = panou.stiri(eng, "rally")
    assert N["stiri"] and all("rally" in s["titlu"].lower() for s in N["stiri"])
    ok("știrile se pot căuta în tot ce a citit AI-ul")
    Q = panou.confluence(eng)
    assert "toate_n" in Q
    for x in (R, C, P, N, Q):
        json.dumps(clean(x), allow_nan=False)
    app = create_app(eng)
    routes = {r.path: r for r in app.routes if hasattr(r, "path")}
    for p in ("/api/radar", "/api/capital", "/api/piata", "/api/stiri", "/api/probabilitate", "/static/{nume}"):
        assert p in routes, p
    assert routes["/api/radar"].endpoint().status_code == 200
    assert routes["/api/piata"].endpoint(sym).status_code == 200
    assert routes["/static/{nume}"].endpoint("grafice.js").status_code == 200
    assert routes["/static/{nume}"].endpoint("../web.py").status_code == 404
    assert routes["/static/{nume}"].endpoint("index.html").status_code == 404
    ok("API-ul panoului răspunde, iar fișierele din afara folderului static nu pot fi cerute")


def test_opinions():
    from pariuai.panou import opinie
    assert opinie("JPMorgan upgrades Coinbase to overweight") == (1, "JPMorgan")
    assert opinie("Peter Brandt says Bitcoin could drop to 30k") == (-1, "Peter Brandt")
    assert opinie("Mark Cuban Turns Bearish on Bitcoin")[0] == -1
    assert opinie("Solana upgrade goes live next week") is None           # actualizare de software, nu părere
    assert opinie("Nvidia CEO warns Germany is falling behind in AI race") is None
    assert opinie("Bitcoin price today") is None
    ok("opiniile din știri (cine spune că urcă/scade) sunt recunoscute, fără confuzii de tip „upgrade de software”")


def test_ui_simple():
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for gone in ("cPir", "cAcop", "cPrag", "Prag de convingere", "Adaug la câștigătoare", "levBtns", "reset_simulare"):
        assert gone not in html, gone
    for need in ("sRisc", "sMax", "sZi", "sKey", "sSec", "btnRun", "/api/radar", "/api/capital", "/api/piata", "/static/grafice.js"):
        assert need in html, need
    js = (APP / "pariuai" / "static" / "grafice.js").read_text(encoding="utf-8")
    assert "Lightweight Charts" in js[:300] and "Apache License 2.0" in js[:300]
    # setările ascunse din panou rămân neatinse (le decide AI-ul / laboratorul)
    s = config.load()
    assert "piramidare" in s and "acoperire_btc" in s
    ok("panoul are doar Pornește/Oprește, riscul și Kraken; opțiunile ascunse rămân pornite cum erau")


if __name__ == "__main__":
    t0 = time.time()
    try:
        print("v1.9 — panoul nou, beculețe, piețe de studiu reparate:")
        test_windows_output()
        test_lab_ids_coarse_clock()
        test_study_market_timestamps()
        test_opinions()
        test_ui_simple()
        test_panel()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI v1.9 AU TRECUT ({time.time() - t0:.0f}s)")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
