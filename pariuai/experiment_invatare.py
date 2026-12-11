"""[LAB] rularea 24 — intrarea de învățare (U1): două brațe propuse de [AI] (JURNAL_LABORATOR.md, Propuneri, 10.12 16:57;
CERCETARE.md, rularea 33), cu un control pornit în același timp.

Pe 77 de bare (6.12 19:00 → 10.12 06:00 UTC), pe piețele lichide, pe mijloc la 6 h după costuri și funding, primul loc
după E_net pe latură a bătut media piețelor cu +87,2 pb (t 3,32), iar locurile 2–10 doar cu ~+10 pb. Pe intrările reale,
primul loc pe latura cerută era deja ocupat de o poziție deschisă în 25 din 42 de cazuri, iar U1 lua atunci locul 2.

Cele trei brațe au aceiași parametri înghețați (ai producției la pornire), același flux, aceeași execuție și aceeași
regulă U1 (24 de intrări în 24 h, una pe oră, latura cu mai puține intrări de învățare, 25% din risc, ieșire la stop sau
după 6 h). Diferă câte un singur lucru:
  - control („exp_u3_inv_ctl”): U1 exact ca producția;
  - A, latura flexibilă („exp_u3_inv_flex”): când primul loc după E_net pe latura cerută e ocupat, iar primul loc pe
    cealaltă latură e liber, intră pe cealaltă latură, dacă diferența LONG − SHORT a intrărilor de învățare din ultimele
    24 h rămâne în ±2;
  - B, prelungirea („exp_u3_inv_prel”): la expirarea celor 6 h, intrarea de învățare rămâne încă 6 h dacă piața e încă
    între primele 5 după E_net pe latura ei (piețele lichide, cu cele ocupate), cel mult până la ținerea maximă.
Numărul de intrări nu scade în niciun braț: ritmul U1 nu depinde de pozițiile deschise (sunt ~60 de piețe lichide).
Raportul (`raport`): pe braț, tranzacții, pb pe tranzacție pe închidere și pe mijloc, LONG și SHORT, față de control
(Δ, t Welch, percentila la același număr), schimbările de latură și prelungirile cu rezultatul lor. Numai trecut."""
import math

import numpy as np
import pandas as pd

CONTROL, FLEX, PREL = "exp_u3_inv_ctl", "exp_u3_inv_flex", "exp_u3_inv_prel"
BRATE = (CONTROL, FLEX, PREL)
REGULA = {CONTROL: "control", FLEX: "flex", PREL: "prel"}
FLEX_TOLERANTA = 2      # |LONG − SHORT| al intrărilor de învățare din 24 h, după schimbare
PREL_TOP = 5            # piața rămâne dacă e între primele 5 după E_net pe latura ei
PREL_ORE = 6            # cât se prelungește, de fiecare dată
MAX_EVIDENTA = 400      # cât din istoricul schimbărilor și prelungirilor se ține în starea contului
MIN_TRANZACTII = 30     # sub atâtea tranzacții, comparația e „insuficient”
SEED = 20261207


def _col(side: int) -> str:
    return "e_long_pb" if int(side) > 0 else "e_short_pb"


def rang(lichide: pd.DataFrame, side: int) -> list:
    """Piețele lichide ordonate după E_net pe latura dată (descrescător, stabil)."""
    if lichide is None or lichide.empty or _col(side) not in lichide.columns:
        return []
    e = pd.to_numeric(lichide[_col(side)], errors="coerce")
    e = e[np.isfinite(e)]
    return list(e.sort_values(ascending=False, kind="stable").index)


def latura_flex(lichide: pd.DataFrame, ocupate, side: int, n_long: int, n_short: int) -> tuple:
    """Brațul A. `lichide`: piețele lichide CU cele ocupate. Întoarce (latura, schimbat, motiv)."""
    oc = set(ocupate or [])
    r_cer, r_alt = rang(lichide, side), rang(lichide, -side)
    if not r_cer or not r_alt:
        return side, False, "fără clasament"
    if r_cer[0] not in oc:
        return side, False, "primul loc pe latura cerută e liber"
    if r_alt[0] in oc:
        return side, False, "primul loc e ocupat pe ambele laturi"
    nl, ns = (n_long + 1, n_short) if -side > 0 else (n_long, n_short + 1)
    if abs(nl - ns) > FLEX_TOLERANTA:
        return side, False, f"echilibrul LONG/SHORT ar ieși din ±{FLEX_TOLERANTA}"
    return -side, True, "schimbat"


def in_top(lichide: pd.DataFrame, sym: str, side: int, k: int = PREL_TOP) -> bool:
    """Brațul B: piața e între primele k după E_net pe latura ei (piețele lichide, cu cele ocupate)?"""
    return sym in rang(lichide, side)[:int(k)]


def noteaza(acc: dict, cheie: str, rand: list):
    ev = list(acc.get(cheie) or [])
    ev.append(rand)
    acc[cheie] = ev[-MAX_EVIDENTA:]


# ---------- raportul ----------
def _r(x, n=1):
    try:
        x = float(x)
        return round(x, n) if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def _stat(pb: np.ndarray) -> dict:
    pb = np.asarray(pb, float)
    pb = pb[np.isfinite(pb)]
    if not len(pb):
        return {"n": 0, "pb": None}
    return {"n": int(len(pb)), "pb": _r(pb.mean()), "mediana": _r(np.median(pb)),
            "pozitive_pct": _r((pb > 0).mean() * 100)}


def _welch(a: np.ndarray, b: np.ndarray):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 2 or len(b) < 2:
        return None
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return _r((a.mean() - b.mean()) / se, 2) if se > 0 else None


def _percentila(a: np.ndarray, ctl: np.ndarray, seed: int = SEED):
    """Media brațului față de mediile a 2.000 de extrageri din tranzacțiile controlului, la același număr."""
    if len(a) < 1 or len(ctl) < 10:
        return None
    rng = np.random.default_rng(seed)
    reps = int(max(200, min(2000, 2_000_000 // len(a))))
    sim = rng.choice(ctl, size=(reps, len(a)), replace=True).mean(axis=1)
    return _r((sim < a.mean()).mean() * 100)


def raport(store, state: dict) -> dict:
    """A și B față de controlul pornit odată cu ele, pe aceeași perioadă (de la prima intrare a oricăruia dintre ele)."""
    ph = ",".join("?" * len(BRATE))
    t = store.df(f"SELECT strategie, symbol, side, t0, t1, ret, motiv FROM lab_tranzactii WHERE strategie IN ({ph})",
                 BRATE)
    try:
        m = store.df(f"SELECT strategie, symbol, t0, notional, pnl_mijloc FROM lab_mijloc WHERE strategie IN ({ph})",
                     BRATE)
    except Exception:
        m = pd.DataFrame(columns=["strategie", "symbol", "t0", "notional", "pnl_mijloc"])
    out = {"brate": {}, "control": CONTROL, "regula": {FLEX: f"latura flexibilă, echilibru ±{FLEX_TOLERANTA}",
                                                        PREL: f"prelungire {PREL_ORE} h cât e în top-{PREL_TOP} E_net"}}
    if t.empty:
        out["nota"] = "nicio tranzacție închisă încă"
        return out
    t = t.assign(pb=pd.to_numeric(t["ret"], errors="coerce") * 1e4)
    if not m.empty:
        m = m.assign(pbm=pd.to_numeric(m["pnl_mijloc"], errors="coerce") /
                     pd.to_numeric(m["notional"], errors="coerce").replace(0, np.nan) * 1e4)
        t = t.merge(m[["strategie", "symbol", "t0", "pbm"]].drop_duplicates(["strategie", "symbol", "t0"]),
                    on=["strategie", "symbol", "t0"], how="left")
    else:
        t["pbm"] = np.nan
    de_la = int(t["t0"].min())
    out["de_la"] = de_la
    ctl = t[t["strategie"] == CONTROL]
    for sid in BRATE:
        g = t[t["strategie"] == sid]
        a = state.get(sid) or {}
        zile = max((int(g["t1"].max()) - de_la) / 86_400_000, 1.0) if len(g) else None
        x = {"regula": REGULA[sid], **_stat(g["pb"].to_numpy(float)), "pe_zi": _r(len(g) / zile) if zile else None,
             "pb_mijloc": _r(g["pbm"].mean()) if g["pbm"].notna().any() else None,
             "long": _stat(g.loc[g["side"] > 0, "pb"].to_numpy(float)),
             "short": _stat(g.loc[g["side"] < 0, "pb"].to_numpy(float)),
             "stop_pct": _r((g["motiv"] == "stop").mean() * 100) if len(g) else None,
             "durata_h": _r(((g["t1"] - g["t0"]) / 3_600_000).mean()) if len(g) else None,
             "intrari_u1": int(a.get("u1_n", 0) or 0)}
        if sid != CONTROL and len(g):
            x["fata_de_control"] = {
                "dif_pb": _r(g["pb"].mean() - ctl["pb"].mean()) if len(ctl) else None,
                "dif_pb_mijloc": _r(g["pbm"].mean() - ctl["pbm"].mean())
                if g["pbm"].notna().any() and ctl["pbm"].notna().any() else None,
                "t_welch": _welch(g["pb"].to_numpy(float), ctl["pb"].to_numpy(float)),
                "percentila": _percentila(g["pb"].to_numpy(float), ctl["pb"].to_numpy(float)),
                "verdict": ("insuficient" if min(len(g), len(ctl)) < MIN_TRANZACTII else "de urmărit (exploratoriu)")}
        if sid == FLEX:
            ev = pd.DataFrame(a.get("inv_flex") or [], columns=["t0", "symbol", "side"])
            sch = g.merge(ev[["t0", "symbol"]], on=["t0", "symbol"]) if len(ev) else g.iloc[0:0]
            x["schimbari"] = {"total": int(a.get("inv_flex_n", 0) or 0), "inchise": _stat(sch["pb"].to_numpy(float)),
                              "pb_mijloc": _r(sch["pbm"].mean()) if sch["pbm"].notna().any() else None,
                              "nu_s_a_putut": dict(a.get("inv_flex_nu") or {})}
        if sid == PREL:
            ev = pd.DataFrame(a.get("inv_prel") or [], columns=["t0", "symbol", "ori"])
            ev = ev.groupby(["t0", "symbol"], as_index=False)["ori"].max() if len(ev) else ev
            pr = g.merge(ev, on=["t0", "symbol"], how="left")
            lung = pr[pr["ori"].fillna(0) > 0]
            x["prelungiri"] = {"total": int(a.get("inv_prel_n", 0) or 0), "pozitii": int(len(lung)),
                               "prelungite": _stat(lung["pb"].to_numpy(float)),
                               "neprelungite": _stat(pr.loc[pr["ori"].fillna(0) == 0, "pb"].to_numpy(float))}
        out["brate"][sid] = x
    return out
