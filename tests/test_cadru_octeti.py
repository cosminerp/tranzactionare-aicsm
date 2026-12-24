"""24.12.2026. Citirile mari din procesul copil vin ca octeți, nu ca JSON: tabelul primit de motor e identic (valori pe biți, tipuri, index, coloane)
cu cel de dinainte, pentru toate seriile din SELECTII și pentru coloanele cu lipsuri sau tipuri amestecate."""
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
T = tempfile.mkdtemp(prefix="cadru_")
os.environ["PARIUAI_DATA"] = T
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import kraken_public_m31 as K  # noqa: E402
from pariuai.store import Store  # noqa: E402


def vechi(nume, randuri):
    """Drumul de dinainte: JSON desfăcut în motor, apoi `from_records`."""
    cols, rows = json.loads(json.dumps([nume, randuri], separators=(",", ":"), allow_nan=False).encode("utf-8"))
    return pd.DataFrame.from_records(rows, columns=cols)


def identice(a, b, ce):
    pd.testing.assert_frame_equal(a, b, check_exact=True)
    assert list(a.dtypes) == list(b.dtypes) and type(a.index) is type(b.index), ce
    for c in a.columns:
        if a[c].dtype.kind in "fi":
            assert a[c].to_numpy().tobytes() == b[c].to_numpy().tobytes(), (ce, c)
        assert a[c].to_numpy().flags.writeable == b[c].to_numpy().flags.writeable, (ce, c)


rng = np.random.default_rng(3)
f = lambda n: [float(x) for x in rng.normal(0, 1, n) * 10.0 ** rng.integers(-12, 12, n)]
cazuri = {
    "numere și text": (["s", "t", "v"], [(f"Ș{i % 7}/USD:USD", 1_700_000_000_000 + i, x) for i, x in enumerate(f(500))]),
    "lipsuri": (["a", "b", "c", "d"], [(None if i % 3 else x, None if i % 5 else i, None if i % 4 else "ț", None) for i, x in enumerate(f(300))]),
    "tipuri amestecate": (["a", "b"], [(i if i % 2 else x, i if i % 7 else "x") for i, x in enumerate(f(200))]),
    "capete": (["a", "b"], [(-0.0, 2 ** 63 - 1), (5e-324, -2 ** 63), (1.7976931348623157e308, 0)]),
    "un rând": (["a"], [(0.1,)]),
    "gol": (["a", "b"], []),
    "nume dublate": (["x", "x"], [(1, 2.5), (3, 4.5)]),
}
for ce, (nume, r) in cazuri.items():
    n = K.despacheteaza(K.impacheteaza(nume, r))
    if ce == "nume dublate":
        assert list(n.columns) == nume and n.to_numpy().tolist() == vechi(nume, r).to_numpy().tolist()
    else:
        identice(n, vechi(nume, [list(x) for x in r]), ce)
    print("ok:", ce)
for rau in (float("inf"), float("-inf")):
    for r in ([(rau,), (1.0,)], [(rau,), (None,)]):
        try:
            K.impacheteaza(["a"], r)
            raise SystemExit("valoarea infinită trebuia refuzată, ca înainte")
        except ValueError:
            pass
print("ok: valorile infinite sunt refuzate, ca înainte")

# toate seriile, prin procesul copil adevărat
st = Store(Path(T) / "memorie.db")
B, H = 1_790_000_000_000, 3_600_000
S = ["BTC/USD:USD", "ETH/USD:USD", "SPYX/USD:USD"]
st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", [(s, B + i * H, *f(5)) for s in S for i in range(200)])
st.executemany("INSERT INTO funding VALUES (?,?,?)", [(s, B + i * H, x) for s in S for i, x in enumerate(f(200))])
st.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", [(B + i * H, s, 1.0, None if i % 9 == 0 else 2.0, None if i % 11 == 0 else abs(x), None, 0.0, 1.0) for s in S for i, x in enumerate(f(200))])
st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, regime) VALUES (?,?,?,?,?,?,?,?,?,?)",
               [(B + i * H, s, v, 6, x, None, 100.0, None if i % 13 == 0 else x / 7, 1, i % 3) for s in S for v in ("ml", "trend") for i, x in enumerate(f(200))])
for sql in ("CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts))",
            "CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, net_long_pb REAL, net_short_pb REAL)",
            "CREATE TABLE daily (ticker TEXT, d TEXT, o REAL, h REAL, l REAL, c REAL, v REAL)", "CREATE TABLE macro (serie TEXT, d TEXT, val REAL)"):
    st.execute(sql)
st.executemany("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", [(s, B + i * H, x, x + 1, 1e-4) for s in S for i, x in enumerate(f(200))])
st.executemany("INSERT INTO lab_scenarii VALUES (?,?,?,?,?)", [(B + i * H, s, 6, x, -x) for s in S for i, x in enumerate(f(200))])
st.executemany("INSERT INTO daily VALUES (?,?,?,?,?,?,?)", [(s, f"2026-01-{i + 1:02d}", 1.0, 2.0, None if i == 4 else .5, x, 0.0) for s in ("SPY", "BTC-USD") for i, x in enumerate(f(28))])
st.executemany("INSERT INTO macro VALUES (?,?,?)", [("VIXCLS", f"2026-01-{i + 1:02d}", x) for i, x in enumerate(f(28))])
G = B + 150 * H
PAR = {"prognoze_virtuale": (6, B, G), "scenarii_virtuale": (6, B, G), "zilnice": (), "macro": (), "spread_medie": (), "context": (6, B, H, G),
       "voci_pret": (B,), "bid_ask_recent": (B,), "lumanari": (B,), "spread": (B,), "cotatii": (B,), "finantare": (B,)}
for tip, sql in K.SELECTII.items():
    par = PAR.get(tip, (B, G))
    cu = st.conn.execute(sql, par)
    v = vechi([c[0] for c in cu.description], cu.fetchall())
    assert len(v) > 20, tip
    identice(K.cadru_local(st.path, tip, *par), v, tip)
identice(K.cadru_local(st.path, "lumanari", G + 10 ** 12), vechi(["symbol", "ts", "o", "h", "l", "c", "v"], []), "fără rânduri")
print(f"ok: toate cele {len(K.SELECTII)} serii, prin procesul copil: tabele identice")
st.conn.close()
print("TOATE VERIFICĂRILE AU TRECUT")
