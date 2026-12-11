import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 34 — U8: tranzacții „în minte” la scară, în învățarea rapidă de la U2, prin poartă.

Fiecare predicție (|semnal| > 0,05) a fiecărei voci, pe fiecare piață, devine o tranzacție virtuală evaluată pe mijloc,
după costuri și funding (`lab_scenarii`, h = 6). Scorul vocii = netul pe bară (o bară = un vot) din ultimele 72 h de
rezultate încheiate; ponderile U8 intră în decizie numai când, bară cu bară pe 7 zile, ansamblul refăcut cu ele bate
ansamblul care a decis (t ajustat ≥ 2, ≥ 48 de bare) fără să taie piețele cu |semnal| > 0,05 (pozițiile de studiu).

Verifică: tranzacțiile virtuale (latura = semnul, netul scenariului, pragul); vocea care câștigă după costuri primește
ponderea cea mai mare, „istoric” 0; fără viitor (rezultatele încheiate după T, inversate, nu schimbă nimic); poarta se
deschide pe o voce cu avantaj real și rămâne închisă pe zgomot și când ar tăia pozițiile de studiu; `current_weights`
folosește ponderile U8 numai cu poarta deschisă; `learn_from_outcomes` calculează raportul o dată pe bară; raportul e
JSON. Pică pe codul vechi (lipsește `pariuai.tranzactii_minte`)."""
import json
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
    from pariuai import tranzactii_minte as tm
except Exception as e:  # codul vechi
    ok(False, f"lipsește U8 (pariuai.tranzactii_minte): {e}")

from pariuai.brain import VOCI, Brain, _combina  # noqa: E402
from pariuai.store import Store  # noqa: E402

H = 3_600_000
T0 = 1_796_000_000_000 // H * H
N_BARE, N_PIETE = 150, 30


def construieste(store, castigator="trend", zgomot_seed=1, mic=False):
    """Predicții + scenarii sintetice. `castigator` nimerește semnul mișcării pe mijloc; restul: zgomot; ansamblul
    salvat = combinația cu ponderi egale (ca decizia de acum)."""
    rng = np.random.default_rng(zgomot_seed)
    pred, scen = [], []
    w_egal = {v: 1.0 / len(VOCI) for v in VOCI}
    pid = 0
    for b in range(N_BARE):
        ts = T0 + b * H
        mis = rng.normal(0, 120, N_PIETE)                  # mișcarea pe mijloc în 6 h, pb
        cost = 40.0
        nl, ns = mis - cost, -mis - cost
        if mic:  # vocile de preț cu înclinarea comună „scade” (ca acum): ansamblul trece pragul pe toate piețele
            V = pd.DataFrame({v: -0.3 + rng.uniform(-0.05, 0.05, N_PIETE) for v in VOCI})
        else:
            V = pd.DataFrame({v: rng.uniform(-0.3, 0.3, N_PIETE) for v in VOCI})
        V["kronos"] = 0.0
        V["istoric"] = 0.2
        if castigator:
            mag = 0.06 if mic else 0.3
            V[castigator] = np.where(mis > 0, mag, -mag)
        _, _, comb, _ = _combina(V, w_egal)
        V["ansamblu"] = comb.clip(-1, 1)
        for i in range(N_PIETE):
            sym = f"P{i}/USD:USD"
            for v in list(VOCI) + ["ansamblu"]:
                if V.at[i, v] != 0:
                    pid += 1
                    pred.append((pid, ts, sym, v, 6, float(V.at[i, v]), 0.0, 1.0, 0.001, 1, -1))
            scen.append((ts, sym, 6, 0.001, 0.001, 0.0, float(mis[i]), float(nl[i]), float(ns[i])))
    store.executemany("INSERT INTO predictions VALUES (?,?,?,?,?,?,?,?,?,?,?)", pred)
    store.execute("CREATE TABLE IF NOT EXISTS lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, "
                  "fund_pb REAL, brut_pb REAL, net_long_pb REAL, net_short_pb REAL, PRIMARY KEY (ts, symbol, h))")
    store.executemany("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", scen)


tmp = Path(tempfile.mkdtemp())
st = Store(tmp / "a.db")
construieste(st, "trend")
ACUM = T0 + (N_BARE + 7) * H

# (1) tranzacțiile virtuale
p, s = tm.incarca(st, T0, ACUM)
tr = tm.tranzactii(p, s)
x = p.merge(s, on=["ts", "symbol"])
x = x[x["signal"].abs() > tm.PRAG]
ok(len(tr) == len(x) and len(tr) > 30_000, f"o tranzacție virtuală pe fiecare predicție cu |semnal| > 0,05 ({len(tr)})")
r0 = tr[(tr["voice"] == "trend")].iloc[0]
sc0 = s[(s["ts"] == r0["ts"]) & (s["symbol"] == r0["symbol"])].iloc[0]
ok(r0["net_pb"] == (sc0["net_long_pb"] if r0["side"] > 0 else sc0["net_short_pb"]),
   "netul = netul scenariului pe latura semnului (mijloc, după costuri și funding)")
ok(float(tr[tr["voice"] == "trend"]["net_pb"].mean()) > 40 and float(tr[tr["voice"] == "relatii"]["net_pb"].mean()) < -20,
   "vocea care nimerește câștigă după costuri, zgomotul pierde costul")

# (2) ponderile U8
pb = tm.pe_bara(tr)
sc = tm.scor(pb, ACUM)
w = tm.ponderi(sc)
ok(w is not None and max(w, key=w.get) == "trend" and w["istoric"] == 0.0 and abs(sum(w.values()) - 1) < 1e-9,
   f"ponderea cea mai mare la vocea care câștigă după costuri, „istoric” 0 (trend {w['trend']:.3f}, relatii {w['relatii']:.3f})")
ok(min(v for k, v in w.items() if k != "istoric") >= tm.PODEA / 7 - 1e-12, "10% egal: nicio voce nu dispare")

# (3) fără viitor: rezultatele încheiate după T, inversate, nu schimbă scorul la T
T = T0 + 100 * H
sc_t = tm.scor(pb, T)
pb2 = pb.copy()
viitor = pb2.index.to_numpy("int64") + 7 * H > T
pb2.loc[viitor] = -pb2.loc[viitor] * 10
ok(tm.scor(pb2, T) == sc_t and any(viitor), "scorul la T folosește numai barele încheiate până la T (viitorul inversat: identic)")
ok(all(n <= 72 for _, n in sc_t.values()), "cel mult 72 h de rezultate în scor")

# (4) poarta: se deschide pe un avantaj real, fără să taie pozițiile de studiu
g = tm.poarta(p, s, pb, ACUM)
ok(g["deschisa"] and g["bare"] >= 48 and g["dif_pb"] > 0 and g["t_ajustat"] >= 2 and g["piete_u8"] >= g["piete_acum"],
   f"poarta deschisă: U8 {g['net_u8_pb']} față de {g['net_acum_pb']} pb pe bară, t {g['t_ajustat']}, {g['bare']} bare")

# (5) pe zgomot rămâne închisă
st2 = Store(tmp / "b.db")
construieste(st2, None, zgomot_seed=7)
p2, s2 = tm.incarca(st2, T0, ACUM)
g2 = tm.poarta(p2, s2, tm.pe_bara(tm.tranzactii(p2, s2)), ACUM)
ok(not g2["deschisa"] and g2["motiv"], f"zgomot: poarta închisă ({g2['motiv']})")

# (6) închisă când ar tăia piețele cu |semnal| > 0,05 (pozițiile de studiu)
st3 = Store(tmp / "c.db")
construieste(st3, "trend", zgomot_seed=3, mic=True)
p3, s3 = tm.incarca(st3, T0, ACUM)
g3 = tm.poarta(p3, s3, tm.pe_bara(tm.tranzactii(p3, s3)), ACUM, eta=40.0)
ok(not g3["deschisa"] and "studiu" in g3["motiv"] and g3["piete_u8"] < g3["piete_acum"],
   f"ar tăia pozițiile de studiu ({g3['piete_u8']} < {g3['piete_acum']} piețe pe bară): închisă")

# (7) decizia: ponderile U8 numai cu poarta deschisă
br = Brain.__new__(Brain)
br.weights = {v: 1.0 / len(VOCI) for v in VOCI}
br.weights_regime = {}
br.u8 = {}
w_vechi = br.current_weights()
br.u8 = {"ponderi": w, "poarta": {"deschisa": False}}
ok(br.current_weights() == w_vechi, "poarta închisă: ponderile din decizie neschimbate")
br.u8 = {"ponderi": w, "poarta": {"deschisa": True}}
wd = br.current_weights()
ok(abs(wd["trend"] - w["trend"] / sum(x for k, x in w.items() if k != "istoric")) < 1e-12 and wd["istoric"] == 0.0,
   "poarta deschisă: decizia folosește ponderile U8 („istoric” tot 0)")

# (8) raportul o dată pe bară, din learn_from_outcomes, și e JSON
r = tm.raport(st, ACUM)
ok(r["tranzactii_72h"] > 0 and r["ponderi"] and r["poarta"]["deschisa"] and json.dumps(r),
   f"raportul: {r['tranzactii_24h']} tranzacții virtuale în 24 h, ponderi, poarta; serializabil JSON")
import inspect  # noqa: E402
src = inspect.getsource(Brain.learn_from_outcomes)
ok("tranzactii_minte.raport" in src and "_u8_bara" in src, "learn_from_outcomes calculează U8 o dată pe bară")
ok("tranzactii_minte" in inspect.getsource(Brain.status), "U8 apare în starea creierului (panou)")

print(f"\nTOATE CELE {n_ok} VERIFICĂRI AU TRECUT")
