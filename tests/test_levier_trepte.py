"""Treptele de levier peste 3x (cererea lui Cosmin, 19.12.2026): urcă numai cu avantaj VALIDAT, numai în profilul de simulare,
nu trec de plafonul setat / al pieței / al stopului; fără plafon cerut, comportarea veche (cel mult 3x) rămâne neschimbată."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
_loc = tempfile.mkdtemp()
os.environ.update(PARIUAI_DATA=_loc, AITRADING_LUCRU=_loc)
os.environ.setdefault("EWT_SIMULARE", "1")
from pariuai.levier_m32 import decizie, TREPTE, PLAFON_REAL  # noqa: E402
from pariuai import config  # noqa: E402


def lev(avantaj, cost=20, stop=.02, limita=10, validat=True, frana=False, confirmat=True, plafon=10):
    return decizie(avantaj, cost, stop, limita, validat, frana, confirmat, plafon)["levier"]


def main():
    # 1. fără plafon cerut: exact ca înainte, cel mult 3x, oricât de mare ar fi avantajul
    assert PLAFON_REAL == 3
    for av in (1, 15, 20, 200, 2000):
        for validat in (True, False):
            vechi = decizie(av, 20, .02, 10, validat, False, True)
            assert vechi["levier"] <= 3, vechi
    assert decizie(200, 20, .02, 10, True, False, True)["levier"] == 3

    # 2. treptele: 1x sub un sfert din cost, 2x până la cost, apoi 3 / 5 / 7 / 10 după cât de mare e avantajul validat față de cost
    assert lev(4) == 1                      # 0,2 × costul
    assert lev(15) == 2                     # 0,75 × costul
    assert lev(20) == 3                     # 1 × costul
    assert lev(29) == 3
    assert lev(30) == 5                     # 1,5 ×
    assert lev(40) == 7                     # 2 ×
    assert lev(59) == 7
    assert lev(60) == 10                    # 3 ×
    assert lev(5000) == 10                  # niciodată peste ultima treaptă
    assert [l for _, l in TREPTE] == [3, 5, 7, 10]
    prev = 0
    for av in range(1, 400):                # levierul nu scade când avantajul crește
        acum = lev(av)
        assert acum >= prev, (av, acum, prev)
        prev = acum

    # 3. fără dovadă independentă nu se trece de 2x, oricât de „puternic” ar fi semnalul
    assert lev(5000, validat=False) == 2
    # pierderi recente pe același sens sau date neconfirmate: 1x
    assert lev(5000, frana=True) == 1
    assert lev(5000, confirmat=False) == 1

    # 4. plafoanele: cel setat de proprietar, cel al pieței (limita), cel al stopului (un stop nu mănâncă peste un sfert din marjă)
    assert lev(5000, plafon=5) == 5
    assert lev(5000, limita=7) == 7
    assert lev(5000, limita=6) == 5         # 6x nu e treaptă: coboară la 5x
    assert lev(5000, limita=4) == 3
    assert lev(5000, limita=2) == 2
    assert lev(5000, stop=.05) == 5         # 0,25 / 0,05 = 5
    assert lev(5000, stop=.04) == 5         # 6 → treapta de 5
    assert lev(5000, stop=.10) == 2
    assert lev(5000, stop=.20) == 1
    assert decizie(5000, 20, .30, 10, True, False, True, 10) is None     # stop atât de larg încât nici 1x nu încape
    assert decizie(50, 20, .02, 10, True, False, True, 0) is None
    assert decizie(50, 20, .02, 10, True, False, True, float("nan")) is None

    # 5. mărimea crește cu treapta numai după validare
    assert decizie(60, 20, .02, 10, True, False, True, 10)["scara"] == 5
    assert decizie(60, 20, .02, 10, False, False, True, 10)["scara"] == .5

    # 6. profilul de test acceptă până la 10x; plafonul pentru bani reali rămâne 3x
    assert (config.LEVIER_MAX_SIMULARE, config.LEVIER_MAX_REAL) == (10, 3)
    if config.DOAR_SIMULARE:
        d = dict(config.DEFAULTS, levier_global=10, levier_piete={"X": 10, "Y": 2})
        config.limiteaza(d)
        assert d["levier_global"] == 10 and d["levier_piete"] == {"X": 10, "Y": 2} and d["mod"] == "simulare"
        d = dict(config.DEFAULTS, levier_global=50, levier_piete={})
        config.limiteaza(d)
        assert d["levier_global"] == 10
    print("OK test_levier_trepte")


if __name__ == "__main__":
    main()
