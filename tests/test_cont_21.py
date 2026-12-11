import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[CONT] 21 — P2b (c): stopul zilnic și cel total al contului virtual al firmei (company/positions.py) la CRO-ul lui.
Pierderea zilei (față de ultimul marcaj dinaintea zilei UTC) și cea totală (față de vârf), din ce știe contul înaintea
deciziei; limitele CRO-ului companiei (3% / 10% certificate sau mai stricte ale proprietarului; 100% de pe demo nu le
slăbește). Stop atins = nicio creștere de expunere; reducerile trec; starea intră în rezumatul deciziei; sumarul o arată."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

n = 0


def ok(c, m):
    global n
    if not c:
        print("  ✘ PICAT:", m)
        sys.exit(1)
    n += 1
    print("  ✔", m)


try:
    from pariuai import contabilitate_stop_firma as sf
except Exception as e:  # noqa: BLE001
    ok(False, f"modulul contabilitate_stop_firma există ({e})")
from pariuai.company import positions as pm  # noqa: E402

H = 3_600_000
ZI = 24 * H
T0 = 1_796_860_800_000                      # 10.12.2026 00:00 UTC
S, E = "BTC/USD:USD", "ETH/USD:USD"
Q = lambda px, t: (px * 0.9995, px * 1.0005, t)
pr = lambda desk, sym, sens, w: dict(desk=desk, symbol=sym, sens=sens, pondere=w, sursa="test")
CERT = sf.limite({"stop_zilnic_pct": 100.0, "stop_total_pct": 100.0})       # demo relaxat -> certificate


def cont_nou(cont, marcaje):
    """Un cont cu marcajele date [(ts, capital)] și numerarul = ultimul capital (fără poziții)."""
    con = sqlite3.connect(":memory:")
    pm.migreaza(con)
    pm.deschide_cont(con, cont, marcaje[0][0] if marcaje else T0)
    for ts, c in marcaje:
        con.execute("INSERT INTO pm_marcaje VALUES (?,?,?,?,?,?,?,?,?)", (cont, ts, c, c, 0.0, 0.0, 0.0, "ok", "{}"))
    if marcaje:
        con.execute("INSERT INTO pm_jurnal (cont, ts, tip, suma_usd) VALUES (?,?,?,?)", (cont, marcaje[-1][0], "pnl_realizat", marcaje[-1][1] - 10_000.0))
    return con


# ---- limitele
ok(CERT["stop_zilnic_pct"] == 3.0 and CERT["stop_total_pct"] == 10.0 and CERT["surse"]["stop_zilnic_pct"] == "certificat",
   "limitele: 100% de pe demo nu slăbesc stopurile certificate (3% / 10%)")
L2 = sf.limite({"stop_zilnic_pct": 2.0, "stop_total_pct": 50.0})
ok(L2["stop_zilnic_pct"] == 2.0 and L2["stop_total_pct"] == 10.0 and L2["surse"]["stop_zilnic_pct"] == "proprietar"
   and L2["versiune"] != CERT["versiune"], "limitele: un stop mai strict al proprietarului se aplică, cu sursa și altă versiune")

# ---- starea: ziua față de ultimul marcaj dinaintea zilei, totalul față de vârf
con = cont_nou("firma:t", [(T0 - 2 * H, 10_500.0), (T0 - H, 10_300.0), (T0 + H, 10_100.0)])
s = sf.stare(con, "firma:t", T0 + 2 * H, 10_050.0, 10_000.0, CERT)
ok(abs(s["inceput_zi"] - 10_300.0) < 1e-9 and abs(s["pierdere_zi_pct"] - (10_050 / 10_300 - 1) * 100) < 1e-9,
   "pierderea zilei: față de ultimul marcaj dinaintea 00:00 UTC (10.300), nu față de marcajele zilei")
ok(abs(s["varf"] - 10_500.0) < 1e-9 and abs(s["pierdere_totala_pct"] - (10_050 / 10_500 - 1) * 100) < 1e-9 and not s["atins"],
   "pierderea totală: față de vârful marcajelor (10.500); −2,43% zi / −4,29% total -> sub stopuri")
s2 = sf.stare(con, "firma:t", T0 + 2 * H, 9_980.0, 10_000.0, CERT)
ok(s2["stop_zi"] and s2["atins"] and not s2["stop_total"], "−3,11% în zi -> stopul zilnic atins")
s3 = sf.stare(con, "firma:t", T0 + 2 * H, None, 10_000.0, CERT)
ok(not s3["atins"] and s3["cunoscut"] is False and s3["pierdere_zi_pct"] is None,
   "marcaj necunoscut: nu se inventează o pierdere (blocarea vine din starea necunoscută)")
con_v = cont_nou("firma:v", [])
s4 = sf.stare(con_v, "firma:v", T0, 10_000.0, 10_000.0, CERT)
ok(s4["inceput_zi"] == 10_000.0 and s4["pierdere_zi_pct"] == 0.0 and not s4["atins"], "cont nou: începutul zilei = capitalul inițial")
viitor = cont_nou("firma:f", [(T0 - H, 10_000.0), (T0 + 5 * H, 20_000.0)])
s5 = sf.stare(viitor, "firma:f", T0 + 2 * H, 9_000.0, 10_000.0, CERT)
ok(abs(s5["varf"] - 10_000.0) < 1e-9, "fără viitor: vârful nu vede marcajele de după decizie")

# ---- decide: stop atins -> creșterea blocată, reducerea trece, starea scrisă în rezumat
A = "firma:stop"
con = cont_nou(A, [(T0 - H, 10_000.0)])
con.execute("INSERT INTO pm_jurnal (cont, ts, tip, symbol, suma_usd) VALUES (?,?,?,?,?)", (A, T0, "pnl_realizat", E, -500.0))
con.execute("INSERT INTO pm_pozitii VALUES (?,?,?,?,?)", (A, S, 0.005, 90_000.0, T0 - H))      # LONG 0,005 BTC la 90.000 (450 USD)
con.execute("INSERT INTO pm_idei VALUES ('i0', ?, 'C01', ?, 0.005, ?, ?, 'd0', 'vie', NULL)", (A, S, T0 - H, T0 + 5 * H))
# o pierdere realizată de 500 USD azi: capital = 9.500 (−5% față de începutul zilei); BTC sub plafonul de 10%
cot = {S: Q(90_000.0, T0 + H), E: Q(3_000.0, T0 + H)}
r = pm.decide(con, A, T0 + H, [pr("C02", E, 1, 0.05), pr("C01", S, 1, 0.05)], cot, limite_stop=CERT)
t = {x["symbol"]: x for x in r["tinte"]}
ok(r["stop_cont"]["atins"] and r["stop_cont"]["stop_zi"] and abs(r["stop_cont"]["pierdere_zi_pct"] + 5.0) < 0.05,
   "decide: capitalul marcat 9.500 (−5% în zi) -> stopul zilnic atins, scris în rezumat")
ok(t[E]["verdict"] == "blocat" and t[E]["tinta_cro"] == 0.0 and t[E]["de_executat"] == 0.0 and t[E]["motiv"].startswith(sf.MOTIV),
   "decide: poziția nouă (ETH) e blocată de stop: zero contracte")
ok(t[S]["verdict"] == "blocat" and abs(t[S]["tinta_cro"] - 0.005) < 1e-12 and t[S]["de_executat"] == 0.0 and t[S]["tinta_cio"] > 0.01,
   "decide: creșterea BTC (0,005 -> 0,0103) e blocată; poziția existentă rămâne")
st = dict(con.execute("SELECT symbol, stare FROM pm_propuneri WHERE decizie_id = ?", (r["decizie_id"],)).fetchall())
ok(st.get(E) == "respinsa" and st.get(S) == "respinsa", "propunerile blocate de stop rămân scrise, cu soarta «respinsă»")
rez = json.loads(con.execute("SELECT rezumat FROM pm_decizii WHERE decizie_id = ?", (r["decizie_id"],)).fetchone()[0])
ok(rez["stop_cont"]["versiune_limite"] == CERT["versiune"] and rez["stop_cont"]["stop_zilnic_pct"] == 3.0,
   "rezumatul deciziei păstrează limitele aplicate (versiunea, 3% / 10%)")
# reducerea trece: ideea BTC expiră -> ținta 0 -> vânzarea se execută, chiar cu stopul atins
cot2 = {S: Q(90_000.0, T0 + 6 * H)}
r2 = pm.decide(con, A, T0 + 6 * H, [], cot2, limite_stop=CERT)
t2 = {x["symbol"]: x for x in r2["tinte"]}
ok(r2["stop_cont"]["atins"] and t2[S]["verdict"] == "aprobat" and abs(t2[S]["de_executat"] + 0.005) < 1e-9 and abs(pm._pozitii(con, A).get(S, (0, 0))[0]) < 1e-12,
   "reducerea trece cu stopul atins: ideea expirată închide poziția (−0,005 BTC)")

# ---- fără stop: aceeași propunere trece (stopul nu taie nimic sub limită)
B = "firma:fara"
con = cont_nou(B, [(T0 - H, 10_000.0)])
r3 = pm.decide(con, B, T0 + H, [pr("C02", E, 1, 0.05)], {E: Q(3_000.0, T0 + H)}, limite_stop=CERT)
ok(not r3["stop_cont"]["atins"] and r3["tinte"][0]["verdict"] == "aprobat" and r3["tinte"][0]["de_executat"] > 0,
   "sub limită: propunerea trece neschimbată (stopul nu taie tranzacții)")
# limita mai strictă a proprietarului (2%): −2,5% în zi blochează; certificatele (3%) nu
C = "firma:strict"
con = cont_nou(C, [(T0 - H, 10_000.0), (T0, 9_750.0)])
ra = pm.decide(con, C, T0 + H, [pr("C02", E, 1, 0.05)], {E: Q(3_000.0, T0 + H)}, limite_stop=L2)
con2 = cont_nou(C, [(T0 - H, 10_000.0), (T0, 9_750.0)])
rb = pm.decide(con2, C, T0 + H, [pr("C02", E, 1, 0.05)], {E: Q(3_000.0, T0 + H)}, limite_stop=CERT)
ok(ra["stop_cont"]["atins"] and ra["tinte"][0]["verdict"] == "blocat" and not rb["stop_cont"]["atins"] and rb["tinte"][0]["verdict"] == "aprobat",
   "−2,5% în zi: stopul de 2% al proprietarului blochează, cel certificat de 3% nu")
# stopul total: vârf 11.000, acum 9.850 (−10,45%), ziua doar −1,5%
D = "firma:total"
con = cont_nou(D, [(T0 - 30 * H, 11_000.0), (T0 - H, 10_000.0)])
con.execute("UPDATE pm_jurnal SET suma_usd = suma_usd - 150 WHERE cont = ? AND tip = 'pnl_realizat'", (D,))
rt = pm.decide(con, D, T0 + H, [pr("C02", E, 1, 0.05)], {E: Q(3_000.0, T0 + H)}, limite_stop=CERT)
ok(rt["stop_cont"]["stop_total"] and not rt["stop_cont"]["stop_zi"] and rt["tinte"][0]["verdict"] == "blocat",
   "stopul total: −10,45% față de vârf (ziua −1,5%) -> nicio creștere")
# decizia repetată nu schimbă nimic (idempotentă), cu stopul în rezumat
rr = pm.decide(con, D, T0 + H, [pr("C02", E, 1, 0.05)], {E: Q(3_000.0, T0 + H)}, limite_stop=CERT)
ok(rr.get("repetata") and rr["stop_cont"]["stop_total"], "aceeași decizie a doua oară: rezultatul scris, cu starea stopului")

# ---- pas + sumar: limitele citite o dată, sumarul arată stopul
import tempfile  # noqa: E402
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    db = Path(d) / "m.db"
    c = sqlite3.connect(db)
    pm.migreaza(c)
    c.execute("CREATE TABLE acad_decizii (ts INTEGER, desk TEXT, model TEXT, h INTEGER, pozitii TEXT)")
    c.execute("CREATE TABLE spread_istoric (ts INTEGER, symbol TEXT, bid REAL, ask REAL)")
    for k in range(3):
        T = T0 + k * H
        c.execute("INSERT INTO spread_istoric VALUES (?,?,?,?)", (T, E, 2_999.0, 3_001.0))
        for model in pm.CONTURI:
            c.execute("INSERT INTO acad_decizii VALUES (?,?,?,?,?)", (T, "C02", model, 6, json.dumps([{"symbol": E, "sens": 1, "w_cro": 0.02}])))
    c.commit()
    nb = pm.pas(c, T0 + 3 * H, T0 + 3 * H)
    rows = [json.loads(x[0]) for x in c.execute("SELECT rezumat FROM pm_decizii")]
    c.close()
    ok(nb == 6 and all("stop_cont" in x and x["stop_cont"].get("cunoscut") for x in rows), "pas: fiecare decizie are starea stopului (6/6)")
    sm = pm.sumar(db, T0 + 3 * H)
    ok(all("stop_cont" in x and x["stop_cont"]["ultima"] is not None and x["stop_cont"]["tinte_blocate_de_stop"] == 0 for x in sm["conturi"]),
       "sumarul (/api/firma) arată stopul la ultima decizie și 0 creșteri blocate")

print(f"OK: {n} verificări")
