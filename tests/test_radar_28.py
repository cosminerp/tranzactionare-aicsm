import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 28 — N1 (d) din mandatul 03 §1 (rularea 31 [RADAR]).

În fișa poziției, decizia motorului se leagă de `predictions` / `lab_scenarii_decizie` ale barei printr-un ID stabil
(D-<bară>-<simbol>), plus scenariile `lab_scenarii` și ciclul care a deschis poziția (`cicluri` / `ciclu_cauze`).
Înainte: fișa arăta numai textul motivului și decizia coordonatorului academiei; nicio poziție nu era legată de
rândurile barei (0 din 5 aici). Acum: bara din ciclu → din predicții → din convenție, verificările (fără viitor, bara,
fotografia = predicții, execuția, semnalul din ciclu, numerele din motiv) și controlul DB = API pe alt drum (SQL).
Pică pe codul vechi: modulul `radar_decizie` lipsește și fișa veche nu are legătura.
Rulează: python tests/test_radar_28.py"""
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

TMPO = tempfile.TemporaryDirectory(prefix="pariuai_radar28_", ignore_cleanup_errors=True)
TMP = TMPO.name
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai.store import Store  # noqa: E402
from pariuai import experiment_scenarii  # noqa: E402
from pariuai import ciclu as ciclu_mod  # noqa: E402

PASSED = []
H = 3_600_000
ZI = 86_400_000
NOW = 1_797_000_000_000 - (1_797_000_000_000 % H) + 20 * 60_000      # o oră fixă (UTC), 20 de minute după bară
STORES = []
A, B, C, E, F = "AAA/USD:USD", "BBB/USD:USD", "CCC/USD:USD", "EEE/USD:USD", "FFF/USD:USD"


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def magazin(nume):
    st = Store(os.path.join(TMP, nume))
    experiment_scenarii.asigura(st)
    st.conn.executescript(ciclu_mod.SCHEMA)
    st.conn.commit()
    STORES.append(st)
    return st


def trade(st, sym, side, ets, entry, why, xts=None, xpx=None, pnl=None):
    return st.execute("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, target, exit_ts, exit, pnl, reason, mode, why) "
                      "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (sym, side, 1.0, 2.0, ets, entry, entry * 0.95, None, xts, xpx, pnl,
                                                               None if xts is None else "timp expirat", "simulare", why)).lastrowid


def pred(st, ts, sym, voce, sem, exp=None, realized=None, ev=0):
    st.execute("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, regime) "
               "VALUES (?,?,?,?,?,?,?,?,?,?)", (ts, sym, voce, 6, sem, exp, 100.0, realized, ev, -1))


def foto(st, ts, sym, ans, rang, voci, lat, inv):
    v = [voci.get(x) for x in ("trend", "revenire", "relatii", "stiri", "maestri", "ml", "istoric")]
    st.execute("INSERT INTO lab_scenarii_decizie (ts, symbol, mid0, ansamblu, rang, retea, trend, revenire, relatii, stiri, maestri, ml, istoric, exec_latura, exec_invatare) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (ts, sym, 100.0, ans, rang, None, *v, lat, inv))


def scen(st, ts, sym, h, nl, ns):
    st.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (ts, sym, h, 0.0010, 0.0012, 0.4, (nl - ns) / 2, nl, ns))


def ciclu(st, ts_bara, scris, cale, cauze):
    cid = f"{ts_bara}:{scris}:{cale}"
    st.execute("INSERT INTO cicluri VALUES (?,?,?,?,?,?,?,?,?)", (cid, ts_bara, scris, cale, len(cauze), 178, 178, None, "{}"))
    for sym, (cauza, val) in cauze.items():
        st.execute("INSERT INTO ciclu_cauze VALUES (?,?,?,?,?,?)", (cid, sym, ts_bara, cauza, "[]", json.dumps(val)))
    return cid


T1 = NOW - (NOW % H) - 30 * H          # bara deciziei pentru A și B
T2 = T1 + 5 * H                        # bara E (ciclul a rulat pe bara veche: lumânarea nouă încă lipsea)
T3 = NOW - (NOW % H) - H               # bara F (poziție încă deschisă, ora execuției în curs)
T0 = NOW - (NOW % H) - 20 * ZI         # bara C (veche: înainte de registrul ciclurilor și de fotografie)
WHY_A = "LONG (crește): E_net +21.0 pb | semnal AI 0.42 (pragul 0.35), 3 voci de acord (trend 0.30, revenire -0.10, kronos 0.50) | risc 100%"
WHY_B = "[învățare] SHORT (scade): E_net +4.6 pb | semnal AI -0.20 (pragul 0.35), 2 voci de acord (trend -0.21, relatii -0.12)"
WHY_C = "SHORT (scade): semnal AI -0.51 (pragul 0.35), 2 voci de acord (trend -0.40, maestri -0.33)"
WHY_E = "LONG (crește): semnal AI 0.38 (pragul 0.35), 2 voci de acord (trend 0.25, ml 0.31)"
WHY_F = "LONG (crește): semnal AI 0.61 (pragul 0.35), 2 voci de acord (trend 0.44, stiri 0.20)"


def baza(nume="d.db"):
    """Adevăr știut: 5 poziții. A = totul legat și egal; B = deschisă în ciclul 3 al barei (semnal recalculat, explicat);
    C = veche (numai predicții, bara din predicții); E = ciclul pe bara veche (bara ≠ convenția, execuția din fotografie ≠);
    F = deschisă, ora execuției în curs (execuția încă necunoscută)."""
    st = magazin(nume)
    # A: LONG, primul ciclu al barei T1, intrarea la 40 s după
    pred(st, T1, A, "trend", 0.30); pred(st, T1, A, "revenire", -0.10); pred(st, T1, A, "kronos", 0.50)
    pred(st, T1, A, "ansamblu", 0.42, 0.0030, 0.0050, 1); pred(st, T1, A, "ansamblu_rang", 0.20, 0.0010, 0.0050, 1)
    pred(st, T1, A, "ansamblu", 0.99, 0.0090, None, 0)                 # a doua copie (repornire): ignorată
    foto(st, T1, A, 0.42, 0.20, {"trend": 0.30, "revenire": -0.10}, 1, 0)
    for h, nl, ns in ((1, 12.0, -32.0), (6, 35.5, -55.5), (24, -8.0, -12.0)):
        scen(st, T1, A, h, nl, ns)
    ciclu(st, T1, T1 + H + 10_000, "bara", {A: ("deschis", {"ts": T1, "semnal": 0.42, "consens": 3, "e_net_pb": 21.0, "risc_usd": 99.5})})
    ta = trade(st, A, "long", T1 + H + 50_000, 100.0, WHY_A, T1 + 7 * H, 100.4, 3.9)
    # B: SHORT de învățare în ciclul 3 al barei T1 (semnalul recalculat -0.20; la bară -0.18)
    pred(st, T1, B, "trend", -0.21); pred(st, T1, B, "relatii", -0.12)
    pred(st, T1, B, "ansamblu", -0.18, -0.0010, 0.0020, 1)
    foto(st, T1, B, -0.18, None, {"trend": -0.21, "relatii": -0.12}, -1, 1)
    scen(st, T1, B, 6, 20.0, -40.0)
    ciclu(st, T1, T1 + H + 13 * 60_000, "stire", {B: ("sub prag", {"ts": T1, "semnal": -0.19})})
    ciclu(st, T1, T1 + H + 25 * 60_000, "bara", {B: ("deschis (învățare)", {"ts": T1, "semnal": -0.20})})
    tb = trade(st, B, "short", T1 + H + 25 * 60_000 + 3_000, 50.0, WHY_B, T1 + 8 * H, 50.5, -1.1)
    # C: veche (20 de zile): numai predicții
    pred(st, T0, C, "trend", -0.40); pred(st, T0, C, "maestri", -0.33); pred(st, T0, C, "ansamblu", -0.51, -0.0040, -0.0030, 1)
    tc = trade(st, C, "short", T0 + H + 120_000, 10.0, WHY_C, T0 + 7 * H, 9.9, 2.0)
    # E: ciclul a rulat la T2 + 2 h, dar lumânarea T2 + 1 h lipsea: bara ciclului = T2, convenția = T2 + 1 h
    pred(st, T2, E, "trend", 0.25); pred(st, T2, E, "ml", 0.31); pred(st, T2, E, "ansamblu", 0.38, 0.0020, -0.0015, 1)
    foto(st, T2, E, 0.38, None, {"trend": 0.25, "ml": 0.31}, 0, 0)    # execuția barei T2 = tranzacțiile din [T2+1h, T2+2h)
    scen(st, T2, E, 6, -18.0, -2.0)
    ciclu(st, T2, T2 + 2 * H + 5_000, "bara", {E: ("deschis", {"ts": T2, "semnal": 0.38})})
    te = trade(st, E, "long", T2 + 2 * H + 30_000, 7.0, WHY_E, T2 + 8 * H, 6.9, -1.4)
    # F: deschisă acum; execuția barei încă necunoscută (NULL), realizat încă nu
    pred(st, T3, F, "trend", 0.44); pred(st, T3, F, "stiri", 0.20); pred(st, T3, F, "ansamblu", 0.61, 0.0050)
    foto(st, T3, F, 0.61, None, {"trend": 0.44, "stiri": 0.20}, None, None)
    ciclu(st, T3, T3 + H + 8_000, "bara", {F: ("deschis", {"ts": T3, "semnal": 0.61})})
    tf = trade(st, F, "long", T3 + H + 20_000, 3.0, WHY_F)
    st.conn.commit()
    return st, {"A": ta, "B": tb, "C": tc, "E": te, "F": tf}


def _h(p):
    hs = hashlib.sha256()
    for x in sorted(Path(p).parent.glob(Path(p).name + "*")):
        hs.update(x.read_bytes())
    return hs.hexdigest()


def test_fisa_adevar_stiut():
    from pariuai import radar_decizie as rd
    from pariuai import istoric
    st, ids = baza("a.db")
    vechi = sum(1 for k in ids.values() if "id_decizie" in json.dumps(istoric.fisa(st.path, "simulare", k, None, NOW), default=str))
    f = {k: rd.fisa(st.path, "simulare", v, NOW) for k, v in ids.items()}
    a = f["A"]
    assert a["id_decizie"] == f"D-{T1}-{A}" and a["bara"] == T1 and a["bara_sursa"] == "ciclu" and a["bara_conventie"] == T1, a["id_decizie"]
    assert [p["voce"] for p in a["predictii"]] == ["trend", "revenire", "kronos", "ansamblu", "ansamblu_rang"] and a["predictii_dubluri"] == 1
    ans = next(p for p in a["predictii"] if p["voce"] == "ansamblu")
    assert ans["semnal"] == 0.42 and abs(a["termen"]["anticipat_pb"] - 30.0) < 1e-9 and abs(a["termen"]["realizat_pb"] - 50.0) < 1e-9
    assert a["termen"]["realizat_pe_latura_pb"] == 50.0 and a["termen"]["tranzactie_pb"] == 40.0 and a["termen"]["sens_ai_eq_latura"] is True
    assert [s["h"] for s in a["scenarii"]] == [1, 6, 24] and a["scenarii"][1]["net_latura_pb"] == 35.5 and a["scenarii"][1]["net_opus_pb"] == -55.5
    assert a["ciclu"]["primul_al_barei"] and a["ciclu"]["intarziere_s"] == 40.0 and a["ciclu"]["valori"]["risc_usd"] == 99.5
    assert a["verificari_ok"] == 6 and a["verificari_abateri"] == 0 and a["verificari_judecate"] == 6, a["verificari"]
    b = f["B"]
    vb = {x["cheie"]: x["ok"] for x in b["verificari"]}
    assert b["bara"] == T1 and b["ciclu"]["al_catelea"] == 3 and not b["ciclu"]["primul_al_barei"] and b["invatare"]
    assert vb == {"fara_viitor": True, "bara": True, "fotografie_predictii": True, "executie": True, "semnal_ciclu": None, "motiv": None}, vb
    assert b["scenarii"][0]["net_latura_pb"] == -40.0 and b["termen"]["realizat_pe_latura_pb"] == -20.0
    c = f["C"]
    assert c["bara_sursa"] == "predicții" and c["bara"] == T0 and c["ciclu"] is None and c["fotografie"] is None
    assert "începe la bara" in c["lipsa"]["fotografie"] and "registrul ciclurilor începe" in c["lipsa"]["ciclu"], c["lipsa"]
    assert {x["cheie"]: x["ok"] for x in c["verificari"]}["motiv"] is True and c["verificari_abateri"] == 0
    e = f["E"]
    ve = {x["cheie"]: x["ok"] for x in e["verificari"]}
    assert e["bara"] == T2 and e["bara_conventie"] == T2 + H and ve["bara"] is False and ve["executie"] is False and ve["semnal_ciclu"] is True
    assert e["verificari_abateri"] == 2, e["verificari"]
    g = f["F"]
    vf = {x["cheie"]: x["ok"] for x in g["verificari"]}
    assert vf["executie"] is None and "încă necunoscută" in next(x["detaliu"] for x in g["verificari"] if x["cheie"] == "executie")
    assert g["termen"]["realizat_pb"] is None and g["termen"]["tranzactie_pb"] is None and g["iesire_ts"] is None
    legate = sum(1 for x in f.values() if x["legat"]["predictii"])
    assert vechi == 0 and legate == 5
    ok(f"fișa pe adevăr știut: poziții legate de predicțiile barei {vechi}/5 → {legate}/5 (fotografie 4/5, ciclu 4/5); A 6/6 verificări, "
       f"B 2 explicate (ciclul 3, semnal −0,20 față de −0,18), C bara din predicții, E 2 abateri prinse (bara T2 ≠ T2 + 1 h, execuția), F execuția încă necunoscută")


def test_control_db_egal():
    from pariuai import radar_decizie as rd
    st, ids = baza("b.db")
    c = rd.control_db(st.path, "simulare", NOW)
    assert c["disponibil"] and c["ok"], [x for x in c["verificari"] if not x["ok"]]
    v = {x["cheie"]: (x["api"], x["db"]) for x in c["verificari"]}
    assert v["n"] == (5, 5) and v["n_ciclu"] == (4, 4) and v["n_bara_pred"] == (1, 1) and v["n_pred"] == (5, 5) and v["n_foto"] == (4, 4)
    assert v["n_foto_eq"] == (4, 4) and v["n_exec_eq"] == (2, 2) and v["n_ciclu_conv"] == (3, 3) and v["n_scen6"] == (3, 3) and v["n_fara_viitor"] == (5, 5)
    assert abs(v["suma_ans"][0] - (0.42 - 0.18 - 0.51 + 0.38 + 0.61)) < 1e-9
    assert abs(v["suma_realizat_latura"][0] - (0.0050 - 0.0020 + 0.0030 - 0.0015)) < 1e-9
    assert abs(v["suma_net6_latura"][0] - (35.5 - 40.0 - 18.0)) < 1e-9
    assert len(c["abateri_pe_pozitii"]) == 2 and {x["verificare"] for x in c["abateri_pe_pozitii"]} == {"bara", "executie"}
    assert c["legate"] == {"predictii": 5, "fotografie": 4, "ciclu": 4} and c["n_ok"] == c["n_verificari"] == 13
    ok(f"controlul pe alt drum (SQL): DB = API {c['n_ok']}/{c['n_verificari']} (5 poziții, 4 cicluri, 4 fotografii, 2 execuții egale, "
       f"Σ semnal {v['suma_ans'][0]:+.2f}, Σ net 6 h {v['suma_net6_latura'][0]:+.1f} pb); 2 abateri pe poziția E listate")


def test_control_prinde_drumul_stricat():
    from pariuai import radar_decizie as rd
    st, ids = baza("c.db")
    vechi_f, vechi_p = rd._fotografie, rd._predictii

    def foto_lipsa(con, T, sym):                       # API-ul „pierde” fotografia unei piețe
        return None if sym == A else vechi_f(con, T, sym)

    def pred_schimbat(con, T, sym):                    # API-ul ia a doua copie a ansamblului în loc de prima
        p, d = vechi_p(con, T, sym)
        if sym == A and p:
            p = [dict(x, semnal=0.99) if x["voce"] == "ansamblu" else x for x in p]
        return p, d
    try:
        rd._fotografie = foto_lipsa
        c1 = rd.control_db(st.path, "simulare", NOW)
        rd._fotografie, rd._predictii = vechi_f, pred_schimbat
        c2 = rd.control_db(st.path, "simulare", NOW)
    finally:
        rd._fotografie, rd._predictii = vechi_f, vechi_p
    r1 = {x["cheie"] for x in c1["verificari"] if not x["ok"]}
    r2 = {x["cheie"] for x in c2["verificari"] if not x["ok"]}
    assert {"n_foto", "n_foto_eq", "n_exec_eq", "n_scen6"} - {"n_scen6"} <= r1 and not c1["ok"], r1
    assert {"suma_ans", "n_foto_eq"} <= r2 and not c2["ok"], r2
    f = rd.fisa(st.path, "simulare", ids["A"], NOW)
    assert f["verificari_abateri"] == 0
    ok(f"controlul prinde un drum API stricat: fotografia pierdută → {len(r1)} verificări ✗ ({', '.join(sorted(r1))}); "
       f"a doua copie în loc de prima → {len(r2)} ✗ ({', '.join(sorted(r2))})")


def test_numai_citire_si_baze_goale():
    from pariuai import radar_decizie as rd
    st, ids = baza("e.db")
    st.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    h0 = _h(st.path)
    for k in ids.values():
        rd.fisa(st.path, "simulare", k, NOW)
    rd.control_db(st.path, "simulare", NOW)
    assert _h(st.path) == h0, "baza s-a schimbat"
    g = Store(os.path.join(TMP, "gol.db"))
    STORES.append(g)
    r = rd.fisa(g.path, "simulare", 1, NOW)
    assert r.get("eroare") == "poziția nu există pe modul activ"
    g.execute("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, mode, why) VALUES (?,?,?,?,?,?,?,?)",
              (A, "long", 1.0, 2.0, NOW - 2 * H, 1.0, "simulare", "LONG"))
    r = rd.fisa(g.path, "simulare", 1, NOW)
    assert r["fotografie"] is None and r["ciclu"] is None and r["predictii"] is None and r["bara_sursa"] == "convenție"
    assert r["lipsa"]["fotografie"] == "tabelul lab_scenarii_decizie lipsește" and r["verificari_abateri"] == 0
    c = rd.control_db(g.path, "simulare", NOW)
    assert c["disponibil"] is False and c["n"] == 1 and "lab_scenarii" in c["verificari"][0]["detaliu"]
    assert rd.fisa(st.path, "real", ids["A"], NOW).get("eroare") == "poziția nu există pe modul activ"
    try:
        rd.fisa(os.path.join(TMP, "nu_exista.db"), "simulare", 1, NOW)
        raise AssertionError("baza lipsă trebuia refuzată")
    except FileNotFoundError:
        pass
    ok("numai citire (octet cu octet), bază fără tabelele laboratorului = necunoscut (nu zero), alt mod refuzat, bază lipsă refuzată")


def test_viteza():
    import time
    from pariuai import radar_decizie as rd
    st = magazin("v.db")
    rows_p, rows_f, rows_s, cy, cc, tr = [], [], [], [], [], []
    syms = [f"S{i:03d}/USD:USD" for i in range(170)]
    t_start = T1 - 10 * ZI
    for b in range(240):
        T = t_start + b * H
        for j, s in enumerate(syms):
            for v in ("trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "ansamblu", "ansamblu_rang"):
                rows_p.append((T, s, v, 6, 0.01 * ((b + j) % 7 - 3), 0.001, 100.0, 0.0001 * (j % 5), 1, -1))
            rows_f.append((T, s, 100.0, 0.01 * ((b + j) % 7 - 3), 0.01, None, *([0.01] * 7), 0, 0))
            rows_s.append((T, s, 6, 0.001, 0.001, 0.1, 1.0, 2.0, -3.0))
        cid = f"{T}:{T + H + 1000}:bara"
        cy.append((cid, T, T + H + 1000, "bara", 170, 178, 178, None, "{}"))
        if b % 3 == 0:
            s = syms[b % 170]
            cc.append((cid, s, T, "deschis", "[]", json.dumps({"ts": T, "semnal": 0.01 * ((b + b % 170) % 7 - 3)})))
            tr.append((s, "long", 1.0, 2.0, T + H + 9000, 10.0, 9.5, None, T + 7 * H, 10.1, 0.1, "timp expirat", "simulare", "LONG"))
    st.conn.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, regime) VALUES (?,?,?,?,?,?,?,?,?,?)", rows_p)
    st.conn.executemany("INSERT INTO lab_scenarii_decizie (ts, symbol, mid0, ansamblu, rang, retea, trend, revenire, relatii, stiri, maestri, ml, istoric, exec_latura, exec_invatare) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows_f)
    st.conn.executemany("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", rows_s)
    st.conn.executemany("INSERT INTO cicluri VALUES (?,?,?,?,?,?,?,?,?)", cy)
    st.conn.executemany("INSERT INTO ciclu_cauze VALUES (?,?,?,?,?,?)", cc)
    st.conn.executemany("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, target, exit_ts, exit, pnl, reason, mode, why) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", tr)
    st.conn.commit()
    t0 = time.perf_counter()
    f = rd.fisa(st.path, "simulare", 40, NOW)
    t1 = time.perf_counter()
    c = rd.control_db(st.path, "simulare", NOW)
    t2 = time.perf_counter()
    assert f["legat"] == {"predictii": True, "fotografie": True, "ciclu": True} and c["ok"] and c["n"] == 80, [x for x in c["verificari"] if not x["ok"]]
    assert t1 - t0 < 2.0 and t2 - t1 < 20.0, (t1 - t0, t2 - t1)
    ok(f"viteza pe {len(rows_p)} predicții / {len(rows_f)} fotografii / 80 de poziții: fișa {t1 - t0:.3f} s, controlul {t2 - t1:.2f} s "
       f"(DB = API {c['n_ok']}/{c['n_verificari']})")


def test_ruta_si_pagina():
    web = (APP / "pariuai" / "web.py").read_text(encoding="utf-8")
    for x in ('@app.get("/api/radar/decizie/{tid}")', '@app.get("/api/radar/decizie_control")', "rd.fisa(engine.store.path", "rd.control_db(engine.store.path"):
        assert x in web, x
    js = (APP / "pariuai" / "static" / "istoric.js").read_text(encoding="utf-8")
    for x in ("async function decizie(", "decizie(dz, id, version)", "/api/radar/decizie/", "/api/radar/decizie_control", "UI = API"):
        assert x in js, x
    fn = re.findall(r"(?:async\s+)?function\s+(\w+)", js)
    assert not sorted({f for f in fn if fn.count(f) > 1}), "funcție JS dublă"
    bloc = js[js.index("[RADAR] N1 (d)"):js.index("/* ---- înregistrările-sursă")]
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b", bloc), "culori scrise direct în bloc"
    for x in ("jDet", "jRows", "jStatus", "jReper", "jSurse", "jExtras", "jPrev", "jNext"):
        assert f"el('{x}')" in js or f"'{x}'" in js or x == "jDet", x                # id-urile probei auditorului rămân
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    css = html[html.index("/* [RADAR] N1 (d)"):html.index("</style>", html.index("/* [RADAR] N1 (d)"))]
    assert "#jExtras .jdec" in css and not re.search(r"#[0-9a-fA-F]{3,6}\b", css), "culori scrise direct în CSS"
    src = (APP / "pariuai" / "radar_decizie.py").read_text(encoding="utf-8")
    assert "INSERT" not in src.replace("INSERT OR", "") and "UPDATE" not in src and "DELETE" not in src and "?mode=ro" in src
    ok("rutele /api/radar/decizie/{id} și /api/radar/decizie_control, blocul din fișa poziției (UI = API), fără funcții duble, numai variabilele temei, numai citire")


if __name__ == "__main__":
    try:
        for t in (test_fisa_adevar_stiut, test_control_db_egal, test_control_prinde_drumul_stricat, test_numai_citire_si_baze_goale,
                  test_viteza, test_ruta_si_pagina):
            t()
    finally:
        for s in STORES:
            try:
                s.conn.close()
            except Exception:
                pass
        TMPO.cleanup()
    print(f"OK — {len(PASSED)} verificări trecute (test_radar_28)")
