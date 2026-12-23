"""[Mandat 30 h · H09, H10, H12] Fișele deciziilor: fără rezultat din viitor, refuz fără urmărire = efect necunoscut, filtre combinate,
căutare fără diacritice, bază veche, nule, birou lipsă, lanțul de dovezi pe ID-uri."""
import json, sqlite3, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai.company import fise_decizii as f  # noqa: E402
from pariuai.company import registry  # noqa: E402

H = 3_600_000
T = 1_798_000_000_000 // H * H
d = Path(tempfile.mkdtemp()); db = d / "m.db"; c = sqlite3.connect(db)
c.executescript("""
CREATE TABLE acad_roluri (analyst_id TEXT PRIMARY KEY, desk TEXT, rol TEXT, nume TEXT, tip TEXT, creat_la INTEGER);
CREATE TABLE acad_stare (analyst_id TEXT PRIMARY KEY, stare TEXT, blocaj TEXT, reincercare INTEGER, prima_prognoza INTEGER, ultima_prognoza INTEGER, ultimul_antrenament INTEGER, ultimul_rezultat INTEGER, ultima_eroare TEXT, n_prognoze INTEGER, influenta TEXT, actualizat_la INTEGER);
CREATE TABLE acad_prognoze (mediu TEXT, ts INTEGER, analyst_id TEXT, model TEXT, symbol TEXT, sens INTEGER, h INTEGER, desk TEXT, rol TEXT, tip TEXT, valoare REAL, aux REAL, ales INTEGER, scris_la INTEGER);
CREATE TABLE acad_scor (analyst_id TEXT, model TEXT, h INTEGER, ts INTEGER, valoare REAL, aux REAL, n_prognoze INTEGER, n_etichete INTEGER, stare TEXT, rev INTEGER, actualizat_la INTEGER);
CREATE TABLE acad_modele (analyst_id TEXT, model TEXT, h INTEGER, antrenat_ts INTEGER, n INTEGER, bare INTEGER, coef TEXT, scris_la INTEGER);
CREATE TABLE acad_decizii (ts INTEGER, desk TEXT, model TEXT, h INTEGER, decizie TEXT, pozitii TEXT, motive TEXT, surse TEXT, refuzat TEXT, cro TEXT, cro_motive TEXT, comparatie TEXT, emis_la INTEGER, provenienta TEXT, snapshot_id TEXT, net_pb REAL, net_pb_0 REAL, contrafactual_pb REAL, n_etichete INTEGER, stare TEXT, rev INTEGER, actualizat_la INTEGER, PRIMARY KEY (ts, desk, model, h));
CREATE TABLE acad_decizii_fara (ts INTEGER, desk TEXT, model TEXT, rol TEXT, schimbat INTEGER, decizie TEXT, pozitii TEXT, net_pb REAL);
CREATE TABLE m19_decizii (bara_ts INTEGER, simbol TEXT, ts INTEGER, e_long_pb REAL, e_short_pb REAL, e_long_rot REAL, e_short_rot REAL, eticheta TEXT, sens INTEGER, grup TEXT, ales INTEGER, motiv TEXT, versiune TEXT);
CREATE TABLE m15_intentii (cheie TEXT PRIMARY KEY, ts INTEGER, simbol TEXT, bara_ts INTEGER, sens INTEGER, cantitate REAL, risc_usd REAL, notional REAL, tip TEXT, stare TEXT, trade_id INTEGER, motiv TEXT, versiune TEXT);
CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER, entry REAL, stop REAL, target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT);
""")
for r in ("R01", "R04", "R09", "R10"):
    c.execute("INSERT INTO acad_roluri VALUES (?,?,?,?,?,?)", (f"C01-{r}", "C01", r, "n", "t", 0)); c.execute("INSERT INTO acad_stare (analyst_id, stare, ultima_prognoza) VALUES (?,?,?)", (f"C01-{r}", "emite", T))
for r, v in (("R01", 3.0), ("R04", 18.0), ("R09", .6)):
    c.execute("INSERT INTO acad_prognoze VALUES ('shadow',?,?,?,?,1,6,'C01',?,'idee',?,NULL,1,?)", (T, f"C01-{r}", "g1", "BTC/USD:USD", r, v, T + 60_000))
S = json.dumps({"folosite": {"R01": "g1", "R04": "g1", "R09": "g1"}, "lipsa": [], "voturi": {"R01": {"BTC/USD:USD": 1}}, "pstres": .2})
P = json.dumps([{"symbol": "BTC/USD:USD", "sens": 1, "voturi": 2, "p": .6, "cost": 18.0, "fund": .1, "w_cio": .1, "w_cro": .1}])
REF = json.dumps([{"symbol": "ETH/USD:USD", "sens": -1, "voturi": 2, "p": .4, "cost": 18.0, "fund": .1, "w_cio": .1}])
def dec(ts, desk, decizie, poz, ref, mot, stare, net, cf, act, cro="approved"):
    c.execute("INSERT INTO acad_decizii VALUES (?,?,'coord-ctl-1',6,?,?,?,?,?,?,'[]','{}',?,'shadow_prospectiv',?,?,?,?,0,?,1,?)", (ts, desk, decizie, poz, mot, S, ref, cro, ts + 120_000, f"{ts}:{desk}", net, net, cf, stare, act))
dec(T, "C01", "LONG BTC", P, "[]", "[]", "complete", 12.5, 0.0, T + 7 * H)
dec(T, "C02", "CASH", "[]", REF, '["SHORT ETH: 2 voturi, dar specialistul de sens dă 40% șansă de net pozitiv (< 50%) → CASH"]', "complete", 0.0, -8.0, T + 7 * H)
dec(T, "C03", "CASH", "[]", "[]", '["LONG: niciun instrument cu cel puțin 2 voturi"]', "complete", 0.0, 0.0, T + 7 * H)
dec(T + 6 * H, "C01", "LONG BTC", P, "[]", "[]", "pending", None, None, T + 6 * H)
dec(T + 5 * H, "C04", "CASH", None, None, None, "pending", None, None, None, None)                       # rând vechi, plin de nule
c.execute("INSERT INTO acad_scor VALUES ('C01-R01','g1',6,?,2.5,NULL,1,1,'complete',1,?)", (T, T + 7 * H)); c.execute("INSERT INTO acad_modele VALUES ('*-R01','g1',6,?,10,5,'{}',?)", (T + 8 * H, T + 8 * H))
c.execute("INSERT INTO acad_decizii_fara VALUES (?,'C01','coord-ctl-1','R09',1,'CASH','[]',0.0)", (T,))
for s, e, sens in (("SOL/USD:USD", -4.0, -1), ("ADA/USD:USD", 9.0, -1), ("XRP/USD:USD", None, 0)):
    c.execute("INSERT INTO m19_decizii VALUES (?,?,?,?,?,0,0,'estimat',?,'crypto',?,'bara','v1')", (T, s, T + H + 5000, -30.0 if e is not None else None, e, sens, int((e or 0) > 0)))
c.execute("INSERT INTO m19_decizii VALUES (?,'ADA/USD:USD',?,-30.0,4.0,0,0,'estimat',-1,'crypto',1,'bara','v1')", (T, T + H + 1000))   # estimare mai veche
c.execute("INSERT INTO m15_intentii VALUES (?,?,?,?,-1,1,7.5,100,'avantaj explicit','executat',7,'',' v1')", (f"ADA/USD:USD:{T}:-1", T + H + 6000, "ADA/USD:USD", T))
c.execute("INSERT INTO trades VALUES (7,'ADA/USD:USD','short',1,1,?,1,1,1,?,1,-3.25,'stop-loss','simulare','')", (T + H + 7000, T + 3 * H)); c.commit(); c.close()
A = T + 9 * H
n = 0
def ok(x, m):
    global n; n += 1; assert x, m
L = f.lista(db, "birou", 24, acum_ms=A)
ok(L["total"] == 5 and L["intrari"] == 2 and L["refuzuri"] == 3 and L["mature"] == 3, "totaluri")
ok(L["intrari"] + L["refuzuri"] == L["total"] == len(L["randuri"]), "totalurile vin din aceeași fotografie")
ok(f.lista(db, "birou", 24, sens="LONG", tip="intrare", maturitate="matur", birou="C01", acum_ms=A)["total"] == 1, "filtre combinate")
ok(f.lista(db, "birou", 24, motiv="specialistul de sens sub prag", acum_ms=A)["randuri"][0]["birou"] == "C02", "motivul refuzului")
ok(f.lista(db, "birou", 24, q="infrastructura", acum_ms=A)["total"] == 1 and f.fold("Știri ȘI Țări") == "stiri si tari", "căutare fără diacritice")
ok(f.lista(db, "birou", 24, acum_ms=T + H)["mature"] == 0, "privită din trecut, nicio decizie nu e matură")
ok(all(x["emis_la"] <= T + H for x in f.lista(db, "birou", 24, acum_ms=T + H)["randuri"]), "nicio decizie din viitor")
i = f"birou~{T}~C01~coord-ctl-1"; x = f.fisa(db, i, acum_ms=A); e = f.fisa(db, i, "emitere", A)
ok(x["rezultat"]["net"] == 12.5 and x["lant_complet"] and x["lectie"][0]["reantrenat_la"] == T + 8 * H, "fișa matură cu lanț complet")
ok(x["schimbat_de"][0]["rol"] == "R09" and x["schimbat_de"][0]["fara_el"] == "CASH", "rolul decisiv")
ok("12.5" not in json.dumps(e["rezultat"]) and e["rezultat"]["stare"] == "în așteptare" and not e["lectie"] and not any(v["stare"] == "prezentă" for v in e["lant"][-2:]), "la emitere nu se vede rezultatul")
ok(e["stiut"] == x["stiut"] and e["pro"] == x["pro"], "informațiile cunoscute sunt aceleași")
ok(f.fisa(db, f"birou~{T + 6 * H}~C01~coord-ctl-1", acum_ms=A)["rezultat"]["stare"] == "în așteptare", "fișa în așteptare")
r2 = f.fisa(db, f"birou~{T}~C02~coord-ctl-1", acum_ms=A); ok(r2["rezultat"]["contrafactual"] == -8.0 and "evitat" in r2["rezultat"]["explicatie"], "refuz urmărit")
ok(f.fisa(db, f"birou~{T}~C03~coord-ctl-1", acum_ms=A)["rezultat"]["stare"] == f.NECUNOSCUT, "refuz fără candidat = efect necunoscut")
ok(f.fisa(db, f"birou~{T + 5 * H}~C04~coord-ctl-1", acum_ms=A)["tip"] == "refuz", "rând plin de nule")
M = f.lista(db, "motor", 24, acum_ms=A); ok(M["total"] == 3 and M["intrari"] == 1, "motor")
m = {q["instrument"]: q for q in M["randuri"]}; ok(m["SOL"]["efect"] == f.NECUNOSCUT and m["SOL"]["motiv"] == "estimare netă ≤ 0" and m["XRP"]["motiv"] == "estimare indisponibilă", "motivele motorului")
ok(m["ADA"]["estimare_pb"] == 9.0, "estimarea arătată e ultima dinaintea intenției, nu una mai veche")
y = f.fisa(db, m["ADA"]["id"], acum_ms=A); ok(y["rezultat"]["net_usd"] == -3.25, "tranzacția închisă"); ok(f.fisa(db, m["ADA"]["id"], acum_ms=T + 2 * H)["rezultat"]["stare"] == "în așteptare", "înainte de ieșire rezultatul lipsește")
ok("-3.25" not in json.dumps(f.fisa(db, m["ADA"]["id"], "emitere", A), default=str), "motor: nimic din viitor")
R = f.relatii(db, 24, A); ok(len(R["birouri"]) == len(registry.BIROURI) and any(b.get("lipsa") for b in R["birouri"]), "birourile fără date apar ca lipsă")
z = {a["analist"]: a for a in R["analisti"]}; ok(z["C01-R09"]["decisiva"] == 1 and z["C01-R09"]["decisiva_id"] == i and z["C01-R10"]["consumata"] == 0 and z["C01-R10"]["observata"], "configurată / observată / consumată / decisivă")
gol = d / "vechi.db"; sqlite3.connect(gol).execute("CREATE TABLE a (b)"); ok(f.lista(gol, "birou", acum_ms=A)["total"] == 0 and f.relatii(gol, acum_ms=A)["pornita"] is False and f.lista(gol, "firma", acum_ms=A)["total"] == 0, "bază veche")
for rau in ("", "x~1", "birou~a~b~c", "motor~X~1~2", None): ok("eroare" in f.fisa(db, rau, acum_ms=A), f"id greșit {rau}")
from pariuai import citire_separata as cs  # noqa: E402
x1 = cs.cere("lista", db, "birou", 24, "", "", "", "", "", "", "", "", 0, 50, A); ok(x1 == json.loads(json.dumps(L)), "procesul separat dă același rezultat")
t0 = time.time(); ok(cs.cere("lista", db, "birou", 24, "", "", "", "", "", "", "", "", 0, 50, A) is x1 and time.time() - t0 < .05, "a doua cerere vine din memorie")
ok(cs.cere("relatii", db, 24, A)["totaluri"] == R["totaluri"], "relațiile din procesul separat")
try: cs.cere("lista", db, "birou", "x"); ok(False, "eroarea din copil trebuia să ajungă la pagină")
except RuntimeError as ex: ok("eșuat" in str(ex), "eroarea din copil ajunge la pagină")
print(f"OK {n} verificări ale fișelor de decizie")
