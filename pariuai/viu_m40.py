"""[M40] „Rețeaua vie” — datele pentru vederea animată: cum circulă informația de la surse, prin rețelele neuronale și voci,
până la decizie și la pozițiile deschise, plus graficele pozițiilor (intrare, stop, țintă, rezultat în USD).

Numai citire (conexiune SQLite mode=ro și fișierele rețelelor citite de vizual_monitor). Nu trimite ordine, nu schimbă nimic.
Tot ce se desenează vine din date măsurate: importanța intrărilor, numărul de neuroni, semnalele vocilor la ultima bară,
pozițiile din registru. Unde lipsește ceva, câmpul lipsește și vederea spune ce lipsește — fără valori decorative.
"""
from __future__ import annotations

import sqlite3
import time
from contextlib import closing
from pathlib import Path

FAMILII = (("pret", "Mișcarea prețului", ("randament",)),
           ("volatilitate", "Volatilitate", ("volatilitate",)),
           ("volum", "Volum și lichiditate", ("volum", "moart")),
           ("piata", "Piața întreagă", ("piața pe", "dispersia")),
           ("ora", "Ora din zi", ("ora (",)))
VOCI = {"trend": "Trend", "revenire": "Revenire", "relatii": "Relații", "stiri": "Știri", "maestri": "Maeștri", "ml": "Model complet",
        "istoric": "Istoric", "kronos": "Kronos", "retea": "Rețea neuronală"}
MAX_POZITII_DESENATE = 8
_cache: dict = {"t": 0.0, "d": None}


def _ro(path):
    con = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True, timeout=4)
    con.execute("PRAGMA query_only=ON")
    return con


def familie(nume_intrare: str) -> str:
    n = (nume_intrare or "").lower()
    for cheie, _titlu, semne in FAMILII:
        if any(s in n for s in semne):
            return cheie
    return "pret"


def retele(date_retea: dict) -> list:
    out = []
    for nume, r in (date_retea.get("retele") or {}).items():
        if r.get("eroare") or not r.get("intrari"):
            out.append({"id": nume, "eroare": r.get("eroare") or "rețeaua nu are încă intrări"})
            continue
        fam = {k: 0.0 for k, _t, _s in FAMILII}
        for n, imp in zip(r["intrari"], r.get("importanta") or []):
            fam[familie(n)] += float(imp)
        ist = r.get("istoric") or []
        u = ist[-1] if ist else {}
        out.append({"id": nume, "orizont": r.get("orizont"), "neuroni": int(r.get("neuroni") or 0), "incercari": int(r.get("incercari") or 0),
                    "familii": {k: round(v, 4) for k, v in fam.items()},
                    "ic_validare": u.get("ic_validare"), "ic_live": u.get("ic_live"), "ultima_incercare": u.get("ts"),
                    "acceptata": bool(u.get("acceptat")) if u else None,
                    "neuroni_fara_efect": (r.get("diagnostic") or {}).get("neuroni_fara_efect")})
    return out


def voci(con) -> dict:
    r = con.execute("SELECT id, ts FROM predictions ORDER BY id DESC LIMIT 1").fetchone()
    if not r:
        return {"ts": None, "lista": []}
    ultim, ts = int(r[0]), int(r[1])
    randuri = con.execute("SELECT voice, COUNT(*), SUM(signal > 0), SUM(signal < 0), AVG(ABS(signal)) FROM predictions "
                          "WHERE id > ? AND ts = ? GROUP BY voice", (ultim - 8000, ts)).fetchall()
    lista, ans = [], None
    for v, n, sus, jos, putere in randuri:
        d = {"id": v, "nume": VOCI.get(v, str(v).capitalize()), "piete": int(n or 0), "sus": int(sus or 0), "jos": int(jos or 0),
             "putere": round(float(putere or 0.0), 4)}
        if v == "ansamblu":
            ans = d
        else:
            lista.append(d)
    lista.sort(key=lambda x: -x["piete"])
    return {"ts": ts / 1000, "lista": lista, "ansamblu": ans}


def pozitii(con, acum_ms: int) -> dict:
    randuri = con.execute("SELECT id, symbol, side, size, leverage, entry_ts, entry, stop, target FROM trades "
                          "WHERE exit_ts IS NULL AND mode = 'simulare' AND entry > 0 AND size > 0").fetchall()
    are_1m = bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='candles_1m'").fetchone())
    toate = []
    for tid, sym, side, size, lev, ets, intr, stop, tinta in randuri:
        s = 1 if str(side).lower() in ("long", "buy") else -1
        pret = None
        if are_1m:
            q = con.execute("SELECT c FROM candles_1m WHERE symbol = ? AND ts > ? ORDER BY ts DESC LIMIT 1", (sym, acum_ms - 1_800_000)).fetchone()
            pret = float(q[0]) if q and q[0] else None
        if pret is None:
            q = con.execute("SELECT c FROM candles WHERE symbol = ? ORDER BY ts DESC LIMIT 1", (sym,)).fetchone()
            pret = float(q[0]) if q and q[0] else None
        usd = float(size) * float(intr)
        pnl = s * float(size) * (pret - float(intr)) if pret else None
        toate.append({"id": tid, "simbol": sym, "sens": s, "intrare": float(intr), "stop": float(stop) if stop else None,
                      "tinta": float(tinta) if tinta else None, "pret": pret, "usd": round(usd, 2), "levier": lev,
                      "pnl_usd": round(pnl, 2) if pnl is not None else None,
                      "pnl_pct": round(100 * s * (pret / float(intr) - 1), 2) if pret else None, "de_la": int(ets) / 1000 if ets else None})
    toate.sort(key=lambda p: -p["usd"])
    for p in toate[:MAX_POZITII_DESENATE]:
        bare = []
        de_la = int((p["de_la"] or 0) * 1000)
        if are_1m:
            bare = con.execute("SELECT ts, o, h, l, c FROM candles_1m WHERE symbol = ? AND ts >= ? ORDER BY ts DESC LIMIT 180",
                               (p["simbol"], max(de_la - 3_600_000, acum_ms - 6 * 3_600_000))).fetchall()[::-1]
            p["bara"] = "1 minut"
        if len(bare) < 20:
            bare = con.execute("SELECT ts, o, h, l, c FROM candles WHERE symbol = ? ORDER BY ts DESC LIMIT 96", (p["simbol"],)).fetchall()[::-1]
            p["bara"] = "1 oră"
        p["bare"] = [[int(t) // 1000, o or c, h or c, l or c, c] for t, o, h, l, c in bare if c]
    cu_pret = [p for p in toate if p["pnl_usd"] is not None]
    return {"lista": [{k: v for k, v in p.items() if k != "bare"} for p in toate], "desenate": toate[:MAX_POZITII_DESENATE],
            "total": {"pozitii": len(toate), "long": sum(p["sens"] > 0 for p in toate), "short": sum(p["sens"] < 0 for p in toate),
                      "expunere_usd": round(sum(p["usd"] for p in toate), 2), "pnl_usd": round(sum(p["pnl_usd"] for p in cu_pret), 2),
                      "fara_pret": len(toate) - len(cu_pret)}}


def raspuns(store_path, data_dir, date_retea: dict | None = None, acum_ms: int | None = None) -> dict:
    """Un singur răspuns pentru vedere; ținut 15 s."""
    if _cache["d"] is not None and time.time() - _cache["t"] < 15 and acum_ms is None:
        return _cache["d"]
    acum = int(time.time() * 1000) if acum_ms is None else int(acum_ms)
    out = {"calculat_la": acum / 1000, "familii": [{"id": k, "nume": t} for k, t, _s in FAMILII], "lipsuri": []}
    try:
        if date_retea is None:
            from . import vizual_monitor
            date_retea = vizual_monitor.retea(Path(data_dir), Path(store_path))
        out["retele"] = retele(date_retea)
    except Exception as ex:  # noqa: BLE001
        out["retele"] = []
        out["lipsuri"].append(f"rețelele neuronale: {str(ex)[:120]}")
    try:
        with closing(_ro(store_path)) as con:
            try:
                out["voci"] = voci(con)
            except Exception as ex:  # noqa: BLE001
                out["voci"] = {"ts": None, "lista": []}
                out["lipsuri"].append(f"vocile: {str(ex)[:120]}")
            try:
                out["pozitii"] = pozitii(con, acum)
            except Exception as ex:  # noqa: BLE001
                out["pozitii"] = {"lista": [], "desenate": [], "total": {"pozitii": 0, "long": 0, "short": 0, "expunere_usd": 0.0, "pnl_usd": 0.0, "fara_pret": 0}}
                out["lipsuri"].append(f"pozițiile: {str(ex)[:120]}")
    except Exception as ex:  # noqa: BLE001
        out["lipsuri"].append(f"baza de date: {str(ex)[:120]}")
    if acum_ms is None:
        _cache.update(t=time.time(), d=out)
    return out
