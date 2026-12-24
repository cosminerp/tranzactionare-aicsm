"""[M15] marime_ai v2 (audit 15.12): creștere doar cu dovadă NOUĂ (bloc închis după creșterea precedentă), aceleași
tranzacții nu se refolosesc, vârful se actualizează la fiecare apel, fără viitor, numai poziții M15 cu riscul inițial,
mod real → 1, stare coruptă/veche → bază."""
import os, sqlite3, sys, tempfile, json
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import marime_ai as R

ok = True
def v(c, m):
    global ok
    print(("OK " if c else "EȘUAT ") + m); ok &= bool(c)

T = 1796083200 // 86400 * 86400
base = Path(tempfile.mkdtemp())
db = sqlite3.connect(":memory:")
db.execute("create table trades(id integer primary key, mode text, exit_ts integer, size real, entry real, stop real, pnl real)")
db.execute("create table m15_intentii(trade_id integer, risc_usd real, cantitate real, stare text)")
db.execute("alter table trades add column symbol text")
db.execute("alter table trades add column side text")
db.execute("create table jurnal_contabil(id integer primary key, ts integer, mod text, simbol text, tip text, suma_usd real, trade_id integer, nota text)")
nid = [0]
def inchide(ex_s, pnl, risc=1.0, size=1.0, cant=1.0, m15=True):
    nid[0] += 1
    db.execute("insert into trades(id,mode,exit_ts,size,entry,stop,pnl,symbol,side) values(?,?,?,?,?,?,?,?,?)", (nid[0], "simulare", ex_s * 1000, size, 100, 99, pnl, "S", "long"))
    if pnl is not None:
        for tip, suma in (("comision_intrare", 0.0), ("pnl_realizat", pnl), ("comision_iesire", 0.0)):
            db.execute("insert into jurnal_contabil(ts,mod,simbol,tip,suma_usd,trade_id) values(?,?,?,?,?,?)", (ex_s * 1000, "simulare", "S", tip, suma, nid[0]))
    if m15:
        db.execute("insert into m15_intentii values(?,?,?,?)", (nid[0], risc, cant, "executat"))
eq = [100.0]
eng = NS(s={"mod": "simulare"}, broker=NS(equity=lambda _: eq[0]), prices={},
         store=NS(query=lambda sql, a: db.execute(sql, a).fetchall()))
def call(t, interval=300.0):
    with patch.object(R.time, "time", return_value=t):
        return R.factor(eng, base, interval)
def reset():
    eng._marime_ai = None
    (base / R.FISIER).unlink(missing_ok=True)

for i in range(120):
    inchide(T - 3600 - i, 1.0 if i % 4 else -0.5)
reset()
ks = [call(T + i * 86400) for i in range(6)]
v(ks == [1.0] * 6, f"istoricul de dinaintea pornirii nu e dovadă nouă (6 zile, aceleași 120): {ks}")
for i in range(120):
    inchide(T + 6 * 86400 + 10 + i, 1.0 if i % 4 else -0.5)
k = call(T + 6 * 86400 + 4000)
v(k == 1.5, f"bloc nou de 120 → prima creștere: {k}")
v([call(T + (7 + i) * 86400) for i in range(5)] == [1.5] * 5, "același bloc nu justifică o a doua creștere (5 zile)")
for i in range(120):
    inchide(T + 12 * 86400 + 10 + i, 1.0 if i % 4 else -0.5)
k = call(T + 12 * 86400 + 4000)
v(k == 2.25, f"al doilea bloc nou → ×2,25: {k}")
v(call(T + 13 * 86400) == 2.25, "fără bloc nou, nicio creștere după schimbarea zilei")
# restart: starea persistată, aceeași dovadă nu crește din nou
eng._marime_ai = None
v(call(T + 14 * 86400) == 2.25, "după restart: același factor, fără refolosirea dovezii")

# vârful la fiecare apel (100 → 110 → 104 în 40 s, fără recalculare)
reset(); eq[0] = 100
call(T + 15 * 86400)
eq[0] = 110; call(T + 15 * 86400 + 20)
v(eng._marime_ai["varf"] == 110, "vârful 110 reținut între recalculări")
eq[0] = 104; k = call(T + 15 * 86400 + 40)
v(k == 1.0 and json.loads((base / R.FISIER).read_text())["k"] == 1.0, "scădere 5,45% → k = 1, persistat")

# frâna cu factorul deja 1 nu blochează calculul: vârful pornește de la capitalul curent, apoi media se recalculează la termen
reset(); eq[0] = 100; call(T + 15 * 86400 + 100); vechi = eng._marime_ai["calculat"]
eq[0] = 90; k = call(T + 15 * 86400 + 900)
v(k == 1.0 and eng._marime_ai["varf"] == 90 and eng._marime_ai["motiv"].startswith("frână"), "scădere 10% cu factorul 1 → vârful pornește de la 90")
k = call(T + 15 * 86400 + 1000)
v(k == 1.0 and eng._marime_ai["calculat"] > vechi and not eng._marime_ai["motiv"].startswith("frână"), f"apelul următor recalculează media: {eng._marime_ai['motiv']}")
v([call(T + 15 * 86400 + 1000 + 400 * i) for i in range(1, 4)] == [1.0] * 3 and eng._marime_ai["calculat"] == T + 15 * 86400 + 2200, "cât stă contul pe loc, calculul rămâne la zi")

# viitor, străine, cantitate schimbată
reset(); eq[0] = 100
inchide(T + 30 * 86400, 1.0)                    # închidere „viitoare” față de acum
inchide(T + 15 * 86400, 5.0, m15=False)           # tranzacție străină strategiei
inchide(T + 15 * 86400, 5.0, size=2.0, cant=1.0)  # suplimentată
ex, nel = R.exemple(eng.store, (T + 16 * 86400) * 1000)
ids = {x[0] for x in ex}
v(nid[0] - 2 not in ids and nid[0] - 1 not in ids and nid[0] not in ids, "viitor, străine și suplimentate excluse")
v(nel.get("nu e o poziție M15") == 1 and any("cantitate" in k for k in nel), f"motive neeligibile: {nel}")

# mod real, stare coruptă / veche
eng.s["mod"] = "real"; v(call(T + 10 * 86400) == 1.0, "mod real → 1"); eng.s["mod"] = "simulare"
reset(); (base / R.FISIER).write_text("{corupt"); v(call(T + 16 * 86400) == 1.0, "stare coruptă → bază")
reset(); (base / R.FISIER).write_text(json.dumps({"k": 8, "versiune": "marime-ai-1"})); v(call(T + 16 * 86400) == 1.0, "stare v1 → bază")
# pierderi: coboară la 1
reset()
inainte = nid[0]
for i in range(110):
    inchide(T + 17 * 86400 + i, -0.3)
eng._marime_ai = {**R._stare_initiala(), "k": 3.375, "versiune": R.VERSIUNE, "varf": 100, "ultim_id": inainte, "crestere_ts": 0}
v(call(T + 18 * 86400) == 1.0, "bloc nou pe pierdere → 1")
print("REZULTAT: TOATE OK" if ok else "REZULTAT: EȘUAT"); sys.exit(0 if ok else 1)
