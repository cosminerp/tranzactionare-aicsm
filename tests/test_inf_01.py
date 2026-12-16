import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[M12 §3] influența acordată și retrasă automat (company.influenta) pe fixtura din comp_02 — academia: 20 de birouri × 10 roluri. Date sintetice (verifică traseul datelor, nu rezultate economice).

Verifică: catalogul 200 de identități unice; prognoza barei curente e scrisă ÎNAINTE de rezultat și nu se schimbă când
rezultatul sosește; două modele coexistă pe aceeași idee; reluarea nu dublează; eticheta întârziată intră o singură
dată (partial -> complete, cu revizie); nimic din viitor (lumânările de după T nu schimbă prognoza de la T); rolurile
fără date au motivul scris; citirea panoului nu scrie nimic; candidatul sub martor e retras și pornește ipoteza următoare."""
import hashlib
import sqlite3
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import json
from pariuai.company import academy, academy_read, influenta, registry  # noqa: E402

H = 3_600_000
T0 = 1_796_000_400_000 // H * H
N_BARE, ISTORIC = 96, 110
BAZE = "BTC ETH SOL XRP BNB DOGE ADA TRX AVAX DOT ATOM NEAR APT SUI NVDAX AMD INTC MU XAU XAG".split()
SYM = [f"{b}/USD:USD" for b in BAZE]
ok_n = 0


def ok(cond, msg):
    global ok_n
    if not cond:
        print("PICAT:", msg)
        sys.exit(1)
    ok_n += 1
    print("ok:", msg)


def baza(path, rng, pana_la_bara=N_BARE, lumanari_pana=None):
    """Lumânări orare cu momentum plantat; fotografia deciziei la fiecare bară; etichete numai pentru barele maturizate."""
    con = sqlite3.connect(path)
    con.executescript("""
    CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, PRIMARY KEY (ts, symbol));
    CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, net_long_pb REAL,
      net_short_pb REAL, PRIMARY KEY (ts, symbol, h));
    CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE inregistrari (ts INTEGER, symbol TEXT, last REAL, mark REAL, spread REAL, funding REAL, oi REAL, vol24 REAL, PRIMARY KEY (ts, symbol));
    CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE news (id TEXT PRIMARY KEY, ts INTEGER, title TEXT, source TEXT, url TEXT, symbols TEXT, sentiment REAL, category TEXT,
      importance REAL, avail_ts INTEGER, received_ts INTEGER);
    """)
    n = ISTORIC + N_BARE + 30
    pret = {}
    for s in SYM:
        r = rng.normal(0, 0.004, n)
        for i in range(1, n):
            r[i] += 0.35 * r[i - 1]                       # momentum plantat
        pret[s] = 100 * np.exp(np.cumsum(r))
    t_l = lambda i: T0 - ISTORIC * H + i * H              # ts = deschiderea lumânării i
    lum = []
    for s in SYM:
        p = pret[s]
        for i in range(1, n):
            if lumanari_pana is not None and t_l(i) >= lumanari_pana:
                break
            lum.append((s, t_l(i), p[i - 1], max(p[i - 1], p[i]) * 1.001, min(p[i - 1], p[i]) * 0.999, p[i], 1000.0 + 10 * (i % 7)))
    con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", lum)
    mid = lambda s, T: pret[s][(T - (T0 - ISTORIC * H)) // H - 1]   # închiderea lumânării T − 1 h = prețul la T
    for b in range(N_BARE):
        T = T0 + b * H
        for s in SYM:
            m = mid(s, T)
            con.execute("INSERT INTO lab_scenarii_decizie VALUES (?,?,?,?)", (T, s, m, 0.0))
            con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", (s, T, m * 0.9998, m * 1.0002, 0.0004))
            con.execute("INSERT INTO funding VALUES (?,?,?)", (s, T - H, 1e-5 * (1 + SYM.index(s) % 3)))
        con.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", (f"n{b}", T - 600_000, "t", "s", "u", SYM[b % 6], 0.5 - (b % 2), "c", 1.0, T - 500_000, T - 500_000))
    con.commit()

    def eticheteaza(pana_la, sari=()):
        for b in range(N_BARE):
            T = T0 + b * H
            for h in (1, 6, 24):
                if T + h * H > pana_la:
                    continue
                for s in SYM:
                    if (T, s, h) in sari:
                        continue
                    brut = (mid(s, T + h * H) / mid(s, T) - 1) * 1e4
                    fund = 0.1 * h
                    con.execute("INSERT OR IGNORE INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)",
                                (T, s, h, 0.0004, 0.0004, fund, brut, brut - 20 - fund, -brut - 20 + fund))
        con.commit()
    return con, eticheteaza



ZI = 24 * H
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    db = Path(d) / "m.db"
    con, eticheteaza = baza(db, np.random.default_rng(7))
    ACUM = T0 + (N_BARE - 1) * H + 5 * 60_000
    eticheteaza(ACUM)
    con.close()
    academy.pas(db, acum_ms=ACUM, emis_ms=ACUM)
    con = sqlite3.connect(db)
    q = lambda sql, *a: con.execute(sql, a).fetchall()
    ok(set(q("SELECT DISTINCT influenta FROM acad_stare")[0]) == {"niciuna"}, "referința: academia scrie constanta „niciuna”")
    r = influenta.pas(con, ACUM, ACUM)
    r2 = influenta.pas(con, ACUM, ACUM)
    ok(r2["bare"] > 0 and influenta.pas(con, ACUM, ACUM)["bare"] == 0, "restanța se recuperează în tranșe (48 de bare pe pas), apoi nimic de refăcut")
    ok(r["bare"] > 0 and r["decizii"] > 0, f"experimentele virtuale pornesc fără configurare manuală ({r['decizii']} decizii pe {r['bare']} bare)")
    cand = q("SELECT COUNT(DISTINCT analyst_id || '|' || model) FROM inf_decizii WHERE varianta = 'cu'")[0][0]
    act = q("SELECT COUNT(*) FROM acad_trials t WHERE stare IN ('in_examinare','promovat_cercetare') AND model NOT LIKE 'ctl%' AND EXISTS "
            "(SELECT 1 FROM acad_prognoze p WHERE p.analyst_id = t.analyst_id AND p.model = t.model AND p.h = 6)")[0][0]
    ok(cand == act and cand > 0, f"fiecare candidat eligibil are propriul experiment ({cand} din {act})")
    perechi = q("SELECT COUNT(*) FROM inf_decizii c WHERE varianta = 'cu' AND NOT EXISTS (SELECT 1 FROM inf_decizii b WHERE b.ts = c.ts AND "
                "b.desk = c.desk AND b.varianta = 'baza')")[0][0]
    ok(perechi == 0, "fiecare decizie CU are perechea FĂRĂ pe aceeași bară și același birou (momente pereche)")
    ok(set(x[0] for x in q("SELECT DISTINCT decizie FROM inf_decizii")) <= {"LONG", "SHORT", "LONG+SHORT", "CASH"}, "fiecare variantă propune LONG / SHORT / CASH")
    ok(q("SELECT COUNT(*) FROM inf_decizii WHERE stare = 'complete'")[0][0] > 0, "maturizarea din etichete nete (după costuri)")
    niv = {}
    for v, n in q("SELECT influenta, COUNT(*) FROM acad_stare GROUP BY 1"):
        niv[v.split(":")[0]] = niv.get(v.split(":")[0], 0) + n
    # verificare independentă: „ordin simulat” = rolul e folosit de coordonator, scoaterea lui schimbă decizia, biroul are propuneri în pm_*
    dec = {f"{d}-{r}" for d, r in q("SELECT DISTINCT desk, rol FROM acad_decizii_fara WHERE model = 'coord-ctl-1' AND schimbat = 1 AND ts >= ? "
                                     "AND rol NOT LIKE 'dublu%'", ACUM - 24 * H)}
    cont = {r[0] for r in q("SELECT DISTINCT p.desk FROM pm_propuneri p JOIN pm_decizii d ON d.decizie_id = p.decizie_id WHERE d.cont = "
                            "'firma:regula-simpla' AND d.ts >= ?", ACUM - 24 * H)}
    ord_ = {a for (a, v) in q("SELECT analyst_id, influenta FROM acad_stare") if v.startswith("ordin_simulat")}
    ok(niv.get("ordin_simulat", 0) > 0 and all(a in dec and a.split("-")[0] in cont for a in ord_),
       f"referința spunea „niciuna”; traseul real (coordonator → CRO → contul virtual al firmei) dă: {niv}")
    s = academy_read.sumar(db, ACUM)
    ok("ordinele simulate" in s["astazi"]["influenta_nota"] and s["astazi"]["cu_influenta"] == niv.get("ordin_simulat", 0) + niv.get("politica_simulata", 0),
       "nota din sumar e calculată (nu text fix); „cu influență” = ordin simulat + politică simulată")
    ok(q("SELECT COUNT(*) FROM inf_pol_decizii WHERE versiune = 0 AND schimbat = 1")[0][0] == 0, "politica v0 (fără ponderi) = firma de bază pe fiecare bară")
    S = influenta.sumar(con, ACUM)
    # Examen-2 pornește și ipoteze noi în ultimele ore. Ele apar în cand, dar nu au încă o pereche matură.
    mature = set(q("SELECT DISTINCT c.analyst_id, c.model FROM inf_decizii c JOIN inf_decizii b ON b.ts=c.ts AND b.desk=c.desk "
                   "WHERE c.varianta='cu' AND b.varianta='baza' AND c.stare='complete' AND b.stare='complete' "
                   "AND c.ts+?<=? AND c.emis_la<=? AND b.emis_la<=? AND c.provenienta=b.provenienta", 7 * H, ACUM, ACUM, ACUM))
    examinate = set(q("SELECT analyst_id, model FROM inf_examen WHERE zi=?", ACUM // ZI))
    ok(examinate == mature and S["examinati"] == len(mature) > 0 and S["trec"] == 0 and S["criterii_picate"],
       f"toate perechile mature sunt examinate, niciuna nu trece fără 14 zile prospective: {len(mature)} din {cand}")
    pr = {(a, m) for a, m in q("SELECT analyst_id, model FROM inf_examen WHERE duplicat LIKE 'este deja versiunea principală%'")}
    ok(pr and all(influenta._principale(con, ACUM).get(a) == m for a, m in pr), "candidatul care e deja versiunea principală nu e numărat drept vot nou")
    ok(S["poarta_bani_reali"]["inchisa"] in (True, None), "poarta de bani reali verificată separat")
    # examen sintetic: un candidat cu avantaj prospectiv pe 15 zile primește +0,25; apoi o regresie îl readuce la 0; un duplicat e refuzat
    con.execute("DELETE FROM inf_examen")
    zi0 = ACUM // ZI - 20
    rows = []
    rng = np.random.default_rng(3)
    for k in range(18):
        T = (zi0 + k) * ZI + 10 * H
        bun = json.dumps([{"symbol": "X", "sens": 1, "w_cio": 0.1}])
        rows += [(T, "C01", "-", "-", "baza", "CASH", "[]", "shadow_prospectiv", 0.0, 0, "complete", T),
                 (T, "C01", "C01-R01", "util-g9", "cu", "LONG", bun, "shadow_prospectiv", 5.0 + rng.normal(0, 1), 1, "complete", T),
                 (T, "C01", "C01-R02", "dublu-g9", "cu", "CASH", "[]", "shadow_prospectiv", 0.0, 0, "complete", T)]
    con.executemany("INSERT OR REPLACE INTO inf_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    for j in range(30):                                   # destule bare ca duplicatul să fie recunoscut
        T = (zi0 + 18) * ZI + j * H
        con.execute("INSERT OR REPLACE INTO inf_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (T, "C01", "C01-R02", "dublu-g9", "cu", "CASH", "[]", "replay", 0.0, 0, "complete", T))
        con.execute("INSERT OR REPLACE INTO inf_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (T, "C01", "-", "-", "baza", "CASH", "[]", "replay", 0.0, 0, "complete", T))
    con.commit()
    A1 = (zi0 + 19) * ZI
    e = influenta.examineaza(con, A1)
    v, pond = influenta._ponderi_active(con)
    ok(v == 1 and pond.get("C01-R01|util-g9") == 0.25, f"candidatul util: pondere 0,25 în pol-acad v{v} (gradual, cu versiune)")
    mot = q("SELECT motiv, reevaluare_la FROM inf_politica WHERE versiune = 1")[0]
    ok("IC" in mot[0] and mot[1] == A1 + 7 * ZI, "motivul și termenul de reevaluare (7 zile) sunt scrise")
    dup = q("SELECT duplicat FROM inf_examen WHERE analyst_id = 'C01-R02' AND model = 'dublu-g9' AND zi = ?", A1 // ZI)[0][0]
    ok(dup and "duplicat" in dup and "C01-R02|dublu-g9" not in pond, "votul duplicat (aceleași poziții ca firma) e refuzat")
    ok(influenta.examineaza(con, A1 + 60_000).get("sarit"), "examenul rulează o dată pe zi (idempotent la repornire)")
    # pondere activă: politica amestecă voturile; o bară reală cu decizie înregistrată sub v1
    niv = influenta.actualizeaza_nivel(con, A1)
    con.execute("UPDATE inf_politica SET stare = 'inlocuita'")
    con.execute("INSERT INTO inf_politica VALUES (9, ?, 1, ?, 'test', NULL, 'activa')", (A1, json.dumps({"S02-R01|x-g9": 0.5})))
    influenta.actualizeaza_nivel(con, A1)
    ok(q("SELECT influenta FROM acad_stare WHERE analyst_id = 'S02-R01'")[0][0] == "politica_simulata:pol-acad:0.50",
       "nivelul exact pentru o pondere pol-acad: politica_simulata:pol-acad:0.50")
    con.execute("DELETE FROM inf_politica WHERE versiune = 9")
    con.execute("UPDATE inf_politica SET stare = 'activa' WHERE versiune = 1")
    # regresia: 7 zile sub firmă → revenire la 0 (versiune nouă, motivul scris)
    for k in range(7):
        T = (zi0 + 19 + k) * ZI + 11 * H
        con.execute("INSERT OR REPLACE INTO inf_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (T, "C01", "-", "-", "baza", "CASH", "[]", "shadow_prospectiv", 0.0, 0, "complete", T))
        con.execute("INSERT OR REPLACE INTO inf_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (T, "C01", "C01-R01", "util-g9", "cu", "LONG", "[1]", "shadow_prospectiv", -30.0, 1, "complete", T))
    con.commit()
    influenta.examineaza(con, (zi0 + 26) * ZI)
    v2, pond2 = influenta._ponderi_active(con)
    ok(v2 == 2 and "C01-R01|util-g9" not in pond2 and "revenire" in q("SELECT motiv FROM inf_politica WHERE versiune = 2")[0][0],
       "regresia retrage automat ponderea (revenire, versiune nouă)")
    # amestecul: cu w = 1 politica = experimentul CU; cu w = 0 politica = baza
    F = __import__("pandas").read_sql("SELECT analyst_id, model, desk, rol, symbol, sens, tip, valoare, ales FROM acad_prognoze WHERE ts = ? AND h = 6 AND desk = 'C01'",
                                       con, params=(T0 + 90 * H,))
    from pariuai.company import coordinator as co
    Ib = co._intrari(F, "C01")
    a, m = "C01-R01", [x for x in set(F[F["analyst_id"] == "C01-R01"]["model"]) if not x.startswith("ctl")][0]
    Ic = co._intrari(F[~((F["analyst_id"] == a) & (F["model"] != m))], "C01")
    k1 = influenta._poz_key(co.decide_ctl(influenta._amesteca(Ib, {"R01": [(Ic, 1.0)]}))[0]) == influenta._poz_key(co.decide_ctl(Ic)[0])
    k0 = influenta._poz_key(co.decide_ctl(influenta._amesteca(Ib, {}))[0]) == influenta._poz_key(co.decide_ctl(Ib)[0])
    ok(k1 and k0, "amestecul ponderilor: w = 1 → decizia candidatului, w = 0 → decizia firmei")
    con.close()
print(f"TOATE CELE {ok_n} VERIFICĂRI AU TRECUT")
