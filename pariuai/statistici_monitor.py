"""[Monitor] Statisticile primei pagini (Cosmin, 15.12.2026: „mai multe statistici pe prima pagină, evoluția direcției etc.”).

Toate se citesc pe o conexiune SEPARATĂ, numai pentru citire (mode=ro), la baza motorului — fără lacătul Python al motorului
(contenția pe lacăt a ținut odată bucla principală ~15 min) — și se recalculează cel mult o dată la CACHE_S:
- direcția corectă pe zile UTC (14 zile): toate vocile la un loc, prima copie a fiecărei prognoze, semnul semnalului vs. semnul
  mișcării realizate (mișcarea 0 nu se judecă); martorul „toate LONG” pe aceleași cazuri;
- vocile: % corect pe ultimele 24 h vs. cele 24 h dinainte (evoluția), din radar_tranzactii.directie_voci;
- rezultatul simulat pe zile: net USD, număr de tranzacții închise, LONG / SHORT, % câștigătoare;
- capitalul simulat la sfârșitul fiecărei zile (tabelul equity);
- eroarea prognozelor M26 pe zile (scor Brier mediu al modelului online; mai mic = mai bine) și numărul de exemple notate.
"""
from __future__ import annotations

import sqlite3
import time
from contextlib import closing
from pathlib import Path

ZI_MS = 86_400_000
ZILE = 14
CACHE_S = 300
_cache = {}


def _ro(path) -> sqlite3.Connection:
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)


def _zi(ms: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ms / 1000))


def directie_zile(con, acum_ms: int) -> list[dict]:
    a = (acum_ms // ZI_MS - ZILE + 1) * ZI_MS
    rows = con.execute("SELECT ts, symbol, voice, signal, realized FROM predictions WHERE evaluated = 1 AND ts >= ? AND "
                       "realized IS NOT NULL AND signal IS NOT NULL ORDER BY id", (a,)).fetchall()
    vazut, zile = set(), {}
    if any(v == "ansamblu" for _, _, v, _, _ in rows):       # decizia AI (ansamblul) când există; altfel toate vocile la un loc
        rows = [x for x in rows if x[2] == "ansamblu"]
    for ts, sym, voc, sig, r in rows:
        k = (ts, sym, voc)
        if k in vazut:
            continue
        vazut.add(k)
        try:
            sig, r = float(sig), float(r)
        except (TypeError, ValueError):
            continue
        if sig == 0 or r == 0 or sig != sig or r != r:
            continue
        z = zile.setdefault(_zi(ts), [0, 0, 0])
        z[0] += 1
        z[1] += (sig > 0) == (r > 0)
        z[2] += r > 0
    return [dict(zi=z, n=v[0], corect_pct=round(100 * v[1] / v[0], 1), toate_long_pct=round(100 * v[2] / v[0], 1))
            for z, v in sorted(zile.items())]


def rezultat_zile(con, acum_ms: int, mod: str) -> list[dict]:
    """Episoade închise, după ziua ieșirii. Toate fluxurile jurnalizate până la citire.
    Nu se confundă cu fluxurile de numerar ale zilei sau cu profitul total al contului.
    """
    import math
    a = (acum_ms // ZI_MS - ZILE + 1) * ZI_MS
    out = {}
    sql = """SELECT t.exit_ts, t.side, SUM(j.suma_usd),
           COUNT(CASE WHEN j.tip='comision_intrare' THEN 1 END),
           COUNT(CASE WHEN j.tip='pnl_realizat' THEN 1 END),
           COUNT(CASE WHEN j.tip='comision_iesire' THEN 1 END),
           COUNT(j.trade_id), COUNT(j.suma_usd),
           COUNT(CASE WHEN j.simbol IS NOT t.symbol OR typeof(j.suma_usd) NOT IN ('real','integer') THEN 1 END)
        FROM trades t LEFT JOIN jurnal_contabil j
          ON j.trade_id=t.id AND j.mod=t.mode AND j.ts<=?
          AND j.tip IN ('pnl_realizat','finantare','comision_intrare','comision_iesire')
        WHERE t.mode=? AND t.exit_ts BETWEEN ? AND ? GROUP BY t.id ORDER BY t.exit_ts, t.id"""
    for ex, side, pnl, intr, inch, com, total, valide, gresite in con.execute(sql, (acum_ms, mod, a, acum_ms)):
        z = out.setdefault(_zi(ex), dict(net=0.0, n=0, long=0, short=0, castig=0, egal=0, lipsa=0, plus=0.0, minus=0.0))
        if not intr or not inch or inch != com or total != valide or gresite or pnl is None or not math.isfinite(pnl):
            z["lipsa"] += 1
            continue
        pnl = round(float(pnl), 10)
        z["net"] += pnl
        z["n"] += 1
        z["long" if str(side).lower() in ("long", "buy", "1") else "short"] += 1
        z["castig"] += pnl > 0
        z["egal"] += pnl == 0
        z["plus" if pnl > 0 else "minus"] += pnl
    return [dict(zi=z, net_usd=round(v["net"], 10) if v["n"] else None, tranzactii=v["n"], long=v["long"], short=v["short"],
                 castigatoare=v["castig"], zero=v["egal"], excluse_jurnal=v["lipsa"],
                 suma_castiguri=round(v["plus"], 10), suma_pierderi=round(v["minus"], 10),
                 castigatoare_pct=round(100 * v["castig"] / v["n"], 2) if v["n"] else None) for z, v in sorted(out.items())]


def capital_zile(con, acum_ms: int, mod: str) -> list[dict]:
    a = (acum_ms // ZI_MS - ZILE + 1) * ZI_MS
    out = {}
    for ts, eq in con.execute("SELECT ts, equity FROM equity WHERE mode = ? AND ts >= ? ORDER BY ts", (mod, a)):
        out[_zi(ts)] = float(eq)                                   # ultima valoare a zilei
    return [dict(zi=z, capital=round(v, 2)) for z, v in sorted(out.items())]


def m26_zile(dosar: Path, acum_s: int) -> list[dict]:
    f = Path(dosar) / "generatii.db"
    if not f.exists():
        return []
    a = (acum_s // 86400 - ZILE + 1) * 86400
    out = {}
    with closing(_ro(f)) as c:
        for m, n, br in c.execute("SELECT minut, n, brier FROM scor WHERE cand_id = 'campion' AND minut >= ? AND n > 0", (a,)):
            z = out.setdefault(time.strftime("%Y-%m-%d", time.gmtime(m)), [0, 0.0])
            z[0] += n
            z[1] += br
    return [dict(zi=z, exemple=v[0], brier=round(v[1] / v[0], 4)) for z, v in sorted(out.items()) if v[0]]


def calculeaza(engine, data_dir: Path, acum: float | None = None, forteaza: bool = False) -> dict:
    acum = time.time() if acum is None else acum
    t, d = _cache.get("v", (0.0, None))
    if d is not None and not forteaza and acum - t < CACHE_S:
        return d
    acum_ms = int(acum * 1000)
    mod = (getattr(engine, "s", None) or {}).get("mod", "simulare")
    d = dict(calculat_la=acum, zile=ZILE, mod=mod)
    try:
        with closing(_ro(engine.store.path)) as con:
            for k, fn in (("directie", lambda: directie_zile(con, acum_ms)), ("rezultat", lambda: rezultat_zile(con, acum_ms, mod)),
                          ("capital", lambda: capital_zile(con, acum_ms, mod))):
                try:
                    d[k] = fn()
                except Exception as e:  # noqa: BLE001
                    d[k] = {"eroare": str(e)[:200]}
    except Exception as e:  # noqa: BLE001
        d["eroare"] = str(e)[:200]
    try:
        from . import radar_tranzactii
        D = radar_tranzactii.directie_voci(engine.store)
        d["voci"] = D.get("voci", [])[:12]
    except Exception as e:  # noqa: BLE001
        d["voci"] = {"eroare": str(e)[:200]}
    try:
        with closing(_ro(engine.store.path)) as con:          # evoluția „creierelor”: versiunile modelului principal
            d["creiere"] = [dict(versiune=v, ts=ts, stare=st, auc=auc, n=n) for v, ts, st, auc, n in con.execute(
                "SELECT version, ts, status, auc, n_rows FROM models ORDER BY version DESC LIMIT 40")][::-1]
    except Exception as e:  # noqa: BLE001
        d["creiere"] = {"eroare": str(e)[:200]}
    for k, sub in (("m26", "m26"), ("m26_spot", "m26_spot")):
        try:
            d[k] = m26_zile(Path(data_dir) / sub, int(acum))
        except Exception as e:  # noqa: BLE001
            d[k] = {"eroare": str(e)[:200]}
    try:                                                       # [M29] autopsia greșelilor (calculată de procesul de cercetare)
        from . import autopsie_m26
        d["autopsie"] = {}
        for sp in ("m26", "m26_spot"):
            a = autopsie_m26.citeste(sp)
            if a:
                d["autopsie"][sp] = dict(calculat_la=a.get("calculat_la"), candidate=a.get("candidate"), reguli=a.get("reguli"),
                                         blocuri=[dict(t0=b["t0"], corect_pct=100 * b["corecte"], n=b["n"], optimism=b["optimism"])
                                                  for b in a.get("blocuri", [])[-60:]],
                                         ultimul=a.get("ultimul"), ratari=a.get("ratari"), selectie=a.get("selectie"),
                                         motive=[{k: m.get(k) for k in ("id", "text", "teste", "confirmate", "p_holm", "real", "intrare",
                                                                        "optimism")} for m in a.get("motive", [])[:12]],
                                         testate=len(a.get("motive", [])), reale=sum(1 for m in a.get("motive", []) if m.get("real")))
    except Exception as e:  # noqa: BLE001
        d["autopsie"] = {"eroare": str(e)[:200]}
    _cache["v"] = (acum, d)
    return d
