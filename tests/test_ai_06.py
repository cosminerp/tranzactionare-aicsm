"""[AI] 06 — testul de reluare (PLAN P0.5): aceleași date tăiate la bara t dau exact ce a văzut decizia de la t.
Pe 8.12.2026, reluarea a 100 de momente (bară × piață) din memoria aplicației: 79 identice. Cauza: rata de funding a barei
(eticheta bară + 1 h, „cunoscută la închiderea barei”) se scria în memorie DUPĂ decizie, deci decizia vedea rata de acum
o oră, iar antrenarea și reluarea pe cea nouă; vocile revenire, maeștri și ml difereau până la 0,24. Acum rata se scrie
înainte de decizie: 100 din 100. Rulează: python tests/test_ai_06.py"""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_ai06_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402

from pariuai import config, features  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
VOCI_PRET = ("trend", "revenire", "relatii", "maestri", "ml")


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _engine():
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1300, seed=11)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "reluare.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name("sim_ai06.json")
    eng.state_file = eng.state_file.with_name("stare_ai06.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name("lab_ai06.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    return eng, ex


def _funding(eng, baza):
    """Rata de funding de pe Kraken în momentul deciziei, diferită pe fiecare piață și de la o oră la alta."""
    for i, s in enumerate(sorted(eng.tickers)):
        eng.tickers[s]["funding"] = baza + i * 1e-5


def test_reluare():
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15, "pornit": True,
                 "mod": "simulare", "notificari": False, "acoperire_btc": False})
    eng, ex = _engine()
    eng.paper.reset(10000.0)
    eng.train("(test)")
    eng.tick(); _funding(eng, 0.0001); eng.on_bar()          # bara precedentă: rata 0,01%/oră
    ex.advance(1); eng.tick(); _funding(eng, 0.0007)          # bara de acum: rata nouă, cunoscută la închiderea barei
    vazut = {}
    decide = eng.brain.decide

    def spion(voices, horizon, regime=None):  # ce era în memorie în clipa deciziei
        t = int(voices["ts"].max())
        vazut["funding"] = eng.store.query("SELECT COUNT(*) FROM funding WHERE ts = ?", (t + eng.bar_ms,))[0][0]
        vazut["inregistrari"] = eng.store.query("SELECT COUNT(*) FROM inregistrari WHERE ts = ?", (t,))[0][0]
        return decide(voices, horizon, regime)

    eng.brain.decide = spion
    eng.on_bar()
    eng.brain.decide = decide
    bara = int(eng.last_bar_ts)
    n = len(eng.tickers)
    assert vazut["funding"] == n, f"rata barei nu era în memorie la decizie: {vazut['funding']} din {n} piețe"
    assert vazut["inregistrari"] == 0, "spreadul barei de acum a intrat în mediana spreadurilor TRECUTE (cost la ieșire)"

    # 1) trăsăturile deciziei = trăsăturile pe care le vede antrenarea pentru aceeași bară
    dec = eng._cache["rows"].set_index("symbol")
    candles = eng.recent_candles()
    antr = eng.build_features(candles, with_target=True)
    antr = antr[antr["ts"] == bara].set_index("symbol")
    syms = sorted(set(dec.index) & set(antr.index))
    assert len(syms) == n, (len(syms), n)
    f_dec = dec.loc[syms, "fund"].to_numpy(float)
    f_antr = antr.loc[syms, "fund"].to_numpy(float)
    asteptat = np.array([0.0007 + sorted(eng.tickers).index(s) * 1e-5 for s in syms])
    assert np.allclose(f_antr, asteptat), "antrenarea nu vede rata cunoscută la închiderea barei"
    assert np.allclose(f_dec, f_antr, rtol=0, atol=1e-15), \
        f"decizia a văzut alt funding decât antrenarea: {f_dec[:3]} vs {f_antr[:3]} (rata de acum o oră)"
    for col in ("fund_z",) + tuple(c for c in features.FEATURES if c in dec.columns and c in antr.columns):
        a, b = dec.loc[syms, col].to_numpy(float), antr.loc[syms, col].to_numpy(float)
        same = (np.isnan(a) & np.isnan(b)) | (np.abs(a - b) <= 1e-12 * np.maximum(1.0, np.abs(b)))
        assert same.all(), f"trăsătura {col} diferă între decizie și antrenare"
    ok(f"decizia și antrenarea văd aceeași rată de funding pe {n} piețe (0,07%/oră, nu 0,01% de acum o oră); "
       f"toate cele {len(features.FEATURES)} trăsături identice")

    # 2) reluarea: aceleași date tăiate la bară dau exact vocile salvate în predictions la decizie
    rep = features.latest_rows(eng.build_features(candles[candles["ts"] <= bara], with_target=False))
    rep = rep.dropna(subset=["vol24"])
    rep = rep[rep["ts"] >= rep["ts"].max() - eng.bar_ms]
    eng.brain._ref = {}
    vo = eng.brain.voices(rep, {}, {}).set_index("symbol")
    p = eng.store.df("SELECT symbol, voice, signal FROM predictions WHERE ts = ?", (bara,))
    momente, identice = 0, 0
    for v in VOCI_PRET:
        salv = p[p["voice"] == v].set_index("symbol")["signal"].reindex(vo.index).fillna(0.0)
        d = (salv - vo[v]).abs()
        momente += len(d)
        identice += int((d < 1e-9).sum())
    assert momente >= n * len(VOCI_PRET) and identice == momente, f"reluarea: {identice} din {momente} identice"
    ok(f"reluarea barei: {identice} din {momente} predicții (piață × voce) identice cu cele salvate la decizie")

    # 3) bara următoare: rata ei se scrie o singură dată, înainte de decizie (repornirea nu o schimbă)
    ex.advance(1); eng.tick(); _funding(eng, 0.0003)
    eng.on_bar()
    t2 = int(eng.last_bar_ts)
    _funding(eng, 0.0009)                 # o decizie repetată în aceeași oră (știre, repornire) nu rescrie rata
    eng.on_bar()
    r = eng.store.query("SELECT MIN(rate), MAX(rate), COUNT(*) FROM funding WHERE ts = ?", (t2 + eng.bar_ms,))[0]
    assert r[2] == n and abs(r[0] - 0.0003) < 1e-12 and r[1] < 0.0009, r
    ok(f"rata barei următoare scrisă o dată ({r[2]} piețe), neschimbată de o decizie repetată în aceeași oră")


if __name__ == "__main__":
    try:
        test_reluare()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
