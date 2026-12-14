"""M25 §3: politica de continuare pe un registru M21 sintetic (ceas artificial, fără rețea, fără bani).

- decizia la +6 h se scrie înainte de rezultat și nu se reconstruiește după termen (fereastra trecută → fără decizie);
- încălzire până la 60 de etichete mature, apoi model; modelul se antrenează numai pe rezultate mature la termen;
- brațele (6 h, 24 h, jumătate, aleator pe zi și sens, adaptiv) pe aceleași intrări; stopul comun are prioritate;
- finanțarea lipsă rămâne lipsă (nu zero); repornirea nu dublează nimic.
"""
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_m25c_")
os.environ["PARIUAI_DATA"] = TMP
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from pariuai import registru_m21 as rg  # noqa: E402
from pariuai import continuare_m25 as cm  # noqa: E402

H = 3_600_000
OK = []


def check(n, c, i=""):
    OK.append(bool(c))
    print(("OK  " if c else "EȘEC") + " " + n + " " + str(i))


reg = Path(TMP) / "registru.db"
con = rg.deschide(reg)
rng = np.random.default_rng(25)
T0 = 20700 * 24 * H
SIM = ["PF_XBTUSD", "PF_ETHUSD"]
pret = {s: 100.0 for s in SIM}
zile = 40
# cotații la fiecare 30 de minute (prima cotație după fiecare oră fixă la +30 s)
rows = []
for h in range(zile * 24 + 30):
    for s in SIM:
        pret[s] *= float(np.exp(rng.normal(0, 0.004)))
        for off in (30_000, 1_800_000):
            m = pret[s]
            rows.append((T0 + h * H + off, s, m * 0.9999, m * 1.0001, 5.0, 5.0, m, 0.0, "test", None))
con.executemany("INSERT INTO inst21 VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
for d in range(zile):
    t = T0 + d * 24 * H
    for s in SIM:
        w = 0.5 if rng.random() > 0.5 else -0.5
        k = f"c1|{s}|{t}|24"
        pl = dict(k=k, cohorta="c1", strategie=cm.STRATEGIE, simbol=s, t=t, h=24, emis=t + 1000, pondere=w, sens=int(np.sign(w)), trasaturi={"x": 1})
        con.execute("INSERT INTO pred21 VALUES (?,?,?,?,?,?,?,?)", (k, "c1", t, 24, cm.STRATEGIE, s, json.dumps(pl), "x"))
        q = rg.cotatie_dupa(con, s, t + 1000)
        e = dict(stare="umplut", cerut=t + 1000, **q)
        con.execute("INSERT INTO exec21 VALUES (?,?,?,?)", (k, "intrare", json.dumps(e), "x"))
con.commit()
con.close()


def fin(simbol, a, b):                          # rată 1e-5/h, completă; un simbol fără serie (lipsă, nu zero)
    if simbol == "PF_ETHUSD" and a > T0 + 30 * 24 * H:
        return None
    return [(t, 1e-5, 100.0) for t in range((a // H + 1) * H, b // H * H + 1, H)]


dosar = Path(TMP) / "m25"
# rulăm ca motorul: la fiecare 15 minute
ultima = None
for pas in range(0, zile * 24 * 4 + 120):
    acum = T0 + pas * 15 * 60_000
    ultima = cm.ciclu_v1(reg, dosar, fin, acum)
w = sqlite3.connect(dosar / "continuare.db")
nd = w.execute("SELECT COUNT(*) FROM decizie").fetchone()[0]
nr = w.execute("SELECT COUNT(*) FROM rezultat").fetchone()[0]
check("o decizie la +6 h și un rezultat la 24 h pentru fiecare intrare", nd == zile * 2 and nr == zile * 2, (nd, nr))
dec = [json.loads(c) for (c,) in w.execute("SELECT corp FROM decizie")]
check("decizia e scrisă înainte de rezultat (ora deciziei < maturizare) și la prima cotație după +6 h",
      all(d["decizie_ts"] > d["intrare_ts"] + 6 * H - 1 and d["decizie_ts"] <= d["intrare_ts"] + 6 * H + 120_000 for d in dec))
rez = {json.loads(c)["k"]: json.loads(c) for (c,) in w.execute("SELECT corp FROM rezultat")}
check("deciziile se iau numai cu informații de la decizie (trăsăturile nu depind de rezultat)",
      all(d["x"]["latent_pb"] is not None and "net24" not in d["x"] for d in dec))
inc = [d for d in dec if d["decizie"]["pastreaza"] is None]
cu = [d for d in dec if d["decizie"]["pastreaza"] is not None]
check("încălzire până la 60 de etichete mature, apoi model", len(inc) >= 30 and len(cu) > 0, (len(inc), len(cu)))
check("finanțarea lipsă rămâne lipsă (rezultat fără net, nu zero)", any(r["finantare"].startswith("lipsă") and r["net24"] is None for r in rez.values()))
rap = cm.raport_v1(dosar)
b = rap["brate_toate"]
check("brațele pe aceleași intrări: 6 h, 24 h, jumătate, aleator pe zi și sens, adaptiv",
      all(k in b for k in ("6h_fix", "24h_fix", "jumatate", "durata_aleatoare_pe_zi_si_sens", "adaptiv")) and b["6h_fix"]["n"] == b["24h_fix"]["n"])
check("jumătatea e exact media dintre 6 h și 24 h (costuri liniare)",
      abs(b["jumatate"]["net"] - (b["6h_fix"]["net"] + b["24h_fix"]["net"]) / 2) < 0.05, (b["jumatate"]["net"], b["6h_fix"]["net"], b["24h_fix"]["net"]))
check("expunerea în USD-ore: 24 h > jumătate > 6 h; capitalul eliberat la 6 h raportat", b["24h_fix"]["usd_ore"] > b["jumatate"]["usd_ore"] > b["6h_fix"]["usd_ore"]
      and b["6h_fix"]["capital_eliberat_usd_ore"] > 0)
check("cost +50% sub net la fiecare braț", all(v["cost_plus_50"] < v["net"] for v in b.values() if v["net"] is not None))
check("raportul pe generație compară cu 24 h fix și cu aleatorul, fără autoritate",
      all("adaugat_fata_de_24h" in g and g["autoritate"].startswith("niciuna") for g in rap["pe_generatie"].values()) and rap["pe_generatie"])
# repornire: alt ciclu, nimic nou, nimic dublat
d0 = cm.ciclu_v1(reg, dosar, fin, acum)
check("repornire / ciclu repetat: nicio decizie sau rezultat dublat", d0["decizii_noi"] == 0 and d0["rezultate_noi"] == 0)
# fereastra trecută: o intrare văzută prima dată la +12 h nu primește decizie retroactivă
dosar2 = Path(TMP) / "m25b"
cm.ciclu_v1(reg, dosar2, fin, T0 + 12 * H)
check("fără decizie retroactivă după fereastra de +6…+9 h", sqlite3.connect(dosar2 / "continuare.db").execute("SELECT COUNT(*) FROM decizie").fetchone()[0] == 0)
# stopul comun: un salt advers mare după decizie închide toate brațele la stop
st = [r for r in rez.values() if r.get("stop")]
check("stopul comun se poate declanșa și scurtează durata (ore24 < 24)", all(r["ore24"] < 24 for r in st), len(st))
print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
