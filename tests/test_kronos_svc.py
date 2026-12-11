"""Mandatul 11 §2 (sesiunea principală): Kronos ca serviciu separat pe placa video, consumat de motor.
Motorul folosește numai predicțiile făcute pe bara curentă (aceleași lumânări închise ca decizia), pentru TOATE piețele
prezise, nu primele 30; cele vechi sunt marcate expirate și nu intră în decizie; serviciul se repune când se termină,
fără furtună de reporniri; lista completă nu mai e tăiată la 30 înainte de model."""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
import json
import os
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

D = Path(tempfile.mkdtemp(prefix="kronos_svc_"))
os.environ["AITRADING_LUCRU"] = str(D)
os.environ["PARIUAI_DATA"] = str(D / "date")
ROOT = Path(__file__).resolve().parent.parent
_sys.path.insert(0, str(ROOT))
n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        _sys.exit(1)
    n += 1
    print("ok:", m)


try:
    from pariuai.company import lucrari as L
    H = 3_600_000
    T = 1_796_972_400_000
    (D / "servicii").mkdir(parents=True)
    o = sqlite3.connect(str(D / "servicii" / "kronos.db"))
    o.executescript("""CREATE TABLE predictii (symbol TEXT, ts_sursa INTEGER, h INTEGER, inchidere REAL, prognoza REAL, ret_log REAL, vol48 REAL,
      semnal REAL, versiune TEXT, dispozitiv TEXT, disponibil_la INTEGER, prioritate TEXT, PRIMARY KEY (symbol, ts_sursa, h)) WITHOUT ROWID;
      CREATE TABLE puls (ts_sursa INTEGER PRIMARY KEY, eligibile INTEGER, prezise INTEGER, deficit INTEGER, vii INTEGER, urgente INTEGER,
      inceput INTEGER, sfarsit INTEGER, durata_s REAL, asteptare_max_bare INTEGER, asteptare_max_simbol TEXT, excluse_calitate INTEGER, nota TEXT);""")
    rows = [(f"S{i:03d}/USD:USD", T, 6, 1.0, 1.01, 0.01, 0.01, 0.3, "kronos-small@abc", "cuda:0", T + 60_000, "rotatie") for i in range(45)]
    rows += [("VECHI/USD:USD", T - H, 6, 1.0, 1.0, 0.0, 0.01, 0.9, "kronos-small@abc", "cuda:0", T - H + 60_000, "rotatie")]
    o.executemany("INSERT INTO predictii VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    o.execute("INSERT INTO puls VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (T, 46, 45, 1, 2, 3, T, T + 90_000, 90.0, 1, "VECHI/USD:USD", 0, "x"))
    o.commit()
    o.close()

    from pariuai.engine import Engine

    class E:
        pass
    e = E()
    e.store = None
    k = Engine._kronos_serviciu(e, T)
    ok(len(k) == 45 and "VECHI/USD:USD" not in k, f"motorul ia toate cele 45 de predicții ale barei curente, nu primele 30 ({len(k)})")
    ok(e._kronos_meta["proaspete"] == 45 and e._kronos_meta["expirate"] == 1 and e._kronos_meta["versiune"] == "kronos-small@abc",
       "predicția de pe bara anterioară e marcată expirată și nu intră în decizie; versiunea e atașată")
    ok(e._kronos_meta["puls"]["deficit"] == 1 and e._kronos_meta["puls"]["asteptare_max_bare"] == 1, "deficitul și așteptarea maximă pe simbol sunt publicate")

    src = (ROOT / "pariuai" / "engine.py").read_text(encoding="utf-8")
    ok('["symbol"].head(30).tolist()' not in src and "_kronos_serviciu(newest)" in src, "lista pentru model nu mai e tăiată la 30 înainte de serviciu")

    (D / "modele").mkdir()
    (D / "modele" / "kronos_serviciu.py").write_text("print(1)\n", encoding="utf-8")
    r1 = L.asigura_serviciu("kronos_svc", "kronos_serviciu.py", "sistem", "gpu", 10, D, acum=1000.0)
    r2 = L.asigura_serviciu("kronos_svc", "kronos_serviciu.py", "sistem", "gpu", 10, D, acum=1001.0)
    ok(r1["stare"] == "pus_in_coada" and r2["stare"] == "ruleaza_sau_in_coada", "serviciul se pune o singură dată în coadă")
    (D / "lucrari" / "coada" / f"{r1['id']}.json").unlink()
    for i in range(3):
        (D / "lucrari" / "gata" / f"kronos_svc_{i}.json").write_text(json.dumps({"id": f"kronos_svc_{i}", "cod": 1, "terminat_la": 5000.0 + i}), encoding="utf-8")
    r3 = L.asigura_serviciu("kronos_svc", "kronos_serviciu.py", "sistem", "gpu", 10, D, acum=6000.0)
    ok(r3["stare"] == "oprit_dupa_esecuri", "după 3 eșecuri în 3 ore nu se mai repune (fără furtună de reporniri)")
    r4 = L.asigura_serviciu("kronos_svc", "kronos_serviciu.py", "sistem", "gpu", 10, D, acum=6000.0 + 4 * 3600)
    ok(r4["stare"] == "pus_in_coada", "după fereastra de 3 ore se încearcă din nou")
    print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
finally:
    shutil.rmtree(D, ignore_errors=True)
