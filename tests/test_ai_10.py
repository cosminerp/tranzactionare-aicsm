import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[AI] 10 — reluarea deciziei complete (protocol, „De verificat astăzi”: „rejocarea acelorași date trunchiate la ora t
trebuie să producă exact decizia salvată la t”).
Pe 8.12.2026: vocile fiecărei bare se salvau (reluarea lor: 100 din 100), dar nu și ponderile cu care s-a făcut media.
Ponderile se mișcă după fiecare rezultat, deci ansamblul unei bare trecute nu se mai putea reface: pe 35 de bare live,
0 din 100 de momente identice, abatere până la 0,065. Acum ponderile de decizie ale barei se salvează în
`ponderi_decizie`, iar reluarea reface exact ansamblul salvat.
Rulează: python tests/test_ai_10.py"""
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

TMP = tempfile.mkdtemp(prefix="pariuai_ai10_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import brain as B  # noqa: E402
from pariuai import config  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
TS = 1_796_600_000_000
H = 3_600_000


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _voci(n=40, ts=TS, seed=3):
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({"symbol": [f"M{i}/USD:USD" for i in range(n)], "ts": ts, "c": 1.0 + rng.random(n),
                      "vol24": 0.01 + 0.01 * rng.random(n), "atr_pct": 0.01, "clasa": "crypto", "mag": 1.0})
    for v in ("trend", "revenire", "relatii", "maestri", "ml"):
        d[v] = np.round(rng.uniform(-0.6, 0.6, n), 6)
        d[v + "_rang"] = d[v]
    d["stiri"] = np.where(np.arange(n) % 3 == 0, rng.uniform(-0.5, 0.5, n), 0.0)  # tace pe 2/3 din piețe
    d["kronos"] = np.where(np.arange(n) < 10, rng.uniform(-0.4, 0.4, n), 0.0)    # doar pe primele 10
    d["istoric"] = 0.3                                                            # fără vot orar
    return d


def _creier(st):
    b = B.Brain(st, config.load)
    raw = {"trend": 0.16, "revenire": 0.09, "relatii": 0.14, "stiri": 0.12, "maestri": 0.11, "ml": 0.18,
           "kronos": 0.10, "istoric": 0.10}
    b.weights = {v: raw[v] / sum(raw.values()) for v in B.VOCI}
    b.weights_regime = {2: {v: (0.3 if v == "ml" else 0.1) for v in B.VOCI}}
    return b


def _salvat(st, ts=TS):
    p = st.df("SELECT symbol, signal FROM predictions WHERE ts=? AND voice='ansamblu' ORDER BY id", (ts,))
    return p.drop_duplicates("symbol").set_index("symbol")["signal"]


def test_ponderi_salvate_si_reluare_exacta():
    st = Store(os.path.join(TMP, "a.db"))
    b = _creier(st)
    assert hasattr(b, "reia_ansamblu"), "decizia completă nu se poate relua: ponderile barei nu se salvează"
    v = _voci()
    d = b.decide(v, 6, regime=2)
    b.log_predictions(v, d, 6, regime=2)
    rows = st.query("SELECT ts, regim, ponderi, jumatate FROM ponderi_decizie")
    assert len(rows) == 1 and rows[0][0] == TS and rows[0][1] == 2, rows
    r = b.reia_ansamblu(TS)
    assert r["piete"] == len(v) and r["identice"] == len(v) and r["abatere_max"] == 0.0, r
    # ponderile se mișcă după rezultate: reluarea folosește ponderile de ATUNCI, nu pe cele de acum
    b.weights = {x: 1.0 / len(B.VOCI) for x in B.VOCI}
    b.weights_regime = {}
    acum = b.decide(v, 6, regime=2).set_index("symbol")["semnal"]
    salvat = _salvat(st)
    assert (acum.reindex(salvat.index) - salvat).abs().max() > 1e-3, "testul trebuie să schimbe ponderile"
    r2 = b.reia_ansamblu(TS)
    assert r2["identice"] == len(v) and r2["abatere_max"] == 0.0, r2
    ok("ponderile barei se salvează; reluarea reface exact ansamblul salvat, și după ce ponderile s-au schimbat")


def test_in_dificultate_si_prima_copie():
    st = Store(os.path.join(TMP, "b.db"))
    b = _creier(st)
    b.struggling = True  # semnalul se înjumătățește: reluarea trebuie să știe
    v = _voci(seed=5)
    d = b.decide(v, 6, regime=None)
    b.log_predictions(v, d, 6, regime=None)
    r = b.reia_ansamblu(TS)
    assert r["identice"] == len(v), r
    # aceeași bară decisă din nou (repornire), cu alte ponderi: nu se scrie a doua oară, prima copie rămâne
    b.struggling = False
    b.weights = {x: 1.0 / len(B.VOCI) for x in B.VOCI}
    d2 = b.decide(v, 6, regime=None)
    b.log_predictions(v, d2, 6, regime=None)
    assert st.query("SELECT COUNT(*) FROM ponderi_decizie")[0][0] == 1
    assert st.query("SELECT jumatate, regim FROM ponderi_decizie WHERE ts=?", (TS,))[0] == (1, -1)
    r2 = b.reia_ansamblu(TS)
    assert r2["identice"] == len(v) and r2["abatere_max"] == 0.0, r2
    # o recalculare parțială (știre pe 3 piețe) nu înlocuiește ponderile barei
    b.decide(v.head(3), 6, regime=None)
    assert b._ponderi_bara["ts"] == TS and len(st.query("SELECT ts FROM ponderi_decizie")) == 1
    ok("„în dificultate” (semnal la jumătate) se reia exact; prima copie a barei rămâne; o știre pe 3 piețe nu o schimbă")


def test_decizia_neschimbata_si_verificarea_orara():
    st = Store(os.path.join(TMP, "c.db"))
    b = _creier(st)
    v = _voci(seed=9)
    d = b.decide(v, 6, regime=2).set_index("symbol")
    # aceeași formulă ca înainte: media ponderată, vocile care tac (0) nu intră, „15 ani” are pondere 0
    w = b.current_weights(2)
    num = sum(v[x] * w[x] * ((v[x] != 0) if x in B.TAC_LA_ZERO else 1) for x in B.VOCI)
    den = sum(w[x] * ((v[x] != 0) if x in B.TAC_LA_ZERO else 1) for x in B.VOCI)
    asteptat = (num / den).clip(-1, 1)
    asteptat.index = v["symbol"]
    assert np.allclose(d["semnal"].reindex(asteptat.index), asteptat, atol=1e-12), "decizia nu are voie să se schimbe"
    b.log_predictions(v, d.reset_index(), 6, regime=2)
    v2 = _voci(seed=11, ts=TS + H)
    b.log_predictions(v2, b.decide(v2, 6, regime=2), 6, regime=2)
    closes = {s: (TS + 7 * H, {TS + 6 * H: 1.1, TS + 7 * H: 1.2}) for s in v["symbol"]}
    b.learn_from_outcomes(closes, H)
    rel = b.status(2)["reluare_decizie"]
    assert rel["bare"] == 2 and rel["piete"] == 80 and rel["identice"] == 80 and rel["abatere_max"] == 0.0, rel
    ok("decizia rămâne aceeași; verificarea orară reia ultimele bare salvate (80 din 80 identice) și apare în status")


if __name__ == "__main__":
    test_ponderi_salvate_si_reluare_exacta()
    test_in_dificultate_si_prima_copie()
    test_decizia_neschimbata_si_verificarea_orara()
    print(f"TOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
