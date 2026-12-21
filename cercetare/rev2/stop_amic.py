"""Programul 7 (istoric, copia izolată): pe aceleași intrări, A (stopul și mărimea originale), A_mic (stopul original, mărimea
exactă a copiei), B (stop 1,25× cu risc inițial egal). Traseu pe 1 minut (altfel 1 h, marcat), orizont 6 h, noționalul INIȚIAL
(M43-net C). Amprente distincte; cache-ul S2 (selectie_m43.db) neatins."""
import gzip, csv, json, math, sqlite3, sys, collections, hashlib, statistics
sys.path.insert(0, "/home/claude/tranzactionare-aicsm")
from pariuai import selectie_m43 as S, selectie_m43_net as SN
ACUM = 1797881136359; M, H, ZI = 60000, 3600000, 86400000
c = sqlite3.connect("/home/claude/r07net/copie.db")
eps = [e for e in SN.colecteaza(c, ACUM) if e["eligibil_lectie"] and e["notional_C"]]
tr = {r[0]: r[1:] for r in c.execute("SELECT id, entry, stop FROM trades")}
sp = {int(r[0]): r[1] for r in c.execute("SELECT trade_id, spread FROM executii WHERE mod='simulare' AND faza='intrare'")}
px0 = {int(r[0]): r[1] for r in c.execute("SELECT trade_id, pret_executie FROM executii WHERE mod='simulare' AND faza='intrare'")}
D = "/mnt/user-data/uploads/d/AITrading_lucru/modele/tipare/"
m1 = collections.defaultdict(list)
with gzip.open(D + "s2_candles_1m.csv.gz", "rt") as f:
    for r in csv.DictReader(f): m1[r["symbol"]].append((int(r["ts"]), float(r["h"]), float(r["l"]), float(r["c"])))
h1 = collections.defaultdict(list)
with gzip.open(D + "s2_candles_1h.csv.gz", "rt") as f:
    for r in csv.DictReader(f): h1[r["symbol"]].append((int(r["ts"]), float(r["h"]), float(r["l"]), float(r["c"])))
import bisect
def drum(sym, t0, t1):
    for src, pas, rez in ((m1, M, "1 min"), (h1, H, "1 h")):
        v = src.get(sym, []); ks = [x[0] for x in v]
        i = bisect.bisect_left(ks, (t0 // pas + 1) * pas); j = bisect.bisect_left(ks, t1)
        rr = v[i:j]
        if rr and rr[-1][0] >= t1 - 2 * pas: return rr, rez
    return None, None
rez = []; motive = collections.Counter()
for e in eps:
    entry, stop = tr[e["id"]][0], tr[e["id"]][1]
    pin = px0.get(e["id"]) or entry
    if not stop or not pin: motive["fără stop"] += 1; continue
    d, r = drum(e["simbol"], e["t_intrare"], e["t_intrare"] + 6 * H)
    if not d: motive["fără traseu complet"] += 1; continue
    t = {"id": e["id"], "simbol": e["simbol"], "sens": e["sens"], "notional": e["notional_C"], "intrare": pin, "stop": stop, "spread": sp.get(e["id"])}
    a = S.simuleaza(t, d, 1.0); b = S.simuleaza(t, d, S.FACTOR_STOP)
    if not a or not b: motive["simulare imposibilă"] += 1; continue
    am = S.simuleaza(dict(t, notional=b["notional"]), d, 1.0)
    assert abs(a["risc_initial"] - b["risc_initial"]) < 1e-6
    rez.append({"id": e["id"], "zi": e["t_intrare"] // ZI, "A": a["pnl"], "A_mic": am["pnl"], "B": b["pnl"], "factor": b["notional"] / a["notional"], "real": e["net"],
                "rez": r, "stop_A": a["motiv"] == "stop", "stop_B": b["motiv"] == "stop", "risc": a["risc_initial"]})
def suma(k, v): return round(math.fsum(x[k] for x in v), 2)
def bloc(v):
    if not v: return {"n": 0}
    zile = collections.defaultdict(lambda: [0.0, 0.0])
    for x in v: zile[x["zi"]][0] += x["A_mic"] - x["A"]; zile[x["zi"]][1] += x["B"] - x["A_mic"]
    zm = [a for a, _ in zile.values()]; zs = [b for _, b in zile.values()]
    t = lambda z: round(statistics.mean(z) / (statistics.stdev(z) / math.sqrt(len(z))), 2) if len(z) > 2 and statistics.stdev(z) > 0 else None
    return {"n": len(v), "A_usd": suma("A", v), "A_mic_usd": suma("A_mic", v), "B_usd": suma("B", v), "marime_usd": round(suma("A_mic", v) - suma("A", v), 2),
            "mutarea_stopului_usd": round(suma("B", v) - suma("A_mic", v), 2), "factor_marime": {"min": round(min(x["factor"] for x in v), 4), "mediana": round(statistics.median(x["factor"] for x in v), 4), "max": round(max(x["factor"] for x in v), 4)},
            "zile": len(zile), "t_zile_marime": t(zm), "t_zile_stop": t(zs), "zile_stop_pozitiv": sum(b > 0 for b in zs),
            "opriri_A": sum(x["stop_A"] for x in v), "opriri_B": sum(x["stop_B"] for x in v), "aproximare_1h": sum(x["rez"] == "1 h" for x in v),
            "real_net_usd": suma("real", v), "corelatie_A_real": round(statistics.correlation([x["A"] for x in v], [x["real"] for x in v]), 3) if len(v) > 2 else None}
out = {"amprenta_intrari": hashlib.sha256(json.dumps(sorted(x["id"] for x in rez)).encode()).hexdigest()[:16], "excluse": dict(motive),
       "toate": bloc(rez), "ultimele_24h": bloc([x for x in rez if x["zi"] * ZI >= ACUM - ZI]), "48h_anterioare": bloc([x for x in rez if ACUM - 3 * ZI <= x["zi"] * ZI < ACUM - ZI])}
json.dump(out, open("/home/claude/rev2/stop_amic_rezultat.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=0)[:2500])
