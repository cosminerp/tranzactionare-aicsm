"""Eșantionul fix A / B (protocol.json). Scrie <lot>_orb.txt (numai numărul și titlul) și <lot>_ascuns.json (restul).
Rulare: python3 esantion.py A   (B numai după înghețarea codului)"""
import json, random, re, sqlite3, sys
from collections import defaultdict
DB = "/home/claude/orch/date/extras.db"; L = "/home/claude/orch/stiri/lucru/"
CUT = 1798070400000  # 2026-12-24 00:00 UTC
norm = lambda t: re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()

def alege(rows, n, rnd, luate):
    top = defaultdict(int)
    for r in rows: top[r["source"]] += 1
    mari = set(sorted(top, key=lambda s: (-top[s], s))[:8])
    st = defaultdict(list)
    for r in sorted(rows, key=lambda r: r["id"]):
        s = 0 if r["sentiment"] is None else (r["sentiment"] > 0) - (r["sentiment"] < 0)
        r["strat"] = f"{s}|{r['source'] if r['source'] in mari else 'restul'}"
        st[r["strat"]].append(r)
    marime = {k: len(v) for k, v in st.items()}
    for v in st.values(): rnd.shuffle(v)
    out = []
    while len(out) < n and any(st.values()):
        for k in sorted(st):
            while st[k]:
                r = st[k].pop()
                if norm(r["title"]) in luate: continue
                luate.add(norm(r["title"])); r["pop_strat"] = marime[k]; out.append(r); break
            if len(out) >= n: break
    return out

def main(lot):
    c = sqlite3.connect(f"file:{DB}?mode=ro&immutable=1", uri=True); c.row_factory = sqlite3.Row
    leg = [dict(r) for r in c.execute("SELECT * FROM news WHERE avail_ts=received_ts AND received_ts<?", (CUT,))]
    nel = [dict(r) for r in c.execute("SELECT id, sursa AS source, titlu AS title, ts, first_seen AS received_ts, '' AS symbols, NULL AS sentiment "
                                      "FROM stiri_vazute WHERE legata=0 AND first_seen<?", (CUT,))]
    luate = set()
    if lot == "B": luate = {norm(r["title"]) for r in json.load(open(L + "A_ascuns.json"))}
    rnd = random.Random({"A": 20261224, "B": 20261225}[lot])
    es = alege(leg, 240, rnd, luate) + alege(nel, 40, rnd, luate)
    rnd.shuffle(es)
    json.dump(es, open(L + lot + "_ascuns.json", "w"))
    with open(L + lot + "_orb.txt", "w") as f:
        for i, r in enumerate(es): f.write(f"{i}\t{r['title']}\n")
    print(lot, len(es), "legate în bază", len(leg), "nelegate", len(nel))
main(sys.argv[1])
