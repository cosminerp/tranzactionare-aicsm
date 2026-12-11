import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 24 — M6 (mandatele 07 §5 și 08 §5): traseul unei știri reale și arborele generațiilor, numai citire.

Pe registre sintetice cu schema reală (`company/generatia.py`, `company/urmeaza.py`, `company/orchestration.py`, `store.py`):
- traseul: reușita (rândul matur cu cea mai mare probabilitate dintre cele mișcate) și contraexemplul (cea mai mare
  probabilitate dintre cele nemișcate) se aleg singure; ora publicării / recepției / emiterii; aceeași poveste (2 articole
  din 2 surse) și povestea contradictorie ținută separat („nu aprobă”); faptul extras (decizie: aprobă); cui a fost
  distribuită (G1-STI, biroul C01, „Cine urmează?”, Qwen indisponibil); biroul la bara recepției (2 idei, poziție);
  primul șoc în 6 h; termenul; Brier pe h 3 față de R2 calculat de mână; controlul DB = API 8/8 și o cifră stricată
  prinsă exact o dată; lista poveștilor;
- arborele: 4 rădăcini + 5 agenți, Qwen sub G1-STI (nivelul 2); locurile 4/4 ocupate (planificatorul real); ipotezele
  în așteptare (Qwen indisponibil); numărătorile; contribuția G1-DIR −6,00 USD (reluare) și +2,00 USD (în timp real)
  față de control 0; fișa agentului: motivul nașterii, predicțiile datate (cele mai noi întâi), contraexemplul (net −80
  pb), examenul (1/10 zile, lipsesc 9); agentul fără ordine; controlul 9/9 și o cifră stricată prinsă exact o dată;
- numai citire: baza identică octet cu octet; bază fără registre = „nu există”, fără tabele create; bază lipsă nu e creată;
- rutele fără chei; blocurile din pagină; CSS-ul nou fără culori fixe; nicio funcție declarată de două ori în pagină
  (`loadGen` era declarată de două ori, iar tabelul „Generațiile care concurează” nu se mai încărca).
Rulează: python tests/test_radar_24.py"""
import copy
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
from collections import Counter
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar24_")
os.environ["PARIUAI_DATA"] = TMP
os.environ["AITRADING_LUCRU"] = str(Path(TMP) / "lucru_inexistent")     # Qwen: niciun rezultat validat -> indisponibil
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

PASSED = []
H = 3_600_000
ZI = 24 * H
T0 = 1_796_000_000_000 // ZI * ZI + 9 * H          # o zi, ora 9 UTC
XRP, XAU, BTC = "XRP/USD:USD", "XAU/USD:USD", "BTC/USD:USD"
DB = Path(TMP) / "memorie.db"


def ok(msg):
    PASSED.append(msg)
    print("OK  ", msg)


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def construieste(db: Path, t0: int = T0) -> dict:
    """Baza sintetică (folosită și de verificarea în browser). Întoarce cheile."""
    from pariuai import store
    from pariuai.company import generatia, orchestration, urmeaza
    con = sqlite3.connect(db)
    con.executescript(store.SCHEMA if hasattr(store, "SCHEMA") else "")
    con.executescript(generatia.SCHEMA)
    con.executescript(urmeaza.SCHEMA)
    con.executescript(orchestration.SCHEMA)
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='news'").fetchone():
        con.execute("CREATE TABLE news (id TEXT PRIMARY KEY, ts INTEGER, title TEXT, source TEXT, url TEXT, symbols TEXT, sentiment REAL, "
                    "category TEXT, importance REAL, avail_ts INTEGER, received_ts INTEGER)")
    n1, n2, n3, n4, n5 = "n1aa", "n2bb", "n3cc", "n4dd", "n5ee"
    tr1 = t0 + 10 * 60_000                         # 09:10
    tr4 = t0 + 5 * H + 20 * 60_000                 # 14:20
    news = [
        (n1, tr1 - 4 * 60_000, "SEC approves spot XRP ETF from Grayscale and Bitwise", "Reuters", "https://ex.invalid/1", XRP, 1, "reglementare", 0.9, tr1, tr1),
        (n2, tr1 + 15 * 60_000, "Grayscale and Bitwise spot XRP ETF approval by SEC confirmed", "CoinDesk", "https://ex.invalid/2", XRP, 1, "reglementare", 0.8, tr1 + 20 * 60_000, tr1 + 20 * 60_000),
        (n3, tr1 + 30 * 60_000, "SEC does not approve spot XRP ETF from Grayscale and Bitwise", "Blog", "https://ex.invalid/3", XRP, -1, "reglementare", 0.5, tr1 + 35 * 60_000, tr1 + 35 * 60_000),
        (n4, tr4 - 2 * 60_000, "Gold slips as dollar firms ahead of payrolls report", "Investing.com", "https://ex.invalid/4", XAU, -1, "marfuri", 0.6, tr4, tr4),
        (n5, tr4 + 60_000, "Local bakery opens new branch downtown", "Yahoo", "https://ex.invalid/5", "MACRO", 0, "altele", 0.1, tr4 + 60_000, tr4 + 60_000)]
    con.executemany("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", news)
    generatia.inregistreaza(con, t0 - ZI)
    generatia.planifica(con, t0 - ZI)
    tb1, tb4 = tr1 // H * H, tr4 // H * H
    cun1 = json.dumps({"titlu": news[0][2], "entitate": XRP, "entitate_validata": "simbol numit de sursa știrii",
                       "stare": {"decizie": "aproba", "negare": False, "corectie": False, "dezmintire": False, "previziune": False, "relatare": False},
                       "extragere": "reperul pe reguli (stiri_stare); Qwen indisponibil până la validare", "r2": 0.61, "model": "R2 + ajustare"})
    cun4 = json.dumps({"titlu": news[3][2], "entitate": XAU, "stare": {"decizie": None, "negare": False, "corectie": False, "dezmintire": False,
                                                                       "previziune": False, "relatare": False}, "extragere": "reguli"})
    em = []
    for h, p, r2 in ((1, 0.62, 0.57), (3, 0.66, 0.61), (6, 0.70, 0.65)):
        em.append(("G1-STI", n1, XRP, h, tb1, tr1, tr1 + 2 * 60_000, "shadow_prospectiv", p, r2, None, 0, "semnal_activitate", cun1, None))
    for h, p in ((1, 0.55), (3, 0.58), (6, 0.60)):
        em.append(("G1-STI", n4, XAU, h, tb4, tr4, tr4 + 3 * 60_000, "replay", p, p, None, 0, "semnal_activitate", cun4, None))
    em.append(("G1-STI", n5, "-", 0, tb4, tr4 + 60_000, tr4 + 4 * 60_000, "replay", None, None, None, 0, "fara_piata_in_univers", "{}", None))
    # G1-DIR: 3 propuneri mature în reluare (+50, −30, −80 pb), 1 în timp real (+20 pb), 1 abținere; G1-EXE: 1 „executa” (+70)
    dir_rows = [("e1", BTC, t0 - 3 * ZI, "replay", 0.70, "propune_long", 1, 50.0), ("e2", BTC, t0 - 2 * ZI, "replay", 0.68, "propune_long", 1, -30.0),
                ("e3", BTC, t0 - ZI, "replay", 0.30, "propune_short", -1, -80.0), ("e4", BTC, t0, "shadow_prospectiv", 0.72, "propune_long", 1, 20.0),
                ("e5", BTC, t0 + H, "shadow_prospectiv", 0.52, "abtinere", 0, None)]
    for k, s, ts, prov, p, act, sens, net in dir_rows:
        em.append(("G1-DIR", k, s, 3, ts, ts + H, ts + H + 60_000, prov, p, 0.5, 0.55, sens, act, "{}", None))
    em.append(("G1-EXE", "e1", BTC, 3, t0 - 3 * ZI, t0 - 3 * ZI + H, t0 - 3 * ZI + H + 60_000, "replay", 0.61, None, None, 1, "executa", "{}", None))
    em.append(("G1-ACT", "e1", BTC, 3, t0 - 3 * ZI, t0 - 3 * ZI + H, t0 - 3 * ZI + H + 60_000, "replay", 0.80, 0.60, 0.62, 0, "semnal_activitate", "{}", None))
    con.executemany("INSERT INTO gen_emisii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", em)
    rz = [("G1-STI", n1, XRP, 1, tb1 + 2 * H, 1, 1, 80.0, None, None, tb1 + 3 * H), ("G1-STI", n1, XRP, 3, tb1 + 4 * H, 1, 1, 120.0, None, None, tb1 + 5 * H),
          ("G1-STI", n1, XRP, 6, tb1 + 7 * H, 1, 1, 150.0, None, None, tb1 + 8 * H),
          ("G1-STI", n4, XAU, 1, tb4 + 2 * H, 0, 0, -4.0, None, None, tb4 + 3 * H), ("G1-STI", n4, XAU, 3, tb4 + 4 * H, 0, 0, -5.0, None, None, tb4 + 5 * H),
          ("G1-ACT", "e1", BTC, 3, t0 - 3 * ZI + 4 * H, 0, 0, 3.0, None, None, t0 - 3 * ZI + 5 * H),
          ("G1-EXE", "e1", BTC, 3, t0 - 3 * ZI + 4 * H, 1, 1, 90.0, 70.0, None, t0 - 3 * ZI + 5 * H)]
    for k, s, ts, prov, p, act, sens, net in dir_rows:
        if net is not None:
            rz.append(("G1-DIR", k, s, 3, ts + 4 * H, 1, 1 if net > 0 else 2, net + 16, net, net - 10, ts + 5 * H))
    con.executemany("INSERT INTO gen_rezultate VALUES (?,?,?,?,?,?,?,?,?,?,?)", rz)
    con.executemany("INSERT INTO comp_instrumente VALUES (?,?,?,?)", [(XRP, "C01", "crypto", t0 - 9 * ZI), (XAU, "R01", "marfuri", t0 - 9 * ZI),
                                                                        (BTC, "C01", "crypto", t0 - 9 * ZI)])
    con.executemany("INSERT INTO comp_oportunitati VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        (tb1, "C01", XRP, 1, 6, 35.0, -20.0, 90.0, 0.61, 30.0, 1, "m", 0, 0.0004, 110.0, 2),
        (tb1, "C01", XRP, -1, 6, -10.0, -60.0, 40.0, 0.35, 30.0, 1, "m", 0, 0.0004, -126.0, 2),
        (tb1 - H, "C01", XRP, 1, 6, 5.0, -20.0, 30.0, 0.51, 30.0, 1, "m", 0, 0.0004, 3.0, 2)])        # bara dinainte: nu intră
    con.execute("INSERT INTO comp_portofoliu VALUES (?,?,?,?,?,?,?,?)", (tb1, XRP, 1, "C01", 35.0, 0.10, 0.08, 110.0))
    cols = [r[1] for r in con.execute("PRAGMA table_info(uf_evenimente)")]
    ev = {"event_id": f"{tb1 + H}:{XRP}:1", "ts": tb1 + H, "t_emitere": tb1 + 2 * H + 60_000, "sursa": XRP, "sens": 1, "z": 3.1, "r_pb": 90.0,
          "provenienta": "shadow_prospectiv", "afisate": "[]", "abtinere": 1}
    con.execute(f"INSERT INTO uf_evenimente ({','.join(ev)}) VALUES ({','.join('?' * len(ev))})", list(ev.values()))
    ev2 = dict(ev, event_id=f"{tb1 + 8 * H}:{XRP}:1", ts=tb1 + 8 * H)                                      # după 6 h: nu intră
    con.execute(f"INSERT INTO uf_evenimente ({','.join(ev2)}) VALUES ({','.join('?' * len(ev2))})", list(ev2.values()))
    assert "ts" in cols
    con.execute("INSERT INTO gen_puls VALUES ('puls', ?, ?)", (json.dumps({"ultimul_pas": tr4 + 5 * 60_000}), tr4 + 5 * 60_000))
    con.commit()
    con.close()
    return {"n1": n1, "n2": n2, "n3": n3, "n4": n4, "n5": n5, "tr1": tr1, "tr4": tr4, "tb1": tb1}


def test_traseu(K):
    from pariuai import radar_traseu as rt
    sha = _sha(DB)
    T = rt.traseu_db(DB, None, "reusita")
    assert T["exista"] and T["cheie"] == K["n1"] and T["alegere"] == "reusita", (T.get("cheie"), T.get("motiv"))
    assert T["alese"]["reusita"]["cheie"] == K["n1"] and T["alese"]["contraexemplu"]["cheie"] == K["n4"] and T["alese"]["ultima"]["cheie"] == K["n4"]
    S = T["stire"]
    assert S["publicat"] == K["tr1"] - 4 * 60_000 and S["receptie"] == K["tr1"] and S["publicare_receptie_min"] == 4.0
    assert T["emis_la"] == K["tr1"] + 2 * 60_000 and T["receptie_emitere_min"] == 2.0 and T["provenienta"] == "shadow_prospectiv"
    P = T["poveste"]
    assert P["n"] == 2 and P["surse"] == 2 and [a["id"] for a in P["articole"]] == [K["n1"], K["n2"]], P
    assert P["articole"][0]["primul"] and P["articole"][1]["dupa_min"] == 20.0
    assert P["n_legate"] == 1 and P["legate"][0]["id"] == K["n3"] and P["legate"][0]["motiv"], P["legate"]
    F = T["fapt"]
    assert F["entitati"] == [XRP] and F["stare"]["decizie"] == "aproba" and "reguli" in F["extragere"] and F["qwen"]["stare"] == "indisponibil"
    cui = [d["cui"] for d in T["distributie"]]
    assert cui[0].startswith("G1-STI") and "3 prognoze" in T["distributie"][0]["ce"] and any("C01" in c for c in cui)
    assert any("Cine urmează" in c for c in cui) and "1 din 1" in [d for d in T["distributie"] if "Cine urmează" in d["cui"]][0]["ce"]
    assert any("QWEN" in c for c in cui)
    p = T["piete"][0]
    assert p["symbol"] == XRP and [s["h"] for s in p["specialist"]] == [1, 3, 6] and all(s["matur"] for s in p["specialist"])
    assert p["specialist"][1]["p"] == 0.66 and p["specialist"][1]["r2"] == 0.61 and p["specialist"][1]["rezultat"]["r_pb"] == 120.0
    B = p["birou"]
    assert B["desk"] == "C01" and B["ts"] == K["tb1"] and len(B["idei"]) == 2 and B["idei"][1]["mu_pb"] == 35.0 and B["idei"][1]["realizat_pb"] == 110.0
    assert B["pozitie"] == [{"sens": 1, "w_cio": 0.1, "w_cro": 0.08, "realizat_pb": 110.0}]
    so = p["soc_urmator"]
    assert so and so["ts"] == K["tb1"] + H and so["dupa_receptie_min"] == (K["tb1"] + 2 * H - K["tr1"]) / 60000, so
    V = T["verdict"]
    assert V["h"] == 3 and V["n_mature"] == 1 and V["miscate"] == 1
    assert abs(V["brier"] - (0.66 - 1) ** 2) < 1e-9 and abs(V["brier_r2"] - (0.61 - 1) ** 2) < 1e-9 and V["fata_de_r2"] == "mai_bun"
    C = T["control"]
    assert C["ok"] == C["total"] == 8, C
    ok("traseul reușitei: recepția (+4 min), emiterea (+2 min), aceeași poveste 2 articole / 2 surse, povestea contradictorie separat, "
       "faptul „aprobă”, distribuția (G1-STI, C01, „Cine urmează?” 1/1, Qwen indisponibil), biroul (2 idei, poziție), primul șoc, "
       "Brier 0,1156 față de R2 0,1521, controlul 8/8")
    # contraexemplul și o știre aleasă din listă; lista poveștilor
    X = rt.traseu_db(DB, None, "contraexemplu")
    assert X["cheie"] == K["n4"] and X["verdict"]["n_mature"] == 1 and X["verdict"]["miscate"] == 0 and X["verdict"]["fata_de_r2"] == "egal"
    assert X["piete"][0]["birou"]["idei"] == [] and X["piete"][0]["birou"]["desk"] == "R01" and X["piete"][0]["soc_urmator"] is None
    assert X["piete"][0]["specialist"][2]["matur"] is False and X["control"]["ok"] == X["control"]["total"]
    L = X["lista"]
    assert [x["cheie"] for x in L] == [K["n4"], K["n1"]] and L[1]["mature_h"] == 1 and L[1]["miscate_h"] == 1 and L[0]["miscate_h"] == 0
    A = rt.traseu_db(DB, K["n1"], None)
    assert A["alegere"] == "aleasa" and A["cheie"] == K["n1"]
    Z = rt.traseu_db(DB, "inexistent", None)
    assert Z["exista"] is False
    ok("contraexemplul (XAU, nemișcat, R01 fără idei, niciun șoc), lista poveștilor (cea mai nouă întâi), alegerea din listă, cheia inexistentă")
    # o cifră stricată în răspuns e prinsă exact o dată
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    try:
        R = copy.deepcopy(T)
        R["verdict"]["miscate"] = 0
        assert rt.control(con, R)["ok"] == 7
        R = copy.deepcopy(T)
        R["piete"][0]["birou"]["idei"].append({"sens": 1})
        assert rt.control(con, R)["ok"] == 7
    finally:
        con.close()
    assert _sha(DB) == sha
    ok("controlul traseului prinde exact o dată o piață „mișcată” ștearsă și o idee de birou în plus; baza identică octet cu octet")


def test_arbore(K):
    from pariuai import radar_arbore as ra
    sha = _sha(DB)
    A = ra.arbore_db(DB)
    assert A["exista"]
    ids = [x["id"] for x in A["noduri"]]
    ag = {x["id"]: x for x in A["noduri"] if x["tip"] == "agent"}
    assert len([x for x in A["noduri"] if x["tip"] == "reper"]) == 4 and len(ag) == 5
    assert ag["G1-STI-QWEN"]["nivel"] == 2 and ids.index("G1-STI-QWEN") == ids.index("G1-STI") + 1 and ag["G1-ACT"]["nivel"] == 1
    assert ids.index("G1-ACT") == ids.index("R1") + 1
    L = A["locuri"]
    assert L["total"] == 4 and L["ocupate"] == 4 and L["libere"] == 0 and L["max_descendenti"] == 2
    assert sorted(x["cand_id"] for x in L["lista"]) == ["G1-ACT", "G1-DIR", "G1-EXE", "G1-STI"]
    assert [x["id"] for x in A["in_asteptare"]] == ["G1-STI-QWEN"] and A["in_asteptare"][0]["stare"] == "indisponibil"
    N = A["numaratori"]
    assert N == {"ipoteze": 5, "agenti_unici": 5, "activi_umbra": 4, "procese_active": 1, "birouri": 2, "birouri_virtuale": 0, "departamente": 0, "generatii": 1}, N
    d = ag["G1-DIR"]["contributie"]
    assert d["replay"]["propuneri"] == 3 and d["replay"]["mature"] == 3 and d["replay"]["usd"] == -6.0 and d["replay"]["intarziat_usd"] == -9.0
    assert d["shadow_prospectiv"]["propuneri"] == 1 and d["shadow_prospectiv"]["usd"] == 2.0 and d["replay"]["control_usd"] == 0.0
    assert ag["G1-EXE"]["contributie"]["replay"]["usd"] == 7.0 and ag["G1-STI"]["fara_ordine"] and not ag["G1-DIR"]["fara_ordine"]
    s = ag["G1-STI"]["contributie"]["shadow_prospectiv"]
    assert s["brier_n"] == 1 and abs(s["brier"] - 0.1156) < 1e-9 and abs(s["brier_reper"] - 0.1521) < 1e-9
    assert ag["G1-STI"]["emisii"] == 6 and ag["G1-STI"]["mature"] == 5 and ag["G1-STI"]["zile_prospective"] == 1
    assert A["control"]["ok"] == A["control"]["total"] == 9, A["control"]
    ok("arborele: 4 rădăcini + 5 agenți (Qwen sub G1-STI, nivelul 2), locurile 4/4 ocupate, 1 ipoteză în așteptare, numărătorile, "
       "G1-DIR −6,00 USD în reluare / +2,00 USD în timp real față de control 0, G1-EXE +7,00 USD, controlul 9/9")
    G = ra.agent_db(DB, "G1-DIR")
    assert G["exista"] and G["parinte"] == "Cine urmează? (uf-relații)" and G["nastere"]["ipoteza"].startswith("Condiționat de mișcare")
    assert G["loc"] is not None and G["copii"] == []
    pr = G["predictii"]
    assert [x["cheie"] for x in pr] == ["e5", "e4", "e3", "e2", "e1"] and pr[0]["matur"] is False and pr[1]["net_pb"] == 20.0
    assert G["contraexemplu"]["cheie"] == "e3" and G["contraexemplu"]["net_pb"] == -80.0 and "propunerea" in G["contraexemplu"]["regula"]
    assert G["efect"]["replay"]["usd"] == -6.0 and not G["efect"]["fara_ordine"]
    X = G["examen"]
    assert X["zile_prospective"] == 1 and X["lipsesc"] == 9 and X["cel_mai_devreme"] == (T0 // ZI + 10) * ZI, X
    S = ra.agent_db(DB, "G1-STI")
    assert S["efect"]["fara_ordine"] and S["contraexemplu"]["cheie"] == K["n4"] and "eroarea maximă" in S["contraexemplu"]["regula"]
    Q = ra.agent_db(DB, "G1-STI-QWEN")
    assert Q["stare"] == "indisponibil" and Q["examen"]["text"].startswith("nu intră la examen") and Q["parinte"] == "G1-STI"
    assert ra.agent_db(DB, "NU-EXISTA")["exista"] is False
    ok("fișa agentului: motivul nașterii, predicțiile datate (cele mai noi întâi), contraexemplul (net −80 pb), efectul −6,00 USD, "
       "examenul (1/10 zile, lipsesc 9); agentul fără ordine (Brier); Qwen indisponibil; agentul necunoscut")
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    try:
        R = copy.deepcopy(A)
        R["locuri"]["ocupate"] = 3
        assert ra.control(con, R)["ok"] == 8
        R = copy.deepcopy(A)
        next(x for x in R["noduri"] if x["id"] == "G1-DIR")["mature"] += 1
        assert ra.control(con, R)["ok"] == 8
    finally:
        con.close()
    assert _sha(DB) == sha
    ok("controlul arborelui prinde exact o dată un loc pierdut și un rezultat matur în plus; baza identică octet cu octet")


def test_fara_registre():
    from pariuai import radar_arbore as ra, radar_traseu as rt
    gol = Path(TMP) / "gol.db"
    sqlite3.connect(gol).close()
    sha = _sha(gol)
    T = rt.traseu_db(gol)
    A = ra.arbore_db(gol)
    assert T["exista"] is False and "lipsesc" in T["motiv"] and T["lista"] == []
    assert A["exista"] is False and "nu există încă" in A["motiv"] and ra.agent_db(gol, "G1-ACT")["exista"] is False
    c = sqlite3.connect(gol)
    try:
        n_tab = c.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0]
    finally:
        c.close()
    assert _sha(gol) == sha and n_tab == 0
    lipsa = Path(TMP) / "lipsa.db"
    for f in (lambda: rt.traseu_db(lipsa), lambda: ra.arbore_db(lipsa), lambda: ra.agent_db(lipsa, "G1-ACT")):
        try:
            f()
            raise AssertionError("baza lipsă ar fi trebuit refuzată")
        except FileNotFoundError:
            pass
    assert not lipsa.exists()
    ok("bază fără registre = „nu există încă”, fără tabele create; bază lipsă refuzată și necreată")


def test_panoul():
    web = (APP / "pariuai" / "web.py").read_text(encoding="utf-8")
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for r in ('"/api/radar/traseu"', '"/api/radar/arbore"', '"/api/radar/agent"'):
        assert r in web, r
    for m in ("radar_traseu.py", "radar_arbore.py"):
        src = (APP / "pariuai" / m).read_text(encoding="utf-8")
        assert "mode=ro" in src and "INSERT" not in src.upper().replace("INSERT OR", "") and "UPDATE " not in src and "DELETE " not in src
        assert "api_key" not in src.lower() and "secret" not in src.lower() and "keyring" not in src
    bloc = web[web.index('"/api/radar/traseu"'):web.index('"/api/academie/evenimente"')]
    assert "api_key" not in bloc.lower() and "keyring" not in bloc and "secret" not in bloc.lower()
    for i in ('id="trBox"', 'id="trSel"', 'id="trVer"', 'id="trB_reusita"', 'id="trB_contraexemplu"', 'id="arBox"', 'id="arDet"', 'id="arVer"',
              "function trRender", "function arRender", "function arAg", "Traseul unei știri reale", "Arborele generațiilor"):
        assert i in html, i
    css = html[html.index("/* [RADAR] M6"):html.index("/* [RADAR] U4")]
    assert not re.search(r":[^;{}]*#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", css), "CSS-ul nou folosește numai variabilele TEMA-2"
    sc = "".join(re.findall(r"<script>(.*?)</script>", html, re.S))
    dub = [k for k, v in Counter(re.findall(r"(?<![\w$.])(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(", sc)).items() if v > 1]
    assert dub == [], f"funcții declarate de două ori (ultima o umbrește pe prima): {dub}"
    assert "loadGeneratii(); setInterval(loadGeneratii, 300000);" in html and html.count("async function loadGen(") == 1
    ok("rutele /api/radar/traseu, /arbore, /agent fără chei, module read-only; blocurile din pagină; CSS fără culori fixe; "
       "nicio funcție declarată de două ori (loadGen → loadGeneratii)")


if __name__ == "__main__":
    K = construieste(DB)
    test_traseu(K)
    test_arbore(K)
    test_fara_registre()
    test_panoul()
    print(f"\n{len(PASSED)} verificări trecute (Radar 24).")
