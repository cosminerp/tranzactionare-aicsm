"""Transformă lumânările în ce „vede” AI-ul: mișcări, volatilitate, trend, poziția față de piața-lider, știri."""
import numpy as np
import pandas as pd

FEATURES = [
    "r1", "r3", "r6", "r12", "r24", "r72", "vol24", "vol72", "vol_ratio", "rsi14",
    "ema20_d", "ema50_d", "ema200_d", "atr_pct", "range_pos20", "range_pos100", "vol_z",
    "hour_sin", "hour_cos", "dow", "lead_r1", "lead_r6", "lead_r24", "rel24", "rel72",
    "clasa_cod", "news_score", "news_expected", "news_count",
    "ll_1", "ll_2", "ll_3", "ll_sum", "fund", "fund_z",
    # biblioteca maeștrilor (devin trăsături; AI-ul învață singur când contează fiecare)
    "tsm_24", "tsm_72", "tsm_168", "tsm_720", "brk20", "brk55", "range_pos55", "xs_mom_24", "xs_mom_168",
    "mac_vix", "mac_credit_ch", "mac_dolar_ch", "mac_y10_ch",
]
MAESTRI = ["tsm_24", "tsm_72", "tsm_168", "tsm_720", "brk20", "brk55", "range_pos55", "xs_mom_24", "xs_mom_168",
           "ema200_d", "fund", "fund_z", "vol_ratio", "mac_vix", "mac_credit_ch", "mac_dolar_ch", "mac_y10_ch",
           "clasa_cod"]
CLASA_COD = {"crypto": 0, "actiuni": 1, "traditional": 2}
# M1 (mandatul, punctul 1; [AI] rularea 25): eticheta experților pornește de la închiderea barei URMĂTOARE,
# fwd = ln(c[t+1+h] / c[t+1]), ca la rețeaua orară (rularea 24). Închiderea barei t e prețul ultimei tranzacții (la bid
# sau la ask) și apare și în intrări (r1, r3, rsi, ema...); cu eticheta de la c[t], experții învățau „saltul revine”
# (avantaj care nu există la mijlocul cotației, unde se execută). Pe 30 de zile nevăzute (piețe tranzacționabile, ținta
# pe mijloc): IC pe mijloc egal (+0,002 → +0,003, media celor 5 experți), Q5 − Q1 pe mijloc −18,9 → −11,0 pb (5/5 mai
# bine), iar partea din salt dispare din etichetă. Purjarea la antrenare ține cont de bara în plus (brain.purjare_ms).
INTARZIERE_ETICHETA = 1
# piață „fără volum” pentru studiu și laborator (piete_inactive): spread cotat ≥ 5% și volum 24 h < 250.000 USD
# (pragul de volum al intrărilor de învățare U1). Lista o folosesc doar studiul, laboratorul și eligibilitatea U1
# (care cere oricum spread < 1%); deciziile contului peste prag nu o citesc.
SPREAD_INACTIV = 0.05
VOL_ACTIV_USD = 250_000.0


def _wide_features(W: dict) -> dict:
    """Calculează toate trăsăturile odată, pe matrice (bare x piețe) — rapid pentru sute de piețe."""
    c, h, l, v = W["c"], W["h"], W["l"], W["v"]
    lc = np.log(c)
    r = lc.diff()
    F = {}
    for n in (1, 3, 6, 12, 24, 72):
        F[f"r{n}"] = lc.diff(n)
    F["vol24"] = r.rolling(24, min_periods=12).std()
    F["vol72"] = r.rolling(72, min_periods=24).std()
    F["vol_ratio"] = F["vol24"] / F["vol72"]
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    F["rsi14"] = 1 - 1 / (1 + up / dn.replace(0, np.nan))
    v24 = F["vol24"].replace(0, np.nan)
    for n in (20, 50, 200):
        ema = c.ewm(span=n, adjust=False, min_periods=n // 2).mean()
        F[f"ema{n}_d"] = (c / ema - 1) / v24
    pc = c.shift()
    tr = np.maximum(np.maximum(h - l, (h - pc).abs()), (l - pc).abs())
    F["atr_pct"] = tr.rolling(14, min_periods=7).mean() / c
    for n in (20, 100):
        lo, hi = l.rolling(n, min_periods=n // 2).min(), h.rolling(n, min_periods=n // 2).max()
        F[f"range_pos{n}"] = (c - lo) / (hi - lo).replace(0, np.nan)
    F["vol_z"] = (v - v.rolling(72, min_periods=24).mean()) / v.rolling(72, min_periods=24).std().replace(0, np.nan)
    # --- maeștrii trend-following ---
    # Moskowitz-Ooi-Pedersen (AQR): randamentul propriu pe mai multe orizonturi, raportat la volatilitate
    rlong = {}
    for n, vol in ((24, F["vol24"]), (72, F["vol72"]), (168, F["vol72"]), (720, F["vol72"])):
        rlong[n] = lc.diff(n)
        F[f"tsm_{n}"] = rlong[n] / (vol.replace(0, np.nan) * np.sqrt(n))
    # Turtles (Richard Dennis): ieșirea din canalul de 20 și 55 de bare (+1 sus, -1 jos, 0 înăuntru)
    for n in (20, 55):
        hi, lo = h.rolling(n, min_periods=n).max().shift(1), l.rolling(n, min_periods=n).min().shift(1)
        F[f"brk{n}"] = (c > hi).astype(float) - (c < lo).astype(float)
        F[f"brk{n}"] = F[f"brk{n}"].where(hi.notna())
    lo55, hi55 = l.rolling(55, min_periods=28).min(), h.rolling(55, min_periods=28).max()
    F["range_pos55"] = (c - lo55) / (hi55 - lo55).replace(0, np.nan)
    # Jegadeesh-Titman / Liu-Tsyvinski-Wu: momentum relativ (locul pieței față de toate celelalte, 0..1)
    F["xs_mom_24"] = F["r24"].rank(axis=1, pct=True)
    F["xs_mom_168"] = rlong[168].rank(axis=1, pct=True)
    return F


def build(candles: pd.DataFrame, classes: dict, horizon: int, news_feat: pd.DataFrame = None,
          with_target: bool = True, funding: pd.DataFrame = None, leadlag_out: list = None,
          macro: pd.DataFrame = None, extra_r1: pd.DataFrame = None) -> pd.DataFrame:
    """candles: symbol, ts, o,h,l,c,v. classes: {symbol: clasa}. Returnează un rând per (simbol, bară)."""
    if candles.empty:
        return pd.DataFrame()
    W = {k: candles.pivot_table(index="ts", columns="symbol", values=k, aggfunc="last").sort_index()
         for k in ("c", "h", "l", "v")}
    F = _wide_features(W)
    syms = list(W["c"].columns)
    btc = next((s for s in syms if s.startswith(("BTC/", "XBT/"))), None)
    spy = next((s for s in syms if s.startswith(("SPYX/", "SPY/"))), None)
    if btc is None:
        btc = next((s for s in syms if classes.get(s, "crypto") == "crypto"), syms[0])
    lead_of = {s: (btc if classes.get(s, "crypto") == "crypto" else (spy or btc)) for s in syms}
    for n in (1, 6, 24, 72):
        src = F[f"r{n}"]
        F[f"lead_r{n}"] = pd.DataFrame({s: src[lead_of[s]] for s in syms}, index=src.index)
    F["rel24"] = F["r24"] - F["lead_r24"]
    F["rel72"] = F["r72"] - F["lead_r72"]
    # harta relațiilor învățată din date (doar din zilele anterioare fiecărei bare)
    # piețele de studiu (aur, indici, dolar, monede spot...) intră doar ca posibili LIDERI, nu ca piețe de tranzacționat
    from . import leadlag
    R = F["r1"]
    if extra_r1 is not None and not extra_r1.empty:
        R = pd.concat([R, extra_r1.reindex(R.index)], axis=1)
    ll, harta = leadlag.compute(R)
    for k, v in ll.items():
        F[k] = v.reindex(columns=syms)
    F["ll_sum"] = F["ll_1"].fillna(0) + F["ll_2"].fillna(0) + F["ll_3"].fillna(0)
    if leadlag_out is not None:
        leadlag_out.extend(h for h in harta if h["urmator"] in set(syms))
    # finanțarea pozițiilor (funding): ultima rată cunoscută la închiderea barei, și cât de neobișnuită e față de 7 zile
    if funding is not None and not funding.empty:
        fw = funding.pivot_table(index="ts", columns="symbol", values="rate", aggfunc="last").sort_index()
        idx = W["c"].index + 3_600_000  # rata cunoscută până la închiderea barei
        fw = fw.reindex(fw.index.union(idx)).ffill().reindex(idx)
        fw.index = W["c"].index
        fw = fw.reindex(columns=W["c"].columns)
        F["fund"] = fw
        F["fund_z"] = (fw - fw.rolling(168, min_periods=24).mean()) / fw.rolling(168, min_periods=24).std()
    else:
        F["fund"] = pd.DataFrame(np.nan, index=W["c"].index, columns=W["c"].columns)
        F["fund_z"] = F["fund"]
    # Druckenmiller: „lichiditatea mișcă piețele” -> credit, dolar, dobânzi, VIX. FRED publică cu o zi întârziere,
    # deci folosim valoarea de acum 2 zile calendaristice: sigur cunoscută în acel moment (fără privit în viitor)
    mac_cols = {"mac_vix": ("VIXCLS", 0), "mac_credit_ch": ("BAMLH0A0HYM2", 20), "mac_dolar_ch": ("DTWEXBGS", 20),
                "mac_y10_ch": ("DGS10", 20)}
    idx = W["c"].index
    days = pd.to_datetime(idx, unit="ms", utc=True).tz_localize(None).normalize()
    if macro is not None and not macro.empty:
        M = macro.pivot_table(index="d", columns="serie", values="val").sort_index()
        M.index = pd.to_datetime(M.index)
        M = M.reindex(pd.date_range(M.index.min(), max(M.index.max(), days.max()), freq="D")).ffill()
        for k, (sid, ch) in mac_cols.items():
            if sid in M:
                ser = M[sid]
                if ch:
                    ser = np.log(ser).diff(ch) if sid == "DTWEXBGS" else ser.diff(ch)
                vals = ser.shift(2).reindex(days).values
            else:
                vals = np.full(len(idx), np.nan)
            F[k] = pd.DataFrame(np.repeat(vals[:, None], len(W["c"].columns), axis=1), index=idx, columns=W["c"].columns)
    else:
        for k in mac_cols:
            F[k] = pd.DataFrame(np.nan, index=idx, columns=W["c"].columns)
    if with_target:
        d = int(INTARZIERE_ETICHETA)
        fwd = np.log(W["c"].shift(-(horizon + d)) / (W["c"].shift(-d) if d else W["c"]))
        F["fwd"] = fwd
        F["fwd_norm"] = fwd / (F["vol24"] * np.sqrt(horizon)).replace(0, np.nan)
    F["c"] = W["c"]
    long = pd.DataFrame({k: v.stack(future_stack=True) for k, v in F.items()})
    long.index.names = ["ts", "symbol"]
    df = long.reset_index()
    df = df[df["c"].notna()]
    df["clasa"] = df["symbol"].map(classes).fillna("crypto")
    df["clasa_cod"] = df["clasa"].map(CLASA_COD).fillna(0)
    t = pd.to_datetime(df["ts"], unit="ms", utc=True)
    df["hour_sin"] = np.sin(2 * np.pi * t.dt.hour / 24)
    df["hour_cos"] = np.cos(2 * np.pi * t.dt.hour / 24)
    df["dow"] = t.dt.dayofweek
    if news_feat is not None and not news_feat.empty:
        df = df.merge(news_feat, on=["symbol", "ts"], how="left")
    for col in ("news_score", "news_expected", "news_count"):
        if col not in df:
            df[col] = 0.0
        df[col] = df[col].fillna(0.0)
    df = df.replace([np.inf, -np.inf], np.nan).sort_values(["symbol", "ts"]).reset_index(drop=True)
    num = [c for c in FEATURES if c in df.columns and c != "clasa_cod"]
    df[num] = df[num].astype(np.float32)  # jumătate din memorie la milioane de rânduri; prețul rămâne în precizie dublă
    return df


def latest_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Ultima bară completă a fiecărui simbol (pentru decizia de acum)."""
    return df.sort_values("ts").groupby("symbol").tail(1).reset_index(drop=True)


def piete_inactive(candles: pd.DataFrame, tickers: dict | None = None, newest: int | None = None,
                   bare: int = 24, bar_ms: int = 3_600_000) -> set:
    """Piețele fără volum sau cu cotație veche (B01/B12, calitatea datelor): volum 24 h zero pe Kraken, volum zero în
    toate ultimele `bare` lumânări sau prețul de închidere neschimbat pe toată fereastra. Ex.: GBP, CHF, USDT.
    Pe ele spreadul cotat e de 8–10% și nu se poate tranzacționa nimic: o poziție de studiu acolo pierde numai din
    spread și strică statisticile studiului. Doar din trecut (lumânări închise până la `newest`)."""
    out = set()
    for sym, t in (tickers or {}).items():
        v = (t or {}).get("vol24")
        if v is not None and np.isfinite(float(v)) and float(v) <= 0:
            out.add(sym)
            continue
        # [AI] rularea 41: cotație inutilizabilă pe o piață fără volum (CHF: spread 10–17%, 0–652 USD pe 24 h; GBP: 7–9%,
        # 13–267 USD). Lumânările lor au totuși 2 prețuri și câteva contracte pe zi, deci regulile de mai jos nu le prind.
        # Pe 72 h (10.12): 36 din 759 de poziții de studiu, −1.576 pb fiecare, numai din spread.
        sp = (t or {}).get("spread")
        try:
            if sp is not None and np.isfinite(float(sp)) and float(sp) >= SPREAD_INACTIV and \
                    (v is None or not np.isfinite(float(v)) or float(v) < VOL_ACTIV_USD):
                out.add(sym)
        except (TypeError, ValueError):
            pass
    if candles is None or len(candles) == 0:
        return out
    newest = int(candles["ts"].max()) if newest is None else int(newest)
    win = candles[(candles["ts"] > newest - bare * bar_ms) & (candles["ts"] <= newest)]
    if win.empty:
        return out
    g = win.groupby("symbol")
    vol = pd.to_numeric(g["v"].sum(), errors="coerce") if "v" in win else None
    nunq = g["c"].nunique()
    n = g["c"].size()
    full = n[n >= max(3, bare // 2)].index  # verdict doar unde fereastra e destul de plină (o piață nou listată nu e „veche”)
    for sym in full:
        if (vol is not None and float(vol.get(sym, 1.0)) <= 0) or int(nunq.get(sym, 2)) <= 1:
            out.add(sym)
    return out
