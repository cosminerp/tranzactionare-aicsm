"""Ciclul orar, ipoteza 2 (22.12): după o oră cu |mișcare BTC| ≥ 1%, piețele cu beta mare continuă?
Fixat înainte de rezultat: eveniment = bara orară BTC cu |c/c_anterior − 1| ≥ 1%; beta pe 168 h (≥ 100 ore comune) față de BTC, cunoscut la
închiderea barei; se iau primele 20% după beta, în sensul BTC (direct) sau opus (inversat); intrare la deschiderea barei următoare, ieșire la
închiderea după h = 1 sau 3 ore; cost 21 pb pe poziție. 4 variante. Dezvoltare 60% / evaluare 25% / final 15% pe timp; t pe zile. Numai citire."""
import json, math, os, sqlite3, statistics
AICI = os.path.dirname(os.path.abspath(__file__)); COST = 21.0; PRAG = 0.01; PRAG_T = 3.1
c = sqlite3.connect("file:" + os.path.join(AICI, "inst_final", "instantaneu.db").replace("\\", "/") + "?mode=ro&immutable=1", uri=True)
n = {s: k for s, k in c.execute("SELECT symbol, COUNT(*) FROM candles WHERE symbol LIKE '%/USD:USD' GROUP BY symbol")}
mx = max(n.values()); syms = sorted(s for s, k in n.items() if k >= 0.9 * mx and not s.startswith(("USDC", "USDT")) and s != "BTC/USD:USD")
syms = [s for s in syms if not s.split("/")[0].endswith("X") or s.split("/")[0] in ("AVAX", "TRX", "IMX", "SNX", "DYDX", "CFX", "STX", "CVX", "IOTX")]
T = sorted({r[0] for r in c.execute("SELECT ts FROM candles WHERE symbol = 'BTC/USD:USD'")}); ix = {t: i for i, t in enumerate(T)}; N = len(T)
def serie(s):
    o = [None] * N; cl = [None] * N
    for ts, a, b in c.execute("SELECT ts, o, c FROM candles WHERE symbol = ? ORDER BY ts", (s,)):
        i = ix.get(ts)
        if i is not None and a and b and a > 0 and b > 0: o[i], cl[i] = a, b
    r = [None] * N
    for i in range(1, N):
        if cl[i] and cl[i - 1]: r[i] = cl[i] / cl[i - 1] - 1
    return o, cl, r
OB, CB, RB = serie("BTC/USD:USD"); D = {s: serie(s) for s in syms}; c.close()
i0, i1 = 200, N - 8
a_dev, a_ev = i0 + int(0.60 * (i1 - i0)), i0 + int(0.85 * (i1 - i0))
PER = {"dezvoltare": (i0, a_dev), "evaluare": (a_dev, a_ev), "final": (a_ev, i1)}
EV = [i for i in range(i0, i1) if RB[i] is not None and abs(RB[i]) >= PRAG]
def beta(s, i):
    x = []; y = []
    rs = D[s][2]
    for j in range(i - 167, i + 1):
        if RB[j] is not None and rs[j] is not None: x.append(RB[j]); y.append(rs[j])
    if len(x) < 100: return None
    mx_, my_ = sum(x) / len(x), sum(y) / len(y); sxx = sum((a - mx_) ** 2 for a in x)
    return sum((a - mx_) * (b - my_) for a, b in zip(x, y)) / sxx if sxx else None
SEL = {}
for i in EV:
    b = [(beta(s, i), s) for s in syms]; b = sorted((v, s) for v, s in b if v is not None and D[s][0][i + 1])
    if len(b) >= 20: SEL[i] = [s for _, s in b[-max(2, len(b) // 5):]]
def ruleaza(h, inv, lo, hi):
    zile = {}; poz = 0; ev = 0
    for i in EV:
        if not (lo <= i < hi) or i not in SEL: continue
        sens = (1 if RB[i] > 0 else -1) * (-1 if inv else 1)
        v = [sens * (D[s][1][i + h] / D[s][0][i + 1] - 1) * 1e4 - COST for s in SEL[i] if D[s][1][i + h]]
        if not v: continue
        zile.setdefault(T[i] // 86400000, []).append(statistics.mean(v)); poz += len(v); ev += 1
    if len(zile) < 5: return {"evenimente": ev, "zile": len(zile), "nota": "sub 5 zile"}
    d = [sum(v) for v in zile.values()]; sd = statistics.stdev(d)
    return {"evenimente": ev, "pozitii": poz, "zile": len(d), "net_pb_pe_eveniment": round(sum(d) / ev, 2), "net_pb_pe_zi_cu_eveniment": round(statistics.mean(d), 2),
            "t_zile": round(statistics.mean(d) / (sd / math.sqrt(len(d))), 2) if sd > 0 else None, "zile_pozitive_pct": round(100 * sum(x > 0 for x in d) / len(d), 1)}
out = {"ipoteza": "urmarea BTC dupa o ora de >= 1%", "piete": len(syms), "ore": N, "evenimente_total": len(EV), "cost_pb": COST, "prag_t": PRAG_T, "variante": {}}
for h in (1, 3):
    for inv in (False, True):
        r = {p: ruleaza(h, inv, *PER[p]) for p in PER}; d, e, f = r["dezvoltare"], r["evaluare"], r["final"]
        if any("nota" in x for x in (d, e, f)): v = "insuficient"
        elif (d["t_zile"] or 0) >= PRAG_T and e["net_pb_pe_eveniment"] > 0 and f["net_pb_pe_eveniment"] > 0 and (e["t_zile"] or 0) >= 2: v = "merita confirmare prospectiva"
        elif d["net_pb_pe_eveniment"] <= 0 or e["net_pb_pe_eveniment"] <= 0 or f["net_pb_pe_eveniment"] <= 0: v = "respins"
        else: v = "insuficient"
        r["verdict"] = v; out["variante"][f"h{h}|{'inversat' if inv else 'direct'}"] = r
json.dump(out, open(os.path.join(AICI, "ciclu_h2_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
