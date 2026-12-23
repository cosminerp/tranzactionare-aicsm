"""Mandatul de 30 h, H01 + H02 + H03 + H05 + H06. Rulează pe stație, în folderul laboratorului; sursa se deschide numai pentru citire.
Instantaneul SQLite e coerent (backup într-un pas, WAL inclus). Datele pe ID rămân local; rezultatul publicabil conține numai agregate."""
import csv, hashlib, json, math, os, sqlite3, statistics as S, sys, time
from collections import Counter, defaultdict
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(AICI, "cod")); SURSA = "D:/AITrading"
from pariuai_lab import selectie_m43_net as SN, contabilitate_finantare as CF
ZI, H = 86_400_000, 3_600_000; DST = os.path.join(AICI, "inst", "memorie.db"); os.makedirs(os.path.dirname(DST), exist_ok=True)
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""): h.update(b)
    return h.hexdigest()
def scrie(nume, x): json.dump(x, open(os.path.join(AICI, nume), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
if not os.path.exists(os.path.join(AICI, "moment.json")):
    s = sqlite3.connect(f"file:{SURSA}/date/memorie.db?mode=ro", uri=True, timeout=120); d = sqlite3.connect(DST); t0 = int(time.time() * 1000)
    s.backup(d, pages=-1); t1 = int(time.time() * 1000); s.close(); d.execute("PRAGMA journal_mode=DELETE"); d.commit(); d.close()
    scrie("moment.json", {"moment_ms": t0, "gata_ms": t1, "sha256": sha(DST)})
MOM = json.load(open(os.path.join(AICI, "moment.json"), encoding="utf-8")); ACUM = MOM["moment_ms"]
c = sqlite3.connect("file:" + DST.replace("\\", "/") + "?mode=ro&immutable=1", uri=True); c.execute("PRAGMA query_only=ON")
tab = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
# ---------------------------------------------------------------- H01
def js(p):
    try: return json.load(open(p, encoding="utf-8"))
    except Exception as e: return {"eroare": type(e).__name__}
sup = js(SURSA + "/date/supraveghetor.json"); fis = {}
for r, dd, ff in os.walk(SURSA + "/pariuai"):
    dd[:] = [x for x in dd if x != "__pycache__"]
    for f in ff:
        if f.endswith((".py", ".js", ".css", ".html")): p = os.path.join(r, f); fis[os.path.relpath(p, SURSA).replace("\\", "/")] = hashlib.sha256(open(p, "rb").read().replace(b"\r\n", b"\n")).hexdigest()[:16]
porn = c.execute("SELECT MAX(ts) FROM log WHERE msg LIKE '%porni%'").fetchone()[0]
pv = js(SURSA + "/date/plan_pv.json"); ro = js(SURSA + "/date/registru_oportunitati.json")
mediu = {"instantaneu": {**MOM, "quick_check": c.execute("PRAGMA quick_check").fetchone()[0], "octeti": os.path.getsize(DST)},
    "supraveghetor": {k: sup.get(k) for k in ("versiune_buna", "versiune_noua", "proba_pana_la")}, "amprente_instalate": fis,
    "ultima_scriere_piata": {"lumanare_1h": c.execute("SELECT MAX(ts) FROM candles").fetchone()[0], "lumanare_1m": c.execute("SELECT MAX(ts) FROM candles_1m").fetchone()[0], "capital_ts_s": c.execute("SELECT MAX(ts) FROM equity WHERE mode='simulare'").fetchone()[0]},
    "stari": {"plan_pv": {"instalat": os.path.exists(SURSA + "/pariuai/plan_pv.py"), "steag": os.path.exists(SURSA + "/PLAN_PV"), "colector_scrie_la": pv.get("calculat_la"), "momente": pv.get("momente"), "selectii_mature": pv.get("selectii_mature")},
              "registru_oportunitati": {"versiune": ro.get("versiune"), "calculat_la": ro.get("calculat_la"), "oportunitati": (ro.get("oportunitati") or [None])[0]}}}
scrie("mediu.json", mediu)
# ---------------------------------------------------------------- H02
eps = SN.colecteaza(c, ACUM); W = {"24h": (ACUM - ZI, ACUM), "precedentele_48h": (ACUM - 3 * ZI, ACUM - ZI), "72h": (ACUM - 3 * ZI, ACUM), "14zile": (ACUM - 14 * ZI, ACUM)}
X = defaultdict(list)
for tid, faza, sens, q, mj, px, sp, cost, ts in c.execute("SELECT trade_id, faza, sens, cantitate, mijloc, pret_executie, spread, cost_usd, ts FROM executii WHERE mod='simulare' AND trade_id IS NOT NULL AND ts <= ? ORDER BY ts, rowid", (ACUM,)): X[tid].append((faza, sens, q, mj, px, sp, cost, ts))
def expunere(v):
    ev = sorted([(e["t_intrare"], e["notional_C"] or 0) for e in v] + [(e["t_iesire"], -(e["notional_C"] or 0)) for e in v]); n = m = 0.0
    for _, x in ev: n += x; m = max(m, n)
    return round(m, 2)
def stat(v):
    el = [e for e in v if e["eligibil_lectie"]]; ne = [e for e in v if not e["eligibil_lectie"]]; p = [e["net"] for e in el if e["net"] > 0]; m = [e["net"] for e in el if e["net"] < 0]; r = [e["R_C"] for e in el if e["R_C"] is not None]
    cum = vf = dd = 0.0
    for e in sorted(el, key=lambda e: e["t_iesire"]): cum += e["net"]; vf = max(vf, cum); dd = max(dd, vf - cum)
    return {"inchise": len(v), "eligibile": len(el), "neeligibile": len(ne), "motive_neeligibile": dict(Counter(q.split(":")[0] for e in ne for q in e["probleme"])),
            "pozitive": len(p), "zero": len(el) - len(p) - len(m), "negative": len(m), "pct_pozitive": round(100 * len(p) / len(el), 1) if el else None,
            "castig_mediu": round(S.mean(p), 3) if p else None, "pierdere_medie": round(S.mean(m), 3) if m else None, "net_usd": round(math.fsum(e["net"] for e in el), 2),
            "R_total": round(math.fsum(r), 3) if r else None, "R_mediu": round(S.mean(r), 4) if r else None, "fara_risc_documentat": len(el) - len(r),
            "comisioane": round(math.fsum(e["comisioane"] or 0 for e in el), 2), "finantare": round(math.fsum(e["finantare"] or 0 for e in el), 2),
            "expunere_simultana_maxima_a_cohortei": expunere(el), "scadere_maxima_pe_inchideri": round(dd, 2), "cu_reduceri": sum(e["reduceri"] > 0 for e in el), "pe_clase": {k: [n, round(math.fsum(e["net"] for e in el if e["clasa"] == k), 2)] for k, n in Counter(e["clasa"] for e in el).items()}}
def coh(cheie): return {k: stat([e for e in eps if a <= e[cheie] < b]) for k, (a, b) in W.items()}
A = {e["id"]: e["net"] for e in eps if W["24h"][0] <= e["t_iesire"] < W["24h"][1]}; B = {e["id"]: e["net"] for e in eps if W["precedentele_48h"][0] <= e["t_iesire"] < W["precedentele_48h"][1]}; C_ = {e["id"]: e["net"] for e in eps if W["72h"][0] <= e["t_iesire"] < W["72h"][1]}
def dd_capital(a):
    v = [r[0] for r in c.execute("SELECT equity FROM equity WHERE mode='simulare' AND ts >= ? ORDER BY ts", (a // 1000,))]; m = v[0]; d = 0.0
    for x in v: m = max(m, x); d = max(d, (m - x) / m)
    return round(100 * d, 2)
martor = {"moment_ms": ACUM, "cohorta_inchidere": coh("t_iesire"), "cohorta_intrare_dintre_cele_inchise": coh("t_intrare"), "deschise_la_moment": c.execute("SELECT COUNT(*) FROM trades WHERE mode='simulare' AND exit_ts IS NULL").fetchone()[0],
    "scadere_maxima_capital_marcat_pct": {k: dd_capital(a) for k, (a, b) in W.items() if b == ACUM},
    "reconciliere_24_plus_48_egal_72": {"id_uri_identice": set(A) | set(B) == set(C_) and not set(A) & set(B), "aceleasi_valori": all((A.get(k, B.get(k)) == v) for k, v in C_.items()), "n": [len(A), len(B), len(C_)]}}
scrie("martor.json", martor)
# ---------------------------------------------------------------- H03: înainte / după pe ultima bară a Academiei
ub = c.execute("SELECT ts, n_analisti FROM acad_bare ORDER BY ts DESC LIMIT 1").fetchone() if "acad_bare" in tab else None
if ub:
    r = c.execute("SELECT desk, COUNT(*), SUM(m) FROM (SELECT desk, analyst_id, MAX(CASE WHEN model NOT IN ('ctl','ctl-prev') THEN 1 ELSE 0 END) m FROM acad_prognoze WHERE ts = ? GROUP BY analyst_id, desk) GROUP BY desk", (ub[0],)).fetchall()
    plan = [x[3] for x in c.execute("EXPLAIN QUERY PLAN SELECT desk, analyst_id, MAX(CASE WHEN model NOT IN ('ctl','ctl-prev') THEN 1 ELSE 0 END) FROM acad_prognoze WHERE ts = ? GROUP BY analyst_id, desk", (ub[0],))]
    t = time.perf_counter(); c.execute("SELECT desk, analyst_id, MAX(CASE WHEN model NOT IN ('ctl','ctl-prev') THEN 1 ELSE 0 END) FROM acad_prognoze WHERE ts = ? GROUP BY analyst_id, desk", (ub[0],)).fetchall(); dt = time.perf_counter() - t
    scrie("academie.json", {"ultima_bara": ub[0], "inainte": {"au_emis_declarat": ub[1], "cu_model_vechi": c.execute("SELECT COUNT(DISTINCT analyst_id) FROM acad_prognoze WHERE ts = ? AND model != 'ctl'", (ub[0],)).fetchone()[0]},
        "dupa": {"au_emis": sum(x[1] for x in r), "cu_model": sum(x[2] for x in r), "numai_martor": sum(x[1] - x[2] for x in r)}, "pe_birouri": {x[0]: [x[1], x[2]] for x in r}, "plan_interogare": plan, "ms": round(dt * 1000, 1)})
# ---------------------------------------------------------------- H05
leg = Counter(); pv_ = defaultdict(Counter)
for e in eps:
    it = c.execute("SELECT cheie, simbol, sens, bara_ts, versiune, ts FROM m15_intentii WHERE trade_id = ?", (e["id"],)).fetchall(); m43 = c.execute("SELECT cheie, simbol, sens_folosit, ts_decizie, bara_ts FROM m43_legatura WHERE trade_id = ?", (e["id"],)).fetchall()
    ver = it[0][4] if len(it) == 1 else "fără intenție unică"
    if len(it) > 1 or len(m43) > 1: st = "ambiguă"
    elif not it: st = "absentă"
    elif m43 and m43[0][0] == it[0][0] and m43[0][1] == e["simbol"] and m43[0][2] == e["sens"] and c.execute("SELECT 1 FROM m19_decizii WHERE bara_ts=? AND simbol=? AND ts=? AND ts<=?", (m43[0][4], e["simbol"], m43[0][3], e["t_intrare"])).fetchone(): st = "exactă"
    elif c.execute("SELECT 1 FROM m19_decizii WHERE bara_ts=? AND simbol=? AND ts<=? LIMIT 1", (it[0][3], e["simbol"], e["t_intrare"])).fetchone(): st = "reconstruită"
    else: st = "absentă"
    leg[st] += 1; pv_[str(ver)][st] += 1; e["leg"] = st
viit = c.execute("SELECT COUNT(*) FROM m43_legatura l JOIN trades t ON t.id = l.trade_id WHERE l.ts_decizie > t.entry_ts").fetchone()[0]
scrie("legaturi.json", {"episoade": len(eps), "total": dict(leg), "pe_versiuni_intentie": {k: dict(v) for k, v in pv_.items()}, "legaturi_din_viitor": viit, "regula": "o legătură absentă sau ambiguă exclude atribuirea; reconstruitele se raportează separat"})
# ---------------------------------------------------------------- H06: netul refăcut din execuții (flux de numerar) și descompunerea
tot = Counter(); dif_brut = []; dif_com = []; dif_fin = []; fm = 0
with open(os.path.join(AICI, "reconciliere_LOCAL.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow("id net_registru brut_registru brut_din_executii dif_brut comisioane comision_din_tarif_5pb dif_comision finantare_registru finantare_refacuta miscare_mijloc spread alunecare fara_mijloc".split())
    for e in eps:
        if not e["eligibil_lectie"]: continue
        xr = X[e["id"]]; brut = -math.fsum(s * q * px for _, s, q, _, px, *_ in xr); nomi = math.fsum(q * px for _, _, q, _, px, *_ in xr); com = -nomi * 5e-4
        fara = [x for x in xr if not x[3]]; ex = math.fsum(s * q * (px - mj) for _, s, q, mj, px, *_ in xr if mj); spr = math.fsum(q * mj * (sp or 0) / 2 for _, s, q, mj, px, sp, *_ in xr if mj)
        un = {}; fr = 0.0
        if SN.finantare_aplicabila(e["simbol"]):
            for i, x in enumerate(xr):                                        # cantitatea curentă pe subintervale dintre execuții
                poz = math.fsum(y[1] * y[2] for y in xr[:i + 1]); a = x[7]; b = xr[i + 1][7] if i + 1 < len(xr) else e["t_iesire"]
                for L, frac in CF.segmente(a, b):
                    k = (e["simbol"], L)
                    if k not in un: un[k] = (c.execute("SELECT rate FROM funding WHERE symbol=? AND ts=?", k).fetchone() or [None])[0], (c.execute("SELECT o FROM candles WHERE symbol=? AND ts=?", k).fetchone() or [None])[0]
                    rt, o = un[k]
                    if rt is not None and o: fr += -poz * o * rt * frac
        db, dc, df = brut - e["brut"], com - e["comisioane"], fr - e["finantare"]; dif_brut.append(abs(db)); dif_com.append(abs(dc)); dif_fin.append(abs(df)); mis = brut + ex
        w.writerow([e["id"], e["net"], e["brut"], brut, db, e["comisioane"], com, dc, e["finantare"], fr, mis, -spr, -(ex - spr), len(fara)])
        tot["n"] += 1; tot["fara_mijloc"] += bool(fara)
        for k, v in (("miscare_mijloc", mis), ("spread", -spr), ("alunecare_si_rest", -(ex - spr)), ("comisioane", e["comisioane"]), ("finantare", e["finantare"]), ("net", e["net"]), ("finantare_refacuta", fr)): tot[k] += v
q = lambda v, p: round(sorted(v)[min(len(v) - 1, int(p * len(v)))], 6)
scrie("reconciliere.json", {"episoade": tot.pop("n"), "cu_mijloc_lipsa": tot.pop("fara_mijloc"), "descompunere_usd": {k: round(v, 2) for k, v in tot.items()},
    "diferente_abs": {"brut": [q(dif_brut, .5), q(dif_brut, .99), round(max(dif_brut), 6)], "comision_fata_de_5pb": [q(dif_com, .5), q(dif_com, .99), round(max(dif_com), 6)], "finantare_refacuta_cu_pretul_orei": [q(dif_fin, .5), q(dif_fin, .99), round(max(dif_fin), 6)]}, "peste_un_cent_brut": sum(x > 0.01 for x in dif_brut)})
c.close(); scrie("baza30_rezultat.json", {"gata_ms": int(time.time() * 1000), "episoade": len(eps)})
