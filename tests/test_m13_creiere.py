"""[M13 §3/§5] valoarea creierelor pe aceleași oportunități; purjarea etichetelor suprapuse; bootstrap pe zile."""
import sqlite3
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai import valoare_creiere as vc  # noqa: E402
from pariuai.experiment_scenarii import SCHEMA_DECIZIE, SCHEMA_SCENARII  # noqa: E402

H = 3_600_000
n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


con = sqlite3.connect(":memory:")
con.execute(SCHEMA_SCENARII)
con.execute(SCHEMA_DECIZIE)
rng = np.random.default_rng(0)
T0 = 20_000 * 24 * H
for k in range(20 * 24):                       # 20 de zile, bare orare, 2 simboluri
    for s in ("A", "B"):
        mv = float(rng.normal(0, 100))
        bun = np.sign(mv)                          # „rang” știe direcția; „istoric” e invers; restul zgomot
        con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (T0 + k * H, s, 24, 0, 0, 0, mv, mv - 30, -mv - 30))
        con.execute("INSERT INTO lab_scenarii_decizie (ts, symbol, rang, istoric, trend, ansamblu) VALUES (?,?,?,?,?,?)",
                    (T0 + k * H, s, bun, -bun, float(rng.normal()), 0.0))
r = vc.calculeaza(con, 24)
ok(r["observatii_brute"] == 960 and r["observatii_fara_suprapunere"] == 40, "purjare: o observație pe simbol la 24 h (960 → 40)")
ok(r["voci"]["rang"]["directie_corecta_pct"] == 100.0 and r["voci"]["istoric"]["directie_corecta_pct"] == 0.0, "acuratețea direcției")
ok(r["voci"]["rang"]["net_mediu_urmand_vocea_pb"] > 0 > r["voci"]["istoric"]["net_mediu_urmand_vocea_pb"], "netul după costuri urmând vocea")
ok(r["voci"]["rang"]["decizii_schimbate_de_voce"] > 0 and r["voci"]["rang"]["contributie_cu_minus_fara_pb"] > 0, "CU/FĂRĂ: rang schimbă decizii în bine")
ok(r["voci"]["rang"]["walk_forward_zile"]["ic95"][0] > 0 and "rang" in r["verdict"], f"bootstrap pe zile: {r['voci']['rang']['walk_forward_zile']}")
r2 = vc.calculeaza(con, 24, jos=T0 + 15 * 24 * H)
ok(r2["zile"] < vc.MIN_ZILE and r2["verdict"].startswith("nematur"), f"sub 14 zile: {r2['verdict']}")
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
