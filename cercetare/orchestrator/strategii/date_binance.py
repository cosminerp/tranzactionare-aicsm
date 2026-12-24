"""Citește zilnic.csv.gz și îl curăță conform protocol.json. Fără nicio strategie aici."""
import numpy as np
import pandas as pd

ZI = 86_400
W = 7 * ZI
SURSA = "/home/claude/orch/date/zilnic.csv.gz"
STAB_PLUS = set("AEUR EURI BFUSD RWUSD BKRW KGST XUSD USDSB USDSOLD SUSD U PAX USDS USDE USD1 RLUSD FDUSD USDP".split())
IMPACHETATE = {"WBTC", "WBETH", "BETH", "BNSOL"}
LEVIER = {"BULL", "BEAR"} | {a + b for a in ("BNB", "EOS", "ETH", "XRP") for b in ("BULL", "BEAR")}
FACTOR = {"BNX": .01, "BTCST": .1, "COCOS": 1000., "DREP": 100., "QUICK": .001, "STRAX": .1, "SUN": .001, "VIDT": .1}


def citeste(stab):
    """Tabel lung: seg (moneda sau moneda#2 după un gol), zi (nr. zile de la epocă), o,h,l,c,v."""
    d = pd.read_csv(SURSA)
    d["b"] = d.simbol.str[:-4]
    prima = d.groupby("b").ts.min()
    actiuni = {b for b in prima.index if b.endswith("B") and prima[b] >= pd.Timestamp("2026-06-01").value // 10**6}
    scoase = set(stab) | STAB_PLUS | IMPACHETATE | LEVIER | actiuni
    d = d[~d.b.isin(scoase) & (d.vol_usd > 0)].sort_values(["b", "ts"], kind="stable").reset_index(drop=True)
    d["zi"] = d.ts // (ZI * 1000)
    gol = d.groupby("b").zi.diff()
    pc = d.groupby("b").c.shift()
    for b, f in FACTOR.items():
        r = d.o / pc
        cand = d.index[(d.b == b) & (gol > 1) & ((r / f).between(.5, 2))]
        assert len(cand) == 1, (b, list(cand))
        m = (d.b == b) & (d.index < cand[0])
        d.loc[m, ["o", "h", "l", "c"]] *= f
        gol[cand[0]] = 1
    seg = (gol > 7).groupby(d.b).cumsum()
    d["seg"] = np.where(seg > 0, d.b + "#" + (seg + 1).astype(str), d.b)
    return d[["seg", "b", "zi", "o", "h", "l", "c", "vol_usd"]].rename(columns={"vol_usd": "v"}), sorted(scoase & set(prima.index))


class Panou:
    """Matrice zile x monede. P[d] = deschiderea zilei d; fără bară = ultima închidere (ieșirea cinstită la delistare)."""

    def __init__(s, d):
        s.nume = sorted(d.seg.unique())
        j = d.seg.map({x: i for i, x in enumerate(s.nume)}).to_numpy()
        s.z0, s.z1 = int(d.zi.min()), int(d.zi.max())
        s.n, s.m = s.z1 - s.z0 + 1, len(s.nume)
        i = d.zi.to_numpy() - s.z0
        for k in "ohlcv":
            x = np.full((s.n, s.m), np.nan)
            x[i, j] = d[k].to_numpy()
            setattr(s, k, x)
        s.bara = np.isfinite(s.c)
        cf = pd.DataFrame(s.c).ffill().to_numpy()
        P = np.full((s.n + 1, s.m), np.nan)
        P[:-1] = np.where(s.bara, s.o, np.vstack([np.full(s.m, np.nan), cf[:-1]]))
        P[-1] = cf[-1]                                   # 24.12.2026 00:00 UTC = închiderea ultimei zile
        s.P = P
        s.ultima = np.array([np.flatnonzero(s.bara[:, k])[-1] for k in range(s.m)])
        s.zile = np.arange(s.z0, s.z1 + 1)

    def saptamani(s, ancora=0):
        """{monedă: {început (secunde): (închidere, volum)}}; ancora 0 = joi (ziua 0 a epocii). Numai săptămâni întregi din calendar."""
        D = {}
        w = (s.zile - ancora) // 7
        pline = {k for k in np.unique(w) if k * 7 + ancora + 6 <= s.z1}
        for k in range(s.m):
            ii = np.flatnonzero(s.bara[:, k])
            b = {}
            for i in ii:
                q = int(w[i])
                if q in pline:
                    x = b.get(q)
                    b[q] = (float(s.c[i, k]), (x[1] if x else 0.) + float(s.v[i, k]))
            D[s.nume[k]] = {(q * 7 + ancora) * ZI: x for q, x in b.items()}
        return D
