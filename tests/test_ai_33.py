import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 33 — N4 (Mandatul 03 §2.2), experimentul C01: regula simplă, coordonatorul învățat și câte o ablație pe rol, pe
aceleași oportunități, același risc și aceleași costuri.

Pe date sintetice (traseul calculului, nu economie):
(1) reproducerea: regula și coordonatorul refăcute din registru dau EXACT deciziile stocate (coord-ctl-1 din `decide_ctl`,
    coord-g1 din `_G1` reantrenat la 6 bare pe etichete maturizate);
(2) descompunerea: net = alegerea activului + direcția + piața la întâmplare, exact; CASH = (2 − poziții) × (−piața);
(3) rolul duplicat: în regula veche dublarea lui R01 schimbă decizii; cu rolurile redundante grupate (Spearman > 0,80 sau
    voturi identice) dublarea nu schimbă nicio decizie, nici în regulă, nici în modelul învățat;
(4) familia: sub pragul de date ajustarea e 0 (ponderile rămân neschimbate); cu date, ajustarea trage predicția spre familie,
    dar mai puțin decât un model separat (regularizată spre comun);
(5) comparația pereche: diferența pe bară, media pe zile, pozițiile și deciziile discordante numărate corect;
(6) fără viitor: deciziile nematurizate și etichetele de după `acum` nu schimbă rezultatul;
(7) `pas` scrie numai rândul C01 din `acad_experimente`, nu recalculează fără decizii noi; academia îl cheamă într-un try separat."""
import inspect
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n_ok += 1
    print("ok:", m)


try:
    from pariuai.company import experiment_c01 as C  # noqa: E402
except ImportError as e:
    print("PICAT: lipsește N4 (pariuai.company.experiment_c01):", e)
    sys.exit(1)
from pariuai.company import academy, coordinator  # noqa: E402
from pariuai.experiment_scenarii import SCHEMA_SCENARII  # noqa: E402

H = 3_600_000
T_START = 1_796_000_400_000 - (1_796_000_400_000 % (24 * H))
DESKS = {"C01": [f"C{i}/USD:USD" for i in range(8)], "E01": [f"E{i}X/USD:USD" for i in range(6)]}
SEL = list(coordinator.SELECTIE)


def construieste(path, bare=84, seed=7):
    """Două birouri; pe fiecare bară: voturi pe rol, R09/R10/R04/R05/R08, etichete nete; deciziile stocate sunt făcute exact
    ca în `coordinator.pas` (regula cu `decide_ctl`, candidatul cu `_G1` reantrenat la 6 bare pe etichete maturizate)."""
    rng = np.random.default_rng(seed)
    con = sqlite3.connect(path)
    con.executescript(coordinator.SCHEMA)
    con.execute(SCHEMA_SCENARII)
    con.executemany("INSERT OR IGNORE INTO acad_experimente VALUES (?,?,?,?,?,?,?,NULL)", [(*x, 0, "in_desfasurare") for x in coordinator.EXPERIMENTE])
    X_rows, lab_rows, dec = [], [], []
    for b in range(bare):
        T = T_START + b * H
        for desk, syms in DESKS.items():
            vot = {r: {} for r in SEL}
            for r in SEL:
                for sy in rng.choice(syms, size=3, replace=False):
                    vot[r][str(sy)] = int(rng.choice([-1, 1]))
            pl = {sy: float(rng.uniform(0.2, 0.8)) for sy in syms}
            ps = {sy: float(rng.uniform(0.2, 0.8)) for sy in syms}
            cost = {sy: float(rng.uniform(16, 40)) for sy in syms}
            fund = {sy: float(rng.normal(0, 3)) for sy in syms}
            pst = float(rng.uniform(0, 1))
            tv = coordinator._total_voturi({"voturi": vot})
            fam_bias = 25.0 if desk.startswith("E") else 0.0
            for sy in syms:
                X_rows.append((T, desk, sy, float(tv.get(sy, 0)), pl[sy], ps[sy], cost[sy], fund[sy], pst))
                mis = 120 * (pl[sy] - ps[sy]) + 15 * tv.get(sy, 0) + rng.normal(0, 60) + fam_bias
                lab_rows.append((T, sy, 6, 0.0, 0.0, fund[sy], mis, mis - cost[sy], -mis - cost[sy]))
            dec.append((T, desk, vot, pl, ps, cost, fund, pst))
    con.executemany("INSERT INTO acad_coord_x VALUES (?,?,?,?,?,?,?,?,?)", X_rows)
    con.executemany("INSERT INTO lab_scenarii (ts, symbol, h, sp0, sp1, fund_pb, brut_pb, net_long_pb, net_short_pb) VALUES (?,?,?,?,?,?,?,?,?)", lab_rows)
    con.commit()
    X_all = pd.DataFrame(X_rows, columns=["ts", "desk", "symbol", "voturi", "pl", "ps", "cost", "fund", "pstres"])
    L = pd.DataFrame(lab_rows, columns=["ts", "symbol", "h", "sp0", "sp1", "fund_pb", "brut_pb", "net_long_pb", "net_short_pb"])
    XL = X_all.merge(L[["ts", "symbol", "net_long_pb", "net_short_pb"]], on=["ts", "symbol"])
    g1, t_g1 = None, None
    for T, desk, vot, pl, ps, cost, fund, pst in dec:
        I = {"voturi": vot, "pl": pl, "ps": ps, "cost": cost, "fund": fund, "pstres": pst, "lipsa": [], "spread": {},
             "surse": {r: "comun-g1" for r in coordinator.ROLURI}, "simboluri": sorted(DESKS[desk])}
        T0 = (T // (6 * H)) * 6 * H
        if t_g1 != T0:
            g1, t_g1 = coordinator._G1(XL[XL["ts"] <= T0 - 7 * H].reset_index(drop=True)), T0
        Xb = X_all[(X_all["ts"] == T) & (X_all["desk"] == desk)].sort_values("symbol").reset_index(drop=True)
        for model, (poz, _m, _r) in ((coordinator.CTL, coordinator.decide_ctl(I)), (coordinator.G1, coordinator.decide_g1(I, Xb, g1))):
            for p in poz:
                p["w_cro"] = p["w_cio"]
            con.execute("INSERT INTO acad_decizii (ts, desk, model, h, decizie, pozitii, surse, refuzat, stare, rev, emis_la, provenienta) "
                        "VALUES (?,?,?,?,?,?,?,?,?,1,?,?)",
                        (T, desk, model, 6, coordinator._eticheta(poz), json.dumps(poz), json.dumps({"voturi": vot}), "[]", "complete", T, "replay"))
    con.commit()
    return con


d = Path(tempfile.mkdtemp())
con = construieste(d / "a.db")
acum = T_START + 84 * H + 7 * H
R = C.calculeaza(con, acum)

# (1) reproducerea
ok(R["oportunitati"] == 84 * 2 and R["bare"] == 84, f"aceleași oportunități pentru toate variantele: {R['oportunitati']} (bară × birou)")
ok(R["reproducere"]["regula_potrivire"] == 1.0, f"regula refăcută = decizia stocată pe {R['reproducere']['regula_potrivire']:.0%} din oportunități")
ok(R["reproducere"]["coordonator_potrivire"] == 1.0, f"coordonatorul refăcut (walk-forward) = decizia stocată pe {R['reproducere']['coordonator_potrivire']:.0%}")
V = R["toate"]["variante"]
ok(V["coordonator"]["pozitii"] > 0 and V["regula"]["pozitii"] > 0, f"ambele intră: regula {V['regula']['pozitii']}, coordonatorul {V['coordonator']['pozitii']} poziții")
ok(V["regula"]["net_pb_capital"] == V["regula_stocata"]["net_pb_capital"]
   and V["coordonator"]["net_pb_capital"] == V["coordonator_stocat"]["net_pb_capital"], "netul variantelor refăcute = netul celor stocate")

# (2) descompunerea exactă
univ = {"A": (10.0, -30.0), "B": (-20.0, 0.0), "C": (40.0, -60.0)}
dd = C.descompune([{"symbol": "C", "sens": 1}, {"symbol": "B", "sens": -1}], univ)
ok(abs(dd["net"] - (dd["activ"] + dd["directie"] + dd["piata"])) < 1e-9 and abs(dd["net"] - 40.0) < 1e-9, f"net = activ + direcție + piață: {dd}")
piata = (np.mean([10, -20, 40]) + np.mean([-30, 0, -60])) / 2
ok(abs(dd["activ"] - ((40 - 10) + (0 - (-30)))) < 1e-9 and abs(dd["piata"] - 2 * piata) < 1e-9, "activul = față de media universului pe același sens")
d0 = C.descompune([], univ)
ok(abs(d0["cash"] - (-2 * piata)) < 1e-9 and d0["net"] == 0, f"CASH pe ambele sensuri = −2 × piața ({d0['cash']:+.1f} pb)")
for n, v in V.items():
    e = v["efecte_pb_capital"]
    if abs(v["net_pb_capital"] - (e["alegerea_activului"] + e["directia"] + e["piata_la_intamplare"])) > 0.3:
        ok(False, f"identitatea efectelor pentru {n}")
ok(True, "identitatea net = activ + direcție + piață ține pe toate variantele")

# (3) rolul duplicat
P = R["toate"]["perechi"]
ok(P["regula_dublu_minus_regula"]["decizii_discordante"] > 0, f"regula veche: R01 dublat schimbă {P['regula_dublu_minus_regula']['decizii_discordante']} decizii (dublează influența)")
ok(P["regula_grupat_dublu_minus_regula_grupat"]["decizii_discordante"] == 0, "regula cu roluri grupate: duplicatul nu schimbă nicio decizie")
ok(P["coordonator_grupat_dublu_minus_coordonator_grupat"]["decizii_discordante"] == 0, "modelul învățat cu roluri grupate: duplicatul nu schimbă nicio decizie")
vt = {"R01": {"A": 1, "B": -1}, "R02": {"A": 1}}
ok(C.total_voturi(vt, dublu="R01") == {"A": 3, "B": -2}, "fără grupuri, dublarea dublează voturile lui R01")
ok(C.total_voturi(vt, dublu="R01", grupuri=[["R01"], ["R02"]]) == C.total_voturi(vt, grupuri=[["R01"], ["R02"]]) == {"A": 2.0, "B": -1.0},
   "cu grupuri, duplicatul intră în grupul rolului: totalul nu se schimbă")
Vg = pd.DataFrame({"R01": [1, -1, 0, 1, 0, -1], "R02": [1, -1, 0, 1, 0, -1], "R03": [0, 1, -1, 0, 1, 0]})
ok(C.grupuri_roluri(Vg, ["R01", "R02", "R03"]) == [["R01", "R02"], ["R03"]], "rolurile cu aceeași informație formează un grup, celelalte rămân singure")
ok(R["grupuri_ultima_reantrenare"] == [[r] for r in sorted(SEL)], "rolurile independente rămân separate (grupurile reale nu se inventează)")

# (4) familia: date insuficiente → ponderile rămân neschimbate; cu date → ajustare regularizată spre comun
rng = np.random.default_rng(3)
n = 600
A = np.column_stack([np.ones(n), rng.normal(size=(n, 6))])
fam = np.array(["crypto"] * 560 + ["indici"] * 40)
ts = np.arange(n) * H // 5
Y = np.column_stack([A @ np.array([0, 10, 0, 0, 0, 0, 0]) + rng.normal(0, 5, n), rng.normal(0, 5, n)])
Y[fam == "indici", 0] += 60
st = {}
m = C.ajusteaza(A, Y, ts, fam, C.CONFIG, st)
ok(st == {"crypto": [1, 0], "indici": [0, 1]} and "indici" not in m[1][1], "familia sub prag (40 < 200 rânduri): fără ajustare, ponderile comune")
cfg2 = dict(C.CONFIG, min_fam=20, min_fam_bare=5)
m2 = C.ajusteaza(A, Y, ts, fam, cfg2)
mi = A[fam == "indici"]
pc = mi @ m2[0][1]
pf = mi @ (m2[0][1] + m2[1][1]["indici"])
sep = C._ridge(mi, Y[fam == "indici", 0], 0.0)
ok(pc.mean() < pf.mean() < (mi @ sep).mean(), f"cu date: predicția pe familie {pc.mean():+.1f} → {pf.mean():+.1f} pb, sub modelul separat {(mi @ sep).mean():+.1f} (trasă spre comun)")
ok(R["familii"].get("actiuni") is not None, f"starea ajustărilor pe familie e raportată: {R['familii']}")

# (5) comparația pereche
u2 = {(0, "C01"): {"A": (10.0, -10.0), "B": (-5.0, 5.0)}, (H, "C01"): {"A": (3.0, -3.0), "B": (1.0, -1.0)}}
Aa = {(0, "C01"): [{"symbol": "A", "sens": 1}], (H, "C01"): [{"symbol": "B", "sens": -1}]}
Bb = {(0, "C01"): [{"symbol": "A", "sens": 1}], (H, "C01"): []}
pp = C.pereche(Aa, Bb, u2, sorted(u2))
ok(pp["pozitii_discordante"] == 1 and pp["decizii_discordante"] == 1 and abs(pp["total"] - C.MARIME * -1.0) < 1e-9 and pp["bare"] == 2,
   f"pereche: 1 poziție și 1 decizie discordantă, diferența {pp['total']:+.2f} pb din capital")
pr = P["coordonator_minus_regula"]
ok(pr["zile"] == 4 and pr["bare"] == 84 and pr["decizii_discordante"] > 0, f"coordonator − regulă: {pr['zile']} zile, {pr['bare']} bare, {pr['decizii_discordante']} decizii discordante")
ok(R["verdict"].startswith("insuficient"), f"sub 14 zile: «{R['verdict']}»")

# (6) fără viitor
acum2 = T_START + 60 * H
R2 = C.calculeaza(con, acum2)
ok(R2["pana_la"] + 7 * H <= acum2, "intră numai deciziile maturizate la `acum`")
con.execute("UPDATE lab_scenarii SET net_long_pb = net_long_pb + 500, net_short_pb = net_short_pb - 500 WHERE ts + ? > ?", (6 * H, acum2))
con.commit()
R3 = C.calculeaza(con, acum2)
ok(json.dumps(R2["toate"], sort_keys=True) == json.dumps(R3["toate"], sort_keys=True), "etichetele de după `acum` nu schimbă nimic")
con.execute("UPDATE lab_scenarii SET net_long_pb = net_long_pb - 500, net_short_pb = net_short_pb + 500 WHERE ts + ? > ?", (6 * H, acum2))
con.commit()

# (7) scrierea și academia
e1_inainte = con.execute("SELECT rezultat, stare FROM acad_experimente WHERE id = 'E1-cost-sau-selectie'").fetchone()
r1 = C.pas(con, acum)
row = con.execute("SELECT rezultat, stare FROM acad_experimente WHERE id = ?", (C.ID,)).fetchone()
ok(row is not None and json.loads(row[0])["oportunitati"] == R["oportunitati"] and row[1] == "in_desfasurare", "rezultatul e scris în rândul C01")
ok(con.execute("SELECT rezultat, stare FROM acad_experimente WHERE id = 'E1-cost-sau-selectie'").fetchone() == e1_inainte, "rândul E1 rămâne neatins")
n_dec = con.execute("SELECT COUNT(*), SUM(net_pb IS NULL) FROM acad_decizii").fetchone()
r2 = C.pas(con, acum)
ok(r2 == json.loads(json.dumps(r1, default=str)) and con.execute("SELECT COUNT(*), SUM(net_pb IS NULL) FROM acad_decizii").fetchone() == n_dec,
   "fără decizii noi nu se recalculează; deciziile nu se ating")
src = inspect.getsource(academy.pas)
ok("experiment_c01.pas(con, acum)" in src and src.index("experiment_e1.pas") < src.index("experiment_c01.pas") and "eroare_c01" in src,
   "academia cheamă C01 după E1, într-un try separat")
ok(len(C.AMPRENTA) == 12 and C.CONFIG["marime"] == 0.10, f"configurația e înghețată (amprenta {C.AMPRENTA})")
con.close()
print(f"\nTOATE CELE {n_ok} VERIFICĂRI AU TRECUT")
