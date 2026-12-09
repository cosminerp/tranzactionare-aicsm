import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 02 — probabilitatea măsurată după costuri pe beculețele radarului (protocol B20 „calibrare în bani”):
pe fiecare piață × bară verificată, E_net la decizie (formula din cost.scor_economic), rezultatul realizat pe prețul mark
− costul real (comision, alunecare, spread la intrare și la ieșire) + funding, pe trepte de E_net (DEC), pe beculețul
fiecărei familii (refăcut exact doar pe barele cu ponderile salvate) și pe tăria semnalului; interval 95% pe blocuri de 6 h.
Rulează: python tests/test_radar_02.py"""
import json
import math
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar02_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402

from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_500_800_000          # o oră fixă (UTC), multiplu de 6 h
VOCI = ["trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric"]


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def make_store():
    st = Store(os.path.join(TMP, "r02.db"))
    st.execute("CREATE TABLE IF NOT EXISTS ponderi_decizie (ts INTEGER PRIMARY KEY, regim INTEGER, ponderi TEXT, "
               "jumatate INTEGER, versiune INTEGER)")
    ir, pr = [], []
    # 3 piețe, 20 de bare de cotații (spread constant pe piață, funding pe A), prețul mark crește cu 1% / 6 h pe A
    sp = {"A": 0.0010, "B": 0.0040, "C": 0.0002}
    for k in range(20):
        ts = T0 + k * H
        for s in ("A", "B", "C"):
            mark = 100.0 * (1.0 + 0.01 * k / 6.0) if s == "A" else 50.0 * (1.0 - 0.002 * k) if s == "B" else 10.0
            fr = 0.0001 if s == "A" else 0.0
            ir.append((ts, s, mark, None if (s == "C" and k == 9) else mark, sp[s], fr, 0.0, 1e7))
    st.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", ir)
    # bara 2: A LONG puternic, B SHORT; bara 3: ponderile salvate (familiile se pot reface)
    def pred(ts, s, voce, sig, exp, real, ev=1):
        pr.append((ts, s, voce, 6, sig, exp, 1.0, real, ev, -1))
    b2, b3 = T0 + 2 * H, T0 + 3 * H
    pred(b2, "A", "ansamblu", 0.40, 0.0060, 0.02)     # mu = +60 pb
    pred(b2, "A", "ansamblu", -0.9, -0.0500, 0.02)    # a doua copie a barei (repornire): ignorată
    pred(b2, "B", "ansamblu", -0.30, -0.0030, -0.01)  # mu = −30 pb
    pred(b2, "C", "ansamblu", 0.05, 0.0001, 0.0)      # mișcare 0 = fără verdict
    vb3 = {"A": {"trend": 0.5, "relatii": 0.2, "stiri": 0.0}, "B": {"trend": -0.4, "relatii": -0.1, "stiri": -0.6},
           "C": {"trend": 0.1, "relatii": 0.0, "stiri": 0.0}}
    for s, vs in vb3.items():
        for v, x in vs.items():
            if x != 0:
                pred(b3, s, v, x, None, 0.01)
    pred(b3, "A", "ansamblu", 0.35, 0.0070, 0.02)
    pred(b3, "B", "ansamblu", -0.55, -0.0070, -0.01)
    pred(b3, "C", "ansamblu", 0.05, 0.0004, 0.001)
    pred(T0 + 13 * H, "A", "ansamblu", 0.5, 0.0050, None, ev=0)   # încă neverificată: nu intră
    pred(T0 + 15 * H, "A", "ansamblu", 0.5, 0.0050, 0.01)        # orizontul trece de „acum”: nu intră
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, "
                   "regime) VALUES (?,?,?,?,?,?,?,?,?,?)", pr)
    w = {v: 1.0 for v in VOCI}
    w["istoric"] = 0.0
    st.execute("INSERT INTO ponderi_decizie VALUES (?,?,?,?,?)", (b3, 0, json.dumps(w), 0, 1))
    return st, b2, b3


def test_cazuri(st, b2, b3):
    from pariuai import radar_probabilitate as rp
    now = T0 + 16 * H
    d = rp.date_cazuri(st, now, zile=30)
    assert len(d) == 5, d[["ts", "symbol"]]            # 2 + 3; C pe b2 (mișcare 0), copia, neverificata, viitorul: afară
    a = d[(d["ts"] == b2) & (d["symbol"] == "A")].iloc[0]
    assert abs(a["mu_pb"] - 60.0) < 1e-9
    # cost la decizie: 2×5 + 2×3 + (spread acum + mediana trecută) / 2 = 16 + 10 = 26 pb; funding LONG = −1 pb/h × 6
    assert abs(a["e_long_pb"] - (60 - 26 - 6)) < 1e-6 and abs(a["e_short_pb"] - (-60 - 26 + 6)) < 1e-6
    assert a["sens"] == 1 and a["pe_mark"]
    m0, m1 = 100.0 * (1 + 0.01 * 2 / 6), 100.0 * (1 + 0.01 * 8 / 6)
    brut = (m1 / m0 - 1) * 1e4
    assert abs(a["brut_pb"] - brut) < 1e-6
    net_a = brut - 26.0 - 6.0
    b = d[(d["ts"] == b2) & (d["symbol"] == "B")].iloc[0]
    assert b["sens"] == -1 and abs(b["e_short_pb"] - (30 - 56)) < 1e-6
    c3 = d[(d["ts"] == b3) & (d["symbol"] == "C")].iloc[0]
    assert not c3["pe_mark"] and abs(c3["brut_pb"] - (math.exp(0.001) - 1) * 1e4) < 1e-9  # fără mark: închiderea
    ok("E_net la decizie = formula din cost.py; rezultatul pe mark − costul real + funding; prima copie a barei, "
       "fără mișcare 0, fără cazuri neverificate sau din viitor")
    # familiile: doar pe bara cu ponderile salvate; suma contribuțiilor = mișcarea așteptată
    assert d.loc[d["ts"] == b2, "f_pret"].isna().all() and d.loc[d["ts"] == b3, "f_pret"].notna().all()
    for r in d[d["ts"] == b3].itertuples():
        assert abs(r.f_pret + r.f_comun + r.f_stiri - r.mu_pb) < 1e-9, r
    bb = d[(d["ts"] == b3) & (d["symbol"] == "B")].iloc[0]
    # B: voci −0,4 / −0,1 / −0,6, ponderi egale pe cele 5 voci care vorbesc mereu + știrile (vorbesc aici) = 6;
    # Kronos tace (0) și nu intră, „15 ani” are pondere 0 → K = mu / medie
    K = -70.0 / ((-0.4 - 0.1 - 0.6) / 6.0)
    assert abs(bb["f_pret"] - K * (-0.4) / 6.0) < 1e-9 and abs(bb["f_stiri"] - K * (-0.6) / 6.0) < 1e-9
    aa = d[(d["ts"] == b3) & (d["symbol"] == "A")].iloc[0]
    assert abs(aa["f_pret"] - 50.0) < 1e-9 and abs(aa["f_comun"] - 20.0) < 1e-9 and aa["f_stiri"] == 0.0
    ac = d[(d["ts"] == b3) & (d["symbol"] == "C")].iloc[0]
    assert abs(ac["f_pret"] - ac["mu_pb"]) < 1e-9 and ac["f_stiri"] == 0.0   # știrile tac pe C: nu diluează
    ok("familiile se refac exact (K × w × s / Σw) numai pe barele cu ponderile salvate; știrile care tac nu intră în medie")
    M = rp.masura(st, now, zile=30)
    assert M["n"] == 5 and M["bare"] == 2 and M["bare_cu_ponderi"] == 1 and M["pe_mark_pct"] == 80.0
    tot = M["toate"]
    assert tot["n"] == 5 and tot["long"] + tot["short"] == 5
    assert sum(r["n"] for r in M["dupa_enet"]) == 5
    top = [r for r in M["dupa_enet"] if r["treapta"].startswith("+2")][0]
    assert top["n"] == 1 and top["short"] == 1                          # B pe b3: E_short = 70 − 56 = +14 pb
    # A pe b2: E_long = +28 pb → treapta „peste +20”; netul ei realizat e exact cel calculat de mână
    t20 = [r for r in M["dupa_enet"] if r["treapta"].startswith("peste +20")][0]
    assert t20["n"] == 2, t20
    fam = {r["treapta"]: r for r in M["dupa_familie"]}
    assert set(fam) == {"PREȚ verde", "PREȚ roșu", "COM verde", "COM roșu", "ȘTIRI verde", "ȘTIRI roșu", "POZ verde", "POZ roșu"}
    assert fam["PREȚ roșu"]["n"] == 1 and fam["PREȚ roșu"]["short"] == 1 and fam["ȘTIRI roșu"]["n"] == 1
    assert fam["PREȚ verde"]["n"] == 2 and fam["PREȚ verde"]["long"] == 2 and fam["COM verde"]["n"] == 1  # A (+50) și C (+4)
    assert fam["POZ roșu"]["n"] == 2 and fam["POZ verde"]["n"] == 0     # A: LONG plătește 6 pb pe 6 h → roșu
    assert fam["PREȚ verde"]["masurabile"] == 3 and fam["POZ verde"]["masurabile"] == 5
    assert all(r["ic95_pb"] is None or r["ic95_pb"] >= 0 for r in M["dupa_enet"] + M["dupa_familie"])
    one = rp._rand(d[(d["ts"] == b2) & (d["symbol"] == "A")], [1], "A")
    assert abs(one["net_pb"] - round(net_a, 1)) < 1e-9 and one["nimerit_pct"] == 100.0
    assert M["prag_nimerit_pct"] > 50
    assert M["toate"]["blocuri"] == 1 and M["toate"]["ic95_pb"] is None   # un singur bloc de 6 h: fără interval fals 0
    json.dumps(M, allow_nan=False)
    ok(f"tabelele: {len(M['dupa_enet'])} trepte de E_net, 8 beculețe de familie (verde = LONG, roșu = SHORT), "
       f"{len(M['dupa_semnal'])} trepte de semnal; netul și intervalul 95% pe blocuri de 6 h")
    # aceleași cazuri, mai târziu: nimic din „viitor” nu schimbă ce s-a măsurat deja
    M2 = rp.masura(st, now + 10 * 86_400_000 // 10, zile=30)
    assert M2["n"] >= M["n"]
    return M


def test_api_ui(st):
    from pariuai.web import clean, create_app

    class Eng:
        pass
    eng = Eng()
    eng.store = st
    app = create_app(eng)
    routes = {r.path: r for r in app.routes if hasattr(r, "path")}
    r = routes["/api/probabilitate"].endpoint()
    assert r.status_code == 200, r.body
    Q = json.loads(r.body)
    assert "masura" in Q and "toate_n" in Q                      # tabelul vechi rămâne în răspuns
    assert "dupa_enet" in Q["masura"] and "dupa_familie" in Q["masura"]
    json.dumps(clean(Q), allow_nan=False)
    ok("API: /api/probabilitate trimite și măsura după costuri, iar răspunsul vechi rămâne întreg")
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for need in ("tProbE", "tProbF", "tProbS2", "probMasura", "Net realizat", "±95%", "Culorile nu sunt voturi",
                 "tProbV", "tProbS", "tProbT"):
        assert need in html, need
    assert "Probabilitatea reală: cât de des a nimerit direcția" not in html
    ok("panoul arată probabilitatea pe beculețele radarului (E_net, familii, semnal), cu netul colorat doar când "
       "intervalul 95% nu atinge zero; beculețele numărate rămân doar informativ")


if __name__ == "__main__":
    t0 = time.time()
    try:
        print("Radar 02 — probabilitatea măsurată după costuri:")
        st, b2, b3 = make_store()
        test_cazuri(st, b2, b3)
        test_api_ui(st)
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI RADAR 02 AU TRECUT ({time.time() - t0:.0f}s)")
    finally:
        try:
            st.conn.close()
        except Exception:
            pass
        shutil.rmtree(TMP, ignore_errors=True)
