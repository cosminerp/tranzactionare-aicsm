"""M35: direcția se consideră dovedită numai când semnalul bate regula „mereu același sens” pe rezultate cunoscute."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import dovada_directie as dd  # noqa: E402
from pariuai.portofoliu_m15 import sens_echilibrat  # noqa: E402

ORA = 3_600_000
OR = 6 * ORA


def piata(semnal, zile=8, piete=30, samanta=1, trend=None):
    """Prețuri la fiecare oră; semnal(ora, i, randament_viitor) → semnalul predicției."""
    rnd = random.Random(samanta)
    pret = [[100.0] for _ in range(piete)]
    ore = zile * 24
    for h in range(ore + 6):
        comun = (trend(h) if trend else 0.0) + rnd.gauss(0, 0.004)
        for i in range(piete):
            pret[i].append(pret[i][-1] * (1 + comun + rnd.gauss(0, 0.004)))
    rows = []
    for h in range(ore + 6):
        for i in range(piete):
            viitor = pret[i][h + 6] / pret[i][h] - 1 if h + 6 < len(pret[i]) else 0.0
            rows.append((h * ORA, f"P{i}", pret[i][h], semnal(h, i, viitor)))
    return rows


def main():
    # 1. mereu „scade” pe o piață care scade: precizie mare, dar egală cu regula constantă → nedovedit
    m = dd.masoara(piata(lambda h, i, v: -0.1, trend=lambda h: -0.001), OR)
    assert m["blocuri"] >= dd.MIN_BLOCURI and m["corect_pct"] > 55, m
    assert m["corect_pct"] == m["constant_pct"] and not m["dovedit"], m
    assert m["short_pct"] == 100.0, m
    # 2. mereu „scade” când piața urcă jumătate din timp: nedovedit
    m = dd.masoara(piata(lambda h, i, v: -0.1, trend=lambda h: 0.001 if (h // 48) % 2 else -0.001), OR)
    assert not m["dovedit"], m
    # 3. un semnal care chiar vede viitorul (cu zgomot), și la urcare, și la scădere → dovedit
    rnd = random.Random(7)
    m = dd.masoara(piata(lambda h, i, v: (1 if v > 0 else -1) * (1 if rnd.random() < 0.7 else -1) * 0.1,
                         trend=lambda h: 0.001 if (h // 48) % 2 else -0.001), OR)
    assert m["dovedit"] and m["t"] >= dd.T_MIN and m["corect_pct"] > m["constant_pct"], m
    # 4. zgomot curat → nedovedit
    rnd2 = random.Random(9)
    m = dd.masoara(piata(lambda h, i, v: rnd2.choice((-0.1, 0.1))), OR)
    assert not m["dovedit"], m
    # 5. prea puține rezultate → nedovedit, cu motiv; fără date → nu blochează
    m = dd.masoara(piata(lambda h, i, v: (1 if v > 0 else -1) * 0.1, zile=2), OR)
    assert not m["dovedit"] and "prea puține" in m["motiv"] and not m["fara_date"], m
    m = dd.masoara([], OR)
    assert m["fara_date"] and not m["dovedit"], m
    # 6. rezultatul nu se citește din viitor: predicțiile fără preț după un orizont nu intră
    rows = piata(lambda h, i, v: -0.1, zile=1)
    ultim = max(r[0] for r in rows)
    m = dd.masoara(rows, OR)
    assert m["n"] == sum(1 for r in rows if r[0] + OR <= ultim), m
    # 7. echilibrarea chiar alternează sensurile când nu există dezechilibru și îl reduce când există
    sensuri = [sens_echilibrat(0.0, f"P{i}", 1_000) for i in range(200)]
    assert 60 < sensuri.count(1) < 140, sensuri.count(1)
    assert sens_echilibrat(5.0, "A", 1) == -1 and sens_echilibrat(-5.0, "A", 1) == 1
    # 8. închis la eroare: dacă dovada nu poate fi citită și nu există una anterioară, direcția nu e dovedită
    from types import SimpleNamespace as NS
    from pariuai.portofoliu_m15 import Coordonator

    class Stricat:
        def execute(self, *a, **k):
            raise RuntimeError("baza nu răspunde")

    import threading
    fals = NS(store=NS(_lock=threading.Lock(), conn=Stricat()), bar_ms=ORA)
    co = Coordonator.__new__(Coordonator)
    d = co._dovada_directie(fals, {"orizont_bare": 6})
    assert d.get("eroare") and not d.get("dovedit") and not d.get("fara_date"), d
    print("OK test_dovada_directie_m35")


if __name__ == "__main__":
    main()
