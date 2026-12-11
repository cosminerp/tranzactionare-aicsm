import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[COMPANIE] 03 — mandatul tehnic 02: proveniența prognozei din momentul emiterii, eticheta întârziată / corectată,
un singur worker, campionul rămâne urmărit, martorul SHORT, costul scăzut o singură dată, coordonatorul de birou
(LONG / SHORT / CASH, CRO cu ceasul modului, echipa fără fiecare rol). Date sintetice: traseul datelor, nu economie."""
import json
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _acad_sintetic import H, N_BARE, SYM, T0, baza  # noqa: E402
from pariuai.company import academy, academy_read, coordinator  # noqa: E402

n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n_ok += 1
    print("ok:", m)


T_ULT = T0 + (N_BARE - 1) * H
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    # 1) cazul din audit: rezultatele pe 1 h ale barei există DEJA când pornește academia -> zero prognoze prospective pe ele
    db = Path(d) / "a.db"
    con, et = baza(db, np.random.default_rng(3))
    et(T_ULT + H + H)                                   # etichetele de 1 h ale ultimei bare sunt în bază
    con.close()
    academy.pas(db, acum_ms=T_ULT + 5 * 60_000, emis_ms=T_ULT + 5 * 60_000)
    con = sqlite3.connect(db)
    q = lambda s, *a: con.execute(s, a).fetchall()
    ok(q("SELECT COUNT(*) FROM acad_emiteri WHERE ts = ? AND h = 1 AND provenienta = 'shadow_prospectiv'", T_ULT)[0][0] == 0
       and q("SELECT COUNT(*) FROM acad_prognoze WHERE ts = ? AND h = 1", T_ULT)[0][0] > 0,
       "rezultatul exista deja la emitere: nicio prognoză pe acel orizont nu e numărată prospectivă")
    ok(q("SELECT COUNT(*) FROM acad_emiteri WHERE ts = ? AND h = 6 AND provenienta = 'shadow_prospectiv'", T_ULT)[0][0] > 0,
       "pe orizontul fără rezultat, prognoza scrisă la începutul barei e prospectivă")
    con.close()

    # 2) emisă târziu (după deschiderea barei, înaintea rezultatului) = tardivă; după maturitate = reluare
    db2 = Path(d) / "b.db"
    con, et = baza(db2, np.random.default_rng(3))
    et(T_ULT)
    con.close()
    academy.pas(db2, acum_ms=T_ULT + 5 * 60_000, emis_ms=T_ULT + 3 * H)
    con = sqlite3.connect(db2)
    q = lambda s, *a: con.execute(s, a).fetchall()
    pv = dict(q("SELECT h || ':' || provenienta, COUNT(*) FROM acad_emiteri WHERE ts = ? GROUP BY 1", T_ULT))
    ok(not any(k.endswith("shadow_prospectiv") for k in pv) and any(k == "6:tardiv" for k in pv) and any(k == "1:replay" for k in pv),
       f"emisă cu 3 h întârziere: 6 h tardivă, 1 h reluare, nimic prospectiv ({sorted(pv)})")
    dv = q("SELECT cro, cro_motive, provenienta FROM acad_decizii WHERE ts = ? AND desk = 'C01' AND model = 'coord-ctl-1'", T_ULT)[0]
    ok(dv[0] == "veto" and "veche" in dv[1] and dv[2] == "tardiv", "decizia emisă cu 3 h întârziere: CRO o blochează pe ceasul real (nu «approved»)")
    con.close()

    # 3) fluxul prospectiv complet + eticheta întârziată peste fereastra de expirare + corecția sursei
    db3 = Path(d) / "c.db"
    con, et = baza(db3, np.random.default_rng(3))
    T_L = T0 + 40 * H
    lipsa = (T_L, SYM[0], 6)
    et(T_ULT, sari={lipsa})
    con.close()
    academy.pas(db3, acum_ms=T_ULT + 5 * 60_000, emis_ms=T_ULT + 5 * 60_000)
    academy.pas(db3, acum_ms=T_ULT + 6 * 60_000)        # ceas real: bara 40 e mult mai veche de 48 h -> scorul ei expiră cu 7 din 8
    con = sqlite3.connect(db3)
    q = lambda s, *a: con.execute(s, a).fetchall()
    cheie = "ts = ? AND analyst_id = 'C01-R05' AND model = 'ctl' AND h = 6"
    r0 = q(f"SELECT stare, n_prognoze, n_etichete, rev, valoare, (SELECT valoare_0 FROM acad_scor_0 z WHERE z.ts = acad_scor.ts AND z.analyst_id = acad_scor.analyst_id AND z.model = acad_scor.model AND z.h = acad_scor.h) FROM acad_scor WHERE {cheie}", T_L)[0]
    ok(r0[0] == "expired_missing" and r0[2] == r0[1] - 1, f"eticheta lipsă peste 48 h: scorul expiră cu {r0[2]} din {r0[1]}")
    n_pr = q("SELECT COUNT(*) FROM acad_prognoze WHERE ts = ?", T_ULT)[0][0]
    d0 = q("SELECT net_pb, rev, stare FROM acad_decizii WHERE ts = ? AND desk = 'C01' AND model = 'coord-ctl-1'", T_L)[0]
    con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (T_L, SYM[0], 6, 0.0004, 0.0004, 0.6, 55.0, 30.0, -70.0))
    con.commit(); con.close()
    academy.pas(db3, acum_ms=T_ULT + 7 * 60_000)
    con = sqlite3.connect(db3)
    q = lambda s, *a: con.execute(s, a).fetchall()
    r1 = q(f"SELECT stare, n_prognoze, n_etichete, rev, valoare, (SELECT valoare_0 FROM acad_scor_0 z WHERE z.ts = acad_scor.ts AND z.analyst_id = acad_scor.analyst_id AND z.model = acad_scor.model AND z.h = acad_scor.h) FROM acad_scor WHERE {cheie}", T_L)[0]
    ok(r1[0] == "complete" and r1[2] == r1[1] and r1[3] == r0[3] + 1 and abs(r1[5] - r0[4]) < 1e-9 and abs(r1[4] - r0[4]) > 1e-9,
       "eticheta sosită după expirare: 7/8 devine 8/8 într-o revizie nouă; scorul de la prima închidere rămâne păstrat")
    con.close()
    academy.pas(db3, acum_ms=T_ULT + 8 * 60_000)
    con = sqlite3.connect(db3)
    q = lambda s, *a: con.execute(s, a).fetchall()
    ok(q(f"SELECT rev FROM acad_scor WHERE {cheie}", T_L)[0][0] == r1[3], "retrimiterea aceluiași eveniment nu schimbă nimic")
    con.execute("UPDATE lab_scenarii SET net_long_pb = net_long_pb + 9, net_short_pb = net_short_pb - 9, fund_pb = fund_pb + 3 WHERE ts = ? AND symbol = ? AND h = 6", (T_L, SYM[0]))
    con.commit(); con.close()
    academy.pas(db3, acum_ms=T_ULT + 9 * 60_000)
    con = sqlite3.connect(db3)
    q = lambda s, *a: con.execute(s, a).fetchall()
    r2 = q(f"SELECT stare, n_etichete, rev, valoare, (SELECT valoare_0 FROM acad_scor_0 z WHERE z.ts = acad_scor.ts AND z.analyst_id = acad_scor.analyst_id AND z.model = acad_scor.model AND z.h = acad_scor.h) FROM acad_scor WHERE {cheie}", T_L)[0]
    ok(r2[2] == r1[3] + 1 and r2[1] == r1[2] and abs(r2[3] - r1[4]) > 1e-9 and abs(r2[4] - r1[5]) < 1e-9,
       "o corecție a sursei fără rânduri noi produce exact o revizie; ce se știa la prima închidere nu e rescris")
    ok(q("SELECT COUNT(*) FROM acad_prognoze WHERE ts = ?", T_ULT)[0][0] == n_pr, "etichetele târzii nu schimbă și nu dublează prognozele")

    # 4) coordonatorul: o decizie pe bară și birou, CASH cu motiv, echipa fără fiecare rol, rezultat la maturizare
    nd = q("SELECT COUNT(*), COUNT(DISTINCT ts) FROM acad_decizii WHERE desk = 'C01' AND model = 'coord-ctl-1'")[0]
    ok(nd[0] == nd[1] >= q("SELECT COUNT(*) FROM acad_bare")[0][0] - 1, f"C01: o singură decizie a coordonatorului pe fiecare bară cu prognoze ({nd[0]})")
    ok(q("SELECT COUNT(DISTINCT desk) FROM acad_decizii WHERE desk != '-'")[0][0] >= 3 and q("SELECT COUNT(DISTINCT model) FROM acad_decizii WHERE desk = 'C02'")[0][0] == 2,
       "aceeași implementare rulează pe toate birourile cu prognoze, cu două versiuni concurente (control + învățat)")
    ok(q("SELECT COUNT(*) FROM acad_decizii WHERE decizie = 'CASH' AND desk != '-' AND (motive IS NULL OR motive = '[]')")[0][0] == 0
       and q("SELECT COUNT(*) FROM acad_decizii WHERE decizie = 'CASH' AND pozitii != '[]' AND cro != 'veto'")[0][0] == 0,
       "fiecare CASH are motivul scris și expunere zero")
    ok(q("SELECT MIN(c), MAX(c) FROM (SELECT COUNT(*) c FROM acad_decizii_fara GROUP BY ts, desk, model)")[0] == (11, 11),
       "pe fiecare snapshot: echipa fără fiecare dintre cele zece roluri + controlul cu rol duplicat")
    ok(q("SELECT SUM(schimbat) FROM acad_decizii_fara WHERE rol IN ('R04','R05')")[0][0] == 0 and q("SELECT SUM(schimbat) FROM acad_decizii_fara WHERE rol = 'R01'")[0][0] > 0,
       "scoaterea unui rol de selecție schimbă decizii; rolurile care nu intră în regula de control au contribuție zero, nu inventată")
    r = q("SELECT ts, pozitii, net_pb FROM acad_decizii WHERE desk = 'C01' AND model = 'coord-ctl-1' AND stare = 'complete' AND decizie != 'CASH' LIMIT 1")
    ok(len(r) == 1, "există cel puțin o intrare maturizată a biroului C01")
    ts, pj, net = r[0]
    asteptat = sum(p["w_cro"] * q("SELECT CASE WHEN ? > 0 THEN net_long_pb ELSE net_short_pb END FROM lab_scenarii WHERE ts = ? AND symbol = ? AND h = 6",
                                  p["sens"], ts, p["symbol"])[0][0] for p in json.loads(pj))
    ok(abs(net - asteptat) < 1e-6, "rezultatul deciziei = Σ pondere aprobată de CRO × netul realizat pe sens (aceeași etichetă ca analiștii)")
    d1 = q("SELECT net_pb, rev, stare FROM acad_decizii WHERE ts = ? AND desk = 'C01' AND model = 'coord-ctl-1'", T_L)[0]
    ok(d1[2] == "complete", "decizia barei cu etichetă întârziată e și ea închisă după sosirea etichetei")
    tot = q("SELECT COUNT(*), SUM(rev) FROM acad_decizii")[0]
    v0 = con.execute("PRAGMA data_version").fetchone()[0]
    D = academy_read.decizie(db3, "C01")
    S = academy_read.sumar(db3)
    ok(con.execute("PRAGMA data_version").fetchone()[0] == v0 and D["ultima"] and len(D["registre"]) == 2 and len(D["contributii"]) == 11
       and len(D["experimente"]) == 4 and {x["id"] for x in D["experimente"]} >= {e[0] for e in coordinator.EXPERIMENTE} | {"C01-regula-coordonator-ablatii"}
       and S["astazi"]["provenienta"].get("shadow_prospectiv", 0) > 0 and S["astazi"]["cu_influenta"] == 0,
       "panoul citește decizia, registrele, contribuțiile și cele patru experimente (E1–E3 + C01) fără să scrie; influența e calculată din registru (0)")
    con.close()
    academy.pas(db3, acum_ms=T_ULT + 10 * 60_000)
    con = sqlite3.connect(db3)
    ok(con.execute("SELECT COUNT(*), SUM(rev) FROM acad_decizii").fetchone() == tot, "reluarea nu dublează și nu revizuiește deciziile")

    # 5) un singur worker: rezervarea validă a altuia rămâne a lui; cea expirată se preia
    acum_r = int(time.time() * 1000)
    con.execute("UPDATE acad_puls SET valoare = 'altul', scris_la = ? WHERE cheie = 'rezervare'", (acum_r,)); con.commit()
    r = academy.pas(db3, acum_ms=T_ULT + 11 * 60_000)
    ok("sarit" in r and con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'rezervare'").fetchone()[0] == "altul",
       "al doilea worker se oprește și NU eliberează rezervarea validă a primului")
    con.execute("UPDATE acad_puls SET scris_la = ? WHERE cheie = 'rezervare'", (acum_r - 3600_000,)); con.commit()
    g0 = int(con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'rezervare_gen'").fetchone()[0])
    r = academy.pas(db3, acum_ms=T_ULT + 11 * 60_000)
    ok("sarit" not in r and con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'rezervare'").fetchone()[0] == "liber"
       and int(con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'rezervare_gen'").fetchone()[0]) == g0 + 1,
       "rezervarea expirată e preluată atomic, cu generație nouă, și eliberată de proprietarul ei")

    # 6) campionul de cercetare rămâne urmărit; martorul SHORT; costul o singură dată
    con.execute("UPDATE acad_trials SET stare = 'promovat_cercetare' WHERE analyst_id = 'C01-R01' AND model = (SELECT model FROM acad_trials "
                "WHERE analyst_id = 'C01-R01' AND stare = 'in_examinare' LIMIT 1)"); con.commit()
    ac = academy.Academie(con, acum_r)
    ok(any(True for a, ms in ac._active().items() if a == "C01-R01" and
           con.execute("SELECT model FROM acad_trials WHERE analyst_id = 'C01-R01' AND stare = 'promovat_cercetare'").fetchone()[0] in ms),
       "un candidat promovat în cercetare rămâne în lista celor care emit și sunt evaluați")
    pr = con.execute("SELECT p.valoare, c.valoare FROM acad_prognoze p JOIN acad_prognoze c ON c.ts = p.ts AND c.analyst_id = p.analyst_id AND c.symbol = p.symbol "
                     "AND c.h = p.h AND c.model = 'ctl' WHERE p.analyst_id = 'C01-R10' AND p.model = 'ctl-prev' AND p.symbol != '-' LIMIT 200").fetchall()
    ok(len(pr) > 0 and len({round(x[0], 9) for x in pr}) < len({round(x[1], 9) for x in pr}) + 200 and any(abs(x[0] - x[1]) > 1e-6 for x in pr),
       "R10 are doi martori distincți: prevalența SHORT din antrenare (reperul examenului) și inversarea LONG (diagnostic)")
    yL, yS = np.r_[np.ones(10), np.zeros(90)], np.r_[np.zeros(10), np.ones(10), np.zeros(80)]
    b_inv, b_prev = float(np.mean((0.90 - yS) ** 2)), float(np.mean((0.10 - yS) ** 2))
    ok(abs(b_inv - 0.73) < 1e-9 and abs(b_prev - 0.09) < 1e-9, "exemplul din audit: inversarea LONG dă Brier 0,73, prevalența SHORT 0,09")
    na = coordinator.net_asteptat
    ok(na("neta", 12.0, 30.0, 5.0, 1) == 12.0 and na("bruta", 50.0, 30.0, 5.0, 1) == 15.0 and na("bruta", 50.0, 30.0, 5.0, -1) == 25.0,
       "ținta netă nu mai scade costul a doua oară; ținta brută scade costul și fundingul cu semnul sensului")
    try:
        na("altceva", 1, 1, 1, 1); ok(False, "o țintă nedeclarată trebuie refuzată")
    except ValueError:
        ok(True, "o țintă nedeclarată e refuzată")
    con.close()

print(f"\nTOATE CELE {n_ok} VERIFICĂRI AU TRECUT")
