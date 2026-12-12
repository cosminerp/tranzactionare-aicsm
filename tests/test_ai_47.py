import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[AI] M4 (lista veche): direcția pieței separat de selecție — `pariuai/factor_comun.py` (fc-1).

1. Aritmetica descompunerii pe un panou mic, calculat de mână: nivelul c_t, abaterea s − c_t, partea comună a varianței,
   coșul neutru (⌈K/2⌉ LONG cu abaterea cea mai mare + ⌊K/2⌋ SHORT cu cea mai mică) și netul lui.
2. Adevăr cunoscut A („nivel fals”, ca pe stație): vocile spun „scade” pe toate piețele (nivel constant negativ), dar
   ordonează corect piețele; piața urcă. Descompunerea arată nivelul dominant și IC de selecție > 0 cu IC de direcție ≈ 0;
   la frecvență egală selecția (nivelul scos) bate ansamblul actual pe ≥ 14 zile nevăzute (verdict preînregistrat), iar
   modelul de direcție walk-forward alege „long”, nu nivelul vocilor.
3. Adevăr cunoscut B („nivel informativ”): nivelul vocilor anticipă mișcarea pieței, selecția e zgomot → IC de direcție
   mare, IC de selecție ≈ 0, scoaterea nivelului REDUCE netul (verdictul o spune), direcția alege „vocile”.
4. Fără viitor: etichetele de după limita ferestrei de antrenare (zi − 24 h), schimbate, nu schimbă regula de direcție aleasă
   pentru acea zi și pentru zilele dinainte.
5. Intrarea reală `coordinator.pas` (un rând în `factor_comun`, fără `eroare_factor_comun`; al doilea pas în 6 h nu scrie),
   ruta `/api/factor_comun` (rândul salvat și calculul pe loc numai-citire); ansamblul refăcut = cel salvat.
Pe codul vechi modulul `pariuai.factor_comun` nu există."""
import json
import os
import shutil
import sqlite3
import tempfile
import time
import types

import numpy as np
import pandas as pd

sys_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if sys_path not in _sys.path:
    _sys.path.insert(0, sys_path)

H = 3_600_000
ZI = 86_400_000
VOCI = ["trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric"]
COST = 16.0


def _sintetic(scenariu: str, zile: int = 17, piete: int = 30, t_end: int = None, seed: int = 3):
    """Fotografia deciziei, ponderile și etichetele h = 6 pentru un adevăr cunoscut (nivel comun + selecție)."""
    from pariuai import brain as B
    rng = np.random.default_rng(seed)
    t_end = t_end if t_end is not None else ((int(time.time() * 1000) // ZI) * ZI)
    t0 = t_end - zile * ZI
    bare = np.arange(t0, t_end, H)
    nb = len(bare)
    sym = ["PF_XBTUSD"] + [f"S{i:02d}/USD:USD" for i in range(piete - 1)]
    n = nb * piete
    ts = np.repeat(bare, piete)
    sy = np.tile(sym, nb)
    z = rng.normal(size=(nb, piete))
    z = (z - z.mean(axis=1, keepdims=True)).ravel()          # mișcarea proprie (media zero pe bară), cunoscută la T
    V = {v: np.zeros(n) for v in VOCI}
    if scenariu == "A":                                      # nivel fals („scade” peste tot), selecție corectă; piața urcă
        m = 40.0 + 40.0 * rng.normal(size=nb)
        nivel = -0.45 + 0.03 * rng.normal(size=nb)          # independent de m
        for v, a in (("trend", 0.25), ("revenire", 0.2), ("maestri", 0.2), ("ml", 0.25), ("relatii", 0.15)):
            V[v] = np.clip(np.repeat(nivel, piete) + a * np.tanh(z + 1.0 * rng.normal(size=n)), -1, 1)
    else:                                                    # B: nivelul vocilor anticipă piața, selecția e zgomot
        zm = rng.normal(size=nb)
        m = 60.0 * zm
        for v in ("trend", "revenire", "maestri", "ml", "relatii"):
            V[v] = np.clip(np.repeat(0.5 * np.tanh(zm + 0.3 * rng.normal(size=nb)), piete) + 0.15 * rng.normal(size=n), -1, 1)
    brut = np.repeat(m, piete) + 100.0 * z + 60.0 * rng.normal(size=n)
    st = rng.random(n) < 0.05
    V["stiri"] = np.where(st, np.tanh(0.5 * rng.normal(size=n)), 0.0)
    V["istoric"] = np.tanh(0.3 * rng.normal(size=n))
    w = {v: (0.0 if v == "istoric" else 1.0 / 7) for v in VOCI}
    jum = {int(b): 0 for b in bare}
    df = pd.DataFrame({"ts": ts, "symbol": sy, **V})
    ans = np.zeros(n)
    for b, g in df.groupby("ts"):
        _, _, comb, _ = B._combina(g[VOCI], w)
        ans[g.index] = comb.clip(-1, 1).to_numpy()
    df["ansamblu"] = ans
    df["brut_pb"] = brut
    df["sp0"] = 0.002
    df["net_long_pb"] = brut - COST
    df["net_short_pb"] = -brut - COST
    return df, w, jum


def _scrie(con, df, w, jum):
    from pariuai import experiment_scenarii as XS
    from pariuai import brain as B
    con.execute(XS.SCHEMA_SCENARII)
    con.execute(XS.SCHEMA_DECIZIE)
    con.execute(B.TABEL_PONDERI)
    con.execute("CREATE TABLE IF NOT EXISTS predictions (id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, symbol TEXT, voice TEXT, "
                "horizon INTEGER, signal REAL, expected REAL, price REAL, realized REAL, evaluated INTEGER DEFAULT 0, regime INTEGER DEFAULT -1)")
    rows = [(int(r.ts), r.symbol, None, float(r.ansamblu), None, None, float(r.trend), float(r.revenire), float(r.relatii),
             float(r.stiri) if r.stiri != 0 else None, float(r.maestri), float(r.ml), float(r.istoric), 0, 0)
            for r in df.itertuples(index=False)]
    con.executemany("INSERT OR IGNORE INTO lab_scenarii_decizie (ts, symbol, mid0, ansamblu, rang, retea, trend, revenire, relatii, stiri, "
                    "maestri, ml, istoric, exec_latura, exec_invatare) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    con.executemany("INSERT OR IGNORE INTO ponderi_decizie VALUES (?,?,?,?,?)",
                    [(int(b), -1, json.dumps(w), int(j), 1) for b, j in jum.items()])
    con.executemany("INSERT OR IGNORE INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)",
                    [(int(r.ts), r.symbol, 6, float(r.sp0), float(r.sp0), 0.0, float(r.brut_pb), float(r.net_long_pb),
                      float(r.net_short_pb)) for r in df.itertuples(index=False)])
    con.commit()


def _calc(scenariu, **kw):
    from pariuai import factor_comun as FC
    df, w, jum = _sintetic(scenariu, **kw)
    d = tempfile.mkdtemp()
    try:
        con = sqlite3.connect(os.path.join(d, f"{scenariu}.db"))
        _scrie(con, df, w, jum)
        r = FC.calculeaza(con, int(df["ts"].max()) + 7 * H)
        con.close()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return r, df


def test_aritmetica_descompunerii():
    from pariuai import factor_comun as FC
    # 2 bare × 4 piețe; semnalul și brutul alese de mână
    ts = np.repeat([0, H], 4)
    sym = np.tile(["A", "B", "C", "D"], 2)
    s = np.array([-0.5, -0.3, -0.1, -0.1, 0.2, 0.4, 0.0, 0.2])
    brut = np.array([10.0, 30.0, -20.0, 40.0, 5.0, -5.0, 15.0, 25.0])
    D = pd.DataFrame({"ts": ts, "symbol": sym, "sp0": 0.001, "brut_pb": brut, "net_long_pb": brut - 10, "net_short_pb": -brut - 10})
    P = FC.Panou(D)
    c = P.nivel(P._mat(s))
    assert np.allclose(c, [-0.25, 0.2]), c
    e = P.abatere(s)
    assert np.allclose(e, [-0.25, -0.05, 0.15, 0.15, 0.0, 0.2, -0.2, 0.0]), e
    gm = s.mean()
    var_niv = (4 * ((-0.25 - gm) ** 2 + (0.2 - gm) ** 2)) / ((s - gm) ** 2).sum()
    parte = (4 * (0.25 ** 2 + 0.2 ** 2)) / (s ** 2).sum()
    dsc = FC.descompune(P, s, bootstrap=False)
    assert abs(dsc["parte_comuna"] - round(parte, 3)) < 1e-9 and abs(dsc["variatie_nivel"] - round(var_niv, 3)) < 1e-9, dsc
    assert dsc["bare_scade_pct"] == 50.0, dsc
    # coșul neutru cu K = 2: bara 0 → LONG C (prima abatere maximă, egalitate C/D după piață), SHORT A; bara 1 → LONG B, SHORT C
    nn = P.net_neutru(e, np.array([2, 2]))
    v0 = ((-20 - 10) + (-10 - 10)) / 2
    v1 = ((-5 - 10) + (-15 - 10)) / 2
    assert len(nn) == 1 and abs(float(nn.iloc[0]) - (v0 + v1) / 2) < 1e-9, (nn, v0, v1)
    # piața barei și coșul LONG / SHORT
    assert np.allclose(P.m_t, [15.0, 10.0]) and np.allclose(P.L_t, [5.0, 0.0]) and np.allclose(P.S_t, [-25.0, -20.0])
    print(f"  ok: aritmetica (nivel {c.tolist()}, parte comună {dsc['parte_comuna']}, coș neutru {float(nn.iloc[0]):.2f} pb, "
          f"m_t {P.m_t.tolist()})")


def test_nivel_fals_selectie_corecta():
    r, df = _calc("A", zile=17, seed=3)
    rec = r["date"]["reconstructie"]
    assert rec["identice_1e12"] == rec["randuri_cu_ponderi"] == len(df) == r["date"]["randuri"], rec
    a = r["ansamblu"]
    assert a["parte_comuna"] > 0.5 and a["bare_scade_pct"] == 100.0, a
    assert a["ic_selectie"] > 0.2 and a["ic_selectie_ic95"][0] > 0, a
    assert abs(a["ic_directie"]) < 0.2 and a["ic_directie_ic95"][0] < 0 < a["ic_directie_ic95"][1], a
    assert r["eticheta"]["bare_urca_pct"] > 75, r["eticheta"]
    ex = r["examen_selectie"]
    assert ex["zile_judecate"] >= 14, ex["zile_judecate"]
    assert all(z["tranzactii_pe_varianta"] > 0 for z in ex["zile"])
    assert ex["net_selectie_pb"] > ex["net_actual_pb"] + 20 and ex["ic95"][0] > 0, (ex["net_actual_pb"], ex["net_selectie_pb"], ex["ic95"])
    assert ex["verdict"].startswith("selecția fără nivelul comun bate"), ex["verdict"]
    assert r["concluzie"]["nivelul_aduce_pb"] < -20, r["concluzie"]
    dr = r["directie"]
    assert dr["reguli"]["vocile"]["net_pb"] < dr["reguli"]["plat"]["net_pb"] < dr["reguli"]["long"]["net_pb"], dr["reguli"]
    wf = dr["walk_forward"]
    assert wf["zile_judecate"] >= 3 and all(z["regula"] == "long" for z in wf["zile"]), [z["regula"] for z in wf["zile"]]
    assert wf["net_mediu_pb"] > 0 and wf["verdict"].startswith("nematur"), wf    # sub 14 zile judecate (antrenarea + purjarea)
    assert r["voci"]["trend"]["parte_comuna"] > 0.5 and r["voci"]["trend"]["ic_selectie"] > 0.2, r["voci"]["trend"]
    print(f"  ok: nivel fals — parte comună {a['parte_comuna']}, „scade” pe {a['bare_scade_pct']}% din bare, IC selecție "
          f"{a['ic_selectie']} {a['ic_selectie_ic95']}, IC direcție {a['ic_directie']} {a['ic_directie_ic95']}; frecvență egală "
          f"actual {ex['net_actual_pb']} → selecție {ex['net_selectie_pb']} pb (Δ {ex['delta_medie_pb']} {ex['ic95']}, "
          f"{ex['zile_judecate']} zile), neutru {ex['net_neutru_pb']}; direcția walk-forward „long” {wf['net_mediu_pb']} pb")


def test_nivel_informativ():
    r, _ = _calc("B", zile=17, seed=5)
    a = r["ansamblu"]
    assert a["ic_directie"] > 0.5 and a["ic_directie_ic95"][0] > 0.3, a
    assert abs(a["ic_selectie"]) < 0.05, a
    ex = r["examen_selectie"]
    assert ex["zile_judecate"] >= 14 and ex["ic95"][1] < 0, (ex["zile_judecate"], ex["ic95"])
    assert ex["verdict"].startswith("nivelul comun aduce net"), ex["verdict"]
    wf = r["directie"]["walk_forward"]
    alese = [z["regula"] for z in wf["zile"]]
    assert alese and alese.count("vocile") >= 0.8 * len(alese), alese
    assert wf["net_mediu_pb"] > 10, wf
    print(f"  ok: nivel informativ — IC direcție {a['ic_directie']} {a['ic_directie_ic95']}, IC selecție {a['ic_selectie']}; "
          f"Δ selecție − actual {ex['delta_medie_pb']} pb {ex['ic95']} → „{ex['verdict'][:40]}…”; direcția alege „vocile” "
          f"{alese.count('vocile')}/{len(alese)} zile, {wf['net_mediu_pb']} pb")


def test_fara_viitor():
    from pariuai import factor_comun as FC
    df, w, jum = _sintetic("A", zile=9, seed=7)
    d = tempfile.mkdtemp()
    try:
        out = []
        for stricat in (False, True):
            con = sqlite3.connect(os.path.join(d, f"v{int(stricat)}.db"))
            x = df.copy()
            zi = (int(x["ts"].max()) // ZI) * ZI
            if stricat:                                     # tot ce vine după limita ferestrei ultimei zile judecate
                f = x["ts"] >= zi - FC.PURJARE
                x.loc[f, "brut_pb"] = -5 * x.loc[f, "brut_pb"] - 200
                x.loc[f, "net_long_pb"] = x.loc[f, "brut_pb"] - COST
                x.loc[f, "net_short_pb"] = -x.loc[f, "brut_pb"] - COST
            _scrie(con, x, w, jum)
            r = FC.calculeaza(con, int(x["ts"].max()) + 7 * H)
            con.close()
            out.append({z["zi"]: (z["regula"], z["scor_antrenare_pb"]) for z in r["directie"]["walk_forward"]["zile"]})
        zi = max(out[0])
        assert zi in out[1] and len(out[0]) >= 3, out
        for z in out[0]:
            assert out[0][z] == out[1][z], (z, out[0][z], out[1].get(z))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print(f"  ok: fără viitor ({len(out[0])} zile: aceeași regulă și același scor de antrenare când tot ce urmează după "
          f"zi − 24 h e schimbat)")


def test_intrarea_reala_si_ruta():
    from pariuai.store import Store
    from pariuai.company import academy as Ac, coordinator as C
    from pariuai import factor_comun as FC
    d = tempfile.mkdtemp()
    try:
        os.environ["AITRADING_LUCRU"] = os.path.join(d, "lucru_inexistent")
        p = os.path.join(d, "n.db")
        Store(p).conn.close()
        con = sqlite3.connect(p)
        con.executescript(Ac.SCHEMA)
        acum = int(time.time() * 1000)
        df, w, jum = _sintetic("A", zile=5, piete=24, t_end=(acum // H) * H - 6 * H)
        _scrie(con, df, w, jum)
        E = pd.DataFrame(columns=["ts", "symbol", "h", "net_long_pb", "net_short_pb"])
        C.pas(con, E, acum, acum)
        err = con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'eroare_factor_comun'").fetchone()
        assert err is None, err
        n1 = con.execute("SELECT COUNT(*) FROM factor_comun").fetchone()[0]
        C.pas(con, E, acum + 60_000, acum + 60_000)                     # în 6 h: niciun rând nou
        n2 = con.execute("SELECT COUNT(*) FROM factor_comun").fetchone()[0]
        assert n1 == 1 and n2 == 1, (n1, n2)
        rez = json.loads(con.execute("SELECT rezultat FROM factor_comun").fetchone()[0])
        assert rez["versiune"] == FC.VERSIUNE and rez["disponibil"], str(rez)[:300]
        assert rez["date"]["reconstructie"]["identice_1e12"] == len(df), rez["date"]
        # o bară fără ponderi salvate (ca înainte de 8.12 06:00) rămâne în analiză, cu semnalul salvat
        con = sqlite3.connect(p)
        b0 = int(df["ts"].min())
        con.execute("DELETE FROM ponderi_decizie WHERE ts = ?", (b0,))
        con.commit()
        r2 = FC.calculeaza(con, acum)
        con.close()
        assert r2["date"]["randuri"] == len(df) and r2["date"]["reconstructie"]["randuri_cu_ponderi"] == len(df) - 24, r2["date"]
        con.close()
        from pariuai import web
        app = web.create_app(types.SimpleNamespace(store=types.SimpleNamespace(path=p)))
        rt = [x for x in app.routes if getattr(x, "path", "") == "/api/factor_comun"]
        assert len(rt) == 1
        body = json.loads(rt[0].endpoint(live=0).body)
        assert body.get("versiune") == FC.VERSIUNE and body.get("sursa") == "factor_comun" and "eroare" not in body, str(body)[:300]
        body2 = json.loads(rt[0].endpoint(live=1).body)
        assert body2.get("sursa") == "calcul_pe_loc" and body2.get("disponibil"), str(body2)[:300]
        from pariuai import contabilitate_schema as CS
        assert "factor_comun" in CS.TABELE
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print(f"  ok: coordinator.pas scrie un rând în factor_comun (al doilea pas în 6 h: nimic), fără eroare_factor_comun; "
          f"ruta /api/factor_comun (rând salvat și calcul pe loc numai-citire); durata {rez.get('durata_s')} s")


if __name__ == "__main__":
    test_aritmetica_descompunerii()
    test_nivel_fals_selectie_corecta()
    test_nivel_informativ()
    test_fara_viitor()
    test_intrarea_reala_si_ruta()
    print("test_ai_47: OK (5 verificări)")
