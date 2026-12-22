"""v2 (TAI-10H H05): aceeași validare a celor 21 de volume ca laboratorul (LV.volum_relativ): volumul lipsă rămâne lipsă, nu 0;
orice NULL → „date insuficiente” (în afara grupelor de volum); zero observat valid. Raportează câte semnale își schimbă clasificarea
față de v1 (NULL → 0). v1 rămâne martor (ipoteza_v1.py, ipoteza_v1_rezultat.json).
H-V1 (pre-înregistrată în cercetare/rev2/ipoteze.json): volumul relativ la străpungerea R07 vs expunerea BTC, NUMAI pe dezvoltare
(06.06–01.10.2026). Instantaneu, numai citire. Toate semnalele se raportează; pragul VR ≥ 1,5 e fixat înainte."""
import calendar, json, math, os, sqlite3, statistics, sys
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(AICI, "cod"))
from pariuai_r07net import scalp_reguli as R, laborator_virtual as LV
def utc(a, l, z): return calendar.timegm((a, l, z, 0, 0, 0))
DE, SF, COST = utc(2026, 6, 6), utc(2026, 10, 1), 21.0
c = sqlite3.connect("file:" + os.path.join(AICI, "instantaneu.db").replace("\\", "/") + "?mode=ro&immutable=1", uri=True)
def bare(sym):
    rr = c.execute("SELECT ts, o, h, l, c, v FROM candles WHERE symbol = ? AND ts >= ? AND ts < ? ORDER BY ts", (sym, DE * 1000, SF * 1000 + 40 * 3600000)).fetchall()
    rr = [r for r in rr if r[1] and r[2] and r[3] and r[4] and r[4] > 0 and r[2] >= r[3]]
    return R.Bare([r[0] // 1000 for r in rr], [r[1] for r in rr], [r[2] for r in rr], [r[3] for r in rr], [r[4] for r in rr], [float(r[5]) if r[5] is not None else math.nan for r in rr], 3600)
btc = bare("BTC/USD:USD"); bpos = {t: i for i, t in enumerate(btc.ts)}
sem = []
for sym in LV.ORIGINAL:
    b = bare(sym)
    if b.n < 400: continue
    I = R.Ind(b)
    for i, d, s in R.semnale(b, I, "R07"):
        if b.ts[i] >= SF - (R.MAX_BARE + 2) * 3600 or i + 2 >= b.n: continue        # ca studiul: departe de capătul perioadei
        p = b.o[i + 1]
        if p <= 0: continue
        brut, motiv, nb = R.iesire(b, i + 1, p, d, s, 1.0)
        vr, motiv_vr = LV.volum_relativ(b.v, i)
        v0 = [0.0 if not math.isfinite(x) else x for x in b.v]                    # v1 (martor): NULL → 0
        vm0 = statistics.mean(v0[i - 20:i]) if i >= 20 else 0
        vr_v1 = v0[i] / vm0 if vm0 > 0 else None
        t_in, t_out = b.ts[i + 1], b.ts[min(b.n - 1, i + nb)]
        bi, bo = bpos.get(t_in), bpos.get(t_out)
        bc = d * (btc.c[bo] - btc.o[bi]) / btc.o[bi] * 1e4 if bi is not None and bo is not None and btc.o[bi] > 0 else None
        sem.append({"sym": sym, "ts": b.ts[i], "d": d, "net": brut - COST, "vr": vr, "vr_v1": vr_v1, "motiv_vr": motiv_vr, "btc": bc, "zi": b.ts[i] // 86400})
v = [x for x in sem if x["vr"] is not None and x["btc"] is not None]
xs = [x["btc"] for x in v]; ys = [x["net"] for x in v]
mx, my = statistics.mean(xs), statistics.mean(ys)
beta = sum((a - mx) * (b_ - my) for a, b_ in zip(xs, ys)) / sum((a - mx) ** 2 for a in xs) if len(v) > 2 else 0.0
for x in v: x["rez"] = x["net"] - beta * x["btc"]
def grp(g):
    if not g: return {"n": 0}
    zile = {}
    for x in g: zile.setdefault(x["zi"], []).append(x["net"])
    return {"n": len(g), "net_mediu_pb": round(statistics.mean(x["net"] for x in g), 2), "rezidual_mediu_pb": round(statistics.mean(x["rez"] for x in g), 2),
            "btc_mediu_pb": round(statistics.mean(x["btc"] for x in g), 2), "pe_plus_pct": round(100 * sum(x["net"] > 0 for x in g) / len(g), 1), "zile": len(zile),
            "sd_net": round(statistics.stdev([x["net"] for x in g]), 1) if len(g) > 1 else None}
cu = [x for x in v if x["vr"] >= 1.5]; fara = [x for x in v if x["vr"] < 1.5]
def dif(a, b, k):
    if len(a) < 2 or len(b) < 2: return None
    d = statistics.mean(x[k] for x in a) - statistics.mean(x[k] for x in b)
    se = math.sqrt(statistics.variance([x[k] for x in a]) / len(a) + statistics.variance([x[k] for x in b]) / len(b))
    return {"diferenta_pb": round(d, 2), "se": round(se, 2), "t": round(d / se, 2) if se > 0 else None}
out = {"ipoteza": "H-V1", "perioada": "dezvoltare 06.06–01.10.2026", "semnale_total": len(sem), "cu_date_complete": len(v), "beta_btc": round(beta, 4),
       "cu_volum_VR_ge_1_5": grp(cu), "fara_volum": grp(fara), "toate": grp(v),
       "diferenta_net": dif(cu, fara, "net"), "diferenta_reziduala": dif(cu, fara, "rez"),
       "verdict_regula": None}
dn, dr = out["diferenta_net"], out["diferenta_reziduala"]
cls = lambda x, k: "date insuficiente" if x[k] is None else ("VR≥1,5" if x[k] >= 1.5 else "VR<1,5")
sch = {}
for x in sem:
    a, b_ = cls(x, "vr_v1"), cls(x, "vr")
    if a != b_: sch[f"{a} → {b_}"] = sch.get(f"{a} → {b_}", 0) + 1
out["validare_H05"] = {"semnale": len(sem), "schimbari_clasificare": sum(sch.values()), "pe_tip": sch,
                       "date_insuficiente_v2": sum(1 for x in sem if x["vr"] is None), "motive": {m: sum(1 for x in sem if x["motiv_vr"] == m) for m in {x["motiv_vr"] for x in sem if x["motiv_vr"]}},
                       "nota": "v1 = volumul lipsă tratat ca 0 (martor); v2 = cele 21 de volume trebuie observate"}
out["verdict_regula"] = "respinsă" if (dn is None or dr is None or dn["diferenta_pb"] <= 0 or dr["diferenta_pb"] <= 0) else ("merită confirmare prospectivă" if (dr["t"] or 0) >= 2 else "insuficient (diferență pozitivă dar t < 2)")
c.close()
json.dump(out, open(os.path.join(AICI, "ipoteza_v1_v2_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
