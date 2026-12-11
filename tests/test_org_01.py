"""[M12 §4] birourile virtuale și departamentele (company.organizare): o specializare utilă apare, una duplicată e refuzată,
ciclul creat → activ → evaluat → calificat / suspendat / arhivat, identitatea unică după repornire."""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.company import influenta, organizare  # noqa: E402

H, ZI = 3_600_000, 24 * 3_600_000
n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n_ok += 1
    print("ok:", m)


con = sqlite3.connect(":memory:")
con.executescript(influenta.SCHEMA)
con.execute("CREATE TABLE acad_trials (trial_id TEXT, analyst_id TEXT, model TEXT, stare TEXT, generatie INTEGER, parinte TEXT, ipoteza TEXT, motiv TEXT, creat_la INTEGER)")
con.execute("CREATE TABLE acad_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER)")
M = {"C01-R06|m": "A", "C02-R06|m": "B", "C03-R06|m": "dublura A", "E01-R06|m": "inutil"}
for i, k in enumerate(M):
    a, m = k.split("|")
    con.execute("INSERT INTO acad_trials VALUES (?,?,?,?,?,?,?,?,?)", (f"t{i}", a, m, "in_examinare", 2, f"p{i}", "ipoteza", "eroarea măsurată", 1))
rng = np.random.default_rng(1)
Z0 = 20_000
A0 = Z0 * ZI
rows = []
for z in range(30):
    a, b = rng.normal(3, 6), rng.normal(3, 6)
    for k, v in (("C01-R06|m", a), ("C02-R06|m", b), ("C03-R06|m", a + rng.normal(0, 0.2)), ("E01-R06|m", -2 + rng.normal(0, 1))):
        an, mo = k.split("|")
        desk = an.split("-")[0]
        for j in range(2):
            T = (Z0 + z) * ZI + (5 + j) * H
            prov = "replay" if z < 4 else "shadow_prospectiv"
            rows.append((T, desk, "-", "-", "baza", "CASH", "[]", prov, 0.0, 0, "complete", T))
            rows.append((T, desk, an, mo, "cu", "LONG", "[1]", prov, v / 2, 1, "complete", T))
con.executemany("INSERT OR IGNORE INTO inf_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
con.commit()
# ziua 5: înființare din primele zile (≥ 24 de bare = 12 zile × 2) — rulăm la ziua 14
t1 = A0 + 14 * ZI
r = organizare.pas(con, t1)
U = con.execute("SELECT unitate_id, membri, stare FROM org_unitati WHERE tip = 'birou_virtual'").fetchall()
ok(len(U) == 1 and set(json.loads(U[0][1])) == {"C01-R06|m", "C02-R06|m"}, f"biroul virtual apare din doi candidați utili și complementari: {U}")
ref = dict(con.execute("SELECT candidat, motiv FROM org_refuzuri").fetchall())
ok("C03-R06|m" in ref and ref["C03-R06|m"].startswith("duplicat"), f"specializarea duplicată e refuzată: {ref.get('C03-R06|m')}")
ok("E01-R06|m" not in json.loads(U[0][1]), "candidatul fără contribuție pozitivă nu intră")
ok(organizare.pas(con, t1 + H).get("sarit"), "o singură organizare pe zi (repornirea nu reface)")
con.execute("DELETE FROM acad_puls")
organizare.pas(con, t1 + 2 * H)
ok(con.execute("SELECT COUNT(*) FROM org_unitati").fetchone()[0] == 1, "după repornire: aceeași identitate, nicio dublură")
# ziile următoare: activ → evaluat → calificat (diversificarea ridică limita inferioară peste cea a celui mai bun membru)
con.execute("UPDATE org_unitati SET creat_la = ?", (A0,))
con.execute("DELETE FROM acad_puls")
organizare.pas(con, A0 + 31 * ZI)
st = [r[0] for r in con.execute("SELECT stare FROM org_istoric ORDER BY id").fetchall()]
ok(st[:3] == ["creat", "activ", "evaluat"] and st[-1] in ("calificat", "suspendat"), f"ciclul complet, istoric append-only: {st}")
rez = json.loads(con.execute("SELECT rezultat FROM org_unitati").fetchone()[0])
ok(rez["zile"] >= 14 and "ci_jos_membru" in rez and rez["parinte_pb_zi"] == 0.0, "comparația cu cel mai bun membru și cu biroul părinte, pe aceleași zile")
# un membru retras de academie → arhivat
con.execute("UPDATE acad_trials SET stare = 'retras' WHERE analyst_id = 'C02-R06'")
con.execute("DELETE FROM acad_puls")
organizare.pas(con, A0 + 32 * ZI)
ok(con.execute("SELECT stare FROM org_unitati").fetchone()[0] == "arhivat", "membru retras → biroul virtual e arhivat (motivul scris)")
T = organizare.arbore(con)
ok(T["nasteri"]["nascute_automat"] == 4 and T["unitati"] and T["istoric"] and T["refuzuri"], "arborele: nașterile automate, unitățile, istoricul, refuzurile")
print(f"TOATE CELE {n_ok} VERIFICĂRI AU TRECUT")
