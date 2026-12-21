"""Programul 9 — încercarea de infirmare pentru regula B (istoric, copia izolată, unități R la risc egal). Diferența zilnică
B − politica redusă proporțional ÎN ACEEAȘI ZI; blocuri de zile (IC 95%), stres +5 pb și execuție ×1,5, fără cele mai bune 3 zile
și fără cea mai bună piață, ferestre cronologice. Perioada a fost deja inspectată → rezultat exploratoriu."""
import json, math, random, sqlite3, statistics, sys, collections
sys.path.insert(0, "/home/claude/tranzactionare-aicsm")
from pariuai import selectie_m43_net as SN
ACUM = 1797881136359; ZI = 86_400_000
c = sqlite3.connect("/home/claude/r07net/copie.db")
ex = collections.defaultdict(float)
for tid, cst in c.execute("SELECT trade_id, cost_usd FROM executii WHERE mod='simulare' AND trade_id IS NOT NULL"): ex[int(tid)] += cst or 0.0
eps = [e for e in SN.colecteaza(c, ACUM) if e["eligibil_lectie"] and e["R_C"] is not None]
accept = lambda e: e["est_vechi"] is None or e["est_vechi"] >= -15.0
def R(e, stres_pb=0.0, exec_mult=1.0):
    return (e["net"] - stres_pb * 1e-4 * e["notional_C"] - (exec_mult - 1.0) * ex[e["id"]]) / e["risc_C"]
def zilnic(v, **kw):
    z = collections.defaultdict(list)
    for e in v: z[e["t_intrare"] // ZI].append(e)
    out = {}
    for d, g in z.items():
        kb = [e for e in g if accept(e)]
        sA = math.fsum(R(e, **kw) for e in g); sB = math.fsum(R(e, **kw) for e in kb)
        out[d] = sB - sA * len(kb) / len(g)
    return out
def ic(vals, rep=2000, bloc=3, seed=7):
    v = list(vals); n = len(v)
    if n < 4: return None
    rnd = random.Random(seed); m = []
    for _ in range(rep):
        s = []
        while len(s) < n:
            a = rnd.randrange(n); s.extend(v[(a + j) % n] for j in range(bloc))
        m.append(statistics.mean(s[:n]))
    m.sort(); return [round(m[int(0.025 * rep)], 4), round(m[int(0.975 * rep)], 4)]
def rez(z):
    v = [z[k] for k in sorted(z)]
    return {"zile": len(v), "medie_R_pe_zi": round(statistics.mean(v), 4), "total_R": round(sum(v), 3), "zile_pozitive": sum(x > 0 for x in v), "ic95_blocuri_3_zile": ic(v)}
baza = zilnic(eps)
out = {"regula": "B: estimarea M43 v1 ≥ −15 pb; diferența = Σ R(B) − proporțional în aceeași zi", "baza": rez(baza),
       "stres_plus_5pb": rez(zilnic(eps, stres_pb=5.0)), "executie_x1_5": rez(zilnic(eps, exec_mult=1.5))}
best3 = sorted(baza, key=lambda d: -baza[d])[:3]
out["fara_cele_mai_bune_3_zile"] = rez({d: x for d, x in baza.items() if d not in best3})
contrib = collections.defaultdict(float)
for e in eps: contrib[e["simbol"]] += R(e) * (1 if accept(e) else 0)
best_m = max(contrib, key=lambda s: contrib[s]); out["cea_mai_buna_piata_scoasa"] = "(identificată, nepublicată ca recomandare)"
out["fara_cea_mai_buna_piata"] = rez(zilnic([e for e in eps if e["simbol"] != best_m]))
zile = sorted(baza); k = len(zile) // 3
for i, nume in enumerate(("treimea_1", "treimea_2", "treimea_3")):
    sel = set(zile[i * k:(i + 1) * k] if i < 2 else zile[2 * k:])
    out[nume] = rez({d: x for d, x in baza.items() if d in sel})
# Holm pe cele patru probe de stres (p unilateral aproximat din IC: dacă limita inferioară > 0 → trece la 2,5%)
probe = {k: out[k]["ic95_blocuri_3_zile"] for k in ("baza", "stres_plus_5pb", "executie_x1_5", "fara_cele_mai_bune_3_zile", "fara_cea_mai_buna_piata")}
out["limite_inferioare_pozitive"] = {k: (v is not None and v[0] > 0) for k, v in probe.items()}
out["verdict"] = "merită confirmare prospectivă" if all(out["limite_inferioare_pozitive"].values()) else "insuficient (cel puțin o limită inferioară ≤ 0)"
json.dump(out, open("/home/claude/rev2/infirmare_b_rezultat.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=0))
