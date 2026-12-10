"""Contractele de date ale companiei (mesaje tipizate, cu versiune). Toate timpurile sunt UTC, în milisecunde."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from . import SCHEMA_VERSION


@dataclass
class Opportunity:
    desk_id: str
    instrument_id: str
    decision_ts: int
    direction: int                 # +1 LONG, -1 SHORT
    horizon_h: int
    expected_net_bps: float        # după toate costurile (pe mijloc + spread + funding), cum le măsoară motorul de scenarii
    q05_bps: float
    q95_bps: float
    probability_net_positive: float
    uncertainty_bps: float         # abaterea reziduală a specialistului pe acest birou și sens
    evidence_n: int                # câte scenarii maturizate ale biroului a văzut specialistul
    model_id: str
    experiment: bool               # True = avantaj estimat <= 0: doar pentru învățare, niciodată spre portofoliu
    spread: float | None = None
    schema_version: int = SCHEMA_VERSION

    def dict(self):
        return asdict(self)


@dataclass
class PortfolioIntent:
    decision_ts: int
    weights: dict                  # (instrument, direction) -> pondere din capital (noțional)
    desks: dict                    # (instrument, direction) -> birou
    mu_bps: dict
    conflicts: list = field(default_factory=list)
    gross: float = 0.0
    reason: str = ""
    schema_version: int = SCHEMA_VERSION


@dataclass
class RiskVerdict:
    decision_ts: int
    status: str                    # approved | reduced | veto
    approved: dict                 # (instrument, direction) -> pondere aprobată
    reasons: list
    risk_limits_version: str
    schema_version: int = SCHEMA_VERSION
