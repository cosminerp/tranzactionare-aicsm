import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[CONT] rularea 28 — cascada U3 / M3 („cât din avantajul brut rămâne după cost și întârziere”) fără amestecul cu stopul
contului; abținerile pe un capital fără stop; costul întârzierii pe tranzacții distincte. `contabilitate_pereche` → `pereche-3`.

Ce s-a văzut pe stație (primul rând `pereche-2`, cotația 11.12 15:00 UTC): contul campionului la T avea 285 de tranzacții,
cel întârziat (T + 1 bară) numai 144 — atinsese stopul total al contului în a 4-a zi și n-a mai deschis nimic; „costul
întârzierii” (−507 USD) amesteca întârzierea cu stopul. Aici, pe o bază sintetică cu adevăr cunoscut:
  • piețele A1..A4 sar +10% în prima oră după T și cad apoi la −1%: LONG-ul de 1.000 USD intrat la T pierde 1%, cel intrat
    la T + 1 bară pierde 10% → 4 × −100 = −400 USD (−4% din zi) → contul întârziat atinge stopul zilnic de 3%;
  • mai târziu, aceeași zi, piața J sare +10% în prima oră după T: LONG de 1.000 USD la T câștigă ~+100 USD, la T + 1 bară ~0;
  • codul vechi: contul întârziat CU stop nu mai deschide J (4 tranzacții față de 5) — cascada compară conturi diferite;
  • codul nou: cascada pe aceleași propuneri fără stop (5 = 5 tranzacții), stopul raportat separat: „ar fi fost atins” la
    bara la care contul cu stop l-a atins (drumuri identice până atunci) și câte creșteri a blocat contul cu stop;
  • campionul care NU atinge stopul: măsurătoarea fără stop e același cont (nu se mai rulează); cu un stop strâmt (0,3%)
    campionul e blocat → contul fără stop se rulează separat, iar efectul stopului = net cu stop − net fără stop;
  • costul întârzierii pe tranzacții distincte (fără portofoliu): brut la T (4 × −100 + 1.000) / 5 = +120 pb, la T + 1 bară
    (4 × −1.000 + 0) / 5 = −800 pb, costul −920 pb;
  • identitățile: brut − comision − spread + finanțare = net (la cent) pe fiecare cont nou.
Pică pe codul vechi (`pereche-2`: `stop_info` lipsește)."""
import os
import sqlite3
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sys.path.insert(0, ROOT)

H = 3_600_000
ZI = 24 * H
T0 = 1_796_000_400_000 - (1_796_000_400_000 % ZI)
NB = 40
A = ("A1/USD:USD", "A2/USD:USD", "A3/USD:USD", "A4/USD:USD")
n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        _sys.exit(1)
    n_ok += 1
    print("ok:", m)


def pret(sym, k):
    if sym in A:                       # T = bara 10: 100; prima oră după T: 110; apoi 99
        return 100.0 if k <= 10 else (110.0 if k == 11 else 99.0)
    if sym == "J/USD:USD":             # T = bara 17: 100; după prima oră: 110
        return 100.0 if k <= 17 else 110.0
    return 50.0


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
    for s in A + ("J/USD:USD", "K/USD:USD"):
        for k in range(NB):
            t = T0 + k * H
            o, c = pret(s, k), pret(s, k + 1)
            con.execute("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", (s, t, o, max(o, c), min(o, c), c, 1.0))
            con.execute("INSERT OR REPLACE INTO spread_istoric VALUES (?,?,?,?,?)", (s, t, o * 0.9995, o * 1.0005, 0.001))
            con.execute("INSERT OR REPLACE INTO funding VALUES (?,?,?)", (s, t, 0.0))
    con.execute("INSERT INTO pol_versiuni (pol_id, rol, creat_la) VALUES ('pol-0', 'campion', ?)", (T0,))
    con.commit()
    return con


def decizie(con, pol, cheie, sym, ts_bara, tinta, marime, p_sus=0.6, prov="replay", h=3):
    con.execute("INSERT INTO pol_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pol, cheie, sym, h, ts_bara, ts_bara + H, prov, 0.6, p_sus, 50.0, 20.0, 10.0, tinta, marime, None, "{}", ts_bara + H, 0))


LIM = {"stop_zilnic_pct": 3.0, "stop_total_pct": 10.0, "versiune": "test", "surse": {}, "sursa_citire": "test"}
d = tempfile.mkdtemp()
con = None
try:
    from pariuai import contabilitate_pereche as CP
    ok(CP.VERSIUNE in ("pereche-3", "pereche-4") and callable(getattr(CP, "stop_info", None)) and callable(getattr(CP, "intarziere_distincte", None)),
       f"modulul are stopul raportat separat și întârzierea pe tranzacții distincte ({CP.VERSIUNE})")
    con = baza(os.path.join(d, "m.db"))
    for i, s in enumerate(A):                                   # T = bara 10
        decizie(con, "pol-0", f"a{i}", s, T0 + 9 * H, "LONG", 1000.0)
    decizie(con, "pol-0", "j1", "J/USD:USD", T0 + 16 * H, "LONG", 1000.0)   # T = bara 17, aceeași zi
    decizie(con, "pol-0", "k1", "K/USD:USD", T0 + 20 * H, "CASH", 0.0, p_sus=0.7)
    con.commit()
    dA = CP.decizii(con, "pol-0", "replay")

    # martorul regulii vechi: contul întârziat CU stop (cum îl rula pereche-2)
    pAi = CP.propuneri(dA, intarziere_bare=1)
    m = CP.memorie(con, sorted(set(dA["symbol"])), T0, T0 + (NB - 1) * H)
    bare_i = sorted(set(CP._bare(m, T0, T0 + (NB - 1) * H)) | set(pAi))
    CP.ruleaza(m, "vechi_cu_stop", pAi, bare_i, LIM)
    vechi = CP.socoteala(m, "vechi_cu_stop", len(dA))
    st_v = CP.stop_info(m, "vechi_cu_stop", LIM, aplicat=True)
    ok(vechi["tranzactii"]["economice"] == 4 and st_v["cresteri_blocate"] >= 1 and st_v["tip"] == "zi",
       f"regula veche: contul întârziat CU stop atinge stopul zilnic și nu mai deschide J — 4 tranzacții, {st_v['cresteri_blocate']} creșteri blocate")
    m.close()

    r = CP.raport(con, acum_ms=T0 + (NB - 1) * H, lim_stop=LIM, ferestre={"replay": 3})
    b = r["provenienta"]["replay"]
    cs, ct = b["cascada"], b["conturi"]
    a = cs["cu_informatie"]
    ok(a["tranzactii_T"] == a["tranzactii_T1"] == 5,
       f"cascada pe aceleași propuneri fără stop: {a['tranzactii_T']} tranzacții la T = {a['tranzactii_T1']} la T + 1 bară (vechi: 5 față de 4)")
    ok(cs.get("masura") == "fara_stop" and ct["campion_intarziat"]["stop"]["aplicat"] is False,
       "contul întârziat al cascadei rulează fără stopul contului; stopul e raportat separat")
    sti = ct["campion_intarziat"]["stop"]
    ok(sti["prima_atingere_ts"] == st_v["prima_atingere_ts"] and sti["tip"] == "zi" and sti["pierdere_zi_min_pct"] <= -3.0,
       f"„ar fi fost atins” la aceeași bară ca la contul cu stop ({CP._ora(sti['prima_atingere_ts'])}, ziua {sti['pierdere_zi_min_pct']}%)")
    ok(a["brut_la_T_usd"] > 0 and a["brut_la_T1_usd"] < a["brut_la_T_usd"] - 300.0 and a["verdict"] == "avantajul brut NU rămâne după cost și întârziere",
       f"brut la T {a['brut_la_T_usd']} → la T + 1 bară {a['brut_la_T1_usd']} USD: {a['verdict']}")
    st_c = ct["campion"]["stop"]
    ok(st_c["aplicat"] is True and st_c["cresteri_blocate"] == 0 and st_c["prima_atingere_ts"] is None,
       f"campionul la T nu atinge stopul (ziua min {st_c['pierdere_zi_min_pct']}%), 0 creșteri blocate")
    ok(ct["campion_fara_stop"].get("identic_cu") == "campion" and ct["campion_fara_stop"]["net_usd"] == ct["campion"]["net_usd"]
       and cs["efectul_stopului"]["campion"]["efectul_stopului_usd"] == 0.0 and cs["efectul_stopului"]["campion"]["acelasi_cont"] is True,
       "fără nicio creștere blocată, măsurătoarea fără stop e același cont (nu se rulează a doua oară); efectul stopului 0,00")
    for nume in ("campion", "campion_fara_stop", "campion_intarziat", "fara_informatie", "fara_informatie_intarziat"):
        c = ct[nume]
        s = c["brut_mijloc_usd"] - c["costuri"]["comision_usd"] - c["costuri"]["spread_traversat_usd"] + c["finantare"]["total_usd"]
        ok(abs(s - c["net_usd"]) <= 0.011, f"identitatea pe „{nume}”: brut − comision − spread + finanțare = net ({s:.2f} = {c['net_usd']})")

    di = cs["distincte"]
    ok(di["tranzactii"] == 5 and abs(di["brut_la_T_pb"] - 120.0) < 0.5 and abs(di["brut_la_T1_pb"] + 800.0) < 0.5
       and abs(di["cost_intarziere_pb"] + 920.0) < 0.5,
       f"pe tranzacții distincte: brut la T {di['brut_la_T_pb']} pb, la T + 1 bară {di['brut_la_T1_pb']} pb, costul întârzierii {di['cost_intarziere_pb']} pb")
    ok(di["verdict"] == "avantajul brut NU rămâne după cost și întârziere" and di["net_la_T1_pb"] < 0,
       f"verdictul pe tranzacții distincte: {di['verdict']} (net la T + 1 bară {di['net_la_T1_pb']} pb)")

    cu = b["abtineri"]["cont_unic"]
    ok(isinstance(cu.get("stop"), dict) and cu["stop"]["aplicat"] is False and "FĂRĂ stopul" in cu["nota"],
       "contul unic al abținerilor rulează fără stop; «stop» spune când l-ar fi oprit")

    # stop strâmt (0,3% pe zi): campionul e blocat → contul fără stop se rulează separat, efectul stopului e scris
    LIM2 = dict(LIM, stop_zilnic_pct=0.3)
    r2 = CP.raport(con, acum_ms=T0 + (NB - 1) * H, lim_stop=LIM2, ferestre={"replay": 3})
    b2 = r2["provenienta"]["replay"]
    c2, f2 = b2["conturi"]["campion"], b2["conturi"]["campion_fara_stop"]
    e2 = b2["cascada"]["efectul_stopului"]["campion"]
    ok(c2["stop"]["cresteri_blocate"] >= 1 and "identic_cu" not in f2 and f2["tranzactii"]["economice"] > c2["tranzactii"]["economice"],
       f"stop 0,3%: campionul blocat ({c2['stop']['cresteri_blocate']} creșteri), contul fără stop rulat separat "
       f"({f2['tranzactii']['economice']} față de {c2['tranzactii']['economice']} tranzacții)")
    ok(e2["efectul_stopului_usd"] == round(c2["net_usd"] - f2["net_usd"], 2) and e2["acelasi_cont"] is False,
       f"efectul stopului = net cu stop − net fără stop ({c2['net_usd']} − {f2['net_usd']} = {e2['efectul_stopului_usd']} USD)")
    ok(b2["cascada"]["cu_informatie"]["tranzactii_T"] == b2["cascada"]["cu_informatie"]["tranzactii_T1"],
       "cu stopul strâmt, cascada compară tot aceleași propuneri (fără stop la T și la T + 1 bară)")
    ok("fără stop" in CP.text_scurt(r) and "stopul contului: prima atingere" in CP.text_scurt(r2),
       f"textul scurt: {CP.text_scurt(r2)}")
finally:
    import gc
    import shutil
    try:
        if con is not None:
            con.close()
    except Exception:
        pass
    gc.collect()
    shutil.rmtree(d, ignore_errors=True)
print(f"test_cont_26: {n_ok} verificări trecute")
