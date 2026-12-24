"""Noutate / reciclare pe lotul A (legate). python3 noutate.py candidati | compara"""
import json, re, sqlite3, sys, os, tempfile, math
from collections import Counter, defaultdict
os.environ.setdefault("PARIUAI_DATA", tempfile.mkdtemp()); sys.path.insert(0, "/home/claude/orch/stiri/copie")
L = "/home/claude/orch/stiri/lucru/"; H = 3_600_000
c = sqlite3.connect("file:/home/claude/orch/date/extras.db?mode=ro&immutable=1", uri=True)
N = c.execute("SELECT id,avail_ts,title,symbols FROM news WHERE avail_ts<1798070400000 AND avail_ts>1796500000000 ORDER BY avail_ts,id").fetchall()
es = json.load(open(L + "A_ascuns.json")); poz = {r[0]: i for i, r in enumerate(N)}
if sys.argv[1] == "candidati":
    ST = set("the a an of to in on for and as is are at by with its it from after s us".split())
    W = [set(re.findall(r"[a-z0-9]+", r[2].lower().replace("’", "'"))) - ST for r in N]
    df = Counter(w for s in W for w in s); idf = {w: math.log(len(N) / n) for w, n in df.items()}
    nr = [math.sqrt(sum(idf[w] ** 2 for w in s)) or 1 for s in W]; out = {}
    with open(L + "nout_orb.txt", "w") as f:
        for i, r in enumerate(es):
            if not r["symbols"] or r["id"] not in poz: continue
            q = poz[r["id"]]; cd = []; j = q - 1
            while j >= 0 and N[q][1] - N[j][1] <= 72 * H:
                s = sum(idf[w] ** 2 for w in W[q] & W[j]) / nr[q] / nr[j]
                if s >= .22: cd.append((s, j))
                j -= 1
            cd = sorted(cd, reverse=True)[:3]; out[i] = [N[j][0] for _, j in cd]
            if cd: f.write(f"{i}\t{r['title'][:140]}\n" + "".join(f"     {k+1}) {N[j][2][:125]}\n" for k, (_, j) in enumerate(cd)))
    json.dump(out, open(L + "nout_cand.json", "w")); print(len(out), sum(bool(v) for v in out.values()))
else:
    from pariuai.stiri_poveste import povesti
    from pariuai.stiri_masura import duplicate
    pov = povesti([r[0] for r in N], [r[1] for r in N], [r[2] for r in N], [r[3] or "" for r in N]); dup = duplicate([r[2] for r in N], [r[1] for r in N])
    cand = json.load(open(L + "nout_cand.json")); R = {int(x) for x in open(L + "nout_et.txt").read().split()}
    res = {"n": len(cand), "reciclate_eticheta": len(R)}
    for nume, f in (("poveste_24h", lambda q: pov[q] != N[q][0]), ("jaccard_085", lambda q: bool(dup[q]))):
        a = {int(i) for i in cand if f(poz[es[int(i)]["id"]])}; tp = len(a & R)
        res[nume] = dict(marcate=len(a), corecte=tp, precizie=round(tp / len(a), 3) if a else None, acoperire=round(tp / len(R), 3))
        if nume == "poveste_24h":
            far = lambda i: min((N[poz[es[i]["id"]]][1] - N[poz[x]][1]) / H for x in cand[str(i)]) if cand[str(i)] else 0
            res["ratate_mai_vechi_de_24h"] = sum(far(i) > 24 for i in R - a); res["marcate_gresit"] = [es[i]["title"][:110] for i in sorted(a - R)][:12]
    res["toata_baza_live_pct_reciclate_dupa_aplicatie"] = round(100 * sum(p != r[0] for p, r in zip(pov, N)) / len(N), 1)
    json.dump(res, open("/home/claude/orch/stiri/livrare/noutate.json", "w"), ensure_ascii=False, indent=1); print(json.dumps(res, ensure_ascii=False, indent=1))
