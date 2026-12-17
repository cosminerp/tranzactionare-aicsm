"""Mandatul 11 §4A (sesiunea principală): proba TEHNICĂ de capacitate, pe date sintetice (nu intră în rezultatul financiar
și nici în cele 620 de tranzacții primare). 360 de instrumente × 3 orizonturi = 1.080 de evaluări pe ciclu: acoperire
integrală, identificatori unici, paginare peste locul 30, corelații după locul 60, întârzierea unui lot (predicții expirate),
reînregistrarea după restart fără dubluri; apoi 31 de poziții simultane distincte, în limite, și poziția 32 refuzată
dintr-un motiv economic corect (bugetul de risc al zilei). Ordinul parțial + restartul pe registrele firmei: test_comp_05."""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

D = Path(tempfile.mkdtemp(prefix="capacitate_"))
os.environ["AITRADING_LUCRU"] = str(D)
ROOT = Path(__file__).resolve().parent.parent
_sys.path.insert(0, str(ROOT))
from pariuai import ciclu  # noqa: E402
from pariuai.risk import RiskGate, corelatii_pentru_dimensionare  # noqa: E402

n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        _sys.exit(1)
    n += 1
    print("ok:", m)


class Mag:                                              # magazin minim pentru Ciclu.salveaza
    def __init__(self, p):
        self.con = sqlite3.connect(p)

    def execute(self, q, par=()):
        self.con.execute(q, par)
        self.con.commit()

    def executemany(self, q, rows):
        self.con.executemany(q, rows)
        self.con.commit()


try:
    H = 3_600_000
    T = 1_796_972_400_000
    sim = [f"SY{i:03d}/USD:USD" for i in range(360)]
    ev = pd.DataFrame([{"symbol": f"{s}|h{h}", "ts": T, "semnal": 0.1, "consens": 3} for s in sim for h in (1, 3, 6)])
    ok(len(ev) == 1080 and ev["symbol"].is_unique, "1.080 de evaluări pe ciclu, fiecare cu identificator unic (simbol|orizont)")
    cy = ciclu.Ciclu(ev, listate=360, eligibile=360)
    cy.eliminate(ev["symbol"], ev["symbol"][ev.index % 7 == 0], "sub prag")
    m = Mag(str(D / "c.db"))
    cy.salveaza(m)
    cy.salveaza(m)                                       # restart / reînregistrare: aceeași cheie, fără dubluri
    con = m.con
    u = ciclu.ultimul(con)
    ok(u["analizate"] == 1080 and con.execute("SELECT COUNT(*) FROM ciclu_cauze").fetchone()[0] == 1080,
       "acoperire integrală: toate cele 1.080 de evaluări au cauza lor, o singură dată, și după reînregistrare")
    p0 = ciclu.lista(con, u["ciclu_id"], None, 0, 30)
    p1 = ciclu.lista(con, u["ciclu_id"], None, 1, 30)
    p35 = ciclu.lista(con, u["ciclu_id"], None, 35, 30)
    ok(p1["randuri"] and not ({r["simbol"] for r in p0["randuri"]} & {r["simbol"] for r in p1["randuri"]}) and len(p35["randuri"]) == 30,
       "paginarea trece de locul 30 (pagina 2 diferită, pagina 36 = rândurile 1.051–1.080)")

    rng = np.random.default_rng(4)
    ts = np.arange(0, 300 * H, H)
    baza = rng.normal(0, 0.01, len(ts))
    rows = []
    for i, s in enumerate(sim + ["VIU/USD:USD"]):
        r = baza if s in ("VIU/USD:USD", "SY300/USD:USD") else rng.normal(0, 0.01, len(ts))
        rows += [(s, int(t), float(c)) for t, c in zip(ts, 100 * np.exp(np.cumsum(r)))]
    candles = pd.DataFrame(rows, columns=["symbol", "ts", "c"])
    corr = corelatii_pentru_dimensionare(candles, sim, {"VIU/USD:USD": 1})
    g = RiskGate({"max_pozitii": 40, "levier_global": 3, "risc_pe_tranzactie_pct": 1.0, "stop_zilnic_pct": 3.0,
                  "stop_total_pct": 10.0, "levier_piete": {}, "stop_mult": 1.0},
                 10_000.0, 10_000.0, 10_000.0)
    carte = {"VIU/USD:USD": {"side": 1, "risk_usd": 100.0, "notional": 3000.0}}
    ok(corr.shape[0] == 361 and g.size("SY300/USD:USD", 100.0, 0.01, 50, carte, corr, 1, 1.0)[0] == 0,
       "corelații pentru toți cei 360 (și după locul 60): candidatul de pe locul 301, corelat cu poziția vie, e refuzat")

    # întârzierea unui lot: jumătate din predicții pe bara curentă, jumătate rămase pe bara anterioară → expirate
    (D / "servicii").mkdir()
    k = sqlite3.connect(str(D / "servicii" / "kronos.db"))
    k.executescript("""CREATE TABLE predictii (symbol TEXT, ts_sursa INTEGER, h INTEGER, inchidere REAL, prognoza REAL, ret_log REAL, vol48 REAL,
      semnal REAL, versiune TEXT, dispozitiv TEXT, disponibil_la INTEGER, prioritate TEXT, PRIMARY KEY (symbol, ts_sursa, h)) WITHOUT ROWID;
      CREATE TABLE puls (ts_sursa INTEGER PRIMARY KEY, eligibile INTEGER, prezise INTEGER, deficit INTEGER, vii INTEGER, urgente INTEGER,
      inceput INTEGER, sfarsit INTEGER, durata_s REAL, asteptare_max_bare INTEGER, asteptare_max_simbol TEXT, excluse_calitate INTEGER, nota TEXT);""")
    k.executemany("INSERT INTO predictii VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                  [(s, T if i < 180 else T - H, 6, 1, 1, 0, 0.01, 0.1, "v", "cuda:0", T, "rotatie") for i, s in enumerate(sim)])
    k.commit()
    k.close()
    from pariuai.engine import Engine

    class E:
        store = None
    e = E()
    ks = Engine._kronos_serviciu(e, T)
    ok(len(ks) == 180 and e._kronos_meta["expirate"] == 180, "lotul întârziat: 180 de predicții proaspete folosite, 180 marcate expirate")

    # 31 de poziții simultane distincte, în limite; a 32-a refuzată din motiv economic (bugetul de risc al zilei)
    g2 = RiskGate({"max_pozitii": 40, "levier_global": 3, "risc_pe_tranzactie_pct": 0.1, "stop_zilnic_pct": 3.15,
                   "stop_total_pct": 10.0, "levier_piete": {}, "stop_mult": 1.0},
                  100_000.0, 100_000.0, 100_000.0)
    indep = [s for s in sim if s != "SY300/USD:USD"][:40]
    corr_i = corelatii_pentru_dimensionare(candles, indep, {})
    book = {}
    for s in indep[:31]:
        res = g2.size(s, 100.0, 0.01, 50, book, corr_i, 1 if len(book) % 2 else -1, 1.0)
        assert res[0] > 0, (s, res)
        units, lev, sd = res
        book[s] = {"side": 1 if len(book) % 2 else -1, "risk_usd": units * 100.0 * sd, "notional": units * 100.0}
    tot_r = sum(p["risk_usd"] for p in book.values())
    tot_n = sum(p["notional"] for p in book.values())
    ok(len(book) == 31 and tot_r <= 100_000 * 0.0315 + 1e-6 and tot_n <= 300_000, f"31 de poziții distincte simultan, în limite (risc {tot_r:.0f} USD ≤ 3.150, noțional {tot_n:,.0f} ≤ 300.000)")
    r32 = g2.size(indep[31], 100.0, 0.01, 50, book, corr_i, 1, 1.0)
    ok(r32[0] == 0 and "bugetul de risc" in r32[1], f"poziția 32 e refuzată din motiv economic, nu din plafonul de număr ({r32[1]})")
    print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT (sintetic: nu intră în rezultatul financiar)")
finally:
    shutil.rmtree(D, ignore_errors=True)
