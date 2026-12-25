"""Cât risc primește fiecare sursă: egal pe familii, apoi egal în familie; volatilitate din trecut, corelațiile intră prin volatilitatea amestecului.
Aceeași regulă ca în studiul contului comun (cercetare/orchestrator/cont_ai/combina.py, P6_familii), fără pandas."""
import numpy as np

from .regula import P

AN = 365 ** .5


def _sd(x): return float(np.std(x, ddof=1)) if len(x) > 1 else 0.0


def tinta(R, familii, parti, tinta_vol):
    """Multiplicatorii doriți pentru ziua următoare. R: zile × surse, randamente zilnice nete pe 1 USD la expunerea naturală a sursei; NaN înainte de prima zi a sursei."""
    R = np.asarray(R, float); cu = np.isfinite(R).any(1)
    if (~cu[-P["vol_zile"]:]).sum() > P["vol_zile"] // 2:       # aplicația a stat oprită mai mult de jumătate din fereastră: se socotesc ultimele zile care au date
        R = R[cu]
    n, k = R.shape; M = np.zeros(k); fin = np.isfinite(R)
    act = np.flatnonzero((fin.sum(0) >= P["istoric_min"]) & ((np.nan_to_num(R) != 0).sum(0) >= P["active_min"]) & (np.asarray(parti, float) > 0))
    if not len(act):
        return M
    H = R[:, act]; U = H[-P["vol_zile"]:]; H0, U0 = np.nan_to_num(H), np.nan_to_num(U); fa = [familii[i] for i in act]; pa = np.asarray(parti, float)[act]
    sg = np.maximum(np.maximum(np.nanstd(U, 0, ddof=1), P["podea"] * np.nanstd(H, 0, ddof=1)), P["vol_min"] / AN); x = np.zeros(len(act)); grupe = {f: [i for i, q in enumerate(fa) if q == f] for f in dict.fromkeys(fa)}
    for f, j in grupe.items():
        y = 1 / sg[j]; v = max(_sd(U0[:, j] @ y), P["podea"] * _sd(H0[:, j] @ y), 1e-9); x[j] = y / v * max(pa[j])
    com = np.isfinite(H).all(1); v = max(_sd(U0 @ x), P["podea"] * _sd(H0[com] @ x) if com.sum() > 60 else 0.0, 1e-9); x = x * tinta_vol / AN / v
    for f, j in grupe.items():                                 # o familie poartă cel mult 60% din țintă
        v = max(_sd(U0[:, j] @ x[j]), P["podea"] * _sd(H0[:, j] @ x[j]), 1e-9); x[j] *= min(1.0, P["cap_familie"] * tinta_vol / AN / v)
    M[act] = x
    return M


def muta(m, dorit, expunere, levier, direct=False):
    """Un pas săptămânal: banda de 20%, jumătate din drum; o sursă ține cel mult 1x capitalul; expunerea brută totală cel mult `levier`.
    expunere = expunerea brută medie a surselor pe 60 de zile. O sursă scoasă din cont (dorit 0) iese imediat."""
    m, t, e = (np.asarray(x, float) for x in (m, dorit, expunere)); t = np.minimum(t, P["cap_sursa"] / np.maximum(e, .02))
    n = t.copy() if direct else np.where(np.abs(t - m) > P["banda"] * np.maximum(m, 1e-12), m + P["pas"] * (t - m), m); n = np.where(t == 0, 0.0, n); g = float((n * e).sum())
    return n * levier / g if g > levier else n


def de_la_istoric(zile, R, E, familii, parti, tinta_vol, levier):
    """Multiplicatorii pe care regula i-ar fi avut la capătul istoricului (joi de joi). zile = numere de zile de la epocă; ziua 0 a epocii e joi.
    O zi fără date nu schimbă nimic. Până la 25.12.2026 o astfel de zi punea multiplicatorul la zero, iar contul pornit atunci a luat numai jumătate din mărime (vezi nota din registru)."""
    R, E = np.asarray(R, float), np.asarray(E, float); m = np.zeros(R.shape[1])
    for d in range(1, len(zile) + 1):
        zi = zile[d] if d < len(zile) else zile[-1] + 1
        if zi % 7 == 0:
            m = muta(m, tinta(R[:d], familii, parti, tinta_vol), np.nanmean(np.where(np.isfinite(E[max(0, d - 60):d]), E[max(0, d - 60):d], 0.0), 0), levier)
    return m
