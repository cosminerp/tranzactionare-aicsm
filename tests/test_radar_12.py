import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 12 — pagina biroului (MANDAT_COMPANIE §11 „Pagina desk”): unde pierde fiecare birou — în direcție, în cost
sau în selecție? Pe fiecare idee maturizată: brut (mișcarea pe sensul ideii), cost (brut − net, exact costul netului),
selecția (netul ideii − media piețelor eligibile ale biroului, aceeași latură și bară), regimul BTC la decizie, piețele
biroului, perechile LONG + SHORT pe aceeași piață și pozițiile din portofoliul companiei. Numai din registre, numai citit.
Rulează: python tests/test_radar_12.py"""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar12_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402

from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_400_000_000 // H * H
N = 24                                   # bare de decizie; ultima încă nematurizată
NOW = T0 + (N + 1) * H
C01 = ["BTC", "ETH", "SOL", "XRP", "BNB", "DOGE"]   # universul eligibil al biroului C01 (registry)
COST = 20.0


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def brut(i, j):
    return 10.0 * (j - 2.5) + 5.0 * (i % 3 - 1)


def make_db(path):
    """Biroul C01 alege perfect (cele 2 LONG cu brutul cel mai mare, cele 2 SHORT cu brutul cel mai mic); costul e exact
    20 pb pe fiecare scenariu; ADA (tot C01) are spread de 2% și nu intră în univers. Biroul E01 are o singură piață
    (NVDAX) și propune LONG și SHORT pe ea la fiecare bară. BTC urcă pe 24 h la primele 12 bare și scade apoi."""
    from pariuai.company import orchestration
    from pariuai.experiment_scenarii import SCHEMA_DECIZIE, SCHEMA_SCENARII
    con = orchestration._con(path)
    con.execute(SCHEMA_SCENARII)
    con.execute(SCHEMA_DECIZIE)
    for k in range(-30, N + 1):
        c = 100.0 if k < 0 else (110.0 if k < 12 else 90.0)
        con.execute("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", ("BTC/USD:USD", T0 + k * H, c, c, c, c, 1.0))
    for i in range(N):
        ts = T0 + i * H
        ult = i == N - 1
        piete = [(f"{b}/USD:USD", brut(i, j), 0.0005) for j, b in enumerate(C01)] + \
                [("ADA/USD:USD", 900.0, 0.02), ("NVDAX/USD:USD", 3.0 * (i % 2) - 1.0, 0.001)]
        for sym, b, sp in piete:
            con.execute("INSERT INTO lab_scenarii (ts, symbol, h, sp0, sp1, fund_pb, brut_pb, net_long_pb, net_short_pb) "
                        "VALUES (?,?,?,?,?,?,?,?,?)", (ts, sym, 6, sp, sp, 0.0, b, b - COST, -b - COST))
            con.execute("INSERT INTO lab_scenarii_decizie (ts, symbol, ansamblu) VALUES (?,?,?)", (ts, sym, 0.1))
        ordine = sorted(range(len(C01)), key=lambda j: brut(i, j))
        idei = [(C01[ordine[-1]], 1, 0), (C01[ordine[-2]], 1, 1), (C01[ordine[0]], -1, 0), (C01[ordine[1]], -1, 1)]
        for b, sens, exp_ in idei:
            j = C01.index(b)
            net = sens * brut(i, j) - COST
            con.execute("INSERT INTO comp_oportunitati VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (ts, "C01", f"{b}/USD:USD", sens, 6, 15.0 if not exp_ else -5.0, -200.0, 200.0, 0.55, 120.0, 500,
                         "specialist-ridge-v1", exp_, 0.0005, None if ult else net, 1))
        nv = 3.0 * (i % 2) - 1.0
        for sens in (1, -1):
            con.execute("INSERT INTO comp_oportunitati VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (ts, "E01", "NVDAX/USD:USD", sens, 6, -10.0, -200.0, 200.0, 0.45, 120.0, 50,
                         "specialist-ridge-v1", 1, 0.001, None if ult else sens * nv - COST, 1))
        top = C01[ordine[-1]]
        con.execute("INSERT INTO comp_portofoliu VALUES (?,?,?,?,?,?,?,?)",
                    (ts, f"{top}/USD:USD", 1, "C01", 15.0, 0.1, 0.1, None if ult else brut(i, C01.index(top)) - COST))
        for d, st, n in (("C01", "shadow", 7), ("E01", "shadow", 1), ("R02", "research_only", 1)):
            con.execute("INSERT INTO comp_puls VALUES (?,?,?,?,?,?,?,?,?)", (ts, d, st, n, n, 4, 2, 500, NOW - 60_000))
    con.commit()
    con.close()


def asteptat():
    """Selecția exactă a lui C01, calculată independent: idee − media celor 6 piețe eligibile, aceeași latură și bară."""
    sel = []
    for i in range(N - 1):
        b = [brut(i, j) for j in range(len(C01))]
        m = float(np.mean(b))
        o = sorted(b)
        sel += [o[-1] - m, o[-2] - m, -o[0] + m, -o[1] + m]
    return float(np.mean(sel))


def test_descompunere(st):
    from pariuai import radar_birou
    X = radar_birou.pagina(st, now_ms=NOW)
    assert X["exista"] and X["idei_evaluate"] == (N - 1) * 6, X.get("idei_evaluate")
    R = {b["desk"]: b for b in X["birouri"]}
    assert set(R) == {"C01", "E01"}, set(R)
    c = R["C01"]
    assert abs(c["cost_pb"] - COST) < 1e-9, c["cost_pb"]
    assert abs(c["brut_pb"] - c["cost_pb"] - c["net"]["pb"]) < 0.11, (c["brut_pb"], c["cost_pb"], c["net"]["pb"])
    e = asteptat()
    assert abs(c["selectie"]["pb"] - round(e, 1)) < 0.051 and c["selectie"]["semn"] == 1, (c["selectie"], e)
    assert c["eligibile_mediana"] == 6, c["eligibile_mediana"]          # ADA (spread 2%) nu intră în univers
    assert c["directie_pct"] > 80 and c["perechi_ls"] == 0 and c["cu_avantaj"]["n"] == (N - 1) * 2
    I = X["companie_idei"]
    assert abs(I["brut_pb"] - I["cost_pb"] - I["net"]["pb"]) < 0.11 and abs(I["cost_pb"] - COST) < 1e-9
    P = X["companie_pozitii"]
    assert P["n"] == N - 1 and abs(P["cost_pb"] - COST) < 1e-9 and P["net"]["semn"] == 1, P
    ok(f"brut − cost = net pe fiecare birou (C01: {c['brut_pb']:+.1f} − {c['cost_pb']:.1f} = {c['net']['pb']:+.1f} pb); "
       f"selecția exactă față de cele 6 piețe eligibile: {c['selectie']['pb']:+.1f} pb (calculat independent {e:+.2f}), verde")
    return X


def test_perechi_si_regim(st, X):
    from pariuai import radar_birou
    R = {b["desk"]: b for b in X["birouri"]}
    assert R["E01"]["perechi_ls"] == N and R["E01"]["bare_cu_idei"] == N and X["perechi_ls"] == N, R["E01"]
    assert R["E01"]["eligibile_mediana"] == 1 and abs(R["E01"]["brut_pb"]) < 1e-9   # LONG + SHORT pe aceeași piață: brut 0
    assert abs(R["E01"]["net"]["pb"] + COST) < 1e-9
    Y = radar_birou.pagina(st, "c01", now_ms=NOW)
    B = Y["birou"]
    g = {r["eticheta"]: r for r in B["comparatii"]}
    assert g["BTC urcă pe 24 h la decizie"]["n"] == 12 * 4, g["BTC urcă pe 24 h la decizie"]["n"]
    assert g["BTC scade pe 24 h la decizie"]["n"] == (N - 1 - 12) * 4
    assert g["LONG"]["n"] == g["SHORT"]["n"] == (N - 1) * 2 and g["Cu avantaj estimat (pot intra în portofoliu)"]["n"] == (N - 1) * 2
    u = [r for r in B["comparatii"] if r.get("univers")]
    assert len(u) == 2 and all(r["n"] == N - 1 for r in u)
    ul = float(np.mean([np.mean([brut(i, j) for j in range(len(C01))]) - COST for i in range(N - 1)]))
    assert abs(u[0]["net"]["pb"] - round(ul, 1)) < 0.051, (u[0]["net"], ul)
    ok(f"perechile LONG + SHORT pe aceeași piață se văd (E01: {R['E01']['perechi_ls']}/{N} bare, brut 0, net = −costul pe fiecare idee); "
       "regimul BTC la decizie: 48 de idei la BTC în urcare, 44 la BTC în scădere; universul mereu LONG / SHORT, exact")
    return B


def test_piete_si_pozitii(B):
    assert B["desk"] == "C01" and B["cifre"]["n"] == (N - 1) * 4 and B["model"] == "specialist-ridge-v1"
    M = {p["symbol"]: p for p in B["piete"]}
    assert set(M) == {f"{b}/USD:USD" for b in C01} and B["piete_total"] == 6, set(M)
    btc = M["BTC/USD:USD"]                                          # brutul cel mai mic -> mereu SHORT
    assert btc["ales_short"] == N and btc["ales_long"] == 0 and btc["bare_eligibila"] == N
    nl = float(np.mean([brut(i, 0) - COST for i in range(N)]))
    assert abs(btc["univ_long_pb"] - round(nl, 1)) < 0.051 and btc["ultima_idee"]["sens"] == -1
    Pr = B["pozitii_rezumat"]
    assert Pr["aprobate"] == N and Pr["evaluate"] == N - 1 and Pr["contributie_pb"] is not None
    assert len(B["pozitii"]) == N and B["pozitii"][0]["ts"] == T0 + (N - 1) * H and B["pozitii"][0]["realizat_pb"] is None
    assert B["teze"] is None and "K6" in B["teze_stare"]               # tezele nu se inventează
    c = B["cifre"]
    assert c["castig_mediu_pb"] is not None and c["scadere_max_pb"] is not None and c["zile"] >= 1
    assert len(B["cumulat"]) == N - 1
    ok("piețele biroului (aleasă LONG / SHORT, net când aleasă, mereu LONG / SHORT, ultima idee), pozițiile din portofoliu; "
       "tezele (K6) marcate lipsă, nu inventate")


def test_doar_citire(path):
    from pariuai import radar_birou
    p = os.path.join(TMP, "gol.db")
    st = Store(p)
    inainte = st.query("SELECT name FROM sqlite_master ORDER BY name")
    m0 = os.path.getmtime(p)
    X = radar_birou.pagina(st, "C01", now_ms=NOW)
    assert X["exista"] is False and "nu există încă" in X["stare"]
    assert st.query("SELECT name FROM sqlite_master ORDER BY name") == inainte and os.path.getmtime(p) == m0
    from pariuai.company import orchestration
    p2 = os.path.join(TMP, "fara_scenarii.db")
    orchestration._con(p2).close()
    st2 = Store(p2)
    t2 = st2.query("SELECT name FROM sqlite_master ORDER BY name")
    X2 = radar_birou.pagina(st2, now_ms=NOW)
    assert X2["exista"] is False and "M3" in X2["stare"] and st2.query("SELECT name FROM sqlite_master ORDER BY name") == t2
    con = sqlite3.connect(path)
    n0 = [con.execute(f"SELECT COUNT(*) FROM {t}").fetchone() for t in ("comp_oportunitati", "comp_portofoliu", "lab_scenarii")]
    radar_birou.pagina(Store(path), "C01", now_ms=NOW)
    assert [con.execute(f"SELECT COUNT(*) FROM {t}").fetchone() for t in ("comp_oportunitati", "comp_portofoliu", "lab_scenarii")] == n0
    ok("fără registre sau fără scenarii: spune ce lipsește și nu creează nicio tabelă; cu registre: nu schimbă nimic")


def test_web_si_panou(st, path):
    from pariuai.web import create_app

    class E:
        pass
    e = E()
    e.store = st
    app = create_app(e)
    routes = {r.path: r for r in app.routes if hasattr(r, "path")}
    assert "/api/birou" in routes and "/api/companie" in routes
    r = routes["/api/birou"].endpoint(d="C01")
    assert r.status_code == 200
    d = json.loads(r.body)
    assert d["exista"] and d["birou"]["desk"] == "C01" and len(d["birouri"]) == 2
    d = json.loads(routes["/api/birou"].endpoint(d="e01").body)
    assert d["birou"]["desk"] == "E01" and d["birou"]["cifre"]["perechi_ls"] == N
    d = json.loads(routes["/api/birou"].endpoint(d="x';--").body)
    assert d["birou"]["desk"] == "X" and d["birou"].get("gol")
    d = json.loads(routes["/api/birou"].endpoint(d="").body)
    assert "birou" not in d and d["exista"]
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for a in ('id="bpK"', 'id="bpBody"', "function renderBirou", "get('/api/birou?d='", "bpSel(d.dataset.d)", "loadBirou(); }"):
        assert a in html, a
    for a in ('id="secComp"', 'id="cpOrg"', 'id="tCpB"', "function renderComp", "get('/api/companie')",
              "loadComp(); setInterval(loadComp", 'id="secGen"', 'id="tLab"', 'id="secMiscari"', 'id="pnlSub"',
              "loadState(); loadRadar();", "setInterval(loadProb"):
        assert a in html, a                                         # K5 și ancorele celorlalte culoare rămân
    ok("API-ul /api/birou răspunde din registre (numele biroului curățat); panoul are pagina biroului; K5 și ancorele "
       "altor culoare neatinse")


if __name__ == "__main__":
    print("Radar 12 — pagina biroului: direcție, cost sau selecție")
    try:
        path = os.path.join(TMP, "comp.db")
        st = Store(path)
        make_db(path)
        X = test_descompunere(st)
        B = test_perechi_si_regim(st, X)
        test_piete_si_pozitii(B)
        test_doar_citire(path)
        test_web_si_panou(st, path)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"Toate cele {len(PASSED)} verificări au trecut.")
