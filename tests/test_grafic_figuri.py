"""Graficul cu figuri și niveluri: pe lumânări sintetice, fără rețea."""
import math, os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pariuai import grafic
from pariuai.grafic import figuri

ZI = 86_400
T1 = 1_798_070_400


def bare(n, pas, sfarsit, samanta=7):
    g, p, r = random.Random(samanta), 100.0, []
    for i in range(n):
        o = p; p = o * math.exp(g.gauss(0, .03)); h = max(o, p) * (1 + abs(g.gauss(0, .01))); l = min(o, p) * (1 - abs(g.gauss(0, .01)))
        r.append([sfarsit - (n - i) * pas, str(o), str(h), str(l), str(p), str((o + p) / 2), "50000", 10])
    return r


cereri = []


def citeste(c):
    cereri.append(c)
    if c == "AssetPairs":
        return {k: {"wsname": w} for k, w in (("XXBTZUSD", "XBT/USD"), ("ETHUSD", "ETH/USD"), ("USDTZUSD", "USDT/USD"))}
    if c == "Ticker":
        return {"XXBTZUSD": {"v": ["1", "9"], "p": ["1", "100"]}, "ETHUSD": {"v": ["1", "5"], "p": ["1", "100"]}, "USDTZUSD": {"v": ["1", "99"], "p": ["1", "100"]}}
    zilnic = c.endswith("interval=1440")
    return {"X": bare(720, ZI if zilnic else 3600, T1 + (ZI if zilnic else 3600)), "last": 1}


def verifica(ok, ce):
    print(("OK   " if ok else "PICAT ") + ce)
    if not ok:
        raise SystemExit(1)


acum = (T1 + 600) * 1000
d = grafic.grafic("", "1d", citeste, acum)
verifica([p["moneda"] for p in d["piete"]] == ["BTC", "ETH"], "piețele: după volum, fără monede stabile")
verifica(d["pereche"] == "XXBTZUSD" and len(d["bare"]) == 120 and d["bare_istoric"] == 719, "bara neînchisă e desenată, dar nu intră în calcul")
verifica(bool(d["figuri"]) and all(f["ts_confirmare"] < T1 * 1000 and f["nume"] and 0 < f["procent"] < 100 and not f["trece"] for f in d["figuri"]), "figurile au nume, procent real și sunt confirmate numai pe bare închise")
v = d["niveluri"]
verifica(v["ok"] and v["zi_ultima_bara"] == (T1 - ZI) * 1000, "nivelurile pornesc de la ultima închidere")
s = [v["prob_sus"]["1z"][k]["p"] for k in ("+3%", "+5%", "+10%")]
verifica(1 > s[0] > s[1] > s[2] >= 0, "un nivel mai îndepărtat are probabilitate mai mică")
n = len(cereri); grafic.grafic("XXBTZUSD", "1d", citeste, acum)
verifica(len(cereri) == n, "cererea repetată vine din memorie")
o = grafic.grafic("ETHUSD", "1h", citeste, acum)
verifica(o["niveluri"] is None and o["interval"] == "1h", "orar: figuri, fără niveluri")
for a in (("ALTA", "1d"), ("XXBTZUSD", "5m")):
    try:
        grafic.grafic(*a, citeste, acum); verifica(False, "refuz " + a[0])
    except ValueError:
        verifica(True, "valoare necunoscută refuzată: " + " ".join(a))
B = [[x[0] * 1000] + [float(y) for y in x[1:5]] for x in bare(500, ZI, T1, 3)]
tot = figuri.detecteaza(B); pana = figuri.detecteaza(B[:420])
verifica([f for f in tot if f["ts_confirmare"] <= B[419][0]] == pana, "viitorul nu schimbă figurile trecute")
print("REZULTAT: TOATE OK")
