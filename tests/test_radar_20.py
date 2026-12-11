import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 20 — pagina CEO, partea a doua (MANDAT_04 §6, PLAN P5): clic pe un instrument.

„Cine a propus, de ce au fost reduse sau compensate ideile, poziția înainte și după, costul așteptat, costul obținut și
explicația diferenței”, separat pentru firmă, contul primar și cohorte. Verifică pe registre sintetice, cu cifre de mână:
- soarta fiecărei idei a barei: aleasă și redusă de CIO (Kelly 4,0 → 0,10, plafonul pe poziție), compensată (sens opus),
  dublură (același sens, alt birou), pe margine (net ≤ 0), redusă de CRO (0,10 → 0,06); ponderile CIO refăcute cu
  `portfolio.aloca` = registrul;
- poziția agregată a firmei (6 tranșe, 10.000 / 6): înainte 100,00 → după 116,67 USD, Δ 16,67 = tranșa nouă 100,00 −
  tranșa ieșită 83,33; rotația v1 183,33 față de netă 16,67 (economie 166,67); tranșe opuse = compensare;
- costul firmei: așteptat 16 + 10 = 26 pb (0,26 USD pe 100 USD), obținut din `comp_registru`, cauza „spreadul la ieșire”
  = (30 − 10) / 2 = +10,00 pb, Σ cauze = obținut − așteptat;
- contul primar: așteptat 200 × 20 pb = 0,40 USD, obținut 0,1 + 0,10005 + 0,1608 + 0,1004196 USD, spreadul la ieșire
  201 × (10 − 4) / 2 pb = 0,0603 USD, abaterea de la formula brokerului 0 pb (și +5 pb pe o execuție abătută);
- cohortele: coord-g1 a ales instrumentul, coord-ctl-1 l-a refuzat;
- lista de clic: poziția primară deschisă prima, apoi tranșa vie a firmei; costul firmei pe cauze;
- controlul DB = API trece pe date corecte; o cifră stricată e prinsă exact o dată;
- numai citire (baza identică octet cu octet; baza goală: „lipsă” cu motivul, nicio tabelă; nicio bază creată);
- rutele /api/ceo/instrumente și /api/ceo/instrument fără chei; panoul: lista sub prima vedere, ancorele altor culoare.
Rulează: python tests/test_radar_20.py"""
import copy
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar20_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

PASSED = []
H = 3_600_000
T = 1_796_900_000_000 // H * H
ACUM = T + 30 * 60_000
DB = Path(TMP) / "memorie.db"
ETH, SOL = "ETH/USD:USD", "SOL/USD:USD"


def ok(nume):
    PASSED.append(nume)
    print("OK  ", nume)


def _baza():
    from pariuai.company import finance
    from pariuai.experiment_scenarii import net_pb
    con = sqlite3.connect(DB)
    con.executescript("""
    CREATE TABLE comp_oportunitati (ts INTEGER, desk TEXT, symbol TEXT, sens INTEGER, h INTEGER, mu_pb REAL, q05_pb REAL,
      q95_pb REAL, p_net_pozitiv REAL, incertitudine_pb REAL, evidenta INTEGER, model TEXT, experiment INTEGER, spread REAL,
      realizat_pb REAL, schema INTEGER, PRIMARY KEY (ts, desk, symbol, sens));
    CREATE TABLE comp_portofoliu (ts INTEGER, symbol TEXT, sens INTEGER, desk TEXT, mu_pb REAL, w_cio REAL, w_cro REAL, realizat_pb REAL,
      PRIMARY KEY (ts, symbol, sens));
    CREATE TABLE comp_cicluri (ts INTEGER PRIMARY KEY, brut_cio REAL, brut_cro REAL, verdict TEXT, motive TEXT, conflicte TEXT,
      motiv_cio TEXT, limite TEXT, n_eligibile INTEGER, scris_la INTEGER);
    CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, net_long_pb REAL, net_short_pb REAL);
    CREATE TABLE comp_instrumente (symbol TEXT, desk TEXT, clasa TEXT, prima_data INTEGER);
    CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER, entry REAL, stop REAL,
      target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT);
    CREATE TABLE executii (ts INTEGER, mod TEXT, simbol TEXT, trade_id INTEGER, faza TEXT, sens INTEGER, cantitate REAL, pret_ref REAL,
      mijloc REAL, sursa_mijloc TEXT, pret_executie REAL, spread REAL, cost_usd REAL, cost_model_usd REAL);
    CREATE TABLE jurnal_contabil (id INTEGER PRIMARY KEY, ts INTEGER, mod TEXT, simbol TEXT, tip TEXT, suma_usd REAL, trade_id INTEGER, nota TEXT);
    CREATE TABLE acad_decizii (ts INTEGER, desk TEXT, model TEXT, h INTEGER, decizie TEXT, pozitii TEXT, refuzat TEXT, motive TEXT,
      cro TEXT, net_pb REAL, stare TEXT);
    """)
    con.executescript(finance.SCHEMA)
    # bara T: ideile (ordinea scrierii = ordinea CIO)
    op = [(T, "C01", ETH, 1, 6, 40.0, -124.5, 204.5, 0.66, 100.0, 500, "specialist-ridge-v1", 0, 0.0010, None, 1),
          (T, "C01", ETH, -1, 6, 10.0, -154.5, 174.5, 0.54, 100.0, 500, "specialist-ridge-v1", 0, 0.0010, None, 1),
          (T, "C02", ETH, 1, 6, 20.0, -144.5, 184.5, 0.58, 100.0, 300, "specialist-ridge-v1", 0, 0.0010, None, 1),
          (T, "C01", SOL, 1, 6, -5.0, -169.5, 159.5, 0.48, 100.0, 500, "specialist-ridge-v1", 1, 0.0008, None, 1)]
    con.executemany("INSERT INTO comp_oportunitati VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", op)
    # tranșele ETH: T−6h LONG 0,05 (iese la T), T−3h LONG 0,02, T−2h SHORT 0,01, T LONG 0,06 (CIO 0,10, CRO 0,06)
    nl, ns = net_pb(1000.0, 1005.0, 0.0010, 0.0030, 0.0)
    nl = float(nl)
    con.executemany("INSERT INTO comp_portofoliu VALUES (?,?,?,?,?,?,?,?)", [
        (T - 6 * H, ETH, 1, "C01", 30.0, 0.05, 0.05, 12.0), (T - 3 * H, ETH, 1, "C01", 30.0, 0.02, 0.02, None),
        (T - 2 * H, ETH, -1, "C01", 30.0, 0.01, 0.01, None), (T, ETH, 1, "C01", 40.0, 0.10, 0.06, nl)])
    con.executemany("INSERT INTO comp_cicluri VALUES (?,?,?,?,?,?,?,?,?,?)", [
        (T, 0.10, 0.06, "reduced", json.dumps([f"{ETH}: redus de la 0.100 la 0.060"]),
         json.dumps([f"{ETH}: C01 LONG +40 pb păstrat, C01 opus +10 pb respins"]), "1 poziții din 3 idei cu avantaj", "1603007b5c", 2, T)])
    con.executemany("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", [
        (T, ETH, 6, 0.0010, 0.0030, 0.0, 50.0, nl, float(ns)), (T - 6 * H, ETH, 6, 0.0010, 0.0010, 0.0, 30.0, 12.0, -40.0)])
    con.executemany("INSERT INTO comp_instrumente VALUES (?,?,?,?)", [(ETH, "C01", "crypto", T - 9 * H), (SOL, "C01", "crypto", T - 9 * H)])
    con.commit()
    con.execute("UPDATE comp_portofoliu SET realizat_pb = NULL WHERE ts = ?", (T - 6 * H,))
    con.commit()
    finance.inregistreaza(con, ACUM + 7 * H)              # registrul CFO, scris de codul real al CFO
    # contul primar: tranzacția 7 ETH LONG, intrare la 2000 (spread 4 pb), ieșire la 2010 (spread 10 pb), formula brokerului
    pi = 2000 * (1 + 0.0003 + 0.0002)
    pe = 2010 * (1 - 0.0003 - 0.0005)
    con.execute("INSERT INTO trades VALUES (7, ?, 'long', 0.1, 3, ?, ?, 1950, NULL, ?, ?, 0.84, 'timp expirat', 'simulare', ?)",
                (ETH, T - 8 * H, pi, T - 2 * H, pe, "[învățare] LONG (crește): E_net -10.0 pb, cel mai bun LONG | semnal AI 0.1, 3 voci"))
    con.execute("INSERT INTO trades VALUES (8, ?, 'short', 2.0, 3, ?, 99.95, 103, NULL, NULL, NULL, NULL, NULL, 'simulare', '[învățare] SHORT')",
                (SOL, T - H))
    con.executemany("INSERT INTO executii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        (T - 8 * H, "simulare", ETH, 7, "intrare", 1, 0.1, 2000, 2000, "cotatie", pi, 0.0004, (pi - 2000) * 0.1, (pi - 2000) * 0.1),
        (T - 2 * H, "simulare", ETH, 7, "iesire", -1, 0.1, 2010, 2010, "cotatie", pe, 0.0010, (2010 - pe) * 0.1, (2010 - pe) * 0.1),
        (T - H, "simulare", SOL, 8, "intrare", -1, 2.0, 100, 100, "cotatie", 99.9, 0.0004, 0.2, 0.2)])
    con.executemany("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id, nota) VALUES (?,?,?,?,?,?,?)", [
        (T - 8 * H, "simulare", ETH, "comision_intrare", -0.0005 * pi * 0.1, 7, ""),
        (T - 2 * H, "simulare", ETH, "comision_iesire", -0.0005 * pe * 0.1, 7, ""),
        (T - H, "simulare", SOL, "comision_intrare", -0.0005 * 99.9 * 2, 8, "")])
    # cohortele: coord-g1 a ales ETH, coord-ctl-1 l-a refuzat (aceeași bară, biroul C01)
    poz = [{"symbol": ETH, "sens": 1, "voturi": 3, "p": 0.6, "cost": 26.0, "fund": 0.0, "asteptat": 14.0, "w_cio": 0.1, "w_cro": 0.1}]
    con.executemany("INSERT INTO acad_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?)", [
        (T - H, "C01", "coord-g1", 6, "LONG", json.dumps(poz), "[]", "[]", "approved", None, "pending"),
        (T - H, "C01", "coord-ctl-1", 6, "CASH", "[]", json.dumps(poz), json.dumps(["LONG: sub prag → CASH"]), "approved", None, "pending")])
    con.commit()
    con.close()
    return pi, pe


PI, PE = None, None


def test_firma():
    global PI, PE
    PI, PE = _baza()
    from pariuai import radar_ceo_instrument as R
    v = R.fisa(DB, ETH, "simulare", None, None, ACUM)
    F = v["firma"]
    assert F["exista"] and F["ts"] == T, F
    S = {(p["desk"], p["sens"]): p for p in F["propuneri"]}
    a = S[("C01", "LONG")]
    assert a["soarta"] == "redusă de CRO" and abs(a["kelly"] - 4.0) < 1e-9 and a["plafon"] == "plafonul pe poziție (10%)", a
    assert a["w_cio"] == 0.1 and a["w_cio_refacut"] == 0.1 and a["w_cro"] == 0.06 and "Kelly 4.000 → 0.100" in a["motiv"], a
    assert "0.100 → 0.060" in a["motiv"], a
    assert S[("C01", "SHORT")]["soarta"] == "compensată" and "C01 LONG +40.0 pb păstrat" in S[("C01", "SHORT")]["motiv"]
    assert S[("C02", "LONG")]["soarta"] == "dublură" and S[("C02", "LONG")]["w_cio"] == 0.0
    assert F["cio_refacut"]["ok"] and F["ciclu"]["verdict"] == "reduced" and F["ciclu"]["motive_cro"] == [f"{ETH}: redus de la 0.100 la 0.060"]
    s = R.fisa(DB, SOL, "simulare", None, None, ACUM)["firma"]
    assert s["propuneri"][0]["soarta"] == "pe margine" and "≤ 0" in s["propuneri"][0]["motiv"]
    Z = F["pozitie"]
    tr = 10_000 / 6
    assert abs(Z["inainte_usd"] - round(tr * 0.06, 2)) < 0.006 and abs(Z["dupa_usd"] - round(tr * 0.07, 2)) < 0.006, Z
    assert abs(Z["transa_intra_usd"] - 100.0) < 0.006 and abs(Z["transa_iese_usd"] - 83.33) < 0.006, Z
    assert abs(Z["delta_usd"] - 16.67) < 0.006 and abs(Z["rotatie_v1_usd"] - 183.33) < 0.006 and abs(Z["economie_usd"] - 166.67) < 0.006
    assert Z["compensare"] is True and len(Z["transe"]) == 4
    c = F["costuri"][0]
    assert c["matur"] and abs(c["notional_usd"] - 100.0) < 1e-6 and abs(c["asteptat_pb"] - 26.0) < 1e-9 and abs(c["asteptat_usd"] - 0.26) < 1e-9, c
    con = sqlite3.connect(DB)
    obt = -con.execute("SELECT SUM(suma_usd) FROM comp_registru WHERE ts=? AND tip IN ('comision','spread')", (T,)).fetchone()[0]
    con.close()
    assert abs(c["obtinut_usd"] - obt) < 1e-4, (c, obt)
    C = {x["cauza"]: x for x in c["cauze"]}
    assert abs(C["spreadul la ieșire"]["pb"] - 10.0) < 1e-9, C
    assert abs(sum(x["pb"] for x in c["cauze"]) - c["dif_pb"]) < 0.011 and abs(c["obtinut_pb"] - c["asteptat_pb"] - c["dif_pb"]) < 0.011
    assert v["control"]["ok"] == v["control"]["total"] >= 5, v["control"]
    ok("firma: cine a propus și soarta fiecărei idei (CIO refăcut = registrul), poziția 100,00 → 116,67 USD, rotația v1 183,33 "
       "față de 16,67, costul 26 pb așteptat față de obținut cu spreadul la ieșire +10 pb; DB = API")
    return v


def test_primar_cohorte_lista(v):
    from pariuai import radar_ceo_instrument as R
    P = v["primar"]
    t = next(x for x in P["tranzactii"] if x["id"] == 7)
    assert abs(t["cost_asteptat_usd"] - 0.40) < 1e-9, t
    obt = (PI - 2000) * 0.1 + 0.0005 * PI * 0.1 + (2010 - PE) * 0.1 + 0.0005 * PE * 0.1
    assert abs(t["cost_obtinut_usd"] - obt) < 1e-4, (t, obt)
    C = {x["cauza"]: x["usd"] for x in t["cauze"]}
    assert abs(C["spreadul la ieșire"] - 201 * 0.0006 / 2) < 1e-4 and abs(C["valoarea ieșirii"] - 0.001) < 1e-4 and abs(C["restul"]) < 1e-3, C
    assert all(abs(e["abatere_pb"]) < 1e-6 for e in t["executii"]), t["executii"]
    assert t["pozitie_inainte"] == 0.0 and t["pozitie_dupa"] == 0.0 and t["stare"] == "închisă"
    s = R.fisa(DB, SOL, "simulare", None, {SOL: {"side": "short", "size": 2.0, "entry": 99.9, "stop": 103, "trade_id": 8}}, ACUM)
    t8 = s["primar"]["tranzactii"][0]
    assert s["primar"]["acum"]["sens"] == "SHORT" and t8["pozitie_dupa"] == -2.0 and abs(t8["executii"][0]["abatere_pb"] - 5.0) < 1e-6, t8
    assert abs(t8["cost_asteptat_intrare_usd"] - 200 * 10 / 1e4) < 1e-9 and t8["cost_obtinut_iesire_usd"] is None, t8
    K = v["cohorte"]["modele"]
    assert v["cohorte"]["desk"] == "C01" and K["coord-g1"]["ultima"]["ales"] is True and K["coord-g1"]["decizii_alese"] == 1
    assert K["coord-ctl-1"]["ultima"]["ales"] is False and K["coord-ctl-1"]["decizii_refuzate"] == 1
    L = R.lista(DB, "simulare", {SOL: {"side": "short"}}, ACUM)
    I = L["instrumente"]
    assert I[0]["symbol"] == SOL and "primar" in I[0]["vii"], I
    e = next(x for x in I if x["symbol"] == ETH)
    assert "firma" in e["vii"] and "cohorte" in e["vii"] and "primar" in e["conturi"], e
    cf = L["cost_firma"]
    assert cf["exista"] and cf["pozitii"] == 1 and abs(sum(x["usd"] for x in cf["cauze"]) - cf["dif_usd"]) < 0.011, cf
    cp = L["cost_primar"]
    assert cp["tranzactii"] == 1 and abs(cp["asteptat_usd"] - 0.40) < 0.006 and cp["executii_abatute"] == 0, cp
    assert L["toate"] == [ETH, SOL]
    ok("contul primar: așteptat 0,40 USD față de obținut, spreadul la ieșire 0,0603 USD, abaterea de la formulă 0 / +5 pb; "
       "cohortele (g1 ales, ctl refuzat); lista: poziția primară prima, tranșa vie a firmei")


def test_control_si_numai_citire(v):
    from pariuai import radar_ceo_instrument as R
    F = copy.deepcopy(v["firma"])
    F["costuri"][0]["obtinut_usd"] += 0.5
    con = R._con(DB)
    k = R.control(con, ETH, F, v["primar"])
    con.close()
    assert k["total"] - k["ok"] == 1 and not next(x for x in k["verificari"] if "costul obținut" in x["cifra"])["ok"], k
    h0 = hashlib.sha256(DB.read_bytes()).hexdigest()
    R.fisa(DB, ETH, "simulare", None, None, ACUM)
    R.lista(DB, "simulare", None, ACUM)
    assert hashlib.sha256(DB.read_bytes()).hexdigest() == h0
    gol = Path(TMP) / "gol.db"
    sqlite3.connect(gol).close()
    g = R.fisa(gol, ETH, "simulare", None, None, ACUM)
    assert not g["firma"]["exista"] and g["firma"]["motiv"] and not g["primar"]["exista"] and not g["cohorte"]["exista"]
    assert g["control"]["total"] == 0
    gl = R.lista(gol, "simulare", None, ACUM)
    assert gl["instrumente"] == [] and not gl["cost_firma"]["exista"] and not gl["cost_primar"]["exista"]
    con = sqlite3.connect(gol)
    assert con.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] == 0
    con.close()
    nu = Path(TMP) / "nu_exista.db"
    assert R.fisa(nu, ETH, "simulare", None, None, ACUM) == {"exista": False, "as_of": ACUM} and not nu.exists()
    ok("controlul DB = API prinde exact o cifră stricată; numai citire: baza neschimbată, baza goală = „lipsă” fără tabele")


def test_ruta_si_panoul():
    src = (APP / "pariuai" / "web.py").read_text(encoding="utf-8")
    i = src.index('@app.get("/api/ceo/instrumente")')
    bloc = src[i:src.index("@app.get(", src.index('@app.get("/api/ceo/instrument")') + 10)]
    assert '"/api/ceo/instrument"' in bloc and "radar_ceo_instrument.fisa" in bloc and "radar_ceo_instrument.lista" in bloc
    assert not any(c in bloc.lower() for c in ("key", "secret", "parola", "keyring", "setari.json"))
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for a in ('id="ciH"', 'id="ciD"', "ciOpen(", "/api/ceo/instrument?symbol=", "/api/ceo/instrumente", "data-ci-bloc"):
        assert a in html, a
    for a in ('id="ceoV"', 'id="cvH"', 'id="ceoK"', 'id="secAcad"', 'id="jDet"', 'id="jRows"', 'id="jStatus"', "data-istoric"):
        assert a in html, a
    assert html.index('id="ceoV"') < html.index('id="ciH"') < html.index('id="ceoK"')
    css = html[html.index("/* [RADAR] P5 partea a doua"):html.index("#ciD .cil.sub")]
    assert "#" not in css.replace("#ciD", "").replace("#ciH", ""), "culori fixe în CSS-ul nou"
    ok("rutele /api/ceo/instrumente și /api/ceo/instrument fără chei; panoul: lista sub prima vedere, numai variabile TEMA-2")


if __name__ == "__main__":
    v = test_firma()
    test_primar_cohorte_lista(v)
    test_control_si_numai_citire(v)
    test_ruta_si_panoul()
    print(f"\n{len(PASSED)}/4 verificări trecute")
