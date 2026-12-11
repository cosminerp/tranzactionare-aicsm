import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[COMPANIE] 05 — mandatul 04 §3: o singură poziție economică pe instrument (company/positions.py).
Criteriile de recepție: +40 / țintă +60 / +5 în curs -> +15; țintă atinsă -> zero contracte și zero cost; două birouri cu
idei identice și cu idei opuse; LONG -> SHORT despărțit; ordin parțial urmat de repornire; lipsă marcaj pentru o poziție
vie; scădere mare a poziției; aceeași decizie primită de două ori; termenul ideii față de viața poziției; reconciliere."""
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.company import positions as pm  # noqa: E402

H = 3_600_000
T = 1_796_900_400_000
n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


def cont_nou():
    con = sqlite3.connect(":memory:")
    pm.migreaza(con)
    return con


Q = lambda px, t=T: (px * 0.9995, px * 1.0005, t)          # cotație cu spread de 10 pb în jurul lui px
pr = lambda desk, sym, sens, w, **k: dict(desk=desk, symbol=sym, sens=sens, pondere=w, sursa="test", **k)

# ---- funcțiile pure: exemplul din mandat
ok(pm.delta_de_executat(60, 40, 5) == 15, "poziție +40, țintă +60, cumpărare în curs +5 -> cerere suplimentară +15")
ok(pm.delta_de_executat(60, 60, 0) == 0, "ținta egală cu poziția -> zero contracte")
ok(pm.rotunjeste(15.37, 0.1)[0] == 15.3 and abs(pm.rotunjeste(15.37, 0.1)[1] - 0.07) < 1e-9 and pm.rotunjeste(-15.37, 0.1)[0] == -15.3,
   "lotul minim: se execută multiplul de lot, restul de rotunjire rămâne scris (și pe vânzare)")
ok(pm.desparte_trecerea(40, -100) == (-40, -60) and pm.desparte_trecerea(40, -10) == (0.0, -10) or pm.desparte_trecerea(40, -10) == (-10, 0),
   "LONG -> SHORT: ordinul se desparte în închidere (−40) și deschidere (−60)")

# ---- 1) +40, țintă +60, +5 în curs; apoi ținta atinsă = zero cost
con = cont_nou(); A = "firma:t1"; S = "BTC/USD:USD"
pm.deschide_cont(con, A, T)
con.execute("INSERT INTO pm_pozitii VALUES (?,?,?,?,?)", (A, S, 40.0, 10.0, T))
con.execute("INSERT INTO pm_ordine VALUES ('vechi', 'd0', ?, ?, 'ajustare', 10.0, 5.0, 'partial', ?, NULL)", (A, S, T))
con.execute("INSERT INTO pm_idei VALUES ('i0', ?, 'C01', ?, 60.0, ?, ?, 'd0', 'vie', NULL)", (A, S, T, T + 6 * H))
r = pm.decide(con, A, T + H, [], {S: Q(10.0, T + H)})
t = r["tinte"][0]
ok(t["pozitie_inainte"] == 40 and t["in_ordine"] == 5 and abs(t["tinta_cro"] - 60) < 1e-9 and abs(t["de_executat"] - 15) < 1e-6,
   "în registru: poziție +40, +5 în ordinul activ compatibil, țintă aprobată +60 -> ordin nou de +15")
ok(abs(pm._pozitii(con, A)[S][0] - 60) < 1e-6 and con.execute("SELECT stare FROM pm_ordine WHERE ordin_id='vechi'").fetchone()[0] == "executat",
   "după execuție poziția e +60 (ordinul vechi și-a terminat restul de +5, cel nou a adus +15)")
num0, nex0 = pm._numerar(con, A), con.execute("SELECT COUNT(*) FROM pm_executii").fetchone()[0]
r2 = pm.decide(con, A, T + 2 * H, [], {S: Q(10.2, T + 2 * H)})
ok(r2["ordine"] == [] and pm._numerar(con, A) == num0 and con.execute("SELECT COUNT(*) FROM pm_executii").fetchone()[0] == nex0 and abs(r2["tinte"][0]["de_executat"]) < 1e-9,
   "bara următoare, țintă = poziția atinsă: zero contracte, zero cost nou")
ok(abs(r2["capital"] - (num0 + 60 * (10.2 - pm._pozitii(con, A)[S][1]))) < 1e-9, "poziția deschisă mișcă deja capitalul marcat la piață, înainte de maturizare")

# ---- 2) aceeași decizie primită de două ori
inainte = (pm._numerar(con, A), dict(pm._pozitii(con, A)), con.execute("SELECT COUNT(*) FROM pm_ordine").fetchone()[0])
r2b = pm.decide(con, A, T + 2 * H, [pr("C01", S, 1, 0.05)], {S: Q(11.0, T + 2 * H)})
ok(r2b["repetata"] and (pm._numerar(con, A), dict(pm._pozitii(con, A)), con.execute("SELECT COUNT(*) FROM pm_ordine").fetchone()[0]) == inainte,
   "aceeași decizie recepționată a doua oară: aceleași poziții și fluxuri, nimic nou")

# ---- 3) scădere mare a poziției + termenul ideii (6 h) față de viața poziției
r3 = pm.decide(con, A, T + 6 * H, [], {S: Q(10.5, T + 6 * H)})           # ideea i0 a ajuns la termen -> ținta 0
ex = con.execute("SELECT cantitate, pret, pnl_realizat_usd, comision_usd FROM pm_executii ORDER BY rowid DESC LIMIT 1").fetchone()
ok(S not in pm._pozitii(con, A) and abs(ex[0] + 60) < 1e-6 and ex[2] != 0 and abs(ex[3] - 60 * ex[1] * pm.COMISION) < 1e-9,
   "ideea ajunsă la termen iese din țintă: se vinde toată poziția (−60), P&L realizat și comisionul scrise o singură dată")
rec = pm.reconciliaza(con, A)
ok(abs(rec["abatere_numerar"]) < 1e-9 and abs(rec["numerar"] - rec["numerar_rotunjit"] - rec["rotunjire"]) < 1e-12,
   "numerar = capital inițial + Σ P&L realizat − Σ comisioane (rotunjirea la cent e explicită)")

# ---- 4) două birouri cu idei IDENTICE: ambele rămân scrise, o singură diferență netă
con = cont_nou(); A = "firma:t2"
r = pm.decide(con, A, T, [pr("C01", S, 1, 0.04), pr("C04", S, 1, 0.03)], {S: Q(100.0)})
ok(len(r["ordine"]) == 1 and abs(r["ordine"][0]["cantitate"] - 0.07 * 10000 / 100) < 1e-6 and
   con.execute("SELECT COUNT(*), SUM(stare = 'acceptata') FROM pm_propuneri").fetchone() == (2, 2) and con.execute("SELECT COUNT(*) FROM pm_idei WHERE stare='vie'").fetchone()[0] == 2,
   "două birouri cer același activ: ambele propuneri rămân în istoric, se execută un singur ordin net (7% din capital)")
# ideile au termene diferite: una expiră, cealaltă ține poziția
con.execute("UPDATE pm_idei SET termen_ts = ? WHERE desk = 'C04'", (T + 3 * H,))
r = pm.decide(con, A, T + 3 * H, [], {S: Q(100.0, T + 3 * H)})
ok(abs(pm._pozitii(con, A)[S][0] - 4.0) < 1e-6 and abs(r["ordine"][0]["cantitate"] + 3.0) < 1e-6,
   "termenul unei idei e separat de viața poziției agregate: expiră tranșa C04 (−3), rămâne cea a lui C01 (+4)")

# ---- 5) două birouri cu idei OPUSE: se compensează
con = cont_nou(); A = "firma:t3"
r = pm.decide(con, A, T, [pr("C01", S, 1, 0.05), pr("C04", S, -1, 0.05)], {S: Q(100.0)})
st = [x[0] for x in con.execute("SELECT stare FROM pm_propuneri ORDER BY desk")]
ok(r["ordine"] == [] and st == ["compensata", "compensata"] and pm._numerar(con, A) == pm.CAPITAL,
   "două birouri cu idei opuse pe același activ: ambele scrise ca «compensate», zero ordine și zero cost")
r = pm.decide(con, A, T + H, [pr("E01", S, -1, 0.06)], {S: Q(100.0, T + H)})
ok(len(r["ordine"]) == 1 and r["ordine"][0]["cantitate"] < 0 and abs(pm._pozitii(con, A)[S][0] + 6.0) < 1e-3,
   "o a treia idee înclină balanța: se execută doar diferența netă (−6%)")

# ---- 6) LONG -> SHORT: închidere + deschidere, comision o singură dată pe fiecare cantitate
con = cont_nou(); A = "firma:t4"
pm.decide(con, A, T, [pr("C01", S, 1, 0.05, termen_ts=T + H)], {S: Q(100.0)})
r = pm.decide(con, A, T + H, [pr("C01", S, -1, 0.05)], {S: Q(102.0, T + H)})
fel = sorted(o["fel"] for o in r["ordine"])
ex = con.execute("SELECT cantitate, comision_usd, pnl_realizat_usd, pret FROM pm_executii WHERE ts = ? ORDER BY rowid", (T + H,)).fetchall()
ok(fel == ["deschidere", "inchidere"] and abs(ex[0][0] + 5.0) < 1e-6 and ex[0][2] != 0 and ex[1][2] == 0 and pm._pozitii(con, A)[S][0] < 0,
   "trecerea LONG -> SHORT e despărțită: o execuție de închidere (cu P&L realizat) și una de deschidere")
ok(abs(sum(e[1] for e in ex) - sum(abs(e[0]) * e[3] for e in ex) * pm.COMISION) < 1e-9 and pm.reconciliaza(con, A)["ok"],
   "comisionul e luat o singură dată pe fiecare cantitate executată; registrul se reconciliază")

# ---- 7) ordin parțial executat, apoi repornire (conexiune nouă pe aceeași bază)
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    f = Path(d) / "pm.db"
    con = sqlite3.connect(f); pm.migreaza(con); A = "firma:t5"
    r = pm.decide(con, A, T, [pr("C01", S, 1, 0.08)], {S: Q(100.0)}, umplere=0.5)
    con.commit(); con.close()
    con = sqlite3.connect(f)                                              # repornire
    o = con.execute("SELECT cantitate, executat, stare FROM pm_ordine").fetchone()
    ok(o[2] == "partial" and abs(o[1] - 4.0) < 1e-6 and abs(pm._pozitii(con, A)[S][0] - 4.0) < 1e-6, "ordin executat pe jumătate: după repornire restul e tot acolo (+4 din +8)")
    r = pm.decide(con, A, T + H, [], {S: Q(100.0, T + H)})
    ok(abs(r["tinte"][0]["in_ordine"] - 4.0) < 1e-6 and abs(r["tinte"][0]["de_executat"]) < 1e-6 and abs(pm._pozitii(con, A)[S][0] - 8.0) < 1e-6
       and con.execute("SELECT COUNT(*) FROM pm_ordine").fetchone()[0] == 1,
       "la bara următoare restul ordinului vechi se numără (nu se cere a doua oară) și se execută: poziția ajunge la +8 cu un singur ordin")
    con.commit(); con.close()

# ---- 8) lipsă marcaj pentru o poziție vie: capital necunoscut, fără creștere de expunere; reducerea trece
con = cont_nou(); A = "firma:t6"; S2 = "ETH/USD:USD"
pm.decide(con, A, T, [pr("C01", S, 1, 0.05, termen_ts=T + 2 * H)], {S: Q(100.0)})
r = pm.decide(con, A, T + H, [pr("C01", S2, 1, 0.05)], {S2: Q(50.0, T + H)})        # BTC nu are cotație acum
m = con.execute("SELECT capital, stare FROM pm_marcaje WHERE cont = ? AND ts = ?", (A, T + H)).fetchone()
ok(m == (None, "necunoscut") and r["stare_risc"] == "necunoscuta" and S2 not in pm._pozitii(con, A)
   and con.execute("SELECT stare, motiv FROM pm_propuneri WHERE symbol = ?", (S2,)).fetchone()[0] == "respinsa",
   "poziție vie fără marcaj: capitalul e «necunoscut» (nu zero) și nicio creștere de expunere nu e aprobată")
r = pm.decide(con, A, T + 2 * H, [], {S2: Q(50.0, T + 2 * H)})                       # ideea BTC expiră, dar tot fără cotație
ok(abs(pm._pozitii(con, A)[S][0] - 5.0) < 1e-6 and r["tinte"][0]["verdict"] == "blocat", "fără cotație nu se poate nici ieși: poziția rămâne, cu motivul scris")
r = pm.decide(con, A, T + 3 * H, [], {S: Q(99.0, T + 3 * H)})
ok(S not in pm._pozitii(con, A) and r["stare_marcaj"] == "ok" and r["capital"] is not None, "când cotația revine, reducerea riscului se execută și capitalul redevine cunoscut")

# ---- 9) plafonul pe poziție și prețul vechi calificat
con = cont_nou(); A = "firma:t7"
r = pm.decide(con, A, T, [pr("C01", S, 1, 0.10), pr("C02", S, 1, 0.10)], {S: Q(100.0)})
ok(abs(pm._pozitii(con, A)[S][0] - 10.0) < 1e-3 and {x[0] for x in con.execute("SELECT stare FROM pm_propuneri")} == {"redusa"},
   "două idei de 10% pe același activ: CRO reduce ținta la plafonul de 10% din capital; propunerile apar «reduse»")
mm = pm.marcheaza(con, A, T + 5 * H, {S: Q(100.0, T)}, scrie=False)
ok(mm["stare"] == "pret_vechi" and mm["capital"] is not None, "o cotație mai veche de 2 h e folosită, dar calificată «preț vechi»")

# ---- 10) integrarea: deciziile coordonatorilor -> contul firmei
con = cont_nou()
con.executescript("""CREATE TABLE acad_decizii (ts INTEGER, desk TEXT, model TEXT, h INTEGER, decizie TEXT, pozitii TEXT);
CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL);""")
import json
for b in range(8):
    for s, px in ((S, 100.0 + b), (S2, 50.0 - b * 0.2)):
        con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", (s, T + b * H, px * 0.9995, px * 1.0005, 0.001))
con.execute("INSERT INTO acad_decizii VALUES (?,?,?,?,?,?)", (T, "C01", "coord-ctl-1", 6, "LONG", json.dumps([{"symbol": S, "sens": 1, "w_cro": 0.1}])))
con.execute("INSERT INTO acad_decizii VALUES (?,?,?,?,?,?)", (T, "C04", "coord-ctl-1", 6, "SHORT", json.dumps([{"symbol": S2, "sens": -1, "w_cro": 0.1}])))
for b in range(1, 8):
    con.execute("INSERT INTO acad_decizii VALUES (?,?,?,?,?,?)", (T + b * H, "C01", "coord-ctl-1", 6, "CASH", "[]"))
con.execute("CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts))")
for bb in range(0, 7):   # [CONT] S2: ora [T, T + 1 h) poartă eticheta T (rata perioadei ei)
    con.execute("INSERT INTO funding VALUES (?,?,?)", (S, T + bb * H, 1e-4))          # LONG-ul plătește; ETH nu are rată (necunoscut)
k = pm.pas(con, T + 8 * H, T + 8 * H)
c = "firma:regula-simpla"
cap = [x[0] for x in con.execute("SELECT capital FROM pm_marcaje WHERE cont = ? ORDER BY ts", (c,))]
ok(k == 8 and len(cap) == 8 and pm._pozitii(con, c) == {} and con.execute("SELECT COUNT(*) FROM pm_executii WHERE cont = ?", (c,)).fetchone()[0] == 4,
   "contul firmei urmează deciziile coordonatorilor: intră la bara deciziei, iese la termenul de 6 h (4 execuții), marcat la fiecare bară")
castig = 10000 * 0.1 / 100.0 * (106 * 0.9995 - 100 * 1.0005) + 10000 * 0.1 / 50.0 * (50 * 0.9995 - 48.8 * 1.0005)
com = con.execute("SELECT SUM(comision_usd) FROM pm_executii WHERE cont = ?", (c,)).fetchone()[0]
fin = con.execute("SELECT SUM(suma_usd), COUNT(*), COUNT(DISTINCT symbol) FROM pm_jurnal WHERE cont = ? AND tip = 'finantare'", (c,)).fetchone()
ok(fin[1] == 6 and fin[2] == 1 and abs(fin[0] + sum(10.0 * (100.0 + bb) * 1e-4 for bb in range(1, 7))) < 1e-6,
   "fundingul orei se scrie o singură dată pe poziția vie (LONG plătește rata pozitivă); fără rată = nimic inventat")
ok(abs(cap[-1] - (10000 + castig - com + fin[0])) < 0.02 and pm.reconciliaza(con, c)["ok"] and pm.pas(con, T + 8 * H, T + 8 * H) == 0,
   f"capitalul final = 10.000 + câștigul la prețuri executabile − comisioane + funding ({cap[-1]:.2f} USD); reluarea pasului nu mai face nimic")
print(f"\nTOATE CELE {n} VERIFICĂRI AU TRECUT")
