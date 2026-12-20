"""TAI-SCALP-02 sesiunea 4 — comparația piețelor: cost dus-întors față de mișcarea obișnuită; regulile pe fiecare piață.
Numai citire + date publice. Specificația: cercetare/scalp/preinregistrare_7.json."""
import glob, json, math, os, sqlite3, sys, time, urllib.request
from collections import defaultdict
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AICI)
import scalp_reguli as R
import studiu_reguli as S
utc = S.utc; ACUM = int(time.time()); NOU = utc(2026, 12, 20)
PM = S.PER_MIN + [("final", utc(2026, 12, 18), NOU), ("nou", NOU, ACUM + 86400)]
ZI_DIR = os.environ.get("SCALP_ZI", "D:/AITrading/date/scalp/zi")
out = {"pornit": time.time(), "note": [], "kraken": {}, "alte": {}, "R19": {}}
def salveaza(): json.dump(out, open(os.path.join(AICI, "studiu_piete_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False)
def med(v, q=0.5):
    v = sorted(v); return v[min(len(v) - 1, int(q * len(v)))] if v else None

def l1():
    sp = defaultdict(list); r19 = defaultdict(lambda: [0, 0, 0.0, 0])        # n, corecte, suma mișcării în sensul dezechilibrului, zero
    for f in sorted(glob.glob(os.path.join(ZI_DIR, "*.db"))):
        try:
            c = sqlite3.connect("file:" + f.replace("\\", "/") + "?mode=ro", uri=True, timeout=10)
            rows = c.execute("SELECT simbol, sec, bid, ask, bid_cant, ask_cant FROM l1 WHERE bid > 0 AND ask >= bid ORDER BY simbol, sec").fetchall(); c.close()
        except Exception as e:
            out["note"].append(f"{os.path.basename(f)}: {repr(e)[:100]}"); continue
        i = 0; n = len(rows)
        while i < n:
            j = i
            while j < n and rows[j][0] == rows[i][0]: j += 1
            s = rows[i][0]; seg = rows[i:j]; k = 0
            for a in range(len(seg)):
                _, sec, bid, ask, bc, ac = seg[a]; mij = (bid + ask) / 2
                sp[s].append((ask - bid) / mij * 1e4)
                if a % 30 or not bc or not ac: continue                      # o probă la ~30 de rânduri, ca să nu se suprapună prea mult
                im = (bc - ac) / (bc + ac)
                if abs(im) < 0.5: continue
                if k <= a: k = a + 1
                while k < len(seg) and seg[k][1] < sec + 60: k += 1
                if k >= len(seg) or seg[k][1] > sec + 90: continue
                m2 = (seg[k][2] + seg[k][3]) / 2; d = 1 if im > 0 else -1; g = d * (m2 - mij) / mij * 1e4
                x = r19[s]
                if g == 0: x[3] += 1
                else: x[0] += 1; x[1] += g > 0; x[2] += g
            i = j
    return sp, r19

def miscari(b, pasi):
    o = {}
    for k in pasi:
        v = [abs(b.c[i + k] - b.c[i]) / b.c[i] * 1e4 for i in range(max(0, b.n - 7 * 1440), b.n - k, k) if b.c[i] > 0]
        o[k] = round(med(v), 1) if v else None
    return o

def yahoo(sim, pas_pret, comision_pb):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sim}?interval=5m&range=60d"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        j = json.loads(urllib.request.urlopen(req, timeout=40).read().decode())["chart"]["result"][0]; q = j["indicators"]["quote"][0]
        rr = [(t, o, h, l, c, v or 0) for t, o, h, l, c, v in zip(j["timestamp"], q["open"], q["high"], q["low"], q["close"], q["volume"]) if None not in (o, h, l, c) and c > 0 and h >= l]
    except Exception as e:
        out["alte"][sim] = {"eroare": repr(e)[:150]}; return
    if len(rr) < 800: out["alte"][sim] = {"eroare": f"numai {len(rr)} bare"}; return
    b = R.Bare([int(r[0]) for r in rr], [float(r[1]) for r in rr], [float(r[2]) for r in rr], [float(r[3]) for r in rr], [float(r[4]) for r in rr], [float(r[5]) for r in rr], 300)
    pret = b.c[-1]; cost = round(2 * pas_pret / pret * 1e4 + comision_pb, 2)
    m = {}
    for k, nume in ((1, "5_min"), (6, "30_min")):
        v = [abs(b.c[i + k] - b.c[i]) / b.c[i] * 1e4 for i in range(0, b.n - k, k) if b.ts[i + k] - b.ts[i] <= k * 300 * 1.5]
        m[nume] = round(med(v), 1) if v else None
    t0, t1 = b.ts[0], b.ts[-1]; a = t0 + 0.60 * (t1 - t0); b_ = t0 + 0.85 * (t1 - t0)
    S.out["scari"].pop("x", None); S.masoara_scara("x", {sim: b}, [("dezvoltare", 0, a), ("evaluare", a, b_), ("final", b_, t1 + 1)], cost, cost)
    out["alte"][sim] = {"pret": pret, "bare": b.n, "cost_estimat_pb": cost, "miscare_mediana_pb": m, "raport_30_min_pe_cost": round(m["30_min"] / cost, 1) if m["30_min"] else None,
                        "zile": S.out["scari"]["x"]["zile"], "reguli": S.out["scari"]["x"]["reguli"]}

def main():
    sp, r19 = l1()
    pm = S.incarca("candles_1m", 60, ACUM + 86400)
    c = sqlite3.connect(f"file:{S.BAZA}?mode=ro", uri=True, timeout=10)
    for s, v in sp.items():
        if len(v) < 500: continue
        b = pm.get(s)
        if b is None:
            rr = c.execute("SELECT ts, o, h, l, c, v FROM candles_1m WHERE symbol = ? ORDER BY ts", (s,)).fetchall()
            rr = [r for r in rr if r[1] and r[2] and r[3] and r[4] and r[4] > 0 and r[2] >= r[3]]
            if len(rr) < 400: continue
            b = R.Bare([int(r[0] // 1000) for r in rr], [float(r[1]) for r in rr], [float(r[2]) for r in rr], [float(r[3]) for r in rr], [float(r[4]) for r in rr], [float(r[5] or 0) for r in rr], 60)
            pm[s] = b
        sm = med(v); m = miscari(b, (1, 5, 30)); cost = round(sm + 10, 2)
        out["kraken"][s] = {"cotatii": len(v), "spread_median_pb": round(sm, 2), "spread_p75_pb": round(med(v, 0.75), 2), "cost_la_piata_pb": cost, "cost_pe_limita_pb": 4.0,
                            "miscare_mediana_pb": {"1_min": m[1], "5_min": m[5], "30_min": m[30]}, "raport_30_min_pe_cost": round(m[30] / cost, 1) if m[30] else None}
    c.close(); salveaza()
    for s, x in r19.items():
        if x[0] >= 50:
            k = out["kraken"].get(s, {})
            out["R19"][s] = {"probe": x[0], "fara_miscare": x[3], "corecte_pct": round(100 * x[1] / x[0], 1), "miscare_medie_pb_in_sensul_dezechilibrului": round(x[2] / x[0], 2), "cost_la_piata_pb": k.get("cost_la_piata_pb")}
    tot = [sum(x[i] for x in r19.values()) for i in range(4)]
    if tot[0]: out["R19"]["_toate"] = {"probe": tot[0], "fara_miscare": tot[3], "corecte_pct": round(100 * tot[1] / tot[0], 1), "miscare_medie_pb_in_sensul_dezechilibrului": round(tot[2] / tot[0], 2)}
    salveaza()
    ieftine = sorted((k for k in out["kraken"] if k in pm), key=lambda k: out["kraken"][k]["cost_la_piata_pb"])[:5]
    for s in ieftine:
        cost = out["kraken"][s]["cost_la_piata_pb"]
        S.out["scari"].pop("x", None); S.masoara_scara("x", {s: pm[s]}, PM, cost, min(cost, 4.0 + out["kraken"][s]["spread_median_pb"] / 2 + 3))
        out["kraken"][s]["zile"] = S.out["scari"]["x"]["zile"]; out["kraken"][s]["reguli"] = S.out["scari"]["x"]["reguli"]
    salveaza(); del pm
    for sim, pas, com in (("NQ=F", 0.25, 0.2), ("ES=F", 0.25, 0.3), ("GC=F", 0.10, 0.25), ("CL=F", 0.01, 1.4), ("EURUSD=X", 0.00005, 0.6)):
        yahoo(sim, pas, com); salveaza()
    out["durata_s"] = round(time.time() - out["pornit"], 1); out["gata"] = True; salveaza()

if __name__ == "__main__":
    try: main()
    except Exception:
        import traceback; out["eroare"] = traceback.format_exc()[-1500:]; salveaza(); raise
