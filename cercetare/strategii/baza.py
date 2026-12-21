"""Încărcarea datelor și motorul de backtest pe zile (protocol strategii-noi-1)."""
import gzip, numpy as np, pandas as pd
D = "/mnt/user-data/uploads/d/AITrading_lucru/modele/strat/"
H = 3_600_000
def incarca():
    cd = pd.read_csv(D + "candles.csv.gz")
    C = cd.pivot(index="ts", columns="symbol", values="c").sort_index()
    V = cd.pivot(index="ts", columns="symbol", values="v").reindex(C.index)
    HI = cd.pivot(index="ts", columns="symbol", values="h").reindex(C.index)
    LO = cd.pivot(index="ts", columns="symbol", values="l").reindex(C.index)
    full = np.arange(C.index.min(), C.index.max() + H, H)
    C = C.reindex(full); V = V.reindex(full); HI = HI.reindex(full); LO = LO.reindex(full)
    fd = pd.read_csv(D + "funding.csv.gz")
    F = fd.pivot_table(index="ts", columns="symbol", values="rate").reindex(full).reindex(columns=C.columns)
    sp = pd.read_csv(D + "spread_zi.csv.gz")
    return C, V, HI, LO, F, sp
def cost_pe_piata(sp, cols, zile=14):
    """Costul dus-întors (fracție): 2×5 + 2×3 pb + spreadul median din primele `zile` zile cu spread măsurat."""
    z0 = sp.zi.min()
    s = sp[sp.zi < z0 + zile].groupby("symbol").spread_med.median()
    med = s.median()
    spr = pd.Series({c: s.get(c, np.nan) for c in cols}).fillna(s.max() if len(s) else 0.005)
    return (16e-4 + spr), spr, med
