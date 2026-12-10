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


# ---------------------------------------------------------------------------------------------------------------------
# K1 — specialistul generația 2 (Chief Quant, [AI] 10.12.2026). Concurează cu `specialist-ridge-v1`, nu îl înlocuiește.
#  * M4: selecția e separată de factorul comun. Modelul învață mișcarea RELATIVĂ a pieței (mișcarea pe mijloc minus
#    media pieței pe acea bară), din rangul vocilor pe bară; factorul comun nu intră în direcție.
#  * Câștigul net așteptat = selecția − costul cunoscut la decizie (comision + alunecare + spreadul cotat) − fundingul
#    cunoscut (ultima rată de dinaintea barei × orizontul). Fundingul e partea care se poate prevedea (corelație 0,74).
#  * „Nu intra” e o opțiune: pragul se învață din ideile proprii maturizate (fără viitor); fără avantaj dovedit pe
#    trecut, ideile rămân EXPERIMENT (cash).
#  * Orizonturi 1 / 6 / 24 h: câte un model pe orizont, fiecare cu identitatea lui în registru.
# ---------------------------------------------------------------------------------------------------------------------
VOCI_V2 = ("ansamblu", "rang", "retea", "trend", "revenire", "relatii", "stiri", "maestri", "ml", "istoric")
ORIZONTURI_V2 = (1, 6, 24)
MODEL_V2 = "specialist-v2-h{h}"
COST_FIX_PB = 16.0           # comision 5 pb × 2 + alunecare 3 pb × 2 (aceeași formulă ca motorul de scenarii)
FUNDING_TRANSMIS = 0.72      # cât din rata cunoscută ajunge în fundingul realizat (pantă pe 6.12–10.12, h = 6)
RIDGE_V2 = 0.5               # penalizarea, pe rând (λ = 0,5 × n): selecția e slabă, deci contracție puternică
PRAGURI_V2 = (0.0, 10.0, 20.0, 40.0, 80.0)
MIN_IDEI_PRAG = 10
MIN_BARE_PRAG = 5            # ideile aceleiași mișcări (bare consecutive) nu se numără ca dovezi independente
T_PRAG = 1.0                 # media peste prag trebuie să fie pozitivă cu cel puțin o eroare standard
MIN_BARE_V2 = 12
CLIP_V2 = 1000.0


def ranguri_bara(df: pd.DataFrame, ts_col: str = "ts") -> pd.DataFrame:
    """Rangul centrat (−0,5…+0,5) al fiecărei voci printre piețele aceleiași bare; vocea lipsă = 0 (neutru)."""
    out = pd.DataFrame(index=df.index)
    for v in VOCI_V2:
        if v in df:
            r = df.groupby(ts_col)[v].rank(pct=True)
            out["r_" + v] = (r - 0.5).fillna(0.0)
        else:
            out["r_" + v] = 0.0
    return out


def cost_estimat_pb(sp0) -> np.ndarray:
    """Costul dus-întors cunoscut la decizie: comision + alunecare + spreadul cotat (jumătate la intrare, jumătate la ieșire,
    presupunând că spreadul de la ieșire e ca cel de acum)."""
    return COST_FIX_PB + np.asarray(sp0, dtype=float) * 1e4


def funding_estimat_pb(rata, h: int) -> np.ndarray:
    """Fundingul plătit de LONG pe orizont, din ultima rată orară cunoscută (pozitiv = LONG plătește)."""
    return np.nan_to_num(np.asarray(rata, dtype=float)) * h * 1e4 * FUNDING_TRANSMIS


class SpecialistV2:
    """Un model pe orizont, antrenat la T doar pe scenarii cu rezultat cunoscut la T (ts_scenariu + h ≤ T).

    `istoric`: ts, symbol, desk, voci, sp0, rata, brut_pb (mișcarea pe mijloc, pb) — doar piețe eligibile.
    Ținta: brut_pb − media barei (selecția). Coeficienții sunt comuni companiei, cu contracție spre birou ca la v1."""

    def __init__(self, istoric: pd.DataFrame, h: int):
        self.h = int(h)
        self.b, self.n, self.sd = {}, {}, 0.0
        self.bare = 0
        if istoric is None or istoric.empty:
            return
        x = istoric.copy()
        self.bare = int(x["ts"].nunique())
        if self.bare < MIN_BARE_V2 or len(x) < 200:
            return
        R = ranguri_bara(x).to_numpy(dtype=float)
        y = x["brut_pb"].clip(-CLIP_V2, CLIP_V2).to_numpy(dtype=float)
        y = y - x.assign(_y=y).groupby("ts")["_y"].transform("mean").to_numpy()
        comp = self._fit(R, y)
        self.b["*"] = comp
        self.sd = float(np.std(y - R @ comp)) + 1e-9
        for desk, idx in x.groupby("desk").indices.items():
            n = len(idx)
            self.n[desk] = n
            if n >= 60:
                a = n / (n + K_CONTRACTIE)
                self.b[desk] = a * self._fit(R[idx], y[idx]) + (1 - a) * comp

    @staticmethod
    def _fit(R: np.ndarray, y: np.ndarray) -> np.ndarray:
        lam = RIDGE_V2 * len(y)
        return np.linalg.solve(R.T @ R + lam * np.eye(R.shape[1]), R.T @ y)

    def gata(self) -> bool:
        return "*" in self.b

    def selectie(self, desk: str, rows: pd.DataFrame, ranguri: pd.DataFrame) -> np.ndarray:
        b = self.b.get(desk, self.b["*"])
        return ranguri.loc[rows.index].to_numpy(dtype=float) @ b

    def asteptat(self, desk: str, rows: pd.DataFrame, ranguri: pd.DataFrame):
        """Câștigul net așteptat (pb) pentru LONG și SHORT + componentele lui."""
        sel = self.selectie(desk, rows, ranguri)
        cost = cost_estimat_pb(rows["sp0"])
        fund = funding_estimat_pb(rows["rata"] if "rata" in rows else np.zeros(len(rows)), self.h)
        return sel - cost - fund, -sel - cost + fund, sel, cost, fund


def prag_invatat(trecut: pd.DataFrame, praguri=PRAGURI_V2, min_n: int = MIN_IDEI_PRAG):
    """Pragul de intrare din ideile proprii MATURIZATE (mu_pb la decizie, realizat_pb după orizont).

    Alege pragul cu cea mai bună medie realizată a ideilor peste el, dacă: ≥ min_n idei, din ≥ MIN_BARE_PRAG bare
    diferite, iar media e pozitivă cu t ≥ T_PRAG. Altfel: None = cash (nicio idee nu e trimisă spre portofoliu).
    Cash e mereu o opțiune cu rezultatul 0."""
    if trecut is None or trecut.empty:
        return None, {}
    t = trecut.dropna(subset=["mu_pb", "realizat_pb"])
    detalii, best, best_v = {}, None, 0.0
    for p in praguri:
        k = t[t["mu_pb"] > p]
        nb = int(k["ts"].nunique()) if "ts" in k else len(k)
        if len(k) < min_n or nb < MIN_BARE_PRAG:
            detalii[p] = (int(len(k)), None)
            continue
        x = k["realizat_pb"].to_numpy(dtype=float)
        m = float(x.mean())
        tt = m / (x.std(ddof=1) / np.sqrt(len(x)) + 1e-9)
        detalii[p] = (int(len(k)), round(m, 1), round(float(tt), 2))
        if m > best_v and tt >= T_PRAG:
            best, best_v = p, m
    return best, detalii


def propune_v2(desk: str, rows: pd.DataFrame, ranguri: pd.DataFrame, sp: SpecialistV2, ts: int, prag) -> list[Opportunity]:
    """Cele mai bune 2 LONG + 2 SHORT ale biroului după câștigul net așteptat. Ideile sub prag (sau toate, când pragul
    e None = cash) rămân EXPERIMENT: se urmăresc, dar nu ajung în portofoliu."""
    el = rows[(rows["sp0"].notna()) & (rows["sp0"] < SPREAD_MAX) & rows["ansamblu"].notna()]
    out = []
    if el.empty or not sp.gata():
        return out
    eL, eS, sel, cost, fund = sp.asteptat(desk, el, ranguri)
    for sens, mu in ((1, eL), (-1, eS)):
        for i in np.argsort(-mu)[:TOP]:
            m, sd = float(mu[i]), sp.sd
            out.append(Opportunity(
                desk_id=desk, instrument_id=str(el["symbol"].iloc[i]), decision_ts=int(ts), direction=sens, horizon_h=sp.h,
                expected_net_bps=m, q05_bps=m - 1.645 * sd, q95_bps=m + 1.645 * sd,
                probability_net_positive=0.5 * (1 + erf(m / (sd * sqrt(2)))), uncertainty_bps=sd,
                evidence_n=int(sp.n.get(desk, 0)), model_id=MODEL_V2.format(h=sp.h),
                experiment=(prag is None) or (m <= prag), spread=float(el["sp0"].iloc[i])))
            out[-1].componente = (float(sel[i]) * sens, float(cost[i]), float(fund[i]) * -sens)
    return out
