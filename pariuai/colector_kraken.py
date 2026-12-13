"""Mandatul 18 §7.1 — colectorul incremental de date publice Kraken Futures (fără autentificare, fără ordine).

Pentru fiecare contract din `CONTRACTE` păstrează local, în `date/kraken/` (în afara bazei SQLite, ca să nu țină lacătul):
- `<contract>_mark_1h.csv`  — închiderile orare ale prețului mark (`/api/charts/v1/mark/<c>/1h`);
- `<contract>_trade_1h.csv` — OHLCV orar din tranzacții (`/api/charts/v1/trade/<c>/1h`);
- `<contract>_funding.csv`  — ratele de finanțare efective (`/derivatives/api/v4/historicalfundingrates?symbol=<c>`);
și un manifest `<contract>_<serie>.json` cu ultimul interval ÎNCHIS, numărul de rânduri, golurile, amprenta SHA-256 și cererile.

Reguli: paginare cu verificarea cursorului (un cursor care nu avansează oprește colectarea), reluare din ultimul interval închis
(bara curentă, încă deschisă, nu se scrie), deduplicare pe timp, controlul golurilor (orele lipsă se numără și se listează, nu se
completează). Unitățile rămân cele ale furnizorului. Nu se transferă date între burse."""
from __future__ import annotations

import csv
import hashlib
import json
import time
import urllib.request
from pathlib import Path

CONTRACTE = ("PF_XBTUSD", "PF_ETHUSD", "PF_SOLUSD", "PF_XRPUSD", "PF_DOGEUSD", "PF_ADAUSD")
BAZA = "https://futures.kraken.com"
START_IMPLICIT = 1767225600            # 1 ianuarie 2026 00:00 UTC
H = 3600


def _get(url: str):
    for i in range(4):
        try:
            with urllib.request.urlopen(url, timeout=25) as r:
                return json.load(r)
        except Exception:  # noqa: BLE001
            if i >= 3:
                raise
            time.sleep(2 ** i)


def _citeste(f: Path) -> dict:
    if not f.exists():
        return {}
    with f.open(encoding="utf-8") as fh:
        r = csv.reader(fh)
        cap = next(r, None)
        return {int(x[0]): x[1:] for x in r if x}, cap


def _scrie(f: Path, cap, rows: dict):
    tmp = f.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(cap)
        for k in sorted(rows):
            w.writerow([k] + list(rows[k]))
    tmp.replace(f)


def _manifest(f: Path, rows: dict, cereri: list, pas_s: int | None):
    ts = sorted(rows)
    goluri = []
    if pas_s and len(ts) > 1:
        for a, b in zip(ts, ts[1:]):
            if b - a > pas_s:
                goluri.append([a + pas_s, b - pas_s, (b - a) // pas_s - 1])
    m = {"n": len(rows), "primul": ts[0] if ts else None, "ultimul_inchis": ts[-1] if ts else None,
         "goluri": goluri[-50:], "ore_lipsa": int(sum(g[2] for g in goluri)), "sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
         "actualizat": int(time.time()), "cereri_ultima_rulare": cereri[-20:]}
    f.with_suffix(".json").write_text(json.dumps(m, indent=1), encoding="utf-8")
    return m


def colecteaza_grafic(folder: Path, contract: str, tip: str, acum_s: int | None = None, get=_get) -> dict:
    """tip: „mark” (numai închiderea) sau „trade” (OHLCV). Reia din ultima bară închisă; nu scrie bara curentă."""
    acum_s = int(acum_s or time.time())
    capat = acum_s // H * H                        # deschiderea barei curente (încă deschisă): exclusă
    f = folder / f"{contract}_{tip}_1h.csv"
    vechi = _citeste(f)
    rows = vechi[0] if vechi else {}
    cap = ["bar_open_epoch_s", "close"] if tip == "mark" else ["bar_open_epoch_s", "open", "high", "low", "close", "volume"]
    t = (max(rows) + H) if rows else START_IMPLICIT
    cereri = []
    while t < capat:
        url = f"{BAZA}/api/charts/v1/{tip}/{contract}/1h?from={t}&to={capat}"
        d = get(url)
        bare = d.get("candles") or []
        if not bare:
            break
        noi = 0
        for c in bare:
            ts = int(c["time"]) // 1000
            if ts % H or ts >= capat or ts < START_IMPLICIT:
                continue
            val = [c["close"]] if tip == "mark" else [c["open"], c["high"], c["low"], c["close"], c.get("volume", "")]
            if ts not in rows:
                noi += 1
            rows[ts] = val
        cursor = max(int(c["time"]) // 1000 for c in bare) + H
        cereri.append({"url": url, "n": len(bare), "noi": noi, "urmator": cursor})
        if cursor <= t:
            raise ValueError(f"cursor blocat la {t} ({contract} {tip})")
        t = cursor
        if not d.get("more_candles"):
            break
        time.sleep(0.25)
    if rows:
        _scrie(f, cap, rows)
        return _manifest(f, rows, cereri, H)
    return {"n": 0}


def colecteaza_finantare(folder: Path, contract: str, get=_get) -> dict:
    f = folder / f"{contract}_funding.csv"
    vechi = _citeste(f)
    rows = vechi[0] if vechi else {}
    url = f"{BAZA}/derivatives/api/v4/historicalfundingrates?symbol={contract}"
    d = get(url)
    from datetime import datetime
    for r in d.get("rates") or []:
        try:
            ts = int(datetime.fromisoformat(str(r["timestamp"]).replace("Z", "+00:00")).timestamp())
        except Exception:  # noqa: BLE001
            continue
        rows[ts] = [r.get("fundingRate"), r.get("relativeFundingRate")]
    if rows:
        _scrie(f, ["epoch_s", "funding_rate", "relative_funding_rate"], rows)
        return _manifest(f, rows, [{"url": url, "n": len(d.get("rates") or [])}], None)
    return {"n": 0}


def ruleaza(folder: Path, contracte=CONTRACTE, get=_get) -> dict:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = {}
    for c in contracte:
        out[c] = {}
        for tip in ("mark", "trade"):
            try:
                m = colecteaza_grafic(folder, c, tip, get=get)
                out[c][tip] = {k: m.get(k) for k in ("n", "ultimul_inchis", "ore_lipsa")}
            except Exception as e:  # noqa: BLE001
                out[c][tip] = {"eroare": str(e)[:200]}
        try:
            m = colecteaza_finantare(folder, c, get=get)
            out[c]["funding"] = {k: m.get(k) for k in ("n", "ultimul_inchis")}
        except Exception as e:  # noqa: BLE001
            out[c]["funding"] = {"eroare": str(e)[:200]}
    (folder / "colector_ultima_rulare.json").write_text(json.dumps({"ts": int(time.time()), "rezultat": out}, indent=1), encoding="utf-8")
    return out
