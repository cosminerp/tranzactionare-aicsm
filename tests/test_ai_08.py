import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[AI] 08 — o trăsătură nouă nu mai șterge ce au învățat vocile din rezultatele live.
Pe 8.12.2026: creier.pkl se ignora întreg la orice schimbare a trăsăturilor sau a experților (semnătura), deci odată cu
modelele se pierdeau ponderile vocilor, scorurile Brier pe regim, calibrarea mărimii și ultima predicție învățată.
Acum modelele se reantrenează (nu se folosesc greșit), iar starea învățată din rezultate rămâne.
Rulează: python tests/test_ai_08.py"""
import os
import pickle
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_ai08_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import brain as B  # noqa: E402
from pariuai import config  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _creier_salvat(st):
    b = B.Brain(st, config.load)
    b.models = {"ml": "model-vechi"}
    b.calibrators = {"ml": "calibrare-veche"}
    b.kappa = {"ml": 0.2}
    b.ood_q = {"r1": (-1.0, 1.0)}
    b.S = {("ml", -1): 0.2391, ("stiri", 2): 0.2311}
    b.weights_regime = {2: {v: 1.0 / len(B.VOCI) for v in B.VOCI}}
    b.weights = {v: (0.30 if v == "stiri" else 0.10) for v in B.VOCI}
    b.calib = 0.36
    b._last_eval_id = 45_746
    b.version = 2
    b.last_train = 1_796_640_000.0
    b._save()
    return b


def test_semnatura_noua_pastreaza_invatarea():
    st = Store(os.path.join(TMP, "a.db"))
    vechi = _creier_salvat(st)
    exp = {n: list(c) for n, c in B.EXPERTI.items()}
    B.EXPERTI["ml"] = list(B.EXPERTI["ml"]) + ["trasatura_noua"]
    try:
        b = B.Brain(st, config.load)
    finally:
        B.EXPERTI.clear(); B.EXPERTI.update(exp)
    assert not b.models and not b.calibrators and not b.kappa and b.ood_q is None, \
        "modelele antrenate pe alte trăsături nu au voie să fie folosite"
    assert b.last_train == 0, "fără modele, aplicația trebuie să se reantreneze la pornire"
    assert b.S == vechi.S, f"scorurile Brier ale vocilor s-au pierdut: {b.S}"
    assert b._last_eval_id == 45_746, f"ultima predicție învățată s-a pierdut ({b._last_eval_id}): aceleași rezultate s-ar învăța de două ori"
    assert abs(b.calib - 0.36) < 1e-12 and b.weights_regime == vechi.weights_regime and b.version == 2
    assert abs(b.weights["stiri"] - 0.30 / (0.30 + 0.10 * (len(B.VOCI) - 1))) < 1e-12, b.weights
    assert abs(sum(b.weights.values()) - 1.0) < 1e-9 and set(b.weights) == set(B.VOCI)
    assert b.stare_pastrata is True
    ok("trăsătură nouă: modelele se reantrenează, ponderile, scorurile Brier, calibrarea și ultima predicție rămân")


def test_aceeasi_semnatura_incarca_tot():
    st = Store(os.path.join(TMP, "b.db"))
    _creier_salvat(st)
    b = B.Brain(st, config.load)
    assert b.models == {"ml": "model-vechi"} and b.kappa == {"ml": 0.2} and b.last_train == 1_796_640_000.0
    assert b._last_eval_id == 45_746 and b.stare_pastrata is False
    ok("aceleași trăsături: se încarcă tot, ca înainte")


def test_format_vechi_fara_modele():
    st = Store(os.path.join(TMP, "c.db"))
    (Path(TMP) / "creier.pkl").write_bytes(pickle.dumps({"S": {("ml", -1): 0.1}, "_last_eval_id": 9}))
    b = B.Brain(st, config.load)
    assert not b.models and b.S == {} and b._last_eval_id == 0
    ok("format fără modele: pornește de la zero, ca înainte")


def test_nu_reinvata_aceleasi_rezultate():
    st = Store(os.path.join(TMP, "d.db"))
    _creier_salvat(st)
    st.executemany("INSERT INTO predictions (id, ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, regime) "
                   "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                   [(i, 1_796_000_000_000, f"M{i}/USD:USD", "ml", 6, 0.5, 0.01, 1.0, 0.02, 1, -1) for i in range(1, 50)])
    exp = {n: list(c) for n, c in B.EXPERTI.items()}
    B.EXPERTI["ml"] = list(B.EXPERTI["ml"]) + ["trasatura_noua"]
    try:
        b = B.Brain(st, config.load)
    finally:
        B.EXPERTI.clear(); B.EXPERTI.update(exp)
    inainte = dict(b.S)
    b.learn_from_outcomes({}, 3_600_000)
    assert b.S == inainte, "predicțiile deja învățate au fost învățate a doua oară"
    ok("după o trăsătură nouă, predicțiile deja învățate nu se mai învață o dată")


if __name__ == "__main__":
    test_semnatura_noua_pastreaza_invatarea()
    test_aceeasi_semnatura_incarca_tot()
    test_format_vechi_fara_modele()
    test_nu_reinvata_aceleasi_rezultate()
    print(f"TOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
