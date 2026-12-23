"""Planul P+V 2 × 2: model înghețat cu amprentă; decizie numai la bara închisă potrivită și înaintea cotației; ambele direcții pe aceleași cotații;
costul numărat o singură dată; efectele plantate se regăsesc, zgomotul nu; sub minim → insuficient; fără rezultate înainte de termen; fără drum spre bursă."""
import ast, json, math, random, sqlite3, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import plan_pv as P  # noqa: E402

H, M, ZI = P.H, P.M, P.ZI


def cot(bid, ask, ts): return {"bid": bid, "ask": ask, "cotatie_bilaterala": True, "ts_primit": ts / 1000, "bid_size": 5.0, "ask_size": 6.0}


def t01_model_si_flux():
    assert P.amprenta_model() == P.MODEL["amprenta"] == "e807090e2ab6b43c" and len(P.MODEL["univers"]) == 40
    d = tempfile.mkdtemp(); mem, db = d + "/m.db", d + "/p.db"; c = sqlite3.connect(mem)
    c.executescript("CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL); CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL);")
    bara = next(t for t in range(P.T0, P.T0 + 9 * H, H) if (t // H) % 5 == 4); A, B, C = "BTC/USD:USD", "ETH/USD:USD", "SOL/USD:USD"
    for s, sam in ((A, 1), (B, 2), (C, 3)):
        r = random.Random(sam); p = 100.0
        for k in range(280, -1, -1):
            q = p * math.exp(r.gauss(0, 0.01)); v = None if s == C and k == 7 else r.uniform(10, 20)
            c.execute("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", (s, bara - k * H, p, max(p, q) * 1.001, min(p, q) * 0.999, q, v)); p = q
        c.executemany("INSERT INTO funding VALUES (?,?,0.0001)", [(s, bara + k * H) for k in range(9)])
    c.commit(); t = bara + H + 2 * M
    P.pas(mem, db, bara + H - M, {}); o = sqlite3.connect(db); assert o.execute("SELECT COUNT(*) FROM pv_cazuri").fetchone()[0] == 0          # bara încă deschisă
    P.pas(mem, db, t, {A: cot(99, 101, t - 1000)})                                                                        # cotație dinaintea deciziei: nu deschide
    r = {x[0]: x[1:] for x in o.execute("SELECT simbol, stare, motiv, p, selectat, sens_pv, sens_rev FROM pv_cazuri")}
    assert len(r) == 3 and r[A][0] == "asteapta" and r[C][:2] == ("neeligibil", "volum lipsă") and r[A][3] == int(abs(r[A][2] - 0.5) >= P.MODEL["prag"]), r
    P.pas(mem, db, t + M, {A: cot(99, 101, t + M), B: cot(99, 101, t + M)}); te = bara + 6 * H + M
    P.pas(mem, db, te - 2 * M, {A: cot(500, 501, te - 2 * M)}); assert o.execute("SELECT COUNT(*) FROM pv_cazuri WHERE stare = 'deschis'").fetchone()[0] == 2     # înainte de orizont: nimic
    P.pas(mem, db, te, {A: cot(102, 104, te)}); P.pas(mem, db, te + 20 * M, {})
    o.row_factory = sqlite3.Row; q = {x["simbol"]: dict(x) for x in o.execute("SELECT * FROM pv_cazuri WHERE bara_ts = ?", (bara,))}; e = q[A]
    urm = {x[0]: x[1] for x in o.execute("SELECT simbol, stare FROM pv_cazuri WHERE bara_ts = ?", (bara + 5 * H,))}                    # momentul următor, fără bare: ratat
    assert e["stare"] == "matur" and q[B]["stare"] == "date insuficiente" and len(urm) == 40 and set(urm.values()) == {"ratat"}, {k: v["stare"] for k, v in q.items()}
    f = e["finantare_long_pb"]; assert f < 0 and abs(P.net_pb(e, 1) - ((102 / 101 - 1) * 1e4 - 16 + f)) < 1e-9 and abs(P.net_pb(e, -1) - (-(104 / 99 - 1) * 1e4 - 16 - f)) < 1e-9
    assert abs(P.net_pb(e, 1) - P.net_pb(e, 1, exec_mult=1.5) - 0.5 * (300 - (102 / 101 - 1) * 1e4 + 6)) < 1e-6                 # execuția ×1,5: spread + alunecare, nu și comisionul
    o.execute("UPDATE pv_meta SET valoare = '{}'"); o.commit()
    try: P.pas(mem, db, te + 21 * M, {}); assert False
    except RuntimeError: pass
    o.close(); c.close(); print("OK   model cu amprentă; decizie la bara închisă, înaintea cotației; ambele direcții pe aceleași cotații; cost o singură dată; protocol schimbat = oprire")


def lume(moment, directie, zile=70, sam=5):
    r = random.Random(sam); out = []
    for z in range(zile):
        for k in range(120):
            s = int(k % 6 == 0); m = r.gauss(0, 30); pv = r.choice((1, -1)); rev = r.choice((1, -1))
            if s: m += directie * pv
            t0 = P.T0 + z * ZI + (k % 5) * 5 * H; m1 = 100 * (1 + m / 1e4); extra = moment if s else 0.0                      # `moment` plătit prin finanțare pe ambele direcții
            out.append({"simbol": f"S{k % 40}", "bara_ts": t0, "ts0": t0, "ts1": t0 + 5 * H, "selectat": s, "sens_pv": pv, "sens_rev": rev, "sd20_pb": 60.0,
                        "bid0": 100 - .01, "ask0": 100 + .01, "bid1": m1 - .01, "ask1": m1 + .01, "finantare_long_pb": 0.0, "_x": extra})
    return out


def t02_evaluarea():
    vechi = P.net_pb; P.net_pb = lambda e, s, stres_pb=0.0, exec_mult=1.0: vechi(e, s, stres_pb, exec_mult) + e.get("_x", 0.0)
    try:
        r = P.evalueaza(lume(0, 0)); assert not any(r["efecte_sustinute"].values()) and r["verdict"] == "niciun efect dovedit", r["efecte_sustinute"]
        r = P.evalueaza(lume(0, 80)); s = r["efecte_sustinute"]; assert s["directia_la_selectia_PV"] and not s["selectia_la_revenire"] and s["PV_minus_numerar"] and r["verdict"].startswith("candidat"), (s, r["verdict"])
        r = P.evalueaza(lume(15, 0)); s = r["efecte_sustinute"]; assert s["selectia_la_revenire"] and s["selectia_la_directia_PV"] and not s["directia_la_selectia_PV"] and not s["PV_minus_numerar"], s
        assert r["verdict"].startswith("efect relativ")
        r = P.evalueaza(lume(0, 80, zile=20)); assert r["verdict"].startswith("insuficient") and not any(r["efecte_sustinute"].values())
        toti = lume(0, 0, zile=12)
        for e in toti: e["selectat"] = 1
        z, k = P.pe_zile(toti); assert k["grupe_fara_alegere_reala"] == k["grupe_cu_selectii"] and all(abs(v[0] - v[2]) < 1e-9 for v in z.values())
    finally: P.net_pb = vechi
    print("OK   efectul de direcție și cel de moment se separă; zgomotul nu trece; sub minim → insuficient; grupe fără alegere reală numărate")


def t03_numai_citire_si_fara_rezultate():
    d = tempfile.mkdtemp(); db = d + "/p.db"; P._db(db).close()
    r = P.rezumat(db, P.T0 + 10 * ZI); assert "evaluare" not in r and "evaluare" in P.rezumat(db, P.TERMEN + 7 * H)
    src = Path(P.__file__).read_text(encoding="utf-8"); arb = ast.parse(src)
    imp = {a.name.split(".")[0] for n in ast.walk(arb) if isinstance(n, ast.Import) for a in n.names} | {(n.module or "").split(".")[0] for n in ast.walk(arb) if isinstance(n, ast.ImportFrom)}
    assert not imp & {"requests", "urllib", "http", "socket", "ccxt", "broker", "aiohttp", "websocket"} and "mode=ro" in src
    rad = Path(P.__file__).parent; assert '("plan_pv", "PLAN_PV", "plan-pv")' in (rad / "engine.py").read_text(encoding="utf-8") and '"/api/monitor/plan_pv"' in (rad / "web.py").read_text(encoding="utf-8")
    print("OK   fără rezultate înainte de termen; memoria numai citită; fără rețea și fără broker; fir și rută înregistrate")


if __name__ == "__main__":
    t01_model_si_flux(); t02_evaluarea(); t03_numai_citire_si_fara_rezultate(); print("REZULTAT: TOATE OK")
