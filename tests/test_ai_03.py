"""[AI] 03 — diferențele dintre piețe: umbra „rang” (protocol A5 „trendul comun separat de diferențele dintre monede”;
B02/B04). Calibrarea izotonică pune 50–90% dintre piețe pe aceeași treaptă (7.12.2026: trend -0,1818 pe 75% din piețe),
deci vocea spune același lucru despre toate. Umbra păstrează ordinea brută: nivelul comun al barei + κ × rangul între
piețe. Pe 4 luni nevăzute ansamblul ordonează mai bine piețele (IC pe bară +0,094 → +0,117); pe cele 6 bare reale
verificate după reantrenare +0,034 → +0,075. Deciziile, consensul și pozițiile de studiu rămân neschimbate (umbra doar
se măsoară). Rulează: python tests/test_ai_03.py"""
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

TMP = tempfile.mkdtemp(prefix="pariuai_ai03_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import brain as brain_mod  # noqa: E402
from pariuai import config  # noqa: E402
from pariuai.brain import Brain, VOCI, to_signal  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.features import FEATURES  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
PRET = ("trend", "revenire", "relatii", "maestri", "ml")
COL = {"trend": "ema200_d", "revenire": "rsi14", "relatii": "ll_sum", "maestri": "ema200_d", "ml": "ema200_d"}


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


class ModelFals:
    """Un expert care ordonează piețele după o singură trăsătură (probabilitate brută între 0,30 și 0,70)."""
    def __init__(self, col):
        self.col = col

    def predict_proba(self, X):
        v = np.asarray(X[self.col], float)
        p = 0.30 + 0.40 * v
        return np.column_stack([1 - p, p])


class TreaptaUnica:
    """Calibrarea în trepte în cazul extrem: orice probabilitate brută cade pe aceeași treaptă (0,4636)."""
    def predict(self, p):
        return np.full(len(np.asarray(p)), 0.4636)


def _creier(name):
    st = Store(os.path.join(TMP, f"{name}.db"))
    b = Brain(st, config.load)
    b._save = lambda: None  # creierul fals nu se scrie pe disc (motorul din test_motor își antrenează creierul lui)
    b.models = {n: ModelFals(COL[n]) for n in PRET}
    b.calibrators = {n: TreaptaUnica() for n in PRET}
    b.reg = None
    return b, st


def _randuri(n=30, ts=1_796_000_000_000, seed=1):
    rng = np.random.default_rng(seed)
    d = {c: np.zeros(n, np.float32) for c in FEATURES}
    d.update({"symbol": [f"M{i:02d}/USD:USD" for i in range(n)], "ts": ts, "c": 1.0 + rng.random(n),
              "vol24": 0.01, "atr_pct": 0.01, "clasa": "crypto"})
    df = pd.DataFrame(d)
    ordine = rng.permutation(np.linspace(0.0, 1.0, n)).astype(np.float32)
    for c in sorted(set(COL.values())):  # aceeași ordine pentru toți experții: piața de sus e fără ambiguitate
        df[c] = ordine
    return df


def test_treapta():
    b, _ = _creier("treapta")
    rows = _randuri()
    v = b.voices(rows, {}, {})
    # vocea de azi: aceeași valoare pe toate piețele (asta e problema), iar umbra păstrează ordinea brută
    assert v["trend"].nunique() == 1 and abs(v["trend"].iloc[0] - to_signal(0.4636)) < 1e-9
    assert "trend_rang" in v.columns, "lipsește umbra „rang” a vocilor de preț"
    for n in PRET:
        r = v[n + "_rang"].to_numpy()
        raw = rows[COL[n]].to_numpy()
        assert np.all(np.diff(r[np.argsort(raw)]) > 0), n  # strict crescător după probabilitatea brută
        assert abs(np.median(r) - to_signal(0.4636)) < 0.02, (n, np.median(r))  # nivelul comun rămâne cel calibrat
    d = b.decide(v, 6, None)
    # decizia de azi nu se schimbă: toate vocile de preț egale -> semnal identic pe toate piețele, consens 5
    assert np.allclose(d["semnal"], to_signal(0.4636)) and (d["consens"] == 5).all(), d[["semnal", "consens"]].head()
    assert d["semnal_rang"].nunique() == len(d)
    top = d.loc[d["semnal_rang"].idxmax(), "symbol"]
    assert top == rows.loc[rows["ema200_d"].idxmax(), "symbol"], top
    k = b.kappa.get("ml", brain_mod.KAPPA_IMPLICIT["ml"])
    assert abs((d["semnal_rang"].max() - d["semnal_rang"].min()) - 0) > 0.1, d["semnal_rang"].describe()
    ok(f"treaptă unică: vocea de azi e aceeași pe toate cele {len(d)} de piețe, umbra le ordonează strict după "
       f"probabilitatea brută (κ ml {k:.3f}); semnalul și consensul deciziei rămân neschimbate")


def test_referinta_barei():
    b, _ = _creier("ref")
    rows = _randuri(n=30, ts=1_796_000_000_000)
    full = b.voices(rows, {}, {}).set_index("symbol")
    sub = rows.iloc[[3, 11, 27]]
    part = b.voices(sub, {}, {}).set_index("symbol")
    for n in PRET:
        assert np.allclose(part[n + "_rang"], full.loc[part.index, n + "_rang"]), n
    # altă bară, fără decizie completă: nu există referință -> umbra = vocea (nu inventează un rang din 3 piețe)
    alt = rows.iloc[[1, 2, 4]].assign(ts=1_796_000_000_000 + H)
    v = b.voices(alt, {}, {})
    assert np.allclose(v["trend_rang"], v["trend"]), v[["trend", "trend_rang"]]
    x = brain_mod.rang_centrat([1, 2, 3, 3], [1, 2, 3, 3])
    assert np.allclose(x, [-0.375, -0.125, 0.25, 0.25]), x
    ok("reacția rapidă la știri (3 piețe) folosește rangul față de toate piețele barei; fără referință, umbra = vocea")


def test_kappa():
    rng = np.random.default_rng(7)
    nb, nm = 300, 60
    ts = np.repeat(np.arange(nb) * H, nm)
    p = rng.random(nb * nm)
    rel = pd.Series(p).groupby(ts).rank(pct=True).to_numpy() - 0.5
    y = (rng.random(nb * nm) < 0.45 + 0.12 * rel).astype(float)
    k = brain_mod.kappa_din_oof(p, y, ts)
    assert 0.08 < k < 0.16, k
    y0 = (rng.random(nb * nm) < 0.45).astype(float)
    k0 = brain_mod.kappa_din_oof(p, y0, ts)
    assert 0.0 <= k0 < 0.04, k0
    assert np.isnan(brain_mod.kappa_din_oof(p[:500], y[:500], ts[:500]))
    ok(f"κ măsurat pe predicții nevăzute: 0,12 adevărat -> {k:.3f}; fără legătură -> {k0:.3f}; prea puține date -> lipsă")


def test_umbra_masurata():
    b, st = _creier("umbra")
    rng = np.random.default_rng(3)
    rows_db = []
    for t in range(12):
        ts = 1_796_000_000_000 + t * H
        real = rng.normal(0, 0.01, 40)
        for i in range(40):
            rows_db.append((ts, f"M{i}", "ansamblu", 6, float(-0.2 + rng.normal(0, 0.01)), 0.0, 1.0, float(real[i]), 1, -1))
            rows_db.append((ts, f"M{i}", brain_mod.VOCE_RANG, 6, float(real[i] * 10 + rng.normal(0, 0.02)), 0.0, 1.0,
                            float(real[i]), 1, -1))
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, regime) "
                   "VALUES (?,?,?,?,?,?,?,?,?,?)", rows_db)
    u = b.compara_umbra(1_796_000_000_000 + 12 * H)
    assert u["rang"]["bare"] == 12 and u["rang"]["ic"] > 0.5 and abs(u["acum"]["ic"]) < 0.3, u
    # jurnalul: umbra se salvează lângă ansamblu și se verifică la fel, dar nu intră în ponderile vocilor
    v = b.voices(_randuri(), {}, {})
    d = b.decide(v, 6, None)
    b.log_predictions(v, d, 6, None)
    n = st.query("SELECT COUNT(*) FROM predictions WHERE voice=? AND evaluated=0", (brain_mod.VOCE_RANG,))[0][0]
    assert n == len(d), (n, len(d))
    w0 = dict(b.weights)
    b.learn_from_outcomes({}, H)
    assert set(b.weights) == set(VOCI) and brain_mod.VOCE_RANG not in b.weights and b.weights == w0
    ok(f"umbra măsurată live: IC pe bară acum {u['acum']['ic']:+.2f} vs rang {u['rang']['ic']:+.2f} pe 12 bare; "
       f"{n} predicții „ansamblu_rang” salvate, ponderile vocilor neatinse")


def _engine():
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15, "pornit": True,
                 "mod": "simulare", "notificari": False, "acoperire_btc": False})
    ex = SyntheticExchange(n_crypto=22, n_stocks=2, bars=1300, seed=11)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "ai03.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name("sim_ai03.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name("stare_ai03.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name("lab_ai03.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    return eng, ex


def test_motor():
    eng, ex = _engine()
    eng.train("(test)")  # creier antrenat pe piețele sintetice: κ se măsoară la antrenare, din predicțiile nevăzute
    assert eng.brain.models, "antrenarea pe datele sintetice nu a produs experți"
    eng.tick()
    for _ in range(2):
        ex.advance(1); eng.tick(); eng.on_bar()
    dec = eng.decisions
    assert dec is not None and len(dec) >= 20, len(dec)
    assert "semnal_rang" in dec.columns and dec["semnal_rang"].notna().all()
    k = {x: eng.brain.kappa.get(x) for x in PRET if x in eng.brain.models}
    assert k and all(v is not None and 0.0 <= v <= brain_mod.KAPPA_MAX for v in k.values()), eng.brain.kappa
    if max(k.values()) == 0.0:  # piețe sintetice aleatoare: nicio ordine reală între ele -> umbra nu inventează una
        rec = dec[dec["ts"] == dec["ts"].max()]
        assert rec["semnal_rang"].round(9).nunique() == 1, rec["semnal_rang"].describe()
    n = eng.store.query("SELECT COUNT(*) FROM predictions WHERE voice=?", (brain_mod.VOCE_RANG,))[0][0]
    assert n >= len(dec), (n, len(dec))
    snap = eng.snapshot()
    opp = snap.get("oportunitati") or next((v for v in snap.values() if isinstance(v, list) and v and
                                            isinstance(v[0], dict) and "e_net_pb" in v[0]), [])
    assert opp and "semnal_rang" in opp[0], list(snap)[:20]
    stt = eng.brain.status()
    assert "umbra_rang" in stt and set(stt["umbra_rang"]["kappa"]) == set(PRET), stt.get("umbra_rang")
    assert all(0.0 <= k <= brain_mod.KAPPA_MAX for k in stt["umbra_rang"]["kappa"].values()), stt["umbra_rang"]
    ok(f"motorul: {len(dec)} decizii cu semnal_rang, {n} predicții „ansamblu_rang” de verificat, κ măsurat la "
       f"antrenare {stt['umbra_rang']['kappa']}, umbra apare în panou")


if __name__ == "__main__":
    try:
        test_treapta()
        test_referinta_barei()
        test_kappa()
        test_umbra_masurata()
        test_motor()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
