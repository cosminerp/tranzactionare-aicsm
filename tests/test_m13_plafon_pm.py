"""[M13 §4] plafonul expunerii brute al firmei virtuale la fiecare creștere: pozițiile păstrate (late în alfabet) nu mai pot fi
depășite de creșterile simbolurilor anterioare în aceeași bară."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.company import positions as pm  # noqa: E402

H = 3_600_000
T = 1_796_900_400_000
n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


Q = lambda px, t=T: (px * 0.9995, px * 1.0005, t)
pr = lambda desk, sym, sens, w: dict(desk=desk, symbol=sym, sens=sens, pondere=w, sursa="test", termen_ts=T + 48 * H)
con = sqlite3.connect(":memory:")
pm.migreaza(con)
A = "firma:test"
Z = [f"Z{k}/USD:USD" for k in range(10)]
pm.decide(con, A, T, [pr("C01", s, 1, 0.10) for s in Z], {s: Q(100.0) for s in Z})
m = pm.marcheaza(con, A, T + 1, {s: Q(100.0, T + 1) for s in Z}, scrie=False)
brut0 = sum(abs(q) * 100.0 for q, _ in pm._pozitii(con, A).values())
ok(brut0 <= pm.CAPITAL * pm.LIMITE["brut"] + 1e-6, f"bara 1: zece poziții de câte 10% -> brut {brut0:.0f} = plafonul (capitalul la decizie)")
cot = {s: Q(100.0, T + H) for s in Z + ["A0/USD:USD"]}
pm.decide(con, A, T + H, [pr("C02", "A0/USD:USD", 1, 0.10)], cot)
brut1 = sum(abs(q) * 100.0 for q, _ in pm._pozitii(con, A).values())
m1 = pm.marcheaza(con, A, T + H + 1, {s: Q(100.0, T + H + 1) for s in Z + ["A0/USD:USD"]}, scrie=False)
ok(brut1 <= brut0 + 1e-6, f"bara 2: A0 (primul în alfabet) nu mai urcă brutul peste plafon: {brut1:.0f} (capital marcat {m1['capital']:.0f})")
ok(abs(pm._pozitii(con, A).get("A0/USD:USD", (0.0, 0.0))[0]) < 1e-9, "creșterea fără loc sub plafon e redusă la zero, pozițiile deținute rămân")
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
