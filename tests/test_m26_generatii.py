"""M26 §3–§4: E26-M57 (specialist din erori recurente) + E26-M18 (copil „lider” și martor permutat), E26-M64 (activ după 20 de
candidați încheiați), E26-M43 (derivă), E26-M49 (voci în bani), registrul celor 72 de metode, verificarea reconcilierii cu
date de test (incident activ vs istoric), studiul durata știrilor (E26-M34/M35)."""
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_m26g_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402

from pariuai import metode_m26, verificare_m26, voci_m49, stiri_m26  # noqa: E402
from pariuai.generatii_m26 import Generatii, _db  # noqa: E402
from pariuai.observator_m26 import Observator  # noqa: E402
from pariuai.store import SCHEMA  # noqa: E402

OK = []
DAY = 86400


def check(n, c, i=""):
    OK.append(bool(c))
    print(("OK  " if c else "EȘEC") + " " + n + " " + str(i)[:300])


T0 = 1_800_000_000 // DAY * DAY
d = Path(TMP) / "m26"
o = Observator(d)
g = Generatii(d, o)
# [audit 15.12 §4] nașterile cer date etichetate disponibile; aici testăm logica nașterilor, disponibilitatea e în test_audit_m26
g._date_disponibile = lambda slot, zile=7: 10 ** 6
for zi in range(4):
    c = o.p.con(__import__("pariuai.observator_m26", fromlist=["x"])._zi(T0 + zi * DAY))
    for k in range(4):
        L = T0 + zi * DAY + k * 3600
        c.execute("INSERT INTO episod VALUES (?,?,?,?,?,?,?)", (f"{L}:A", L, "A", "salt_ratat", None,
                                                                 json.dumps(["lider: BTC se mișcase deja", "necunoscut"]), "{}"))
    c.commit()
slot = T0 + 4 * DAY
sp = g._specialisti(_db(d), slot)
check("E26-M57: ipoteza „lider” repetată în 4 zile, 16 cazuri → propunere", sp and sp[0][0] == "lider" and sp[0][2] == 16 and sp[0][3] == 4, sp)
r = g.ciclu(slot + 30, 0.0)
nas = {x["id"].split("@")[0]: x["rezultat"] for x in r["nasteri"]}
check("specialistul „lider” născut cu martorul „lider permutat” (E26-M18)", nas.get("spec-lider_r15_lag") == "născut" and nas.get("ctrl-lider-permutat") == "născut", nas)
w = _db(d)
cfg = json.loads(w.execute("SELECT config FROM candidat WHERE id LIKE 'spec-lider%'").fetchone()[0])
cfgc = json.loads(w.execute("SELECT config FROM candidat WHERE id LIKE 'ctrl-lider%'").fetchone()[0])
check("copilul adaugă numai întârzierea liderului; martorul diferă numai prin permutare",
      set(cfg["trasaturi"]) - set(json.loads(w.execute("SELECT config FROM candidat WHERE id='campion'").fetchone()[0])["trasaturi"]) == {"lider_r15_lag"}
      and {k for k in cfg if cfg[k] != cfgc.get(k)} == {"lider"})
r2 = g.ciclu(slot + 6 * 3600 + 30, 0.0)
check("aceeași ipoteză nu se încearcă de două ori (configurația e în registru, și cu rezultat negativ)",
      all(x["rezultat"] != "născut" for x in r2["nasteri"] if x["id"].startswith("spec-lider")), r2["nasteri"])
# E26-M64: după 20 de candidați încheiați, alegerea mutației folosește istoricul (inclusiv eșecurile)
for i in range(20):
    w.execute("INSERT INTO candidat VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (f"vechi{i}", "campion", 0, "{}", f"h{i}", "respins" if i % 3 else "campion_promovat",
                                                                           None, "mutatie", 0, json.dumps({"l2" if i % 2 else "fereastra_zile": 1}), None, 1, 0.01))
w.commit()
mut = g._alege_mutatii(w, slot + 12 * 3600, 2)
check("E26-M64 activ după 20 de candidați încheiați (alege 2 mutații ponderat, cu explorare)", len(mut) == 2, mut)
# E26-M43: Brier orar care crește brusc → alertă de derivă
for h in range(120):
    w.execute("INSERT OR IGNORE INTO scor (cand_id, minut, n, brier, ll, bu, net_est, n_alese) VALUES (?,?,?,?,?,?,?,?)", ("campion", T0 + h * 3600, 100, 100 * (0.5 if h < 80 else 0.9), 0, 0, 0, 0))
w.commit()
check("E26-M43: derivă detectată după schimbarea distribuției erorii", g._deriva(w, T0 + 121 * 3600))

# E26-M49: o voce informativă și una zgomot
db = Path(TMP) / "memorie.db"
c = sqlite3.connect(db)
c.executescript(SCHEMA)
rng = np.random.default_rng(3)
rows = []
for k in range(600):
    ts = (T0 + k * 3600) * 1000
    for s in ("A", "B", "C"):
        rea = float(rng.normal(0, 0.01))
        rows.append((ts, s, "bun", 6, float(np.sign(rea)) * 0.6, 0, 1, rea, 1, 0))
        rows.append((ts, s, "zgomot", 6, float(rng.normal()), 0, 1, rea, 1, 1))
        rows.append((ts, s, "slab", 6, float(rng.normal()) * 0.2, 0, 1, rea, 1, 0))
c.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, regime) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
c.commit()
v = voci_m49.calculeaza(db, zile=60, acum_ms=(T0 + 610 * 3600) * 1000)
check("E26-M49: vocea informativă aduce bani, zgomotul nu; decizii schimbate și eroare standard raportate",
      v["voci"]["bun"]["usd"] > 0 and v["voci"]["bun"]["usd"] > v["voci"]["zgomot"]["usd"] and v["voci"]["bun"]["decizii_schimbate"] > 0
      and v["voci"]["bun"]["eroare_standard_usd"] is not None and "pe_regim" in v["voci"]["bun"], {k: x["usd"] for k, x in v["voci"].items()})

# verificarea reconcilierii: incidente active (ultimele 24 h) și istorice
acum = (T0 + 700 * 3600) * 1000
c.executescript("""CREATE TABLE IF NOT EXISTS reconciliere (ts INTEGER, mod TEXT, sold_registru REAL, numerar REAL, abatere REAL, inregistrari INTEGER, ok INTEGER);
CREATE TABLE IF NOT EXISTS executii (ts INTEGER, mod TEXT, simbol TEXT, trade_id INTEGER, faza TEXT, sens INTEGER, cantitate REAL, pret_ref REAL,
 mijloc REAL, sursa_mijloc TEXT, pret_executie REAL, spread REAL, cost_usd REAL, cost_model_usd REAL);""")
c.execute("INSERT INTO reconciliere VALUES (?,?,?,?,?,?,?)", (acum - 3600_000, "simulare", 1000.0, 998.95, -1.05, 10, 0))
c.execute("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, target, mode) VALUES ('UNI/USD:USD','short',1,1,?,1,1,1,'simulare')", (acum - 5 * DAY * 1000,))
c.execute("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, target, mode, exit_ts) VALUES ('X','long',1,1,?,1,1,1,'simulare',?)", (acum - 1000, acum))
c.execute("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, target, mode, exit_ts) VALUES ('X','long',1,1,?,1,1,1,'simulare',?)", (acum - 1000, acum))
for m in range(0, 1440, 1):
    if not (600 <= m < 640):
        c.execute("INSERT OR IGNORE INTO equity VALUES (?,?,?)", ((acum // 1000 - DAY) + m * 60 + 60, "simulare", 1000.0))
c.execute("INSERT INTO log VALUES (?,?,?)", (acum // 1000 - 3 * DAY, "warn", "Eroare temporară: database is locked"))
c.commit()
sj = Path(TMP) / "simulare.json"
sj.write_text(json.dumps({"positions": {}}), encoding="utf-8")
vr = verificare_m26.verifica(db, sj, acum)
check("reconcilierea: abaterea registru–broker, orfana și dublura recente sunt ACTIVE; blocajul de acum 3 zile e ISTORIC",
      vr["registru_broker"]["stare"] == "activ" and vr["dubluri"]["stare"] == "activ" and vr["intreruperi"]["stare"] == "activ"
      and vr["blocaje_sqlite"]["stare"] == "istoric" and vr["pozitii_orfane"]["stare"] == "istoric", vr["sumar"])

# registrul metodelor
reg = metode_m26.registru({"prognoze": 1e12, "continuare": 1e12}, acum=1e12 + 10)
st = metode_m26.sumar(reg)
by = {x["id"]: x for x in reg}
check("registrul: 72 de metode; prima serie implementată și testată; activitatea recentă = activ în umbră; restul propus/lipsă date",
      len(reg) == 72 and all(by[k]["stare"] in ("testat", "activ în umbră") for k in ("E26-M02", "E26-M03", "E26-M10", "E26-M13", "E26-M41",
                                                                                         "E26-M49", "E26-M57", "E26-M58"))
      and by["E26-M02"]["stare"] == "activ în umbră" and by["E26-M64"]["stare"] == "lipsă date" and by["E26-M05"]["stare"] == "propus", st)

# E26-M34/M35: studiul pe lumânări sintetice
c.execute("DELETE FROM candles")
for h in range(-48, 200):
    t = (T0 + h * 3600) * 1000
    c.execute("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", ("BTC/USD:USD", t, 1, 1, 1, 100.0, 1))
    c.execute("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", ("ETH/USD:USD", t, 1, 1, 1, 100.0 * (1.01 if h >= 10 else 1.0), 1))
c.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", ("e1", (T0 + 9 * 3600) * 1000, "Ethereum upgrade approved", "rss", "", "ETH/USD:USD",
                                                             0.7, "x", 1.0, (T0 + 9 * 3600 + 60) * 1000, (T0 + 9 * 3600 + 60) * 1000))
c.commit()
ds = Path(TMP) / "st"
stiri_m26.actualizeaza(db, ds, (T0 + 9 * 3600 + 120) * 1000)
sd = stiri_m26.studiu_durata(db, ds, (T0 + 100 * 3600) * 1000)
check("E26-M34: randamentul rezidual semnat după disponibilitate, pe orizonturi", sd["stare"] == "calculat" and sd["n"][24] == 1
      and sd["rezidual_semnat_pb"][24] > 90, sd)
print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
