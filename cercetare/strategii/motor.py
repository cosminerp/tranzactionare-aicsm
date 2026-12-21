import numpy as np, pandas as pd
from baza import *
C, V, HI, LO, F, sp = incarca()
COST, SPR, _ = cost_pe_piata(sp, C.columns)
R = C.pct_change(fill_method=None)                      # randamentul barei t: de la închiderea t−1 la închiderea t
VALID = C.notna() & C.shift(1).notna()
R0 = R.where(VALID, 0.0).clip(-0.5, 0.5)
F0 = F.fillna(0.0)
T = len(C); SPLIT = C.index[int(T * 2 / 3)]              # descoperire < SPLIT ≤ verificare
ZI = (C.index // 86_400_000)
LICHIDE = SPR[SPR <= 10e-4].index
ORA = (C.index // H) % 24
def daily_close():
    """închiderea la 00:00 UTC (bara care începe la 23:00 se închide la 00:00): o valoare pe zi."""
    m = ORA == 23
    return C[m]
def pondere_zilnica(semnal_zi, univers=None, norm=True):
    """semnal_zi: DataFrame zile×piețe (index = ts al barei de 23:00, cunoscut la 00:00). → ponderi orare, valabile din bara 00:00 a zilei următoare."""
    s = semnal_zi.copy()
    if univers is not None: s = s.reindex(columns=C.columns) * np.asarray(C.columns.isin(univers), float)
    s = s.reindex(columns=C.columns).fillna(0.0)
    if norm:
        g = s.abs().sum(axis=1).replace(0, np.nan); s = s.div(g, axis=0).fillna(0.0)
    W = s.reindex(C.index).shift(1).ffill().fillna(0.0)         # decis la închiderea barei de 23:00 → aplicat de la bara următoare
    return W.where(C.notna(), 0.0)
def ruleaza(W, extra_cost=0.0):
    """→ serie zilnică a randamentului net (fracție din capitalul expus 1×) + detalii."""
    brut = (W * R0).sum(axis=1)
    dW = W.diff().abs().fillna(W.abs())
    cost = (dW * (COST + extra_cost) / 2).sum(axis=1)
    fin = (W * F0).sum(axis=1)                                    # LONG plătește finanțarea pozitivă
    net = brut - cost - fin
    z = pd.DataFrame({"brut": brut, "cost": cost, "fin": fin, "net": net}).groupby(ZI).sum()
    z["rot"] = dW.sum(axis=1).groupby(ZI).sum()
    return z
def stat(z, col="net"):
    x = z[col].values; n = len(x)
    if n < 5 or x.std() == 0: return {"zile": n}
    m, s = x.mean(), x.std(ddof=1); t = m / s * np.sqrt(n)
    eq = np.cumsum(x); dd = (eq - np.maximum.accumulate(eq)).min()
    srt = np.sort(x)
    return {"zile": n, "pe_zi_pct": round(m * 100, 3), "t": round(t, 2), "sharpe_an": round(m / s * np.sqrt(365), 2),
            "total_pct": round(x.sum() * 100, 1), "dd_pct": round(dd * 100, 1), "fara_cea_mai_buna_pct": round((x.sum() - srt[-1]) / (n - 1) * 100, 3),
            "pe_plus_pct": round((x > 0).mean() * 100, 0), "rotatie_zi": round(z["rot"].mean(), 2) if "rot" in z else None}
def imparte(z):
    zs = SPLIT // 86_400_000
    return z[z.index < zs], z[z.index >= zs]
