import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[CONT] rularea 29 — U3 / M3 pe emisiile prospective + reparația duratei r28. `contabilitate_pereche` → `pereche-4`.

Ce s-a văzut pe stație (rândul `pereche-3`, cotația 11.12 18:00 UTC):
  • în emisia prospectivă `ts_intrare` e deja prima cotație executabilă DUPĂ emitere (bara 19:00 UTC, emisă la 20:05, intrarea
    la 21:00 = T + o bară: cotațiile sunt orare). `pereche-3` muta și intrarea reală cu o bară, deci în prospectiv „la T” era
    T + 1 și „la T + 1 bară” era T + 2 — costul întârzierii măsura altă bară decât cea cerută de 05 §3;
  • durata rândului: 84,2 s (35–41 s `pereche-2`, 21 s `pereche-1`); 93% din calcul e reluarea de 7 zile, recalculată în fiecare
    oră deși e numai reper.
Adevăr cunoscut aici: piața J sare +10% în prima oră după T (100 → 110), apoi stă. O decizie prospectivă LONG de 1.000 USD,
emisă la T + 5 minute, are prima cotație executabilă la T + o bară:
  • intrarea ideală la T câștigă ~+100 USD brut, intrarea la T + o bară ~0 → costul întârzierii ≈ −100 USD (−1.000 pb);
  • `pereche-3`: „la T” = T + 1 (~0) și „la T + 1” = T + 2 (~0) → „fără avantaj brut”, costul întârzierii ~0 (greșit);
  • în reluare (`ts_intrare` = T) nimic nu se schimbă: contul „la T” e chiar contul fără stop (nu se rulează a doua oară),
    contul întârziat e cel din `pereche-3` la cent;
  • `pas()`: blocul reluării e reluat până la 6 ore de cotații noi (durata 0), prospectivul se calculează în fiecare oră; la
    6 ore sau la un candidat nou reluarea se recalculează.
Pică pe codul vechi (prospectiv: brutul la T ~0 în loc de ~+100 USD)."""
import os
import sqlite3
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sys.path.insert(0, ROOT)

H = 3_600_000
ZI = 24 * H
T0 = 1_796_000_400_000 - (1_796_000_400_000 % ZI)
NB = 40
TB = T0 + 9 * H          # bara declanșatorului; T = închiderea ei = T0 + 10 H
n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        _sys.exit(1)
    n_ok += 1
    print("ok:", m)


def pret(sym, k):
    if sym == "J/USD:USD":             # bara 10 (de la T la T + 1 h): 100 → 110, apoi 110
        return 100.0 if k <= 10 else 110.0
    if sym == "R/USD:USD":             # reluarea: +2% în bara 3, apoi plat
        return 100.0 if k <= 3 else 102.0
    return 50.0


def adauga_ore(con, s, k0, k1):
    for k in range(k0, k1):
        t = T0 + k * H
        o, c = pret(s, k), pret(s, k + 1)
        con.execute("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", (s, t, o, max(o, c), min(o, c), c, 1.0))
        con.execute("INSERT OR REPLACE INTO spread_istoric VALUES (?,?,?,?,?)", (s, t, o * 0.9995, o * 1.0005, 0.001))
        con.execute("INSERT OR REPLACE INTO funding VALUES (?,?,?)", (s, t, 0.0))


SIMB = ("J/USD:USD", "K/USD:USD", "R/USD:USD")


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
    for s in SIMB:
        adauga_ore(con, s, 0, nb)
    con.execute("INSERT INTO pol_versiuni (pol_id, rol, creat_la) VALUES ('pol-0', 'campion', ?)", (T0,))
    con.commit()
    return con


def decizie(con, pol, cheie, sym, ts_bara, tinta, marime, prov="replay", h=3, emis_min=1, intrare_bare=0, p_sus=0.6):
    T = ts_bara + H
    con.execute("INSERT INTO pol_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pol, cheie, sym, h, ts_bara, T + emis_min * 60_000, prov, 0.6, p_sus, 50.0, 20.0, 10.0, tinta, marime, None, "{}",
                 T + intrare_bare * H, 0))


def populeaza(con):
    decizie(con, "pol-0", "p1", "J/USD:USD", TB, "LONG", 1000.0, prov="shadow_prospectiv", emis_min=5, intrare_bare=1)
    decizie(con, "pol-0", "p2", "K/USD:USD", TB, "CASH", 0.0, prov="shadow_prospectiv", emis_min=5, intrare_bare=1, p_sus=0.7)
    decizie(con, "pol-0", "r1", "R/USD:USD", T0 + 2 * H, "LONG", 500.0, prov="replay")
    decizie(con, "pol-0", "r2", "K/USD:USD", T0 + 4 * H, "SHORT", 500.0, prov="replay")
    con.commit()


LIM = {"stop_zilnic_pct": 3.0, "stop_total_pct": 10.0, "versiune": "test", "surse": {}, "sursa_citire": "test"}
d = tempfile.mkdtemp()
con = con2 = None
try:
    from pariuai import contabilitate_pereche as CP
    from pariuai.company import positions as P
    con = baza(os.path.join(d, "m.db"))
    populeaza(con)
    r = CP.raport(con, acum_ms=T0 + (NB - 1) * H, lim_stop=LIM)

    # 1) prospectiv: „la T” = intrarea ideală la T, „la T + 1 bară” = prima cotație executabilă (T + o bară)
    b = r["provenienta"]["shadow_prospectiv"]
    a = b["cascada"]["cu_informatie"]
    ok(95.0 <= (a.get("brut_la_T_usd") or 0.0) <= 101.0,
       f"prospectiv: brutul cu intrarea ideală la T ≈ +100 USD (saltul de 10% al pieței J): {a.get('brut_la_T_usd')} (pereche-3: ~0)")
    ok(abs(a["brut_la_T1_usd"]) <= 1.0 and a["cost_intarziere_usd"] <= -95.0,
       f"prospectiv: la T + 1 bară brut {a['brut_la_T1_usd']} USD, costul întârzierii {a['cost_intarziere_usd']} USD")
    ok(a["verdict"] == "avantajul brut NU rămâne după cost și întârziere" and a["tranzactii_T"] == a["tranzactii_T1"] == 1,
       f"prospectiv: {a['verdict']} ({a['tranzactii_T']} = {a['tranzactii_T1']} tranzacții)")
    ct = b["conturi"]
    ok("identic_cu" not in ct["campion_la_T"] and ct["campion_la_T"]["stop"]["aplicat"] is False,
       "prospectiv: contul „la T” se rulează separat (intrarea reală e la T + o bară), fără stopul contului")
    ok(ct["campion_intarziat"].get("identic_cu") is None and abs(ct["campion"]["brut_mijloc_usd"] - ct["campion_intarziat"]["brut_mijloc_usd"]) <= 1.0,
       f"prospectiv: contul real (prima cotație executabilă) și cel „la T + 1 bară” au același brut ({ct['campion']['brut_mijloc_usd']} / "
       f"{ct['campion_intarziat']['brut_mijloc_usd']}) — nu mai e T + 2")
    for nume in ("campion_la_T", "campion_intarziat", "fara_informatie_la_T", "fara_informatie_intarziat"):
        c = ct[nume]
        s = c["brut_mijloc_usd"] - c["costuri"]["comision_usd"] - c["costuri"]["spread_traversat_usd"] + c["finantare"]["total_usd"]
        ok(abs(s - c["net_usd"]) <= 0.011, f"identitatea pe „{nume}”: brut − comision − spread + finanțare = net ({s:.2f} = {c['net_usd']})")
    di = b["cascada"]["distincte"]
    ok(di["tranzactii"] == 1 and abs(di["brut_la_T_pb"] - 1000.0) < 0.5 and abs(di["brut_la_T1_pb"]) < 0.5
       and abs(di["cost_intarziere_pb"] + 1000.0) < 0.5 and di["intarziere_medie_bare"] == 1.0,
       f"prospectiv, tranzacții distincte: brut la T {di['brut_la_T_pb']} pb → la T + 1 bară {di['brut_la_T1_pb']} pb, "
       f"costul întârzierii {di['cost_intarziere_pb']} pb")
    ex = b["executie"]
    ok(ex["intrare_dupa_T"] == 1 and ex["emis_dupa_T_min"]["mediana"] == 5.0 and ex["intrare_dupa_T_bare"]["mediana"] == 1.0,
       f"execuția: emisă la T + {ex['emis_dupa_T_min']['mediana']} min, intrarea la T + {ex['intrare_dupa_T_bare']['mediana']} bară")

    # 2) nematur: înainte de ieșirea la T + 1 + h, distincte spune câte așteaptă și când se maturizează prima
    dP = CP.decizii(con, "pol-0", "shadow_prospectiv")
    nm = CP.intarziere_distincte(con, dP, T0 + 12 * H)
    ok(nm["decizii"] == 0 and nm["nemature"]["decizii"] == 1 and nm["nemature"]["prima_matura_la"] == TB + H + H + 3 * H and nm.get("mesaj"),
       f"nimic matur la T + 2 bare: {nm['nemature']} — „{nm.get('mesaj')}”")

    # 3) reluarea nu se schimbă: „la T” = contul fără stop (nerulat a doua oară), întârziatul = regula pereche-3 la cent
    br = r["provenienta"]["replay"]
    cr = br["conturi"]
    ok(cr["campion_la_T"].get("identic_cu") == "campion_fara_stop" and cr["fara_informatie_la_T"].get("identic_cu") == "fara_informatie_fara_stop",
       "reluarea: contul „la T” e chiar contul fără stop (intrarea reală e la T) — nu se rulează a doua oară")
    dR = CP.decizii(con, "pol-0", "replay")
    pv = CP.propuneri(dR, intarziere_bare=1)                       # regula pereche-3 (intrarea reală + 1 bară)
    pn = CP.propuneri(dR, intarziere_bare=1, intrare="T+k")
    ok(pv == pn, "reluarea: propunerile „la T + 1 bară” sunt identice cu regula pereche-3")
    ok(br["cascada"]["cu_informatie"]["net_la_T_usd"] == cr["campion_fara_stop"]["net_usd"]
       and br["cascada"]["cu_informatie"]["net_la_T1_usd"] == cr["campion_intarziat"]["net_usd"],
       "reluarea: cascada citește aceleași conturi ca înainte")
    ok(br["reluat"] is False and br["calculat_la_cotatia"] == T0 + (NB - 1) * H and isinstance(br.get("durata_ms"), int),
       f"blocul are ora calculului și durata ({br['durata_ms']} ms)")
    exr = br["executie"]                                           # r30: pe stație reluarea arăta „emisă la T + 8.344 min”
    ok(exr["intrare_dupa_T"] == 0 and exr["emis_dupa_T_min"]["mediana"] is None and exr["intrare_dupa_T_bare"]["mediana"] == 0.0,
       f"reluarea: întârzierea emiterii nu se raportează (decizia e scrisă după rezultat): {exr['emis_dupa_T_min']}")

    # 4) pas(): reluarea reluată până la 6 ore de cotații noi, prospectivul calculat în fiecare oră
    con2 = baza(os.path.join(d, "p.db"), nb=31)
    populeaza(con2)
    con2.executescript(P.SCHEMA)
    con2.commit()
    import pariuai.contabilitate_stop_firma as SF
    vechi = SF.limite
    SF.limite = lambda *a, **k: LIM
    rez = {}
    try:
        for k in range(31, 39):
            if k > 31:
                for s in SIMB:
                    adauga_ore(con2, s, k - 1, k)
                con2.commit()
            if k == 38:
                con2.execute("INSERT INTO pol_versiuni (pol_id, rol, creat_la) VALUES ('pol-1', 'candidat', ?)", (T0 + k * H,))
                con2.commit()
            rez[k] = CP.pas(con2, T0 + k * H, T0 + k * H + 60_000)
    finally:
        SF.limite = vechi
    rp = {k: v["provenienta"]["replay"] for k, v in rez.items()}
    sp = {k: v["provenienta"]["shadow_prospectiv"] for k, v in rez.items()}
    t31 = rp[31]["calculat_la_cotatia"]
    ok(rp[31]["reluat"] is False and all(rp[k]["reluat"] is True and rp[k]["calculat_la_cotatia"] == t31 and rp[k]["durata_ms"] == 0
                                         for k in range(32, 37)),
       "pas(): reluarea calculată la prima oră, reluată (cu ora ei, durata 0) în următoarele ore")
    ok(all(sp[k]["reluat"] is False and sp[k]["calculat_la_cotatia"] == sp[k]["pana_la_cotatia"] for k in range(31, 39))
       and len({sp[k]["calculat_la_cotatia"] for k in range(31, 39)}) == 8,
       "pas(): emisia prospectivă se calculează în fiecare oră (8 ore, 8 calcule)")
    ok(rp[37]["reluat"] is False and rp[37]["calculat_la_cotatia"] - t31 == 6 * H,
       "pas(): după 6 ore de cotații noi reluarea se recalculează")
    ok(rp[38]["reluat"] is False and rp[38]["calculat_la_cotatia"] - rp[37]["calculat_la_cotatia"] == H and rez[38]["candidat"] == "pol-1",
       "pas(): un candidat nou recalculează reluarea la ora următoare (fără să aștepte 6 ore)")
    ok("dublura" not in rp[33]["conturi"] and rp[33]["control_multiplicare"]["reluat"] is True,
       "blocul reluat păstrează controlul duplicării ca rezultat, fără conturile lui")
    n_rand = con2.execute("SELECT COUNT(*), MIN(versiune), MAX(versiune) FROM cont_pereche").fetchone()
    ok(n_rand == (8, "pereche-4", "pereche-4"), f"8 rânduri `pereche-4` în cont_pereche ({n_rand})")
finally:
    import gc
    import shutil
    for c_ in (con, con2):
        try:
            if c_ is not None:
                c_.close()
        except Exception:
            pass
    gc.collect()
    shutil.rmtree(d, ignore_errors=True)
print(f"test_cont_27: {n_ok} verificări trecute")
