"""M18 §1 — rotația contului principal (control, neschimbat): ieșiri „timp expirat” / „schimbare direcție” urmate de reintrare pe
același activ, în același sens, în 60 s / aceeași bară / bara următoare, cu costurile ambelor execuții din registru
(comisioane din jurnal_contabil, spread + alunecare din executii). Numai citire. Costul consumat în pereche NU este câștigul sau
pierderea tranzacției anterioare: e strict ce s-a plătit pentru a ieși și a reintra în aceeași poziție."""
from __future__ import annotations

import pandas as pd

H = 3_600_000


def rotatii(con, de_la_ms: int = 0) -> dict:
    T = pd.read_sql("SELECT id, symbol, side, entry_ts, exit_ts, reason FROM trades WHERE mode = 'simulare' AND entry_ts IS NOT NULL", con)
    if T.empty:
        return {"perechi": 0}
    T["sens"] = T["side"].astype(str).str.lower().map(lambda x: 1 if x in ("long", "buy", "1") else -1)
    try:
        J = pd.read_sql("SELECT trade_id, tip, SUM(suma_usd) s FROM jurnal_contabil WHERE mod = 'simulare' AND trade_id IS NOT NULL "
                        "AND tip IN ('comision_intrare', 'comision_iesire') GROUP BY trade_id, tip", con)
        com = {(int(r.trade_id), r.tip): float(r.s) for r in J.itertuples()}
    except Exception:  # noqa: BLE001
        com = {}
    try:
        E = pd.read_sql("SELECT trade_id, faza, SUM(cost_usd) c FROM executii WHERE mod = 'simulare' AND faza IN ('intrare', 'iesire') "
                        "GROUP BY trade_id, faza", con)
        exe = {(int(r.trade_id), r.faza): float(r.c) for r in E.itertuples() if pd.notna(r.trade_id)}
    except Exception:  # noqa: BLE001
        exe = {}
    out = {"in_60s": 0, "aceeasi_bara": 0, "bara_urmatoare": 0, "pe_motiv": {}, "cost_consumat_usd": 0.0, "comisioane_usd": 0.0,
           "spread_alunecare_usd": 0.0, "exemple": []}
    for sym, G in T.sort_values("entry_ts").groupby("symbol"):
        prev = None
        for r in G.itertuples(index=False):
            if prev is not None and pd.notna(prev.exit_ts) and prev.exit_ts >= de_la_ms and prev.sens == r.sens and r.entry_ts >= prev.exit_ts:
                dt = r.entry_ts - prev.exit_ts
                b0, b1 = int(prev.exit_ts // H), int(r.entry_ts // H)
                if dt <= 60_000 or b1 - b0 <= 1:
                    out["in_60s"] += int(dt <= 60_000)
                    out["aceeasi_bara"] += int(b1 == b0)
                    out["bara_urmatoare"] += int(b1 - b0 == 1)
                    c_com = -(com.get((int(prev.id), "comision_iesire"), 0.0) + com.get((int(r.id), "comision_intrare"), 0.0))
                    c_exe = exe.get((int(prev.id), "iesire"), 0.0) + exe.get((int(r.id), "intrare"), 0.0)
                    out["comisioane_usd"] += c_com
                    out["spread_alunecare_usd"] += c_exe
                    k = str(prev.reason).split(" (")[0]
                    x = out["pe_motiv"].setdefault(k, {"n": 0, "cost_usd": 0.0})
                    x["n"] += 1
                    x["cost_usd"] += c_com + c_exe
                    if len(out["exemple"]) < 10:
                        out["exemple"].append({"simbol": sym, "iesire_id": int(prev.id), "intrare_id": int(r.id), "motiv": k,
                                               "secunde": round(dt / 1000, 1), "cost_usd": round(c_com + c_exe, 4)})
            prev = r
    out["perechi"] = sum(v["n"] for v in out["pe_motiv"].values())
    out["cost_consumat_usd"] = round(out["comisioane_usd"] + out["spread_alunecare_usd"], 4)
    out["comisioane_usd"] = round(out["comisioane_usd"], 4)
    out["spread_alunecare_usd"] = round(out["spread_alunecare_usd"], 4)
    for v in out["pe_motiv"].values():
        v["cost_usd"] = round(v["cost_usd"], 4)
    out["nota"] = ("costul plătit pentru a ieși și a reintra în aceeași poziție (comisioane + spread + alunecare, ambele execuții); "
                   "contul principal rămâne martorul neschimbat — remedierea rulează în portofoliul paralel m18")
    return out
