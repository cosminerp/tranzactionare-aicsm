"""24.12.2026. Precizia vocilor pe context, calculată în proces separat: același tabel, bit cu bit; dacă procesul nu merge, motorul calculează singur.
Indexul nou `predictions(ts)`: aceleași răspunsuri, fără să se citească tot tabelul la fiecare întrebare despre o bară."""
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
T = Path(tempfile.mkdtemp(prefix="context_"))
os.environ["PARIUAI_DATA"] = str(T)
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import brain as B, context_separat as C, cost  # noqa: E402
from pariuai.store import Store  # noqa: E402

n, H = 0, 3_600_000
T0 = 1_797_000_000_000 // H * H


def ok(c, m):
    global n
    assert c, m
    n += 1
    print("ok:", m)


def biti(x):
    return {k: biti(v) for k, v in x.items()} if isinstance(x, dict) else x.hex() if isinstance(x, float) else x


rng = np.random.default_rng(4)
S = ["BTC/USD:USD"] + [f"P{i}/USD:USD" for i in range(20)]
st = Store(T / "memorie.db")
pret = {s: 100 * np.exp(np.cumsum(rng.normal(0, .01, 200))) for s in S}
st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", [(s, T0 + k * H, *([float(pret[s][k])] * 4), 1e4) for s in S for k in range(200)])
rows = []
for k in range(30, 190):
    for s in S:
        r = float(np.log(pret[s][k + 6] / pret[s][k]))
        for v in ("trend", "revenire", "relatii", "stiri", "maestri", "ml", "ansamblu"):
            rows.append((T0 + k * H, s, v, 6, 0.0 if v == "stiri" and k % 3 else float(np.clip(rng.normal(0, .3) + (5 * r if v == "ml" else 0), -1, 1)), 100., r, 1, k % 4))
st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, price, realized, evaluated, regime) VALUES (?,?,?,?,?,?,?,?,?)", rows)
st.execute(cost.SCHEMA_SPREAD)
st.executemany("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", [(s, T0 + k * H, float(pret[s][k]) * .999, float(pret[s][k]) * 1.001, .002) for s in S for k in range(200)])
st.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", [(T0 + k * H, s, 1., float(pret[s][k]), .001, 0., 1., 1.) for s in S for k in range(200)])
clase = {s: "actiuni" if i % 5 == 0 else "crypto" for i, s in enumerate(S)}
ACUM = T0 + 198 * H

a = B.precizie_context(st, ACUM, clase, 6)
b = C.calculeaza(st.path, ACUM, clase, 6)
ok(a["bare"] > 100 and len(a["voci"]) >= 5 and biti(a) == biti(b) and repr(a) == repr(b), f"proces separat: același tabel, bit cu bit ({a['bare']} bare, {len(a['voci'])} voci)")
gol = Store(T / "gol.db")
gol.execute(cost.SCHEMA_SPREAD)
ok(C.calculeaza(gol.path, ACUM, clase, 6) == {"bare": 0, "voci": {}} == B.precizie_context(gol, ACUM, clase, 6), "fără predicții: același răspuns gol")

cr = B.Brain(st, lambda: {})
cr._clase = clase
chemari = []
with patch.object(C, "calculeaza", side_effect=lambda *x: chemari.append(x) or b):
    ok(cr._precizie_context(ACUM, 6) == a and not chemari, "în teste și fără izolare: calculul rămâne în proces, ca înainte")
    st.izolare_istoric = True
    ok(cr._precizie_context(ACUM, 6) is b and chemari == [(st.path, ACUM, clase, 6)], "în aplicație: calculul merge în procesul separat")
for eroare in (RuntimeError("x"), TimeoutError()):
    with patch.object(C, "calculeaza", side_effect=eroare):
        ok(biti(cr._precizie_context(ACUM, 6)) == biti(a), f"procesul nu merge ({type(eroare).__name__}): același tabel, calculat în motor")
ok("calculată în motor" in st.query("SELECT msg FROM log ORDER BY rowid DESC LIMIT 1")[0][0], "și se notează în jurnal")
st.izolare_istoric = False
try:
    C.calculeaza(T / "nu_exista.db", ACUM, clase, 6)
    raise SystemExit("trebuia să dea eroare")
except RuntimeError as e:
    ok("contextul separat a eșuat" in str(e), "bază lipsă: eroare clară, nu un tabel gol")
ok(not (T / "nu_exista.db").exists(), "copilul nu creează și nu scrie nimic")

# ---------- indexul pe bară ----------
fara = sqlite3.connect(T / "fara.db")
st.conn.backup(fara)
fara.execute("DROP INDEX ix_pred_ts")
fara.commit()
t = T0 + 77 * H
INTREBARI = [("SELECT symbol, voice FROM predictions WHERE ts=?", (t,)), ("SELECT DISTINCT symbol FROM predictions WHERE ts = ? AND voice='ansamblu'", (t,)),
             ("SELECT symbol, voice, signal FROM predictions WHERE ts=? ORDER BY id", (t,)), ("SELECT MAX(ts) FROM predictions WHERE voice='ansamblu'", ()),
             ("SELECT MIN(ts) FROM predictions WHERE voice='ansamblu'", ()), ("SELECT ts, symbol, voice, signal FROM predictions WHERE ts >= ? AND ts <= ? ORDER BY id", (t - 4 * H, t)),
             ("SELECT DISTINCT ts FROM predictions WHERE voice='ansamblu' AND ts >= ? AND ts <= ? ORDER BY ts", (t - 40 * H, t)),
             ("SELECT MAX(ts) FROM predictions WHERE symbol=? AND ts <= ?", (S[3], t)), ("SELECT id, ts, symbol, horizon, price FROM predictions WHERE evaluated=0 AND ts + horizon * ? <= ?", (H, ACUM)),
             ("SELECT id, ts, symbol, voice, signal, horizon, realized FROM predictions WHERE evaluated=1 AND realized IS NOT NULL AND ts >= ? AND ts <= ? ORDER BY id", (t, ACUM))]
for sql, p in INTREBARI:
    assert st.conn.execute(sql, p).fetchall() == fara.execute(sql, p).fetchall(), sql
ok(True, f"{len(INTREBARI)} întrebări despre predicții: aceleași rânduri, în aceeași ordine, cu și fără index")
plan = " ".join(r[3] for r in st.conn.execute("EXPLAIN QUERY PLAN " + INTREBARI[0][0], (t,)))
ok("ix_pred_ts" in plan and "SCAN" in " ".join(r[3] for r in fara.execute("EXPLAIN QUERY PLAN " + INTREBARI[0][0], (t,))), "o bară se găsește direct; înainte se citea tot tabelul")
vechi = Store(T / "fara.db")
ok(vechi.query("SELECT COUNT(*) FROM sqlite_master WHERE name='ix_pred_ts'")[0][0] == 1, "o bază veche primește indexul la prima pornire")
for x in (st, gol, vechi):
    x.conn.close()
fara.close()
shutil.rmtree(T, ignore_errors=True)
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
