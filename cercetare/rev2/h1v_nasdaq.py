"""Tipare §5 / rev. 2: H1V pe expunerea Nasdaq din FLUXUL EXISTENT (Kraken, înregistrat de aplicație cu ora barei): QQQX și US100,
1 oră; sesiuni = barele cu volum > 0 (varianta principală, declarată înainte) și toate barele (sensibilitate). NQ=F de la Yahoo nu
are ora publicării / contractul confirmate → „date exacte NQ indisponibile”; nu se descarcă nimic. Martori: H1, SHORT aleator în
aceeași zi de sesiune (200 de semințe), numerar; orizonturile 2 și 5 bare; R04 SHORT orizont 2 (secundar); H1V pe cripto (martor
negativ). Perioade fixate înainte: 60% dezvoltare / 25% evaluare / 15% final, după timp. Cost: 5 pb comision pe latură + spreadul median."""
import json, os, random, sqlite3, statistics, sys
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(AICI, "cod"))
from pariuai_r07net import scalp_reguli as R, reguli_flux as RF, laborator_virtual as LV
c = sqlite3.connect("file:" + os.path.join(AICI, "instantaneu.db").replace("\\", "/") + "?mode=ro&immutable=1", uri=True)
def bare(sym, numai_volum):
    rr = c.execute("SELECT ts, o, h, l, c, v FROM candles WHERE symbol = ? ORDER BY ts", (sym,)).fetchall()
    rr = [r for r in rr if r[1] and r[2] and r[3] and r[4] and r[4] > 0 and r[2] >= r[3] and (not numai_volum or (r[5] or 0) > 0)]
    return R.Bare([r[0] // 1000 for r in rr], [r[1] for r in rr], [r[2] for r in rr], [r[3] for r in rr], [r[4] for r in rr], [float(r[5] or 0) for r in rr], 3600)
def spread_pb(sym):
    v = [r[0] for r in c.execute("SELECT spread FROM spread_istoric WHERE symbol = ? AND spread > 0 AND spread < 0.05", (sym,))]
    return statistics.median(v) * 1e4 if v else None
def masoara(b, regula, sens_filtru=None):
    I = R.Ind(b); out = []
    for i, d, s in R.semnale(b, I, regula):
        if sens_filtru and d != sens_filtru: continue
        if i + 6 >= b.n: continue
        p = b.o[i + 1]
        out.append({"ts": b.ts[i], "zi": b.ts[i] // 86400, "d": d, "o2": d * (b.c[i + 2] - p) / p * 1e4, "o5": d * (b.c[i + 5] - p) / p * 1e4, "i": i})
    return out
def aleator_short(b, sem, k, seeds=200):
    """SHORT aleator în aceeași zi de sesiune ca fiecare semnal: media peste semințe a mișcării pe k bare."""
    pe_zi = {}
    for i in range(102, b.n - 6): pe_zi.setdefault(b.ts[i] // 86400, []).append(i)
    rez = []
    for sd in range(seeds):
        rnd = random.Random(20261222 + sd); v = []
        for x in sem:
            cand = pe_zi.get(x["zi"])
            if not cand: continue
            i = rnd.choice(cand); p = b.o[i + 1]; v.append(-(b.c[i + k] - p) / p * 1e4)
        if v: rez.append(statistics.mean(v))
    rez.sort()
    return {"mediana_pb": round(statistics.median(rez), 2), "p2_5": round(rez[4], 2), "p97_5": round(rez[194], 2)} if len(rez) >= 200 else None
def perioade(b):
    t0, t1 = b.ts[0], b.ts[-1]; a = t0 + 0.60 * (t1 - t0); z = t0 + 0.85 * (t1 - t0)
    return [("dezvoltare", t0, a), ("evaluare", a, z), ("final", z, t1 + 1)]
def rez(sem, cost, k):
    if not sem: return {"n": 0}
    v = [x[f"o{k}"] for x in sem]; zile = {}
    for x in sem: zile.setdefault(x["zi"], []).append(x[f"o{k}"] - cost)
    zm = [statistics.mean(z) for z in zile.values()]
    t = round(statistics.mean(zm) / (statistics.stdev(zm) / len(zm) ** 0.5), 2) if len(zm) > 2 and statistics.stdev(zm) > 0 else None
    return {"n": len(v), "brut_pb": round(statistics.mean(v), 2), "net_pb": round(statistics.mean(v) - cost, 2), "zile": len(zm), "t_zile": t}
out = {"sursa": "fluxul Kraken înregistrat (candles, 1 oră); NQ=F Yahoo: date exacte indisponibile (fără ora publicării și contractul confirmate)", "piete": {}}
for sym in ("QQQX/USD:USD", "US100/USD:USD"):
    sp = spread_pb(sym); cost = 2 * 5.0 + (sp or 0.0)
    for nv, numai in (("sesiuni_volum_gt_0", True), ("toate_barele", False)):
        b = bare(sym, numai)
        if b.n < 400: out["piete"][f"{sym}|{nv}"] = {"stare": f"istoric insuficient ({b.n} bare)"}; continue
        P = perioade(b); r = {"bare": b.n, "cost_rt_pb": round(cost, 2), "spread_median_pb": None if sp is None else round(sp, 2)}
        for regula, sf, ks in (("H1V", -1, (2, 5)), ("H1V", 1, (2, 5)), ("H1", -1, (2, 5)), ("H1", 1, (2, 5)), ("R04", -1, (2,))):
            sem = masoara(b, regula, sf); eticheta = f"{regula}_{'SHORT' if sf < 0 else 'LONG'}"
            for k in ks:
                r[f"{eticheta}_o{k}"] = {nume: rez([x for x in sem if a <= x["ts"] < z], cost, k) for nume, a, z in P}
                if regula == "H1V" and sf < 0: r[f"aleator_SHORT_aceeasi_zi_o{k}"] = {nume: aleator_short(b, [x for x in sem if a <= x["ts"] < z], k) for nume, a, z in P}
        # paritatea flux ↔ lot pe datele reale (H1V)
        lot = [(i, d) for i, d, _ in R.semnale(b, R.Ind(b), "H1V")]
        fl = [(i, d) for i, d, _ in RF.semnale_flux("H1V", R.Bare(b.ts[-700:], b.o[-700:], b.h[-700:], b.l[-700:], b.c[-700:], b.v[-700:], 3600))]
        off = b.n - 700
        lot_w = [(i - off, d) for i, d in lot if i - off >= 102 and i < b.n - 2]
        r["paritate_H1V_ultimele_700"] = {"lot": len(lot_w), "flux": len([x for x in fl if x[0] < 698]), "identice": lot_w == [x for x in fl if x[0] < 698]}
        out["piete"][f"{sym}|{nv}"] = r
# martor negativ: H1V pe cripto 1 h (universul original), aceleași orizonturi, cost 21 pb (studiul)
neg = {"o2": [], "o5": []}
for sym in LV.ORIGINAL:
    b = bare(sym, False)
    if b.n < 400: continue
    for x in masoara(b, "H1V", -1): neg["o2"].append(x["o2"]); neg["o5"].append(x["o5"])
out["martor_negativ_cripto_H1V_SHORT"] = {k: {"n": len(v), "brut_pb": round(statistics.mean(v), 2) if v else None, "net_pb_21": round(statistics.mean(v) - 21, 2) if v else None} for k, v in neg.items()}
c.close()
json.dump(out, open(os.path.join(AICI, "h1v_nasdaq_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
