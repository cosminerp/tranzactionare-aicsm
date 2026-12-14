"""M26 §1 — politica de continuare v2 pe un registru M21 sintetic (ceas artificial, fără rețea, fără bani).

- execuția deciziei la prima cotație STRICT după scriere + latență; o decizie scrisă târziu NU se execută la prețul de la +6 h;
- stopul comun pornește de la intrare (inclusiv orele 0–6), cu volatilitatea dinaintea intrării;
- finanțarea sosită târziu: rezultat provizoriu, apoi o revizie nouă cu aceleași prețuri și ore, utilizabilă de la sosire;
- antrenarea folosește o singură revizie pe etichetă; corectarea unei etichete folosite reconstruiește modelul;
- brațele M10, M13, „ieși din negative” pe aceleași intrări; incertele excluse; repornirea nu dublează nimic.
"""
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_m26k_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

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
rng = np.random.default_rng(26)
T0 = 20700 * 24 * H
SIM = ["PF_XBTUSD", "PF_ETHUSD", "PF_SOLUSD"]
pret = {s: 100.0 for s in SIM}
zile = 45
PRE = 2 * 24                                     # două zile de cotații înaintea primei intrări (volatilitatea de la intrare)
rows = []
for h in range(-PRE, zile * 24 + 30):
    for s in SIM:
        pret[s] *= float(np.exp(rng.normal(0, 0.004)))
        if s == "PF_SOLUSD" and h % 24 == 2 and (h // 24) % 3 == 2:
            pret[s] *= 0.9                       # salt advers zilnic la ora 2: stopul se atinge înainte de ora 6 (pozițiile lungi)
        for off in (30_000, 1_800_000):
            m = pret[s]
            rows.append((T0 + h * H + off, s, m * 0.9999, m * 1.0001, 5.0, 5.0, m, 0.0, "test", None))
con.executemany("INSERT INTO inst21 VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
for d in range(zile):
    t = T0 + d * 24 * H
    for s in SIM:
        w = 0.5 if (rng.random() > 0.5 or s == "PF_SOLUSD") else -0.5
        k = f"c1|{s}|{t}|24"
        pl = dict(k=k, cohorta="c1", strategie=cm.STRATEGIE, simbol=s, t=t, h=24, emis=t + 1000, pondere=w, sens=int(np.sign(w)), trasaturi={})
        con.execute("INSERT INTO pred21 VALUES (?,?,?,?,?,?,?,?)", (k, "c1", t, 24, cm.STRATEGIE, s, json.dumps(pl), "x"))
        q = rg.cotatie_dupa(con, s, t + 1000)
        con.execute("INSERT INTO exec21 VALUES (?,?,?,?)", (k, "intrare", json.dumps(dict(stare="umplut", cerut=t + 1000, **q)), "x"))
con.commit()
con.close()

SOSIRE = {}                                      # finanțarea ETH sosește cu 2 zile întârziere (lipsă, nu zero, până atunci)


def fin_la(acum):
    def fin(simbol, a, b):
        if simbol == "PF_ETHUSD" and b > acum - 2 * 24 * H:
            return None
        return [(t, 1e-5, 100.0) for t in range((a // H + 1) * H, b // H * H + 1, H)]
    return fin


stiri_cereri = []


def stiri(simbol, a, b):
    stiri_cereri.append((simbol, a, b))
    return {"n": 1 if simbol == "PF_XBTUSD" else 0, "instantaneu": "v-test"}


dosar = Path(TMP) / "m25"
for pas in range(0, zile * 24 * 4 + 400):
    acum = T0 + pas * 15 * 60_000
    if pas % 7 == 3:
        continue                                 # cicluri sărite (motorul ocupat): decizii tardive
    cm.ciclu(reg, dosar, fin_la(acum), acum, stiri=stiri)
w = sqlite3.connect(dosar / "continuare.db")
dec = {k: (json.loads(c), sc, ex) for k, c, sc, ex in w.execute("SELECT k, corp, scris, exec_ts FROM decizie2")}
check("o decizie pentru fiecare intrare", len(dec) == zile * 3, len(dec))
check("execuția e STRICT după scriere + latență (nicio umplere în trecut)",
      all(ex is not None and ex > sc + cm.LATENTA_MS - 1 for _, sc, ex in dec.values()))
tard = [d for d, sc, ex in dec.values() if not d["la_timp"]]
check("deciziile tardive sunt marcate și executate după scriere, nu la cotația de +6 h",
      tard and all(dec[d["k"]][2] > d["q6"]["ts"] for d in tard), len(tard))
check("știrile vin din instantaneu (numai înainte de scriere), înregistrate, în afara modelului",
      all(dec[f"c1|{s}|{a // (24 * H) * 24 * H}|24"][1] == b for s, a, b in stiri_cereri) and all("stiri" in d["x"] for d, _, _ in dec.values()) and "stiri" not in cm.VARIABILE)
rev = {}
for k, rv, disp, c in w.execute("SELECT k, revizie, disponibil_la, corp FROM rezultat_rev ORDER BY k, revizie"):
    rev.setdefault(k, []).append((rv, disp, json.loads(c)))
eth = [v for k, v in rev.items() if "ETHUSD" in k]
check("finanțarea întârziată: revizia 0 provizorie (nedisponibilă), revizia 1 completă cu ACELEAȘI prețuri și ore",
      eth and all(len(v) == 2 and v[0][2]["stare"] == "provizoriu" and v[0][1] is None and v[1][2]["stare"] == "complet"
                  and v[0][2]["preturi"] == v[1][2]["preturi"] and v[1][1] >= v[1][2]["matur_la"] + 2 * 24 * H - H for v in eth),
      [len(v) for v in eth][:5])
sol = [v[-1][2] for k, v in rev.items() if "SOLUSD" in k and v[-1][2].get("stare") == "complet"
       and ((int(k.split("|")[2]) - T0) // (24 * H)) % 3 == 2]
check("stopul de la intrare se atinge înainte de ora 6 (salt la ora 2) și închide toate brațele la stop",
      sol and all(x["stop_inainte_decizie"] and x["net6"] == x["net24"] and x["ore24"] < 6 for x in sol), len(sol))
inc = [v[-1][2] for v in rev.values() if v[-1][2].get("stare") == "incert"]
check("fără volatilitatea de la intrare sau traseu orar: incert, exclus", all(x.get("motiv") for x in inc))
mods = [(v, json.loads(c), json.loads(f)) for v, c, f in w.execute("SELECT versiune, corp, folosite FROM model2")]
check("o singură revizie pe etichetă în antrenare", all(len({x.rsplit(':', 1)[0] for x in f}) == len(f) for _, _, f in mods))
ok_disp = True
for v, c, f in mods:
    taiere = c["taiere"]
    for x in f:
        k, rv = x.rsplit(":", 1)
        d = [z for z in rev[k] if z[0] == int(rv)][0][1]
        ok_disp &= d is not None and d <= taiere
check("o etichetă completată devine utilizabilă numai de la ora completării (nu retroactiv)", ok_disp)
rap = cm.raport(dosar)
b = rap["brate"]
check("brațele noi pe aceleași intrări (M25 martor, M10, M13, ieși din negative, aleator)",
      all(k in b for k in ("adaptiv_M25", "E26_M10", "E26_M13", "iesi_din_negative", "24h_fix", "durata_aleatoare_pe_zi_si_sens")) and
      b["6h_fix"]["n"] == b["24h_fix"]["n"] == b["iesi_din_negative"]["n"], {k: v["n"] for k, v in b.items()})
check("raport separat pe pozițiile negative la decizie și pe simularea retrospectivă", rap["brate_negative_la_decizie"] and rap["brate_retro"])
check("modelele M10 și M13 au fost antrenate după încălzire", rap["model"]["m10"] and rap["model"]["m13"], rap["model"])
# corectarea unei etichete folosite → model reconstruit
v0, c0, f0 = sorted(mods, key=lambda z: z[1]["taiere"])[-1]
k0 = f0[0].rsplit(":", 1)[0]
rv0, _, corp0 = rev[k0][-1]
corp0 = dict(corp0, delta_pb=(corp0["delta_pb"] or 0) + 1.0)
w.execute("INSERT INTO rezultat_rev VALUES (?,?,?,?,?,?,?,?)", (k0, rv0 + 1, "x", acum, "corectare test", cm.VERSIUNE2, json.dumps(corp0), "y"))
w.commit()
r2 = cm.ciclu(reg, dosar, fin_la(acum), acum, stiri=stiri)
check("corectarea unei etichete folosite reconstruiește modelul", "#c" in (r2["raport"]["model"]["versiune"] or ""), r2["raport"]["model"]["versiune"])
r3 = cm.ciclu(reg, dosar, fin_la(acum), acum, stiri=stiri)
check("repornire / ciclu repetat: nicio decizie, rezultat sau revizie dublată",
      r3["decizii_noi"] == 0 and r3["rezultate_noi"] == 0 and r3["revizii_noi"] == 0)
print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
