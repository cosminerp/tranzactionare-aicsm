"""Al doilea calcul al brațului principal, scris separat (bucle simple, fără matrice), și încercările de a-l dărâma. Fixate înainte de rulare; nu schimbă regula."""
import json, math, os, statistics as S, sys, time
from collections import defaultdict
A = os.path.dirname(os.path.abspath(__file__)); D = json.load(open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(A, "saptamanal.json"))); W = 604800
B = {s: {r[0]: r for r in v} for s, v in D.items()}; T = sorted({t for v in B.values() for t in v}); T = list(range(T[0], T[-1] + W, W))
ST = {}
for s, b in B.items():
    n = 0; ST[s] = {}
    for t in T:
        if t not in b: continue
        n += 1
        if n < 26: continue
        rs = [b[t - k * W][2] / b[t - (k + 1) * W][2] - 1 for k in range(12) if t - k * W in b and t - (k + 1) * W in b]
        if len(rs) < 10: continue
        v = S.median(b[t - k * W][3] if t - k * W in b else 0.0 for k in range(8)); sd = S.pstdev(rs)
        if v < 5e5 or sd <= 0: continue
        z = [b[t][2] / b[t - k * W][2] if t - k * W in b else None for k in (2, 4, 8, 16)]; ST[s][t] = (v, sd, 0.0 if z[3] is None else sum((x > 1) - (x < 1) for x in z if x) / sum(x is not None for x in z))
def ruleaza(cost=1.0, fin_l=.10, fin_s=0.0, intarziere=0, plafon=None, fara=(), univers=40, picior=None, nou=26, limita=.10, spread_s=0.0):
    out = []; vechi = {}; con = defaultdict(float); n = 0
    for t in T:
        U = sorted(((ST[s][t][0], s) for s in ST if t in ST[s] and s not in fara), reverse=True)[:univers]
        if len(U) < 5 and univers >= 5 or not U: 
            if out: out.append((t, 0.0))
            vechi = {}; continue
        w = {}; top = {s for _, s in U[:5]}
        for _, s in U:
            v, sd, tr = ST[s][t]; tr = max(tr, 0) if picior == "long" else min(tr, 0) if picior == "short" else tr; w[s] = tr * min(1, limita / sd) / len(U)
        a, z = t + (1 + intarziere) * W, t + (2 + intarziere) * W; g = 0.0
        if z > T[-1]: break
        for s, x in w.items():
            if a in B[s] and z in B[s]:
                y = B[s][z][1] / B[s][a][1] - 1; y = max(-plafon, min(plafon, y)) if plafon else y; g += x * y; con[s] += x * y; n += x != 0
        c = sum(abs(w.get(s, 0) - vechi.get(s, 0)) * (10.5 if s in top else 18) * 1e-4 for s in set(w) | set(vechi)) * cost + sum(x for x in w.values() if x > 0) * fin_l / 52 * cost - sum(x for x in w.values() if x < 0) * fin_s / 52
        vechi = w; out.append((t, g - c))
    return out, con, n
def st(o, de=0):
    x = [v for t, v in o if time.gmtime(t + 2 * W).tm_year >= de]; q = len(x); m = sum(x) / q; e = [v - m for v in x]; s2 = sum(v * v for v in e) / q + 2 * sum((1 - L / 5) * sum(e[i] * e[i - L] for i in range(L, q)) / q for L in range(1, 5)); an = defaultdict(float); [an.__setitem__(time.gmtime(t + 2 * W).tm_year, an[time.gmtime(t + 2 * W).tm_year] + v) for t, v in o]
    return {"n": q, "net_pct_an": round(5200 * m, 1), "t": round(m / math.sqrt(s2 / q), 2), "ani_plus": f"{sum(v > 0 for a, v in an.items() if a >= de)}/{sum(a >= de for a in an)}"}
b, con, n = ruleaza(); r = {"al_doilea_calcul": {**st(b), "pozitii": n}, "de_la_2018": st(b, 2018), "din_2023": st(b, 2023)}; dom = sorted(con, key=con.get, reverse=True)[:3]; r["primele_3_monede"] = {s: round(100 * con[s], 1) for s in dom}
for k, a in (("fara_cele_mai_bune_3_monede", dict(fara=dom)), ("intrare_cu_o_saptamana_mai_tarziu", dict(intarziere=1)), ("miscari_plafonate_la_50pct", dict(plafon=.5)), ("cost_x3", dict(cost=3)), ("short_plateste_20pct_pe_an", dict(fin_s=.20)), ("numai_primele_10_piete", dict(univers=10)), ("numai_long", dict(picior="long")), ("numai_short", dict(picior="short"))):
    q = ruleaza(**a)[0]; r[k] = {**st(q, 2018), "din_2023": st(q, 2023)["net_pct_an"]}
x = sorted((v, t) for t, v in b if time.gmtime(t).tm_year >= 2018); tot = sum(v for v, _ in x); r["fara_cele_mai_bune_10_saptamani_pct_an"] = round(5200 * (tot - sum(v for v, _ in x[-10:])) / len(x), 1)
json.dump(r, open(os.path.join(A, "verificare.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1); [print(k, v) for k, v in r.items()]
