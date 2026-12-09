import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[AI] 09 — studiul pe 15 ani nu mai votează în decizia orară (protocol C.4), dar rămâne în umbră.
Pe 8.12.2026: vocea „15 ani” prezice direcția pe 5 zile (AUC 0,505 pe ani nevăzuți), dă aceeași valoare pe ~80% din
piețe și, live, e opusă vocilor de preț (Spearman -0,70 cu trend). Intra în medie cu aceeași pondere ca orice expert.
Acum: pondere 0 în medie și în consens; se calculează, se salvează și se verifică după 6 ore ca înainte.
Rulează: python tests/test_ai_09.py"""
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

TMP = tempfile.mkdtemp(prefix="pariuai_ai09_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import brain as B  # noqa: E402
from pariuai import config  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
TS = 1_796_600_000_000


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _voci(n=30, pret=-0.30, istoric=1.0, stiri=0.0):
    d = pd.DataFrame({"symbol": [f"M{i}/USD:USD" for i in range(n)], "ts": TS, "c": 1.0, "vol24": 0.01,
                      "atr_pct": 0.01, "clasa": "crypto", "mag": 1.0})
    for v in ("trend", "revenire", "relatii", "maestri", "ml"):
        d[v] = pret
        d[v + "_rang"] = pret
    d["stiri"] = stiri
    d["kronos"] = 0.0
    d["istoric"] = istoric
    return d


def _creier(st):
    b = B.Brain(st, config.load)
    b.weights = {v: (0.20 if v == "istoric" else 0.80 / (len(B.VOCI) - 1)) for v in B.VOCI}
    b.weights_regime = {2: {v: 1.0 / len(B.VOCI) for v in B.VOCI}}
    return b


def test_istoric_nu_intra_in_medie_si_consens():
    st = Store(os.path.join(TMP, "a.db"))
    b = _creier(st)
    d = b.decide(_voci(), 6, regime=2)
    # cu vot: (5 × -0,30 + 1,00) / 6 = -0,083 (vocea pe 5 zile tăia aproape tot semnalul vocilor de preț)
    assert np.allclose(d["semnal"], -0.30), f"vocea „15 ani” încă intră în medie: semnal {d['semnal'].iloc[0]:+.3f} în loc de -0,300"
    assert (d["consens"] == 5).all(), d["consens"].unique()
    assert np.allclose(d["semnal_rang"], -0.30), "umbra „rang” folosește aceleași ponderi"
    # când e de acord, nici nu adaugă un vot în plus la consens
    d2 = b.decide(_voci(pret=-0.30, istoric=-1.0), 6, regime=2)
    assert np.allclose(d2["semnal"], -0.30) and (d2["consens"] == 5).all()
    # știrile votează în continuare
    d3 = b.decide(_voci(pret=-0.30, istoric=1.0, stiri=0.30), 6, regime=2)
    assert np.allclose(d3["semnal"], (5 * -0.30 + 0.30) / 6), d3["semnal"].iloc[0]
    ok("„15 ani” nu mai intră în medie și nici în consens; știrile și vocile de preț votează ca înainte")


def test_ponderi_de_decizie_si_ponderea_invatata():
    st = Store(os.path.join(TMP, "b.db"))
    b = _creier(st)
    for rg in (None, 2):
        w = b.current_weights(rg)
        assert w["istoric"] == 0.0, w
        assert abs(sum(w.values()) - 1.0) < 1e-12, w
    w = b.current_weights(None)
    assert abs(w["trend"] - w["ml"]) < 1e-12 and abs(w["trend"] - 1.0 / (len(B.VOCI) - 1)) < 1e-12, w
    assert b.weights["istoric"] == 0.20, "ponderea învățată din rezultate trebuie păstrată (se poate reactiva)"
    s = b.status()
    assert s["ponderi"]["istoric"] == 0.0 and "istoric" in s["fara_vot_orar"], s.get("fara_vot_orar")
    assert s["fara_vot_orar"]["istoric"]["pondere_invatata"] == 0.2
    ok("ponderile de decizie: „15 ani” 0, restul renormalizate; ponderea învățată rămâne și se vede în status")


def test_umbra_se_salveaza_si_se_invata():
    st = Store(os.path.join(TMP, "c.db"))
    b = _creier(st)
    v = _voci()
    d = b.decide(v, 6, regime=2)
    b.log_predictions(v, d, 6, regime=2)
    n = st.query("SELECT COUNT(*) FROM predictions WHERE voice='istoric' AND ts=?", (TS,))[0][0]
    assert n == len(v), f"vocea „15 ani” trebuie salvată în continuare (umbră): {n} rânduri"
    later = {s: (TS + 6 * 3_600_000, {TS + 6 * 3_600_000: 1.01}) for s in v["symbol"]}  # a crescut: „15 ani” a avut dreptate
    b.learn_from_outcomes(later, 3_600_000)
    sc = b.S.get(("istoric", "toate"))
    assert sc is not None and sc < 0.25, f"rezultatul vocii „15 ani” trebuie învățat în continuare: {sc}"
    assert b.current_weights(2)["istoric"] == 0.0
    ok("„15 ani” se salvează, se verifică după 6 ore și își învață scorul, fără să voteze")


if __name__ == "__main__":
    test_istoric_nu_intra_in_medie_si_consens()
    test_ponderi_de_decizie_si_ponderea_invatata()
    test_umbra_se_salveaza_si_se_invata()
    print(f"TOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
