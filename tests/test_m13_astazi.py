"""[M13 §1] „Astăzi”: reconcilierea capitalului din două surse, descompunerea la cent, poziția deschisă la început, prețul
lipsă = provizoriu, conturile, moneda reproductibilă (1.000 de semințe), concluzia în cifre."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai import raport_astazi as ra  # noqa: E402
from pariuai.store import SCHEMA  # noqa: E402
from pariuai.contabilitate import SCHEMA as CSCHEMA  # noqa: E402

H = 3_600_000
n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


con = sqlite3.connect(":memory:")
con.executescript(SCHEMA)
for q in CSCHEMA:
    con.execute(q)
T0 = 1_797_000_000_000 - 30 * H
WS, WE = T0 + 10 * H, T0 + 20 * H
J = lambda ts, tip, s, sym=None, tid=None: con.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id) VALUES (?,?,?,?,?,?)",
                                                         (ts, "simulare", sym, tip, s, tid))
X = lambda ts, sym, tid, faza, sens, q, px: con.execute(
    "INSERT INTO executii (ts, mod, simbol, trade_id, faza, sens, cantitate, pret_executie, cost_usd) VALUES (?,?,?,?,?,?,?,?,?)",
    (ts, "simulare", sym, tid, faza, sens, q, px, 0.03))
J(T0, "capital_initial", 10_000.0)
# tranzacția 1: deschisă ÎNAINTE de fereastră, închisă în fereastră
con.execute("INSERT INTO trades (id, symbol, side, size, entry_ts, entry, stop, exit_ts, exit, pnl, reason, mode, why) VALUES (1,'A/USD:USD','long',10,?,100,95,?,110,99.45,'timp expirat','simulare','[învățare] x')",
            (T0 + 2 * H, T0 + 15 * H))
X(T0 + 2 * H, "A/USD:USD", 1, "intrare", 1, 10, 100.0); J(T0 + 2 * H, "comision_intrare", -0.5, "A/USD:USD", 1)
J(T0 + 12 * H, "finantare", -0.2, "A/USD:USD", 1)
X(T0 + 15 * H, "A/USD:USD", 1, "iesire", -1, 10, 110.0); J(T0 + 15 * H, "pnl_realizat", 100.0, "A/USD:USD", 1); J(T0 + 15 * H, "comision_iesire", -0.55, "A/USD:USD", 1)
# tranzacția 2: deschisă în fereastră, încă deschisă la final
con.execute("INSERT INTO trades (id, symbol, side, size, entry_ts, entry, stop, mode, why) VALUES (2,'B/USD:USD','long',2,?,50,49,'simulare','normal')", (T0 + 12 * H,))
X(T0 + 12 * H, "B/USD:USD", 2, "intrare", 1, 2, 50.0); J(T0 + 12 * H, "comision_intrare", -0.05, "B/USD:USD", 2)
# marcajele la capete
con.execute("INSERT INTO inregistrari (ts, symbol, mark) VALUES (?,?,?)", (WS - 60_000, "A/USD:USD", 105.0))
con.execute("INSERT INTO inregistrari (ts, symbol, mark) VALUES (?,?,?)", (WE - 60_000, "B/USD:USD", 52.0))
# instantaneele motorului (secunde), cu 2 cenți diferență de preț live
con.execute("INSERT INTO equity VALUES (?,?,?)", (WS // 1000 - 30, "simulare", 10_049.50))
con.execute("INSERT INTO equity VALUES (?,?,?)", (WE // 1000 - 30, "simulare", 10_102.72))
con.commit()
r = ra.reconciliere(con, WS, WE)
B = r["capital"]["B_registru_plus_evaluare"]
ok(B["initial"] == 10_049.5 and B["final"] == 10_102.7 and B["diferenta"] == 53.2, f"sursa B (registru + evaluare): {B}")
ok(r["descompunere_B"] == {"pnl_realizat": 100.0, "comision_intrare": -0.05, "comision_iesire": -0.55, "finantare": -0.2, "acoperire_pnl": 0.0,
                           "acoperire_comision": 0.0, "acoperire_finantare": 0.0, "ajustari": 0.0, "variatia_pozitiilor_deschise": -46.0},
   "descompunerea: realizat, ambele comisioane, finanțarea și variația pozițiilor deschise la început (50 → 4)")
ok(r["control_descompunere"]["rest_usd"] == 0.0, "suma componentelor = diferența de capital, la cent")
ok(r["capital"]["A_instantanee_motor"]["diferenta"] == 53.22 and r["capital"]["abatere_A_minus_B_usd"] == 0.02,
   "sursa A independentă (instantaneele motorului), abaterea A − B publicată la cent: 0,02 USD")
ok(r["spread_alunecare_informativ_usd"] == 0.06 and not r["provizoriu"], "spreadul / alunecarea informativ (nu se scad a doua oară); toate prețurile prezente")
ok(r["contributii_pe_simbol"]["A/USD:USD"] == round(100 - 0.55 - 0.2 - 50, 2) and r["contributii_pe_simbol"]["B/USD:USD"] == round(-0.05 + 4, 2),
   "contribuția pe simbol: registrul + variația evaluării")
# prețul lipsă ⇒ provizoriu
r2 = ra.reconciliere(con, WS, WE + 10 * H)
ok(r2["provizoriu"] and "B/USD:USD" in r2["evaluare_finala"]["fara_pret"], "marcajul prea vechi (> 3 h) și fără lumânări: rezultat provizoriu, simbolul listat")
# conturi și moneda
C = ra.conturi(con, WS, WE)
ok(C["exercitii_invatare"]["inchise"] == 1 and C["exercitii_invatare"]["net_total_usd"] == round(100 - 0.5 - 0.55 - 0.2, 2),
   "contul exercițiilor: netul complet (inclusiv comisionul de intrare dinaintea ferestrei)")
m1, m2 = ra.moneda(con, WS, WE), ra.moneda(con, WS, WE)
ok(m1 == m2 and m1["aleator"]["seminte"] == 1000, "comparatorul monedei: 1.000 de semințe, reproductibil")
ok(m1["sistem_usd"] == 98.75 and m1["mereu_long_usd"] == 98.75, "sistemul și „mereu long” pe aceleași intrări")
ok(abs(m1["aleator"]["medie_usd"] - (-1.05)) < 10, f"moneda: media în jurul costurilor ({m1['aleator']['medie_usd']})")
R = ra.calculeaza(con, WE, instalat_ms=WS)
ok(R["concluzie"].startswith("În ultimele 24 h capitalul a variat cu") and "zile independente" in R["concluzie"], R["concluzie"])
ok(set(R["ferestre"]) == {"zi_calendaristica", "ultimele_24h", "ultimele_7_zile", "de_la_instalarea_buildului"}, "cele patru ferestre")
ra.pas(con, WE)
ok(ra.pas(con, WE + 60_000).get("sarit"), "arhiva orară pe versiune, fără dubluri la repornire")

pl = ra.plafoane(con, WS - 20 * H, WE, 1.0)
ok(pl["motor"]["cresteri_verificate"] == 1 and pl["motor"]["respectat"], f"plafonul verificat la fiecare creștere cu capital cunoscut (prima intrare n-are încă instantaneu): {pl['motor']}")
pl = ra.plafoane(con, WS - 20 * H, WE, 0.05)
ok(not pl["motor"]["respectat"] and pl["motor"]["depasiri"], "depășirea plafonului e raportată cu momentul și tranzacția")
print("PLAFOANE OK")
# reluarea după repornire din punctul de control (cheia oră × versiune), pe un fișier real
import shutil, tempfile  # noqa: E401,E402
d = tempfile.mkdtemp()
f = Path(d) / "m.db"
dst = sqlite3.connect(f)
con.backup(dst)
dst.close()
c1 = sqlite3.connect(f); ra.pas(c1, WE + 2 * H, WS, 1.0); c1.close()            # proces 1 scrie ora
c2 = sqlite3.connect(f)                                                         # „repornire”: conexiune nouă
ok(ra.pas(c2, WE + 2 * H + 600_000, WS, 1.0).get("sarit") and ra.pas(c2, WE + 3 * H, WS, 1.0).get("ora") == (WE + 3 * H) // H * H,
   "după repornire: ora scrisă se sare, ora următoare se scrie (reluare din punctul de control)")
ok(ra.ultimul(c2)["arhiva"]["rapoarte"] == 3 and "creiere" in ra.ultimul(c2), "ultimul raport arhivat, cu versiunea și creierele")
c2.close()
shutil.rmtree(d, ignore_errors=True)
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
