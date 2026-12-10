import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 15 — PLAN A7, partea a doua: lanțul selectabil al unei decizii de birou (analiști → coordonator → CIO → CRO →
rezultat), pe orice bară, cu decizia de control refăcută din registru.

`radar_lant.lant` arată pentru orice bară a unui birou ce a spus fiecare analist și cum a ieșit votul lui, candidații
coordonatorului cu netul realizat, ce a propus CIO, ce a aprobat CRO și rezultatul pe poziție. Verifică, pe o academie
sintetică rulată de codul real (`academy.pas` → `coordinator.pas`): toate deciziile de control se refac identic din
prognozele scrise înainte de emitere, iar rezultatele din etichete; o decizie schimbată în registru, un rezultat schimbat
și o prognoză scrisă după decizie sunt prinse cu numărul exact; precizia rolurilor e numărată corect; selecția barei și
filtrul „numai intrări”; o singură stare a bazei pe răspuns (o scriere din alt proces în timpul citirii nu se vede);
numai citire (baza identică octet cu octet, fără tabele noi); ruta /api/academie/lant/{desk} și panoul.
Date sintetice: verifică traseul cifrelor, nu rezultate economice. Rulează: python tests/test_radar_15.py"""
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar15_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402

from _acad_sintetic import H, N_BARE, T0, baza  # noqa: E402
from pariuai.company import academy  # noqa: E402

PASSED = []
T_ULT = T0 + (N_BARE - 1) * H


def ok(m):
    PASSED.append(m)
    print("  ✔", m)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def make_db(path):
    con, et = baza(path, np.random.default_rng(3))
    et(T_ULT)
    con.execute("PRAGMA journal_mode=WAL")           # ca pe stație: cititorul vede o stare fixă cât scrie altcineva
    con.close()
    academy.pas(path, acum_ms=T_ULT + 5 * 60_000, emis_ms=T_ULT + 5 * 60_000)


def copie(src, nume):
    d = os.path.join(TMP, nume)
    con = sqlite3.connect(src)
    con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.close()
    shutil.copy(src, d)
    return d


def test_lantul(path):
    from pariuai import radar_lant
    con = sqlite3.connect(path)
    q = lambda s, *a: con.execute(s, a).fetchall()
    n_ctl = q("SELECT COUNT(*) FROM acad_decizii WHERE desk = 'C01' AND model = 'coord-ctl-1'")[0][0]
    n_mat = q("SELECT COUNT(*) FROM acad_decizii WHERE desk = 'C01' AND stare = 'complete'")[0][0]
    assert n_ctl > 20 and n_mat > 20, (n_ctl, n_mat)
    X = radar_lant.lant(path, "C01")
    B = X["control"]["birou"]
    assert X["pornita"] and X["n_bare"] == n_ctl and X["ts"] == q("SELECT MAX(ts) FROM acad_decizii WHERE desk = 'C01'")[0][0]
    assert B["decizii_ctl"] == B["decizii_refacute"] == B["voturi_identice"] == n_ctl, B
    assert B["rezultate_maturizate"] == B["rezultate_refacute"] == n_mat and B["prognoze_dupa_emitere"] == 0 and not B["abateri"], B
    assert X["control"]["bara"]["decizie_refacuta"] and X["control"]["bara"]["candidati_identici"]
    ok(f"pe registre coerente: {n_ctl}/{n_ctl} decizii de control refăcute din prognoze, {n_mat}/{n_mat} rezultate refăcute din etichete, "
       "0 prognoze scrise după decizie")

    # o bară maturizată cu intrare: lanțul complet, cifră cu cifră față de registru
    ts, pj, net, sj = q("SELECT ts, pozitii, net_pb, surse FROM acad_decizii WHERE desk = 'C01' AND model = 'coord-ctl-1' AND stare = 'complete' "
                        "AND decizie != 'CASH' ORDER BY ts LIMIT 1")[0]
    Y = radar_lant.lant(path, "C01", ts=ts)
    assert Y["ts"] == ts
    m = next(x for x in Y["modele"] if x["model"] == "coord-ctl-1")
    poz = json.loads(pj)
    assert [p["symbol"] for p in m["cio"]["propuse"]] == [p["symbol"] for p in poz]
    assert [a["w_cro"] for a in m["cro"]["aprobate"]] == [p["w_cro"] for p in poz]
    assert abs(m["rezultat"]["net_pb"] - net) < 1e-9 and m["rezultat"]["refacut_ok"] is True
    assert abs(sum(p["contributie_pb"] for p in m["rezultat"]["pozitii"]) - net) < 1e-9
    for p in m["rezultat"]["pozitii"]:
        nl, ns = q("SELECT net_long_pb, net_short_pb FROM lab_scenarii WHERE ts = ? AND symbol = ? AND h = 6", ts, p["symbol"])[0]
        assert abs(p["net_pb"] - (nl if p["sens"] > 0 else ns)) < 1e-9
    an = {a["rol"]: a for a in Y["analisti"]}
    assert list(an) == list(radar_lant.ORDINE) and len(an) == 10
    su = json.loads(sj)
    for rol, v in su["voturi"].items():
        assert {x["symbol"]: x["sens"] for x in an[rol]["voturi"]} == v, rol
        for x in an[rol]["voturi"]:
            nl, ns = q("SELECT net_long_pb, net_short_pb FROM lab_scenarii WHERE ts = ? AND symbol = ? AND h = 6", ts, x["symbol"])[0]
            assert abs(x["net_pb"] - (nl if x["sens"] > 0 else ns)) < 1e-9
    assert len(Y["candidati"]) == min(10, q("SELECT COUNT(*) FROM acad_coord_x WHERE ts = ? AND desk = 'C01'", ts)[0][0])
    assert {f["rol"] for f in Y["fara"]} == {r[0] for r in q("SELECT rol FROM acad_decizii_fara WHERE ts = ? AND desk = 'C01' AND model = 'coord-ctl-1'", ts)}
    # precizia R01 pe birou, numărată de mână din aceleași registre
    n = p_ = 0
    s_ = 0.0
    for t, sj2 in q("SELECT ts, surse FROM acad_decizii WHERE desk = 'C01' AND model = 'coord-ctl-1'"):
        for sy, se in (json.loads(sj2)["voturi"].get("R01") or {}).items():
            r = q("SELECT net_long_pb, net_short_pb FROM lab_scenarii WHERE ts = ? AND symbol = ? AND h = 6 AND net_long_pb IS NOT NULL", t, sy)
            if r:
                v = r[0][0] if se > 0 else r[0][1]
                n += 1; p_ += v > 0; s_ += v
    P = an["R01"]["precizie"]
    assert P["n"] == n > 0 and abs(P["pe_plus_pct"] - 100 * p_ / n) < 1e-9 and abs(P["net_mediu_pb"] - s_ / n) < 1e-9, (P, n, p_)
    ok("bara cu intrare: propunerea CIO, ponderea CRO, rezultatul pe poziție (Σ = net_pb), voturile fiecărui analist cu netul lor, "
       "candidații, echipa fără rol și precizia R01 pe birou — egale cu registrele")
    con.close()


def test_abateri(path):
    from pariuai import radar_lant
    radar_lant._CACHE.clear()
    db = copie(path, "abateri.db")
    con = sqlite3.connect(db)
    q = lambda s, *a: con.execute(s, a).fetchall()
    # 1) o decizie schimbată în registru (altă piață decât a dat regula)
    t1, pj = q("SELECT ts, pozitii FROM acad_decizii WHERE desk = 'C01' AND model = 'coord-ctl-1' AND decizie != 'CASH' ORDER BY ts LIMIT 1")[0]
    poz = json.loads(pj)
    poz[0]["symbol"] = "ALT/USD:USD"
    con.execute("UPDATE acad_decizii SET pozitii = ? WHERE ts = ? AND desk = 'C01' AND model = 'coord-ctl-1'", (json.dumps(poz), t1))
    # 2) un rezultat schimbat (+5 pb) pe o altă decizie maturizată
    t2 = q("SELECT ts FROM acad_decizii WHERE desk = 'C01' AND model = 'coord-g1' AND stare = 'complete' AND decizie != 'CASH' ORDER BY ts DESC LIMIT 1")[0][0]
    con.execute("UPDATE acad_decizii SET net_pb = net_pb + 5 WHERE ts = ? AND desk = 'C01' AND model = 'coord-g1'", (t2,))
    # 3) o prognoză scrisă DUPĂ decizie: un vot SHORT în plus care, citit, ar schimba decizia — trebuie exclus și numărat
    t3, em, rd = q("SELECT ts, emis_la, pozitii FROM acad_decizii WHERE desk = 'C01' AND model = 'coord-ctl-1' AND decizie = 'CASH' "
                   "AND ts NOT IN (?, ?) ORDER BY ts LIMIT 1", t1, t2)[0]
    for rol in ("R02", "R03", "R06", "R07"):
        r = q("SELECT mediu, analyst_id, model FROM acad_prognoze WHERE ts = ? AND h = 6 AND rol = ? AND desk = 'C01' LIMIT 1", t3, rol)[0]
        con.execute("INSERT INTO acad_prognoze (mediu, ts, analyst_id, model, symbol, sens, h, desk, rol, tip, valoare, aux, ales, scris_la) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (r[0], t3, r[1], r[2], "ZZZ/USD:USD", -1, 6, "C01", rol, "idee", 1.0, None, 1, em + 60_000))
    con.commit()
    con.close()
    X = radar_lant.lant(db, "C01")
    B = X["control"]["birou"]
    n = B["decizii_ctl"]
    assert B["decizii_refacute"] == n - 1 and B["voturi_identice"] == n, B
    assert B["rezultate_refacute"] == B["rezultate_maturizate"] - 1 - 1, B          # decizia schimbată are și rezultatul altfel + cel +5
    assert B["prognoze_dupa_emitere"] == 4, B
    ab = {a["ts"] for a in B["abateri"]}
    assert t1 in ab and t2 in ab and t3 not in ab, (B["abateri"], t1, t2, t3)
    Y = radar_lant.lant(db, "C01", ts=t3)
    assert Y["control"]["bara"]["prognoze_dupa_emitere"] == 4 and Y["control"]["bara"]["decizie_refacuta"]
    assert all(v["symbol"] != "ZZZ/USD:USD" for a in Y["analisti"] for v in a.get("voturi", []))
    m = next(x for x in radar_lant.lant(db, "C01", ts=t2)["modele"] if x["model"] == "coord-g1")
    assert m["rezultat"]["refacut_ok"] is False and abs(m["rezultat"]["net_pb"] - m["rezultat"]["refacut_pb"] - 5) < 1e-9
    ok("prinse exact: decizia schimbată în registru (1), rezultatul +5 pb (1 + rezultatul deciziei schimbate) și cele 4 prognoze "
       "scrise după decizie — excluse din refacere, deci decizia acelei bare rămâne cea a regulii")


def test_navigare(path):
    from pariuai import radar_lant
    X = radar_lant.lant(path, "C01", intrari=True)
    assert X["intrari"] and X["bare"] and all(b["intrare"] for b in X["bare"]) and len(X["bare"]) == X["n_intrari"] < X["n_bare"]
    ts = [b["ts"] for b in X["bare"]]
    assert ts == sorted(ts, reverse=True) and X["ts"] == ts[0] and X["mai_noua"] is None and X["mai_veche"] == ts[1]
    Y = radar_lant.lant(path, "C01", ts=ts[2], intrari=True)
    assert Y["ts"] == ts[2] and Y["mai_noua"] == ts[1] and Y["mai_veche"] == ts[3]
    assert radar_lant.lant(path, "C01", ts=12345)["ts"] == radar_lant.lant(path, "C01")["ts"]
    assert radar_lant.lant(path, "ZZ9").get("eroare") == "birou necunoscut"
    gol = radar_lant.lant(path, "E05")
    assert gol["pornita"] and gol["bare"] == [] and "mesaj" in gol
    ok("selecția barei (ts), filtrul „numai intrări”, bara mai nouă / mai veche, birou necunoscut și birou fără decizii")


def test_aceeasi_stare(path):
    from pariuai import radar_lant
    radar_lant._CACHE.clear()
    db = copie(path, "stare.db")
    c0 = sqlite3.connect(db)
    c0.execute("PRAGMA journal_mode=WAL")
    n0 = c0.execute("SELECT COUNT(*) FROM acad_decizii WHERE desk = 'C01' AND model = 'coord-ctl-1'").fetchone()[0]
    c0.close()
    orig = radar_lant._precizie_roluri
    scris = []

    def cu_scriere(D, X, L):
        if not scris:                                    # alt proces scrie o bară nouă în timpul citirii
            w = sqlite3.connect(db)
            w.execute("INSERT INTO acad_decizii (ts, desk, model, h, decizie, pozitii, motive, surse, refuzat, cro, emis_la, provenienta, stare, rev) "
                      "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,0)", (T_ULT + H, "C01", "coord-ctl-1", 6, "CASH", "[]", "[]", "{}", "[]", "approved",
                                                              T_ULT + H + 60_000, "shadow_prospectiv", "pending"))
            w.execute("UPDATE acad_decizii_fara SET decizie = 'SCRIS' WHERE ts = ? AND desk = 'C01'", (T_ULT,))
            w.commit()
            w.close()
            scris.append(1)
        return orig(D, X, L)
    radar_lant._precizie_roluri = cu_scriere
    try:
        X = radar_lant.lant(db, "C01")
    finally:
        radar_lant._precizie_roluri = orig
    assert scris and X["n_bare"] == n0 and X["ts"] == T_ULT, (X["n_bare"], n0)
    assert X["control"]["birou"]["decizii_ctl"] == n0 and X["fara"] and all(f["decizie"] != "SCRIS" for f in X["fara"])
    radar_lant._CACHE.clear()
    Y = radar_lant.lant(db, "C01")
    assert Y["n_bare"] == n0 + 1 and Y["ts"] == T_ULT + H
    assert all(f["decizie"] == "SCRIS" for f in radar_lant.lant(db, "C01", ts=T_ULT)["fara"])
    ok("o singură stare a bazei pe răspuns: bara nouă și echipa fără rol rescrise de alt proces în timpul citirii apar abia la "
       "citirea următoare")


def test_doar_citire(path):
    from pariuai import radar_lant
    radar_lant._CACHE.clear()
    db = copie(path, "ro.db")
    h0 = sha(db)
    for kw in ({}, {"intrari": True}):
        radar_lant.lant(db, "C01", **kw)
        radar_lant.lant(db, "C02", **kw)
    assert sha(db) == h0
    gol = os.path.join(TMP, "gol.db")
    sqlite3.connect(gol).close()
    h1 = sha(gol)
    r = radar_lant.lant(gol, "C01")
    assert r["pornita"] is False and sha(gol) == h1
    assert sqlite3.connect(gol).execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] == 0
    lipsa = os.path.join(TMP, "nu_exista.db")
    try:
        radar_lant.lant(lipsa, "C01")
    except sqlite3.OperationalError:
        pass
    assert not os.path.exists(lipsa)
    ok("numai citire: baza rămâne identică octet cu octet; pe o bază goală nu creează tabele; o bază inexistentă nu e creată")


def test_web_si_panou(path):
    from pariuai.web import create_app

    class E:
        pass
    e = E()
    e.store = E()
    e.store.path = path
    app = create_app(e)
    routes = {r.path: r for r in app.routes if hasattr(r, "path")}
    for r in ("/api/academie/lant/{desk}", "/api/academie", "/api/academie/decizie/{desk}", "/api/academie/verificare", "/api/ceo",
              "/api/companie", "/api/birou", "/api/evenimente"):
        assert r in routes, r
    d = json.loads(routes["/api/academie/lant/{desk}"].endpoint("C01", None, 1).body)
    assert d["pornita"] and d["intrari"] and d["control"]["birou"]["decizii_refacute"] == d["control"]["birou"]["decizii_ctl"]
    d2 = json.loads(routes["/api/academie/lant/{desk}"].endpoint("C01", d["bare"][-1]["ts"], 0).body)
    assert d2["ts"] == d["bare"][-1]["ts"] and not d2["intrari"]
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for a in ('id="lnG"', 'id="lnVer"', 'id="lnVerD"', 'id="lnBar"', 'id="lnDesk"', 'id="lnIntr"', "function renderLant", "function lnVerT",
              "`/api/academie/lant/${encodeURIComponent(d)}", "lnLoad(desk,null)", "data-lnv", "data-lnc", 'data-ln="dec:', 'data-ln="net:',
              "UI = API", ".lant{display:grid"):
        assert a in html, a
    for a in ("function loadAcDec", "loadAcDec(); setInterval(loadAcDec, 60000)", "get('/api/academie/verificare')", 'id="acVer"',
              "function loadAcad", 'id="secCeo"', "get('/api/ceo')", 'id="secAcad"', 'id="secComp"', "get('/api/companie')",
              'id="secGen"', 'id="tLab"', 'id="secMiscari"', 'id="pnlSub"', "loadState(); loadRadar();", "setInterval(loadProb"):
        assert a in html, a                                         # panoul existent și ancorele altor culoare
    ok("ruta /api/academie/lant/{desk} (cu ts și filtrul de intrări, JSON valid) și panoul „Lanțul unei decizii” cu citirea înapoi "
       "UI = API; secțiunile existente și ancorele altor culoare rămân")


if __name__ == "__main__":
    print("Radar 15 — lanțul unei decizii de birou: analiști → coordonator → CIO → CRO → rezultat, pe orice bară")
    try:
        path = os.path.join(TMP, "acad.db")
        make_db(path)
        test_lantul(path)
        test_abateri(path)
        test_navigare(path)
        test_aceeasi_stare(path)
        test_doar_citire(path)
        test_web_si_panou(path)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"Toate cele {len(PASSED)} verificări au trecut.")
