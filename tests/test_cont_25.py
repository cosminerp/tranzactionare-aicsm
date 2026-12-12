import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[CONT] rularea 27 — cât din avantajul brut rămâne după cost și întârziere (mandatul 05 §3 = U3, 07 §1 / 08 §3 = M3) și
abținerile fără cohorte suprapuse (08 §4 = M5). `contabilitate_pereche` → `pereche-2`.

Pe o bază sintetică cu adevăr cunoscut:
  • piața J sare cu +10% în prima oră după T și apoi stă: LONG-ul intrat la T are brut ≈ +40 USD (400 USD × 10%); același
    LONG intrat la T + o bară nu mai prinde nimic (brut ≈ 0) — costul întârzierii ≈ −40 USD și avantajul NU rămâne;
  • identitățile cascadei, pe fiecare cont: brut + costuri + finanțare = net (la cent);
  • propunerile întârziate: intrarea și termenul mutate cu exact o bară (aceeași durată de deținere);
  • abținerile: două evenimente care ar fi deschis ACEEAȘI tranzacție (instrument, oră, orizont, sens) = 2 decizii, 1 tranzacție
    distinctă și 1 tranzacție economică pe contul unic al abținerilor (cohortele suprapuse nu se adună);
  • tranzacțiile primare / acoperiri / exerciții; zilele prospective care mai lipsesc până la examenul de 14 zile;
  • pas(): controlul duplicării se calculează la prima rulare, se reia (cu ora lui) la ora următoare și se recalculează după
    6 ore de cotații noi;
  • positions.decide (numărătorile pe instrument, r27): ideile opuse tot „compensata”, ideea redusă primește tot partea ei.
Pică pe codul vechi (`contabilitate_pereche.cascada` lipsește)."""
import os
import sqlite3
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sys.path.insert(0, ROOT)

H = 3_600_000
ZI = 24 * H
T0 = 1_796_000_400_000 - (1_796_000_400_000 % ZI)
NB = 60
n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        _sys.exit(1)
    n_ok += 1
    print("ok:", m)


def pret(sym, k):
    if sym == "J/USD:USD":                    # sare +10% la bara 11 și rămâne acolo
        return 100.0 if k <= 10 else 110.0
    if sym == "C/USD:USD":                    # urcă 0,1% pe oră
        return 20.0 * (1.001 ** k)
    return 50.0


def baza(path, nb=NB):
    from pariuai.company import invatare
    con = sqlite3.connect(path)
    con.executescript(invatare.SCHEMA)
    con.executescript("""
    CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE st_funding_oficial (symbol TEXT, ts INTEGER, absolut REAL, relativ REAL, PRIMARY KEY (symbol, ts)) WITHOUT ROWID;
    """)
    for s in ("J/USD:USD", "C/USD:USD", "K/USD:USD"):
        adauga_ore(con, s, 0, nb)
    con.execute("INSERT INTO pol_versiuni (pol_id, rol, creat_la) VALUES ('pol-0', 'campion', ?)", (T0,))
    con.commit()
    return con


def adauga_ore(con, s, k0, k1):
    for k in range(k0, k1):
        t = T0 + k * H
        o, c = pret(s, k), pret(s, k + 1)
        con.execute("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", (s, t, o, max(o, c), min(o, c), c, 1.0))
        con.execute("INSERT OR REPLACE INTO spread_istoric VALUES (?,?,?,?,?)", (s, t, o * 0.9995, o * 1.0005, 0.001))
        con.execute("INSERT OR REPLACE INTO funding VALUES (?,?,?)", (s, t, 0.0))


def decizie(con, pol, cheie, sym, ts_bara, tinta, marime, p_sus=0.6, veto=None, prov="replay", h=3):
    con.execute("INSERT INTO pol_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pol, cheie, sym, h, ts_bara, ts_bara + H, prov, 0.6, p_sus, 50.0, 20.0, 10.0, tinta, marime, veto, "{}", ts_bara + H, 0))


LIM = {"stop_zilnic_pct": 3.0, "stop_total_pct": 10.0, "versiune": "test", "surse": {}, "sursa_citire": "test"}
d = tempfile.mkdtemp()
try:
    from pariuai import contabilitate_pereche as CP
    from pariuai.company import positions as P
    ok(callable(getattr(CP, "cascada", None)) and CP.VERSIUNE in ("pereche-2", "pereche-3", "pereche-4"), f"modulul are cascada U3 ({CP.VERSIUNE})")
    p = os.path.join(d, "m.db")
    con = baza(p)
    # LONG pe J la bara 9 (T = închiderea ei = bara 10, prețul 100), h = 3: la T prinde saltul, la T + 1 bară nu
    decizie(con, "pol-0", "e1", "J/USD:USD", T0 + 9 * H, "LONG", 400.0)
    # abțineri: două evenimente care ar fi deschis aceeași tranzacție pe C (aceeași oră, orizont, sens), plus una distinctă
    decizie(con, "pol-0", "e2", "C/USD:USD", T0 + 20 * H, "CASH", 0.0, p_sus=0.7)
    decizie(con, "pol-0", "e3", "C/USD:USD", T0 + 20 * H, "CASH", 0.0, p_sus=0.8, veto="CRO: test")
    decizie(con, "pol-0", "e4", "K/USD:USD", T0 + 30 * H, "CASH", 0.0, p_sus=0.3)
    con.commit()

    # propunerile întârziate: intrarea și termenul + o bară
    dA = CP.decizii(con, "pol-0", "replay")
    p0, p1 = CP.propuneri(dA), CP.propuneri(dA, intarziere_bare=1)
    (t0_, l0), (t1_, l1) = list(p0.items())[0], list(p1.items())[0]
    ok(t1_ - t0_ == H and l1[0]["termen_ts"] - l0[0]["termen_ts"] == H and t0_ == T0 + 10 * H,
       f"întârzierea: intrarea T → T + 1 bară și termenul tot cu o bară (aceeași durată de deținere)")
    pb = CP.propuneri(dA, abtineri=True)
    ok(sum(len(v) for v in pb.values()) == 3 and all(abs(x["pondere"] * P.CAPITAL - CP.MARIME_MIN) < 1e-9 for v in pb.values() for x in v)
       and {x["sens"] for v in pb.values() for x in v if x["symbol"] == "K/USD:USD"} == {-1},
       "propunerile abținerilor: deciziile CASH, la mărimea minimă, în sensul estimat (p_sus 0,3 = jos)")

    r = CP.raport(con, acum_ms=T0 + 58 * H, lim_stop=LIM, ferestre={"replay": 5})
    b = r["provenienta"]["replay"]
    cs = b["cascada"]
    a = cs["cu_informatie"]
    ok(a["brut_la_T_usd"] is not None and 39.0 < a["brut_la_T_usd"] < 41.0,
       f"la T: brutul LONG-ului pe J = 400 USD × 10% ≈ +40 USD ({a['brut_la_T_usd']})")
    ok(abs(a["brut_la_T1_usd"]) < 0.5 and -41.0 < a["cost_intarziere_usd"] < -39.0,
       f"la T + 1 bară saltul e deja consumat: brut ≈ 0 ({a['brut_la_T1_usd']}), costul întârzierii ≈ −40 USD ({a['cost_intarziere_usd']})")
    ok(a["net_la_T_usd"] > 38.0 and a["net_la_T1_usd"] < 0 and a["verdict"] == "avantajul brut NU rămâne după cost și întârziere"
       and a["ramane_din_brut_pct"] < 0,
       f"după cost la T: {a['net_la_T_usd']} USD; după cost și întârziere: {a['net_la_T1_usd']} USD → {a['verdict']} ({a['ramane_din_brut_pct']}%)")
    for nume in ("campion", "campion_intarziat", "fara_informatie", "fara_informatie_intarziat"):
        c = b["conturi"][nume]
        s = c["brut_mijloc_usd"] - c["costuri"]["comision_usd"] - c["costuri"]["spread_traversat_usd"] + c["finantare"]["total_usd"]
        ok(abs(s - c["net_usd"]) <= 0.011, f"identitatea pe „{nume}”: brut − comision − spread + finanțare = net ({s:.2f} = {c['net_usd']})")
    vi = cs["valoarea_informatiei"]
    ok(vi["dupa_cost_si_intarziere_usd"] == round(b["conturi"]["campion_intarziat"]["net_usd"] - b["conturi"]["fara_informatie_intarziat"]["net_usd"], 2)
       and "zile" in vi["pe_zi_dupa_intarziere"],
       f"valoarea informației după cost și întârziere = cu − fără, la T + 1 bară ({vi['dupa_cost_si_intarziere_usd']}), cu diferența pe zi")

    ab = b["abtineri"]
    ok(ab["toate"]["evaluate"] == 3 and ab["distincte"]["tranzactii"] == 2 and ab["distincte"]["decizii"] == 3,
       f"abținerile: 3 decizii, 2 tranzacții distincte (cele două evenimente pe C = una) ({ab['distincte']})")
    cu = ab["cont_unic"]
    ok(cu["tranzactii"]["economice"] == 2 and cu["tranzactii"]["inchise"] == 2,
       f"contul unic al abținerilor: 2 tranzacții economice (C o dată, deși 2 evenimente; K) ({cu['tranzactii']['economice']})")
    ok(cu["propuneri"].get("acceptata", 0) == 3 and abs(cu["expunere"]["bruta_max_usd"] - 500.0) < 2.0,
       f"pe C cele două idei (informații diferite) fac O poziție de 2 × 250 USD ({cu['expunere']['bruta_max_usd']})")
    ct = b["conturi"]["campion"]["tranzactii"]
    ok(ct["primare"] == ct["economice"] and ct["acoperiri"] == 0 and ct["exercitii"] == 0,
       "tranzacțiile separate pe tip: primare / acoperiri / exerciții (politicile nu au acoperiri)")
    ok(b["zile"]["examen_zile"] == 14 and "lipsesc" not in b["zile"], f"reluarea nu intră în examen ({b['zile']})")
    ok(b["control_multiplicare"]["trece"] and b["control_multiplicare"]["reluat"] is False, "controlul duplicării trece și e calculat acum")

    # prospectiv: o zi → lipsesc 13
    decizie(con, "pol-0", "p1", "J/USD:USD", T0 + 40 * H, "LONG", 300.0, prov="shadow_prospectiv")
    con.commit()
    r2 = CP.raport(con, acum_ms=T0 + 58 * H, lim_stop=LIM, ferestre={"shadow_prospectiv": 30})
    z = r2["provenienta"]["shadow_prospectiv"]["zile"]
    ok(z["zile"] >= 1 and z["lipsesc"] == 14 - z["zile"], f"prospectiv: {z['zile']} zile, mai lipsesc {z['lipsesc']} până la examen")
    con.execute("DELETE FROM pol_decizii WHERE provenienta = 'shadow_prospectiv'")
    con.commit()

    # pas(): controlul o dată la 6 ore de cotații
    con.executescript(P.SCHEMA)
    con.commit()
    import pariuai.contabilitate_stop_firma as SF
    vechi = SF.limite
    SF.limite = lambda *a, **k: LIM
    try:
        r3 = CP.pas(con, T0 + 60 * H, T0 + 60 * H)
        for s in ("J/USD:USD", "C/USD:USD", "K/USD:USD"):
            adauga_ore(con, s, NB, NB + 1)
        con.commit()
        r4 = CP.pas(con, T0 + 61 * H, T0 + 61 * H)
        for s in ("J/USD:USD", "C/USD:USD", "K/USD:USD"):
            adauga_ore(con, s, NB + 1, NB + 7)
        con.commit()
        r5 = CP.pas(con, T0 + 67 * H, T0 + 67 * H)
    finally:
        SF.limite = vechi
    c3, c4, c5 = (x["provenienta"]["replay"]["control_multiplicare"] for x in (r3, r4, r5))
    ok(c3["reluat"] is False and c4["reluat"] is True and c4["calculat_la_cotatia"] == c3["calculat_la_cotatia"],
       "pas(): controlul duplicării calculat la prima oră, reluat (cu ora lui) la ora următoare")
    ok(c5["reluat"] is False and c5["calculat_la_cotatia"] - c3["calculat_la_cotatia"] >= 6 * H,
       "după 6 ore de cotații noi controlul se recalculează")
    ok("dublura" not in r4["provenienta"]["replay"]["conturi"] and "dublura" in r5["provenienta"]["replay"]["conturi"],
       "între recalculări cele două conturi ale controlului nu se mai rulează (durata)")
    ok(con.execute("SELECT COUNT(*) FROM cont_pereche").fetchone()[0] == 3 and "la T + 1 bară" in CP.text_scurt(r5),
       f"3 rânduri în cont_pereche; textul scurt: {CP.text_scurt(r5)}")
    con.close()

    # positions.decide: numărătorile pe instrument (r27) dau aceleași stări ca înainte
    m = sqlite3.connect(":memory:")
    P.migreaza(m)
    cot = {"A/USD:USD": (99.95, 100.05, T0), "B/USD:USD": (49.95, 50.05, T0)}
    P.decide(m, "w", T0, [{"desk": "d1", "symbol": "A/USD:USD", "sens": 1, "pondere": 0.04, "sursa": "x"}], cot, limite_stop=LIM)
    P.decide(m, "w", T0 + H, [{"desk": "d2", "symbol": "A/USD:USD", "sens": -1, "pondere": 0.02, "sursa": "x"},
                              {"desk": "d3", "symbol": "B/USD:USD", "sens": 1, "pondere": 0.08, "sursa": "x"},
                              {"desk": "d4", "symbol": "B/USD:USD", "sens": 1, "pondere": 0.08, "sursa": "x"}], cot, limite_stop=LIM)
    st = {r[0]: (r[1], r[2]) for r in m.execute("SELECT desk, stare, cantitate FROM pm_propuneri WHERE decizie_id = ?", (f"w:{T0 + H}",))}
    ok(st["d2"][0] == "compensata", f"ideea opusă unei idei vii: „compensata” ({st['d2']})")
    qb = m.execute("SELECT cantitate FROM pm_pozitii WHERE cont = 'w' AND symbol = 'B/USD:USD'").fetchone()[0]
    ok(st["d3"][0] == st["d4"][0] == "redusa" and abs(st["d3"][1] + st["d4"][1] - qb) < 1e-5 and abs(qb * 50.0 - 1000.0) < 2.0,
       f"două idei pe B reduse la plafonul de 10%: părțile lor însumate = poziția, până la lotul minim ({st['d3'][1] + st['d4'][1]:.4f} = {qb:.4f})")
    m.close()
finally:
    import gc
    import shutil
    gc.collect()
    shutil.rmtree(d, ignore_errors=True)
print(f"test_cont_25: {n_ok} verificări trecute")
