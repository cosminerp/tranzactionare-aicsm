"""[audit 15.12 §5] Măsurarea antrenării M26 pe lot: înainte (o citire SQLite pe configurație, serial) vs după (lot comun citit o
dată pe fereastră) cu 1, 2 și 4 lucrători. Date sintetice, bază temporară; aceleași 4 configurații (L2 diferit), aceeași fereastră.
Verifică paritatea: amprentele (sha_model) celor patru modele trebuie să fie identice în toate variantele. Repetări intercalate
(ordinea rotită), mediane. Ieșire: JSON pe stdout.

python -X utf8 instrumente/audit/benchmark_antrenare.py [--minute 720] [--piete 195] [--repetari 3] [--lucratori 1,2,4]
Pragurile de fire BLAS se fixează la 1 per calcul (buget comun: lucrători × 1 fir)."""
import argparse
import os
import sys
import tempfile
import zlib
from pathlib import Path

for k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[k] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import gc
import json
import statistics
import time

ap = argparse.ArgumentParser()
ap.add_argument("--minute", type=int, default=720)
ap.add_argument("--piete", type=int, default=195)
ap.add_argument("--repetari", type=int, default=3)
ap.add_argument("--lucratori", default="1,2,4")
a = ap.parse_args()
tmp = tempfile.mkdtemp(prefix="bench_m26_")
os.environ.update(PARIUAI_DATA=str(Path(tmp) / "date"), AITRADING_LUCRU=str(Path(tmp) / "lucru"))
import numpy as np
from pariuai import generatii_m26 as G, observator_m26 as O, model_m26 as M

T = 1796083200 // 86400 * 86400
slot = T + 18 * 3600
d = Path(tmp) / "lot"
o = O.Observator(d)
r = np.random.default_rng(20261215)
prev = None
t0 = time.perf_counter()
for i in range(a.minute):
    t = slot - 3600 - 60 * (a.minute - i)
    if prev is not None and prev != O._zi(t):
        c.commit()
    prev = O._zi(t)
    c = o.p.con(prev)
    F = r.normal(size=(a.piete, len(M.TRASATURI)))
    F[:, M.IDX["spread_pb"]] = 2.
    fb, ff = O._blob(F)
    ob, of = O._blob(r.random((a.piete, len(M.IESIRI))))
    ab = zlib.compress(np.zeros(a.piete, np.int8).tobytes())
    pb = zlib.compress(np.full(a.piete, 40, np.float32).tobytes())
    cb = zlib.compress(np.ones(a.piete, np.int8).tobytes())
    y = 25 * F[:, 0] + r.normal(0, 55, a.piete)
    lb, lf = O._blob(np.c_[y, M.eticheta(y, np.full(a.piete, 40))])
    c.execute("insert into prognoza values (?,?,?,?,?,?,?,?,?,?,?,?,?)", (t, "v", 1, t, "hash", ff, fb, of, ob, ab, ab, pb, cb))
    c.execute("insert into eticheta values(?,?,?,?,?)", (t, t + 3600, t + 3601, lf, lb))
c.commit()
gen_s = time.perf_counter() - t0
cfgs = [dict(M.config_baza(), l2=x) for x in (0.25, 0.5, 1.0, 3.0)]
lista = [(f"c{i}", cfg) for i, cfg in enumerate(cfgs)]


def inainte():
    g = G.Generatii(d, o)
    hs = []
    for _, cfg in lista:
        g._cache_lot = None                          # vechiul comportament: fiecare configurație își citește lotul
        x = g._date_antrenare(cfg, slot)
        hs.append(M.sha_model(M.antreneaza_lot(cfg, *x)))
    return hs


def dupa(n):
    g = G.Generatii(d, o, lucratori=n)
    g._cache_lot = (slot, {})                        # ca în _antreneaza_toate: lotul comun pe durata termenului
    for _, cfg in lista:
        g._lot(int(cfg.get("fereastra_zile", 7)), slot)
    if n > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(n) as ex:
            rez = list(ex.map(lambda x: g._calcul(x[0], x[1], slot), lista))
    else:
        rez = [g._calcul(c, cfg, slot) for c, cfg in lista]
    return [M.sha_model(x[2]) for x in rez]


variante = {"inainte_serial": inainte, **{f"dupa_{n}_lucratori": (lambda n=n: dupa(n)) for n in map(int, a.lucratori.split(","))}}
x = G.Generatii(d, o)._date_antrenare(cfgs[0], slot)
n_ex = len(x[0])
M.antreneaza_lot(cfgs[0], *(v[:500] for v in x))     # încălzire
del x
timpi = {k: [] for k in variante}
ref, egal = None, True
nume = list(variante)
for i in range(a.repetari):
    for k in nume[i % len(nume):] + nume[:i % len(nume)]:
        gc.collect()
        t0 = time.perf_counter()
        hs = variante[k]()
        timpi[k].append(round(time.perf_counter() - t0, 4))
        ref = ref or hs
        egal = egal and hs == ref
med = {k: round(statistics.median(v), 4) for k, v in timpi.items()}
baza = med["inainte_serial"]
print(json.dumps(dict(minute=a.minute, piete=a.piete, exemple=n_ex, configuratii=4, cpu_logice=os.cpu_count(), generare_date_s=round(gen_s, 2),
                      timpi_s=timpi, mediane_s=med, castig_pct={k: round((1 - v / baza) * 100, 1) for k, v in med.items()},
                      modele_identice=egal, amprente=ref), ensure_ascii=False))
