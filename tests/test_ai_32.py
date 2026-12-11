import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 32 — A2: academia pornește ipoteze noi din eroarea MĂSURATĂ a candidatului retras, cu motivul scris.

Până acum, după o retragere, ipoteza următoare era a doua din lista fixă VARIANTE (regularizare, ferestre, regim), oricare
ar fi fost cauza pierderii. Pe registrul real (10.12, 157 de încercări retrase), pierderea rolurilor de selecție de pe
birourile de acțiuni vine din mișcarea cu bursa americană închisă (ex. E01-R02 comun-g1: −110,1 pb/bară pe 36 de bare
„mai mult închise”, +37,1 pe 17 bare „deschise”). A2 descompune diferența candidat − martor pe aceleași bare (mișcare /
funding / cost; la acțiuni și pe sesiune) și alege ipoteza care atacă eroarea măsurată: «sesiune» (pante separate după cât
din orizont cade în sesiune; orarul e calendar, deci cunoscut la T) sau «cost» (ordinea după semnal pe unitatea de cost
cunoscut la T, cu același sens și același număr de idei). Regula e înghețată în A2_REGULI; sub marja de 2 pb nu pornește nimic.

Verifică: orarul bursei (EST/EDT, weekend), partea din orizont în sesiune; «cost» păstrează sensul și numărul ideilor și
coboară instrumentul scump; diagnosticul (sesiune / cost / nimic sub marjă / prea puține bare); modelul «sesiune» se
antrenează și prezice; în `examineaza`, după o retragere, pornește «…-g2-sesiune» cu motivul «A2: …» (nu «tare»), numai
din rezultate cunoscute la T. Pică pe codul vechi (lipsește VARIANTE_A2)."""
import datetime as dt
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.company import academy  # noqa: E402

n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n_ok += 1
    print("ok:", m)


ok(hasattr(academy, "VARIANTE_A2") and hasattr(academy, "_diagnostic_a2_calc"), "A2 există: VARIANTE_A2 și diagnosticul erorii măsurate")
H = academy.H
ms = lambda *a: int(dt.datetime(*a, tzinfo=dt.timezone.utc).timestamp() * 1000)

# (1) orarul bursei americane
ok(academy._us_deschis(ms(2026, 12, 9, 15, 0)) and not academy._us_deschis(ms(2026, 12, 9, 14, 0))
   and not academy._us_deschis(ms(2026, 12, 9, 21, 0)), "decembrie (EST): deschis la 15:00 UTC, închis la 14:00 și 21:00 UTC")
ok(academy._us_deschis(ms(2026, 7, 8, 13, 45)) and not academy._us_deschis(ms(2026, 7, 8, 20, 15)), "iulie (EDT): deschis la 13:45 UTC, închis la 20:15 UTC")
ok(not academy._us_deschis(ms(2026, 12, 12, 16, 0)) and not academy._us_deschis(ms(2026, 12, 13, 16, 0)), "sâmbătă și duminică: închis")
f = academy.frac_sesiune([ms(2026, 12, 9, 12), ms(2026, 12, 9, 22), ms(2026, 12, 12, 15)])
ok(np.allclose(f, [4 / 6, 0.0, 0.0]), f"partea din orizontul de 6 h în sesiune: miercuri 12:00 UTC 4/6, 22:00 0, sâmbătă 0 ({f.round(3).tolist()})")

# (2) «cost»: același sens față de mediană și același număr de idei; instrumentul scump coboară
z = np.array([30.0, 20.0, 0.0, -10.0, -25.0])
D = pd.DataFrame({"sp_pb": [200.0, 4.0, 4.0, np.nan, 4.0]})
zc = academy._pe_cost(z, D)
med, medc = np.median(z), np.median(zc)
ok(np.array_equal(np.sign(z - med), np.sign(zc - med)) and ((zc > medc).sum(), (zc < medc).sum()) == ((z > med).sum(), (z < med).sum()),
   "«cost»: sensul față de mediană și numărul ideilor LONG / SHORT rămân")
ok(np.argmax(z) == 0 and np.argmax(zc) == 1, f"«cost»: cel mai bun LONG devine instrumentul ieftin (spread 4 pb), nu cel cu spread 200 pb ({zc.round(2).tolist()})")
ok(np.isfinite(zc).all(), "spreadul lipsă = costul median (neutru), fără NaN")

# (3) diagnosticul
rng = np.random.default_rng(3)
T0 = ms(2026, 12, 7, 0)


def idei(n_bare, desk_e, cost_cand=0.0, afara=-40.0, inauntru=10.0):
    rows = []
    for b in range(n_bare):
        ts = T0 + b * H
        fs = academy.frac_sesiune([ts])[0]
        for model, ex in (("cand", (afara if fs < 0.5 else inauntru) if desk_e else 0.0), ("ctl", 0.0)):
            for k in range(2):
                sens = 1 if k == 0 else -1
                brut = sens * (ex + rng.normal(0, 1))
                c = 30.0 + (cost_cand if model == "cand" else 0.0)
                rows.append((ts, model, f"{model[:2].upper()}{k}", sens, brut, 0.0, sens * brut - c))
    return pd.DataFrame(rows, columns=["ts", "model", "symbol", "sens", "brut_pb", "fund_pb", "net_pb"])


d1 = academy._diagnostic_a2_calc(idei(48, True), "E01")
ok(d1 is not None and d1["ipoteza"] == "sesiune" and d1["afara"][1] < -2 and "bursa americană" in d1["motiv"],
   f"acțiuni, pierdere cu bursa închisă → «sesiune» ({d1 and d1['motiv'][:120]})")
d2 = academy._diagnostic_a2_calc(idei(48, False, cost_cand=12.0), "C01")
ok(d2 is not None and d2["ipoteza"] == "cost" and abs(d2["cost"] + 12.0) < 0.01, f"crypto, candidatul plătește cu 12 pb mai mult cost → «cost» ({d2 and d2['motiv'][:100]})")
ok(academy._diagnostic_a2_calc(idei(48, False, cost_cand=0.5), "C01") is None, "diferența de cost sub marja de 2 pb → nicio ipoteză A2")
ok(academy._diagnostic_a2_calc(idei(20, True), "E01") is None, "sub 24 de bare comune → nicio ipoteză A2")

# (4) modelul «sesiune» se antrenează și prezice; numele vechi nu se schimbă
ok(academy._spec("comun-g2-sesiune")["sesiune"] and academy._spec("comun-g3-cost")["cost"] and
   not academy._spec("comun-g2-tare")["sesiune"] and academy._spec("comun-g2-tare")["ridge"] == 0.5, "spec: «sesiune» și «cost» noi; variantele vechi la fel")
n = 400
TR = pd.DataFrame({"ts": T0 + (np.arange(n) % 40) * H, "desk": "E01", "symbol": [f"S{i % 10}" for i in range(n)],
                   "r6": rng.normal(0, 50, n), "r24": rng.normal(0, 100, n), "r72": rng.normal(0, 150, n), "trend_t": rng.normal(0, 1, n)})
TR["rel_pb"] = 0.3 * TR["r6"] * (academy.frac_sesiune(TR["ts"].to_numpy()) - 0.5) + rng.normal(0, 20, n)
m = academy._Model("R01", "comun-g2-sesiune", 6, TR)
p = m.prezice(TR.iloc[:10], "E01")
ok(m.ok and len(m.w) == 1 + 4 + 1 + 4 and np.isfinite(p).all(), f"modelul «sesiune» are interceptul, 4 trăsături, partea în sesiune și 4 interacțiuni ({len(m.w)} coeficienți)")

# (5) examenul pornește ipoteza A2 cu motivul, numai din rezultate cunoscute la T
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    con = sqlite3.connect(Path(d) / "a2.db")
    academy.migreaza(con)
    con.execute("CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, fund_pb REAL, brut_pb REAL, net_long_pb REAL, net_short_pb REAL)")
    a, desk, rol = "E01-R02", "E01", "R02"
    nb = 60
    T = T0 + (nb + 8) * H
    con.execute("INSERT INTO acad_trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("t00000000001", a, desk, rol, "comun-g1", None, 1, "x", "x", "{}", "{}", 1, T0, T0, "retras", "x", T,
                 json.dumps({"diferenta": -20.0, "de_la": T0, "pana_la": T0 + nb * H, "bare": nb})))
    con.execute("INSERT INTO acad_trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("t00000000002", a, desk, rol, "birou-g1", None, 1, "x", "x", "{}", "{}", 2, T0, T0, "in_examinare", None, None, None))
    I = idei(nb, True)
    for ts, model, sym, sens, brut, fund, net in I.itertuples(index=False):
        mdl = "comun-g1" if model == "cand" else "ctl"
        con.execute("INSERT OR IGNORE INTO acad_prognoze VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    ("replay", int(ts), a, mdl, sym, int(sens), 6, desk, rol, "idee", 0.0, None, 1, int(ts)))
        c = sens * brut - net
        con.execute("INSERT INTO lab_scenarii VALUES (?,?,6,?,?,?,?)", (int(ts), sym, 0.0, brut, brut - c, -brut - c))
    # o bară din viitor (după T) cu un rezultat care, dacă ar fi folosit, ar schimba diagnosticul
    tv = T + 2 * H
    con.execute("INSERT INTO acad_prognoze VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", ("replay", tv, a, "comun-g1", "CA0", 1, 6, desk, rol, "idee", 0.0, None, 1, tv))
    con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?)", (tv, "CA0", 6, 0.0, 1e6, 1e6, -1e6))
    # examenul trece la ipoteza următoare numai pentru analiștii cu scoruri (martor + un candidat în examinare, sub 48 de bare)
    for an in (a, "C01-R02"):
        for b in range(5):
            for mdl in ("ctl", "birou-g1"):
                con.execute("INSERT INTO acad_scor VALUES (?,?,?,?,?,?,?,?,?,?,?)", (an, mdl, 6, T0 + b * H, 0.0, None, 1, 1, "complete", 0, T0))
    con.commit()
    ac = academy.Academie(con, T)
    d0 = ac._diagnostic_a2(a, desk, rol, "comun-g1", T, T0)
    d1 = academy._diagnostic_a2_calc(I, desk)
    ok(d0 is not None and abs(d0["diferenta"] - d1["diferenta"]) < 1e-6, "diagnosticul din registru = calculul direct; bara de după T nu intră (fără viitor)")
    ac.examineaza(T)
    r = con.execute("SELECT model, motiv, parinte, generatie FROM acad_trials WHERE analyst_id = ? AND generatie = 2", (a,)).fetchone()
    ok(r is not None and r[0].endswith("-g2-sesiune") and "A2:" in r[1] and "bursa americană" in r[1] and r[2] == "t00000000001",
       f"după retragere pornește ipoteza A2 «sesiune» (nu «tare»), cu motivul măsurat: {r and r[0]} — {r and r[1][:140]}")
    ev = con.execute("SELECT text FROM acad_evenimente WHERE tip = 'ipoteza_noua' AND analyst_id = ?", (a,)).fetchone()
    ok(ev is not None and "sesiune" in ev[0], "evenimentul «ipoteza_noua» numește ipoteza A2")
    # biroul de crypto fără eroare de cost: rămâne ordinea fixă (regularizarea întâi)
    a2, desk2 = "C01-R02", "C01"
    con.execute("INSERT INTO acad_trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("t00000000003", a2, desk2, rol, "comun-g1", None, 1, "x", "x", "{}", "{}", 3, T0, T0, "retras", "x", T,
                 json.dumps({"diferenta": -3.0, "de_la": T0, "pana_la": T0 + nb * H, "bare": nb})))
    con.execute("INSERT INTO acad_trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                ("t00000000004", a2, desk2, rol, "birou-g1", None, 1, "x", "x", "{}", "{}", 4, T0, T0, "in_examinare", None, None, None))
    con.commit()
    ac.examineaza(T + H)
    r2 = con.execute("SELECT model, motiv FROM acad_trials WHERE analyst_id = ? AND generatie = 2", (a2,)).fetchone()
    ok(r2 is not None and r2[0].endswith("-g2-tare") and "A2:" not in r2[1], f"fără eroare măsurată peste marjă: ordinea fixă rămâne ({r2 and r2[0]})")
    con.close()

print(f"TOATE {n_ok} VERIFICĂRILE AU TRECUT")
