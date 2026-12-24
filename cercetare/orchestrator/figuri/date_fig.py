"""Pregătirea datelor: segmente curate, eligibilitate, detectări (cu exact codul din figuri.py)."""
import re, sys, numpy as np, pandas as pd
import figuri as F
DATE = "/home/claude/orch/date/"
STABILE = set("AUD BFUSD BKRW BUSD DAI EURI EUR FDUSD GBP KGST PAXG PAX RLUSD RWUSD SUSD TUSD USD1 USDC USDE USDP USDSB USDSOLD USDS U XUSD XAUT AEUR UST USTC".split())
LIM = 1798070400000                       # 24.12.2026 00:00 UTC

def lista(simboluri, prima):
    s, afara = set(simboluri), {}
    for x in s:
        b = x[:-4]
        if b in STABILE: afara[x] = "stabilă/fiat/aur"
        elif re.search("(UP|DOWN|BULL|BEAR)$", b) and (b in ("BULL", "BEAR") or any(re.sub("(UP|DOWN|BULL|BEAR)$", "", b) + t + "USDT" in s and re.sub("(UP|DOWN|BULL|BEAR)$", "", b) + u + "USDT" in s for t, u in (("UP", "DOWN"), ("BULL", "BEAR")))): afara[x] = "token cu levier"
        elif x.endswith("BUSDT") and prima[x] >= 1780272000000: afara[x] = "acțiune tokenizată (din iunie 2026)"
    return afara

def incarca(nume, pas, fer_vol, min_ist, gol_max):
    d = pd.read_csv(DATE + nume).sort_values(["simbol", "ts"], ignore_index=True)
    d = d[d.ts + pas <= LIM]
    afara = lista(d.simbol.unique(), d.groupby("simbol").ts.min())
    d = d[~d.simbol.isin(afara)].reset_index(drop=True)
    g = d.groupby("simbol")
    pc, pt = g.c.shift(), g.ts.shift()
    rup = pc.isna() | (d.ts - pt > gol_max) | (d.o / pc > 1.5) | (d.o / pc < 0.5)   # gol de date sau schimbare de unitate
    d["seg"] = rup.cumsum() - 1
    d["vol_med"] = d.groupby("seg").vol_usd.transform(lambda x: x.rolling(fer_vol).median())
    d["poz"] = d.groupby("seg").cumcount()
    d["elig"] = (d.poz >= min_ist) & (d.vol_med * (86400000 / pas) >= 1e6)
    r = d.vol_med.where(d.elig).groupby(d.ts).rank(ascending=False, method="first")
    d["top5"] = r <= 5
    return d, afara

def detectari(d):
    out = []
    for s, x in d.groupby("seg", sort=True):
        if len(x) < 30: continue
        b0 = x.index[0]
        for t, i, pct, nv in F._indici(x.o.tolist(), x.h.tolist(), x.l.tolist(), x.c.tolist()):
            out.append((t, b0 + i, b0 + pct[-2][0] if t in ("W", "M") else -1))
    return pd.DataFrame(out, columns=["tip", "bara", "p2"])
