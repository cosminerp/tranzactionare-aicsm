"""[M29] Autopsia greșelilor: motivul real (plantat) e descoperit pe trecut și confirmat pe ferestre nevăzute; pe date fără
niciun motiv nu se declară nimic real; motivele confirmate devin intrări ale modelului numai prin mutația „motiv+”; fără motive
modelul e neschimbat; nicio scriere în dosarul de date."""
import json, os, sys, tempfile, zlib
from datetime import datetime, timezone
from pathlib import Path
for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[k] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
ROOT = Path(tempfile.mkdtemp(prefix="autop_"))
os.environ.update(PARIUAI_DATA=str(ROOT / "date"), AITRADING_LUCRU=str(ROOT / "lucru"))
import numpy as np
from pariuai import autopsie_m26 as A, model_m26 as M, observator_m26 as O, cercetare_istorica as C

ok = True
def v(c, m):
    global ok
    print(("OK " if c else "EȘUAT ") + m); ok &= bool(c)

azi = int(datetime.now(timezone.utc).timestamp()) // 86400 * 86400
date, rad = ROOT / "date", ROOT / "lucru" / "cercetare"
r = np.random.default_rng(11)
n = 40
def scrie(sp, plantat):
    o = O.Observator(date / sp)
    for zi in range(6, 0, -1):
        for k in range(0, 1440, 5):
            t = azi - zi * 86400 + k * 60
            c = o.p.con(O._zi(t))
            F = r.normal(size=(n, len(M.TRASATURI)))
            y = 60 * F[:, M.IDX["r60"]] + r.normal(0, 20, n) if plantat else r.normal(0, 60, n)
            p = 1 / (1 + np.exp(-2 * F[:, M.IDX["r60"]]))
            if plantat:                                    # când agitația e mare, compania a prognozat pe dos
                rau = F[:, M.IDX["rv60"]] > 1.0
                p = np.where(rau, 1 - p, p)
            else:
                p = np.full(n, 0.5) + r.normal(0, 0.05, n)
            out = r.random((n, len(M.IESIRI)))
            out[:, M.IE["p_crestere"]] = p
            fb, ff = O._blob(F); ob, of = O._blob(out)
            ab = zlib.compress(np.zeros(n, np.int8).tobytes())
            lb, lf = O._blob(np.c_[y, M.eticheta(y, np.full(n, 40))])
            c.execute("INSERT OR IGNORE INTO prognoza VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (t, "v", 1, t, "h", ff, fb, of, ob, ab, ab,
                      zlib.compress(np.full(n, 40, np.float32).tobytes()), zlib.compress(np.ones(n, np.int8).tobytes())))
            c.execute("INSERT OR IGNORE INTO eticheta VALUES (?,?,?,?,?)", (t, t + 3600, t + 3601, lf, lb))
        c.commit()
scrie("m26", True); scrie("m26_spot", False)
inainte = {p: p.stat().st_mtime for p in date.rglob("*") if p.is_file()}
n1 = A.ruleaza(date / "m26", rad); n2 = A.ruleaza(date / "m26", rad)
v(n1 >= 20 and n2 == 0, f"{n1} ferestre de 6 ore analizate, a doua rulare 0 (nu se repetă)")
d = A.citeste("m26", rad)
v(d["candidate"] >= 50, f"{d['candidate']} motive candidate (cel puțin 50)")
reale = {m["id"] for m in d["motive"] if m["real"]}
v("rv60_q80" in reale or "rv60_q95" in reale, f"motivul plantat (agitație mare) e confirmat pe ferestre nevăzute: {sorted(reale)[:6]}")
m = next(m for m in d["motive"] if m["id"] in ("rv60_q80", "rv60_q95") and m["real"])
v(m["teste"] >= A.TESTE_MIN and m["confirmate"] / m["teste"] > 0.9 and m["p_holm"] < 0.05, f"scor {m['confirmate']}/{m['teste']}, p corectat {m['p_holm']:.2g}")
v(all(b["corecte"] is not None for b in d["blocuri"]) and d["ultimul"]["top"], "evoluția direcției ghicite pe ferestre + topul motivelor ultimei ferestre")
sl = d["selectie"]["trepte"]
v(len(sl) == 10 and abs(sum(x["n"] for x in sl) - sum(b["n"] for b in d["blocuri"])) == 0 and all(abs(x["net_pb"] - (x["brut_pb"] - 16.0)) < 1e-9 for x in sl),
  f"10 trepte de siguranță, toate prognozele numărate o dată, netul = brutul − 16 pb (treapta 10: {sl[-1]['corect_pct']:.0f}% corect, {sl[-1]['net_pb']:+.1f} pb)")
rt = d["ratari"]
v(rt["n_mari"] > 0 and 0 <= rt["anuntate_pct"] <= 100 and rt["ferestre"], f"mișcările mari: {rt['n_mari']}, anunțate {rt['anuntate_pct']:.1f}% (reper orb 20%), direcție bună {rt['directie_pct']:.1f}%")
A.ruleaza(date / "m26_spot", rad)
d0 = A.citeste("m26_spot", rad)
v(not [m for m in d0["motive"] if m["real"] and m["intrare"]], f"fără niciun motiv în date nu se declară nimic real ({len(d0['motive'])} testate)")
dupa = {p: p.stat().st_mtime for p in date.rglob("*") if p.is_file()}
v(not [p for p in dupa if p not in inainte and not str(p).endswith(("-wal", "-shm"))], "nicio scriere nouă în dosarul de date")
# motivele reale → mutația „motiv+” → configurație validă → model antrenabil
mr = A.motive_reale(date / "m26", rad)
g = C._gen(date / "m26")
baza = M.config_baza()
mut = [x for x in g._mutatii_posibile(baza) if x[0] == "motiv+"]
v(mr and 1 <= len(mut) <= 3, f"{len(mut)} mutații „motiv+” propuse generațiilor")
cfg, sch = g._aplica(baza, mut[0])
v(not M.valideaza_config(cfg) and "motive" in sch, f"configurația cu motiv e validă ({sch})")
F = r.normal(size=(3000, len(M.TRASATURI))); y = 60 * F[:, 0] * np.where(F[:, M.IDX["rv60"]] > 1, -1, 1) + r.normal(0, 20, 3000)
pr = np.full(3000, 40.0)
mb, mc = M.antreneaza_lot(baza, F, y, pr), M.antreneaza_lot(cfg, F, y, pr)
v(len(mc["wu"]) == len(mb["wu"]) + 1 and M.sanatos(mc), "modelul cu motiv are o intrare în plus și e sănătos")
v(M.prezice(mc, F[:50], F[:50, M.IDX["spread_pb"]]).shape == (50, len(M.IESIRI)) and M.actualizeaza(mc, F[:20], y[:20], pr[:20]) == 20, "prezice și învață online cu motivul")
X0 = M._X(mb, F[:50]); idx = [M.IDX[t] for t in baza["trasaturi"]]
Z = np.clip(np.nan_to_num((F[:50][:, idx] - np.asarray(mb["mu"])) / np.sqrt(np.maximum(np.asarray(mb["var"]), 1e-12))), -8, 8)
v(np.array_equal(X0, np.c_[np.ones(50), Z]), "fără motive, intrările modelului sunt identice cu cele dinainte")
v(M.valideaza_config(dict(baza, motive=[dict(id="x", cond=[["risc", ">", 1]])])), "un motiv pe o trăsătură necunoscută e respins")
print("TOATE OK" if ok else "EȘEC"); sys.exit(0 if ok else 1)
