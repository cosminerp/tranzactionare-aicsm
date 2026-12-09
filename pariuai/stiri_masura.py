"""Știri: măsurătoarea de bază a culoarului Știri (se urmărește la fiecare rulare, pe aceeași definiție).

Numai citire din memorie.db; nu schimbă nimic. Cifrele:
- știri pe oră (citite în timp real: avail_ts == received_ts), pe ultimele `ore`;
- piețe cu cel puțin o știre în fereastră (fără MACRO) și câte știri macro;
- întârzierea publicare -> citire (minute): mediana, p75, p90; pe fiecare sursă;
- duplicate: știri cu un titlu aproape identic (Jaccard pe cuvinte >= 0,85) în cele 24 h dinainte;
- (din 8.12, rularea 02) titluri văzute în fluxuri și procentul legat de o piață (`stiri_vazute`), pe sursă;
  starea fiecărei surse (`surse_stiri`: cereri, reușite, ultima eroare, ultima publicare);
- (din 8.12, rularea 06) povești independente și procentul de articole care repetă o poveste (stiri_poveste).
"""
import re
import time

import numpy as np


def cuvinte(titlu: str) -> set:
    return set(re.findall(r"[a-z0-9]+", (titlu or "").lower()))


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def duplicate(titluri, ts_ms, prag: float = 0.85, fereastra_ms: int = 24 * 3_600_000) -> np.ndarray:
    """True pentru fiecare știre care repetă (Jaccard >= prag) o știre anterioară din ultimele 24 h.
    `titluri` și `ts_ms` în ordinea timpului."""
    T = [cuvinte(t) for t in titluri]
    ts = np.asarray(ts_ms, dtype=np.int64)
    out = np.zeros(len(T), bool)
    for i in range(len(T)):
        j = i - 1
        while j >= 0 and ts[i] - ts[j] <= fereastra_ms:
            if jaccard(T[i], T[j]) >= prag:
                out[i] = True
                break
            j -= 1
    return out


def masura(store, now_ms: int = None, ore: int = 24) -> dict:
    now_ms = int(now_ms or time.time() * 1000)
    t0 = now_ms - ore * 3_600_000
    d = store.df("SELECT ts, avail_ts, received_ts, title, source, symbols FROM news WHERE avail_ts > ? AND avail_ts <= ? "
                 "ORDER BY avail_ts", (t0, now_ms))
    if d.empty:
        return {**_vazute(store, t0, now_ms), "ore": ore, "stiri": 0, "stiri_pe_ora": 0.0, "piete_cu_stire": 0, "piete": [], "macro": 0,
                "intarziere_min": None, "pe_sursa": {}, "duplicate_pct": 0.0}
    live = d[d["avail_ts"] == d["received_ts"]]
    piete, macro = set(), 0
    for s in d["symbols"].fillna(""):
        parts = [x for x in s.split(",") if x]
        macro += "MACRO" in parts
        piete |= {x for x in parts if x != "MACRO"}
    intarz = (live["received_ts"] - live["ts"]) / 60_000.0
    pe_sursa = {}
    for src, g in live.groupby("source"):
        pe_sursa[str(src)] = {"stiri": int(len(g)),
                              "intarziere_med_min": round(float(((g["received_ts"] - g["ts"]) / 60_000.0).median()), 1)}
    dup = duplicate(d["title"].tolist(), d["avail_ts"].tolist())
    pov = _povesti(store, d, t0, now_ms)
    return {**_vazute(store, t0, now_ms),
        "ore": ore, "stiri": int(len(d)), "stiri_live": int(len(live)),
        "stiri_pe_ora": round(len(live) / ore, 2),
        "piete_cu_stire": len(piete), "piete": sorted(piete), "macro": int(macro),
        "intarziere_min": None if live.empty else {"mediana": round(float(intarz.median()), 1),
                                                   "p75": round(float(intarz.quantile(0.75)), 1),
                                                   "p90": round(float(intarz.quantile(0.90)), 1)},
        "pe_sursa": pe_sursa,
        "duplicate_pct": round(100.0 * float(dup.mean()), 1),
        **pov,
    }


def _povesti(store, d, t0: int, now_ms: int) -> dict:
    """(8.12, rularea 06) Povești independente (stiri_poveste): câte povești în fereastră și câte articole repetă o
    poveste începută mai devreme (inclusiv în cele 24 h dinainte de fereastră)."""
    try:
        from .stiri_poveste import FEREASTRA_MS, povesti
        ctx = store.df("SELECT id, avail_ts, title, symbols FROM news WHERE avail_ts > ? AND avail_ts <= ? "
                       "ORDER BY avail_ts, id", (t0 - FEREASTRA_MS, now_ms))
        p = povesti(ctx["id"].tolist(), ctx["avail_ts"].tolist(), ctx["title"].tolist(), ctx["symbols"].tolist())
        ctx["pov"] = p
        w = ctx[ctx["avail_ts"] > t0]
        if w.empty:
            return {"povesti": 0, "repetari_pct": 0.0, "cea_mai_mare_poveste": 0}
        rep = w["pov"] != w["id"]
        return {"povesti": int(w["pov"].nunique()), "repetari_pct": round(100.0 * float(rep.mean()), 1),
                "cea_mai_mare_poveste": int(w["pov"].value_counts().iloc[0])}
    except Exception:
        return {"povesti": None, "repetari_pct": None, "cea_mai_mare_poveste": None}


def _are_tabel(store, nume: str) -> bool:
    return bool(store.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nume,)))


def _vazute(store, t0: int, now_ms: int) -> dict:
    """Titlurile citite din fluxuri în fereastră (după first_seen): câte, câte legate de o piață, pe sursă;
    plus starea surselor. Gol dacă tabelele nu există încă (versiunile de dinainte de 8.12, rularea 02)."""
    out = {"titluri_vazute": None, "legate_pct": None, "vazute_pe_sursa": {}, "surse": {}}
    if _are_tabel(store, "stiri_vazute"):
        v = store.df("SELECT id, sursa, legata FROM stiri_vazute WHERE first_seen > ? AND first_seen <= ?", (t0, now_ms))
        if not v.empty:
            u = v.groupby("id")["legata"].max()
            out["titluri_vazute"] = int(len(u))
            out["legate_pct"] = round(100.0 * float(u.mean()), 1)
            out["vazute_pe_sursa"] = {str(k): {"titluri": int(len(g)), "legate": int(g["legata"].sum())}
                                      for k, g in v.groupby("sursa")}
    if _are_tabel(store, "surse_stiri"):
        for row in store.query("SELECT cheie, cereri, reusite, eroare, ultima_reusita, cea_mai_noua_pub, ms "
                               "FROM surse_stiri ORDER BY cheie"):
            k, cer, reu, err, ok_ts, pub, ms = row
            out["surse"][k] = {"cereri": cer, "reusite": reu, "eroare": err or "",
                               "ultima_reusita_min": None if not ok_ts else round((now_ms - ok_ts) / 60_000.0, 1),
                               "ultima_publicare_h": None if not pub else round((now_ms - pub) / 3_600_000.0, 1),
                               "ms": ms}
    return out
