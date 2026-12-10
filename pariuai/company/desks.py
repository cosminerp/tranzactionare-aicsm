"""Birourile: fiecare are un specialist propriu, care învață NUMAI din scenariile maturizate ale piețelor lui.

Specialistul nu votează direcția: estimează câștigul NET (pb, după costuri) al unui LONG și al unui SHORT pe fiecare
instrument, din semnalele existente (ansamblu, rang relativ, rețea). Dacă pe piețele lui semnalul merge pe dos, învață
asta (pantă negativă). Cu puține exemple se sprijină pe media companiei (contracție), nu pe noroc."""
from __future__ import annotations

from math import erf, sqrt

import numpy as np
import pandas as pd

from . import registry
from .contracts import Opportunity

INTRARI = ("ansamblu", "rang", "retea")
K_CONTRACTIE = 400          # la n scenarii, biroul contează n/(n+K); restul vine de la companie
RIDGE = 5.0
TOP = 2                     # cele mai bune 2 idei LONG și 2 SHORT pe birou
SPREAD_MAX = 0.01
MODEL_ID = "specialist-ridge-v1"


def _x(df: pd.DataFrame) -> np.ndarray:
    return np.column_stack([np.ones(len(df))] + [df[c].fillna(0.0).to_numpy(dtype=float) for c in INTRARI])


def _fit(X: np.ndarray, y: np.ndarray):
    if len(y) < 30:
        return None
    A = X.T @ X + RIDGE * np.diag([0.0] + [1.0] * (X.shape[1] - 1))
    b = np.linalg.solve(A, X.T @ y)
    return b, float(np.std(y - X @ b)) + 1e-9


class Specialisti:
    """Modelele tuturor birourilor la un moment T, antrenate doar pe scenarii cu rezultat cunoscut până la T."""

    def __init__(self, istoric: pd.DataFrame):
        # istoric: rânduri maturizate (ts, symbol, desk, ansamblu, rang, retea, net_long_pb, net_short_pb)
        self.m = {}
        self.n = {}
        if istoric is None or istoric.empty:
            return
        X = _x(istoric)
        for sens, col in ((1, "net_long_pb"), (-1, "net_short_pb")):
            y = istoric[col].clip(-500, 500).to_numpy(dtype=float)
            comp = _fit(X, y)
            if comp is None:
                continue
            self.m[("*", sens)] = comp
            for desk, idx in istoric.groupby("desk").indices.items():
                f = _fit(X[idx], y[idx])
                n = len(idx)
                self.n[desk] = n
                if f is None:
                    self.m[(desk, sens)] = comp
                else:
                    a = n / (n + K_CONTRACTIE)
                    self.m[(desk, sens)] = (a * f[0] + (1 - a) * comp[0], a * f[1] + (1 - a) * comp[1])

    def gata(self) -> bool:
        return ("*", 1) in self.m and ("*", -1) in self.m

    def estimeaza(self, desk: str, rows: pd.DataFrame, sens: int):
        b, sd = self.m.get((desk, sens)) or self.m[("*", sens)]
        return _x(rows) @ b, sd


def propune(desk: str, rows: pd.DataFrame, sp: Specialisti, ts: int, h: int) -> list[Opportunity]:
    """Biroul își scanează TOATE instrumentele eligibile, pe ambele sensuri, și întoarce cele mai bune 2 LONG + 2 SHORT.
    Ideile cu avantaj estimat <= 0 rămân în listă marcate EXPERIMENT (pentru învățare), dar nu pot ajunge în portofoliu."""
    el = rows[(rows["sp0"].notna()) & (rows["sp0"] < SPREAD_MAX) & rows["ansamblu"].notna()]
    out = []
    if el.empty or not sp.gata():
        return out
    for sens in (1, -1):
        mu, sd = sp.estimeaza(desk, el, sens)
        ordine = np.argsort(-mu)[:TOP]
        for i in ordine:
            m = float(mu[i])
            out.append(Opportunity(
                desk_id=desk, instrument_id=str(el["symbol"].iloc[i]), decision_ts=int(ts), direction=sens, horizon_h=h,
                expected_net_bps=m, q05_bps=m - 1.645 * sd, q95_bps=m + 1.645 * sd,
                probability_net_positive=0.5 * (1 + erf(m / (sd * sqrt(2)))), uncertainty_bps=sd,
                evidence_n=int(sp.n.get(desk, 0)), model_id=MODEL_ID, experiment=m <= 0,
                spread=float(el["sp0"].iloc[i])))
    return out
