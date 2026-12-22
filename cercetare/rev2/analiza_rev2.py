"""Mandat rev. 2 — programul 2 (unde se pierde) și 3 (selecția la risc egal), pe copia izolată (extrasele instantaneului din
21.12 19:25 UTC). Numai citire; rezultate agregate."""
import json, math, random, sqlite3, statistics, sys, collections
sys.path.insert(0, "/home/claude/tranzactionare-aicsm"); sys.path.insert(0, "/home/claude/tranzactionare-aicsm/cercetare/rev2")
import statistici as ST
from pariuai import selectie_m43_net as SN
ACUM = 1797881136359; ZI = 86_400_000
c = sqlite3.connect("/home/claude/r07net/copie.db")
eps = SN.colecteaza(c, ACUM); E = {e["id"]: e for e in eps}
out = {"sursa": "instantaneu 21.12.2026 19:25:36 UTC (sha256 4b2c475c…), copia izolată", "episoade_inchise": len(eps)}
# ---------------- 2) unde se pierde: descompunere pe aceleași episoade (complete, eligibile)
X = collections.defaultdict(list)
for tid, faza, sens, q, m, px, cost in c.execute("SELECT trade_id, faza, sens, cantitate, mijloc, pret_executie, cost_usd FROM executii WHERE mod='simulare' AND trade_id IS NOT NULL"):
    X[int(tid)].append((faza, sens, q, m, px, cost))
J = collections.defaultdict(lambda: collections.defaultdict(float))
for tid, tip, s, nota in c.execute("SELECT trade_id, tip, suma_usd, nota FROM jurnal_contabil WHERE mod='simulare' AND trade_id IS NOT NULL AND ts <= ?", (ACUM,)):
    k = tip + ("_reducere" if tip in ("pnl_realizat", "comision_iesire") and nota and "reducere" in nota else "")
    J[int(tid)][k] += s
elig = [e for e in eps if e["eligibil_lectie"]]
def descompune(sub):
    d = collections.defaultdict(float); n = 0; nepotriviri = 0
    for e in sub:
        xr = X.get(e["id"], []); j = J[e["id"]]
        if not xr: continue
        mid = math.fsum(-s * q * m for _, s, q, m, _, _ in xr); ex = -math.fsum(cst or 0 for *_, cst in xr)
        brut = j["pnl_realizat"] + j["pnl_realizat_reducere"]
        if abs(mid + ex - brut) > 1e-6 * max(1, abs(brut)) + 1e-6: nepotriviri += 1
        d["miscare_la_mijloc"] += mid; d["executie_fata_de_mijloc"] += ex
        d["comisioane"] += j["comision_intrare"] + j["comision_iesire"] + j["comision_iesire_reducere"]; d["finantare"] += j["finantare"]
        d["din_reduceri_brut"] += j["pnl_realizat_reducere"]; d["net"] += e["net"]; n += 1
    return {"episoade": n, **{k: round(v, 2) for k, v in d.items()}, "identitate_brut_nepotriviri": nepotriviri}
out["unde_se_pierde"] = {"toate_eligibile": descompune(elig), "pe_clase": {k: descompune([e for e in elig if e["clasa"] == k]) for k in sorted({e["clasa"] for e in elig})}}
# acoperirea BTC și comparația cohortă închisă / fluxuri / capital marcat pe același interval
t0 = min(e["t_intrare"] for e in eps)
fl = dict(c.execute("SELECT tip, SUM(suma_usd) FROM jurnal_contabil WHERE mod='simulare' AND ts > ? AND ts <= ? GROUP BY tip", (t0, ACUM)).fetchall())
eq0 = c.execute("SELECT equity FROM equity WHERE mode='simulare' AND ts <= ? ORDER BY ts DESC LIMIT 1", (t0 // 1000,)).fetchone()
eq1 = c.execute("SELECT equity FROM equity WHERE mode='simulare' AND ts <= ? ORDER BY ts DESC LIMIT 1", (ACUM // 1000,)).fetchone()
out["cohorta_fluxuri_capital"] = {"interval_utc_ms": [t0, ACUM], "net_cohorta_inchisa_usd": round(math.fsum(e["net"] for e in eps if e["net"] is not None), 2),
    "fluxuri_pe_tip_usd": {k: round(v, 2) for k, v in fl.items()}, "fluxuri_fara_capital_initial_si_resetare_usd": round(math.fsum(v for k, v in fl.items() if k not in ("capital_initial", "resetare")), 2),
    "acoperire_BTC_usd": round(math.fsum(v for k, v in fl.items() if k.startswith("acoperire_")), 2),
    "capital_marcat_inceput": eq0[0] if eq0 else None, "capital_marcat_sfarsit": eq1[0] if eq1 else None,
    "variatie_capital_marcat": round(eq1[0] - eq0[0], 2) if eq0 and eq1 else None,
    "nota": "cohorta = episoadele închise (indiferent când au curs fluxurile); fluxurile = jurnalul în interval (inclusiv pozițiile încă deschise și acoperirea); capitalul marcat include nerealizatul și eventualele resetări"}
# ---------------- 3) selecția B la risc egal: unități R = net / riscul inițial (din intenție), numai eligibile cu risc documentat
R = [e for e in elig if e["R_C"] is not None]
spread = {}
for tid, sp in c.execute("SELECT trade_id, spread FROM executii WHERE mod='simulare' AND faza='intrare'"): spread[int(tid)] = sp
terc = sorted(spread.get(e["id"]) or 0 for e in R); q1, q2 = terc[len(terc) // 3], terc[2 * len(terc) // 3]
def strat(e):
    sp = spread.get(e["id"]) or 0
    return (e["t_intrare"] // ZI, e["sens"], 0 if sp <= q1 else 1 if sp <= q2 else 2)
def accept_B(e): return e["est_vechi"] is None or e["est_vechi"] >= -15.0
def fereastra(sub, nume):
    if not sub: return {"episoade": 0}
    kb = [e for e in sub if accept_B(e)]; nb = [e for e in sub if not accept_B(e)]
    sA = math.fsum(e["R_C"] for e in sub); sB = math.fsum(e["R_C"] for e in kb)
    prop = sA * len(kb) / len(sub)
    # 200 de selecții aleatoare potrivite: același număr de episoade ca B în fiecare strat (zi × sens × terțila spreadului la intrare)
    grup = collections.defaultdict(list)
    for e in sub: grup[strat(e)].append(e)
    nb_strat = collections.Counter(strat(e) for e in kb)
    sims = []
    for seed in range(200):
        rnd = random.Random(20261222 + seed); s = 0.0
        for k, n in nb_strat.items(): s += math.fsum(e["R_C"] for e in rnd.sample(grup[k], n))
        sims.append(s)
    sims.sort(); pct = ST.percentila_rang(sims, sB, len(kb))
    # dezechilibre rămase: media riscului inițial, a distanței stopului relative și ponderea LONG
    def prof(v): return {"n": len(v), "long_pct": round(100 * sum(e["sens"] > 0 for e in v) / len(v), 1) if v else None,
                          "risc_mediu_usd": round(statistics.mean(e["risc_C"] for e in v), 3) if v else None,
                          "noțional_mediu": round(statistics.mean(e["notional_C"] for e in v), 1) if v else None}
    return {"episoade": len(sub), "B_pastrate": len(kb), "B_refuzate": len(nb), "A_R": round(sA, 3), "B_R": round(sB, 3), "numerar_R": 0.0,
            "politica_redusa_proportional_R": round(prop, 3), "B_minus_proportional_R": round(sB - prop, 3),
            "aleator_potrivit_200": {"mediana_R": round(statistics.median(sims), 3), "p2_5": round(sims[4], 3), "p97_5": round(sims[194], 3), "B_percentila": None if pct is None else round(pct, 1), "neevaluabil": ST.motiv_neevaluabil(sims, len(kb))},
            "pierderi_evitate_R": round(-math.fsum(e["R_C"] for e in nb if e["R_C"] < 0), 3), "castiguri_ratate_R": round(math.fsum(e["R_C"] for e in nb if e["R_C"] > 0), 3),
            "in_USD_la_100_pe_intrare": {"A": round(100 * sA, 2), "B": round(100 * sB, 2), "proportional": round(100 * prop, 2)},
            "profil": {"A": prof(sub), "B": prof(kb), "refuzate": prof(nb)}}
out["selectie_B_risc_egal"] = {"unitate": "R = netul contabil / riscul inițial din intenție; regula B = estimarea M43 v1 (dinaintea plafonului dacă e verificabilă, altfel textul) ≥ −15 pb; nicio informație de la ieșire",
    "ultimele_24h": fereastra([e for e in R if e["t_intrare"] >= ACUM - ZI], "24h"),
    "48h_anterioare": fereastra([e for e in R if ACUM - 3 * ZI <= e["t_intrare"] < ACUM - ZI], "48h"),
    "restul": fereastra([e for e in R if e["t_intrare"] < ACUM - 3 * ZI], "rest"),
    "toate": fereastra(R, "toate")}
json.dump(out, open("/home/claude/rev2/analiza_rev2_rezultat.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(out["unde_se_pierde"]["toate_eligibile"], ensure_ascii=False)); print(json.dumps(out["cohorta_fluxuri_capital"], ensure_ascii=False)[:900])
for k in ("ultimele_24h", "48h_anterioare", "restul", "toate"):
    f = out["selectie_B_risc_egal"][k]; print(k, {x: f.get(x) for x in ("episoade", "B_pastrate", "A_R", "B_R", "politica_redusa_proportional_R", "B_minus_proportional_R", "aleator_potrivit_200", "pierderi_evitate_R", "castiguri_ratate_R")})
