"""[LAB] M12 (b): brațul „Rețea de levier” cu cont propriu (Cosmin, 10.12 08:28: „neuroni care să știe ce levier să
aplice”; propunerea [AI] din 10.12 09:30, pasul (a) e umbra din `levier.py`).

Trei brațe „oglindă”, fiecare cu cont virtual de 10.000 USD, pe ACELEAȘI intrări ca brațul „productie” din laborator
(aceeași piață, bară, latură, preț de intrare, stop, ieșire și motiv de ieșire). Diferă doar mărimea:
- `exp_m12_levier`: fracțiunea din capital a sursei × m, unde m e multiplicatorul rețelei de levier pentru (piață, bară,
  latură), calculat la bara deciziei cu modelul salvat (`levier.pkl`, antrenat doar pe rezultate cunoscute înainte);
  m = 0 → intrarea se sare și se numără „sărită de rețea”;
- `exp_m12_fix`: × 1 (controlul: aceeași mecanică, mărimea sursei);
- `exp_m12_aleator`: × m tras la întâmplare din multiplicatoarele ACELEIAȘI bare (aceleași valori, alt loc).
Fără m pentru o intrare (model lipsă, piață neacoperită de scenarii, spread ≥ 1%): toate cele trei folosesc × 1 și o
marchează „fără m”, ca perechea să rămână corectă. Plafoane: riscul pe tranzacție al lui Cosmin (risc_pe_tranzactie_pct),
bugetul zilei și al stopului total, levierul global; nimic din setări nu se schimbă.

Fiecare intrare (inclusiv cele sărite) se scrie în `lab_levier` (append-only). Raportul compară brațele pe aceleași
intrări: net în USD, LONG și SHORT, scăderea maximă, și în unități de risc (R = pnl / risc, din brațul fix):
rețeaua Σ m·R / Σ m față de fix (media R), plus percentila lui Σ m·R între permutările lui m pe aceleași intrări.
Doar laborator: nu schimbă nicio decizie, tranzacție sau limită a contului principal."""
from __future__ import annotations

import pickle
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

H = 3_600_000
BRATE = ("exp_m12_levier", "exp_m12_fix", "exp_m12_aleator")
LEVIER, FIX, ALEATOR = BRATE
SEED = 20261210
PERMUTARI = 500
SCHEMA = """CREATE TABLE IF NOT EXISTS lab_levier (strategie TEXT, ts INTEGER, symbol TEXT, latura INTEGER, m REAL,
  sursa TEXT, notional REAL, risc REAL, motiv TEXT)"""


def asigura(store):
    store.execute(SCHEMA)
    store.execute("CREATE INDEX IF NOT EXISTS ix_lab_levier ON lab_levier(strategie, ts)")


def multiplicatori(db, data_dir, ts_bara: int) -> dict:
    """{(piață, latură): m} pentru toate scenariile barei `ts_bara`, cu modelul salvat al rețelei de levier.
    Aceleași trăsături ca umbra (`levier._date` + `levier.trasaturi`), doar din ce se știa la închiderea barei.
    Fără model sau fără fotografia barei: {}."""
    from . import levier
    f = Path(data_dir) / levier.FISIER
    if not f.exists():
        return {}
    try:
        st = pickle.loads(f.read_bytes())
        net, s2 = st["retea"], st["sigma2"]
    except Exception:
        return {}
    if net is None or s2 is None:
        return {}
    d = levier._date(Path(db), int(ts_bara) + H, zile=2, decizii_pana_la=int(ts_bara))
    if d is None or d.empty:
        return {}
    d = d[d["ts"].astype(np.int64) == int(ts_bara)]
    if d.empty:
        return {}
    X, _r, _ts, sym, lat, _n, _k, _e = levier.trasaturi(d)
    if not len(X) or net.W.shape[0] != X.shape[1]:
        return {}
    m = levier.multiplicator(net.prezice(X), s2)
    return {(str(s), int(l)): float(v) for s, l, v in zip(sym, lat, m)}


def trage_aleator(valori, ts: int, sym: str, side: int) -> float:
    """Controlul aleator: un m din multiplicatoarele aceleiași bare, ales cu o sămânță fixă (bară, piață, latură)."""
    v = np.sort(np.asarray(list(valori), dtype=float))
    if not len(v):
        return 1.0
    rng = np.random.default_rng(SEED + int(ts) // H + zlib.crc32(f"{sym}|{int(side)}".encode()) % 1_000_003)
    return float(rng.choice(v))


def inregistreaza(store, sid, ts, sym, side, m, sursa, notional, risc, motiv):
    store.execute("INSERT INTO lab_levier VALUES (?,?,?,?,?,?,?,?,?)",
                  (str(sid), int(ts), str(sym), int(side), float(m), str(sursa), float(notional), float(risc), str(motiv)))


def _r(x, nd=2):
    try:
        x = float(x)
        return round(x, nd) if np.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def _medie_se_bara(x: np.ndarray, bara: np.ndarray) -> tuple:
    """Media pe intrare și eroarea standard grupată pe bară (intrările aceleiași bare nu sunt independente)."""
    if not len(x):
        return None, None
    mu = float(np.mean(x))
    g = pd.Series(x - mu).groupby(bara).sum().to_numpy()
    se = float(np.sqrt(np.sum(g ** 2)) / len(x)) if len(g) >= 2 else None
    return mu, se


def _r_stat(m, R) -> dict:
    m, R = np.asarray(m, float), np.asarray(R, float)
    if not len(R):
        return {"n": 0}
    return {"n": int(len(R)), "intra_pct": _r((m > 0).mean() * 100, 1), "m_mediu": _r(m.mean(), 3),
            "fix_r": _r(R.mean(), 4),
            "retea_r": _r(np.sum(m * R) / np.sum(m), 4) if np.sum(m) > 0 else 0.0,
            "retea_suma_r": _r(np.sum(m * R), 3), "fix_suma_r": _r(np.sum(R), 3)}


def raport(store, state: dict) -> dict:
    """Raportul M12 (b): fiecare braț oglindă și perechea „rețea față de fix / aleator” pe aceleași intrări."""
    try:
        L = store.df("SELECT strategie, ts, symbol, latura, m, sursa, notional, risc, motiv FROM lab_levier")
    except Exception:
        return {}
    q = ",".join("?" * len(BRATE))
    T = store.df(f"SELECT strategie, symbol, side, t0, t1, ret, pnl, motiv FROM lab_tranzactii WHERE strategie IN ({q})",
                 BRATE)
    out = {"brate": {}, "pereche": None, "aleator": None}
    for sid in BRATE:
        a = state.get(sid) or {}
        l, g = L[L["strategie"] == sid], T[T["strategie"] == sid]
        lo, sh = g[g["side"] > 0], g[g["side"] < 0]
        out["brate"][sid] = {
            "intrari": int(len(l)), "deschise": len(a.get("pos") or {}), "inchise": int(len(g)),
            "sarite_retea": int((l["motiv"] == "m0").sum()), "sarite_risc": int((l["motiv"] == "risc").sum()),
            "sarite_pauza": int((l["motiv"] == "pauza").sum()), "fara_m": int((l["sursa"] == "fără m").sum()),
            "m_mediu": _r(l["m"].mean(), 3) if len(l) else None,
            "pnl_usd": _r(g["pnl"].sum()), "long_n": int(len(lo)), "long_pnl": _r(lo["pnl"].sum()),
            "short_n": int(len(sh)), "short_pnl": _r(sh["pnl"].sum()),
            "scadere_max_orara_pct": _r(float(a.get("mdd_orar", 0.0)) * 100),
            "pb_tranzactie": _r(g["ret"].mean() * 1e4, 1) if len(g) else None}
    # perechea: intrările închise în brațul fix (riscul lui = 1 R), cu m-ul rețelei la aceeași intrare
    k = ["symbol", "side", "t0"]
    lf = L[(L["strategie"] == FIX) & (L["motiv"] == "deschisa")].rename(columns={"latura": "side", "ts": "t0"})
    f = T[T["strategie"] == FIX].merge(lf[k + ["risc"]], on=k, how="inner")
    if f.empty:
        return out
    f = f[f["risc"] > 0]
    f["R"] = f["pnl"] / f["risc"]
    for sid, nume in ((LEVIER, "pereche"), (ALEATOR, "aleator")):
        ls = L[L["strategie"] == sid].rename(columns={"latura": "side", "ts": "t0"})[k + ["m", "sursa"]]
        ts_ = T[T["strategie"] == sid][k + ["pnl"]].rename(columns={"pnl": "pnl_b"})
        p = f.merge(ls, on=k, how="inner").merge(ts_, on=k, how="left")
        # o intrare sărită (m = 0) are rezultatul 0; una încă deschisă în braț nu intră în comparație
        p["pnl_b"] = np.where(p["m"] <= 0, 0.0, p["pnl_b"])
        p = p[np.isfinite(p["pnl_b"].astype(float))]
        if p.empty:
            continue
        d = (p["pnl_b"] - p["pnl"]).to_numpy(float)
        mu, se = _medie_se_bara(d, p["t0"].to_numpy())
        cu_m = p[p["sursa"] != "fără m"]
        r = {"intrari_comune": int(len(p)), "cu_m": int(len(cu_m)),
             "dif_usd": _r(d.sum()), "dif_pe_intrare_usd": _r(mu, 3), "dif_se_usd": _r(se, 3),
             "dif_t": _r(mu / se, 2) if se else None,
             "toate": _r_stat(cu_m["m"], cu_m["R"]),
             "long": _r_stat(cu_m.loc[cu_m["side"] > 0, "m"], cu_m.loc[cu_m["side"] > 0, "R"]),
             "short": _r_stat(cu_m.loc[cu_m["side"] < 0, "m"], cu_m.loc[cu_m["side"] < 0, "R"])}
        if len(cu_m) >= 5:
            m, R = cu_m["m"].to_numpy(float), cu_m["R"].to_numpy(float)
            rng = np.random.default_rng(SEED)
            sim = np.array([np.sum(rng.permutation(m) * R) for _ in range(PERMUTARI)])
            r["percentila_permutari"] = _r((sim < np.sum(m * R)).mean() * 100, 1)
        out[nume] = r
    return out
