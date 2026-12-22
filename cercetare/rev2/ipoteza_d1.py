"""H-D1 (pre-înregistrată): participă dacă |mișcarea estimată| ≥ 2 × (taxe + spread) estimate la intrare (M23). Împărțire
cronologică 2/3 dezvoltare, 1/3 verificare. Net pb pe noționalul inițial (M43-net C) și R; martori: proporțional, 200 aleatoare potrivite."""
import json, math, random, sqlite3, statistics, sys, collections
sys.path.insert(0, "/home/claude/tranzactionare-aicsm"); sys.path.insert(0, "/home/claude/tranzactionare-aicsm/cercetare/rev2")
import statistici as ST
from pariuai import selectie_m43_net as SN
ACUM = 1797881136359; ZI = 86_400_000
c = sqlite3.connect("/home/claude/r07net/copie.db")
m23 = {int(r[0]): r[1:] for r in c.execute("SELECT trade_id, miscare_pb, taxe_pb, spread_pb, finantare_pb FROM m23_enet WHERE trade_id IS NOT NULL")}
sp = {int(r[0]): r[1] for r in c.execute("SELECT trade_id, spread FROM executii WHERE mod='simulare' AND faza='intrare'")}
eps = sorted([e for e in SN.colecteaza(c, ACUM) if e["eligibil_lectie"] and e["R_C"] is not None and e["id"] in m23 and m23[e["id"]][0] is not None], key=lambda e: e["t_intrare"])
for e in eps:
    mis, tax, spr, fin = m23[e["id"]]
    e["participa"] = abs(mis) >= 2 * ((tax or 0) + (spr or 0))
n = len(eps); k = 2 * n // 3; dev, ver = eps[:k], eps[k:]
q = sorted(sp.get(e["id"]) or 0 for e in eps); q1, q2 = q[n // 3], q[2 * n // 3]
strat = lambda e: (e["t_intrare"] // ZI, e["sens"], 0 if (sp.get(e["id"]) or 0) <= q1 else 1 if (sp.get(e["id"]) or 0) <= q2 else 2)
def evalueaza(sub):
    p = [e for e in sub if e["participa"]]; np_ = [e for e in sub if not e["participa"]]
    if not p: return {"n": len(sub), "participante": 0}
    sA = math.fsum(e["R_C"] for e in sub); sP = math.fsum(e["R_C"] for e in p)
    g = collections.defaultdict(list)
    for e in sub: g[strat(e)].append(e)
    cnt = collections.Counter(strat(e) for e in p); sims = []
    for seed in range(200):
        rnd = random.Random(20261222 + seed); sims.append(math.fsum(math.fsum(e["R_C"] for e in rnd.sample(g[s], m)) for s, m in cnt.items()))
    sims.sort()
    return {"n": len(sub), "participante": len(p), "net_pb_mediu_participante": round(statistics.mean(e["pb_C"] for e in p), 2),
            "net_pb_mediu_restul": round(statistics.mean(e["pb_C"] for e in np_), 2) if np_ else None, "R_participante": round(sP, 3), "R_toate": round(sA, 3),
            "proportional_R": round(sA * len(p) / len(sub), 3), "aleator_potrivit_mediana_R": round(statistics.median(sims), 3),
            "aleator_p2_5_p97_5": [round(sims[4], 3), round(sims[194], 3)], "percentila": (lambda p_: None if p_ is None else round(p_, 1))(ST.percentila_rang(sims, sP, len(p))),
            "interval_utc_ms": [sub[0]["t_intrare"], sub[-1]["t_intrare"]]}
d, v = evalueaza(dev), evalueaza(ver)
verdict = "respinsă" if (not v.get("participante") or v["net_pb_mediu_participante"] <= 0 or v["R_participante"] <= v["aleator_potrivit_mediana_R"]) else "merită confirmare prospectivă"
out = {"ipoteza": "H-D1", "episoade": n, "dezvoltare": d, "verificare": v, "verdict_regula": verdict, "nota": "contul a fost deja inspectat: rezultatul rămâne exploratoriu"}
json.dump(out, open("/home/claude/rev2/ipoteza_d1_rezultat.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=0))
