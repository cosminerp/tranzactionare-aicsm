"""[AI] Mărimea pozițiilor decisă de AI (Cosmin, 15.12.2026: „tot pe bază de AI vom mări pozițiile … învață, aplică,
multiplică, execută”).

Ce face: un singur factor k (1 … K_MAX) care înmulțește bugetul de risc simultan al portofoliului simulat (M15,
`m15_buget_pct`, 1,2% din capital la k = 1). AI-ul îl mărește singur numai după ce rezultatele închise ale contului
dovedesc un câștig net după costuri, și îl coboară singur când dovada dispare sau contul scade.

Ce NU face: nu schimbă limitele lui Cosmin. Riscul pe tranzacție (risc_pe_tranzactie_pct), levierul global, stopul zilnic
și cel total rămân plafoane aplicate în continuare de coordonator (`limita_ordin`, `notional_disponibil`, `loc_zi`,
`loc_total`). Funcționează doar în simularea locală (profilul M15); nu atinge modul real.

Regula (fixă, scrisă înaintea rezultatelor, fără reglaj retrospectiv):
- R = pnl / riscul inițial (mărime × distanța până la stop), pe tranzacțiile închise din ultimele ZILE zile;
- dovadă = cel puțin N_MIN tranzacții și limita inferioară a intervalului de 95% (medie − 2 × eroarea standard) > 0;
- cu dovadă: k crește cu PAS_CRESTERE pe zi UTC (cel mult o dată pe zi), până la K_MAX;
- media ≤ 0: k revine la 1; între: k rămâne pe loc (se așteaptă date);
- scăderea contului față de vârf ≥ SCADERE_RESET din capital: k = 1 imediat (frâna, verificată la fiecare apel).
Decizia, cifrele și motivul se scriu în `date/marime_ai.json` (și sunt arătate în panou prin /api/marime_ai)."""
from __future__ import annotations

import json
import math
import os
import time
from pathlib import Path

ZILE = 30
N_MIN = 100
K_MAX = 8.0
PAS_CRESTERE = 1.5
SCADERE_RESET = 0.05
FISIER = "marime_ai.json"
VERSIUNE = "marime-ai-1"


def statistica(R: list[float]) -> dict:
    R = [float(x) for x in R if x is not None and math.isfinite(float(x))]
    n = len(R)
    if n == 0:
        return {"n": 0, "medie": None, "se": None, "limita_inf": None}
    m = sum(R) / n
    var = sum((x - m) ** 2 for x in R) / (n - 1) if n > 1 else 0.0
    se = math.sqrt(var / n) if n > 1 else None
    return {"n": n, "medie": m, "se": se, "limita_inf": (m - 2 * se) if se is not None else None}


def decide(st: dict, k_prec: float, zi_prec: str | None, zi: str, scadere: float) -> tuple[float, str, str | None]:
    """Funcție pură: (k nou, motiv, ziua ultimei creșteri)."""
    k_prec = min(K_MAX, max(1.0, float(k_prec or 1.0)))
    if scadere >= SCADERE_RESET:
        return 1.0, f"frână: contul e cu {scadere * 100:.1f}% sub vârf (≥ {SCADERE_RESET * 100:.0f}%) → mărimea de bază", zi_prec
    n, m, lo = st.get("n", 0), st.get("medie"), st.get("limita_inf")
    if n < N_MIN or m is None:
        return k_prec, f"se adună date: {n} din {N_MIN} tranzacții închise în {ZILE} zile", zi_prec
    if m <= 0:
        return 1.0, f"fără câștig dovedit: media {m:+.3f} R pe {n} tranzacții → mărimea de bază", zi_prec
    if lo is not None and lo > 0:
        if zi_prec == zi:
            return k_prec, f"câștig dovedit (limita inferioară {lo:+.3f} R); s-a mărit deja azi", zi_prec
        k = min(K_MAX, k_prec * PAS_CRESTERE)
        return k, f"câștig dovedit pe {n} tranzacții (medie {m:+.3f} R, limita inferioară {lo:+.3f} R) → ×{k:.2f}", zi
    return k_prec, f"media {m:+.3f} R e pozitivă, dar încă nesigură (limita inferioară {lo:+.3f} R) → rămâne ×{k_prec:.2f}", zi_prec


def _citeste(f: Path) -> dict:
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _scrie(f: Path, d: dict):
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, f)


def R_inchise(store, acum_ms: int, mod: str = "simulare") -> list[float]:
    de_la = int(acum_ms) - ZILE * 86_400_000
    rows = store.query("SELECT size, entry, stop, pnl FROM trades WHERE mode = ? AND exit_ts IS NOT NULL AND exit_ts >= ? "
                       "AND pnl IS NOT NULL", (mod, de_la))
    out = []
    for size, entry, stop, pnl in rows:
        try:
            risc = abs(float(size)) * abs(float(entry) - float(stop))
        except Exception:
            continue
        if risc > 0:
            out.append(float(pnl) / risc)
    return out


def factor(engine, data_dir: Path, interval_s: float = 300.0) -> float:
    """k curent, recalculat cel mult o dată la `interval_s` (frâna de scădere: la fiecare apel). Orice eroare → 1."""
    try:
        s = engine.s or {}
        if s.get("mod") != "simulare" or not s.get("marime_ai", True):
            return 1.0
        f = Path(data_dir) / FISIER
        d = getattr(engine, "_marime_ai", None) or _citeste(f)
        eq = float(engine.broker.equity(engine.prices))
        varf = max(float(d.get("varf") or 0.0), eq)
        scadere = (varf - eq) / varf if varf > 0 else 0.0
        acum = time.time()
        if scadere >= SCADERE_RESET and float(d.get("k") or 1.0) > 1.0:
            d.update({"k": 1.0, "motiv": f"frână: contul e cu {scadere * 100:.1f}% sub vârf → mărimea de bază",
                      "ts": int(acum * 1000), "varf": eq})
            engine._marime_ai = d
            _scrie(f, d)
            return 1.0
        if acum - float(d.get("calculat", 0)) >= interval_s:
            st = statistica(R_inchise(engine.store, int(acum * 1000)))
            zi = time.strftime("%Y-%m-%d", time.gmtime(acum))
            k, motiv, zi_c = decide(st, d.get("k", 1.0), d.get("zi_crestere"), zi, scadere)
            # vârful se resetează după o frână, ca frâna să nu rămână pusă pentru totdeauna
            d = {"versiune": VERSIUNE, "k": round(k, 4), "motiv": motiv, "zi_crestere": zi_c, "statistica": st,
                 "varf": varf, "capital": eq, "scadere": round(scadere, 4), "calculat": acum, "ts": int(acum * 1000),
                 "k_max": K_MAX, "n_min": N_MIN, "zile": ZILE}
            engine._marime_ai = d
            _scrie(f, d)
        return min(K_MAX, max(1.0, float(d.get("k") or 1.0)))
    except Exception:
        return 1.0
