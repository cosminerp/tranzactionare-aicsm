"""CRO: control de risc INDEPENDENT de CIO și de birouri. Recalculează singur limitele; poate reduce sau bloca.

Fail-closed: date lipsă sau vechi = fără intrări. Limitele relaxate de proprietar pe DEMO-ul de explorare
(stop zilnic / total la 100%) nu se folosesc aici: compania în umbră e judecată la limitele certificate."""
from __future__ import annotations

import hashlib
import json

from .contracts import PortfolioIntent, RiskVerdict
from . import registry

LIMITE = {"pozitie": 0.10, "brut": 1.00, "birou": 0.35, "clasa_sens": 0.60, "spread_max": 0.01, "varsta_max_ms": 2 * 3_600_000,
          "stop_zilnic_pct": 3.0, "stop_total_pct": 10.0}


def versiune_limite() -> str:
    return hashlib.sha1(json.dumps(LIMITE, sort_keys=True).encode()).hexdigest()[:10]


def evalueaza(intent: PortfolioIntent, spreaduri: dict, acum_ms: int, pierdere_zi_pct: float = 0.0,
              pierdere_totala_pct: float = 0.0) -> RiskVerdict:
    motive, aprobat = [], {}
    if acum_ms - intent.decision_ts > LIMITE["varsta_max_ms"]:
        return RiskVerdict(intent.decision_ts, "veto", {}, ["decizie mai veche de 2 h: date vechi, nicio intrare"], versiune_limite())
    if pierdere_zi_pct <= -LIMITE["stop_zilnic_pct"] or pierdere_totala_pct <= -LIMITE["stop_total_pct"]:
        return RiskVerdict(intent.decision_ts, "veto", {}, ["stopul zilnic sau total al companiei e atins"], versiune_limite())
    brut, pe_birou, pe_clasa = 0.0, {}, {}
    for k, w in sorted(intent.weights.items(), key=lambda kv: -kv[1]):
        sym, sens = k
        sp = spreaduri.get(sym)
        if sp is None or not (sp == sp):
            motive.append(f"{sym}: fără cotație bid/ask -> blocat"); continue
        if sp >= LIMITE["spread_max"]:
            motive.append(f"{sym}: spread {sp * 1e4:.0f} pb peste limită -> blocat"); continue
        d = intent.desks.get(k, "?")
        cl = (registry.clasa(d), sens)
        x = min(w, LIMITE["pozitie"], LIMITE["brut"] - brut, LIMITE["birou"] - pe_birou.get(d, 0.0),
                LIMITE["clasa_sens"] - pe_clasa.get(cl, 0.0))
        if x <= 1e-4:
            motive.append(f"{sym}: plafon atins (brut / birou / clasă) -> blocat"); continue
        if x < w - 1e-9:
            motive.append(f"{sym}: redus de la {w:.3f} la {x:.3f}")
        aprobat[k] = x
        brut += x
        pe_birou[d] = pe_birou.get(d, 0.0) + x
        pe_clasa[cl] = pe_clasa.get(cl, 0.0) + x
    if not intent.weights:
        stare = "approved"
    elif not aprobat:
        stare = "veto"
    else:
        stare = "reduced" if motive else "approved"
    return RiskVerdict(intent.decision_ts, stare, aprobat, motive, versiune_limite())
