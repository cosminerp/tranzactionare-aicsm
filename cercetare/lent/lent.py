"""Direcția lentă: tot trecutul Kraken, săptămână cu săptămână, fără vedere în viitor. Date publice; niciun ordin, nicio cheie. Vezi protocol.json."""
import json, math, os, sys, time, urllib.request
from collections import defaultdict
import numpy as np
A = os.path.dirname(os.path.abspath(__file__)); F = os.path.join(A, "saptamanal.json"); W = 7 * 86400
STAB = set("USDT USDC DAI USDG PYUSD USDS USDD TUSD USDP EURT EURC EURQ USDQ USDR EUROP AUDX USD1 RLUSD USDE UST USTC GBP EUR AUD CAD CHF JPY ZGBP ZEUR ZAUD ZCAD ZJPY TBTC WBTC PAXG XAUT USAT USDUC AUSD MUSD BUSD FDUSD KUSD".split())
def cere(u):
    for k in range(6):
        try:
            d = json.load(urllib.request.urlopen(urllib.request.Request("https://api.kraken.com/0/public/" + u, headers={"User-Agent": "TAI-cercetare"}), timeout=30))
            if not d.get("error"): return d["result"]
        except Exception: pass
        time.sleep(3 * (k + 1))
    return None
def descarca():
    P = cere("AssetPairs"); o = {}
    for k, v in sorted(P.items()):
        ws = v.get("wsname") or ""; b, _, q = ws.partition("/")
        if q != "USD" or b in STAB or v.get("aclass_base", "currency") != "currency": continue
        r = cere(f"OHLC?pair={k}&interval=10080"); time.sleep(1.1)
        if not r: continue
        L = next(x for n, x in r.items() if n != "last"); o[b] = [[int(x[0]), float(x[1]), float(x[4]), float(x[5]) * float(x[6])] for x in L[:-1]]              # fără săptămâna neterminată
    json.dump(o, open(F, "w")); return o
D = json.load(open(F)) if os.path.exists(F) else descarca()
S = sorted(D); T = sorted({r[0] // W * W + (r[0] % W) for v in D.values() for r in v}); T = list(range(T[0], T[-1] + W, W)); ix = {t: i for i, t in enumerate(T)}
n, m = len(T), len(S); O, C, V = (np.full((n, m), np.nan) for _ in range(3))
for j, s in enumerate(S):
    for t, o, c, v in D[s]:
        if t in ix and o > 0 and c > 0: O[ix[t], j], C[ix[t], j], V[ix[t], j] = o, c, v
R = np.full((n, m), np.nan); R[1:] = C[1:] / C[:-1] - 1; lC = np.log(C)
Y = np.full((n, m), np.nan); Y[:-2] = O[2:] / O[1:-1] - 1                                    # la închiderea lui i: intrare la deschiderea i+1, ieșire la deschiderea i+2
def ret(k): x = np.full((n, m), np.nan); x[k:] = lC[k:] - lC[:-k]; return x
def pe(f, k, x): y = np.full((n, m), np.nan); [y.__setitem__(i, f(x[i - k + 1:i + 1])) for i in range(k - 1, n)]; return y
with np.errstate(all="ignore"):
    import warnings; warnings.simplefilter("ignore")
    vol = pe(lambda q: np.where(np.isfinite(q).sum(0) >= 10, np.nanstd(q, 0), np.nan), 12, R); med = pe(lambda q: np.nanmedian(np.where(np.isfinite(q), q, 0), 0), 8, V); ani = np.cumsum(np.isfinite(C), 0)
    U = np.zeros((n, m), bool); LQ = np.zeros((n, m), bool)
    for i in range(n):
        ok = (ani[i] >= 26) & (med[i] >= 5e5) & np.isfinite(C[i]) & (vol[i] > 0); r = [j for j in np.argsort(-np.where(ok, med[i], -1)) if ok[j]][:40]
        if len(r) >= 5: U[i, r] = True; LQ[i, r[:5]] = True
    trend = np.nanmean([np.sign(ret(k)) for k in (2, 4, 8, 16)], 0); trend[~np.isfinite(ret(16))] = 0
    b = S.index("XBT") if "XBT" in S else S.index("BTC"); sv = np.sqrt(np.arange(1, 27)); X = [np.clip(ret(k) / (vol * math.sqrt(k)), -4, 4) for k in (1, 2, 4, 8, 16, 26)]
    mx = pe(lambda q: np.nanmax(q, 0), 26, lC); X += [vol, np.log(np.maximum(V, 1) / np.maximum(med, 1)), (lC - mx) / vol]; bt = np.column_stack([ret(k)[:, b] for k in (1, 4, 16)]); lat = np.nanmean(np.where(U, ret(4) > 0, np.nan), 1)
X = np.stack(X + [np.repeat(bt[:, [k]], m, 1) for k in range(3)] + [np.repeat(lat[:, None], m, 1)], 2); X = np.where(np.isfinite(X), X, 0.0); tinta = np.clip(Y / vol, -3, 3)
pred = np.full((n, m), np.nan); prag = np.full(n, np.nan)
for i in range(100, n):                                                                         # la săptămâna i se cunosc rezultatele rândurilor ≤ i−2 (ieșirea lor e la deschiderea lui i)
    M = U[:i - 1] & np.isfinite(tinta[:i - 1])
    if M.sum() < 2000 or not U[i].any(): continue
    x, y = X[:i - 1][M], tinta[:i - 1][M]; mu, sd = x.mean(0), x.std(0) + 1e-9; z = (x - mu) / sd; w = np.linalg.solve(z.T @ z + 100 * np.eye(z.shape[1]), z.T @ (y - y.mean())); pred[i] = ((X[i] - mu) / sd) @ w + y.mean(); prag[i] = (z @ w + y.mean()).std() + 1e-9
invata = np.where(np.isfinite(pred), np.clip(pred / prag[:, None], -1, 1), 0)
def brat(s, doar=None, k=1.0):
    u = U if doar is None else np.zeros_like(U); 
    if doar is not None: u[:, doar] = U.any(1) & np.isfinite(C[:, doar]) & (ani[:, doar] >= 26)
    N = np.maximum(u.sum(1, keepdims=True), 1); w = np.where(u, s * np.minimum(1, .10 / np.where(vol > 0, vol, 1)), 0) / N; w = np.where(np.isfinite(w), w, 0); y = np.where(np.isfinite(Y), Y, 0)
    d = np.abs(np.diff(np.vstack([np.zeros(m), w]), axis=0)); cost = (d * np.where(LQ, 8 + 2.5, 8 + 10) * 1e-4).sum(1) * k + np.maximum(w, 0).sum(1) * .10 / 52 * k; return w, (w * y).sum(1), cost
an = np.array([time.gmtime(t + 2 * W).tm_year for t in T])
def sumar(net, act):
    x = net[act]; q = len(x)
    if q < 20: return {"saptamani": q}
    e = x - x.mean(); s2 = e @ e / q + 2 * sum((1 - L / 5) * (e[L:] @ e[:-L]) / q for L in range(1, 5)); c = np.cumsum(x); return {"saptamani": q, "net_pct_pe_an": round(5200 * x.mean(), 2), "vol_pct_an": round(100 * x.std() * 52 ** .5, 1), "sharpe": round(x.mean() / x.std() * 52 ** .5, 2), "t": round(x.mean() / math.sqrt(max(s2, 1e-18) / q), 2), "scadere_max_pct": round(100 * float((np.maximum.accumulate(np.maximum(c, 0)) - c).max()), 1), "sapt_plus_pct": round(100 * float((x > 0).mean()), 1)}
PER = {"pana_in_2019": an <= 2019, "2020_2022": (an >= 2020) & (an <= 2022), "din_2023": an >= 2023}; rnd = np.random.default_rng(20261223); rez = {}; val = np.arange(n) < n - 2; val &= U.any(1)
for nume, s, d in (("trend_ls", trend, None), ("trend_long", np.maximum(trend, 0), None), ("invata_ls", invata, None), ("invata_long", np.maximum(invata, 0), None), ("btc_trend_long", np.maximum(trend, 0), b)):
    w, g, c = brat(s, d); act = val & (np.isfinite(prag) if nume.startswith("invata") else True); net = g - c; v = {"total": sumar(net, act), "brut_pct_an": round(5200 * g[act].mean(), 2), "cost_pct_an": round(5200 * c[act].mean(), 2), "expunere_medie": round(float(np.abs(w[act]).sum(1).mean()), 3), "cost_x1_5": sumar(g - 1.5 * c, act).get("net_pct_pe_an")}
    v["perioade"] = {k: sumar(net, act & p) for k, p in PER.items()}; v["pe_an_pct"] = {int(a): round(100 * net[act & (an == a)].sum(), 1) for a in sorted(set(an[act]))}; id_ = np.flatnonzero(act); bl = (np.arange(len(id_)) // 4)
    sim = np.array([(g[id_] * rnd.choice([-1, 1], bl[-1] + 1)[bl] - c[id_]).mean() for _ in range(1000)]); v["peste_martori_pct"] = round(100 * float((sim < net[id_].mean()).mean()), 1); M = (np.abs(w) > 0) & np.isfinite(Y) & act[:, None] & (Y != 0); v["decizii"] = int(M.sum()); v["sens_nimerit_pct"] = round(100 * float((np.sign(w[M]) == np.sign(Y[M])).mean()), 1)
    if nume == "invata_ls": v["sens_pe_an_pct"] = {int(a): round(100 * float((np.sign(w[q]) == np.sign(Y[q])).mean()), 1) for a in sorted(set(an[act])) for q in [M & (an == a)[:, None]] if q.sum() > 50}
    p = v["perioade"]; poz = [x.get("net_pct_pe_an", -1) > 0 for x in p.values()]; v["trece"] = bool(v["total"].get("t", 0) >= (2 if nume == "trend_ls" else 2.6) and poz[2] and sum(poz) >= 2 and v["peste_martori_pct"] >= 95 and (v["cost_x1_5"] or -1) > 0); rez[nume] = v
bh = np.where(np.isfinite(Y[:, b]), Y[:, b], 0); eg = np.array([Y[i][U[i] & np.isfinite(Y[i])].mean() if (U[i] & np.isfinite(Y[i])).any() else 0 for i in range(n)])
rez["tinut_btc"] = {"total": sumar(bh, val), "perioade": {k: sumar(bh, val & p) for k, p in PER.items()}}; rez["tinut_toate"] = {"total": sumar(eg, val), "perioade": {k: sumar(eg, val & p) for k, p in PER.items()}}
o = {"rulat_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "piete": m, "saptamani": n, "de_la": time.strftime("%Y-%m-%d", time.gmtime(T[0])), "pana_la": time.strftime("%Y-%m-%d", time.gmtime(T[-1] + W)), "univers_mediu_pe_an": {int(a): round(float(U[an == a].sum(1).mean()), 1) for a in sorted(set(an))}, "rezultate": rez}
json.dump(o, open(os.path.join(A, "rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1); print("ok")
