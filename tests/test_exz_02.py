"""[M13 §2] examenul zilnic v2: verdictul pe netul acelorași observații (regresia obligatorie 250 / 150 / 100), cost
necunoscut = incomplet, cvintile stabile la permutare, contrafactualul pe ID-ul intrării (prima fotografie DUPĂ intrare,
aceeași populație), arhiva versiunii vechi la recalculare."""
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.company import examen_zilnic as ez  # noqa: E402

H, ZI = 3_600_000, 24 * 3_600_000
n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n_ok += 1
    print("ok:", m)


def baza(n_cost1=150, n_cost100=100, voce=1.0, cost_lipsa=0):
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE lab_scenarii_decizie (ts INTEGER, symbol TEXT, ansamblu REAL, PRIMARY KEY (ts, symbol))")
    con.execute("CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, net_long_pb REAL, net_short_pb REAL, brut_pb REAL)")
    T0 = 20_000 * ZI
    i = 0
    for c, n in ((1.0, n_cost1), (100.0, n_cost100)):
        for _ in range(n):
            ts, s = T0 + (i // 10) * H, f"S{i % 10}/USD:USD"
            con.execute("INSERT INTO lab_scenarii_decizie VALUES (?,?,?)", (ts, s, voce))
            nl = None if i < cost_lipsa else 10.0 - c
            ns = None if i < cost_lipsa else -10.0 - c
            con.execute("INSERT INTO lab_scenarii VALUES (?,?,6,?,?,10.0)", (ts, s, nl, ns))
            i += 1
    return con, T0 + 30 * ZI // 10


# 1. regresia obligatorie: 250 de direcții LONG corecte, brut 10 pb, cost 1 pb pe 150 și 100 pb pe 100
con, acum = baza()
r = ez.calculeaza(con, acum)
v = r["voci_pe_orizont"][6]["voci"]["ansamblu"]
ok(v["n"] == 250 and v["directie_corecta_pct"] == 100.0 and v["brut_in_directie_pb"] == 10.0, "250 de observații, toate pe direcția corectă, +10 pb brut")
ok(v["net_urmand_pb"] == -30.6, f"netul efectiv al acelorași observații: {v['net_urmand_pb']} pb (= (150·9 − 100·90) / 250)")
ok(v["acopera_costul"] is False, "v2: NU acoperă costul (v1 spunea True: media brută 10 > costul median 1)")
ok(r["voci_pe_orizont"][6]["cost_dus_intors_pb"] == 1.0, "costul median al orizontului rămâne afișat (1 pb), dar nu mai decide verdictul")
ok("niciuna" in r["concluzii"][0].split("acoperă costul:")[1].split(";")[0], f"concluzia: {r['concluzii'][0]}")
# 2. cost necunoscut ⇒ incomplet
con2, acum2 = baza(cost_lipsa=5)
v2 = ez.calculeaza(con2, acum2)["voci_pe_orizont"][6]["voci"]["ansamblu"]
ok(v2["acopera_costul"] is None and "5 observații" in v2["incomplet"], f"cost necunoscut: rezultat incomplet ({v2['incomplet']})")
# 3. cvintile stabile la permutare cu semnale egale
rng = np.random.default_rng(0)
M = pd.DataFrame({"ts": np.repeat(np.arange(60) * H, 10), "ansamblu": np.repeat([0.2, 0.4, 0.6], 200),
                  "net_long_pb": rng.normal(0, 10, 600), "net_short_pb": rng.normal(0, 10, 600), "brut_pb": rng.normal(0, 10, 600)})
a = ez.evalueaza_voce(M, "ansamblu")["net_pe_cvintila_putere_pb"]
b = ez.evalueaza_voce(M.sample(frac=1, random_state=7).reset_index(drop=True), "ansamblu")["net_pe_cvintila_putere_pb"]
ok(a == b, f"cvintilele nu depind de ordinea rândurilor la semnale egale: {a}")
# 4. contrafactualul: prima fotografie DUPĂ intrare, aceeași populație, perechi incluse / lipsă / nemature
c4 = sqlite3.connect(":memory:")
c4.execute("CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT, side TEXT, size REAL, entry_ts INTEGER, entry REAL, exit_ts INTEGER, exit REAL, "
           "pnl REAL, reason TEXT, why TEXT, mode TEXT)")
c4.execute("CREATE TABLE jurnal_contabil (id INTEGER PRIMARY KEY, ts INTEGER, mod TEXT, simbol TEXT, tip TEXT, suma_usd REAL, trade_id INTEGER, nota TEXT)")
sab = int(pd.Timestamp("2026-12-19 10:00", tz="UTC").timestamp() * 1000)      # sâmbătă (weekend)
B = sab
rows = [(1, "A/USD:USD", "long", 1.0, B - 60_000, 100.0, B + 6 * H, 101.0, 0.9, "timp expirat", "[învățare]", "simulare"),   # 1 min înainte de bară
        (2, "A/USD:USD", "short", 1.0, B + 5 * 60_000, 100.0, B + 7 * H, 99.0, 0.9, "timp expirat", "[învățare]", "simulare"),  # după bară
        (3, "Z/USD:USD", "long", 1.0, B + 10 * 60_000, 100.0, B + 7 * H, 99.0, -1.1, "stop-loss", "x", "simulare")]              # fără etichetă
c4.executemany("INSERT INTO trades VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
for tid, net in ((1, 0.8), (2, 0.8), (3, -1.2)):
    c4.execute("INSERT INTO jurnal_contabil (ts, mod, tip, suma_usd, trade_id) VALUES (0,'simulare','pnl_realizat',?,?)", (net + 0.1, tid))
    c4.execute("INSERT INTO jurnal_contabil (ts, mod, tip, suma_usd, trade_id) VALUES (0,'simulare','comision_intrare',-0.05,?)", (tid,))
    c4.execute("INSERT INTO jurnal_contabil (ts, mod, tip, suma_usd, trade_id) VALUES (0,'simulare','comision_iesire',-0.05,?)", (tid,))
S = pd.DataFrame([(B - H, "A/USD:USD", 6, -999.0, -999.0, 0.0),       # bara DINAINTEA intrării 1: nu are voie să fie folosită
                  (B, "A/USD:USD", 6, 50.0, -60.0, 0.0),               # prima fotografie după intrarea 1 (și după intrarea 2? nu: 2 e la B+5 min)
                  (B + H, "A/USD:USD", 6, 20.0, -30.0, 0.0)],
                 columns=["ts", "symbol", "h", "net_long_pb", "net_short_pb", "brut_pb"])
tr = ez.tranzactii(c4, S, 0)
cf = tr["contrafactual_aceleasi_intrari"]["tinut_6h"]
ok(cf["perechi_incluse"] == 2 and cf["lipsa"] + cf["nemature"] == 1, f"perechi incluse / lipsă / nemature: {cf}")
ok(cf["alternativ_pb_mediu"] == round((50.0 + -30.0) / 2, 1), "intrarea de la 1 min înainte de bară ia bara următoare, nu pe cea dinainte (−999)")
ok(cf["real_pb_mediu"] == round((80.0 + 80.0) / 2, 1), "media reală pe ACEEAȘI populație (fără intrarea fără etichetă)")
ok(tr["total"]["net_complet_usd"] == round(0.8 + 0.8 - 1.2, 2), "netul complet din registru: brut + ambele comisioane + finanțare")
# 5. arhiva: o formulă nouă păstrează rezultatul vechi cu versiunea lui
con5, acum5 = baza()
con5.execute(ez.SCHEMA)
con5.execute("INSERT INTO exz_rezultate VALUES (?,?,?,?)", (acum5 // ZI, acum5, "examen-zilnic-1", json.dumps({"concluzii": ["vechi"]})))
r5 = ez.pas(con5, acum5)
ok("zi" in r5, "versiunea veche → se recalculează cu v2")
arh = con5.execute("SELECT versiune, json FROM exz_arhiva").fetchall()
ok(arh and arh[0][0] == "examen-zilnic-1" and "vechi" in arh[0][1], "rezultatul v1 e păstrat în arhivă cu versiunea formulei")
ok(ez.pas(con5, acum5 + H).get("sarit"), "aceeași versiune, aceeași zi: nu se reface (repornire)")
print(f"TOATE CELE {n_ok} VERIFICĂRI AU TRECUT")
