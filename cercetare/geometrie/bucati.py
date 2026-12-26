# Pasul 5: aceeași rețetă pe trimestre calendaristice, cu t-ul socotit pe bucăți de 1–91 de zile (formele ținute mai multe zile se suprapun).
import sys, time, numpy as np, datetime as D
sys.path.insert(0, __import__('os').environ.get('AITRADING', '../..'))
from pariuai.geometrie import invata as I, lucru as U
A = [np.load(__import__('os').environ.get('GEO', '.') + f"/cazuri_{k}.npz") for k in (0, 1)]
d = {k: np.concatenate([a[k] for a in A]) for k in ("X", "g", "tf", "net", "r")}; o = np.argsort(d["g"], kind="stable"); d = {k: v[o] for k, v in d.items()}
g, tf, net, X = d["g"], d["tf"], d["net"], d["X"].astype("f4"); y = np.clip(d["r"], -1.4, 1.7).astype("f4"); w = np.where(tf == 24, 4, np.where(tf == 4, 2, 1)).astype("f4")
ora = lambda a, l: int(D.datetime(a, l, 1, tzinfo=D.timezone.utc).timestamp() // 3600) - 457752
Q = [(a, l) for a in (2023, 2024, 2025, 2026) for l in (1, 4, 7, 10)][2:]; R = U.RETETA; T = []; t0 = time.time()
for a, l in Q:
    u = ora(a, l); v = ora(a + (l == 10), 1 if l == 10 else l + 3); i = g < u - 240; e = np.flatnonzero((g >= u) & (g < v)); s = (g >= u - 180 * 24) & (g < u - 240)
    if len(e) < 500: continue
    M = I.antreneaza(X[i], y[i], w[i], tuple(R["straturi"]), treceri=R["treceri"], pas=R["pas"], strange=R["strange"]); k = e[I.spune(M, X[e]) >= np.quantile(I.spune(M, X[s]), .9)]; T.append(k)
    print(a, l, len(k), "%+.3f" % net[k].mean(), round(time.time() - t0), flush=True)
k = np.concatenate(T); np.save(__import__('os').environ.get('GEO', '.') + "/alese_buna.npy", k)
for z in (1, 2, 5, 10, 15, 30, 61, 91): m, t = I.pe_zile(net[k], g[k] // (24 * z)); print("bucati de", z, "zile: net %+.3f%% t %+.2f" % (m, t), "| bucati", len(np.unique(g[k] // (24 * z))), flush=True)
for h in I.TF: j = k[tf[k] == h]; print("ceas", h, len(j), " ".join("%dz t %+.2f" % (z, I.pe_zile(net[j], g[j] // (24 * z))[1]) for z in (1, 10, 30)), "net %+.3f" % net[j].mean(), flush=True)
print("gata", flush=True)
