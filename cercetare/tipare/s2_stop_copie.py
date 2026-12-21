import pandas as pd, numpy as np
D = "/mnt/user-data/uploads/d/AITrading_lucru/modele/tipare/"
FEE, SLIP, SALT = 0.0005, 0.0003, 0.002
def incarca():
    t = pd.read_csv(D + "s2_trades.csv.gz")
    t = t[t.exit_ts.notna() & t.pnl.notna()].copy()
    t["dir"] = np.where(t.side == "long", 1, -1)
    t["spread"] = t.why.str.extract(r"spread ([\d.]+) pb")[0].astype(float) / 1e4
    t["notional"] = t["size"] * t["entry"]
    t["sd"] = (t.entry - t.stop).abs() / t.entry
    m1 = pd.read_csv(D + "s2_candles_1m.csv.gz"); h1 = pd.read_csv(D + "s2_candles_1h.csv.gz")
    return t, {s: g.set_index("ts").sort_index() for s, g in m1.groupby("symbol")}, {s: g.set_index("ts").sort_index() for s, g in h1.groupby("symbol")}
def simuleaza(r, sd, notional, m1, h1, ore=6):
    """Ieșire la stop (primul minut care îl atinge, cu alunecare) sau la închiderea de după 6 h. Întoarce (pnl, motiv, sursa)."""
    e0, e1 = int(r.entry_ts), int(r.entry_ts) + ore * 3_600_000
    g, sursa = m1.get(r.symbol), "1 min"
    if g is not None and len(g) and g.index[0] <= e0 and g.index[-1] >= e1 - 60_000:
        p = g.loc[(g.index >= (e0 // 60_000 + 1) * 60_000) & (g.index < e1)]
        pas = 60_000
    else:
        g, sursa = h1.get(r.symbol), "1 h (aproximare)"
        if g is None: return np.nan, "fără date", None
        p = g.loc[(g.index >= (e0 // 3_600_000 + 1) * 3_600_000) & (g.index < e1)]
        pas = 3_600_000
    if len(p) == 0 or p.index[-1] + pas < e1 - pas: return np.nan, "fără date", None
    stop = r.entry * (1 - r.dir * sd)
    atins = (p.l <= stop) if r.dir > 0 else (p.h >= stop)
    if atins.any():
        iesire, motiv = stop * (1 - r.dir * SLIP), "stop"
    else:
        iesire, motiv = float(p.c.iloc[-1]), "6 h"
    cost = notional * (2 * (FEE + SLIP) + (r.spread if r.spread == r.spread else 0.001))
    return notional * r.dir * (iesire / r.entry - 1) - cost, motiv, sursa
if __name__ == "__main__":
    t, m1, h1 = incarca()
    rez = []
    for r in t.itertuples():
        if not (r.sd > 0): continue
        c = 2 * (FEE + SLIP) + (r.spread if r.spread == r.spread else 0.001) + SALT
        p0, m0, s0 = simuleaza(r, r.sd, r.notional, m1, h1)
        n1 = r.notional * (r.sd + c) / (1.25 * r.sd + c)
        p1, mm1, s1 = simuleaza(r, 1.25 * r.sd, n1, m1, h1)
        rez.append({"id": r.id, "zi": pd.to_datetime(r.entry_ts, unit="ms").date(), "real": r.pnl, "motiv_real": str(r.reason)[:20], "sim_orig": p0, "motiv_orig": m0,
                    "sim_125": p1, "motiv_125": mm1, "sursa": s0, "risc_orig": r.notional * (r.sd + c), "risc_125": n1 * (1.25 * r.sd + c)})
    x = pd.DataFrame(rez); x.to_csv("/home/claude/s2/stop_copie.csv", index=False)
    v = x.dropna(subset=["sim_orig", "sim_125"])
    print("tranzacții:", len(x), "| simulabile:", len(v), "| surse:", v.sursa.value_counts().to_dict())
    ok = v[v.motiv_real.str.startswith(("stop-loss", "timp expirat"))]
    print("validare simulator (ieșiri reale la stop / 6 h):", len(ok), "corelație cu realul", round(ok.real.corr(ok.sim_orig), 3), "| Σ real", round(ok.real.sum(), 1), "Σ simulat", round(ok.sim_orig.sum(), 1))
    print("risc inițial egal: abaterea max", round((v.risc_125 - v.risc_orig).abs().max(), 6))
    d = v.groupby("zi").apply(lambda g: pd.Series({"orig": g.sim_orig.sum(), "c125": g.sim_125.sum(), "n": len(g)}))
    d["dif"] = d.c125 - d.orig
    n = len(d); t_ = d.dif.mean() / d.dif.std(ddof=1) * np.sqrt(n)
    print("Σ original simulat", round(v.sim_orig.sum(), 1), "| Σ stop 1,25×", round(v.sim_125.sum(), 1), "| diferența", round(d.dif.sum(), 1), "USD pe", n, "zile; pozitivă în", int((d.dif > 0).sum()), "zile; t", round(t_, 2))
    print("ieșiri: original", v.motiv_orig.value_counts().to_dict(), "| 1,25×", v.motiv_125.value_counts().to_dict())
    print(d.round(1).to_string())
