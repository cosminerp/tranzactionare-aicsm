"""Mandatul 19 §1 — selecția fără avantaj: egalitatea nu mai înseamnă LONG, absența nu e zero, laboratorul echilibrează sensul
exercițiilor fără preferință, contul economic se abține (zero ordine, zero cost) când niciun sens nu e pozitiv."""
import io
import os
import shutil
import sqlite3
import sys
import tempfile
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from pariuai import portofoliu_m15 as pf, politici_m17 as p17  # noqa: E402

OK = True


def ok(c, m):
    global OK
    print(("ok: " if c else "PICAT: ") + m)
    OK = OK and bool(c)


# 1) alegerea sensului
ok(pf.alege_sens(-20.0, -20.0)[2] == "neutru" and pf.alege_sens(-20.0, -20.0)[0] == 0, "estimări egale negative: NEUTRU, nu LONG")
ok(pf.alege_sens(0.0, 0.0)[2] == "neutru", "semnal zero (0 / 0): NEUTRU")
ok(pf.alege_sens(-20.04, -20.0)[2] == "neutru", "scoruri care se rotunjesc la aceeași valoare: NEUTRU")
ok(pf.alege_sens(-19.4, -20.0)[:2] == (1, -19.4) and pf.alege_sens(-20.0, -19.4)[:2] == (-1, -19.4), "diferență ≥ 0,5 pb: sensul mai bun, în ambele direcții")
ok(pf.alege_sens(-30.0, 12.0)[:2] == (-1, 12.0), "direcție inversată (SHORT mai bun): SHORT")
# 2) echilibrarea: reproductibilă, nu alfabetică, reduce expunerea grupului
ok(pf.sens_echilibrat(5.0, "A", 1) == -1 and pf.sens_echilibrat(-5.0, "A", 1) == 1, "dezechilibru LONG → SHORT și invers")
sensuri = [pf.sens_echilibrat(0.0, f"S{i}/USD:USD", 1797000000000) for i in range(400)]
ok(abs(sum(sensuri)) < 60 and sensuri == [pf.sens_echilibrat(0.0, f"S{i}/USD:USD", 1797000000000) for i in range(400)],
   f"la echilibru: hash reproductibil, aproximativ jumătate în fiecare sens ({Counter(sensuri)})")
alf = [pf.sens_echilibrat(0.0, s, 1797000000000) for s in sorted(["AAA", "BBB", "CCC", "DDD", "EEE", "FFF"])]
ok(len(set(alf)) == 2, "ordinea alfabetică nu creează o preferință de sens")

# 3) candidații M17: absența nu e zero, egalitatea nu e LONG
tk = {s: {"bid": 99.98, "ask": 100.02, "spread": .0004, "vol24": 10_000_000, "mid": 100, "funding": 0, "ts": 1e12} for s in ("A", "B", "C")}
d = pd.DataFrame([dict(symbol="A", ts=1, e_long_pb=-20.0, e_short_pb=-20.0, atr_pct=.02, vol24=.002),
                  dict(symbol="B", ts=1, e_long_pb=float("nan"), e_short_pb=-5.0, atr_pct=.02, vol24=.002),
                  dict(symbol="C", ts=1, e_long_pb=-30.0, e_short_pb=-10.0, atr_pct=.02, vol24=.002)])
C = p17.candidati(d, tk, None, 1e12)
ok(set(C["symbol"]) == {"A", "C"}, "valoarea lipsă exclude candidatul (nu devine 0)")
ok(C.set_index("symbol").loc["A", "eticheta"] == "neutru" and C.set_index("symbol").loc["C", "side"] == -1, "M17: egalitatea etichetată neutru; SHORT ales când e mai bun")

# 4) contul economic: niciun sens pozitiv → zero ordine, zero cost (laboratorul continuă)
con = sqlite3.connect(":memory:")
T = 1_767_225_600_000
syms = [f"N{i}/USD:USD" for i in range(12)]
tk = {s: {"bid": 99.98, "ask": 100.02, "spread": .0004, "vol24": 10_000_000, "mid": 100, "funding": f, "ts": T / 1000}
      for s, f in zip(syms, [0.0001, -0.0001] * 6)}
dn = pd.DataFrame([dict(symbol=s, ts=T, e_long_pb=-20.0, e_short_pb=-20.0, cost_pb=20, atr_pct=.02, vol24=.002, stiri=0.0) for s in syms])
bars = pd.concat([pd.DataFrame({"symbol": s, "c": [100.0 - 0.01 * k for k in range(240)], "ts": [T + k * 3_600_000 for k in range(-240, 0)]}) for s in syms])
o = p17.pas(con, acum_ms=T, bara_ts=T, decided=dn, candles=bars, tickers=tk, markets=[], s={"orizont_bare": 6})
ok(o["economic"]["intrari"] == 0 and abs(p17._numerar(con, "economic") - p17.CAPITAL0) < 1e-12,
   "caz neutru (preț în scădere, finanțare cu ambele semne): contul economic 0 ordine, 0 cost")
lab = Counter(r[0] for r in con.execute("SELECT sens FROM m17_poz WHERE politica = 'corectat'"))
ok(sum(lab.values()) >= 10 and lab[1] > 0 and lab[-1] > 0, f"laboratorul („corectat”) continuă exercițiile, în ambele sensuri ({dict(lab)})")

# 5) motorul real (bursa sintetică a proiectului): caz neutru → exerciții echilibrate, nu 12 LONG
with tempfile.TemporaryDirectory() as work:
    os.environ["AITRADING_LUCRU"] = work
    from test_ai_17 import _engine, TMP  # noqa: E402
    try:
        with redirect_stdout(io.StringIO()):
            e, ex = _engine()
            e.s = dict(e.s, profil_m15=True, orizont_bare=6, tinere_max_bare=24, mod="simulare", pornit=True, acoperire_btc=False,
                       exercitii_cu_estimare_negativa=True)     # testul măsoară echilibrul exercițiilor: politica veche, explicit
            e.tick()
            e.fast_test = False
            from pariuai.company import academy
            sec = 1796803200
            t = sec * 1000
            dd, bb = [], []
            for m in e.markets:
                sym = m["symbol"]
                e.tickers[sym] = dict(bid=99.98, ask=100.02, spread=.0004, vol24=10_000_000, mid=100, funding=0, ts=sec, last=100.)
                e.prices[sym] = 100.
                dd.append(dict(symbol=sym, ts=t, miscare_asteptata=0., semnal=0., atr_pct=.02, vol24=.002))
                bb.extend(dict(symbol=sym, ts=t + i * 3600000, c=100.) for i in range(-240, 0))
            with patch("time.time", return_value=sec), patch.object(academy, "_us_deschis", return_value=True):
                from pariuai.cost import scor_economic
                sc = scor_economic(pd.DataFrame(dd), e.tickers, None, 6)
                e._trade_impl(sc, pd.DataFrame(bb), None, None)
                sens = Counter(p["side"] for p in e.broker.positions.values())
                n_dec = e.store.conn.execute("SELECT COUNT(*), SUM(eticheta = 'neutru'), SUM(ales) FROM m19_decizii").fetchone()
        ok(sum(sens.values()) >= 10 and abs(sens[1] - sens[-1]) <= 2, f"motor: exercițiile neutre echilibrate pe sens ({dict(sens)}), înainte 12 LONG / 0 SHORT")
        ok(n_dec[0] == len(e.markets) and n_dec[1] == n_dec[0] and n_dec[2] == sum(sens.values()),
           f"instrumentarea: ambele estimări salvate pentru toți candidații, cu eticheta și alegerea ({n_dec})")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)

# 6) sursele rezultatului (A − M), aceleași valori ca audit19.py din pachetul M19
from pariuai import audit_m19  # noqa: E402
H = 3_600_000
c = sqlite3.connect(":memory:")
c.executescript("""CREATE TABLE m15_intentii(trade_id, bara_ts, simbol, sens, tip, stare);
CREATE TABLE trades(id, entry_ts, symbol, side, mode);
CREATE TABLE lab_scenarii(symbol, ts, h, net_long_pb, net_short_pb);""")
for i, (l, r, s_) in enumerate([(30, -70, 1), (-10, -30, -1), (-80, 40, 1), (None, None, 1), (50, -90, 1)]):
    c.execute("INSERT INTO m15_intentii VALUES (?, 0, ?, ?, 'avantaj', 'executat')", (i, str(i), s_))
    c.execute("INSERT INTO trades VALUES (?, ?, ?, ?, 'simulare')", (i, H + (62000 if i == 4 else 20), str(i), "long" if s_ == 1 else "short"))
    c.execute("INSERT INTO lab_scenarii VALUES (?, 0, 6, ?, ?)", (str(i), l, r))
z = audit_m19.surse(c)
g = z["grupe"]["toate"]
ok(g["n"] == 3 and g["moneda_pb"] == -20 and g["ales_pb"] == -26.67 and g["contributie_sens_pb"] == -6.67 and g["niciun_sens_profitabil"] == 1
   and g["numai_opusul_profitabil"] == 1 and sum(z["excluderi"].values()) == 2, f"A − M pe aceleași decizii, cu excluderile numărate: {g}")

print("REZULTAT:", "TOATE OK" if OK else "EȘEC")
sys.exit(0 if OK else 1)
