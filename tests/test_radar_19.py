import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 19 — prima vedere a paginii CEO (MANDAT_04 §6, PLAN P5): contul primar, contul virtual al firmei și experimentele
pe cohorte × „cât avem acum / ce risc avem / ce a adăugat AI față de regula simplă / cât ne-a costat execuția”.

Verifică pe registre sintetice cu valori calculate de mână:
- fiecare celulă: valoarea, contul, modul, perioada (de la / până la), ora și sursa (12/12);
- contul primar: capitalul din `equity`, costul execuției = comisioane − spread (executii.cost_usd), estimat față de obținut;
  AI față de regula simplă = ansamblul − cea mai bună regulă simplă cu ≥ 30 de tranzacții (din `radar_generatii`);
- firma: equity = 10.000 + Σ registru realizat până acum (rândul din viitor exclus), riscul din ultimul rând `comp_risc`,
  compania − regula simplă «top 2 + 2» din `comp_cicluri`, costul = comision + spread;
- cohortele: coord-g1 față de coord-ctl-1 numai pe perechi (aceeași bară, același birou, ambele complete), riscul = pozițiile
  nematurizate cu w_cro > 0, costul din E1;
- lipsă ≠ zero: fără registre, fiecare celulă spune „lipsă” cu motivul;
- controlul DB = API 8/8 pe date corecte; o cifră stricată e prinsă exact o dată;
- limitele efective (proprietar 100% = „scos pe demo”; CRO 3% / 10%, versiunea = cea scrisă la verdict) și workerul;
- numai citire (baza identică octet cu octet, nicio bază creată); ruta /api/ceo/vedere fără chei; panoul cu ancorele altor culoare.
Rulează: python tests/test_radar_19.py"""
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar19_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

PASSED = []
H = 3_600_000
T = 1_796_900_000_000 // H * H
ACUM = T + 30 * 60_000
DB = Path(TMP) / "memorie.db"
SETARI = {"mod": "simulare", "capital_simulare": 10000.0, "risc_pe_tranzactie_pct": 1.0, "stop_zilnic_pct": 100.0,
          "stop_total_pct": 100.0, "levier_global": 3, "max_pozitii": 29}


def ok(nume):
    PASSED.append(nume)
    print("OK  ", nume)


def _baza():
    from pariuai.company import finance, risk_control
    con = sqlite3.connect(DB)
    con.executescript("""
    CREATE TABLE equity (ts INTEGER, equity REAL, mode TEXT);
    CREATE TABLE jurnal_contabil (id INTEGER PRIMARY KEY, ts INTEGER, mod TEXT, simbol TEXT, tip TEXT, suma_usd REAL, trade_id INTEGER, nota TEXT);
    CREATE TABLE executii (ts INTEGER, mod TEXT, simbol TEXT, trade_id INTEGER, faza TEXT, sens INTEGER, cantitate REAL, pret_ref REAL,
        mijloc REAL, sursa_mijloc TEXT, pret_executie REAL, spread REAL, cost_usd REAL, cost_model_usd REAL);
    CREATE TABLE comp_cicluri (ts INTEGER, brut_cro REAL, net_companie_pb REAL, net_generatie_pb REAL, net_aleator_pb REAL, evaluat_la INTEGER);
    CREATE TABLE acad_decizii (ts INTEGER, desk TEXT, model TEXT, h INTEGER, decizie TEXT, pozitii TEXT, stare TEXT, net_pb REAL);
    CREATE TABLE acad_experimente (id TEXT, stare TEXT, rezultat TEXT);
    CREATE TABLE acad_puls (cheie TEXT, valoare TEXT, scris_la INTEGER);
    """)
    s0 = (T - 48 * H) // 1000
    con.executemany("INSERT INTO equity VALUES (?,?,?)", [(s0, 10000.0, "simulare"), (s0 + 3600, 9950.0, "simulare"),
                                                          ((ACUM - 60_000) // 1000, 9900.0, "simulare"), (s0, 5.0, "real")])
    con.executemany("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd) VALUES (?,?,?,?,?)", [
        (T - 48 * H, "simulare", None, "capital_initial", 10000.0), (T - 40 * H, "simulare", "A", "comision_intrare", -3.0),
        (T - 2 * H, "simulare", "A", "comision_iesire", -2.0), (T - 30 * H, "simulare", "B", "acoperire_comision", -1.0),
        (T - 10 * H, "simulare", "A", "finantare", 4.0), (T - 5 * H, "simulare", "A", "pnl_realizat", -50.0)])
    con.executemany("INSERT INTO executii (ts, mod, cost_usd, cost_model_usd) VALUES (?,?,?,?)",
                    [(T - 40 * H, "simulare", 5.0, 4.0), (T - 2 * H, "simulare", 2.5, 3.0), (T - 2 * H, "real", 99.0, 99.0)])
    finance.asigura(con)
    tr = finance.CAPITAL / finance.ORIZONT
    rows = []
    for ts, real, desk, val in ((T - 20 * H, T - 14 * H, "C01", {"brut": 30.0, "comision": -4.0, "spread": -10.0, "funding": 1.0}),
                                (T - 12 * H, T - 6 * H, "E01", {"brut": -60.0, "comision": -4.0, "spread": -20.0, "funding": -2.0}),
                                (T - 2 * H, T + 4 * H, "C01", {"brut": 500.0, "comision": -4.0, "spread": -5.0, "funding": 0.0})):
        for tip, pb in val.items():   # notional = tranșa × w (w = 1); suma = notional × pb / 1e4
            rows.append((ts, real, finance.MODEL, desk, "X/USD:USD", 1, tip, pb, 1.0, tr, tr * pb / 1e4, ts + 7 * H))
    con.executemany("INSERT INTO comp_registru VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    con.executescript(risk_control.SCHEMA_RISC)
    ver = risk_control.versiune_limite(risk_control.limite_efective(SETARI))
    con.executemany("INSERT INTO comp_risc VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        (T - 2 * H, 9990.0, 10000.0, -0.5, -0.1, 0.2, 0.0, 0.1, -1.0, 1.0, 0, 0, 3.0, 10.0, 1, 5, 5, "vechi", T - H),
        (T - H, 9980.0, 10000.0, -0.25, -0.2, 0.3, 0.0, 0.15, -1.5, 1.5, 0, 0, 3.0, 10.0, 2, 6, 6, ver, T - H + 60_000)])
    con.executemany("INSERT INTO comp_cicluri VALUES (?,?,?,?,?,?)", [
        (T - 30 * H, 0.5, -10.0, -4.0, -6.0, T - 23 * H), (T - 5 * H, 0.5, 6.0, 2.0, 1.0, T - H), (T - 2 * H, 0.5, None, None, None, None)])
    poz = lambda w: json.dumps([{"symbol": "X/USD:USD", "sens": 1, "w_cro": w}])   # noqa: E731
    con.executemany("INSERT INTO acad_decizii VALUES (?,?,?,?,?,?,?,?)", [
        # perechi complete: (g1, ctl) = (+5, −3), (−2, −2), (+4, 0)
        (T - 30 * H, "C01", "coord-g1", 6, "LONG", poz(0.1), "complete", 5.0),
        (T - 30 * H, "C01", "coord-ctl-1", 6, "LONG", poz(0.1), "complete", -3.0),
        (T - 29 * H, "E01", "coord-g1", 6, "CASH", "[]", "complete", -2.0),
        (T - 29 * H, "E01", "coord-ctl-1", 6, "CASH", "[]", "complete", -2.0),
        (T - 8 * H, "C01", "coord-g1", 6, "SHORT", poz(0.1), "complete", 4.0),
        (T - 8 * H, "C01", "coord-ctl-1", 6, "CASH", "[]", "complete", 0.0),
        # fără pereche (ctl în așteptare) — exclusă din Σ
        (T - 9 * H, "R01", "coord-g1", 6, "LONG", poz(0.1), "complete", 50.0),
        (T - 9 * H, "R01", "coord-ctl-1", 6, "LONG", poz(0.1), "pending", None),
        # deschise acum (T + 7 h > ACUM): 2 poziții cu w_cro > 0 + una cu 0; o decizie CASH
        (T - 2 * H, "C01", "coord-g1", 6, "LONG", json.dumps([{"symbol": "A", "sens": 1, "w_cro": 0.1},
                                                             {"symbol": "B", "sens": 1, "w_cro": 0.0}]), "pending", None),
        (T - H, "E01", "coord-g1", 6, "SHORT", poz(0.05), "pending", None),
        (T - H, "R01", "coord-g1", 6, "CASH", "[]", "pending", None)])
    e1 = {"versiune": "e1-1", "acum": T - H, "modele": {
        "coord-g1": {"pozitii": 3, "de_la": T - 30 * H, "pana_la": T - 8 * H, "pe_componente": {"cost": {"model": -12.5}, "funding": {"model": 1.5}},
                     "traiectorie": {"model_pb": 0.9, "cost_funding_pb": 1.2, "percentila": 80.0}},
        "coord-ctl-1": {"pozitii": 1, "pe_componente": {"cost": {"model": -20.0}}}}}
    con.execute("INSERT INTO acad_experimente VALUES ('E1-cost-sau-selectie','in_desfasurare',?)", (json.dumps(e1),))
    con.executemany("INSERT INTO acad_puls VALUES (?,?,?)", [
        ("puls", json.dumps({"ultimul_pas": ACUM - 5 * 60_000, "ultimul_pas_complet": ACUM - 40 * 60_000, "durata_ms": 300,
                             "ultima_bara": T - H, "urmatoarea_bara": T, "versiune": "academie-2"}), ACUM - 5 * 60_000),
        ("eroare", "OperationalError('database is locked')", ACUM - 3 * H)])
    con.commit()
    con.close()


GEN = {"exista": True, "existenta": "ansamblu", "k": 5, "de_la": T - 50 * H, "pana_la": T - 7 * H, "ultima_bara": T - H,
       "randuri": [{"rol": "existenta", "cheie": "ansamblu", "nume": "Ansamblul", "n": 400, "pb": -60.0},
                   {"rol": "simplu", "cheie": "impuls", "nume": "Impuls 6 h", "n": 300, "pb": 20.0,
                    "fata_de_existenta": {"bare": 40, "pb": 75.0, "ic95": 50.0, "semn": 1}},
                   {"rol": "simplu", "cheie": "mic", "nume": "Prea puține", "n": 10, "pb": 90.0,
                    "fata_de_existenta": {"bare": 3, "pb": 150.0, "ic95": 200.0, "semn": 0}},
                   {"rol": "simplu", "cheie": "toate_long", "nume": "Toate LONG", "n": 400, "pb": -10.0,
                    "fata_de_existenta": {"bare": 40, "pb": 50.0, "ic95": 30.0, "semn": 1}}]}


def _ceo():
    from pariuai import radar_ceo
    return radar_ceo.pagina(DB, "simulare", {k: SETARI[k] for k in radar_ceo.CAMPURI_SETARI}, {"capital_inceput_zi": 9950.0,
                            "maxim_simulare": 10000.0}, [{"simbol": "A", "side": 1, "size": 2.0, "entry": 100.0, "stop": 95.0}],
                            {}, {"A": 101.0}, None, ACUM)


def test_celulele():
    from pariuai import radar_ceo_vedere as V
    from pariuai.company import finance
    _baza()
    v = V.vedere(DB, "simulare", _ceo(), GEN, SETARI, ACUM)
    C = {c["cheie"]: {x["intrebare"]: x for x in c["celule"]} for c in v["conturi"]}
    assert [c["cheie"] for c in v["conturi"]] == ["primar", "firma", "cohorte"]
    assert [c["mod"] for c in v["conturi"]] == ["simulare", "umbră", "umbră"]
    assert v["acoperire"] == {"celule": 12, "cu_valoare": 12, "lipsa": 0, "cu_provenienta": 12}, v["acoperire"]
    for c in v["conturi"]:
        for x in c["celule"]:
            assert x["ts"] and x["perioada"]["de_la"] and x["perioada"]["pana_la"] and x["sursa"], (c["cheie"], x)
    p = C["primar"]
    assert p["cat_avem"]["valoare"] == 9900.0 and p["cat_avem"]["perioada"]["de_la"] == (T - 48 * H) // 1000 * 1000
    assert "−100,00 USD" in p["cat_avem"]["detaliu"]
    assert p["ce_risc"]["valoare"] == 12.0                      # (101 − 95) × 2
    assert p["cost_executie"]["valoare"] == -13.5               # comisioane −6 − spread 7,5 (modul „real” exclus)
    assert "estimat 7,00, obținut 7,50" in p["cost_executie"]["detaliu"], p["cost_executie"]["detaliu"]
    assert p["ai_vs_simplu"]["valoare"] == -75.0                # cea mai bună simplă cu ≥ 30: Impuls (nu „Prea puține”)
    assert "Impuls 6 h" in p["ai_vs_simplu"]["detaliu"] and "AI mai slab" in p["ai_vs_simplu"]["detaliu"]
    f = C["firma"]
    tr = finance.CAPITAL / finance.ORIZONT
    eq = finance.CAPITAL + tr * (30 - 4 - 10 + 1 - 60 - 4 - 20 - 2) / 1e4     # poziția din viitor (T + 4 h) exclusă
    assert abs(f["cat_avem"]["valoare"] - round(eq, 2)) < 1e-9, (f["cat_avem"]["valoare"], eq)
    assert f["ce_risc"]["valoare"] == -0.2 and f["ce_risc"]["ts"] == T - H + 60_000
    assert f["cost_executie"]["valoare"] == round(tr * (-4 - 10 - 4 - 20) / 1e4, 2)
    assert f["ai_vs_simplu"]["valoare"] == -2.0 and "−4,0" in f["ai_vs_simplu"]["detaliu"]     # (−10 − −4) + (6 − 2)
    k = C["cohorte"]
    assert k["cat_avem"]["valoare"] == 7.0 and "−5,0" in k["cat_avem"]["detaliu"]               # 5 − 2 + 4; ctl −3 − 2 + 0
    assert k["ai_vs_simplu"]["valoare"] == 12.0 and "1 decizii diferite din 3" in k["ai_vs_simplu"]["detaliu"]
    assert k["ce_risc"]["valoare"] == 2 and "0,15" in k["ce_risc"]["detaliu"]
    assert k["cost_executie"]["valoare"] == -12.5 and "−20,0" in k["cost_executie"]["detaliu"]
    ok("celulele: 12/12 cu valoare și cu cont, mod, perioadă, oră și sursă; cifrele calculate de mână")
    return v


def test_control_limite_worker(v):
    from pariuai import radar_ceo_vedere as V
    from pariuai.company import risk_control
    ct = v["control"]
    assert ct["total"] == 8 and ct["ok"] == 8, ct
    con = V._con(DB)
    try:
        conturi = json.loads(json.dumps(v["conturi"]))
        conturi[1]["celule"][0]["valoare"] += 1.0                       # equity-ul firmei stricat în răspuns
        r = V.control(con, "simulare", conturi, ACUM)
    finally:
        con.close()
    assert r["ok"] == 7 and [x["cifra"] for x in r["verificari"] if not x["ok"]] == ["firmă · equity"], r
    L = {(l["cont"], l["limita"]): l for l in v["limite"]}
    assert L[("primar", "stop zilnic, %")]["nota"].startswith("scos pe demo")
    assert L[("firma", "stop zilnic, %")]["valoare"] == 3.0 and L[("firma", "stop total, %")]["valoare"] == 10.0
    ver = risk_control.versiune_limite(risk_control.limite_efective(SETARI))
    assert L[("firma", "versiunea setului")]["valoare"] == ver and L[("firma", "versiunea setului")]["nota"].startswith("=")
    assert not any("key" in str(l["limita"]).lower() or "secret" in str(l["limita"]).lower() for l in v["limite"])
    w = v["worker"]
    assert w["stare"] == "merge" and w["varsta_min"] == 5.0 and w["eroare"]["ts"] == ACUM - 3 * H
    ok("controlul DB = API 8/8, o cifră stricată prinsă exact o dată; limitele efective; workerul")


def test_lipsa_si_numai_citire():
    from pariuai import radar_ceo_vedere as V
    h0 = hashlib.sha256(DB.read_bytes()).hexdigest()
    V.vedere(DB, "simulare", _ceo(), GEN, SETARI, ACUM)
    assert hashlib.sha256(DB.read_bytes()).hexdigest() == h0
    gol = Path(TMP) / "gol.db"
    sqlite3.connect(gol).close()
    v = V.vedere(gol, "simulare", {}, None, SETARI, ACUM)
    cel = [x for c in v["conturi"] for x in c["celule"]]
    assert v["acoperire"]["lipsa"] == 12 and all(x["text"] == "lipsă" and x["lipsa"] and x["valoare"] is None for x in cel), cel
    assert v["control"]["total"] == 0 and v["worker"]["stare"] == "lipsă"
    con = sqlite3.connect(gol)
    assert con.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] == 0
    con.close()
    nu = Path(TMP) / "nu_exista.db"
    assert V.vedere(nu, "simulare", {}, None, SETARI, ACUM) == {"exista": False, "as_of": ACUM} and not nu.exists()
    ok("lipsă ≠ zero (12/12 „lipsă” cu motivul); numai citire: baza neschimbată, nicio tabelă, nicio bază creată")


def test_ruta_si_panoul():
    from pariuai import radar_ceo_vedere as V
    src = (APP / "pariuai" / "web.py").read_text(encoding="utf-8")
    i = src.index("def _ceo_vedere")
    bloc = src[i:src.index("def ceo_vedere", i)]
    assert '"/api/ceo/vedere"' in src and "CAMPURI_LIMITE" in bloc
    assert not any(c in " ".join(V.CAMPURI_LIMITE) for c in ("key", "secret", "kraken", "anthropic", "alphavantage", "ntfy"))
    assert "radar_generatii.raport" not in bloc                     # nu recalculează generațiile (doar cache-ul)
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for a in ('id="ceoV"', 'id="cvH"', 'id="cvLim"', "/api/ceo/vedere", "data-cv=", "UI = API"):
        assert a in html, a
    for a in ('id="ceoK"', 'id="secAcad"', 'id="jDet"', 'id="jRows"', 'id="jStatus"', "data-istoric", 'id="secCeo"'):
        assert a in html, a
    assert html.index('id="ceoV"') < html.index('id="ceoK"')
    ok("ruta /api/ceo/vedere fără chei și fără recalcul; panoul: prima vedere deasupra căsuțelor, ancorele altor culoare")


if __name__ == "__main__":
    v = test_celulele()
    test_control_limite_worker(v)
    test_lipsa_si_numai_citire()
    test_ruta_si_panoul()
    print(f"\n{len(PASSED)}/4 verificări trecute")
