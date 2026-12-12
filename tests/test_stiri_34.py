import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[ȘTIRI] 34 — Reparația rulării 38 (12.12.2026): două defecte găsite după rularea 37.

1) `test_stiri_32` pica DETERMINIST când suita rula între 01:00 și 01:59 UTC (03:00–03:59 ora României): T0 = ora
   curentă − 6 h, iar `news._id` depinde de ziua UTC; scenariul traversa miezul nopții și verificarea
   `id_prima_versiune` cădea (a respins 574156aec493 [RADAR] la 03:20:56). Verificare: `test_stiri_32` rulat într-un
   proces separat, cu ceasul mutat la 01:20, 03:20, 06:40, 12:20 și 23:40 UTC — trebuie să treacă la toate orele
   (pe codul vechi pică la 01:20 UTC).
2) `stiri_urmeaza.pas` recalcula pragul θ (toată matricea bare × piețe) pe FIECARE rând de prognoză; pe stație o tranșă
   de reluare a durat 60,8 s. Verificare: într-un pas cu sute de prognoze, `Piata.theta` e chemat cel mult de două ori
   pe orizont (o dată pentru prag, o dată în `etichete`), iar `prag_pb` din fiecare rând e exact θ(h)[bară, țintă].
Rulează: python tests/test_stiri_34.py"""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

TMP = tempfile.mkdtemp(prefix="pariuai_stiri34_")
os.environ["PARIUAI_DATA"] = str(Path(TMP) / "date")
(Path(TMP) / "date").mkdir(parents=True, exist_ok=True)
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

H = 3_600_000
ZI = 24 * H
n_ok = 0
deschise = []


def inchide_tot():
    for c in deschise:
        try:
            c.close()
        except Exception:
            pass


def ok(cond, msg):
    global n_ok
    if not cond:
        print("PICAT:", msg)
        inchide_tot()
        shutil.rmtree(TMP, ignore_errors=True)
        sys.exit(1)
    n_ok += 1
    print("ok:", msg)


# ---------- 1) test_stiri_32 la orice oră ----------
F32 = APP / "tests" / "test_stiri_32.py"
acum_ms = int(time.time() * 1000)
zi0 = (acum_ms // ZI) * ZI
ore = [(1, 20), (3, 20), (6, 40), (12, 20), (23, 40)]
picate = []
for hh, mm in ore:
    off = (zi0 + hh * H + mm * 60_000 - acum_ms) / 1000.0
    cod = ("import time as _t, runpy, sys; _r = _t.time; _o = %r; _t.time = lambda: _r() + _o; "
           "sys.argv = [%r]; runpy.run_path(%r, run_name='__main__')") % (off, str(F32), str(F32))
    env = dict(os.environ)
    env.pop("PARIUAI_DATA", None)
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        r = subprocess.run([sys.executable, "-c", cod], cwd=str(APP), env=env, capture_output=True, timeout=240)
        rc, out = r.returncode, (r.stdout or b"").decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        rc, out = -9, "timeout"
    if rc != 0:
        picat = next((x for x in out.splitlines() if x.startswith("PICAT")), out.strip().splitlines()[-1:] or ["?"])
        picate.append(f"{hh:02d}:{mm:02d} UTC: {picat if isinstance(picat, str) else picat[0]}")
ok(not picate, "test_stiri_32 trece la 01:20 / 03:20 / 06:40 / 12:20 / 23:40 UTC (ceasul mutat într-un proces separat)"
   + ("" if not picate else f" — picat: {picate}"))

# ---------- 2) θ o dată pe orizont în stiri_urmeaza.pas ----------
from pariuai import stiri_urmeaza as SU  # noqa: E402
from pariuai.company import urmeaza  # noqa: E402
from pariuai.store import Store  # noqa: E402

SIM = ["BTC/USD:USD", "ETH/USD:USD", "SOL/USD:USD", "XRP/USD:USD", "BNB/USD:USD", "DOGE/USD:USD", "ADA/USD:USD",
       "AVAX/USD:USD", "DOT/USD:USD", "AAVE/USD:USD"]
ZILE = 45
T_END = 1_797_000_000_000 // ZI * ZI
T_START = T_END - ZILE * ZI


def lumanari():
    rng = np.random.default_rng(34)
    rows = []
    n = ZILE * 24
    mk = rng.normal(0, 0.003, n)
    for s in SIM:
        p = 100.0
        r = 0.7 * mk + rng.normal(0, 0.004, n)
        for j in range(n):
            o = p
            c = p * np.exp(r[j])
            rows.append((s, T_START + j * H, o, max(o, c) * 1.0005, min(o, c) * 0.9995, c, 1000.0))
            p = c
    return rows


def stiri():
    rng = np.random.default_rng(3434)
    rows = []
    for k in range(ZILE * 12):                       # ~12 povești noi pe zi, pe piețe din C01 (multe ținte pe eveniment)
        t = int(T_START + rng.integers(0, ZILE * ZI))
        q = int(rng.integers(0, 7))
        w = " ".join(f"k{int(x)}" for x in rng.integers(0, 5000, 5))
        rows.append((f"s{k}", t, f"Story {w}", f"Feed {k % 5}", f"https://f.test/{k}", SIM[q], 0.0, "crypto", 0.5, t, t))
    return rows


A = Path(TMP) / "a" / "memorie.db"
A.parent.mkdir(parents=True, exist_ok=True)
st = Store(A)
st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", lumanari())
st.executemany("INSERT OR IGNORE INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", stiri())
st.conn.close()
con = sqlite3.connect(str(A), timeout=30)
deschise.append(con)

apeluri = {"n": 0}
_theta_vechi = urmeaza.Piata.theta


def _theta_numarat(self, h):
    apeluri["n"] += 1
    return _theta_vechi(self, h)


urmeaza.Piata.theta = _theta_numarat
try:
    t0 = time.time()
    r = SU.pas(con, T_END, T_END, zile_reluare=14, simboluri=SIM, max_bare=48)
    durata = time.time() - t0
finally:
    urmeaza.Piata.theta = _theta_vechi
n_or = len(SU.REGULI["orizonturi"])
ok(r.get("bare") == 48 and r.get("prognoze", 0) >= 200,
   f"tranșa de reluare: 48 de bare, {r.get('evenimente')} evenimente, {r.get('prognoze')} prognoze ({durata:.2f} s)")
ok(apeluri["n"] <= 2 * n_or,
   f"θ calculat o dată pe orizont: {apeluri['n']} apeluri `Piata.theta` pentru {r.get('prognoze')} prognoze "
   f"(înainte: câte unul pe rând)")

P = urmeaza.Piata(con, T_END, SIM)
pos = {int(t): i for i, t in enumerate(P.grid)}
col = {s: k for k, s in enumerate(P.sim)}
TH = {h: P.theta(h) for h in SU.REGULI["orizonturi"]}
rows = con.execute("SELECT e.ts, p.tinta, p.h, p.prag_pb FROM ufs_prognoze p JOIN ufs_evenimente e ON e.event_id = p.event_id").fetchall()
abat = [x for x in rows if abs(float(TH[int(x[2])][pos[int(x[0])], col[x[1]]] * 1e4) - float(x[3])) > 1e-9]
ok(len(rows) >= 200 and not abat, f"prag_pb = θ(h)[bară, țintă] pe toate cele {len(rows)} prognoze (abateri: {len(abat)})")

inchide_tot()
shutil.rmtree(TMP, ignore_errors=True)
print(f"test_stiri_34: toate cele {n_ok} verificări au trecut")
