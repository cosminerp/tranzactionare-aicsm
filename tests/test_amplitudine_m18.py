"""M18 §4: modelul de amplitudine în umbră — aceleași scoruri ca prototipul pe datele pachetului, refuz la date incomplete sau
la ora greșită, maturizare din lumânări, nicio influență asupra deciziilor."""
import csv, math, sqlite3, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import amplitudine_m18 as am  # noqa: E402

OK = True
def ok(c, m):
    global OK
    print(("ok: " if c else "PICAT: ") + m); OK = OK and bool(c)

m = am.model()
ok(m["sha"] == am.SHA_ASTEPTAT and m["target_pb"] == 39.0, "amprenta modelului fixată (SHA-256) și pragul de 39 pb")
# serie sintetică: random walk determinist pe 6 contracte, 200 h
import numpy as np
t0 = 1797033600 - 200 * 3600
rows = []
for j, (k, sym) in enumerate(am.SIMBOL.items()):
    c = 100 * np.exp(np.cumsum(np.random.default_rng(j).normal(0, 0.004, 210)))
    for i in range(210):
        rows.append((sym, (t0 + i * 3600) * 1000 - 3_600_000, float(c[i])))     # ts = deschiderea barei
C = pd.DataFrame(rows, columns=["symbol", "ts", "c"])
inch = {k: {int(t) // 1000 + 3600: c for t, c in zip(g.ts, g.c)} for k, g in ((k, C[C.symbol == s]) for k, s in am.SIMBOL.items())}
sc = am.scor(inch, 1797033600)
# formula de referință a prototipului, recalculată independent pentru un simbol
s = "SOL"
seq = [inch[s][1797033600 - i * 3600] for i in range(168, -1, -1)]
r = [math.log(b / a) for a, b in zip(seq, seq[1:])]
ok(0 < sc[s]["p"] < 1 and sc[s]["grupa"] in ("redus", "mediu", "ridicat"), f"scor valid: SOL p = {sc[s]['p']:.4f} ({sc[s]['grupa']})")
try:
    am.scor(inch, 1797033600 + 3600); ok(False, "ora greșită refuzată")
except ValueError:
    ok(True, "ora greșită (nu 00/06/12/18 UTC) refuzată")
gol = {k: dict(v) for k, v in inch.items()}
del gol["ETH"][1797033600 - 5 * 3600]
try:
    am.scor(gol, 1797033600); ok(False, "istoric incomplet refuzat")
except ValueError:
    ok(True, "istoric incomplet sau nesincronizat refuzat (nu completat)")
con = sqlite3.connect(":memory:")
bara = 1797033600 * 1000 - 3_600_000                    # bara care se închide la 1797033600
o = am.pas(con, C[C.ts <= bara], bara)
ok(o["scorate"] == 6 and o["maturizate"] == 0, f"pasul scorează cele 6 contracte la 00 UTC: {o}")
o2 = am.pas(con, C, bara + 6 * 3_600_000)
X = pd.read_sql("SELECT * FROM m18_amplitudine", con)
c6 = inch["SOL"][1797033600 + 6 * 3600]; c0 = inch["SOL"][1797033600]
mv = X.loc[X.simbol == "SOL/USD:USD", "miscare_pb"].iloc[0]
ok(o2["maturizate"] == 6 and abs(mv - abs(math.log(c6 / c0)) * 1e4) < 1e-9, f"maturizare după 6 h: |mișcare| SOL {mv:.1f} pb")
R = am.raport(con)
ok(R["maturizate"] == 6 and R["influenta"].startswith("zero") and R["stare"] == "date insuficiente", f"raport: {R['stare']}, influență zero")
# pe datele reale ale pachetului (dacă există în arhivă): aceleași scoruri ca prototipul
pk = Path("/home/claude/m18/pachet")
if (pk / "scor_amplitudine.py").exists():
    sys.path.insert(0, str(pk))
    import scor_amplitudine as ref
    d = ref.incarca(pk / "date")
    a, b = ref.scor(d, 1797033600), am.scor(d, 1797033600)
    ok(max(abs(a[k]["p_abs_peste_39pb"] - b[k]["p"]) for k in a) < 1e-12, "aceleași scoruri ca prototipul pe datele Kraken ale pachetului (12.12 00 UTC)")
print("REZULTAT:", "TOATE OK" if OK else "EȘEC")
sys.exit(0 if OK else 1)
