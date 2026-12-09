"""[AI] 05 — calitatea datelor (PLAN P0.5, cotații vechi): o piață fără nicio tranzacție în cele 6 ore (preț identic la
final) nu mai e notată ca „a scăzut”. Pe 6–7.12.2026: 1.146 din 33.998 de predicții evaluate (3,4%) aveau mișcarea
exact 0 (GBP, CHF, USDT pe toate barele; EUR, USDC, BIO, YFI...). Vocile SHORT primeau scor Brier bun gratis (0,210 față
de 0,272 la LONG), toate vocile păreau cu ~1,6 puncte mai slabe (ansamblu 47,0% în loc de 48,6%), iar detectorul
„piața s-a schimbat” vedea 46,2% greșeli în loc de 44,0%. Rulează: python tests/test_ai_05.py"""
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

TMP = tempfile.mkdtemp(prefix="pariuai_ai05_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402

from pariuai import config  # noqa: E402
from pariuai.brain import Brain, VOCE_RANG  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_000_400_000


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _creier(name):
    st = Store(os.path.join(TMP, f"{name}.db"))
    b = Brain(st, config.load)
    b._save = lambda: None
    return b, st


def _istoric(st, cu_piete_moarte: bool):
    """Șase bare evaluate pe 25 de piețe vii; opțional, 3 piețe fără tranzacții (mișcare exact 0) unde toate vocile
    spun SHORT, ca pe 7.12 (GBP, CHF, USDT)."""
    rng = np.random.default_rng(5)
    rows = []
    for k in range(6):
        ts = T0 + k * H
        for i in range(25):
            real = float(rng.normal(0, 0.02)) or 0.001
            for v in ("trend", "stiri", "ml"):
                s = float(np.sign(real) * 0.3) if v == "stiri" else float(rng.normal(0, 0.25))
                rows.append((ts, f"M{i:02d}/USD:USD", v, 6, s, None, 1.0, real, 1, -1))
            s_ens = float(rng.normal(0, 0.25))
            rows.append((ts, f"M{i:02d}/USD:USD", "ansamblu", 6, s_ens, 0.01 * s_ens, 1.0, real, 1, -1))
            rows.append((ts, f"M{i:02d}/USD:USD", VOCE_RANG, 6, -s_ens, -0.01 * s_ens, 1.0, real, 1, -1))
        if cu_piete_moarte:
            for m in ("GBP/USD:USD", "CHF/USD:USD", "USDT/USD:USD"):
                for v in ("trend", "stiri", "ml"):
                    rows.append((ts, m, v, 6, -0.3, None, 1.0, 0.0, 1, -1))
                rows.append((ts, m, "ansamblu", 6, -0.3, -0.004, 1.0, 0.0, 1, -1))
                rows.append((ts, m, VOCE_RANG, 6, -0.3, -0.004, 1.0, 0.0, 1, -1))
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, "
                   "regime) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


def _invata(tag, moarte):
    b, st = _creier(tag)
    n = _istoric(st, moarte)
    b.learn_from_outcomes({}, H)
    umbra = b.compara_umbra(T0 + 20 * H)
    return b, n, umbra


def test_fara_verdict_in_invatare():
    vii, n1, u1 = _invata("vii", False)
    cu, n2, u2 = _invata("cu_moarte", True)
    assert n2 > n1
    for k in vii.S:  # scorul Brier al fiecărei voci: piețele moarte nu mai dau „nimerit” gratis vocilor SHORT
        assert abs(vii.S[k] - cu.S[k]) < 1e-12, (k, vii.S[k], cu.S[k])
    assert all(abs(vii.weights[v] - cu.weights[v]) < 1e-12 for v in vii.weights), (vii.weights, cu.weights)
    assert abs(vii.calib - cu.calib) < 1e-12, (vii.calib, cu.calib)
    assert vii.hit_rate == cu.hit_rate, (vii.hit_rate, cu.hit_rate)
    assert abs(vii.ph["mean"] - cu.ph["mean"]) < 1e-12 and vii.ph["n"] == cu.ph["n"], (vii.ph, cu.ph)
    for v in ("acum", "rang"):
        assert u1[v]["nimerit_pct"] == u2[v]["nimerit_pct"], (u1, u2)
    ok(f"3 piețe fără tranzacții × 6 bare: Brier trend {cu.S[('trend', 'toate')]:.4f}, calibrarea mărimii "
       f"{cu.calib:.3f}, nimerit {cu.hit_rate:.3f}, detector {cu.ph['mean']:.3f} — identice cu fără ele")


def test_raport_fara_verdict():
    cu, n2, _ = _invata("raport", True)
    fv = cu.status()["fara_verdict"]
    egal = 6 * 3 * 5  # 6 bare × 3 piețe × (3 voci + ansamblu + umbră)
    assert fv["predictii_7_zile"] == n2 and fv["fara_verdict"] == egal, fv
    assert abs(fv["pct"] - round(100 * egal / n2, 2)) < 1e-9, fv
    ok(f"panoul AI arată predicțiile fără verdict: {fv['fara_verdict']} din {fv['predictii_7_zile']} ({fv['pct']}%)")


if __name__ == "__main__":
    try:
        test_fara_verdict_in_invatare()
        test_raport_fara_verdict()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
