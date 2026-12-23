"""Mandat 22.12 seara, punctul G: îngheață modelul P+V EXACT al ferestrei FINAL_dec din studiu_dovada (antrenare 06.06–31.10, prag din noiembrie),
pe instantaneul imuabil, și verifică reproducerea cifrelor publicate pe decembrie (475 selecții, brut +40,86, net +19,86 pb). Numai citire.
Grupele de volatilitate ale martorului (treimi de sd20) vin numai din perioada de antrenare."""
import hashlib, json, os, sys
AICI = os.path.dirname(os.path.abspath(__file__)); os.environ["SCALP_BAZA"] = os.path.join(AICI, "inst_final", "instantaneu.db").replace("\\", "/")
sys.path.insert(0, os.path.join(AICI, "..", "scalp5"))
import math
import studiu_dovada as D, studiu_reguli as S
fam = D.FAMILII["P+V"]; po = S.incarca("candles", 3600, D.LUNI[-1][2], D.LUNI[0][1]); rows = S.randuri(po, D.LUNI)
nume, tren_l, cal_l, ev_l = D.FERESTRE[-1]
tren = sorted((r for l in tren_l for r in rows[l]), key=lambda r: r[0]); cal, ev = rows[cal_l], rows[ev_l]
st = {}
for v in fam:
    xs = [r[1][v] for r in tren]; m = sum(xs) / len(xs); st[v] = (m, math.sqrt(sum((a - m) ** 2 for a in xs) / len(xs)) or 1.0)
vec = lambda r: [max(-5.0, min(5.0, (r[1][v] - st[v][0]) / st[v][1])) for v in fam]
w, b0 = S.logistica([vec(r) for r in tren], [1.0 if r[2] > 0 else 0.0 for r in tren])
pr = lambda r: 1 / (1 + math.exp(-max(-30.0, min(30.0, b0 + sum(a * c for a, c in zip(w, vec(r)))))))
pc = sorted(abs(pr(r) - 0.5) for r in cal); prag = pc[int(0.9 * len(pc))]
sel = [(r, 1 if pr(r) > 0.5 else -1) for r in ev if abs(pr(r) - 0.5) >= prag]
g = [d * r[2] for r, d in sel]; rev = [(-1 if r[1]["r60"] > 0 else 1) * r[2] for r, d in sel]
sd = sorted(r[4] for r in tren)
z = {"trasaturi": fam, "medie": [st[v][0] for v in fam], "abatere": [st[v][1] for v in fam], "greutati": w, "termen_liber": b0, "prag": prag,
     "univers": sorted(po), "volatilitate_treimi_sd20_pb": [sd[len(sd) // 3], sd[2 * len(sd) // 3]]}
z["amprenta"] = hashlib.sha256(json.dumps(z, sort_keys=True).encode()).hexdigest()[:16]
rez = {"model": z, "randuri": [len(tren), len(cal), len(ev)], "reproducere_decembrie": {"n": len(g), "brut_pb": round(sum(g) / len(g), 2), "net_pb": round(sum(g) / len(g) - 21, 2),
       "revenire_net_pb": round(sum(rev) / len(rev) - 21, 2), "prag": round(prag, 4), "publicat": {"n": 475, "brut_pb": 40.86, "net_pb": 19.86, "revenire_net_pb": 16.24, "prag": 0.3517, "randuri": [26240, 5720, 3600]}}}
json.dump(rez, open(os.path.join(AICI, "model_pv_inghetat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
