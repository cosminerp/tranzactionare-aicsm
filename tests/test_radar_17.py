import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 17 — pagina CRO / CFO / Audit (MANDAT_COMPANIE §11): controale, alerte, veto, reconciliere, blocaje, incidente,
status validare, numai din registre, cu sursa și ora fiecărui bloc.

Verifică pe registre sintetice cu valori cunoscute:
- CFO: contul companiei scris de codul real al [CONT] (`finance.inregistreaza`), apoi citit: equity = 10.000 + Σ tranșa ×
  w_cro × realizat (calculat de mână), netul pe birou, identitățile 6/6; reconcilierea demo pe 24 h (fără rândul vechi);
- CRO: verdictele (aprobat / redus / blocat), veto, motivele, conflictele, pozițiile reduse / blocate, starea de risc;
- Audit: controalele zilei în ordinea C0…C12, clasa fiecărui rezultat, istoricul pe zile, raportul semnat;
- alertele: grupate pe mesaj cu cifrele înlocuite, fără info și fără cele mai vechi de 24 h, erorile primele;
- incidentele supraveghetorului (respinsă, cădere, pornire) și blocajele active (stopul companiei, veto, pauza demo, poarta);
- controlul DB = API: 8/8 pe date corecte; o cifră schimbată în răspuns e prinsă;
- pagina CEO nu mai spune „lipsă: equity-ul companiei” când registrul K2 există și arată equity-ul lui;
- numai citire (baza identică octet cu octet, nicio tabelă pe o bază goală, nicio bază creată);
- ruta /api/control fără nicio cheie și secțiunea din panou, cu ancorele altor culoare neatinse.
Rulează: python tests/test_radar_17.py"""
import copy
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar17_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

PASSED = []
H = 3_600_000
T = 1_796_900_000_000 // H * H
ACUM = T + 30 * 60_000
POARTA = {"trecut": False, "verificari": [{"cerinta": "Minimum 90 de zile de simulare (protocol)", "valoare": "3 zile", "ok": False},
                                          {"cerinta": "Scăderea maximă sub 7%", "valoare": "4.7%", "ok": True},
                                          {"cerinta": "Limitele de pierdere active", "valoare": "100% / 100%", "ok": False}],
          "cohorta": {"primare": 5, "minim_primare": 620}, "cat_mai_lipseste": "87 de zile"}
STARE = {"pauza_pana_la": (ACUM + H) / 1000, "oprit_total": False}


def ok(m):
    PASSED.append(m)
    print("  OK", m)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def make_db(path):
    from pariuai.company import finance
    con = sqlite3.connect(path)
    con.executescript("""
    CREATE TABLE comp_cicluri (ts INTEGER PRIMARY KEY, brut_cio REAL, brut_cro REAL, verdict TEXT, motive TEXT, conflicte TEXT,
      motiv_cio TEXT, limite TEXT, n_eligibile INTEGER, scris_la INTEGER, net_companie_pb REAL, net_generatie_pb REAL,
      net_aleator_pb REAL, aleator_p REAL, evaluat_la INTEGER);
    CREATE TABLE comp_portofoliu (ts INTEGER, symbol TEXT, sens INTEGER, desk TEXT, mu_pb REAL, w_cio REAL, w_cro REAL,
      realizat_pb REAL, PRIMARY KEY (ts, symbol, sens));
    CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, brut_pb REAL, fund_pb REAL, sp0 REAL, sp1 REAL);
    CREATE TABLE comp_risc (ts INTEGER PRIMARY KEY, equity REAL, varf REAL, pierdere_zi_pct REAL, pierdere_totala_pct REAL,
      expunere_deschisa REAL, expunere_noua REAL, beta_net REAL, stres_btc_jos_pct REAL, stres_btc_sus_pct REAL, stop_zi INTEGER,
      stop_total INTEGER, stop_zilnic_pct REAL, stop_total_pct REAL, pozitii_vii INTEGER, cicluri_maturizate INTEGER,
      cicluri_inregistrate INTEGER, limite TEXT, scris_la INTEGER);
    CREATE TABLE controale_test (zi TEXT, control TEXT, ts INTEGER, nume TEXT, populatie INTEGER, exceptii INTEGER,
      rezultat TEXT, detalii TEXT, PRIMARY KEY (zi, control));
    CREATE TABLE comp_audit (zi TEXT PRIMARY KEY, calculat_la INTEGER, reguli TEXT, cod_sha TEXT, date_sha TEXT, raport_sha TEXT,
      n_incercari INTEGER, rezumat TEXT);
    CREATE TABLE log (ts INTEGER, level TEXT, msg TEXT);
    CREATE TABLE reconciliere (ts INTEGER, mod TEXT, sold_registru REAL, numerar REAL, abatere REAL, inregistrari INTEGER, ok INTEGER);
    CREATE TABLE lab_examen2_sigiliu (trial_id TEXT PRIMARY KEY, analyst_id TEXT, model TEXT, versiune TEXT, amprenta TEXT,
      consultat_la INTEGER, de_la INTEGER, pana_la INTEGER, verdict TEXT, rezultat TEXT);
    """)
    c1, c2, c3 = T - 20 * H, T - 19 * H, T - 18 * H
    con.executemany("INSERT INTO comp_cicluri VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        (c1, 1.0, 1.0, "approved", "[]", "[]", "", "v1", 10, c1 + 60_000, 5.0, 0, 0, 0.5, c1 + 7 * H),
        (c2, 0.6, 0.3, "reduced", '["corelație cu BTC"]', "[]", "", "v1", 10, c2 + 60_000, -30.0, 0, 0, 0.5, c2 + 7 * H),
        (c3, 0.4, 0.0, "blocked", '["stop zilnic"]', '[["AAA", 1, -1]]', "", "v1", 10, c3 + 60_000, 0.0, 0, 0, 0.5, c3 + 7 * H)])
    con.executemany("INSERT INTO comp_portofoliu VALUES (?,?,?,?,?,?,?,?)", [
        (c1, "AAA", 1, "C01", 10.0, 0.5, 0.5, 40.0), (c1, "BBB", -1, "C02", 8.0, 0.5, 0.5, -30.0),
        (c2, "CCC", 1, "C01", 12.0, 0.6, 0.3, -100.0), (c3, "DDD", 1, "C03", 9.0, 0.4, 0.0, None)])
    con.executemany("INSERT INTO comp_risc VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        (T - 2 * H, 9995.83, 10000.0, -3.2, -0.04, 0.0, 0.0, 0.1, -0.5, 0.5, 1, 0, 3.0, 10.0, 0, 3, 2, "v1", T - H)])
    z1, z2 = "2026-12-09", "2026-12-10"
    con.executemany("INSERT INTO controale_test VALUES (?,?,?,?,?,?,?,?)", [
        (z1, "C0", T - 30 * H, "Reconcilierea", 10, 0, "eficient", '{"detalii": [], "cifra": null}'),
        (z1, "C2", T - 30 * H, "Stopul se execută", 20, 1, "deficiență", '{"detalii": ["#9 stop depășit"], "cifra": null}'),
        (z1, "C4", T - 30 * H, "Stop zilnic", 4, 0, "dezactivat de Cosmin (demo)", '{"detalii": ["limita e 100%"]}'),
        (z2, "C10", T - 3 * H, "Continuitatea", 30, 1, "deficiență", '{"detalii": ["09.12 08:00–15:00: 7 bare fără aplicație"]}'),
        (z2, "C0", T - 3 * H, "Reconcilierea", 12, 0, "eficient", '{"detalii": [], "cifra": {"abatere_max_usd": 0.0}}'),
        (z2, "C9", T - 3 * H, "Acoperirea BTC", 19, 4, "deficiență de proiectare", '{"detalii": ["#8 beta 0.06", "#7 beta 0.1"]}'),
        (z2, "C2", T - 3 * H, "Stopul se execută", 24, 0, "eficient", '{"detalii": []}'),
        (z2, "C4", T - 3 * H, "Stop zilnic", 5, 0, "dezactivat de Cosmin (demo)", '{"detalii": ["limita e 100% (demo)"]}')])
    rez = {"rezumat": {"pe_birou": {"C01": [{"verdict": "insuficient"}, {"verdict": "respins"}]},
                       "campion": {"birouri": 1}, "candidati_h6_peste_campion": 1, "candidati_h6_cu_campion": 1}}
    con.execute("INSERT INTO comp_audit VALUES (?,?,?,?,?,?,?,?)", (z2, T - 2 * H, "r1", "cod1", "date1", "raport" * 6, 2, json.dumps(rez)))
    s = lambda ms: ms // 1000  # noqa: E731  (log și reconciliere scriu secunde)
    con.executemany("INSERT INTO log VALUES (?,?,?)", [
        (s(ACUM - 30 * H), "warn", "Eroare 503 la 11:00 (vechi)"),
        (s(ACUM - 5 * H), "warn", "Eroare 503 la 12:01, reîncerc în 30 s"),
        (s(ACUM - 4 * H), "warn", "Eroare 503 la 13:07, reîncerc în 30 s"),
        (s(ACUM - 3 * H), "warn", "Eroare 503 la 14:55, reîncerc în 45 s"),
        (s(ACUM - 2 * H), "error", "Nu mă pot conecta (cod 7)"),
        (s(ACUM - 1 * H), "info", "12 știri noi")])
    con.executemany("INSERT INTO reconciliere VALUES (?,?,?,?,?,?,?)", [
        (s(ACUM - 30 * H), "simulare", 1.0, 2.0, 1.0, 5, 0),
        (s(ACUM - 4 * H), "simulare", 100.0, 100.0, 0.0, 8, 1),
        (s(ACUM - 3 * H), "simulare", 100.0, 100.5, 0.5, 9, 0),
        (s(ACUM - 2 * H), "simulare", 100.0, 100.0, 0.0, 10, 1),
        (s(ACUM - 1 * H), "simulare", 101.0, 101.0, 0.0, 11, 1)])
    con.execute("INSERT INTO lab_examen2_sigiliu VALUES ('t1','a','m','v','x',?,0,0,'respins','{}')", (T - 5 * H,))
    con.commit()
    r = finance.inregistreaza(con, T - H)                      # codul real al CFO scrie registrul
    assert r["pozitii_noi"] == 3, r
    con.close()
    ev = [{"ts": s(ACUM) - 600 + i * 60, "msg": m} for i, m in enumerate([
        "Pornit. Versiunea de acum: abc. Aplicația: http://127.0.0.1:8000",
        "Cod nou detectat (111111111111). Rulez toate testele înainte să-l folosesc…",
        "Actualizare respinsă: un test a picat. Revin la versiunea bună v1.",
        "Cod nou detectat (222222222222). Rulez toate testele înainte să-l folosesc…",
        "Actualizare instalată (222222222222); toate testele au trecut. Urmăresc 10 minute să văd că merge.",
        "Aplicația s-a oprit (cod 1). O repornesc.",
        "Versiunea 222222222222 merge bine: e noua versiune bună."])]
    (Path(path).parent / "supraveghetor.json").write_text(json.dumps({"evenimente": ev[::-1], "versiune_buna": "v2",
                                                                      "proba_pana_la": 0}), encoding="utf-8")


def pagina(path):
    from pariuai import radar_control
    return radar_control.pagina(path, "simulare", POARTA, STARE, Path(path).parent / "supraveghetor.json", ACUM)


def test_cfo_cro(path):
    P = pagina(path)
    F = P["cfo"]
    tr = 10_000 / 6
    asteptat = 10_000 + tr * (0.5 * 40 + 0.5 * (-30) + 0.3 * (-100)) / 1e4
    assert F["exista"] and abs(F["equity"] - round(asteptat, 2)) < 1e-9, (F["equity"], asteptat)
    b = {x["desk"]: x["net_usd"] for x in F["birouri"]}
    assert set(b) == {"C01", "C02"} and abs(b["C01"] - round(tr * (0.5 * 40 - 0.3 * 100) / 1e4, 2)) < 1e-9 \
        and abs(b["C02"] - round(tr * 0.5 * -30 / 1e4, 2)) < 1e-9 and F["birouri"][0]["desk"] == "C02", b
    assert F["identitati_ok"] == F["identitati_total"] == 6 and F["pozitii"] == 3, F["identitati"]
    assert abs(sum(F["pe_tip"].values()) - F["net_usd"]) < 0.02
    R = P["cfo_demo"]["reconciliere"]
    assert (R["n_24h"], R["ok_24h"], R["abatere_max_24h"], R["n"], R["ok_n"]) == (4, 3, 0.5, 5, 3), R
    assert R["ts"] == (ACUM - H) // 1000 * 1000 and R["ok"] and R["inregistrari"] == 11
    C = P["cro"]
    assert C["cicluri"] == 3 and C["verdicte"] == {"approved": 1, "reduced": 1, "blocked": 1} and C["veto"] == 2, C
    assert C["motive"] == {"corelație cu BTC": 1, "stop zilnic": 1} and C["conflicte"] == 1, C
    assert C["pozitii"] == {"total": 4, "reduse": 1, "blocate": 1}, C["pozitii"]
    assert C["ultimul"]["verdict_ro"] == "blocat" and C["risc"]["stop_zi"] is True and C["risc"]["stop_total"] is False
    ok(f"CFO din registrul scris de codul real: equity {F['equity']} = 10.000 + Σ tranșa × w_cro × realizat (de mână), "
       "netul pe birou, identitățile 6/6; reconcilierea demo 3/4 în 24 h (rândul vechi exclus); CRO: aprobat / redus / "
       "blocat 1/1/1, veto 2, motivele, conflictele, pozițiile reduse 1 și blocate 1, stopul zilnic al companiei")


def test_audit_alerte_incidente(path):
    P = pagina(path)
    A = P["audit"]
    assert A["zi"] == "2026-12-10" and [c["control"] for c in A["controale"]] == ["C0", "C2", "C4", "C9", "C10"], A["controale"]
    cl = {c["control"]: c["clasa"] for c in A["controale"]}
    assert cl == {"C0": "ok", "C2": "ok", "C4": "oprit", "C9": "proiect", "C10": "def"}, cl
    c2 = next(c for c in A["controale"] if c["control"] == "C2")
    assert [z["clasa"] for z in c2["istoric"]] == ["def", "ok"], c2["istoric"]
    c9 = next(c for c in A["controale"] if c["control"] == "C9")
    assert c9["exceptii"] == 4 and c9["n_detalii"] == 2 and c9["detalii"][0] == "#8 beta 0.06"
    assert A["rezumat"] == {"ok": 2, "oprit": 1, "proiect": 1, "def": 1} and A["zile"] == 2, A["rezumat"]
    assert A["raport"]["incercari"] == 2 and A["raport"]["verdicte"] == {"insuficient": 1, "respins": 1}
    L = P["alerte"]
    assert (L["avertismente"], L["erori"], len(L["grupuri"])) == (3, 1, 2), L
    assert L["grupuri"][0]["nivel"] == "error" and L["grupuri"][1]["n"] == 3 \
        and L["grupuri"][1]["prima"] == (ACUM - 5 * H) // 1000 * 1000 and L["grupuri"][1]["ultima"] == (ACUM - 3 * H) // 1000 * 1000
    S = P["incidente"]["supraveghetor"]
    assert S["pe_tip"] == {"pornire": 1, "cod_nou": 2, "respinsa": 1, "instalata": 1, "cadere": 1, "buna": 1}, S["pe_tip"]
    assert [x["tip"] for x in S["incidente"]] == ["cadere", "respinsa", "pornire"], S["incidente"]
    assert P["incidente"]["goluri_aplicatie"]["exceptii"] == 1 and P["incidente"]["erori_24h"] == 1
    act = sorted(b["ce"] for b in P["blocaje"] if b["activ"])
    assert act == sorted(["Stopul zilnic al companiei", "Veto CRO (cicluri blocate sau reduse)",
                          "Pauza contului demo (stop zilnic)", "Poarta pentru bani reali"]), act
    assert any(b.get("informativ") and b["ce"].startswith("C4") for b in P["blocaje"])
    V = P["validare"]
    assert V["poarta"]["ok"] == 1 and V["poarta"]["total"] == 3 and V["poarta"]["primare"] == 5 and V["sigilii"]["n"] == 1
    Z = P["rezumat"]
    assert all(Z["elemente"].values()) and len(Z["elemente"]) == 7 and Z["blocaje_active"] == 4 and Z["incidente"] == 3, Z
    ok("Audit: controalele zilei în ordinea C0…C10, clasele (eficient / dezactivat / proiectare / deficiență), istoricul "
       "C2 deficiență → eficient, raportul semnat; alertele 3 + 1 în 2 grupuri (cifrele înlocuite; info și cele vechi "
       "excluse; eroarea prima); incidentele supraveghetorului (cădere, respinsă, pornire); 4 blocaje active; poarta 1/3; "
       "7/7 elemente §11")


def test_control(path):
    from pariuai import radar_control
    P = pagina(path)
    K = P["control"]
    assert K["n"] == 8 and K["ok"] == 8, K
    con = radar_control._con(path)
    try:
        Tb = radar_control._tabele(con)
        for strica in (lambda X: X["cfo"].__setitem__("equity", X["cfo"]["equity"] + 1.0),
                       lambda X: X["cro"]["verdicte"].__setitem__("approved", 2),
                       lambda X: X["alerte"]["grupuri"].pop(),
                       lambda X: X["audit"]["controale"][0].__setitem__("exceptii", 9),
                       lambda X: X["cfo_demo"]["reconciliere"].__setitem__("ok_24h", 4)):
            X = copy.deepcopy(P)
            strica(X)
            k = radar_control.control(con, Tb, X, "simulare", ACUM)
            assert k["ok"] == k["n"] - 1, k
    finally:
        con.close()
    ok("controlul DB = API: 8/8 pe registrele corecte; equity, un verdict, un grup de alerte, excepțiile unui control "
       "și reconcilierea schimbate în răspuns sunt prinse, fiecare exact o dată")


def test_ceo(path):
    from pariuai import radar_ceo
    v = radar_ceo.pagina(path, "simulare", {}, {}, acum_ms=ACUM)
    assert v["lipsa"] == [] and abs(v["cfo"]["equity"] - pagina(path)["cfo"]["equity"]) < 1e-9, (v["lipsa"], v["cfo"])
    gol = os.path.join(TMP, "gol_ceo.db")
    sqlite3.connect(gol).close()
    g = radar_ceo.pagina(gol, "simulare", {}, {}, acum_ms=ACUM)
    assert g["cfo"] is None and len(g["lipsa"]) == 2 and "K2" in g["lipsa"][0]["de_ce"], g["lipsa"]
    ok("pagina CEO: cu registrul K2, „lipsă: equity-ul companiei” dispare și apare equity-ul CFO (același ca pagina "
       "CRO/CFO/Audit); fără registru, lipsa rămâne scrisă")


def test_doar_citire(path):
    from pariuai import radar_control, radar_ceo
    h0 = sha(path)
    pagina(path)
    radar_ceo.pagina(path, "simulare", {}, {}, acum_ms=ACUM)
    assert sha(path) == h0
    gol = os.path.join(TMP, "gol.db")
    sqlite3.connect(gol).close()
    P = radar_control.pagina(gol, "simulare", None, {}, None, ACUM)
    con = sqlite3.connect(gol)
    n = con.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0]
    con.close()
    assert n == 0 and not P["cfo"]["exista"] and not P["cro"]["exista"] and P["control"]["n"] == 0, P
    lipsa = os.path.join(TMP, "nu_exista.db")
    assert radar_control.pagina(lipsa, acum_ms=ACUM) == {"exista": False, "as_of": ACUM}   # ceas fix: două apeluri pot cădea în milisecunde diferite
    assert not os.path.exists(lipsa)
    ok("numai citire: baza rămâne identică octet cu octet (și după pagina CEO); pe o bază goală nu creează nicio tabelă; "
       "o bază inexistentă nu e creată")


def test_web_si_panou(path):
    from pariuai.web import create_app

    class E:
        pass
    e = E()
    e.store = E()
    e.store.path = path
    e.broker = E()
    e.broker.mode = "simulare"
    e.broker.positions = {}
    e.prices = {}
    e.state = dict(STARE)
    e.s = {"mod": "simulare", "kraken_api_key": "NU-SE-CITESTE", "kraken_api_secret": "NU-SE-CITESTE"}
    e.gate_real = lambda: POARTA
    app = create_app(e)
    routes = {r.path: r for r in app.routes if hasattr(r, "path")}
    for r in ("/api/control", "/api/pozitii", "/api/ceo", "/api/companie", "/api/academie/lant/{desk}", "/api/radar"):
        assert r in routes, r
    body = routes["/api/control"].endpoint().body
    d = json.loads(body)
    assert "NU-SE-CITESTE" not in body.decode("utf-8") and d["control"]["ok"] == d["control"]["n"] == 8, d.get("control")
    assert d["validare"]["poarta"]["total"] == 3 and d["incidente"]["supraveghetor"]["pe_tip"]["respinsa"] == 1
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for a in ('id="secCtl"', 'id="crCfo"', 'id="crCro"', 'id="crVal"', 'id="tCrCB"', 'id="tCrAB"', 'id="crVer"', 'id="crD"',
              "function renderCr", "get('/api/control')", "loadCr(); setInterval(loadCr, 60000);",
              "#tCrC,#tCrA{table-layout:fixed;width:100%}", "contul companiei (CFO)"):
        assert a in html, a
    assert html.index('id="secPoz"') < html.index('id="secCtl"') < html.index('id="secTrz"')
    for a in ('id="secCeo"', "function renderCeo", 'id="secAcad"', 'id="lnVer"', 'id="secComp"', "get('/api/companie')",
              'id="secGen"', 'id="tLab"', 'id="secMiscari"', 'id="pnlSub"', 'id="detaliu"', 'id="secRetea"', 'id="tPoz"',
              'id="tPgB"', "loadPg(); setInterval(loadPg, 60000);", "setInterval(loadProb"):
        assert a in html, a
    ok("ruta /api/control (fără nicio cheie; poarta din Engine.gate_real, 8/8 DB = API); secțiunea „CRO · CFO · Audit” "
       "după pozițiile deschise și înaintea tranzacțiilor; ancorele altor culoare rămân")


if __name__ == "__main__":
    print("Radar 17 — pagina CRO / CFO / Audit (MANDAT_COMPANIE §11), numai din registre")
    try:
        path = os.path.join(TMP, "control.db")
        make_db(path)
        test_cfo_cro(path)
        test_audit_alerte_incidente(path)
        test_control(path)
        test_ceo(path)
        test_doar_citire(path)
        test_web_si_panou(path)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"Toate cele {len(PASSED)} verificări au trecut.")
