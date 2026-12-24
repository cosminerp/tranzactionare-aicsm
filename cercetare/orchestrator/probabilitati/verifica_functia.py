"""Proba cap-coada a functiei livrate, pe barele brute din 2026 (parametrii se opresc la 22.12.2025). Fara codul studiului la calcul."""
import csv, gzip, json, math, sys, time
from collections import defaultdict
from baza import EXCL, DATE
from niveluri import niveluri
Z = 86_400_000; T0, T1 = 1767139200000, 1798070400000                 # decizii: inchideri de la 31.12.2025; date pana la 24.12.2026 00:00
S = defaultdict(list)
with gzip.open(DATE + "zilnic.csv.gz", "rt") as f:
    for r in csv.DictReader(f):
        t = int(r["ts"]); b = r["simbol"][:-4]
        if b not in EXCL and 1727740800000 <= t < T1: S[b].append((t, float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r["vol_usd"])))
A = defaultdict(lambda: defaultdict(list)); nr = tt = 0; par = {}
for b, x in S.items():
    x.sort()
    if b.endswith("B") and x[0][0] >= 1780272000000: continue              # actiuni tokenizate
    for i in range(60, len(x) - 7):
        t = x[i][0]
        if t < T0: continue
        v = sorted(k[5] for k in x[i - 29:i + 1])
        if (v[14] + v[15]) / 2 < 1e6 or x[i + 7][0] - t != 7 * Z: continue
        a = time.perf_counter(); q = niveluri(x[max(0, i - 399):i + 1]); tt += time.perf_counter() - a
        if not q["ok"]: continue
        nr += 1
        if b in ("BTC", "ETH", "DOGE") and nr % 7 == 0: par[f"{b}|{t}"] = [q["prob_sus"]["1z"]["1vol"]["p"], q["prob_jos"]["7z"]["1.5vol"]["p"]]
        for h in (1, 7):
            e = f"{h}z"; mx = max(k[2] for k in x[i + 1:i + 1 + h]); mn = min(k[3] for k in x[i + 1:i + 1 + h]); d = A[t]
            for n in ("prob_sus", "prob_jos"):
                for k, w in q[n][e].items(): d[f"{n}|{e}|{k}"].append((w["p"], (mx >= w["nivel"]) if n == "prob_sus" else (mn <= w["nivel"])))
            I = q["interval80_" + e]
            d[f"interval_maxim|{e}"].append((.8, I["maxim"][0] <= mx <= I["maxim"][1])); d[f"interval_minim|{e}"].append((.8, I["minim"][0] <= mn <= I["minim"][1]))
            d[f"ramane_intre|{e}"].append((.8, I["ramane_intre"][0] <= mn and mx <= I["ramane_intre"][1])); d[f"p_sus|{e}"].append((q["p_sus_" + e], x[i + h][4] > x[i][4]))
R = {}
for k in next(iter(A.values())):
    z = [(sum(p for p, _ in d[k]) / len(d[k]), sum(y for _, y in d[k]) / len(d[k])) for d in A.values() if k in d]
    R[k] = [round(100 * sum(c) / len(z), 1) for c in zip(*z)]
o = {"decizii": nr, "zile": len(A), "ms_pe_piata": round(1000 * tt / nr, 3), "spus_iesit_pct": R}
json.dump(o, open("proba_functie_2026.json", "w"), indent=1); print(json.dumps(o))
