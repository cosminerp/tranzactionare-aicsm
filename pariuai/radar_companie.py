"""[RADAR] K5: panoul companiei (MANDAT_COMPANIE §11, PLAN K5), numai din registrele companiei, numai citite.

Sursele (append-only, scrise de `company.orchestration`, o dată pe oră din `engine._companie`):
    comp_cicluri      — o bară = un ciclu: CIO (brut, motiv, conflicte), CRO (verdict, motive, versiunea limitelor) și,
                        după maturizare, CFO/Audit: netul companiei, al generației existente și al aleatorului (pb din capital);
    comp_oportunitati — ideile birourilor: sens, câștigul net estimat (pb, q05…q95, P(net > 0)), dovezi, model, experiment;
    comp_portofoliu   — ponderea dată de CIO și cea aprobată de CRO, apoi rezultatul realizat;
    comp_puls         — bătaia inimii pe birou: starea (shadow / research_only), instrumente, eligibile, dovezi.
Nicio valoare nu e inventată: ce lipsește din registre apare „—”. Totalurile sunt exact cele din
`company.orchestration.raport` (testul o verifică); în plus:
    față de generația existentă și față de aleator, bară cu bară, cu interval 95% grupat pe blocuri de 6 h (portofoliile
    sunt ținute 6 h, deci barele vecine nu sunt independente); verde / roșu numai când intervalul nu atinge 0;
    contribuția fiecărui birou la netul companiei (Σ pondere CRO × rezultat; suma pe birouri = totalul companiei);
    ideile ultimei bare, fiecare cu ce a făcut CIO (ales / neales / conflict) și CRO (aprobat / redus / blocat) și de ce;
    statutul pe trepte (mandatul): verificat pe stație = un ciclu scris în ultimele 2 h.
Nu creează tabele și nu scrie nimic: un panou deschis înainte de primul ciclu arată doar că registrele lipsesc."""
import json
import math
import time

import numpy as np
import pandas as pd

from .radar_laborator import _semn, statistica

H = 3_600_000
ORIZONT = 6
TABELE = ("comp_cicluri", "comp_oportunitati", "comp_portofoliu", "comp_puls")
STATIE_H = 2          # un ciclu scris mai recent de atât = compania rulează pe stație


def _r(x, n=1):
    try:
        x = float(x)
        return round(x, n) if math.isfinite(x) else None
    except Exception:
        return None


def _num(s) -> pd.Series:
    return pd.to_numeric(s, errors="coerce").astype(float)


def _birouri() -> dict:
    try:
        from .company.registry import BIROURI
        return dict(BIROURI)
    except Exception:
        return {}


def _tabele(store) -> set:
    try:
        d = store.df("SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'comp_%'")
        return set(d["name"])
    except Exception:
        return set()


def _stat(pb, ts) -> dict:
    st = statistica(_num(pd.Series(pb)).to_numpy(), np.asarray(ts, dtype="int64"))
    st.pop("_se", None)
    st["semn"] = _semn(st)
    return st


def _json(s) -> list:
    try:
        v = json.loads(s) if isinstance(s, str) else (s or [])
        return list(v) if isinstance(v, (list, tuple)) else [str(v)]
    except Exception:
        return [str(s)] if s else []


def _total(c: pd.DataFrame) -> dict:
    """Aceleași formule ca `company.orchestration.raport()["total"]`."""
    tot = {"bare_evaluate": int(len(c))}
    if len(c):
        activ = c[c["brut_cro"] > 0]
        nc = c["net_companie_pb"]
        tot.update({
            "bare_cu_pozitii": int(len(activ)), "expunere_medie": float(c["brut_cro"].mean()),
            "net_companie_pb_pe_bara": float(nc.mean()),
            "net_generatie_pb_pe_bara": float(c["net_generatie_pb"].mean()),
            "net_aleator_pb_pe_bara": float(c["net_aleator_pb"].mean()),
            "net_companie_total_pb": float(nc.sum()),
            "t_companie": float(nc.mean() / (nc.std() / np.sqrt(len(c)) + 1e-12)) if len(c) > 5 else None,
            "percentila_vs_aleator": float(activ["aleator_p"].mean()) if len(activ) else None,
            "veto": int((c["verdict"] == "veto").sum()), "reduse": int((c["verdict"] == "reduced").sum()),
        })
    return tot


def _motiv_tip(m: str) -> str:
    m = str(m)
    if "fără cotație" in m:
        return "blocat: fără cotație"
    if "spread" in m:
        return "blocat: spread peste limită"
    if "plafon" in m:
        return "blocat: plafon (brut / birou / clasă)"
    if "redus" in m:
        return "redus la plafon"
    if "mai veche" in m:
        return "veto: date vechi"
    if "stop" in m:
        return "veto: stopul companiei"
    return "altul"


def _i(x, implicit=0) -> int:
    try:
        x = float(x)
        return int(x) if math.isfinite(x) else implicit
    except Exception:
        return implicit


def _stare_idee(o, conflicte: str) -> tuple:
    """(cheie, text): ce s-a întâmplat cu ideea la CIO și la CRO, numai din registre."""
    if _i(o.get("experiment")):
        return "exp", "experiment: fără avantaj estimat, rămâne pe margine (doar învățare)"
    wc, wr = o.get("w_cio"), o.get("w_cro")
    if wc is None or not (wc == wc):
        sym = str(o.get("symbol") or "")
        if sym and sym in conflicte:
            return "conf", "neales de CIO: conflict pe același simbol (a rămas ideea mai bună)"
        return "neales", "neales de CIO: plafon sau idei mai bune înainte"
    if wr is None or not (wr == wr) or wr <= 1e-9:
        return "blocat", "blocat de CRO"
    if wr < wc - 1e-9:
        return "redus", f"redus de CRO de la {100 * wc:.1f}% la {100 * wr:.1f}% din capital"
    return "aprobat", f"aprobat de CRO: {100 * wr:.1f}% din capital"


def _calibrare(rea: pd.DataFrame) -> dict:
    """Estimatul birourilor (mu_pb) față de realizat: IC de rang pe bară (≥ 8 idei maturizate), ideile cu avantaj estimat
    față de cele fără, și chintilele estimatului. Arată dacă ordinea specialiștilor e bună, inversată sau zgomot."""
    out = {"n": int(len(rea))}
    if rea.empty:
        return out
    ics, t_ic = [], []
    for t, g in rea.groupby("ts"):
        if len(g) >= 8 and g["mu_pb"].nunique() > 1 and g["realizat_pb"].nunique() > 1:
            v = g["mu_pb"].rank().corr(g["realizat_pb"].rank())
            if v == v:
                ics.append(float(v)); t_ic.append(int(t))
    st = _stat(np.array(ics) * 1000.0, t_ic)
    for k in ("pb", "mediana", "ic95"):
        st[k] = round(st[k] / 1000.0, 4) if st.get(k) is not None else None
    st["plus_pct"] = _r(100.0 * float(np.mean(np.array(ics) > 0)), 0) if ics else None
    out["ic"] = st
    out["cu_avantaj"] = _stat(rea[rea["experiment"] == 0]["realizat_pb"].to_numpy(), rea[rea["experiment"] == 0]["ts"].to_numpy())
    out["fara_avantaj"] = _stat(rea[rea["experiment"] != 0]["realizat_pb"].to_numpy(), rea[rea["experiment"] != 0]["ts"].to_numpy())
    try:
        q = pd.qcut(rea["mu_pb"], 5, labels=False, duplicates="drop")
        out["chintile"] = [{"mu_pb": _r(g["mu_pb"].mean()), "realizat_pb": _r(g["realizat_pb"].mean()), "n": int(len(g)),
                            **{k: v for k, v in _stat(g["realizat_pb"].to_numpy(), g["ts"].to_numpy()).items()
                               if k in ("ic95", "semn")}}
                           for _, g in rea.groupby(q)]
    except Exception:
        out["chintile"] = []
    return out


def raport(store, now_ms: int = None) -> dict:
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    out = {"exista": False, "acum": now_ms, "orizont_h": ORIZONT, "surse": list(TABELE)}
    lipsa = [t for t in TABELE if t not in _tabele(store)]
    if lipsa:
        out["stare"] = ("Registrele companiei nu există încă (" + ", ".join(lipsa) + "): primul ciclu orar al companiei le "
                        "creează și reia singur istoricul.")
        return out
    C = store.df("SELECT ts, brut_cio, brut_cro, verdict, motive, conflicte, motiv_cio, limite, n_eligibile, scris_la, "
                 "net_companie_pb, net_generatie_pb, net_aleator_pb, aleator_p, evaluat_la FROM comp_cicluri ORDER BY ts")
    if C.empty:
        out["stare"] = "Registrele există, dar compania n-a procesat încă nicio bară."
        return out
    for k in ("brut_cio", "brut_cro", "net_companie_pb", "net_generatie_pb", "net_aleator_pb", "aleator_p", "evaluat_la",
              "scris_la", "n_eligibile"):
        C[k] = _num(C[k])
    C["ts"] = C["ts"].astype("int64")
    out["exista"] = True
    ev = C[C["evaluat_la"].notna() & C["net_generatie_pb"].notna()].copy()
    tot = _total(ev)
    out["total"] = tot
    out["bare"] = int(len(C))
    out["de_la"], out["pana_la"] = int(C["ts"].min()), int(C["ts"].max())
    out["intarziere_h"] = _r((now_ms - out["pana_la"]) / H, 1)   # bara cea mai nouă a companiei față de ceas
    out["ultimul_ciclu"] = _r(C["scris_la"].max(), 0)
    out["ultima_evaluare"] = _r(C["evaluat_la"].max(), 0)

    # --- compania față de generația existentă și față de aleator, bară cu bară (pb din capital pe bară) ---
    ts = ev["ts"].to_numpy()
    nc, ng, na = (_num(ev[k]).to_numpy() for k in ("net_companie_pb", "net_generatie_pb", "net_aleator_pb"))
    out["companie"] = _stat(nc, ts)
    out["generatie"] = _stat(ng, ts)
    out["aleator"] = _stat(na, ts)
    out["fata_de_generatie"] = _stat(nc - ng, ts)
    out["fata_de_aleator"] = _stat(nc - na, ts)
    p = tot.get("percentila_vs_aleator")
    out["percentila_pct"] = _r(100.0 * p, 0) if p is not None else None
    out["cumulat"] = [[int(t), _r(a, 1), _r(b, 1), _r(c, 1)]
                      for t, a, b, c in zip(ts, np.cumsum(nc), np.cumsum(ng), np.cumsum(na))]

    # --- CRO și CIO pe toate ciclurile ---
    verd = C["verdict"].fillna("?").value_counts()
    motive = {}
    n_conf = 0
    for m, cf in zip(C["motive"], C["conflicte"]):
        for x in _json(m):
            k = _motiv_tip(x)
            motive[k] = motive.get(k, 0) + 1
        n_conf += len(_json(cf))
    Pf = store.df("SELECT ts, symbol, sens, desk, mu_pb, w_cio, w_cro, realizat_pb FROM comp_portofoliu")
    for k in ("mu_pb", "w_cio", "w_cro", "realizat_pb"):
        Pf[k] = _num(Pf[k])
    out["cro"] = {
        "aprobate": int(verd.get("approved", 0)), "reduse": int(verd.get("reduced", 0)), "veto": int(verd.get("veto", 0)),
        "motive": sorted(([k, v] for k, v in motive.items()), key=lambda kv: -kv[1]),
        "pozitii_propuse": int(len(Pf)), "pozitii_aprobate": int((Pf["w_cro"] > 1e-9).sum()),
        "pozitii_reduse": int(((Pf["w_cro"] > 1e-9) & (Pf["w_cro"] < Pf["w_cio"] - 1e-9)).sum()),
        "pozitii_blocate": int((~(Pf["w_cro"] > 1e-9)).sum()),
        "conflicte_cio": int(n_conf), "cash_cio": int((C["brut_cio"].fillna(0) <= 0).sum()),
        "limite": str(C["limite"].iloc[-1] or ""),
    }

    # --- birourile: organigrama + rezultatul pe birou ---
    O = store.df("SELECT ts, desk, symbol, sens, mu_pb, q05_pb, q95_pb, p_net_pozitiv, incertitudine_pb, evidenta, model, "
                 "experiment, spread, realizat_pb FROM comp_oportunitati")
    for k in ("mu_pb", "q05_pb", "q95_pb", "p_net_pozitiv", "incertitudine_pb", "evidenta", "experiment", "spread", "realizat_pb"):
        O[k] = _num(O[k])
    Pu = store.df("SELECT ts, desk, stare, n_instrumente, n_eligibile, n_idei, n_experiment, evidenta, scris_la FROM comp_puls")
    ult_puls = Pu[Pu["ts"] == Pu["ts"].max()] if len(Pu) else Pu
    ultima_desk = Pu.groupby("desk")["ts"].max().to_dict() if len(Pu) else {}
    ev_ts = set(int(t) for t in ev["ts"])
    Pe = Pf[Pf["ts"].isin(ev_ts) & Pf["realizat_pb"].notna()]
    contrib = (Pe["w_cro"].fillna(0) * Pe["realizat_pb"]).groupby(Pe["desk"]).sum().to_dict() if len(Pe) else {}
    pe_poz = Pe[Pe["w_cro"] > 1e-9].groupby("desk").size().to_dict() if len(Pe) else {}
    t_ult = int(C["ts"].max())
    P_ult = Pf[Pf["ts"] == t_ult]
    nume = _birouri()
    for d in list(Pu["desk"].unique()) + list(O["desk"].unique()):
        nume.setdefault(str(d), str(d))
    rea = O[O["realizat_pb"].notna()]
    birouri = []
    for desk, nm in nume.items():
        pr = ult_puls[ult_puls["desk"] == desk]
        g = rea[rea["desk"] == desk]
        b = g[g["experiment"] == 0]
        gl, gs = g[g["sens"] > 0], g[g["sens"] < 0]
        su = _stat(b["realizat_pb"].to_numpy(), b["ts"].to_numpy())
        sa = _stat(g["realizat_pb"].to_numpy(), g["ts"].to_numpy())
        mod = O[O["desk"] == desk]["model"].dropna()
        pu = P_ult[(P_ult["desk"] == desk) & (P_ult["w_cro"] > 1e-9)]
        birouri.append({
            "desk": desk, "nume": nm,
            "stare": str(pr["stare"].iloc[0]) if len(pr) else "fără date",
            "instrumente": int(pr["n_instrumente"].iloc[0]) if len(pr) else 0,
            "eligibile": int(pr["n_eligibile"].iloc[0]) if len(pr) else 0,
            "evidenta": int(pr["evidenta"].iloc[0]) if len(pr) else 0,
            "idei_ultima": int(pr["n_idei"].iloc[0]) if len(pr) else 0,
            "experimente_ultima": int(pr["n_experiment"].iloc[0]) if len(pr) else 0,
            "ultima_decizie": int(ultima_desk[desk]) if desk in ultima_desk else None,
            "model": str(mod.iloc[-1]) if len(mod) else None,
            "idei_evaluate": int(len(g)), "net_idei_pb": float(g["realizat_pb"].mean()) if len(g) else None,
            "idei_cu_avantaj": int(len(b)), "net_cu_avantaj_pb": float(b["realizat_pb"].mean()) if len(b) else None,
            "net_long_pb": float(gl["realizat_pb"].mean()) if len(gl) else None,
            "net_short_pb": float(gs["realizat_pb"].mean()) if len(gs) else None,
            "cu_avantaj": su, "toate": sa,
            "contributie_pb": _r(contrib.get(desk), 2) if desk in contrib else None,
            "pozitii_evaluate": int(pe_poz.get(desk, 0)),
            "pozitii_ultima": int(len(pu)), "pondere_ultima": _r(float(pu["w_cro"].sum()), 4) if len(pu) else 0.0,
        })
    birouri.sort(key=lambda b: (b["stare"] != "shadow", b["desk"]))
    out["birouri"] = birouri
    out["contributii_suma_pb"] = _r(sum(contrib.values()), 2) if contrib else 0.0

    # --- calibrarea birourilor: câștigul net estimat față de cel realizat, pe toate ideile maturizate ---
    out["calibrare"] = _calibrare(rea)

    # --- ultima bară: ideile, ce a făcut CIO și ce a făcut CRO ---
    cu = C[C["ts"] == t_ult].iloc[-1]
    conf = _json(cu["conflicte"])
    conf_txt = " ".join(conf)
    I = O[O["ts"] == t_ult].merge(P_ult[["symbol", "sens", "w_cio", "w_cro"]], on=["symbol", "sens"], how="left")
    idei = []
    for o in I.to_dict("records"):
        k, txt = _stare_idee(o, conf_txt)
        idei.append({
            "desk": o["desk"], "symbol": o["symbol"], "sens": int(o["sens"]), "mu_pb": _r(o["mu_pb"]),
            "q05_pb": _r(o["q05_pb"], 0), "q95_pb": _r(o["q95_pb"], 0), "p_net_pozitiv": _r(o["p_net_pozitiv"], 3),
            "incertitudine_pb": _r(o["incertitudine_pb"], 0), "evidenta": _i(o["evidenta"], None),
            "model": o.get("model"), "experiment": _i(o["experiment"]), "spread_pb": _r(o["spread"] * 1e4, 1) if o["spread"] == o["spread"] else None,
            "w_cio": _r(o.get("w_cio"), 4), "w_cro": _r(o.get("w_cro"), 4), "realizat_pb": _r(o["realizat_pb"]),
            "stare": k, "motiv": txt,
        })
    rang = {"aprobat": 0, "redus": 1, "blocat": 2, "conf": 3, "neales": 4, "exp": 5}
    idei.sort(key=lambda r: (rang.get(r["stare"], 9), -(r["w_cro"] or 0), -(r["mu_pb"] if r["mu_pb"] is not None else -1e9)))
    out["ultima"] = {
        "ts": t_ult, "scris_la": _r(cu["scris_la"], 0), "verdict": str(cu["verdict"] or ""),
        "brut_cio": _r(cu["brut_cio"], 4), "brut_cro": _r(cu["brut_cro"], 4), "motiv_cio": str(cu["motiv_cio"] or ""),
        "motive_cro": _json(cu["motive"]), "conflicte": conf, "limite": str(cu["limite"] or ""),
        "n_eligibile": _r(cu["n_eligibile"], 0), "evaluata": bool(cu["evaluat_la"] == cu["evaluat_la"]),
        "se_evalueaza_dupa": t_ult + (ORIZONT + 1) * H,
        "net_companie_pb": _r(cu["net_companie_pb"]), "net_generatie_pb": _r(cu["net_generatie_pb"]),
        "net_aleator_pb": _r(cu["net_aleator_pb"]),
        "idei": idei, "n_idei": len(idei), "n_cu_avantaj": int(sum(1 for r in idei if not r["experiment"])),
        "n_pozitii": int(sum(1 for r in idei if r["stare"] in ("aprobat", "redus"))),
    }

    # --- statutul pe trepte (mandatul): fiecare treaptă din registre, nu din declarații ---
    fg, fa = out["fata_de_generatie"], out["fata_de_aleator"]
    pe_statie = out["ultimul_ciclu"] is not None and now_ms - out["ultimul_ciclu"] <= STATIE_H * H
    validat = fg.get("semn", 0) > 0 and fa.get("semn", 0) > 0
    out["statut"] = [
        {"treapta": "IMPLEMENTAT ÎN COD", "ok": True, "de_ce": "company/ (registru, birouri, CIO, CRO, COO, CFO/Audit)"},
        {"treapta": "TESTAT SINTETIC", "ok": True, "de_ce": "tests/test_comp_01.py"},
        {"treapta": "TESTAT PE REPLAY REAL", "ok": tot["bare_evaluate"] > 0,
         "de_ce": f"{tot['bare_evaluate']} bare evaluate după maturizare"},
        {"treapta": "VERIFICAT PE STAȚIE", "ok": bool(pe_statie),
         "de_ce": "ultimul ciclu scris acum " + (f"{(now_ms - out['ultimul_ciclu']) / 60000:.0f} min" if out["ultimul_ciclu"] else "—")},
        {"treapta": "VALIDAT STATISTIC", "ok": bool(validat),
         "de_ce": "peste generația existentă și peste aleator, cu interval" if validat else
         "nu: " + ("sub" if fg.get("semn", 0) < 0 else "nedovedit față de") + " generația existentă"},
    ]
    return out
