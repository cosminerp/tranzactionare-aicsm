"""Mandat 22.12 seara, punctul E (secțiunea 2): exportul colecteaza() + suprapune.py NESCHIMBAT, pe instantaneul imuabil, același moment UTC.
Exportul pe episoade rămâne local. Ieșirea publicabilă: acoperirea, reconcilierea cu totalurile M43 și grupele cu n ≥ 10 (restul numărate).
Verificare retrospectivă pe pozițiile ALESE; ferestrele se suprapun și nu se adună; niciun prag nu se schimbă pe baza ei."""
import json, math, os, sqlite3, subprocess, sys
from collections import Counter, defaultdict
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(AICI, "cod"))
from pariuai_r07net import selectie_m43_net as SN
DB = os.path.join(AICI, "inst_final", "instantaneu.db"); ACUM = 1797916122554; EXP = os.path.join(AICI, "suprapune_episoade_LOCAL.json"); H = 3600000
c = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro&immutable=1", uri=True)
TAB = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
INV = {}
for t, col in (("m15_intentii", "ts"), ("m23_enet", "ts"), ("m43_legatura", "ts_decizie"), ("m19_decizii", "ts")):
    INV[t] = list(c.execute(f"SELECT COUNT(*), MIN({col}), MAX({col}) FROM {t}").fetchone()) if t in TAB else "LIPSEȘTE"
E = SN.colecteaza(c, ACUM); c.close()
CAMP = ("id", "simbol", "sens", "clasa", "t_intrare", "t_iesire", "eligibil_lectie", "pb_C", "R_C")
L = [{k: e.get(k) for k in CAMP} for e in E]
json.dump(L, open(EXP, "w", encoding="utf-8"), ensure_ascii=False)
S = os.path.join(AICI, "suprapune.py"); env = [sys.executable, "-X", "utf8", "-I", "-B", S]
t = subprocess.run(env + ["--test"], capture_output=True, text=True, encoding="utf-8")
r = subprocess.run(env + [DB, EXP, str(ACUM)], capture_output=True, text=True, encoding="utf-8")
out = {"moment_utc_ms": ACUM, "inventar_tabele": INV, "test_sintetic": t.stdout.strip() or t.stderr[-300:], "cod_iesire": r.returncode}
if r.returncode: out["eroare"] = r.stderr.strip().splitlines()[-1][:300] if r.stderr.strip() else "?"
else:
    a = json.loads(r.stdout); json.dump(a, open(os.path.join(AICI, "suprapune_complet_LOCAL.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    out["acoperire"] = a["acoperire"]; out["randuri"] = a["randuri"]; out["campuri_intersectie"] = a["campuri_intersectie"]
    out["grupe"] = [g for g in a["grupe"] if g["n"] >= 10]; mici = [g for g in a["grupe"] if g["n"] < 10]
    out["grupe_sub_10_omise"] = {"grupe": len(mici)}
    # reconcilierea: suma pe grupele „toate” (fereastra „toate”) = subsetul M43 cu intenție unică, calculat separat
    ok = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
    el = [e for e in L if e["eligibil_lectie"] == 1 and ok(e["pb_C"]) and ok(e["R_C"])]
    T = [g for g in a["grupe"] if g["cheie"][0] == "toate" and g["cheie"][3] == "toate"]
    n = sum(g["n"] for g in T)
    def med(k): return round(sum(e[k] for e in el) / len(el), 4) if el else None
    out["reconciliere_M43"] = {"colectate": len(L), "eligibile_cu_unitati": len(el), "net_mediu_pb_M43": med("pb_C"), "R_mediu_M43": med("R_C"), "incluse_in_suprapunere": n,
        "net_mediu_pb_suprapunere": round(sum(g["n"] * g["net_mediu_pb"] for g in T) / n, 4) if n else None, "R_mediu_suprapunere": round(sum(g["n"] * g["medie_R_individual"] for g in T) / n, 5) if n else None,
        "fara_R_documentat": sum(1 for e in L if e["eligibil_lectie"] == 1 and not ok(e["R_C"])), "neeligibile": sum(1 for e in L if e["eligibil_lectie"] != 1)}
    # pe toate clasele și versiunile împreună: medii ponderate cu n, pe fiecare dimensiune
    P = defaultdict(lambda: [0, 0.0, 0.0, 0.0])
    for g in a["grupe"]:
        w, cl, v, tip, *x = g["cheie"]
        if tip in ("toate", "intersectie"): continue
        q = P[(w, tip, str(x[0]))]; q[0] += g["n"]; q[1] += g["n"] * g["net_mediu_pb"]; q[2] += g["n"] * g["medie_R_individual"]; q[3] += g["n"] * g["pct_net_pozitiv"]
    out["pe_dimensiuni"] = {f"{w}|{tip}|{x}": {"n": q[0], "net_mediu_pb": round(q[1] / q[0], 2), "R_mediu": round(q[2] / q[0], 4), "pct_net_pozitiv": round(q[3] / q[0], 1)} for (w, tip, x), q in sorted(P.items())}
# Extensie, raportată SEPARAT de suprapune.py: m43_legatura există abia din 21.12 seara. Pentru rest, legătura RECONSTRUITĂ = ultimul rând m19
# pentru aceeași bară și piață cu ora ≤ intrarea (cronologia dovedită la auditul din 22.12). Nu înlocuiește legătura exactă.
if not r.returncode:
    c = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro&immutable=1", uri=True); G = defaultdict(list); far = Counter()
    for e in el:
        it = c.execute("SELECT simbol, sens, bara_ts FROM m15_intentii WHERE trade_id = ?", (e["id"],)).fetchall()
        if len(it) != 1 or it[0][0] != e["simbol"] or it[0][1] != e["sens"]: far["fara_intentie_unica"] += 1; continue
        m = c.execute("SELECT e_long_pb, e_short_pb FROM m19_decizii WHERE simbol = ? AND bara_ts = ? AND ts <= ? ORDER BY ts DESC LIMIT 1", (e["simbol"], it[0][2], e["t_intrare"])).fetchone()
        if not m or not all(map(ok, m)): far["fara_m19_inainte_de_intrare"] += 1; continue
        a_, z_ = m; d = e["sens"]; sc = a_ if d == 1 else z_
        sens = "egalitate" if a_ == z_ else "acord" if (a_ - z_) * d > 0 else "opus"; semn = "pozitiv" if sc > 0 else "negativ" if sc < 0 else "zero"
        for k in (("sens", sens), ("scor", semn), ("sens_si_scor", sens + "/" + semn), ("toate", "")): G[k].append((e["pb_C"], e["R_C"], sc, e["t_iesire"] // 86400000))
    c.close()
    out["extensie_legatura_reconstruita"] = {"excluse": dict(far), "grupe": {"|".join(k): {"n": len(v), "zile": len({x[3] for x in v}), "scor_mediu_pb": round(sum(x[2] for x in v) / len(v), 2),
        "net_mediu_pb": round(sum(x[0] for x in v) / len(v), 2), "R_mediu": round(sum(x[1] for x in v) / len(v), 4), "pct_net_pozitiv": round(100 * sum(x[0] > 0 for x in v) / len(v), 1)} for k, v in sorted(G.items()) if len(v) >= 10}}
json.dump(out, open(os.path.join(AICI, "suprapune_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
