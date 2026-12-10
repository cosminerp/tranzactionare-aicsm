"""Teste pentru problemele găsite la verificarea din 6 decembrie 2026 (v1.6). Rulează: python tests/test_v16.py"""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
import calendar
import os
import pickle
import shutil
import sys
import tempfile
import time
import types

TMP = tempfile.mkdtemp(prefix="pariuai_v16_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import config, features  # noqa: E402
from pariuai.brain import Brain, signal_to_prob, to_signal  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange, asset_class  # noqa: E402
from pariuai.istoric15 import FRED, LongMemory  # noqa: E402
from pariuai import istoric15  # noqa: E402
from pariuai.news import NewsBrain, build_ticker_regex, categorize, lexicon_sentiment, tag_symbols  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def make_engine(tag, news_items=None):
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15, "pornit": True,
                 "mod": "simulare"})
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1300, seed=11)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, f"{tag}.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name(f"sim_{tag}.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name(f"stare_{tag}.json"); eng.state = eng._load_state()
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    if news_items:
        eng.news.ingest(news_items)
        eng.news.update_reactions(eng.store.candles(), eng.classes(), eng.leaders())
    eng.train("(test)")
    return eng, ex


def latest_rows(eng, zero_news=False):
    candles = eng.recent_candles()
    df = eng.build_features(candles, with_target=False)
    rows = features.latest_rows(df).dropna(subset=["vol24"])
    if zero_news:
        rows = rows.copy(); rows[["news_score", "news_expected", "news_count"]] = 0.0
    return rows


def test_news_clock():
    """Cazul real din 6 decembrie: știri doar în ultimele zile => expertul știri NU are voie să le folosească drept ceas."""
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1300, seed=11)
    last = ex.t0 + 1199 * 3600_000
    items = [{"title": f"Fed officials speak about the interest rate outlook {i}", "source": "t", "url": "",
              "ts": last - i * 3 * 3600_000, "summary": "", "sentiment": None} for i in range(20)]  # ultimele ~2,5 zile
    eng, _ = make_engine("clock", items)
    rep = eng.brain.report["stiri"]
    assert rep.get("motiv"), rep
    assert "stiri" not in eng.brain.models
    v = eng.brain.voices(latest_rows(eng), {}, {})
    assert (v["stiri"] == 0).all()
    ok(f"știri doar în ultimele zile: expertul știri tace („{rep['motiv']}”) în loc să dea -1 pe toate piețele")
    assert "news_count" not in eng.brain.models["ml"].feature_name_ and "news_score" not in eng.brain.models["ml"].feature_name_
    ok("numărul de știri nu mai e intrare pentru niciun model; modelul complet folosește doar trăsături de preț")


def test_news_with_coverage():
    """Cu știri pe multe zile, expertul știri învață, dar vorbește doar pe barele care au o știre."""
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1300, seed=11)
    items = []
    for d in range(5, 49):
        for k in range(2):
            good = (d + k) % 2 == 0
            items.append({"title": f"Fed {'boosts growth outlook, stocks rally' if good else 'warning: recession fears, stocks fall'} {d}-{k}",
                          "source": "t", "url": "", "ts": ex.t0 + (d * 24 + 9 + 6 * k) * 3600_000, "summary": "",
                          "sentiment": None})
    eng, _ = make_engine("cover", items)
    assert "stiri" in eng.brain.models and not eng.brain.report["stiri"].get("motiv"), eng.brain.report["stiri"]
    v0 = eng.brain.voices(latest_rows(eng, zero_news=True), {}, {})
    assert (v0["stiri"] == 0).all()
    ok("cu știri pe 44 de zile expertul știri învață, iar pe o piață fără știri tace (voce 0)")


def test_decide_no_dilution():
    st = Store(os.path.join(TMP, "dec.db"))
    b = Brain(st, config.load)
    v = pd.DataFrame({"symbol": ["A", "B"], "ts": [0, 0], "c": [1.0, 1.0], "vol24": [0.01, 0.01], "atr_pct": [0.01, 0.01],
                      "clasa": ["crypto", "crypto"], "mag": [1.0, 1.0]})
    for x in ("trend", "revenire", "relatii", "maestri", "ml"):
        v[x] = 0.5
    v["stiri"] = [0.0, 0.5]; v["kronos"] = 0.0; v["istoric"] = 0.0
    d = b.decide(v, 6).set_index("symbol")
    assert abs(d.loc["A", "semnal"] - 0.5) < 1e-9 and abs(d.loc["B", "semnal"] - 0.5) < 1e-9, d["semnal"]
    assert d.loc["A", "consens"] == 5 and d.loc["B", "consens"] == 6
    ok("o voce care tace pe o piață nu mai diluează decizia (nu e numărată ca vot neutru)")


def test_brier_mapping():
    p = np.array([0.35, 0.45, 0.5, 0.6, 0.68])
    assert np.allclose(signal_to_prob(to_signal(p)), p)
    assert abs(signal_to_prob(-1.0) - 0.3) < 1e-12 and abs(signal_to_prob(1.0) - 0.7) < 1e-12
    ok("învățarea ponderilor folosește probabilitatea reală a vocii (semnal -1 = 30% șanse de creștere, nu certitudine)")


def test_rss_utc():
    import feedparser
    old_tz = os.environ.get("TZ")
    if hasattr(time, "tzset"):  # Linux/macOS; pe Windows testul rulează direct în fusul orar al calculatorului
        os.environ["TZ"] = "Europe/Bucharest"; time.tzset()
    try:
        st = time.strptime("2026-12-06 18:00:00", "%Y-%m-%d %H:%M:%S")
        real = feedparser.parse
        feedparser.parse = lambda *a, **k: types.SimpleNamespace(entries=[{"title": "Bitcoin x", "published_parsed": st}])
        from pariuai import stiri_surse  # [ȘTIRI] 02: descărcarea e separată de parsare; testul rămâne fără internet
        real_dl = stiri_surse.descarca
        stiri_surse.descarca = lambda url, timeout=None: (200, b"<rss></rss>", "application/rss+xml")
        nb = NewsBrain(Store(os.path.join(TMP, "rss.db")), config.load)
        items = nb.fetch_rss()
        feedparser.parse = real
        stiri_surse.descarca = real_dl
        assert items and all(i["ts"] == calendar.timegm(st) * 1000 for i in items), (items[0]["ts"], calendar.timegm(st) * 1000)
    finally:
        if old_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = old_tz
        if hasattr(time, "tzset"):
            time.tzset()
    ok("ora știrilor RSS e citită în UTC (pe un calculator din România nu mai apar cu 2 ore mai devreme)")


def test_lexicon():
    assert lexicon_sentiment("Central bank keeps rates as banks rally") > 0
    assert lexicon_sentiment("Mission control: bitcoin hits record") > 0
    assert lexicon_sentiment("SEC bans token, Bitcoin falls") < 0 and lexicon_sentiment("Exchange shares dropped") < 0
    assert lexicon_sentiment("Fed cuts rates") >= 0
    assert categorize("Next steps for the chemical industry") == "altele"
    assert categorize("Company beats EPS estimates") == "rezultate"
    assert "MACRO" in tag_symbols("New tariffs announced", {})
    ok("tonul știrilor pe cuvinte întregi: „bank”≠„ban”, „mission”≠„miss”, „steps”≠„EPS”, „chemical”≠„MiCA”")


def test_spx():
    assert asset_class("SPX") == "crypto" and asset_class("US100") == "traditional"
    b = {"SPX": "SPX/USD:USD", "BTC": "BTC/USD:USD"}
    rx, k = build_ticker_regex(b)
    assert tag_symbols("SPX closes at a record as the S&P 500 rallies", b, rx, k) == []
    assert tag_symbols("SPX6900 memecoin jumps", b, rx, k) == ["SPX/USD:USD"]
    ok("SPX de pe Kraken (moneda SPX6900) e crypto, iar titlurile despre indicele S&P 500 („SPX”) nu i se mai atribuie")


def _daily(st, tickers, n=420):
    days = pd.bdate_range(end=pd.Timestamp.now('UTC').tz_localize(None).normalize(), periods=n)
    rng = np.random.default_rng(3)
    rows = []
    for t in tickers:
        c = 20 + np.abs(np.cumsum(rng.normal(0, 1, n))) if t == "^VIX" else 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
        rows += [(t, d.strftime("%Y-%m-%d"), x, x, x, x, 1.0) for d, x in zip(days, c)]
    st.executemany("INSERT OR REPLACE INTO daily VALUES (?,?,?,?,?,?,?)", rows)
    return days


def test_15y_calibration():
    st = Store(os.path.join(TMP, "lm.db"))
    lm = LongMemory(st)
    _daily(st, ["BTC-USD", "SPY", "^GSPC"])

    class Const:  # model „supra-încrezător” fără putere de predicție
        def predict_proba(self, X):
            return np.column_stack([np.full(len(X), 0.7), np.full(len(X), 0.3)])
    from sklearn.isotonic import IsotonicRegression
    rng = np.random.default_rng(1)
    lm.model = Const()
    mk = [{"symbol": "BTC/USD:USD", "base": "BTC", "clasa": "crypto"}]
    lm.iso = None; lm.refresh_signals(mk); raw = lm.signals["BTC/USD:USD"]
    lm.iso = IsotonicRegression(out_of_bounds="clip").fit(rng.random(5000), (rng.random(5000) > 0.5).astype(float))
    lm.refresh_signals(mk); cal = lm.signals["BTC/USD:USD"]
    assert raw <= -0.99 and abs(cal) < 0.25, (raw, cal)
    # un fișier vechi fără calibrare nu se folosește: se reînvață
    from pariuai.config import DATA_DIR
    (DATA_DIR / "memorie_lunga.pkl").write_bytes(pickle.dumps({"model": "model vechi", "report": {}, "feats": istoric15.FEATS}))
    assert LongMemory(st).model is None
    ok(f"studiul pe 15 ani e calibrat pe anii nevăzuți: un model fără putere dă {cal:+.2f} în loc de {raw:+.2f}")


def test_fred_fallback():
    st = Store(os.path.join(TMP, "fred.db"))
    lm = LongMemory(st)
    days = _daily(st, ["^VIX", "^TNX", "DX-Y.NYB"])
    real_get = istoric15.requests.get

    def down(*a, **k):
        raise ConnectionError("FRED indisponibil")
    istoric15.requests.get = down
    try:
        failed = lm.download_fred()
        assert set(failed) == set(FRED)
        n = st.query("SELECT COUNT(*) FROM macro WHERE serie='VIXCLS'")[0][0]
        assert n == len(days)
        lm.refresh_signals([])  # fără model: nu face nimic, dar nu trebuie să cadă
        # Fed revine: seria e înlocuită integral (nu se amestecă DXY cu indicele Fed)
        d1 = (pd.Timestamp.now('UTC') - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        csv = f"observation_date,VIXCLS\n2011-01-03,17.0\n{d1},25.0\n"
        istoric15.requests.get = lambda url, **k: types.SimpleNamespace(
            text=csv if "VIXCLS" in url else "", raise_for_status=(lambda: None) if "VIXCLS" in url else down)
        lm.download_fred()
        assert st.query("SELECT COUNT(*) FROM macro WHERE serie='VIXCLS'")[0][0] == 2
        istoric15.requests.get = down
        lm.download_fred()  # Fed cade iar a doua zi: datele Fed recente rămân
        assert st.query("SELECT COUNT(*) FROM macro WHERE serie='VIXCLS'")[0][0] == 2
        assert st.query("SELECT COUNT(*) FROM macro WHERE serie='DGS10'")[0][0] == len(days)
    finally:
        istoric15.requests.get = real_get
    ok("dacă Fed nu răspunde, VIX/dobânda/dolarul vin din Yahoo, fără să amestece sursele; eșecul apare în jurnal")


def test_real_needs_validation():
    eng, ex = make_engine("real")
    eng.tick(); ex.advance(1); eng.tick(); eng.on_bar()
    ex.has_keys = True
    eng._live_ok = True
    eng.brain.validated = False
    eng.s = {**eng.s, "mod": "real"}
    eng.trade(eng.decisions, eng.recent_candles())
    assert "nu e noroc" in eng.funnel.get("blocat", ""), eng.funnel
    eng.s = {**eng.s, "mod": "simulare"}
    eng.trade(eng.decisions, eng.recent_candles())
    assert "nu e noroc" not in str(eng.funnel.get("blocat", ""))
    ok("pe bani reali nu se deschid poziții până când AI-ul trece testul „nu e noroc” (în simulare, da)")


if __name__ == "__main__":
    t0 = time.time()
    try:
        print("Verificarea v1.6 — teste:")
        test_brier_mapping()
        test_decide_no_dilution()
        test_lexicon()
        test_spx()
        test_rss_utc()
        test_15y_calibration()
        test_fred_fallback()
        test_news_clock()
        test_news_with_coverage()
        test_real_needs_validation()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI v1.6 AU TRECUT ({time.time() - t0:.0f}s)")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
