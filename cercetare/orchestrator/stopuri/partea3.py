"""Stop îngust / larg la același risc, intrări la fiecare 6 ore în ambele sensuri. Vezi protocol.json. -> rezultat_p3.json"""
import json, os, sqlite3, sys
import numpy as np, pandas as pd
A = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [A, os.path.join(A, "..", "copie")]
from pariuai.directia_lenta import STAB
from pariuai.risk import stop_distance
from date_binance import STAB_PLUS, IMPACHETATE
from masura import pval, holm
O_MS, STOP_DATE = 3_600_000, 1_798_070_400_000          # 24.12.2026 00:00 UTC
MULT, TINERI = (.5, 1., 2., 3.), (6, 24)


def binance():
    d = pd.read_csv("/home/claude/orch/date/orar.csv.gz", dtype={k: "f4" for k in ("vol_usd",)}); d = d[d.ts < STOP_DATE]; d["b"] = d.simbol.str[:-4]
    prima = d.groupby("b").ts.min(); act = {b for b in prima.index if b.endswith("B") and prima[b] >= pd.Timestamp("2026-06-01").value // 10**6}
    return d[~d.b.isin(set(STAB) | STAB_PLUS | IMPACHETATE | act)]


def kraken():
    with sqlite3.connect("file:/home/claude/orch/date/extras.db?mode=ro", uri=True) as c:
        d = pd.read_sql("SELECT symbol b, ts, o, h, l, c, v*c vol_usd FROM candles WHERE ts + ? <= ?", c, params=(O_MS, STOP_DATE))
    return d[~d.b.str.split("/").str[0].isin(set(STAB) | STAB_PLUS)]


def nwt(x, lag=4):
    x = np.asarray(x, float); n = len(x); e = x - x.mean(); s = e @ e / n + 2 * sum((1 - l / (lag + 1)) * (e[l:] @ e[:-l]) / n for l in range(1, lag + 1))
    return float(x.mean() / (max(s, 1e-18) / n) ** .5)


def simuleaza(d):
    t0, t1 = int(d.ts.min()), int(d.ts.max()); T = np.arange(t0, t1 + 1, O_MS); n = len(T); buc = []
    vz = d.assign(zi=d.ts // 86_400_000).groupby(["b", "zi"]).vol_usd.sum().unstack(0); top = vz.rolling(56, min_periods=7).median().shift(1).rank(axis=1, ascending=False) <= 5
    for b, g in d.groupby("b"):
        M = np.full((4, n), np.nan); i = ((g.ts.to_numpy() - t0) // O_MS).astype(int)
        for k, q in enumerate("ohlc"): M[k, i] = g[q].to_numpy(float)
        o, h, l, c = M; pc = np.r_[np.nan, c[:-1]]; tr = np.fmax(h - l, np.fmax(np.abs(h - pc), np.abs(l - pc)))
        atr = (pd.Series(tr).rolling(14, min_periods=7).mean() / c).to_numpy(); vol = pd.Series(np.log(c)).diff().rolling(24, min_periods=12).std().to_numpy()
        e = np.flatnonzero((T % (6 * O_MS)) == 0); e = e[(e > 24) & (e + 24 <= n)]; W = e[:, None] + np.arange(24)
        ok = np.isfinite(atr[e - 1]) & np.isfinite(vol[e - 1]) & np.isfinite(o[W]).all(1); e, W = e[ok], W[ok]
        if not len(e): continue
        baza = np.minimum(np.maximum(np.maximum(2 * np.where(atr[e - 1] > 0, atr[e - 1], .01), 1.2 * vol[e - 1] * 6 ** .5), .004), .08)
        for q in (0, len(e) // 2, len(e) - 1):
            for m in MULT: assert abs(min(baza[q] * m, .15) - stop_distance(atr[e - 1][q], vol[e - 1][q], 6, m)) < 1e-12
        lq = top[b].reindex(T[e] // 86_400_000).fillna(False).to_numpy(bool); hs = np.where(lq, 2.5, 10.) * 1e-4
        S = o[e][:, None]; Ow, Hw, Lw, Cw = (x[W] / S for x in (o, h, l, c))
        for m in MULT:
            sd = np.minimum(baza * m, .15); rn = 2 * (8e-4 + hs); poz = 1 / (sd + rn)          # noțional pe 1 R
            for s in (1, -1):
                niv = (1 - s * sd)[:, None]; at = (Lw <= niv) if s > 0 else (Hw >= niv); k = np.where(at.any(1), at.argmax(1), 99); r = np.arange(len(e))
                for H in TINERI:
                    st = k < H; kk = np.where(st, k, H - 1); px = np.where(st, (np.minimum if s > 0 else np.maximum)(niv[:, 0], Ow[r, kk]), Cw[r, H - 1])
                    brut = s * (px - 1); sup = np.where(st, 3e-4 + hs, 0.); fin = .10 * (kk + 1) / 8760 if s > 0 else np.zeros(len(e))
                    buc.append(pd.DataFrame({"t": T[e], "m": np.float32(m), "s": np.int8(s), "H": np.int8(H), "brut": brut, "norm": rn, "sup": sup, "fin": fin, "poz": poz, "sd": sd, "stop": st, "gol": np.where(st, np.maximum(-brut - sd, 0), 0.)}).astype({k: "f4" for k in ("brut", "norm", "sup", "fin", "poz", "sd", "gol")}))
    return pd.concat(buc, ignore_index=True)


def analiza(X, martori=True):
    X["net"] = X.brut - X.norm - X["sup"] - X.fin; X["R"] = X.net * X.poz; X["Rb"] = X.brut * X.poz; X["zi"] = X.t // 86_400_000
    an = pd.to_datetime(X.t, unit="ms").dt.year; X["per"] = np.where(an < 2024, "2021_2023", "din_2024"); o = {}; P = {}; rnd = np.random.default_rng(20261224)
    for H in TINERI:
        G = {m: X[(X.H == H) & (X.m == np.float32(m))] for m in MULT}; Z = {m: g.groupby("zi").R.mean() for m, g in G.items()}
        for m, g in G.items():
            z = Z[m]; w = z.groupby((z.index) // 7).mean(); med = lambda c: float(g.groupby("zi")[c].mean().mean())
            r = {"tranzactii": len(g), "stop_median_pct": round(100 * float(g.sd.median()), 2), "notional_median_pe_risc_1pct_din_capital": round(float(g.poz.median()), 1), "peste_plafonul_70pct_la_risc_1pct": round(100 * float((g.poz * .01 > .7).mean()), 1), "la_risc_0_25pct": round(100 * float((g.poz * .0025 > .7).mean()), 1),
                 "iesiri_stop_pct": round(100 * float(g.stop.mean()), 1), "net_R": round(med("R"), 4), "t": round(nwt(w), 1), "brut_R": round(med("Rb"), 4), "t_brut": round(nwt((lambda y: y.groupby(y.index // 7).mean())(g.groupby("zi").Rb.mean())), 1),
                 "cost_normal_R": round(float((g.norm * g.poz).groupby(g.zi).mean().mean()), 4), "alunecare_dubla_R": round(float((g["sup"] * g.poz).groupby(g.zi).mean().mean()), 4), "finantare_R": round(float((g.fin * g.poz).groupby(g.zi).mean().mean()), 5), "din_care_goluri_R": round(float((g.gol * g.poz).groupby(g.zi).mean().mean()), 4),
                 "net_pb_pe_notional": round(1e4 * med("net"), 1), "brut_pb_pe_notional": round(1e4 * med("brut"), 1), "abatere_R": round(float(g.R.std()), 3), "net_pe_abatere": round(float(g.R.mean() / g.R.std()), 4), "R_minim": round(float(g.R.min()), 2), "peste_1_1_R_pct": round(100 * float((g.R < -1.1).mean()), 2),
                 "LONG_net_R": round(float(g[g.s > 0].groupby("zi").R.mean().mean()), 4), "SHORT_net_R": round(float(g[g.s < 0].groupby("zi").R.mean().mean()), 4), "perioade_net_R": {p: round(float(x.groupby("zi").R.mean().mean()), 4) for p, x in g.groupby("per")}}
            if martori:                                # directia trasă la sorți: media pe toate intrările, 500 de șiruri
                a, b = (g[g.s == s].R.to_numpy() for s in (1, -1)); q = min(len(a), len(b)); assert len(a) == len(b); v = [float(np.where(rnd.random(1000) < .5, a[ix], b[ix]).sum()) for ix in (rnd.integers(0, q, 1000) for _ in range(500))]
                r["o_mie_de_intrari_la_sorti_R"] = {"mijloc": round(float(np.median(v)), 1), "5_95pct": [round(float(x), 1) for x in np.quantile(v, [.05, .95])]}
            if m != 1:
                y = Z[m] - Z[1.]; yw = y.groupby(y.index // 7).mean(); t = nwt(yw); P[f"{H}h_x{m:g}"] = pval(t); g1 = G[1.]; pr = g.per.to_numpy()
                r["fata_de_acum"] = {"net_R": round(float(y.mean()), 4), "t": round(t, 1), "perioade": {p: round(float(g[g.per == p].groupby("zi").R.mean().mean() - g1[g1.per == p].groupby("zi").R.mean().mean()), 4) for p in sorted(set(pr))},
                                     "net_R_la_volatilitatea_de_acum": round(float(g.R.mean() * g1.R.std() / g.R.std() - g1.R.mean()), 4)}
                dn = (g.groupby("zi").net.mean() - g1.groupby("zi").net.mean()); r["fata_de_acum"].update(net_pb_pe_notional=round(1e4 * float(dn.mean()), 2), t_pb=round(nwt(dn.groupby(dn.index // 7).mean()), 1))
            o[f"{H}h_x{m:g}"] = r
    h = holm(P)
    for k in P:
        f = o[k]["fata_de_acum"]; f["p_holm"] = h[k]; o[k]["TRECE"] = bool(float(k.split("x")[1]) > 1 and f["net_R"] > 0 and h[k] < .05 and min(f["perioade"].values()) > 0 and o[k]["net_pe_abatere"] > o[k.split("x")[0] + "x1"]["net_pe_abatere"])
    return o


if __name__ == "__main__":
    R = {}
    for n, f in (("binance", binance), ("kraken_descriptiv", kraken)):
        d = f(); R[n + "_date"] = {"piete": int(d.b.nunique()), "de_la": str(pd.to_datetime(d.ts.min(), unit="ms")), "pana_la": str(pd.to_datetime(d.ts.max(), unit="ms"))}; X = simuleaza(d); del d; R[n] = analiza(X); del X
    json.dump(R, open(os.path.join(A, "rezultat_p3.json"), "w"), ensure_ascii=False, indent=1)
