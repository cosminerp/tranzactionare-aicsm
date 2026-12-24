"""Aplica pragurile din protocol.json si scrie rezultat.json"""
import json, numpy as np, pandas as pd
from baza import LUCRU
from studiu_niveluri import nw, sapt
R = pd.read_pickle(LUCRU + "niv.pkl"); Z, Q = R["ZI"], R["QZ"]; v = Z[Z.fel == "vol"]; f = lambda x, k=2: round(float(x), k)
PER = {"pana in 2020": (2020, 2020), "2021-2023": (2021, 2023), "din 2024": (2024, 2026), "2025-2026": (2025, 2026)}
o = {"protocol_sha256": open("protocol.sha256").read().split()[0], "variante_volatilitate": {}, "ales": "V2", "niveluri": {}}
for V in ("V1", "V2", "V3"):
    a = v[(v.V == V) & (v.an <= 2023)]; o["variante_volatilitate"][V] = {"brier_2020_2023": {"corectat": f(a.b.mean(), 5), "reflexie_bruta": f(a.b0.mean(), 5), "frecventa_baza": f(a.bb.mean(), 5)}}
for h in (1, 7):
    w = v[(v.V == "V2") & (v.h == h)]; q = Q[(Q.V == "V2") & (Q.h == h)]; r = {"castig_brier": {}, "acoperire80": {}, "calibrare": {}}
    for n, (a, b) in {"toata proba": (2020, 2026), **PER}.items():
        s = w[w.an.between(a, b)].groupby("zi")[["b", "bb", "b0"]].mean(); c = q[q.an.between(a, b)]
        r["castig_brier"][n] = {"fata_de_baza_pct": f(100 * (1 - s.b.mean() / s.bb.mean())), "t": f(nw(sapt(s.bb - s.b))[1], 1), "fata_de_reflexia_bruta_pct": f(100 * (1 - s.b.mean() / s.b0.mean())), "t_reflexie": f(nw(sapt(s.b0 - s.b))[1], 1)}
        r["acoperire80"][n] = {"maxim": f(100 * c.cs.mean(), 1), "minim": f(100 * c.cj.mean(), 1), "ramane_intre": f(100 * c.cb.mean(), 1)}
    for n in ("din 2024", "2025-2026"):
        g = 100 * w[w.an.between(*PER[n])].groupby(["sg", "x"])[["p", "y", "pb"]].mean()
        r["calibrare"][n] = {f"{s} {x}": {"spus": f(k.p, 1), "iesit": f(k.y, 1), "baza": f(k.pb, 1)} for (s, x), k in g.iterrows()}
    dif = {n: max(abs(k["spus"] - k["iesit"]) for k in r["calibrare"][n].values()) for n in r["calibrare"]}; r["eroare_maxima_puncte"] = {k: f(x, 1) for k, x in dif.items()}
    r["TRECE_a_calibrare"] = all(x <= 3 for x in dif.values())
    r["TRECE_b_acoperire"] = all(77 <= x <= 83 for n in ("2021-2023", "din 2024", "2025-2026") for x in r["acoperire80"][n].values())
    r["TRECE_c_brier"] = r["castig_brier"]["toata proba"]["t"] >= 3 and r["castig_brier"]["din 2024"]["fata_de_baza_pct"] > 0
    r["TRECE"] = r["TRECE_a_calibrare"] and r["TRECE_b_acoperire"] and r["TRECE_c_brier"]; o["niveluri"][f"{h}z"] = r
p = Z[(Z.fel == "pct") & (Z.V == "V2")]
o["praguri_procentuale"] = {f"{h}z": {"castig_brier_fata_de_frecventa_pietei_pct": f(100 * (1 - g.b.mean() / g.bb.mean())), "t": f(nw(sapt(g.assign(d=g.bb - g.b).groupby("zi").d.mean()))[1], 1)} for h, g in p.groupby("h")}
D = json.load(open("rezultat_directie.json")); o["directie"] = D
o["concluzie"] = {"directie": "NU TRECE, toate cele 4 variante" if not any(k["TRECE_probabilitate"] for k in D.values()) else "vezi", **{f"niveluri_{h}": "TRECE" if k["TRECE"] else "NU TRECE integral" for h, k in o["niveluri"].items()}}
o["verificari"] = {"functie_2026": json.load(open("proba_functie_2026.json")), "orar_si_kraken": json.load(open("proba_orar_kraken.json"))}
json.dump(o, open("rezultat.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps({k: o[k] for k in ("variante_volatilitate", "praguri_procentuale", "concluzie")}, indent=0)); print(json.dumps({h: {a: b for a, b in k.items() if a != "calibrare"} for h, k in o["niveluri"].items()}))
