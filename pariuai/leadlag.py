"""Harta relațiilor, învățată din date: ce piețe se mișcă ÎNAINTEA altora.
Pentru fiecare zi, folosește doar cele 30 de zile dinainte (fără viitor): corelația dintre randamentul unei piețe
acum și randamentul celorlalte cu 1, 2, 3 ore în urmă. Păstrează cei mai puternici 5 „lideri” ai fiecărei piețe
și transformă mișcarea lor recentă într-o predicție pentru piața urmăritoare."""
import numpy as np
import pandas as pd

LAGS = (1, 2, 3)
TOP_K = 5
MIN_CORR = 0.05
WINDOW = 720  # 30 de zile de bare orare


def _weights(Z: np.ndarray, lag: int):
    """Z: bare x piețe (standardizat). Întoarce matricea țintă x sursă a corelațiilor la decalajul `lag`."""
    A, B = Z[lag:], Z[:-lag]
    n = len(A)
    if n < 50:
        return None
    C = (A.T @ B) / n
    np.fill_diagonal(C, 0.0)  # propria inerție nu e „relație”
    # se păstrează doar legăturile mult peste ce ar da întâmplarea (sute de piețe = mii de perechi testate)
    C[np.abs(C) < max(MIN_CORR, 4.0 / np.sqrt(n))] = 0.0
    if C.shape[1] > TOP_K:
        idx = np.argpartition(-np.abs(C), TOP_K, axis=1)[:, TOP_K:]
        np.put_along_axis(C, idx, 0.0, axis=1)
    s = np.abs(C).sum(axis=1, keepdims=True)
    return np.divide(C, s, out=np.zeros_like(C), where=s > 0), C


def compute(R: pd.DataFrame, window: int = WINDOW):
    """R: randamente logaritmice orare (index = ts ms, coloane = piețe).
    Întoarce ({'ll_1','ll_2','ll_3'}: DataFrame-uri ca R) și harta celor mai noi relații."""
    R = R.sort_index()
    cols = list(R.columns)
    out = {f"ll_{L}": pd.DataFrame(np.nan, index=R.index, columns=cols) for L in LAGS}
    if len(R) < 250 or len(cols) < 2:
        return out, []
    vals = R.values
    day = (R.index.values // 86_400_000).astype(np.int64)
    days = np.unique(day)
    latest_map = None
    for d in days:
        rows = np.where(day == d)[0]
        start = rows[0]
        lo = max(0, start - window)
        if start - lo < 200:  # prea puțin istoric înainte de ziua asta
            continue
        win = np.nan_to_num(vals[lo:start])
        mu, sd = win.mean(0), win.std(0)
        sd[sd == 0] = 1.0
        Z = (win - mu) / sd
        for L in LAGS:
            res = _weights(Z, L)
            if res is None:
                continue
            Wn, C = res
            # predicția pentru bara următoare a fiecărei piețe = suma ponderată a mișcărilor liderilor (cu L-1 bare în urmă)
            src_rows = rows - (L - 1)
            ok = src_rows >= 0
            src = np.nan_to_num(vals[src_rows[ok]]) / sd  # randament standardizat al liderilor
            pred = src @ Wn.T
            out[f"ll_{L}"].iloc[rows[ok]] = pred
            if d == days[-1] and L == 1:
                latest_map = C
    harta = []
    if latest_map is not None:
        for i, tgt in enumerate(cols):
            for j in np.nonzero(latest_map[i])[0]:
                harta.append({"urmator": tgt, "lider": cols[j], "corelatie": round(float(latest_map[i, j]), 3)})
        harta.sort(key=lambda x: -abs(x["corelatie"]))
    return out, harta[:60]
