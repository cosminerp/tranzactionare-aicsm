"""Măsurătoarea comună: t Newey-West, perioade, martori, cost. Vezi protocol.json."""
import math
import numpy as np
ZI = 86_400
PER = {"pana_in_2020": (0, 2020), "2021_2023": (2021, 2023), "din_2024": (2024, 9999)}


def an_zi(zile):
    return np.asarray(zile, "datetime64[D]").astype("datetime64[Y]").astype(int) + 1970


def sumar(x, lag=4):
    x = np.asarray(x, float); q = len(x)
    if q < 20 or x.std() == 0:
        return {"saptamani": q}
    e = x - x.mean()
    s2 = e @ e / q + 2 * sum((1 - L / (lag + 1)) * (e[L:] @ e[:-L]) / q for L in range(1, lag + 1))
    se = math.sqrt(max(s2, 1e-18) / q); c = np.cumsum(x)
    return {"saptamani": q, "net_pct_an": round(5200 * x.mean(), 1), "interval95_pct_an": [round(5200 * (x.mean() - 1.96 * se), 1), round(5200 * (x.mean() + 1.96 * se), 1)],
            "vol_pct_an": round(100 * x.std() * 52 ** .5, 1), "sharpe": round(x.mean() / x.std() * 52 ** .5, 2), "t": round(x.mean() / se, 2),
            "scadere_max_pct": round(100 * float((np.maximum.accumulate(np.maximum(c, 0)) - c).max()), 1), "sapt_plus_pct": round(100 * float((x > 0).mean()), 1)}


def pval(t):
    return math.erfc(abs(t) / 2 ** .5)


def holm(p):
    o, m, k, out = sorted(p, key=p.get), len(p), 0., {}
    for i, s in enumerate(o):
        k = max(k, min(1., (m - i) * p[s])); out[s] = round(k, 4)
    return out


def m1(V, R, S, per, nr=2000, seed=20261224):
    """Deplasări circulare: V poziții, R randamente (NaN=0), S suport (zile/săptămâni în univers), per = eticheta perioadei pe rând.
    Întoarce suma brută pentru fiecare martor și suma reală, pe același suport."""
    rnd = np.random.default_rng(seed); tot = np.zeros(nr); real = 0.
    R = np.where(np.isfinite(R), R, 0.)
    for p in np.unique(per):
        u = rnd.random(nr); rows = per == p
        for j in np.flatnonzero((V[rows] != 0).any(0)):
            k = S[rows, j]; v, r = V[rows, j][k], R[rows, j][k]; L = len(v)
            f = np.fft.irfft(np.conj(np.fft.rfft(v)) * np.fft.rfft(r), L) if L > 1 else np.array([v @ r])   # f[k] = Σ v[i] r[i+k]
            real += v @ r; tot += f[(u * L).astype(int) % len(f)]
    return tot, real


def m2(brut, cost, nr=2000, seed=20261225):
    rnd = np.random.default_rng(seed); q = len(brut); bl = np.arange(q) // 4
    return np.array([(brut * rnd.choice([-1, 1], bl[-1] + 1)[bl] - cost).mean() for _ in range(nr)])
