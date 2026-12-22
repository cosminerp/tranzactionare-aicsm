"""Ciclul orar, ipoteza 3 (22.12): după o oră extremă pe o piață (interval ≥ 3× intervalul mediu al ultimelor 24 de bare ȘI volum ≥ 3× media
ultimelor 20), prețul se întoarce (inversat) sau continuă (direct)? Sensul orei = semnul (c − o). Intrare la deschiderea barei următoare,
ieșire la închiderea după h = 1 sau 6 ore; cost 21 pb. 4 variante, fixate înainte de rezultat. Pe fiecare bară: media pe piețele cu eveniment;
pe zi: suma barelor. Dezvoltare 60% / evaluare 25% / final 15%; t pe zile. Numai citire, agregate."""
import json, math, os, sqlite3, statistics
AICI = os.path.dirname(os.path.abspath(__file__)); COST = 21.0; PRAG_T = 3.1
c = sqlite3.connect("file:" + os.path.join(AICI, "inst_final", "instantaneu.db").replace("\\", "/") + "?mode=ro&immutable=1", uri=True)
n = {s: k for s, k in c.execute("SELECT symbol, COUNT(*) FROM candles WHERE symbol LIKE '%/USD:USD' GROUP BY symbol")}
mx = max(n.values()); syms = sorted(s for s, k in n.items() if k >= 0.9 * mx and not s.startswith(("USDC", "USDT")))
syms = [s for s in syms if not s.split("/")[0].endswith("X") or s.split("/")[0] in ("AVAX", "TRX", "IMX", "SNX", "DYDX", "CFX", "STX", "CVX", "IOTX")]
T = sorted({r[0] for r in c.execute("SELECT ts FROM candles WHERE symbol = 'BTC/USD:USD'")}); ix = {t: i for i, t in enumerate(T)}; N = len(T)
EV = {}                                              # i -> [(simbol, sens, o_urm, {h: c})]
O = {}; C = {}
for s in syms:
    o = [None] * N; cl = [None] * N; rg = [None] * N; v = [None] * N
    for ts, a, hi, lo, b, vol in c.execute("SELECT ts, o, h, l, c, v FROM candles WHERE symbol = ? ORDER BY ts", (s,)):
        i = ix.get(ts)
        if i is not None and a and b and hi and lo and a > 0 and b > 0: o[i], cl[i], rg[i], v[i] = a, b, (hi - lo) / a, vol or 0.0
    O[s], C[s] = o, cl
    for i in range(30, N - 8):
        if rg[i] is None or cl[i] == o[i]: continue
        pr = [x for x in rg[i - 24:i] if x is not None]; pv = [x for x in v[i - 20:i] if x is not None]
        if len(pr) < 20 or len(pv) < 20: continue
        mr, mv = sum(pr) / len(pr), sum(pv) / len(pv)
        if mr > 0 and mv > 0 and rg[i] >= 3 * mr and v[i] >= 3 * mv and o[i + 1]:
            EV.setdefault(i, []).append((s, 1 if cl[i] > o[i] else -1))
c.close()
i0, i1 = 200, N - 8
a_dev, a_ev = i0 + int(0.60 * (i1 - i0)), i0 + int(0.85 * (i1 - i0))
PER = {"dezvoltare": (i0, a_dev), "evaluare": (a_dev, a_ev), "final": (a_ev, i1)}
def ruleaza(h, inv, lo, hi):
    zile = {}; poz = 0
    for i, lst in EV.items():
        if not (lo <= i < hi): continue
        v = [(-sg if inv else sg) * (C[s][i + h] / O[s][i + 1] - 1) * 1e4 - COST for s, sg in lst if C[s][i + h]]
        if not v: continue
        zile.setdefault(T[i] // 86400000, []).append(statistics.mean(v)); poz += len(v)
    if len(zile) < 5: return {"pozitii": poz, "zile": len(zile), "nota": "sub 5 zile"}
    d = [sum(v) for v in zile.values()]; sd = statistics.stdev(d); nb = sum(len(v) for v in zile.values())
    return {"pozitii": poz, "bare_cu_eveniment": nb, "zile": len(d), "net_pb_pe_bara": round(sum(d) / nb, 2), "net_pb_pe_zi": round(statistics.mean(d), 2),
            "t_zile": round(statistics.mean(d) / (sd / math.sqrt(len(d))), 2) if sd > 0 else None, "zile_pozitive_pct": round(100 * sum(x > 0 for x in d) / len(d), 1)}
out = {"ipoteza": "ora extrema: intoarcere sau continuare", "piete": len(syms), "ore": N, "evenimente_total": sum(len(v) for v in EV.values()), "cost_pb": COST, "prag_t": PRAG_T, "variante": {}}
for h in (1, 6):
    for inv in (True, False):
        r = {p: ruleaza(h, inv, *PER[p]) for p in PER}; d, e, f = r["dezvoltare"], r["evaluare"], r["final"]
        if any("nota" in x for x in (d, e, f)): v = "insuficient"
        elif (d["t_zile"] or 0) >= PRAG_T and e["net_pb_pe_bara"] > 0 and f["net_pb_pe_bara"] > 0 and (e["t_zile"] or 0) >= 2: v = "merita confirmare prospectiva"
        elif d["net_pb_pe_bara"] <= 0 or e["net_pb_pe_bara"] <= 0 or f["net_pb_pe_bara"] <= 0: v = "respins"
        else: v = "insuficient"
        r["verdict"] = v; out["variante"][f"h{h}|{'inversat' if inv else 'direct'}"] = r
json.dump(out, open(os.path.join(AICI, "ciclu_h3_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
