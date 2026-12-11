import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass

"""[CONT] P3 (mandatul 04 §4) — costul execuției pe fiecare ordin simulat: întârzierea și execuția, în pb și USD.

Testul verifică, pe o bază sintetică, că `contabilitate_executie`:
  1. aplică formulele mandatului: întârziere = sens × (mijloc_trimitere − preț_decizie) / preț_decizie, execuție =
     sens × (preț_execuție − mijloc_trimitere) / preț_decizie (în pb), cu sens −1 la vânzări, inclusiv la ieșiri;
  2. ia prețul deciziei din bara orară pe care a decis motorul (intrări), din nivelul stopului (ieșiri la stop), din
     minutul dinaintea termenului de 6 h (ieșirile de învățare), fără minute de DUPĂ termen (fără informații din viitor);
  3. acoperirea BTC are întârziere 0 prin construcție; o piață fără bară e numărată, dar „fără preț la decizie”;
  4. LONG și SHORT cu aceeași mișcare adversă au același cost (simetrie);
  5. la conturile firmei (`pm_*`): prețul deciziei din `pm_tinte.pret_ref`, execuțiile parțiale ponderate cu cantitatea,
     cantitatea rămasă raportată separat; comisionul stă separat, nu intră în pb;
  6. sesiunile după ora UTC; limita `pana_la_ms` exclude execuțiile de după;
  7. situația P&L (`contabilitate_pnl`) are blocul „cost_executie”.
Pică pe codul vechi (modulul `contabilitate_executie` nu există). Rulează: python tests/test_cont_22.py"""
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
TMP = tempfile.mkdtemp(prefix="pariuai_cont22_")
os.environ["PARIUAI_DATA"] = TMP

PASSED = []
H = 3_600_000
M = 60_000
T0 = 1796914800000                 # 10.12.2026 15:00 UTC
ZI = T0 - T0 % (24 * H)            # 10.12.2026 00:00 UTC


def ok(cond, name):
    if not cond:
        print("  ✘ PICAT:", name)
        sys.exit(1)
    PASSED.append(name)
    print("  ✔", name)


def aprox(a, b, tol=1e-6):
    return a is not None and b is not None and abs(float(a) - float(b)) <= tol


try:
    from pariuai import contabilitate_executie as ce  # noqa: E402
except Exception as e:  # codul vechi
    ok(False, f"modulul contabilitate_executie există ({e})")

from pariuai.company import positions  # noqa: E402

CALE = os.path.join(TMP, "a.db")
con = sqlite3.connect(CALE)
con.executescript("""
    CREATE TABLE IF NOT EXISTS trades (id INTEGER PRIMARY KEY, symbol TEXT, side INTEGER, size REAL, leverage REAL,
        entry_ts INTEGER, entry REAL, stop REAL, target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT,
        mode TEXT, why TEXT);
    CREATE TABLE IF NOT EXISTS jurnal_contabil (id INTEGER PRIMARY KEY, ts INTEGER, mod TEXT, simbol TEXT, tip TEXT,
        suma_usd REAL, trade_id INTEGER, nota TEXT);
    CREATE TABLE IF NOT EXISTS executii (ts INTEGER, mod TEXT, simbol TEXT, trade_id INTEGER, faza TEXT, sens INTEGER,
        cantitate REAL, pret_ref REAL, mijloc REAL, sursa_mijloc TEXT, pret_executie REAL, spread REAL, cost_usd REAL,
        cost_model_usd REAL);
    CREATE TABLE IF NOT EXISTS candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE IF NOT EXISTS candles_1m (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));
""")
A, B, C, BTC = "AAA/USD:USD", "BBB/USD:USD", "CCC/USD:USD", "BTC/USD:USD"
t_a_in, t_a_out = T0 + 10 * M, T0 + 3 * H + 5 * M
t_b_in = T0 + 30 * M
termen = t_b_in + 6 * H
t_b_out = termen + 20 * M
con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", [
    (A, T0 - H, 99, 100, 98, 100.0, 1), (A, T0 + 2 * H, 99, 100, 90, 96.0, 1),
    (B, T0 - H, 10, 10, 10, 10.0, 1), (B, t_b_out - t_b_out % H - H, 9, 9, 9, 9.0, 1)])   # bara orară: 9,0
con.executemany("INSERT INTO candles_1m VALUES (?,?,?,?,?,?,?)", [
    (B, termen - M, 9.5, 9.5, 9.5, 9.5, 1),            # minutul încheiat la termen: prețul deciziei de ieșire
    (B, termen + 5 * M, 1.0, 1.0, 1.0, 1.0, 1)])       # după termen: nu are voie să intre (viitor)
con.executemany("INSERT INTO trades (id, symbol, side, size, entry_ts, entry, stop, exit_ts, exit, reason, mode, why) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
                    (1, A, "long", 2, t_a_in, 101.06, 95.0, t_a_out, 93.9, "stop-loss", "simulare", "LONG (crește): x"),
                    (2, B, "short", 10, t_b_in, 9.897, 10.5, t_b_out, 9.603, "timp expirat", "simulare", "[învățare] SHORT (scade): y"),
                    (3, C, "long", 1, T0 + 40 * M, 5.0, 4.0, None, None, None, "simulare", "LONG")])
E = [  # ts, simbol, trade_id, faza, sens, cantitate, mijloc, pret_executie
    (t_a_in, A, 1, "intrare", 1, 2.0, 101.0, 101.06),
    (t_a_in + 10, BTC, None, "acoperire", -1, 0.01, 50000.0, 49990.0),
    (t_b_in, B, 2, "intrare", -1, 10.0, 9.9, 9.897),
    (T0 + 40 * M, C, 3, "intrare", 1, 1.0, 5.0, 5.001),
    (t_a_out, A, 1, "iesire", -1, 2.0, 94.0, 93.9),
    (t_b_out, B, 2, "iesire", 1, 10.0, 9.6, 9.603),
]
con.executemany("INSERT INTO executii (ts, mod, simbol, trade_id, faza, sens, cantitate, pret_ref, mijloc, sursa_mijloc, "
                "pret_executie, spread, cost_usd, cost_model_usd) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                [(ts, "simulare", s, tid, f, sn, q, mid, mid, "cotatie", px, 0.0, 0.0, 0.0) for ts, s, tid, f, sn, q, mid, px in E])
con.execute("INSERT INTO executii (ts, mod, simbol, trade_id, faza, sens, cantitate, pret_ref, mijloc, sursa_mijloc, pret_executie, "
            "spread, cost_usd, cost_model_usd) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (t_a_in, "real", A, 1, "intrare", 1, 2.0, 1.0, 1.0, "cotatie", 9.0, 0, 0, 0))     # alt mod: nu intră
con.executemany("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id) VALUES (?,?,?,?,?,?)", [
    (t_a_in, "simulare", A, "comision_intrare", -0.101, 1),
    (t_a_out, "simulare", A, "comision_iesire", -0.0939, 1),
    (t_a_in + 10, "simulare", BTC, "acoperire_comision", -0.25, None)])
con.commit()

# ---------------- 1–4: contul demo ----------------
d = ce.ordine_demo(con).set_index(["simbol", "faza"])
ok(len(d) == 6, "demo: 6 execuții în modul «simulare» (cea pe «real» nu intră)")
r = d.loc[(A, "intrare")]
ok(r["sursa_decizie"] == "close_bara" and aprox(r["pret_decizie"], 100.0) and aprox(r["intarziere_pb"], 100.0)
   and aprox(r["executie_pb"], 6.0) and aprox(r["intarziere_usd"], 2.0) and aprox(r["executie_usd"], 0.12),
   "intrare LONG: decizia pe bara de 100 → trimis la mijloc 101: întârziere +100 pb (2,00 USD), execuție +6 pb (0,12 USD)")
ok(aprox(r["comision_usd"], 0.101) and aprox(r["latenta_s"], 600.0),
   "intrare: comisionul din registru (0,101 USD) separat, latența 600 s de la închiderea barei")
r = d.loc[(A, "iesire")]
ok(r["sursa_decizie"] == "nivel_stop" and aprox(r["intarziere_pb"], 1e4 / 95) and aprox(r["executie_pb"], 0.1 / 95 * 1e4),
   "ieșire la stop (vânzare, sens −1): decizia = nivelul 95, mijloc 94 → întârziere +105,26 pb (alunecarea prin stop)")
r = d.loc[(B, "iesire")]
ok(r["sursa_decizie"] == "minut_termen" and aprox(r["pret_decizie"], 9.5) and aprox(r["intarziere_pb"], 0.1 / 9.5 * 1e4),
   "ieșire de învățare la termen: prețul minutului dinaintea termenului (9,5), nu bara (9,0) și nu minutul de după (1,0)")
ok(aprox(d.loc[(B, "intrare")]["intarziere_pb"], d.loc[(A, "intrare")]["intarziere_pb"])
   and d.loc[(B, "intrare")]["intarziere_pb"] > 0,
   "simetrie: SHORT cu prețul scăzut 1% înainte de trimitere costă tot +100 pb, ca LONG cu prețul crescut 1%")
r = d.loc[(BTC, "acoperire")]
ok(r["sursa_decizie"] == "executie" and aprox(r["intarziere_pb"], 0.0) and aprox(r["executie_pb"], 2.0)
   and aprox(r["comision_usd"], 0.25), "acoperirea BTC: întârziere 0 prin construcție, execuție +2 pb, comisionul ei")
r = d.loc[(C, "intrare")]
ok(r["sursa_decizie"] == "necunoscut" and r["intarziere_pb"] != r["intarziere_pb"],
   "piață fără bara deciziei: numărată, fără preț la decizie (nu se inventează)")

# ---------------- 5: conturile firmei ----------------
positions.migreaza(con)
con.execute("INSERT INTO pm_decizii VALUES ('d1', 'firma:x', ?, ?, 'cunoscuta', '{}')", (T0, T0))
con.executemany("INSERT INTO pm_tinte VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
    ("d1", A, 0, 0, 4, 4, 4, 4, 0, 50.0, "aprobat", ""), ("d1", B, 0, 0, -1, -1, -1, -1, 0, 20.0, "aprobat", "")])
con.executemany("INSERT INTO pm_ordine VALUES (?,?,?,?,?,?,?,?,?,?)", [
    ("o1", "d1", "firma:x", A, "deschidere", 4.0, 3.0, "partial", T0, None),
    ("o2", "d1", "firma:x", B, "deschidere", -1.0, -1.0, "executat", T0, T0)])
con.executemany("INSERT INTO pm_executii VALUES (?,?,?,?,?,?,?,?,?,?)", [
    ("o1:x0", "o1", "firma:x", A, T0, 1.0, 50.05, 50.0, 0.025, 0.0),
    ("o1:x1", "o1", "firma:x", A, T0 + H, 2.0, 50.55, 50.5, 0.0505, 0.0),
    ("o2:x0", "o2", "firma:x", B, T0, -1.0, 19.98, 20.0, 0.01, 0.0)])
con.commit()
f = ce.ordine_firma(con)
ok(len(f) == 3 and set(f["sursa_decizie"]) == {"pret_ref"}, "firma: 3 execuții, prețul deciziei din pm_tinte.pret_ref")
rep = ce.raport(con)
b = rep["conturi"]["firma:x"]
ok(aprox(b["intarziere_usd"], 1.0) and aprox(b["executie_usd"], 0.05 + 0.1 + 0.02)
   and aprox(b["total_pb_ponderat"], (1.0 + 0.17) / (150.0 + 20.0) * 1e4, 0.01),
   "firma: execuțiile parțiale ponderate cu cantitatea (întârziere 1,00 USD, execuție 0,17 USD, 68,82 pb pe 170 USD)")
ok(aprox(b["comision_usd"], 0.0855, 0.005) and b["cantitate_ramasa"]["ramase_contracte"] == 1.0
   and b["cantitate_ramasa"]["nefinalizate"] == 1,
   "firma: comisionul (0,0855 USD) și cantitatea rămasă (1 contract, 1 ordin parțial) stau separat")
dm = rep["conturi"]["demo"]
ok(dm["n"] == 6 and dm["cu_pret_decizie"] == 5 and aprox(dm["acoperire_date_pct"], 83.3)
   and set(dm["pe_faza"]) == {"intrare", "iesire", "acoperire"} and dm["intarziere_pb_p95"] is not None,
   "raport demo: acoperirea datelor 5/6 (83,3%), mediană și p95, pe fază")

# ---------------- 6: sesiuni, fără viitor ----------------
ok([ce.sesiune(ZI + h * H) for h in (6, 7, 13, 20, 23)] == ["asia", "europa", "sua", "seara", "seara"],
   "sesiunile după ora UTC: 06 asia, 07 europa, 13 sua, 20 și 23 seara")
ok(set(dm["pe_sesiune"]) <= {"asia", "europa", "sua", "seara"} and dm["pe_sesiune"]["sua"]["n"] >= 4,
   "raportul are blocul pe sesiune (intrările de la 15:10–15:40 UTC în «sua»)")
r2 = ce.raport(con, pana_la_ms=T0 + 45 * M)
ok(r2["conturi"]["demo"]["n"] == 4 and r2["conturi"]["firma:x"]["n"] == 2,
   "pana_la_ms: execuțiile de după limită nu intră (demo 4, firma 2)")
con.close()

# ---------------- 7: situația P&L ----------------
from pariuai.store import Store  # noqa: E402
from pariuai import contabilitate_pnl  # noqa: E402

st = Store(CALE)
sit = contabilitate_pnl.SituatiePnL(st, "simulare", 10000.0).situatie(2, 1, acum_ms=T0 + 8 * H)
ok("cost_executie" in sit and "eroare" not in sit["cost_executie"] and sit["cost_executie"]["conturi"]["demo"]["n"] == 6,
   "situația P&L (contabilitate_pnl) are blocul „cost_executie”")
ok(ce.text_scurt(sit["cost_executie"]).startswith("Costul execuției (simulat)"), "rândul scurt spune că e simulare")
st.conn.close()

print(f"OK: {len(PASSED)} verificări")
