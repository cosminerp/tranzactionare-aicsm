"""Audit 15.12 (M26) — regresii cu aserțiuni pentru constatările confirmate:
§1 registrul economic durabil (100 de zile, curățare, import de două ori, praguri 89/90 zile și 619/620 poziții, trecere de an UTC,
   import eșuat → partiția rămâne), repornire înainte de intrare / după intrare / înainte de decontare;
§2 etichete disponibile după termen → zero exemple; versiune publicată după minut → fără punctaj; perechi fără minute comune →
   „date comune insuficiente”; Holm monoton și p exact (SciPy); specialistul nu înlocuiește campionul în observator;
§4 termen amânat → reîncercare reală, cu aceeași limită; 40 de zile fără date → ipotezele nu se consumă; bugete separate martori."""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import zlib
from contextlib import closing
from pathlib import Path

for k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[k] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
ROOT = Path(tempfile.mkdtemp(prefix="audit_m26_"))
os.environ.update(PARIUAI_DATA=str(ROOT / "date"), AITRADING_LUCRU=str(ROOT / "lucru"))
import numpy as np
from pariuai import generatii_m26 as G, observator_m26 as O, model_m26 as M, raport_m26 as R26, registru_m26 as REG

ok = True


def v(c, m):
    global ok
    print(("OK " if c else "EȘUAT ") + m)
    ok &= bool(c)


T = 1796083200 // 86400 * 86400


def inchide(o):
    for d in [o, o.p]:
        for x in vars(d).values():
            if isinstance(x, sqlite3.Connection):
                x.close()
            if isinstance(x, dict):
                for i in x.values():
                    if isinstance(i, sqlite3.Connection):
                        i.close()


def pozitii(o, start, zile, pe_zi):
    for i in range(zile):
        t = start + i * 86400
        c = o.p.con(O._zi(t))
        for j in range(pe_zi):
            c.execute("INSERT OR IGNORE INTO economic VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (f"{t}:S{j}", 0, f"S{j}", t, t + 3, t + 3600, t + 3601, 1, 1., -2., 1., 1., "orară decontată",
                       '{"sens_model":1}', "complet", "v", t + 3602))
        c.commit()


# ---------------------------------------------------------------- §1 retenție
d = ROOT / "ret"
o = O.Observator(d)
pozitii(o, T, 100, 10)
v(R26.economic(d)["zile"] == 100 and R26.economic(d)["pozitii_long"] == 1000, "raportul complet vede 100 de zile / 1.000 de poziții")
o.p.sterge_vechi(o.pastreaza_zile, O._zi(T + 100 * 86400))
e = R26.economic(d)
v(e["zile"] == 100 and e["pozitii_long"] == 1000, f"după curățarea partițiilor: tot 100/1000 ({e['zile']}/{e['pozitii_long']})")
v(len(list((d / "zi").glob("*.db"))) <= o.pastreaza_zile + 1, "partițiile brute vechi au fost șterse (după import verificat)")
r1 = REG.importa_toate(d)
r2 = REG.importa_toate(d)
with closing(sqlite3.connect(d / REG.FISIER)) as c:
    n = c.execute("SELECT COUNT(*) FROM economic").fetchone()[0]
v(n == 1000 and not r1["esecuri"] and not r2["esecuri"], f"import de două ori: fără dubluri ({n} rânduri)")
with closing(sqlite3.connect(d / REG.FISIER)) as c:
    try:
        c.execute("DELETE FROM economic")
        c.commit()
        v(False, "registrul refuză ștergerea")
    except sqlite3.DatabaseError:
        v(True, "registrul economic e append-only (DELETE refuzat)")
v(R26.economic(d, zile=30)["zile"] == 30, "raportul scurt pe 30 de zile rămâne separat")
inchide(o)

# praguri 89/90 zile, 619/620 poziții
for zile, pe_zi, extra, asteptat in ((89, 7, 0, False), (90, 6, 79, False), (90, 6, 80, True), (90, 7, 0, True)):
    dd = ROOT / f"prag_{zile}_{pe_zi}_{extra}"
    oo = O.Observator(dd)
    pozitii(oo, T, zile, pe_zi)
    if extra:
        c = oo.p.con(O._zi(T))
        for j in range(extra):
            c.execute("INSERT OR IGNORE INTO economic VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (f"{T + 60}:X{j}", 0, f"X{j}", T + 60, T + 63, T + 3660, T + 3661, 1, 1., -2., 1., 1., "orară decontată",
                       '{"sens_model":1}', "complet", "v", T + 3662))
        c.commit()
    ee = R26.economic(dd)
    npoz = ee["pozitii_long"] + ee["pozitii_short"]
    v(ee["date_suficiente"] == asteptat, f"{ee['zile']} zile, {npoz} poziții → date suficiente = {asteptat}; stare: {ee['stare_evaluare']}")
    inchide(oo)

# trecere de lună / an UTC + import eșuat → partiția rămâne
dd = ROOT / "an"
oo = O.Observator(dd)
t_an = 1798675200          # 2026-12-31 00:00 UTC
pozitii(oo, t_an - 30 * 86400, 33, 2)
v({"2026-12-31", "2027-01-01"} <= set(oo.p.zile()), "partițiile trec corect din 2026-12-31 în 2027-01-01")
v(R26.economic(dd)["zile"] == 33, "registrul vede toate cele 33 de zile peste schimbarea de an")
rau = dd / "zi" / "2026-11-15.db"
rau.write_bytes(b"nu e sqlite")
rez = oo.p.sterge_vechi(5, "2027-01-02")
v(rau.exists() and any(x["zi"] == "2026-11-15" for x in rez["pastrate"]), "partiție nevalidabilă → NU se șterge, motiv raportat")
inchide(oo)

# ---------------------------------------------------------------- §1 repornire
quote = {}


def tick(ob, t):
    ob._t = t
    ob._econ_pas(t, quote, None, None, np.ones(len(ob.sym), dtype=bool))


def scenariu(nume, pasi_inainte, t_dupa):
    dd = ROOT / f"rep_{nume}"
    ob = O.Observator(dd)
    ob._t = T
    ob.set_catalog(["S0", "S1"], T - 3600)
    F = np.zeros((2, len(M.TRASATURI)))
    ob.trasaturi = lambda e: (F, np.ones(2, np.int8), None)
    ob._prognoza(T)
    for s in ob.sym:
        quote[s] = dict(bid=99., ask=101., funding=.0001)
    for t in pasi_inainte:
        tick(ob, t)
    inchide(ob)
    ob = O.Observator(dd)
    urmarite = len(ob.econ)
    for t in t_dupa:
        tick(ob, t)
    rows = ob.p.con(O._zi(T)).execute("SELECT forecast_id, first_executable_at, net_long, data_quality FROM economic").fetchall()
    inchide(ob)
    return urmarite, rows


u, rows = scenariu("dupa_intrare", [T + 3], [T + 3601])
v(u == 2 and len(rows) == 2 and all(r[2] is not None and r[1] == T + 3 for r in rows),
  f"repornire după intrare: 2 urmărite, 2 rezultate cu ora originală a intrării ({rows})")
u, rows = scenariu("inainte_intrare_scurt", [], [T + 3, T + 3601])
v(u == 2 and len(rows) == 2 and all(r[2] is not None for r in rows), "repornire înainte de intrare, reluare la timp: intrare normală")
u, rows = scenariu("inainte_intrare_tarziu", [], [T + 600])
v(len(rows) == 2 and all(r[2] is None and "pierdut" in r[3] for r in rows), "intrarea pierdută la repornire → incert, fără preț inventat")
u, rows = scenariu("inainte_decontare", [T + 3], [T + 3600 + 900])
v(len(rows) == 2 and all(r[2] is None and "ieșire" in r[3] for r in rows), "ieșire la +900 s după termen → incert (fără preț inventat)")
u2, rows2 = scenariu("dublu", [T + 3, T + 3601], [T + 3700])
v(u2 == 0 and len(rows2) == 2, "deja decontate: niciuna re-urmărită după repornire (o singură reconciliere)")

# ---------------------------------------------------------------- §2 cronologie
d = ROOT / "lot"
o = O.Observator(d)
g = G.Generatii(d, o)
slot = T + 18 * 3600
r = np.random.default_rng(1)
for i in range(240):
    t = slot - 3600 - 60 * (240 - i)
    c = o.p.con(O._zi(t))
    Fm = r.normal(size=(5, len(M.TRASATURI)))
    Fm[:, M.IDX["spread_pb"]] = 2.
    fb, ff = O._blob(Fm)
    ob_, of = O._blob(r.random((5, len(M.IESIRI))))
    ab = zlib.compress(np.zeros(5, np.int8).tobytes())
    c.execute("INSERT INTO prognoza VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (t, "v", 1, t, "h", ff, fb, of, ob_, ab, ab,
              zlib.compress(np.full(5, 40, np.float32).tobytes()), zlib.compress(np.ones(5, np.int8).tobytes())))
    y = r.normal(0, 50, 5)
    lb, lf = O._blob(np.c_[y, M.eticheta(y, np.full(5, 40))])
    c.execute("INSERT INTO eticheta VALUES (?,?,?,?,?)", (t, t + 3600, t + 3601, lf, lb))
c.commit()
x = g._date_antrenare(M.config_baza(), slot)
n0 = 0 if x is None else len(x[0])
for f in (d / "zi").glob("*.db"):
    with closing(sqlite3.connect(f)) as db:
        db.execute("UPDATE eticheta SET label_available_at = ?", (slot + 600,))
        db.commit()
x2 = g._date_antrenare(M.config_baza(), slot)
v(n0 > 0 and x2 is None, f"etichete disponibile la termen +600 s → zero exemple (înainte {n0})")
for f in (d / "zi").glob("*.db"):
    with closing(sqlite3.connect(f)) as db:
        db.execute("UPDATE eticheta SET label_available_at = label_end + 1")
        db.commit()
x3 = g._date_antrenare(M.config_baza(), slot)
v(x3 is not None and len(x3[0]) == n0, "datele apărute ulterior nu schimbă rezultatul anterior (același lot)")

# versiune publicată după minut → fără punctaj prospectiv
with closing(G._db(d)) as w:
    w.execute("INSERT INTO candidat VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
              ("tardiv", "campion", 0, json.dumps(M.config_baza()), "x", "activ", None, "mutatie", None, "{}", None, None, 0))
    m = M.model_nou(M.config_baza())
    pub = slot + 3600                                 # publicat mult după minutele notate
    w.execute("INSERT INTO versiune (version_id, cand_id, parent_id, slot, model, sha, creat, n_antrenare, limita_info, calc_start, "
              "calc_end, publicat_la) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", ("tardiv@0", "tardiv", "campion", 0, json.dumps(m), "s", pub, 1, 0, pub, pub, pub))
    w.commit()
    g.noteaza(w, slot + 7200)
    nt = w.execute("SELECT COUNT(*) FROM scor WHERE cand_id = 'tardiv'").fetchone()[0]
    nc = w.execute("SELECT COUNT(*) FROM scor WHERE cand_id = 'campion'").fetchone()[0]
v(nt == 0 and nc > 0, f"model publicat după prognoze → 0 scoruri prospective (campion: {nc})")
inchide(o)

# perechi fără minute comune
d = ROOT / "pereche"
d.mkdir(parents=True, exist_ok=True)
gg = G.Generatii(d)
with closing(G._db(d)) as w:
    for i in range(5):
        for cid, ts, val in (("campion", 0, 0.4 + i * 0.01), ("B", 60, 0.15)):
            w.execute("INSERT INTO scor (cand_id, minut, n, brier, ll, bu, net_est, n_alese) VALUES (?,?,?,?,?,?,?,?)",
                      (cid, T + i * 86400 + ts, 1, val, 0, 0, 0, 0))
    rr = G.comparatie_minute(G.pereche_minute(w, "B", "campion", T + 6 * 86400))
v(rr["t"] is None and rr["motiv"] == "date comune insuficiente", f"5 zile comune, 0 minute comune → date comune insuficiente ({rr})")

# Holm monoton și p exact
from scipy import stats
h = G.holm({"a": 0.01, "b": 0.011, "c": 0.04, "d": 0.03})
adj = [h[k]["p_holm"] for k in sorted(h, key=lambda k: h[k]["p"])]
v(all(adj[i] <= adj[i + 1] for i in range(len(adj) - 1)), f"Holm: valori ajustate monotone {adj}")
v(abs(G._p_unilateral(2.0, 4) - stats.t.sf(2.0, 4)) < 1e-12 and G._p_unilateral(float("nan"), 4) == 1.0, "p unilateral = Student exact (SciPy)")
v(G.comparatie_minute({"zile": {"a": [10, 1.0, 2.0, 400], "b": [10, 1.0, 2.0, 400]}, "excluse": {}, "minute_comune": 800})["t"] is None,
  "dispersie zero → fără test (nu t infinit)")

# specialistul nu înlocuiește campionul
d = ROOT / "spec"
o = O.Observator(d)
sp = M.model_nou(dict(M.config_baza(), segment="anomalie"))
v(o.inlocuieste_campion(sp, "spec", "campion", "test") is False, "specialistul pe segment refuzat în observator (paritate)")
inchide(o)

# ---------------------------------------------------------------- §4 amânare și ipoteze fără date
d = ROOT / "termen"
o = O.Observator(d)
g = G.Generatii(d, o)
a = g.ciclu(T + 120, 1.8)
b = g.ciclu(T + 600, 0.05)
c3 = g.ciclu(T + 900, 0.05)
v(a.get("stare") == "amânat" and b.get("stare") is None and b.get("limita_date") == T and c3.get("stare") == "termen deja rulat",
  f"amânat → reîncercat și rulat o singură dată, aceeași limită a datelor ({a.get('stare')}, {b.get('stare')}, {c3.get('stare')})")
max_c = max_m = 0
for i in range(1, 40 * 4 + 1):
    rz = g.ciclu(T + i * 21600 + 120)
    max_c = max(max_c, rz.get("active_concurenti", 0))
    max_m = max(max_m, rz.get("active_martori", 0))
with closing(G._db(d)) as w:
    arh = w.execute("SELECT COUNT(*) FROM candidat WHERE tip = 'mutatie' AND stare = 'arhivat'").fetchone()[0]
    prop = len(g._alege_mutatii(w, T + 41 * 86400, 10))
v(arh == 0 and prop > 0, f"40 de zile fără date: 0 mutații arhivate, {prop} propuneri rămase")
v(max_c <= G.MAX_CONCURENTI and max_m <= G.MAX_MARTORI, f"bugete: concurenți ≤ {G.MAX_CONCURENTI} ({max_c}), martori ≤ {G.MAX_MARTORI} ({max_m})")
inchide(o)

shutil.rmtree(ROOT, ignore_errors=True)
print("REZULTAT: TOATE OK" if ok else "REZULTAT: EȘUAT")
sys.exit(0 if ok else 1)
