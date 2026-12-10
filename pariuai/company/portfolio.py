"""CIO: alege între birouri și construiește UN portofoliu. Capitalul se alocă o singură dată.

Nu însumează ideile: un simbol apare o singură dată (sensuri opuse = conflict, rămâne ideea mai bună), ideile fără
avantaj estimat rămân pe margine (cash), iar mărimea vine din avantaj / risc (Kelly fracționat), cu plafoane."""
from __future__ import annotations

from .contracts import Opportunity, PortfolioIntent
from . import registry

KELLY = 0.10
PLAFON_POZITIE = 0.10       # din capital, noțional, pe o poziție
PLAFON_BRUT = 1.00          # suma ponderilor: capitalul o singură dată (fără levier în umbră)
PLAFON_BIROU = 0.35
PLAFON_CLASA_SENS = 0.60    # aceeași clasă, același sens (ex. tot crypto LONG) = un singur pariu mare


def aloca(ops: list[Opportunity], ts: int) -> PortfolioIntent:
    bune = [o for o in ops if not o.experiment and o.expected_net_bps > 0]
    pe_simbol, conflicte = {}, []
    for o in sorted(bune, key=lambda o: -o.expected_net_bps):
        if o.instrument_id in pe_simbol:
            p = pe_simbol[o.instrument_id]
            if p.direction != o.direction:
                conflicte.append(f"{o.instrument_id}: {p.desk_id} {'LONG' if p.direction > 0 else 'SHORT'} "
                                 f"{p.expected_net_bps:+.0f} pb păstrat, {o.desk_id} opus {o.expected_net_bps:+.0f} pb respins")
            continue
        pe_simbol[o.instrument_id] = o
    w, desks, mu = {}, {}, {}
    brut, pe_birou, pe_clasa = 0.0, {}, {}
    for o in sorted(pe_simbol.values(), key=lambda o: -o.expected_net_bps / o.uncertainty_bps):
        f = KELLY * (o.expected_net_bps / 1e4) / max((o.uncertainty_bps / 1e4) ** 2, 1e-12)
        cl = (registry.clasa(o.desk_id), o.direction)
        x = min(f, PLAFON_POZITIE, PLAFON_BRUT - brut, PLAFON_BIROU - pe_birou.get(o.desk_id, 0.0),
                PLAFON_CLASA_SENS - pe_clasa.get(cl, 0.0))
        if x <= 1e-4:
            continue
        k = (o.instrument_id, o.direction)
        w[k], desks[k], mu[k] = x, o.desk_id, o.expected_net_bps
        brut += x
        pe_birou[o.desk_id] = pe_birou.get(o.desk_id, 0.0) + x
        pe_clasa[cl] = pe_clasa.get(cl, 0.0) + x
    motiv = "cash: nicio idee cu avantaj net estimat pozitiv" if not w else f"{len(w)} poziții din {len(bune)} idei cu avantaj"
    return PortfolioIntent(decision_ts=int(ts), weights=w, desks=desks, mu_bps=mu, conflicts=conflicte, gross=brut, reason=motiv)
