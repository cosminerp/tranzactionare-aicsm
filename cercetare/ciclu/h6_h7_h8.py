"""Ciclul orar, ipotezele 6, 7, 8 (23.12). Fixate înainte de rezultat; instantaneu imuabil, numai citire; univers numai din trecut (≥ 90% din
ultimele 720 de bare); nicio poziție nu trece granița perioadei; dezvoltare 60% / evaluare 25% / final 15%; prag t 3,5 (~131 de încercări
cumulate); t Newey-West pe zile; cost 21 pb pe unitatea de expunere; finanțarea orară inclusă (ratele lipsă = caz exclus).
H6: regula R07 neschimbată pe bare de 4 h (stopul ei, raport 1,0, cel mult 30 de bare); direct și inversat (aceleași momente, stop simetric).
H7: la fiecare 168 h, cele 20 de perechi cu cea mai mare corelație a randamentelor orare pe ultimele 720 h; |z| ≥ 2 al logaritmului raportului
    față de media ultimelor 168 h → SHORT pe cea scumpă, LONG pe cea ieftină, 24 h, jumătate + jumătate; convergență și divergență.
H8: la 00 UTC, numai dacă |BTC pe 24 h| ≥ 2%: LONG primele 20% / SHORT ultimele 20% după randamentul pe 24 h minus al BTC, 24 h; direct și inversat."""
import numpy as np, sys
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

sys.path.insert(0, os.path.join(AICI, "cod"))
from pariuai_r07net import scalp_reguli as R
i0, i1 = 720, N - 30; a_dev, a_ev = i0 + int(0.60 * (i1 - i0)), i0 + int(0.85 * (i1 - i0)); PRAG_T = 3.5
PER = {"dezvoltare": (i0, a_dev), "evaluare": (a_dev, a_ev), "final": (a_ev, i1)}
def st(ev, nw):
    """ev: [(indice bară intrare, net pb)] → medie pe zi, apoi t Newey-West pe zilele cu evenimente."""
    z = {}
    for i, x in ev: z.setdefault(T[i] // 86400000, []).append(x)
    d = [statistics.mean(z[k]) for k in sorted(z)]; k = len(d)
    if k < 10: return {"n": len(ev), "zile": k, "nota": "sub 10 zile"}
    m = statistics.mean(d); g = [sum((d[j] - m) * (d[j - l] - m) for j in range(l, k)) / k for l in range(min(nw, k - 1) + 1)]
    v = g[0] + sum(2 * (1 - l / (nw + 1)) * g[l] for l in range(1, len(g)))
    return {"n": len(ev), "zile": k, "net_mediu_pb_pe_caz": round(statistics.mean(x for _, x in ev), 2), "net_pb_mediu": round(m, 2), "t": round(m / math.sqrt(v / k), 2) if v > 0 else None}
def verdict(r):
    d, e, f = (r[p] for p in PER)
    if any("nota" in x for x in (d, e, f)): return "insuficient"
    if (d["t"] or 0) >= PRAG_T and (e["t"] or 0) >= 2 and f["net_pb_mediu"] > 0: return "merita confirmare prospectiva"
    return "respins" if min(d["net_pb_mediu"], e["net_pb_mediu"], f["net_pb_mediu"]) <= 0 else "insuficient"
def raport(ev, nw):
    r = {p: st([(i, x) for i, j, x in ev if lo <= i and j < hi], nw) for p, (lo, hi) in PER.items()}; r["verdict"] = verdict(r); return r
def fin(s, a, b):
    x = [F[s][k] for k in range(a, b + 1)]; return None if any(v is None for v in x) else -sum(x) * 1e4                # LONG, în pb
out = {"prag_t": PRAG_T, "cost_pb": COST, "piete": len(syms), "variante": {}}
# --- H6
c = sqlite3.connect("file:" + os.path.join(AICI, "inst_final", "instantaneu.db").replace("\\", "/") + "?mode=ro&immutable=1", uri=True); E6 = {"direct": [], "inversat": []}; neg = 0
for s in syms:
    rr = [r for r in c.execute("SELECT ts, o, h, l, c, v FROM candles WHERE symbol = ? ORDER BY ts", (s,)) if r[1] and r[2] and r[3] and r[4] and r[2] >= r[3]]
    if len(rr) < 1000: continue
    b = R.agrega(R.Bare([r[0] // 1000 for r in rr], *[[float(r[k]) if r[k] is not None else math.nan for r in rr] for k in range(1, 6)], 3600), 4)
    for i, d, sp in R.semnale(b, R.Ind(b), "R07"):
        if i + 1 + R.MAX_BARE >= b.n or b.o[i + 1] <= 0: continue
        a = ix.get(b.ts[i + 1] * 1000)
        if a is None or not in_univers(s, a - 1): continue
        for nume, q in (("direct", d), ("inversat", -d)):
            brut, _, nb = R.iesire(b, i + 1, b.o[i + 1], q, sp, 1.0); j = min(N - 1, a + 4 * nb - 1); f = fin(s, a, j)
            if f is None: neg += 1; continue
            E6[nume].append((a, a + 4 * R.MAX_BARE, brut + q * f - COST))
c.close()
for k, v in E6.items(): out["variante"]["H6_R07_4h|" + k] = raport(v, 5)
out["H6_excluse_rate_lipsa"] = neg
# --- H7
LC = np.array([[math.log(x) if x else np.nan for x in C[s]] for s in syms]); RE = np.full_like(LC, np.nan); RE[:, 1:] = LC[:, 1:] - LC[:, :-1]; E7 = []; urm = {}; ales = 0
for w in range(i0, i1 - 25, 168):
    el = [k for k, s in enumerate(syms) if in_univers(s, w)]; X = RE[el, w - 719:w + 1]; ok = np.isfinite(X).all(axis=1); el = [k for k, q in zip(el, ok) if q]
    if len(el) < 20: continue
    K = np.nan_to_num(np.corrcoef(RE[el, w - 719:w + 1])); iu = np.triu_indices(len(el), 1); top = np.argsort(-K[iu], kind="stable")[:20]; ales += 1
    for t in top:
        p, q = el[iu[0][t]], el[iu[1][t]]; dif = LC[p] - LC[q]
        for i in range(w, min(w + 168, i1 - 25)):
            if i < urm.get((p, q), 0): continue
            v = dif[i - 167:i + 1]
            if not np.isfinite(v).all(): continue
            sd = v.std()
            if sd <= 0 or abs(v[-1] - v.mean()) < 2 * sd: continue
            sg = -1 if v[-1] > v.mean() else 1; sp, sq = syms[p], syms[q]; j = i + 24
            if not (O[sp][i + 1] and O[sq][i + 1] and C[sp][j] and C[sq][j]): continue
            fp, fq = fin(sp, i + 1, j), fin(sq, i + 1, j)
            if fp is None or fq is None: continue
            urm[(p, q)] = j; E7.append((i, j, sg * 0.5 * (((C[sp][j] / O[sp][i + 1] - 1) - (C[sq][j] / O[sq][i + 1] - 1)) * 1e4 + fp - fq)))
out["variante"]["H7_perechi|convergenta"] = raport([(i, j, x - COST) for i, j, x in E7], 1); out["variante"]["H7_perechi|divergenta"] = raport([(i, j, -x - COST) for i, j, x in E7], 1); out["H7_alegeri_de_perechi"] = ales
# --- H8
B = "BTC/USD:USD"; E8 = []
for i in range(i0, i1 - 25):
    if T[i + 1] // H % 24 or not (C[B][i] and C[B][i - 24]): continue
    rb = C[B][i] / C[B][i - 24] - 1
    if abs(rb) < 0.02: continue
    x = sorted((C[s][i] / C[s][i - 24] - 1 - rb, s) for s in syms if s != B and in_univers(s, i) and C[s][i - 24])
    if len(x) < 20: continue
    k = max(2, len(x) // 5); L = []
    for sg, gr in ((1, x[-k:]), (-1, x[:k])):
        v = []
        for _, s in gr:
            if not O[s][i + 1]: continue
            f = fin(s, i + 1, i + 24); j = i + 24
            if f is None: continue
            while j > i and not C[s][j]: j -= 1
            v.append(sg * ((C[s][j] / O[s][i + 1] - 1) * 1e4 + f) if j > i else 0.0)
        if v: L.append(statistics.mean(v))
    if len(L) == 2: E8.append((i, i + 24, sum(L) / 2))
out["variante"]["H8_impuls_vs_BTC|direct"] = raport([(i, j, x - COST) for i, j, x in E8], 1); out["variante"]["H8_impuls_vs_BTC|inversat"] = raport([(i, j, -x - COST) for i, j, x in E8], 1)
json.dump(out, open(os.path.join(AICI, "ciclu_h678_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
