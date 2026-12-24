"""Modelul zilnic A pe universul Kraken: aceleași trăsături, același model și aceeași alegere ca pariuai/model_zilnic (numai citit). O felie de 1/7 pe zi, ținută 7 zile."""
from ...model_zilnic import registru, trasaturi
from ..regula import numar

VOLUM_MIN = 250_000.0                                 # pragul înghețat al modelului (model_zilnic/calcul.py)


def model(date, zi, carte):
    T = trasaturi.calculeaza({s: date["bare"][s] for s in date["monede"] if s in date["cotate"]}, zi - 1, VOLUM_MIN); S = trasaturi.scoruri(trasaturi.incarca(), T)
    w = registru.alege({s: {"scor": S[s], "vol60": t["vol60"], "volum": t["volum"]} for s, t in T.items()}, "model")
    if not w:
        raise ValueError(f"numai {len(T)} piețe eligibile")
    U = sorted(T, key=lambda s: (-T[s]["volum"], s))[:registru.PRIMELE]; loc = {s: i + 1 for i, s in enumerate(sorted(U, key=lambda s: (-S[s], s)))}; B = date["bare"]
    m = {s: f"Locul {loc[s]} din {len(U)} în clasamentul modelului: se mișcă {numar(100 * T[s]['vol60'])}% pe zi, {numar(100 * (B[s][-1][4] / B[s][-31][4] - 1), 0, True)}% în 30 de zile. Ținută 7 zile." for s in w}
    m.update({s: "S-au împlinit 7 zile de la alegere." for s in carte["ponderi"] if s not in w})
    return {"fel": "transa", "ponderi": {s: x / registru.ZILE for s, x in w.items()}, "tine": registru.ZILE, "motive": m}


SURSE = {"model": model}
