"""[M28] Cercetarea istorică în timpul liber (audit 15.12 §4 ultimul punct; Cosmin, 15.12: „să folosim resursele, calculatoarele
la maxim”). Un PROCES SEPARAT de aplicație (lucrare de prioritate scăzută prin company/lucrari.py), deci nu poate întârzia
observatorul la secundă și nu împarte GIL-ul cu motorul.

Ce face, pe datele deja observate (perpetue `m26` și spot `m26_spot`), numai citire:
- „walk-forward”: pentru fiecare zi UTC d: antrenare pe [d − 7 z, d) cu limita informațiilor = d (aceeași purjare ca la
  generații), test pe prognozele zilei d; configurația de bază și fiecare mutație propusă, pe ACELEAȘI exemple de test;
- perioada finală neatinsă: ultimele ZILE_REZERVATE zile încheiate nu se folosesc niciodată aici (rămân pentru testul prospectiv);
- deduplicare: cheia (set de piețe, cod, configurație, zi, versiunea datelor = numărul de minute etichetate în fereastră);
  un experiment făcut nu se repetă; datele noi creează chei noi;
- paralel pe LUCRATORI fire (implicit procesoare − 2), cu algebra liniară limitată la 1 fir pe lucrător;
- rezultat: `AITrading_lucru/cercetare/cercetare.db` + `rezumat.json` (pe configurație: zile, Δ Brier medie, t, stare).
  „Promițător” = t ≥ 2 pe ≥ 5 zile: primește PRIORITATE la propunerile generațiilor; NU se promovează nimic de aici.
Separare: istoria (aici), testele sintetice și viitorul prospectiv (generații) nu se amestecă.
Rulare: python -m pariuai.cercetare_istorica --date D:\\AITrading\\date [--lucratori N] [--minute 340]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sqlite3
import sys
import threading
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ZILE_REZERVATE = 2
ZI = 86400
PAS_TEST = 5
SETURI = ("m26", "m26_spot")
_MEMO, _MEMO_VAL, _MEMO_LACAT = {}, {}, threading.Lock()


def _sha_cod() -> str:
    h = hashlib.sha256()
    for f in ("model_m26.py", "generatii_m26.py", "cercetare_istorica.py"):
        h.update((Path(__file__).parent / f).read_bytes())
    return h.hexdigest()[:12]


def _db(rad: Path) -> sqlite3.Connection:
    rad.mkdir(parents=True, exist_ok=True)
    w = sqlite3.connect(str(rad / "cercetare.db"), timeout=30)
    w.executescript("""PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS rezultat (cheie TEXT PRIMARY KEY, set_piete TEXT, cod TEXT, cfg_hash TEXT, config TEXT, zi TEXT,
        versiune_date INTEGER, n_test INTEGER, brier_baza REAL, brier_cand REAL, ll_baza REAL, ll_cand REAL, dif_brier REAL,
        durata_s REAL, cpu_s REAL, ts REAL);
    CREATE TABLE IF NOT EXISTS sesiune (start REAL PRIMARY KEY, sfarsit REAL, experimente INTEGER, lucratori INTEGER, cod TEXT);""")
    return w


def _gen(dosar: Path):
    """Generații FĂRĂ constructor: numai funcțiile pure (mutații, lot de antrenare cu limita informațiilor). Constructorul ar
    crea/scrie generatii.db în dosarul de date — procesul de cercetare nu scrie nimic acolo."""
    from .generatii_m26 import Generatii
    g = Generatii.__new__(Generatii)
    g.dosar, g.obs, g._cache_lot, g.lucratori = Path(dosar), None, None, 1
    g.ceas, g.log = time.time, (lambda m, n="info": None)
    return g


def zile_disponibile(dosar: Path) -> list[str]:
    zile = sorted(f.stem for f in (dosar / "zi").glob("*.db"))
    azi = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    zile = [z for z in zile if z < azi]
    return zile[:-ZILE_REZERVATE] if len(zile) > ZILE_REZERVATE else []


def experimente(dosar: Path) -> list[tuple]:
    """[(zi, cfg_baza, cfg_cand, eticheta)] pentru toate zilele cu ≥ 7 zile de istorie înainte."""
    from . import model_m26 as MM
    from .generatii_m26 import Generatii
    g = _gen(dosar)
    baza = MM.config_baza()
    cfgs = [(json.dumps(m), g._aplica(baza, m)[0]) for m in g._mutatii_posibile(baza)]
    cfgs = [(e, c) for e, c in cfgs if not c.get("segment")]          # specialiștii: numai în generații (paritate)
    zile = zile_disponibile(dosar)
    out = []
    for i, z in enumerate(zile):
        if i < 7:
            continue
        for et, c in cfgs:
            out.append((z, baza, c, et))
    return out


def _scor(dosar, zi, cfg_b, cfg_c):
    import numpy as np
    from . import model_m26 as MM
    from .generatii_m26 import Generatii, _citeste
    t0, c0 = time.monotonic(), time.thread_time()
    d0 = int(datetime.fromisoformat(zi).replace(tzinfo=timezone.utc).timestamp())
    g = _gen(dosar)
    # baza și lotul de test, calculate O dată pe (set, zi) și refolosite de toate mutațiile zilei (lista e ordonată pe zile)
    k = (str(dosar), zi)
    with _MEMO_LACAT:
        ev = _MEMO.setdefault(k, threading.Event())
        primul = k not in _MEMO_VAL and not getattr(ev, "_luat", False)
        if primul:
            ev._luat = True
    if primul:
        tr_b = g._date_antrenare(cfg_b, d0)
        val = None
        if tr_b is not None and len(tr_b[0]) >= 200:
            val = (MM.antreneaza_lot(cfg_b, *tr_b), len(tr_b[0]), _citeste(dosar, d0, d0 + ZI, pas=PAS_TEST))
        with _MEMO_LACAT:
            _MEMO_VAL[k] = val
            for vechi in list(_MEMO_VAL)[:-6]:
                _MEMO_VAL.pop(vechi, None)
                _MEMO.pop(vechi, None)
        ev.set()
    else:
        ev.wait()
    val = _MEMO_VAL.get(k)
    if val is None:
        return None
    mb, versiune, rows = val
    tr_c = g._date_antrenare(cfg_c, d0)
    if tr_c is None or len(tr_c[0]) < 200:
        return None
    mc = MM.antreneaza_lot(cfg_c, *tr_c)
    acc = np.zeros(4)
    n = 0
    for r in rows:
        if r["lab"] is None:
            continue
        mv, cls = r["lab"][:, 0], r["lab"][:, 1].astype(int)
        ok = np.isfinite(mv) & (r["calitate"] > 0)
        if not ok.any():
            continue
        sp = r["F"][:, MM.IDX["spread_pb"]]
        ob, oc = MM.prezice(mb, r["F"], sp), MM.prezice(mc, r["F"], sp)
        bb, lb, _ = MM.scoruri(ob[ok], cls[ok], mv[ok])
        bc, lc, _ = MM.scoruri(oc[ok], cls[ok], mv[ok])
        acc += [float(np.sum(bb)), float(np.sum(bc)), float(np.sum(lb)), float(np.sum(lc))]
        n += int(ok.sum())
    if n == 0:
        return None
    return dict(n=n, versiune=versiune, brier_b=acc[0] / n, brier_c=acc[1] / n, ll_b=acc[2] / n, ll_c=acc[3] / n,
                durata=time.monotonic() - t0, cpu=time.thread_time() - c0)


def rezumat(rad: Path) -> dict:
    with closing(_db(rad)) as w:
        rows = w.execute("SELECT set_piete, cfg_hash, config, dif_brier, n_test FROM rezultat WHERE cod = ?", (_sha_cod(),)).fetchall()
        ses = w.execute("SELECT start, sfarsit, experimente, lucratori FROM sesiune ORDER BY start DESC LIMIT 1").fetchone()
        tot = w.execute("SELECT COUNT(*), COALESCE(SUM(cpu_s), 0) FROM rezultat").fetchone()
    grup = {}
    for sp, h, cfg, dif, n in rows:
        grup.setdefault((sp, h, cfg), []).append(dif)
    out = []
    for (sp, h, cfg), d in grup.items():
        m = sum(d) / len(d)
        sd = math.sqrt(sum((x - m) ** 2 for x in d) / (len(d) - 1)) if len(d) > 1 else 0.0
        t = m / (sd / math.sqrt(len(d))) if sd > 0 else None
        stare = ("promițător (istoric; trebuie confirmat prospectiv)" if t is not None and t >= 2 and len(d) >= 5 else
                 "mai slab decât baza (istoric)" if t is not None and t <= -2 and len(d) >= 5 else "neconcludent")
        out.append(dict(set_piete=sp, cfg_hash=h, mutatie=cfg, zile=len(d), dif_brier_medie=m, t=t, stare=stare))
    out.sort(key=lambda x: -(x["t"] or -99))
    r = dict(calculat_la=time.time(), cod=_sha_cod(), experimente_total=tot[0], cpu_ore_total=round(tot[1] / 3600, 2),
             configuratii=out, ultima_sesiune=dict(zip(("start", "sfarsit", "experimente", "lucratori"), ses)) if ses else None,
             nota="Δ Brier = baza − candidat pe aceleași exemple (pozitiv = candidatul e mai bun). Nimic nu se promovează de aici.")
    tmp = rad / "rezumat.tmp"
    tmp.write_text(json.dumps(r, ensure_ascii=False, default=str), encoding="utf-8")
    tmp.replace(rad / "rezumat.json")
    return r


def prioritati(rad: Path | None = None) -> dict:
    """Pentru generații: {mutație (json): factor} — 2 pentru „promițător”, 0,5 pentru „mai slab”; restul 1."""
    try:
        if rad is None:
            from .company.lucrari import radacina
            rad = radacina() / "cercetare"
        r = json.loads((rad / "rezumat.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for c in r.get("configuratii", []):
        if c.get("set_piete") != "m26":
            continue
        f = 2.0 if c["stare"].startswith("promițător") else 0.5 if c["stare"].startswith("mai slab") else 1.0
        out[c["mutatie"]] = f
    return out


def ruleaza(date_dir: Path, rad: Path, lucratori: int, minute: float, log=print) -> int:
    import contextlib
    from concurrent.futures import ThreadPoolExecutor
    from .generatii_m26 import _hash
    t_end = time.time() + minute * 60
    cod = _sha_cod()
    start = time.time()
    try:
        from threadpoolctl import threadpool_limits
        lim = threadpool_limits(limits=1)
    except Exception:  # noqa: BLE001
        lim = contextlib.nullcontext()
    facute = 0
    with closing(_db(rad)) as w, lim:
        vazute = {k for (k,) in w.execute("SELECT cheie FROM rezultat")}
        lista = []
        for sp in SETURI:
            dosar = date_dir / sp
            if not (dosar / "zi").exists():
                continue
            for zi, cb, cc, et in experimente(dosar):
                cheie_partiala = f"{sp}|{cod}|{_hash(cc)}|{zi}"
                if any(k.startswith(cheie_partiala + "|") for k in vazute):
                    continue
                lista.append((sp, dosar, zi, cb, cc, et, cheie_partiala))
        log(f"cercetare: {len(lista)} experimente noi, {lucratori} lucrători")

        def unul(x):
            if time.time() > t_end:
                return x, None
            try:
                return x, _scor(x[1], x[2], x[3], x[4])
            except Exception as e:  # noqa: BLE001
                return x, {"eroare": str(e)[:200]}
        with ThreadPoolExecutor(lucratori) as ex:
            for x, r in ex.map(unul, lista):
                if r is None or "eroare" in r:
                    continue
                sp, _, zi, _, cc, et, chp = x
                w.execute("INSERT OR IGNORE INTO rezultat VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (f"{chp}|{r['versiune']}", sp, cod, _hash(cc), et, zi, r["versiune"], r["n"], r["brier_b"], r["brier_c"],
                           r["ll_b"], r["ll_c"], r["brier_b"] - r["brier_c"], r["durata"], r["cpu"], time.time()))
                w.commit()
                facute += 1
        w.execute("INSERT OR REPLACE INTO sesiune VALUES (?,?,?,?,?)", (start, time.time(), facute, lucratori, cod))
        w.commit()
    rezumat(rad)
    return facute


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--iesire", default=None)
    ap.add_argument("--lucratori", type=int, default=max(1, (os.cpu_count() or 2) // 2 - 2))   # 12 logice → 4 (prudent; se mărește după măsurare)
    ap.add_argument("--minute", type=float, default=340)
    a = ap.parse_args(argv)
    rad = Path(a.iesire) if a.iesire else Path(os.environ.get("AITRADING_LUCRU", Path(a.date).resolve().parents[1] / "AITrading_lucru")) / "cercetare"
    n = ruleaza(Path(a.date), rad, a.lucratori, a.minute)
    print(f"cercetare: {n} experimente terminate")
    return 0


if __name__ == "__main__":
    sys.exit(main())


LANSATOR = """# Generat de aplicație (M28): pornește cercetarea istorică în mediul aplicației, cu prioritate scăzută.
import subprocess, sys
sys.exit(subprocess.call([{py!r}, "-X", "utf8", "-m", "pariuai.cercetare_istorica", "--date", {date!r}, "--minute", "340"
                          ] + {extra!r}, cwd={proiect!r}))
"""


def asigura_lansator(modele: Path, proiect: Path, date_dir: Path, py: str, extra: list | None = None) -> Path:
    """Scrie (sau actualizează) lansatorul din AITrading_lucru/modele; întoarce calea lui."""
    f = Path(modele) / "cercetare_istorica.py"
    txt = LANSATOR.format(py=str(py), date=str(date_dir), proiect=str(proiect), extra=list(extra or []))
    if not f.exists() or f.read_text(encoding="utf-8") != txt:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(txt, encoding="utf-8")
    return f
