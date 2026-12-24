"""Trendul săptămânal cu stop / țintă / mărime HAR. Vezi protocol.json. -> rezultat_p1.json"""
import json, math, os, sys
import numpy as np, pandas as pd
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [A, os.path.join(A, "..", "copie")]
from pariuai.directia_lenta import tinte, STAB          # regula înghețată, nemodificată
from date_binance import citeste, Panou, ZI, W
from masura import sumar, an_zi, PER, pval, holm
EPS = 1e-7


def har(P):
    """vol pe 7 zile, pe matricea zile x monede, cunoscută la închiderea zilei; reantrenare trimestrială."""
    C, H, L, V = (pd.DataFrame(getattr(P, k)) for k in "chlv")
    r = np.log(C).diff(); e2 = (r ** 2).ewm(alpha=.06, ignore_na=False).mean().where(C.notna())
    pk = np.log(H / L) ** 2 / (4 * np.log(2)); n = C.notna().cumsum()
    F = [np.log(pk + EPS)] + [np.log(pk.rolling(k, min_periods=m).mean() + EPS) for k, m in ((7, 5), (30, 20), (90, 40))] + [np.log(e2 + EPS)]
    X = np.stack([f.where(C.notna()).to_numpy() for f in F], -1); del F
    y = np.log(pk.shift(-7).rolling(7, min_periods=7).mean() + EPS).to_numpy()
    ok = ((V.rolling(30, min_periods=20).median() >= 1e6) & (n >= 60)).to_numpy() & np.isfinite(X).all(-1)
    ew = np.sqrt(e2.to_numpy() * 7); v = np.where(n.to_numpy() >= 20, ew, np.nan); info = {}
    data = pd.to_datetime(P.zile, unit="D"); q = data.to_period("Q")
    for z in q.unique():
        k = np.flatnonzero(q == z); a = ok & np.isfinite(y); a[max(k[0] - 10, 0):] = False; i, j = np.nonzero(a)
        if len(i) < 2000: info[str(z)] = 0; continue
        w = 1 / np.bincount(i)[i]; M = np.column_stack([np.ones(len(i)), X[i, j]]); t = y[i, j]
        b = np.linalg.solve(M.T @ (M * w[:, None]), M.T @ (t * w)); s2 = float((w * (t - M @ b) ** 2).sum() / w.sum())
        p = np.exp((b[0] + X[k] @ b[1:] + s2 / 2) / 2) * 7 ** .5; v[k] = np.where(np.isfinite(p), p, v[k]); info[str(z)] = len(i)
    return v, info


def baza(P):
    D = P.saptamani(0); T = [int(q) * W for q in range(-(-P.z0 // 7), (P.z1 + 1) // 7 - 1)]; ix = {s: i for i, s in enumerate(P.nume)}
    w = np.zeros((len(T), P.m)); tr = np.zeros_like(w); U = np.zeros_like(w, bool); LQ = np.zeros_like(U); sd = np.full_like(w, np.nan)
    for i, t in enumerate(T):
        x = tinte(D, t)
        for k, (s, q) in enumerate(x.items()):
            j = ix[s]; U[i, j] = True; w[i, j] = q["pondere"]; tr[i, j] = q["trend"]; LQ[i, j] = k < 5; b = D[s]
            sd[i, j] = np.std([b[t - k * W][0] / b[t - (k + 1) * W][0] - 1 for k in range(12) if t - k * W in b and t - (k + 1) * W in b])
    return np.array(T), w, tr, U, LQ, sd


def bare(P, T):
    """a = ziua intrării; O,H,L,C [săptămână, zi 0..6, monedă] relative la deschiderea de intrare; Y = randamentul fără stop."""
    a = T // ZI + 7 - P.z0; q = np.full((4, len(T), 7, P.m), np.nan); Y = np.full((len(T), P.m), np.nan)
    for i, x in enumerate(a):
        s = np.where(P.bara[x], P.P[x], np.nan); Y[i] = P.P[min(x + 7, P.n)] / s - 1
        for f, k in enumerate("ohlc"): q[f, i] = getattr(P, k)[x:x + 7] / s
    return q, Y


def iesiri(B, Y, sens, js, jt):
    """js, jt = nivelul relativ al stopului și al țintei. Întoarce randament brut, ziua ieșirii (7 = niciuna), felul (0/1 stop/2 țintă)."""
    O, H, L, _ = B; y = Y.copy(); zi = np.full(Y.shape, 7); fel = np.zeros(Y.shape, int); lg = sens > 0
    for d in range(7):
        viu = (zi == 7) & (sens != 0) & np.isfinite(O[:, d]) & np.isfinite(Y)
        s = viu & np.where(lg, L[:, d] <= js, H[:, d] >= js)
        t = viu & ~s & (np.where(lg, H[:, d] >= jt, L[:, d] <= jt) if jt is not None else False)
        y[s] = np.where(lg, np.minimum(js, O[:, d]), np.maximum(js, O[:, d]))[s] - 1
        if jt is not None: y[t] = jt[t] - 1
        zi[s | t] = d; fel[s] = 1; fel[t] = 2
    return y, zi, fel


def cont(w, LQ, Y, zi=None, fel=None):
    """brut și cost pe celule. Fără ieșiri = exact contul din strategii/partea1.py."""
    if zi is None: zi, fel = np.full(w.shape, 7), np.zeros(w.shape, int)
    y = np.where(np.isfinite(Y), Y, 0.); iesit = zi < 7; hs = np.where(LQ, 2.5, 10.) * 1e-4
    rest = np.vstack([np.zeros(w.shape[1]), np.where(iesit, 0., w)[:-1]])
    c = np.abs(w - rest) * (8e-4 + hs) + np.abs(w) * np.where(fel == 1, 5e-4 + 2 * (3e-4 + hs), np.where(iesit, 8e-4 + hs, 0.))
    return w * y, c + np.maximum(w, 0) * .10 / 52 * np.where(iesit, (zi + 1) / 7, 1.)


def zilnic(B, Y, w, y, zi, cost, act):
    """capitalul la închiderea fiecărei zile; costul săptămânii se pune în prima zi"""
    C = B[3].copy(); poz = np.empty((len(w), 7)); ult = np.ones(Y.shape)
    for d in range(7):
        ult = np.where(np.isfinite(C[:, d]), C[:, d], ult); poz[:, d] = np.where(np.isfinite(Y), w * np.where(zi <= d, y, ult - 1), 0.).sum(1) - cost.sum(1)
    poz[:, 6] = (w * np.where(np.isfinite(y), y, 0) - cost).sum(1); net = poz[:, 6]
    e = (np.concatenate([[0], np.cumsum(net[act])[:-1]])[:, None] + poz[act]).ravel()
    return round(100 * float((np.maximum.accumulate(np.maximum(e, 0)) - e).max()), 1)


def dsharpe(x, y, lag=4):
    """Sharpe(x)-Sharpe(y) anual, t prin metoda delta + Newey-West"""
    M = np.column_stack([x, y, x * x, y * y]); m = M.mean(0); n = len(x); E = M - m; S = E.T @ E / n
    for l in range(1, lag + 1): G = E[l:].T @ E[:-l] / n; S += (1 - l / (lag + 1)) * (G + G.T)
    vx, vy = m[2] - m[0] ** 2, m[3] - m[1] ** 2
    g = np.array([m[2] / vx ** 1.5, -m[3] / vy ** 1.5, -m[0] / 2 / vx ** 1.5, m[1] / 2 / vy ** 1.5]); d = m[0] / vx ** .5 - m[1] / vy ** .5
    return d * 52 ** .5, d / math.sqrt(g @ S @ g / n)


sh = lambda x: x.mean(-1) / x.std(-1) * 52 ** .5


def main():
    d, _ = citeste(STAB); P = Panou(d); del d
    T, w, tr, U, LQ, sd = baza(P); B, Y = bare(P, T); v, info = har(P); an = an_zi(T // ZI + 7)
    v7 = v[T // ZI + 6 - P.z0]; lipsa = U & ~np.isfinite(v7); v7 = np.where(np.isfinite(v7), v7, sd); sens = np.sign(w)
    N = np.maximum(U.sum(1), 1)[:, None]; act = U.any(1); per = np.digitize(an, [2021, 2024])
    wh = np.where(U, tr * np.minimum(1, .10 / np.where(U, v7, 1)) / N, 0.)
    niv = lambda k: np.exp(-k * sens * np.where(U, v7, 0)); VAR = {"V0_fara_stop": (w, None, None), "V1_stop_fix_10": (w, 1 - .10 * sens, None), "V2_stop_1vol": (w, niv(1), None), "V3_stop_2vol": (w, niv(2), None),
           "V4_stop_2vol_tinta_2vol": (w, niv(2), niv(-2)), "V5_marime_HAR": (wh, None, None)}
    R, NET, X = {}, {}, {}
    for k, (q, js, jt) in VAR.items():
        y, zi, fel = (Y, np.full(Y.shape, 7), np.zeros(Y.shape, int)) if js is None else iesiri(B, Y, sens, js, jt)
        g, c = cont(q, LQ, y, zi, fel); n = (g - c).sum(1)[act]; NET[k] = n; X[k] = (q, y, zi, fel); s = sumar(n); p = (q != 0) & act[:, None]; z5 = max(1, round(.05 * len(n)))
        R[k] = {**s, "brut_pct_an": round(5200 * g.sum(1)[act].mean(), 1), "cost_pct_an": round(5200 * c.sum(1)[act].mean(), 1), "scadere_max_zilnica_pct": zilnic(B, Y, q, y, zi, c, act), "cea_mai_rea_sapt_pct": round(100 * n.min(), 2),
                "media_cele_mai_rele_5pct_sapt": round(100 * np.sort(n)[:z5].mean(), 2), "net_pe_scadere": round(s["net_pct_an"] / s["scadere_max_pct"], 2), "expunere_medie": round(float(np.abs(q[act]).sum(1).mean()), 3),
                "iesiri_stop_pct": round(100 * float((fel[p] == 1).mean()), 1), "iesiri_tinta_pct": round(100 * float((fel[p] == 2).mean()), 1),
                "perioade": {a: sumar(n[(an[act] >= l) & (an[act] <= h)]) for a, (l, h) in PER.items()}}
        if (fel == 1).any():                             # ce ar fi făcut poziția oprită dacă rămânea
            m = (fel == 1) & p; R[k]["dupa_stop"] = {"randament_la_stop_pct": round(100 * float((sens * y)[m].mean()), 2), "randament_fara_stop_pct": round(100 * float((sens * Y)[m].mean()), 2), "reveniri_pct": round(100 * float(((sens * Y)[m] > (sens * y)[m]).mean()), 1)}
    n0 = NET["V0_fara_stop"]; rnd = np.random.default_rng(20261224); q = len(n0); a = per[act]
    st = rnd.integers(0, q, (5000, -(-q // 4))); ix = ((st[..., None] + np.arange(4)) % q).reshape(5000, -1)[:, :q]
    pv = {}
    for k in list(VAR)[1:]:
        n = NET[k]; ds, t = dsharpe(n, n0); b = sh(n[ix]) - sh(n0[ix]); df = sumar(n - n0); pv[k] = pval(t); e = n * n0.std() / n.std() - n0
        R[k]["fata_de_V0"] = {"net_pct_an": df["net_pct_an"], "t_net": df["t"], "dif_sharpe": round(ds, 3), "t_sharpe": round(t, 2), "p": round(pv[k], 4), "bootstrap95": [round(float(z), 3) for z in np.quantile(b, [.025, .975])],
                              "net_la_aceeasi_volatilitate_pct_an": round(5200 * e.mean(), 1), "dif_sharpe_perioade": [round(float(sh(n[a == z]) - sh(n0[a == z])), 3) for z in range(3)]}
        s_real = float(sh(n)); w1, y1, zi1, fel1 = X[k]; m = []
        gr = [np.nonzero((sens == s) & (per[:, None] == z) & act[:, None] & np.isfinite(Y)) for s in (-1, 1) for z in range(3)]
        Od = np.stack([np.where(np.isfinite(B[0][:, z]), B[0][:, z], 1 + np.nan_to_num(Y)) - 1 for z in range(7)] + [Y])
        for _ in range(500):
            if k == "V5_marime_HAR":
                ra = np.divide(wh, w, out=np.zeros_like(w), where=w != 0); w2 = np.zeros_like(w)
                for i, j in gr: w2[i, j] = w[i, j] * ra[i, j][rnd.permutation(len(i))]
                g, c = cont(w2, LQ, Y)
            else:
                z2, f2, y2 = np.full(Y.shape, 7), np.zeros(Y.shape, int), Y.copy()
                for i, j in gr:
                    o = rnd.permutation(len(i)); z2[i, j] = zi1[i, j][o]; f2[i, j] = fel1[i, j][o]; y2[i, j] = Od[z2[i, j], i, j]
                g, c = cont(w, LQ, y2, z2, f2)
            m.append(float(sh((g - c).sum(1)[act])))
        R[k]["martor"] = {"sharpe_mediu": round(float(np.mean(m)), 3), "peste_pct": round(100 * float((np.array(m) < s_real).mean()), 1)}
    h = holm(pv)
    for k in pv:
        f = R[k]["fata_de_V0"]; dp = f["dif_sharpe_perioade"]; f["p_holm"] = h[k]
        R[k]["TRECE"] = bool(f["dif_sharpe"] > 0 and h[k] < .05 and sum(z > 0 for z in dp) >= 2 and dp[2] > 0 and f["t_net"] > -1.645 and R[k]["martor"]["peste_pct"] >= 95 and R[k]["net_pct_an"] > 0)
    d4 = sumar(NET["V4_stop_2vol_tinta_2vol"] - NET["V3_stop_2vol"]); ds = dsharpe(NET["V4_stop_2vol_tinta_2vol"], NET["V3_stop_2vol"])
    m = U & np.isfinite(Y); ly = np.abs(np.log(np.maximum(1 + np.where(m, Y, 0), 1e-9)))
    con = {"HAR": v7, "abatere_12_sapt": sd}; cal = {k: {"corelatie_rang_cu_|randament|": round(float(pd.Series(x[m]).corr(pd.Series(ly[m]), method="spearman")), 3), "mediana_pct": round(100 * float(np.median(x[m])), 1)} for k, x in con.items()}
    out = {"saptamani": int(act.sum()), "variante": R, "V4_fata_de_V3": {"net_pct_an": d4["net_pct_an"], "t": d4["t"], "dif_sharpe": round(ds[0], 3), "t_sharpe": round(ds[1], 2)}, "volatilitatea": cal,
           "har": {"randuri_antrenare": info, "celule_fara_vol": int(lipsa.sum()), "celule": int(U.sum())}}
    json.dump(out, open(os.path.join(A, "rezultat_p1.json"), "w"), ensure_ascii=False, indent=1)
    os.makedirs(os.path.join(A, "..", "lucru"), exist_ok=True); np.savez_compressed(os.path.join(A, "..", "lucru", "p1.npz"), T=T[act], v7=v7, U=U, sd=sd, **NET)


if __name__ == "__main__":
    main()
