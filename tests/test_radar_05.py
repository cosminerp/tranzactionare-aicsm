import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""Radar 05 — clasamentul laboratorului în panou, după costuri (cardul culoarului Laborator; P-URGENT U3), și KPI-ul
„Tranzacții închise” din registrul contabil.

Pe codul vechi pică: `pariuai.radar_laborator` și `/api/laborator` nu există; tabelul vechi ordona brațele după
„rezultat %” (valoarea pozițiilor încă deschise) și arăta doar primele 12 din 26 (fără brațele U3 și fără controale);
KPI-ul din antet era Σ trades.pnl (fără comisionul de intrare și funding).
Rulează: python tests/test_radar_05.py"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar05_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402

from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_385_600_000            # o oră fixă (UTC), multiplu de 6 h
NOW = T0 + 48 * H


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def make_store(nume="r05.db"):
    from pariuai.laborator import Laborator
    st = Store(os.path.join(TMP, nume))
    Laborator(st)  # tabelele laboratorului (lab_strategii, lab_tranzactii, lab_mijloc)
    tr, mj = [], []
    # U3 Top 2: 12 tranzacții în 4 blocuri de 6 h, +30 pb pe închidere, +20 pb pe mijloc (constant ± 4)
    for k in range(12):
        t1 = T0 + (k // 3) * 6 * H + (k % 3) * H + H
        r = (30 + (4 if k % 2 else -4)) / 1e4
        tr.append(("exp_u3_top2", "X/USD:USD", 1 if k % 3 else -1, t1 - 6 * H, t1, r, r * 1000, "timp"))
        mj.append(("exp_u3_top2", "X/USD:USD", 1, t1 - 6 * H, t1, 1000.0, r * 1000, (20 + (4 if k % 2 else -4)) / 10, "timp"))
    # controlul U3 aleator: −10 pb (± 4), aceleași blocuri; pe mijloc −12 pb
    for k in range(12):
        t1 = T0 + (k // 3) * 6 * H + (k % 3) * H + H
        r = (-10 + (4 if k % 2 else -4)) / 1e4
        tr.append(("exp_u3_aleator2", "Y/USD:USD", 1, t1 - 6 * H, t1, r, r * 1000, "stop" if k < 3 else "timp"))
        mj.append(("exp_u3_aleator2", "Y/USD:USD", 1, t1 - 6 * H, t1, 1000.0, r * 1000, (-12 + (4 if k % 2 else -4)) / 10, "timp"))
    # U3 activ5: doar 2 tranzacții, un singur bloc → fără interval, fără culoare
    for k in range(2):
        tr.append(("exp_u3_activ5", "Z/USD:USD", 1, T0, T0 + 6 * H, 0.0050, 5.0, "timp"))
    # D2 rang AI: o tranzacție veche (înainte de 24 h)
    tr.append(("exp_d2_rang_ai", "Z/USD:USD", -1, T0 - 30 * H, T0 - 24 * H - H, -0.0100, -10.0, "rebalansare"))
    st.executemany("INSERT INTO lab_tranzactii VALUES (?,?,?,?,?,?,?,?)", tr)
    st.executemany("INSERT INTO lab_mijloc VALUES (?,?,?,?,?,?,?,?,?)", mj)
    return st


def strategii():
    # ordinea clasamentului vechi (după rezultat %): brațele cu poziții deschise sus, U3 jos
    return [{"id": "exp_d4_fund", "nume": "D4 ablație: B04 rezidual + funding singur (z_f > 1,5)", "zile": 1, "rezultat_pct": 0.51},
            {"id": "exp_d2_rang_ai", "nume": "D2: rangul AI (semnal_rang)", "zile": 1, "rezultat_pct": -0.79},
            {"id": "exp_d2_aleator", "nume": "D2 control aleator (seed 20261207)", "zile": 1, "rezultat_pct": -0.16},
            {"id": "productie", "nume": "Producție (setările de acum)", "zile": 2, "rezultat_pct": 0.0},
            {"id": "exp_u3_aleator2", "nume": "U3 control aleator: 2/bară din aceleași piețe lichide", "zile": 1, "rezultat_pct": -0.2},
            {"id": "exp_u3_activ5", "nume": "U3: Activitate minimă 5/zi (regula producției)", "zile": 1, "rezultat_pct": 0.0},
            {"id": "exp_u3_top2", "nume": "U3: Top 2/bară după E_net (spread < 1%)", "zile": 1, "rezultat_pct": 0.1}]


def test_modul_si_ordine():
    from pariuai import radar_laborator as RL
    st = make_store()
    C = RL.clasament(st, strategii(), {"exp_u3_top2": {"pos": {"A": {}, "B": {}}}}, "simulare", 10000.0, now_ms=NOW)
    R = C["randuri"]
    ids = [r["id"] for r in R]
    grupuri = [r["grup"] for r in R]
    assert grupuri[0] == "U3" and ids.index("exp_u3_aleator2") == max(i for i, g in enumerate(grupuri) if g == "U3"), ids
    assert ids.index("exp_u3_top2") < ids.index("exp_u3_activ5"), ids        # în grup: după pb, controlul la sfârșit
    assert "cont_peste_prag" in ids and "cont_invatare" in ids, ids
    assert ids.index("cont_invatare") < ids.index("productie") < ids.index("exp_d2_rang_ai") < ids.index("exp_d4_fund"), ids
    top = R[ids.index("exp_u3_top2")]
    assert top["deschise"] == 2 and top["inchise"] == 12 and top["long_n"] == 8 and top["short_n"] == 4, top
    assert next(r for r in R if r["id"] == "exp_u3_aleator2")["este_control"], R
    assert C["n_brate"] == 7 and C["cu_tranzactii"] == 4 and C["inchise"] == 27, C
    ok("toate brațele apar (U3 întâi, controlul la sfârșitul grupului, contul principal lângă U3), nu doar primele 12")
    return C


def test_cifre(C):
    R = {r["id"]: r for r in C["randuri"]}
    top, ctl, act, d2 = R["exp_u3_top2"], R["exp_u3_aleator2"], R["exp_u3_activ5"], R["exp_d2_rang_ai"]
    assert top["cifra"] == "mijloc" and abs(top["pb"] - 20.0) < 1e-6 and abs(top["inchidere"]["pb"] - 30.0) < 1e-6, top
    assert top["mijloc"]["blocuri"] == 4 and top["ic95"] is not None and top["ic95"] < 5 and top["semn"] == 1, top
    assert abs(ctl["pb"] + 12.0) < 1e-6 and ctl["semn"] == -1 and abs(ctl["stop_pct"] - 25.0) < 1e-6, ctl
    assert abs(top["fata_de_control_pb"] - 32.0) < 1e-6 and top["fata_de_control_semn"] == 1, top
    assert act["cifra"] == "inchidere" and abs(act["pb"] - 50.0) < 1e-6, act
    assert act["ic95"] is None and act["semn"] == 0 and act["fata_de_control_semn"] == 0, act   # 1 bloc: fără verdict
    assert d2["inchise"] == 1 and d2["inchise_24h"] == 0 and d2["control"] == "exp_d2_aleator", d2
    assert R["exp_d4_fund"]["control"] == "exp_d2_b04_rez" and R["exp_d4_fund"]["inchise"] == 0, R["exp_d4_fund"]
    ok("pb pe tranzacție pe mijloc (+20) lângă închidere (+30); ±95% pe blocuri de 6 h numai de la 3 blocuri; "
       "față de control +32 pb, colorat doar când intervalul nu atinge 0")


def test_cont_principal_din_registru():
    from pariuai import radar_laborator as RL
    from pariuai.broker import PaperBroker
    d = tempfile.mkdtemp(dir=TMP)
    st = Store(os.path.join(d, "memorie.db"))
    b = PaperBroker(st, 10000.0)
    b.file = type(b.file)(os.path.join(d, "simulare.json"))
    b.open("ETH/USD:USD", -1, 10, 100.0, 110.0, 2, "SHORT (scade): trend -0.4", 50, spread=0.001)
    b.apply_funding("ETH/USD:USD", -0.001, 100.0)      # SHORT plătește când rata e negativă
    b.close("ETH/USD:USD", 98.0, "țintă", spread=0.001)
    b.open("SOL/USD:USD", 1, 5, 200.0, 190.0, 2, "[învățare] LONG (crește): E_net +11.0 pb", 12, spread=0.001)
    b.close("SOL/USD:USD", 199.0, "timp expirat", spread=0.001)
    cash = float(b.cash) - 10000.0
    C = RL.clasament(st, [], {}, "simulare", 10000.0)
    R = {r["id"]: r for r in C["randuri"]}
    pp, inv = R["cont_peste_prag"], R["cont_invatare"]
    assert pp["inchise"] == 1 and inv["inchise"] == 1 and pp["short_n"] == 1 and inv["long_n"] == 1, (pp, inv)
    assert pp["din_registru"] and inv["din_registru"], (pp, inv)
    assert abs((pp["pnl_usd"] + inv["pnl_usd"]) - cash) < 0.01, (pp["pnl_usd"], inv["pnl_usd"], cash)  # = numerarul
    suma_pnl = sum(r[0] for r in st.query("SELECT pnl FROM trades"))
    assert abs(suma_pnl - cash) > 0.05, (suma_pnl, cash)  # Σ trades.pnl (vechiul KPI) nu e numerarul
    notional = 10 * float(st.query("SELECT entry FROM trades WHERE symbol='ETH/USD:USD'")[0][0])
    assert abs(pp["pb"] - pp["pnl_usd"] / notional * 1e4) < 0.1, pp
    ok(f"contul principal, peste prag și „învățare” separat, din registru: Σ net {pp['pnl_usd'] + inv['pnl_usd']:+.2f} $ = "
       f"numerarul (Σ trades.pnl ar fi {suma_pnl:+.2f} $)")


def test_web_si_panou():
    import json
    from pariuai import web
    st = make_store("r05_web.db")

    class Eng:
        store = st
        s = {"mod": "simulare", "capital_simulare": 10000.0}

        class broker:
            mode = "simulare"

        class lab:
            state = {"exp_u3_top2": {"pos": {"A": {}}}}

        def _lab_view(self):
            return {"strategii": strategii()}

    # fără TestClient (pe Windows lipsește httpx): ruta se apelează direct, ca în test_radar_02/03
    app = web.create_app(Eng())
    routes = {r.path: r for r in app.routes if hasattr(r, "path")}
    assert "/api/laborator" in routes, sorted(routes)
    j = json.loads(routes["/api/laborator"].endpoint().body)
    assert "eroare" not in j and j["randuri"][0]["grup"] == "U3" and j["inchise"] == 27, j
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    assert "/api/laborator" in html and "function renderLab" in html and "setInterval(loadLab" in html
    assert "slice(0,12)" not in html.split("function renderState")[1].split("async function loadState")[0]
    assert "PNLK" in html and "total_tranzactii" in html
    ok("/api/laborator răspunde; panoul desenează clasamentul și KPI-ul „Tranzacții închise” din registru")


if __name__ == "__main__":
    print("Radar 05 — clasamentul laboratorului după costuri")
    try:
        C = test_modul_si_ordine()
        test_cifre(C)
        test_cont_principal_din_registru()
        test_web_si_panou()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"\nToate cele {len(PASSED)} verificări au trecut.")
