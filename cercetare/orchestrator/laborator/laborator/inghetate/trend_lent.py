"""Regula trendului saptamanal care e in cont: functia `tinte` copiata cuvant cu cuvant din pariuai/directia_lenta.py (directia-lenta-1). Nu se modifica aici."""
import statistics
W = 604_800
UNIVERS, VOL_MIN = 40, 5e5


def tinte(D: dict, t: int) -> dict:
    """Ponderile după închiderea săptămânii care a început la t; folosește numai lumânări cu început ≤ t."""
    S = []
    for s, b in D.items():
        if t not in b or sum(x <= t for x in b) < 26:
            continue
        rs = [b[t - k * W][0] / b[t - (k + 1) * W][0] - 1 for k in range(12) if t - k * W in b and t - (k + 1) * W in b]
        if len(rs) < 10:
            continue
        v, sd = statistics.median(b[t - k * W][1] if t - k * W in b else 0.0 for k in range(8)), statistics.pstdev(rs)
        if v < VOL_MIN or sd <= 0:
            continue
        z = [b[t][0] / b[t - k * W][0] if t - k * W in b else None for k in (2, 4, 8, 16)]
        S.append((v, s, sd, 0.0 if z[3] is None else sum((x > 1) - (x < 1) for x in z if x) / sum(x is not None for x in z)))
    S = sorted(S, reverse=True)[:UNIVERS]
    return {s: {"trend": tr, "pondere": tr * min(1.0, .10 / sd) / len(S)} for _, s, sd, tr in S} if len(S) >= 5 else {}
