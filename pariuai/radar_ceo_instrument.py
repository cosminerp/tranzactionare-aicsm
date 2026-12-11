"""[RADAR] Pagina CEO, partea a doua (MANDAT_04 §6, PLAN P5): clic pe un instrument.

„La clic pe un instrument arată cine a propus, de ce au fost reduse sau compensate ideile, poziția înainte și după,
costul așteptat, costul obținut și explicația diferenței.” Trei blocuri, separate ca în prima vedere:
  - contul virtual al firmei (`companie-v1`): propunerile birourilor la bara aleasă (`comp_oportunitati`) cu soarta
    fiecăreia (pe margine / compensată / dublură / aleasă / redusă de CIO și plafonul care a legat / aprobată, redusă sau
    blocată de CRO), refăcute cu regula CIO (`portfolio.aloca`) pe TOATE ideile barei; poziția agregată a firmei înainte
    și după decizie (cele 6 tranșe vii, semnat, USD), rotația v1 (fiecare tranșă intră și iese separat) față de
    diferența netă; costul așteptat la decizie (`desks.cost_estimat_pb`: comision + alunecare + spreadul cotat, ieșirea
    presupusă la spreadul de acum) față de cel obținut (`comp_registru`: comision + spread) și diferența desfăcută pe
    cauze: spreadul la ieșire, spreadul la intrare, comisionul pe valoarea ieșirii, restul (termenii încrucișați);
  - contul primar (motorul): poziția de acum, tranzacțiile pe instrument cu motivul, execuțiile (`executii`,
    `jurnal_contabil`): costul așteptat la intrare față de cel obținut, aceeași desfacere;
  - experimentele pe cohorte: ultima decizie `coord-g1` / `coord-ctl-1` care a cuprins instrumentul (ales sau refuzat).
Controlul DB = API: ponderile CIO refăcute = registrul; Σ cauze = obținut − așteptat; după − înainte = tranșa nouă −
tranșa ieșită; costul obținut renumărat direct în SQL. Conexiune read-only: nu scrie, nu creează tabele, nu schimbă
decizii, mărimi, limite sau setări; nu citește chei."""
from __future__ import annotations

import json
import math
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd

ORA = 3_600_000
ZI = 24 * ORA
ORIZONT = 6
TOL_USD = 0.01
MAX_LISTA = 30
MAX_BARE = 24


def _con(db):
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=10)
    con.isolation_level = None
    return con


def _tabele(con) -> set:
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _f(x, implicit=None):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return implicit
    return v if math.isfinite(v) else implicit


def _r(x, n=2):
    v = _f(x)
    return None if v is None else round(v, n)


def _j(s, implicit=None):
    try:
        v = json.loads(s) if isinstance(s, str) else s
    except Exception:                                    # noqa: BLE001
        return implicit
    return implicit if v is None else v


def _scurt(sym: str) -> str:
    return str(sym).split("/")[0]


def _sens(s) -> str:
    return "LONG" if int(s) > 0 else "SHORT"


def _ms(v):
    v = _f(v)
    if v is None or v <= 0:
        return None
    return int(v if v > 1e11 else v * 1000)


# ------------------------------------------------------------------------------------------------ CIO, explicat
def aloca_explicat(ops: list) -> dict:
    """Aceeași regulă ca `company.portfolio.aloca`, pas cu pas, cu motivul fiecărei idei. Întoarce pe
    (birou, instrument, sens): soarta, motivul, Kelly, ponderea CIO și plafonul care a legat."""
    from .company import portfolio as P
    from .company import registry
    out = {}
    bune = [o for o in ops if not o.experiment and o.expected_net_bps > 0]
    for o in ops:
        if o.experiment or o.expected_net_bps <= 0:
            out[(o.desk_id, o.instrument_id, o.direction)] = {
                "soarta": "pe margine", "motiv": f"avantaj net estimat {o.expected_net_bps:+.1f} pb ≤ 0: idee de învățare, cash",
                "kelly": None, "w_cio": 0.0, "plafon": None}
    pe_simbol = {}
    for o in sorted(bune, key=lambda o: -o.expected_net_bps):
        k = (o.desk_id, o.instrument_id, o.direction)
        if o.instrument_id in pe_simbol:
            p = pe_simbol[o.instrument_id]
            if p.direction != o.direction:
                out[k] = {"soarta": "compensată", "motiv": f"{p.desk_id} {_sens(p.direction)} {p.expected_net_bps:+.1f} pb păstrat; "
                          f"ideea opusă ({o.expected_net_bps:+.1f} pb) respinsă — un instrument, o singură poziție",
                          "kelly": None, "w_cio": 0.0, "plafon": None}
            else:
                out[k] = {"soarta": "dublură", "motiv": f"{p.desk_id} același sens {p.expected_net_bps:+.1f} pb păstrat; ideile "
                          "identice nu se adună (v1)", "kelly": None, "w_cio": 0.0, "plafon": None}
            continue
        pe_simbol[o.instrument_id] = o
    brut, pe_birou, pe_clasa = 0.0, {}, {}
    for o in sorted(pe_simbol.values(), key=lambda o: -o.expected_net_bps / o.uncertainty_bps):
        k = (o.desk_id, o.instrument_id, o.direction)
        f = P.KELLY * (o.expected_net_bps / 1e4) / max((o.uncertainty_bps / 1e4) ** 2, 1e-12)
        cl = (registry.clasa(o.desk_id), o.direction)
        cand = {"Kelly fracționat (0,10 × avantaj / incertitudine²)": f, "plafonul pe poziție (10%)": P.PLAFON_POZITIE,
                "plafonul brut (capitalul o dată)": P.PLAFON_BRUT - brut,
                "plafonul pe birou (35%)": P.PLAFON_BIROU - pe_birou.get(o.desk_id, 0.0),
                "plafonul clasă × sens (60%)": P.PLAFON_CLASA_SENS - pe_clasa.get(cl, 0.0)}
        x = min(cand.values())
        leaga = min(cand, key=lambda n: cand[n])
        if x <= 1e-4:
            eg = [p.instrument_id for p in pe_simbol.values() if p is not o and abs(p.expected_net_bps / p.uncertainty_bps
                  - o.expected_net_bps / o.uncertainty_bps) <= 1e-12]
            out[k] = {"soarta": "neales", "motiv": f"{leaga} epuizat de idei cu raport avantaj / risc mai bun"
                      + (f" (egal cu {_scurt(eg[0])}: a decis ordinea în care au fost scrise ideile)" if eg else ""), "kelly": f,
                      "w_cio": 0.0, "plafon": leaga}
            continue
        red = x < f - 1e-12
        out[k] = {"soarta": "redusă de CIO" if red else "aleasă", "kelly": f, "w_cio": x, "plafon": leaga,
                  "motiv": (f"Kelly {f:.3f} → {x:.3f}: {leaga}" if red else f"Kelly {f:.3f}, sub toate plafoanele")}
        brut += x
        pe_birou[o.desk_id] = pe_birou.get(o.desk_id, 0.0) + x
        pe_clasa[cl] = pe_clasa.get(cl, 0.0) + x
    return out


def _ops(O: pd.DataFrame) -> list:
    from .company.contracts import Opportunity
    ops = []
    for r in O.itertuples(index=False):
        ops.append(Opportunity(desk_id=r.desk, instrument_id=r.symbol, decision_ts=int(r.ts), direction=int(r.sens),
                               horizon_h=int(r.h or ORIZONT), expected_net_bps=float(r.mu_pb), q05_bps=_f(r.q05_pb, 0.0),
                               q95_bps=_f(r.q95_pb, 0.0), probability_net_positive=_f(r.p_net_pozitiv, 0.0),
                               uncertainty_bps=max(_f(r.incertitudine_pb, 1.0), 1e-9), evidence_n=int(r.evidenta or 0),
                               model_id=str(r.model), experiment=bool(int(r.experiment or 0)), spread=_f(r.spread)))
    return ops


# ------------------------------------------------------------------------------------------------ costul: așteptat / obținut
def desfa_cost(notional: float, sp_dec, sp0, sp1, comision_pb, spread_pb) -> dict:
    """Costul așteptat la decizie (comision + alunecare + spreadul cotat, ieșirea presupusă la spreadul de acum) față de
    cel obținut (comision + spread din registru, pb negativi = cost), desfăcut pe cauze. Σ cauze = obținut − așteptat."""
    from .company.desks import cost_estimat_pb
    sd = _f(sp_dec, _f(sp0, 0.0))
    asteptat_pb = float(cost_estimat_pb([sd])[0])
    out = {"notional_usd": _r(notional, 2), "asteptat_pb": _r(asteptat_pb, 2), "asteptat_usd": _r(notional * asteptat_pb / 1e4, 4),
           "spread_decizie_pb": _r(sd * 1e4, 2)}
    if comision_pb is None or spread_pb is None:
        out.update({"obtinut_pb": None, "obtinut_usd": None, "cauze": [], "matur": False})
        return out
    obt = -(float(comision_pb) + float(spread_pb))
    s0, s1 = _f(sp0, sd), _f(sp1)
    c = []
    if s1 is not None:
        c.append(("spreadul la ieșire", (s1 - s0) / 2 * 1e4,
                  f"{s1 * 1e4:.1f} pb la ieșire față de {s0 * 1e4:.1f} pb presupus (jumătate se plătește la ieșire)"))
    if abs(s0 - sd) > 1e-12:
        c.append(("spreadul la intrare", (s0 - sd) / 2 * 1e4, f"cotația barei {s0 * 1e4:.1f} pb față de {sd * 1e4:.1f} pb la decizie"))
    c.append(("comisionul pe valoarea ieșirii", -float(comision_pb) - 10.0,
              "comisionul de ieșire se plătește pe valoarea de la ieșire, nu pe cea de la intrare"))
    rest = (obt - asteptat_pb) - sum(x[1] for x in c)
    c.append(("termenii încrucișați", rest, "alunecarea și jumătatea de spread se aplică pe valoarea mișcată a ieșirii"))
    out.update({"obtinut_pb": _r(obt, 2), "obtinut_usd": _r(notional * obt / 1e4, 4), "matur": True,
                "dif_pb": _r(obt - asteptat_pb, 2), "dif_usd": _r(notional * (obt - asteptat_pb) / 1e4, 4),
                "cauze": [{"cauza": n, "pb": _r(v, 2), "usd": _r(notional * v / 1e4, 4), "nota": t} for n, v, t in c]})
    return out


def _registru_cost(con, ts: int, sym: str, sens: int):
    r = dict(con.execute("SELECT tip, pb FROM comp_registru WHERE ts=? AND symbol=? AND sens=? AND tip IN ('comision','spread')",
                         (int(ts), sym, int(sens))).fetchall())
    return (r.get("comision"), r.get("spread")) if len(r) == 2 else (None, None)


def costuri_firma(con) -> dict:
    """Toate pozițiile maturizate ale firmei: costul așteptat la decizie față de cel obținut, Σ pe cauze (USD)."""
    T = _tabele(con)
    if not {"comp_registru", "comp_portofoliu"} <= T:
        return {"exista": False, "motiv": "registrul CFO `comp_registru` nu există încă"}
    from .company import finance
    R = pd.read_sql_query(
        "SELECT r.ts, r.symbol, r.sens, r.w, r.notional_usd, MAX(CASE WHEN r.tip='comision' THEN r.pb END) AS com, "
        "MAX(CASE WHEN r.tip='spread' THEN r.pb END) AS spr FROM comp_registru r WHERE r.model=? "
        "GROUP BY r.ts, r.symbol, r.sens", con, params=(finance.MODEL,))
    if R.empty:
        return {"exista": False, "motiv": "nicio poziție maturizată în registru"}
    S = pd.read_sql_query("SELECT ts, symbol, sp0, sp1 FROM lab_scenarii WHERE h=? AND ts>=?", con,
                          params=(ORIZONT, int(R["ts"].min()))) if "lab_scenarii" in T else pd.DataFrame(columns=["ts", "symbol", "sp0", "sp1"])
    O = pd.read_sql_query("SELECT ts, symbol, sens, spread FROM comp_oportunitati WHERE ts>=?", con, params=(int(R["ts"].min()),))
    O = O.drop_duplicates(["ts", "symbol", "sens"])
    R = R.merge(S, on=["ts", "symbol"], how="left").merge(O, on=["ts", "symbol", "sens"], how="left")
    tot = {"asteptat_usd": 0.0, "obtinut_usd": 0.0}
    cauze = {}
    for r in R.itertuples(index=False):
        d = desfa_cost(float(r.notional_usd), r.spread, r.sp0, r.sp1, r.com, r.spr)
        tot["asteptat_usd"] += d["asteptat_usd"] or 0.0
        tot["obtinut_usd"] += d["obtinut_usd"] or 0.0
        for c in d["cauze"]:
            cauze[c["cauza"]] = cauze.get(c["cauza"], 0.0) + (c["usd"] or 0.0)
    return {"exista": True, "pozitii": int(len(R)), "asteptat_usd": _r(tot["asteptat_usd"], 2), "obtinut_usd": _r(tot["obtinut_usd"], 2),
            "dif_usd": _r(tot["obtinut_usd"] - tot["asteptat_usd"], 2),
            "cauze": [{"cauza": k, "usd": _r(v, 2)} for k, v in sorted(cauze.items(), key=lambda kv: -abs(kv[1]))],
            "de_la": int(R["ts"].min()), "pana_la": int(R["ts"].max()), "sursa": "comp_registru + lab_scenarii + comp_oportunitati"}


def costuri_primar(con, mod: str) -> dict:
    """Tranzacțiile primare închise cu intrarea și ieșirea în `executii`: costul așteptat la intrare față de cel obținut."""
    T = _tabele(con)
    if not {"trades", "executii"} <= T:
        return {"exista": False, "motiv": "registrele `trades` / `executii` nu există"}
    ids = [r[0] for r in con.execute("SELECT DISTINCT e.trade_id FROM executii e JOIN executii f ON f.trade_id=e.trade_id AND "
                                     "f.faza='iesire' AND f.mod=e.mod WHERE e.faza='intrare' AND e.mod=?", (mod,))]
    tot, cauze, n, ab, ne = {"asteptat_usd": 0.0, "obtinut_usd": 0.0}, {}, 0, 0, 0
    for sym, in con.execute(f"SELECT DISTINCT symbol FROM trades WHERE id IN ({','.join('?' * len(ids))})", ids) if ids else []:
        for t in primar(con, sym, mod, 0, None, ids=ids)["tranzactii"]:
            if t["id"] in ids and t["cost_asteptat_usd"] is not None and t["cost_obtinut_usd"] is not None and t["cauze"]:
                n += 1
                tot["asteptat_usd"] += t["cost_asteptat_usd"]
                tot["obtinut_usd"] += t["cost_obtinut_usd"]
                for c in t["cauze"]:
                    cauze[c["cauza"]] = cauze.get(c["cauza"], 0.0) + c["usd"]
                ab += sum(1 for e in t["executii"] if e["abatere_pb"] is not None and abs(e["abatere_pb"]) > 0.5)
                ne += len(t["executii"])
    return {"exista": n > 0, "tranzactii": n, "executii": ne, "executii_abatute": ab, "asteptat_usd": _r(tot["asteptat_usd"], 2), "obtinut_usd": _r(tot["obtinut_usd"], 2),
            "dif_usd": _r(tot["obtinut_usd"] - tot["asteptat_usd"], 2),
            "cauze": [{"cauza": k, "usd": _r(v, 2)} for k, v in sorted(cauze.items(), key=lambda kv: -abs(kv[1]))],
            "sursa": "trades · executii · jurnal_contabil"}


# ------------------------------------------------------------------------------------------------ contul firmei
def _transe(con, sym: str, T0: int) -> pd.DataFrame:
    from .company import finance
    P = pd.read_sql_query("SELECT ts, desk, sens, w_cio, w_cro FROM comp_portofoliu WHERE symbol=? AND ts BETWEEN ? AND ? "
                          "AND w_cro > 0 ORDER BY ts", con, params=(sym, int(T0) - ORIZONT * ORA, int(T0)))
    P["usd"] = finance.transa() * P["w_cro"].astype(float) * P["sens"].astype(float)
    return P


def firma(con, sym: str, ts: int | None, acum: int) -> dict:
    T = _tabele(con)
    if "comp_oportunitati" not in T or "comp_portofoliu" not in T:
        return {"exista": False, "motiv": "registrele companiei (`comp_oportunitati`, `comp_portofoliu`) nu există încă"}
    from .company import finance, portfolio
    bare = pd.read_sql_query(
        "SELECT ts, MAX(inp) AS in_portofoliu FROM (SELECT ts, 0 AS inp FROM comp_oportunitati WHERE symbol=? AND ts<=? "
        "UNION ALL SELECT ts, 1 FROM comp_portofoliu WHERE symbol=? AND ts<=?) GROUP BY ts ORDER BY ts DESC",
        con, params=(sym, int(acum), sym, int(acum)))
    if bare.empty:
        from .company import registry
        dk = registry.birou(sym)
        return {"exista": False, "motiv": (f"biroul {dk} îl urmărește, dar nu l-a propus niciodată (nu a intrat în primele 2 pe latură)"
                                           if dk else "instrumentul nu aparține niciunui birou al firmei")}
    if ts is None:
        ts = int(bare.loc[bare["in_portofoliu"] == 1, "ts"].iloc[0]) if (bare["in_portofoliu"] == 1).any() else int(bare["ts"].iloc[0])
    ts = int(ts)
    O = pd.read_sql_query("SELECT * FROM comp_oportunitati WHERE ts=? ORDER BY rowid", con, params=(ts,))   # ordinea scrierii = ordinea CIO la egalitate
    Ps = pd.read_sql_query("SELECT symbol, sens, desk, mu_pb, w_cio, w_cro, realizat_pb FROM comp_portofoliu WHERE ts=?", con, params=(ts,))
    cic = con.execute("SELECT verdict, motive, conflicte, motiv_cio, limite, brut_cio, brut_cro FROM comp_cicluri WHERE ts=?",
                      (ts,)).fetchone()
    ops = _ops(O)
    expl = aloca_explicat(ops)
    intent = portfolio.aloca(ops, ts)                  # regula instalată, refăcută: trebuie să dea registrul
    cro_mot = [m for m in (_j(cic[1], []) if cic else []) if not str(m).split(":")[0].count("/") or str(m).startswith(sym + ":")]
    prop = []
    for r in O[O["symbol"] == sym].sort_values("mu_pb", ascending=False).itertuples(index=False):
        k = (r.desk, r.symbol, int(r.sens))
        e = expl.get(k, {"soarta": "?", "motiv": "", "kelly": None, "w_cio": 0.0, "plafon": None})
        p = Ps[(Ps["symbol"] == sym) & (Ps["sens"] == int(r.sens)) & (Ps["desk"] == r.desk)]
        w_reg = float(p["w_cio"].iloc[0]) if len(p) else 0.0
        w_cro = float(p["w_cro"].iloc[0]) if len(p) else 0.0
        soarta, motiv = e["soarta"], e["motiv"]
        if w_reg > 0:
            if w_cro <= 1e-12:
                soarta, motiv = "blocată de CRO", motiv + " · CRO: " + ("; ".join(m for m in cro_mot if m.startswith(sym)) or "blocat")
            elif w_cro < w_reg - 1e-9:
                soarta, motiv = "redusă de CRO", motiv + f" · CRO: {w_reg:.3f} → {w_cro:.3f}"
            else:
                motiv += " · CRO: aprobat"
        prop.append({"desk": r.desk, "sens": _sens(r.sens), "mu_pb": _r(r.mu_pb, 1), "q05_pb": _r(r.q05_pb, 1), "q95_pb": _r(r.q95_pb, 1),
                     "p_net_pozitiv": _r(r.p_net_pozitiv, 3), "incertitudine_pb": _r(r.incertitudine_pb, 1), "evidenta": int(r.evidenta or 0),
                     "model": r.model, "spread_pb": _r(_f(r.spread, 0.0) * 1e4, 1), "soarta": soarta, "motiv": motiv,
                     "kelly": _r(e.get("kelly"), 4), "w_cio": _r(w_reg, 4), "w_cio_refacut": _r(e.get("w_cio"), 4), "w_cro": _r(w_cro, 4),
                     "plafon": e.get("plafon"), "realizat_pb": _r(r.realizat_pb, 1)})
    # poziția agregată a firmei (6 tranșe vii), înainte și după decizia de la ts
    Tr = _transe(con, sym, ts)
    inainte = Tr[(Tr["ts"] >= ts - ORIZONT * ORA) & (Tr["ts"] <= ts - ORA)]
    dupa = Tr[(Tr["ts"] >= ts - (ORIZONT - 1) * ORA) & (Tr["ts"] <= ts)]
    iese = float(Tr.loc[Tr["ts"] == ts - ORIZONT * ORA, "usd"].sum())
    intra = float(Tr.loc[Tr["ts"] == ts, "usd"].sum())
    pi, pd_ = float(inainte["usd"].sum()), float(dupa["usd"].sum())
    pozitie = {"inainte_usd": _r(pi, 2), "dupa_usd": _r(pd_, 2), "delta_usd": _r(pd_ - pi, 2), "transa_iese_usd": _r(iese, 2),
               "transa_intra_usd": _r(intra, 2), "rotatie_v1_usd": _r(abs(iese) + abs(intra), 2), "rotatie_neta_usd": _r(abs(pd_ - pi), 2),
               "economie_usd": _r(abs(iese) + abs(intra) - abs(pd_ - pi), 2), "transa_usd": _r(finance.transa(), 2),
               "transe": [{"ts": int(r.ts), "desk": r.desk, "sens": _sens(r.sens), "w_cro": _r(r.w_cro, 4), "usd": _r(r.usd, 2),
                           "vie_dupa": bool(r.ts >= ts - (ORIZONT - 1) * ORA)} for r in Tr.itertuples(index=False)],
               "compensare": bool(len(dupa) and (dupa["sens"] > 0).any() and (dupa["sens"] < 0).any())}
    # costul: pentru ideile care au ajuns în portofoliu (w_cro > 0)
    sc = {}
    if "lab_scenarii" in T:
        for s0, s1, sy in con.execute("SELECT sp0, sp1, symbol FROM lab_scenarii WHERE ts=? AND h=? AND symbol=?", (ts, ORIZONT, sym)):
            sc = {"sp0": s0, "sp1": s1}
    costuri = []
    for p in prop:
        if (p["w_cro"] or 0) <= 0:
            continue
        sens = 1 if p["sens"] == "LONG" else -1
        com, spr = _registru_cost(con, ts, sym, sens) if "comp_registru" in T else (None, None)
        sp_dec = O.loc[(O["symbol"] == sym) & (O["sens"] == sens) & (O["desk"] == p["desk"]), "spread"]
        d = desfa_cost(finance.transa() * p["w_cro"], sp_dec.iloc[0] if len(sp_dec) else None, sc.get("sp0"), sc.get("sp1"), com, spr)
        d.update({"desk": p["desk"], "sens": p["sens"], "matureaza_la": ts + ORIZONT * ORA})
        costuri.append(d)
    reg = {(k[0], k[1]): w for k, w in intent.weights.items()}
    stoc = {(r.symbol, int(r.sens)): float(r.w_cio) for r in Ps.itertuples(index=False)}
    toate_ts = [int(x) for x in bare["ts"]]                       # descrescător
    mai_veche = next((x for x in toate_ts if x < ts), None)
    mai_noua = next((x for x in reversed(toate_ts) if x > ts), None)
    return {"exista": True, "ts": ts, "mai_veche": mai_veche, "mai_noua": mai_noua,
            "bare": [{"ts": int(b.ts), "in_portofoliu": bool(b.in_portofoliu)} for b in bare.head(MAX_BARE).itertuples(index=False)],
            "n_bare": int(len(bare)), "n_bare_portofoliu": int(bare["in_portofoliu"].sum()),
            "ciclu": ({"verdict": cic[0], "motiv_cio": cic[3], "limite": cic[4], "brut_cio": _r(cic[5], 4), "brut_cro": _r(cic[6], 4),
                       "conflicte": _j(cic[2], []), "motive_cro": cro_mot} if cic else None),
            "n_idei_bara": int(len(O)), "propuneri": prop, "pozitie": pozitie, "costuri": costuri,
            "cio_refacut": {"ok": all(abs(reg.get(k, 0.0) - stoc.get(k, 0.0)) <= 1e-9 for k in set(reg) | set(stoc)),
                            "n": len(set(reg) | set(stoc))},
            "sursa": "comp_oportunitati · comp_portofoliu · comp_cicluri · comp_registru · lab_scenarii (portfolio.aloca refăcut)"}


# ------------------------------------------------------------------------------------------------ contul primar
def _abatere(e, slip_pb) -> float | None:
    """Cât s-a abătut prețul execuției de la formula brokerului (mijloc ± (alunecare + ½ spread)), în pb, + = mai scump."""
    m, p, sp = _f(e.mijloc), _f(e.pret_executie), _f(e.spread)
    if not m or p is None or sp is None:
        return None
    s = 1 if int(e.sens) > 0 else -1
    return _r(s * (p - m * (1 + s * (slip_pb / 1e4 + sp / 2))) / m * 1e4, 2)


def primar(con, sym: str, mod: str, acum: int, poz: dict | None = None, ids: list | None = None) -> dict:
    T = _tabele(con)
    if "trades" not in T:
        return {"exista": False, "motiv": "registrul `trades` nu există"}
    from .cost import FEE_PB, SLIP_PB
    if ids is None:
        Tr = pd.read_sql_query("SELECT id, side, size, entry_ts, entry, stop, exit_ts, exit, pnl, reason, why FROM trades WHERE symbol=? "
                               "AND mode=? AND (exit_ts IS NULL OR exit_ts>=?) ORDER BY entry_ts DESC LIMIT 6", con,
                               params=(sym, mod, int(acum) - 7 * ZI))
    else:
        Tr = pd.read_sql_query("SELECT id, side, size, entry_ts, entry, stop, exit_ts, exit, pnl, reason, why FROM trades WHERE symbol=? "
                               "AND mode=? ORDER BY entry_ts DESC", con, params=(sym, mod))
    E = pd.read_sql_query("SELECT ts, trade_id, faza, sens, cantitate, mijloc, pret_executie, spread, cost_usd FROM executii "
                          "WHERE simbol=? AND mod=? ORDER BY ts", con, params=(sym, mod)) if "executii" in T else pd.DataFrame()
    J = pd.read_sql_query("SELECT trade_id, tip, SUM(suma_usd) AS s FROM jurnal_contabil WHERE simbol=? AND mod=? AND tip LIKE "
                          "'comision_%' GROUP BY trade_id, tip", con, params=(sym, mod)) if "jurnal_contabil" in T else pd.DataFrame()
    out = []
    for t in Tr.itertuples(index=False):
        ex = E[E["trade_id"] == t.id] if len(E) else E
        inn = ex[ex["faza"] == "intrare"] if len(ex) else ex
        ies = ex[ex["faza"] == "iesire"] if len(ex) else ex
        com = (J[J["trade_id"] == t.id].set_index("tip")["s"].to_dict()) if len(J) else {}
        s_in = _f(inn["spread"].iloc[0]) if len(inn) else None
        n_in = float((inn["cantitate"] * inn["mijloc"]).sum()) if len(inn) else _f(t.size, 0.0) * _f(t.entry, 0.0)
        n_out = float((ies["cantitate"] * ies["mijloc"]).sum()) if len(ies) else None
        # așteptat la intrare: comision + alunecare + jumătate de spread pe fiecare latură, ieșirea la spreadul de acum
        ast = n_in * (2 * FEE_PB + 2 * SLIP_PB + (s_in or 0.0) * 1e4) / 1e4 if s_in is not None else None
        obt_in = float(inn["cost_usd"].sum()) - _f(com.get("comision_intrare"), 0.0) if len(inn) else None
        obt_out = (float(ies["cost_usd"].sum()) - _f(com.get("comision_iesire"), 0.0)) if len(ies) else None
        cauze = []
        if ast is not None and obt_in is not None and obt_out is not None:
            s_out = _f(ies["spread"].iloc[0], s_in)
            a = n_out * (s_out - s_in) / 2
            b = (n_out - n_in) * (FEE_PB + SLIP_PB + s_in * 1e4 / 2) / 1e4
            rest = (obt_in + obt_out) - ast - a - b
            cauze = [{"cauza": "spreadul la ieșire", "usd": _r(a, 4), "nota": f"{s_out * 1e4:.1f} pb la ieșire față de {s_in * 1e4:.1f} la intrare"},
                     {"cauza": "valoarea ieșirii", "usd": _r(b, 4), "nota": "comisionul și alunecarea ieșirii se plătesc pe valoarea de la ieșire"},
                     {"cauza": "restul", "usd": _r(rest, 4), "nota": "execuția simulată față de formulă (comision + alunecare + ½ spread pe valoarea executată)"}]
        st = "deschisă" if t.exit_ts is None or (isinstance(t.exit_ts, float) and math.isnan(t.exit_ts)) else "închisă"
        semn = 1 if str(t.side).lower() == "long" else -1
        out.append({"id": int(t.id), "sens": "LONG" if semn > 0 else "SHORT", "stare": st, "intrare_ts": _ms(t.entry_ts),
                    "iesire_ts": _ms(t.exit_ts), "pret_intrare": _f(t.entry), "pret_iesire": _f(t.exit), "pnl_usd": _r(t.pnl, 2),
                    "motiv_iesire": t.reason, "motiv": str(t.why or "").split("|")[0].strip()[:220],
                    "voci": (str(t.why or "").split("|")[1].strip()[:160] if "|" in str(t.why or "") else ""),
                    "pozitie_inainte": 0.0, "pozitie_dupa": _r(semn * _f(t.size, 0.0), 6) if st == "deschisă" else 0.0,
                    "notional_usd": _r(n_in, 2), "spread_intrare_pb": _r((s_in or 0) * 1e4, 1) if s_in is not None else None,
                    "cost_asteptat_usd": _r(ast, 4),
                    "cost_asteptat_intrare_usd": _r(n_in * (FEE_PB + SLIP_PB + s_in * 1e4 / 2) / 1e4, 4) if s_in is not None else None,
                    "cost_obtinut_usd": _r((obt_in or 0) + (obt_out or 0), 4) if obt_in is not None else None,
                    "cost_obtinut_intrare_usd": _r(obt_in, 4), "cost_obtinut_iesire_usd": _r(obt_out, 4), "cauze": cauze,
                    "executii": [{"ts": _ms(e.ts), "faza": e.faza, "sens": int(e.sens), "cantitate": _f(e.cantitate), "mijloc": _f(e.mijloc),
                                  "pret": _f(e.pret_executie), "spread_pb": _r(_f(e.spread, 0) * 1e4, 1), "cost_usd": _r(e.cost_usd, 4),
                                  "abatere_pb": _abatere(e, SLIP_PB)}
                                 for e in ex.itertuples(index=False)] if len(ex) else []})
    p = (poz or {}).get(sym)
    return {"exista": True, "mod": mod, "acum": ({"sens": str(p.get("side", "")).upper(), "marime": _f(p.get("size")),
                                                 "intrare": _f(p.get("entry")), "stop": _f(p.get("stop")),
                                                 "trade_id": p.get("trade_id")} if p else None),
            "tranzactii": out, "sursa": "trades · executii · jurnal_contabil (comisioane)"}


# ------------------------------------------------------------------------------------------------ cohortele
def cohorte(con, sym: str, acum: int) -> dict:
    if "acad_decizii" not in _tabele(con):
        return {"exista": False, "motiv": "deciziile coordonatorilor (`acad_decizii`) nu există încă"}
    from .company import registry
    desk = registry.birou(sym)
    if not desk:
        return {"exista": False, "motiv": "instrumentul nu aparține niciunui birou"}
    out = {}
    for model in ("coord-g1", "coord-ctl-1"):
        D = pd.read_sql_query("SELECT ts, decizie, pozitii, refuzat, motive, cro, net_pb, stare FROM acad_decizii WHERE model=? AND desk=? "
                              "AND h=6 AND ts<=? AND (pozitii LIKE ? OR refuzat LIKE ?) ORDER BY ts DESC LIMIT 200", con,
                              params=(model, desk, int(acum), f'%"{sym}"%', f'%"{sym}"%'))
        rand, n_ales, n_ref = None, 0, 0
        for r in D.itertuples(index=False):
            ales = [p for p in _j(r.pozitii, []) if p.get("symbol") == sym]
            ref = [p for p in _j(r.refuzat, []) if p.get("symbol") == sym]
            n_ales += bool(ales)
            n_ref += bool(ref)
            if rand is None:
                p = (ales or ref)[0]
                rand = {"ts": int(r.ts), "decizie": r.decizie, "ales": bool(ales), "sens": _sens(p.get("sens", 1)),
                        "voturi": p.get("voturi"), "asteptat_pb": _r(p.get("asteptat"), 1), "cost_pb": _r(p.get("cost"), 1),
                        "fund_pb": _r(p.get("fund"), 1), "w_cio": _r(p.get("w_cio"), 3), "w_cro": _r(p.get("w_cro"), 3),
                        "motive": [str(m) for m in _j(r.motive, [])][:3], "cro": r.cro, "net_decizie_pb": _r(r.net_pb, 1), "stare": r.stare}
        out[model] = {"ultima": rand, "decizii_alese": n_ales, "decizii_refuzate": n_ref}
    return {"exista": True, "desk": desk, "modele": out, "sursa": "acad_decizii (pozitii / refuzat, h 6)"}


# ------------------------------------------------------------------------------------------------ lista și fișa
def lista(db, mod: str = "simulare", poz: dict | None = None, acum_ms: int | None = None) -> dict:
    """Instrumentele pe care se poate da clic: pozițiile primare deschise, tranșele vii ale firmei, pozițiile coord-g1
    vii, apoi activitatea din ultimele 48 h; plus toate instrumentele companiei pentru alegere."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    if not Path(db).exists():
        return {"exista": False, "as_of": acum}
    con = _con(db)
    try:
        T = _tabele(con)
        sc = {}

        def adauga(sym, cheie, ts, prioritate):
            if not sym:
                return
            x = sc.setdefault(sym, {"symbol": sym, "nume": _scurt(sym), "conturi": set(), "vii": set(), "ts": 0, "p": 9})
            x["conturi"].add(cheie)
            if prioritate <= 2:
                x["vii"].add(cheie)
            x["ts"] = max(x["ts"], int(ts or 0))
            x["p"] = min(x["p"], prioritate)

        for s, p in (poz or {}).items():
            adauga(s, "primar", acum, 0)
        if "trades" in T:
            for s, t in con.execute("SELECT symbol, MAX(entry_ts) FROM trades WHERE mode=? AND exit_ts IS NULL GROUP BY symbol", (mod,)):
                adauga(s, "primar", t, 0)
            for s, t in con.execute("SELECT symbol, MAX(COALESCE(exit_ts, entry_ts)) FROM trades WHERE mode=? AND "
                                    "COALESCE(exit_ts, entry_ts)>=? GROUP BY symbol", (mod, acum - 2 * ZI)):
                adauga(s, "primar", t, 3)
        if "comp_portofoliu" in T:
            for s, t in con.execute("SELECT symbol, MAX(ts) FROM comp_portofoliu WHERE w_cro>0 AND ts>? GROUP BY symbol",
                                    (acum - ORIZONT * ORA,)):
                adauga(s, "firma", t, 1)
            for s, t in con.execute("SELECT symbol, MAX(ts) FROM comp_portofoliu WHERE w_cro>0 AND ts>=? GROUP BY symbol",
                                    (acum - 2 * ZI,)):
                adauga(s, "firma", t, 4)
        if "acad_decizii" in T:
            for ts, pj in con.execute("SELECT ts, pozitii FROM acad_decizii WHERE model='coord-g1' AND h=6 AND decizie!='CASH' AND ts>?",
                                      (acum - 7 * ORA,)):
                for p in _j(pj, []):
                    if _f(p.get("w_cro"), 0.0) > 0:
                        adauga(p.get("symbol"), "cohorte", ts, 2)
        toate = [r[0] for r in con.execute("SELECT symbol FROM comp_instrumente ORDER BY symbol")] if "comp_instrumente" in T else []
        rez = costuri_firma(con)
        rp = costuri_primar(con, mod)
    finally:
        con.close()
    L = sorted(sc.values(), key=lambda x: (x["p"], -x["ts"], x["symbol"]))[:MAX_LISTA]
    for x in L:
        x["conturi"], x["vii"] = sorted(x["conturi"]), sorted(x["vii"])
        x["viu"] = bool(x["vii"])
    return {"exista": True, "as_of": acum, "mod": mod, "instrumente": L, "toate": toate, "cost_firma": rez, "cost_primar": rp}


def fisa(db, symbol: str, mod: str = "simulare", ts: int | None = None, poz: dict | None = None,
         acum_ms: int | None = None) -> dict:
    """Clic pe un instrument: cele trei blocuri (firma / primar / cohorte) și controlul DB = API."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    if not Path(db).exists():
        return {"exista": False, "as_of": acum}
    con = _con(db)
    try:
        con.execute("BEGIN")                             # o singură fotografie a bazei pentru tot răspunsul
        F = firma(con, symbol, ts, acum)
        P = primar(con, symbol, mod, acum, poz)
        C = cohorte(con, symbol, acum)
        ctl = control(con, symbol, F, P)
        con.execute("COMMIT")
    finally:
        con.close()
    return {"exista": True, "as_of": acum, "symbol": symbol, "nume": _scurt(symbol), "mod": mod,
            "firma": F, "primar": P, "cohorte": C, "control": ctl}


def control(con, sym: str, F: dict, P: dict) -> dict:
    """DB = API pe alt drum: costul obținut renumărat în SQL, identitățile pozitiei și ale cauzelor, CIO refăcut."""
    rez = []

    def ver(nume, db, api, tol=1e-6):
        ok = db is not None and api is not None and abs(float(db) - float(api)) <= tol
        rez.append({"cifra": nume, "db": None if db is None else round(float(db), 6), "api": api, "ok": bool(ok)})

    if F.get("exista"):
        ts = F["ts"]
        rez.append({"cifra": "firmă · ponderile CIO refăcute (portfolio.aloca) = registrul", "db": F["cio_refacut"]["n"],
                    "api": F["cio_refacut"]["n"] if F["cio_refacut"]["ok"] else None, "ok": bool(F["cio_refacut"]["ok"])})
        z = F["pozitie"]
        ver("firmă · după − înainte = tranșa nouă − tranșa ieșită", z["transa_intra_usd"] - z["transa_iese_usd"], z["delta_usd"], 0.011)
        from .company import finance
        q = con.execute("SELECT COALESCE(SUM(w_cro * sens), 0) FROM comp_portofoliu WHERE symbol=? AND w_cro>0 AND ts BETWEEN ? AND ?",
                        (sym, ts - (ORIZONT - 1) * ORA, ts)).fetchone()[0]
        ver("firmă · poziția după (SQL)", finance.transa() * float(q), z["dupa_usd"], 0.011)
        for c in F.get("costuri") or []:
            if c.get("matur"):
                s = con.execute("SELECT -SUM(suma_usd) FROM comp_registru WHERE ts=? AND symbol=? AND sens=? AND tip IN ('comision','spread')",
                                (ts, sym, 1 if c["sens"] == "LONG" else -1)).fetchone()[0]
                ver(f"firmă · costul obținut {c['desk']} {c['sens']} (SQL)", s, c["obtinut_usd"], 1e-3)
                ver(f"firmă · Σ cauze = obținut − așteptat ({c['desk']} {c['sens']})", sum(x["usd"] for x in c["cauze"]),
                    c["dif_usd"], 1e-3)
    if P.get("exista"):
        for t in P.get("tranzactii") or []:
            if t.get("cost_obtinut_usd") is not None and t.get("cauze"):
                ver(f"primar · Σ cauze = obținut − așteptat (#{t['id']})", sum(x["usd"] for x in t["cauze"]),
                    round(t["cost_obtinut_usd"] - t["cost_asteptat_usd"], 4), 1e-3)
    return {"verificari": rez, "ok": sum(1 for r in rez if r["ok"]), "total": len(rez)}
