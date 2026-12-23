"""Direcția lentă: aceeași regulă ca testul istoric, nimic din viitor, contabilitatea se închide la cent, o singură scriere pe săptămână."""
import json, math, random, sqlite3, subprocess, sys, tempfile
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from pariuai import directia_lenta as L  # noqa: E402

W = L.W; rnd = random.Random(5); S1 = 2950 * W; P = {}
for j in range(12):
    p, z, v = 100.0, 0.0, {}
    for i in range(80):
        z = .9 * z + rnd.gauss(0, .03); p *= math.exp(z + rnd.gauss(0, .05)); v[S1 - (80 - i) * W] = (p, 1e6 + j * 1e5)
    P["XBTUSD" if j == 0 else f"S{j}USD"] = v
P["MICUSD"] = {t: (x, 1000.0) for t, (x, _) in P["S1USD"].items()}; fact = {k: 1.0 for k in P}; cereri = []
def citeste(c):
    cereri.append(c)
    if c == "AssetPairs": return {k: {"wsname": ("XBT" if k == "XBTUSD" else k[:-3]) + "/USD"} for k in P} | {"USDTUSD": {"wsname": "USDT/USD"}, "S1EUR": {"wsname": "S1/EUR"}}
    if c == "Ticker": return {k: {"a": [str(max(v.items())[1][0] * fact[k] * 1.0005)], "b": [str(max(v.items())[1][0] * fact[k] * .9995)]} for k, v in P.items()}
    k = c.split("pair=")[1].split("&")[0]; return {k: [[t, 0, 0, 0, str(x), str(x), str(v / x), 1] for t, (x, v) in P[k].items()], "last": 0}
T = L.tinte(P, S1 - W); assert len(T) == 12 and "MICUSD" not in T and sum(abs(x["pondere"]) for x in T.values()) <= 1
viitor = {k: {**v, S1: (v[S1 - W][0] * 5, 1e9)} for k, v in P.items()}; assert L.tinte(viitor, S1 - W) == T, "viitorul schimbat nu schimbă decizia"
# paritate cu al doilea calcul al studiului
f = R / "cercetare" / "lent" / "verificare.py"
if f.exists():
    d = Path(tempfile.mkdtemp()); (d / "x.json").write_text(json.dumps({k: [[t, x, x, v] for t, (x, v) in b.items()] for k, b in P.items()}))
    src = f.read_text(encoding="utf-8").split("b, con, n = ruleaza()")[0]; g = {"__file__": str(f)}; sys.argv = ["x", str(d / "x.json")]; exec(compile(src, "v", "exec"), g); t = S1 - W
    U = sorted(((g["ST"][s][t][0], s) for s in g["ST"] if t in g["ST"][s]), reverse=True)[:40]
    for _, s in U: assert abs(g["ST"][s][t][2] * min(1, .10 / g["ST"][s][t][1]) / len(U) - T[s]["pondere"]) < 1e-12
db = Path(tempfile.mkdtemp()) / "d.db"; nimic = lambda s: None
r = L.pas(db, S1 - 2 * 86400, citeste, nimic, 1); assert r["stare"].startswith("așteaptă") and not r["saptamani"], "nimic retroactiv"
r = L.pas(db, S1 + 60, citeste, nimic, 1); assert not r["pozitii"]
r = L.pas(db, S1 + 300, citeste, nimic, 1); n = len(r["pozitii"]); assert n == sum(bool(x["pondere"]) for x in T.values()) and {x["sens"] for x in r["pozitii"]} <= {"LONG", "SHORT"}
k = len(cereri); r = L.pas(db, S1 + 600, citeste, nimic, 1); assert len(cereri) == k + 1 and len(r["pozitii"]) == n, "o singură scriere pe săptămână"
for q in list(P): P[q][S1] = (P[q][S1 - W][0] * (1.1 if T.get(q, {}).get("pondere", 0) > 0 else .9), 1e6)
r = L.pas(db, S1 + 3 * 86400, citeste, nimic, 1); assert r["deschise_net_usd"] > 0 and abs(r["capital"] - 10000 - r["deschise_net_usd"]) < .02
ast = sum(abs(x["pondere"]) * 10000 * .1 - abs(x["pondere"]) * 10000 * 13 * 1e-4 - max(x["pondere"], 0) * 10000 * .10 * (3 * 86400 - 300) / (365 * 86400) for x in T.values()); assert abs(r["deschise_net_usd"] - ast) < .1, (r["deschise_net_usd"], ast)
r = L.pas(db, S1 + W + 300, citeste, nimic, 1); c = sqlite3.connect(db); cap = c.execute("SELECT capital FROM saptamani WHERE s0 = ?", (S1 + W,)).fetchone()[0]; net = c.execute("SELECT SUM(net_usd) FROM pozitii WHERE inchis_la IS NOT NULL").fetchone()[0]
assert r["inchise"]["n"] == n and abs(cap - 10000 - net) < 1e-6, "capitalul = suma rezultatelor"
r = L.pas(db, S1 + 2 * W + 13 * 3600, citeste, nimic, 1); assert r["saptamani"][0]["stare"] == "ratată" and r["pozitii"], "săptămâna ratată se vede; pozițiile rămân"
def rau(c):
    if "OHLC" in c: raise OSError("x")
    return citeste(c)
try: L.pas(db, S1 + 3 * W + 300, rau, nimic, 1); assert False
except RuntimeError: pass
assert c.execute("SELECT COUNT(*) FROM saptamani WHERE s0 = ?", (S1 + 3 * W,)).fetchone()[0] == 0
s = (R / "pariuai" / "directia_lenta.py").read_text(encoding="utf-8"); assert "AddOrder" not in s and "private" not in s
print("OK direcția lentă")
