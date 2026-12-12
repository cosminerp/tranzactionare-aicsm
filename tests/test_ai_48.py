import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[AI] M4 (lista veche), partea a doua — `pariuai/factor_comun.py` fc-2.

1. Reparația totalurilor: netul „pe toată fereastra” e pe tranzacție (Σ net / Σ tranzacții), numai pe zilele complete,
   egal cu calculul de mână; o zi parțială (2 bare cu etichete extreme) NU îl mai schimbă. Pe fc-1 totalul era media
   zilelor cu ziua parțială cântărită cât o zi întreagă (pe stație: „nivelul aduce” −12,88 → +33,32 pb de la o bară).
2. Aritmetica B04 rezidual pe lumânări alese de mână (r24 fără ultima oră, beta pe perechi complete, tăiată), BTC exclus,
   și fără viitor: lumânările de după T schimbate nu schimbă scorul la T.
3. Adevăr cunoscut „selecție proprie”: mișcarea proprie a piețelor urmează B04 (etichetele construite din scor) → b04_rez
   trece criteriul preînregistrat pe ≥ 14 zile prospective (Holm), vocile fără informație și controlul aleator nu;
   zilele de dinaintea preînregistrării sunt „reluare”, separat.
4. Adevăr cunoscut „fără informație”: etichetele independente de orice scor → niciun candidat nu trece.
5. Semnătura ipotezei e stabilă (aceeași la reîncărcarea modulului) și se schimbă cu definiția; înregistrarea e înaintea
   primei zile prospective.
6. Intrarea reală `coordinator.pas` (rând fc-2 cu `selectie_proprie`, B04 din lumânările bazei) și ruta `/api/factor_comun`.
Pe codul vechi (fc-1): totalurile includ ziua parțială și `selectie_proprie` / `scor_b04` lipsesc."""
import importlib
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
BTC = "PF_XBTUSD"


def _panou(t_end: int, zile: int, piete: int = 30, seed: int = 3, bare_partiale: int = 0):
    """Fotografia deciziei (vocile au nivel „scade” + selecție pe mișcarea proprie z), ponderile; brutul se pune după."""
    from pariuai import brain as B
    rng = np.random.default_rng(seed)
    t0 = t_end - zile * ZI
    bare = np.arange(t0, t_end + bare_partiale * H, H)
    nb = len(bare)
    sym = [BTC] + [f"S{i:02d}/USD:USD" for i in range(piete - 1)]
    n = nb * piete
    ts = np.repeat(bare, piete)
    sy = np.tile(sym, nb)
    z = rng.normal(size=(nb, piete))
    z = (z - z.mean(axis=1, keepdims=True)).ravel()
    V = {v: np.zeros(n) for v in VOCI}
    nivel = -0.45 + 0.03 * rng.normal(size=nb)
    for v, a in (("trend", 0.25), ("revenire", 0.2), ("maestri", 0.2), ("ml", 0.25), ("relatii", 0.15)):
        V[v] = np.clip(np.repeat(nivel, piete) + a * np.tanh(z + 1.0 * rng.normal(size=n)), -1, 1)
    V["istoric"] = np.tanh(0.3 * rng.normal(size=n))
    w = {v: (0.0 if v == "istoric" else 1.0 / 7) for v in VOCI}
    df = pd.DataFrame({"ts": ts, "symbol": sy, **V})
    ans = np.zeros(n)
    for b, g in df.groupby("ts"):
        _, _, comb, _ = B._combina(g[VOCI], w)
        ans[g.index] = comb.clip(-1, 1).to_numpy()
    df["ansamblu"] = ans
    df["z"] = z
    df["sp0"] = 0.002
    return df, w, {int(b): 0 for b in bare}


def _eticheta(df, brut):
    df = df.copy()
    df["brut_pb"] = brut
    df["net_long_pb"] = brut - COST
    df["net_short_pb"] = -brut - COST
    return df


def _scrie(con, df, w, jum, lumanari: pd.DataFrame = None):
    from pariuai import experiment_scenarii as XS
    from pariuai import brain as B
    con.execute(XS.SCHEMA_SCENARII)
    con.execute(XS.SCHEMA_DECIZIE)
    con.execute(B.TABEL_PONDERI)
    con.execute("CREATE TABLE IF NOT EXISTS candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, "
                "PRIMARY KEY (symbol, ts))")
    rows = [(int(r.ts), r.symbol, None, float(r.ansamblu), None, None, float(r.trend), float(r.revenire), float(r.relatii),
             None, float(r.maestri), float(r.ml), float(r.istoric), 0, 0) for r in df.itertuples(index=False)]
    # coloanele numite (r51): o coloană nouă în fotografie nu mai rupe testul (0b7c19e2c451 respins 12.12 13:26 pe asta)
    con.executemany("INSERT OR IGNORE INTO lab_scenarii_decizie (ts, symbol, mid0, ansamblu, rang, retea, trend, revenire, "
                    "relatii, stiri, maestri, ml, istoric, exec_latura, exec_invatare) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    con.executemany("INSERT OR IGNORE INTO ponderi_decizie VALUES (?,?,?,?,?)",
                    [(int(b), -1, json.dumps(w), int(j), 1) for b, j in jum.items()])
    con.executemany("INSERT OR IGNORE INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)",
                    [(int(r.ts), r.symbol, 6, float(r.sp0), float(r.sp0), 0.0, float(r.brut_pb), float(r.net_long_pb),
                      float(r.net_short_pb)) for r in df.itertuples(index=False)])
    if lumanari is not None and len(lumanari):
        con.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)",
                        [(r.symbol, int(r.ts), float(r.c), float(r.c), float(r.c), float(r.c), 1.0)
                         for r in lumanari.itertuples(index=False)])
    con.commit()


def _lumanari(sym, t_de_la, t_pana, seed=11):
    """Drum aleator pe log-preț: BTC + beta_i·BTC + mișcare proprie, la oră."""
    rng = np.random.default_rng(seed)
    grid = np.arange(t_de_la, t_pana + H, H)
    n = len(grid)
    btc = np.cumsum(rng.normal(0, 0.006, n))
    out = []
    for i, s in enumerate(sym):
        if s == BTC:
            lp = btc
        else:
            beta = 0.6 + 0.05 * i
            lp = beta * btc + np.cumsum(rng.normal(0, 0.01, n))
        out.append(pd.DataFrame({"symbol": s, "ts": grid, "c": 100.0 * np.exp(lp)}))
    return pd.concat(out, ignore_index=True)


def _rang_bara(df, col):
    return df.groupby("ts")[col].transform(lambda x: (x.rank() - 0.5) / len(x) - 0.5).to_numpy(float)


def test_totaluri_pe_tranzactie():
    from pariuai import factor_comun as FC
    t_end = (int(time.time() * 1000) // ZI) * ZI
    rng = np.random.default_rng(1)
    df, w, jum = _panou(t_end, 9, seed=4, bare_partiale=2)
    brut = 40 + 100 * df["z"].to_numpy() + 60 * rng.normal(size=len(df))
    parti = df["ts"].to_numpy() >= t_end                     # ziua parțială (2 bare): etichete extreme
    brut = np.where(parti, 4000.0 * np.sign(df["ansamblu"].to_numpy()), brut)
    x = _eticheta(df, brut)
    d = tempfile.mkdtemp()
    try:
        out = []
        for cu_partiala in (True, False):
            con = sqlite3.connect(os.path.join(d, f"t{int(cu_partiala)}.db"))
            _scrie(con, x if cu_partiala else x[~parti], w, jum)
            out.append(FC.calculeaza(con, t_end + 10 * H))
            con.close()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    ex = out[0]["examen_selectie"]
    # de mână: pe fiecare bară a zilelor complete, top 4 după |s|, netul în sensul semnului; media pe tranzacție
    y = x[~parti].copy()
    y["a"] = y["ansamblu"].abs()
    y["net"] = np.where(y["ansamblu"] > 0, y["net_long_pb"], y["net_short_pb"])
    top = y.sort_values(["ts", "a"], ascending=[True, False]).groupby("ts").head(4)
    mana = float(top["net"].mean())
    assert ex["tranzactii"] == len(top) and abs(ex["net_actual_pb"] - round(mana, 2)) < 0.011, (ex["tranzactii"], len(top), ex["net_actual_pb"], mana)
    assert ex.get("metoda_total", "").startswith("pe tranzacție") and ex["zile_partiale_excluse"] == 1, ex.get("metoda_total")
    ex2 = out[1]["examen_selectie"]
    for c in ("net_actual_pb", "net_selectie_pb", "net_neutru_pb", "tranzactii", "delta_medie_pb"):
        assert ex[c] == ex2[c], (c, ex[c], ex2[c])
    assert out[0]["concluzie"]["nivelul_aduce_pb"] == out[1]["concluzie"]["nivelul_aduce_pb"]
    assert out[0]["concluzie"]["nivelul_aduce_pb"] == round(ex["net_actual_pb"] - ex["net_selectie_pb"], 2)
    for v in ("trend", "ml"):
        assert out[0]["voci"][v]["net_actual_pb"] == out[1]["voci"][v]["net_actual_pb"], v
    print(f"  ok: totaluri pe tranzacție, numai zile complete: actual {ex['net_actual_pb']} pb pe {ex['tranzactii']} "
          f"tranzacții (= de mână {mana:.2f}); ziua parțială cu ±4.000 pb nu schimbă nimic; nivelul aduce "
          f"{out[0]['concluzie']['nivelul_aduce_pb']} pb")


def test_b04_aritmetica_si_fara_viitor():
    from pariuai import factor_comun as FC
    T = 1_800_000_000_000 - (1_800_000_000_000 % H)
    sym = [BTC, "AAA/USD:USD", "BBB/USD:USD"]
    L = _lumanari(sym, T - 400 * H, T + 30 * H, seed=5)
    L.loc[(L["symbol"] == "BBB/USD:USD") & (L["ts"] == T - 30 * H), "c"] = np.nan    # o lumânare lipsă (perechi complete)
    L = L.dropna()
    D = pd.DataFrame({"ts": [T] * 3, "symbol": sym, "sp0": 0.001, "brut_pb": [1.0, 2.0, 3.0], "net_long_pb": 0.0,
                      "net_short_pb": 0.0})
    d = tempfile.mkdtemp()
    try:
        res = []
        for viitor in (False, True):
            con = sqlite3.connect(os.path.join(d, f"b{int(viitor)}.db"))
            con.execute("CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
            Lx = L.copy()
            if viitor:
                f = Lx["ts"] > T
                Lx.loc[f, "c"] = Lx.loc[f, "c"] * 3.0
            con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                            [(r.symbol, int(r.ts), r.c, r.c, r.c, r.c, 1.0) for r in Lx.itertuples(index=False)])
            con.commit()
            P = FC.Panou(D)
            S, meta = FC.scor_b04(con, P)
            con.close()
            res.append((S, meta))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    S, meta = res[0]
    assert meta["disponibil"], meta
    P = FC.Panou(D)
    simb = [str(x) for x in P.simb]
    C = L.pivot(index="ts", columns="symbol", values="c").reindex(np.arange(T - 400 * H, T + 31 * H, H))
    lr = np.log(C).diff()
    for s in ("AAA/USD:USD", "BBB/USD:USD"):
        r24 = np.log(C.loc[T - H, s] / C.loc[T - 25 * H, s])
        rb = np.log(C.loc[T - H, BTC] / C.loc[T - 25 * H, BTC])
        win = lr.loc[T - 335 * H:T, [s, BTC]].dropna()
        beta = float(np.clip(np.cov(win[s], win[BTC], ddof=1)[0, 1] / np.var(win[BTC], ddof=1), 0.3, 2.0))
        asteptat = r24 - beta * rb
        got = S[0, simb.index(s)]
        assert abs(got - asteptat) < 1e-9, (s, got, asteptat, beta)
    assert not np.isfinite(S[0, simb.index(BTC)])
    assert np.array_equal(np.nan_to_num(res[0][0], nan=-9), np.nan_to_num(res[1][0], nan=-9)), "lumânările de după T au schimbat scorul"
    print(f"  ok: B04 rezidual = de mână (r24 fără ultima oră − beta·BTC, beta pe perechi complete în 336 h), BTC exclus; "
          f"lumânările de după T ×3 nu schimbă scorul")


def _adevar(informativ: bool, seed: int):
    from pariuai import factor_comun as FC
    t_end = FC.PROSPECTIV_DE_LA + 15 * ZI
    df, w, jum = _panou(t_end, 18, seed=seed)
    sym = list(dict.fromkeys(df["symbol"]))
    L = _lumanari(sym, int(df["ts"].min()) - 20 * ZI, t_end, seed=seed + 100)
    rng = np.random.default_rng(seed + 7)
    d = tempfile.mkdtemp()
    try:
        con = sqlite3.connect(os.path.join(d, "a.db"))
        x0 = _eticheta(df, np.zeros(len(df)))
        _scrie(con, x0, w, jum, L)
        P = FC.Panou(x0)
        S, _ = FC.scor_b04(con, P)
        s_rows = np.full(len(x0), np.nan)
        s_rows[P.idx] = S[P.tsc, P.symc]
        x0["b04"] = s_rows
        r = np.nan_to_num(_rang_bara(x0.assign(b04=x0["b04"].fillna(0.0)), "b04"))
        brut = 30 + 60 * rng.normal(size=len(df)) + (400 * r if informativ else 0.0)
        con.close()
        con = sqlite3.connect(os.path.join(d, "b.db"))
        _scrie(con, _eticheta(df, brut), w, jum, L)
        out = FC.calculeaza(con, t_end + 10 * H)
        con.close()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return out


def test_adevar_cunoscut_selectie_proprie():
    from pariuai import factor_comun as FC
    out = _adevar(True, seed=21)
    sp = out["selectie_proprie"]
    assert sp["disponibil"] and sp["zile_prospective"] >= FC.MIN_ZILE_EXAMEN and sp["zile_reluare"] >= 2, (sp.get("zile_prospective"), sp.get("zile_reluare"))
    b = sp["candidati"]["b04_rez"]
    assert b["acoperire"] > 0.9, b["acoperire"]
    pr = b["prospectiv"]
    assert pr["ic_selectie"] > 0.2 and pr["delta_zi_medie_pb"] > 20 and pr["p_unilateral"] < 0.01, pr
    assert b["verdict"].startswith("trece"), b["verdict"]
    assert b["reluare"]["zile"] == sp["zile_reluare"] and b["reluare"]["ic_selectie"] > 0.2, b["reluare"]
    for c in ("revenire_inv", "ml"):
        v = sp["candidati"][c]
        assert not v["verdict"].startswith("trece"), (c, v["verdict"], v["prospectiv"])
    al = sp["candidati"]["aleator"]
    assert al["control"] and abs(al["prospectiv"]["ic_selectie"]) < 0.05, al["prospectiv"]
    assert al["prospectiv"]["delta_zi_medie_pb"] < b["prospectiv"]["delta_zi_medie_pb"] - 20, (al["prospectiv"], pr)
    print(f"  ok: adevăr cunoscut — b04_rez pe {pr['zile']} zile prospective: IC selecție {pr['ic_selectie']}, net "
          f"{pr['net_candidat_pb']} față de ansamblul neutru {pr['net_ansamblu_neutru_pb']} pb (Δ {pr['delta_zi_medie_pb']} "
          f"{pr['ic95_delta']}, p {pr['p_unilateral']}) → trece (Holm); reluare separat {b['reluare']['zile']} zile; "
          f"revenire_inv / ml nu trec; aleator IC {al['prospectiv']['ic_selectie']}")


def test_fara_informatie():
    out = _adevar(False, seed=33)
    sp = out["selectie_proprie"]
    for c, v in sp["candidati"].items():
        assert not v["verdict"].startswith("trece"), (c, v["verdict"], v["prospectiv"])
    b = sp["candidati"]["b04_rez"]["prospectiv"]
    assert abs(b["ic_selectie"]) < 0.06, b
    print(f"  ok: fără informație — niciun candidat nu trece (b04_rez IC {b['ic_selectie']}, p {b['p_unilateral']})")


def test_semnatura_stabila():
    from pariuai import factor_comun as FC
    a = {k: FC.semnatura(k, v) for k, v in FC.CANDIDATI.items()}
    FC2 = importlib.reload(FC)
    b = {k: FC2.semnatura(k, v) for k, v in FC2.CANDIDATI.items()}
    assert a == b and len(set(a.values())) == len(a), (a, b)
    alt = dict(FC2.CANDIDATI["b04_rez"], definitie="altceva")
    assert FC2.semnatura("b04_rez", alt) != a["b04_rez"]
    assert FC2.PREINREG_LA < FC2.PROSPECTIV_DE_LA and FC2.PROSPECTIV_DE_LA % ZI == 0
    assert set(FC2.PREINREGISTRARE["candidati"]) == {"b04_rez", "revenire_inv", "ml"} and "aleator" in FC2.PREINREGISTRARE["control"]
    print(f"  ok: semnături stabile la reîncărcare ({', '.join(f'{k} {v}' for k, v in a.items())}); înregistrat înaintea "
          f"primei zile prospective")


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
        t_end = (acum // H) * H - 6 * H
        df, w, jum = _panou(t_end, 4, piete=24, seed=9)
        x = _eticheta(df, 40 + 100 * df["z"].to_numpy())
        L = _lumanari(list(dict.fromkeys(df["symbol"])), int(df["ts"].min()) - 16 * ZI, t_end, seed=3)
        _scrie(con, x, w, jum, L)
        E = pd.DataFrame(columns=["ts", "symbol", "h", "net_long_pb", "net_short_pb"])
        C.pas(con, E, acum, acum)
        err = con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'eroare_factor_comun'").fetchone()
        assert err is None, err
        rez = json.loads(con.execute("SELECT rezultat FROM factor_comun").fetchone()[0])
        con.close()
        assert rez["versiune"] in ("fc-2", FC.VERSIUNE) and rez["disponibil"], str(rez)[:300]
        sp = rez["selectie_proprie"]
        assert sp["disponibil"] and sp["candidati"]["b04_rez"]["acoperire"] > 0.9, str(sp)[:400]
        assert sp["preinregistrare"]["inregistrat_la"] == FC.PREINREG_LA
        from pariuai import web
        app = web.create_app(types.SimpleNamespace(store=types.SimpleNamespace(path=p)))
        rt = [x for x in app.routes if getattr(x, "path", "") == "/api/factor_comun"]
        body = json.loads(rt[0].endpoint(live=0).body)
        assert body.get("versiune") in ("fc-2", FC.VERSIUNE) and "selectie_proprie" in body and body.get("sursa") == "factor_comun", str(body)[:300]
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print(f"  ok: coordinator.pas scrie rândul fc-2 cu selectie_proprie (B04 din lumânările bazei, acoperire "
          f"{sp['candidati']['b04_rez']['acoperire']}); ruta /api/factor_comun; durata {rez.get('durata_s')} s")


if __name__ == "__main__":
    test_totaluri_pe_tranzactie()
    test_b04_aritmetica_si_fara_viitor()
    test_adevar_cunoscut_selectie_proprie()
    test_fara_informatie()
    test_semnatura_stabila()
    test_intrarea_reala_si_ruta()
    print("test_ai_48: OK (6 verificări)")
