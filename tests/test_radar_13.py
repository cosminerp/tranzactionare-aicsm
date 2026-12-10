import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 13 — PLAN A7: controlul panoului „Compania AI”: DB = API = UI pe același as_of.

`radar_academie.verificare` întoarce exact sumarul /api/academie și, lângă el, aceleași cifre renumărate direct din
registrele acad_* pe alt drum. Verifică: pe registre coerente toate cifrele sunt egale; prognozele etichetate „shadow”
(înainte de rezultat) dar scrise după bară + orizont sunt prinse cu numărul exact; o influență acordată în registru,
pe care API-ul o raportează constant 0, e prinsă; un registru al barelor care nu se potrivește cu prognozele e prins;
dacă academia scrie în timpul citirii, citirea se reia și cifrele rămân pe aceeași stare; nu scrie nimic și nu creează
tabele; ruta /api/academie/verificare și panoul (UI = API citit înapoi din pagină) există, iar ancorele rămân.
Date sintetice: verifică traseul cifrelor, nu rezultate economice. Rulează: python tests/test_radar_13.py"""
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar13_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai.company import academy, academy_read, registry  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_400_000_000 // H * H
NB = 3                                   # bare: 2 reluate, ultima în umbră
TS = T0 + (NB - 1) * H                   # bara în umbră
SCRIS = TS + 90 * 60_000                 # academia a scris bara în umbră cu 1,5 h întârziere
ACUM = TS + 95 * 60_000
LUCREAZA = ("C01", "C02")
SYM = {"C01": ["BTC/USD:USD", "ETH/USD:USD"], "C02": ["LINK/USD:USD"]}


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def make_db(path):
    """C01 și C02 lucrează (10 + 10 analiști), restul așteaptă date. Pe bara în umbră, R01 emite și la h 1: scrise la
    bară + 1,5 h, deci după rezultatul de 1 h. Fiecare analist care lucrează are o încercare în examen (cu rezultat) și
    una retrasă; cei care așteaptă au câte o încercare în examen fără rezultat."""
    con = sqlite3.connect(path)
    academy.migreaza(con)
    for d in registry.BIROURI:
        for r in academy.ROLURI:
            a = academy.aid(d, r)
            if d in LUCREAZA:
                con.execute("INSERT INTO acad_stare VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                            (a, "lucreaza", None, None, T0 + 60_000, SCRIS, T0, T0 + 6 * H, None, 0, "niciuna", SCRIS))
                con.execute("INSERT INTO acad_trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (a + ":g1", a, d, r, "comun-g1", None, 1, "ipoteză", "motiv", "{}", "{}", 1, T0, T0, "in_examinare", None, None,
                             json.dumps({"bare": 2, "zile": 1, "candidat": 1.0, "martor": 0.5, "diferenta": 0.5})))
                con.execute("INSERT INTO acad_trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (a + ":g0", a, d, r, "birou-g1", None, 1, "ipoteză", "motiv", "{}", "{}", 1, T0, T0, "retras", "sub martor", T0 + H,
                             json.dumps({"bare": 2, "zile": 1, "candidat": -1.0, "martor": 0.5, "diferenta": -1.5})))
            else:
                con.execute("INSERT INTO acad_stare VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                            (a, "asteapta_date", "biroul nu are niciun contract listat", T0 + 6 * H, None, None, None, None, None, 0, "niciuna", T0))
                con.execute("INSERT INTO acad_trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (a + ":g1", a, d, r, "comun-g1", None, 1, "ipoteză", "motiv", "{}", "{}", 1, T0, T0, "in_examinare", None, None, None))
    for b in range(NB):
        T = T0 + b * H
        umbra = T == TS
        n = 0
        for d in LUCREAZA:
            for r in academy.ROLURI:
                a = academy.aid(d, r)
                for m in ("ctl", "comun-g1"):
                    for s in SYM[d]:
                        for h in ((1, 6) if r == "R01" else (6,)):
                            con.execute("INSERT INTO acad_prognoze VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                        ("shadow" if umbra else "replay", T, a, m, s, 1, h, d, r, "idee", 1.0, None, 1,
                                         SCRIS if umbra else T + 30 * 24 * H))
                            n += 1
        con.execute("INSERT INTO acad_bare VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (T, "shadow" if umbra else "replay", SCRIS if umbra else T + 30 * 24 * H, SCRIS - T if umbra else 0, 3, 3, n,
                     2 * len(academy.ROLURI), 10, 0))
        if not umbra:
            for d in LUCREAZA:
                for r in academy.ROLURI:
                    for m in ("ctl", "comun-g1"):
                        con.execute("INSERT INTO acad_scor VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                                    (academy.aid(d, r), m, 6, T, 0.5, None, 2, 2, "complete", 0, SCRIS))
    con.execute("INSERT INTO acad_modele VALUES (?,?,?,?,?,?,?,?)", ("*-R01", "comun-g1", 6, T0, 100, 2, "[]", T0))
    con.execute("INSERT INTO acad_evenimente (ts, scris_la, tip, analyst_id, text) VALUES (?,?,?,?,?)",
                (T0 + H, T0 + H, "retras", "C01-R01", "birou-g1 retras"))
    con.execute("INSERT INTO acad_puls VALUES ('puls', ?, ?)", (json.dumps({"ultimul_pas": SCRIS, "durata_ms": 120}), SCRIS))
    con.execute("INSERT INTO acad_puls VALUES ('rezervare', 'liber', ?)", (SCRIS,))
    con.commit()
    con.close()
    return 2 * len(SYM["C01"]) + 2 * len(SYM["C02"])        # prognozele h 1 de pe bara în umbră (R01 × 2 modele)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_db_egal_api(path, n_h1):
    from pariuai import radar_academie
    V = radar_academie.verificare(path, ACUM)
    S, C = V["sumar"], V["control"]
    assert V["as_of"] == ACUM == S["as_of"] == C["as_of"]
    assert S == academy_read.sumar(path, ACUM)                      # exact răspunsul /api/academie, același as_of
    assert C["n"] == len(radar_academie.CIFRE) == 18 and C["stabila"] and C["citiri"] == 1
    ver = {v["cheie"]: v for v in C["verificari"]}
    gresite = sorted(k for k, v in ver.items() if not v["egal"])
    assert gresite == ["prognoze_inainte_de_rezultat"], gresite
    v = ver["prognoze_inainte_de_rezultat"]
    total_sh = S["astazi"]["prognoze_inainte_de_rezultat"]
    assert v["api"] == total_sh and v["db"] == total_sh - n_h1 and v["diferenta"] == n_h1 == 6, v
    assert C["shadow_dupa_rezultat"] == [{"h": 1, "n": n_h1}] and C["shadow_total"] == total_sh
    assert ver["definiti"]["db"] == 200 and ver["au_emis_la_ultima_bara"]["db"] == 20 and ver["asteapta_date"]["db"] == 180
    assert ver["in_examinare"]["api"] == ver["in_examinare"]["db"] == 20 and C["in_examinare_toti"] == 200
    assert ver["retrase"]["db"] == 20 and ver["examen_birouri"]["api"] == 20 and ver["lucreaza_birouri"]["api"] == 20
    assert ver["bare"]["db"] == NB and ver["ultima_bara"]["db"] == TS and ver["date_proaspete"]["db"] is True
    assert any("h 1: 6" in x for x in C["note"]) and any("180 ale celor care așteaptă" in x for x in C["note"]), C["note"]
    assert C["n_egale"] == 17 and len(C["diferente"]) == 1
    ok("DB = API pe 17 din 18 cifre; 6 prognoze h 1 etichetate „înainte de rezultat” dar scrise după bară + 1 h, prinse exact; "
       "„în examen” 20 (panoul) față de 200 (cu cei care așteaptă) explicat")


def test_prinde_abateri(path):
    """Copii ale bazei, fiecare cu o abatere plantată: controlul trebuie să o găsească, iar restul să rămână egal."""
    from pariuai import radar_academie
    p1 = os.path.join(TMP, "influenta.db")
    shutil.copy(path, p1)
    con = sqlite3.connect(p1)
    con.execute("UPDATE acad_stare SET influenta = 'promovat' WHERE analyst_id = 'C02-R09'")
    con.commit(); con.close()
    C = radar_academie.verificare(p1, ACUM)["control"]
    ver = {v["cheie"]: v for v in C["verificari"]}
    # mandatul tehnic 02 (§2.4): API-ul numără acum influența din registru (nu mai e scrisă literal 0) -> DB = API = 1
    assert ver["cu_influenta"]["egal"] and ver["cu_influenta"]["api"] == 1 and ver["cu_influenta"]["db"] == 1
    assert C["n_egale"] == 17
    p2 = os.path.join(TMP, "registru.db")
    shutil.copy(path, p2)
    con = sqlite3.connect(p2)
    con.execute("UPDATE acad_bare SET n_prognoze = n_prognoze - 3 WHERE ts = ?", (T0,))
    con.commit(); con.close()
    ver = {v["cheie"]: v for v in radar_academie.verificare(p2, ACUM)["control"]["verificari"]}
    assert not ver["prognoze"]["egal"] and ver["prognoze"]["api"] - ver["prognoze"]["db"] == 3
    p3 = os.path.join(TMP, "vechi.db")
    shutil.copy(path, p3)
    ver = {v["cheie"]: v for v in radar_academie.verificare(p3, TS + 3 * H)["control"]["verificari"]}
    assert ver["date_proaspete"]["egal"] and ver["date_proaspete"]["db"] is False     # 3 h fără bară nouă = întârziate
    ok("prinde influența acordată în registru (API: constanta 0 → DB: 1), registrul barelor care nu se potrivește cu "
       "prognozele (−3) și datele întârziate")


def test_aceeasi_stare(path):
    """Academia scrie o bară nouă chiar în timpul citirii: citirea se reia și cifrele rămân pe aceeași stare."""
    from pariuai import radar_academie
    p = os.path.join(TMP, "concurent.db")
    shutil.copy(path, p)
    orig = academy_read.sumar
    apeluri = []

    def sumar_cu_scriere(db, acum_ms=None):
        apeluri.append(1)
        if len(apeluri) == 1:
            con = sqlite3.connect(db)
            T = TS + H
            con.execute("INSERT INTO acad_prognoze VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        ("shadow", T, "C01-R02", "ctl", "BTC/USD:USD", 1, 6, "C01", "R02", "idee", 1.0, None, 1, T + 60_000))
            con.execute("INSERT INTO acad_bare VALUES (?,?,?,?,?,?,?,?,?,?)", (T, "shadow", T + 60_000, 60_000, 3, 3, 1, 1, 10, 0))
            con.commit(); con.close()
        return orig(db, acum_ms)
    academy_read.sumar = sumar_cu_scriere
    try:
        V = radar_academie.verificare(p, ACUM + H)
    finally:
        academy_read.sumar = orig
    C = V["control"]
    assert len(apeluri) == 2 and C["citiri"] == 2 and C["stabila"], (apeluri, C["citiri"])
    ver = {v["cheie"]: v for v in C["verificari"]}
    assert ver["bare"]["api"] == ver["bare"]["db"] == NB + 1 and ver["ultima_bara"]["db"] == TS + H
    assert ver["au_emis_la_ultima_bara"]["egal"] and ver["au_emis_la_ultima_bara"]["db"] == 1
    assert V["sumar"]["astazi"]["bare"] == NB + 1
    ok("academia scrie în timpul citirii: citirea se reia (2 citiri) și DB = API pe aceeași stare (4 bare, ultima cu 1 analist)")


def test_doar_citire(path):
    from pariuai import radar_academie
    h0 = sha(path)
    radar_academie.verificare(path, ACUM)
    assert sha(path) == h0 and not Path(path + "-wal").exists()
    gol = os.path.join(TMP, "gol.db")
    sqlite3.connect(gol).execute("CREATE TABLE candles (symbol TEXT, ts INTEGER)").connection.close()
    V = radar_academie.verificare(gol, ACUM)
    assert V["control"] is None and V["sumar"]["pornita"] is False
    con = sqlite3.connect(gol)
    assert [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")] == ["candles"]
    con.close()
    ok("numai citire: baza rămâne identică octet cu octet; fără academie nu creează nicio tabelă")


def test_web_si_panou(path):
    from pariuai.web import create_app

    class E:
        pass
    e = E()
    e.store = E()
    e.store.path = path
    app = create_app(e)
    routes = {r.path: r for r in app.routes if hasattr(r, "path")}
    for r in ("/api/academie", "/api/academie/birou/{desk}", "/api/academie/analist/{analyst_id}", "/api/academie/evenimente",
              "/api/academie/verificare", "/api/companie", "/api/birou"):
        assert r in routes, r
    d = json.loads(routes["/api/academie/verificare"].endpoint().body)
    assert d["sumar"]["pornita"] and d["control"]["n"] == 18 and d["as_of"] == d["sumar"]["as_of"] == d["control"]["as_of"]
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for a in ('id="acVer"', 'id="acVerD"', "get('/api/academie/verificare')", "renderAcad(await get('/api/academie'))",
              "function acVerUI", "function acNumDom", 'data-ac="bare"', 'data-ac="ultima_bara"', "acS('prognoze'",
              "acS('prognoze_inainte_de_rezultat'", "acS('au_emis_la_ultima_bara'", "acS('cu_influenta'", 'data-acs="lucreaza_roluri"',
              'data-acs="lucreaza_birouri"', 'data-acs="examen_birouri"', "acDupa(k)", "Cu rezultat</th>"):
        assert a in html, a
    for a in ("function loadAcad", "loadAcad(); loadAcEv(); setInterval(loadAcad, 60000)", "get('/api/academie/birou/'",
              "get('/api/academie/analist/'", "get('/api/academie/evenimente?pagina='", 'id="secAcad"', 'id="acOrg"',
              'id="secComp"', "get('/api/companie')", "get('/api/birou?d='", 'id="secGen"', 'id="tLab"', 'id="secMiscari"',
              'id="pnlSub"', "loadState(); loadRadar();", "setInterval(loadProb"):
        assert a in html, a                                         # academia, K5, pagina biroului și ancorele altor culoare
    ok("ruta /api/academie/verificare (sumar + control, același as_of); panoul randează din ea și citește înapoi cifrele "
       "din pagină (UI = API); /api/academie* și ancorele altor culoare rămân")


if __name__ == "__main__":
    print("Radar 13 — controlul panoului „Compania AI”: DB = API = UI pe același as_of")
    try:
        path = os.path.join(TMP, "acad.db")
        n_h1 = make_db(path)
        test_db_egal_api(path, n_h1)
        test_prinde_abateri(path)
        test_aceeasi_stare(path)
        test_doar_citire(path)
        test_web_si_panou(path)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"Toate cele {len(PASSED)} verificări au trecut.")
