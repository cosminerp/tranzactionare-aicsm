"""[M15 §7] Verificările corectate înaintea promovării: moneda din prețuri executabile, agentul de execuție condiționat de
semnalul curent, purjarea pe intervalele efective."""
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai import agent_executie as ag  # noqa: E402
from pariuai import raport_astazi as ra  # noqa: E402
from pariuai import valoare_creiere as vc  # noqa: E402

H = 3_600_000
n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


# 1) moneda: bid 99 / ask 101 neschimbate, comisioane totale 0,10 -> o unitate pierde 2,10 în AMBELE sensuri
fee = 0.10 / (101 + 99)          # comision proporțional, ales ca suma pe cele două laturi să fie 0,10
for s in (1, -1):
    v = ra.net_sens(s, 1.0, 100.0, 100.0, 0.01, 0.01, fee=fee)
    ok(abs(v - (-2.10)) < 1e-9, f"sensul {s:+d}: {v:+.2f} USD (nu +1,90 prin inversarea brutului)")
# reconstrucția pe registru: aceeași populație, abținerea = 0
from pariuai.store import SCHEMA  # noqa: E402
from pariuai.contabilitate import SCHEMA as CS  # noqa: E402
con = sqlite3.connect(":memory:")
con.executescript(SCHEMA)
for q in CS:
    con.execute(q)
T0 = 1_797_000_000_000
for i in range(4):
    sens = 1 if i % 2 == 0 else -1
    pi, po = 100 * (1 + sens * 0.0103), 100 * (1 - sens * 0.0103)
    con.execute("INSERT INTO trades (id, symbol, side, size, entry_ts, entry, stop, exit_ts, exit, pnl, reason, mode) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (i + 1, "A/USD:USD", "long" if sens > 0 else "short", 1.0, T0 + i * H, pi, 90, T0 + i * H + 60_000, po, 0, "x", "simulare"))
    for faza, px, ss in (("intrare", pi, sens), ("iesire", po, -sens)):
        con.execute("INSERT INTO executii (ts, mod, simbol, trade_id, faza, sens, cantitate, pret_ref, mijloc, pret_executie, spread, cost_usd) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (T0, "simulare", "A/USD:USD", i + 1, faza, ss, 1.0, 100, 100.0, px, 0.02, 1.0))
    for tip, v in (("comision_intrare", -pi * 0.0005), ("pnl_realizat", sens * (po - pi)), ("comision_iesire", -po * 0.0005)):
        con.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id) VALUES (?,?,?,?,?,?)", (T0, "simulare", "A/USD:USD", tip, v, i + 1))
m = ra.moneda(con, T0 - 1, T0 + 10 * H)
ok(abs(m["sistem_reconstruit_usd"] - m["sistem_usd"]) < 0.01, f"reconstrucția din bid / ask reproduce registrul: {m['sistem_usd']} / {m['sistem_reconstruit_usd']}")
ok(m["aleator"]["p95"] < 0 and m["abtinere_usd"] == 0, f"la preț constant, orice direcție aleatoare pierde costul: p95 {m['aleator']['p95']}")

# 2) agentul de execuție: după 8 observații, +100 pb și −100 pb nu mai dau aceeași alegere
est = {"grupa_folosita": "g", "imediat": {"n": 8, "abatere_fata_de_semnal_pb": -3.0},
       "limita": {"n": 8, "p_executare": 0.5, "castig_fata_de_imediat_daca_executat_pb": 4.0}}
a1, t1, e1 = ag.alege(100.0, 10.0, est)
a2, t2, e2 = ag.alege(-100.0, 10.0, est)
ok(a1 == "imediat" and a2 == "numerar", f"+100 pb → {a1} ({e1}); −100 pb → {a2} ({e2})")
ok(e1["limita"] == 0.5 * (97.0 + 4.0), "ordinul pasiv: probabilitate × (imediat + câștigul execuției), neexecutat = 0")

# 3) purjarea pe intervalul efectiv: 05:00 și 06:00 cu orizont 6 h se suprapun
M = pd.DataFrame({"ts": [5 * H, 6 * H, 11 * H, 12 * H], "symbol": ["A"] * 4})
P = vc.purjeaza(M, 6)
ok(list(P["ts"]) == [5 * H, 11 * H], f"păstrate {list(P['ts'] // H)} h (06:00 se suprapune cu 05:00; 12:00 cu 11:00)")
# 4) Kronos în fotografia deciziei; lipsa lui e marcată, nu e vot neutru
import os, tempfile  # noqa: E401,E402
from pariuai.store import Store  # noqa: E402
from pariuai import experiment_scenarii as es  # noqa: E402
d = tempfile.mkdtemp()
st = Store(os.path.join(d, "k.db"))
es.asigura(st)
for s, v in (("A", 0.3), ("B", None)):
    st.execute("INSERT INTO predictions (ts, symbol, voice, signal) VALUES (?,?,?,?)", (T0, s, "ansamblu", 0.1))
    if v is not None:
        st.execute("INSERT INTO predictions (ts, symbol, voice, signal) VALUES (?,?,?,?)", (T0, s, "kronos", v))
rows = es._decizie(st, [T0], pd.DataFrame({"ts": [T0, T0], "symbol": ["A", "B"], "mid0": [1.0, 1.0]}), T0 + 10 * H)
es.scrie_decizii(st, rows)
k = dict((s, (v, z)) for s, v, z in st.query("SELECT symbol, kronos, kronos_stare FROM lab_scenarii_kronos"))
ok(len(st.query("PRAGMA table_info(lab_scenarii_decizie)")) == 15, "tabelul principal rămâne cu 15 coloane (inserările poziționale existente nu se rup)")
ok(k == {"A": (0.3, "emis"), "B": (None, "lipsa")}, f"Kronos în fotografie: {k}")
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
