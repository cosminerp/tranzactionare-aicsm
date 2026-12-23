"""H28 — jurnalul separat al filtrului înghețat (respins ca metodă; urmărit numai ca martor). Scrie decizia ÎNAINTE de rezultat, o singură dată pe
bară și piață, lângă politica veche. Citește baza aplicației numai în citire; scrie numai în folderul laboratorului. Niciun ordin."""
import json, math, os, sqlite3, sys, time
A = os.path.dirname(os.path.abspath(__file__)); H = 3_600_000; NOW = int(time.time() * 1000)
s = open(os.path.join(A, "evaluare30.py"), encoding="utf-8").read().split("V1 = [")[0]
s = s.replace('os.path.join(AICI, "inst", "memorie.db")', r'r"D:\AITrading\date\memorie.db"').replace("&immutable=1", "").replace('json.load(open(os.path.join(AICI, "moment.json"), encoding="utf-8"))["moment_ms"]', str(NOW)); assert "immutable" not in s and "AITrading" in s
G = {"__file__": os.path.join(A, "evaluare30.py"), "__name__": "x"}; exec(compile(s, "evaluare30", "exec"), G); c, F, K, FD, comune = (G[k] for k in ("c", "F", "K", "FD", "comune"))
w = json.load(open(os.path.join(A, "evaluare30_rezultat.json"), encoding="utf-8"))["candidat_umbra"]; m = F.Model.__new__(F.Model); m.m, m.s, m.lip, m.w, m.platt, m.G, m.L = (w[k] for k in ("medie", "abatere", "lipsa", "greutati", "platt", "G", "L"))
j = sqlite3.connect(os.path.join(A, "umbra_LOCAL.db")); j.execute("CREATE TABLE IF NOT EXISTS u (bara INTEGER, simbol TEXT, ts_decizie INTEGER, scris INTEGER, sens INTEGER, p REAL, e REAL, accepta INTEGER, fel TEXT, rezultat REAL, matur_la INTEGER, PRIMARY KEY (bara, simbol))")
def rez(sy, ts, sens):
    t0 = -(-ts // H) * H; k = K.get(sy, {}); a, b = k.get(t0), k.get(t0 + 5 * H); fr = [FD.get(sy, {}).get(t0 + i * H) for i in range(6)]
    return None if t0 + 6 * H > NOW or not a or not b or not a[0] or None in fr else sens * (b[1] / a[0] - 1) * 100 - .21 - sens * sum(fr) * 100
n = 0; bare = [r[0] for r in c.execute("SELECT DISTINCT bara_ts FROM m19_decizii WHERE bara_ts >= ? ORDER BY bara_ts", (NOW - 12 * H,))]
for ba in bare:
    for sy, ts, el, es in c.execute("SELECT simbol, MIN(ts), e_long_pb, e_short_pb FROM m19_decizii WHERE bara_ts = ? AND e_long_pb IS NOT NULL AND e_short_pb IS NOT NULL GROUP BY simbol", (ba,)).fetchall():
        if j.execute("SELECT 1 FROM u WHERE bara=? AND simbol=?", (ba, sy)).fetchone(): continue
        se = 1 if el >= es else -1; d = comune(sy, se, ts); d["est"] = max(el, es); d["dif"] = abs(el - es); q = c.execute("SELECT spread FROM spread_istoric WHERE symbol=? AND ts<=? AND ts>? ORDER BY ts DESC LIMIT 1", (sy, ts - H, ts - 26 * H)).fetchone(); d["spread"] = q[0] * 1e4 if q and q[0] is not None else None; d["cost"] = 16 + d["spread"] if d["spread"] is not None else None
        r = F.decide(m, f"{ba}|{sy}", [d.get(v) for v in w["variabile"]]); fel = "prospectiv" if -(-ts // H) * H >= NOW - 0 or NOW < -(-ts // H) * H + 6 * H else "replay"      # prospectiv = scris înainte ca rezultatul să existe
        n += j.execute("INSERT OR IGNORE INTO u VALUES (?,?,?,?,?,?,?,?,?,NULL,NULL)", (ba, sy, ts, NOW, se, r["p"], r["E"], int(r["decizie"] == "ACCEPTĂ"), fel)).rowcount
mt = 0
for ba, sy, ts, se in j.execute("SELECT bara, simbol, ts_decizie, sens FROM u WHERE rezultat IS NULL").fetchall():
    x = rez(sy, ts, se)
    if x is not None: j.execute("UPDATE u SET rezultat=?, matur_la=? WHERE bara=? AND simbol=? AND rezultat IS NULL", (x, NOW, ba, sy)); mt += 1
j.commit(); o = {"rulat_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "scrise_acum": n, "maturizate_acum": mt}
for fel in ("prospectiv", "replay"):
    v = j.execute("SELECT accepta, rezultat, bara, scris FROM u WHERE fel=?", (fel,)).fetchall(); f = lambda a: (lambda z: {"mature": len(z), "medie_pb": round(100 * sum(z) / len(z), 1) if z else None})([x[1] for x in v if x[1] is not None and x[0] == a])
    o[fel] = {"decizii": len(v), "acceptate": sum(x[0] for x in v), "refuzate": sum(not x[0] for x in v), "in_asteptare": sum(x[1] is None for x in v), "momente": len({x[2] for x in v}), "rezultat_acceptate": f(1), "rezultat_refuzate": f(0)}
json.dump(o, open(os.path.join(A, "umbra30.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1); print("ok")
