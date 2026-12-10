"""Știri, U6 (P-URGENT, Cosmin 8.12): ce a mișcat piața.

Pentru fiecare mișcare mare din ultimele ore (|randament pe 6 h| > 2σ), ce o explică:
- piața comună: liderul clasei (BTC pentru crypto, SPYX pentru acțiuni și piețele tradiționale) × β;
- o știre a pieței, publicată înainte sau în timpul mișcării (pe poveste, stiri_poveste: o poveste = un eveniment);
- numai comentarii (analize, predicții, întrebări, rezumatul zilei, sau articolele de DUPĂ mișcare care o descriu:
  „Here's Why Tesla Stock Crashed Today”), nu un eveniment;
- nimic găsit: o mișcare fără nicio știre arată unde lipsesc sursele.

Definiții (protocol B15, studiu de eveniment):
- fereastra: 6 bare de 1 h (orizontul aplicației), r6 = log(închidere_k / închidere_{k-6});
- σ = abaterea randamentelor orare din cele 30 de zile DINAINTEA ferestrei × √6 (cel puțin 200 de bare);
- β față de lider din cele 14 zile dinaintea ferestrei; partea comună = β · r6(lider), partea proprie = r6 − β · r6(lider);
  „piața comună” = partea comună are același semn și cel puțin jumătate din mișcare;
- ferestrele care se suprapun, pe aceeași piață și în același sens, sunt o singură mișcare (vârful |z|);
- știrile pieței: legate de piață (news.symbols), cu ora de disponibilitate în (start − 6 h, sfârșit] = „înainte”
  (până la start) sau „în timpul”; (sfârșit, sfârșit + 6 h] = „după”;
- control: aceleași piețe, ferestre liniștite (|z| < 1), una la 6 h: cât de des au și ele o știre în aceeași fereastră.
  Mișcările „se explică prin știri” doar în măsura în care procentul lor e peste cel al controlului.
- tonul (stiri_ton) al primei știri din fiecare poveste de dinainte/din timpul mișcării, însumat: are semnul mișcării?
  Separat numai pentru știrile de dinaintea mișcării (singurele care ar fi putut-o anunța).
- explicația: „piața comună” (cel puțin jumătate din mișcare vine din lider) > „știre” (un eveniment înainte sau în
  timpul mișcării) > „doar comentarii” > „fără știre”.

Numai citire din memorie.db; nu schimbă nicio decizie, tranzacție sau poziție. Raport explicativ (după fapt):
σ și β folosesc numai date de dinaintea ferestrei, știrile numai ora la care aplicația le avea.
"""
import re
import time

import numpy as np
import pandas as pd

H_MS = 3_600_000
ORE_MISCARE = 6
PRAG_Z = 2.0
BARE_SIGMA = 30 * 24
MIN_BARE_SIGMA = 200
BARE_BETA = 14 * 24
MIN_BARE_BETA = 50
PARTE_COMUNA = 0.5
VOL_MIN = 100_000.0       # piețele fără volum nu intră în studiu (vol24 din ultima înregistrare)
CACHE_S = 300
_cache = {}

# Comentariu = titlul nu anunță un eveniment: analiză, predicție, întrebare, listă („3 Altcoins to Watch”), rezumatul
# zilei („Stock Market Today”, „Here's Why Tesla Stock Crashed Today”). Pe cele 765 de știri din 6–8.12: 21,8% comentarii;
# eșantion de 40 clasate comentariu: 37 corecte; 60 clasate eveniment: 52 corecte.
COMENTARIU = re.compile(r"""(\?|\bprice\s+(prediction|analysis|forecast|outlook)\b|\bpredictions?\b|\bforecast\s+to\b|
\banalysis\b|\btechnical\b|\bchart\b|\b\d+\s+(more\s+)?([a-z()]+\s+){0,3}(altcoins?|cryptos?|cryptocurrenc\w+|coins|tokens|memecoins?|stocks|shares|reasons?|things|ways|signs|signals)\b|
\bto\s+watch\b|\btop\s+\d+\b|\bshould\s+you\b|\bis\s+it\s+(too\s+late|time)\b|\bbest\b|\bbetter\s+buy\b|\bworth\s+buying\b|
\bmorning\s+bid\b|\bstock\s+market\s+today\b|\bmarket\s+watch\b|\bcrypto\s+news\s+today\b|\bhere'?s\s+(what|why|how)\b|\bwhat\s+happened\b|\bweek\s+ahead\b|\brecap\b|
\blead\s+(big\s+)?(losers|gainers)\b|\b(could|may|might)\s+(be\s+)?(gearing|rally|surge|soar|crash|drop|fall|rise|hit|reach|double|explode|dump|pump|tank)\b|
\b(must|needs?\s+to)\s+(clear|hold|break|reclaim|defend)\b|\bopinion\b|\bexplained\b|\bhow\s+to\b|\bwhat\s+(to\s+expect|it\s+means|this\s+means)\b|
\bsignals?\s+for\b|\b(says?|sees|expects?|predicts?|thinks|believes)\b.{0,40}\b(bottom|top|rally|crash|upside|downside|rebound|recovery|\$\d)|\beyes\s+\$|\bwhere\s+.{0,30}\s+(heads?|goes|trade)\b|\bnext\s+(move|target)\b|\bisn'?t\s+off\s+the\s+table\b)""", re.I | re.X)


def e_comentariu(titlu: str) -> bool:
    return bool(COMENTARIU.search(titlu or ""))


def _clasa(symbol: str) -> str:
    from .exchange import asset_class
    return asset_class(str(symbol).split("/")[0])


def lideri(simboluri) -> dict:
    """Ca engine.leaders(): BTC pentru crypto, SPYX pentru acțiuni și tradiționale (BTC dacă lipsește)."""
    syms = list(simboluri)
    btc = next((s for s in syms if s.startswith(("BTC/", "XBT/"))), None)
    spy = next((s for s in syms if s.startswith(("SPYX/", "SPY/"))), btc)
    return {"crypto": btc, "actiuni": spy, "traditional": spy}


def ferestre(P: pd.DataFrame, clase: dict, lider: dict) -> pd.DataFrame:
    """P: închiderile pe bare de 1 h (index = ora de deschidere a barei, coloane = piețe), fără goluri de oră.
    Returnează, pe fiecare bară k și piață: r6, σ6, z, β, partea comună f6 și cea proprie, cu σ-ul ei."""
    P = P.sort_index()
    R1 = np.log(P.where(P > 0)).diff()
    r6 = R1.rolling(ORE_MISCARE, min_periods=ORE_MISCARE).sum()
    sd = R1.rolling(BARE_SIGMA, min_periods=MIN_BARE_SIGMA).std().shift(ORE_MISCARE) * np.sqrt(ORE_MISCARE)
    beta = pd.DataFrame(np.nan, index=R1.index, columns=R1.columns)
    f6 = pd.DataFrame(np.nan, index=R1.index, columns=R1.columns)
    sd_p = sd.copy()
    for cls_, L in lider.items():
        cols = [c for c in R1.columns if clase.get(c, "crypto") == cls_]
        if not cols or L is None or L not in R1.columns:
            continue
        rl = R1[L]
        rol = R1[cols].rolling(BARE_BETA, min_periods=MIN_BARE_BETA)
        cov = rol.cov(rl)
        varl = rl.rolling(BARE_BETA, min_periods=MIN_BARE_BETA).var()
        b = cov.div(varl.where(varl > 0), axis=0)
        vr = rol.var()
        vprop = (vr - cov.pow(2).div(varl.where(varl > 0), axis=0)).clip(lower=0)
        b = b.shift(ORE_MISCARE)
        if L in cols:
            b[L] = 1.0
        beta[cols] = b
        f6[cols] = b.mul(r6[L], axis=0)
        sp = np.sqrt(vprop).shift(ORE_MISCARE) * np.sqrt(ORE_MISCARE)
        if L in cols:
            sp[L] = sd[L]
        sd_p[cols] = sp
    nr, nc = r6.shape
    W = pd.DataFrame({"ts": np.repeat(r6.index.to_numpy(np.int64), nc), "symbol": np.tile(np.asarray(r6.columns, object), nr)})
    for nume, X in (("r6", r6), ("sd", sd), ("beta", beta), ("f6", f6), ("sd_p", sd_p)):
        W[nume] = X.reindex(index=r6.index, columns=r6.columns).to_numpy(float).ravel()
    W = W[W["r6"].notna() & W["sd"].notna() & (W["sd"] > 0)].copy()
    W["z"] = W["r6"] / W["sd"]
    W["f6"] = W["f6"].fillna(0.0)
    W["proprie"] = W["r6"] - W["f6"]
    W["start"] = W["ts"].astype(np.int64) - (ORE_MISCARE - 1) * H_MS
    W["end"] = W["ts"].astype(np.int64) + H_MS
    return W


def episoade(W: pd.DataFrame, prag: float = PRAG_Z) -> pd.DataFrame:
    """Ferestrele cu |z| > prag; cele care se suprapun pe aceeași piață și în același sens = o singură mișcare
    (păstrăm fereastra cu |z| maxim)."""
    F = W[W["z"].abs() > prag].sort_values(["symbol", "end"])
    out = []
    for _, g in F.groupby("symbol", sort=False):
        cur, cur_end = None, None
        for r in g.itertuples(index=False):
            if cur is not None and np.sign(r.r6) == np.sign(cur.r6) and r.start < cur_end:
                cur_end = r.end
                if abs(r.z) > abs(cur.z):
                    cur = r
                continue
            if cur is not None:
                out.append(cur)
            cur, cur_end = r, r.end
        if cur is not None:
            out.append(cur)
    return pd.DataFrame(out, columns=W.columns) if out else W.iloc[0:0].copy()


class _Index:
    """Știrile pe piață (și MACRO), în ordinea orei de disponibilitate, cu povestea și tonul fiecărui articol."""

    def __init__(self, news: pd.DataFrame):
        self.n = news.reset_index(drop=True)
        self.pe = {}
        for i, s in enumerate(self.n["symbols"].fillna("")):
            for x in s.split(","):
                if x:
                    self.pe.setdefault(x, []).append(i)
        self.ts = self.n["avail_ts"].to_numpy(np.int64) if len(self.n) else np.zeros(0, np.int64)

    def intre(self, simbol: str, a: int, b: int) -> list:
        """Indicii știrilor legate de `simbol` cu ora de disponibilitate în (a, b]."""
        return [i for i in self.pe.get(simbol, ()) if a < self.ts[i] <= b]

    def povesti(self, idx: list) -> list:
        """Prima știre din fiecare poveste (o poveste = un eveniment)."""
        vazut, out = set(), []
        for i in idx:
            p = self.n.at[i, "pov"]
            if p not in vazut:
                vazut.add(p)
                out.append(i)
        return out


def _stire(ix: _Index, i: int, start: int) -> dict:
    r = ix.n.loc[i]
    return {"ts": int(r["avail_ts"]), "titlu": str(r["title"]), "sursa": str(r["source"] or ""),
            "url": str(r["url"] or ""), "ton": round(float(r["ton"]), 2),
            "cand": "înainte" if int(r["avail_ts"]) <= start else "în timpul",
            "tip": "comentariu" if bool(r["comentariu"]) else "eveniment"}


def explica(E: pd.DataFrame, ix: _Index, lider: dict, clase: dict) -> list:
    out = []
    for e in E.itertuples(index=False):
        start, end, sym = int(e.start), int(e.end), e.symbol
        L = lider.get(clase.get(sym, "crypto"))
        inainte = ix.povesti(ix.intre(sym, start - ORE_MISCARE * H_MS, end))
        dupa = [i for i in ix.povesti(ix.intre(sym, start - ORE_MISCARE * H_MS, end + ORE_MISCARE * H_MS))
                if ix.ts[i] > end]
        comuna = (sym != L and np.sign(e.f6) == np.sign(e.r6) and abs(e.f6) >= PARTE_COMUNA * abs(e.r6))
        lid = ix.povesti(ix.intre(L, start - ORE_MISCARE * H_MS, end)) if (comuna and L) else []
        macro = ix.povesti(ix.intre("MACRO", start - ORE_MISCARE * H_MS, end))
        ton = float(sum(ix.n.at[i, "ton"] for i in inainte))
        ton_i = float(sum(ix.n.at[i, "ton"] for i in inainte if ix.ts[i] <= start))
        eveniment = [i for i in inainte if not ix.n.at[i, "comentariu"]]
        if comuna:  # mișcarea pieței comune explică cel puțin jumătate: știrea pieței (dacă e) vine pe locul doi
            verdict = "piața comună"
        elif eveniment:
            verdict = "știre"
        elif inainte or dupa:
            verdict = "doar comentarii"
        else:
            verdict = "fără știre"
        inainte = eveniment + [i for i in inainte if ix.n.at[i, "comentariu"]]  # evenimentele întâi
        out.append({
            "simbol": sym, "start": start, "sfarsit": end, "sus": bool(e.r6 > 0),
            "miscare_pct": round(100 * (float(np.exp(e.r6)) - 1), 2), "z": round(float(e.z), 2),
            "sigma_pct": round(100 * float(e.sd), 2),
            "lider": L, "beta": None if pd.isna(e.beta) else round(float(e.beta), 2),
            # în % simplu, ca mișcarea: (1 + mișcare) = (1 + comună) × (1 + proprie); clasarea rămâne pe log
            "comuna_pct": round(100 * float(np.expm1(e.f6)), 2), "proprie_pct": round(100 * float(np.expm1(e.proprie)), 2),
            "z_proprie": None if not (e.sd_p and e.sd_p > 0) else round(float(e.proprie / e.sd_p), 2),
            "explicatie": verdict,
            "stiri": [_stire(ix, i, start) for i in inainte[:5]], "stiri_n": len(inainte),
            "dupa": [_stire(ix, i, start) | {"cand": "după"} for i in dupa[:3]], "dupa_n": len(dupa),
            "stiri_lider_n": len(lid), "stiri_lider": [_stire(ix, i, start) for i in lid[:2]],
            "macro_n": len(macro),
            "ton": round(ton, 2),
            "ton_acord": None if not inainte or ton == 0 else bool(np.sign(ton) == np.sign(e.r6)),
            "ton_acord_inainte": None if ton_i == 0 else bool(np.sign(ton_i) == np.sign(e.r6)),
        })
    out.sort(key=lambda m: -m["sfarsit"] * 1e3 - abs(m["z"]))
    return out


def control(W: pd.DataFrame, ix: _Index, E: pd.DataFrame, ore_vecine: int = 12) -> dict:
    """Controlul potrivit: pentru fiecare mișcare, ferestrele liniștite (|z| < 1) ale ACELEIAȘI piețe care se termină
    la cel mult ±12 h de ea (aceeași acoperire a surselor), din 3 în 3 ore. Procentul celor cu o știre a pieței în
    aceeași fereastră (start − 6 h, sfârșit] e ce s-ar vedea și fără mișcare; media pe mișcări."""
    if E.empty:
        return {"n": 0, "miscari": 0, "cu_stire_pct": None}
    Q = W[W["z"].abs() < 1]
    Q = Q[(Q["ts"].astype(np.int64) // H_MS) % 3 == 0]
    pe = {s: g for s, g in Q.groupby("symbol")}
    rate, n = [], 0
    for e in E.itertuples(index=False):
        g = pe.get(e.symbol)
        if g is None:
            continue
        g = g[(g["end"] - int(e.end)).abs() <= ore_vecine * H_MS]
        if g.empty:
            continue
        k = [bool(ix.intre(e.symbol, int(a) - ORE_MISCARE * H_MS, int(b))) for a, b in g[["start", "end"]].itertuples(index=False)]
        rate.append(float(np.mean(k)))
        n += len(k)
    if not rate:
        return {"n": 0, "miscari": 0, "cu_stire_pct": None}
    return {"n": n, "miscari": len(rate), "cu_stire_pct": round(100.0 * float(np.mean(rate)), 1)}


def rezumat(M: list, ctl: dict) -> dict:
    n = len(M)
    if not n:
        return {"miscari": 0, "control": ctl}
    pe = {}
    for m in M:
        pe[m["explicatie"]] = pe.get(m["explicatie"], 0) + 1
    cu = sum(m["stiri_n"] > 0 for m in M)
    acord = [m["ton_acord"] for m in M if m["ton_acord"] is not None]
    acord_i = [m["ton_acord_inainte"] for m in M if m["ton_acord_inainte"] is not None]
    fara = {}
    for m in M:
        if m["explicatie"] == "fără știre":
            fara[m["simbol"]] = fara.get(m["simbol"], 0) + 1
    pct = round(100.0 * cu / n, 1)
    return {
        "miscari": n, "sus": sum(m["sus"] for m in M), "jos": sum(not m["sus"] for m in M),
        "pe_explicatie": {k: {"n": v, "pct": round(100.0 * v / n, 1)} for k, v in sorted(pe.items(), key=lambda x: -x[1])},
        "cu_stire_pct": pct,
        "control": ctl,
        "peste_control_pp": None if ctl.get("cu_stire_pct") is None else round(pct - ctl["cu_stire_pct"], 1),
        "ton_acord_pct": round(100.0 * sum(acord) / len(acord), 1) if acord else None, "ton_acord_n": len(acord),
        "ton_acord_inainte_pct": round(100.0 * sum(acord_i) / len(acord_i), 1) if acord_i else None,
        "ton_acord_inainte_n": len(acord_i),
        "cu_stire_inainte_pct": round(100.0 * sum(any(x["cand"] == "înainte" for x in m["stiri"]) for m in M) / n, 1),
        "fara_stire_pe_piata": [{"simbol": s, "n": k} for s, k in sorted(fara.items(), key=lambda x: (-x[1], x[0]))[:12]],
    }


def raport(store, now_ms: int = None, ore: int = 72, vol_min: float = VOL_MIN, prag: float = PRAG_Z,
           clase: dict = None, cache: bool = True) -> dict:
    """Mișcările mari care s-au încheiat în ultimele `ore` ore, fiecare cu explicația ei, plus rezumatul."""
    t_calc = time.time()
    now_ms = int(now_ms or time.time() * 1000)
    cheie = (now_ms // (CACHE_S * 1000) if cache else now_ms, ore, vol_min, prag)
    if cache and cheie in _cache:
        return _cache[cheie]
    t0 = now_ms - ore * H_MS
    t_c = t0 - (BARE_SIGMA + ORE_MISCARE + 2) * H_MS
    cd = store.df("SELECT symbol, ts, c FROM candles WHERE ts >= ? AND ts <= ?", (t_c, now_ms))
    if cd.empty:
        return {"ore": ore, "miscari": [], "rezumat": rezumat([], {"n": 0, "cu_stire_pct": None})}
    P = cd.pivot_table(index="ts", columns="symbol", values="c", aggfunc="last")
    P = P.reindex(np.arange(int(P.index.min()), int(P.index.max()) + H_MS, H_MS))
    clase = dict(clase or {})
    for s in P.columns:
        clase.setdefault(s, _clasa(s))
    lider = lideri(P.columns)
    W = ferestre(P, clase, lider)
    W = W[(W["end"] > t0) & (W["end"] <= now_ms)]
    piete = set(P.columns)
    excluse = []
    if vol_min and vol_min > 0:
        try:
            v = store.df("SELECT symbol, vol24 FROM inregistrari WHERE ts = (SELECT MAX(ts) FROM inregistrari)")
        except Exception:
            v = pd.DataFrame()
        if not v.empty:
            vol = dict(zip(v["symbol"], v["vol24"].fillna(0)))
            excluse = sorted(s for s in piete if vol.get(s, 0.0) < vol_min)
            piete -= set(excluse)
    W = W[W["symbol"].isin(piete)]
    E = episoade(W, prag)
    news = store.df("SELECT id, avail_ts, title, source, url, symbols FROM news WHERE avail_ts > ? AND avail_ts <= ? "
                    "ORDER BY avail_ts, id", (t0 - 2 * ORE_MISCARE * H_MS - 24 * H_MS, now_ms + 1))
    from .stiri_poveste import povesti
    from .stiri_ton import ton
    news["pov"] = povesti(news["id"].tolist(), news["avail_ts"].tolist(), news["title"].tolist(),
                          news["symbols"].tolist()) if len(news) else []
    news["ton"] = [float(ton(t or "")) for t in news["title"]] if len(news) else []
    news["comentariu"] = [e_comentariu(t) for t in news["title"]] if len(news) else []
    ix = _Index(news)
    M = explica(E, ix, lider, clase)
    ctl = control(W, ix, E)
    out = {"ore": ore, "de_la": t0, "pana_la": now_ms, "prag_z": prag, "orizont_ore": ORE_MISCARE,
           "piete": len(piete), "excluse_fara_volum": len(excluse), "vol_min": vol_min,
           "miscari": M, "rezumat": rezumat(M, ctl), "calcul_s": round(time.time() - t_calc, 2)}
    if cache:
        _cache.clear()
        _cache[cheie] = out
    return out
