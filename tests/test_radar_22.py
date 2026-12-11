import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 22 — S6 (MANDATUL 06 §5): fișa poziției dominante pe fiecare cont, cu motivul și riscul în USD.

Verifică pe registre sintetice, cifră cu cifră:
- pierderea la stop cu costuri = exact formula brokerului (`PaperBroker.risc_la_stop`), desfăcută pe componente cu Σ = total;
  de acum până la stop fără comisionul de intrare (plătit deja);
- contul primar: dominanta = cel mai mare noțional la prețul de acum, ponderea în brut și în capital, traseul (motiv, reducerea
  scrisă, execuția din `executii`), controlul poziții = tranzacții deschise;
- contul firmei, scris de codul REAL `company.positions.decide`: două birouri LONG 8% + 8% pe X (CIO 16%) → CRO 10% (plafonul),
  reducerea de 6% din capital în USD, ideile vii cu soarta lor, execuția (spread + comision), poziția, ponderea în brut;
  restul de rotunjire sub 1 USD nu e dominant; scenariul fără stop (2σ până la termen) din σ cunoscut;
- controlul DB = API pe date corecte = total; un brut stricat în `pm_marcaje` e prins exact o dată;
- cotația barei rescrisă în `spread_istoric` după decizie: marcajul rămâne cel al deciziei (`pm_tinte.pret_ref`), rescrierea e numărată;
- numai citire: baza identică octet cu octet; baza goală = CASH / lipsă fără tabele create; nicio bază creată;
- ruta /api/ceo/dominanta fără chei; panoul are blocul; CSS-ul nou fără culori fixe.
Rulează: python tests/test_radar_22.py"""
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar22_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

PASSED = []
H = 3_600_000
ZI = 24 * H
T0 = 1_796_860_800_000 // ZI * ZI + 10 * ZI     # o bară întreagă, ziua 10
M = T0 + 8 * ZI                                 # bara deciziei firmei (după 8 zile de cotații)
ACUM = M + 30 * 60_000
DB = Path(TMP) / "memorie.db"
R_LOG = 0.01                                    # randamentele orare ale lui X: ±1% alternativ → σ cunoscut


def ok(nume):
    PASSED.append(nume)
    print("OK  ", nume)


def _sha(p=DB):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _baza():
    from pariuai.company import positions as P
    con = sqlite3.connect(DB)
    con.executescript("""
    CREATE TABLE trades (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER,
      entry REAL, stop REAL, target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT);
    CREATE TABLE executii (ts INTEGER, mod TEXT, simbol TEXT, trade_id INTEGER, faza TEXT, sens INTEGER, cantitate REAL, pret_ref REAL,
      mijloc REAL, sursa_mijloc TEXT, pret_executie REAL, spread REAL, cost_usd REAL, cost_model_usd REAL);
    CREATE TABLE inregistrari (ts INTEGER, symbol TEXT, last REAL, mark REAL, spread REAL, funding REAL, oi REAL, vol24 REAL, PRIMARY KEY (ts, symbol));
    CREATE TABLE equity (ts INTEGER, mode TEXT, equity REAL, PRIMARY KEY (ts, mode));
    CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));
    """)
    # contul primar: AAA LONG 10 @ 100, stop 99 (noțional 1.000); BBB SHORT 2 @ 50, stop 51 (noțional 100)
    why = "[învățare] LONG (crește): E_net +12.0 pb | semnal AI +0.40 (pragul 0.35), 3 voci de acord | ieșire la stop sau după 6 h | risc 25% din normal"
    con.execute("INSERT INTO trades (id, symbol, side, size, leverage, entry_ts, entry, stop, mode, why) VALUES (1,'AAA/USD:USD','long',10,3,?,100,99,'simulare',?)",
                (ACUM - 2 * H, why))
    con.execute("INSERT INTO trades (id, symbol, side, size, leverage, entry_ts, entry, stop, mode, why) VALUES (2,'BBB/USD:USD','short',2,3,?,50,51,'simulare','SHORT')",
                (ACUM - H,))
    con.execute("INSERT INTO trades (id, symbol, side, size, leverage, entry_ts, entry, stop, exit_ts, exit, mode, why) VALUES "
                "(3,'CCC/USD:USD','long',100,3,?,10,9,?,11,'simulare','închisă')", (ACUM - 5 * H, ACUM - 4 * H))
    con.execute("INSERT INTO executii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (ACUM - 2 * H, "simulare", "AAA/USD:USD", 1, "intrare", 1, 10, 99.9, 99.95, "cotatie", 100.0, 0.001, 0.55, 0.6))
    con.execute("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", (ACUM - H, "AAA/USD:USD", 101, 101, 0.001, 0, 1e6, 1e6))
    con.execute("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", (ACUM - H, "BBB/USD:USD", 49, 49, 0.002, 0, 1e6, 1e6))
    con.execute("INSERT INTO equity VALUES (?,?,?)", (ACUM - 60_000, "simulare", 10_000.0))
    # cotațiile firmei: X alternează ±1% (log) pe 8 zile; Y constant; Z constant
    x = 100.0
    for k in range(8 * 24 + 1):
        ts = T0 + k * H
        if k:
            x *= math.exp(R_LOG if k % 2 else -R_LOG)
        con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", ("X/USD:USD", ts, x * 0.999, x * 1.001, 0.002))
        con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", ("Y/USD:USD", ts, 9.99, 10.01, 0.002))
        con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", ("Z/USD:USD", ts, 0.99, 1.01, 0.02))
    con.commit()
    P.migreaza(con)
    cont = "firma:candidat"
    cot = lambda T: {s: (b, a, T) for s, b, a in con.execute("SELECT symbol, bid, ask FROM spread_istoric WHERE ts=?", (T,))}
    # bara M−1h: Z, o idee mică (rămâne o poziție de 1e-7 după o reducere = rest de rotunjire); bara M: X de la două birouri + Y
    P.decide(con, cont, M - H, [{"desk": "C09", "symbol": "Z/USD:USD", "sens": 1, "pondere": 0.0000001, "sursa": "coord-g1"}], cot(M - H))
    P.decide(con, cont, M, [{"desk": "C01", "symbol": "X/USD:USD", "sens": 1, "pondere": 0.08, "sursa": "coord-g1"},
                            {"desk": "C02", "symbol": "X/USD:USD", "sens": 1, "pondere": 0.08, "sursa": "coord-g1"},
                            {"desk": "C03", "symbol": "Y/USD:USD", "sens": -1, "pondere": 0.05, "sursa": "coord-g1"}], cot(M))
    con.commit()
    con.close()


def test_formula_stop():
    from pariuai import radar_dominanta as R
    from pariuai.broker import PaperBroker
    r = R.pierdere_la_stop(1, 10, 100, 99, 0.001)
    # ieșirea la stop: 99 × (1 − 0,0003 − 0,0005) = 98,9208; mișcarea 10; spread + alunecare 0,792; comisioane 0,5 + 0,494604
    assert abs(r["pret_iesire"] - 98.9208) < 1e-9 and abs(r["miscare_usd"] - 10) < 1e-9 and abs(r["spread_alunecare_usd"] - 0.792) < 1e-9, r
    assert abs(r["comision_intrare_usd"] - 0.5) < 1e-12 and abs(r["comision_iesire_usd"] - 0.494604) < 1e-9, r
    assert abs(r["total_usd"] - 11.786604) < 1e-9, r
    assert abs(sum(v for k, v in r.items() if k.endswith("_usd") and k != "total_usd") - r["total_usd"]) < 1e-12
    b = object.__new__(PaperBroker)
    for p, spr in (({"side": 1, "size": 10, "entry": 100, "stop": 99, "notional": 1000}, 0.001),
                   ({"side": -1, "size": 2, "entry": 50, "stop": 51, "notional": 100}, 0.002),
                   ({"side": 1, "size": 3.7, "entry": 12.5, "stop": 12.1, "notional": 46.25}, 0.0)):
        ref = PaperBroker.risc_la_stop(b, "S", p, spread=spr)
        mine = R.pierdere_la_stop(p["side"], p["size"], p["entry"], p["stop"], spr, p["notional"])["total_usd"]
        assert abs(ref - mine) < 1e-9, (p, ref, mine)
    a = R.pierdere_la_stop(1, 10, 100, 99, 0.001, de_la=101)
    assert abs(a["miscare_usd"] - 20) < 1e-9 and a["comision_intrare_usd"] == 0 and abs(a["total_usd"] - (20 + 0.792 + 0.494604)) < 1e-9, a
    ok("pierderea la stop = formula brokerului (3 cazuri, LONG și SHORT): 11,786604 USD; Σ componente = total; de la 101: 21,286604")


def test_primar():
    from pariuai import radar_dominanta as R
    v = R.fisa(DB, "simulare", None, {"AAA/USD:USD": 101.0, "BBB/USD:USD": 49.0}, ACUM)
    c = v["conturi"][0]
    assert c["cheie"] == "primar" and c["pozitii"] == 2 and abs(c["brut_usd"] - 1108.0) < 1e-9, c
    D = c["dominanta"]
    assert D["symbol"] == "AAA/USD:USD" and D["sens"] == "LONG" and abs(D["notional_usd"] - 1010.0) < 1e-9, D
    assert D["pondere_brut_pct"] == round(100 * 1010 / 1108, 1) and D["pondere_capital_pct"] == 10.1, D
    assert abs(D["pnl_nerealizat_usd"] - 10.0) < 1e-9, D
    rs = D["risc"]
    assert rs["fel"] == "stop" and rs["pierdere_la_stop_usd"] == 11.79 and rs["spread_pb"] == 10.0, rs
    assert rs["de_acum_la_stop_usd"] == round(20 + 0.792 + 0.494604, 2) and rs["distanta_stop_pb"] == 100.0, rs
    pasi = [t["pas"] for t in D["traseu"]]
    assert pasi == ["recomandare", "țintă", "reducere", "execuție", "poziție"], pasi
    assert D["traseu"][0]["text"].startswith("[învățare] LONG") and D["traseu"][2]["text"] == "risc 25% din normal", D["traseu"]
    assert D["traseu"][3]["text"] == "intrare la 100 față de mijloc 99,95, spread 10,0 pb, cost 0,5500 USD", D["traseu"][3]
    assert D["traseu"][4]["text"] == "LONG 10 × 101 = 1.010,00 USD", D["traseu"][4]
    # prețul motorului lipsă → ultimul mark din `inregistrari`
    v2 = R.fisa(DB, "simulare", None, {}, ACUM)
    assert v2["conturi"][0]["dominanta"]["sursa_pret"].startswith("inregistrari") and v2["conturi"][0]["dominanta"]["pret_acum"] == 101.0
    # pozițiile date de broker: la fel, plus controlul poziții = tranzacții deschise
    poz = {"AAA/USD:USD": {"side": 1, "size": 10, "entry": 100, "stop": 99, "notional": 1000, "risk_usd": 11.5, "trade_id": 1, "why": "x"},
           "BBB/USD:USD": {"side": -1, "size": 2, "entry": 50, "stop": 51, "notional": 100, "risk_usd": 2.2, "trade_id": 2, "why": "y"}}
    v3 = R.fisa(DB, "simulare", poz, {"AAA/USD:USD": 101.0, "BBB/USD:USD": 49.0}, ACUM)
    assert v3["conturi"][0]["dominanta"]["risc"]["risc_scris_broker_usd"] == 11.5
    k = {x["cifra"]: x["ok"] for x in v3["control"]["verificari"]}
    assert k.get("primar: poziții = tranzacții deschise") is True and k.get("primar AAA: mărimea = trades.size") is True, k
    ok("contul primar: AAA dominantă 1.010 USD = 91,2% din brut, 10,1% din capital, P&L +10; la stop −11,79 (de acum −21,29); traseul în 5 pași")


def test_firma():
    from pariuai import radar_dominanta as R
    from pariuai.company import positions as P
    v = R.fisa(DB, "simulare", None, {"AAA/USD:USD": 101.0, "BBB/USD:USD": 49.0}, ACUM)
    c = v["conturi"][1]
    assert c["cheie"] == "firma:candidat" and c["exista"] and c["marcaj_ts"] == M, c
    D = c["dominanta"]
    con = sqlite3.connect(DB)
    bx, ax = con.execute("SELECT bid, ask FROM spread_istoric WHERE symbol='X/USD:USD' AND ts=?", (M,)).fetchone()
    con.close()
    mx = (bx + ax) / 2
    cap = 10_000.0                           # primul marcaj: comisionul și restul lui Z abia îl ating
    assert D["symbol"] == "X/USD:USD" and D["sens"] == "LONG", D
    t = D["tinta"]
    # CIO = 8% + 8% din capital; CRO = plafonul de 10%; reducerea = 6% din capital, în USD la mijloc
    assert abs(t["tinta_cio"] * mx - 0.16 * cap) < 0.05 and abs(t["tinta_cro"] * mx - 0.10 * cap) < 0.05, t
    assert t["verdict"] == "redus" and "plafonul pe poziție" in t["motiv"] and abs(t["reducere_cro_usd"] - 0.06 * cap) < 0.05, t
    assert abs(D["notional_usd"] - 0.10 * cap) < 0.05 and abs(D["pondere_capital_pct"] - 10.0) < 0.01, D
    assert abs(D["pondere_brut_pct"] - round(100 * 1000 / 1500, 1)) < 0.11, D       # X 1.000 din X 1.000 + Y 500 (+ Z ~0)
    assert len(D["idei"]) == 2 and {i["desk"] for i in D["idei"]} == {"C01", "C02"} and all(i["soarta"] == "redusa" for i in D["idei"]), D["idei"]
    ex = D["executii"]
    assert len(ex) == 1 and ex[0]["pret"] == ax and abs(ex[0]["spread_usd"] - abs(ex[0]["cantitate"]) * (ax - mx)) < 1e-4, ex
    assert abs(ex[0]["comision_usd"] - abs(ex[0]["cantitate"]) * ax * P.COMISION) < 1e-4, ex
    assert [x["pas"] for x in D["traseu"]] == ["recomandare", "țintă CIO", "reducere CRO", "execuție", "poziție"]
    assert re.search(r"\(−(600,00|599,9\d) USD\)", D["traseu"][2]["text"]), D["traseu"][2]
    assert D["traseu"][4]["text"].endswith("= 1.000,00 USD") or D["traseu"][4]["text"].endswith("= 999,99 USD"), D["traseu"][4]
    # restul de rotunjire al lui Z (sub 1 USD) nu e dominant și nu e numărat ca poziție
    assert c["resturi_rotunjire"] >= 0 and all(a["symbol"] != "Z/USD:USD" or a["notional_usd"] >= 1 for a in c["alte"])
    # fără stop: costul ieșirii acum + scenariul 2σ până la termen, cu σ cunoscut (±1% alternativ → σ ≈ 1,0026%)
    rs = D["risc"]
    # fereastra: 7 zile până la marcaj inclusiv = 168 de cotații → 167 de randamente ±1%, alternând (84 × −1%, 83 × +1% sau invers)
    con = sqlite3.connect(DB)
    mids = [(b + a) / 2 for b, a in con.execute("SELECT bid, ask FROM spread_istoric WHERE symbol='X/USD:USD' AND ts>? AND ts<=? ORDER BY ts", (M - 7 * ZI, M))]
    con.close()
    rr = [math.log(mids[i] / mids[i - 1]) for i in range(1, len(mids))]
    assert len(rr) == 167 and all(abs(abs(x) - R_LOG) < 1e-9 for x in rr), len(rr)
    mu = sum(rr) / len(rr)
    sig = math.sqrt(sum((x - mu) ** 2 for x in rr) / (len(rr) - 1))
    assert rs["fel"] == "fără stop" and abs(rs["sigma_orar_pct"] - round(100 * sig, 3)) < 0.002, rs
    assert rs["ore_pana_la_termen"] == 6.0, rs
    q = D["cantitate"]
    sc = abs(q) * mx * (1 - math.exp(-2 * sig * math.sqrt(6)))
    assert abs(rs["scenariu_2sigma_usd"] - round(sc, 2)) < 0.006 and rs["randamente_sigma"] == 167, (rs, sc)
    ci = abs(q) * (mx - bx) + abs(q) * bx * P.COMISION
    assert abs(rs["cost_iesire_acum_usd"] - ci) < 1e-3, (rs, ci)
    # al doilea cont al firmei nu există în registru: „lipsă” cu motivul, nu zero
    assert v["conturi"][2]["exista"] is False and "marcaj" in v["conturi"][2]["motiv"], v["conturi"][2]
    ok("firma (positions.decide real): X CIO 16% → CRO 10%, −600 USD, ponderea 66,7% din brut, execuția = ask, spreadul și comisionul exacte; σ, 2σ·√6 h și ieșirea exacte")


def test_control():
    from pariuai import radar_dominanta as R
    v = R.fisa(DB, "simulare", None, {}, ACUM)
    C = v["control"]
    assert C["total"] >= 6 and C["ok"] == C["total"], C
    stricat = Path(TMP) / "stricat.db"
    shutil.copy(DB, stricat)
    con = sqlite3.connect(stricat)
    con.execute("UPDATE pm_marcaje SET brut = brut + 5 WHERE cont='firma:candidat' AND ts=?", (M,))
    con.commit(); con.close()
    C2 = R.fisa(stricat, "simulare", None, {}, ACUM)["control"]
    rau = [x["cifra"] for x in C2["verificari"] if not x["ok"]]
    assert rau == ["firma:candidat: brutul refăcut = pm_marcaje.brut"], rau
    ok(f"controlul DB = API {C['ok']}/{C['total']} pe date corecte; brutul stricat cu 5 USD prins exact o dată")


def test_cotatia_rescrisa_dupa_decizie():
    """Rândul barei din `spread_istoric` rescris DUPĂ decizie (cotația vie → istoricul orei încheiate): marcajul rămâne
    cel al deciziei (`pm_tinte.pret_ref` = `pm_marcaje`), iar rescrierea e numărată (pe stație, 10.12 20:00: 17 cotații)."""
    from pariuai import radar_dominanta as R
    rescris = Path(TMP) / "rescris.db"
    shutil.copy(DB, rescris)
    con = sqlite3.connect(rescris)
    con.execute("UPDATE spread_istoric SET bid = bid * 0.99, ask = ask * 0.99 WHERE symbol='X/USD:USD' AND ts=?", (M,))
    con.commit(); con.close()
    a = R.fisa(DB, "simulare", None, {}, ACUM)
    b = R.fisa(rescris, "simulare", None, {}, ACUM)
    ca, cb = a["conturi"][1], b["conturi"][1]
    assert cb["brut_usd"] == ca["brut_usd"] == cb["brut_marcaj_usd"], (ca["brut_usd"], cb["brut_usd"], cb["brut_marcaj_usd"])
    assert cb["dominanta"]["notional_usd"] == ca["dominanta"]["notional_usd"] and cb["dominanta"]["pret_marcaj"] == ca["dominanta"]["pret_marcaj"]
    assert [r["symbol"] for r in cb["cotatii_rescrise"]] == ["X/USD:USD"] and cb["cotatii_rescrise"][0]["abatere_pb"] == -100.0, cb["cotatii_rescrise"]
    assert ca["cotatii_rescrise"] == []
    assert b["control"]["ok"] == b["control"]["total"], [x for x in b["control"]["verificari"] if not x["ok"]]
    ok("cotația barei rescrisă după decizie (−100 pb): marcajul rămâne cel al deciziei (= pm_marcaje), rescrierea e numărată; DB = API complet")


def test_numai_citire_si_lipsa():
    from pariuai import radar_dominanta as R
    h0 = _sha()
    R.fisa(DB, "simulare", None, {}, ACUM)
    assert _sha() == h0, "baza s-a schimbat"
    gol = Path(TMP) / "gol.db"
    sqlite3.connect(gol).close()
    F = R.fisa(gol, "simulare", None, {}, ACUM)
    assert F["exista"] and F["conturi"][0]["dominanta"] is None and "CASH" in F["conturi"][0]["mesaj"], F
    assert all(c["exista"] is False for c in F["conturi"][1:]), F
    assert sqlite3.connect(gol).execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] == 0
    nu = Path(TMP) / "nu_exista.db"
    assert R.fisa(nu)["exista"] is False and not nu.exists()
    ok("numai citire: baza identică octet cu octet; baza goală = CASH / lipsă fără tabele create; nicio bază creată")


def test_rute_si_panou():
    web = (APP / "pariuai" / "web.py").read_text(encoding="utf-8")
    i = web.index('@app.get("/api/ceo/dominanta")')
    bloc = web[i:web.index("@app.get", i + 10)]
    assert "radar_dominanta.fisa" in bloc, bloc[:200]
    for interzis in ("api_key", "secret", "keyring", "chei"):
        assert interzis not in bloc.lower(), interzis
    src = (APP / "pariuai" / "radar_dominanta.py").read_text(encoding="utf-8")
    assert "mode=ro" in src and "keyring" not in src and "INSERT" not in src.upper().replace("INSERT_", "")
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for anc in ('id="domH"', 'id="domD"', "/api/ceo/dominanta", "function renderCd", 'id="cbD"', 'id="ciD"', 'id="ceoV"'):
        assert anc in html, anc
    css = html[html.index("/* [RADAR] S6 (MANDATUL 06 §5)"):html.index(".g84{")]
    assert not re.search(r":[^;{}]*#[0-9a-fA-F]{3,6}\b|rgba?\(", css), "culoare fixă în CSS-ul nou"   # numai valori de culoare (#cbD e un id)
    ok("ruta /api/ceo/dominanta fără chei, modul read-only; panoul: blocul poziției dominante; CSS-ul nou fără culori fixe")


if __name__ == "__main__":
    _baza()
    test_formula_stop()
    test_primar()
    test_firma()
    test_control()
    test_cotatia_rescrisa_dupa_decizie()
    test_numai_citire_si_lipsa()
    test_rute_si_panou()
    print(f"\n{len(PASSED)} verificări trecute (Radar 22).")
