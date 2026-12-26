"""Săgeata: intrarea imediată, cu cost întreg. Intră numai când mișcarea așteptată trece de costul dus-întors cu 30% peste; suma = Kelly din media și abaterea ei, sub plafoanele contului curajos.
Azi tace aproape mereu, și e bine așa: în Arenă, cu un simț de legătură știută, sub 0,05 nu aduce nimic, iar simțurile de azi sunt la 0,01–0,03. Rămâne să arate ziua în care un simț trece pragul."""
from __future__ import annotations

import numpy as np

from ...creiere import intrari as I
from ...curajos.convingere import kelly
from . import parere

ID, NUME, MODEL = "sageata", "Săgeata", "iesirea"               # nu are model al ei: împrumută părerea din modelul ieșirii
CE = "intrarea imediată, când mișcarea așteptată trece de costul întreg"
MARJA, TAXA_PB, ALUNECARE_PB, CONT, CEL_MULT_USD, LEVIER = 1.3, 5.0, 1.0, 10000.0, 3000.0, 3.0


def pas(modele, S, L, c):
    if "iesirea" not in modele or c.ordine is None:
        return None
    o, (X, ok) = parere.acum(c, modele["iesirea"]["parti"]["multime"]), c.ordine
    with np.errstate(all="ignore"):
        cost = 2 * (10 * np.exp(X[:, 0, I.IX["ln_S"]]) / 2 + TAXA_PB + ALUNECARE_PB)
    bune = np.asarray(ok, bool) & np.isfinite(cost) & o["ok"]
    if not bune.any():
        return {"mod": "umbra", "text": "fără date acum", "randuri": []}
    mu, rand = np.abs(o["mu"]), []
    for i in np.flatnonzero(bune & (mu > MARJA * cost)):
        net = float(mu[i] - cost[i])
        usd = min(kelly(net, float(o["s240"][i])) * CONT, CEL_MULT_USD)
        rand.append({"piata": int(i), "parte": 1 if o["mu"][i] > 0 else -1, "fapta": "intra", "usd": usd, "levier": LEVIER, "asteptat_pb": float(mu[i]), "cost_pb": float(cost[i]), "tine_min": 240, "fara_usd": 0.0})
    i = int(np.argmax(np.where(bune, mu - MARJA * cost, -np.inf)))
    text = f"ar intra pe {len(rand)} piețe" if rand else f"stă: cea mai apropiată e {c.piete[i].get('baza') or c.piete[i]['simbol']}, unde ne așteptăm la {mu[i]:.1f} pb, iar dus-întors costă {cost[i]:.0f}".replace(".", ",")
    return {"mod": "umbra", "text": text, "randuri": rand, "aproape": {"piata": i, "asteptat_pb": float(mu[i]), "cost_pb": float(cost[i])}}      # aproape: ce pândește acum, pentru propoziția de pe ecran
