"""Selecția intrărilor — registre ipotetice separate (mandatul „Tipare” 21.12 §3). SIMULARE, numai citire din memorie.db;
nu schimbă nicio decizie, mărime, stop sau ordin al contului principal.

  A  decizia curentă, înghețată (tranzacțiile reale ale contului de simulare); exercițiile (explorare, învățare impusă,
     exercițiu M35) separate de „avantaj”.
  B  aceeași decizie, dar refuză intrările cu valoarea netă estimată sub −15 pb — valoarea DINAINTEA plafonării M35
     (m43_legatura, altfel m23_enet; „după plafon” din motiv numai ca rezervă, marcat). Ipoteză retrospectivă.
  C  cont selectiv fără obligație de ocupare: acceptă numai dacă limita inferioară (95%) a netului realizat în grupa de
     estimare, calibrată pe rezultate deja mature, rămâne > 0 după încă 5 pb; grupă cu < 30 de cazuri → numerar.
     Calibrarea se ÎNGHEAȚĂ la prima rulare (fișier separat, cu amprentă) și nu se mai recalculează; testul începe atunci.
  Refuzurile B și C se decontează ipotetic cu același sens, preț, risc și ieșire (rezultatul real al tranzacției);
  bugetul eliberat NU se mută la alte poziții. Se raportează: pierderi evitate, câștiguri ratate, efectul volumului
  (mai puține tranzacții) separat de calitatea selecției (net mediu pe tranzacție păstrată vs refuzată).
  Copia de stop: pentru FIECARE intrare (nu numai cele oprite), două copii virtuale cu același risc maxim inițial
  (inclusiv costuri): stopul actual și unul la 1,25 × distanța, cu mărimea redusă; ieșire la stop sau după 6 h, din
  lumânările de 1 minut (altfel 1 oră, marcat „aproximare”). Stopul principal nu se schimbă."""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import threading
import time
from pathlib import Path

VERSIUNE = "selectie-m43-1"
FEE, SLIP, SALT = 0.0005, 0.0003, 0.002
PRAG_B_PB = -15.0
STRES_C_PB = 5.0
MIN_GRUPA = 30
FACTOR_STOP = 1.25
ORIZONT_H = 6
H, M = 3_600_000, 60_000
FISIER, CALIBRARE, CACHE = "selectie_m43.json", "selectie_m43_calibrare.json", "selectie_m43.db"
_RE_ENET = re.compile(r"E_net ([+-]?[\d.]+) pb")
_RE_SPREAD = re.compile(r"spread ([\d.]+) pb")


def _ro(cale):
    return sqlite3.connect(f"file:{Path(cale).as_posix()}?mode=ro", uri=True, timeout=30)


def _exista(c, t):
    return c.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (t,)).fetchone() is not None


def tranzactii(c) -> list[dict]:
    """Tranzacțiile închise ale contului de simulare, cu estimarea dinaintea plafonului și sursa ei."""
    m43 = {r[0]: r[1:] for r in c.execute("SELECT trade_id, e_net_inainte_plafon, tip, exercitiu_m35 FROM m43_legatura WHERE trade_id IS NOT NULL")} \
        if _exista(c, "m43_legatura") else {}
    m23 = {r[0]: r[1:] for r in c.execute("SELECT trade_id, e_net, tip FROM m23_enet WHERE trade_id IS NOT NULL")} if _exista(c, "m23_enet") else {}
    out = []
    for i, sym, side, size, entry, stop, ets, xts, xpx, pnl, reason, why in c.execute(
            "SELECT id, symbol, side, size, entry, stop, entry_ts, exit_ts, exit, pnl, reason, why FROM trades "
            "WHERE mode = 'simulare' AND exit_ts IS NOT NULL AND pnl IS NOT NULL ORDER BY id"):
        why = why or ""
        if i in m43 and m43[i][0] is not None: est, sursa = float(m43[i][0]), "înainte de plafon (m43)"
        elif i in m23 and m23[i][0] is not None: est, sursa = float(m23[i][0]), "înainte de plafon (m23)"
        else:
            g = _RE_ENET.search(why)
            est, sursa = (float(g.group(1)), "după plafon (motiv)") if g else (None, "lipsă")
        tip = (m43.get(i) or m23.get(i) or (None, None))[1] if (i in m43 or i in m23) else None
        exercitiu = bool(m43.get(i, (None, None, 0))[2]) or (tip in ("explorare", "învățare impusă")) or "[explorare]" in why or "[învățare impusă]" in why
        sp = _RE_SPREAD.search(why)
        notional = float(size) * float(entry)
        out.append({"id": int(i), "simbol": sym, "sens": 1 if side == "long" else -1, "notional": notional, "intrare": float(entry),
                    "stop": float(stop) if stop else None, "t_intrare": int(ets), "t_iesire": int(xts), "pnl": float(pnl),
                    "motiv_iesire": reason, "est_pb": est, "sursa_est": sursa, "exercitiu": exercitiu,
                    "spread": float(sp.group(1)) / 1e4 if sp else None, "net_pb": float(pnl) / notional * 1e4 if notional > 0 else None})
    return out


# ------------------------------------------------------------------------------------------- C: calibrarea înghețată
def calibreaza(tr: list[dict], acum_ms: int) -> dict:
    """Grupe de estimare (chintile pe cazurile mature) → netul realizat: medie, abatere, limita inferioară 95%, accept."""
    v = sorted((t["est_pb"], t["net_pb"]) for t in tr if t["est_pb"] is not None and t["net_pb"] is not None and t["t_iesire"] <= acum_ms)
    if len(v) < 5 * MIN_GRUPA:
        return {"margini": [], "grupe": [], "cazuri": len(v), "motiv": f"sub {5 * MIN_GRUPA} cazuri mature: C rămâne în numerar"}
    k = len(v) // 5
    margini = [v[k * j][0] for j in range(1, 5)]
    grupe = []
    for j in range(5):
        x = [n for e, n in v if (j == 0 or e >= margini[j - 1]) and (j == 4 or e < margini[j])]
        n = len(x); m = sum(x) / n if n else 0.0
        sd = math.sqrt(sum((y - m) ** 2 for y in x) / (n - 1)) if n > 1 else float("inf")
        li = m - 1.96 * sd / math.sqrt(n) if n > 1 else float("-inf")
        grupe.append({"cazuri": n, "net_mediu_pb": round(m, 2), "limita_inferioara_pb": round(li, 2), "accepta": bool(n >= MIN_GRUPA and li - STRES_C_PB > 0)})
    return {"margini": margini, "grupe": grupe, "cazuri": len(v)}


def grupa(cal: dict, est):
    if est is None or not cal.get("margini"): return None
    j = sum(1 for m in cal["margini"] if est >= m)
    return j


def calibrare_inghetata(data_dir, tr, acum_ms) -> dict:
    """Prima rulare scrie calibrarea și ora înghețării; apoi numai se citește (nu se mai recalculează, nu se reglează)."""
    f = Path(data_dir) / CALIBRARE
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    cal = calibreaza(tr, acum_ms)
    corp = {"versiune": VERSIUNE, "inghetat_la_ms": int(acum_ms), "regula": f"limita inferioară 95% − {STRES_C_PB} pb > 0, grupă ≥ {MIN_GRUPA}", **cal}
    corp["amprenta"] = hashlib.sha256(json.dumps(corp, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    tmp = f.with_suffix(".tmp"); tmp.write_text(json.dumps(corp, ensure_ascii=False, indent=1), encoding="utf-8"); tmp.replace(f)
    return corp


# ---------------------------------------------------------------------------------------------- copia de stop
def _drum(c, sym, t0, t1):
    """Barele după intrare până la t1: întâi 1 minut, altfel 1 oră (aproximare). [(ts, h, l, c)], pas, sursă."""
    if _exista(c, "candles_1m"):
        r = c.execute("SELECT ts, h, l, c FROM candles_1m WHERE symbol = ? AND ts >= ? AND ts < ? ORDER BY ts", (sym, (t0 // M + 1) * M, t1)).fetchall()
        if r and r[-1][0] >= t1 - 2 * M: return r, M, "1 min"
    r = c.execute("SELECT ts, h, l, c FROM candles WHERE symbol = ? AND ts >= ? AND ts < ? ORDER BY ts", (sym, (t0 // H + 1) * H, t1)).fetchall()
    if r and r[-1][0] >= t1 - 2 * H: return r, H, "1 h (aproximare)"
    return None, None, None


def simuleaza(t: dict, drum, factor: float) -> dict | None:
    """O copie: distanța la stop × factor, mărimea redusă ca riscul inițial (stop + cost + rezervă de salt) să rămână egal."""
    if not drum or not t["stop"] or t["intrare"] <= 0: return None
    sd = abs(t["intrare"] - t["stop"]) / t["intrare"]
    if sd <= 0: return None
    cst = 2 * (FEE + SLIP) + (t["spread"] if t["spread"] is not None else 0.001)
    notional = t["notional"] * (sd + cst + SALT) / (factor * sd + cst + SALT)
    stop = t["intrare"] * (1 - t["sens"] * factor * sd)
    iesire, motiv = None, "6 h"
    for ts, h, l, cl in drum:
        if (t["sens"] > 0 and l <= stop) or (t["sens"] < 0 and h >= stop):
            iesire, motiv = stop * (1 - t["sens"] * SLIP), "stop"; break
    if iesire is None: iesire = float(drum[-1][3])
    pnl = notional * t["sens"] * (iesire / t["intrare"] - 1) - notional * cst
    return {"pnl": pnl, "motiv": motiv, "notional": notional, "risc_initial": notional * (factor * sd + cst + SALT)}


def copii_stop(c, cache, tr, acum_ms):
    """Calculează o singură dată, pentru fiecare tranzacție încheiată de cel puțin 6 h, cele două copii; rezultatul se păstrează."""
    cache.execute("CREATE TABLE IF NOT EXISTS stop_copii (trade_id INTEGER PRIMARY KEY, t_intrare INTEGER, original REAL, copie REAL, "
                  "motiv_original TEXT, motiv_copie TEXT, sursa TEXT, risc_original REAL, risc_copie REAL, scris_la INTEGER)")
    gata = {r[0] for r in cache.execute("SELECT trade_id FROM stop_copii")}
    for t in tr:
        if t["id"] in gata or t["t_intrare"] + ORIZONT_H * H > acum_ms: continue
        drum, _, sursa = _drum(c, t["simbol"], t["t_intrare"], t["t_intrare"] + ORIZONT_H * H)
        a, b = simuleaza(t, drum, 1.0), simuleaza(t, drum, FACTOR_STOP)
        if a is None or b is None: continue
        cache.execute("INSERT OR IGNORE INTO stop_copii VALUES (?,?,?,?,?,?,?,?,?,?)", (t["id"], t["t_intrare"], a["pnl"], b["pnl"], a["motiv"], b["motiv"], sursa,
                      a["risc_initial"], b["risc_initial"], acum_ms))
    cache.commit()
    return {r[0]: r[1:] for r in cache.execute("SELECT trade_id, t_intrare, original, copie, motiv_original, motiv_copie, sursa FROM stop_copii")}


# ---------------------------------------------------------------------------------------------- măsurători
def _zile(pnl_pe_trade):
    d = {}
    for t, v in pnl_pe_trade: d[t // 86_400_000] = d.get(t // 86_400_000, 0.0) + v
    return d


def masura(randuri: list[tuple]) -> dict:
    """randuri = [(t_intrare, pnl)] pentru tranzacțiile ACCEPTATE de o variantă. Zero = abținere (separat)."""
    v = [p for _, p in randuri]; n = len(v)
    if not n: return {"tranzactii": 0, "net_usd": 0.0}
    pos = [x for x in v if x > 0]; neg = [x for x in v if x < 0]
    eq, varf, dd = 0.0, 0.0, 0.0
    for _, p in sorted(randuri): eq += p; varf = max(varf, eq); dd = min(dd, eq - varf)
    z = _zile(randuri); zv = list(z.values()); nz = len(zv)
    mz = sum(zv) / nz; sz = math.sqrt(sum((x - mz) ** 2 for x in zv) / (nz - 1)) if nz > 1 else 0.0
    s = sorted(v)
    return {"tranzactii": n, "net_usd": round(sum(v), 2), "zile": nz, "pe_zi_usd": round(mz, 2), "t_zile": round(mz / (sz / math.sqrt(nz)), 2) if nz > 2 and sz > 0 else None,
            "pe_plus_pct": round(100 * len(pos) / n, 1), "zero": n - len(pos) - len(neg), "profit_mediu": round(sum(pos) / len(pos), 3) if pos else None,
            "pierdere_medie": round(sum(neg) / len(neg), 3) if neg else None, "mediana": round(s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2, 3),
            "peste_1_usd_pct": round(100 * sum(x > 1 for x in v) / n, 1), "sub_minus_1_usd_pct": round(100 * sum(x < -1 for x in v) / n, 1),
            "pierderea_maxima": round(min(v), 2), "scadere_maxima": round(dd, 2)}


def variante(tr, cal, de_la=None, pana_la=None) -> dict:
    sel = [t for t in tr if (de_la is None or t["t_intrare"] >= de_la) and (pana_la is None or t["t_intrare"] < pana_la)]
    out = {}
    A = [(t["t_intrare"], t["pnl"]) for t in sel]
    out["A"] = {**masura(A), "exercitii": masura([(t["t_intrare"], t["pnl"]) for t in sel if t["exercitiu"]]),
                "avantaj": masura([(t["t_intrare"], t["pnl"]) for t in sel if not t["exercitiu"]])}
    def cu_refuz(nume, accepta):
        ok = [t for t in sel if accepta(t)]; nu = [t for t in sel if not accepta(t)]
        npb = lambda x: round(sum(t["net_pb"] for t in x if t["net_pb"] is not None) / max(1, sum(t["net_pb"] is not None for t in x)), 2) if x else None
        out[nume] = {**masura([(t["t_intrare"], t["pnl"]) for t in ok]), "refuzate": len(nu),
                     "pierderi_evitate_usd": round(-sum(t["pnl"] for t in nu if t["pnl"] < 0), 2),
                     "castiguri_ratate_usd": round(sum(t["pnl"] for t in nu if t["pnl"] > 0), 2),
                     "efect_fata_de_A_usd": round(-sum(t["pnl"] for t in nu), 2),
                     "calitate": {"net_mediu_pb_pastrate": npb(ok), "net_mediu_pb_refuzate": npb(nu)},
                     "volum": {"tranzactii_A": len(sel), "pastrate": len(ok), "notional_pastrat_pct": round(100 * sum(t["notional"] for t in ok) / max(1e-9, sum(t["notional"] for t in sel)), 1)},
                     "estimare_lipsa": sum(t["est_pb"] is None for t in sel), "estimare_dupa_plafon": sum(t["sursa_est"] == "după plafon (motiv)" for t in sel)}
    cu_refuz("B", lambda t: t["est_pb"] is None or t["est_pb"] >= PRAG_B_PB)
    def acc_c(t):
        j = grupa(cal, t["est_pb"])
        return j is not None and cal["grupe"][j]["accepta"]
    cu_refuz("C", acc_c)
    return out


def calculeaza(cale_memorie, data_dir, acum_ms: int | None = None) -> dict:
    acum = int(time.time() * 1000) if acum_ms is None else int(acum_ms)
    c = _ro(cale_memorie)
    cache = sqlite3.connect(str(Path(data_dir) / CACHE), timeout=30)
    try:
        tr = tranzactii(c)
        cal = calibrare_inghetata(data_dir, tr, acum)
        F = int(cal["inghetat_la_ms"])
        cs = copii_stop(c, cache, tr, acum)
    finally:
        c.close(); cache.close()
    def stop(de_la, pana_la):
        x = [(v[0], v[1], v[2], v[3], v[4], v[5]) for v in cs.values() if (de_la is None or v[0] >= de_la) and (pana_la is None or v[0] < pana_la)]
        if not x: return {"tranzactii": 0}
        z = _zile([(t, b - a) for t, a, b, *_ in x]); zv = list(z.values()); nz = len(zv)
        mz = sum(zv) / nz; sz = math.sqrt(sum((q - mz) ** 2 for q in zv) / (nz - 1)) if nz > 1 else 0.0
        return {"tranzactii": len(x), "original_usd": round(sum(a for _, a, *_ in x), 2), "copie_1_25_usd": round(sum(b for _, _, b, *_ in x), 2),
                "diferenta_usd": round(sum(b - a for _, a, b, *_ in x), 2), "zile": nz, "zile_pe_plus": sum(q > 0 for q in zv),
                "t_zile": round(mz / (sz / math.sqrt(nz)), 2) if nz > 2 and sz > 0 else None,
                "opriri_original": sum(1 for v in x if v[3] == "stop"), "opriri_copie": sum(1 for v in x if v[4] == "stop"),
                "aproximare_1h": sum(1 for v in x if v[5] and "aproximare" in v[5])}
    zi = 86_400_000
    out = {"versiune": VERSIUNE, "calculat_la": acum, "inghetat_la": F, "calibrare_c": {k: cal.get(k) for k in ("grupe", "margini", "cazuri", "motiv", "amprenta", "regula")},
           "ferestre": {}, "nota": "B și C sunt ipoteze; refuzurile se decontează ipotetic cu rezultatul real al tranzacției; bugetul eliberat nu se mută. "
                                    "ISTORIC = intrări dinaintea înghețării (retrospectiv); PROSPECTIV = după. Nu schimbă contul principal."}
    for nume, (a, b) in {"ISTORIC": (None, F), "PROSPECTIV": (F, None), "24 h": (acum - zi, None), "72 h": (acum - 3 * zi, None), "14 zile": (acum - 14 * zi, None)}.items():
        out["ferestre"][nume] = {"variante": variante(tr, cal, a, b), "stop": stop(a, b)}
    return out


def scrie(cale_memorie, data_dir, acum_ms=None) -> dict:
    r = calculeaza(cale_memorie, data_dir, acum_ms)
    f = Path(data_dir) / FISIER; tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(r, ensure_ascii=False, default=float), encoding="utf-8"); tmp.replace(f)
    return r


def raspuns(data_dir, steag=None) -> dict:
    """Pentru pagină: numai citește ultimul rezultat scris de fir (fără calcul, fără scriere). Proba oprită (steagul începe cu 0)
    spune că e oprită și de când; nu mai arată cifre vechi ca și cum ar fi de acum. Registrul rămâne pe disc."""
    f = Path(data_dir) / FISIER
    try: oprita = steag is not None and Path(steag).read_text(encoding="utf-8-sig", errors="replace").split()[:1] == ["0"]
    except OSError: oprita = False
    if oprita:
        ultim = time.strftime(" Ultimul calcul: %d.%m.%Y, %H:%M.", time.localtime(f.stat().st_mtime)) if f.exists() else ""
        return {"versiune": VERSIUNE, "oprita": True, "stare": "Oprită: aceeași probă, cu toate costurile, e la „Selecția pe netul contabil”." + ultim + " Registrul rămâne pe disc."}
    if not f.exists(): return {"versiune": VERSIUNE, "stare": "în așteptare: primul calcul rulează în firul motorului"}
    try: return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex: return {"versiune": VERSIUNE, "eroare": type(ex).__name__}


def ruleaza(engine, data_dir, perioada_s: int = 900, oprire: threading.Event | None = None):
    """Pornit o singură dată de motor (steagul SELECTIE_M43): recalcul la 15 minute; eroarea se notează local și firul continuă."""
    vazute = {}
    while not (oprire and oprire.is_set()):
        try:
            scrie(engine.store.path, data_dir)
        except Exception as ex:  # noqa: BLE001
            k = f"{type(ex).__name__}: {str(ex)[:160]}"
            if time.time() - vazute.get(k, 0) > 600:
                vazute[k] = time.time()
                try: engine.store.log(f"selectie_m43: {k}", "warn")
                except Exception: pass  # noqa: BLE001
        if oprire: oprire.wait(perioada_s)
        else: time.sleep(perioada_s)
