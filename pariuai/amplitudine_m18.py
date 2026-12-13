"""Mandatul 18 §4 — modelul de amplitudine, în umbră (influență ZERO asupra oricărei decizii).

Estimează probabilitatea ca prețul să se miște cu peste 39 pb în ORICARE sens în următoarele 6 ore, pe cele șase contracte ale
prototipului (BTC, ETH, SOL, XRP, DOGE, ADA), la orele 00 / 06 / 12 / 18 UTC, strict după închiderea barei. Coeficienții sunt
cei din pachetul M18 (regresie logistică normalizată, antrenată pe ianuarie–august 2026 cu prețuri mark Kraken Futures),
fixați prin amprenta SHA-256; nu se reantrenează aici (pragul de 39 pb nu se schimbă fără reetichetare și reantrenare).

Diferența față de prototip: aici intră închiderile lumânărilor de tranzacționare ale aplicației, nu prețul mark; seria trebuie
să fie completă și sincronizată (169 de închideri orare comune) — altfel scorul e refuzat, nu completat. Fiecare scor se
maturizează după 6 h din aceleași lumânări: |ln(c6 / c0)| > 39 pb. Raportul: scorul Brier al modelului față de rata constantă,
rata pe grupe, eroarea de calibrare. Niciun coeficient nu spune LONG sau SHORT și nimic de aici nu ajunge la ordine."""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

import pandas as pd

FISIER = Path(__file__).resolve().parent / "date_m18" / "model_amplitudine.json"
SHA_ASTEPTAT = "cf71174fd7781f76a3ad09b80663eab357ced5a3faccc27ec66a093a02185be4"
SIMBOL = {"XBT": "BTC/USD:USD", "ETH": "ETH/USD:USD", "SOL": "SOL/USD:USD", "XRP": "XRP/USD:USD", "DOGE": "DOGE/USD:USD", "ADA": "ADA/USD:USD"}
H_MS = 3_600_000
SCHEMA = """
CREATE TABLE IF NOT EXISTS m18_amplitudine (ts_decizie INTEGER, simbol TEXT, p REAL, grupa TEXT, c0 REAL, model_sha TEXT,
  c6 REAL, miscare_pb REAL, peste_prag INTEGER, maturizat_la INTEGER, PRIMARY KEY (ts_decizie, simbol)) WITHOUT ROWID;
"""
_M = None


def model() -> dict:
    global _M
    if _M is None:
        b = FISIER.read_bytes()
        sha = hashlib.sha256(b).hexdigest()
        if sha != SHA_ASTEPTAT:
            raise ValueError(f"amprenta modelului de amplitudine diferă ({sha[:12]})")
        _M = dict(json.loads(b.decode("utf-8")), sha=sha)
    return _M


def scor(inchideri: dict, t_s: int) -> dict:
    """`inchideri` = {"XBT": {epoch_s_închidere: preț}, ...}; `t_s` = ora deciziei (închiderea barei), multiplu de 6 h UTC."""
    m = model()
    if t_s % 21600:
        raise ValueError("decizie permisă numai la 00 / 06 / 12 / 18 UTC")
    vol = {}
    for s in m["symbols"]:
        try:
            seq = [float(inchideri[s][t_s - i * 3600]) for i in range(168, -1, -1)]
        except (KeyError, TypeError, ValueError) as e:
            raise ValueError("istoric incomplet sau nesincronizat " + s) from e
        if not all(math.isfinite(x) and x > 0 for x in seq):
            raise ValueError("preț invalid " + s)
        r = [math.log(b) - math.log(a) for a, b in zip(seq, seq[1:])]
        vol[s] = {k: math.log(1e-10 + math.sqrt(sum(v * v for v in r[-k:]) / k)) for k in (6, 24, 168)}
    ora = datetime.fromtimestamp(t_s, timezone.utc)
    out = {}
    for s in m["symbols"]:
        x = {f"log_vol{k}": vol[s][k] for k in (6, 24, 168)}
        x.update(log_vol_btc24=vol["XBT"][24], log_vol_cos24=median(q[24] for q in vol.values()), weekend=int(ora.weekday() >= 5))
        x.update({f"ora{h}": int(ora.hour == h) for h in (6, 12, 18)})
        x.update({"activ_" + a: int(a == s) for a in m["symbols"]})
        v = m["intercept"] + sum(m["coef"][i] * (x[f] - m["mean"][i]) / m["scale"][i] for i, f in enumerate(m["features"]))
        p = 1 / (1 + math.exp(-max(-60, min(60, v))))
        out[s] = {"p": p, "grupa": "ridicat" if p >= m["q75_train"] else "redus" if p <= m["q25_train"] else "mediu"}
    return out


def pas(con, candles: pd.DataFrame, bara_ts: int, bar_ms: int = H_MS) -> dict:
    """Pe bara închisă: scorează (dacă închiderea cade la 00/06/12/18 UTC) și maturizează scorurile vechi. Numai jurnal."""
    con.executescript(SCHEMA)
    out = {"scorate": 0, "maturizate": 0}
    if bar_ms != H_MS or candles is None or not len(candles):
        return out
    m = model()
    inv = {v: k for k, v in SIMBOL.items()}
    C = candles[candles["symbol"].isin(list(inv))][["symbol", "ts", "c"]]
    inch = {inv[s]: {int(t) // 1000 + 3600: float(c) for t, c in zip(g["ts"], g["c"])} for s, g in C.groupby("symbol")}
    t_s = int(bara_ts) // 1000 + 3600                      # ora închiderii barei
    if t_s % 21600 == 0 and len(inch) == len(SIMBOL):
        try:
            sc = scor(inch, t_s)
            for k, v in sc.items():
                con.execute("INSERT OR IGNORE INTO m18_amplitudine (ts_decizie, simbol, p, grupa, c0, model_sha) VALUES (?,?,?,?,?,?)",
                            (t_s * 1000, SIMBOL[k], v["p"], v["grupa"], inch[k][t_s], m["sha"][:12]))
            out["scorate"] = len(sc)
        except ValueError as e:
            out["refuz"] = str(e)
    # maturizarea: prețul de la +6 h din aceleași lumânări
    for ts_d, sym, c0 in con.execute("SELECT ts_decizie, simbol, c0 FROM m18_amplitudine WHERE maturizat_la IS NULL").fetchall():
        k = inv.get(sym)
        c6 = (inch.get(k) or {}).get(int(ts_d) // 1000 + 6 * 3600)
        if c6:
            mv = abs(math.log(float(c6) / float(c0))) * 1e4
            con.execute("UPDATE m18_amplitudine SET c6 = ?, miscare_pb = ?, peste_prag = ?, maturizat_la = ? WHERE ts_decizie = ? AND simbol = ?",
                        (float(c6), mv, int(mv > m["target_pb"]), int(bara_ts), int(ts_d), sym))
            out["maturizate"] += 1
    con.commit()
    return out


def raport(con) -> dict:
    try:
        X = pd.read_sql("SELECT * FROM m18_amplitudine", con)
    except Exception:  # noqa: BLE001
        return {"stare": "încă niciun scor"}
    m = model()
    o = {"model_sha": m["sha"][:12], "prag_pb": m["target_pb"], "influenta": "zero (numai jurnal)", "scoruri": int(len(X)),
         "nota": "amplitudine în ambele sensuri; nu e rată de câștig și nu alege LONG / SHORT"}
    M = X[X["maturizat_la"].notna()]
    o["maturizate"] = int(len(M))
    if len(M):
        y = M["peste_prag"].astype(float)
        base = float(y.mean())
        o["rata_peste_prag_pct"] = round(base * 100, 1)
        o["brier_model"] = round(float(((M["p"] - y) ** 2).mean()), 4)
        o["brier_rata_constanta_in_esantion"] = round(float(((base - y) ** 2).mean()), 4)
        o["p_mediu_pct"] = round(float(M["p"].mean()) * 100, 1)
        o["eroare_calibrare_pp"] = round((float(M["p"].mean()) - base) * 100, 1)
        o["pe_grupe"] = {g: {"n": int(len(G)), "peste_prag_pct": round(float(G["peste_prag"].mean()) * 100, 1),
                             "miscare_mediana_pb": round(float(G["miscare_pb"].median()), 1)} for g, G in M.groupby("grupa")}
    o["stare"] = "date insuficiente" if o["maturizate"] < 120 else "în observare"
    return o
