"""[CONT] S1 (mandatul 06 §1 și §6): tabelul „înainte / după” al stației, pentru același volum de muncă.

Numai citire (baza deschisă `mode=ro`, conexiune scurtă), nicio influență pe ordine. Din:
  • `st_masuratori` (company/statie.py, un rând pe minut): procesorul total și al aplicației, memoria, placa video, discul;
  • `performanta` (contabilitate_performanta.py, histograme la 10 minute): latența buclei, a barei și a deciziei;
  • `neuronal_profil` (timpul de antrenare al rețelelor), `lab_scenarii_decizie` (oportunități evaluate pe oră),
    `spread_istoric` (acoperirea cotațiilor orare), `acad_puls` / `st_cheie` (erorile pașilor);
  • `date\\supraveghetor.json` (numai citire): când a rulat supraveghetorul suita de teste (~20 de minute pe încărcare),
    când a repornit aplicația și ce build era instalat în fiecare minut.

Fiecare minut măsurat primește o clasă: „normal” (aplicația singură), „teste” (supraveghetorul rulează toate testele pe
aceeași mașină), „pornire” (primele 10 minute după o instalare / repornire: proba supraveghetorului, cache-uri goale) sau
„necunoscut” (înaintea celui mai vechi eveniment păstrat de supraveghetor, care ține doar ultimele 100). Cifrele de procesor,
memorie și latență se dau pe toate minutele și separat pe clase, ca să nu se confunde vârfurile testelor cu aplicația.

„Același volum de muncă”: procesorul aplicației e dat și în secunde-procesor pe oră (= pe bară decisă, motorul decide o dată
pe oră), iar debitul (bare decise, oportunități evaluate pe oră) e raportat alături. Pe fiecare build instalat în fereastră
se dau aceleași cifre pe minutele „normale” — tabelul „după” al oricărei intervenții e rândul build-ului ei comparat cu
rândul de dinainte, pe aceeași definiție.
"""
from __future__ import annotations

import bisect
import json
import re
import sqlite3
import threading
import time
from pathlib import Path

from . import contabilitate_performanta as cp

VERSIUNE = "statie-s1-1"
MIN = 60_000
H = 3_600_000
PORNIRE_MS = 10 * MIN                      # proba supraveghetorului (10 minute) = încălzirea după o (re)pornire
CACHE_S = 600                              # raportul se recalculează cel mult o dată la 10 minute
PASI_LATENTA = ("bucla", "tick", "bara", "bara_pana_la_decizie", "decizie_dupa_inchidere", "lumanari", "laborator", "stiri")
CLASE = ("normal", "teste", "pornire", "necunoscut")
_cache: dict = {}
_lacat = threading.Lock()

_RE_HASH = re.compile(r"\(([0-9a-f]{6,})\)")
_RE_REVIN = re.compile(r"Revin la versiunea bună\s+(\S+?)\.?$")


def _hash_din(msg: str):
    m = _RE_HASH.search(msg or "")
    return m.group(1) if m else None


def intervale(evenimente: list, t0: int, t1: int) -> dict:
    """Din evenimentele supraveghetorului (ts în secunde, cele mai noi primele) → segmente [de_la, pana_la, clasă, build] în ms.

    Reguli (run.py): „Cod nou detectat” → „teste” până la evenimentul următor; „Actualizare instalată (H)” → build H, „pornire”
    10 minute; „Versiunea H merge bine” → „normal”; „Actualizare respinsă … Revin la versiunea bună <tag>” → build = hash-ul din
    tag (aplicația era deja pe el sau revine la el), „normal”; „Pornit. Versiunea de acum: H” și „Aplicația s-a oprit … O
    repornesc” → „pornire” 10 minute. Înaintea celui mai vechi eveniment: „necunoscut”."""
    ev = sorted(({"ts": int(e.get("ts", 0)) * 1000, "msg": str(e.get("msg", ""))} for e in (evenimente or []) if e.get("ts")),
                key=lambda e: e["ts"])
    seg, build, clasa, pornire_pana, proba_pana, proba_la_teste = [], None, "necunoscut", None, None, False
    tests = inst = resp = repornit = 0
    t_prev = None
    cel_mai_vechi = ev[0]["ts"] if ev else None

    def adauga(a, b, cl, bd):
        if b > a:
            seg.append([a, b, cl, bd])

    for e in ev:
        if t_prev is not None:
            # pornirea expiră după 10 minute chiar dacă nu vine niciun eveniment
            if clasa == "pornire" and pornire_pana is not None and pornire_pana < e["ts"]:
                adauga(t_prev, pornire_pana, "pornire", build)
                adauga(pornire_pana, e["ts"], "normal", build)
            else:
                adauga(t_prev, e["ts"], clasa, build)
        m = e["msg"]
        if m.startswith("Cod nou detectat"):
            # run.py: dacă testele pornesc cât o actualizare e încă în probă, o respingere repornește aplicația pe versiunea bună
            proba_la_teste = proba_pana is not None
            clasa = "teste"
            tests += 1
        elif m.startswith("Actualizare instalată"):
            build, clasa, pornire_pana, proba_pana = _hash_din(m) or build, "pornire", e["ts"] + PORNIRE_MS, e["ts"] + PORNIRE_MS
            inst += 1
        elif m.startswith("Versiunea") and "merge bine" in m:
            build, clasa, proba_pana = (m.split()[1] if len(m.split()) > 1 else build), "normal", None
        elif m.startswith("Actualizare respinsă"):
            r = _RE_REVIN.search(m)
            if r:
                build = r.group(1).rsplit("-", 1)[-1] or build
            if proba_pana is not None and (clasa == "pornire" or proba_la_teste or "aplicația" in m):
                clasa, pornire_pana = "pornire", e["ts"] + PORNIRE_MS        # repornită pe versiunea bună
            else:
                clasa = "normal"                                              # aplicația rămâne pe codul care rula
            proba_pana, proba_la_teste = None, False
            resp += 1
        elif m.startswith("Pornit."):
            hm = re.search(r"Versiunea de acum:\s*([0-9a-f]{6,})", m)
            build = hm.group(1) if hm else build
            clasa, pornire_pana = "pornire", e["ts"] + PORNIRE_MS
            repornit += 1
        elif m.startswith("Aplicația s-a oprit"):
            clasa, pornire_pana = "pornire", e["ts"] + PORNIRE_MS
            repornit += 1
        t_prev = e["ts"]
    if t_prev is not None:
        sf = max(t1, t_prev)
        if clasa == "pornire" and pornire_pana is not None and pornire_pana < sf:
            adauga(t_prev, pornire_pana, "pornire", build)
            adauga(pornire_pana, sf, "normal", build)
        else:
            adauga(t_prev, sf, clasa, build)
    if cel_mai_vechi is None:
        seg = [[t0, t1, "necunoscut", None]]
    elif cel_mai_vechi > t0:
        seg.insert(0, [t0, cel_mai_vechi, "necunoscut", None])
    # numai evenimentele din fereastră se numără
    in_f = [e for e in ev if t0 <= e["ts"] < t1]
    return {"segmente": seg, "cel_mai_vechi_ms": cel_mai_vechi,
            "numar": {"teste": sum(1 for e in in_f if e["msg"].startswith("Cod nou detectat")),
                      "instalari": sum(1 for e in in_f if e["msg"].startswith("Actualizare instalată")),
                      "respingeri": sum(1 for e in in_f if e["msg"].startswith("Actualizare respinsă")),
                      "reporniri": sum(1 for e in in_f if e["msg"].startswith(("Pornit.", "Aplicația s-a oprit")))},
            "toate": {"teste": tests, "instalari": inst, "respingeri": resp, "reporniri": repornit}}


def clasa_la(seg: list, ts: int, starturi: list | None = None):
    """(clasă, build) pentru momentul ts (căutare binară pe segmentele sortate și contigue)."""
    st = starturi if starturi is not None else [x[0] for x in seg]
    i = bisect.bisect_right(st, ts) - 1
    if 0 <= i < len(seg) and seg[i][0] <= ts < seg[i][1]:
        return seg[i][2], seg[i][3]
    return "necunoscut", None


def _q(v: list, p: float):
    return cp.cuantila(v, p) if v else None


def _r(x, n=1):
    return None if x is None else round(float(x), n)


def _statistici(v: list) -> dict:
    v = [float(x) for x in v if x is not None]
    if not v:
        return {"n": 0, "mediu": None, "p95": None, "max": None}
    return {"n": len(v), "mediu": _r(sum(v) / len(v)), "p95": _r(_q(v, 0.95)), "max": _r(max(v))}


def _exista(con, t: str) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name = ?", (t,)).fetchone() is not None


def _evenimente(db: Path) -> list:
    try:
        return (json.loads((Path(db).parent / "supraveghetor.json").read_text(encoding="utf-8")) or {}).get("evenimente") or []
    except Exception:                                   # noqa: BLE001
        return []


def tabel(con, t0: int, t1: int, evenimente: list, nuclee: int | None = None) -> dict:
    """Tabelul S1 pe fereastra [t0, t1) (ms), pe toate minutele și pe clase; plus rândurile pe build."""
    iv = intervale(evenimente, t0, t1)
    seg = iv["segmente"]
    st0 = [x[0] for x in seg]
    out = {"versiune": VERSIUNE, "fereastra": [int(t0), int(t1)], "ore": _r((t1 - t0) / H, 2),
           "supraveghetor": {"evenimente_de_la": iv["cel_mai_vechi_ms"], **iv["numar"]}}
    # ---------- minutele măsurate ----------
    rows = con.execute("SELECT ts, cpu_total, cpu_app, ram_liber_gb, angajat_gb, ram_app_mb, disc_liber_gb, gpu_util, vram_folosit_mb, "
                       "gpu_temp FROM st_masuratori WHERE ts >= ? AND ts < ? ORDER BY ts", (int(t0), int(t1))).fetchall() \
        if _exista(con, "st_masuratori") else []
    if nuclee is None and _exista(con, "st_cheie"):
        try:
            hw = json.loads((con.execute("SELECT valoare FROM st_cheie WHERE cheie = 'hardware'").fetchone() or ["{}"])[0])
            nuclee = int(hw.get("nuclee_logice") or 0) or None
        except Exception:                               # noqa: BLE001
            nuclee = None
    nuclee = nuclee or 1
    # segmentele de build (același hash poate reveni după o respingere: rânduri separate, în ordine)
    b_ord = []
    for a, b, cl, bd in seg:
        if b <= t0 or a >= t1 or not bd:
            continue
        if not b_ord or b_ord[-1]["build"] != bd:
            b_ord.append({"build": bd, "de_la": int(max(a, t0)), "pana_la": int(min(b, t1))})
        else:
            b_ord[-1]["pana_la"] = int(min(b, t1))

    def seg_build(ts):
        for i, x in enumerate(b_ord):
            if x["de_la"] <= ts < x["pana_la"]:
                return i
        return None
    pe = {c: [] for c in CLASE}
    pe_build: dict = {}
    for r in rows:
        cl, bd = clasa_la(seg, int(r[0]), st0)
        pe[cl].append(r)
        if cl == "normal" and bd:
            i = seg_build(int(r[0]))
            if i is not None:
                pe_build.setdefault(i, []).append(r)
    asteptate = max(0, int((t1 - t0) // MIN))
    out["minute"] = {"masurate": len(rows), "asteptate": asteptate,
                     "acoperire_pct": _r(100 * len(rows) / asteptate, 1) if asteptate else None,
                     "pe_clasa": {c: len(pe[c]) for c in CLASE}}

    def cpu(rr):
        tot = _statistici([x[1] for x in rr])
        app = _statistici([x[2] for x in rr])
        # secunde-procesor ale aplicației pe oră: % din toată mașina × nuclee logice × 3.600 s
        app["cpu_s_pe_ora"] = _r(app["mediu"] / 100 * nuclee * 3600, 0) if app["mediu"] is not None else None
        return {"total": tot, "aplicatie": app}
    out["procesor"] = {"toate": cpu(rows), **{c: cpu(pe[c]) for c in CLASE if pe[c]},
                       "nuclee_logice": nuclee,
                       "nota": "procesorul aplicației = % din toată mașina (toate nucleele logice); cpu_s_pe_ora = secunde-procesor pe oră"}

    def mx(i, f=max):
        v = [x[i] for x in rows if x[i] is not None]
        return _r(f(v), 1) if v else None
    out["memorie"] = {"ram_app_max_mb": mx(5), "angajat_max_gb": mx(4, max), "ram_liber_min_gb": mx(3, min), "disc_liber_min_gb": mx(6, min),
                      "vram_max_mb": mx(8), "gpu_util_mediu": _r(sum(x[7] for x in rows if x[7] is not None) / max(1, sum(1 for x in rows if x[7] is not None)), 1)
                      if any(x[7] is not None for x in rows) else None, "gpu_util_max": mx(7), "gpu_temp_max": mx(9)}
    # ---------- latența (histogramele la 10 minute, clasa = majoritatea minutelor ferestrei) ----------
    lat = {}
    erori_pasi = {}
    fer_build: dict = {}
    if _exista(con, "performanta"):
        for fer, pas, n, err, mxm, hist in con.execute("SELECT fereastra, pas, n, erori, max_ms, hist FROM performanta WHERE fereastra >= ? "
                                                       "AND fereastra < ? AND pas != 'proces'", (int(t0), int(t1))):
            voturi: dict = {}
            for k in range(10):
                c_, b_ = clasa_la(seg, int(fer) + k * MIN + MIN // 2, st0)
                voturi[(c_, b_)] = voturi.get((c_, b_), 0) + 1
            (cl, bd) = max(voturi.items(), key=lambda kv: kv[1])[0]
            try:
                h = {str(k): int(v) for k, v in json.loads(hist or "{}").items()}
            except Exception:                           # noqa: BLE001
                h = {}
            erori_pasi[pas] = erori_pasi.get(pas, 0) + int(err or 0)
            if pas not in PASI_LATENTA:
                continue
            for cheie in ("toate", cl):
                d = lat.setdefault(pas, {}).setdefault(cheie, {"n": 0, "hist": {}, "max": 0.0})
                d["n"] += int(n or 0)
                d["max"] = max(d["max"], float(mxm or 0.0))
                for k, v in h.items():
                    d["hist"][k] = d["hist"].get(k, 0) + v
            i = seg_build(int(fer) + 5 * MIN) if cl == "normal" and bd else None
            if i is not None:
                d = fer_build.setdefault(i, {}).setdefault(pas, {"n": 0, "hist": {}, "max": 0.0})
                d["n"] += int(n or 0)
                d["max"] = max(d["max"], float(mxm or 0.0))
                for k, v in h.items():
                    d["hist"][k] = d["hist"].get(k, 0) + v

    def cuant(d):
        m = d["max"] or None
        return {"n": d["n"], "p50_ms": _r(cp.cuantila_hist(d["hist"], 0.50, m), 0), "p95_ms": _r(cp.cuantila_hist(d["hist"], 0.95, m), 0),
                "p99_ms": _r(cp.cuantila_hist(d["hist"], 0.99, m), 0), "max_ms": _r(m, 0)}
    out["latenta"] = {pas: {cl: cuant(d) for cl, d in v.items()} for pas, v in lat.items()}
    # ---------- debitul (același volum de muncă) ----------
    deb = {"ore": _r((t1 - t0) / H, 2)}
    for pas in ("bara", "decizie_dupa_inchidere", "tick", "stiri"):
        d = (lat.get(pas) or {}).get("toate")
        deb[f"{pas}_n"] = d["n"] if d else 0
    if _exista(con, "lab_scenarii_decizie"):
        rr = con.execute("SELECT ts, COUNT(*) FROM lab_scenarii_decizie WHERE ts >= ? AND ts < ? GROUP BY ts", (int(t0), int(t1))).fetchall()
        deb["oportunitati_evaluate"] = int(sum(x[1] for x in rr))
        deb["bare_cu_oportunitati"] = len(rr)
        deb["oportunitati_pe_ora"] = _r(deb["oportunitati_evaluate"] / max(1e-9, (t1 - t0) / H), 1)
        deb["piete_pe_bara_mediana"] = _r(cp.cuantila([x[1] for x in rr], 0.5), 0) if rr else None
    out["debit"] = deb
    # ---------- timpul de antrenare ----------
    ant = {}
    if _exista(con, "neuronal_profil"):
        pr: dict = {}
        for retea, sec in con.execute("SELECT retea, secunde FROM neuronal_profil WHERE ts >= ? AND ts < ? AND secunde IS NOT NULL", (int(t0), int(t1))):
            pr.setdefault(str(retea), []).append(float(sec))
        ant = {k: {"n": len(v), "mediana_s": _r(_q(v, 0.5), 2), "p95_s": _r(_q(v, 0.95), 2), "max_s": _r(max(v), 2)} for k, v in pr.items()}
    out["antrenare"] = ant
    # ---------- erorile ----------
    err = {"pasi_motor": {k: v for k, v in erori_pasi.items() if v}, "pasi_motor_total": int(sum(erori_pasi.values())),
           "respingeri_supraveghetor": iv["numar"]["respingeri"], "reporniri": iv["numar"]["reporniri"]}
    if _exista(con, "acad_puls"):
        err["coordonator"] = [{"cheie": k, "scris_la": int(t), "mesaj": str(v)[:160]} for k, v, t in
                              con.execute("SELECT cheie, valoare, scris_la FROM acad_puls WHERE cheie LIKE 'eroare%' AND scris_la >= ? AND scris_la < ? "
                                          "ORDER BY scris_la DESC", (int(t0), int(t1)))]
    if _exista(con, "st_cheie"):
        err["statie"] = [{"cheie": k, "scris_la": int(t), "mesaj": str(v)[:160]} for k, v, t in
                         con.execute("SELECT cheie, valoare, scris_la FROM st_cheie WHERE cheie LIKE 'eroare%' AND scris_la >= ? AND scris_la < ?",
                                     (int(t0), int(t1)))]
    out["erori"] = err
    # ---------- acoperirea datelor ----------
    acop = {}
    if _exista(con, "spread_istoric"):
        rr = con.execute("SELECT ts, COUNT(*) FROM spread_istoric WHERE ts >= ? AND ts < ? GROUP BY ts", (int(t0), int(t1))).fetchall()
        ore_ast = max(1, int((t1 - t0) // H))
        if rr:
            mxs = max(x[1] for x in rr)
            acop["cotatii_orare"] = {"ore_cu_cotatii": len(rr), "ore_asteptate": ore_ast, "simboluri_max": int(mxs),
                                     "simboluri_mediana": _r(cp.cuantila([x[1] for x in rr], 0.5), 0),
                                     "acoperire_pct": _r(100 * sum(x[1] for x in rr) / (mxs * ore_ast), 1),
                                     "ultima_ora": int(max(x[0] for x in rr))}
        else:
            acop["cotatii_orare"] = {"ore_cu_cotatii": 0, "ore_asteptate": ore_ast}
    out["acoperire_date"] = acop
    # ---------- pe build (numai minutele „normale”) ----------
    rez = []
    for i, x in enumerate(b_ord):
        rr = pe_build.get(i, [])
        c = cpu(rr)
        lb = fer_build.get(i, {})
        rez.append({**x, "minute_normale": len(rr), "cpu_total_mediu": c["total"]["mediu"], "cpu_total_p95": c["total"]["p95"],
                    "cpu_app_mediu": c["aplicatie"]["mediu"], "cpu_app_s_pe_ora": c["aplicatie"]["cpu_s_pe_ora"],
                    "ram_app_max_mb": _r(max((r[5] for r in rr if r[5] is not None), default=0) or None, 0),
                    **{f"{p}_p95_ms": cuant(lb[p])["p95_ms"] for p in ("bucla", "bara_pana_la_decizie") if p in lb}})
    out["pe_build"] = rez
    return out


def raport(db, acum_ms: int | None = None, ore: int = 24, evenimente: list | None = None, cache: bool = True) -> dict:
    """Tabelul S1 pe ultimele `ore` (implicit 24 h); calculat cel mult o dată la 10 minute (cache în memorie)."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    cheie = (str(db), int(ore))
    with _lacat:
        c = _cache.get(cheie)
        if cache and c and time.time() - c[0] < CACHE_S and acum_ms is None:
            return c[1]
    t_start = time.time()
    t1 = acum // MIN * MIN
    t0 = t1 - int(ore) * H
    ev = evenimente if evenimente is not None else _evenimente(Path(db))
    con = sqlite3.connect(f"file:{Path(db).as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        r = tabel(con, t0, t1, ev)
    finally:
        con.close()
    r["as_of"] = acum
    r["durata_ms"] = int((time.time() - t_start) * 1000)
    r["nota"] = ("S1 (06 §6): numai citire. „teste” = minutele în care supraveghetorul rula suita (~20 min pe încărcare) pe aceeași "
                 "mașină; „pornire” = primele 10 minute după o (re)pornire. „Același volum de muncă”: procesorul aplicației în secunde-procesor "
                 "pe oră (= pe bară decisă), lângă debit.")
    if acum_ms is None:
        with _lacat:
            _cache[cheie] = (time.time(), r)
    return r


def text_tabel(r: dict) -> str:
    """Tabelul în Markdown (pentru COMPANY_PROGRESS.md)."""
    P = r.get("procesor") or {}
    L = r.get("latenta") or {}

    def c(cl, k, f):
        return (((P.get(cl) or {}).get(k) or {}).get(f))

    def lt(p, cl, f):
        return ((L.get(p) or {}).get(cl) or {}).get(f)
    linii = ["| Măsura | Toate minutele | Normal | Teste supraveghetor | Pornire |", "|---|---|---|---|---|"]
    mn = (r.get("minute") or {}).get("pe_clasa") or {}
    linii.append(f"| Minute măsurate | {(r.get('minute') or {}).get('masurate')} / {(r.get('minute') or {}).get('asteptate')} | "
                 f"{mn.get('normal', 0)} | {mn.get('teste', 0)} | {mn.get('pornire', 0)} |")
    for k, et in (("total", "Procesor total"), ("aplicatie", "Procesor aplicație")):
        linii.append(f"| {et}: mediu / p95 / max (%) | " + " | ".join(
            f"{c(cl, k, 'mediu')} / {c(cl, k, 'p95')} / {c(cl, k, 'max')}" for cl in ("toate", "normal", "teste", "pornire")) + " |")
    linii.append("| Aplicația: secunde-procesor pe oră | " + " | ".join(str(c(cl, "aplicatie", "cpu_s_pe_ora")) for cl in ("toate", "normal", "teste", "pornire")) + " |")
    for p, et in (("bucla", "Bucla (stopuri)"), ("bara_pana_la_decizie", "Bară → decizie"), ("decizie_dupa_inchidere", "Închidere → decizie")):
        linii.append(f"| {et}: p50 / p95 / p99 (ms) | " + " | ".join(
            f"{lt(p, cl, 'p50_ms')} / {lt(p, cl, 'p95_ms')} / {lt(p, cl, 'p99_ms')}" for cl in ("toate", "normal", "teste", "pornire")) + " |")
    return "\n".join(linii)
