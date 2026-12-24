"""[AI][M15] Factorul mărimii portofoliului simulat M15 (Cosmin, 15.12.2026: „tot pe bază de AI vom mări pozițiile”).

Regulă DETERMINISTĂ, separată de învățarea M26 (nu e o măsură a învățării). Un factor k (1 … K_MAX) înmulțește bugetul de
risc simultan al portofoliului simulat M15 (`m15_buget_pct`). Plafoanele lui Cosmin (risc pe tranzacție, levier global,
stopuri) rămân aplicate de coordonator; în orice alt mod decât simularea locală, k = 1.

Versiunea 2 (audit 15.12):
- **dovadă nouă pentru fiecare creștere**: o creștere cere un BLOC de cel puțin N_MIN tranzacții eligibile ÎNCHISE DUPĂ
  creșterea precedentă (id > ultimul id folosit și exit_ts > momentul creșterii), cu limita inferioară a intervalului de 95%
  > 0 pe blocul nou. Aceleași tranzacții nu pot justifica două creșteri; schimbarea zilei, ieșirea pierderilor din fereastră,
  restartul sau dublurile nu creează dovadă;
- **eligibilitate**: numai pozițiile deschise de coordonatorul M15 (`m15_intentii.trade_id`), cu riscul INIȚIAL imuabil
  (`m15_intentii.risc_usd`) și cantitatea neschimbată (fără suplimentări / închideri parțiale); `exit_ts ≤ acum`; un id o
  singură dată; restul sunt numărate ca neeligibile, cu motiv;
- **coborâre**: media pe fereastra de ZILE ≤ 0 (cu ≥ N_MIN) sau media blocului nou ≤ 0 → k = 1;
- **vârful** capitalului se actualizează și se persistă la FIECARE apel (nu doar la recalculare); scădere ≥ SCADERE_RESET
  → k = 1 imediat; după frână, vârful pornește din nou de la capitalul curent;
- starea (k, motiv, ultimul id, momentul creșterii, eșantioane, vechime) în `date/marime_ai.json`; aplicată = `engine._marime_ai`.
"""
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
VERSIUNE = "marime-ai-3"   # v3 (M34): netul din registru; starea v2, calculată pe trades.pnl, nu se mai folosește


def statistica(R: list[float]) -> dict:
    R = [float(x) for x in R if x is not None and math.isfinite(float(x))]
    n = len(R)
    if n == 0:
        return {"n": 0, "medie": None, "se": None, "limita_inf": None}
    m = sum(R) / n
    var = sum((x - m) ** 2 for x in R) / (n - 1) if n > 1 else 0.0
    se = math.sqrt(var / n) if n > 1 else None
    return {"n": n, "medie": m, "se": se, "limita_inf": (m - 2 * se) if se is not None else None}


def decide(fereastra: dict, nou: dict, k_prec: float, scadere: float) -> tuple[float, str, bool]:
    """Funcție pură: (k nou, motiv, a_crescut). `fereastra` = statistica pe ZILE zile; `nou` = statistica blocului închis
    după ultima creștere (dovada nouă)."""
    k_prec = min(K_MAX, max(1.0, float(k_prec or 1.0)))
    if scadere >= SCADERE_RESET:
        return 1.0, f"frână: contul e cu {scadere * 100:.1f}% sub vârf (≥ {SCADERE_RESET * 100:.0f}%) → mărimea de bază", False
    fm = fereastra.get("medie")
    if fereastra.get("n", 0) >= N_MIN and fm is not None and fm <= 0:
        return 1.0, f"fără câștig: media {fm:+.3f} R pe {fereastra['n']} tranzacții în {ZILE} zile → mărimea de bază", False
    n, m, lo = nou.get("n", 0), nou.get("medie"), nou.get("limita_inf")
    if n >= N_MIN and m is not None and m <= 0:
        return 1.0, f"blocul nou e pe pierdere: media {m:+.3f} R pe {n} tranzacții → mărimea de bază", False
    if n < N_MIN or m is None:
        return k_prec, f"se adună dovezi noi: {n} din {N_MIN} tranzacții eligibile închise după ultima creștere", False
    if lo is not None and lo > 0 and k_prec < K_MAX:
        k = min(K_MAX, k_prec * PAS_CRESTERE)
        return k, (f"dovadă nouă: {n} tranzacții închise după ultima creștere, medie {m:+.3f} R, limita inferioară "
                   f"{lo:+.3f} R → ×{k:.2f}"), True
    if lo is not None and lo > 0:
        return k_prec, f"dovadă nouă, dar factorul e deja la plafonul ×{K_MAX:g}", False
    return k_prec, f"blocul nou: medie {m:+.3f} R, încă nesigură (limita inferioară {lo:+.3f} R) → rămâne ×{k_prec:.2f}", False


def _citeste(f: Path) -> dict:
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _scrie(f: Path, d: dict):
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, f)


def exemple(store, acum_ms: int, mod: str = "simulare") -> tuple[list[tuple], dict]:
    """[(id, exit_ts, R)] eligibile, ordonate după id, și numărul celor neeligibile pe motiv. Fără viitor (exit_ts ≤ acum)."""
    de_la = int(acum_ms) - ZILE * 86_400_000
    nel = {}
    try:
        from . import net_episod
        # [M34 §02] netul vine din registrul contabil (închidere + comision de intrare + comision de ieșire + finanțare),
        # nu din trades.pnl, care nu conține comisionul de intrare și finanțarea: un câștig aparent nu mai mărește bugetul
        ep = net_episod.episoade(store.query, mod, de_la, int(acum_ms), int(acum_ms))
        rows = store.query(
            "SELECT t.id, t.size, i.risc_usd, i.cantitate FROM trades t "
            "LEFT JOIN m15_intentii i ON i.trade_id = t.id AND i.stare = 'executat' "
            "WHERE t.mode = ? AND t.exit_ts IS NOT NULL AND t.exit_ts >= ? AND t.exit_ts <= ? ORDER BY t.id",
            (mod, de_la, int(acum_ms)))
    except Exception:
        return [], {"registrul M15 sau jurnalul contabil indisponibil": 1}
    m15, dubluri = {}, set()
    for tid, size, risc, cant in rows:
        if tid in m15:
            dubluri.add(tid)
        m15[tid] = (size, risc, cant)
    out = []
    def nu(motiv):
        nel[motiv] = nel.get(motiv, 0) + 1
    for e in sorted(ep, key=lambda x: x["id"]):
        tid = e["id"]
        if tid in dubluri:
            nu("dublură")
            continue
        size, risc, cant = m15.get(tid, (None, None, None))
        if risc is None:
            nu("nu e o poziție M15")
            continue
        if not e["complet"]:
            nu("jurnal contabil incomplet: " + str(e["motiv"]))
            continue
        try:
            risc, size, cant, net = float(risc), abs(float(size)), abs(float(cant)), float(e["net"])
        except Exception:
            nu("date invalide")
            continue
        if not (risc > 0 and math.isfinite(net)):
            nu("risc inițial necunoscut")
            continue
        if cant <= 0 or abs(size - cant) > 1e-9 * max(1.0, cant) or e["inchideri"] != 1:
            nu("cantitate schimbată (suplimentare sau închidere parțială)")
            continue
        out.append((tid, e["exit_ts"], net / risc))
    return out, nel


def _stare_initiala() -> dict:
    # ultim_id None = încă nicio linie de start: la primul calcul, dovada începe de la tranzacțiile închise DUPĂ acel moment
    # (prospectiv; un fișier lipsă, corupt sau vechi nu transformă istoricul în dovadă nouă)
    return {"versiune": VERSIUNE, "k": 1.0, "ultim_id": None, "crestere_ts": None, "varf": None}


def factor(engine, data_dir: Path, interval_s: float = 300.0) -> float:
    """k aplicat acum. Vârful și frâna: la fiecare apel; statistica: cel mult o dată la `interval_s`. Orice eroare → 1."""
    try:
        s = engine.s or {}
        if s.get("mod") != "simulare" or not s.get("marime_ai", True):
            return 1.0
        f = Path(data_dir) / FISIER
        d = getattr(engine, "_marime_ai", None)
        if not d:
            d = _citeste(f)
            if d.get("versiune") != VERSIUNE:      # stare veche (v1), coruptă sau absentă: pornire de la bază
                d = {**_stare_initiala(), "motiv": "stare nouă (versiunea anterioară sau fișier lipsă/corupt)"}
        eq = float(engine.broker.equity(engine.prices))
        acum = time.time()
        varf = max(float(d.get("varf") or 0.0), eq)
        scadere = (varf - eq) / varf if varf > 0 else 0.0
        schimbat = varf != d.get("varf")
        d["varf"], d["capital"], d["scadere"] = varf, eq, round(scadere, 6)
        if scadere >= SCADERE_RESET:
            # Frâna pornește vârful din nou de la capitalul curent și când factorul e deja 1. Altfel (21–24.12.2026) scăderea rămânea
            # măsurată față de vârful vechi, fiecare apel se oprea aici și nici media, nici motivul nu se mai calculau.
            d.update({"k": 1.0, "motiv": f"frână: contul e cu {scadere * 100:.1f}% sub vârf → mărimea de bază",
                      "frana_ts": int(acum * 1000), "varf": eq, "ultim_id": d.get("ultim_id_vazut", d.get("ultim_id") or 0),
                      "crestere_ts": int(acum * 1000)})
            schimbat = True
        elif acum - float(d.get("calculat", 0)) >= interval_s:
            ex, nel = exemple(engine.store, int(acum * 1000))
            fer = statistica([r for _, _, r in ex])
            if d.get("ultim_id") is None:
                d["ultim_id"] = max([x[0] for x in ex], default=0)
                d["crestere_ts"] = int(acum * 1000)
                d["start_ts"] = int(acum * 1000)
            ultim, cts = int(d.get("ultim_id") or 0), int(d.get("crestere_ts") or 0)
            nou = [x for x in ex if x[0] > ultim and x[1] > cts]
            st_nou = statistica([r for _, _, r in nou])
            k, motiv, crescut = decide(fer, st_nou, d.get("k", 1.0), scadere)
            d.update({"versiune": VERSIUNE, "k": round(k, 4), "motiv": motiv, "fereastra": fer, "bloc_nou": st_nou,
                      "neeligibile": nel, "calculat": acum, "ts": int(acum * 1000), "k_max": K_MAX, "n_min": N_MIN,
                      "zile": ZILE, "ultim_id_vazut": max([x[0] for x in ex], default=ultim)})
            if crescut:
                d["ultim_id"] = max(x[0] for x in nou)
                d["crestere_ts"] = int(acum * 1000)
            elif k == 1.0:
                # la revenirea la bază, dovada pentru o nouă creștere începe după ultimele tranzacții deja văzute
                d["ultim_id"] = d["ultim_id_vazut"]
                d["crestere_ts"] = max(cts, max([x[1] for x in ex], default=cts))
            schimbat = True
        engine._marime_ai = d
        if schimbat:
            _scrie(f, d)
        return min(K_MAX, max(1.0, float(d.get("k") or 1.0)))
    except Exception:
        return 1.0


def stare_api(engine, data_dir: Path) -> dict:
    """Pentru /api/marime_ai: factorul APLICAT acum (din motor), proveniența și vechimea; numai în simulare."""
    s = getattr(engine, "s", None) or {}
    d = dict(getattr(engine, "_marime_ai", None) or _citeste(Path(data_dir) / FISIER) or {})
    aplicat = 1.0 if s.get("mod") != "simulare" or not s.get("marime_ai", True) else min(K_MAX, max(1.0, float(d.get("k") or 1.0)))
    ts = d.get("ts")
    return {**d, "k_aplicat": aplicat, "mod": s.get("mod"), "sursa": "motor" if getattr(engine, "_marime_ai", None) else "fișier",
            "varsta_s": round(time.time() - ts / 1000, 1) if ts else None,
            "regula": "M15 deterministă (nu e o măsură a învățării M26)"}
