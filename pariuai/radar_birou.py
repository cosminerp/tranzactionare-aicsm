"""[RADAR] Pagina biroului (MANDAT_COMPANIE §11 „Pagina desk”), numai din registre, numai citite.

Întrebarea la care răspunde: unde pierde (sau câștigă) fiecare birou — în DIRECȚIE, în COST sau în SELECȚIE?
Pentru fiecare idee maturizată a biroului (`comp_oportunitati.realizat_pb`, netul la 6 h, pe mijloc, după costuri):
    brut   = mișcarea pe sensul ideii, pe mijloc (`lab_scenarii.brut_pb` × sens), pb pe notional;
    cost   = brut − net (comision 5 pb + alunecare 3 pb pe fiecare latură, jumătate de spread la intrare și la ieșire,
             funding) — exact costul cu care e socotit netul, nu o estimare;
    selecția = netul ideii − netul mediu al UNIVERSULUI biroului pe aceeași bară și aceeași latură (toate piețele
             eligibile ale biroului: spread < 1%, cu decizie scrisă — aceeași eligibilitate ca la evaluarea companiei).
             Selecția > 0 = biroul a ales mai bine decât oricare piață a lui luată la întâmplare.
Toate intervalele sunt ±95%, grupate pe blocuri de 6 h (ideile sunt ținute 6 h); verde / roșu numai când intervalul
nu atinge 0. Regimul = randamentul BTC pe 24 h la bara deciziei (cunoscut la decizie, fără viitor).
Pe lângă rezumatul tuturor birourilor, pagina unui birou are: speranța (câștig mediu / pierdere medie), scăderea maximă,
ideile față de universul lui pe latură și pe regim, Σ cumulat față de univers, fiecare piață a biroului (de câte ori a
fost aleasă, cu ce rezultat, ce ar fi dat mereu LONG / mereu SHORT) și pozițiile lui din portofoliul companiei.
Tezele pozițiilor (K6, Position Manager) nu există încă în registre: pagina o spune, nu le inventează.
Nu creează tabele și nu scrie nimic."""
import math
import time

import numpy as np
import pandas as pd

from .radar_companie import _birouri, _num, _r, _stat

H = 3_600_000
ORIZONT = 6
SPREAD_MAX = 0.01            # ca `company.desks.SPREAD_MAX` / evaluarea companiei
BTC = "BTC/USD:USD"
MAX_PIETE = 80
MAX_POZITII = 30


def _harta():
    try:
        from .company.registry import birou
        return birou
    except Exception:
        return lambda s: None


def _exista(store, *tabele) -> bool:
    try:
        d = store.df("SELECT name FROM sqlite_master WHERE type = 'table'")
        return set(tabele) <= set(d["name"])
    except Exception:
        return False


def _f(x, n=1):
    return _r(x, n)


def _medie(s):
    s = _num(pd.Series(s)).dropna()
    return float(s.mean()) if len(s) else None


def _scadere_max(x) -> float:
    x = np.asarray(x, dtype=float)
    if not len(x):
        return 0.0
    c = np.cumsum(x)
    return float(np.max(np.maximum.accumulate(np.concatenate([[0.0], c]))[1:] - c))


def _date(store):
    """Ideile birourilor (toate, cu rezultatul când există) + universul fiecărui birou pe fiecare bară + regimul BTC."""
    O = store.df("SELECT ts, desk, symbol, sens, mu_pb, p_net_pozitiv, experiment, evidenta, model, spread, realizat_pb "
                 "FROM comp_oportunitati")
    for k in ("mu_pb", "p_net_pozitiv", "experiment", "evidenta", "spread", "realizat_pb", "sens"):
        O[k] = _num(O[k])
    O["ts"] = O["ts"].astype("int64")
    if O.empty:
        return O, pd.DataFrame(), pd.Series(dtype=float)
    t0 = int(O["ts"].min())
    S = store.df("SELECT s.ts, s.symbol, s.brut_pb, s.net_long_pb, s.net_short_pb, s.sp0 FROM lab_scenarii s "
                 "JOIN lab_scenarii_decizie d ON d.ts = s.ts AND d.symbol = s.symbol "
                 "WHERE s.h = ? AND s.ts >= ? AND s.sp0 < ? AND d.ansamblu IS NOT NULL AND s.net_long_pb IS NOT NULL",
                 (ORIZONT, t0, SPREAD_MAX))
    for k in ("brut_pb", "net_long_pb", "net_short_pb", "sp0"):
        S[k] = _num(S[k])
    S["ts"] = S["ts"].astype("int64")
    b = _harta()
    S["desk"] = S["symbol"].map(b)
    S = S[S["desk"].notna()]
    try:
        c = store.df("SELECT ts, c FROM candles WHERE symbol = ? AND ts >= ? ORDER BY ts", (BTC, t0 - 25 * H))
        c = c.set_index(c["ts"].astype("int64"))["c"].astype(float)
        r24 = (c / c.reindex(c.index - 24 * H).to_numpy() - 1.0)       # cunoscut la închiderea barei = la decizie
    except Exception:
        r24 = pd.Series(dtype=float)
    return O, S, r24


def _idei(O, S, r24) -> pd.DataFrame:
    """Ideile maturizate, cu brutul, costul, universul aceleiași laturi pe aceeași bară și selecția."""
    I = O[O["realizat_pb"].notna()].copy()
    if I.empty:
        return I
    I = I.merge(S[["ts", "symbol", "brut_pb"]], on=["ts", "symbol"], how="left")
    U = S.groupby(["ts", "desk"]).agg(univ_l=("net_long_pb", "mean"), univ_s=("net_short_pb", "mean"),
                                      n_univ=("symbol", "size")).reset_index()
    I = I.merge(U, on=["ts", "desk"], how="left")
    I["brut_dir"] = I["sens"] * I["brut_pb"]
    I["cost"] = I["brut_dir"] - I["realizat_pb"]
    I["univ"] = np.where(I["sens"] > 0, I["univ_l"], I["univ_s"])
    I["selectie"] = I["realizat_pb"] - I["univ"]
    I["btc_r24"] = I["ts"].map(r24) if len(r24) else np.nan
    return I


def _rez(g: pd.DataFrame) -> dict:
    """Cifrele unui grup de idei maturizate: net, brut, cost, selecție (±95%), precizia direcției, câștigătoarele."""
    if g is None or g.empty:
        return {"n": 0}
    t = g["ts"].to_numpy()
    bd = g["brut_dir"].dropna()
    sel = g[g["selectie"].notna()]
    return {
        "n": int(len(g)), "bare": int(g["ts"].nunique()),
        "zile": int(pd.to_datetime(g["ts"], unit="ms").dt.date.nunique()),
        "net": _stat(g["realizat_pb"].to_numpy(), t),
        "brut_pb": _f(bd.mean()) if len(bd) else None,
        "cost_pb": _f(g["cost"].dropna().mean()) if g["cost"].notna().any() else None,
        "selectie": _stat(sel["selectie"].to_numpy(), sel["ts"].to_numpy()) if len(sel) else {"n": 0},
        "directie_pct": _f(100.0 * float((bd > 0).mean()), 1) if len(bd) else None,
        "castig_pct": _f(100.0 * float((g["realizat_pb"] > 0).mean()), 1),
    }


def _perechi(O: pd.DataFrame) -> pd.Series:
    """Barele în care biroul a propus și LONG, și SHORT pe aceeași piață (pereche care pierde sigur de două ori costul)."""
    if O.empty:
        return pd.Series(dtype=int)
    x = O.groupby(["ts", "desk", "symbol"])["sens"].nunique()
    x = x[x > 1].reset_index()
    return x.groupby("desk")["ts"].nunique()


def _rezumat(O, S, I, nume: dict, stari: dict) -> list:
    per = _perechi(O)
    bare_desk = O.groupby("desk")["ts"].nunique() if len(O) else pd.Series(dtype=int)
    univ_med = S.groupby(["ts", "desk"]).size().groupby("desk").median() if len(S) else pd.Series(dtype=float)
    out = []
    for desk in sorted(set(O["desk"]) if len(O) else set()):
        g = I[I["desk"] == desk] if len(I) else I
        r = _rez(g)
        b = g[g["experiment"] == 0] if len(g) else g
        rb = _rez(b)
        out.append({"desk": desk, "nume": nume.get(desk, desk), "stare": stari.get(desk, "—"),
                    **r, "eligibile_mediana": _f(univ_med.get(desk), 0) if desk in univ_med else None,
                    "perechi_ls": int(per.get(desk, 0)), "bare_cu_idei": int(bare_desk.get(desk, 0)),
                    "cu_avantaj": {"n": rb["n"], "net": rb.get("net"), "selectie": rb.get("selectie"),
                                   "brut_pb": rb.get("brut_pb"), "cost_pb": rb.get("cost_pb")}})
    out.sort(key=lambda d: (d["net"]["pb"] if d.get("net") and d["net"].get("pb") is not None else 1e9))
    return out


def _portofoliu(store, S) -> tuple:
    P = store.df("SELECT ts, symbol, sens, desk, mu_pb, w_cio, w_cro, realizat_pb FROM comp_portofoliu")
    for k in ("sens", "mu_pb", "w_cio", "w_cro", "realizat_pb"):
        P[k] = _num(P[k])
    if P.empty:
        return P, {"n": 0}
    P["ts"] = P["ts"].astype("int64")
    P = P.merge(S[["ts", "symbol", "brut_pb"]], on=["ts", "symbol"], how="left") if len(S) else P.assign(brut_pb=np.nan)
    P["brut_dir"] = P["sens"] * P["brut_pb"]
    P["cost"] = P["brut_dir"] - P["realizat_pb"]
    e = P[(P["w_cro"] > 1e-9) & P["realizat_pb"].notna()]
    if e.empty:
        return P, {"n": 0}
    return P, {"n": int(len(e)), "net": _stat(e["realizat_pb"].to_numpy(), e["ts"].to_numpy()),
               "brut_pb": _f(e["brut_dir"].dropna().mean()) if e["brut_dir"].notna().any() else None,
               "cost_pb": _f(e["cost"].dropna().mean()) if e["cost"].notna().any() else None,
               "castig_pct": _f(100.0 * float((e["realizat_pb"] > 0).mean()), 1)}


def _pagina(desk, O, S, I, P, r24, nume, stari, puls) -> dict:
    g = I[I["desk"] == desk] if len(I) else I
    Od = O[O["desk"] == desk]
    Sd = S[S["desk"] == desk] if len(S) else S
    out = {"desk": desk, "nume": nume.get(desk, desk), "stare": stari.get(desk, "—")}
    pr = puls.get(desk) or {}
    out.update({"instrumente": pr.get("n_instrumente"), "eligibile": pr.get("n_eligibile"), "evidenta": pr.get("evidenta"),
                "ultima_decizie": int(Od["ts"].max()) if len(Od) else None,
                "model": str(Od["model"].dropna().iloc[-1]) if Od["model"].notna().any() else None})
    r = _rez(g)
    x = g["realizat_pb"] if len(g) else pd.Series(dtype=float)
    pe_bara = g.groupby("ts")["realizat_pb"].mean().sort_index() if len(g) else pd.Series(dtype=float)
    castig, pierdere = x[x > 0], x[x <= 0]
    r.update({
        "castig_mediu_pb": _f(castig.mean()) if len(castig) else None,
        "pierdere_medie_pb": _f(pierdere.mean()) if len(pierdere) else None,
        "raport_castig": _f(castig.sum() / abs(pierdere.sum()), 2) if len(pierdere) and pierdere.sum() < 0 else None,
        "scadere_max_pb": _f(_scadere_max(pe_bara.to_numpy()), 1),
        "eligibile_mediana": _f(Sd.groupby("ts").size().median(), 0) if len(Sd) else None,
        "perechi_ls": int(_perechi(Od).get(desk, 0)), "bare_cu_idei": int(Od["ts"].nunique()),
    })
    out["cifre"] = r

    # --- ideile biroului față de universul lui: pe latură, după avantajul estimat și pe regimul BTC ---
    randuri = []
    if len(g):
        grupuri = [("Toate ideile", g), ("Cu avantaj estimat (pot intra în portofoliu)", g[g["experiment"] == 0]),
                   ("Experimente (fără avantaj estimat)", g[g["experiment"] != 0]),
                   ("LONG", g[g["sens"] > 0]), ("SHORT", g[g["sens"] < 0]),
                   ("BTC urcă pe 24 h la decizie", g[g["btc_r24"] > 0]), ("BTC scade pe 24 h la decizie", g[g["btc_r24"] <= 0])]
        for et, gg in grupuri:
            if len(gg):
                randuri.append({"eticheta": et, **_rez(gg)})
    if len(Sd):
        ts_ev = set(int(t) for t in g["ts"]) if len(g) else set()
        ub = Sd[Sd["ts"].isin(ts_ev)].groupby("ts").agg(l=("net_long_pb", "mean"), s=("net_short_pb", "mean"),
                                                        b=("brut_pb", "mean"))
        for et, col, sg in (("Universul biroului: mereu LONG (media piețelor, pe bară)", "l", 1),
                            ("Universul biroului: mereu SHORT (media piețelor, pe bară)", "s", -1)):
            if len(ub):
                v = ub[col].to_numpy()
                bb = sg * ub["b"].to_numpy()
                randuri.append({"eticheta": et, "n": int(len(ub)), "bare": int(len(ub)), "univers": True,
                                "net": _stat(v, ub.index.to_numpy()), "brut_pb": _f(np.nanmean(bb)),
                                "cost_pb": _f(np.nanmean(bb - v)), "selectie": {"n": 0},
                                "directie_pct": _f(100.0 * float(np.mean(bb > 0)), 1),
                                "castig_pct": _f(100.0 * float(np.mean(v > 0)), 1)})
    out["comparatii"] = randuri

    # --- Σ cumulat: ideile biroului față de universul aceleiași laturi (media pe bară, pb/idee) ---
    if len(g):
        cb = g.groupby("ts").agg(a=("realizat_pb", "mean"), u=("univ", "mean")).sort_index()
        out["cumulat"] = [[int(t), _f(a, 1), _f(u, 1)] for t, a, u in
                          zip(cb.index, cb["a"].cumsum(), cb["u"].fillna(0).cumsum())]
    else:
        out["cumulat"] = []

    # --- fiecare piață a biroului ---
    piete = []
    simboluri = set(Sd["symbol"]) | set(Od["symbol"])
    ult_idee = Od.sort_values("ts").groupby(["symbol"]).tail(2)
    for sym in simboluri:
        s = Sd[Sd["symbol"] == sym]
        a = g[g["symbol"] == sym] if len(g) else g
        ol = Od[Od["symbol"] == sym]
        ui = ult_idee[ult_idee["symbol"] == sym].sort_values(["ts", "mu_pb"]).tail(1)
        piete.append({
            "symbol": sym, "bare_eligibila": int(s["ts"].nunique()),
            "ales_long": int((ol["sens"] > 0).sum()), "ales_short": int((ol["sens"] < 0).sum()),
            "ales_cu_avantaj": int(((ol["experiment"] == 0)).sum()),
            "net_ales_pb": _f(a["realizat_pb"].mean()) if len(a) else None, "ales_evaluate": int(len(a)),
            "univ_long_pb": _f(s["net_long_pb"].mean()) if len(s) else None,
            "univ_short_pb": _f(s["net_short_pb"].mean()) if len(s) else None,
            "brut_mediu_pb": _f(s["brut_pb"].mean()) if len(s) else None,
            "spread_pb": _f(1e4 * s["sp0"].median(), 1) if len(s) else None,
            "ultima_idee": ({"ts": int(ui["ts"].iloc[0]), "sens": int(ui["sens"].iloc[0]), "mu_pb": _f(ui["mu_pb"].iloc[0]),
                             "p_net_pozitiv": _f(ui["p_net_pozitiv"].iloc[0], 3), "experiment": int(ui["experiment"].iloc[0] or 0)}
                            if len(ui) else None),
        })
    piete.sort(key=lambda p: (-(p["ales_long"] + p["ales_short"]), -p["bare_eligibila"], p["symbol"]))
    out["piete"] = piete[:MAX_PIETE]
    out["piete_total"] = len(piete)

    # --- pozițiile biroului în portofoliul companiei (CIO → CRO → realizat) ---
    Pd = P[P["desk"] == desk].sort_values(["ts", "w_cro"], ascending=[False, False]) if len(P) else P
    out["pozitii"] = [{"ts": int(p["ts"]), "symbol": p["symbol"], "sens": int(p["sens"]), "mu_pb": _f(p["mu_pb"]),
                       "w_cio": _f(p["w_cio"], 4), "w_cro": _f(p["w_cro"], 4), "realizat_pb": _f(p["realizat_pb"]),
                       "brut_pb": _f(p["brut_dir"]), "cost_pb": _f(p["cost"])}
                      for p in Pd.head(MAX_POZITII).to_dict("records")]
    e = Pd[(Pd["w_cro"] > 1e-9) & Pd["realizat_pb"].notna()] if len(Pd) else Pd
    out["pozitii_rezumat"] = {"n": int(len(Pd)), "aprobate": int((Pd["w_cro"] > 1e-9).sum()) if len(Pd) else 0,
                              "evaluate": int(len(e)),
                              "net": _stat(e["realizat_pb"].to_numpy(), e["ts"].to_numpy()) if len(e) else {"n": 0},
                              "contributie_pb": _f(float((e["w_cro"] * e["realizat_pb"]).sum()), 2) if len(e) else None}
    out["teze"] = None
    out["teze_stare"] = ("Tezele pozițiilor (ce credea biroul la intrare, ce crede acum, următoarea reevaluare, condițiile "
                         "de invalidare) vin din Position Manager (K6, `company/positions.py`), care nu există încă.")
    return out


def pagina(store, desk: str = None, now_ms: int = None) -> dict:
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    out = {"exista": False, "acum": now_ms, "orizont_h": ORIZONT,
           "surse": ["comp_oportunitati", "comp_portofoliu", "comp_puls", "lab_scenarii", "lab_scenarii_decizie", "candles (BTC)"]}
    if not _exista(store, "comp_oportunitati", "comp_portofoliu", "comp_puls"):
        out["stare"] = "Registrele companiei nu există încă: primul ciclu orar al companiei le creează."
        return out
    if not _exista(store, "lab_scenarii", "lab_scenarii_decizie"):
        out["stare"] = "Motorul de scenarii (M3) n-are încă rezultate: brutul, costul și universul se văd după primele 6 h."
        return out
    O, S, r24 = _date(store)
    if O.empty:
        out["stare"] = "Birourile n-au propus încă nicio idee."
        return out
    out["exista"] = True
    nume = _birouri()
    Pu = store.df("SELECT ts, desk, stare, n_instrumente, n_eligibile, evidenta FROM comp_puls "
                  "WHERE ts = (SELECT MAX(ts) FROM comp_puls)")
    stari = dict(zip(Pu["desk"], Pu["stare"])) if len(Pu) else {}
    puls = {r["desk"]: r for r in Pu.to_dict("records")} if len(Pu) else {}
    I = _idei(O, S, r24)
    out["de_la"], out["pana_la"] = int(O["ts"].min()), int(O["ts"].max())
    out["idei_evaluate"] = int(len(I))
    out["companie_idei"] = _rez(I) if len(I) else {"n": 0}
    P, out["companie_pozitii"] = _portofoliu(store, S)
    out["perechi_ls"] = int(_perechi(O).sum()) if len(O) else 0
    out["bare_birou"] = int(O.groupby(["ts", "desk"]).ngroups)
    out["birouri"] = _rezumat(O, S, I, nume, stari)
    if desk:
        desk = str(desk).strip().upper()[:4]
        out["birou"] = _pagina(desk, O, S, I, P, r24, nume, stari, puls) if desk in set(O["desk"]) else \
            {"desk": desk, "nume": nume.get(desk, desk), "stare": stari.get(desk, "—"), "gol": True,
             "motiv": "Biroul n-a propus nicio idee (doar cercetare sau fără instrumente eligibile)."}
    return out
