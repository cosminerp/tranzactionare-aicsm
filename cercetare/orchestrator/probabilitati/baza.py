"""Constructia tabelului de decizii (un rand = piata x zi). Numai informatie pana la inchiderea barei t."""
import numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
DATE = "/home/claude/orch/date/"
LUCRU = "/home/claude/orch/probabilitati/lucru/"
EXCL = set("""USDC BUSD TUSD FDUSD DAI PAX USDP USDS USDSB SUSD UST USTC USD1 USDE USDEB RLUSD RWUSD BFUSD XUSD UUSD U USDSOLD GUSD
EUR AEUR EURI GBP AUD BKRW KGST BIDR BVND TRY PAXG XAUT BEAR BULL BNBBEAR BNBBULL EOSBEAR EOSBULL ETHBEAR ETHBULL XRPBEAR XRPBULL""".split())
PRAG = [0.5, 1.0, 1.5, 2.0]

def matrice():
    d = pd.read_csv(DATE + "zilnic.csv.gz"); d = d[d.ts < 1798070400000]          # 24.12.2026 00:00 UTC
    d["b"] = d.simbol.str[:-4]; d = d[~d.b.isin(EXCL)].sort_values(["simbol", "ts"])
    g = d.groupby("simbol"); gol = (g.ts.diff() > 864e5) | (np.log(d.o / g.c.shift()).abs() > .2)
    d["seg"] = d.b + "#" + gol.groupby(d.simbol).cumsum().astype(str)
    d["t"] = pd.to_datetime(d.ts, unit="ms")
    return {k: d.pivot(index="t", columns="seg", values=k).asfreq("D").astype("f8") for k in ("o", "h", "l", "c", "vol_usd")}

def tabel():
    M = matrice(); O, H, L, C, V = (M[k] for k in ("o", "h", "l", "c", "vol_usd")); lc = np.log(C)
    r = lc.diff(); ew = (r**2).ewm(alpha=.06, ignore_na=False).mean() ** .5; ew = ew.where(C.notna())
    pk = np.log(H / L)**2 / (4 * np.log(2)); eps = 1e-7
    n = C.notna().cumsum().where(C.notna())
    F = {"n": n, "s": ew, "lv1": np.log(pk + eps), "lv7": np.log(pk.rolling(7).mean() + eps),
         "lv30": np.log(pk.rolling(30).mean() + eps), "lv90": np.log(pk.rolling(90, min_periods=60).mean() + eps),
         "vusd": V.rolling(30).median(), "rang30": np.log(H / L).rolling(30).median()}
    for k in (1, 3, 7, 30, 90): F[f"r{k}"] = (lc - lc.shift(k)) / ew / k**.5
    F["lnvol"] = np.log(ew + 1e-6); F["volrel"] = np.log((ew + 1e-6) / (r.rolling(90).std() + 1e-6))
    v30 = V.rolling(30).mean() + 1
    F["vm1"] = np.log((V + 1) / v30); F["vm7"] = np.log((V.rolling(7).mean() + 1) / v30)
    for k in (20, 55):
        hi, lo = H.rolling(k).max(), L.rolling(k).min(); F[f"can{k}"] = (C - lo) / (hi - lo)
    lich = (F["vusd"] >= 1e6) & (n >= 60)
    b = "BTC#0"; com = {}
    for k in (1, 7, 30): com[f"btc{k}"] = lc[b] - lc[b].shift(k)
    com["btcvol"] = np.log(ew[b]); com["bv1"] = F["lv1"][b]; com["bv7"] = F["lv7"][b]
    com["pia1"] = r.where(lich).mean(axis=1); com["pia7"] = (lc - lc.shift(7)).where(lich).mean(axis=1)
    ma = C.rolling(50).mean(); com["latime"] = (C > ma).where(lich & ma.notna()).mean(axis=1)
    # viitor (numai tinte)
    S = O.shift(-1); T = {"S": S}
    for h in (1, 7):
        mx = pd.concat([H.shift(-i) for i in range(1, h + 1)]).groupby(level=0).max()
        mn = pd.concat([L.shift(-i) for i in range(1, h + 1)]).groupby(level=0).min()
        cf = C.shift(-h)
        for i in range(h - 1, 0, -1): cf = cf.fillna(C.shift(-i))
        ok = pd.DataFrame(True, C.index, C.columns); ok.iloc[-h:] = False            # orizont neincheiat la capatul datelor
        fp = pd.concat([pk.shift(-i) for i in range(1, h + 1)]).groupby(level=0).mean(); T[f"fpk{h}"] = np.log(fp + eps).where(ok)
        T[f"mx{h}"] = np.log(mx / S).where(ok); T[f"mn{h}"] = np.log(mn / S).where(ok); T[f"rf{h}"] = np.log(cf / S).where(ok)
        # cine e atins intai (zilnic): 1 sus, 2 jos, 0 niciunul, 3 neclar
        for x in PRAG:
            lv = x * ew * h**.5; st = pd.DataFrame(0, C.index, C.columns, dtype="i1")
            for i in range(1, h + 1):
                u = np.log(H.shift(-i) / S) >= lv; j = np.log(L.shift(-i) / S) <= -lv
                st = st.where(st != 0, (u.astype("i1") + 2 * j.astype("i1")))
            T[f"pr{h}_{x}"] = st
    masca = (n >= 60) & (F["vusd"] >= 1e5) & (F["rang30"] >= .005) & S.notna() & T["rf1"].notna()
    rk = F["vusd"].rank(axis=1, ascending=False)
    F["rang_vol"] = rk; i, j = np.nonzero(masca.values)
    D = pd.DataFrame({k: v.values[i, j] for k, v in {**F, **T}.items()})
    D = D.astype({c: "f4" for c in D.columns if D[c].dtype == "f8"})
    for k, v in com.items(): D[k] = v.values[i].astype("f4")
    D["zi"] = C.index[i]; D["an"] = (D.zi + pd.Timedelta(days=1)).dt.year.astype("i2"); D["seg"] = pd.Categorical(C.columns.values[j])
    first = C.apply(pd.Series.first_valid_index)[C.columns[j]].values
    D["actiune"] = np.array([s.split("#")[0].endswith("B") for s in C.columns])[j] & (first >= np.datetime64("2026-06-01"))
    D["principal"] = (D.vusd >= 1e6) & ~D.actiune
    # frecventa istorica a pietei pe praguri procentuale fixe, ultimele 365 zile, numai orizonturi incheiate
    for h in (1, 7):
        for p in (.03, .05, .1, .2):
            for sg, q in (("s", T[f"mx{h}"] >= np.log(1 + p)), ("j", T[f"mn{h}"] <= np.log(1 - p))):
                w = q.where(T[f"mx{h}"].notna()).astype("f8").shift(h).rolling(365, min_periods=60).mean()
                D[f"fp{sg}{h}_{p}"] = w.values[i, j].astype("f4")
    return D

if __name__ == "__main__":
    import os; os.makedirs(LUCRU, exist_ok=True)
    D = tabel(); D.to_pickle(LUCRU + "D.pkl")
    print(D.shape, D.memory_usage().sum() / 1e6, D.groupby("an").agg(n=("s", "size"), p=("principal", "sum"), z=("zi", "nunique")), D.actiune.sum())
    print(D[["mx1", "mn1", "rf1", "mx7", "mn7", "rf7", "s"]].describe())
