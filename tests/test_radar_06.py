import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""Radar 06 — R4: rețeaua care crește singură, în panou (neuronii în timp, încercările păstrate/aruncate, IC-urile,
prezicerile de acum și ce s-a întâmplat cu cele de acum 6 h, verificate în bani pe piețele tranzacționabile).

Pe codul vechi pică: `pariuai.radar_retea` și `/api/retea` nu există; panoul nu arăta deloc rețeaua (doar un rând în jurnal).
Rulează: python tests/test_radar_06.py"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar06_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_385_600_000            # o oră fixă (UTC), multiplu de 6 h
BARE = [T0 + 6 * k * H for k in range(6)]   # bare la 6 h distanță: ferestrele de 6 h nu se suprapun
LICHIDE = [f"L{i}/USD:USD" for i in range(12)]
NELICHIDE = [f"N{i}/USD:USD" for i in range(12)]
SPREAD_L, FUND = 0.002, 0.0001


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def pred(sym, k):
    i = int(sym[1:].split("/")[0])
    return round(-0.3 + 0.6 * ((i + k) % 12) / 11, 4)    # ordinea se rotește de la o bară la alta


def make_store(nume="r06.db", minut=False, t0=T0):
    from pariuai import neuronal
    bare = [t0 + 6 * k * H for k in range(6)]
    st = Store(os.path.join(TMP, nume))
    st.conn.executescript(neuronal.SCHEMA)
    # 6 pași: 1,1,2,2,3,3 neuroni; 2 neuroni păstrați din 6 încercări
    ist = [(t0 + j * H, n, j + 1, a, 0.10 + j / 1000, None if j < 2 else 0.03 * (j - 3), 0 if j < 2 else 100 * j,
            None if j < 2 else 0.5, 1000, 1.0) for j, (n, a) in enumerate([(1, 0), (1, 0), (2, 1), (2, 0), (3, 1), (3, 0)])]
    st.executemany("INSERT INTO neuronal_istoric VALUES (?,?,?,?,?,?,?,?,?,?)", ist)
    mark = {s: 100.0 for s in LICHIDE + NELICHIDE + ["NTOP/USD:USD"]}
    pr, ir, cd = [], [], []
    for k, t in enumerate(bare):
        for s in mark:
            liq = s.startswith("L")
            p = 0.9 if s.startswith("NTOP") else pred(s, k)
            pr.append((t, s, p, None))
            ir.append((t, s, mark[s], mark[s], SPREAD_L if liq else 0.02, FUND, 0.0, 1e6 if liq else 1e6))
            cd.append((s, t, mark[s], mark[s], mark[s], mark[s], 10.0))
        m = 0.001 * (k - 2)                                   # mișcarea comună a pieței
        for s in mark:
            p = 0.9 if s.startswith("NTOP") else pred(s, k)
            r = (-p if s.startswith("L") else p) * 0.02 + m   # pe lichide rețeaua greșește invers, pe nelichide nimerește
            mark[s] = round(mark[s] * (1 + r), 8)
    st.executemany("INSERT INTO neuronal_pred VALUES (?,?,?,?)", pr)
    st.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", ir)
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", cd)
    if minut:
        st.conn.executescript(neuronal.SCHEMA.replace("neuronal_pred", "neuronal_pred_1m").replace("neuronal_istoric", "neuronal_istoric_1m"))
        st.executemany("INSERT INTO neuronal_istoric_1m VALUES (?,?,?,?,?,?,?,?,?,?)",
                       [(T0 + 600_000, 2, 3, 1, 0.02, None, 0, None, 500, 0.5)])
        st.executemany("INSERT INTO neuronal_pred_1m VALUES (?,?,?,?)", [(T0 + 600_000, s, 0.01, None) for s in LICHIDE[:7]])
    st.conn.commit()
    return st


def test_pas_si_istoric():
    from pariuai import radar_retea as RR
    st = make_store()
    R = RR.raport(st, now_ms=BARE[-1] + 2 * H)
    p = R["pas"]
    assert p["neuroni"] == 3 and p["incercari"] == 6 and p["pastrate"] == 2 and p["aruncate"] == 4 and p["pasi"] == 6, p
    assert [r["neuroni"] for r in R["istoric"]] == [1, 1, 2, 2, 3, 3] and sum(r["acceptat"] for r in R["istoric"]) == 2
    assert R["istoric"][0]["ic_live"] is None and abs(R["istoric"][-1]["directie"] - 50.0) < 1e-9, R["istoric"]
    assert R["minut"] is None
    ok("neuronii în timp și încercările: 3 neuroni = 2 păstrați din 6 încercări (4 aruncate), pas cu pas pentru grafic")
    return R


def test_acum_si_acum6h(R):
    A, Z = R["acum"], R["acum6h"]
    assert A["ts"] == BARE[-1] and len(A["long"]) == 5 and len(A["short"]) == 5, A
    assert all(x["simbol"].startswith("L") for x in A["long"] + A["short"]), A          # numai cele tranzacționabile
    assert A["nelichide_peste"] >= 1 and "NTOP/USD:USD" not in [x["simbol"] for x in A["long"]], A
    sc = [x["scor"] for x in A["long"]]
    assert sc == sorted(sc, reverse=True) and min(sc) > max(x["scor"] for x in A["short"]), A
    assert abs(A["long"][0]["cost_pb"] - (16 + SPREAD_L * 1e4)) < 1e-6, A["long"][0]
    assert "net_pb" not in A["long"][0]                                                  # fără rezultat înainte de +6 h
    # ultima bară verificată = cea de acum 6 h (bara de acum nu are încă bara de la +6 h)
    assert Z["ts"] == BARE[-2] and Z["ts_out"] == BARE[-1] and Z["n"] == 10 and Z["pe_mark_pct"] == 100, Z
    x = Z["long"][0]
    net = x["brut_pb"] - (16 + SPREAD_L * 1e4) - FUND * 6 * 1e4
    assert abs(x["net_pb"] - round(net, 1)) < 0.11 and x["verdict"] == ("corect" if x["brut_pb"] > 0 else "gresit"), x
    y = Z["short"][0]
    assert abs(y["net_pb"] - round(-y["brut_pb"] - (16 + SPREAD_L * 1e4) + FUND * 6 * 1e4, 1)) < 0.11, y
    ok(f"acum: primele 5 LONG / ultimele 5 SHORT tranzacționabile (o piață nelichidă cu scor mai mare e sărită); "
       f"acum 6 h: net = mișcarea pe sens − costul real ± funding (LONG {x['net_pb']:+.1f} pb), fără rezultat pe bara de acum")


def test_bani(R):
    B = R["bani"]
    assert B["bare"] == 5 and B["pana_la"] == BARE[-2] and B["pe_mark_pct"] == 100, B
    assert B["ic_lichide"] is not None and B["ic_lichide"] < -0.99, B["ic_lichide"]      # pe lichide rețeaua e inversată
    assert B["ic_lichide_pozitiv_pct"] == 0, B
    t = B["total"]
    assert t["n"] == 50 and t["blocuri"] == 5 and t["ic95"] is not None and t["pb"] < 0 and t["semn"] == -1, t
    assert B["long"]["n"] == 25 and B["short"]["n"] == 25, B
    q = B["trepte"]
    assert len(q) == 5 and q[0]["rel_pb"] > 0 > q[4]["rel_pb"] and q[0]["semn"] == 1 and q[4]["semn"] == -1, q
    ok(f"în bani pe piețele tranzacționabile: IC {B['ic_lichide']:+.2f} (rețeaua inversată acolo), top 5 L+S "
       f"{t['pb']:+.1f} ± {t['ic95']:.1f} pb/tr. pe 5 blocuri de 6 h; treptele scorului arată inversarea")


def test_minut_si_fara_date():
    from pariuai import radar_retea as RR
    st = make_store("r06_minut.db", minut=True)
    M = RR.raport(st, now_ms=BARE[-1] + 2 * H)["minut"]
    assert M and M["neuroni"] == 2 and M["pastrate"] == 1 and M["aruncate"] == 2 and M["piete"] == 7, M
    gol = Store(os.path.join(TMP, "gol.db"))
    G = RR.raport(gol, now_ms=BARE[-1])
    assert G["exista"] is False and G["pas"] is None and G["acum"] is None and G["bani"] is None, G
    ok("rețeaua la minut (R1) apare când are tabelele; fără rețea, raportul e gol, fără erori")


def test_web_si_panou():
    from pariuai import web
    import time
    t0 = int(time.time() * 1000) // (6 * H) * (6 * H) - 30 * H   # ruta folosește ora de acum
    st = make_store("r06_web.db", t0=t0)

    class Eng:
        store = st
        s = {"mod": "simulare", "capital_simulare": 10000.0}

    # fără TestClient (pe Windows lipsește httpx): ruta se apelează direct
    app = web.create_app(Eng())
    routes = {r.path: r for r in app.routes if hasattr(r, "path")}
    assert "/api/retea" in routes, sorted(routes)
    j = json.loads(routes["/api/retea"].endpoint().body)
    assert "eroare" not in j and j["pas"]["neuroni"] == 3 and j["acum6h"]["n"] == 10, j
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    assert 'id="secRetea"' in html and "/api/retea" in html and "function renderRetea" in html and "setInterval(loadRetea" in html
    assert "function reteaGrafic" in html and 'id="tRt6"' in html and 'id="tRtB"' in html and 'id="tRtT"' in html
    assert "#tPnlTip td{padding:3px 4px}" in html            # tabelul „Pe tip” nu mai iese din card la 1366 px
    ok("/api/retea răspunde; panoul are secțiunea rețelei (grafic, în bani, trepte, acum, acum 6 h)")


if __name__ == "__main__":
    print("Radar 06 — rețeaua care crește singură, în panou (R4)")
    try:
        R = test_pas_si_istoric()
        test_acum_si_acum6h(R)
        test_bani(R)
        test_minut_si_fara_date()
        test_web_si_panou()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"\nToate cele {len(PASSED)} verificări au trecut.")
