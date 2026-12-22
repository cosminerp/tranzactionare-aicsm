"""Mandat R07/Net §3 / rev. 2 programul 3 — pe un INSTANTANEU NOU (SQLite backup dintr-o conexiune read-only, un singur pas) în copia
izolată: B la risc egal (reper proporțional + 200 selecții aleatoare potrivite), cu și fără grupul intrărilor ≥ 500 USD noțional
inițial; diferența G − rest controlată pentru zi, activ, versiune și volatilitate (terțila distanței stopului din intenție) —
DIAGNOSTIC, nu prag. Nu scrie în D:\\AITrading; ieșire = agregate."""
import collections, hashlib, json, math, os, random, sqlite3, statistics, sys, time
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(AICI, "cod"))
from pariuai_r07net import selectie_m43_net as SN
sys.path.insert(0, AICI)
import statistici as ST                                       # audit 22.12: rang mediu, None când nu e evaluabil
DIR = os.path.join(AICI, "inst2"); os.makedirs(DIR, exist_ok=True); dst = os.path.join(DIR, "instantaneu.db"); ZI = 86_400_000
for x in (dst, dst + "-wal", dst + "-shm", dst + "-journal"):
    if os.path.exists(x): os.remove(x)
rap = {"metoda": "backup SQLite dintr-o conexiune read-only, un singur pas; analiza pe copia imuabilă"}
src = sqlite3.connect("file:D:/AITrading/date/memorie.db?mode=ro", uri=True, timeout=60); d = sqlite3.connect(dst)
t_in = int(time.time() * 1000); src.backup(d, pages=-1); t_out = int(time.time() * 1000); src.close()
d.execute("PRAGMA journal_mode=DELETE"); d.commit(); d.close()
h = hashlib.sha256()
with open(dst, "rb") as f:
    for b in iter(lambda: f.read(1 << 22), b""): h.update(b)
rap["instantaneu"] = {"ora_utc_ms": [t_in, t_out], "sha256_prefix": h.hexdigest()[:16]}
c = sqlite3.connect("file:" + dst.replace("\\", "/") + "?mode=ro&immutable=1", uri=True); c.execute("PRAGMA query_only=ON")
rap["instantaneu"]["quick_check"] = c.execute("PRAGMA quick_check").fetchone()[0]
ACUM = t_in
eps = SN.colecteaza(c, ACUM)
ver = {int(t): v for t, v in c.execute("SELECT trade_id, versiune FROM m15_intentii WHERE trade_id IS NOT NULL")}
dist = {int(t): (r / n if n else None) for t, r, n in c.execute("SELECT trade_id, risc_usd, notional FROM m15_intentii WHERE trade_id IS NOT NULL")}
E = [e for e in eps if e["eligibil_lectie"] and e["R_C"] is not None and e["notional_C"]]
rap["episoade"] = {"inchise": len(eps), "eligibile_cu_risc": len(E)}
dd = sorted(x for x in (dist.get(e["id"]) for e in E) if x); q1, q2 = dd[len(dd) // 3], dd[2 * len(dd) // 3]
def vol(e):
    x = dist.get(e["id"]); return None if x is None else (0 if x <= q1 else 1 if x <= q2 else 2)
G = lambda e: e["notional_C"] >= 500.0
accB = lambda e: e["est_vechi"] is None or e["est_vechi"] >= -15.0
def selectie(sub):
    if not sub: return {"episoade": 0}
    kb = [e for e in sub if accB(e)]; sA = math.fsum(e["R_C"] for e in sub); sB = math.fsum(e["R_C"] for e in kb); prop = sA * len(kb) / len(sub)
    gr = collections.defaultdict(list)
    for e in sub: gr[(e["t_intrare"] // ZI, e["sens"], vol(e))].append(e)
    nb = collections.Counter((e["t_intrare"] // ZI, e["sens"], vol(e)) for e in kb); al = []
    for s in range(200):
        rnd = random.Random(20261222 + s); al.append(math.fsum(e["R_C"] for k, n in nb.items() for e in rnd.sample(gr[k], n)))
    al.sort(); evit = -math.fsum(e["R_C"] for e in sub if not accB(e) and e["R_C"] < 0); rat = math.fsum(e["R_C"] for e in sub if not accB(e) and e["R_C"] > 0)
    return {"episoade": len(sub), "B_pastrate": len(kb), "A_R": round(sA, 2), "B_R": round(sB, 2), "proportional_R": round(prop, 2), "B_minus_proportional_R": round(sB - prop, 2),
            "aleator_200": {"mediana_R": round(statistics.median(al), 2), "p2_5": round(al[4], 2), "p97_5": round(al[194], 2), "B_percentila": (lambda p_: None if p_ is None else round(p_, 1))(ST.percentila_rang(al, sB, len(kb))),
                            "neevaluabil": ST.motiv_neevaluabil(al, len(kb))},
            "pierderi_evitate_R": round(evit, 2), "castiguri_ratate_R": round(rat, 2),
            "USD_la_100_pe_intrare": {"A": round(100 * sA, 2), "B": round(100 * sB, 2), "proportional": round(100 * prop, 2), "pierdere_evitata": round(100 * evit, 2), "profit_ratat": round(100 * rat, 2)},
            "USD_efectiv_net": {"A": round(math.fsum(e["net"] for e in sub), 2), "B": round(math.fsum(e["net"] for e in kb), 2)}}
def ferestre(sub):
    return {"toate": sub, "ultimele_24h": [e for e in sub if e["t_intrare"] >= ACUM - ZI], "48h_anterioare": [e for e in sub if ACUM - 3 * ZI <= e["t_intrare"] < ACUM - ZI],
            "restul": [e for e in sub if e["t_intrare"] < ACUM - 3 * ZI]}
rap["B_risc_egal"] = {nume: {"cu_grupul_500": selectie(v), "fara_grupul_500": selectie([e for e in v if not G(e)]), "numai_grupul_500": selectie([e for e in v if G(e)])}
                      for nume, v in ferestre(E).items()}
def descr(v):
    return {"n": len(v), "suma_R": round(math.fsum(e["R_C"] for e in v), 2), "medie_R": round(statistics.mean(e["R_C"] for e in v), 4) if v else None,
            "medie_pb_C": round(statistics.mean(e["pb_C"] for e in v), 2) if v else None, "net_USD": round(math.fsum(e["net"] for e in v), 2),
            "noțional_median": round(statistics.median(e["notional_C"] for e in v), 1) if v else None,
            "pondere_B_pastrate_pct": round(100 * sum(accB(e) for e in v) / len(v), 1) if v else None}
rap["grupuri"] = {"G_ge_500": descr([e for e in E if G(e)]), "rest_lt_500": descr([e for e in E if not G(e)])}
def controlat(cheie, metrica="R_C", boot=1000):
    def celule(lista):
        gr = collections.defaultdict(lambda: ([], []))
        for e in lista:
            k = cheie(e)
            if k is not None: gr[k][0 if G(e) else 1].append(e)
        return [(a, b) for a, b in gr.values() if a and b]
    def estim(cel):
        num = den = 0.0
        for a, b in cel:
            w = 1.0 / (1.0 / len(a) + 1.0 / len(b)); num += w * (statistics.mean(x[metrica] for x in a) - statistics.mean(x[metrica] for x in b)); den += w
        return num / den if den else None
    cel = celule(E); est = estim(cel)
    pe_zi = collections.defaultdict(list)
    for e in E: pe_zi[e["t_intrare"] // ZI].append(e)
    zile = sorted(pe_zi); bs = []
    for s in range(boot):
        rnd = random.Random(7 + s); v = estim(celule([e for z in (rnd.choice(zile) for _ in zile) for e in pe_zi[z]]))
        if v is not None: bs.append(v)
    bs.sort()
    return {"diferenta_G_minus_rest": None if est is None else round(est, 4), "IC95_blocuri_zile": [round(bs[int(0.025 * len(bs))], 4), round(bs[int(0.975 * len(bs)) - 1], 4)] if len(bs) > 40 else None,
            "celule_comparabile": len(cel), "G_in_celule": sum(len(a) for a, _ in cel), "rest_in_celule": sum(len(b) for _, b in cel), "zile": len(zile)}
chei = {"necontrolat": lambda e: 0, "zi": lambda e: e["t_intrare"] // ZI, "activ": lambda e: e["simbol"], "versiune": lambda e: ver.get(e["id"]),
        "volatilitate": lambda e: vol(e), "zi_activ_versiune_volatilitate": lambda e: None if vol(e) is None else (e["t_intrare"] // ZI, e["simbol"], ver.get(e["id"]), vol(e)),
        "zi_versiune_volatilitate": lambda e: None if vol(e) is None else (e["t_intrare"] // ZI, ver.get(e["id"]), vol(e))}
rap["diagnostic_G_vs_rest"] = {"R": {k: controlat(f) for k, f in chei.items()}, "pb_C": {k: controlat(f, "pb_C", 500) for k, f in chei.items() if k in ("necontrolat", "zi_activ_versiune_volatilitate", "zi_versiune_volatilitate")}}
rap["nota"] = "diagnostic, nu prag; ponderi = media armonică a celulelor; IC prin reeșantionarea zilelor; volatilitatea = terțila riscului/noționalului din intenție (distanța stopului); nicio regulă nouă nu se adoptă din acest rezultat"
c.close()
json.dump(rap, open(os.path.join(AICI, "grup500_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
