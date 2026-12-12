import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[AI] Vocile redundante grupate (protocol C.4 „Cum se evită numărarea dublă”; mandatul 13 §3): `pariuai/voci_grupare.py`.

1. Combinația refăcută = `brain._combina` bit cu bit (cu vocile care tac la zero); fără grupuri, ansamblul grupat = cel actual.
2. Adevăr cunoscut A: „revenire”, „ml”, „maestri” = trei copii ale aceluiași zgomot, „relatii” = informația adevărată.
   Corelația predicțiilor le prinde (> 0,80), ablația la frecvență egală arată că scoaterea unei copii nu reduce netul,
   grupul {revenire, maestri, ml} se formează, „relatii” rămâne singură; pe zilele nevăzute (purjare 24 h) ansamblul
   grupat câștigă la același număr de tranzacții pe bară.
3. Adevăr cunoscut B: două voci corelate (> 0,80) care poartă AMÂNDOUĂ informație: scoaterea oricăreia reduce netul,
   permutarea pe zile o confirmă (p ≤ 0,05) → NU se grupează (se păstrează ca acum).
4. Fără viitor: etichetele și vocile de după limita ferestrei (începutul zilei − 24 h), schimbate, nu schimbă grupurile zilei.
5. Intrarea reală `coordinator.pas` (un rând în `voci_grupare`, fără `eroare_voci_grupare`, al doilea pas în 6 h nu scrie),
   ruta `/api/voci`; ansamblul salvat se reface identic din fotografie + ponderi.
Pe codul vechi modulul `pariuai.voci_grupare` nu există."""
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


def _sintetic(scenariu: str, zile: int = 9, piete: int = 40, t_end: int = None, seed: int = 3):
    """Fotografia deciziei, ponderile și etichetele h = 6 pentru un adevăr cunoscut."""
    from pariuai import brain as B
    rng = np.random.default_rng(seed)
    t_end = t_end if t_end is not None else ((int(time.time() * 1000) // ZI) * ZI)
    t0 = t_end - zile * ZI
    bare = np.arange(t0, t_end, H)
    sym = [f"S{i:02d}/USD:USD" for i in range(piete)]
    n = len(bare) * piete
    ts = np.repeat(bare, piete)
    sy = np.tile(sym, len(bare))
    z = rng.normal(size=n)                                   # informația adevărată, cunoscută la T
    zg = rng.normal(size=n)                                  # zgomotul comun al vocilor de preț
    V = {v: np.zeros(n) for v in VOCI}
    if scenariu == "A":
        V["relatii"] = np.tanh(0.6 * z)
        V["trend"] = np.tanh(0.5 * rng.normal(size=n))
        V["revenire"] = np.tanh(0.6 * zg)
        V["ml"] = np.tanh(0.6 * zg + 0.05 * rng.normal(size=n))
        V["maestri"] = np.tanh(0.6 * zg + 0.10 * rng.normal(size=n))
        brut = 120 * z + 40 * rng.normal(size=n)
    else:                                                    # B: două voci corelate, amândouă informative
        V["trend"] = np.tanh(0.6 * (z + 0.35 * rng.normal(size=n)))
        V["relatii"] = np.tanh(0.6 * (z + 0.35 * rng.normal(size=n)))
        for v in ("revenire", "maestri", "ml"):
            V[v] = np.tanh(0.6 * rng.normal(size=n))
        brut = 120 * z + 40 * rng.normal(size=n)
    st = rng.random(n) < 0.05
    V["stiri"] = np.where(st, np.tanh(0.5 * rng.normal(size=n)), 0.0)
    kr = rng.random(n) < 0.20
    V["kronos"] = np.where(kr, np.tanh(0.5 * rng.normal(size=n)), 0.0)
    V["istoric"] = np.tanh(0.3 * rng.normal(size=n))
    w = {v: (0.0 if v == "istoric" else 1.0 / 7) for v in VOCI}
    jum = {int(b): int(i % 17 == 0) for i, b in enumerate(bare)}
    df = pd.DataFrame({"ts": ts, "symbol": sy, **V})
    ans = np.zeros(n)
    for b, g in df.groupby("ts"):
        _, _, comb, _ = B._combina(g[VOCI], w)
        s = comb.clip(-1, 1)
        ans[g.index] = (s * 0.5 if jum[int(b)] else s).to_numpy()
    df["ansamblu"] = ans
    df["brut_pb"] = brut
    df["sp0"] = 0.002
    df["net_long_pb"] = brut - 16.0
    df["net_short_pb"] = -brut - 16.0
    return df, w, jum


def _scrie(con, df, w, jum, kronos_in_predictii: bool = True):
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
    if kronos_in_predictii:
        k = df[df["kronos"] != 0]
        con.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, evaluated) VALUES (?,?,?,?,?,?)",
                        [(int(a), b, "kronos", 6, float(c), 1) for a, b, c in zip(k["ts"], k["symbol"], k["kronos"])])
    con.executemany("INSERT OR IGNORE INTO ponderi_decizie VALUES (?,?,?,?,?)",
                    [(int(b), -1, json.dumps(w), int(j), 1) for b, j in jum.items()])
    con.executemany("INSERT OR IGNORE INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)",
                    [(int(r.ts), r.symbol, 6, float(r.sp0), float(r.sp0), 0.0, float(r.brut_pb), float(r.net_long_pb),
                      float(r.net_short_pb)) for r in df.itertuples(index=False)])
    con.commit()


def test_combinatia_identica():
    from pariuai import brain as B, voci_grupare as VG
    rng = np.random.default_rng(11)
    n = 500
    df = pd.DataFrame({v: np.tanh(rng.normal(size=n)) for v in VOCI})
    df.loc[rng.random(n) < 0.7, "stiri"] = 0.0
    df.loc[rng.random(n) < 0.5, "kronos"] = 0.0
    w = {"trend": 0.13, "revenire": 0.17, "relatii": 0.11, "stiri": 0.2, "maestri": 0.09, "ml": 0.15, "kronos": 0.15, "istoric": 0.0}
    _, _, comb, _ = B._combina(df[VOCI], w)
    S = df[VOCI].to_numpy(float)
    W = np.tile([w[v] for v in VOCI], (n, 1))
    mine = VG.combina(S, W)
    assert np.array_equal(mine, comb.to_numpy()), float(np.max(np.abs(mine - comb.to_numpy())))
    assert np.array_equal(VG.combina(S, W, grupuri=[["ml"], ["trend"]]), mine)        # grupuri de un singur membru = actual
    g = VG.combina(S, W, grupuri=[["revenire", "maestri", "ml"]])
    m = df["stiri"].eq(0) & df["kronos"].eq(0)
    man = ((S[:, 0] * .13 + S[:, 2] * .11 + (S[:, 1] * .17 + S[:, 4] * .09 + S[:, 5] * .15) / 3) /
           (.13 + .11 + (.17 + .09 + .15) / 3))
    assert np.allclose(g[m.to_numpy()], man[m.to_numpy()], atol=1e-12)
    pe = VG.ponderi_efective(w, [["revenire", "maestri", "ml"]])
    assert abs(sum(pe.values()) - 1) < 1e-3 and pe["ml"] < w["ml"] and pe["relatii"] > w["relatii"], pe
    print(f"  ok: combinația = brain._combina bit cu bit ({n} rânduri, voci tăcute incluse); grupurile de un membru = actual")


def test_adevar_cunoscut_copii_grupate():
    from pariuai import voci_grupare as VG
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "a.db")
        con = sqlite3.connect(p)
        df, w, jum = _sintetic("A", zile=9)
        _scrie(con, df, w, jum)
        acum = int(df["ts"].max()) + 7 * H
        r = VG.calculeaza(con, acum, n_perm=60)
        con.close()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    rec = r["date"]["reconstructie"]
    assert rec["identice_1e12"] == rec["randuri"] == len(df), rec
    cor = {(c["a"], c["b"]): c for c in r["acum"]["corelatii"]}
    assert cor[("revenire", "ml")]["rho_pred"] > 0.95 and cor[("revenire", "maestri")]["rho_pred"] > 0.85, cor[("revenire", "ml")]
    assert abs(cor[("trend", "relatii")]["rho_pred"]) < 0.2
    assert r["acum"]["grupuri"] == [["revenire", "maestri", "ml"]], r["acum"]["grupuri"]
    wf = r["walk_forward"]
    zile = [z for z in wf["zile"] if z["grupuri"]]
    assert len(zile) >= 4, wf["zile_judecate"]
    assert all(z["grupuri"] == [["revenire", "maestri", "ml"]] for z in zile)
    assert all(z["tranzactii_pe_varianta"] > 0 for z in zile)
    assert wf["delta_medie_pb"] > 10 and wf["ic95"][0] > 0, (wf["delta_medie_pb"], wf["ic95"])
    assert wf["verdict"].startswith("nematur"), wf["verdict"]             # sub 14 zile: fără verdict, oricât de bine arată
    pe = r["acum"]["ponderi_efective_grupat"]
    print(f"  ok: copiile zgomotului grupate {r['acum']['grupuri']} (ρ revenire–ml {cor[('revenire', 'ml')]['rho_pred']}, "
          f"eroare binară {cor[('revenire', 'ml')]['rho_err_binar']}, placebo {cor[('revenire', 'ml')]['rho_err_placebo']}); "
          f"walk-forward {wf['zile_judecate']} zile, Δ net {wf['delta_medie_pb']} pb {wf['ic95']} la același număr de tranzacții; "
          f"pondere relatii {w['relatii']:.3f} → {pe['relatii']}")


def test_adevar_cunoscut_informative_pastrate():
    from pariuai import voci_grupare as VG
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "b.db")
        con = sqlite3.connect(p)
        df, w, jum = _sintetic("B", zile=8, seed=5)
        _scrie(con, df, w, jum)
        acum = int(df["ts"].max()) + 7 * H
        X = VG.incarca(con, acum)
        con.close()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    lim = acum - VG.PURJARE
    m = X["D"]["ts"].to_numpy("int64") < lim
    g = VG.alege_grupuri(X["D"][m].reset_index(drop=True), X["W"][m], X["J"][m], np.random.default_rng(1), n_perm=60)
    cor = {(c["a"], c["b"]): c for c in g["corelatii"]}
    assert cor[("trend", "relatii")]["rho_pred"] > 0.80, cor[("trend", "relatii")]
    ab = [a for a in g["ablatie"] if a["pereche"] == "trend–relatii"][0]
    assert ab["trend"]["delta_pb"] > 0 and ab["relatii"]["delta_pb"] > 0, ab
    assert ab["trend"]["p_permutare"] <= 0.05 and ab["relatii"]["p_permutare"] <= 0.05, ab
    assert ab["grupeaza"] is False and g["grupuri"] == [], g["grupuri"]
    print(f"  ok: două voci corelate (ρ {cor[('trend', 'relatii')]['rho_pred']}) și informative rămân separate: "
          f"Δ trend {ab['trend']['delta_pb']} pb (p {ab['trend']['p_permutare']}), Δ relatii {ab['relatii']['delta_pb']} pb "
          f"(p {ab['relatii']['p_permutare']})")


def test_fara_viitor():
    from pariuai import voci_grupare as VG
    df, w, jum = _sintetic("A", zile=8, seed=7)
    d = tempfile.mkdtemp()
    try:
        out = []
        for stricat in (False, True):
            p = os.path.join(d, f"v{int(stricat)}.db")
            con = sqlite3.connect(p)
            x = df.copy()
            zi = (int(x["ts"].max()) // ZI) * ZI                        # ultima zi judecată
            if stricat:                                                 # tot ce vine după limita ferestrei ei (zi − 24 h)
                f = x["ts"] >= zi - VG.PURJARE
                x.loc[f, "brut_pb"] = -5 * x.loc[f, "brut_pb"]
                x.loc[f, "net_long_pb"] = x.loc[f, "brut_pb"] - 16
                x.loc[f, "net_short_pb"] = -x.loc[f, "brut_pb"] - 16
                x.loc[f, "relatii"] = x.loc[f, "revenire"]              # vocile de după limită, schimbate și ele
            _scrie(con, x, w, jum)
            r = VG.calculeaza(con, int(x["ts"].max()) + 7 * H, n_perm=40)
            con.close()
            out.append({z["zi"]: z["grupuri"] for z in r["walk_forward"]["zile"]})
        zi = max(out[0])
        assert zi in out[1] and out[0][zi] == out[1][zi], (out[0].get(zi), out[1].get(zi))
        for z in out[0]:
            if z <= zi:
                assert out[0][z] == out[1][z], z
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print(f"  ok: fără viitor ({len(out[0])} zile judecate cu aceleași grupuri când tot ce urmează după zi − 24 h e schimbat)")


def test_intrarea_reala_si_ruta():
    from pariuai.store import Store
    from pariuai.company import academy as Ac, coordinator as C
    from pariuai import voci_grupare as VG
    d = tempfile.mkdtemp()
    try:
        os.environ["AITRADING_LUCRU"] = os.path.join(d, "lucru_inexistent")
        p = os.path.join(d, "n.db")
        Store(p).conn.close()
        con = sqlite3.connect(p)
        con.executescript(Ac.SCHEMA)
        acum = int(time.time() * 1000)
        df, w, jum = _sintetic("A", zile=6, piete=30, t_end=(acum // H) * H - 6 * H)
        _scrie(con, df, w, jum)
        E = pd.DataFrame(columns=["ts", "symbol", "h", "net_long_pb", "net_short_pb"])
        C.pas(con, E, acum, acum)
        err = con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'eroare_voci_grupare'").fetchone()
        assert err is None, err
        n1 = con.execute("SELECT COUNT(*) FROM voci_grupare").fetchone()[0]
        C.pas(con, E, acum + 60_000, acum + 60_000)                     # în 6 h: niciun rând nou
        n2 = con.execute("SELECT COUNT(*) FROM voci_grupare").fetchone()[0]
        assert n1 == 1 and n2 == 1, (n1, n2)
        rez = json.loads(con.execute("SELECT rezultat FROM voci_grupare").fetchone()[0])
        assert rez["versiune"] == VG.VERSIUNE and rez["disponibil"] and rez["date"]["reconstructie"]["identice_1e12"] == len(df), rez.get("date")
        con.close()
        from pariuai import web
        app = web.create_app(types.SimpleNamespace(store=types.SimpleNamespace(path=p)))
        rt = [x for x in app.routes if getattr(x, "path", "") == "/api/voci"]
        assert len(rt) == 1
        body = json.loads(rt[0].endpoint(live=0).body)
        assert body.get("versiune") == VG.VERSIUNE and body.get("sursa") == "voci_grupare" and "eroare" not in body, str(body)[:300]
        body2 = json.loads(rt[0].endpoint(live=1).body)
        assert body2.get("sursa") == "calcul_pe_loc" and body2.get("disponibil"), str(body2)[:300]
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print(f"  ok: coordinator.pas scrie un rând în voci_grupare (al doilea pas în 6 h: nimic), fără eroare_voci_grupare; "
          f"ruta /api/voci (rând salvat și calcul pe loc numai-citire); durata {rez.get('durata_s')} s")


if __name__ == "__main__":
    test_combinatia_identica()
    test_adevar_cunoscut_copii_grupate()
    test_adevar_cunoscut_informative_pastrate()
    test_fara_viitor()
    test_intrarea_reala_si_ruta()
    print("test_ai_46: OK (5 verificări)")
