import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 30 — beculețul DEC în bani, în afara eșantionului (radar_calibrare.py, rularea 33; protocol B20 „calibrare în bani”
și C „Decizie și risc: E_net cu incertitudine”): la fiecare bară, banda de 80% și media treptei de E_net numai din perechile
(caz × sens) mature înainte de bară; abaterea promis − realizat, panta, acoperirea benzii, DEC verde; piețele de acum cu banda
lor; controlul DB = API (SQL, renumărare rând cu rând, banda refăcută de la zero); ruta și blocul din pagină.
Pică pe codul vechi: modulul `radar_calibrare` lipsește.
Rulează: python tests/test_radar_30.py"""
import hashlib
import math
import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar30_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_500_800_000          # o oră fixă (UTC), multiplu de 6 h
Z = [-95.0 + 10.0 * k for k in range(20)]   # zgomotul: 20 de valori egal distanțate, media 0


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def cazuri(nbare=120, piete=5, panta=1.0, e_long=None, cost=26.0):
    """Cazuri construite direct (coloanele din radar_probabilitate.date_cazuri), cu rezultatul știut:
    net LONG = panta × E_long + z, cost real = cost la decizie = `cost`, funding 0 → E_short = −2·cost − E_long."""
    rows = []
    for b in range(nbare):
        ts = T0 + b * H
        for p in range(piete):
            eL = e_long(b, p) if e_long else -30.0
            z = Z[(7 * b + 3 * p) % 20]       # pe fiecare piață, 20 de bare la rând trec prin toate cele 20 de valori
            yL = panta * eL + z
            eS = -2 * cost - eL
            rows.append({"ts": ts, "symbol": f"P{p}", "horizon": 6, "e_long_pb": eL, "e_short_pb": eS,
                         "brut_pb": yL + cost, "cost_real_pb": cost, "fund_long_pb": 0.0,
                         "sens": 1 if eL >= eS else -1})
    return pd.DataFrame(rows)


def test_calibrat():
    from pariuai import radar_calibrare as rc
    d = cazuri()
    P = rc.perechi(d)
    assert len(P) == 2 * len(d)
    # identitatea: net LONG + net SHORT = −2 × costul real, pe fiecare caz
    g = P.groupby(["ts", "symbol"])["y"].sum()
    assert np.allclose(g.to_numpy(), -52.0)
    w = rc.walk_forward(d, min_antrenare=200)
    # E_net promis = −22 (SHORT ales: −22 > −30), realizat = −22 − z, z cu media 0 → abaterea ≈ 0
    assert w["cazuri"] > 400 and w["bare"] > 80, w
    assert abs(w["promis"] - (-22.0)) < 1e-9 and abs(w["abatere"]) < 1.0 and abs(w["realizat"] + 22.0) < 1.0, w
    # banda 10–90 a 20 de valori egal distanțate cuprinde 16 din 20 → 80%
    assert 77.0 <= w["acoperire_pct"] <= 83.0, w["acoperire_pct"]
    assert w["verde"]["n"] == 0 and "n-a fost verde" in rc.verdict(w)
    # cu numai două valori de E_net (−30 / −22), panta = 1 − media zgomotului pe prefix / 4: aproape de 1, nu exact
    assert w["panta_ultima"] is not None and abs(w["panta_ultima"] - 1.0) < 0.4, w["panta_ultima"]
    ok(f"E_net calibrat (net = E_net + zgomot): abatere {w['abatere']:+.2f} pb, panta {w['panta_ultima']:.3f}, "
       f"banda de 80% acoperă {w['acoperire_pct']:.1f}% pe {w['cazuri']} de cazuri în afara eșantionului")


def test_supraincrezator():
    from pariuai import radar_calibrare as rc
    # jumătate din piețe promit mult (E_net LONG +40 / +80, verde), dar câștigă numai un sfert din promisiune
    d = cazuri(e_long=lambda b, p: (40.0 if b % 2 else 80.0) if p < 2 else -30.0, panta=0.25)
    w = rc.walk_forward(d, min_antrenare=200)
    v = w["verde"]
    assert v["n"] > 150, v
    assert abs(v["promis"] - 60.0) < 1.0 and abs(v["realizat"] - 15.0) < 2.0, v      # 0,25 × 60
    assert v["ic95"] is not None and v["blocuri"] >= 3
    # panta din trecut < 1: promisiunea e prea mare; abaterea pe toate e pozitivă
    assert w["abatere"] > 5.0 and w["panta_ultima"] < 0.9, (w["abatere"], w["panta_ultima"])
    txt = rc.verdict(w)
    assert f"DEC verde: promis {v['promis']:+.1f} → realizat {v['realizat']:+.1f}" in txt and "cazuri" in txt, txt
    ok(f"E_net supraîncrezător: DEC verde promis {v['promis']:+.1f} → realizat {v['realizat']:+.1f} ± {v['ic95']:.1f} pb "
       f"({v['n']}), panta {w['panta_ultima']:.2f}")


def test_fara_viitor():
    from pariuai import radar_calibrare as rc
    d = cazuri(e_long=lambda b, p: -30.0 + 3.0 * ((b * 7 + p * 3) % 11))
    w1 = rc.walk_forward(d, min_antrenare=200)
    Tx = int(d["ts"].iloc[len(d) // 2])
    d2 = d.copy()
    viitor = d2["ts"] + d2["horizon"] * H > Tx            # rezultatele care NU erau cunoscute la Tx
    d2.loc[viitor, "brut_pb"] = d2.loc[viitor, "brut_pb"] * -7.0 + 500.0
    w2 = rc.walk_forward(d2, min_antrenare=200)
    a = w1["rand"][w1["rand"]["ts"] <= Tx].reset_index(drop=True)
    b = w2["rand"][w2["rand"]["ts"] <= Tx].reset_index(drop=True)
    assert len(a) == len(b) > 100
    for c in ("p10", "p90", "medie_treapta", "antrenare", "panta"):
        assert np.allclose(a[c].to_numpy(float), b[c].to_numpy(float), equal_nan=True), c
    # după Tx banda se schimbă (altfel testul n-ar dovedi nimic)
    a2 = w1["rand"][w1["rand"]["ts"] > Tx + 6 * H]
    b2 = w2["rand"][w2["rand"]["ts"] > Tx + 6 * H]
    assert not np.allclose(a2["p90"].to_numpy(float), b2["p90"].to_numpy(float))
    # perechile mature la bară = cele cu ts + orizont ≤ T, numărate direct
    for T, g in w1["rand"].groupby("ts"):
        assert int(g["antrenare"].iloc[0]) == 2 * int(((d["ts"] + d["horizon"] * H) <= T).sum())
    ok(f"fără viitor: rezultatele schimbate după bara {len(a)} de rânduri nu mută banda de dinainte; "
       "perechile mature = ts + orizont ≤ T pe fiecare bară")


def make_db(path, nb=90, piete=4):
    from pariuai.store import Store
    st = Store(path)
    rng = np.random.default_rng(7)
    sp = [0.0010, 0.0030, 0.0005, 0.0020]
    ir, pr = [], []
    marks = {}
    for p in range(piete):
        x = 100.0 * np.exp(np.cumsum(rng.normal(0, 0.006, nb + 8)))
        marks[p] = x
        for b in range(nb + 8):
            ir.append((T0 + b * H, f"M{p}", float(x[b]), float(x[b]), sp[p], 0.00002 * (p - 1), 0.0, 1e7))
    now = T0 + (nb + 7) * H
    for b in range(nb):
        for p in range(piete):
            x = marks[p]
            real = math.log(x[b + 6] / x[b])
            mu = 0.004 * math.sin(b / 5.0 + p) + 0.5 * real * (p % 2)       # pe M1 / M3 promisiunea știe ceva
            ev = 1 if T0 + (b + 6) * H <= now else 0
            pr.append((T0 + b * H, f"M{p}", "ansamblu", 6, mu * 50, mu, float(x[b]), real if ev else None, ev, -1))
            if b % 9 == 0:   # o a doua copie a barei (repornire): ignorată
                pr.append((T0 + b * H, f"M{p}", "ansamblu", 6, 0.9, 0.05, float(x[b]), real if ev else None, ev, -1))
    st.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", ir)
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, "
                   "regime) VALUES (?,?,?,?,?,?,?,?,?,?)", pr)
    return st, now


def md5(p):
    return hashlib.md5(Path(p).read_bytes()).hexdigest()


def test_db():
    from pariuai import radar_calibrare as rc
    from pariuai import radar_probabilitate as rp
    db = os.path.join(TMP, "r30.db")
    st, now = make_db(db)
    d = rp.date_cazuri(st, now, zile=30)
    st.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    st.conn.close()
    h0 = md5(db)
    dec = pd.DataFrame({"symbol": ["M0", "M1", "M2"], "e_long_pb": [-30.0, 25.0, None], "e_short_pb": [-12.0, -60.0, None]})
    out = rc.calibrare_db(db, dec, now_ms=now, min_antrenare=100)
    assert md5(db) == h0                                         # numai citire, octet cu octet
    assert out["versiune"] == "radar-calib-1" and out["n_cazuri"] == len(d) > 300, (out["n_cazuri"], len(d))
    assert out["n_perechi"] == 2 * len(d) and sum(t["n"] for t in out["trepte"]) == 2 * len(d)
    C = out["control"]
    assert C["total"] >= 10 and C["ok"] == C["total"], [x for x in C["verificari"] if not x["ok"]]
    o = out["oos"]
    assert o["cazuri"] > 100 and 50.0 <= o["acoperire_pct"] <= 100.0 and o["ic_spearman"] is not None
    # piețele de acum: sensul mai bun, treapta și banda ei; fără E_net = lipsă (nu zero)
    p0, p1 = out["piete"]["M0"], out["piete"]["M1"]
    assert p0["sens"] == -1 and p0["e_best"] == -12.0 and p0["treapta"] == "−15 … −5"
    assert p1["sens"] == 1 and p1["e_best"] == 25.0 and p1["treapta"] == "peste +20 (verde)"
    assert "M2" not in out["piete"]
    t5 = [t for t in out["trepte"] if t["treapta"] == "−15 … −5"][0]
    assert p0["n"] == t5["n"] and p0["p10"] == t5["p10"] and p0["realizat"] == t5["realizat"]
    assert "_wf" not in out and "rand" not in out["oos"]
    ok(f"pe bază (numai citire, octet cu octet): {out['n_cazuri']} de cazuri, control DB = API {C['ok']}/{C['total']}, "
       f"acoperire {o['acoperire_pct']:.1f}%, piețele de acum cu banda treptei; {out['durata_s']} s")
    # controlul prinde un drum API stricat: o treaptă cu n greșit, o bară cu banda judecată greșit
    from pariuai.radar_calibrare import _Ro
    S = _Ro(db)
    try:
        dd = rp.date_cazuri(S, now, 30)
        w = rc.walk_forward(dd, 100)
        rez = {"n_cazuri": len(dd) + 1, "n_bare": int(dd["ts"].nunique()), "trepte": rc.harta(rc.perechi(dd)), "_wf": w}
        rez["trepte"][2]["n"] += 1
        R = w["rand"].copy()
        Tlast = R["ts"].max()
        i = R.index[(R["ts"] == Tlast) & R["ales"]][0]
        R.loc[i, "in_banda"] = not bool(R.loc[i, "in_banda"])
        rez["_wf"] = dict(w, rand=R)
        c2 = rc.control_db(S.con, dd, rez, now, 30)
    finally:
        S.close()
    rau = [x["verificare"] for x in c2["verificari"] if not x["ok"]]
    assert len(rau) == 3 and any("cazuri" in x for x in rau) and any("acoperirea" in x for x in rau), rau
    ok("controlul prinde 3 abateri: numărul de cazuri, n-ul unei trepte, banda judecată greșit pe ultima bară")
    # baza goală: insuficient, fără excepții; baza lipsă: refuzată
    from pariuai.store import Store
    gol = os.path.join(TMP, "gol.db")
    s2 = Store(gol)
    s2.conn.close()
    e = rc.calibrare_db(gol, None, now_ms=now)
    assert e["n_cazuri"] == 0 and e["oos"]["cazuri"] == 0 and e["piete"] == {} and "insuficient" in e["verdict"]
    try:
        rc.calibrare_db(os.path.join(TMP, "lipsa.db"))
        raise AssertionError("baza lipsă ar fi trebuit refuzată")
    except FileNotFoundError:
        pass
    assert not os.path.exists(os.path.join(TMP, "lipsa.db"))
    ok("baza goală = „insuficient”, fără excepții; baza lipsă refuzată (nu se creează)")


def test_pagina():
    web = (APP / "pariuai" / "web.py").read_text(encoding="utf-8")
    assert '@app.get("/api/radar/calibrare")' in web and "rc.calibrare_db(engine.store.path, dec)" in web
    h = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for x in ('id="calDEC"', '<span id="calVer" class="acver" title="Controlul', 'id="calD"', "async function calLoad()", "function calBanda(sym)",
              "famHtml(r.familii, r.simbol)", "setTimeout(calLoad, 6500)", "CAL=null;"):
        assert h.count(x) == 1, x
    i = h.index("// [RADAR] r33: beculețul DEC în bani")
    bloc = h[i:h.index("setTimeout(calLoad, 6500)")]
    import re
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b", bloc), "culori scrise de mână în blocul nou"
    fn = re.findall(r"\nfunction ([A-Za-z_]\w*)\(|\nasync function ([A-Za-z_]\w*)\(", h)
    nume = [a or b for a, b in fn]
    assert len(nume) == len(set(nume)), sorted(n for n in set(nume) if nume.count(n) > 1)
    ok("ruta /api/radar/calibrare, blocul de sub legenda radarului, tooltipul DEC cu simbolul, numai variabilele temei, "
       "nicio funcție dublă")


if __name__ == "__main__":
    try:
        test_calibrat()
        test_supraincrezator()
        test_fara_viitor()
        test_db()
        test_pagina()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"Radar 30: {len(PASSED)} verificări trecute.")
