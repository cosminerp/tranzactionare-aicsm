"""Auditul cerut de Cosmin 23.12 10:26: Direcția calculată (6 h) și prognoza M26 (1 h) față de pozițiile deschise. Numai citire; numai agregate la ieșire."""
import json, math, os, sqlite3, time, zlib
from collections import defaultdict
from pathlib import Path
import numpy as np
A = os.path.dirname(os.path.abspath(__file__)); D = r"D:\AITrading\date"; o = {}
ro = lambda p: sqlite3.connect("file:" + str(p).replace("\\", "/") + "?mode=ro", uri=True, timeout=30)
zi = lambda t: time.strftime("%m-%d", time.gmtime(t))
def norm(i): b = i[3:-3] if i.startswith("PF_") and i.endswith("USD") else None; return {"XBT": "BTC", "XDG": "DOGE"}.get(b, b) and ({"XBT": "BTC", "XDG": "DOGE"}.get(b, b) + "/USD:USD")
def rez(v):
    """v: listă (zi, ora, simbol, corect 0/1/None, brut_pb, net_pb)"""
    if not v: return {"n": 0}
    c = [x[3] for x in v if x[3] is not None]; pz = defaultdict(list); po = defaultdict(list); [(pz[x[0]].append(x[5]), po[x[1]].append(x[5])) for x in v]; net = [x[5] for x in v]
    return {"n": len(v), "ore": len(po), "corect_pct": round(100 * np.mean(c), 1) if c else None, "brut_pb": round(float(np.mean([x[4] for x in v])), 1), "net_pb": round(float(np.mean(net)), 1), "net_median_pb": round(float(np.median(net)), 1), "pct_net_plus": round(100 * float(np.mean([x > 0 for x in net])), 1), "net_pe_ora_pb": round(float(np.mean([np.mean(q) for q in po.values()])), 1), "zile_plus": f"{sum(sum(q) > 0 for q in pz.values())}/{len(pz)}", "pe_zi": {k: [len(q), round(float(np.mean(q)), 1)] for k, q in sorted(pz.items())}}
# ---- Direcția calculată, 6 h, numai derivate
c = ro(D + r"\analogii_m31.db"); L = {}; V = []
for i, ora, p, s, cost, mot, r in c.execute("SELECT id, ora, p, sens, cost, motiv, rezultat FROM lectii WHERE id LIKE 'PF_%' AND ora >= 1797552000"):
    k = norm(i); L[(k, ora)] = (p, s, cost, mot, r)
    if r is not None and abs(r) < 5000: V.append((zi(ora), ora, k, None if r == 0 else int(r * s > 0), r * s, r * s - cost, abs(p - .5), mot, s, cost))
f = lambda g: rez([x[:6] for x in V if g(x)]); o["d6_toate"] = f(lambda x: 1); q = np.quantile([x[6] for x in V], [.5, .8, .95]); o["d6_praguri_siguranta"] = [round(float(a), 3) for a in q]
o["d6_siguranta"] = {n: f(lambda x, a=a, b=b: a <= x[6] < b) for n, a, b in (("sub mediană", 0, q[0]), ("50-80%", q[0], q[1]), ("80-95%", q[1], q[2]), ("cele mai sigure 5%", q[2], 9))}
o["d6_long"], o["d6_short"] = f(lambda x: x[8] > 0), f(lambda x: x[8] < 0); o["d6_cost_sub_30"] = f(lambda x: x[9] <= 30); o["d6_motive"] = {m: {k: v for k, v in f(lambda x, m=m: x[7] == m).items() if k != "pe_zi"} for m in sorted({x[7] for x in V})}
# ---- M26, 1 h
ob = ro(D + r"\m26\observator.db"); LS = {v: json.loads(l) for v, l in ob.execute("SELECT v, lista FROM simboluri")}; M = {}; W = []
import sys; sys.dont_write_bytecode = True; sys.path.insert(0, r"D:\AITrading")
from pariuai.model_m26 import IESIRI
ix = {n: i for i, n in enumerate(IESIRI)}
for fz in sorted(Path(D, "m26", "zi").glob("*.db")):
    m = ro(fz); P = {}
    try:
        for t, sv, of, ob_ in m.execute("SELECT minut, simboluri_v, o_forma, o FROM prognoza WHERE minut % 3600 = 0"):
            sh = json.loads(of); raw = zlib.decompress(ob_); dt = {8: np.float64, 4: np.float32, 2: np.float16}[len(raw) // (sh[0] * sh[1])]; Y = np.frombuffer(raw, dt).reshape(sh)
            for s, r in zip(LS.get(sv, []), Y): P[(s, t)] = r
        E = {}
        for r in m.execute("SELECT forecast_id, revizie, simbol, emitted_at, alegere, net_long, net_short, costs FROM economic ORDER BY revizie"): E[r[0]] = r
    except sqlite3.Error as ex: o.setdefault("erori", []).append(repr(ex)); continue
    for _, _, s, t, al, nl, ns, co in E.values():
        try: C = json.loads(co or "{}")
        except ValueError: continue
        sm = C.get("sens_model")
        if sm not in (-1, 1) or nl is None or ns is None or not math.isfinite(nl) or not math.isfinite(ns) or C.get("spread_intrare_pb") is None or C.get("spread_iesire_pb") is None: continue
        cost = (C["spread_intrare_pb"] + C["spread_iesire_pb"]) / 2 + 16; net = nl if sm > 0 else ns; Y = P.get((s, t)); est = pc = None
        if Y is not None: est = float(Y[ix["net_long" if sm > 0 else "net_short"]]); pc = abs(float(Y[ix["p_crestere"]]) - .5)
        x = (zi(t), t, s, None if net + cost == 0 else int(net + cost > 0), net + cost, net, al, est, pc, cost, sm); W.append(x); M[(s, t)] = x
g = lambda h: rez([x[:6] for x in W if h(x)]); o["m26_toate_directiile"] = g(lambda x: 1); o["m26_alese"] = g(lambda x: x[6] != 0); o["m26_refuzate"] = g(lambda x: x[6] == 0); o["m26_cost_sub_25"] = g(lambda x: x[9] <= 25); o["m26_alese_cost_sub_25"] = g(lambda x: x[6] and x[9] <= 25)
o["m26_long"], o["m26_short"] = g(lambda x: x[6] > 0), g(lambda x: x[6] < 0); e = [x[7] for x in W if x[6] and x[7] is not None and math.isfinite(x[7])]
if e:
    q = np.quantile(e, [.5, .9]); o["m26_estimare_prag"] = [round(float(a), 1) for a in q]; o["m26_estimare"] = {n: g(lambda x, a=a, b=b: x[6] and x[7] is not None and a <= x[7] < b) for n, a, b in (("jumătatea slabă", -1e9, q[0]), ("50-90%", q[0], q[1]), ("cele mai mari 10%", q[1], 1e9))}
e = [x[8] for x in W if x[8] is not None and math.isfinite(x[8])]
if e: q = np.quantile(e, [.8, .95]); o["m26_siguranta"] = {n: g(lambda x, a=a, b=b: x[8] is not None and a <= x[8] < b) for n, a, b in (("sub 80%", 0, q[0]), ("80-95%", q[0], q[1]), ("cele mai sigure 5%", q[1], 9))}
# ---- împreună: aceeași oră, aceeași piață
J = [(M[k], L[k]) for k in M if k in L]; o["perechi"] = len(J); o["acord_pct"] = round(100 * np.mean([a[10] == b[1] for a, b in J]), 1) if J else None
def imp(cond, h6):
    v = []
    for a, b in J:
        if not cond(a, b): continue
        if h6:
            if b[4] is None: continue
            s = a[10]; ct = max(a[9], 0) + 0; v.append((a[0], a[1], a[2], None if b[4] == 0 else int(b[4] * s > 0), b[4] * s, b[4] * s - ct))
        else: v.append(a[:6])
    return rez(v)
for n, cd in (("de_acord", lambda a, b: a[10] == b[1]), ("contrare", lambda a, b: a[10] != b[1]), ("de_acord_si_M26_ales", lambda a, b: a[10] == b[1] and a[6]), ("de_acord_ales_cost_sub_25", lambda a, b: a[10] == b[1] and a[6] and a[9] <= 25)): o["impreuna_" + n] = {"tinut_1h": imp(cd, 0), "tinut_6h_sens_M26": imp(cd, 1)}
# ---- pozițiile deschise efectiv
d = ro(D + r"\memorie.db"); T = d.execute("SELECT id, symbol, side, entry_ts, exit_ts, pnl, size*entry, why FROM trades WHERE mode='simulare' AND entry_ts >= 1797552000000").fetchall(); z = defaultdict(list); pz = defaultdict(int)
for i, s, side, t, tx, pnl, no, why in T:
    h = t // 3600000 * 3600; sg = 1 if side == "long" else -1; pz[zi(t / 1000)] += 1; a, b = M.get((s, h)), L.get((s, h)); r = pnl if tx else None
    k = "M26: " + ("fără prognoză" if not a else "refuzat de M26" if not a[6] else "același sens" if a[10] == sg else "sens contrar"); k2 = "Direcția: " + ("fără" if not b else "același sens" if b[1] == sg else "sens contrar"); z[k].append(r); z[k2].append(r)
    if a and b: z["ambele: " + ("același sens" if a[10] == b[1] == sg else "ambele contra" if a[10] == b[1] else "despărțite")].append(r)
o["pozitii"] = {k: {"n": len(v), "net_usd": round(sum(x for x in v if x is not None), 2), "net_mediu": round(float(np.mean([x for x in v if x is not None])), 3) if any(x is not None for x in v) else None, "pct_plus": round(100 * float(np.mean([x > 0 for x in v if x is not None])), 1) if any(x is not None for x in v) else None} for k, v in sorted(z.items())}; o["pozitii_pe_zi"] = dict(sorted(pz.items()))
o["m26_pozitii_virtuale_pe_zi"] = {}; [o["m26_pozitii_virtuale_pe_zi"].__setitem__(x[0], o["m26_pozitii_virtuale_pe_zi"].get(x[0], 0) + 1) for x in W if x[6]]
json.dump(o, open(os.path.join(A, "directie1.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1); print("ok")
