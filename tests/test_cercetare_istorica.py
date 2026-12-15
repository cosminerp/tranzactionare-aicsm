"""[M28] Cercetarea istorică: walk-forward cu limita informațiilor, perioada finală neatinsă, deduplicare (a doua rulare nu
repetă nimic), nicio scriere în dosarul de date, rezumat + priorități pentru generații."""
import json, os, sys, tempfile, zlib
from datetime import datetime, timezone
from pathlib import Path
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[k] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
ROOT = Path(tempfile.mkdtemp(prefix="cist_"))
os.environ.update(PARIUAI_DATA=str(ROOT / "date"), AITRADING_LUCRU=str(ROOT / "lucru"))
import numpy as np
from pariuai import cercetare_istorica as C, model_m26 as M, observator_m26 as O

ok = True
def v(c, m):
    global ok
    print(("OK " if c else "EȘUAT ") + m); ok &= bool(c)

azi = int(datetime.now(timezone.utc).timestamp()) // 86400 * 86400
date = ROOT / "date"
r = np.random.default_rng(5)
for sp, n in (("m26", 6), ("m26_spot", 4)):
    o = O.Observator(date / sp)
    for zi in range(12, 0, -1):
        for k in range(0, 1440, 20):                     # o prognoză la 20 de minute
            t = azi - zi * 86400 + k * 60
            c = o.p.con(O._zi(t))
            F = r.normal(size=(n, len(M.TRASATURI)))
            F[:, M.IDX["spread_pb"]] = 2.
            fb, ff = O._blob(F)
            ob, of = O._blob(r.random((n, len(M.IESIRI))))
            ab = zlib.compress(np.zeros(n, np.int8).tobytes())
            y = 30 * F[:, 0] + r.normal(0, 40, n)
            lb, lf = O._blob(np.c_[y, M.eticheta(y, np.full(n, 40))])
            c.execute("INSERT OR IGNORE INTO prognoza VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (t, "v", 1, t, "h", ff, fb, of, ob, ab, ab,
                      zlib.compress(np.full(n, 40, np.float32).tobytes()), zlib.compress(np.ones(n, np.int8).tobytes())))
            c.execute("INSERT OR IGNORE INTO eticheta VALUES (?,?,?,?,?)", (t, t + 3600, t + 3601, lf, lb))
        c.commit()
inainte = {p: p.stat().st_mtime for p in date.rglob("*") if p.is_file()}
zile = C.zile_disponibile(date / "m26")
v(len(zile) == 10 and zile[-1] < datetime.fromtimestamp(azi - 2 * 86400, timezone.utc).strftime("%Y-%m-%d"),
  f"ultimele {C.ZILE_REZERVATE} zile încheiate rămân neatinse ({zile[-1]})")
exp = C.experimente(date / "m26")
v(len(exp) > 0 and all(x[0] >= zile[7] for x in exp), f"{len(exp)} experimente, numai zilele cu 7 zile de istorie înainte")
rad = ROOT / "lucru" / "cercetare"
n1 = C.ruleaza(date, rad, 2, 30, log=lambda *a: None)
n2 = C.ruleaza(date, rad, 2, 30, log=lambda *a: None)
v(n1 > 0 and n2 == 0, f"prima rulare {n1} experimente, a doua 0 (deduplicare)")
dupa = {p: p.stat().st_mtime for p in date.rglob("*") if p.is_file()}
noi = [str(p) for p in dupa if p not in inainte and not str(p).endswith(("-wal", "-shm"))]
v(not noi and not (date / "m26" / "generatii.db").exists(), f"nicio scriere nouă în dosarul de date ({noi[:3]})")
rz = json.loads((rad / "rezumat.json").read_text(encoding="utf-8"))
v(rz["experimente_total"] == n1 and {c["set_piete"] for c in rz["configuratii"]} == {"m26", "m26_spot"}, "rezumat pe ambele seturi (perpetue și spot)")
pr = C.prioritati(rad)
v(all(f in (0.5, 1.0, 2.0) for f in pr.values()) and len(pr) > 0, f"priorități pentru generații: {len(pr)} mutații")
print("REZULTAT: TOATE OK" if ok else "REZULTAT: EȘUAT"); sys.exit(0 if ok else 1)
