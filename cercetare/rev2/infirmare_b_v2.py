"""Programul 9, v2 (TAI-10H H09): infirmarea regulii B față de AMBII martori, simultan, pe aceleași zile și la aceleași costuri:
  * relativ: Σ R(B) − politica redusă proporțional în aceeași zi (ca v1);
  * absolut: Σ R(B) − numerar (0 R) în aceeași zi.
Scenarii: bază, +5 pb, execuție ×1,5, fără cele mai bune 3 zile (relativ), fără cele 3 zile cu cel mai mare net al lui B (H10),
fără cea mai bună piață. IC 95% pe blocuri de 3 zile.
Verdict: toate limitele inferioare > 0 față de ambii martori → „merită confirmare prospectivă”; numai relativ → „avantaj absolut
nedovedit”; altfel „insuficient”. Pe zile noi, cu regula înghețată, aceeași cerință; sub MIN_ZILE zile sau fără intrări mature →
„insuficient”. v1 (infirmare_b.py) rămâne martor."""
import collections, json, math, random, statistics, sys

ZI = 86_400_000
MIN_ZILE = 10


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


def pe_zile(eps, accept, R):
    """{zi: (B − proporțional, B − numerar)} în R, pe aceleași episoade și costuri."""
    z = collections.defaultdict(list)
    for e in eps: z[e["t_intrare"] // ZI].append(e)
    out = {}
    for d, g in z.items():
        kb = [e for e in g if accept(e)]
        sA = math.fsum(R(e) for e in g); sB = math.fsum(R(e) for e in kb)
        out[d] = (sB - sA * len(kb) / len(g), sB)
    return out


def rez(z):
    if not z: return {"zile": 0}
    ks = sorted(z); rel = [z[k][0] for k in ks]; ab = [z[k][1] for k in ks]
    return {"zile": len(ks), "fata_de_proportional": {"total_R": round(sum(rel), 3), "zile_pozitive": sum(x > 0 for x in rel), "ic95": ic(rel)},
            "fata_de_numerar": {"total_R": round(sum(ab), 3), "zile_pozitive": sum(x > 0 for x in ab), "ic95": ic(ab)}}


def verdict(scenarii: dict, min_zile=MIN_ZILE) -> dict:
    lim = {k: {"proportional": bool(v.get("fata_de_proportional", {}).get("ic95") and v["fata_de_proportional"]["ic95"][0] > 0),
               "numerar": bool(v.get("fata_de_numerar", {}).get("ic95") and v["fata_de_numerar"]["ic95"][0] > 0)} for k, v in scenarii.items()}
    zile = (scenarii.get("baza") or {}).get("zile", 0)                     # zilele cu intrări mature ale scenariului de bază
    if zile < min_zile: txt = "insuficient (zile prea puține sau fără intrări mature)"
    elif all(x["proportional"] and x["numerar"] for x in lim.values()): txt = "merită confirmare prospectivă"
    elif all(x["proportional"] for x in lim.values()): txt = "avantaj absolut nedovedit (bate proporționalul, nu și numerarul)"
    else: txt = "insuficient (cel puțin o limită inferioară ≤ 0)"
    return {"limite_inferioare_pozitive": lim, "verdict": txt}


def analiza(eps, accept, cost_executie):
    def Rf(stres_pb=0.0, exec_mult=1.0):
        return lambda e: (e["net"] - stres_pb * 1e-4 * e["notional_C"] - (exec_mult - 1.0) * cost_executie(e)) / e["risc_C"]
    baza = pe_zile(eps, accept, Rf())
    sc = {"baza": rez(baza), "stres_plus_5pb": rez(pe_zile(eps, accept, Rf(stres_pb=5.0))), "executie_x1_5": rez(pe_zile(eps, accept, Rf(exec_mult=1.5)))}
    best3 = sorted(baza, key=lambda d: -baza[d][0])[:3]
    sc["fara_cele_mai_bune_3_zile"] = rez({d: x for d, x in baza.items() if d not in best3})
    # TAI-10H H10: și fără cele trei zile cu cel mai mare NET al lui B (aceleași zile rămase pentru ambii martori) — altfel
    # eliminarea după avantajul relativ poate scoate zile pierzătoare și lăsa în probă tocmai zilele norocoase
    best3_abs = sorted(baza, key=lambda d: -baza[d][1])[:3]
    sc["fara_cele_3_zile_cu_cel_mai_mare_net_B"] = rez({d: x for d, x in baza.items() if d not in best3_abs})
    contrib = collections.defaultdict(float)
    for e in eps: contrib[e["simbol"]] += Rf()(e) * (1 if accept(e) else 0)
    if contrib:
        best_m = max(contrib, key=lambda s: contrib[s])
        sc["fara_cea_mai_buna_piata"] = rez(pe_zile([e for e in eps if e["simbol"] != best_m], accept, Rf()))
    return {"scenarii": sc, **verdict(sc)}


if __name__ == "__main__":
    import sqlite3
    sys.path.insert(0, "/home/claude/tranzactionare-aicsm")
    from pariuai import selectie_m43_net as SN
    ACUM = 1797881136359
    c = sqlite3.connect("/home/claude/r07net/copie.db")
    ex = collections.defaultdict(float)
    for tid, cst in c.execute("SELECT trade_id, cost_usd FROM executii WHERE mod='simulare' AND trade_id IS NOT NULL"): ex[int(tid)] += cst or 0.0
    eps = [e for e in SN.colecteaza(c, ACUM) if e["eligibil_lectie"] and e["R_C"] is not None]
    out = {"regula": "B: estimarea M43 v1 ≥ −15 pb; aceeași zi, aceleași costuri; martori: proporțional și numerar",
           **analiza(eps, lambda e: e["est_vechi"] is None or e["est_vechi"] >= -15.0, lambda e: ex[e["id"]])}
    json.dump(out, open(sys.argv[1] if len(sys.argv) > 1 else "/home/claude/rev2/infirmare_b_v2_rezultat.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "scenarii"}, ensure_ascii=False))
