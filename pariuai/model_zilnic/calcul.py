"""Calculul zilnic, într-un proces separat (python -m pariuai.model_zilnic.calcul): citește lumânările publice, calculează trăsăturile și scorurile.
Nu atinge nicio bază; primește {"zi", "simboluri"} și scrie rezultatul în JSON la ieșire. Volumul Kraken e în monede, deci se înmulțește cu închiderea."""
import json
import math
import sys
import time

from . import trasaturi

ZI = 86_400
VOLUM_MIN = 250_000.0                 # USD pe zi, mediana pe 30 de zile
START, PAGINA = 1_646_092_800, 1_900  # 01.03.2022, înaintea primelor contracte PF_: se cere tot istoricul, în ferestre de cel mult 1.900 de zile
PAUZA_S, LIPSA_MAX = 1.5, .05


def _citeste(cale):
    from ..kraken_public_m31 import CHART, citeste
    return citeste(CHART + cale)[0]


def lumanari(simbol, pana_la, citeste=_citeste, dormi=time.sleep):
    """[(zi, o, h, l, c, volum USD)] numai pentru bare închise: începutul barei < pana_la (00:00 UTC de azi)."""
    b, t = {}, START
    while t < pana_la:
        capat = min(t + PAGINA * ZI, pana_la); d = citeste(f"{simbol}/1d?from={t}&to={capat}"); L = d.get("candles") or []
        for x in L:
            s = int(x["time"]) // 1000; o, h, l, c, v = (float(x[k]) for k in ("open", "high", "low", "close", "volume"))
            if s % ZI == 0 and s < pana_la and all(math.isfinite(y) and y > 0 for y in (o, h, l, c)) and math.isfinite(v) and v >= 0:
                b[s // ZI] = (s // ZI, o, h, l, c, v * c)
        ult = max((int(x["time"]) // 1000 for x in L), default=0) + ZI
        t = ult if d.get("more_candles") and t < ult < capat else capat
        if t < pana_la:
            dormi(PAUZA_S)
    return [b[k] for k in sorted(b)]


def calculeaza(zi, simboluri, citeste=_citeste, dormi=time.sleep):
    """Scorurile pentru intrarea din ziua `zi`: ultima bară folosită este ziua `zi` − 1, deja închisă."""
    B, lipsa = {}, []
    for s in simboluri:
        try:
            B[s] = lumanari(s, zi * ZI, citeste, dormi)
        except Exception:  # noqa: BLE001 — se numără; peste 5% lipsă nu se decide
            lipsa.append(s)
        dormi(PAUZA_S)
    if len(lipsa) > LIPSA_MAX * max(len(simboluri), 1):
        raise RuntimeError(f"{len(lipsa)} din {len(simboluri)} piețe fără istoric; se reia")
    if 2 * sum(1 for b in B.values() if b and b[-1][0] == zi - 1) < len(simboluri):
        raise RuntimeError("bara de ieri lipsește la peste jumătate din piețe; se reia")
    T = trasaturi.calculeaza(B, zi - 1, VOLUM_MIN); S = trasaturi.scoruri(trasaturi.incarca(), T)
    return {"zi": zi, "lipsa": lipsa, "piete": {k: {"scor": S[k], "vol60": t["vol60"], "volum": t["volum"]} for k, t in T.items()}}


if __name__ == "__main__":
    a = json.loads(sys.stdin.buffer.read())
    sys.stdout.buffer.write(json.dumps(calculeaza(a["zi"], a["simboluri"])).encode("utf-8"))
