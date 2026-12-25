"""Datele fluxului pe piață și prețul corect F. Ore: ceasul nostru (ms), adus la zero la începutul fișierului."""
import numpy as np
from scipy.signal import lfilter
from pathlib import Path
AICI = Path(__file__).resolve().parent
ACTIUNI = {"AMD","ANTX","CRCLX","EWY","GLDX","HOODX","MRVL","MSTRX","MU","NATGAS","NBIS","NVDAX","PLTR","SAMSUNG","SNDK","SOXL","SOXS","SPCXX","XAG"}
FARA_B = {"MOVR","RAY","GLDX"}
L_B, L_K = 240, 28
class Flux:
    def __init__(s, cale):
        z = np.load(cale); s.nume = [str(x)[3:-3] for x in z["piete"]]; s.pas = z["pas"]; s.t0 = int(z["t"][0]) // 1000 * 1000
        fel, idx, t, a, b, c, d, e, seg = [z[k] for k in ("fel","idx","t","a","b","c","d","e","seg")]; t = t - s.t0
        # segmente fără gol: un gol > 2 s între fișiere începe un segment nou
        sch = np.flatnonzero(np.diff(seg)) + 1; s.gol = [(int(t[i-1]), int(t[i])) for i in sch if t[i] - t[i-1] > 2000]
        s.inceput = [int(t[0])] + [g[1] for g in s.gol]; s.sfarsit = [g[0] for g in s.gol] + [int(t[-1])]; s.T = int(t[-1]); s.P = {}
        o = np.argsort(idx, kind="stable"); lim = np.searchsorted(idx[o], np.arange(len(s.nume) + 1))
        for i, n in enumerate(s.nume):
            k = o[lim[i]:lim[i+1]]; f = fel[k]; p = s.pas[i]; x = {}
            q = k[(f == 1) | (f == 0)]; ok = (a[q] > 0) & (b[q] > a[q]); x["tq"], x["bid"], x["ask"], x["qok"] = t[q], a[q] * p, b[q] * p, ok
            q = k[f == 3]; u = a[q] > 0; q = q[u]; x["tm"], x["mk"] = t[q], a[q] * p / 100
            q = k[f == 4]; u = a[q] > 0; q = q[u]; x["tb"], x["bi"], x["bA"] = t[q], a[q] * p / 100, e[q] == 1
            q = k[f == 2]; q = q[(e[q] == ord("f")) | (e[q] == ord("l")) | (e[q] == ord("x"))]; x["tt"], x["pt"], x["qt"], x["st"], x["lt"], x["ft"] = t[q], a[q] * p, c[q], np.where(d[q] == 1, 1, -1).astype("i1"), b[q], e[q]
            q = k[(f == 5) | (f == 0)]; x["tn"], x["n"] = t[q], d[q]; x["pas"] = p; s.P[n] = x
    def bun(s, n, t, inainte=60000):
        """True unde piața are date bune la ora t și de cel puțin `inainte` ms, în același segment."""
        x = s.P[n]; t = np.asarray(t); j = np.searchsorted(x["tn"], t, side="right") - 1; r = (j >= 0) & (x["n"][np.maximum(j, 0)] == 1); r &= t - x["tn"][np.maximum(j, 0)] >= 0
        # ora de la care e bună fără întrerupere
        st = np.zeros(len(x["tn"])); u = -1e18
        for i in range(len(x["tn"])):
            if x["n"][i] != 1: u = 1e18
            elif u >= 1e17 or u < -1e17: u = x["tn"][i]
            st[i] = u
        r &= t - st[np.maximum(j, 0)] >= inainte
        for a, b in zip(s.inceput, s.sfarsit): r &= ~((t >= a) & (t < a + inainte)); 
        w = np.zeros(len(t), bool)
        for a, b in zip(s.inceput, s.sfarsit): w |= (t >= a) & (t <= b)
        return r & w
def la(tx, v, t, side="right"):
    """Ultima valoare cunoscută la ora t (sau NaN)."""
    j = np.searchsorted(tx, t, side=side) - 1; return np.where(j >= 0, v[np.maximum(j, 0)], np.nan)
def ema(x, H):
    """Medie exponențială pe pași egali, cu lipsuri; înjumătățire H pași."""
    a = .5 ** (1 / H); k = np.isfinite(x); n = lfilter([1], [1, -a], np.where(k, x, 0.)); d = lfilter([1], [1, -a], k.astype(float)); return np.where(d >= 20, n / np.maximum(d, 1e-300), np.nan)
def baza(F, n, H_s, din="bi", ies=2):
    """Baza în pb pe grila de o secundă: baza[i] = cunoscută la ora i secunde, din citirile de până la i - ies."""
    x = F.P[n]; g = np.arange(0, F.T // 1000 + 1) * 1000; bid, ask, ok = la(x["tq"], x["bid"], g), la(x["tq"], x["ask"], g), la(x["tq"], x["qok"].astype(float), g); mid = np.where(ok == 1, (bid + ask) / 2, np.nan)
    r = la(x["tb"], x["bi"], g) if din == "bi" else la(x["tm"], x["mk"], g); y = 1e4 * np.log(mid / r); y[~F.bun(n, g, 0)] = np.nan; b = ema(y, H_s); return np.r_[np.full(ies, np.nan), b[:-ies]], y, mid, r
