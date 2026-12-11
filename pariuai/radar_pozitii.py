"""[RADAR] Pagina pozițiilor (MANDAT_COMPANIE §11): pe fiecare poziție deschisă a contului, numai din registre,
de ce a intrat, ce credea atunci, ce crede acum, ce s-a schimbat, stopul / protecția, P&L-ul, următoarea evaluare
și verdictul regulii motorului (ȚINE / IESE), cu datele lipsă scrise ca lipsă, nu ghicite.

Surse (toate citite, niciuna scrisă):
- poziția: `broker.positions` (aceleași câmpuri pe care le salvează contul: sens, mărime, intrare, stop, stop0, best,
  entry_ts, why, risk_usd, trade_id);
- „atunci” și „acum”: rândul `jurnal_ai` al barei pe care s-a decis (rândul barei X se scrie la X + 1 bară, deci la
  intrare se vedea cel mult bara „intrare − 1 bară”; cel mult 3 h înainte) și ultimul rând al pieței până acum: semnalul AI și cele 8 voci; E_net pe sensul poziției la ambele bare, cu aceeași
  formulă ca detaliul pieței (`radar_piata.istoric`: prognoza ansamblului, cotația și fundingul înregistrate la bară);
  E_net scris în motiv la intrare, când există;
- ce s-a schimbat: vocile care și-au întors semnul, știrile legate de piață apărute DUPĂ intrare (`news`, ora
  disponibilității), mișcarea pieței și a BTC de la intrare;
- următoarea evaluare: exact regula din `engine.trade` / `engine.tick` / `engine._trail` (doar citită, aici refăcută):
    * stop: pe fiecare citire de preț, la atingerea stopului (pierdere sau profit securizat);
    * protecția: după un câștig egal cu riscul inițial, stopul trece pe zero pierdere, apoi urmărește prețul
      (`urmarire_k` × distanța inițială);
    * schimbarea direcției: numai pozițiile peste prag, când semnal × sens < −0,6 × prag;
    * timpul: `tinere_max_bare` (învățarea: `orizont_bare`), cu amânare de cel mult `cost.AMANARE_MAX_BARE` bare
      dacă spreadul de acum e anormal (B01). Motorul nu reduce parțial: REDUCE nu există în regulă.
Controlul: aceeași regulă e aplicată pe toate ieșirile reale ale contului (`trades`) și numără câte motive de ieșire
scrise de motor le explică (`regula_iesiri`). Nu schimbă nicio decizie, tranzacție, mărime, stop, limită, setare sau
poziție de studiu; nu creează tabele; nu citește chei."""
from __future__ import annotations

import math
import re
import sqlite3
import time
from pathlib import Path

H = 3_600_000
PRAG_VOCE = 0.05
INVATARE = "[învățare]"
BTC = "BTC/USD:USD"
VOCI = ("trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric")
NUME = {"trend": "Trend", "revenire": "Revenire", "relatii": "Relații", "stiri": "Știri", "maestri": "Maeștri",
        "ml": "Model complet", "kronos": "Kronos", "istoric": "15 ani"}
RE_ENET = re.compile(r"E_net ([+-]?\d+(?:\.\d+)?) pb")
FACTOR_DIRECTIE = 0.6          # engine.trade: iese dacă semnal × sens < −0,6 × prag (doar peste prag)
TOL_STOP = 0.003               # 0,3%: umplerea la stop poate fi mai proastă la un salt de preț (engine.tick)


def _f(x, n=None):
    try:
        x = float(x)
        if not math.isfinite(x):
            return None
        return round(x, n) if n is not None else x
    except (TypeError, ValueError):
        return None


class _RO:
    """Conexiune numai-citire la memorie (ca radar_ceo): nu ține conexiunea motorului, nu creează nimic."""

    def __init__(self, path):
        self.path = str(path)
        self.c = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True, timeout=10, check_same_thread=False)

    def query(self, sql, params=()):
        return self.c.execute(sql, params).fetchall()

    def df(self, sql, params=()):
        import pandas as pd
        return pd.read_sql(sql, self.c, params=params)

    def close(self):
        try:
            self.c.close()
        except Exception:
            pass


def _oprire(store, mod: str, de_la_ms: int, pana_la_ms: int):
    """Cea mai lungă pauză a capitalului la minut (`equity`, scris de motor la fiecare minut) în [de_la, până_la]:
    (secunde, început, sfârșit) dacă aplicația a fost oprită > 10 min, altfel None."""
    try:
        a0, a1 = int(de_la_ms) // 1000, int(pana_la_ms) // 1000 + 60
        r = store.query("SELECT ts FROM equity WHERE mode=? AND ts>=? AND ts<=? ORDER BY ts", (mod, a0, a1))
        r0 = store.query("SELECT MAX(ts) FROM equity WHERE mode=? AND ts<?", (mod, a0))   # ultimul minut dinainte
        r1 = store.query("SELECT MIN(ts) FROM equity WHERE mode=? AND ts>?", (mod, a1))   # primul minut de după
    except Exception:
        return None
    ts = ([int(r0[0][0])] if r0 and r0[0][0] is not None else []) + [int(x[0]) for x in r] + \
        ([int(r1[0][0])] if r1 and r1[0][0] is not None else [])
    best = None
    for a, b in zip(ts, ts[1:]):
        if b - a > 600 and (best is None or b - a > best[0]):
            best = (b - a, a * 1000, b * 1000)
    return best


def _amanare_max() -> int:
    try:
        from . import cost
        return int(cost.AMANARE_MAX_BARE)
    except Exception:
        return 2


def _rand_jurnal(store, sym: str, pana_la: int, de_la: int):
    cols = ", ".join(VOCI)
    try:
        r = store.query(f"SELECT ts, semnal, price, {cols} FROM jurnal_ai WHERE symbol=? AND ts<=? AND ts>=? "
                        "ORDER BY ts DESC LIMIT 1", (sym, int(pana_la), int(de_la)))
    except Exception:
        r = []
    if not r:
        return None
    row = r[0]
    return {"bara": int(row[0]), "semnal": _f(row[1], 3), "pret_bara": _f(row[2]),
            "voci": {v: _f(row[3 + i], 3) for i, v in enumerate(VOCI)}}


def _enet_bare(store, sym: str, now_ms: int) -> dict:
    """{bara: (e_long, e_short)} din detaliul pieței (aceeași formulă și aceleași registre)."""
    try:
        from . import radar_piata
        I = radar_piata.istoric(store, sym, now_ms, zile=3)
        return {int(b[0]): (b[1], b[2]) for b in I.get("bare") or []}
    except Exception:
        return {}


def _stiri_dupa(store, sym: str, t0: int, t1: int, n: int = 2):
    """Știrile legate de piață DISPONIBILE după intrare (până acum)."""
    try:
        rows = store.query("SELECT title, symbols, COALESCE(avail_ts, ts), sentiment FROM news WHERE symbols LIKE ? "
                           "AND COALESCE(avail_ts, ts) > ? AND COALESCE(avail_ts, ts) <= ? "
                           "ORDER BY COALESCE(avail_ts, ts) DESC LIMIT 80", ("%" + sym + "%", int(t0), int(t1)))
    except Exception:
        return 0, []
    rows = [r for r in rows if sym in [s.strip() for s in str(r[1] or "").split(",")]]
    return len(rows), [{"titlu": str(r[0])[:140], "ts": int(r[2]), "ton": _f(r[3], 2)} for r in rows[:n]]


def _pret_lumanare(store, sym: str, t_ms: int):
    try:
        r = store.query("SELECT ts, c FROM candles WHERE symbol=? AND ts <= ? ORDER BY ts DESC LIMIT 1", (sym, int(t_ms) - H))
    except Exception:
        r = []
    if r and _f(r[0][1]) and float(r[0][1]) > 0:
        return int(r[0][0]) + H, float(r[0][1])
    return None, None


def _schimbat(atunci: dict, acum: dict) -> dict:
    out = {"intoarse": [], "aparute": [], "tacute": []}
    if not atunci or not acum:
        return out
    for v in VOCI:
        a, b = atunci["voci"].get(v), acum["voci"].get(v)
        a_on, b_on = a is not None and abs(a) >= PRAG_VOCE, b is not None and abs(b) >= PRAG_VOCE
        if a_on and b_on and (a > 0) != (b > 0):
            out["intoarse"].append({"voce": v, "nume": NUME[v], "atunci": a, "acum": b})
        elif b_on and not a_on:
            out["aparute"].append({"voce": v, "nume": NUME[v], "acum": b})
        elif a_on and not b_on:
            out["tacute"].append({"voce": v, "nume": NUME[v], "atunci": a})
    return out


def _txt(x, n=2):
    return "—" if x is None else (f"{x:+.{n}f}".replace(".", ",").replace("-", "−"))


def _ora(ms):
    return time.strftime("%H:%M", time.localtime(int(ms) / 1000)) if ms else "—"


def evaluare(p: dict, px, semnal_acum, setari: dict, now_ms: int, bar_ms: int = H) -> dict:
    """Regula motorului pe poziție, acum: verdictul și ce o poate închide, în ordinea în care o aplică motorul."""
    s = setari or {}
    side = 1 if int(p.get("side", 1)) > 0 else -1
    why = str(p.get("why") or "")
    invat = why.startswith(INVATARE)
    thr = float(s.get("prag_semnal", 0.35))
    tinere = int(s.get("tinere_max_bare", 24))
    if invat:
        tinere = min(tinere, int(s.get("orizont_bare", 6)))
    am = _amanare_max()
    e_ts = int(p.get("entry_ts") or now_ms)
    held = (now_ms - e_ts) / float(bar_ms)
    t_iesire = e_ts + tinere * int(bar_ms)
    stop = _f(p.get("stop"))
    entry = _f(p.get("entry"))
    stop0 = _f(p.get("stop0")) or stop
    prag_dir = None if invat else -FACTOR_DIRECTIE * thr
    out = {"tinere_bare": tinere, "varsta_bare": round(held, 2), "iesire_timp_ts": t_iesire,
           "iesire_timp_max_ts": t_iesire + am * int(bar_ms), "ramas_min": round((t_iesire - now_ms) / 60000.0, 1),
           "amanare_max_bare": am, "prag_iesire_semnal": None if prag_dir is None else round(prag_dir, 3),
           "semnal_la_sens": None if semnal_acum is None else round(semnal_acum * side, 3),
           "reduce": "motorul nu reduce parțial: ține întreaga poziție sau o închide",
           "motive": [], "verdict": "ȚINE", "declansator": None, "lipsa": []}
    if px is None:
        out["lipsa"].append("prețul de acum")
    if semnal_acum is None and not invat:
        out["lipsa"].append("semnalul AI pe ultima bară")
    # 1) stopul (engine.tick, la fiecare citire de preț)
    if px is not None and stop is not None and ((side > 0 and px <= stop) or (side < 0 and px >= stop)):
        out.update(verdict="IESE", declansator="stop")
        out["motive"].append(f"prețul {px:.6g} a atins stopul {stop:.6g}: se închide la citirea următoare")
        return out
    # 2) schimbarea direcției (engine.trade, numai peste prag)
    if prag_dir is not None and semnal_acum is not None and semnal_acum * side < prag_dir:
        out.update(verdict="IESE", declansator="directie")
        out["motive"].append(f"AI-ul a schimbat direcția: semnalul pe sensul poziției {_txt(semnal_acum * side)} < "
                             f"{_txt(prag_dir)} (−0,6 × pragul {thr:g}); se închide la decizia următoare")
        return out
    # 3) timpul (engine.trade, cu amânarea B01)
    if held >= tinere:
        out.update(verdict="IESE", declansator="timp")
        out["motive"].append(f"timpul a expirat ({held:.1f} din {tinere} bare); se închide la decizia următoare "
                             f"(cel mult {am} bare mai târziu, dacă spreadul e anormal)")
        return out
    # ȚINE: ce o poate închide și când
    out["motive"].append(f"timp: iese la {_ora(t_iesire)} (după {tinere} bare; rămân {max(0, (t_iesire - now_ms) // 60000):.0f} min)")
    if prag_dir is None:
        out["motive"].append("semnal: intrare de învățare, nu iese la schimbarea semnalului (verifică predicția pe orizontul ei)")
    elif semnal_acum is not None:
        out["motive"].append(f"semnal: pe sensul poziției {_txt(semnal_acum * side)}; iese sub {_txt(prag_dir)}")
    if px is not None and stop is not None:
        dist = side * (px - stop) / px * 100
        out["motive"].append(f"stop: {stop:.6g}, la {dist:.2f}% de prețul de acum".replace(".", ","))
    if entry and stop0:
        sd = abs(entry - stop0) / entry
        mutat = stop is not None and abs(stop - stop0) > 1e-12
        if not mutat:
            out["prag_zero_pierdere"] = entry * (1 + side * sd)
            out["motive"].append(f"protecție: la {entry * (1 + side * sd):.6g} (câștig = riscul) stopul trece pe zero pierdere"
                                 f", apoi urmărește prețul")
        else:
            out["motive"].append("protecție: activă, stopul urmărește prețul" + (" (cel puțin zero pierdere)"
                                 if side * (stop - entry) >= 0 else ""))
    return out


def _pozitie(store, sym: str, p: dict, px, sursa_px, setari: dict, now_ms: int, bar_ms: int, en_cache: dict) -> dict:
    side = 1 if int(p.get("side", 1)) > 0 else -1
    why = str(p.get("why") or "")
    invat = why.startswith(INVATARE)
    e_ts = int(p.get("entry_ts") or 0)
    entry, size = _f(p.get("entry")), _f(p.get("size"))
    stop, stop0 = _f(p.get("stop")), _f(p.get("stop0")) or _f(p.get("stop"))
    lipsa = []
    # rândul barei X se scrie la decizia de după închiderea ei (X + 1 bară): la intrare se vedea cel mult bara
    # e_ts − 1 bară; un rând cu ts în (e_ts − 1 bară, e_ts] a fost scris DUPĂ intrare (informație din viitor)
    atunci = _rand_jurnal(store, sym, e_ts - int(bar_ms), e_ts - int(bar_ms) - 3 * H)
    acum = _rand_jurnal(store, sym, now_ms - int(bar_ms), max(e_ts - int(bar_ms) - 3 * H, now_ms - int(bar_ms) - 3 * H))
    if atunci is None:
        lipsa.append("rândul jurnal_ai al barei de intrare")
    if acum is None:
        lipsa.append("rândul jurnal_ai al ultimei bare")
    en = en_cache.get(sym)
    if en is None:
        en = en_cache[sym] = _enet_bare(store, sym, now_ms)
    k = 0 if side > 0 else 1

    def _e(bara):
        if bara is None or bara not in en:
            return None
        return _f(en[bara][k], 1)
    m = RE_ENET.search(why)
    e_motiv = _f(m.group(1), 1) if m else None
    e_atunci = _e(atunci["bara"]) if atunci else None
    e_acum = _e(acum["bara"]) if acum else None
    if e_acum is None:
        lipsa.append("E_net pe ultima bară (prognoza sau cotația barei)")
    sem_acum = acum["semnal"] if acum else None
    ev = evaluare(p, px, sem_acum, setari, now_ms, bar_ms)
    n_st, st = _stiri_dupa(store, sym, e_ts, now_ms)
    mis = (px / entry - 1.0) if (px and entry) else None
    tb0, b0 = _pret_lumanare(store, BTC, e_ts)
    tb1, b1 = _pret_lumanare(store, BTC, now_ms)
    btc = (b1 / b0 - 1.0) if (b0 and b1 and tb1 and tb0 and tb1 > tb0) else None
    pnl = side * size * (px - entry) if (px and entry and size) else None
    risc0 = abs(entry - stop0) * size if (entry and stop0 and size) else None
    la_stop = side * size * (stop - entry) if (stop and entry and size) else None
    sch = _schimbat(atunci, acum)
    teza = None
    if e_atunci is not None and e_acum is not None:
        teza = "mai bună" if e_acum > e_atunci + 2 else ("mai slabă" if e_acum < e_atunci - 2 else "la fel")
    return {
        "simbol": sym, "nume": sym.split("/")[0], "sens": "LONG" if side > 0 else "SHORT", "trade_id": p.get("trade_id"),
        "tip": "învățare" if invat else "peste prag", "invatare": invat, "intrare_ts": e_ts, "intrare": entry,
        "motiv": (why[len(INVATARE):].strip() if invat else why)[:400],
        "atunci": {"bara": atunci["bara"] if atunci else None, "semnal": atunci["semnal"] if atunci else None,
                   "semnal_la_sens": None if not atunci or atunci["semnal"] is None else round(atunci["semnal"] * side, 3),
                   "e_net": e_atunci, "e_net_motiv": e_motiv, "voci": atunci["voci"] if atunci else {}},
        "acum": {"bara": acum["bara"] if acum else None, "semnal": sem_acum,
                 "semnal_la_sens": None if sem_acum is None else round(sem_acum * side, 3), "e_net": e_acum,
                 "voci": acum["voci"] if acum else {}},
        "schimbat": {**sch, "teza": teza, "stiri_n": n_st, "stiri": st,
                     "miscare_pct": None if mis is None else round(100 * mis, 2),
                     "btc_pct": None if btc is None else round(100 * btc, 2)},
        "stop": {"stop": stop, "stop0": stop0, "mutat": bool(stop and stop0 and abs(stop - stop0) > 1e-12),
                 "distanta_pct": None if not (px and stop) else round(side * (px - stop) / px * 100, 2),
                 "la_stop_usd": None if la_stop is None else round(la_stop, 2),
                 "risc_usd": _f(p.get("risk_usd"), 2), "prag_zero_pierdere": ev.get("prag_zero_pierdere")},
        "pnl": {"usd": None if pnl is None else round(pnl, 2), "r": None if (pnl is None or not risc0) else round(pnl / risc0, 2),
                "pret": px, "sursa_pret": sursa_px, "noțional_usd": _f(p.get("notional"), 2)},
        "evaluare": ev, "lipsa": lipsa + [x for x in ev["lipsa"] if x not in lipsa],
    }


def regula_iesiri(store, mod: str = "simulare", setari: dict = None, bar_ms: int = H, now_ms: int = None) -> dict:
    """Controlul: regula de mai sus, aplicată pe fiecare ieșire reală a contului, explică motivul scris de motor?
    stop-loss / protecție: ieșirea e la stop (cel mult 0,3% mai prost la un salt de preț) și în partea stopului;
    timp expirat: ținută ≥ pragul de timp (învățarea: orizontul) și cel mult cu amânarea B01 + o bară în plus;
    schimbare direcție: ultimul semnal dinaintea ieșirii × sens < −0,6 × prag."""
    s = setari or {}
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    thr = float(s.get("prag_semnal", 0.35))
    am = _amanare_max()
    try:
        rows = store.query("SELECT id, symbol, side, entry_ts, entry, stop, exit_ts, exit, reason, why FROM trades "
                           "WHERE mode=? AND exit_ts IS NOT NULL AND exit_ts <= ? ORDER BY id", (mod, now_ms))
    except Exception as e:
        return {"n": 0, "explicate": 0, "eroare": str(e)[:200], "pe_motiv": {}, "exceptii": []}
    pe = {}
    exc = []
    ok_n = 0
    for (tid, sym, side_s, e_ts, entry, stop, x_ts, x_px, reason, why) in rows:
        side = 1 if str(side_s).lower() == "long" else -1
        invat = str(why or "").startswith(INVATARE)
        reason = str(reason or "")
        held = (int(x_ts) - int(e_ts)) / float(bar_ms)
        tinere = int(s.get("tinere_max_bare", 24))
        if invat:
            tinere = min(tinere, int(s.get("orizont_bare", 6)))
        ok, de_ce = False, ""
        if reason.startswith("stop"):
            st, xp, en = _f(stop), _f(x_px), _f(entry)
            if st and xp and en:
                la_stop = side * (xp - st) / st <= TOL_STOP and side * (st - xp) / st <= 0.10
                if reason == "stop-loss":
                    ok = la_stop and side * (xp - en) <= 0
                    de_ce = "" if ok else f"ieșire {xp:.6g} față de stopul inițial {st:.6g}"
                else:   # protecția profitului: stopul mutat (trades.stop e cel inițial) -> ieșirea la sau peste intrare
                    ok = side * (xp - st) > 0 and side * (xp - en) >= -abs(en) * TOL_STOP
                    de_ce = "" if ok else f"ieșire {xp:.6g}, intrare {en:.6g}, stop inițial {st:.6g}"
            else:
                de_ce = "lipsește stopul sau prețul"
        elif reason == "timp expirat":
            ok = tinere - 0.05 <= held <= tinere + am + 0.5
            de_ce = "" if ok else f"ținută {held:.1f} bare; regula de acum: {tinere}" + (" (învățare)" if invat else "")
            if not ok and held > tinere:     # ieșirea întârziată de oprirea aplicației (fără capital la minut)
                g = _oprire(store, mod, int(e_ts) + int(tinere * bar_ms), int(x_ts))
                if g is not None:
                    ok, de_ce = True, ""
                    pe_opr = pe.setdefault("_oprire", {"n": 0, "intervale": []})
                    pe_opr["n"] += 1
                    if [g[1], g[2]] not in pe_opr["intervale"]:
                        pe_opr["intervale"].append([g[1], g[2]])
        elif reason == "schimbare direcție":
            # semnalul pe care l-a văzut motorul la ieșire: bara x_ts − 1 bară (rândul barei ieșirii e scris după ea)
            r = store.query("SELECT semnal FROM jurnal_ai WHERE symbol=? AND ts<=? ORDER BY ts DESC LIMIT 1",
                            (sym, int(x_ts) - int(bar_ms)))
            sem = _f(r[0][0]) if r else None
            ok = (not invat) and sem is not None and sem * side < -FACTOR_DIRECTIE * thr
            de_ce = "" if ok else f"semnalul ultimei bare {_txt(sem)}"
        else:
            de_ce = "motiv necunoscut regulii"
        d = pe.setdefault(reason or "—", {"n": 0, "explicate": 0})
        d["n"] += 1
        if ok:
            d["explicate"] += 1
            ok_n += 1
        else:
            exc.append({"id": int(tid), "simbol": sym, "motiv": reason, "de_ce": de_ce, "iesire_ts": int(x_ts)})
    opr = pe.pop("_oprire", None)
    return {"n": len(rows), "explicate": ok_n, "pe_motiv": pe, "exceptii": exc[-12:], "n_exceptii": len(exc),
            "prin_oprire": opr or {"n": 0, "intervale": []}}


def pagina(store, mod: str = "simulare", pozitii: dict = None, preturi: dict = None, setari: dict = None,
           now_ms: int = None, bar_ms: int = H) -> dict:
    """Pagina pozițiilor: fiecare poziție deschisă, cu teza la intrare și acum, regula de ieșire și controlul ei."""
    t0 = time.time()
    if isinstance(store, (str, Path)):
        ro = _RO(store)
        try:
            return pagina(ro, mod, pozitii, preturi, setari, now_ms, bar_ms)
        finally:
            ro.close()
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    pozitii = {k: dict(v) for k, v in (pozitii or {}).items()}
    preturi = preturi or {}
    s = {k: (setari or {}).get(k) for k in ("prag_semnal", "tinere_max_bare", "orizont_bare", "urmarire_k")
         if (setari or {}).get(k) is not None}
    rows, en_cache = [], {}
    for sym, p in sorted(pozitii.items(), key=lambda kv: int(kv[1].get("entry_ts") or 0)):
        px, sursa = _f(preturi.get(sym)), "live"
        if not px or px <= 0:
            tc, px = _pret_lumanare(store, sym, now_ms)
            sursa = "lumânare" if px else None
            if tc is not None and tc <= int(p.get("entry_ts") or 0):
                px, sursa = None, None
        rows.append(_pozitie(store, sym, p, px, sursa, s, now_ms, bar_ms, en_cache))
    ctl = regula_iesiri(store, mod, s, bar_ms, now_ms)
    pn = [r["pnl"]["usd"] for r in rows if r["pnl"]["usd"] is not None]
    ls = [r["stop"]["la_stop_usd"] for r in rows if r["stop"]["la_stop_usd"] is not None]
    rez = {"n": len(rows), "invatare": sum(r["invatare"] for r in rows), "tin": sum(r["evaluare"]["verdict"] == "ȚINE" for r in rows),
           "ies": sum(r["evaluare"]["verdict"] == "IESE" for r in rows), "pnl_usd": round(sum(pn), 2) if pn else None,
           "la_stop_usd": round(sum(ls), 2) if ls else None,
           "teza_slabita": sum(r["schimbat"]["teza"] == "mai slabă" for r in rows),
           "voci_intoarse": sum(len(r["schimbat"]["intoarse"]) for r in rows),
           "cu_stiri_noi": sum(r["schimbat"]["stiri_n"] > 0 for r in rows),
           "cu_lipsa": sum(bool(r["lipsa"]) for r in rows),
           "elemente_s11": 8}
    return {"acum": now_ms, "mod": mod, "setari": s, "pozitii": rows, "rezumat": rez, "control": ctl,
            "durata_s": round(time.time() - t0, 3)}
