"""H23 — debitul cu 1, 2, 4, 6 lucrători (3 repetări, după încălzire); H24 — 30 de minute de sarcină cu întreruperi provocate.
Totul pe copii din folderul laboratorului; aplicația e doar ascultată prin /api/monitor/puls. Prioritate scăzută. Un singur scriitor.
Se oprește singur dacă observatorul întârzie, dacă memoria scade sub 8 GB sau dacă apare o eroare în aplicație."""
import hashlib, json, multiprocessing as mp, os, pickle, random, sqlite3, sys, threading, time, urllib.request
A = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, A); ZI = 86_400_000
def jos():
    if os.name == "nt":
        import ctypes; k = ctypes.windll.kernel32; k.GetCurrentProcess.restype = ctypes.c_void_p; k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x4000)          # sub normal
R = None
def initial():
    global R
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"): os.environ[v] = "1"
    jos(); n = json.load(open(os.path.join(A, "randuri_LOCAL.json"))); R = pickle.load(open(os.path.join(A, "randuri_LOCAL.pkl"), "rb"))[:n[0]]
def lucrare(k):
    """O unitate deterministă: filtrul reantrenat pe etichete permutate cu sămânța k, pe toate zilele. → (k, amprentă, exemple)."""
    import filtru30 as F
    rnd = random.Random(k); r = [q["r"] for q in R]; z = {}
    for i, q in enumerate(R): z.setdefault(q["t"] // ZI, []).append(i)
    ks = sorted(z); k2 = ks[:]; rnd.shuffle(k2); fl = [r[i] for d in k2 for i in z[d]]; y = r[:]
    for i, v in zip([i for d in ks for i in z[d]], fl): y[i] = v
    h = hashlib.sha256(); n = 0
    for D in ks:
        an = [i for i in range(len(R)) if R[i]["disp"] < (D - 1) * ZI]
        if len(an) < 200: continue
        m = F.Model([(R[i]["x"], y[i]) for i in an], []); n += len(an)
        for i in z[D]: h.update(f"{R[i]['id']}:{m.p(R[i]['x']):.12f};".encode())
    return k, h.hexdigest()[:16], n
def ucigas(k, steag):
    initial()
    if k % 17 == 3 and not os.path.exists(steag): open(steag, "w").close(); os._exit(9)          # lucrătorul moare o dată
    return lucrare(k)
def masoara(w, U):
    with mp.Pool(w, initial) as p:
        p.map(lucrare, range(w)); t = time.perf_counter(); v = p.map(lucrare, U, chunksize=1); dt = time.perf_counter() - t
    return dt, sum(x[2] for x in v), hashlib.sha256(repr(sorted(v)).encode()).hexdigest()[:16]
class Asculta(threading.Thread):
    def __init__(s): super().__init__(daemon=True); s.p = {}; s.pc = []; s.er = []; s.rat = []; s.gata = False
    def run(s):
        while not s.gata:
            try:
                r = urllib.request.Request("http://127.0.0.1:8765/api/monitor/puls", headers={"X-Panou": "monitor"}); d = json.load(urllib.request.urlopen(r, timeout=15))
                for x in d.get("pasi") or []: s.p[x[0]] = x[3]
                s.pc.append((time.time(), (d.get("pc") or {}).get("cpu"), (d.get("pc") or {}).get("ram", 0) - (d.get("pc") or {}).get("ocupat", 0))); s.rat.append(d.get("ratate"))
                if d.get("eroare"): s.er.append(d["eroare"])
            except Exception as ex: s.er.append("citire: " + type(ex).__name__)
            time.sleep(20)
    def rez(s, a, b):
        v = sorted(x for t, x in s.p.items() if a <= t < b); q = lambda p: round(v[min(len(v) - 1, int(p * len(v)))], 1) if v else None; cp = [c for t, c, _ in s.pc if a <= t < b and c is not None]
        sec = {int(t) for t in s.p if a <= t < b}; return {"secunde_vazute": len(v), "secunde_lipsa_intre_capete": (max(sec) - min(sec) + 1 - len(sec)) if sec else None, "p50_ms": q(.5), "p95_ms": q(.95), "p99_ms": q(.99), "max_ms": q(1), "peste_1000_ms": sum(x > 1000 for x in v), "cpu_mediu": round(sum(cp) / len(cp), 1) if cp else None}
if __name__ == "__main__":
    mp.freeze_support(); jos(); o = {"nuclee": os.cpu_count(), "configuratii": {}}; f = Asculta(); f.start(); scrie = lambda: json.dump(o, open(os.path.join(A, "viteza30.json" if len(sys.argv) < 4 else "viteza30_b.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    M = float(sys.argv[1]) if len(sys.argv) > 1 else 10; S = float(sys.argv[2]) if len(sys.argv) > 2 else 30
    t0 = time.time(); time.sleep(M * 60); t1 = time.time(); o["martor"] = f.rez(t0, t1); scrie(); U = list(range(100, 124)); ref = None
    for w in ((1, 2, 4, 6) if len(sys.argv) < 4 else (int(sys.argv[3]),)):
        if w >= os.cpu_count(): break
        L = [masoara(w, U) for _ in range(3)]; am = {x[2] for x in L}; ref = ref or L[0][2]; dt = sorted(x[0] for x in L)[1]
        o["configuratii"][w] = {"secunde": [round(x[0], 2) for x in L], "antrenari_pe_ora": round(24 * 6 / dt * 3600), "exemple_pe_secunda": round(L[0][1] / dt), "rezultate_identice": am == {ref}}; scrie()
    best = max(v["exemple_pe_secunda"] for v in o["configuratii"].values()); W = min(int(w) for w, v in o["configuratii"].items() if v["exemple_pe_secunda"] >= .95 * best and v["rezultate_identice"]); o["ales"] = W
    # sarcina: jurnal SQLite cu un singur scriitor, reluare din punctul salvat
    db = os.path.join(A, "sarcina_LOCAL.db"); steag = os.path.join(A, "mort_LOCAL.flag"); [os.remove(x) for x in (db, steag, db + "-journal") if os.path.exists(x)]
    c = sqlite3.connect(db); c.execute("CREATE TABLE r (k INTEGER PRIMARY KEY, amprenta TEXT, scris REAL)"); c.commit(); ev = []; t2 = time.time(); k = 0; oprit = None; N0 = f.rez(t0, t1)["p99_ms"] or 100; dub = 0
    from concurrent.futures import ProcessPoolExecutor
    from concurrent.futures.process import BrokenProcessPool
    ex = ProcessPoolExecutor(W); asteapta = {}; pauza = reluat = False
    while time.time() - t2 < S * 60:
        while len(asteapta) < 2 * W: asteapta[k] = ex.submit(ucigas, k, steag); k += 1
        time.sleep(.2)
        try:
            for i in [i for i, q in asteapta.items() if q.done()]:
                x = asteapta[i].result(); n = c.execute("INSERT OR IGNORE INTO r VALUES (?,?,?)", (x[0], x[1], time.time())).rowcount; dub += n == 0; c.commit(); del asteapta[i]
        except BrokenProcessPool:
            ev.append(["lucrător mort, reluat din jurnal", round(time.time() - t2)]); ex.shutdown(wait=False); ex = ProcessPoolExecutor(W); F_ = {i for i, in c.execute("SELECT k FROM r")}; asteapta = {i: ex.submit(ucigas, i, steag) for i in range(k) if i not in F_}
        e = time.time() - t2
        if not pauza and e > S * 20: pauza = True; b = sqlite3.connect(db); b.execute("BEGIN EXCLUSIVE"); threading.Timer(8, lambda: None).start(); time.sleep(8); b.rollback(); b.close(); ev.append(["scriere blocată 8 s", round(e)])
        if not reluat and e > S * 40: reluat = True; ex.shutdown(wait=False, cancel_futures=True); c.close(); c = sqlite3.connect(db); F_ = {i for i, in c.execute("SELECT k FROM r")}; ex = ProcessPoolExecutor(W); asteapta = {i: ex.submit(ucigas, i, steag) for i in range(k) if i not in F_}; ev.append(["oprire și reluare din punctul salvat", round(e)])
        u = f.rez(time.time() - 120, time.time())
        if u["peste_1000_ms"] > 3 or (f.pc and f.pc[-1][2] is not None and f.pc[-1][2] < 8): oprit = f"degradare: {u}"; break
    t3 = time.time()
    for i, q in list(asteapta.items()):
        try: x = q.result(timeout=300); dub += c.execute("INSERT OR IGNORE INTO r VALUES (?,?,?)", (x[0], x[1], time.time())).rowcount == 0; c.commit()
        except Exception as e_: ev.append(["neterminat " + type(e_).__name__, i])
    ex.shutdown(); rows = dict(c.execute("SELECT k, amprenta FROM r")); initial(); pr = random.Random(1).sample(sorted(rows), min(12, len(rows))); time.sleep(120)
    o["sarcina"] = {"lucratori": W, "minute": round((t3 - t2) / 60, 1), "lucrari": k, "terminate": len(rows), "pierdute": k - len(rows), "dublate_in_jurnal": len(rows) - len(set(rows)), "reveniri_ignorate": dub, "reproduse": f"{sum(lucrare(i)[1] == rows[i] for i in pr)}/{len(pr)}", "intreruperi": ev, "oprit": oprit, "observator": f.rez(t2, t3), "dupa": f.rez(t3 + 30, time.time()), "erori_aplicatie": f.er[:5], "secunde_ratate_aplicatie": [f.rat[0], f.rat[-1]] if f.rat else None}
    a, b = o["martor"]["p99_ms"], o["sarcina"]["observator"]["p99_ms"]; o["sarcina"]["p99_fata_de_martor_pct"] = round(100 * (b / a - 1), 1) if a and b else None; f.gata = True; scrie(); print("ok")
