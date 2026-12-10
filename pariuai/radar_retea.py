"""[RADAR] R4: rețeaua care crește singură (`neuronal.py`), în panou.

Ce arată, numai din memorie (nu schimbă nicio decizie, tranzacție, poziție de studiu sau limită):
    pas       = ultimul pas orar: neuroni, încercări păstrate / aruncate, IC pe 14 zile nevăzute, IC live 24 h și direcția
                la cele mai sigure 20%, exact cum le raportează rețeaua (eticheta ei: randamentul pe 6 h față de restul
                pieței, pe închidere, toate piețele);
    istoric   = aceleași cifre pas cu pas, pentru grafic (neuronii în timp, încercările păstrate / aruncate, IC-urile);
    acum      = prezicerile ultimei bare: primele K piețe LONG și ultimele K SHORT, numai dintre cele tranzacționabile
                (spread < 1%, volum 24 h ≥ 250k USD, ca intrările de învățare U1), cu costul dus-întors;
    acum6h    = ce s-a întâmplat cu prezicerile ultimei bare verificate (de obicei cea de acum 6 h): mișcarea pe mark
                (fără mark, închiderea), față de piață, și netul ca tranzacție, după costul real;
    bani      = verificarea în bani pe ultimele ore: pe fiecare bară verificată, primele K LONG + ultimele K SHORT
                tranzacționabile, net după costul real (comision 2×5 pb + alunecare 2×3 pb + jumătate din spreadul la
                intrare și la ieșire) + funding; intervalul 95% grupat pe blocuri de 6 h (`radar_laborator.statistica`);
                plus treptele prezicerii (cincimi pe bară) → ce a făcut piața față de restul, și IC-ul pe piețele
                tranzacționabile, ca să se vadă dacă IC-ul raportat de rețea rezistă acolo unde se poate tranzacționa;
    minut     = rețeaua „la minut” (R1), dacă există tabelele ei.
Fără informații din viitor: rezultatul unei preziceri apare numai după ce bara de la +6 h există."""
import math
import time

import numpy as np
import pandas as pd

from .radar_laborator import statistica, _semn

H = 3_600_000
ORIZONT = 6
FEE_PB, SLIP_PB = 5.0, 3.0          # pe sens, ca în cost.py / broker.py
SPREAD_MAX = 0.01                   # tranzacționabil: spread < 1% …
VOLUM_MIN = 250_000.0               # … și volum 24 h ≥ 250k USD (engine.INVATARE_VOLUM_MIN)
K = 5
ORE_BANI = 72


def _r(x, n=1):
    try:
        x = float(x)
        return round(x, n) if math.isfinite(x) else None
    except Exception:
        return None


def _nume(sym) -> str:
    return str(sym).split("/")[0]


def _exista(store, tabel: str) -> bool:
    try:
        return not store.df("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (tabel,)).empty
    except Exception:
        return False


def _pas(store, tabel: str, n: int = 400):
    """Rândurile din neuronal_istoric(_1m), în ordinea timpului, și rezumatul ultimului pas."""
    if not _exista(store, tabel):
        return None, []
    h = store.df(f"SELECT * FROM {tabel} ORDER BY ts DESC LIMIT ?", (int(n),))
    if h.empty:
        return None, []
    h = h.sort_values("ts")
    rows = [{"ts": int(r.ts), "neuroni": int(r.neuroni), "incercari": int(r.incercari), "acceptat": int(r.acceptat or 0),
             "ic_validare": _r(r.ic_validare, 4), "ic_live": _r(r.ic_live_24h, 4), "n_live": int(r.n_live_24h or 0),
             "directie": _r(None if r.directie_live_24h is None else 100.0 * float(r.directie_live_24h), 1)}
            for r in h.itertuples(index=False)]
    u = h.iloc[-1]
    pastrate = max(int(u["neuroni"]) - 1, 0)       # rețeaua pornește cu un neuron și crește numai prin încercări păstrate
    pas = {"ts": int(u["ts"]), "neuroni": int(u["neuroni"]), "incercari": int(u["incercari"]), "pastrate": pastrate,
           "aruncate": max(int(u["incercari"]) - pastrate, 0), "ic_validare": _r(u["ic_validare"], 4),
           "ic_live_24h": _r(u["ic_live_24h"], 4), "n_live_24h": int(u["n_live_24h"] or 0),
           "directie_live_24h": _r(None if u["directie_live_24h"] is None else 100.0 * float(u["directie_live_24h"]), 1),
           "randuri": int(u["randuri"] or 0), "secunde": _r(u["secunde"], 1), "pasi": int(len(h))}
    return pas, rows


def _cazuri(store, now_ms: int, ore: int) -> tuple:
    """Prezicerile orare ale rețelei pe ultimele `ore` (+ orizontul), cu cotația de la decizie și de la +6 h."""
    t0 = now_ms - (int(ore) + ORIZONT + 1) * H
    p = store.df("SELECT ts, symbol, pred FROM neuronal_pred WHERE ts >= ?", (t0,))
    if p.empty:
        return p, None
    p["ts"] = p["ts"].astype("int64")
    ir = store.df("SELECT ts, symbol, mark, spread, funding, vol24 FROM inregistrari WHERE ts >= ? ORDER BY ts",
                  (t0,)).drop_duplicates(["ts", "symbol"], keep="first")
    cd = store.df("SELECT ts, symbol, c FROM candles WHERE ts >= ?", (t0,))
    ultima = store.df("SELECT MAX(ts) AS m FROM candles")
    ultima = int(ultima["m"].iloc[0]) if not ultima.empty and ultima["m"].iloc[0] is not None else int(p["ts"].max())
    d = p.merge(ir, on=["ts", "symbol"], how="left").merge(cd, on=["ts", "symbol"], how="left")
    d["t_out"] = d["ts"] + ORIZONT * H
    d = d.merge(ir[["ts", "symbol", "mark", "spread"]].rename(columns={"ts": "t_out", "mark": "mark_out", "spread": "s_out"}),
                on=["t_out", "symbol"], how="left")
    d = d.merge(cd.rename(columns={"ts": "t_out", "c": "c_out"}), on=["t_out", "symbol"], how="left")
    for k in ("pred", "mark", "spread", "funding", "vol24", "c", "mark_out", "s_out", "c_out"):
        d[k] = pd.to_numeric(d[k], errors="coerce")
    d["lichid"] = (d["spread"] >= 0) & (d["spread"] < SPREAD_MAX) & (d["vol24"] >= VOLUM_MIN) & (d["mark"] > 0)
    are_mark = (d["mark"] > 0) & (d["mark_out"] > 0)
    are_c = (d["c"] > 0) & (d["c_out"] > 0)
    d["pe_mark"] = are_mark
    d["brut_pb"] = np.where(are_mark, (d["mark_out"] / d["mark"].where(d["mark"] > 0, 1.0) - 1.0) * 1e4,
                            np.where(are_c, (d["c_out"] / d["c"].where(d["c"] > 0, 1.0) - 1.0) * 1e4, np.nan))
    # verificabil numai după ce bara de la +6 h există; fără mișcare 0 (piață fără nicio tranzacție în orizont)
    d.loc[(d["t_out"] > ultima) | (d["brut_pb"] == 0), "brut_pb"] = np.nan
    s_in = d["spread"].where(d["spread"] >= 0)
    s_out = d["s_out"].where(d["s_out"] >= 0).fillna(s_in)
    d["cost_pb"] = 2 * FEE_PB + 2 * SLIP_PB + (s_in + s_out) / 2 * 1e4
    d["cost_dec_pb"] = 2 * FEE_PB + 2 * SLIP_PB + s_in * 1e4          # la decizie: spreadul de ieșire = cel de acum
    d["fund_long_pb"] = -d["funding"].fillna(0.0) * ORIZONT * 1e4
    med = d[d["brut_pb"].notna()].groupby("ts")["brut_pb"].median()
    d["rel_pb"] = d["brut_pb"] - d["ts"].map(med)
    return d, ultima


def _rand(r, sens: int, verificat: bool) -> dict:
    x = {"simbol": r["symbol"], "nume": _nume(r["symbol"]), "scor": _r(r["pred"], 3), "sens": "LONG" if sens > 0 else "SHORT",
         "cost_pb": _r(r["cost_dec_pb"] if not verificat else r["cost_pb"]), "spread_pb": _r(r["spread"] * 1e4)}
    if verificat:
        brut = float(r["brut_pb"])
        net = sens * brut - float(r["cost_pb"]) + sens * float(r["fund_long_pb"])
        x.update({"brut_pb": _r(brut), "rel_pb": _r(r["rel_pb"]), "net_pb": _r(net), "pe_mark": bool(r["pe_mark"]),
                  "verdict": "corect" if sens * brut > 0 else "gresit"})
    return x


def _alege(g: pd.DataFrame, k: int):
    g = g[g["lichid"] & g["pred"].notna()]
    return g.nlargest(k, "pred"), g.nsmallest(k, "pred")


def _ic(g: pd.DataFrame) -> float:
    if len(g) < 10:
        return float("nan")
    return float(g["pred"].rank().corr(g["rel_pb"].rank()))


def raport(store, now_ms: int = None, k: int = K, ore: int = ORE_BANI) -> dict:
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    out = {"exista": False, "k": int(k), "ore": int(ore), "spread_max_pct": SPREAD_MAX * 100, "volum_min": VOLUM_MIN,
           "pas": None, "istoric": [], "acum": None, "acum6h": None, "bani": None, "minut": None}
    pas, ist = _pas(store, "neuronal_istoric")
    out["pas"], out["istoric"] = pas, ist
    mp, mist = _pas(store, "neuronal_istoric_1m")
    if mp:
        mp["piete"] = None
        if _exista(store, "neuronal_pred_1m"):
            q = store.df("SELECT COUNT(DISTINCT symbol) AS n FROM neuronal_pred_1m WHERE ts = ?", (mp["ts"],))
            mp["piete"] = int(q["n"].iloc[0]) if not q.empty else None
        out["minut"] = mp
    if not _exista(store, "neuronal_pred"):
        return out
    d, ultima = _cazuri(store, now_ms, ore)
    if d.empty:
        return out
    out["exista"] = True
    # ---- acum: ultima bară prezisă ----
    t_acum = int(d["ts"].max())
    g = d[d["ts"] == t_acum]
    L, S = _alege(g, k)
    prag = float(L["pred"].min()) if len(L) else math.inf
    out["acum"] = {"ts": t_acum, "piete": int(len(g)), "lichide": int(g["lichid"].sum()),
                   "long": [_rand(r, 1, False) for _, r in L.iterrows()],
                   "short": [_rand(r, -1, False) for _, r in S.iterrows()],
                   "nelichide_peste": int(((~g["lichid"]) & (g["pred"] > prag)).sum())}
    # ---- verificate: bare cu rezultat ----
    v = d[d["brut_pb"].notna()]
    if v.empty:
        return out
    t6 = int(v["ts"].max())
    g6 = v[v["ts"] == t6]
    L6, S6 = _alege(g6, k)
    r6 = [_rand(r, 1, True) for _, r in L6.iterrows()] + [_rand(r, -1, True) for _, r in S6.iterrows()]
    net6 = [x["net_pb"] for x in r6 if x["net_pb"] is not None]
    out["acum6h"] = {"ts": t6, "ts_out": t6 + ORIZONT * H, "long": r6[:len(L6)], "short": r6[len(L6):],
                     "pe_mark_pct": _r(100.0 * float(g6["pe_mark"].mean()), 0),
                     "net_pb": _r(np.mean(net6)) if net6 else None,
                     "nimerit": int(sum(x["verdict"] == "corect" for x in r6)), "n": int(len(r6)),
                     "piata_pb": _r(float(g6["brut_pb"].median()))}
    # ---- în bani, pe ultimele ore ----
    tr = []
    ics = []
    vl = v[v["lichid"]]
    for ts, gg in vl.groupby("ts"):
        Lb, Sb = _alege(gg, k)
        for sens, part in ((1, Lb), (-1, Sb)):
            for _, r in part.iterrows():
                tr.append((int(ts), sens, sens * r["brut_pb"] - r["cost_pb"] + sens * r["fund_long_pb"], sens * r["brut_pb"] > 0,
                           sens * r["rel_pb"]))
        ics.append(_ic(gg))
    T = pd.DataFrame(tr, columns=["ts", "sens", "net", "nimerit", "rel"])
    bani = {"bare": int(vl["ts"].nunique()), "de_la": int(v["ts"].min()), "pana_la": int(v["ts"].max()),
            "pe_mark_pct": _r(100.0 * float(vl["pe_mark"].mean()), 0) if len(vl) else None,
            "ic_lichide": _r(np.nanmean(ics), 4) if any(np.isfinite(ics)) else None,
            "ic_lichide_pozitiv_pct": _r(100.0 * float(np.mean([x > 0 for x in ics if np.isfinite(x)])), 0)
            if any(np.isfinite(ics)) else None}
    for nume, m in (("long", T["sens"] == 1), ("short", T["sens"] == -1), ("total", T["sens"] != 0)):
        x = T[m]
        st = statistica(x["net"].to_numpy(), (x["ts"] + ORIZONT * H).to_numpy())
        st.pop("_se", None)
        st["nimerit_pct"] = _r(100.0 * float(x["nimerit"].mean())) if len(x) else None
        st["fata_de_piata_pb"] = _r(float(x["rel"].mean())) if len(x) else None
        st["semn"] = _semn(st)
        bani[nume] = st
    # treptele prezicerii (cincimi pe fiecare bară, piețele tranzacționabile) → mișcarea față de restul pieței
    trepte = []
    if len(vl) >= 50:
        q = vl.groupby("ts")["pred"].transform(lambda s: pd.qcut(s.rank(method="first"), 5, labels=False)
                                               if len(s) >= 5 else pd.Series(np.nan, index=s.index))
        nume_q = ("cele mai SHORT (1/5)", "2/5", "3/5", "4/5", "cele mai LONG (5/5)")
        for i in range(5):
            x = vl[q == i]
            st = statistica(x["rel_pb"].to_numpy(), (x["ts"] + ORIZONT * H).to_numpy())
            trepte.append({"treapta": nume_q[i], "n": st["n"], "scor": _r(float(x["pred"].mean()), 3) if len(x) else None,
                           "rel_pb": st["pb"], "ic95": st["ic95"], "semn": _semn(st),
                           "sus_pct": _r(100.0 * float((x["rel_pb"] > 0).mean())) if len(x) else None})
    bani["trepte"] = trepte
    out["bani"] = bani
    return out
