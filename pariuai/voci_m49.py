"""[M26] E26-M49 — contribuția marginală în bani a fiecărei voci a AI-ului (simulare, decizii reluate).

Pe fiecare moment (ts, simbol) cu predicții evaluate la orizontul de 6 bare, decizia ansamblului = semnul mediei semnalelor
vocilor; aceeași regulă se reia FĂRĂ fiecare voce (realocare: media celorlalte). Netul pe decizie = sens × randamentul realizat
− costul dus-întors (comision + alunecare + spread estimat, aceeași convenție ca M21: 2 × 8 pb + 5 pb), la 1.000 USD nominal.
Contribuția vocii = net(cu ea) − net(fără ea), însumat pe zile; incertitudinea din abaterea zilnică (eroarea standard a sumei).
Contribuțiile sunt dependente între ele: NU se adună. Raportat și pe regim (coloana `regime` a predicțiilor).
"""
from __future__ import annotations

import math
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import numpy as np

COST_PB = 21.0
NOMINAL = 1000.0


def calculeaza(memorie_db, zile: int = 30, acum_ms: int | None = None, orizont: int = 6) -> dict:
    acum = int(acum_ms or time.time() * 1000)
    uri = Path(memorie_db).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=20)) as c:
        rows = c.execute("SELECT ts, symbol, voice, signal, realized, regime FROM predictions WHERE evaluated = 1 AND realized IS NOT NULL "
                         "AND horizon = ? AND ts >= ? AND voice != 'ansamblu'", (orizont, acum - zile * 86_400_000)).fetchall()
    if not rows:
        return {"stare": "lipsă date (nicio predicție evaluată)"}
    voci = sorted({r[2] for r in rows})
    vi = {v: i for i, v in enumerate(voci)}
    mom = {}
    for ts, s, v, sig, rea, reg in rows:
        k = (ts, s)
        x = mom.get(k)
        if x is None:
            x = mom[k] = [np.full(len(voci), np.nan), rea, reg]
        if sig is not None and math.isfinite(sig):
            x[0][vi[v]] = sig
    S = np.array([x[0] for x in mom.values()])
    R = np.array([x[1] for x in mom.values()], float) * 1e4
    G = np.array([x[2] if x[2] is not None else -1 for x in mom.values()])
    Z = np.array([time.strftime("%Y-%m-%d", time.gmtime(k[0] / 1000)) for k in mom])
    with np.errstate(all="ignore"):
        tot = np.nansum(S, 1)
        cnt = np.isfinite(S).sum(1)
    def net(dir_):
        return np.where(dir_ != 0, dir_ * R - COST_PB, 0.0) / 1e4 * NOMINAL
    d_all = np.sign(np.where(cnt > 0, tot / np.maximum(cnt, 1), 0.0))
    n_all = net(d_all)
    zile_u = sorted(set(Z))
    out = {}
    for v, i in vi.items():
        has = np.isfinite(S[:, i])
        if not has.any():
            continue
        tot2 = tot - np.where(has, S[:, i], 0.0)
        cnt2 = cnt - has
        d2 = np.sign(np.where(cnt2 > 0, tot2 / np.maximum(cnt2, 1), 0.0))
        diff = n_all - net(d2)
        zi = np.array([diff[Z == z].sum() for z in zile_u])
        se = float(zi.std(ddof=1) * math.sqrt(len(zi))) if len(zi) > 1 else None
        pe_reg = {}
        for g in sorted(set(G.tolist())):
            m = G == g
            pe_reg[str(int(g))] = round(float(diff[m].sum()), 2)
        out[v] = dict(usd=round(float(diff.sum()), 2), pb_pe_decizie=round(float(diff.sum() / NOMINAL * 1e4 / max(has.sum(), 1)), 3),
                      eroare_standard_usd=round(se, 2) if se is not None else None, decizii_schimbate=int((d_all != d2).sum()),
                      decizii=int(has.sum()), pe_regim=pe_reg, net_cu=round(float(n_all[has].sum()), 2), net_fara=round(float(net(d2)[has].sum()), 2))
    return {"stare": "calculat", "momente": len(mom), "zile": len(zile_u), "net_ansamblu_usd": round(float(n_all.sum()), 2),
            "voci": dict(sorted(out.items(), key=lambda kv: -kv[1]["usd"])), "cost_pb": COST_PB,
            "nota": "Reluare cu și fără fiecare voce, aceeași regulă (semnul mediei); 1.000 USD pe decizie; contribuțiile NU se adună."}
