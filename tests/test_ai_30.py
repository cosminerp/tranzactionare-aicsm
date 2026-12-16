import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 30 — A1b, experimentul E1 „cost sau selecție?” pe deciziile coordonatorilor de birou.

Verifică pe date sintetice (traseul calculului, nu economie):
(1) descompunerea netului: mișcare + cost + funding = net, exact, pe fiecare sens;
(2) instrumentul aleator: fără înlocuire în aceeași decizie, același sens și aceeași mărime, sămânța fixată pe bară
    (o bară nouă nu schimbă tragerile vechi);
(3) o selecție cu avantaj real de mișcare iese „selectia_ajuta”, cu sursa „miscare” și costul egal cu al aleatorului;
(4) o alegere doar după cost iese cu sursa „cost”, egală cu regula „cost/funding singure”, iar mișcarea fără avantaj;
(5) o selecție proastă pe ≥ 30 de zile duce E1 la „abandonat”, scris numai în rândul E1 din `acad_experimente`;
(6) fără viitor: deciziile nematurizate la `acum` și etichetele de după nu schimbă rezultatul;
(7) academia apelează E1 după coordonator, într-un try separat; epuizarea VARIANTE se semnalează o singură dată."""
import inspect
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

import numpy as np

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
    from pariuai.company import experiment_e1 as E1  # noqa: E402
except ImportError as e:
    print("PICAT: lipsește A1b (pariuai.company.experiment_e1):", e)
    sys.exit(1)
from pariuai.company import academy, coordinator  # noqa: E402
from pariuai.experiment_scenarii import SCHEMA_SCENARII, net_pb  # noqa: E402

H = 3_600_000
T0 = 1_796_000_400_000 - (1_796_000_400_000 % (24 * H))
SYM = [f"S{i:02d}/USD:USD" for i in range(10)]


def baza(path, zile, alegere, seed=1, model="coord-ctl-1"):
    """Un birou cu 10 instrumente; o decizie pe oră; `alegere(brut, cost R04, funding R05, rng)` -> (indice, sens)."""
    rng = np.random.default_rng(seed)
    con = sqlite3.connect(path)
    con.executescript(coordinator.SCHEMA)
    con.execute(SCHEMA_SCENARII)
    con.executemany("INSERT OR IGNORE INTO acad_experimente VALUES (?,?,?,?,?,?,?,NULL)", [(*x, 0, "in_desfasurare") for x in coordinator.EXPERIMENTE])
    sp = np.linspace(0.0002, 0.004, len(SYM))                              # spreaduri diferite: costul diferă între instrumente
    for b in range(zile * 24):
        ts = T0 + b * H
        brut = rng.normal(0, 80, len(SYM))
        fund = rng.normal(0, 3, len(SYM))
        mid1 = 100 * (1 + brut / 1e4)
        nl, ns = net_pb(np.full(len(SYM), 100.0), mid1, sp, sp, fund / 1e4)
        con.executemany("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)",
                        [(ts, s, 6, sp[i], sp[i], fund[i], brut[i], nl[i], ns[i]) for i, s in enumerate(SYM)])
        cost_r04 = 16 + sp * 1e4
        con.executemany("INSERT INTO acad_coord_x VALUES (?,?,?,?,?,?,?,?,?)",
                        [(ts, "C04", s, 0.0, None, None, cost_r04[i], fund[i], None) for i, s in enumerate(SYM)])
        i, s = alegere(brut, cost_r04, fund, rng)
        poz = [{"symbol": SYM[i], "sens": s, "w_cio": 0.1, "w_cro": 0.1}]
        con.execute("INSERT INTO acad_decizii (ts, desk, model, h, decizie, pozitii, stare, rev) VALUES (?,?,?,?,?,?,?,0)",
                    (ts, "C04", model, 6, "LONG" if s > 0 else "SHORT", json.dumps(poz), "complete"))
    con.commit()
    return con


ACUM = lambda zile: T0 + (zile * 24 + 8) * H                                  # noqa: E731

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    # (1) descompunerea exactă
    for s in (1, -1):
        nl, ns = net_pb(np.array([100.0]), np.array([101.3]), np.array([0.002]), np.array([0.004]), np.array([0.0007]))
        net = float(nl[0] if s > 0 else ns[0])
        x = E1.descompune(s, 130.0, 7.0, net)
        ok(abs(x["miscare"] + x["cost"] + x["funding"] - net) < 1e-9 and x["cost"] < 0 and abs(x["funding"] + s * 7.0) < 1e-12,
           f"descompunerea pe sens {s:+d}: mișcare + cost + funding = net ({net:+.1f} pb), costul negativ")

    # (2) aleatorul: fără înlocuire, determinist, sămânța pe bară
    a = E1.trage_aleator(10, 3, T0, "C04", "coord-ctl-1")
    b = E1.trage_aleator(10, 3, T0, "C04", "coord-ctl-1")
    c = E1.trage_aleator(10, 3, T0 + H, "C04", "coord-ctl-1")
    ok(a.shape == (E1.SEMINTE, 3) and all(len(set(r)) == 3 for r in a) and (a == b).all() and not (a == c).all(),
       "instrumentul aleator: fără înlocuire în aceeași decizie, aceleași trageri la aceeași bară, altele la bara următoare")
    ok(set(np.unique(a)) <= set(range(10)) and len(np.unique(a[:, 0])) == 10, "aleatorul acoperă tot universul biroului")

    # (3) selecție cu avantaj de mișcare (alege mișcarea cea mai mare, LONG)
    con = baza(Path(d) / "sel.db", 32, lambda br, co, fu, r: (int(np.argmax(br)), 1))
    R = E1.calculeaza(con, ACUM(32))
    m = R["modele"]["coord-ctl-1"]
    pc = m["pe_componente"]
    ok(m["pozitii"] == 32 * 24 and m["zile"] == 32 and m["sursa_diferentei"] == "miscare"
       and pc["miscare"]["model_minus_aleator"]["jos"] > 50 and m["verdict"].startswith("selectia_ajuta"),
       f"selecția cu avantaj: mișcare model − aleator {pc['miscare']['model_minus_aleator']['medie']:+.1f} pb "
       f"[{pc['miscare']['model_minus_aleator']['jos']:+.1f}; {pc['miscare']['model_minus_aleator']['sus']:+.1f}], verdict «selectia_ajuta»")
    ok(m["traiectorie"]["percentila"] == 100.0 and m["traiectorie"]["model_pb"] > m["traiectorie"]["aleator_p95_pb"],
       "traiectoria întreagă a modelului e peste toate cele 200 de traiectorii aleatoare")
    n_ok_pas = E1.pas(con, ACUM(32))
    rows = dict(con.execute("SELECT id, stare FROM acad_experimente").fetchall())
    rz = json.loads(con.execute("SELECT rezultat FROM acad_experimente WHERE id = ?", (E1.ID,)).fetchone()[0])
    ok(rz["modele"]["coord-ctl-1"]["pozitii"] == 768 and rows[E1.ID] == "in_desfasurare"
       and con.execute("SELECT COUNT(*) FROM acad_experimente WHERE rezultat IS NOT NULL").fetchone()[0] == 1,
       "rezultatul e scris numai în rândul E1; E2 și E3 rămân neatinse")
    con.close()

    # (4) alegere doar după povara cunoscută la decizie (R04 + sens × R05), sens aleator: sursa «cost», egală cu regula cost/funding

    def dupa_cost(br, co, fu, r):
        s = int(r.choice([1, -1]))
        return int(np.lexsort((np.array(SYM), co + s * fu))[0]), s
    con = baza(Path(d) / "cost.db", 10, dupa_cost, seed=2)
    m = E1.calculeaza(con, ACUM(10))["modele"]["coord-ctl-1"]
    pc = m["pe_componente"]
    ok(m["sursa_diferentei"] == "cost" and pc["cost"]["model_minus_aleator"]["jos"] > 0
       and pc["miscare"]["model_minus_aleator"]["jos"] < 0 < pc["miscare"]["model_minus_aleator"]["sus"],
       f"alegerea după cost: avantajul e în cost ({pc['cost']['model_minus_aleator']['medie']:+.1f} pb), mișcarea fără avantaj")
    ok(abs(pc["net"]["model_minus_cost_funding"]["medie"]) < 1e-9 and m["verdict"].startswith("in_desfasurare"),
       "alegerea după cost = regula «cost/funding singure» (diferență 0); sub 30 de zile, verdictul rămâne deschis")
    con.close()

    # (5) selecție proastă pe 31 de zile -> abandon
    con = baza(Path(d) / "rau.db", 31, lambda br, co, fu, r: (int(np.argmin(br)), 1), seed=3)
    E1.pas(con, ACUM(31))
    st, rz = con.execute("SELECT stare, rezultat FROM acad_experimente WHERE id = ?", (E1.ID,)).fetchone()
    ok(st == "abandonat" and json.loads(rz)["modele"]["coord-ctl-1"]["verdict"].startswith("abandon"),
       "selecția proastă pe 31 de zile: E1 «abandonat» după criteriul înregistrat")
    ok(E1.pas(con, ACUM(31))["n_decizii"] == 31 * 24, "fără decizii noi, rezultatul nu se recalculează")
    con.close()

    # (6) fără viitor
    con = baza(Path(d) / "fv.db", 12, lambda br, co, fu, r: (int(np.argmax(br)), 1), seed=4)
    acum = T0 + (8 * 24 + 3) * H
    R1 = E1.calculeaza(con, acum)
    con.execute("UPDATE lab_scenarii SET brut_pb = brut_pb * -3, net_long_pb = -999 WHERE ts + ? > ?", (7 * H, acum))
    con.execute("UPDATE acad_decizii SET stare = 'pending' WHERE ts + ? > ?", (7 * H, acum))
    con.commit()
    R2 = E1.calculeaza(con, acum)
    ok(R1["modele"] == R2["modele"] and R1["modele"]["coord-ctl-1"]["pana_la"] + 7 * H <= acum,
       "fără viitor: etichetele și deciziile de după «acum» nu schimbă nimic din E1")
    con.close()

# (7) legătura cu academia
src = inspect.getsource(academy.pas)
i_c, i_e = src.find("coordinator.pas("), src.find("experiment_e1.pas(")
ok(0 < i_c < i_e and "eroare_e1" in src, "academia rulează E1 după coordonator, cu eroarea notată separat («eroare_e1»)")

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    con = sqlite3.connect(Path(d) / "ep.db")
    academy.migreaza(con)
    a, desk, rol = "C01-R01", "C01", "R01"
    T1 = T0 + 60 * H
    # Examen-2 a extins catalogul. Exercităm fiecare variantă reală înainte de semnalul de epuizare.
    nume = [v[0] for v in academy.VARIANTE]
    assert len(set(nume)) == len(nume) >= 9
    modele = ["comun-g1"] + [f"comun-g{i}-{n}" for i, n in enumerate(nume, 2)]
    for k, mdl in enumerate(modele):
        con.execute("INSERT INTO acad_trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (f"t{k:011d}", a, desk, rol, mdl, None, k + 1, "x", "x", "{}", "{}", k, T0, T0,
                     "in_examinare" if k == len(modele) - 1 else "retras", None, None,
                     json.dumps({"diferenta": -1.0}) if k < len(modele) - 1 else None))
    for b in range(55):
        ts = T0 + b * H
        con.execute("INSERT INTO acad_scor VALUES (?,?,?,?,?,?,?,?,?,?,?)", (a, "ctl", 6, ts, 1.0, None, 1, 1, "complete", 0, ts))
        con.execute("INSERT INTO acad_scor VALUES (?,?,?,?,?,?,?,?,?,?,?)", (a, modele[-1], 6, ts, 0.0, None, 1, 1, "complete", 0, ts))
    con.commit()
    ac = academy.Academie(con, T1)
    ac.examineaza(T1)
    ac.examineaza(T1 + H)
    ev = con.execute("SELECT COUNT(*), MAX(text) FROM acad_evenimente WHERE tip = 'variante_epuizate' AND analyst_id = ?", (a,)).fetchone()
    st = con.execute("SELECT stare FROM acad_trials WHERE model = ?", (modele[-1],)).fetchone()[0]
    ok(st == "retras" and ev[0] == 1 and f"{len(nume)} variante" in ev[1],
       f"toate cele {len(nume)} variante încercate și retrase: «variante_epuizate» semnalat o singură dată, fără încercare nouă")
    ok(con.execute("SELECT COUNT(*) FROM acad_trials WHERE analyst_id = ?", (a,)).fetchone()[0] == len(modele),
       "nicio variantă repetată după epuizare")
    con.close()

print(f"TOATE {n_ok} VERIFICĂRILE AU TRECUT")
