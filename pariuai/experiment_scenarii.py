"""[LAB] M3 (mandatul „Generația următoare”, Cosmin 9.12.2026 19:13): motorul de scenarii virtuale.

Pentru FIECARE piață cu cotație și FIECARE bară orară, două tranzacții virtuale, LONG și SHORT, pe trei orizonturi
(1 h, 6 h, 24 h), evaluate după toate costurile pe mijlocul cotației, indiferent dacă AI-ul le-a executat sau nu:
  - prețul: mijlocul (bid + ask) / 2 al cotației Kraken din oră în oră (`spread_istoric`), la ts și la ts + h.
    Aceeași convenție ca `brain._fwd_mijloc` (cotația cu marcajul ts ≈ închiderea lumânării ts, momentul deciziei);
  - costul, ca în laborator (`laborator._close`): comision 5 pb pe fiecare latură (pe valoarea umplerii), alunecare 3 pb
    și jumătate din spreadul real la intrare și la ieșire, plus fundingul orar (`funding`, etichetele ts + 1 … ts + h);
  - fără informații din viitor: un scenariu (ts, h) se scrie numai după ce cotația de la ts + h există.
Două tabele permanente (append-only: INSERT OR IGNORE, nimic nu se șterge; aplicația le creează):
  - `lab_scenarii` (ts, symbol, h): spreadul la intrare și la ieșire, fundingul, randamentul brut pe mijloc, netul
    LONG și netul SHORT, în pb pe valoarea intrării;
  - `lab_scenarii_decizie` (ts, symbol): ce știa AI-ul la ts (ansamblul, rangul, rețeaua orară, fiecare voce) și ce a
    executat contul principal în ora barei (latura, învățare sau nu). Predicțiile se șterg după 60 de zile; aici rămân.
De aici învață ponderile și rețelele (`set_invatare`). Nu decide nimic, nu schimbă nicio tranzacție sau limită.
Pe zi: ~178 de piețe × 24 de bare × 3 orizonturi × 2 laturi ≈ 25.600 de scenarii."""
import math
import time

import numpy as np
import pandas as pd

H = 3_600_000
ORIZONTURI = (1, 6, 24)
FEE, SLIP = 0.0005, 0.0003          # ca în laborator.py (comision și alunecare pe latură)
SP_MAX = 0.05                       # spread relativ peste 5%: cotație greșită, piața lipsește la bara aceea
RESCAN_ORE = 72                     # cotațiile întârziate (aplicația oprită, descărcarea la 6 h) intră la pașii următori
ZILE_START = 14                     # prima rulare: cel mult 14 zile înapoi, de la prima bară cu predicții
MAX_BARE_PAS = 24 * 4               # cel mult 4 zile de bare noi pe un pas (prima rulare nu blochează bucla)
VOCI = ("trend", "revenire", "relatii", "stiri", "maestri", "ml", "istoric")
LICHID_SP = 0.01                    # piețe lichide: spread sub 1% la intrare (ca U3 și învățarea)
K_TOP = 2                           # top 2 LONG + ultimele 2 SHORT pe bară, ca R5 / M8

SCHEMA_SCENARII = ("CREATE TABLE IF NOT EXISTS lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, "
                   "fund_pb REAL, brut_pb REAL, net_long_pb REAL, net_short_pb REAL, PRIMARY KEY (ts, symbol, h)) "
                   "WITHOUT ROWID")
SCHEMA_DECIZIE = ("CREATE TABLE IF NOT EXISTS lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, "
                  "rang REAL, retea REAL, trend REAL, revenire REAL, relatii REAL, stiri REAL, maestri REAL, ml REAL, "
                  "istoric REAL, exec_latura INTEGER, exec_invatare INTEGER, PRIMARY KEY (ts, symbol)) WITHOUT ROWID")


def asigura(store):
    store.execute(SCHEMA_SCENARII)
    store.execute(SCHEMA_DECIZIE)
    store.execute("CREATE INDEX IF NOT EXISTS ix_lab_scen_h ON lab_scenarii(h, ts)")


def _tabel(store, nume) -> bool:
    try:
        return bool(store.query("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (nume,)))
    except Exception:
        return False


def _f(x, nd=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, nd) if math.isfinite(x) else None


# ---------- calculul (funcție pură, testată separat) ----------
def net_pb(mid0, mid1, sp0, sp1, fund_rel):
    """Netul LONG și SHORT în pb pe valoarea intrării, exact ca o tranzacție a laboratorului umplută la mijloc:
    intrarea la mijloc × (1 ± (alunecare + spread/2)), ieșirea la fel, comision pe fiecare umplere, funding
    (`fund_rel` = Σ ratelor orare: LONG plătește când e pozitiv, SHORT primește)."""
    mid0, mid1 = np.asarray(mid0, float), np.asarray(mid1, float)
    sp0, sp1, fund_rel = np.asarray(sp0, float), np.asarray(sp1, float), np.asarray(fund_rel, float)
    e_l, f_l = mid0 * (1 + SLIP + sp0 / 2), mid1 * (1 - SLIP - sp1 / 2)
    e_s, f_s = mid0 * (1 - SLIP - sp0 / 2), mid1 * (1 + SLIP + sp1 / 2)
    nl = (f_l - e_l) / e_l - FEE - FEE * f_l / e_l - fund_rel
    ns = (e_s - f_s) / e_s - FEE - FEE * f_s / e_s + fund_rel
    return nl * 1e4, ns * 1e4


def _cotatii(store, t0: int, t1: int) -> pd.DataFrame:
    q = store.df("SELECT symbol, ts, bid, ask FROM spread_istoric WHERE ts >= ? AND ts <= ?", (int(t0), int(t1)))
    if q is None or q.empty:
        return pd.DataFrame(columns=["symbol", "ts", "mid", "sp"])
    b, a = q["bid"].astype(float), q["ask"].astype(float)
    mid = (b + a) / 2
    with np.errstate(divide="ignore", invalid="ignore"):
        sp = (a - b) / mid
    q = q.assign(mid=mid, sp=sp)
    q = q[(b > 0) & (a >= b) & np.isfinite(q["sp"]) & (q["sp"] <= SP_MAX)]
    return q[["symbol", "ts", "mid", "sp"]].drop_duplicates(["symbol", "ts"], keep="last")


def calculeaza(quotes: pd.DataFrame, funding: pd.DataFrame, ts_de_la: int, ts_pana_la: int, h: int) -> pd.DataFrame:
    """Scenariile cu decizia la ts în [ts_de_la, ts_pana_la] și ieșirea la ts + h bare. quotes: symbol, ts, mid, sp.
    funding: symbol, ts, rate (rata orară cu eticheta ts + 1 bară). Doar perechile cu cotație la ambele capete."""
    if quotes is None or quotes.empty:
        return pd.DataFrame()
    q0 = quotes[(quotes["ts"] >= ts_de_la) & (quotes["ts"] <= ts_pana_la)]
    if q0.empty:
        return pd.DataFrame()
    q1 = quotes.rename(columns={"mid": "mid1", "sp": "sp1"}).assign(ts=lambda d: d["ts"] - int(h) * H)
    m = q0.merge(q1, on=["symbol", "ts"], how="inner")
    if m.empty:
        return pd.DataFrame()
    fr = np.zeros(len(m))
    if funding is not None and len(funding):
        F = funding.pivot_table(index="ts", columns="symbol", values="rate", aggfunc="last")
        try:
            st = F.stack(future_stack=True)
        except TypeError:  # pandas < 2.1
            st = F.stack()
        st = st[np.isfinite(st)]
        ts_arr, sym_arr = m["ts"].to_numpy("int64"), m["symbol"].to_numpy()
        for k in range(1, int(h) + 1):
            v = st.reindex(pd.MultiIndex.from_arrays([ts_arr + k * H, sym_arr])).to_numpy(float)
            fr += np.nan_to_num(v, nan=0.0)
    nl, ns = net_pb(m["mid"], m["mid1"], m["sp"], m["sp1"], fr)
    return pd.DataFrame({"ts": m["ts"].astype("int64"), "symbol": m["symbol"], "h": int(h),
                         "sp0": m["sp"].astype(float), "sp1": m["sp1"].astype(float), "fund_pb": fr * 1e4,
                         "brut_pb": (m["mid1"] / m["mid"] - 1.0) * 1e4, "net_long_pb": nl, "net_short_pb": ns,
                         "mid0": m["mid"].astype(float)})


def _decizie(store, ts_list, simboluri_mid: pd.DataFrame) -> list:
    """Contextul deciziei pe (ts, symbol): ce spunea AI-ul la ts și ce a executat contul principal în ora barei."""
    if simboluri_mid.empty:
        return []
    t0, t1 = int(min(ts_list)), int(max(ts_list))
    d = simboluri_mid[["ts", "symbol", "mid0"]].drop_duplicates(["ts", "symbol"]).set_index(["ts", "symbol"])
    if _tabel(store, "predictions"):
        p = store.df("SELECT ts, symbol, voice, signal FROM predictions WHERE ts >= ? AND ts <= ? ORDER BY id",
                     (t0, t1))
        if p is not None and len(p):
            p = p.drop_duplicates(["ts", "symbol", "voice"], keep="first")
            w = p.pivot_table(index=["ts", "symbol"], columns="voice", values="signal", aggfunc="first")
            for col, voce in [("ansamblu", "ansamblu"), ("rang", "ansamblu_rang")] + [(v, v) for v in VOCI]:
                if voce in w.columns:
                    d[col] = w[voce].reindex(d.index)
    if _tabel(store, "neuronal_pred"):
        n = store.df("SELECT ts, symbol, pred FROM neuronal_pred WHERE ts >= ? AND ts <= ?", (t0, t1))
        if n is not None and len(n):
            d["retea"] = n.drop_duplicates(["ts", "symbol"]).set_index(["ts", "symbol"])["pred"].reindex(d.index)
    d["exec_latura"], d["exec_invatare"] = 0, 0
    tr = store.df("SELECT symbol, side, entry_ts, why FROM trades WHERE entry_ts >= ? AND entry_ts < ?",
                  (t0, t1 + H))
    if tr is not None and len(tr):
        tr = tr.assign(ts=(tr["entry_ts"].astype("int64") // H) * H,
                       lat=np.where(tr["side"].astype(str).str.lower().str.startswith("l"), 1, -1),
                       inv=tr["why"].astype(str).str.startswith("[învățare]").astype(int))
        tr = tr.drop_duplicates(["ts", "symbol"], keep="first").set_index(["ts", "symbol"])
        hit = d.index.intersection(tr.index)
        d.loc[hit, "exec_latura"] = tr.loc[hit, "lat"].to_numpy()
        d.loc[hit, "exec_invatare"] = tr.loc[hit, "inv"].to_numpy()
    cols = ["mid0", "ansamblu", "rang", "retea"] + list(VOCI) + ["exec_latura", "exec_invatare"]
    for c in cols:
        if c not in d.columns:
            d[c] = np.nan
    d = d.reset_index()
    out = []
    for r in d[["ts", "symbol"] + cols].itertuples(index=False):
        row = [int(r[0]), str(r[1])]
        for v in r[2:-2]:
            row.append(float(v) if v is not None and np.isfinite(v) else None)
        row += [int(r[-2]), int(r[-1])]
        out.append(tuple(row))
    return out


def actualizeaza(store, now_ms: int = None) -> dict:
    """Un pas, o dată pe bară: scrie scenariile ale căror ieșiri au cotație (ts + h ≤ ultima cotație ≤ acum) și
    contextul deciziei lor. Idempotent. Întoarce câte rânduri noi au intrat și cât a durat."""
    t_start = time.time()
    asigura(store)
    if not _tabel(store, "spread_istoric"):
        return {"noi": 0, "motiv": "fără cotații"}
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    r = store.query("SELECT MAX(ts) FROM spread_istoric WHERE ts <= ?", (now_ms,))
    qmax = r[0][0] if r and r[0][0] is not None else None
    if qmax is None:
        return {"noi": 0, "motiv": "fără cotații"}
    qmax = int(qmax)
    start = qmax - ZILE_START * 86_400_000
    if _tabel(store, "predictions"):
        p0 = store.query("SELECT MIN(ts) FROM predictions WHERE voice='ansamblu'")
        if p0 and p0[0][0] is not None:
            start = max(start, int(p0[0][0]))
    start = (start // H) * H
    noi, dec_noi, plan = 0, 0, []
    for h in ORIZONTURI:
        last = store.query("SELECT MAX(ts) FROM lab_scenarii WHERE h=?", (int(h),))[0][0]
        de_la = start if last is None else max(start, int(last) - RESCAN_ORE * H)
        pana = min(qmax - int(h) * H, de_la + MAX_BARE_PAS * H)
        if pana >= de_la:
            plan.append((h, de_la, pana))
    if not plan:
        return {"noi": 0, "decizii_noi": 0, "secunde": round(time.time() - t_start, 2)}
    t0 = min(p[1] for p in plan)
    t1 = max(p[2] + p[0] * H for p in plan)
    quotes = _cotatii(store, t0, t1)
    fund = store.df("SELECT symbol, ts, rate FROM funding WHERE ts > ? AND ts <= ?", (t0, t1)) \
        if _tabel(store, "funding") else pd.DataFrame()
    toate = []
    for h, de_la, pana in plan:
        sc = calculeaza(quotes, fund, de_la, pana, h)
        if sc.empty:
            continue
        ex = store.df("SELECT ts, symbol FROM lab_scenarii WHERE h=? AND ts >= ? AND ts <= ?", (int(h), de_la, pana))
        if ex is not None and len(ex):
            k = pd.MultiIndex.from_frame(ex[["ts", "symbol"]].astype({"ts": "int64"}))
            sc = sc[~pd.MultiIndex.from_frame(sc[["ts", "symbol"]]).isin(k)]
        if sc.empty:
            continue
        rows = list(sc[["ts", "symbol", "h", "sp0", "sp1", "fund_pb", "brut_pb", "net_long_pb", "net_short_pb"]]
                    .itertuples(index=False, name=None))
        store.executemany("INSERT OR IGNORE INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)",
                          [(int(a), str(b), int(c), float(d), float(e), float(f), float(g), float(i), float(j))
                           for a, b, c, d, e, f, g, i, j in rows])
        noi += len(rows)
        toate.append(sc[["ts", "symbol", "mid0"]])
    if toate:
        s = pd.concat(toate).drop_duplicates(["ts", "symbol"])
        ex = store.df("SELECT ts, symbol FROM lab_scenarii_decizie WHERE ts >= ? AND ts <= ?",
                      (int(s["ts"].min()), int(s["ts"].max())))
        if ex is not None and len(ex):
            k = pd.MultiIndex.from_frame(ex[["ts", "symbol"]].astype({"ts": "int64"}))
            s = s[~pd.MultiIndex.from_frame(s[["ts", "symbol"]]).isin(k)]
        if len(s):
            rows = _decizie(store, s["ts"].tolist(), s)
            store.executemany("INSERT OR IGNORE INTO lab_scenarii_decizie VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
            dec_noi = len(rows)
    return {"noi": int(noi), "decizii_noi": int(dec_noi), "ultima_cotatie": qmax,
            "secunde": round(time.time() - t_start, 2)}


# ---------- pentru învățare și pentru raport ----------
def set_invatare(store, de_la_ms: int = 0, h: int = 6) -> pd.DataFrame:
    """Setul de învățare: un rând pe (ts, symbol) cu netul LONG și SHORT pe orizontul h, după costuri pe mijloc, și
    tot ce știa AI-ul la ts (vocile, ansamblul, rangul, rețeaua) plus ce a executat. Pentru ponderi și rețele (M3)."""
    asigura(store)
    return store.df("SELECT s.ts, s.symbol, s.h, s.sp0, s.sp1, s.fund_pb, s.brut_pb, s.net_long_pb, s.net_short_pb, "
                    "d.mid0, d.ansamblu, d.rang, d.retea, d.trend, d.revenire, d.relatii, d.stiri, d.maestri, d.ml, "
                    "d.istoric, d.exec_latura, d.exec_invatare FROM lab_scenarii s LEFT JOIN lab_scenarii_decizie d "
                    "ON d.ts = s.ts AND d.symbol = s.symbol WHERE s.h = ? AND s.ts >= ? ORDER BY s.ts",
                    (int(h), int(de_la_ms)))


def _ic_bara(ts, x, y) -> tuple:
    """IC Spearman mediu pe bară (min. 8 piețe) și t pe bare. Vectorizat (o singură trecere prin grupuri)."""
    df = pd.DataFrame({"ts": np.asarray(ts, "int64"), "x": np.asarray(x, float), "y": np.asarray(y, float)}).dropna()
    if df.empty:
        return None, None, 0
    g = df.groupby("ts")
    df["rx"], df["ry"] = g["x"].rank(), g["y"].rank()
    g = df.groupby("ts")
    df["dx"] = df["rx"] - g["rx"].transform("mean")
    df["dy"] = df["ry"] - g["ry"].transform("mean")
    a = df.assign(xy=df["dx"] * df["dy"], xx=df["dx"] ** 2, yy=df["dy"] ** 2).groupby("ts")[["xy", "xx", "yy"]].sum()
    n = df.groupby("ts").size()
    with np.errstate(divide="ignore", invalid="ignore"):
        c = a["xy"] / np.sqrt(a["xx"] * a["yy"])
    v = c[(n >= 8) & np.isfinite(c)].to_numpy(float)
    if len(v) == 0:
        return None, None, 0
    t = float(v.mean() / v.std(ddof=1) * math.sqrt(len(v))) if len(v) > 1 and v.std(ddof=1) > 0 else None
    return float(v.mean()), t, int(len(v))


def _top_k(g: pd.DataFrame, col: str, k: int = K_TOP) -> dict:
    """Pe bară: netul mediu al primelor k LONG (semnalul cel mai mare) și al ultimelor k SHORT, față de media
    tuturor piețelor din bară pe aceeași latură (alegerea la întâmplare). pb pe tranzacție. Egalitățile (ex. vocea
    „istoric”: aceeași valoare pe zeci de piețe) se rup la întâmplare, cu sămânță fixă; altfel ordinea alfabetică ar
    alege mereu aceleași piețe și ar părea un avantaj (pe 59 de bare: +82 pb „față de aleator”, t 7,3 → +11, t 1,1)."""
    b = g.dropna(subset=[col])[["ts", col, "net_long_pb", "net_short_pb"]]
    if b.empty:
        return {}
    b = b.assign(_r=np.random.default_rng(20261209).random(len(b))).sort_values(["ts", col, "_r"])
    gr = b.groupby("ts")
    b["_jos"], b["_sus"] = gr.cumcount(), gr.cumcount(ascending=False)
    n = gr["ts"].transform("size")
    b = b[n >= 2 * k + 2]
    if b.empty:
        return {}
    gr = b.groupby("ts")
    lo = b[b["_sus"] < k].groupby("ts")["net_long_pb"].mean()
    sh = b[b["_jos"] < k].groupby("ts")["net_short_pb"].mean()
    lo_r, sh_r = gr["net_long_pb"].mean().reindex(lo.index), gr["net_short_pb"].mean().reindex(lo.index)
    lo, sh, lo_r, sh_r = (x.to_numpy(float) for x in (lo, sh.reindex(lo.index), lo_r, sh_r))
    d = (lo - lo_r + sh - sh_r) / 2

    def t(x):
        return _f(x.mean() / x.std(ddof=1) * math.sqrt(len(x)), 2) if len(x) > 2 and x.std(ddof=1) > 0 else None
    return {"bare": int(len(lo)), "long_pb": _f(lo.mean()), "short_pb": _f(sh.mean()),
            "net_pb": _f((lo.mean() + sh.mean()) / 2), "fata_de_aleator_pb": _f(d.mean()), "t": t(d),
            "aleator_long_pb": _f(lo_r.mean()), "aleator_short_pb": _f(sh_r.mean())}


def raport(store, now_ms: int = None, zile: int = 7, h: int = 6) -> dict:
    """Raportul orar al motorului de scenarii: câte scenarii pe zi, câte au net pozitiv (oportunitățile după cost),
    pe fiecare semnal IC-ul pe mijloc și top 2 LONG + ultimele 2 SHORT față de alegerea la întâmplare (LONG și SHORT
    separat), toate piețele și cele lichide, plus deciziile executate față de cele neexecutate."""
    asigura(store)
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    tot = store.query("SELECT COUNT(*), MIN(ts), MAX(ts) FROM lab_scenarii")[0]
    if not tot[0]:
        return {"scenarii": 0}
    ultim = int(tot[2])
    de_la = ultim - int(zile) * 86_400_000
    per = store.df("SELECT h, COUNT(*) AS n, AVG(brut_pb) AS brut, AVG(net_long_pb) AS nl, AVG(net_short_pb) AS ns, "
                   "AVG(CASE WHEN net_long_pb > 0 OR net_short_pb > 0 THEN 1.0 ELSE 0.0 END) AS opt, "
                   "AVG(CASE WHEN sp0 < ? THEN 1.0 ELSE 0.0 END) AS lic FROM lab_scenarii WHERE ts > ? GROUP BY h",
                   (LICHID_SP, de_la))
    zi = store.query("SELECT COUNT(*) FROM lab_scenarii WHERE ts > ?", (ultim - 86_400_000,))[0][0]
    out = {"scenarii": int(tot[0]) * 2, "randuri": int(tot[0]), "prima_bara": int(tot[1]), "ultima_bara": ultim,
           "scenarii_ultimele_24h": int(zi) * 2, "zile": int(zile), "orizont_raport": int(h),
           "pe_orizont": {int(r.h): {"scenarii": int(r.n) * 2, "brut_pb": _f(r.brut), "net_long_pb": _f(r.nl),
                                     "net_short_pb": _f(r.ns), "cost_pb": _f(-(r.nl + r.ns) / 2),
                                     "oportunitati_pct": _f(100 * r.opt), "lichide_pct": _f(100 * r.lic)}
                          for r in per.itertuples()}}
    s = set_invatare(store, de_la, h)
    if s.empty:
        return out
    semnale = ["ansamblu", "rang", "retea"] + list(VOCI)
    for nume, sub in (("toate", s), ("lichide", s[s["sp0"] < LICHID_SP])):
        rez = {}
        for col in semnale:
            if sub[col].notna().sum() < 50:
                continue
            ic, t_ic, nb = _ic_bara(sub["ts"].to_numpy(), sub[col].to_numpy(float), sub["brut_pb"].to_numpy(float))
            rez[col] = {"ic_mijloc": _f(ic, 4), "ic_t": _f(t_ic, 2), "bare_ic": nb, **_top_k(sub, col)}
        out[f"semnale_{nume}"] = rez
    ex = s[s["exec_latura"].fillna(0) != 0]
    if len(ex):
        lat = ex["exec_latura"].astype(int)
        ales = np.where(lat > 0, ex["net_long_pb"], ex["net_short_pb"])
        opus = np.where(lat > 0, ex["net_short_pb"], ex["net_long_pb"])
        # aceeași latură, aceleași bare, piețele neexecutate (alegerea la întâmplare de comparat)
        neex = s[(s["exec_latura"].fillna(0) == 0) & s["ts"].isin(ex["ts"])]
        m_l = neex.groupby("ts")["net_long_pb"].mean()
        m_s = neex.groupby("ts")["net_short_pb"].mean()
        ref = np.where(lat > 0, ex["ts"].map(m_l), ex["ts"].map(m_s))
        out["executate"] = {"n": int(len(ex)), "long": int((lat > 0).sum()), "short": int((lat < 0).sum()),
                            "invatare": int(ex["exec_invatare"].fillna(0).sum()),
                            "net_ales_pb": _f(np.nanmean(ales)), "net_opus_pb": _f(np.nanmean(opus)),
                            "neexecutate_aceeasi_latura_pb": _f(np.nanmean(ref)),
                            "long_pb": _f(np.nanmean(ales[lat.to_numpy() > 0])) if (lat > 0).any() else None,
                            "short_pb": _f(np.nanmean(ales[lat.to_numpy() < 0])) if (lat < 0).any() else None}
    return out
