"""Detaliul unei piețe (culoarul RADAR): istoria deciziei în bani și cât a nimerit fiecare voce PE ACEA PIAȚĂ, acum.

Pe fiecare bară decisă de AI pe piață (predicția „ansamblu”, prima copie a barei = cea pe care s-a decis):
    E_net LONG / SHORT la decizie = formula din cost.scor_economic, cu cotația înregistrată la bară
        (radar_probabilitate: comision 2×5 + alunecare 2×3 + (spread acum + spread de ieșire estimat) / 2, plus fundingul;
        spreadul de ieșire estimat = mediana spreadurilor TRECUTE ale pieței pe 14 zile);
    după orizont (6 h): mișcarea pe prețul mark (fără saltul bid/ask; fără mark, închiderea lumânării), iar netul realizat
        pe sensul ales = sens × mișcare − costul real (spreadul de la ieșire, nu cel estimat) + fundingul încasat pe sens.
Precizia vocilor pe piață: prima copie a barei, pe mark, fără vocile care tac (semnal 0) și fără barele fără mișcare.
    Ferestre: ultimele 24 de bare verificate ale pieței, cele 24 dinainte și toate din perioadă; „spune LONG” = cât de des
    a ales vocea LONG; referința „toate LONG” = cât de des a urcat piața pe aceleași bare.
Înainte, tabelul din detaliu număra toată istoria, cu copiile repetate ale barei (14,3% din rânduri), pe închidere și
doar |semnal| > 0,1: pe 1.394 de perechi piață × voce se abătea în medie cu 13,4 puncte de la ultimele 24 h și cădea pe
partea cealaltă a lui 50% în 27,8% din cazuri (copia memoriei, 8.12 13:00 UTC).
Doar citește memoria: nu schimbă nicio decizie, tranzacție, poziție de studiu sau limită. Fără informații din viitor:
E_net folosește numai cotația de la decizie, iar rezultatul apare numai după orizont."""
import math
import time

import numpy as np
import pandas as pd

from .radar_probabilitate import FEE_PB, SLIP_PB, PRAG_PB, ZILE_PROFIL

H = 3_600_000
FEREASTRA = 24                      # bare verificate pe fereastră (o zi)
NUME = {"ansamblu": "AI (decizia finală)", "trend": "Trend", "revenire": "Revenire", "relatii": "Relații",
        "stiri": "Știri (AI)", "maestri": "Maeștri", "ml": "Model complet", "kronos": "Kronos", "istoric": "15 ani"}
ORDINE = ("ansamblu", "trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric")


def _r(x, n=1):
    try:
        x = float(x)
        return round(x, n) if math.isfinite(x) else None
    except Exception:
        return None


def _fereastra(g: pd.DataFrame) -> dict:
    """n, % direcție corectă, % „spune LONG” pe un set de cazuri (o voce, o fereastră)."""
    n = int(len(g))
    if n == 0:
        return {"n": 0, "nimerit_pct": None, "long_pct": None}
    return {"n": n, "nimerit_pct": _r(100.0 * float(g["ok"].mean()), 1), "long_pct": _r(100.0 * float((g["signal"] > 0).mean()), 0)}


def istoric(store, sym: str, now_ms: int = None, zile: int = 21) -> dict:
    """E_net pe fiecare bară a pieței (cu netul realizat după orizont) și precizia fiecărei voce pe piață."""
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    t0 = now_ms - int(zile) * 86_400_000
    out = {"simbol": sym, "bare": [], "voci": [], "referinta": None, "dec": None, "ferestre": None, "pe_mark_pct": None}
    p = store.df("SELECT id, ts, voice, horizon, signal, expected, realized, evaluated FROM predictions "
                 "WHERE symbol=? AND ts >= ? AND ts <= ? ORDER BY id", (sym, t0, now_ms))
    if p.empty:
        return out
    p = p.drop_duplicates(["ts", "voice"], keep="first")      # prima copie a barei = cea pe care s-a decis
    ir = store.df("SELECT ts, mark, spread, funding FROM inregistrari WHERE symbol=? AND ts >= ? AND ts <= ? ORDER BY ts",
                  (sym, t0 - ZILE_PROFIL * 86_400_000, now_ms)).drop_duplicates(["ts"], keep="first")
    ir["spread"] = pd.to_numeric(ir["spread"], errors="coerce")
    ir["mark"] = pd.to_numeric(ir["mark"], errors="coerce")
    ok_sp = ir["spread"].where(ir["spread"] >= 0)
    ir["s_est"] = ok_sp.rolling(ZILE_PROFIL * 24, min_periods=1).median()   # doar spreaduri trecute (inclusiv bara)
    M = ir.set_index("ts")
    p["horizon"] = pd.to_numeric(p["horizon"], errors="coerce").fillna(6).astype("int64")
    p["t_out"] = p["ts"].astype("int64") + p["horizon"] * H
    # mișcarea după orizont: mark la decizie → mark la orizont; fără mark, închiderea lumânării (log-randamentul salvat)
    m0 = p["ts"].map(M["mark"]) if not M.empty else pd.Series(np.nan, index=p.index)
    m1 = p["t_out"].map(M["mark"]) if not M.empty else pd.Series(np.nan, index=p.index)
    are_mark = (m0 > 0) & (m1 > 0)
    real = pd.to_numeric(p["realized"], errors="coerce")
    verificat = (p["evaluated"] == 1) & real.notna() & (p["t_out"] <= now_ms)
    p["mv_pb"] = np.where(are_mark, (m1 / m0.where(m0 > 0, 1.0) - 1.0) * 1e4, (np.exp(real.fillna(0.0)) - 1.0) * 1e4)
    p["pe_mark"] = are_mark
    p.loc[~verificat, "mv_pb"] = np.nan
    p.loc[verificat & (real == 0) & ~are_mark, "mv_pb"] = np.nan        # piață fără tranzacții în orizont: fără verdict

    # ---- E_net la decizie pe fiecare bară (ansamblul) și netul realizat pe sensul ales ----
    a = p[p["voice"] == "ansamblu"].copy()
    if not a.empty and not M.empty:
        a = a.join(M[["spread", "s_est", "funding"]], on="ts")
        a = a[a["spread"].notna() & (a["spread"] >= 0)]
    if not a.empty and not M.empty:
        h = a["horizon"].astype(float)
        s_in = a["spread"].astype(float)
        s_est = a["s_est"].where(a["s_est"].notna(), s_in).astype(float)
        fl = -pd.to_numeric(a["funding"], errors="coerce").fillna(0.0).astype(float) * h * 1e4   # încasat de LONG
        mu = pd.to_numeric(a["expected"], errors="coerce").fillna(0.0).astype(float) * 1e4
        cost_dec = 2 * FEE_PB + 2 * SLIP_PB + (s_in + s_est) / 2 * 1e4
        a["e_long"] = mu - cost_dec + fl
        a["e_short"] = -mu - cost_dec - fl
        a["sens"] = np.where(a["e_long"] >= a["e_short"], 1, -1)
        s_out = a["t_out"].map(M["spread"])
        s_out = s_out.where(s_out.notna() & (s_out >= 0), s_in)
        cost_real = 2 * FEE_PB + 2 * SLIP_PB + (s_in + s_out) / 2 * 1e4
        a["net"] = a["sens"] * a["mv_pb"] - cost_real + a["sens"] * fl
        a = a.sort_values("ts")
        out["bare"] = [[int(r.ts), _r(r.e_long, 1), _r(r.e_short, 1), int(r.sens),
                        None if r.mv_pb != r.mv_pb else _r(r.mv_pb, 1), None if r.net != r.net else _r(r.net, 1)]
                       for r in a.itertuples(index=False)]
        v = a[a["net"].notna()]
        if len(v):
            best = np.maximum(v["e_long"], v["e_short"])
            ver = v[best > PRAG_PB]
            out["dec"] = {"n": int(len(v)), "nimerit_pct": _r(100.0 * float((v["sens"] * v["mv_pb"] > 0).mean()), 1),
                          "net_pb": _r(v["net"].mean(), 1), "asteptat_pb": _r(best.mean(), 1),
                          "verde_n": int(len(ver)), "verde_net_pb": _r(ver["net"].mean(), 1) if len(ver) else None,
                          "verde_nimerit_pct": _r(100.0 * float((ver["sens"] * ver["mv_pb"] > 0).mean()), 1) if len(ver) else None}

    # ---- precizia fiecărei voci pe piață: ultimele 24 de bare verificate, cele 24 dinainte, toate ----
    x = p[p["mv_pb"].notna() & (p["mv_pb"] != 0)]
    x = x[pd.to_numeric(x["signal"], errors="coerce").fillna(0.0) != 0]   # vocea a tăcut: fără verdict
    if x.empty:
        return out
    x = x[x["voice"].isin(ORDINE)].copy()                               # doar vocile (fără variantele de rang)
    if x.empty:
        return out
    x["signal"] = x["signal"].astype(float)
    x["ok"] = np.sign(x["signal"]) == np.sign(x["mv_pb"])
    bare = np.sort(p.loc[p["mv_pb"].notna() & (p["mv_pb"] != 0), "ts"].unique())[::-1]
    f1, f2 = bare[:FEREASTRA], bare[FEREASTRA:2 * FEREASTRA]
    out["ferestre"] = {"ultimele": [int(f1.min()), int(f1.max())] if len(f1) else None,
                       "dinainte": [int(f2.min()), int(f2.max())] if len(f2) else None, "bare": int(len(bare))}
    out["pe_mark_pct"] = _r(100.0 * float(x["pe_mark"].mean()), 0)
    rows = []
    for v in sorted(x["voice"].unique(), key=lambda k: ORDINE.index(k) if k in ORDINE else 99):
        g = x[x["voice"] == v]
        rows.append({"voce": v, "nume": NUME.get(v, v), "ultimele": _fereastra(g[g["ts"].isin(f1)]),
                     "dinainte": _fereastra(g[g["ts"].isin(f2)]), "toate": _fereastra(g)})
    out["voci"] = rows
    pb = p[p["mv_pb"].notna() & (p["mv_pb"] != 0)].drop_duplicates("ts")
    ref = lambda b: {"n": int(len(b)), "nimerit_pct": _r(100.0 * float((b["mv_pb"] > 0).mean()), 1) if len(b) else None}
    out["referinta"] = {"ultimele": ref(pb[pb["ts"].isin(f1)]), "dinainte": ref(pb[pb["ts"].isin(f2)]), "toate": ref(pb)}
    return out


def tranzactii_grafic(store, sym: str, now_ms: int = None, zile: int = 21) -> list:
    """Intrările și ieșirile pieței pentru grafic: tranzacțiile contului (învățare / peste prag) și pozițiile de studiu."""
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    t0 = now_ms - int(zile) * 86_400_000
    out = []
    t = store.df("SELECT id, side, entry_ts, exit_ts, pnl, reason, why FROM trades WHERE symbol=? AND (entry_ts >= ? OR exit_ts >= ? "
                 "OR exit_ts IS NULL) ORDER BY entry_ts", (sym, t0, t0))
    for r in t.to_dict("records"):
        why = str(r.get("why") or "")
        tip = "învățare" if why.startswith("[învățare]") else "peste prag"
        ex = r.get("exit_ts")
        out.append({"sursa": "cont", "tip": tip, "directie": str(r.get("side") or "").upper(), "t0": int(r.get("entry_ts") or 0),
                    "t1": int(ex) if ex == ex and ex else None, "pnl": None if r.get("pnl") != r.get("pnl") else r.get("pnl"),
                    "iesire": r.get("reason")})
    try:
        sp = store.df("SELECT side, t0, t1, ret FROM studiu_pozitii WHERE symbol=? AND t1 >= ? ORDER BY t0", (sym, t0))
    except Exception:
        sp = pd.DataFrame()
    for r in sp.itertuples(index=False):
        out.append({"sursa": "studiu", "tip": "studiu", "directie": "LONG" if r.side > 0 else "SHORT", "t0": int(r.t0),
                    "t1": int(r.t1), "ret_pct": _r(100.0 * float(r.ret), 2), "pnl": None, "iesire": None})
    return out
