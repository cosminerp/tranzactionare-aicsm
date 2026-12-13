"""Mandatul 20 §2: ora deciziei (trăsăturile includ ultima lumânare închisă), etichetele mature de la închidere, stresul +50%
în validarea modelului, decizia pe valori nerotunjite, modelul vechi retras."""
import json, sqlite3, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import model_economic as m  # noqa: E402

OK = True
def ok(c, msg):
    global OK
    print(("ok: " if c else "PICAT: ") + msg); OK = OK and bool(c)

H = 3_600_000
con = sqlite3.connect(":memory:")
T = 30 * H
pd.DataFrame({"ts": np.arange(31) * H, "symbol": "X", "c": [100] * 30 + [110]}).to_sql("candles", con, index=False)
pd.DataFrame([dict(symbol="X", ts=T, h=6, sp0=.0004, net_long_pb=7, net_short_pb=-47)]).to_sql("lab_scenarii", con, index=False)
pd.DataFrame([dict(ts=T, symbol="X", **dict.fromkeys(m.VOCI, .1))]).to_sql("lab_scenarii_decizie", con, index=False)
r = m.trasaturi_live(con, T, ["X"], {"X": {"spread": .0004}})
a = m.date_antrenare(con, 6, T + 7 * H)
ok(abs(r.r6.iloc[0] - np.log(1.1)) < 1e-12 and abs(a.r6.iloc[0] - np.log(1.1)) < 1e-12, "r6 include ultima lumânare închisă, la fel în antrenare și inferență")
ok(len(m.date_antrenare(con, 6, T + 6 * H)) == 0, "eticheta de 6 h nu e admisă înainte de scadență (maturitate de la închidere)")
n = 8000
s = np.arange(n) % 1000 / 1000
ts = 1704067200000 + (np.arange(n) // 1000) * 24 * H
def X_(y, ce=20., cr=40.):
    return pd.DataFrame(dict(ts=ts, zi=pd.to_datetime(ts, unit="ms").date, ansamblu=s, sp0=.0004, cost_est=ce, cost_real=cr, dir=y,
                             net_long_pb=y - cr, net_short_pb=-y - cr))
v = m.valideaza(X_(42 + 10 * s), 6, "ridge")
ok(v["net_mediu_pb"] == 7.0 and v["net_cost_plus50_pb"] == -13.01 and not v["valid"], "stres +50% negativ: model respins (înainte: acceptat)")
v2 = m.valideaza(X_(62 + 10 * s), 6, "ridge")
ok(v2["valid"], f"stres +50% pozitiv: model acceptat ({v2['net_cost_plus50_pb']} pb)")
# pragul nerotunjit: net +50% = +0,004 pb trece, −0,004 pb nu (rotunjite ambele la 0,00 / −0,00)
mu = 10 * s.mean()
v3 = m.valideaza(X_(60.004 - mu + 10 * s), 6, "ridge")
v4 = m.valideaza(X_(59.996 - mu + 10 * s), 6, "ridge")
ok(v3["valid"] and not v4["valid"], f"pragul de stres pe valoarea nerotunjită ({v3['net_cost_plus50_pb']} / {v4['net_cost_plus50_pb']})")
m.migreaza(con)
con.execute("INSERT INTO m17_model (versiune, antrenat_la, h, stare, ales, metrici, blob) VALUES ('model-economic-m17-1', 1, 6, 'valid', 'ridge', '{}', ?)",
            (b"x",))
ok(m.incarca(con) is None, "un model valid al versiunii vechi (convenția de timp veche) nu mai e încărcat")
print("REZULTAT:", "TOATE OK" if OK else "EȘEC")
sys.exit(0 if OK else 1)
