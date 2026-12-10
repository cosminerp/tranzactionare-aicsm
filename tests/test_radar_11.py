import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 11 — K5 (PLAN, compania din 10.12): panoul companiei, numai din registrele ei.
Totalul față de generația existentă și aleator (aceleași cifre ca `company.orchestration.raport`), diferențele bară cu bară
cu interval, contribuția fiecărui birou (suma = totalul), organigrama cu starea birourilor, ideile ultimei bare cu ce au
făcut CIO și CRO (aprobat / redus / blocat / conflict / neales / experiment), calibrarea estimatului și statutul pe trepte.
Panoul doar citește: nu creează tabele și nu scrie nimic.
Rulează: python tests/test_radar_11.py"""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar11_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402

from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_400_000_000 // H * H
N_BARE = 30
NOW = T0 + (N_BARE + 1) * H


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def make_db(path):
    """Registrele companiei, scrise ca de `orchestration`: 30 de bare; compania bate generația cu 10 pb/bară (+ zgomot mic),
    ultima bară încă neevaluată, cu o idee aprobată, una redusă, una blocată, un conflict, una neleasă și experimente."""
    from pariuai.company import orchestration
    from pariuai.company.registry import BIROURI
    con = orchestration._con(path)
    rng = np.random.default_rng(3)
    desks = ["C01", "C02", "E03"]
    for i in range(N_BARE):
        ts = T0 + i * H
        ult = i == N_BARE - 1
        for d in BIROURI:
            st = "shadow" if d in desks else "research_only"
            con.execute("INSERT INTO comp_puls VALUES (?,?,?,?,?,?,?,?,?)",
                        (ts, d, st, 5 if st == "shadow" else 1, 4 if st == "shadow" else 0, 4 if st == "shadow" else 0,
                         2 if st == "shadow" else 0, 100 + i, NOW - 30 * 60_000))
        for j, d in enumerate(desks):
            for k, sens in enumerate((1, 1, -1, -1)):
                mu = 20.0 - 10 * k + 3 * j + (0.5 if i % 2 else 0.0)
                exp_ = int(mu <= 0)
                real = None if ult else float(-mu + rng.normal(0, 2))      # ordinea specialiștilor e inversată
                con.execute("INSERT INTO comp_oportunitati VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (ts, d, f"S{j}{k}/USD:USD", sens, 6, mu, mu - 300, mu + 300, 0.5 + mu / 1000, 180.0, 50 + i,
                             "specialist-ridge-v1", exp_, 0.001, real, 1))
        poz = [("S00/USD:USD", 1, "C01", 0.10, 0.10), ("S10/USD:USD", 1, "C02", 0.10, 0.05)]
        if ult:
            poz.append(("S20/USD:USD", 1, "E03", 0.08, 0.0))
        for sym, sens, d, wc, wr in poz:
            con.execute("INSERT INTO comp_portofoliu VALUES (?,?,?,?,?,?,?,?)",
                        (ts, sym, sens, d, 20.0, wc, wr, None if ult else 30.0 + i % 3))
        nc = None if ult else 0.10 * (30.0 + i % 3) + 0.05 * (30.0 + i % 3)
        con.execute("INSERT INTO comp_cicluri VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (ts, 0.28 if ult else 0.2, 0.15, "reduced",
                     json.dumps(["S10/USD:USD: redus de la 0.100 la 0.050"] + (["S20/USD:USD: spread 150 pb peste limită -> blocat"] if ult else []),
                                ensure_ascii=False),
                     json.dumps(["S21/USD:USD: E03 LONG +19 pb păstrat, C02 opus +8 pb respins"] if ult else [], ensure_ascii=False),
                     "2 poziții din 6 idei cu avantaj", "abc123", 40, NOW - 30 * 60_000,
                     nc, None if ult else nc - 10.0 + (1.0 if i % 2 else -1.0), None if ult else -2.0, None if ult else 0.9,
                     None if ult else NOW - 60_000))
    con.commit()
    con.close()


def test_total_si_birouri(st, path):
    from pariuai import radar_companie
    from pariuai.company import orchestration
    X = radar_companie.raport(st, now_ms=NOW)
    R = orchestration.raport(path)
    assert X["exista"] and X["total"] == R["total"], (X.get("total"), R["total"])
    assert X["total"]["bare_evaluate"] == N_BARE - 1 and X["bare"] == N_BARE
    rb = {b["desk"]: b for b in R["birouri"]}
    for b in X["birouri"]:
        r = rb[b["desk"]]
        for k in ("stare", "instrumente", "eligibile", "evidenta", "idei_evaluate", "net_idei_pb", "idei_cu_avantaj",
                  "net_cu_avantaj_pb", "net_long_pb", "net_short_pb"):
            assert b[k] == r[k], (b["desk"], k, b[k], r[k])
    assert [b["stare"] for b in X["birouri"][:3]] == ["shadow"] * 3 and len(X["birouri"]) == 20
    ok("totalul și birourile: exact cifrele din `company.orchestration.raport` (29 de bare evaluate, 20 de birouri)")
    return X


def test_comparatii(X):
    fg, fa = X["fata_de_generatie"], X["fata_de_aleator"]
    assert abs(fg["pb"] - 10.0) < 0.2 and fg["ic95"] is not None and fg["ic95"] < 2 and fg["semn"] == 1, fg
    assert fa["semn"] == 1 and X["percentila_pct"] == 90
    assert len(X["cumulat"]) == N_BARE - 1 and abs(X["cumulat"][-1][1] - X["total"]["net_companie_total_pb"]) < 0.1
    c = {b["desk"]: b["contributie_pb"] for b in X["birouri"] if b["contributie_pb"] is not None}
    assert set(c) == {"C01", "C02"} and abs(sum(c.values()) - X["total"]["net_companie_total_pb"]) < 0.05, c
    assert abs(X["contributii_suma_pb"] - X["total"]["net_companie_total_pb"]) < 0.05
    ok(f"compania − generația {fg['pb']:+.1f} ± {fg['ic95']:.1f} pb/bară (verde: intervalul nu atinge 0); "
       f"Σ contribuțiile birourilor = totalul companiei ({X['contributii_suma_pb']:+.1f} pb)")


def test_ultima_bara(X):
    U = X["ultima"]
    assert U["ts"] == T0 + (N_BARE - 1) * H and not U["evaluata"] and U["se_evalueaza_dupa"] == U["ts"] + 7 * H
    s = {r["symbol"]: r["stare"] for r in U["idei"]}
    assert s["S00/USD:USD"] == "aprobat" and s["S10/USD:USD"] == "redus" and s["S20/USD:USD"] == "blocat", s
    assert s["S21/USD:USD"] == "conf" and s["S01/USD:USD"] == "neales" and s["S03/USD:USD"] == "exp", s
    assert [r["stare"] for r in U["idei"][:3]] == ["aprobat", "redus", "blocat"]
    red = next(r for r in U["idei"] if r["stare"] == "redus")
    assert "10.0%" in red["motiv"] and "5.0%" in red["motiv"]
    assert U["verdict"] == "reduced" and len(U["motive_cro"]) == 2 and len(U["conflicte"]) == 1
    C = X["cro"]
    assert C["pozitii_propuse"] == 2 * N_BARE + 1 and C["pozitii_reduse"] == N_BARE and C["pozitii_blocate"] == 1
    assert dict(C["motive"]) == {"redus la plafon": N_BARE, "blocat: spread peste limită": 1}, C["motive"]
    ok("ultima bară: aprobat / redus / blocat de CRO, conflict și neales la CIO, experimentele, fiecare cu motivul din registru")


def test_calibrare_si_statut(st, X):
    from pariuai import radar_companie
    K = X["calibrare"]
    assert K["ic"]["pb"] < -0.9 and K["ic"]["n"] == N_BARE - 1, K["ic"]
    q = K["chintile"]
    assert len(q) == 5 and q[0]["mu_pb"] < q[-1]["mu_pb"] and q[0]["realizat_pb"] > q[-1]["realizat_pb"]
    assert K["cu_avantaj"]["pb"] < K["fara_avantaj"]["pb"]
    t = {s["treapta"]: s["ok"] for s in X["statut"]}
    assert t["VERIFICAT PE STAȚIE"] and t["VALIDAT STATISTIC"] and t["TESTAT PE REPLAY REAL"]
    Y = radar_companie.raport(st, now_ms=NOW + 5 * H)
    assert not {s["treapta"]: s["ok"] for s in Y["statut"]}["VERIFICAT PE STAȚIE"]
    assert abs(Y["intarziere_h"] - 7.0) < 1e-6 and abs(X["intarziere_h"] - 2.0) < 1e-6
    ok("calibrarea: ordinea inversată se vede (IC sub 0, chintila de sus pierde cel mai mult); "
       "„verificat pe stație” numai cu un ciclu scris în ultimele 2 h")


def test_doar_citire():
    from pariuai import radar_companie
    p = os.path.join(TMP, "gol.db")
    st = Store(p)
    inainte = st.query("SELECT name FROM sqlite_master ORDER BY name")
    m0 = os.path.getmtime(p)
    X = radar_companie.raport(st, now_ms=NOW)
    assert X["exista"] is False and "nu există încă" in X["stare"]
    assert st.query("SELECT name FROM sqlite_master ORDER BY name") == inainte and os.path.getmtime(p) == m0
    ok("fără registre: panoul spune că lipsesc și nu creează nicio tabelă")


def test_web_si_panou(st, path):
    from pariuai.web import create_app

    class E:
        pass
    e = E()
    e.store = st
    app = create_app(e)
    routes = {r.path: r for r in app.routes if hasattr(r, "path")}
    assert "/api/companie" in routes
    n0 = sqlite3.connect(path).execute("SELECT COUNT(*), SUM(w_cro) FROM comp_portofoliu").fetchone()
    r = routes["/api/companie"].endpoint()
    assert r.status_code == 200
    d = json.loads(r.body)
    assert d["exista"] and d["total"]["bare_evaluate"] == N_BARE - 1 and len(d["ultima"]["idei"]) == 12
    assert sqlite3.connect(path).execute("SELECT COUNT(*), SUM(w_cro) FROM comp_portofoliu").fetchone() == n0
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for a in ('id="secComp"', 'id="cpOrg"', 'id="tCpB"', "function renderComp", "get('/api/companie')", "loadComp(); setInterval(loadComp"):
        assert a in html, a
    for a in ('id="secGen"', 'id="tLab"', 'id="secMiscari"', 'id="pnlSub"', "loadState(); loadRadar();", "setInterval(loadProb"):
        assert a in html, a                                         # ancorele celorlalte culoare rămân
    ok("API-ul /api/companie răspunde din registre (fără să le schimbe); panoul are secțiunea, ancorele altor culoare neatinse")


if __name__ == "__main__":
    print("Radar 11 — K5: panoul companiei, din registre")
    try:
        path = os.path.join(TMP, "comp.db")
        st = Store(path)
        make_db(path)
        X = test_total_si_birouri(st, path)
        test_comparatii(X)
        test_ultima_bara(X)
        test_calibrare_si_statut(st, X)
        test_doar_citire()
        test_web_si_panou(st, path)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"Toate cele {len(PASSED)} verificări au trecut.")
