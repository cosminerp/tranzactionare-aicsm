import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[CONT] rularea 26 — conturile pereche ale politicilor (mandatul 10 §3, mandatul 08 §4 = M5, mandatul 05 §3 / 07 §1 = M3 / U3).

Pe o bază sintetică cu adevăr cunoscut (deciziile politicilor scrise direct în `pol_decizii`):
  • contul unic: două decizii LONG pe aceeași piață și oră = O tranzacție economică (suma pe oportunități număra două);
    ideile opuse se compensează (nicio execuție); cohortele suprapuse = o singură poziție;
  • controlul multiplicării: campionul DUPLICAT (fiecare propunere de la doi agenți) dă aceeași expunere, același număr
    de tranzacții și același P&L; martorul fără identitatea informației (regula veche a CIO: ideile identice se adună)
    dublează expunerea — controlul pică acolo, cum trebuie;
  • positions.decide: propunerea cu aceeași `info` e scrisă „duplicat” și nu intră în țintă; fără `info`, nimic nu se schimbă;
  • fundingul: orele cu rata oficială = reconciliate; orele numai cu rata tickerului = NERECONCILIATE, izolate;
  • identitățile: capitalul final − capitalul inițial = Σ tranzacțiilor închise = Σ pe zile (la cent);
  • „fără informație”: aceleași momente și mărimi, sensul dintr-o monedă deterministă;
  • perechea campion / candidat: candidatul identic = 0 dezacorduri, diferența pe zi 0; un candidat CASH peste tot = 0 USD;
  • abținerile: CASH cu p_sus > 0,5 pe o piață care urcă = câștig ratat (contrafactual, la mărimea minimă);
  • pas(): un rând pe oră nouă de cotații (a doua oară nimic), citit de positions.sumar (/api/firma).
Pică pe codul vechi (modulul `contabilitate_pereche` și `positions.unice` lipsesc)."""
import json
import os
import sqlite3
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sys.path.insert(0, ROOT)

H = 3_600_000
ZI = 24 * H
T0 = 1_796_000_400_000 - (1_796_000_400_000 % ZI)        # începutul unei zile UTC
n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        _sys.exit(1)
    n_ok += 1
    print("ok:", m)


def pret(sym, t):
    """A urcă 0,2% pe oră; B coboară 0,1% pe oră; C stă pe loc."""
    k = (t - T0) // H
    return {"A/USD:USD": 100.0 * (1.002 ** k), "B/USD:USD": 50.0 * (0.999 ** k), "C/USD:USD": 20.0}[sym]


def baza(path):
    from pariuai.company import invatare
    con = sqlite3.connect(path)
    con.executescript(invatare.SCHEMA)
    con.executescript("""
    CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE st_funding_oficial (symbol TEXT, ts INTEGER, absolut REAL, relativ REAL, PRIMARY KEY (symbol, ts)) WITHOUT ROWID;
    """)
    rows, sp, fu, of = [], [], [], []
    for s in ("A/USD:USD", "B/USD:USD", "C/USD:USD"):
        for k in range(0, 72):
            t = T0 + k * H
            o, c = pret(s, t), pret(s, t + H)
            rows.append((s, t, o, max(o, c), min(o, c), c, 1.0))
            sp.append((s, t, o * 0.9995, o * 1.0005, 0.001))
            fu.append((s, t, 0.0001))                               # 1 pb pe oră, plătit de LONG
            if s == "A/USD:USD" and k < 30:                          # oficial numai pentru A în primele 30 de ore
                of.append((s, t, 0.0001 * o, 0.0001))
    con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    con.executemany("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", sp)
    con.executemany("INSERT INTO funding VALUES (?,?,?)", fu)
    con.executemany("INSERT INTO st_funding_oficial VALUES (?,?,?,?)", of)
    con.execute("INSERT INTO pol_versiuni (pol_id, rol, creat_la) VALUES ('pol-0', 'campion', ?)", (T0,))
    con.commit()
    return con


def decizie(con, pol, cheie, sym, ts_bara, tinta, marime, p_sus=0.6, veto=None, prov="replay"):
    con.execute("INSERT INTO pol_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pol, cheie, sym, 3, ts_bara, ts_bara + H, prov, 0.6, p_sus, 50.0, 20.0, 10.0, tinta, marime, veto, "{}", ts_bara + H, 0))


d = tempfile.mkdtemp()
try:
    from pariuai import contabilitate_pereche as CP
    from pariuai.company import positions as P
    p = os.path.join(d, "m.db")
    con = baza(p)
    LIM = {"stop_zilnic_pct": 3.0, "stop_total_pct": 10.0, "versiune": "test", "surse": {}, "sursa_citire": "test"}
    # 1) două evenimente, aceeași piață, aceeași oră, același sens: o tranzacție economică
    tb1 = T0 + 2 * H
    decizie(con, "pol-0", "e1", "A/USD:USD", tb1, "LONG", 400.0)
    decizie(con, "pol-0", "e2", "A/USD:USD", tb1, "LONG", 400.0)
    # 2) idei opuse pe B, aceeași oră: se compensează
    tb2 = T0 + 10 * H
    decizie(con, "pol-0", "e3", "B/USD:USD", tb2, "LONG", 300.0)
    decizie(con, "pol-0", "e4", "B/USD:USD", tb2, "SHORT", 300.0)
    # 3) cohorte suprapuse pe A (în fereastra fără funding oficial): o singură poziție, o tranzacție
    tb3 = T0 + 40 * H
    decizie(con, "pol-0", "e5", "A/USD:USD", tb3, "LONG", 300.0)
    decizie(con, "pol-0", "e6", "A/USD:USD", tb3 + H, "LONG", 300.0)
    # 4) abțineri: A urcă — CASH cu p_sus 0,7 = câștig ratat; CASH cu p_sus 0,3 = pierdere evitată
    decizie(con, "pol-0", "e7", "A/USD:USD", T0 + 20 * H, "CASH", 0.0, p_sus=0.7)
    decizie(con, "pol-0", "e8", "A/USD:USD", T0 + 21 * H, "CASH", 0.0, p_sus=0.3, veto="CRO: test")
    con.commit()

    r = CP.raport(con, acum_ms=T0 + 70 * H, lim_stop=LIM, ferestre={"replay": 5, "shadow_prospectiv": 5})
    b = r["provenienta"]["replay"]
    c = b["conturi"]["campion"]
    ok(b["decizii"] == 8 and b["decizii_lsh"] == 6, f"8 decizii ale campionului, 6 LONG / SHORT ({b['decizii']}, {b['decizii_lsh']})")
    ok(c["tranzactii"]["economice"] == 2 and c["tranzactii"]["inchise"] == 2,
       f"contul unic: 6 decizii L/S → 2 tranzacții economice închise (A la bara 2, A la barele 40–41); B s-a compensat ({c['tranzactii']})")
    ok(c["propuneri"].get("compensata", 0) == 2, f"ideile opuse pe B: 2 propuneri „compensata”, nicio execuție pe B ({c['propuneri']})")
    ex_b = c["costuri"]["executii"]
    ok(ex_b == 6, f"execuțiile contului: 2 pe prima tranzacție (intrare, ieșire) + 4 pe cohortele suprapuse (intrare, adăugare, "
                  f"ieșirea primei tranșe, închidere) = 6, tot 2 tranzacții economice ({ex_b})")
    pt = b["punte"]
    ok(pt["decizii_lsh"] == 6 and pt["grupuri_instrument_ora_sens"] == 5 and pt["decizii_in_grupuri_multiple"] == 2,
       f"puntea: 6 decizii L/S în 5 grupuri (instrument, oră, sens), 2 decizii în același grup ({pt})")

    cm = b["control_multiplicare"]
    ok(cm["trece"] and cm["dublura"] == cm["campion"],
       f"M5: campionul duplicat dă aceeași expunere, același număr de tranzacții și același P&L ({cm['campion']} = {cm['dublura']})")
    f0 = cm["fara_identitatea_informatiei"]
    ok(not f0["trece"] and f0["expunere_max_usd"] > cm["campion"]["expunere_max_usd"] + 100,
       f"martorul fără identitatea informației (CIO aduna ideile identice): expunerea {cm['campion']['expunere_max_usd']} → {f0['expunere_max_usd']} USD "
       f"(oprită doar de plafonul de 10%) — controlul pică acolo")
    dub = b["conturi"]["dublura"]["propuneri"].get("duplicat", 0)
    ok(dub == 6, f"positions.decide: cele 6 propuneri dublate sunt scrise „duplicat” și nu intră în țintă ({dub})")

    # identitățile la cent
    s_zile = round(sum(v for v in c["pe_zi"].values() if v is not None), 2)
    ok(abs(s_zile - c["net_usd"]) <= 0.011, f"Σ pe zile = P&L net al contului ({s_zile} = {c['net_usd']})")
    ok(c["scadere_max_usd"] <= 0, f"scăderea maximă marcată la piață, din capitalul orar ({c['scadere_max_usd']})")
    fn = c["finantare"]
    ok(fn["ore_reconciliate"] > 0 and fn["ore_nereconciliate"] > 0 and abs(fn["reconciliata_usd"] + fn["nereconciliata_usd"] - fn["total_usd"]) < 0.011,
       f"fundingul: {fn['ore_reconciliate']} ore oficiale + {fn['ore_nereconciliate']} ore numai pe ticker, izolate ({fn})")
    ok(abs(c["net_fara_finantare_nereconciliata_usd"] - (c["net_usd"] - fn["nereconciliata_usd"])) < 0.011,
       "P&L-ul net fără finanțarea nereconciliată e afișat separat")

    # reconcilierea tranzacțiilor cu capitalul, pe o rulare separată
    m = CP.memorie(con, ["A/USD:USD", "B/USD:USD"], T0, T0 + 71 * H)
    dA = CP.decizii(con, "pol-0", "replay")
    bare = sorted(set(CP._bare(m, T0 + 3 * H, T0 + 71 * H)))
    CP.ruleaza(m, "x", CP.propuneri(dA), bare, LIM)
    tr = CP.tranzactii(m, "x")
    cap = m.execute("SELECT capital FROM pm_marcaje WHERE cont = 'x' ORDER BY ts DESC LIMIT 1").fetchone()[0]
    ok(all(t.get("inchis") for t in tr) and abs(sum(t["net"] for t in tr) - (cap - P.CAPITAL)) < 0.01,
       f"Σ net al tranzacțiilor economice = capitalul final − 10.000 ({sum(t['net'] for t in tr):.4f} = {cap - P.CAPITAL:.4f})")
    m.close()

    fi = b["informatie"]
    ok(b["conturi"]["fara_informatie"]["propuneri"] and fi["fara_informatie_usd"] is not None and fi["valoarea_informatiei_usd"] is not None,
       f"„fără informație”: aceleași momente și mărimi, sensul din monedă ({fi['cu_informatie_usd']} vs {fi['fara_informatie_usd']} USD)")
    ok(CP.moneda("e1", "A/USD:USD") == CP.moneda("e1", "A/USD:USD") and {CP.moneda(f"k{i}", "X") for i in range(20)} == {1, -1},
       "moneda e deterministă și dă ambele sensuri")

    ab = b["abtineri"]
    ok(ab["toate"]["evaluate"] == 2 and ab["fara_avantaj"]["castiguri_ratate"] == 1 and ab["cu_veto"]["pierderi_evitate"] == 1,
       f"abținerile: CASH cu p_sus 0,7 pe A care urcă = câștig ratat; cu p_sus 0,3 și veto = pierdere evitată ({ab['toate']})")
    ok(b["pereche"]["oportunitati_comune"] == 0, "fără candidat: perechea spune că nu are încă decizii")

    # candidatul identic, apoi candidatul CASH peste tot
    con.execute("INSERT INTO pol_versiuni (pol_id, rol, creat_la) VALUES ('pol-1', 'candidat', ?)", (T0,))
    con.execute("INSERT INTO pol_decizii SELECT 'pol-1', cheie, symbol, h, ts_bara, emis_la, provenienta, p_miscare, p_sus, prag_pb, cost_pb, avantaj_pb, "
                "tinta, marime, veto, stiut, ts_intrare, estimare FROM pol_decizii WHERE pol_id = 'pol-0'")
    con.commit()
    r2 = CP.raport(con, acum_ms=T0 + 70 * H, lim_stop=LIM, ferestre={"replay": 5})
    pe = r2["provenienta"]["replay"]["pereche"]
    ok(pe["oportunitati_comune"] == 8 and pe["dezacorduri"] == 0 and all(abs(v or 0) < 1e-9 for v in pe["diferenta"]["diferenta_pe_zi_usd"].values()),
       f"candidatul identic: 8 oportunități comune, 0 dezacorduri, diferența pe zi 0 ({pe['diferenta']['medie_usd']})")
    con.execute("UPDATE pol_decizii SET tinta = 'CASH', marime = 0 WHERE pol_id = 'pol-1'")
    con.commit()
    r3 = CP.raport(con, acum_ms=T0 + 70 * H, lim_stop=LIM, ferestre={"replay": 5})
    b3 = r3["provenienta"]["replay"]
    pe = b3["pereche"]
    ok(pe["dezacorduri"] == 6 and b3["conturi"]["candidat"]["net_usd"] == 0.0
       and abs(sum(v or 0 for v in pe["diferenta"]["diferenta_pe_zi_usd"].values()) + b3["conturi"]["campion_comune"]["net_usd"]) < 0.011,
       f"candidatul CASH: 6 dezacorduri, contul lui 0 USD, Σ diferenței pe zi = −campionul ({b3['conturi']['campion_comune']['net_usd']})")

    # positions.decide direct: aceeași info de două ori → o singură idee; fără info → regula veche (se adună)
    m = sqlite3.connect(":memory:")
    P.migreaza(m)
    cot = {"A/USD:USD": (99.95, 100.05, T0)}
    pr = [{"desk": "d1", "symbol": "A/USD:USD", "sens": 1, "pondere": 0.05, "sursa": "pol", "info": "e1|A"},
          {"desk": "d2", "symbol": "A/USD:USD", "sens": 1, "pondere": 0.05, "sursa": "pol", "info": "e1|A"}]
    r1 = P.decide(m, "u", T0, pr, cot, limite_stop=LIM)
    q1 = m.execute("SELECT cantitate FROM pm_pozitii WHERE cont = 'u'").fetchone()[0]
    st = dict(m.execute("SELECT stare, COUNT(*) FROM pm_propuneri GROUP BY 1").fetchall())
    ok(abs(q1 * 100.0 - 500.0) < 1.0 and st.get("duplicat") == 1, f"aceeași informație de la doi agenți: o idee de 5% (q = {q1:.4f}), una „duplicat” ({st})")
    P.decide(m, "u", T0 + H, [dict(pr[0], desk="d3")], cot, limite_stop=LIM)
    q2 = m.execute("SELECT cantitate FROM pm_pozitii WHERE cont = 'u'").fetchone()[0]
    ok(abs(q2 - q1) < 1e-9, "aceeași informație re-propusă la bara următoare (idee încă vie): poziția nu crește")
    P.decide(m, "v", T0, [{k: x for k, x in q.items() if k != "info"} for q in pr], cot, limite_stop=LIM)
    q3 = m.execute("SELECT cantitate FROM pm_pozitii WHERE cont = 'v'").fetchone()[0]
    ok(abs(q3 * 100.0 - 1000.0) < 2.0, f"fără `info` (fluxul de acum al firmei): neschimbat, ideile identice se adună (q = {q3:.4f})")
    ok(m.execute("SELECT COUNT(*) FROM pm_propuneri WHERE sursa = 'pol#e1|A'").fetchone()[0] == 3 and
       m.execute("SELECT COUNT(*) FROM pm_propuneri WHERE sursa = 'pol'").fetchone()[0] == 2, "sursa scrisă poartă identitatea informației numai când există")
    m.close()

    # pas(): un rând pe oră nouă de cotații; positions.sumar îl citește
    con.executescript(P.SCHEMA)
    con.execute("INSERT INTO pm_marcaje VALUES ('firma:candidat', ?, 10000, 10000, 0, 0, 0, 'ok', '{}')", (T0,))
    con.commit()
    import pariuai.contabilitate_stop_firma as SF
    vechi = SF.limite
    SF.limite = lambda *a, **k: LIM
    try:
        r4 = CP.pas(con, T0 + 70 * H, T0 + 70 * H)
        r5 = CP.pas(con, T0 + 70 * H, T0 + 70 * H)
    finally:
        SF.limite = vechi
    ok(r4 is not None and r5 is None and con.execute("SELECT COUNT(*) FROM cont_pereche").fetchone()[0] == 1,
       "pas(): un rând în cont_pereche pe ora nouă de cotații; a doua oară nimic")
    con.close()
    sm = P.sumar(p, acum_ms=T0 + 70 * H)
    ok(isinstance(sm.get("conturi_pereche"), dict) and sm["conturi_pereche"].get("versiune") == CP.VERSIUNE,
       "positions.sumar (/api/firma) arată ultimul raport al conturilor pereche")
    ok("trece" in CP.text_scurt(sm["conturi_pereche"]), f"textul scurt: {CP.text_scurt(sm['conturi_pereche'])}")
finally:
    import gc
    import shutil
    gc.collect()
    shutil.rmtree(d, ignore_errors=True)
print(f"test_cont_24: {n_ok} verificări trecute")
