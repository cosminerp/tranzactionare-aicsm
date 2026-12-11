import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""Mandatul 09 §B (sesiunea principală): prima generație de specialiști (company/generatia.py, gen-1).

Pe o bază sintetică cu adevăr cunoscut (activitatea țintei depinde de pragul θ, nu de frecvența obișnuită):
registrul candidaților cu semnătură stabilă, un singur planificator (4 locuri, cel mult 2 descendenți pe părinte),
Qwen „indisponibil” fără rezultat validat, emiterea înainte de rezultat, o singură instanță la reluare și repornire,
evenimentul proaspăt înaintea restanței (prospectiv), antrenarea fără viitor, specialistul de activitate bate R2,
testul de duplicare a campionului (identic), evenimentul real cu ce știa fiecare specialist, specialistul de știri la
prima recepție a poveștii și intrarea reală prin coordinator.pas."""
import json
import os
import shutil
import sqlite3
import tempfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sys.path.insert(0, ROOT)

H = 3_600_000
ZI = 24 * H
T_END = 1_796_000_400_000 - (1_796_000_400_000 % H)
n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        _sys.exit(1)
    n_ok += 1
    print("ok:", m)


def baza(path):
    from pariuai.store import Store
    from pariuai.company import academy, urmeaza
    Store(path)
    con = sqlite3.connect(path)
    con.executescript(academy.SCHEMA)
    con.executescript(urmeaza.SCHEMA)
    rng = np.random.default_rng(3)
    sim = ["S0/USD:USD", "S1/USD:USD", "S2/USD:USD", "S3/USD:USD"]
    t0 = T_END - 40 * ZI
    rows = []
    for s in sim:
        c = 100.0
        for t in range(t0, T_END + H, H):
            o = c
            c = c * float(np.exp(rng.normal(0, 0.004)))
            rows.append((s, t, o, max(o, c) * 1.001, min(o, c) * 0.999, c, 10.0))
    con.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    ev, pg, rz, bz = [], [], [], []
    vers = "rel-test"
    for k, t in enumerate(range(t0 + 10 * ZI, T_END, 6 * H)):
        eid = f"{t}:S0/USD:USD:1"
        af = [{"tinta": "S1/USD:USD", "h": 3, "directie": 1, "p": 0.5, "obisnuit": 0.35, "abatere": 0.15, "prag_pb": 40.0}] if k % 3 == 0 else []
        ev.append((eid, t, t + H, "S0/USD:USD", 1, 3.0, 80.0, 5.0, 75.0, t + H, "replay", vers, 4, 3, 0, 0, json.dumps(af), int(not af), "", "[]", ""))
        for j, tinta in enumerate(sim[1:]):
            for h in (1, 3, 6):
                prag = 40.0 if (k + j) % 2 == 0 else 160.0          # adevărul: pragul mic se atinge des, cel mare rar
                pg.append((eid, tinta, h, 0.30, 0.30, 0.40, prag, 100.0, 0))
                act = rng.random() < (0.85 if prag < 100 else 0.20)
                cls = (1 if rng.random() < 0.5 else 2) if act else 0
                rz.append((eid, tinta, h, cls, 2, (60.0 if cls == 1 else (-60.0 if cls == 2 else 0.0)), t + H + h * H))
    for tinta in sim[1:]:
        for h in (1, 3, 6):
            bz.append((vers, tinta, h, 0.30, 0.30, 500))
    con.executemany(f"INSERT INTO uf_evenimente VALUES ({','.join('?' * 21)})", ev)
    con.executemany("INSERT INTO uf_prognoze VALUES (?,?,?,?,?,?,?,?,?)", pg)
    con.executemany("INSERT INTO uf_rezultate VALUES (?,?,?,?,?,?,?)", rz)
    con.executemany("INSERT INTO uf_baze VALUES (?,?,?,?,?,?)", bz)
    con.execute("INSERT INTO uf_versiuni VALUES (?,?,?,?,?,?,?,?,?,?)", (vers, t0, t0, 4, 0, 0, 0, None, t0, ""))
    con.commit()
    return con, len(ev)


d = tempfile.mkdtemp()
os.environ["AITRADING_LUCRU"] = os.path.join(d, "lucru_gol")             # fără rezultatul Qwen
try:
    from pariuai.company import generatia as G
    p = os.path.join(d, "m.db")
    con, n_ev = baza(p)
    acum = T_END + H
    for _ in range(40):
        r = G.pas(con, acum, acum)
        if not any(r["emise_acum"].values()):
            break
    st = {c: s for c, s in con.execute("SELECT cand_id, stare FROM gen_candidati")}
    ok(st == {"G1-ACT": "activ_umbra", "G1-DIR": "activ_umbra", "G1-STI": "activ_umbra", "G1-EXE": "activ_umbra", "G1-STI-QWEN": "indisponibil"},
       f"4 specialiști activi în umbră prin singurul planificator; Qwen indisponibil fără extragere validată ({st})")
    ok(con.execute("SELECT COUNT(*) FROM gen_locuri").fetchone()[0] == 4, "patru locuri acordate, nu mai multe")
    sig = {c: s for c, s in con.execute("SELECT cand_id, semnatura FROM gen_candidati")}
    ok(len(set(sig.values())) == 5 and all(len(x) == 16 for x in sig.values()), "fiecare candidat are semnătura lui stabilă")

    n1 = con.execute("SELECT COUNT(*) FROM gen_emisii").fetchone()[0]
    ok(con.execute("SELECT COUNT(DISTINCT cheie) FROM gen_emisii WHERE cand_id = 'G1-ACT'").fetchone()[0] == n_ev,
       f"activitatea a emis pe toate cele {n_ev} evenimente")
    # reluarea aceluiași eveniment și repornirea workerului: o singură instanță
    con.execute("DELETE FROM gen_locuri")
    con.close()
    con = sqlite3.connect(p)
    G.pas(con, acum, acum)
    G.pas(con, acum, acum)
    n2 = con.execute("SELECT COUNT(*) FROM gen_emisii").fetchone()[0]
    ok(n2 == n1 and con.execute("SELECT COUNT(*) FROM gen_candidati").fetchone()[0] == 5,
       f"după repornire și pași repetați: aceleași {n1} emisii și aceiași 5 candidați (fără dubluri)")

    # emiterea înainte de rezultat, fără viitor: fiecare model e antrenat numai pe rânduri mature în timpul pieței
    bad = 0
    for cid, h, ta, n in con.execute("SELECT cand_id, h, antrenat_ts, n FROM gen_modele WHERE cand_id = 'G1-ACT' AND n > 0"):
        m = con.execute("SELECT COUNT(*) FROM uf_prognoze p JOIN uf_evenimente e ON e.event_id = p.event_id JOIN uf_rezultate r ON r.event_id = p.event_id "
                        "AND r.tinta = p.tinta AND r.h = p.h WHERE p.h = ? AND e.ts >= ? AND e.ts + ? <= ? AND r.clasa IN (0,1,2,3)",
                        (h, ta - 30 * ZI, (h + 1) * H, ta)).fetchone()[0]
        bad += int(m != n)
    ok(bad == 0, "antrenarea folosește exact rândurile mature înainte de momentul antrenării (fără informații din viitor)")
    ok(con.execute("SELECT COUNT(*) FROM gen_emisii g JOIN gen_rezultate r USING (cand_id, cheie, symbol, h) WHERE r.matur_la <= g.ts_bara + ?", (H,)).fetchone()[0] == 0,
       "nicio emisie nu are rezultatul matur înainte de propria bară de emitere")

    ev = G.evaluare(con)
    a3 = ev["G1-ACT"]["pe_orizont"][3]
    ok(a3["brier"] < a3["brier_r2"] - 0.02, f"activitatea bate R1 pe h = 3 când adevărul depinde de prag (Brier {a3['brier']} < R1 {a3['brier_r2']})")
    ok(ev["G1-ACT"]["mature"] > 0 and "in_asteptare" in ev["G1-ACT"], "observațiile mature și cele în așteptare sunt numărate separat")

    # evenimentul proaspăt trece înaintea restanței și e prospectiv
    t_nou = T_END
    eid = f"{t_nou}:S0/USD:USD:-1"
    con.execute(f"INSERT INTO uf_evenimente VALUES ({','.join('?' * 21)})", (eid, t_nou, t_nou + H, "S0/USD:USD", -1, -3.0, -80.0, -5.0, -75.0, t_nou + H,
                                                                       "shadow_prospectiv", "rel-test", 4, 3, 0, 0, "[]", 1, "", "[]", ""))
    for tinta in ("S1/USD:USD", "S2/USD:USD", "S3/USD:USD"):
        for h in (1, 3, 6):
            con.execute("INSERT INTO uf_prognoze VALUES (?,?,?,?,?,?,?,?,?)", (eid, tinta, h, 0.3, 0.3, 0.4, 40.0, 100.0, 0))
    con.commit()
    G.pas(con, t_nou + H + 5 * 60_000, t_nou + H + 5 * 60_000)
    pv = {r[0] for r in con.execute("SELECT provenienta FROM gen_emisii WHERE cheie = ? AND h > 0", (eid,))}
    ok(pv == {"shadow_prospectiv"}, f"emiterea la 5 minute după T e prospectivă ({pv})")
    E = G.eveniment(con, eid)
    SP = {s["cand_id"]: s for s in E["specialisti"]}
    ok(all(len(SP[c]["in_asteptare"]) == 9 and not SP[c]["mature"] for c in ("G1-ACT", "G1-DIR")) and
       SP.get("G1-EXE", {}).get("in_asteptare", [{}])[0].get("actiune") == "nimic_de_executat",
       "evenimentul real: activitate și direcție au emis înainte de rezultat, toate observațiile sunt în așteptare")
    k = SP["G1-ACT"]["in_asteptare"][0]["cunoscut"]
    ok({"r1", "flux", "prag_pb", "miscare_tinta_pb"} <= set(k), "pentru fiecare emisie se vede ce știa specialistul la emitere")

    # testul de duplicare a campionului
    dup = [G.duplicare_campion(con, c) for c in ("G1-ACT", "G1-DIR", "G1-EXE")]
    ok(all(x.get("identic") for x in dup if "identic" in x) and sum("identic" in x for x in dup) >= 2,
       f"duplicarea campionului: aceleași probabilități, acțiuni și sensuri ({[x.get('identic') for x in dup]})")
    ok(con.execute("SELECT COUNT(*) FROM gen_emisii WHERE cand_id LIKE '%-DUP'").fetchone()[0] == 0, "dublura nu lasă nicio urmă în registre")

    # planificatorul: un al treilea descendent al aceluiași părinte nu primește loc
    con.execute("INSERT INTO gen_candidati (cand_id, familie, parinte, generatie, stare, semnatura, creat_la) VALUES ('G2-X', 'activitate', 'R1', 2, 'propus', 'x', 0)")
    con.execute("INSERT INTO gen_candidati (cand_id, familie, parinte, generatie, stare, semnatura, creat_la) VALUES ('G2-Y', 'activitate', 'R1', 2, 'propus', 'y', 0)")
    con.execute("DELETE FROM gen_locuri WHERE cand_id = 'G1-EXE'")
    G.planifica(con, acum)
    loc = {r[0] for r in con.execute("SELECT cand_id FROM gen_locuri")}
    ok("G2-X" in loc and "G2-Y" not in loc, f"un loc liber merge la primul propus; cel mult 2 descendenți ai lui R1 ({sorted(loc)})")

    # specialistul de știri: emite la prima recepție a poveștii, chiar fără mișcare de preț
    tr = T_END - 30 * 60_000
    con.execute("INSERT INTO news (id, ts, title, source, url, symbols, sentiment, category, importance, avail_ts, received_ts) VALUES "
                "('n1', ?, 'SEC approves S1 listing', 'x', '', 'S1/USD:USD', 1, 'reglementare', 1, ?, ?)", (tr, tr, tr))
    con.execute("INSERT INTO news (id, ts, title, source, url, symbols, sentiment, category, importance, avail_ts, received_ts) VALUES "
                "('n2', ?, 'SEC approves S1 listing today', 'y', '', 'S1/USD:USD', 1, 'reglementare', 1, ?, ?)", (tr + 60_000, tr + 60_000, tr + 60_000))
    con.execute("INSERT OR REPLACE INTO gen_locuri VALUES (3, 'G1-STI', 0)")
    con.commit()
    n = G.specialist_stire(con, tr + 2 * 60_000, tr + 2 * 60_000)
    st = con.execute("SELECT cunoscut FROM gen_emisii WHERE cand_id = 'G1-STI' AND cheie = 'n1' AND h = 3").fetchone()
    ok(n >= 3 and st and json.loads(st[0])["stare"]["decizie"] == "aproba" and
       con.execute("SELECT COUNT(*) FROM gen_emisii WHERE cand_id = 'G1-STI' AND cheie = 'n2'").fetchone()[0] == 0,
       "știrea: o emisie la prima recepție a poveștii (cu starea „aprobat”); republicarea nu emite din nou")

    # intrarea reală: coordinator.pas rulează generația după „Cine urmează?” și registrul greșelilor
    import pandas as pd
    from pariuai.company import coordinator as C
    C.pas(con, pd.DataFrame(columns=["ts", "symbol", "h", "net_long_pb", "net_short_pb"]), acum + 2 * H, acum + 2 * H)
    pl = json.loads(con.execute("SELECT valoare FROM gen_puls WHERE cheie = 'puls'").fetchone()[0])
    src = open(os.path.join(ROOT, "pariuai", "company", "coordinator.py"), encoding="utf-8").read()
    ok(pl["ultimul_pas"] == acum + 2 * H and src.find("registru_erori.pas(con") < src.find("generatia.pas(con") and
       con.execute("SELECT COUNT(*) FROM acad_puls WHERE cheie = 'eroare_generatia'").fetchone()[0] == 0,
       "coordinator.pas rulează generația (după registrul greșelilor), fără eroare")
    con.close()
    print(f"TOATE CELE {n_ok} VERIFICĂRI AU TRECUT")
finally:
    shutil.rmtree(d, ignore_errors=True)
