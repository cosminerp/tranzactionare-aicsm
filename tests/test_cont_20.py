import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass

"""[CONT] P2b (b), pasul 2 — capacitatea fundingului (noțional / interes deschis, noțional / volum 24 h).

Fundingul înregistrat e real în date, dar se încasează numai dacă poziția încape în piață. Testul verifică, pe o bază
sintetică, că `contabilitate_capacitate.raport`:
  1. ia interesul deschis și volumul din ULTIMA fotografie `inregistrari` dinaintea deciziei (o fotografie de după
     decizie, cu OI aproape zero, nu schimbă nimic: fără informații din viitor);
  2. pune „peste prag” o poziție de 166 USD pe o piață cu OI ≈ 1.069 USD și volum 221 USD (ca GBP pe 9.12),
     „în capacitate” una pe o piață cu OI 1.000.000 USD, „necunoscută” una fără fotografie înainte de decizie;
  3. Σ (în capacitate + peste prag + necunoscută) = fundingul total, la cent; nicio sumă din registre nu se schimbă;
  4. netul pozițiilor peste prag adună toate tipurile (brut / P&L, comisioane, spread, funding);
  5. contul demo (jurnal_contabil ← trades) și contul firmei (`finance.situatie` → „capacitate”) folosesc aceeași regulă;
  6. situația P&L a contului demo (`contabilitate_pnl`) are blocul „capacitate”.
Pică pe codul vechi (modulul `contabilitate_capacitate` nu există). Rulează: python tests/test_cont_20.py"""
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
TMP = tempfile.mkdtemp(prefix="pariuai_cont20_")
os.environ["PARIUAI_DATA"] = TMP

PASSED = []
H = 3_600_000
T0 = 1796914800000                 # 10.12.2026 07:00 UTC


def ok(cond, name):
    if not cond:
        print("  ✘ PICAT:", name)
        sys.exit(1)
    PASSED.append(name)
    print("  ✔", name)


try:
    from pariuai import contabilitate_capacitate as cc  # noqa: E402
except Exception as e:  # codul vechi
    ok(False, f"modulul contabilitate_capacitate există ({e})")

from pariuai.company import finance  # noqa: E402


def baza(cale):
    con = sqlite3.connect(cale)
    con.executescript("""
        CREATE TABLE inregistrari (ts INTEGER, symbol TEXT, last REAL, mark REAL, spread REAL, funding REAL, oi REAL, vol24 REAL);
        CREATE TABLE IF NOT EXISTS trades (id INTEGER PRIMARY KEY, symbol TEXT, side INTEGER, size REAL, leverage REAL,
            entry_ts INTEGER, entry REAL, stop REAL, target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT,
            mode TEXT, why TEXT);
        CREATE TABLE IF NOT EXISTS jurnal_contabil (id INTEGER PRIMARY KEY, ts INTEGER, mod TEXT, simbol TEXT, tip TEXT,
            suma_usd REAL, trade_id INTEGER, nota TEXT);
    """)
    f = [  # ts, simbol, last, mark, spread, funding, oi (contracte), vol24 (USD)
        (T0 - H, "GBP/USD:USD", 1.26, 1.30, 0.01, -0.001, 822.0, 221.0),          # OI ≈ 1.069 USD, volum 221 USD
        (T0 - H, "BTC/USD:USD", 90_000.0, 90_000.0, 0.0001, 0.00001, 1_000.0, 5e8),
        (T0 - H, "MARE/USD:USD", 1.0, 1.0, 0.001, -0.0005, 1_000_000.0, 5_000_000.0),
        (T0 + 2 * H, "MARE/USD:USD", 1.0, 1.0, 0.001, -0.0005, 1.0, 1.0),           # DUPĂ decizie: nu contează
        (T0 + 2 * H, "NOU/USD:USD", 1.0, 1.0, 0.001, -0.0005, 1_000_000.0, 5e6),    # numai după decizie: necunoscută
    ]
    con.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", f)
    con.commit()
    return con


print("[CONT] test_cont_20 — capacitatea fundingului")
con = baza(os.path.join(TMP, "a.db"))

# ---------------- 1–4: contul firmei (comp_registru, companie-v1) ----------------
finance.asigura(con)
N = 166.6667
reg = []
for simbol, fund, brut in (("GBP/USD:USD", 2.0, 5.0), ("MARE/USD:USD", 1.0, -3.0), ("NOU/USD:USD", 0.5, 1.0)):
    for tip, suma in (("brut", brut), ("comision", -0.17), ("spread", -0.30), ("funding", fund)):
        reg.append((T0, T0 + 6 * H, finance.MODEL, "C01", simbol, 1, tip, suma / N * 1e4, 0.1, N, suma, T0 + 6 * H))
con.executemany("INSERT INTO comp_registru VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", reg)
con.commit()
inainte = con.execute("SELECT COUNT(*), SUM(suma_usd) FROM comp_registru").fetchone()

r = cc.raport(con, cc.MODEL_FIRMA)
m = cc.participare(con, cc.randuri_funding(con, cc.MODEL_FIRMA)).set_index("simbol")
ok(abs(m.loc["MARE/USD:USD", "oi_usd"] - 1_000_000.0) < 1e-6 and abs(m.loc["MARE/USD:USD", "vol24"] - 5e6) < 1e-6,
   "OI și volumul din ultima fotografie dinaintea deciziei (cea de după decizie, OI = 1 USD, ignorată)")
ok(abs(m.loc["GBP/USD:USD", "oi_usd"] - 822 * 1.30) < 1e-6, "OI în USD = contracte × preț de marcaj (822 × 1,30)")
ok(abs(m.loc["GBP/USD:USD", "p_oi"] - N / (822 * 1.30)) < 1e-9 and abs(m.loc["GBP/USD:USD", "p_vol"] - N / 221) < 1e-9,
   f"GBP: p_oi = {m.loc['GBP/USD:USD', 'p_oi']:.3f}, p_vol = {m.loc['GBP/USD:USD', 'p_vol']:.3f} (peste 5%)")
ok(bool(m.loc["NOU/USD:USD", "necunoscuta"]), "piața fără fotografie înainte de decizie: capacitate necunoscută")
ok(r["peste_prag_usd"] == 2.0 and r["peste_prag_randuri"] == 1 and r["in_capacitate_usd"] == 1.0
   and r["necunoscuta_usd"] == 0.5 and r["necunoscuta_randuri"] == 1,
   "funding: 2,00 peste prag (GBP), 1,00 în capacitate, 0,50 necunoscut")
ok(abs(r["in_capacitate_usd"] + r["peste_prag_usd"] + r["necunoscuta_usd"] - r["funding_usd"]) < 0.01
   and abs(r["funding_usd"] - 3.5) < 1e-9, "Σ (în capacitate + peste prag + necunoscută) = fundingul total (3,50)")
ok(r["pozitii"] == 3 and r["pozitii_peste_prag"] == 1 and abs(r["net_peste_prag_usd"] - (5.0 - 0.17 - 0.30 + 2.0)) < 1e-9
   and abs(r["net_peste_prag_pe_tip"]["brut"] - 5.0) < 1e-9,
   f"netul pozițiilor peste prag adună toate tipurile: {r['net_peste_prag_usd']:+.2f} USD (brut +5,00)")
ok([p["simbol"] for p in r["piete_peste_prag"]] == ["GBP/USD:USD"], "piețele peste prag: GBP")
r_larg = cc.raport(con, cc.MODEL_FIRMA, prag=1.0)
ok(r_larg["peste_prag_usd"] == 0.0 and r["pondere_peste_prag"] > 0, "pragul se poate schimba la apel (100%: nimic peste)")
ok(con.execute("SELECT COUNT(*), SUM(suma_usd) FROM comp_registru").fetchone() == inainte,
   "registrul firmei neschimbat (raportul doar citește)")
s = finance.situatie(con, T0 + 7 * H)
ok("capacitate" in s and s["capacitate"]["peste_prag_usd"] == 2.0 and s["capacitate"]["cont"] == finance.MODEL,
   "finance.situatie (CFO) are blocul „capacitate” pentru companie-v1")
ok(cc.raport(con, cc.MODEL_FIRMA, pana_la_ms=T0)["randuri"] == 0, "pana_la_ms: nimic realizat după oră nu intră")

# ---------------- 5: contul demo (jurnal_contabil ← trades) ----------------
con.executemany("INSERT INTO trades (id, symbol, side, size, leverage, entry_ts, entry, exit_ts, exit, pnl, mode) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                [(1, "GBP/USD:USD", 1, 100.0, 3, T0, 1.30, T0 + 3 * H, 1.31, 1.0, "simulare"),      # 130 USD: peste
                 (2, "MARE/USD:USD", -1, 500.0, 3, T0, 1.00, T0 + 3 * H, 0.99, 5.0, "simulare")])   # 500 USD: în
con.executemany("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id) VALUES (?,?,?,?,?,?)",
                [(T0, "simulare", "GBP/USD:USD", "comision_intrare", -0.065, 1),
                 (T0 + H, "simulare", "GBP/USD:USD", "finantare", 0.40, 1),
                 (T0 + 3 * H, "simulare", "GBP/USD:USD", "pnl_realizat", 1.0, 1),
                 (T0 + H, "simulare", "MARE/USD:USD", "finantare", -0.25, 2),
                 (T0 + H, "simulare", "BTC/USD:USD", "acoperire_finantare", -0.01, None),
                 (T0 + H, "real", "MARE/USD:USD", "finantare", 9.0, 2)])                          # alt mod: nu intră
con.commit()
d = cc.raport(con, cc.DEMO)
ok(d["randuri"] == 2 and abs(d["funding_usd"] - 0.15) < 1e-9 and abs(d["peste_prag_usd"] - 0.40) < 1e-9
   and abs(d["in_capacitate_usd"] + 0.25) < 1e-9,
   "demo: finanțarea pe tranzacție (fără acoperire, fără alt mod), 0,40 peste prag (GBP 130 USD), −0,25 în capacitate")
ok(d["pozitii_peste_prag"] == 1 and abs(d["net_peste_prag_usd"] - (-0.065 + 0.40 + 1.0)) < 1e-9,
   "demo: netul tranzacției peste prag = comision + finanțare + P&L realizat")
con.close()

# ---------------- 6: situația P&L a contului demo ----------------
from pariuai.store import Store  # noqa: E402
from pariuai import contabilitate_pnl  # noqa: E402

st = Store(os.path.join(TMP, "a.db"))
sit = contabilitate_pnl.SituatiePnL(st, "simulare", 10000.0).situatie(2, 1, acum_ms=T0 + 4 * H)
ok("capacitate" in sit and "eroare" not in sit["capacitate"] and abs(sit["capacitate"]["peste_prag_usd"] - 0.40) < 1e-9,
   "situația P&L (contabilitate_pnl) are blocul „capacitate” al contului demo")
st.conn.close()

print(f"OK: {len(PASSED)} verificări")
