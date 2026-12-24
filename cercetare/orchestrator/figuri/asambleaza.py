"""Verdict după protocol.json, din ../lucru/rez_*.json -> rezultat.json, procente.json"""
import json, hashlib
P = json.load(open("protocol.json")); Z, O = (json.load(open(f"../lucru/rez_{n}.json")) for n in ("zilnic", "orar"))
V = {**Z["variante"], **O["variante"]}; assert len(V) == P["variante"]["total"]
mx = 0
for k, (n, v) in enumerate(sorted(V.items(), key=lambda q: q[1]["p_t"])):
    mx = max(mx, min(1, v["p_t"] * (len(V) - k))); v["p_holm"] = mx
for n, v in V.items():
    per = v["perioade"]; poz = [q["net_pct"] > 0 for q in per.values()]
    c = v["conditii"] = dict(net_pozitiv=v["net_pct"] > 0, t_sau_holm=v["t"] >= 3 or v["p_holm"] < .05, bate_95_martori=v["p_martor"] <= .05,
        perioade=sum(poz) >= 2 and per.get("din 2024", {}).get("net_pct", -1) > 0)
    v["verdict"] = "TRECE" if all(c.values()) else "NU TRECE"
r = lambda x: round(x, 4) if isinstance(x, float) else {k: r(v) for k, v in x.items()} if isinstance(x, dict) else [r(v) for v in x] if isinstance(x, list) else x
json.dump(r(dict(tema="figuri pe grafic", protocol_sha256=hashlib.sha256(open("protocol.json", "rb").read()).hexdigest(), raspuns=f"{sum(v['verdict'] == 'TRECE' for v in V.values())} din {len(V)} variante trec",
    date=dict(zilnic=Z["date"], orar=O["date"]), variante=V, descriptiv=dict(zilnic=Z["descriptiv"], orar=O["descriptiv"]))), open("rezultat.json", "w"), ensure_ascii=False, indent=1)
pr = {}
for iv, et in (("1d", "zilnic_5z"), ("1h", "orar_24h")):
    pr[iv] = {n.split("|")[1]: dict(procent=round(v["nimerit_pct"], 1), procent_martor=round(v["martor_nimerit_pct"], 1), cazuri=v["cazuri"], medie_neta_pct=round(v["net_pct"], 2), trece=v["verdict"] == "TRECE") for n, v in V.items() if n.startswith(et + "|")}
json.dump(pr, open("procente.json", "w"), ensure_ascii=False, indent=1)
print(sum(v["verdict"] == "TRECE" for v in V.values()), "max t", max((v["t"], n) for n, v in V.items()), "min holm", min(v["p_holm"] for v in V.values()))
print("t brut max", sorted(((round(v["t_brut"], 2), n) for n, v in V.items()), reverse=True)[:4])
print("net>0:", {e: sum(v["net_pct"] > 0 for n, v in V.items() if n.startswith(e)) for e in ("zilnic_5z", "zilnic_10z", "orar")}, "bat martorii:", [n for n, v in V.items() if v["conditii"]["bate_95_martori"]])
print("nimerit", {e: (min(x), max(x)) for e in ("zilnic_5z", "orar") for x in [[round(v["nimerit_pct"], 1) for n, v in V.items() if n.startswith(e)]]}, "cazuri", {e: sum(v["cazuri"] for n, v in V.items() if n.startswith(e)) for e in ("zilnic_5z", "zilnic_10z", "orar")})
print("dif nimerit", {e: (round(min(x), 1), round(max(x), 1), round(sum(x) / 16, 2)) for e in ("zilnic_5z", "zilnic_10z", "orar") for x in [[v["nimerit_pct"] - v["martor_nimerit_pct"] for n, v in V.items() if n.startswith(e)]]})
