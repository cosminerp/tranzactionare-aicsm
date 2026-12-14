"""M26 §2 — sarcina susținută: 100, 195 și 390 de piețe (dublul universului curent), pasul la secundă cu minutul complet
(bare, prognoză, etichete, învățare, checkpoint). Criteriul: p99 sub o secundă (și maximul, care include minutul)."""
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("PARIUAI_DATA", tempfile.mkdtemp(prefix="pariuai_m26l_"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402

from pariuai import observator_m26 as OB  # noqa: E402

OK = []
REZ = {}


def check(n, c, i=""):
    OK.append(bool(c))
    print(("OK  " if c else "EȘEC") + " " + n + " " + str(i))


def sarcina(n, secunde=200):
    rng = np.random.default_rng(n)
    syms = ["BTC/USD:USD"] + [f"S{i:03d}/USD:USD" for i in range(n - 1)]
    d = tempfile.mkdtemp(prefix=f"m26l{n}_")
    o = OB.Observator(d)
    T = 1_800_000_000 // 3600 * 3600 + 3600 * 30
    o.set_catalog(syms, T - 86400)
    p = 100 * np.exp(rng.normal(0, 0.1, n))
    for m in range(T - 86400, T, 60):                           # 24 h de bare deja închise (ca după o zi de funcționare)
        b = o._bara_goala(n)
        r = rng.normal(0, 0.002, n)
        o1 = p.copy()
        p *= np.exp(r)
        b[:, 0], b[:, 3] = o1, p
        b[:, 1], b[:, 2] = np.maximum(o1, p) * 1.0005, np.minimum(o1, p) * 0.9995
        b[:, 4], b[:, 5], b[:, 6] = 2e-4, 40, 60
        o.ist.append((m, b))
    for E in range(T - 3660, T, 60):                            # prognozele orei trecute (ca să se noteze etichete la fiecare minut)
        o._t = E
        o._prognoza(E)
    o.econ.clear()
    dur = []
    for t in range(T, T + secunde):
        p *= np.exp(rng.normal(0, 0.0003, n))
        tk = {s: dict(bid=float(p[i]) * 0.9999, ask=float(p[i]) * 1.0001, last=float(p[i]), ts=t, ts_server=t - 0.1)
              for i, s in enumerate(syms) if (t + i) % 2 == 0}
        t0 = time.perf_counter()
        o.pas(tk, t)
        dur.append(time.perf_counter() - t0)
    dur = np.array(dur)
    z = OB._zi(T)
    c = o.p.con(z)
    c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    nmin = c.execute("SELECT COUNT(*) FROM prognoza").fetchone()[0] + c.execute("SELECT COUNT(*) FROM bare").fetchone()[0] / 2
    return dict(piete=n, p95_ms=round(float(np.percentile(dur, 95)) * 1000, 2), p99_ms=round(float(np.percentile(dur, 99)) * 1000, 2),
                max_ms=round(float(dur.max()) * 1000, 2), minut_ms=round((o.fmin or 0) * 1000, 1), actualizari=o.stare_ckpt["n_up"],
                octeti_pe_minut=round(o.p.octeti(z) / max(nmin, 1)), octeti_estimati_pe_zi=round(o.p.octeti(z) / max(nmin, 1) * 1440))


for n in (100, 195, 390):
    r = sarcina(n)
    REZ[n] = r
    check(f"{n} piețe: p99 sub 1 s (și maximul, cu minutul complet)", r["p99_ms"] < 1000 and r["max_ms"] < 1000 and r["actualizari"] > 0, r)
out = Path(os.environ.get("M26_SARCINA_OUT", tempfile.gettempdir())) / "sarcina_m26.json"
out.write_text(json.dumps(REZ, indent=1), encoding="utf-8")
print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
