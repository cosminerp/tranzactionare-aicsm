"""[Cererea lui Cosmin, 23.12] „Direcția calculată” (6 h) și prognoza M26 (1 h) față în față cu pozițiile deschise: ce spune fiecare acum,
de ce nu există poziție și cât ar fi făcut cine le-ar fi urmat, după costuri. Numai citire; nu trimite ordine și nu schimbă alegerea.

Urmărirea e virtuală, pe registrele care există deja: `lectii` (analogii_m31.db) la 6 h și `economic` (m26/zi/*.db) la 1 h, 1.000 USD pe caz.
Un caz fără rezultat rămâne „în așteptare”, nu zero."""
from __future__ import annotations

import json
import math
import sqlite3
import threading
import time
import zlib
from collections import defaultdict
from contextlib import closing
from pathlib import Path

ALIAS = {"XBT": "BTC", "XDG": "DOGE"}
COST_MIC_PB = 25.0
_cache: dict = {}
_lacat = threading.Lock()


def _ro(f):
    return sqlite3.connect(f"file:{Path(f).as_posix()}?mode=ro", uri=True, timeout=10)


def simbol(id_: str) -> str | None:
    """PF_XBTUSD → BTC/USD:USD; numai contractele perpetue, celelalte nu au poziții în contul de simulare."""
    if not (str(id_).startswith("PF_") and str(id_).endswith("USD")):
        return None
    b = id_[3:-3]
    return f"{ALIAS.get(b, b)}/USD:USD"


def rezumat(cazuri) -> dict:
    """cazuri: (zi, brut_pb, net_pb). `corect` = sensul nimerit, înainte de costuri; mișcarea zero nu se numără la sens."""
    v = list(cazuri)
    if not v:
        return {"n": 0, "corect_pct": None, "net_mediu_pb": None, "net_usd": None, "pe_zi": []}
    cu = [b for _, b, _ in v if b != 0]
    z = defaultdict(list)
    for zi, _, n in v:
        z[zi].append(n)
    return {"n": len(v), "corect_pct": round(100 * sum(b > 0 for b in cu) / len(cu), 1) if cu else None, "brut_mediu_pb": round(math.fsum(b for _, b, _ in v) / len(v), 1),
            "net_mediu_pb": round(math.fsum(n for _, _, n in v) / len(v), 1), "net_usd": round(math.fsum(n for _, _, n in v) / 10, 2),
            "pe_zi": [{"zi": k, "n": len(q), "net_usd": round(math.fsum(q) / 10, 2)} for k, q in sorted(z.items())]}


TREPTE = ((.5, .55), (.55, .6), (.6, .7), (.7, .8), (.8, 1.01))


def siguranta(perechi) -> list:
    """perechi: (siguranța spusă de model pentru sensul lui, 1 dacă l-a nimerit). Ce a promis față de ce s-a întâmplat."""
    out = []
    v = list(perechi)
    for a, b in TREPTE:
        q = [(p, y) for p, y in v if a <= p < b]
        out.append({"de_la": a, "pana_la": min(b, 1.0), "n": len(q), "spus_pct": round(100 * sum(p for p, _ in q) / len(q), 1) if q else None,
                    "nimerit_pct": round(100 * sum(y for _, y in q) / len(q), 1) if len(q) >= 30 else None})
    return out


def masurat(trepte, p):
    """Frecvența măsurată a treptei în care cade siguranța p; None sub 30 de cazuri."""
    return next((t["nimerit_pct"] for t in trepte if t["de_la"] <= p < t["pana_la"] + (0.011 if t["pana_la"] == 1.0 else 0)), None)


def _zi(t):
    return time.strftime("%Y-%m-%d", time.gmtime(t))


def _directia(data_dir, de, acum):
    f = Path(data_dir) / "analogii_m31.db"
    ist, acum_, cal = [], {}, []
    if not f.exists():
        return ist, acum_, None, []
    with closing(_ro(f)) as c:
        ult = c.execute("SELECT MAX(ora) FROM lectii WHERE ora <= ?", (acum,)).fetchone()[0]
        for i, ora, p, s, cost, r in c.execute("SELECT id, ora, p, sens, cost, rezultat FROM lectii WHERE id >= 'PF_' AND id < 'PG' AND ora >= ? AND ora <= ?", (de, acum)):
            k = simbol(i)
            if k is None or s not in (-1, 1):
                continue
            if ora == ult:
                acum_[k] = {"sens": s, "p": round(p if s > 0 else 1 - p, 3), "cost_pb": round(cost, 1)}
            if r is not None and math.isfinite(r) and abs(r) < 5000 and cost is not None:
                ist.append((k, ora, _zi(ora), r * s, r * s - cost, s, cost))
                if r != 0:
                    cal.append((p if s > 0 else 1 - p, int(r * s > 0)))
    return ist, acum_, ult, siguranta(cal)


def _m26(data_dir, de, acum):
    import numpy as np
    from .model_m26 import IE
    dos, ist, acum_, ult, cal, liste = Path(data_dir) / "m26", [], {}, None, [], {}

    def matrice(forma, blob):
        n, k = json.loads(forma)
        b = zlib.decompress(blob)
        return np.frombuffer(b, {8: np.float64, 4: np.float32, 2: np.float16}[len(b) // max(n * k, 1)]).reshape(n, k)
    if (dos / "observator.db").exists():
        with closing(_ro(dos / "observator.db")) as m:
            liste = {v: json.loads(l) for v, l in m.execute("SELECT v, lista FROM simboluri")}
    fis = [f for f in sorted((dos / "zi").glob("*.db")) if f.stem >= _zi(de)]
    for f in fis:
        with closing(_ro(f)) as c:
            u = {}
            for r in c.execute("SELECT forecast_id, simbol, emitted_at, alegere, net_long, net_short, costs FROM economic WHERE emitted_at >= ? AND emitted_at <= ? ORDER BY revizie", (de, acum)):
                u[r[0]] = r
            P = {}
            for t, v, fo, bl in c.execute("SELECT minut, simboluri_v, o_forma, o FROM prognoza WHERE minut % 3600 = 0 AND minut >= ? AND minut <= ?", (de, acum)):
                P.update({(s, t): float(x) for s, x in zip(liste.get(v, []), matrice(fo, bl)[:, IE["p_crestere"]])})
            for _, s, t, al, nl, ns, co in u.values():
                n = nl if al == 1 else ns if al == -1 else None
                try:
                    k = json.loads(co or "{}")
                    cost = (float(k["spread_intrare_pb"]) + float(k["spread_iesire_pb"])) / 2 + 2 * float(k.get("comision_pb_latura", 8.0))
                except (ValueError, KeyError, TypeError):
                    continue
                x = P.get((s, t))
                if x is not None and math.isfinite(x) and nl is not None and ns is not None and nl != ns:      # sensul spus de probabilitate, cu sau fără alegere
                    brut = (nl if x >= .5 else ns) + cost
                    if brut:
                        cal.append((max(x, 1 - x), int(brut > 0)))
                if n is not None and math.isfinite(n):
                    ist.append((s, t, _zi(t), n + cost, n, al, cost))
    if fis and liste:
        with closing(_ro(fis[-1])) as c:
            r = c.execute("SELECT minut, simboluri_v, o_forma, o, alegere FROM prognoza WHERE minut % 3600 = 0 AND minut <= ? ORDER BY minut DESC LIMIT 1", (acum,)).fetchone()
            if r and r[1] in liste:
                ult = r[0]
                for s, o, al in zip(liste[r[1]], matrice(r[2], r[3]), np.frombuffer(zlib.decompress(r[4]), np.int8)):
                    p = float(o[IE["p_crestere"]])
                    if math.isfinite(p):
                        acum_[s] = {"sens": 1 if p >= .5 else -1, "p": round(max(p, 1 - p), 3), "ales": bool(al)}
    return ist, acum_, ult, siguranta(cal)


def _motor(db, de, acum):
    poz, dec, tr = {}, {}, []
    with closing(_ro(db)) as c:
        t = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "trades" in t:
            for s, side, ts in c.execute("SELECT symbol, side, entry_ts FROM trades WHERE mode = 'simulare' AND exit_ts IS NULL"):
                poz[s] = 1 if side == "long" else -1
            tr = c.execute("SELECT symbol, side, entry_ts, pnl FROM trades WHERE mode = 'simulare' AND exit_ts IS NOT NULL AND entry_ts >= ? AND exit_ts <= ?", (de * 1000, acum * 1000)).fetchall()
        if "m19_decizii" in t:
            b = c.execute("SELECT MAX(bara_ts) FROM m19_decizii").fetchone()[0]
            for s, el, es, ts in c.execute("SELECT simbol, e_long_pb, e_short_pb, ts FROM m19_decizii WHERE bara_ts = ? ORDER BY ts", (b,)) if b else ():
                dec[s] = (el, es, ts)
    return poz, dec, tr


def _motiv(poz, d):
    if poz:
        return "poziție deschisă"
    if d is None:
        return "nu a trecut de filtrele de piață (volum, spread sau program)"
    e = [x for x in d[:2] if x is not None]
    if not e:
        return "estimarea după costuri lipsește"
    return f"estimarea după costuri e {max(e):.1f} pb".replace(".", ",") + (", deci nu acoperă costul" if max(e) <= 0 else ", dar portofoliul nu a ales-o")


def calculeaza(data_dir, db, acum=None, zile=7) -> dict:
    acum = int(time.time() if acum is None else acum)
    de = acum - int(zile) * 86400
    er = []

    def sigur(f, gol, nume):
        try:
            return f()
        except Exception as ex:  # noqa: BLE001 — o sursă lipsă nu le ascunde pe celelalte
            er.append(f"{nume}: {type(ex).__name__}")
            return gol
    d_i, d_a, d_t, d_s = sigur(lambda: _directia(data_dir, de, acum), ([], {}, None, []), "direcția")
    m_i, m_a, m_t, m_s = sigur(lambda: _m26(data_dir, de, acum), ([], {}, None, []), "M26")
    poz, dec, tr = sigur(lambda: _motor(db, de, acum), ({}, {}, []), "motorul")
    for a, tr_ in ((d_a, d_s), (m_a, m_s)):
        for x in a.values():
            x["masurat_pct"] = masurat(tr_, x["p"])
    D = {(k, t): s for k, t, _, _, _, s, _ in d_i}
    c3 = lambda v: rezumat((x[2], x[3], x[4]) for x in v)
    acord = [x for x in m_i if D.get((x[0], x[1])) == x[5]]
    t = defaultdict(list)
    for s, side, ts, pnl in tr:
        t[_zi(ts / 1000)].append(float(pnl or 0))
    pt = [x for q in t.values() for x in q]
    rand = []
    for s in sorted(set(d_a) & set(m_a) | set(poz)):
        d, m = d_a.get(s), m_a.get(s)
        rand.append({"piata": s.split("/")[0], "directia": d, "m26": m, "acord": bool(d and m and d["sens"] == m["sens"]), "pozitie": poz.get(s, 0), "motiv": _motiv(poz.get(s), dec.get(s)),
                     "estimare_pb": max((x for x in dec[s][:2] if x is not None), default=None) if s in dec else None})
    rand.sort(key=lambda r: (not r["pozitie"], r["estimare_pb"] is None, -(r["estimare_pb"] or 0), r["piata"]))
    return {"calculat_la": acum, "zile": int(zile), "directia_la": d_t, "m26_la": m_t, "erori": er, "piete": rand, "siguranta": {"directia": d_s, "m26": m_s},
            "numarate": {"cu_ambele": len(set(d_a) & set(m_a)), "de_acord": sum(r["acord"] for r in rand), "pozitii": len(poz), "alese_m26": sum(x["ales"] for x in m_a.values())},
            "urmat": [{"nume": "Direcția calculată, 6 ore", **c3(d_i)}, {"nume": "Direcția calculată, cost sub 25 pb", **c3([x for x in d_i if x[6] <= COST_MIC_PB])}, {"nume": "M26, o oră, piețele alese", **c3(m_i)},
                      {"nume": "M26, cost sub 25 pb", **c3([x for x in m_i if x[6] <= COST_MIC_PB])}, {"nume": "Ambele de acord, alese de M26", **c3(acord)}],
            "contul": {"n": len(pt), "net_usd": round(math.fsum(pt), 2), "plus_pct": round(100 * sum(x > 0 for x in pt) / len(pt), 1) if pt else None, "pe_zi": [{"zi": k, "n": len(q), "net_usd": round(math.fsum(q), 2)} for k, q in sorted(t.items())]}}


def raspuns(data_dir, db, acum=None) -> dict:
    """Pentru pagină: rezultatul de cel mult 10 minute; un singur calcul odată, cererile suprapuse primesc ultimul rezultat."""
    v = _cache.get("r")
    if v and time.time() - v[0] < 600:
        return v[1]
    if not (_lacat.acquire(timeout=25) if v is None else _lacat.acquire(blocking=False)):
        return v[1] if v else {"eroare": "calculul e în curs"}
    try:
        v = _cache.get("r")
        if v and time.time() - v[0] < 600:
            return v[1]
        r = calculeaza(data_dir, db, acum)
        _cache["r"] = (time.time(), r)
        return r
    finally:
        _lacat.release()
