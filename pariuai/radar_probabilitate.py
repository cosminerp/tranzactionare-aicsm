"""Probabilitatea măsurată a radarului, după costuri (protocol B20 „Radar de confluență și calibrare în bani” și
„C. Radarul fiecărei piețe”): ce a urmat, în bani, după fiecare beculeț.

Pe fiecare piață × bară decisă de AI (predicțiile „ansamblu” deja verificate după orizont, prima copie a barei):
    E_net LONG / SHORT la decizie = exact formula din cost.scor_economic, cu cotația înregistrată la bară
        (spreadul de acum, spreadul de ieșire estimat = mediana spreadurilor TRECUTE ale pieței pe 14 zile, fundingul);
    rezultatul realizat pe sensul ales = sens × mișcarea prețului mark (fără saltul bid/ask al ultimei tranzacții;
        fără mark, închiderea lumânării) − costul real (comision 2×5 + alunecare 2×3 + (spread intrare + spread ieșire) / 2)
        + fundingul încasat pe sens.
Tabelele:
    după E_net (beculețul DEC): treapta câștigului net așteptat pe cel mai bun sens → cât a nimerit, cât a rămas net;
    după familie (PREȚ, COM, ȘTIRI, POZ): beculețul verde = sensul LONG, roșu = SHORT, tranzacționat singur.
        Contribuțiile în pb se refac exact, ca în radar (K × w × s / Σw), numai pe barele cu ponderile salvate la decizie
        (`ponderi_decizie`); celelalte bare nu se ghicesc. POZ = fundingul pe orizont, nu are nevoie de ponderi;
    după tăria semnalului |s|: sensul semnalului.
Culorile nu se adună ca voturi: fiecare beculeț e măsurat singur. Intervalul 95% e grupat pe blocuri de 6 ore (cazurile
din același bloc se suprapun și nu sunt independente). Fără verdict: piețele fără nicio tranzacție în orizont (mișcare 0).
Doar informații de la decizie pentru E_net și culori; rezultatul vine numai după orizont. Nu schimbă nicio decizie,
tranzacție sau poziție de studiu: doar citește memoria."""
import json
import math
import time

import numpy as np
import pandas as pd

H = 3_600_000
FEE_PB, SLIP_PB = 5.0, 3.0          # ca în cost.py / broker.py, pe sens
ZILE_PROFIL = 14                    # spreadul de ieșire estimat (cost.ZILE_PROFIL)
PRAG_PB = 2.0                       # pragul vizual al radarului (radar_familii.PRAG_PB)
MIN_BLOCURI = 3                     # intervalul 95% cere cazuri din cel puțin 3 blocuri de 6 h
VOCI_PRET = ("trend", "revenire", "maestri", "ml", "kronos")
TREPTE_E = ((-math.inf, -40.0, "sub −40"), (-40.0, -25.0, "−40 … −25"), (-25.0, -15.0, "−25 … −15"),
            (-15.0, -5.0, "−15 … −5"), (-5.0, PRAG_PB, "−5 … +2"), (PRAG_PB, 20.0, "+2 … +20 (verde)"),
            (20.0, math.inf, "peste +20 (verde)"))
TREPTE_S = ((0.0, 0.05), (0.05, 0.10), (0.10, 0.15), (0.15, 0.25), (0.25, 0.35), (0.35, 1.01))
FAMILII = (("pret", "PREȚ"), ("comun", "COM"), ("stiri", "ȘTIRI"), ("pozitionare", "POZ"))


def _voci():
    try:
        from .brain import VOCI, TAC_LA_ZERO
        return list(VOCI), tuple(TAC_LA_ZERO)
    except Exception:
        return ["trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric"], ("stiri", "kronos", "istoric")


def _r(x, n=1):
    try:
        x = float(x)
        return round(x, n) if math.isfinite(x) else None
    except Exception:
        return None


def date_cazuri(store, now_ms: int = None, zile: int = 30) -> pd.DataFrame:
    """Un rând pe piață × bară verificată: E_long, E_short, sensul ales, rezultatul net realizat (pb) și contribuțiile
    familiilor (pb; NaN pe barele fără ponderi salvate)."""
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    t0 = now_ms - int(zile) * 86_400_000
    p = store.df("SELECT id, ts, symbol, horizon, signal, expected, realized FROM predictions "
                 "WHERE evaluated=1 AND voice='ansamblu' AND ts >= ? ORDER BY id", (t0,))
    if p.empty:
        return pd.DataFrame()
    voci, tac = _voci()
    e = p.drop_duplicates(["ts", "symbol"], keep="first")  # prima copie a barei = cea pe care s-a decis
    e = e[pd.to_numeric(e["realized"], errors="coerce").notna()]
    e = e[(e["realized"] != 0) & (e["ts"] + e["horizon"].astype("int64") * H <= now_ms)]
    if e.empty:
        return pd.DataFrame()
    ir = store.df("SELECT ts, symbol, mark, spread, funding FROM inregistrari WHERE ts >= ? ORDER BY ts",
                  (t0 - ZILE_PROFIL * 86_400_000,)).drop_duplicates(["ts", "symbol"], keep="first")
    if ir.empty:
        return pd.DataFrame()
    ir["spread"] = pd.to_numeric(ir["spread"], errors="coerce")
    ok_sp = ir["spread"].where(ir["spread"] >= 0)
    # spreadul de ieșire estimat la decizie: mediana spreadurilor trecute (inclusiv bara deciziei), ultimele 14 zile
    ir["s_est"] = ok_sp.groupby(ir["symbol"]).transform(lambda s: s.rolling(ZILE_PROFIL * 24, min_periods=1).median())
    d = e.merge(ir, on=["ts", "symbol"], how="inner")
    d = d[d["spread"].notna() & (d["spread"] >= 0)]
    if d.empty:
        return pd.DataFrame()
    d["t_out"] = d["ts"] + d["horizon"].astype("int64") * H
    iesire = ir[["ts", "symbol", "mark", "spread"]].rename(columns={"ts": "t_out", "mark": "mark_out", "spread": "s_out"})
    d = d.merge(iesire, on=["t_out", "symbol"], how="left")
    h = d["horizon"].astype(float)
    s_in = d["spread"].astype(float)
    s_est = d["s_est"].where(d["s_est"].notna(), s_in).astype(float)
    rate = pd.to_numeric(d["funding"], errors="coerce").fillna(0.0).astype(float)
    mu = pd.to_numeric(d["expected"], errors="coerce").fillna(0.0).astype(float) * 1e4
    cost_dec = 2 * FEE_PB + 2 * SLIP_PB + (s_in + s_est) / 2 * 1e4
    fl = -rate * h * 1e4                                      # fundingul încasat de LONG pe orizont
    d["mu_pb"], d["fund_long_pb"] = mu, fl
    d["e_long_pb"] = mu - cost_dec + fl
    d["e_short_pb"] = -mu - cost_dec - fl
    d["e_best_pb"] = np.maximum(d["e_long_pb"], d["e_short_pb"])
    d["sens"] = np.where(d["e_long_pb"] >= d["e_short_pb"], 1, -1)
    # rezultatul: mark la decizie → mark la orizont; fără mark, închiderea lumânării (log-randamentul salvat)
    m0 = pd.to_numeric(d["mark"], errors="coerce")
    m1 = pd.to_numeric(d["mark_out"], errors="coerce")
    are_mark = (m0 > 0) & (m1 > 0)
    d["pe_mark"] = are_mark
    d["brut_pb"] = np.where(are_mark, (m1 / m0.where(m0 > 0, 1.0) - 1.0) * 1e4,
                            (np.exp(d["realized"].astype(float)) - 1.0) * 1e4)
    s_out = pd.to_numeric(d["s_out"], errors="coerce")
    s_out = s_out.where(s_out.notna() & (s_out >= 0), s_in)
    d["cost_real_pb"] = 2 * FEE_PB + 2 * SLIP_PB + (s_in + s_out) / 2 * 1e4
    # contribuțiile familiilor (pb, pentru LONG): numai pe barele cu ponderile salvate la decizie
    for k in ("pret", "comun", "stiri"):
        d["f_" + k] = np.nan
    d["f_pozitionare"] = fl
    try:
        pw = store.df("SELECT ts, ponderi FROM ponderi_decizie WHERE ts >= ?", (t0,))
    except Exception:
        pw = pd.DataFrame()
    W = {}
    for ts, txt in pw.itertuples(index=False):
        try:
            W[int(ts)] = {v: float(x) for v, x in json.loads(txt).items()}
        except Exception:
            pass
    d["ponderi_salvate"] = d["ts"].astype("int64").isin(list(W))
    if W and d["ponderi_salvate"].any():
        tw = sorted(int(t) for t in d.loc[d["ponderi_salvate"], "ts"].unique())
        semne = ",".join("?" * len(voci))
        vo = store.df(f"SELECT id, ts, symbol, voice, signal FROM predictions WHERE ts >= ? AND ts <= ? AND voice IN ({semne}) "
                      "ORDER BY id", (tw[0], tw[-1], *voci))
        vo = vo[vo["ts"].isin(tw)].drop_duplicates(["ts", "symbol", "voice"], keep="first")
        V = vo.pivot(index=["ts", "symbol"], columns="voice", values="signal")
        idx = d.index[d["ponderi_salvate"]]
        x = d.loc[idx, ["ts", "symbol"]].join(V, on=["ts", "symbol"])
        for v in voci:
            x[v] = pd.to_numeric(x[v], errors="coerce").fillna(0.0) if v in x else 0.0  # o voce nesalvată = 0 (a tăcut)
        wv = {}
        for v in voci:
            col = pd.Series([W[int(t)].get(v, 0.0) for t in x["ts"]], index=x.index, dtype=float)
            if v in tac:
                col = col.where(x[v] != 0, 0.0)
            wv[v] = col
        tot = sum(wv.values()).replace(0.0, 1.0)
        comb = sum(x[v] * wv[v] for v in voci) / tot
        mu_s = d.loc[idx, "mu_pb"]
        K = (mu_s / comb.where(comb.abs() > 1e-12, np.nan)).fillna(0.0)
        c = {v: K * wv[v] * x[v] / tot for v in voci}
        d.loc[idx, "f_pret"] = sum(c[v] for v in VOCI_PRET if v in c)
        d.loc[idx, "f_comun"] = c.get("relatii", 0.0)
        d.loc[idx, "f_stiri"] = c.get("stiri", 0.0)
    return d.reset_index(drop=True)


def _rand(x: pd.DataFrame, sens, nume: str, orizont_h: int = 6) -> dict:
    """n, cât a nimerit (mișcarea pe sens > 0), net mediu realizat (pb) și intervalul 95% grupat pe blocuri de orizont."""
    sens = np.asarray(sens, dtype=float)
    brut = sens * x["brut_pb"].to_numpy(float)
    net = brut - x["cost_real_pb"].to_numpy(float) + sens * x["fund_long_pb"].to_numpy(float)
    n = len(x)
    out = {"treapta": nume, "n": int(n), "nimerit_pct": None, "net_pb": None, "ic95_pb": None, "brut_pb": None,
           "asteptat_pb": None, "long": int((sens > 0).sum()), "short": int((sens < 0).sum())}
    if n == 0:
        return out
    out["nimerit_pct"] = _r(100.0 * float((brut > 0).mean()), 1)
    out["net_pb"] = _r(net.mean(), 1)
    out["brut_pb"] = _r(brut.mean(), 1)
    asteptat = np.where(sens > 0, x["e_long_pb"].to_numpy(float), x["e_short_pb"].to_numpy(float))
    out["asteptat_pb"] = _r(asteptat.mean(), 1)
    bloc = (x["ts"].to_numpy("int64") // (int(orizont_h) * H))
    out["blocuri"] = int(len(np.unique(bloc)))
    if out["blocuri"] >= MIN_BLOCURI:  # cu 1–2 blocuri de 6 h intervalul nu se poate estima (ar ieși 0)
        dev = pd.Series(net - net.mean())
        s = dev.groupby(bloc).sum()
        out["ic95_pb"] = _r(1.96 * math.sqrt(float((s ** 2).sum())) / n, 1)
    return out


def masura(store, now_ms: int = None, zile: int = 30) -> dict:
    """/api/probabilitate → „masura”: tabelele radarului măsurate după costuri, actualizate la fiecare bară verificată."""
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    d = date_cazuri(store, now_ms, zile)
    out = {"zile": int(zile), "n": int(len(d)), "bare": 0, "dupa_enet": [], "dupa_familie": [], "dupa_semnal": [],
           "toate": None, "bare_cu_ponderi": 0, "pe_mark_pct": None, "prag_pb": PRAG_PB}
    if d.empty:
        return out
    orz = int(pd.to_numeric(d["horizon"], errors="coerce").median())
    out["bare"] = int(d["ts"].nunique())
    out["orizont_h"] = orz
    out["de_la"], out["pana_la"] = int(d["ts"].min()), int(d["ts"].max())
    out["pe_mark_pct"] = _r(100.0 * float(d["pe_mark"].mean()), 1)
    out["cost_real_pb"] = _r(d["cost_real_pb"].mean(), 1)
    out["miscare_pb"] = _r(d["brut_pb"].abs().mean(), 1)
    if out["miscare_pb"]:
        # cât trebuie nimerit ca să rămână ceva: 0,5 + cost / (2 × mișcarea medie)
        out["prag_nimerit_pct"] = _r(100.0 * (0.5 + float(d["cost_real_pb"].mean()) / (2.0 * float(d["brut_pb"].abs().mean()))), 1)
    out["toate"] = _rand(d, d["sens"], "toate (sensul cu E_net mai bun)", orz)
    eb = d["e_best_pb"]
    for lo, hi, nm in TREPTE_E:
        m = (eb > lo) & (eb <= hi)
        if m.any():
            out["dupa_enet"].append(_rand(d[m], d.loc[m, "sens"], nm, orz))
    out["bare_cu_ponderi"] = int(d.loc[d["ponderi_salvate"], "ts"].nunique())
    for k, sc in FAMILII:
        col = pd.to_numeric(d["f_" + k], errors="coerce")
        for semn, culoare in ((1, "verde"), (-1, "roșu")):
            m = (col > PRAG_PB) if semn > 0 else (col < -PRAG_PB)
            r = _rand(d[m], np.full(int(m.sum()), semn), f"{sc} {culoare}", orz)
            r.update({"familie": k, "scurt": sc, "culoare": culoare, "masurabile": int(col.notna().sum())})
            out["dupa_familie"].append(r)
    a = pd.to_numeric(d["signal"], errors="coerce").abs()
    sg = np.sign(pd.to_numeric(d["signal"], errors="coerce").fillna(0.0))
    for lo, hi in TREPTE_S:
        m = (a > lo) & (a <= hi) & (sg != 0)
        if m.any():
            out["dupa_semnal"].append(_rand(d[m], sg[m], f"{lo:.2f} … {min(hi, 1.0):.2f}", orz))
    return out
