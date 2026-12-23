"""Ciclul orar, ipotezele 4 și 5 (23.12). Fixate înainte de rezultat; instantaneu imuabil, numai citire, cost 21 pb pe poziție; univers numai
din trecut (≥ 90% din ultimele 720 de bare); nicio poziție nu trece granița perioadei; dezvoltare 60% / evaluare 25% / final 15%.
H4: media pieței (toate piețele eligibile, pondere egală) pe fiecare oră UTC (1 h) și pe fiecare zi a săptămânii (24 h de la 00 UTC), LONG sau
SHORT: 24×2 + 7×2 = 62 de încercări; cele mai bune 3 pe dezvoltare se citesc pe evaluare și final.
H5: rata de finanțare a barei închise peste percentila 95 a ultimelor 720 de rate ale pieței → SHORT 24 h; sub percentila 5 → LONG 24 h;
finanțarea încasată/plătită inclusă; fără reintrare pe aceeași piață în 24 h; variante: ambele, numai SHORT, numai LONG, ambele inversat (4).
Pragul t: 3,5 (Bonferroni unilateral 5% pentru ~125 de încercări cumulate în ciclu). t Newey-West cu decalaj 1 zi la pozițiile de 24 h."""
import json, math, os, sqlite3, statistics
AICI = os.path.dirname(os.path.abspath(__file__)); H = 3600000; COST = 21.0
c = sqlite3.connect("file:" + os.path.join(AICI, "inst_final", "instantaneu.db").replace("\\", "/") + "?mode=ro&immutable=1", uri=True)
n = {s: k for s, k in c.execute("SELECT symbol, COUNT(*) FROM candles WHERE symbol LIKE '%/USD:USD' GROUP BY symbol")}
syms = sorted(s for s, k in n.items() if not s.startswith(("USDC", "USDT")))                 # fără filtru pe numărul total de bare (ar folosi viitorul)
syms = [s for s in syms if not s.split("/")[0].endswith("X") or s.split("/")[0] in ("AVAX", "TRX", "IMX", "SNX", "DYDX", "CFX", "STX", "CVX", "IOTX")]   # fără acțiunile-jeton (sesiuni)
T = sorted({r[0] for r in c.execute("SELECT ts FROM candles WHERE symbol = 'BTC/USD:USD'")}); ix = {t: i for i, t in enumerate(T)}; N = len(T)
O = {}; C = {}; Hh = {}; V = {}; F = {}
for s in syms:
    o = [None] * N; cl = [None] * N; hi = [None] * N; v = [None] * N
    for ts, a, h_, b, vol in c.execute("SELECT ts, o, h, c, v FROM candles WHERE symbol = ? ORDER BY ts", (s,)):
        i = ix.get(ts)
        if i is not None and a and b and a > 0 and b > 0: o[i], cl[i], hi[i], v[i] = a, b, h_ or b, vol or 0.0
    O[s], C[s], Hh[s], V[s] = o, cl, hi, v
    f = [None] * N
    for ts, r in c.execute("SELECT ts, rate FROM funding WHERE symbol = ? ORDER BY ts", (s,)):
        i = ix.get(ts)
        if i is not None: f[i] = r
    F[s] = f
c.close()
PRE = {}
for s in syms:                                          # numărul de bare prezente până la i (prefix), pentru universul din trecut
    p = [0] * (N + 1)
    for i in range(N): p[i + 1] = p[i] + (1 if C[s][i] else 0)
    PRE[s] = p
def in_univers(s, i): return i >= 720 and PRE[s][i + 1] - PRE[s][i - 719] >= 648 and bool(C[s][i])

i0, i1 = 720, N - 30
a_dev, a_ev = i0 + int(0.60 * (i1 - i0)), i0 + int(0.85 * (i1 - i0)); PRAG_T = 3.5
PER = {"dezvoltare": (i0, a_dev), "evaluare": (a_dev, a_ev), "final": (a_ev, i1)}
def st(z, n, nw=0):
    d = [z[k] for k in sorted(z)]; k = len(d)
    if k < 5: return {"n": n, "zile": k, "nota": "sub 5 zile"}
    m = statistics.mean(d); g = [sum((d[j] - m) * (d[j - l] - m) for j in range(l, k)) / k for l in range(nw + 1)]; v = g[0] + sum(2 * (1 - l / (nw + 1)) * g[l] for l in range(1, nw + 1))
    return {"n": n, "zile": k, "net_pb_mediu": round(m, 2), "t": round(m / math.sqrt(v / k), 2) if v > 0 else None, "zile_pozitive_pct": round(100 * sum(x > 0 for x in d) / k, 1)}
def verdict(r):
    d, e, f = (r[p] for p in PER)
    if any("nota" in x for x in (d, e, f)): return "insuficient"
    if (d["t"] or 0) >= PRAG_T and (e["t"] or 0) >= 2 and f["net_pb_mediu"] > 0: return "merita confirmare prospectiva"
    return "respins" if min(d["net_pb_mediu"], e["net_pb_mediu"], f["net_pb_mediu"]) <= 0 else "insuficient"
MP = {}
def piata(i, h):
    if (i, h) not in MP:
        v = [C[s][i + h] / O[s][i + 1] - 1 for s in syms if in_univers(s, i) and O[s][i + 1] and C[s][i + h]]; MP[(i, h)] = statistics.mean(v) * 1e4 if len(v) >= 20 else None
    return MP[(i, h)]
def h4(tip, val, sens, lo, hi):
    h = 1 if tip == "ora" else 24; z = {}
    for i in range(lo, hi):
        t = T[i + 1]; ora = t // H % 24; zi = (t // 86400000 + 3) % 7                    # intrarea la începutul barei i+1; 0 = luni
        if i + h >= hi or (ora != val if tip == "ora" else (ora != 0 or zi != val)): continue
        m = piata(i, h)
        if m is not None: z[t // 86400000] = sens * m - COST
    return st(z, len(z))
var = [("ora", v, s) for v in range(24) for s in (1, -1)] + [("zi", v, s) for v in range(7) for s in (1, -1)]
nm = lambda v: f"{v[0]}_{v[1]}|{'LONG' if v[2] > 0 else 'SHORT'}"
dev = {v: h4(*v, *PER["dezvoltare"]) for v in var}; top = sorted(var, key=lambda v: -(dev[v].get("t") or -99))[:3]; R4 = {}
for v in top:
    r = {p: h4(*v, *PER[p]) for p in PER}; r["verdict"] = verdict(r); R4[nm(v)] = r
json.dump({"ipoteza": "ora din zi / ziua saptamanii", "incercari": len(var), "prag_t": PRAG_T, "cost_pb": COST, "piete": len(syms), "pozitive_pe_dezvoltare": sum((x.get("net_pb_mediu") or -1) > 0 for x in dev.values()),
           "miscarea_medie_bruta_pe_ora_dezvoltare_pb": {v[1]: round(dev[v]["net_pb_mediu"] + COST, 2) for v in var if v[0] == "ora" and v[2] > 0}, "cele_mai_bune_3": R4},
          open(os.path.join(AICI, "ciclu_h4_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
import bisect
EV = []
for s in syms:
    w = []; urm = 0; f = F[s]
    for i in range(N - 25):
        if f[i] is None: continue
        if i >= i0 and len(w) >= 648 and in_univers(s, i) and i >= urm:
            p95, p5 = w[int(0.95 * len(w))], w[int(0.05 * len(w))]; d = -1 if f[i] > p95 else 1 if f[i] < p5 else 0
            if d and O[s][i + 1]:
                urm = i + 24; j = i + 24; fr = [f[k] for k in range(i + 1, i + 25)]; lip = sum(x is None for x in fr)
                while j > i and not C[s][j]: j -= 1
                EV.append((i, s, d, (C[s][j] / O[s][i + 1] - 1) * 1e4 if j > i else 0.0, -sum(x for x in fr if x is not None) * 1e4, lip))
        bisect.insort(w, f[i])
        k = i - 719
        if k >= 0 and f[k] is not None: del w[bisect.bisect_left(w, f[k])]
def h5(fel, lo, hi):
    z = {}; n = 0
    for i, s, d, m, fin, lip in EV:
        if not (lo <= i and i + 24 < hi) or lip or (fel == "SHORT" and d > 0) or (fel == "LONG" and d < 0): continue
        q = -d if fel == "inversat" else d; z.setdefault(T[i] // 86400000, []).append(q * (m + fin) - COST); n += 1
    return st({k: statistics.mean(v) for k, v in z.items()}, n, 1)
R5 = {}
for fel in ("ambele", "SHORT", "LONG", "inversat"):
    r = {p: h5(fel, *PER[p]) for p in PER}; r["verdict"] = verdict(r); R5[fel] = r
json.dump({"ipoteza": "finantare extrema", "incercari": 4, "prag_t": PRAG_T, "cost_pb": COST, "evenimente": len(EV), "cu_rate_lipsa_excluse": sum(e[5] > 0 for e in EV), "variante": R5},
          open(os.path.join(AICI, "ciclu_h5_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
