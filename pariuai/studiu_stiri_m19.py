"""Mandatul 19 §4 — întârzierea dintre o surpriză publică și reacția piețelor legate (cercetare, influență ZERO asupra ordinelor).

Pe ultimele ZILE zile, numai citire din bază:
1. Evenimente: știrile cu activ și ton nenul, grupate pe republicări (același titlu normalizat în 12 h = un eveniment; ora =
   prima recepție, `avail_ts`). Un eveniment produce o singură ipoteză pe activ și sens.
2. Știrile publicate DUPĂ mișcare (|randamentul rezidual al sursei în ora dinaintea recepției| > 2σ orar) se separă.
3. Piețele legate: primele 3 după corelația randamentelor reziduale (fără BTC) pe 30 de zile STRICT anterioare evenimentului.
4. Ținta: randamentul rezidual (activ − β·BTC, β estimat pe aceeași fereastră anterioară) în sensul tonului, de la prima
   închidere orară după recepție, la 1, 6 și 24 h. Orizontul principal (6 h) e fixat înaintea testului.
5. Martori: aceeași piață la momente decalate artificial (−24 h, −72 h) și o piață fără eveniment (±12 h) cu volatilitate
   apropiată, la aceeași oră. Efectul = țintă − martor.
6. Costul: dus-întors 39 pb (16 și 58,5 pb ca sensibilitate); testul: media pe zile (toate ecourile unei povești în aceeași
   zi), bootstrap centrat sub H0, Holm pe (sursă, legate) × (2 martori).
Verdict: „insuficient” (sub 30 de evenimente sau 10 zile), „respins” (efectul după cost nu e pozitiv sau nu trece testul),
„candidat de validat prospectiv” — niciodată „validat” din istoric."""
from __future__ import annotations

import json
import math
import re
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd

H = 3_600_000
ZILE = 60
ORIZONTURI = (1, 6, 24)
PRINCIPAL = 6
COSTURI = (16.0, 39.0, 58.5)


def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(t or "").lower()).strip()[:60]


def _evenimente(news: pd.DataFrame) -> pd.DataFrame:
    news = news.sort_values("avail_ts")
    ultim: dict = {}
    rows = []
    for r in news.itertuples(index=False):
        k = _norm(r.title)
        if not k or not r.symbols:
            continue
        if k in ultim and r.avail_ts - ultim[k] < 12 * H:
            continue                                  # republicare a aceleiași povești
        ultim[k] = r.avail_ts
        s = float(r.sentiment or 0)
        if s == 0 or not math.isfinite(s):
            continue
        for sym in {x for x in str(r.symbols).split(",") if x and x != "MACRO"}:
            rows.append({"id": r.id, "t0": int(r.avail_ts), "sursa": sym, "sens": 1 if s > 0 else -1})
    return pd.DataFrame(rows).drop_duplicates(["id", "sursa"]) if rows else pd.DataFrame()


def _test(d: np.ndarray, seed=19, n=3000) -> float:
    d = d[np.isfinite(d)]
    if d.size < 3:
        return 1.0
    obs = d.mean()
    rng = np.random.default_rng(seed)
    bs = np.array([(d - obs)[rng.integers(0, d.size, d.size)].mean() for _ in range(n)])
    return float((bs >= obs).mean())


def analiza(news: pd.DataFrame, C: pd.DataFrame, btc: str = "BTC/USD:USD") -> dict:
    """`news`: id, title, symbols, sentiment, avail_ts (ms); `C`: symbol, ts (deschiderea barei, ms), c."""
    P = C.pivot_table(index="ts", columns="symbol", values="c").sort_index()
    if btc not in P.columns or len(P) < 24 * 35:
        return {"stare": "insuficient: lipsesc lumânările BTC sau sub 35 de zile"}
    R = np.log(P).diff()
    ev = _evenimente(news)
    if len(ev) > 3000:                                   # cele mai recente 3000 de ipoteze (timpul de calcul rămâne mărginit)
        ev = ev.sort_values("t0").tail(3000)
    if ev.empty:
        return {"stare": "insuficient: niciun eveniment cu activ și ton"}
    idx = R.index.to_numpy()
    out_rows = []
    for e in ev.itertuples(index=False):
        if e.sursa not in R.columns:
            continue
        i0 = int(np.searchsorted(idx, (e.t0 // H) * H))          # bara în care s-a primit știrea; intrarea la închiderea ei
        if i0 < 24 * 30 or i0 + 24 >= len(idx):
            continue
        W = R.iloc[i0 - 24 * 30:i0]                                # fereastra STRICT anterioară
        b = W[btc]
        vb = float(b.var()) or 1e-12
        beta = {s: float(W[s].cov(b) / vb) if W[s].notna().sum() > 200 else np.nan for s in W.columns}
        Res = pd.DataFrame({s: W[s] - beta[s] * b for s in W.columns if np.isfinite(beta[s])})
        if e.sursa not in Res.columns:
            continue
        rs = Res[e.sursa]
        if rs.notna().sum() < 200:
            continue
        sig = float(rs.std())
        pre = float(R[e.sursa].iloc[i0] - beta[e.sursa] * R[btc].iloc[i0]) if np.isfinite(beta[e.sursa]) else np.nan
        dupa_miscare = bool(np.isfinite(pre) and abs(pre) > 2 * sig)
        with np.errstate(all="ignore"):
            co = Res.drop(columns=[btc], errors="ignore").corrwith(rs).drop([e.sursa], errors="ignore").dropna()
        legate = list(co[co > 0.3].sort_values(ascending=False).index[:3])
        vol = Res.std()

        def tinta(sym, j0):
            out = {}
            bb = beta.get(sym, np.nan)
            if not np.isfinite(bb) or j0 + 24 >= len(idx):
                return None
            for h in ORIZONTURI:
                ra = R[sym].iloc[j0 + 1:j0 + 1 + h].sum()
                rb = R[btc].iloc[j0 + 1:j0 + 1 + h].sum()
                v = (ra - bb * rb) * 1e4 * e.sens
                out[h] = float(v) if np.isfinite(v) else np.nan
            return out
        # martorul fără eveniment, cu volatilitate apropiată (cele cu știri în ±12 h sunt excluse)
        cu_stiri = set(ev.loc[(ev.t0 - e.t0).abs() < 12 * H, "sursa"])
        cand = vol.drop(list(cu_stiri | set(legate) | {btc}), errors="ignore").dropna()
        martor = (cand - vol.get(e.sursa, np.nan)).abs().sort_values().index[:1]
        for rol, syms in (("sursa", [e.sursa]), ("legate", legate)):
            for sym in syms:
                t = tinta(sym, i0)
                if t is None:
                    continue
                dec = {k: tinta(sym, i0 - k) for k in (24, 72)}
                mt = tinta(martor[0], i0) if len(martor) else None
                out_rows.append({"id": e.id, "zi": int(e.t0 // (24 * H)), "rol": rol, "sym": sym, "dupa_miscare": dupa_miscare,
                                 **{f"r{h}": t[h] for h in ORIZONTURI},
                                 **{f"dec{h}": np.nanmean([(dec[k] or {}).get(h, np.nan) for k in (24, 72)]) for h in ORIZONTURI},
                                 **{f"mt{h}": (mt or {}).get(h, np.nan) for h in ORIZONTURI}})
    X = pd.DataFrame(out_rows)
    if X.empty:
        return {"stare": "insuficient: niciun eveniment cu istoric anterior complet", "evenimente": int(len(ev))}
    rez = {"evenimente_unice": int(X["id"].nunique()), "zile": int(X["zi"].nunique()), "ipoteze": int(len(X)),
           "publicate_dupa_miscare": int(X.loc[X.rol == "sursa", "dupa_miscare"].sum()), "orizont_principal_h": PRINCIPAL, "grupe": {}}
    pv = []
    for rol in ("sursa", "legate"):
        G = X[(X.rol == rol) & (~X.dupa_miscare)]
        if G.empty:
            continue
        g = {"n": int(len(G))}
        for h in ORIZONTURI:
            g[f"tinta_{h}h_pb"] = round(float(G[f"r{h}"].mean()), 2)
            g[f"fata_de_decalat_{h}h_pb"] = round(float((G[f"r{h}"] - G[f"dec{h}"]).mean()), 2)
            g[f"fata_de_martor_{h}h_pb"] = round(float((G[f"r{h}"] - G[f"mt{h}"]).mean()), 2)
        for c in COSTURI:
            g[f"net_{PRINCIPAL}h_cost{int(c)}_pb"] = round(g[f"tinta_{PRINCIPAL}h_pb"] - c, 2)
        for mt in ("dec", "mt"):
            dz = (G[f"r{PRINCIPAL}"] - G[f"{mt}{PRINCIPAL}"]).groupby(G["zi"]).mean().to_numpy()
            p = _test(dz)
            g[f"p_{mt}"] = round(p, 4)
            pv.append((p, rol, mt))
        rez["grupe"][rol] = g
    pv.sort()
    trec = set()
    ok_holm = True
    for i, (p, rol, mt) in enumerate(pv):
        ok_holm = ok_holm and p <= 0.05 / (len(pv) - i)
        if ok_holm:
            trec.add((rol, mt))
    cand = [rol for rol, g in rez["grupe"].items() if (rol, "dec") in trec and (rol, "mt") in trec and g[f"net_{PRINCIPAL}h_cost39_pb"] > 0]
    if rez["evenimente_unice"] < 30 or rez["zile"] < 10:
        rez["stare"] = f"insuficient: {rez['evenimente_unice']} evenimente în {rez['zile']} zile (minim 30 / 10)"
    elif cand:
        rez["stare"] = "candidat de validat prospectiv: " + ", ".join(cand)
    else:
        rez["stare"] = "respins: niciun efect după cost care să treacă martorii (Holm 5%)"
    rez["nota"] = "cercetare; asocierea statistică nu dovedește cauzalitatea; nicio influență asupra ordinelor"
    return rez


def ruleaza(db_path, out_json: Path | None = None, zile: int = ZILE) -> dict:
    con = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True, timeout=60)
    try:
        t0 = int(time.time() * 1000) - (zile + 31) * 24 * H
        news = pd.read_sql("SELECT id, title, symbols, sentiment, avail_ts FROM news WHERE avail_ts >= ?", con, params=(t0 + 31 * 24 * H,))
        C = pd.read_sql("SELECT symbol, ts, c FROM candles WHERE ts >= ?", con, params=(t0,))
    finally:
        con.close()
    rez = analiza(news, C)
    rez["calculat_la"] = int(time.time())
    if out_json:
        Path(out_json).write_text(json.dumps(rez, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return rez
