import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass

"""[CONT] S2 (mandatul 06 §3 P0; mandatul 09 C) — fundingul conturilor firmei verificat pe sursa oficială Kraken.

Testul verifică, pe o bază sintetică:
  1. `statie._id_kraken`: bitcoinul e PF_XBTUSD la Kraken Futures (altfel martorul BTC nu se citea deloc); restul neschimbat;
  2. `positions.aplica_finantare` decontează ora [L, L + 1 h) la L + 1 h cu rata ETICHETATĂ L (rata perioadei ei), nu cu
     rata orei care abia începe; după un gol de bare decontează fiecare oră ținută (o singură dată); suma exactă din
     rata ABSOLUTĂ oficială (`st_funding_oficial`) când există, altfel din tabela `funding`; rata lipsă peste tot =
     necunoscut, nimic inventat; reluarea barei nu mai scrie nimic; registrul rămâne reconciliat cu numerarul;
  3. `contabilitate_finantare_oficiala.raport`: orele deținute din execuții, orele decontate, suma oficială exactă
     (−cantitate × rata absolută), descompunerea abaterii în „eticheta orei” și „sursa ratei”, ratele peste ±0,50 %/h
     numărate în ambele surse, verdictele „confirmat” / „corectat” / „incomplet”;
  4. situația P&L are blocul „finantare_oficiala”.
Pică pe codul vechi (modulul `contabilitate_finantare_oficiala` nu există; vechea regulă folosea rata etichetată cu bara
de decontare). Rulează: python tests/test_cont_23.py"""
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
TMP = tempfile.mkdtemp(prefix="pariuai_cont23_")
os.environ["PARIUAI_DATA"] = TMP

PASSED = []
H = 3_600_000
T0 = 1796914800000                 # 10.12.2026 15:00 UTC


def ok(cond, name):
    if not cond:
        print("  ✘ PICAT:", name)
        sys.exit(1)
    PASSED.append(name)
    print("  ✔", name)


def aprox(a, b, tol=1e-9):
    return a is not None and b is not None and abs(float(a) - float(b)) <= tol


print("[CONT] test_cont_23 — fundingul firmei pe sursa oficială (S2)")

# ---------------- 1: identificatorul Kraken ----------------
from pariuai.company import statie  # noqa: E402

ok(statie._id_kraken("BTC/USD:USD") == "PF_XBTUSD", "BTC → PF_XBTUSD (identificatorul oficial Kraken Futures)")
ok([statie._id_kraken(s) for s in ("IOTX/USD:USD", "ETH/USD:USD", "NATGAS/USD:USD")] == ["PF_IOTXUSD", "PF_ETHUSD", "PF_NATGASUSD"],
   "celelalte identificatoare rămân neschimbate")

# ---------------- 2: decontarea pe ore în contul firmei ----------------
from pariuai.company import positions as pm  # noqa: E402

S, S2 = "AAA/USD:USD", "BBB/USD:USD"
CALE = os.path.join(TMP, "a.db")
con = sqlite3.connect(CALE)
con.executescript(pm.SCHEMA)
con.executescript("""
    CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE st_funding_oficial (symbol TEXT, ts INTEGER, absolut REAL, relativ REAL, PRIMARY KEY (symbol, ts)) WITHOUT ROWID;
    CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE IF NOT EXISTS jurnal_contabil (id INTEGER PRIMARY KEY, ts INTEGER, mod TEXT, simbol TEXT, tip TEXT,
        suma_usd REAL, trade_id INTEGER, nota TEXT);
""")
A = "firma:t"
pm.deschide_cont(con, A, T0)


def Q(px, ts):
    return (px * 0.999, px * 1.001, ts)


def bara(T, px):
    """O decizie procesată la bara T (rândul din pm_decizii, ca `decide`)."""
    con.execute("INSERT INTO pm_decizii VALUES (?,?,?,?,?,?)", (f"d{T}", A, T, T, "cunoscuta", "{}"))


# LONG 10 unități la T0 (execuția la bara T0), ca în contul firmei
bara(T0, 100.0)
con.execute("INSERT INTO pm_executii VALUES (?,?,?,?,?,?,?,?,?,?)", ("e1", "o1", A, S, T0, 10.0, 100.1, 100.0, 0.5, 0.0))
con.execute("INSERT INTO pm_pozitii VALUES (?,?,?,?,?)", (A, S, 10.0, 100.1, T0))
con.execute("INSERT INTO pm_jurnal (cont, ts, tip, symbol, suma_usd, exec_id) VALUES (?,?,?,?,?,?)", (A, T0, "comision", S, -0.5, "e1"))
# ratele: eticheta T0 = 1 pb (ora ținută [T0, T0+1h)), eticheta T0+1h = 9 pb (ora care abia începe)
con.executemany("INSERT INTO funding VALUES (?,?,?)", [(S, T0, 1e-4), (S, T0 + H, 9e-4), (S, T0 + 3 * H, 3e-4), (S, T0 + 4 * H, 4e-4)])
r = pm.aplica_finantare(con, A, T0 + H, {S: Q(100.0, T0 + H)})
fin = con.execute("SELECT ts, suma_usd FROM pm_jurnal WHERE cont = ? AND tip = 'finantare'", (A,)).fetchall()
ok(len(fin) == 1 and fin[0][0] == T0 + H and aprox(fin[0][1], -10 * 100.0 * 1e-4),
   f"ora [T0, T0+1h) decontată la T0+1h cu rata etichetată T0: −10 × 100 × 1 pb = −0,10 USD (nu −0,90 cu rata orei următoare; {fin})")
bara(T0 + H, 100.0)

# gol: barele T0+2h și T0+3h lipsesc (aplicația oprită); `funding` n-are eticheta T0+2h, sursa oficială o are
con.execute("INSERT INTO st_funding_oficial VALUES (?,?,?,?)", (S, T0 + 2 * H, 0.0201, 2e-4))
r = pm.aplica_finantare(con, A, T0 + 4 * H, {S: Q(110.0, T0 + 4 * H)})
fin = dict(con.execute("SELECT ts, suma_usd FROM pm_jurnal WHERE cont = ? AND tip = 'finantare' ORDER BY ts", (A,)).fetchall())
ok(sorted(fin) == [T0 + H, T0 + 2 * H, T0 + 3 * H, T0 + 4 * H],
   "după golul de bare, fiecare oră ținută e decontată o dată (T0+2h, T0+3h, T0+4h), nu una singură")
ok(aprox(fin[T0 + 2 * H], -10 * 110.0 * 9e-4) and aprox(fin[T0 + 3 * H], -10 * 0.0201)
   and aprox(fin[T0 + 4 * H], -10 * 110.0 * 3e-4),
   "orele din gol: eticheta T0+1h → 9 pb; T0+2h → suma oficială exactă −10 × 0,0201 USD (rata absolută); T0+3h → 3 pb")
ok(r["surse"] == {"funding": 2, "oficial": 1} and r["fara_rata"] == [], f"sursele ratei numărate: {r['surse']}")
n0 = con.execute("SELECT COUNT(*) FROM pm_jurnal").fetchone()[0]
r2 = pm.aplica_finantare(con, A, T0 + 4 * H, {S: Q(110.0, T0 + 4 * H)})
ok(con.execute("SELECT COUNT(*) FROM pm_jurnal").fetchone()[0] == n0 and r2["aplicat_usd"] == 0.0,
   "reluarea aceleiași bare nu mai scrie nimic (o singură dată pe cont, oră, instrument)")
bara(T0 + 4 * H, 110.0)

# a doua poziție fără nicio rată: necunoscută, nimic inventat
con.execute("INSERT INTO pm_executii VALUES (?,?,?,?,?,?,?,?,?,?)", ("e2", "o2", A, S2, T0 + 4 * H, -5.0, 49.9, 50.0, 0.1, 0.0))
con.execute("INSERT INTO pm_pozitii VALUES (?,?,?,?,?)", (A, S2, -5.0, 49.9, T0 + 4 * H))
con.execute("INSERT INTO pm_jurnal (cont, ts, tip, symbol, suma_usd, exec_id) VALUES (?,?,?,?,?,?)", (A, T0 + 4 * H, "comision", S2, -0.1, "e2"))
r3 = pm.aplica_finantare(con, A, T0 + 5 * H, {S: Q(110.0, T0 + 5 * H), S2: Q(50.0, T0 + 5 * H)})
ok(r3["fara_rata"] == [S2] and con.execute("SELECT COUNT(*) FROM pm_jurnal WHERE symbol = ? AND tip = 'finantare'", (S2,)).fetchone()[0] == 0
   and aprox(r3["aplicat_usd"], -10 * 110.0 * 4e-4),
   "fără rată în `funding` și în sursa oficială: poziția e numărată «fără rată», nimic inventat")
bara(T0 + 5 * H, 110.0)
rec = pm.reconciliaza(con, A)
ok(rec["ok"] and aprox(rec["finantare"], sum(x[0] for x in con.execute("SELECT suma_usd FROM pm_jurnal WHERE cont = ? AND tip = 'finantare'", (A,))), 1e-9),
   f"registrul firmei rămâne reconciliat cu numerarul (abatere {rec['abatere_numerar']:.2e} USD)")
con.commit()

# ---------------- 3: raportul pe sursa oficială ----------------
try:
    from pariuai import contabilitate_finantare_oficiala as fo  # noqa: E402
except Exception as e:  # codul vechi
    ok(False, f"modulul contabilitate_finantare_oficiala există ({e})")

B = "firma:vechi"
X = "IOTX/USD:USD"
con.execute("INSERT INTO pm_jurnal (cont, ts, tip, suma_usd) VALUES (?,?,?,?)", (B, T0, "capital_initial", 10000.0))
for k in range(0, 6):
    con.execute("INSERT INTO pm_decizii VALUES (?,?,?,?,?,?)", (f"b{k}", B, T0 + k * H, T0 + k * H, "cunoscuta", "{}"))
    con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", (X, T0 + k * H, 0.0039, 0.0041, 0.05))
# LONG 1.000.000 de unități (≈ 4.000 USD) ținute [T0, T0+4h), închise la T0+4h
con.execute("INSERT INTO pm_executii VALUES (?,?,?,?,?,?,?,?,?,?)", ("x1", "y1", B, X, T0, 1e6, 0.0041, 0.004, 0.0, 0.0))
con.execute("INSERT INTO pm_executii VALUES (?,?,?,?,?,?,?,?,?,?)", ("x2", "y2", B, X, T0 + 4 * H, -1e6, 0.0039, 0.004, 0.0, 0.0))
# ratele oficiale (absolută în USD pe unitate / oră; relativă), etichetele T0..T0+4h; IOTX are ore peste ±0,50 %/h
rel = {0: -0.008, 1: -0.009, 2: -0.004, 3: -0.002, 4: -0.006}
for k, rr in rel.items():
    con.execute("INSERT INTO st_funding_oficial VALUES (?,?,?,?)", (X, T0 + k * H, rr * 0.004, rr))
    con.execute("INSERT INTO funding VALUES (?,?,?)", (X, T0 + k * H, rr * 1.05))   # tickerul aplicației: +5 %
# registrul vechi: la decontarea T0+k a luat rata etichetată T0+k (a orei care abia începe), k = 1..4
for k in range(1, 5):
    con.execute("INSERT INTO pm_jurnal (cont, ts, tip, symbol, suma_usd) VALUES (?,?,?,?,?)",
                (B, T0 + k * H, "finantare", X, -1e6 * 0.004 * rel[k] * 1.05))
con.commit()
rap = fo.raport(con, conturi=[B])
d = rap["conturi"][B]["instrumente"][X]
exact = -1e6 * 0.004 * sum(rel[k] for k in range(0, 4))
ok(d["ore_detinute"] == 4.0 and d["ore_decontate"] == 4 and d["ore_detinute_nedecontate"] == 0 and d["ore_decontate_nedetinute"] == 0,
   "orele deținute din execuții (4) = orele decontate în registru (4)")
ok(aprox(d["oficial_exact_usd"], round(exact, 4), 1e-4), f"suma oficială exactă = −cantitate × rata absolută pe orele [T0, T0+4h): {exact:.4f} USD")
ok(aprox(d["app_usd"], round(-1e6 * 0.004 * 1.05 * sum(rel[k] for k in range(1, 5)), 4), 1e-4)
   and aprox(d["din_eticheta_usd"] + d["din_sursa_ratei_usd"], d["abatere_usd"], 2e-4),
   f"abaterea {d['abatere_usd']:+.4f} USD = eticheta orei {d['din_eticheta_usd']:+.4f} + sursa ratei {d['din_sursa_ratei_usd']:+.4f}")
ok(d["ore_peste_plafon_oficial"] == 2 and d["ore_peste_plafon_app"] == 2 and aprox(d["max_rata_oficial_pct"], 0.9),
   "ratele peste ±0,50 %/h numărate în ambele surse (oficial 2 ore din 4, max 0,90 %/h; aplicația 2 la eticheta veche)")
ok(d["verdict"] == "corectat" and aprox(d["suma_de_folosit_usd"], d["oficial_exact_usd"]),
   f"abatere {d['abatere_pct']:+.1f} % > 2 %: verdict «corectat», dovada folosește suma oficială")
# același registru, cu sumele exacte: «confirmat»
con.execute("DELETE FROM pm_jurnal WHERE cont = ? AND tip = 'finantare'", (B,))
for k in range(0, 4):
    con.execute("INSERT INTO pm_jurnal (cont, ts, tip, symbol, suma_usd) VALUES (?,?,?,?,?)", (B, T0 + (k + 1) * H, "finantare", X, -1e6 * 0.004 * rel[k]))
ok(fo.raport(con, conturi=[B])["conturi"][B]["instrumente"][X]["verdict"] == "confirmat", "sumele egale cu cele oficiale: verdict «confirmat»")
con.execute("DELETE FROM st_funding_oficial WHERE symbol = ? AND ts = ?", (X, T0 + 2 * H))
ro = fo.raport(con, conturi=[B])
ok(ro["conturi"][B]["instrumente"][X]["verdict"] == "incomplet" and ro["conturi"][B]["instrumente"][X]["ore_fara_oficial"] == 1
   and ro["verdict"] == "incomplet", "o oră deținută fără rata oficială: «incomplet» (nu se confirmă din jumătate de date)")
ok(fo.text_scurt(ro).startswith(f"{B} IOTX"), "rândul scurt numește contul și instrumentul")
con.commit()
con.close()

# ---------------- 4: situația P&L ----------------
from pariuai.store import Store  # noqa: E402
from pariuai import contabilitate_pnl  # noqa: E402

st = Store(CALE)
sit = contabilitate_pnl.SituatiePnL(st, "simulare", 10000.0).situatie(2, 1, acum_ms=T0 + 8 * H)
ok("finantare_oficiala" in sit and "eroare" not in sit["finantare_oficiala"] and B in sit["finantare_oficiala"]["conturi"],
   "situația P&L (contabilitate_pnl) are blocul „finantare_oficiala”")
st.conn.close()

print(f"OK: {len(PASSED)} verificări")
