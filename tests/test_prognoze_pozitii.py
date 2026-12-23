"""Direcția calculată + M26 față de poziții: semne, costuri, ultima revizie, nimic din viitor, sursă lipsă."""
import json, sqlite3, sys, tempfile, zlib
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import prognoze_pozitii as P  # noqa: E402
from pariuai.model_m26 import IE, IESIRI  # noqa: E402

T = 1_798_000_000 // 3600 * 3600; d = Path(tempfile.mkdtemp()); (d / "m26" / "zi").mkdir(parents=True)
c = sqlite3.connect(d / "analogii_m31.db"); c.execute("CREATE TABLE lectii(id TEXT, ora INTEGER, emis REAL, p REAL, sens INTEGER, cost REAL, pret REAL, motiv TEXT, rezultat REAL, verificat REAL)")
L = [("PF_XBTUSD", T - 7200, .6, 1, 20, 50.0), ("PF_ETHUSD", T - 7200, .4, -1, 30, 10.0), ("Spot:BTCUSD", T - 7200, .6, 1, 20, 900.0), ("PF_XBTUSD", T, .3, -1, 20, None), ("PF_ETHUSD", T, .7, 1, 20, None), ("PF_XBTUSD", T + 7200, .9, 1, 20, 999.0)]
c.executemany("INSERT INTO lectii(id,ora,p,sens,cost,rezultat) VALUES(?,?,?,?,?,?)", L); c.commit(); c.close()
m = sqlite3.connect(d / "m26" / "zi" / (P._zi(T) + ".db")); m.executescript("CREATE TABLE economic(forecast_id TEXT, revizie INTEGER, simbol TEXT, emitted_at INTEGER, alegere INTEGER, net_long REAL, net_short REAL, costs TEXT); CREATE TABLE prognoza(minut INTEGER, simboluri_v INTEGER, o_forma TEXT, o BLOB, alegere BLOB)")
co = json.dumps({"spread_intrare_pb": 4, "spread_iesire_pb": 4, "comision_pb_latura": 8})
m.executemany("INSERT INTO economic VALUES(?,?,?,?,?,?,?,?)", [("a", 0, "BTC/USD:USD", T - 7200, 1, 999, 0, co), ("a", 1, "BTC/USD:USD", T - 7200, 1, 10, -50, co), ("b", 0, "ETH/USD:USD", T - 7200, 1, -30, 0, co), ("c", 0, "SOL/USD:USD", T - 7200, 0, 5, 5, co), ("d", 0, "BTC/USD:USD", T + 3600, 1, 5000, 0, co)])
O = np.zeros((2, len(IESIRI)), np.float32); O[0, IE["p_crestere"]] = .45; O[1, IE["p_crestere"]] = .44
m.execute("INSERT INTO prognoza VALUES(?,1,?,?,?)", (T, json.dumps(O.shape), zlib.compress(O.tobytes()), zlib.compress(np.array([-1, 0], np.int8).tobytes()))); m.commit(); m.close()
o = sqlite3.connect(d / "m26" / "observator.db"); o.execute("CREATE TABLE simboluri(v INTEGER, ts INTEGER, lista TEXT)"); o.execute("INSERT INTO simboluri VALUES(1,0,?)", (json.dumps(["BTC/USD:USD", "ETH/USD:USD"]),)); o.commit(); o.close()
b = sqlite3.connect(d / "m.db"); b.executescript("CREATE TABLE trades(symbol TEXT, side TEXT, entry_ts INTEGER, exit_ts INTEGER, pnl REAL, mode TEXT); CREATE TABLE m19_decizii(bara_ts INTEGER, simbol TEXT, e_long_pb REAL, e_short_pb REAL, ts INTEGER)")
b.executemany("INSERT INTO trades VALUES(?,?,?,?,?,'simulare')", [("BTC/USD:USD", "short", T * 1000, None, None), ("ETH/USD:USD", "long", (T - 7200) * 1000, (T - 3600) * 1000, -2.5)]); b.execute("INSERT INTO m19_decizii VALUES(?,?,?,?,?)", (T * 1000, "ETH/USD:USD", -12.0, -8.4, T * 1000)); b.commit(); b.close()
r = P.calculeaza(d, d / "m.db", T + 60); u = {x["nume"]: x for x in r["urmat"]}; D, M, A = u["Direcția calculată, 6 ore"], u["M26, o oră, piețele alese"], u["Ambele de acord, alese de M26"]
assert not r["erori"], r["erori"]
assert D["n"] == 2 and D["corect_pct"] == 50.0 and D["net_mediu_pb"] == round((30 - 40) / 2, 1), D             # numai perpetuele, numai trecutul
assert M["n"] == 2 and M["net_mediu_pb"] == -10.0 and M["corect_pct"] == 50.0, M                                # ultima revizie: 10, nu 999
assert A["n"] == 1 and A["net_usd"] == 1.0, A                                                                   # BTC: ambele LONG
z = {x["piata"]: x for x in r["piete"]}
assert r["piete"][0]["piata"] == "BTC" and z["BTC"]["pozitie"] == -1 and z["BTC"]["acord"] and z["BTC"]["m26"]["ales"], z
assert not z["ETH"]["acord"] and z["ETH"]["motiv"] == "estimarea după costuri e -8,4 pb, deci nu acoperă costul", z["ETH"]
assert r["contul"]["n"] == 1 and r["contul"]["net_usd"] == -2.5 and r["numarate"] == {"cu_ambele": 2, "de_acord": 1, "pozitii": 1, "alese_m26": 1}
g = P.calculeaza(d / "nu", d / "nu.db", T); assert g["piete"] == [] and g["urmat"][0]["n"] == 0 and g["erori"], g
assert P.simbol("PF_XBTUSD") == "BTC/USD:USD" and P.simbol("Spot:X") is None
S = P.siguranta([(.9, 1)] * 20 + [(.9, 0)] * 20 + [(.52, 1)] * 5); assert S[4]["nimerit_pct"] == 50.0 and S[4]["spus_pct"] == 90.0 and S[0]["nimerit_pct"] is None and P.masurat(S, 1.0) == 50.0 and P.masurat(S, .52) is None
assert sum(x["n"] for x in r["siguranta"]["directia"]) == 2 and sum(x["n"] for x in r["siguranta"]["m26"]) == 0
print("OK prognoze față de poziții")
