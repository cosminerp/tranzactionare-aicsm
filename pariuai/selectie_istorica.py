"""M28. Diagnostic istoric comun pe ore fără suprapunere, fără efect asupra ordinelor.

Totul este exprimat în puncte de bază per oportunitate, inclusiv refuzurile (zero).
Nu reprezintă execuții sau P&L de cont. Spreadul este cel observat la predicție.
"""
from __future__ import annotations

import math
from statistics import mean, stdev

import numpy as np

from . import model_m26 as MM
from .portofoliu_spot import ALUNECARE_PB, TAXA_PB

MIN_ZILE = 5


def economic(out, miscare, spread, spot):
    """Pe aceeași mască validă: net, net la cost ×1,5, numărul deciziilor active."""
    if spot:
        cost = 2 * (TAXA_PB + ALUNECARE_PB) + spread
        sens = (out[:, MM.IE["q50"]] > cost).astype(np.int8)
    else:
        cost = MM.cost_pb(spread)
        sens, _ = MM.alegere(out)
    net = sens * miscare - np.abs(sens) * cost
    return float(net.sum()), float((net - 0.5 * np.abs(sens) * cost).sum()), int(np.count_nonzero(sens))


def clasifica(rows):
    """O singură observație pe zi. Holm bilateral pe toți candidații fiecărui set de piețe."""
    from .generatii_m26 import holm
    from scipy.special import stdtr
    grup = {}
    for sp, h, cfg, zi, db, dll, n, baza, cand, stres, alese in rows:
        grup.setdefault((sp, h, cfg), {})[zi] = (db, dll, n, baza, cand, stres, alese)
    out, familii = [], {}
    for (sp, h, cfg), zile in sorted(grup.items()):
        date = [zile[z] for z in sorted(zile)]
        d = [x[0] for x in date]
        m = mean(d)
        sd = stdev(d) if len(d) > 1 else 0
        t = m / (sd / math.sqrt(len(d))) if sd > 0 else None
        p = float(2 * stdtr(len(d) - 1, -abs(t))) if t is not None and len(d) >= MIN_ZILE else 1.0
        familii.setdefault(sp, {})[h] = p
        # Fiecare zi cântărește la fel. O zi fără ore evaluabile blochează bonusul.
        bune = [x for x in date if x[2] and all(v is not None and math.isfinite(v) for v in x[3:])]
        def medie(i):
            return mean(x[i] / x[2] for x in bune) if bune else None
        out.append(dict(set_piete=sp, cfg_hash=h, mutatie=cfg, zile=len(d), dif_brier_medie=m, t=t,
                        dif_logloss_medie=mean(x[1] for x in date), zile_economice=len(bune),
                        oportunitati=sum(x[2] for x in bune), alese=sum(x[6] for x in bune),
                        net_baza_pb=medie(3), net_candidat_pb=medie(4), net_stres_pb=medie(5)))
    ajustate = {sp: holm(p) for sp, p in familii.items()}
    for c in out:
        test = ajustate[c["set_piete"]][c["cfg_hash"]]
        c.update(p=test["p"], p_holm=test["p_holm"], factor=1.0, stare="neconcludent")
        if not test["trece"] or c["t"] is None:
            continue
        if c["t"] <= -2:
            c.update(factor=0.5, stare="mai slab decât baza (istoric)")
        elif c["t"] >= 2:
            if (c["dif_logloss_medie"] >= 0 and c["zile_economice"] == c["zile"]
                    and c["net_candidat_pb"] > max(0.0, c["net_baza_pb"]) and c["net_stres_pb"] > 0):
                c.update(factor=2.0, stare="promițător (istoric; trebuie confirmat prospectiv)")
            else:
                c["stare"] = "Brier mai bun, fără confirmare economică sau log-loss"
    return sorted(out, key=lambda x: (x["factor"], x["dif_brier_medie"]), reverse=True)
