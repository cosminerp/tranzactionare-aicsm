"""Mandatul 20 §3 — cronologia fiecărei decizii a portofoliului și prețul predicției la momentul în care se putea acționa.

`m20_cronologie` (un rând pe ID de decizie = cheia intenției M15, UTC în ms; duratele de calcul din ceasul monoton):
bara de referință (deschiderea), închiderea ei, ultimul input (= închiderea), recepția știrii (dacă decizia vine din știri),
începutul și durata calculului, ora deciziei, originea (bară / știre / completare după ieșire / reluare), prima cotație bilaterală
folosită (ora, bid, ask), execuția (preț, trade_id) sau refuzul (motivul).

Raportul (`raport`): pentru aceeași predicție, randamentul în sensul ales
- de la închiderea barei (lumânarea orară), până la scadența originală (închidere + H);
- de la cotația deciziei (mijloc), până la scadența originală și până la un orizont întreg de la intrare (decizie + H);
- de la prețul execuției, până la aceleași două momente;
pe grupe de întârziere 0–1, 1–5, 5–15, 15–30, 30–60, > 60 min. Prețurile ulterioare: cotațiile înregistrate (exec_cotatii,
± 5 min), altfel lumânarea de 1 minut; fără ele, observația e marcată lipsă (nu se împrumută închiderea orei anterioare).
Diferența „închidere → cotație” e informația consumată înainte de intrare; „cotație → execuție” e costul execuției."""
from __future__ import annotations

import math
import time

import numpy as np
import pandas as pd

H = 3_600_000
SCHEMA = """
CREATE TABLE IF NOT EXISTS m20_cronologie (decizie_id TEXT PRIMARY KEY, simbol TEXT, sens INTEGER, bara_ts INTEGER, inchidere_ts INTEGER,
  ultim_input_ts INTEGER, stire_ts INTEGER, calcul_start_ts INTEGER, calcul_ms REAL, decizie_ts INTEGER, origine TEXT, cotatie_ts INTEGER,
  bid REAL, ask REAL, px_executie REAL, trade_id INTEGER, stare TEXT, motiv TEXT, orizont_h INTEGER);
CREATE INDEX IF NOT EXISTS ix_m20_cron ON m20_cronologie(decizie_ts);
"""
GRUPE = ((0, 1), (1, 5), (5, 15), (15, 30), (30, 60), (60, 10 ** 9))


def origine(motiv: str, bara_ts: int, acum_ms: int) -> str:
    m = str(motiv or "")
    if m == "stire":
        return "știre"
    if m == "iesire":
        return "completare după ieșire"
    if acum_ms - (int(bara_ts) + H) > 2 * H:
        return "reluare"
    return "bară"


def inregistreaza(con, **x):
    con.executescript(SCHEMA)
    cols = ["decizie_id", "simbol", "sens", "bara_ts", "inchidere_ts", "ultim_input_ts", "stire_ts", "calcul_start_ts", "calcul_ms",
            "decizie_ts", "origine", "cotatie_ts", "bid", "ask", "px_executie", "trade_id", "stare", "motiv", "orizont_h"]
    con.execute(f"INSERT OR REPLACE INTO m20_cronologie ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", [x.get(c) for c in cols])


def _grupa(min_):
    for a, b in GRUPE:
        if a <= min_ < b:
            return f"{a}–{b} min" if b < 10 ** 9 else "> 60 min"
    return "necunoscut"


def raport(con, de_la_ms: int = 0) -> dict:
    try:
        D = pd.read_sql("SELECT * FROM m20_cronologie WHERE decizie_ts >= ?", con, params=(int(de_la_ms),))
    except Exception:  # noqa: BLE001
        return {"stare": "încă nicio decizie înregistrată (cronologia pornește cu M20)"}
    if D.empty:
        return {"stare": "încă nicio decizie înregistrată (cronologia pornește cu M20)"}
    o = {"decizii": int(len(D)), "executate": int((D["stare"] == "executat").sum()), "refuzate": int((D["stare"] != "executat").sum()),
         "pe_origine": D["origine"].value_counts().to_dict()}
    D["intarziere_min"] = (D["decizie_ts"] - D["inchidere_ts"]) / 60_000
    o["intarziere_min"] = {"mediana": round(float(D["intarziere_min"].median()), 1), "p90": round(float(D["intarziere_min"].quantile(.9)), 1)}
    o["calcul_ms"] = {"mediana": round(float(D["calcul_ms"].median()), 0)} if D["calcul_ms"].notna().any() else None
    E = D[(D["stare"] == "executat")].copy()
    acum = int(time.time() * 1000)
    E = E[E["decizie_ts"] + E["orizont_h"].fillna(6) * H <= acum]
    if E.empty:
        o["randamente"] = {"stare": "nicio decizie maturizată încă"}
        return o
    syms = list(E["simbol"].unique())
    t_min = int(E["inchidere_ts"].min()) - H
    q = ",".join("?" * len(syms))
    try:
        Q = pd.read_sql(f"SELECT symbol, ts, (bid + ask) / 2 AS m FROM exec_cotatii WHERE symbol IN ({q}) AND ts >= ?", con, params=(*syms, t_min))
    except Exception:  # noqa: BLE001
        Q = pd.DataFrame(columns=["symbol", "ts", "m"])
    try:
        M1 = pd.read_sql(f"SELECT symbol, ts, c AS m FROM candles_1m WHERE symbol IN ({q}) AND ts >= ?", con, params=(*syms, t_min))
    except Exception:  # noqa: BLE001
        M1 = pd.DataFrame(columns=["symbol", "ts", "m"])
    C = pd.read_sql(f"SELECT symbol, ts, c FROM candles WHERE symbol IN ({q}) AND ts >= ?", con, params=(*syms, t_min - H))
    cq = {s: g.sort_values("ts") for s, g in Q.groupby("symbol")}
    c1 = {s: g.sort_values("ts") for s, g in M1.groupby("symbol")}
    ch = {s: dict(zip(g["ts"], g["c"])) for s, g in C.groupby("symbol")}

    def pret(sym, t):
        """[M21] PRIMA cotație la sau după momentul cerut, în toleranța fixată (nu cea mai apropiată în valoare absolută)."""
        for src, tol in ((cq, 300_000), (c1, 120_000)):
            g = src.get(sym)
            if g is None or g.empty:
                continue
            x = g[(g["ts"] >= t) & (g["ts"] <= t + tol) & (g["m"] > 0)]
            if len(x):
                return float(x["m"].iloc[0])
        return None
    try:
        Fd = pd.read_sql(f"SELECT symbol, ts, rate FROM funding WHERE symbol IN ({q}) AND ts >= ?", con, params=(*syms, t_min))
    except Exception:  # noqa: BLE001
        Fd = pd.DataFrame(columns=["symbol", "ts", "rate"])
    fd = {s_: g.sort_values("ts") for s_, g in Fd.groupby("symbol")}

    def finantare(sym, a, b):
        g = fd.get(sym)
        if g is None or g.empty or g["ts"].max() < b - H:
            return None                                                     # serie incompletă: lipsă, nu zero
        return float(g[(g["ts"] > a) & (g["ts"] <= b)]["rate"].sum()) * 1e4
    rows = []
    for r in E.itertuples(index=False):
        hh = int(r.orizont_h or 6)
        p_inch = ch.get(r.simbol, {}).get(int(r.bara_ts))              # închiderea barei de referință
        scad = int(r.inchidere_ts) + hh * H
        p_scad = ch.get(r.simbol, {}).get(scad - H) or pret(r.simbol, scad)
        p_cot = (float(r.bid) + float(r.ask)) / 2 if r.bid and r.ask else None
        p_tot = pret(r.simbol, int(r.decizie_ts) + hh * H)
        s = int(r.sens)
        f = lambda a, b: s * math.log(b / a) * 1e4 if a and b else None  # noqa: E731
        fin = finantare(r.simbol, int(r.decizie_ts), int(r.decizie_ts) + hh * H)
        c_in = (s * (float(r.px_executie) - p_cot) / p_cot * 1e4 + 5.0) if (p_cot and r.px_executie) else None   # spread/alunecare + comision
        rows.append({"decizie_ts": int(r.decizie_ts), "simbol": r.simbol, "sens": s, "intarziere_min": round(float(r.intarziere_min), 1),
                     "calcul_ms": float(r.calcul_ms) if r.calcul_ms is not None and np.isfinite(r.calcul_ms) else None,
                     "grupa": _grupa(float(r.intarziere_min)), "origine": r.origine,
                     "inchidere_la_scadenta": f(p_inch, p_scad), "cotatie_la_scadenta": f(p_cot, p_scad),
                     "executie_la_scadenta": f(r.px_executie, p_scad), "cotatie_orizont_intreg": f(p_cot, p_tot),
                     "executie_orizont_intreg": f(r.px_executie, p_tot), "miscare_pana_la_intrare_pb": f(p_inch, p_cot),
                     "cost_intrare_pb": c_in, "finantare_pb": (s * fin) if fin is not None else None,
                     "cost_episod_pb": (c_in + 5.0 + 3.0 + s * fin) if (c_in is not None and fin is not None) else None})
    X = pd.DataFrame(rows)
    o["_episoade"] = X
    cols = ["inchidere_la_scadenta", "cotatie_la_scadenta", "executie_la_scadenta", "cotatie_orizont_intreg", "executie_orizont_intreg"]
    o["randamente"] = {"n": int(len(X)), "lipsa": {c: int(X[c].isna().sum()) for c in cols},
                       "toate_pb": {c: round(float(X[c].mean()), 2) if X[c].notna().any() else None for c in cols},
                       "pe_intarziere": {g: {"n": int(len(G)), **{c: round(float(G[c].mean()), 2) if G[c].notna().any() else None for c in cols}}
                                         for g, G in X.groupby("grupa")}}

    def pereche(a, b):
        """Media diferențelor PERECHE pe aceeași populație (numai episoadele cu ambele valori), nu diferența mediilor."""
        d = (X[a] - X[b]).dropna()
        return {"medie_pb": round(float(d.mean()), 2), "n": int(len(d))} if len(d) else None
    o["consumat_inainte_de_intrare"] = pereche("inchidere_la_scadenta", "cotatie_la_scadenta")
    o["costul_executiei"] = pereche("cotatie_la_scadenta", "executie_la_scadenta")
    o["consumat_inainte_de_intrare_pb"] = (o["consumat_inainte_de_intrare"] or {}).get("medie_pb")
    o["costul_executiei_pb"] = (o["costul_executiei"] or {}).get("medie_pb")
    m = X["miscare_pana_la_intrare_pb"].dropna()
    o["miscarea_pietei_pana_la_intrare_pb"] = {"medie": round(float(m.mean()), 2), "n": int(len(m))} if len(m) else None
    o["latenta"] = {"intarziere_decizie_min_mediana": round(float(X["intarziere_min"].median()), 1),
                    "din_care_calcul_ms_mediana": round(float(X["calcul_ms"].dropna().median()), 0) if X["calcul_ms"].notna().any() else None}
    ci, ce = X["cost_intrare_pb"].dropna(), X["cost_episod_pb"].dropna()
    o["cost_intrare_pb"] = {"medie": round(float(ci.mean()), 2), "n": int(len(ci))} if len(ci) else None
    o["cost_episod_intreg_pb"] = ({"medie": round(float(ce.mean()), 2), "n": int(len(ce)), "lipsa_finantare": int(X["finantare_pb"].isna().sum()),
                                   "nota": "intrare (spread+alunecare față de mijloc, comision) + ieșire estimată (comision 5 + alunecare 3 pb) + finanțarea înregistrată"}
                                  if len(ce) else {"lipsa_finantare": int(X["finantare_pb"].isna().sum())})
    return o


def episoade(con, n: int = 200) -> list:
    """Ultimele decizii executate și maturizate, cu întârzierea și randamentele pe fiecare moment (pentru panou)."""
    r = raport(con)
    X = r.get("_episoade")
    if X is None or X.empty:
        return []
    X = X.sort_values("decizie_ts", ascending=False).head(n).copy()
    X["consumat_pb"] = X["inchidere_la_scadenta"] - X["cotatie_la_scadenta"]
    X["cost_executie_pb"] = X["cotatie_la_scadenta"] - X["executie_la_scadenta"]
    X = X.round(2).astype(object).where(X.notna(), None)
    return X.to_dict("records")
