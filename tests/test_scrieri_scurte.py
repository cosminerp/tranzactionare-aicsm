"""24.12.2026. Scrierile scurte: lacătul bazei nu mai e ținut cât scrie altcineva, iar conținutul bazei rămâne identic, bit cu bit.
  1. cei cinci vinovați măsurați pe calculator (spreadul orar, reacțiile la știri, dovada direcției, piețele de studiu, istoricul zilnic)
     lasă aceleași rânduri, cu aceleași valori, tipuri și poziții (rowid) ca versiunea veche;
  2. cu alt scriitor în bază, lacătul aplicației rămâne liber, iar scrierea ajunge exact o dată;
  3. după „database is locked” conexiunea principală nu mai rămâne blocată (scrierile și stopurile simulate merg din nou);
  4. erorile (așteptare depășită, cheie dublă) sunt aceleași, cu același rezultat în bază."""
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
T = tempfile.mkdtemp(prefix="scrieri_")
os.environ["PARIUAI_DATA"] = T
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import scrieri_vechi_referinta as V  # noqa: E402
from pariuai import cost, dovada_directie  # noqa: E402
from pariuai.istoric15 import LongMemory  # noqa: E402
from pariuai.news import NewsBrain  # noqa: E402
from pariuai.portofoliu_m15 import Coordonator  # noqa: E402
from pariuai.store import Store  # noqa: E402
from pariuai.universe import StudyUniverse  # noqa: E402

n, H = 0, 3_600_000
ACUM = int(time.time() * 1000)
B0 = ACUM // H * H - 40 * 24 * H


def ok(c, m):
    global n
    assert c, m
    n += 1
    print("ok:", m)


def continut(st, tabel):
    """Toate rândurile, cu rowid, valoare și tip; numerele reale pe biți."""
    try:
        r = st.conn.execute(f"SELECT rowid, * FROM {tabel} ORDER BY rowid").fetchall()
    except sqlite3.OperationalError:                       # tabel fără rowid: cheia dă ordinea
        r = [(None, *x) for x in st.conn.execute(f"SELECT * FROM {tabel}")]
    return [tuple((type(x).__name__, x.hex() if isinstance(x, float) else x) for x in rand) for rand in r]


def pereche(nume):
    return V.StoreVechi(Path(T) / f"{nume}_vechi.db"), Store(Path(T) / f"{nume}_nou.db")


# ---------- 1. același conținut ----------
rng = np.random.default_rng(5)
SIM = ["BTC/USD:USD", "ETH/USD:USD", "SPYX/USD:USD", "DOGE/USD:USD"]
lum = pd.DataFrame([(s, B0 + i * H, 1.0, 1.0, 1.0, float(p), 1.0) for s in SIM for i, p in enumerate(np.exp(np.cumsum(rng.normal(0, .01, 40 * 24))) * 100)],
                   columns=["symbol", "ts", "o", "h", "l", "c", "v"])
stiri = [(f"s{i}", B0 + int(rng.integers(0, 40 * 24 * H)), f"titlu {i}", "sursa", "", ",".join(rng.choice(SIM + ["MACRO"], int(rng.integers(1, 4)), replace=False)),
          float(rng.normal()), "macro", .5, B0 + int(rng.integers(0, 40 * 24 * H)), ACUM) for i in range(1700)]
clase = {s: "actiuni" if s.startswith("SPY") else "crypto" for s in SIM}
lideri = {"crypto": SIM[0], "actiuni": SIM[2], "traditional": SIM[2]}
a, b = pereche("reactii")
for st, f in ((a, V.reactii), (b, NewsBrain.update_reactions)):
    st.executemany("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", stiri)
    nb = NewsBrain.__new__(NewsBrain)
    nb.store = st
    # `set` nu garantează aceeași ordine între procese, dar în același proces da: ambele versiuni văd aceeași ordine
    k1 = f(nb, lum, clase, lideri)
    k2 = f(nb, lum, clase, lideri)                         # a doua oră: numai cele incomplete se rescriu
    ok(k1 > 2 * Store.LOT_SCRIERE and 0 < k2 < k1, f"reacții: {k1} rânduri, apoi {k2} incomplete rescrise")
ok(continut(a, "reactions") == continut(b, "reactions"), "reacțiile la știri: identice, inclusiv ordinea rândurilor")

a, b = pereche("spread")
loturi = [(s, [(B0 + (i + k) * H, 100 + rng.normal(), 101 + rng.normal(), abs(float(rng.normal())) / 1e3) for i in range(700)]) for k, s in enumerate(SIM * 2)]
for st in (a, b):
    ok([cost.salveaza_spread_istoric(st, s, r) for s, r in loturi] == [700] * 8, "spreadul orar: același număr raportat")
ok(continut(a, "spread_istoric") == continut(b, "spread_istoric") and len(continut(a, "spread_istoric")) == 4 * 704, "spreadul orar: identic (prima scriere rămâne)")

a, b = pereche("studiu")
bare = [(s, B0 + i * H, float(rng.normal())) for s in ("AA", "BB", "CC", "spot:X/USD") for i in range(900)]
limita = B0 + 300 * H + 1
for st in (a, b):
    u = StudyUniverse(st)
    st.executemany("INSERT OR REPLACE INTO candles_studiu VALUES (?,?,?)", bare + [("NOU", B0 + 800 * H, 1.0)])
ok(V.sterge_studiu(a, limita) == StudyUniverse(b)._sterge_vechi(limita) == 4 * 301, "piețele de studiu: același număr de bare vechi șterse")
ok(StudyUniverse(b)._sterge_vechi(limita) == 0, "a doua oară nu mai e nimic de șters")
ok(continut(a, "candles_studiu") == continut(b, "candles_studiu"), "piețele de studiu: identice după ștergere")

a, b = pereche("zilnic")
zile = pd.date_range("2015-01-01", periods=2300, freq="D", tz="UTC")
cadru = pd.DataFrame({k: rng.normal(100, 5, 2300) for k in ("Open", "High", "Low", "Close", "Volume")}, index=zile)
yf = types.ModuleType("yfinance")
yf.Ticker = lambda t: types.SimpleNamespace(history=lambda **k: cadru)
yf_vechi, sys.modules["yfinance"] = sys.modules.get("yfinance"), yf
dorm, time.sleep = time.sleep, lambda s: None
try:
    for st in (a, b):
        LongMemory(st).download_yahoo(["SPY", "QQQ"])
finally:
    time.sleep = dorm
    if yf_vechi is None:
        del sys.modules["yfinance"]
    else:
        sys.modules["yfinance"] = yf_vechi
ok(continut(a, "daily") == continut(b, "daily") and len(continut(a, "daily")) == 4600, "istoricul zilnic: identic")

a, b = pereche("dovada")
rows = [(ACUM // H * H - i * H, f"P{k}/USD:USD", 100 + float(rng.normal()), float(rng.normal()) if k % 7 else None) for i in range(24 * 9) for k in range(40)]
for st in (a, b):
    st.execute("CREATE TABLE lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, PRIMARY KEY (ts, symbol))")
    st.executemany("INSERT INTO lab_scenarii_decizie VALUES (?,?,?,?)", rows)
co = [Coordonator.__new__(Coordonator) for _ in range(2)]
r1 = V.dovada(co[0], types.SimpleNamespace(store=a, bar_ms=H), {"orizont_bare": 6})
tinut = []
masoara, dovada_directie.masoara = dovada_directie.masoara, lambda r, o: (tinut.append(b._lock.locked()), masoara(r, o))[1]
r2 = co[1]._dovada_directie(types.SimpleNamespace(store=b, bar_ms=H), {"orizont_bare": 6})
dovada_directie.masoara = masoara
ok(r1 == r2 and r1["n"] > 5000, f"dovada direcției: același rezultat pe {r1['n']} predicții")
ok(tinut == [False], "calculul dovezii rulează cu lacătul bazei liber")

# un rând lent (alte fire ocupate, disc lent): lotul se oprește după timp, nu numai după numărul de rânduri
a, b = pereche("lent")
randuri = [(i, "info", f"rândul {i} „ș”") for i in range(90)] + [(90, None, None)]
for st in (a, b):
    st.conn.create_function("incet", 1, lambda x: (time.sleep(.004), x)[1])
a.executemany("INSERT INTO log VALUES (incet(?),?,?)", randuri)
tineri, vechi_scrie = [], b._scrie


def cronometrat(operatie):
    def cu_ceas(c):
        t = time.monotonic()
        try:
            return operatie(c)
        finally:
            tineri.append(time.monotonic() - t)
    return vechi_scrie(cu_ceas)


b._scrie = cronometrat
ok(b.scrie_loturi("INSERT INTO log VALUES (incet(?),?,?)", iter(randuri)) == 91 and continut(a, "log") == continut(b, "log"), "rânduri lente: același conținut, fiecare rând o singură dată")
ok(len(tineri) >= 4 and sorted(tineri)[len(tineri) // 2] < 3 * Store.LOT_S, f"rânduri lente: {len(tineri)} loturi scurte în loc de unul de {sum(tineri):.1f} s")
b._scrie = vechi_scrie
ok(b.scrie_loturi("INSERT INTO log VALUES (?,?,?)", []) == 0 and b.scrie_loturi("INSERT INTO log VALUES (?,?,?)", randuri, lot=1) == 91, "listă goală și loturi de un rând")

# ---------- 2. alt scriitor în bază ----------
def cu_alt_scriitor(st, secunde, treaba):
    """`treaba()` în timp ce altă conexiune scrie `secunde`. → (cea mai lungă ținere a lacătului, cel mai lung drum al altui fir la lacăt)"""
    st._lock.PRAG_S, asteptat, gata = 0.0, [0.0], threading.Event()
    st._lock.lungi.clear()
    c = sqlite3.connect(st.path, isolation_level=None)
    c.execute("BEGIN IMMEDIATE")
    c.execute("INSERT INTO log VALUES (0, 'info', 'alt scriitor')")

    def control():
        while not gata.is_set():
            t = time.monotonic()
            with st._lock:
                asteptat[0] = max(asteptat[0], time.monotonic() - t)
            time.sleep(.01)
    fire = [threading.Thread(target=treaba), threading.Thread(target=control)]
    [f.start() for f in fire]
    time.sleep(secunde)
    c.execute("COMMIT")
    fire[0].join(20)
    gata.set()
    fire[1].join(5)
    c.close()
    return max(x[1] for x in st._lock.lungi), asteptat[0]


a, b = pereche("scriitor")
rez = {}
for nume, st in (("vechi", a), ("nou", b)):
    st.execute(cost.SCHEMA_SPREAD)
    rez[nume] = cu_alt_scriitor(st, 1.2, lambda: cost.salveaza_spread_istoric(st, "A", [(1, 1., 2., .1)]))
ok(rez["vechi"][0] > .7 and rez["vechi"][1] > .7, f"reper: versiunea veche ținea lacătul {rez['vechi'][0]:.2f} s cât scria altcineva")
ok(rez["nou"][0] < 0.6 and rez["nou"][1] < 0.6, f"acum: ținut cel mult {rez['nou'][0] * 1000:.0f} ms, alt fir așteaptă cel mult {rez['nou'][1] * 1000:.0f} ms")
ok(continut(a, "spread_istoric") == continut(b, "spread_istoric") and len(continut(b, "spread_istoric")) == 1, "rândul a ajuns în bază exact o dată")
cu_alt_scriitor(b, .3, lambda: b.executemany("INSERT INTO log VALUES (?,?,?)", ((i, "info", "gen") for i in range(1200))))
ok(b.query("SELECT COUNT(*), SUM(ts) FROM log WHERE msg='gen'")[0] == (1200, 1199 * 600), "rânduri date de un generator: niciunul pierdut la reluare")

# mai multe instrucțiuni într-o tranzacție: agentul de execuție, chemat la fiecare trecere a buclei
from pariuai import agent_executie as AE  # noqa: E402


def decizie(st):
    AE.migreaza(st.conn)
    q = {"bid": 99.9, "ask": 100.1, "mid": 100.0, "ts": ACUM / 1000 - 60, "spread": .002, "bid_size": 5, "ask_size": 5, "cotatie_bilaterala": True}
    AE.inregistreaza(st.conn, symbol="A/USD:USD", sens=1, cantitate=1.0, ticker=q, e_net_pb=5.0, spread_pb=20.0, marja_pb=1.0, motor="test", sursa="test", trade_id=None,
                     de_ce_acum="probă", vol24=.01, atr_pct=.01, semnal_ts=ACUM - 60_000, orizont_ms=6 * H, rezumat=(0, {}))
    st.conn.commit()
    return q


a, b = pereche("agent")
cot = [decizie(st) for st in (a, b)][0]
pasi = []
for k in range(1, 6):
    t = {"A/USD:USD": dict(cot, ts=ACUM / 1000 + 90 * k, bid=99.9 + k / 100, ask=100.1 + k / 100)}
    with a._lock:
        x = AE.pas(a.conn, t, ACUM + 90_000 * k)
    y = []
    if k == 3:                                             # la mijloc scrie altcineva: același pas, reluat, cu același efect
        tinut, _ = cu_alt_scriitor(b, .5, lambda: y.append(b.scrie(lambda c: AE.pas(c, t, ACUM + 90_000 * k))))
        ok(tinut < .4, f"agentul de execuție: lacătul ținut cel mult {tinut * 1000:.0f} ms cât scria altcineva")
        b.execute("DELETE FROM log")
        y = y[0]
    else:
        y = b.scrie(lambda c: AE.pas(c, t, ACUM + 90_000 * k))
    pasi.append(x == y)
tabele = [r[0] for r in a.conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'exec_%'")]
ok(all(pasi) and all([x[1:] for x in continut(a, t)] == [x[1:] for x in continut(b, t)] for t in tabele if t not in ("exec_decizii", "exec_pasiv")) and len(continut(b, "exec_cotatii")) >= 4,
   f"agentul de execuție: aceleași cotații și aceiași pași ({len(continut(b, 'exec_cotatii'))} cotații)")

# ---------- 3. conexiunea nu mai rămâne blocată ----------
for st, bun in ((a, False), (b, True)):
    st.conn.execute("PRAGMA busy_timeout=200")
    c = sqlite3.connect(st.path, isolation_level=None)
    c.execute("BEGIN IMMEDIATE")
    c.execute("INSERT INTO log VALUES (1, 'info', 'x')")
    t0, cod = time.monotonic(), None
    try:
        st.execute("INSERT INTO log VALUES (2, 'info', 'y')")
    except sqlite3.OperationalError as e:
        cod = str(e)
    ok(cod == "database is locked" and .15 < time.monotonic() - t0 < 3, "după așteptarea întreagă: aceeași eroare ca înainte")
    st.query("SELECT COUNT(*) FROM log")                    # citirea care, înainte, fixa instantaneul tranzacției rămase
    c.execute("COMMIT")
    merge = True
    try:
        st.execute("INSERT INTO log VALUES (3, 'info', 'z')")
    except sqlite3.OperationalError:
        merge = False
    ok(merge is bun and st.incearca_stop_simulat(lambda: None) is bun and st.conn.in_transaction is (not bun),
       "după eliberare scrierile și stopurile simulate merg" if bun else "reper: versiunea veche rămânea blocată definitiv")
    c.close()
ok(b.conn.execute("PRAGMA busy_timeout").fetchone()[0] == 200, "așteptarea conexiunii rămâne cea setată")
with b._lock:                                              # scriere directă întreruptă, lăsată deschisă de alt cod
    b.conn.execute("INSERT INTO log VALUES (-4, 'info', 'directă')")
ok(b.incearca_stop_simulat(lambda: None) and b.query("SELECT COUNT(*) FROM log WHERE ts=-4")[0][0] == 1, "o scriere directă neconfirmată se confirmă, apoi stopul merge")

# ---------- 4. aceleași erori ----------
a, b = pereche("erori")
for st in (a, b):
    st.execute("CREATE TABLE u (k INTEGER PRIMARY KEY, v TEXT)")
    try:
        st.executemany("INSERT INTO u VALUES (?,?)", [(1, "a"), (2, "b"), (1, "c"), (3, "d")])
        raise SystemExit("trebuia să dea eroare")
    except sqlite3.IntegrityError:
        pass
    deschisa = st.conn.in_transaction
    st.execute("INSERT INTO log VALUES (9, 'info', 'urmatoarea')")
    ok(st is a or not deschisa, "cheie dublă: nicio tranzacție lăsată deschisă")
    ok(st.execute("INSERT INTO u VALUES (7, 'x')").lastrowid == 7 and st.execute("DELETE FROM u WHERE k = 7").rowcount == 1, "lastrowid și rowcount, ca înainte")
ok(continut(a, "u") == continut(b, "u") and len(continut(b, "u")) == 2, "cheie dublă la mijlocul lotului: același conținut ca înainte")
with b._lock:                                              # apelantul ține deja lacătul: scrierea e văzută imediat și confirmată
    b.execute("INSERT INTO log VALUES (10, 'info', 'în secțiune')")
    ok(not b.conn.in_transaction, "în secțiunea apelantului: confirmată la fel")
m = Store(":memory:")
m.execute("INSERT INTO log VALUES (1, 'info', 'memorie')")
ok(m.query("SELECT COUNT(*) FROM log")[0][0] == 1, "baza în memorie")
m.conn.close()
shutil.rmtree(T, ignore_errors=True)
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
