"""Mandatul 12 §2 (sesiunea principală, 11.12.2026): registrul surselor autorizate — preț (lumânări orare), bid/ask, volum,
funding, știri și calendare — cu acoperirea și întârzierea pe instrument / sursă, publicarea separată de prima recepție și
distincția între o sursă LINIȘTITĂ (citire reușită recentă, fără elemente noi) și una CĂZUTĂ (nicio citire reușită în 6 h).
Plus alternativele validate când un model lipsește (Qwen → reperul pe reguli; placa GPU → procesorul) și randamentul
lucrărilor executantului pe calculator. Numai citire; fiecare cifră are tabelul din care vine.

Notă statistică (repetată pentru cititor): mii de evaluări în aceeași zi nu fac mii de zile independente — examenele
folosesc bootstrap pe ZILE calendaristice."""
from __future__ import annotations

import json
import time
from pathlib import Path

H = 3_600_000
ZI = 24 * H
CAZUT_DUPA = 6 * H


def _t(con, n):
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (n,)).fetchone() is not None


def _med(v):
    v = sorted(x for x in v if x is not None)
    return v[len(v) // 2] if v else None


def registru(con, acum: int | None = None, rad: Path | None = None) -> dict:
    acum = int(acum if acum is not None else time.time() * 1000)
    out = {"as_of": acum, "surse": [], "instrumente": {}, "alternative": {}, "lucrari": {}}
    listate = set()
    if _t(con, "lab_scenarii_decizie"):
        u = con.execute("SELECT MAX(ts) FROM lab_scenarii_decizie").fetchone()[0]
        listate = {r[0] for r in con.execute("SELECT symbol FROM lab_scenarii_decizie WHERE ts = ?", (u,))} if u else set()
    for cheie, tab, col_ts, autor in (("pret_lumanari_1h", "candles", "ts", "Kraken Futures (OHLCV public)"),
                                      ("bid_ask", "spread_istoric", "ts", "Kraken analytics „spreads” (public)"),
                                      ("instantaneu_piata_volum", "inregistrari", "ts", "Kraken Futures tickers (public)"),
                                      ("funding", "funding", "ts", "Kraken Futures funding (public)")):
        if not _t(con, tab):
            out["surse"].append({"sursa": cheie, "autorizata": autor, "stare": "absentă", "tabel": tab})
            continue
        ult = {s: int(t) for s, t in con.execute(f"SELECT symbol, MAX({col_ts}) FROM {tab} WHERE {col_ts} >= ? GROUP BY symbol", (acum - 7 * ZI,))}
        baza = listate or set(ult)
        acop = [s for s in baza if s in ult and acum - ult[s] <= 2 * H + (8 * H if tab == "funding" else 0)]
        intarz = [acum - ult[s] for s in baza if s in ult]
        out["surse"].append({"sursa": cheie, "autorizata": autor, "tabel": tab, "instrumente_listate": len(baza), "acoperite_proaspat": len(acop),
                             "acoperire": round(len(acop) / len(baza), 4) if baza else None, "intarziere_mediana_min": round(_med(intarz) / 60000, 1) if intarz else None,
                             "fara_date_7z": sorted(baza - set(ult))[:20],
                             "stare": "vie" if acop else "căzută"})
        out["instrumente"][cheie] = {s: round((acum - ult[s]) / 60000, 1) for s in sorted(baza) if s in ult}
    # știrile: pe sursă — încercări, reușite, publicare vs prima recepție, liniștită vs căzută
    if _t(con, "surse_stiri"):
        lat = {}
        if _t(con, "news"):
            for s, pub, rec in con.execute("SELECT source, ts, COALESCE(received_ts, avail_ts) FROM news WHERE COALESCE(received_ts, ts) >= ?", (acum - ZI,)):
                if pub and rec and rec >= pub:
                    lat.setdefault(s, []).append(rec - pub)
        for k, s, cer, reu, ui, ur, http, err, itemi, nou, ms in con.execute(
                "SELECT cheie, sursa, cereri, reusite, ultima_incercare, ultima_reusita, http, eroare, itemi, cea_mai_noua_pub, ms FROM surse_stiri"):
            if ur is None or acum - int(ur) > CAZUT_DUPA:
                stare = "căzută"
            elif nou is None or acum - int(nou) > 6 * H:
                stare = "liniștită (citire reușită, nimic nou)"
            else:
                stare = "vie"
            L = lat.get(s, [])
            out["surse"].append({"sursa": f"stiri:{k}", "autorizata": s, "tabel": "surse_stiri / news", "cereri": cer, "reusite": reu,
                                 "ultima_reusita": ur, "ultima_incercare": ui, "http": http, "eroare": (str(err)[:120] if err else None),
                                 "elemente_ultima_citire": itemi, "cea_mai_noua_publicare": nou, "stare": stare,
                                 "publicare_la_receptie_mediana_min": round(_med(L) / 60000, 1) if L else None, "stiri_24h": len(L)})
    out["surse"].append({"sursa": "calendare_economice", "autorizata": None, "stare": "neconectată",
                         "motiv": "nicio sursă de calendar autorizată și gratuită nu e integrată; fără serviciu plătit (regula proprietarului)"})
    # alternativele validate
    q = None
    if _t(con, "gen_candidati"):
        q = con.execute("SELECT stare, motiv FROM gen_candidati WHERE cand_id = 'G1-STI-QWEN'").fetchone()
    out["alternative"]["qwen"] = {"stare": q[0] if q else "neînregistrat", "motiv": q[1] if q else None,
                                  "alternativa_folosita": "reperul pe reguli (stiri_stare) — validat în testele generației",
                                  "impact": "aportul Qwen = zero, înregistrat explicit; specialistul de știri emite cu reperul"}
    if rad is not None:
        kp = Path(rad) / "servicii" / "kronos.db"
        if kp.exists():
            import sqlite3
            try:
                k = sqlite3.connect(f"file:{kp.as_posix()}?mode=ro", uri=True, timeout=10)
                cur = k.execute("SELECT * FROM puls ORDER BY ts_sursa DESC LIMIT 1")
                cols = [c[0] for c in cur.description]
                p = cur.fetchone()
                k.close()
                out["alternative"]["kronos"] = dict(zip(cols, p)) if p else {"stare": "fără puls"}
            except Exception as e:                       # noqa: BLE001
                out["alternative"]["kronos"] = {"stare": f"necitibil: {e}"}
        else:
            out["alternative"]["kronos"] = {"stare": "serviciul nu a scris încă", "alternativa": "calea veche din proces, pe procesor, plafonată la 30"}
        g = Path(rad) / "lucrari" / "gata"
        per = {}
        for f in sorted(g.glob("*.json"))[-300:] if g.exists() else []:
            try:
                j = json.loads(f.read_text(encoding="utf-8"))
            except Exception:                            # noqa: BLE001
                continue
            r = j.get("resursa") or "cpu"
            x = per.setdefault(r, {"lucrari": 0, "minute": 0.0, "esuate": 0})
            x["lucrari"] += 1
            x["minute"] += float(j.get("durata_min") or 0)
            x["esuate"] += int(j.get("cod") not in (0, None))
        out["lucrari"] = {k: {**v, "minute_medii": round(v["minute"] / v["lucrari"], 2)} for k, v in per.items()}
    out["rezumat"] = {"vii": sum(1 for s in out["surse"] if s["stare"] == "vie"), "linistite": sum(1 for s in out["surse"] if s["stare"].startswith("liniștită")),
                      "cazute": sum(1 for s in out["surse"] if s["stare"] == "căzută"), "absente": sum(1 for s in out["surse"] if s["stare"] in ("absentă", "neconectată")),
                      "nota_zile": "mii de evaluări în aceeași zi ≠ mii de zile independente (examenele: bootstrap pe zile)"}
    return out
