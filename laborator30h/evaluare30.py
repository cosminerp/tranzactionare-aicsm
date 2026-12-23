"""H14–H18 + H19 + H26, după experiment_01.json (înghețat). Rulează pe stație pe instantaneul laboratorului; numai agregate la ieșire."""
import bisect, json, math, os, random, sqlite3, statistics as S, sys, time
from collections import Counter, defaultdict
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(AICI, "cod"), AICI]
import filtru30 as F
from pariuai_lab import selectie_m43_net as SN
H, ZI = 3_600_000, 86_400_000; ACUM = json.load(open(os.path.join(AICI, "moment.json"), encoding="utf-8"))["moment_ms"]
c = sqlite3.connect("file:" + os.path.join(AICI, "inst", "memorie.db").replace("\\", "/") + "?mode=ro&immutable=1", uri=True); c.execute("PRAGMA query_only=ON"); t00 = time.time()
K = {}
for s, ts, o, cl, v in c.execute("SELECT symbol, ts, o, c, v FROM candles WHERE symbol LIKE '%/USD:USD' AND ts >= ?", (ACUM - 45 * ZI,)): K.setdefault(s, {})[ts] = (o, cl, v)
FD = {}
for s, ts, r in c.execute("SELECT symbol, ts, rate FROM funding WHERE ts >= ?", (ACUM - 20 * ZI,)): FD.setdefault(s, {})[ts] = r
BTC = "BTC/USD:USD"; MED = {}
def ret(s, b, k):
    d = K.get(s, {}); x, y = d.get(b), d.get(b - k * H); return x[1] / y[1] - 1 if x and y and y[1] else None
def piata(b):
    if b not in MED: v = [x for x in (ret(s, b, 6) for s in K) if x is not None]; MED[b] = S.median(v) if len(v) >= 20 else None
    return MED[b]
def comune(s, sens, t):
    """Numai bare închise la ora t: ultima bară începe cel târziu la t − 1 h."""
    b = (t // H - 1) * H; d = K.get(s, {}); m = lambda x: None if x is None else sens * x * 1e4
    v = [d[b - k * H][2] for k in range(1, 21) if b - k * H in d and d[b - k * H][2] is not None]; vb = d[b][2] if b in d else None
    r = [ret(s, b - k * H, 1) for k in range(20)]; r = [x for x in r if x is not None]
    return {"vrel": vb / (sum(v) / 20) if len(v) == 20 and sum(v) > 0 and vb is not None else None, "sd20": S.pstdev(r) * 1e4 if len(r) == 20 else None, "btc6": m(ret(BTC, b, 6)), "btc72": m(ret(BTC, b, 72)),
            "piata6": m(piata(b)), "r1": m(ret(s, b, 1)), "r6": m(ret(s, b, 6))}
V1 = ["spread", "vrel", "sd20", "cost", "btc6", "btc72", "piata6", "r1", "r6", "est", "dif", "pond", "vechime"]; V2 = V1[:-2]
# --- experiment 01: episoadele reale
eps = SN.colecteaza(c, ACUM); X = defaultdict(list); Q = {}
for tid, sp, cost, faza, ts in c.execute("SELECT trade_id, spread, cost_usd, faza, ts FROM executii WHERE mod='simulare' AND trade_id IS NOT NULL ORDER BY ts, rowid"): X[tid].append((sp, cost, faza))
for tid, ts, tc in c.execute("SELECT trade_id, ts, ts_cotatie FROM executii_cotatie WHERE mod='simulare' AND faza='intrare'"): Q.setdefault(tid, (ts - tc) / 1000 if tc else None)
iv = sorted((e["t_intrare"], e["t_iesire"], e["sens"]) for e in eps); R1 = []; excl = Counter()
for e in eps:
    if e["clasa"] not in ("avantaj explicit", "explorare"): excl["altă clasă: " + e["clasa"]] += 1; continue
    if not e["eligibil_lectie"] or e["R_C"] is None: excl["neeligibil sau fără risc"] += 1; continue
    it = c.execute("SELECT ts, bara_ts FROM m15_intentii WHERE trade_id = ?", (e["id"],)).fetchall()
    if len(it) != 1: excl["intenție neunică"] += 1; continue
    t, bara = it[0]; t = min(t, e["t_intrare"]); m = c.execute("SELECT e_long_pb, e_short_pb FROM m19_decizii WHERE bara_ts=? AND simbol=? AND ts<=? ORDER BY ts DESC LIMIT 1", (bara, e["simbol"], t)).fetchone()
    d = comune(e["simbol"], e["sens"], t); sp = next((x[0] for x in X[e["id"]] if x[2] == "intrare"), None); d["spread"] = sp * 1e4 if sp is not None else None; d["cost"] = 16 + d["spread"] if sp is not None else None
    if m and None not in m: d["est"] = m[0] if e["sens"] > 0 else m[1]; d["dif"] = abs(m[0] - m[1])
    sch = [s for a, b, s in iv if a < t < b]; d["pond"] = sum(x == e["sens"] for x in sch) / len(sch) if sch else None; d["vechime"] = Q.get(e["id"])
    R1.append({"id": e["id"], "s": e["simbol"], "sens": e["sens"], "cl": e["clasa"], "t": t, "disp": e["t_iesire"] + H, "r": e["R_C"], "usd": e["net"], "not": e["notional_C"], "exec": sum(x[1] or 0 for x in X[e["id"]]), "tx": e["t_iesire"], "d": d, "x": [d.get(v) for v in V1]})
# --- experiment 02: prima decizie m19 pe bară × piață
R2 = []
for bara, s, ts, el, es in c.execute("SELECT bara_ts, simbol, MIN(ts), e_long_pb, e_short_pb FROM m19_decizii WHERE e_long_pb IS NOT NULL AND e_short_pb IS NOT NULL GROUP BY bara_ts, simbol"):
    t0 = -(-ts // H) * H; k = K.get(s, {}); a, b = k.get(t0), k.get(t0 + 5 * H); fr = [FD.get(s, {}).get(t0 + j * H) for j in range(6)]
    if not a or not b or not a[0] or None in fr or t0 + 6 * H > ACUM: excl["exp02 fără preț sau rată"] += 1; continue
    sens = 1 if el >= es else -1; d = comune(s, sens, ts); d["est"] = max(el, es); d["dif"] = abs(el - es); d["spread"] = d["cost"] = None
    q = c.execute("SELECT spread FROM spread_istoric WHERE symbol=? AND ts<=? AND ts>? ORDER BY ts DESC LIMIT 1", (s, ts - H, ts - 26 * H)).fetchone()      # eticheta orei: numai ore încheiate
    if q and q[0] is not None: d["spread"] = q[0] * 1e4; d["cost"] = 16 + d["spread"]
    R2.append({"id": f"{bara}|{s}", "s": s, "sens": sens, "cl": "oportunitate", "t": ts, "disp": t0 + 7 * H, "r": sens * (b[1] / a[0] - 1) * 100 - .21 - sens * sum(fr) * 100, "not": 1000.0, "exec": 1.1, "tx": t0 + 6 * H, "d": d, "x": [d.get(v) for v in V2]})
c.close()

def lp(v, a): v = sorted(v); return v[max(0, min(len(v) - 1, int(a * len(v))))]
def model_zi(R, D, permuta=None):
    a, b = (D - 1) * ZI, D * ZI; an = [q for q in R if q["disp"] < a]; cal = [q for q in R if q["disp"] < b and q["t"] >= a]
    if len(an) < 200: return None, len(an), len(cal)
    y = {id(q): q["r"] for q in an}
    if permuta is not None:                                                            # etichetele se mută între zile întregi, în blocuri
        z = defaultdict(list); [z[q["t"] // ZI].append(q) for q in an]; ks = sorted(z); k2 = ks[:]; permuta.shuffle(k2); fl = [q["r"] for k in k2 for q in z[k]]
        for q, v in zip([q for k in ks for q in z[k]], fl): y[id(q)] = v
    if not 0 < sum(v > 0 for v in y.values()) < len(an): return None, len(an), len(cal)
    return F.Model([(q["x"], y[id(q)]) for q in an], [(q["x"], q["r"]) for q in cal]), len(an), len(cal)
def rulare(R, permuta=None):
    out = []; ferestre = []
    for D in sorted({q["t"] // ZI for q in R}):
        te = [q for q in R if q["t"] // ZI == D]; m, na, nc = model_zi(R, D, permuta)
        if m is None: continue
        sd = sorted(q["d"]["sd20"] for q in R if q["disp"] < (D - 1) * ZI and q["d"]["sd20"] is not None); g = (sd[len(sd) // 3], sd[2 * len(sd) // 3]) if len(sd) > 9 else (0, 0); w = []
        for q in te:
            r = F.decide(m, q["id"], q["x"], q["d"].get("cost")); sp, v = q["d"].get("spread"), q["d"]["sd20"]
            w.append({**q, "p": r["p"], "E": r["E"], "ok": r["decizie"] == "ACCEPTĂ", "motiv": r["motiv"], "g": (D, q["sens"], -1 if sp is None else 0 if sp <= 5 else 1 if sp <= 15 else 2, -1 if v is None else 0 if v <= g[0] else 1 if v <= g[1] else 2)})
        out += w; pr = sum(q["r"] > 0 for q in w) / len(w); baza_ = sum(q["r"] > 0 for q in R if q["disp"] < D * ZI) / max(1, sum(1 for q in R if q["disp"] < D * ZI))
        ferestre.append({"zi": time.strftime("%Y-%m-%d", time.gmtime(D * 86400)), "antrenare": na, "calibrare": nc, "platt": bool(m.platt), "G": m.G and round(m.G, 4), "L": m.L and round(m.L, 4), "test": len(w), "acceptate": sum(q["ok"] for q in w),
            "brier": round(S.mean((q["p"] - (q["r"] > 0)) ** 2 for q in w), 4), "brier_frecventa_trecuta": round(S.mean((baza_ - (q["r"] > 0)) ** 2 for q in w), 4), "net_vechi": round(sum(q["r"] for q in w), 3), "net_filtru": round(sum(q["r"] for q in w if q["ok"]), 3)})
    return out, ferestre
def evalueaza(W, usd):
    val = (lambda q: q["usd"]) if usd else (lambda q: q["r"] * 10); ac = [q for q in W if q["ok"]]; rf = [q for q in W if not q["ok"]]; zile = sorted({q["t"] // ZI for q in W})
    def pe(sub, f=val): z = {k: 0.0 for k in zile}; [z.__setitem__(q["t"] // ZI, z[q["t"] // ZI] + f(q)) for q in sub]; return z
    G = defaultdict(list); [G[q["g"]].append(q) for q in W]; fara_alt = sum(1 for v in G.values() if 0 < sum(q["ok"] for q in v) == len(v)); rnd = random.Random(20261223); sim = []; simR = []
    for _ in range(1000):
        t = tr = 0.0
        for v in G.values():
            k = sum(q["ok"] for q in v)
            if k: a = rnd.sample(v, k); t += math.fsum(map(val, a)); tr += math.fsum(q["r"] for q in a)
        sim.append(t); simR.append(tr)
    asteptat = {k: 0.0 for k in zile}
    for g, v in G.items(): k = sum(q["ok"] for q in v); asteptat[g[0]] += k * S.mean(map(val, v)) if k else 0.0
    tot = math.fsum(map(val, ac)); veche = math.fsum(map(val, W)); ev = -math.fsum(val(q) for q in rf if val(q) < 0); rat = math.fsum(val(q) for q in rf if val(q) > 0); f, o = pe(ac), pe(W)
    def descr(v):
        p = [val(q) for q in v if val(q) > 0]; n = [val(q) for q in v if val(q) <= 0]; cum = vf = dd = 0.0
        for q in sorted(v, key=lambda q: q["tx"]): cum += val(q); vf = max(vf, cum); dd = max(dd, vf - cum)
        return {"n": len(v), "pct_net_pozitiv": round(100 * len(p) / len(v), 1) if v else None, "castig_mediu": round(S.mean(p), 3) if p else None, "pierdere_medie": round(S.mean(n), 3) if n else None, "net": round(sum(p) + sum(n), 2), "R": round(math.fsum(q["r"] for q in v), 3), "scadere_maxima": round(dd, 2)}
    st = {}; al = {"cost_plus_5pb": lambda q: val(q) - q["not"] * 5e-4, "executie_x1_5": lambda q: val(q) - .5 * q["exec"]}
    for k, h in al.items(): st[k] = {"filtru": round(math.fsum(map(h, ac)), 2), "vechi": round(math.fsum(map(h, W)), 2)}
    b3 = sorted(zile, key=lambda k: -f[k])[:3]; st["fara_cele_mai_bune_3_zile"] = {"filtru": round(sum(f[k] for k in zile if k not in b3), 2), "vechi": round(sum(o[k] for k in zile if k not in b3), 2)}
    ps = defaultdict(float); [ps.__setitem__(q["s"], ps[q["s"]] + val(q)) for q in ac]; dm = max(ps, key=ps.get) if ps else None; st["fara_simbolul_dominant"] = {"filtru": round(tot - (ps[dm] if dm else 0), 2)}
    cal = [{"p": [round(a, 3), round(b, 3)], "n": len(v), "p_mediu": round(S.mean(q["p"] for q in v), 3), "frecventa": round(sum(q["r"] > 0 for q in v) / len(v), 3), "net_mediu": round(S.mean(map(val, v)), 3)} for i in range(5) for u in [sorted(W, key=lambda q: q["p"])] for v in [u[i * len(u) // 5:(i + 1) * len(u) // 5]] if v for a, b in [(v[0]["p"], v[-1]["p"])]]
    mot = Counter(q["motiv"] for q in rf); nz = len(zile); bl = nz // 3
    return {"unitate": "USD virtuali" if usd else "USD la 1.000 USD pe caz", "zile_test": nz, "blocuri_complete_3_zile": bl, "veche": descr(W), "filtru": descr(ac), "refuzate": {"n": len(rf), "motive": dict(mot), "pierderi_evitate": round(ev, 2), "castiguri_ratate": round(rat, 2), "efect_net": round(ev - rat, 2), "verificare_diferenta": round(tot - veche - (ev - rat), 6)},
        "net_pe_oportunitate": round(tot / len(W), 4), "net_pe_acceptare": round(tot / len(ac), 4) if ac else None, "acoperire_pct": round(100 * len(ac) / len(W), 1), "aleator": {"media": round(S.mean(sim), 2), "p5": round(lp(sim, .05), 2), "p95": round(lp(sim, .95), 2), "pct_depasite": round(100 * sum(x < tot for x in sim) / 1000, 1), "grupuri_fara_alternative": fara_alt},
        "zile_filtru_peste_vechi": sum(f[k] > o[k] for k in zile), "zile_filtru_peste_aleator": sum(f[k] > asteptat[k] for k in zile), "stres": st, "calibrare_pe_cincimi": cal, "bare_distincte": len({q["t"] // H for q in W}), "sens_acceptate": dict(Counter("LONG" if q["sens"] > 0 else "SHORT" for q in ac)), "sens_toate": dict(Counter("LONG" if q["sens"] > 0 else "SHORT" for q in W)),
        "verdict_statistic": "descriptiv: sub 30 de zile sau 10 blocuri" if nz < 30 or bl < 10 else "evaluabil"}
def diag(R, val):
    g = defaultdict(list); b = defaultdict(list); [b[q["t"] // H].append(q) for q in R]
    for q in R:
        sp = q["d"].get("spread"); o = [z for z in b[q["t"] // H] if z["sens"] == q["sens"]]
        for k in (("sens", "LONG" if q["sens"] > 0 else "SHORT"), ("spread", "lipsă" if sp is None else "<=5" if sp <= 5 else "5-15" if sp <= 15 else ">15"), ("vrel", "lipsă" if q["d"]["vrel"] is None else ">=1.5" if q["d"]["vrel"] >= 1.5 else "<1.5"), ("piata6_pe_sens", "lipsă" if q["d"]["piata6"] is None else "contra <-50" if q["d"]["piata6"] < -50 else "cu >50" if q["d"]["piata6"] > 50 else "lateral"), ("estimare", "lipsă" if q["d"].get("est") is None else ">0" if q["d"]["est"] > 0 else "<=0")):
            g["|".join(k)].append((val(q), q["r"] - S.mean(z["r"] for z in o) if len(o) > 1 else None))
    return {k: {"n": len(v), "net_mediu": round(S.mean(x for x, _ in v), 3), "total": round(math.fsum(x for x, _ in v), 2), "r_rezidual_in_bara": round(S.mean([y for _, y in v if y is not None]), 4) if any(y is not None for _, y in v) else None} for k, v in sorted(g.items())}
exp = json.load(open(os.path.join(AICI, "experiment_01.json"), encoding="utf-8")); out = {"protocol": exp["amprenta"], "rulat_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "excluderi": dict(excl), "clasificare": "EXPLORATORIU"}
LOC = {}
for nume, R, usd in (("exp01_principala_avantaj", [q for q in R1 if q["cl"] == "avantaj explicit"], True), ("exp01_secundara_avantaj_si_explorare", R1, True), ("exp02_oportunitati_m19", R2, False)):
    W, fer = rulare(R); e = {"randuri": len(R), "zile": len({q["t"] // ZI for q in R}), "ferestre": fer}
    if W:
        e["rezultat"] = evalueaza(W, usd); LOC[nume] = [{k: q[k] for k in ("id", "s", "sens", "t", "r", "p", "E", "ok", "motiv")} for q in W]; neg = []
        for k in range(20): w2, _ = rulare(R, random.Random(k)); v = (lambda q: q["usd"]) if usd else (lambda q: q["r"] * 10); neg.append(sum(v(q) for q in w2 if q["ok"]) - sum(map(v, w2)))
        e["test_negativ_20_permutari_efect_net"] = {"media": round(S.mean(neg), 2), "min": round(min(neg), 2), "max": round(max(neg), 2), "real": e["rezultat"]["refuzate"]["efect_net"]}
    else: e["rezultat"] = "indisponibil: sub 200 de rânduri de antrenare în orice zi de test"
    e["diagnostic"] = diag(R, (lambda q: q["usd"]) if usd else (lambda q: q["r"] * 10)) if R else None; out[nume] = e
if len(R2) >= 200:                                                                      # candidatul pentru umbră: antrenat pe tot istoricul, înghețat acum
    m = F.Model([(q["x"], q["r"]) for q in R2 if q["disp"] < ACUM - ZI], [(q["x"], q["r"]) for q in R2 if q["disp"] >= ACUM - ZI and q["t"] >= ACUM - ZI])
    out["candidat_umbra"] = {"versiune": F.VERSIUNE + "-exp02", "variabile": V2, "medie": m.m, "abatere": m.s, "lipsa": m.lip, "greutati": m.w, "platt": m.platt, "G": m.G, "L": m.L, "antrenat_pana_la_ms": ACUM}
out["durata_s"] = round(time.time() - t00, 1); json.dump(LOC, open(os.path.join(AICI, "decizii_filtru_LOCAL.json"), "w")); json.dump(out, open(os.path.join(AICI, "evaluare30_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
