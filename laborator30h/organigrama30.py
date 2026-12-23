"""H07, H08, H20 — rulează modulul aplicației (copia izolată) pe instantaneul laboratorului. Numai citire."""
import json, math, os, random, sqlite3, statistics as S, sys, time
from collections import Counter, defaultdict
A = os.path.dirname(os.path.abspath(__file__)); sys.dont_write_bytecode = True; sys.path.insert(0, r"D:\AITrading")
import importlib.util, pariuai.company
sp = importlib.util.spec_from_file_location("pariuai.company.fise_decizii", os.path.join(A, "cod", "fise_decizii.py")); f = importlib.util.module_from_spec(sp); sys.modules[sp.name] = f; sp.loader.exec_module(f)
db = os.path.join(A, "inst", "memorie.db"); ac = json.load(open(os.path.join(A, "moment.json")))["moment_ms"]; T = {}
def cr(n, g): t = time.perf_counter(); x = g(); T[n] = round((time.perf_counter() - t) * 1000, 1); return x
o = {"relatii": cr("relatii", lambda: f.relatii(db, 24, ac))}
o["liste"] = {s: (lambda x: {k: x.get(k) for k in ("total", "intrari", "refuzuri", "mature", "plafon_atins", "ultima_decizie", "optiuni", "eroare")})(cr("lista_" + s, lambda: f.lista(db, s, 336, acum_ms=ac, pe_pagina=1))) for s in f.SURSE}
cr("lista_birou_24h", lambda: f.lista(db, "birou", 24, acum_ms=ac)); cr("lista_motor_24h", lambda: f.lista(db, "motor", 24, acum_ms=ac))
o["fise"] = {}
for s in f.SURSE:
    for tip in ("intrare", "refuz"):
        for mt in ("matur", "în așteptare", "fără rezultat urmărit"):
            L = f.lista(db, s, 336 if s != "motor" else 120, tip=tip, maturitate=mt, acum_ms=ac, pe_pagina=200)["randuri"]
            if not L: continue
            v = [f.fisa(db, x["id"], acum_ms=ac) for x in L[:60]]; best = max(v, key=lambda x: (len(x["schimbat_de"]) > 0, len(x["lectie"]) > 0, sum(q["stare"] == "prezentă" for q in x["lant"])))
            em = f.fisa(db, best["id"], "emitere", ac)
            o["fise"][f"{s}|{tip}|{mt}"] = {"fisa": best, "la_emitere": {"rezultat": em["rezultat"], "lectie": em["lectie"], "lant": [(z["veriga"], z["stare"]) for z in em["lant"]]}, "verificate": len(v), "lant_complet": sum(x["lant_complet"] for x in v), "lipsa": dict(Counter(z for x in v for z in x["verigi_lipsa"]))}
cr("fisa", lambda: f.fisa(db, next(iter(o["fise"].values()))["fisa"]["id"], acum_ms=ac))
# H20 — contribuția fiecărui rol și a fiecărui birou, pe tot istoricul matur; blocuri de 3 zile
c = sqlite3.connect("file:" + db.replace("\\", "/") + "?mode=ro&immutable=1", uri=True); rnd = random.Random(20261223)
def boot(z, n=10000):
    k = sorted(z); v = [z[x] for x in k]; b = [sum(v[i:i + 3]) for i in range(0, len(v) - 2)]; m = max(1, round(len(v) / 3))
    if len(b) < 3: return None
    r = sorted(sum(rnd.choice(b) for _ in range(m)) for _ in range(n)); return [round(r[int(.025 * n)], 1), round(r[int(.975 * n)], 1)]
rl = defaultdict(lambda: {"n": 0, "sch": 0, "e": defaultdict(float), "pro": 0}); bi = {}
for ts, rol, sch, a, b, pv in c.execute("SELECT f.ts, f.rol, f.schimbat, d.net_pb, f.net_pb, d.provenienta FROM acad_decizii_fara f JOIN acad_decizii d ON d.ts=f.ts AND d.desk=f.desk AND d.model=f.model AND d.h=6 WHERE d.stare='complete' AND f.net_pb IS NOT NULL"):
    x = rl[rol]; x["n"] += 1; x["sch"] += sch or 0; x["pro"] += pv == "shadow_prospectiv"; x["e"][ts // 86400000] += (a - b) if sch else 0.0
o["contributii_roluri"] = [{"rol": k, "decizii": v["n"], "prospective": v["pro"], "schimbate": v["sch"], "efect_net_pb": round(sum(v["e"].values()), 1), "ic95_blocuri_3z": boot(v["e"]), "zile": len(v["e"])} for k, v in sorted(rl.items())]
bz = defaultdict(lambda: defaultdict(float)); st = defaultdict(lambda: [0, 0, 0.0, 0.0, 0])
for ts, d, dec, n, cf in c.execute("SELECT ts, desk, decizie, net_pb, contrafactual_pb FROM acad_decizii WHERE model='coord-ctl-1' AND stare='complete' AND desk!='-'"):
    s = st[d]; s[0] += 1; s[1] += dec != "CASH"; s[2] += n or 0; s[3] += cf or 0 if dec == "CASH" else 0; s[4] += dec == "CASH"; bz[d][ts // 86400000] += n or 0
tot = sum(s[2] for s in st.values())
o["contributii_birouri"] = [{"birou": d, "decizii": s[0], "intrari": s[1], "net_pb": round(s[2], 1), "ic95_blocuri_3z": boot(bz[d]), "refuzuri": s[4], "contrafactual_refuzuri_pb": round(s[3], 1), "totalul_fara_birou_pb": round(tot - s[2], 1)} for d, s in sorted(st.items())]
o["total_birouri_pb"] = round(tot, 1); rez = defaultdict(float); [rez.__setitem__(k, rez[k] + v) for z in bz.values() for k, v in z.items()]; o["total_ic95"] = boot(rez); o["zile"] = len(rez)
# completare la H18: aceleași decizii ale filtrului, la risc egal (R), față de 1.000 de selecții pe aceeași zi și sens
loc = json.load(open(os.path.join(A, "decizii_filtru_LOCAL.json"))); o["filtru_risc_egal"] = {}
for k, L in loc.items():
    G = defaultdict(list); [G[(q["t"] // 86400000, q["sens"])].append(q) for q in L]; ac_ = [q for q in L if q["ok"]]; sim = []
    for _ in range(1000): sim.append(sum(q["r"] for v in G.values() for q in rnd.sample(v, sum(z["ok"] for z in v))))
    sim.sort(); t = sum(q["r"] for q in ac_); o["filtru_risc_egal"][k] = {"n": len(ac_), "R_total": round(t, 2), "R_mediu_filtru": round(t / len(ac_), 4) if ac_ else None, "R_mediu_vechi": round(sum(q["r"] for q in L) / len(L), 4), "aleator_R": [round(sim[50], 2), round(S.mean(sim), 2), round(sim[950], 2)], "pct_aleatoare_sub_filtru": round(sum(x < t for x in sim) / 10, 1)}
P = [list(r) for r in c.execute("EXPLAIN QUERY PLAN SELECT desk, analyst_id FROM acad_prognoze WHERE ts = 1 GROUP BY analyst_id, desk")]; o["plan_ultima_bara"] = [str(r[-1]) for r in P]
o["plan_lista"] = [str(r[-1]) for r in c.execute("EXPLAIN QUERY PLAN SELECT * FROM acad_decizii WHERE ts >= 1 AND ts <= 2 ORDER BY ts DESC")]; o["timpi_ms"] = T
json.dump(o, open(os.path.join(A, "organigrama30.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
