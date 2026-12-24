"""Verificari suplimentare (anuntate in protocol) ale functiei livrate, fara nicio reglare:
 A) Kraken, lumanarile orare ale aplicatiei -> zile; se potrivesc nivelurile invatate pe Binance?
 B) Binance orar, 60 de piete alese azi: cine e atins intai, rezolvat pe ore; numai 2026 e proba curata (parametri pana la 22.12.2025)."""
import sqlite3, json, numpy as np, pandas as pd
from baza import EXCL, DATE
from niveluri import niveluri
Z, H = 86_400_000, 3_600_000; CAP = 1798070400000

def zile(g):
    d = g.groupby(g.ts // Z * Z).agg(o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"), v=("vol_usd", "sum"), n=("o", "size"))
    return d[d.n >= 20]

def ruleaza(piete, t0):
    A = {}; dec = {}
    for nume, g in piete:
        grup = "BTC/ETH" if nume.split("/")[0] in ("BTC", "ETH", "BTCUSDT", "ETHUSDT") else "restul"
        d = zile(g); r = list(zip(d.index.tolist(), *(d[k].tolist() for k in "ohlcv"))); ts, hh, ll = g.ts.values, g.h.values, g.l.values
        for i in range(59, len(r) - 7):
            t = r[i][0]
            if t < t0 or r[i + 7][0] - t != 7 * Z: continue
            q = niveluri(r[:i + 1][-400:])
            if not q["ok"]: continue
            j0 = np.searchsorted(ts, t + Z); L = A.setdefault(t, []); dec[grup] = dec.get(grup, 0) + 1
            for h in (1, 7):
                e = f"{h}z"; j1 = np.searchsorted(ts, t + (1 + h) * Z); x, y = hh[j0:j1], ll[j0:j1]; mx, mn = x.max(), y.min()
                for n in ("prob_sus", "prob_jos"):
                    for k, w in q[n][e].items(): L.append((f"{n}|{e}|{k}", w["p"], (mx >= w["nivel"]) if n == "prob_sus" else (mn <= w["nivel"])))
                I = q["interval80_" + e]
                L += [(f"interval_maxim|{e}", .8, I["maxim"][0] <= mx <= I["maxim"][1]), (f"interval_minim|{e}", .8, I["minim"][0] <= mn <= I["minim"][1]), (f"ramane_intre|{e}", .8, I["ramane_intre"][0] <= mn and mx <= I["ramane_intre"][1])]
                for k, w in q["care_intai"][e].items():
                    a, b = x >= q["prob_sus"][e][k]["nivel"], y <= q["prob_jos"][e][k]["nivel"]
                    ia, ib = (a.argmax() if a.any() else 10**6), (b.argmax() if b.any() else 10**6)
                    L += [(f"intai_sus|{e}|{k}", w["sus_intai"], ia < ib), (f"intai_jos|{e}|{k}", w["jos_intai"], ib < ia), (f"intai_neclar|{e}|{k}", 0., ia == ib and ia < 10**6)]
    P = [pd.DataFrame(L, columns=["k", "p", "y"]).groupby("k").mean() for L in A.values()]; M = pd.concat(P).groupby(level=0).mean() * 100
    return {"decizii": dec, "zile": len(A), "spus_iesit_pct": {k: [round(a, 1), round(b, 1)] for k, a, b in M.itertuples()}}

R = {}
c = sqlite3.connect(f"file:{DATE}extras.db?mode=ro&immutable=1", uri=True)
K = pd.read_sql("select symbol, ts, o, h, l, c, v*c vol_usd from candles where ts < ? order by symbol, ts", c, params=(CAP,))
K = K[~K.symbol.str.split("/").str[0].isin(EXCL)]; R["kraken"] = ruleaza(K.groupby("symbol"), 0); R["kraken"]["piete"] = int(K.symbol.nunique()); del K
B = pd.read_csv(DATE + "orar.csv.gz"); B = B[(B.ts < CAP) & (B.ts >= 1727740800000) & ~B.simbol.str[:-4].isin(EXCL)].sort_values(["simbol", "ts"])
R["binance_orar_2026"] = ruleaza(B.groupby("simbol"), 1767139200000); R["binance_orar_2026"]["piete"] = int(B.simbol.nunique())
json.dump(R, open("proba_orar_kraken.json", "w"), indent=1)
for k, v in R.items(): print(k, {a: b for a, b in v.items() if a != "spus_iesit_pct"}); print(v["spus_iesit_pct"])
