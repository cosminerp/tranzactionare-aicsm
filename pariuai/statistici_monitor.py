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
import threading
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
    """Direcția prognozelor verificate, pe zile. Agregată în SQL (baza are milioane de rânduri): decizia AI („ansamblu”) când
    există, altfel toate vocile; o singură prognoză pe (moment, piață, voce). Orizonturile sunt la un loc — descriptiv."""
    a = (acum_ms // ZI_MS - ZILE + 1) * ZI_MS
    are = con.execute("SELECT 1 FROM predictions WHERE evaluated = 1 AND ts >= ? AND voice = 'ansamblu' LIMIT 1", (a,)).fetchone()
    filtru = " AND voice = 'ansamblu'" if are else ""
    rows = con.execute(
        "SELECT zi, COUNT(*), SUM((s > 0) = (r > 0)), SUM(r > 0) FROM ("
        " SELECT ts / 86400000 AS zi, MIN(id), signal AS s, realized AS r FROM predictions WHERE evaluated = 1 AND ts >= ?"
        " AND realized IS NOT NULL AND signal IS NOT NULL AND signal != 0 AND realized != 0" + filtru +
        " GROUP BY ts, symbol, voice) GROUP BY zi ORDER BY zi", (a,)).fetchall()
    return [dict(zi=_zi(int(z) * ZI_MS), n=int(n), corect_pct=round(100 * ok / n, 1), toate_long_pct=round(100 * sus / n, 1))
            for z, n, ok, sus in rows if n]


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
    # în tabelul equity timpul poate fi în secunde (în trades e în milisecunde): se acceptă ambele
    for ts, eq in con.execute("SELECT ts, equity FROM equity WHERE mode = ? AND (ts >= ? OR (ts < 100000000000 AND ts >= ?)) ORDER BY ts",
                              (mod, a, a // 1000)):
        out[_zi(ts if ts >= 100000000000 else ts * 1000)] = float(eq)   # ultima valoare a zilei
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


_fir = {"t": None, "pornit": 0.0, "durata_s": None}


_pornire = threading.Lock()


def raspuns(engine, data_dir: Path) -> dict:
    with _pornire:
        return _raspuns(engine, data_dir)


def _raspuns(engine, data_dir: Path) -> dict:
    """Pentru pagină: întoarce IMEDIAT ultimul rezultat (sau „se calculează”), iar calculul rulează într-un fir de fundal, cel
    mult unul odată. Pe baza mare calculul poate dura zeci de secunde; pagina și firele serverului nu mai așteaptă după el."""
    import threading
    acum = time.time()
    t, d = _cache.get("v", (0.0, None))
    f = _fir["t"]
    if (d is None or acum - t >= CACHE_S) and (f is None or not f.is_alive()):
        def lucru():
            t0 = time.time()
            try:
                from . import calcul_simulare
                if calcul_simulare.disponibil(engine):
                    try:
                        d = calcul_simulare.ruleaza(engine, "statistici")
                        _cache["v"] = (time.time(), d)
                        return
                    except Exception:
                        pass  # păstrăm calculul local de rezervă
                calculeaza(engine, data_dir, forteaza=True)
            finally:
                _fir["durata_s"] = round(time.time() - t0, 1)
        _fir["pornit"] = acum
        _fir["t"] = threading.Thread(target=lucru, name="statistici-monitor", daemon=True)
        _fir["t"].start()
    if d is None:
        return dict(se_calculeaza=True, pornit_la=_fir["pornit"], calculat_la=None, zile=ZILE)
    return dict(d, durata_calcul_s=_fir["durata_s"], se_calculeaza=bool(_fir["t"] is not None and _fir["t"].is_alive()))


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
    # Intervalul dintre actualizări începe la terminarea lucrului. Păstrăm în d ora datelor.
    _cache["v"] = (time.time(), d)
    return d
