"""M19 §4: studiul știri → piețe legate găsește o reacție întârziată plantată, nu inventează una în zgomot, separă știrile
publicate după mișcare și grupează republicările."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import studiu_stiri_m19 as st  # noqa: E402

OK = True
def ok(c, m):
    global OK
    print(("ok: " if c else "PICAT: ") + m); OK = OK and bool(c)

H = 3_600_000
def lume(efect: float, seed=1, n_ev=60):
    rng = np.random.default_rng(seed)
    n = 24 * 100
    ts = np.arange(n) * H + 1_790_000_000_000 // H * H
    btc = rng.normal(0, 0.004, n)
    fac = rng.normal(0, 0.006, n)                       # factor comun al perechii A–B (le face „legate”)
    r = {"BTC/USD:USD": btc}
    r["A/USD:USD"] = 0.8 * btc + fac + rng.normal(0, 0.004, n)
    r["B/USD:USD"] = 0.8 * btc + fac + rng.normal(0, 0.004, n)
    for k in range(6):
        r[f"Z{k}/USD:USD"] = 0.8 * btc + rng.normal(0, 0.007, n)
    ev = []
    zile = rng.choice(np.arange(35, 98), n_ev, replace=False)
    for i, z in enumerate(zile):
        i0 = int(z * 24 + rng.integers(0, 20))
        s = 1 if rng.random() < 0.5 else -1
        r["B/USD:USD"][i0 + 2:i0 + 5] += s * efect / 3          # reacția întârziată a pieței legate
        ev.append({"id": f"n{i}", "title": f"Surpriza {i} pe A", "symbols": "A/USD:USD", "sentiment": 0.6 * s,
                   "avail_ts": int(ts[i0] + 20 * 60_000)})
        ev.append({"id": f"r{i}", "title": f"Surpriza {i} pe A!", "symbols": "A/USD:USD", "sentiment": 0.6 * s,   # republicare
                   "avail_ts": int(ts[i0] + 90 * 60_000)})
    C = pd.concat([pd.DataFrame({"symbol": k, "ts": ts, "c": 100 * np.exp(np.cumsum(v))}) for k, v in r.items()])
    return pd.DataFrame(ev), C

news, C = lume(0.025)
R = st.analiza(news, C)
g = R["grupe"].get("legate", {})
ok(R["evenimente_unice"] == 60, f"republicările grupate: 60 evenimente unice din 120 știri ({R['evenimente_unice']})")
ok(g.get("tinta_6h_pb", 0) > 150 and g.get("fata_de_decalat_6h_pb", 0) > 120 and g.get("fata_de_martor_6h_pb", 0) > 100,
   f"reacția plantată (~250 pb în sensul știrii) găsită pe piața legată la 6 h: {g.get('tinta_6h_pb')} pb")
ok(R["stare"].startswith("candidat"), f"verdict: {R['stare']} (niciodată „validat” din istoric)")
news0, C0 = lume(0.0, seed=2)
R0 = st.analiza(news0, C0)
ok(not R0["stare"].startswith("candidat"), f"fără efect: nu inventează unul ({R0['stare']})")
newsP, CP = lume(0.0, seed=3, n_ev=10)
ok(st.analiza(newsP, CP)["stare"].startswith("insuficient"), "sub 30 de evenimente / 10 zile: insuficient")
print("REZULTAT:", "TOATE OK" if OK else "EȘEC")
sys.exit(0 if OK else 1)
