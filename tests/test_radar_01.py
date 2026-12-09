import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 01 — radarul fiecărei piețe după protocol („C. Radarul fiecărei piețe”): 7 familii (preț relativ, poziționare,
flux, piață comună, știri, execuție, decizie și risc), colorate după contribuția în pb la randamentul LONG
(verde > +2, roșu < −2, gri = lipsă), execuția cu legendă proprie, iar culorile nu se numără ca voturi.
Rulează: python tests/test_radar_01.py"""
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar01_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402

from pariuai import config  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
FAM = ["pret", "pozitionare", "flux", "comun", "stiri", "executie", "decizie"]


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def make_engine(tag):
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15, "pornit": True,
                 "mod": "simulare", "notificari": False, "acoperire_btc": True})
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1400, seed=11)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, f"{tag}.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name(f"sim_{tag}.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name(f"stare_{tag}.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name(f"lab_{tag}.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles(); eng.train("(test)")
    eng.tick()
    for _ in range(4):
        ex.advance(1); eng.tick(); eng.on_bar()
    return eng, ex


def test_familii(eng):
    from pariuai import radar_familii as rf
    R = rf.radar_complet(eng)
    rows = R["piete"]
    assert len(rows) >= 10, len(rows)
    assert [f["k"] for f in R["legenda"]["familii"]] == FAM
    for r in rows:
        assert [f["k"] for f in r["familii"]] == FAM, [f["k"] for f in r["familii"]]
    ok(f"radarul din protocol: {len(rows)} piețe × 7 familii, în ordinea protocolului")
    # aditivitate: contribuțiile (pb) se adună exact la mișcarea așteptată a AI-ului, iar E_net = mișcare − cost + funding
    dec = eng.decisions.set_index("symbol")
    n_chk = 0
    for r in rows:
        F = {f["k"]: f for f in r["familii"]}
        cv = r["contributii_voci"]
        s = dec.loc[r["simbol"]]
        mu = float(np.sign(s["semnal"]) * abs(s["miscare_asteptata"]) * 1e4)
        assert abs(sum(cv.values()) - mu) < 1e-2, (r["simbol"], sum(cv.values()), mu)
        assert abs(r["mu_pb"] - mu) < 0.01
        assert abs(F["pret"]["pb"] + F["comun"]["pb"] + (F["stiri"]["pb"] or 0.0)
                   + sum(v for k, v in cv.items() if k not in ("trend", "revenire", "maestri", "ml", "kronos", "relatii", "stiri"))
                   - mu) < 0.05
        fl = F["pozitionare"]["pb"]
        assert abs(r["e_long_pb"] - (mu - r["cost_pb"] + fl)) < 0.05, (r["e_long_pb"], mu, r["cost_pb"], fl)
        assert abs(r["e_short_pb"] - (-mu - r["cost_pb"] - fl)) < 0.05
        assert abs(r["e_long_pb"] - float(s["e_long_pb"])) < 0.01 and abs(r["e_short_pb"] - float(s["e_short_pb"])) < 0.01
        n_chk += 1
    ok(f"decizia explicată: preț + piață comună + știri = mișcarea așteptată (pb), − cost + funding = E_net ({n_chk} piețe)")
    # culorile: contribuția în pb, nu voturi
    for r in rows:
        for f in r["familii"]:
            if f["k"] == "executie":
                assert f["v"] is None and f["stare"] in ("executabil", "limitat", "date insuficiente"), f
                continue
            if f["k"] == "decizie":
                el, es = f["e_long_pb"], f["e_short_pb"]
                assert f["v"] == (1 if el > 2 and el >= es else -1 if es > 2 else 0), f
                continue
            if f["pb"] is None:
                assert f["v"] is None, f
            else:
                assert f["v"] == (1 if f["pb"] > 2 else -1 if f["pb"] < -2 else 0), f
        assert next(f for f in r["familii"] if f["k"] == "flux")["v"] is None  # fără model de flux: gri, nu vot
    assert rf.culoare(2.5) == 1 and rf.culoare(-2.5) == -1 and rf.culoare(1.9) == 0 and rf.culoare(None) is None
    ok("culori: verde > +2 pb, roșu < −2 pb, neutru între, gri = lipsă; execuția are legendă proprie")
    return R


def test_api_ui(eng):
    from pariuai.web import clean, create_app
    app = create_app(eng)
    routes = {r.path: r for r in app.routes if hasattr(r, "path")}
    rr = routes["/api/radar"].endpoint()
    assert rr.status_code == 200
    body = json.loads(rr.body)
    assert body["piete"] and all("familii" in r and "e_long_pb" in r for r in body["piete"])
    assert "beculete" in body["piete"][0] and "de_ce" in body  # radarul vechi rămâne în răspuns
    sym = body["piete"][0]["simbol"]
    pr = routes["/api/piata"].endpoint(sym)
    assert pr.status_code == 200
    P = json.loads(pr.body)
    assert P["radar"]["familii"] and "explicatie" in P["radar"] and "mișcarea așteptată" in P["radar"]["explicatie"]
    json.dumps(clean(body), allow_nan=False)
    ok("API: /api/radar și /api/piata trimit familiile, E_net LONG/SHORT și explicația deciziei")
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for need in ("famHtml", "e_long_pb", "explicatie", "verde &gt; +2 pb", "Culorile nu sunt voturi"):
        assert need in html, need
    assert "Verzi / roșii" not in html  # beculețele nu se mai numără ca voturi în radar
    ok("panoul arată familiile în pb și nu mai numără beculețele ca voturi")


if __name__ == "__main__":
    t0 = time.time()
    try:
        print("Radar 01 — radarul din protocol, în pb:")
        eng, ex = make_engine("radar01")
        test_familii(eng)
        test_api_ui(eng)
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI RADAR 01 AU TRECUT ({time.time() - t0:.0f}s)")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
