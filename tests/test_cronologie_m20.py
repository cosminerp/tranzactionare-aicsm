"""M20 §3: cronologia deciziei se scrie la execuție (motorul real, bursa sintetică) și raportul separă informația consumată
înainte de intrare de costul execuției, pe grupe de întârziere, fără a împrumuta prețuri lipsă."""
import io, os, shutil, sqlite3, sys, tempfile, time
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
from pariuai import cronologie_m20 as cr  # noqa: E402

OK = True
def ok(c, m):
    global OK
    print(("ok: " if c else "PICAT: ") + m); OK = OK and bool(c)

H = 3_600_000
# 1) raportul pe date sintetice: bara închisă la 100, cotația deciziei 101 (20 min mai târziu), execuția 101,1, scadența 102
con = sqlite3.connect(":memory:")
con.executescript("CREATE TABLE candles (symbol TEXT, ts INTEGER, c REAL); CREATE TABLE exec_cotatii (symbol TEXT, ts INTEGER, bid REAL, ask REAL);")
B = (int(time.time() * 1000) // H - 10) * H
con.executemany("INSERT INTO candles VALUES (?,?,?)", [("X", B, 100.0), ("X", B + 6 * H, 102.0)])     # bara B se închide la 100; bara B+6H la 102
con.execute("INSERT INTO exec_cotatii VALUES ('X', ?, 102.95, 103.05)", (B + H + 20 * 60_000 + 6 * H,))
cr.inregistreaza(con, decizie_id="X:1:1", simbol="X", sens=1, bara_ts=B, inchidere_ts=B + H, ultim_input_ts=B + H, decizie_ts=B + H + 20 * 60_000,
                 origine="bară", bid=100.95, ask=101.05, px_executie=101.1, trade_id=1, stare="executat", orizont_h=6, calcul_ms=1200.0)
cr.inregistreaza(con, decizie_id="X:2:1", simbol="X", sens=1, bara_ts=B, inchidere_ts=B + H, decizie_ts=B + H + 25 * 60_000, origine="bară",
                 bid=100.95, ask=101.05, stare="esuat", motiv="ordin căzut", orizont_h=6)
R = cr.raport(con)
t = R["randamente"]["toate_pb"]
import math
ok(abs(t["inchidere_la_scadenta"] - math.log(102 / 100) * 1e4) < 0.01 and abs(t["cotatie_la_scadenta"] - math.log(102 / 101) * 1e4) < 0.01,
   f"de la închidere {t['inchidere_la_scadenta']:.1f} pb vs de la cotația deciziei {t['cotatie_la_scadenta']:.1f} pb")
ok(abs(R["consumat_inainte_de_intrare_pb"] - (math.log(102 / 100) - math.log(102 / 101)) * 1e4) < 0.01, f"consumat înainte de intrare: {R['consumat_inainte_de_intrare_pb']} pb")
ok(abs(R["costul_executiei_pb"] - math.log(101.1 / 101) * 1e4) < 0.01 and t["cotatie_orizont_intreg"] is not None, f"costul execuției {R['costul_executiei_pb']} pb; orizont întreg din cotații")
ok("15–30 min" in R["randamente"]["pe_intarziere"] and R["refuzate"] == 1, "grupa de întârziere 15–30 min; refuzul înregistrat")
# [M21] prima cotație DUPĂ momentul cerut, nu cea mai apropiată în valoare absolută
ts_tot = B + H + 20 * 60_000 + 6 * H
con.execute("DELETE FROM exec_cotatii")
con.execute("INSERT INTO exec_cotatii VALUES ('X', ?, 90.0, 90.0)", (ts_tot - 30_000,))          # cu 30 s înainte: mai apropiată, dar interzisă
con.execute("INSERT INTO exec_cotatii VALUES ('X', ?, 104.0, 104.0)", (ts_tot + 90_000,))        # prima după
R3 = cr.raport(con)
ok(abs(R3["randamente"]["toate_pb"]["cotatie_orizont_intreg"] - math.log(104 / 101) * 1e4) < 0.01, "prima cotație după scadență (nu cea dinainte)")
ok(R3["consumat_inainte_de_intrare"]["n"] == 1 and R3["miscarea_pietei_pana_la_intrare_pb"]["n"] == 1 and R3["latenta"]["din_care_calcul_ms_mediana"] == 1200,
   "diferențe pereche pe aceeași populație; mișcarea pieței separată de latența calculului")
ok(R3["cost_intrare_pb"]["n"] == 1 and R3["cost_episod_intreg_pb"]["lipsa_finantare"] == 1, "costul intrării separat; episodul întreg fără finanțare → lipsă, nu zero")
con.execute("DELETE FROM exec_cotatii")
R2 = cr.raport(con)
ok(R2["randamente"]["lipsa"]["cotatie_orizont_intreg"] == 1, "fără cotația de la orizontul întreg: lipsă marcată, nu împrumutată")
# 2) motorul real: fiecare execuție a portofoliului scrie cronologia
with tempfile.TemporaryDirectory() as work:
    os.environ["AITRADING_LUCRU"] = work
    from test_ai_17 import _engine, TMP  # noqa: E402
    try:
        with redirect_stdout(io.StringIO()):
            e, ex = _engine()
            e.s = dict(e.s, profil_m15=True, exercitii_cu_estimare_negativa=True, orizont_bare=6, tinere_max_bare=24, mod="simulare", pornit=True, acoperire_btc=False)
            e.tick(); e.fast_test = False
            from pariuai.company import academy
            sec = 1796803200; tt = sec * 1000
            dd, bb = [], []
            for m in e.markets:
                sym = m["symbol"]
                e.tickers[sym] = dict(bid=99.98, ask=100.02, spread=.0004, vol24=10_000_000, mid=100, funding=0, ts=sec, last=100.)
                e.prices[sym] = 100.
                dd.append(dict(symbol=sym, ts=tt, miscare_asteptata=0., semnal=0., atr_pct=.02, vol24=.002))
                bb.extend(dict(symbol=sym, ts=tt + i * 3600000, c=100.) for i in range(-240, 0))
            with patch("time.time", return_value=sec + 120), patch.object(academy, "_us_deschis", return_value=True):
                from pariuai.cost import scor_economic
                e._trade_impl(scor_economic(pd.DataFrame(dd), e.tickers, None, 6), pd.DataFrame(bb), None, None)
            n = e.store.conn.execute("SELECT COUNT(*), SUM(stare = 'executat'), MIN(origine), MIN(decizie_ts - inchidere_ts), MIN(px_executie) FROM m20_cronologie").fetchone()
        ok(n[0] == len(e.broker.positions) and n[1] == n[0] and n[2] == "bară" and n[4] is not None,
           f"motor: o cronologie pe fiecare execuție, cu originea și prețul execuției ({n})")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
print("REZULTAT:", "TOATE OK" if OK else "EȘEC")
sys.exit(0 if OK else 1)
