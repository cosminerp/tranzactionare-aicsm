"""Socotelile contului „Bursa”, toate din prețuri zilnice: ce se vede în fiecare seară despre fiecare fond, ce spun rețelele și trendul, cât s-ar ține din fiecare. Funcții pure, aceleași în studiu și pe viu.

`masa(bare)` cere zile × fonduri: a = închiderea ajustată la dividende și divizări, o, h, l = la fel ajustate, dv = USD tranzacționați în zi; plus seriile de context."""
from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from .fonduri import CLASE, CONTEXT, FONDURI

RETELE = Path(__file__).with_name("retele.npz")
VOLUM_MIN, ZI_AN, PAS = 3e6, 252, 0.1                        # un fond cu sub 3 milioane USD pe zi nu se ține; poziția merge spre cea cerută cu o zecime pe zi
TREND = (21, 63, 126, 252)
PANA_LA = "2026-12-31"                                       # până unde au văzut rețelele din pachet
ISTORIC = 900                                                # de câte zile de bursă e nevoie ca ultima zi să iasă la fel ca din tot istoricul
F, D = np.float32, pd.DataFrame


def curata(a):
    """Un preț greșit, care sare cu peste un sfert față de mijlocul a cinci zile și apoi revine, se scoate."""
    d = D(a)
    return d.where(~((d / d.rolling(5, center=True, min_periods=3).median() - 1).abs() > .25)).to_numpy()


def _trasaturi(lp, hi, lo, dv, cl):
    d = D(lp).ffill(limit=5)
    r, X = d.diff(), {}
    v = r.ewm(halflife=25, min_periods=40).std().clip(lower=5e-4)
    for h in (1, 2, 3, 5, 10, 21, 42, 63, 126, 189, 252, 504):
        X[f"z{h}"] = (d - d.shift(h)) / (v * h ** .5)
    X["z12_1"] = (d.shift(21) - d.shift(252)) / (v * 231 ** .5)
    X["sez1"], X["sez2"] = (d.shift(231) - d.shift(252)) / (v * 21 ** .5), (d.shift(483) - d.shift(504)) / (v * 21 ** .5)
    for a, b in ((8, 24), (16, 48), (32, 96)):
        X[f"macd{a}"] = (d.ewm(span=a, min_periods=b).mean() - d.ewm(span=b, min_periods=b).mean()) / (v * b ** .5)
    H, W = D(np.log(hi)), D(np.log(lo))
    for h in (63, 252):
        X[f"sub_max{h}"] = (d - H.rolling(h, min_periods=h // 2).max()) / (v * h ** .5)
        X[f"peste_min{h}"] = (d - W.rolling(h, min_periods=h // 2).min()) / (v * h ** .5)
    v5, v20, v250 = (r.rolling(n, min_periods=max(4, n * 2 // 3)).std() for n in (5, 20, 250))
    X["v5_60"], X["v20_250"], X["v60"] = np.log((v5 / v).clip(.05, 20)), np.log((v20 / v250).clip(.05, 20)), np.log(v)
    X["str63"] = r.rolling(63, min_periods=40).skew()
    X["max21"], X["min21"] = r.rolling(21, min_periods=14).max() / v, r.rolling(21, min_periods=14).min() / v
    for h in (21, 63):
        X[f"drept{h}"] = (d - d.shift(h)) / r.abs().rolling(h, min_periods=h * 2 // 3).sum()
    q = D(np.log(np.where(dv > 0, dv, np.nan)))
    X["vol5_60"], X["amplit"] = q.rolling(5, min_periods=3).mean() - q.rolling(60, min_periods=30).mean(), (H - W).rolling(10, min_periods=6).mean() / v
    for k in ("z5", "z21", "z63", "z252"):
        x, M, R = X[k].to_numpy(), np.full(lp.shape, np.nan), np.full(lp.shape, np.nan)
        for c in np.unique(cl):
            j = np.flatnonzero(cl == c)
            M[:, j], R[:, j] = np.nanmean(x[:, j], 1, keepdims=True), D(x[:, j]).rank(axis=1, pct=True).to_numpy()
        X[f"{k}_clasa"], X[f"{k}_rang"] = M, R
    return list(X), np.stack([np.asarray(x, F) for x in X.values()], 2), v.to_numpy()


def _context(s: dict):
    """s: {simbol: seria închiderilor}."""
    g = {k: pd.Series(v).ffill(limit=10) for k, v in s.items()}
    vix, C = g["^VIX"], {}
    C["vix"], C["vix_panta"], C["vix5"] = np.log(vix), np.log(vix / g["^VIX3M"]), np.log(vix / vix.shift(5))
    for p, e in (("SPY", "actiuni"), ("TLT", "oblig"), ("DX-Y.NYB", "dolar"), ("GLD", "aur"), ("DBC", "marfa"), ("HYG", "credit")):
        d = np.log(g[p])
        v = d.diff().ewm(halflife=25, min_periods=40).std()
        for h in (21, 126):
            C[f"{e}{h}"] = (d - d.shift(h)) / (v * h ** .5)
    C["dob10"], C["dob3l"], C["panta"] = g["^TNX"] - g["^TNX"].shift(63), g["^IRX"], g["^TNX"] - g["^IRX"]
    return pd.DataFrame(C)


def masa(P, a, o, h, l, dv, context: dict) -> dict:
    """Tot ce se știe la închiderea fiecărei zile. P = fondurile, în ordinea coloanelor; context = {simbol: serie}."""
    cl = np.array([CLASE.index(FONDURI[p][0]) for p in P])
    a = curata(np.where(a > 0, a, np.nan))
    h, l = np.maximum(h, a), np.minimum(l, a)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)          # zile fără niciun fond dintr-o clasă
        nume, X, v = _trasaturi(np.log(a), h, l, dv, cl)
        C = _context({**context, **{p: a[:, P.index(p)] for p in ("SPY", "TLT", "GLD", "DBC", "HYG")}})
        volum = D(dv).rolling(63, min_periods=30).median().to_numpy()
    are = np.isfinite(X[:, :, nume.index("z126")]) & np.isfinite(a) & (np.nan_to_num(volum) > VOLUM_MIN)
    return {"P": list(P), "cl": cl, "a": a, "o": o, "v": v, "volum": volum, "are": are, "X": X, "C": C.to_numpy(F), "nume": nume, "nume_c": list(C), "rf": np.nan_to_num(pd.Series(context["^IRX"]).ffill().to_numpy(float)) / 100 / ZI_AN}


def scala(m: dict):
    """Cât înseamnă „1” la fiecare fond: partea lui din clasă, la risc egal, iar clasele, aduse la aceeași mișcare după ultimele 252 de zile ale clasei ținute LONG."""
    a, v, are, cl = D(m["a"]).ffill(limit=5).to_numpy(), m["v"], m["are"], m["cl"]
    n, N = a.shape
    tot, s = np.vstack([np.zeros((1, N)), np.nan_to_num(a[1:] / a[:-1] - 1)]), np.zeros((n, N))
    for c in range(len(CLASE)):
        j = np.flatnonzero(cl == c)
        k = are[:, j].sum(1, keepdims=True)
        w = np.where((k >= 2) & are[:, j], 1 / np.maximum(np.nan_to_num(v[:, j], nan=1.0), 5e-4) / np.maximum(k, 1), 0.0)
        b = np.r_[0, (w[:-1] * tot[1:, j]).sum(1)]
        q = pd.Series(np.where(k[:, 0] >= 2, b, np.nan)).rolling(ZI_AN, min_periods=126).std().to_numpy()
        s[:, j] = w * np.nan_to_num(.10 / ZI_AN ** .5 / np.maximum(q, 1e-9) * np.isfinite(q))[:, None]
    return s


def trend(m: dict):
    """Regula simplă: media, pe 1, 3, 6 și 12 luni, a câștigului împărțit la mișcare, strânsă între −1 și 1."""
    return np.where(m["are"], np.mean([np.tanh(np.nan_to_num(m["X"][:, :, m["nume"].index(f"z{h}")])) for h in TREND], 0), 0.0)


def intrari(m: dict, zile):
    """Ce vede rețeaua, pentru zilele cerute: (rândurile, ziua și fondul fiecăruia)."""
    zi, pi = np.nonzero(m["are"][zile])
    zi = np.asarray(zile)[zi]
    return np.concatenate([m["X"][zi, pi], m["C"][zi], np.eye(len(CLASE), dtype=F)[m["cl"][pi]]], 1), zi, pi


def raspunde(retele: list, X):
    """Media echipei, între −1 și 1. Fiecare rețea își aduce intrările la măsura cu care a învățat."""
    s = 0.0
    for r in retele:
        x = np.clip(np.nan_to_num((X - r["mu"]) / r["sd"]), -4, 4).astype(F)
        h = np.tanh(np.tanh(x @ r["W0"] + r["W1"]) @ r["W2"] + r["W3"])
        s = s + np.tanh((h @ r["W4"] + r["W5"])[:, 0])
    return s / len(retele)


def retele(cale=RETELE) -> list:
    """Cele opt rețele din pachet, învățate pe toate zilele până la `PANA_LA`."""
    with np.load(cale) as z:
        return [{"mu": z["mu"], "sd": z["sd"], **{f"W{j}": z[f"W{k}_{j}"] for j in range(6)}} for k in range(int(z["cate"]))]


def netezeste(W, are, pas=PAS):
    """Poziția merge spre cea cerută cu `pas` pe zi; un fond care nu se mai poate ține iese imediat."""
    o, p = np.zeros_like(W), np.zeros(W.shape[1])
    for t in range(len(W)):
        p = p + pas * (W[t] - p)
        p[~are[t]] = 0.0
        o[t] = p
    return o
