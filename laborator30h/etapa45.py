"""H19, H21, H22, H25, H27, H29 — numai citire; numai agregate la ieșire."""
import hashlib, json, math, os, pickle, random, sqlite3, sys, time, urllib.request
from collections import Counter, defaultdict
import numpy as np
A = os.path.dirname(os.path.abspath(__file__)); H, ZI = 3_600_000, 86_400_000; o = {}; T0 = time.time()
src = open(os.path.join(A, "evaluare30.py"), encoding="utf-8").read(); cap = src.split("\ndef lp(")[0]; G = {"__file__": os.path.join(A, "evaluare30.py"), "__name__": "x"}; t = time.perf_counter(); exec(compile(cap, "evaluare30", "exec"), G); o["profil"] = {"citire_si_variabile_s": round(time.perf_counter() - t, 2)}
R1, R2, ACUM, eps, V1, V2 = G["R1"], G["R2"], G["ACUM"], G["eps"], G["V1"], G["V2"]; pickle.dump([{k: q[k] for k in ("id", "t", "disp", "r", "x", "d", "s", "sens")} for q in R1 + R2], open(os.path.join(A, "randuri_LOCAL.pkl"), "wb")); json.dump([len(R1), len(R2)], open(os.path.join(A, "randuri_LOCAL.json"), "w"))
c = sqlite3.connect("file:" + os.path.join(A, "inst", "memorie.db").replace("\\", "/") + "?mode=ro&immutable=1", uri=True); LOC = json.load(open(os.path.join(A, "decizii_filtru_LOCAL.json")))
bal = lambda v: {"n": len(v), "pierderi_evitate": round(-sum(x for x in v if x < 0), 2), "castiguri_ratate": round(sum(x for x in v if x > 0), 2), "efect_net": round(-sum(v), 2), "medie": round(sum(v) / len(v), 4) if v else None}
# H19 — regula în vigoare (estimare ≤ 0 → fără intrare), la mărime fixă; refuz față de acceptare pe caz
o["H19"] = {"regula_estimare": {n: {"refuzate": bal([q[u] * k for q in R if (q["d"].get("est") or -1) <= 0]), "acceptate_medie": round(float(np.mean([q[u] * k for q in R if (q["d"].get("est") or -1) > 0])), 4)} for n, R, u, k in (("contul real, USD", R1, "usd", 1), ("oportunități, USD la 1.000", R2, "r", 10))}}
mot = defaultdict(list); nec = 0; ac = []; con = []
for ts, d, dec, poz, ref, m, net, cf in c.execute("SELECT ts, desk, decizie, pozitii, refuzat, motive, net_pb, contrafactual_pb FROM acad_decizii WHERE model='coord-ctl-1' AND stare='complete' AND desk!='-'"):
    P = [x for x in json.loads(poz or "[]") if (x.get("w_cro") or 0) > 0]; F = json.loads(ref or "[]")
    if P: ac.append((net or 0) / sum(x["w_cro"] for x in P))
    if not P and not F: nec += 1; mot["fără candidat"].append(None); continue
    if F and not P: w = sum(x["w_cio"] for x in F); k = "specialistul " + ("LONG" if F[0]["sens"] > 0 else "SHORT") + " sub prag" if len(F) == 1 else "ambele sensuri sub prag"; mot[k].append((cf or 0) / w); con.append(((cf or 0) / w, F[0]["symbol"].split("/")[0], F[0]["sens"], time.strftime("%d.%m %H:%M", time.gmtime(ts / 1000))))
rf = [x for v in mot.values() for x in v if x is not None]; o["H19"]["birouri_pb_din_pozitie"] = {"motive": {k: bal([x for x in v if x is not None]) for k, v in sorted(mot.items(), key=lambda z: sum(x or 0 for x in z[1]))}, "necunoscute": nec, "refuzate": bal(rf), "acceptate": {"n": len(ac), "medie": round(sum(ac) / len(ac), 2), "pct_plus": round(100 * sum(x > 0 for x in ac) / len(ac), 1)}, "contraexemple_costisitoare": sorted(con, reverse=True)[:3]}
# H21 — cauzele pierderilor, pe contul real (flux din execuții); lecții idempotente
X = defaultdict(list)
for tid, s, q, mj, px, sp in c.execute("SELECT trade_id, sens, cantitate, mijloc, pret_executie, spread FROM executii WHERE mod='simulare' AND trade_id IS NOT NULL ORDER BY ts, rowid"): X[tid].append((s, q, mj, px, sp or 0))
et = defaultdict(lambda: [0, 0.0]); lect = {}
for e in eps:
    if e["net"] >= 0 or not X.get(e["id"]) or any(not x[2] for x in X[e["id"]]): continue
    x = X[e["id"]]; mij = -sum(s * q * mj for s, q, mj, _, _ in x); spr = sum(q * mj * sp / 2 for _, q, mj, _, sp in x); al = sum(s * q * (px - mj) for s, q, mj, px, _ in x) - spr; com = -e["comisioane"]; fin = -e["finantare"]
    k = "direcție greșită" if mij <= 0 else max((("mișcare prea mică față de comision", com), ("spread", spr), ("alunecare", al), ("finanțare", fin)), key=lambda z: z[1])[0]
    et[k][0] += 1; et[k][1] += e["net"]; lect[e["id"]] = (k, round(mij, 6), round(spr, 6), round(al, 6), round(com, 6), round(fin, 6))
o["H21"] = {"pierderi_clasificate": {k: {"n": v[0], "usd": round(v[1], 2)} for k, v in sorted(et.items(), key=lambda z: z[1][1])}}
z = sqlite3.connect(":memory:"); z.execute("CREATE TABLE lectii (id INTEGER PRIMARY KEY, cauza TEXT, m REAL, s REAL, a REAL, c REAL, f REAL)"); am = lambda: hashlib.sha256(repr(z.execute("SELECT * FROM lectii ORDER BY id").fetchall()).encode()).hexdigest()[:16]
pr = lambda: hashlib.sha256(repr(c.execute("SELECT COUNT(*), SUM(valoare), SUM(scris_la) FROM acad_prognoze WHERE ts >= ?", (ACUM - 2 * ZI,)).fetchone()).encode()).hexdigest()[:16]; p0 = pr(); ins = []
for _ in range(2): n0 = z.total_changes; z.executemany("INSERT OR IGNORE INTO lectii VALUES (?,?,?,?,?,?,?)", [(k, *v) for k, v in lect.items()]); ins.append((z.total_changes - n0, am()))
o["H21"]["idempotent"] = {"prima": ins[0][0], "a_doua": ins[1][0], "aceeasi_amprenta": ins[0][1] == ins[1][1], "prognoze_neschimbate": p0 == pr()}
# curba de învățare: cel mai bun candidat activ față de martor, aceeași bară, pe zile
q = """SELECT m.ts / 86400000, substr(m.analyst_id, instr(m.analyst_id,'-') + 1), AVG(m.valoare - k.valoare), COUNT(*) FROM acad_scor m JOIN acad_scor k ON k.analyst_id = m.analyst_id AND k.h = m.h AND k.ts = m.ts AND k.model = 'ctl'
 WHERE m.h = 6 AND m.stare = 'complete' AND k.stare = 'complete' AND m.model NOT IN ('ctl', 'ctl-prev') GROUP BY 1, 2"""
cv = defaultdict(dict)
for d, r, v, n in c.execute(q): cv[r][time.strftime("%m-%d", time.gmtime(d * 86400))] = round(v, 4)
o["H21"]["avans_fata_de_martor_pe_zi"] = {}
for r, v in sorted(cv.items()): y = np.array([v[k] for k in sorted(v)]); m = len(y) // 2; o["H21"]["avans_fata_de_martor_pe_zi"][r] = {"zile": len(y), "prima_jumatate": round(float(y[:m].mean()), 4) if m else None, "a_doua_jumatate": round(float(y[m:].mean()), 4), "zile_peste_martor": int((y > 0).sum())}
# H22 — timpii măsurați de motor
b = c.execute("SELECT durata_ms, intarziere_ms, n_prognoze, antrenat FROM acad_bare WHERE scris_la >= ? AND durata_ms IS NOT NULL", (ACUM - 3 * ZI,)).fetchall(); qq = lambda v: [round(float(x), 1) for x in np.quantile(v, [.5, .95, .99, 1])] if len(v) else None
o["profil"]["academie_72h"] = {"bare": len(b), "durata_ms_p50_95_99_max": qq([x[0] for x in b]), "intarziere_ms": qq([x[1] for x in b if x[1] is not None]), "prognoze_pe_secunda": round(sum(x[2] or 0 for x in b) / max(1e-9, sum(x[0] for x in b) / 1000), 1), "bare_cu_antrenare": sum(bool(x[3]) for x in b)}
pf = defaultdict(lambda: [0, 0.0, 0, 0.0, []])
for ps, n, er, p95, mx, tot in c.execute("SELECT pas, n, erori, p95_ms, max_ms, total_ms FROM performanta WHERE scris_la >= ? OR scris_la >= ?", (ACUM - ZI, ACUM / 1000 - 86400) if False else (ACUM - ZI, 9e18)):
    x = pf[ps]; x[0] += n or 0; x[1] += tot or 0; x[2] += er or 0; x[3] = max(x[3], mx or 0); x[4].append(p95 or 0)
o["profil"]["motor_24h"] = {k: {"n": v[0], "total_min": round(v[1] / 60000, 1), "p95_median_ms": round(float(np.median(v[4])), 1), "max_ms": round(v[3], 1), "erori": v[2]} for k, v in sorted(pf.items(), key=lambda z: -z[1][1])}
s = c.execute("SELECT AVG(cpu_total), MAX(cpu_total), AVG(cpu_app), MIN(ram_liber_gb), MAX(ram_total_gb), AVG(gpu_util), MAX(vram_folosit_mb), MAX(vram_total_mb) FROM st_masuratori WHERE ts >= ?", (ACUM - ZI,)).fetchone(); o["profil"]["statie_24h"] = dict(zip("cpu_mediu cpu_max cpu_app_mediu ram_liber_min_gb ram_total_gb gpu_mediu vram_max_mb vram_total_mb".split(), [round(x, 1) if x is not None else None for x in s]))
o["profil"]["nuclee"] = os.cpu_count()
# H25 — registrul v3: diferența limită − imediat, pe aceleași ID-uri (fără nivelul absolut al niciunui protocol orb)
try:
    rg = sqlite3.connect(r"file:D:/AITrading/date/registru_oportunitati.db?mode=ro", uri=True, timeout=20); col = [x[1] for x in rg.execute("PRAGMA table_info(ro_variante)")]; V = defaultdict(dict)
    for r in rg.execute("SELECT * FROM ro_variante"): r = dict(zip(col, r)); V[r["cheie"]][r["varianta"]] = r
    st = Counter((k, x["stare"]) for v in V.values() for k, x in v.items()); per = [v for v in V.values() if "imediat" in v and "limita" in v]; ok = [(v["imediat"], v["limita"]) for v in per if v["imediat"]["net_pb"] is not None and (v["limita"]["net_pb"] is not None)]
    um = [(a, b) for a, b in ok if b["ts_intrare"]]; ne = [(a, b) for a, b in ok if not b["ts_intrare"]]; md = lambda L: round(float(np.mean(L)), 2) if L else None
    op = dict((k, (s_, t_)) for k, s_, t_ in rg.execute("SELECT cheie, sens, ts_decizie FROM ro_oportunitati")); se = lambda a: op.get(a["cheie"], (0, 0))[0]
    o["H25"] = {"meta": dict(rg.execute("SELECT cheie, valoare FROM ro_meta").fetchall()), "stari": {f"{a}|{b}": n for (a, b), n in sorted(st.items())}, "perechi_cu_rezultat": len(ok), "umplute": len(um), "neumplute_fereastra_completa": len(ne), "diferenta_pe_oportunitate_pb": md([b["net_pb"] - a["net_pb"] for a, b in ok]), "diferenta_pe_umplere_pb": md([b["net_pb"] - a["net_pb"] for a, b in um]),
        "descompunere": {"economie_de_pret_si_alunecare_la_umplute_pb": md([se(a) * (a["pret_intrare"] / b["pret_intrare"] - 1) * 1e4 for a, b in um if a["pret_intrare"] and b["pret_intrare"]]), "miscare_ratata_la_neumplute_pb": md([a["net_pb"] for a, b in ne]), "selectie_adversa_imediat_umplute_minus_neumplute_pb": (round(md([a["net_pb"] for a, b in um]) - md([a["net_pb"] for a, b in ne]), 2) if um and ne else None)},
        "momente_distincte": len({op.get(a["cheie"], (0, 0))[1] for a, b in ok}), "gol_max_ms_p95": qq([b["gol_max_ms"] for a, b in ok if b["gol_max_ms"] is not None]), "marime_atinsa_lipsa": sum(b["marime_atinsa"] is None for a, b in um)}
    iv = sorted((b["ts_intrare"], b["ts_iesire"]) for a, b in um if b["ts_iesire"]); ev = sorted([(a, 1) for a, _ in iv] + [(b, -1) for _, b in iv]); k = m = 0
    for _, d in ev: k += d; m = max(m, k)
    o["H25"]["pozitii_simultane_max"] = m
except Exception as ex: o["H25"] = {"eroare": repr(ex)[:300]}
# H27 — al doilea calcul al filtrului: numpy, scris separat; se compară decizia pe ID, apoi totalul pe zi
def irls(Xm, y):
    Xm = np.column_stack([Xm, np.ones(len(Xm))]); w = np.zeros(Xm.shape[1]); L = np.eye(len(w)); L[-1, -1] = 0
    for _ in range(60):
        p = 1 / (1 + np.exp(-np.clip(Xm @ w, -30, 30))); g = Xm.T @ (p - y) + L @ w; Hs = (Xm * (p * (1 - p))[:, None]).T @ Xm + L + 1e-9 * np.eye(len(w)); d = np.linalg.solve(Hs, g); w = w - d
        if np.abs(d).max() < 1e-10: break
    return w
def al_doilea(R):
    X = np.array([[np.nan if v is None else v for v in q["x"]] for q in R], float); r = np.array([q["r"] for q in R]); disp = np.array([q["disp"] for q in R]); tt = np.array([q["t"] for q in R]); out = {}
    for D in np.unique(tt // ZI):
        an = disp < (D - 1) * ZI; ca = (disp < D * ZI) & (tt >= (D - 1) * ZI); te = tt // ZI == D
        if an.sum() < 200: continue
        with np.errstate(all="ignore"): m = np.nanmean(X[an], 0); s_ = np.nanstd(X[an], 0)
        lp = np.isnan(X[an]).any(0); f = lambda Z: np.column_stack([np.where(np.isnan(Z) | (s_ == 0), 0, np.clip((Z - m) / np.where(s_ == 0, 1, s_), -5, 5)), np.isnan(Z)[:, lp]])
        w = irls(f(X[an]), (r[an] > 0).astype(float)); sc = lambda Z: np.column_stack([f(Z), np.ones(len(Z))]) @ w; k = int((r[ca] > 0).sum()); S = sc(X[te])
        if ca.sum() >= 20 and 5 <= k <= ca.sum() - 5: v = irls(sc(X[ca])[:, None], (r[ca] > 0).astype(float)); S = S * v[0] + v[1]
        p = 1 / (1 + np.exp(-np.clip(S, -30, 30))); al = np.concatenate([r[an], r[ca]]); E = p * al[al > 0].mean() - (1 - p) * -al[al <= 0].mean()
        for i, e, pp in zip(np.flatnonzero(te), E, p): out[R[i]["id"]] = (bool(e > 0), float(pp), int(D), float(r[i]))
    return out
o["H27"] = {}
for k, R in (("exp01_secundara_avantaj_si_explorare", R1), ("exp02_oportunitati_m19", R2)):
    t = time.perf_counter(); B = al_doilea(R); dt = time.perf_counter() - t; L = {q["id"]: q for q in LOC[k]}; dif = [i for i in L if i not in B or B[i][0] != L[i]["ok"]]; z1, z2 = defaultdict(float), defaultdict(float)
    for i, q in L.items(): z1[q["t"] // ZI] += q["r"] * q["ok"]
    for v in B.values(): z2[v[2]] += v[3] * v[0]
    o["H27"][k] = {"id_uri": [len(L), len(B)], "decizii_diferite": len(dif), "dif_max_probabilitate": max((abs(B[i][1] - L[i]["p"]) for i in L if i in B), default=None), "dif_max_total_pe_zi": max((abs(z1[d] - z2[d]) for d in set(z1) | set(z2)), default=None), "durata_numpy_s": round(dt, 2)}
# H29 — poarta, citită din aplicația pornită
try:
    r = urllib.request.Request("http://127.0.0.1:8765/api/stare", headers={"X-Panou": "monitor"}); x = json.load(urllib.request.urlopen(r, timeout=60)).get("poarta_real") or {}; o["H29"] = {"citit_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "trecut": x.get("trecut"), "verificari": x.get("verificari"), "cat_mai_lipseste": x.get("cat_mai_lipseste")}
except Exception as ex: o["H29"] = {"eroare": repr(ex)[:200]}
o["durata_s"] = round(time.time() - T0, 1); json.dump(o, open(os.path.join(A, "etapa45.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str); print("ok")
