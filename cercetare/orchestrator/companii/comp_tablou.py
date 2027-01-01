"""Tabelul agentului pe companii: trăsături știute la închiderea zilei t, câștigul de la deschiderea t+1 la deschiderea t+2. numpy + pandas; aceeași funcție pe calculator și în laborator."""
import json, os, sys, time
from pathlib import Path
import numpy as np, pandas as pd
AICI = Path(__file__).resolve().parent; DOSAR = Path(os.environ.get("COMP_DOSAR") or AICI / "companii")
KRAKEN = ["NVDA", "TSLA", "GOOGL", "AAPL", "MSTR", "MU", "COIN", "META", "INTC", "HOOD", "AMZN", "MRVL", "AMD", "PLTR", "SNDK", "CRCL", "NBIS"]
ACOPERIRE = ["SPY", "QQQ"]; DE_LA = {"NBIS": "2024-10-21", "SNDK": "2025-02-24"}                      # înainte era altă companie sub același simbol
ETF = {"SPY", "QQQ", "IWM", "DIA", "SOXL", "SOXS", "SMH", "SOXX", "EWY", "EWZ", "GLD", "TLT", "HYG", "LQD", "UUP", "USO", "XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC", "BTC-USD", "ETH-USD", "000660.KS", "005930.KS"}
F = np.float32
def df(x): return pd.DataFrame(np.asarray(x, np.float64))
def rol(x, k, m=None): return df(x).rolling(k, min_periods=m or min(k, max(2, int(k * .7))))
def suma(x, k): return rol(x, k).sum().to_numpy()
def incarca(dosar=DOSAR, pana=None):
    z = np.load(dosar / "pret.npz", allow_pickle=False); T = pd.DatetimeIndex(z["zile"]); P = [str(x) for x in z["piete"]]; n = len(T) if pana is None else int(np.searchsorted(T, pd.Timestamp(pana), "right"))
    Q = {k: z[k][:n].astype(np.float64) for k in "ohlcav"}; T = T[:n]
    for p, zi in DE_LA.items():
        if p in P: j = P.index(p); i = T.searchsorted(pd.Timestamp(zi)); [Q[k].__setitem__((slice(0, i), j), np.nan) for k in Q]
    for k in "ohlca": Q[k][~(Q[k] > 0)] = np.nan
    rau = (Q["h"] < np.maximum(Q["o"], Q["c"]) * .999) | (Q["l"] > np.minimum(Q["o"], Q["c"]) * 1.001); Q["h"] = np.where(rau, np.fmax(Q["o"], Q["c"]), Q["h"]); Q["l"] = np.where(rau, np.fmin(Q["o"], Q["c"]), Q["l"])
    m = pd.read_csv(dosar / "companii_membri.csv", parse_dates=["opt_in", "opt_out"]); M = np.zeros((n, len(P)), bool); ix = {p: j for j, p in enumerate(P)}
    for s, a, b in zip(m.symbol, m.opt_in, m.opt_out):
        j = ix.get(str(s).replace(".", "-"))
        if j is not None: M[T.searchsorted(a):(n if pd.isna(b) else T.searchsorted(b)), j] = True
    return T, P, Q, M
def tablou(T, P, Q, M):
    n, N = Q["c"].shape; ix = {p: j for j, p in enumerate(P)}; c, a = Q["c"], Q["a"]; k = a / c; ao, ah, al = Q["o"] * k, Q["h"] * k, Q["l"] * k; la = np.log(a); r = np.full((n, N), np.nan); r[1:] = la[1:] - la[:-1]
    on = np.full((n, N), np.nan); on[1:] = np.log(ao[1:]) - la[:-1]; zi = la - np.log(ao); rau = np.abs(r) > 1.2; r[rau] = on[rau] = zi[rau] = np.nan                       # divizări neajustate
    dv = c * Q["v"]; spy = ix["SPY"]; rm = np.nan_to_num(r[:, spy]); r0, on0, zi0 = np.nan_to_num(r).clip(-.5, .5), np.nan_to_num(on).clip(-.5, .5), np.nan_to_num(zi).clip(-.5, .5)
    v60, v20, v252 = (rol(np.where(np.isfinite(r), r0, np.nan), q, int(q * .8)).std().to_numpy() for q in (60, 20, 252)); v60 = np.clip(v60, .004, .2); dv60 = rol(dv, 60, 40).median().to_numpy()
    fel = np.array([p not in ETF and not p.startswith("^") for p in P]); kr = np.array([p in KRAKEN for p in P]); ist = np.cumsum(np.isfinite(r), 0) >= 252
    E = (M | kr[None]) & fel[None] & ist & np.isfinite(c) & (dv60 > 2e6) & np.isfinite(v60) & np.isfinite(r)
    mm = rol(rm[:, None], 120, 80).mean().to_numpy(); vm = rol(rm[:, None], 120, 80).var().to_numpy(); rx = rol(r0 * rm[:, None], 120, 80).mean().to_numpy() - rol(r0, 120, 80).mean().to_numpy() * mm; b1 = np.clip(.8 * rx * 120 / 119 / vm + .2, -.5, 3.5)
    bt = np.vstack([np.ones((1, N)), b1[:-1]]); bt[~np.isfinite(bt)] = 1; e = r0 - bt * rm[:, None]; ve = np.clip(rol(e, 60, 40).std().to_numpy(), .003, .2)
    X, nume = [], []; rows = np.flatnonzero(E.ravel())
    def rang(nm, x): y = df(np.where(E & np.isfinite(x), x, np.nan)).rank(axis=1, pct=True).to_numpy(F).ravel()[rows] - .5; X.append(np.nan_to_num(y) * 2); nume.append("r_" + nm)
    def brut(nm, x, t=3.): X.append((np.clip(np.nan_to_num(x), -t, t) / t * 1.5).astype(F).ravel()[rows]); nume.append("b_" + nm)
    for q in (1, 2, 3, 5, 10, 21, 42, 63, 126, 252): z = suma(e, q) / (ve * q ** .5); rang(f"rez{q}", z); q in (1, 3, 5, 21, 63, 252) and brut(f"rez{q}", z)
    for q in (1, 5, 21, 126, 252): brut(f"pret{q}", suma(r0, q) / (v60 * q ** .5))
    rang("mom12_1", (suma(e, 252) - suma(e, 21)) / (ve * 231 ** .5)); rang("mom6_1", (suma(e, 126) - suma(e, 21)) / (ve * 105 ** .5)); rang("vechi36_12", suma(e, 756) - suma(e, 252))
    for q in (1, 5, 21, 63, 126): rang(f"noapte{q}", suma(on0, q) / (v60 * q ** .5)); rang(f"zi{q}", suma(zi0, q) / (v60 * q ** .5))
    rang("vol60", v60); rang("vol20_60", v20 / v60); rang("vol60_252", v60 / v252); rang("idio", ve / v60); rang("lat", rol(np.log(ah / al), 10, 7).mean().to_numpy() / v60)
    vz = np.log(dv / dv60); rang("volum1", vz); rang("volum5", rol(vz, 5, 3).mean().to_numpy()); rang("volum21_252", rol(dv, 21, 15).mean().to_numpy() / rol(dv, 252, 180).mean().to_numpy()); sg = np.sign(e) * np.nan_to_num(np.exp(np.clip(vz, -3, 3))); rang("semn5", suma(sg, 5)); rang("semn21", suma(sg, 21))
    for q in (63, 252): hi, lo = rol(ah, q).max().to_numpy(), rol(al, q).min().to_numpy(); rang(f"sus{q}", np.log(a / hi) / v60); rang(f"jos{q}", np.log(a / lo) / v60)
    rang("max21", rol(r0, 21).max().to_numpy() / v60); rang("min21", rol(r0, 21).min().to_numpy() / v60); rang("strambatate", rol(e, 126).skew().to_numpy()); rang("beta", b1); rang("marime", np.log(dv60)); rang("amihud", rol(np.abs(r0) / np.maximum(dv, 1e5), 60, 40).mean().to_numpy())
    sez = np.nanmean(np.stack([np.vstack([np.full((252 * q - 21, N), np.nan), (suma(e, 21) / (ve * 21 ** .5))[:max(0, n - 252 * q + 21)]])[:n] for q in (1, 2, 3)]), 0) if n > 800 else np.zeros((n, N)); rang("luna_asta", sez)
    vo = np.clip(rol(on0, 60, 40).std().to_numpy(), .002, .2); vo = np.vstack([vo[:1], vo[:-1]]); g = on0 / vo; ev = (np.abs(g) > 3.5) & (vz > .55); u = np.full(N, np.nan); ult, vechi = np.zeros((n, N)), np.zeros((n, N)); s = np.zeros(N); d = np.full(N, 250.)
    for i in range(n): d = np.minimum(d + 1, 250); q = ev[i]; d[q] = 0; s[q] = np.clip(g[i][q], -8, 8) * vo[i][q] / v60[i][q]; ult[i] = s; vechi[i] = d
    brut("vestea", np.nan_to_num(ult * np.exp(-vechi / 30)), 4.); brut("vestea_reactie", np.nan_to_num(ult * (vechi < 3)), 4.); brut("ciclu_sin", np.sin(2 * np.pi * np.minimum(vechi, 126) / 63) * (vechi < 126), 1.); brut("ciclu_cos", np.cos(2 * np.pi * np.minimum(vechi, 126) / 63) * (vechi < 126), 1.); brut("aproape_raport", np.exp(-((vechi - 61) / 5.) ** 2), 1.)
    C = {}; vs = np.clip(rol(rm[:, None], 60, 40).std().to_numpy()[:, 0], .003, .1)
    for q in (1, 5, 21, 63, 252): C[f"piata{q}"] = suma(rm[:, None], q)[:, 0] / (vs * q ** .5)
    def s_(p): return Q["c"][:, ix[p]] if p in ix else np.full(n, np.nan)
    vix = df(s_("^VIX")).ffill().to_numpy()[:, 0]; lv = np.log(vix); C["vix"] = (lv - np.log(18)) / .4; C["vix5"] = (lv - np.r_[np.full(5, np.nan), lv[:-5]]) / .15; C["vix21"] = (lv - np.r_[np.full(21, np.nan), lv[:-21]]) / .25; v3 = df(s_("^VIX3M")).ffill().to_numpy()[:, 0]; C["vix_panta"] = np.log(vix / v3) / .1
    tn = df(s_("^TNX")).ffill().to_numpy()[:, 0]; C["dobanda21"] = (tn - np.r_[np.full(21, np.nan), tn[:-21]]) / .3
    for p, q in (("QQQ", 21), ("IWM", 21), ("HYG", 21), ("GLD", 21)): j = ix.get(p); C[f"{p}_{q}"] = (suma(r0[:, [j]], q)[:, 0] - (suma(rm[:, None], q)[:, 0] if p in ("QQQ", "IWM") else 0)) / (.02 if p != "GLD" else .04) if j is not None else np.zeros(n)
    em = np.where(E, e, np.nan); C["dispersie"] = np.log(np.nanmean(rol(np.nanstd(em, 1)[:, None], 21, 15).mean().to_numpy(), 1) / .016) / .35; ma = rol(a, 200, 150).mean().to_numpy(); C["latime"] = (np.nanmean(np.where(E, a > ma, np.nan), 1) - .6) / .2; C["rev_piata"] = np.nan_to_num(np.nanmean(np.where(E, np.sign(e) * np.sign(np.vstack([np.zeros((1, N)), e[:-1]])), np.nan), 1)) / .05
    CZ = np.stack([np.clip(np.nan_to_num(x), -3, 3) / 2 for x in C.values()], 1).astype(F); nume += ["p_" + x for x in C]
    fw = np.full((n, N), np.nan); fw[:-2] = ao[2:] / ao[1:-1] - 1; fw[np.abs(fw) > 2.3] = np.nan; lipsa = E & ~np.isfinite(fw); fw = np.where(lipsa, 0., fw)
    X = np.concatenate([np.stack(X, 1), CZ[rows // N]], 1).astype(F); X[~np.isfinite(X)] = 0
    bq = None
    q_ = ix["QQQ"]; rq = np.nan_to_num(r[:, q_]); dq = rq - rm * 1.0; vq = rol(dq[:, None], 120, 80).var().to_numpy(); cq = rol(e * dq[:, None], 120, 80).mean().to_numpy() - rol(e, 120, 80).mean().to_numpy() * rol(dq[:, None], 120, 80).mean().to_numpy(); bq = np.clip(.8 * cq / vq, -2, 4)
    return dict(X=X, rows=rows, nume=np.array(nume), E=E, v60=v60.astype(F), b1=np.nan_to_num(b1, nan=1.).astype(F), bq=np.nan_to_num(bq).astype(F), dv60=dv60.astype(F), fw=fw.astype(F), CZ=CZ, seq=np.stack([np.clip(e / ve, -6, 6), np.clip(on0 / v60, -6, 6), np.clip(zi0 / v60, -6, 6), np.clip(np.nan_to_num(vz), -3, 3), np.clip(np.nan_to_num(np.log(ah / al)) / v60 - 1.5, -2, 4)], -1).astype(np.float16), rm=rm.astype(F))
if __name__ == "__main__":
    t0 = time.time(); pana = sys.argv[1] if len(sys.argv) > 1 else None; iese = sys.argv[2] if len(sys.argv) > 2 else "tablou.npz"; T, P, Q, M = incarca(pana=pana); A = tablou(T, P, Q, M)
    np.savez(DOSAR / iese, T=np.array([str(x.date()) for x in T]), P=np.array(P), **A); print(iese, A["X"].shape, "companii pe zi", round(len(A["rows"]) / max(1, A["E"].any(1).sum())), round(time.time() - t0), "s", flush=True)
