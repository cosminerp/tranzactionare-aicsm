"""[M13 §2] oglinda D cu netul complet: preț constant + taxe + funding cunoscut; gap peste stop; reluare fără execuție
înaintea intrării și fără dublare; motivul fiecărei intrări omise."""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai import comparatie_m11 as cm  # noqa: E402

H = 3_600_000
n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


class _S:
    def __init__(self):
        self.con = sqlite3.connect(":memory:")

    def execute(self, q, a=()):
        self.con.execute(q, a); self.con.commit()

    def query(self, q, a=()):
        return self.con.execute(q, a).fetchall()


def mediu():
    st = _S()
    st.execute("CREATE TABLE trades (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER, "
               "entry REAL, stop REAL, target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT)")
    st.execute("CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts))")
    return st, cm.ConturiM11(st)


T0 = 20_000 * 24 * H
SYM = "A/USD:USD"
bar = lambda T, h, l, c: pd.DataFrame({"symbol": [SYM], "h": [h], "l": [l], "c": [c]})
gol = pd.DataFrame(columns=["symbol", "semnal", "consens"])
S = {"prag_semnal": 0.35, "risc_pe_tranzactie_pct": 1.0, "stop_zilnic_pct": 100.0, "stop_total_pct": 100.0, "max_pozitii": 30, "levier_global": 50}

# 1. preț constant, taxe pozitive, funding cunoscut: net = −taxa intrare − taxa ieșire + funding
st, m = mediu()
st.execute("INSERT INTO trades (symbol, side, size, entry_ts, entry, stop, mode, why) VALUES (?,?,?,?,?,?,?,?)",
           (SYM, "long", 10.0, T0 + H + 60_000, 100.0, 97.0, "simulare", "[învățare] test"))
for k in range(1, 30):
    st.execute("INSERT INTO funding VALUES (?,?,?)", (SYM, T0 + k * H, 0.0001))
for k in range(0, 28):
    m.pas(T0 + k * H, gol, gol, gol, gol, bar(T0 + k * H, 100.0, 100.0, 100.0), pd.DataFrame(columns=["ts", "symbol", "c"]), S, {SYM: 0.0}, 1.0)
r = st.query("SELECT pnl_usd, t1, motiv FROM m11_inchise WHERE cont = 'D_invatare_24h'")
t0, t1 = T0 + H + 60_000, r[0][1]
fund = -1 * 10.0 * 100.0 * sum(0.0001 for k in range(1, 30) if t0 < T0 + k * H <= t1)
asteptat = -1000.0 * cm.FEE - 10.0 * (100.0 * (1 - cm.SLIP)) * cm.FEE + 10 * (100.0 * (1 - cm.SLIP) - 100.0) + fund
ok(r and r[0][2] == "timp expirat" and abs(r[0][0] - asteptat) < 1e-9, f"preț constant: net complet {r[0][0]:.4f} = taxe ambele laturi + alunecare + funding {fund:.2f}")
ok(t1 - t0 >= 24 * H - H, "ținută cel puțin 24 h")
# 2. gap peste stop: execuția la prețul disponibil, nu la stop
st, m = mediu()
st.execute("INSERT INTO trades (symbol, side, size, entry_ts, entry, stop, mode, why) VALUES (?,?,?,?,?,?,?,?)",
           (SYM, "long", 1.0, T0 + 60_000, 100.0, 97.0, "simulare", "[învățare] test"))         # stopul oglinzii: 94
m.pas(T0, gol, gol, gol, gol, bar(T0, 100.0, 50.0, 100.0), pd.DataFrame(columns=["ts", "symbol", "c"]), S, {SYM: 0.0}, 1.0)   # bara dinaintea intrării: minim 50
ok(not st.query("SELECT 1 FROM m11_inchise WHERE cont = 'D_invatare_24h'"), "bara care începe înaintea intrării nu poate declanșa stopul (prețuri neexecutabile)")
m.pas(T0 + H, gol, gol, gol, gol, bar(T0 + H, 90.0, 85.0, 88.0), pd.DataFrame(columns=["ts", "symbol", "c"]), S, {SYM: 0.0}, 1.0)  # gap: deschide sub stop
x = st.query("SELECT iesire, motiv FROM m11_inchise WHERE cont = 'D_invatare_24h'")[0]
ok(x[1] == "stop" and abs(x[0] - 88.0 * (1 - cm.SLIP)) < 1e-9, f"gap peste stop: ieșire la {x[0]:.2f} (prețul disponibil), nu la stopul 94")
# 3. reluare: nicio dublare; motivul omiterii
m.pas(T0 + H, gol, gol, gol, gol, bar(T0 + H, 90.0, 85.0, 88.0), pd.DataFrame(columns=["ts", "symbol", "c"]), S, {SYM: 0.0}, 1.0)
ok(len(st.query("SELECT * FROM m11_inchise WHERE cont = 'D_invatare_24h'")) == 1, "reluarea aceleiași bare nu dublează nimic")
st2, m2 = mediu()
for e in (T0 + 60_000, T0 + 120_000):
    st2.execute("INSERT INTO trades (symbol, side, size, entry_ts, entry, stop, mode, why) VALUES (?,?,?,?,?,?,?,?)",
                (SYM, "long", 1.0, e, 100.0, 97.0, "simulare", "[învățare] test"))
m2.pas(T0, gol, gol, gol, gol, bar(T0, 100.0, 100.0, 100.0), pd.DataFrame(columns=["ts", "symbol", "c"]), S, {SYM: 0.0}, 1.0)
om = st2.query("SELECT trade_id, motiv FROM m11_omise WHERE cont = 'D_invatare_24h'")
ok(om == [(2, "piața e deja ținută de oglindă (o singură poziție pe piață)")], f"intrarea omisă are motivul scris: {om}")
# 4. [M13 §4] aceeași intrare în toate cele 6 oglinzi; o singură schimbare pe rând (ținere, stop, mărime)
st3, m3 = mediu()
st3.execute("INSERT INTO trades (symbol, side, size, entry_ts, entry, stop, mode, why) VALUES (?,?,?,?,?,?,?,?)",
            (SYM, "long", 2.0, T0 + 60_000, 100.0, 97.0, "simulare", "[învățare] test"))
m3.pas(T0 + H, gol, gol, gol, gol, bar(T0 + H, 100.0, 99.0, 100.0), pd.DataFrame(columns=["ts", "symbol", "c"]), S, {SYM: 0.0}, 1.0)
P = {c: (u, s) for c, u, s in st3.query("SELECT cont, unitati, stop FROM m11_pozitii")}
ok(set(P) == set(cm.OGLINDA), f"toate oglinzile primesc aceeași intrare: {sorted(P)}")
ok(P["D_6h_s1"] == (2.0, 97.0) and P["D_6h_s2"] == (2.0, 94.0) and P["D_6h_s2_risc_egal"] == (1.0, 94.0),
   "stop dublu la noțional egal (2 unități, stop 94) și la risc egal (1 unitate × 6 = 2 × 3)")
for k in range(2, 9):
    m3.pas(T0 + k * H, gol, gol, gol, gol, bar(T0 + k * H, 100.0, 99.0, 100.0), pd.DataFrame(columns=["ts", "symbol", "c"]), S, {SYM: 0.0}, 1.0)
I = {c for (c,) in st3.query("SELECT cont FROM m11_inchise")}
ok({"D_6h_s1", "D_6h_s2", "D_6h_s2_risc_egal"} <= I and not ({"D_24h_s1", "D_invatare_24h"} & I), f"6 h închise după 6 h, 24 h încă deschise: {sorted(I)}")
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
