import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 14 — pagina CEO (MANDAT_COMPANIE §11), numai din registre, cu sursa și ora fiecărei cifre.

`radar_ceo.pagina` adună într-un singur loc ce cere §11 pentru pagina CEO și nu era în panou: scăderea de la vârf (acum
și maximă), costurile de la start (comisioane, funding, spread + alunecare) față de brut, tranzacțiile executate față de
scenariile și prognozele evaluate, expunerea brută / netă (cu acoperirea BTC), riscul deschis față de cel disponibil,
poarta pe cohorta primară, problemele (avertismente 24 h, controale cu deficiență, reconcilierea), experimentele și
vârsta fiecărui registru față de ritmul lui. Verifică fiecare cifră pe un registru sintetic cu valori cunoscute, că nu
scrie și nu creează tabele (nici pe o bază goală), ruta /api/ceo (fără nicio cheie în setările citite) și secțiunea din
panou, cu ancorele altor culoare neatinse. Date sintetice: verifică traseul cifrelor, nu rezultate economice.
Rulează: python tests/test_radar_14.py"""
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar14_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

PASSED = []
H = 3_600_000
M = 60_000
ACUM = 1_796_900_000_000 // H * H + 30 * M          # 30 de minute după o oră fixă
SETARI = {"mod": "simulare", "capital_simulare": 10000.0, "risc_pe_tranzactie_pct": 1.0, "stop_zilnic_pct": 3.0,
          "stop_total_pct": 10.0}
STARE = {"capital_inceput_zi": 10000.0, "maxim_simulare": 10200.0}
POZ = [{"simbol": "BTC/USD:USD", "side": 1, "size": 0.1, "entry": 49500.0, "stop": 49000.0},
       {"simbol": "ETH/USD:USD", "side": -1, "size": 2.0, "entry": 2050.0, "stop": 2100.0}]
ACOP = {"BTC/USD:USD": {"units": -0.02, "entry": 49800.0}}
PRET = {"BTC/USD:USD": 50000.0, "ETH/USD:USD": 2000.0}


def ok(m):
    PASSED.append(m)
    print("  ✔", m)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def make_db(path):
    from pariuai.store import Store
    st = Store(Path(path))
    con = st.conn
    eq = [(ACUM // 1000 - 4 * 3600, 10000.0), (ACUM // 1000 - 3 * 3600, 10200.0), (ACUM // 1000 - 2 * 3600, 9690.0),
          (ACUM // 1000 - 60, 9900.0)]
    con.executemany("INSERT INTO equity VALUES (?,?,?)", [(t, "simulare", v) for t, v in eq] + [(ACUM // 1000, "demo", 1.0)])
    con.execute("CREATE TABLE jurnal_contabil (id INTEGER PRIMARY KEY, ts INTEGER, mod TEXT, simbol TEXT, tip TEXT, "
                "suma_usd REAL, trade_id INTEGER, nota TEXT)")
    for tip, v in (("capital_initial", 10000.0), ("comision_intrare", -3.0), ("comision_iesire", -2.0),
                   ("acoperire_comision", -1.0), ("finantare", 4.0), ("acoperire_finantare", -0.5),
                   ("pnl_realizat", -20.0), ("acoperire_pnl", 5.0)):
        con.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd) VALUES (?,?,?,?,?)",
                    (ACUM - H, "simulare", "X", tip, v))
    con.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd) VALUES (?,?,?,?,?)",
                (ACUM, "demo", "X", "comision_intrare", -99.0))                      # alt mod: nu intră
    con.execute("CREATE TABLE executii (ts INTEGER, mod TEXT, simbol TEXT, trade_id INTEGER, faza TEXT, sens INTEGER, "
                "cantitate REAL, pret_ref REAL, mijloc REAL, sursa_mijloc TEXT, pret_executie REAL, spread REAL, "
                "cost_usd REAL, cost_model_usd REAL)")
    con.executemany("INSERT INTO executii (ts, mod, cost_usd) VALUES (?,?,?)",
                    [(ACUM, "simulare", 1.5), (ACUM, "simulare", 2.5), (ACUM, "demo", 50.0)])
    tr = [("A/USD:USD", "long", ACUM - 50 * H, ACUM - 44 * H, 10.0, "LONG (crește): semnal"),
          ("B/USD:USD", "short", ACUM - 30 * H, ACUM - 24 * H, -5.0, "SHORT (scade): semnal"),
          ("C/USD:USD", "long", ACUM - 20 * H, ACUM - 14 * H, -1.0, "[învățare] LONG"),
          ("D/USD:USD", "short", ACUM - 10 * H, ACUM - 4 * H, 2.0, "[învățare] SHORT"),
          ("E/USD:USD", "long", ACUM - 8 * H, ACUM - 2 * H, -3.0, "[învățare] LONG"),
          ("F/USD:USD", "short", ACUM - 1 * H, None, None, "[învățare] SHORT")]
    con.executemany("INSERT INTO trades (symbol, side, entry_ts, exit_ts, pnl, mode, why) VALUES (?,?,?,?,?,?,?)",
                    [(s, sd, e, x, p, "simulare", w) for s, sd, e, x, p, w in tr])
    con.execute("CREATE TABLE acoperire (ts INTEGER, symbol TEXT, delta REAL, price REAL, pnl REAL, fee REAL, mode TEXT)")
    con.executemany("INSERT INTO acoperire VALUES (?,?,?,?,?,?,?)", [(ACUM, "BTC", 0.01, 1, 0, 0, "simulare")] * 2)
    con.execute("CREATE TABLE studiu_pozitii (symbol TEXT, side INTEGER, t0 INTEGER, t1 INTEGER, ret REAL)")
    con.executemany("INSERT INTO studiu_pozitii VALUES (?,?,?,?,?)", [("A", 1, 1, 2, 0.0)] * 4 + [("A", 1, 1, None, 0.0)])
    # vârsta registrelor: lumânări proaspete, prețuri la minut întârziate, știri oprite, h 6 întârziat, levier lipsă
    con.execute("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", ("BTC/USD:USD", ACUM - 2 * H, 1, 1, 1, 1, 1))
    con.execute("CREATE TABLE candles_1m (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL)")
    con.execute("INSERT INTO candles_1m VALUES (?,?,?,?,?,?,?)", ("BTC/USD:USD", ACUM - 40 * M, 1, 1, 1, 1, 1))
    con.execute("INSERT INTO news (id, ts, received_ts) VALUES (?,?,?)", ("n1", ACUM - 5 * H, ACUM - 5 * H))
    con.execute("CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, "
                "brut_pb REAL, net_long_pb REAL, net_short_pb REAL)")
    con.executemany("INSERT INTO lab_scenarii (ts, symbol, h) VALUES (?,?,?)",
                    [(ACUM - 3 * H, "A", 1)] * 4 + [(ACUM - 10 * H, "A", 6)] * 3)
    con.execute("CREATE TABLE acad_scor (x INTEGER)")
    con.executemany("INSERT INTO acad_scor VALUES (?)", [(i,) for i in range(9)])
    con.execute("CREATE TABLE comp_oportunitati (x INTEGER)")
    con.executemany("INSERT INTO comp_oportunitati VALUES (?)", [(i,) for i in range(3)])
    con.execute("CREATE TABLE lab_tranzactii (x INTEGER)")
    con.executemany("INSERT INTO predictions (ts, symbol, evaluated) VALUES (?,?,?)", [(1, "A", 1)] * 5 + [(1, "A", 0)] * 2)
    # probleme: 2 avertismente identice și o eroare în 24 h, unul vechi (nu intră)
    con.executemany("INSERT INTO log VALUES (?,?,?)", [
        (ACUM // 1000 - 600, "warn", "Eroare temporară: krakenfutures 503"), (ACUM // 1000 - 300, "warn", "Eroare temporară: krakenfutures 503"),
        (ACUM // 1000 - 100, "error", "Ceva a căzut"), (ACUM // 1000 - 30 * 3600, "warn", "vechi"), (ACUM // 1000, "info", "ok")])
    con.execute("CREATE TABLE controale_test (zi TEXT, control TEXT, ts INTEGER, nume TEXT, populatie INTEGER, "
                "exceptii INTEGER, rezultat TEXT, detalii TEXT)")
    con.executemany("INSERT INTO controale_test VALUES (?,?,?,?,?,?,?,?)", [
        ("2026-12-09", "C3", 1, "Vechi", 1, 7, "deficiență", ""),
        ("2026-12-10", "C10", 2, "Continuitatea", 5, 1, "deficiență", ""),
        ("2026-12-10", "C2", 2, "Stopul se execută", 5, 2, "deficiență", ""),
        ("2026-12-10", "C9", 2, "Acoperirea BTC", 5, 4, "deficiență de proiectare", ""),
        ("2026-12-10", "C1", 2, "Stop pe poziție", 5, 0, "eficient", ""),
        ("2026-12-10", "C4", 2, "Stop zilnic", 5, 0, "dezactivat de Cosmin (demo)", "")])
    con.execute("CREATE TABLE reconciliere (ts INTEGER, mod TEXT, sold_registru REAL, numerar REAL, abatere REAL, "
                "inregistrari INTEGER, ok INTEGER)")
    con.executemany("INSERT INTO reconciliere VALUES (?,?,?,?,?,?,?)",
                    [(ACUM - 2 * H, "simulare", 1, 1, 0.0, 1, 1), (ACUM - H, "simulare", 1, 1, 0.5, 1, 0)])
    con.execute("CREATE TABLE acad_trials (trial_id TEXT, stare TEXT, creat_ts INTEGER, decizie_ts INTEGER)")
    con.executemany("INSERT INTO acad_trials VALUES (?,?,?,?)", [(f"t{i}", s, ACUM - H, None) for i, s in
                                                                  enumerate(["in_examinare"] * 5 + ["retras"] * 2 + ["promovat_cercetare"])])
    con.execute("CREATE TABLE lab_incercari (id INTEGER, ts INTEGER, verdict TEXT)")
    con.executemany("INSERT INTO lab_incercari VALUES (?,?,?)", [(1, 1, "activ"), (2, 2, "activ"), (3, 3, "slabă")])
    con.commit()
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.close()


def test_cifre(path):
    from pariuai import radar_ceo
    P = radar_ceo.pagina(path, "simulare", SETARI, STARE, POZ, ACOP, PRET, None, acum_ms=ACUM)
    K = P["capital"]
    assert K["capital"] == 9900.0 and K["varf"] == 10200.0, K
    assert K["scadere_acum_pct"] == round(100 * 300 / 10200, 2) and K["scadere_max_pct"] == 5.0, K
    assert K["scadere_max_la"] == (ACUM // 1000 - 2 * 3600) * 1000 and K["varf_ts"] == (ACUM // 1000 - 3 * 3600) * 1000
    C = P["costuri"]
    assert (C["comisioane"], C["finantare"], C["brut_realizat"], C["net_realizat"]) == (-6.0, 3.5, -15.0, -17.5), C
    assert C["spread_alunecare"] == 4.0 and C["executii"] == 2, C
    ok("scăderea de la vârf 2,94% acum / 5,00% maximă, la ora ei; costurile: comisioane −6, funding +3,5, brut −15, "
       "net −17,5; spread + alunecare 4 din 2 execuții (alt mod exclus)")
    E = P["expunere"]
    assert (E["long_usd"], E["short_usd"], E["acoperire_short_usd"]) == (5000.0, 4000.0, 1000.0), E
    assert E["bruta_usd"] == 10000.0 and E["neta_usd"] == 0.0 and E["bruta_pct"] == round(100 * 10000 / 9900, 1), E
    assert E["risc_deschis_usd"] == 300.0, E                                          # (50000−49000)·0,1 + (2100−2000)·2
    R = P["risc"]
    assert (R["prag_zi"], R["ramas_zi_usd"], R["prag_total"], R["ramas_total_usd"]) == (9700.0, 200.0, 9180.0, 720.0), R
    assert R["risc_pe_tranzactie_usd"] == 99.0 and R["limite_active"] is True, R
    ok("expunerea 10.000 brută (101,0% din capital) și 0 netă, cu acoperirea BTC; riscul deschis 300 până la stopuri; "
       "rămas 200 azi și 720 total, aceleași praguri ca motorul")


def test_executie_si_poarta(path):
    from pariuai import radar_ceo, contabilitate_poarta
    P = radar_ceo.pagina(path, "simulare", SETARI, STARE, [], {}, {}, None, acum_ms=ACUM)
    X = P["executie"]
    assert X["executate"] == {"primare": 2, "primare_deschise": 0, "primare_long": 1, "primare_short": 1, "invatare": 3,
                              "invatare_deschise": 1, "acoperire": 2, "studiu": 4}, X["executate"]
    assert X["evaluate"] == {"scenarii": 7, "prognoze_scorate": 9, "idei_companie": 3, "predictii_verificate": 5,
                             "tranzactii_laborator": 0}, X["evaluate"]
    assert X["tranzactii_total"] == 6 and X["evaluate_total"] == 19, X
    po = X["poarta"]
    ro = _ro(path)
    c = contabilitate_poarta.cohorta(ro, "simulare")
    ro.con.close()
    assert po["primare"] == c["primare"] == 2 and po["lipsesc"] == 618 and po["pnl_long"] == 10.0 and po["pnl_short"] == -5.0
    assert po["ultima_primara_ts"] == ACUM - 30 * H, po                               # ultima intrare fără „[învățare]”
    ok("executate 6 (2 primare L/S, 4 de învățare) față de 19 evaluate; poarta 2/620 identică cu "
       "contabilitate_poarta.cohorta; ultima intrare primară acum 30 h")


def _ro(path):
    from pariuai import radar_ceo
    return radar_ceo._Ro(radar_ceo._con(path))


def test_probleme_sistem(path):
    from pariuai import radar_ceo
    P = radar_ceo.pagina(path, "simulare", SETARI, STARE, [], {}, {}, None, acum_ms=ACUM)
    Pr = P["probleme"]
    assert Pr["avertismente_24h"] == 2 and Pr["erori_24h"] == 1, Pr
    u = {x["mesaj"]: x["n"] for x in Pr["ultimele"]}
    assert u == {"Ceva a căzut": 1, "Eroare temporară: krakenfutures 503": 2}, u
    assert [c["control"] for c in Pr["controale"]] == ["C2", "C9", "C10"] and Pr["controale_zi"] == "2026-12-10", Pr
    assert Pr["controale_total"] == 5 and Pr["reconciliere"] == {"ts": ACUM - H, "ok": False, "abatere": 0.5}, Pr
    Ex = P["experimente"]
    assert Ex["academie"]["stari"] == {"in_examinare": 5, "retras": 2, "promovat_cercetare": 1}, Ex
    assert Ex["laborator"]["total"] == 3 and Ex["laborator"]["verdicte"]["activ"] == 2, Ex
    S = {s["cheie"]: s for s in P["sistem"]}
    assert S["lumanari"]["stare"] == "proaspăt" and S["lumanari"]["varsta_min"] == 60.0, S["lumanari"]
    assert S["pret_1m"]["stare"] == "întârziat" and S["pret_1m"]["varsta_min"] == 39.0, S["pret_1m"]
    assert S["stiri"]["stare"] == "oprit" and S["stiri"]["varsta_min"] == 300.0, S["stiri"]
    assert S["scenarii_h1"]["stare"] == "proaspăt" and S["scenarii_h1"]["varsta_min"] == 120.0, S["scenarii_h1"]
    assert S["scenarii_h6"]["stare"] == "întârziat" and S["scenarii_h6"]["varsta_min"] == 240.0, S["scenarii_h6"]
    assert S["levier"]["stare"] == "lipsă" and S["capital"]["stare"] == "proaspăt", (S["levier"], S["capital"])
    assert P["sistem_rezumat"]["lipsă"] >= 1 and sum(P["sistem_rezumat"].values()) == len(radar_ceo.SURSE)
    ok("probleme: 2 avertismente (comasate) + 1 eroare în 24 h, controalele C2 / C9 / C10 cu deficiență în ziua cea mai "
       "nouă, reconcilierea cu abatere; experimentele; vârsta registrelor: proaspăt / întârziat / oprit / lipsă exact")


def test_birouri():
    from pariuai import radar_ceo
    comp = {"birouri": [{"desk": d, "nume": d, "contributie_pb": v, "pozitii_evaluate": 1} for d, v in
                        (("C01", -30.0), ("C02", 12.5), ("E03", 40.0), ("R01", -5.0), ("I01", None))],
            "total": {"net_companie_pb_pe_bara": -1.0}, "ultimul_ciclu": ACUM}
    B = radar_ceo._birouri(comp)
    assert [b["desk"] for b in B["sus"]] == ["E03", "C02", "R01"] and [b["desk"] for b in B["jos"]] == ["C01", "R01", "C02"]
    assert B["suma_pb"] == 17.5 and radar_ceo._birouri(None) == {"exista": False}
    ok("birourile: primele și ultimele 3 după contribuție, Σ = suma contribuțiilor; fără companie: lipsă, nu zero")


def test_doar_citire(path):
    from pariuai import radar_ceo
    h0 = sha(path)
    radar_ceo.pagina(path, "simulare", SETARI, STARE, POZ, ACOP, PRET, None, acum_ms=ACUM)
    assert sha(path) == h0
    gol = os.path.join(TMP, "gol.db")
    sqlite3.connect(gol).close()
    P = radar_ceo.pagina(gol, "simulare", SETARI, {}, [], {}, {}, None, acum_ms=ACUM)
    con = sqlite3.connect(gol)
    n = con.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0]
    con.close()
    assert n == 0 and P["capital"] == {"exista": False} and P["costuri"] == {"exista": False}
    assert all(s["stare"] == "lipsă" for s in P["sistem"]) and P["executie"]["tranzactii_total"] == 0
    assert radar_ceo.pagina(os.path.join(TMP, "nu_exista.db"))["exista"] is False
    assert not os.path.exists(os.path.join(TMP, "nu_exista.db"))
    ok("numai citire: baza rămâne identică octet cu octet; pe o bază goală nu creează nicio tabelă (totul „lipsă”); "
       "o bază inexistentă nu e creată")


def test_web_si_panou(path):
    from pariuai import radar_ceo
    from pariuai.web import create_app
    assert all("key" not in k and "secret" not in k for k in radar_ceo.CAMPURI_SETARI)

    class E:
        pass
    e = E()
    e.store = E()
    e.store.path = path
    e.broker = E()
    e.broker.mode = "simulare"
    e.broker.positions = {p["simbol"]: {k: v for k, v in p.items() if k != "simbol"} for p in POZ}
    e.broker.hedges = ACOP
    e.prices = PRET
    e.s = dict(SETARI, kraken_api_key="NU-SE-CITESTE", kraken_api_secret="NU-SE-CITESTE")
    e.state = STARE
    app = create_app(e)
    routes = {r.path: r for r in app.routes if hasattr(r, "path")}
    for r in ("/api/ceo", "/api/companie", "/api/birou", "/api/academie/verificare", "/api/pnl", "/api/radar"):
        assert r in routes, r
    body = routes["/api/ceo"].endpoint().body
    d = json.loads(body)
    assert "NU-SE-CITESTE" not in body.decode("utf-8") and d["exista"] and d["expunere"]["bruta_usd"] == 10000.0, d
    assert d["executie"]["poarta"]["primare"] == 2 and len(d["sistem"]) == len(radar_ceo.SURSE)
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for a in ('id="secCeo"', 'id="ceoK"', 'id="ceoSis"', 'id="ceoInfo"', "function renderCeo", "get('/api/ceo')",
              "loadCeo(); setInterval(loadCeo, 60000);", ".ceo{display:grid;grid-template-columns:repeat(5,minmax(0,1fr))"):
        assert a in html, a
    assert html.index('id="secCeo"') < html.index('id="secAcad"')                     # sub cifrele de sus, înaintea academiei
    for a in ("function loadAcad", 'id="acVer"', 'id="secComp"', "get('/api/companie')", "get('/api/birou?d='", 'id="secGen"',
              'id="tLab"', 'id="secMiscari"', 'id="pnlSub"', "loadState(); loadRadar();", "setInterval(loadProb",
              'id="detaliu"', 'id="secRetea"', 'id="secTrz"'):
        assert a in html, a
    ok("ruta /api/ceo (fără nicio cheie în răspuns, setările citite = 5 câmpuri de risc); secțiunea „Pagina CEO” sub "
       "cifrele de sus; ancorele altor culoare rămân")


if __name__ == "__main__":
    print("Radar 14 — pagina CEO (MANDAT_COMPANIE §11), numai din registre")
    try:
        path = os.path.join(TMP, "ceo.db")
        make_db(path)
        test_cifre(path)
        test_executie_si_poarta(path)
        test_probleme_sistem(path)
        test_birouri()
        test_doar_citire(path)
        test_web_si_panou(path)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"Toate cele {len(PASSED)} verificări au trecut.")
