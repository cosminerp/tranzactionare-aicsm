import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[AI] Rularea 51 — `pariuai/factor_comun.py` fc-3: DE CE selecția ansamblului pierde față de un rang aleator.

1. Măștile `alegere_neutru` / `alegere_top` aleg EXACT piețele din `net_neutru_bare` / `net_bare` (egalități, mască, bare
   cu puține piețe): sumele netului și numărul de tranzacții identice pe fiecare bară.
2. Adevăr cunoscut „costul”: ansamblul alege extremele, iar extremele sunt piețele scumpe (spread mare); mișcarea nu are
   nicio legătură cu semnalul. `cost_selectie` trebuie să dea costul coșului neutru = calculul de mână, net = brut − cost,
   și diferența aleator − ansamblu = partea din cost + partea din brut EXACT, cu partea din cost aproape toată diferența.
3. Adevăr cunoscut „selecția ieftină” (familia preînregistrată fc-3-cost): în lumea de la 2, `ans_ieftin` și
   `revenire_inv_ieftin` bat selecția de azi pe ≥ 14 zile prospective (Holm), iar față de controlul `aleator_ieftin`
   diferența e ~0 (semnalul nu adaugă nimic peste filtru); la spread constant și fără informație nu trece nimic.
4. Semnăturile: cele fc-2 rămân EXACT cele de pe stație (e72fa9f9a9df, cd11ef88cbad, c883536f913d, c426064d753d); cele
   fc-3-cost sunt stabile la reîncărcare; înregistrarea fc-3-cost e înaintea primei zile prospective.
5. Intrarea reală: `coordinator.pas` scrie rândul fc-3 cu `cost_selectie` și `selectie_ieftina`, fără eroare; ruta.
Pe codul vechi (fc-2) `cost_selectie`, `selectie_ieftina`, `alegere_neutru` lipsesc."""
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
BTC = "PF_XBTUSD"
FIX = 16.0                                   # comision 2 × 5 pb + alunecare 2 × 3 pb (ca laboratorul)


def _lume(t_end: int, zile: int, piete: int = 40, seed: int = 5, cost_variabil: bool = True, informativ: bool = False):
    """Panou sintetic: ansamblul = nivel „scade” + abaterea z; spreadul crește cu |z| (extremele sunt scumpe) dacă
    cost_variabil, altfel constant; brutul e zgomot (plus, dacă informativ, o parte care urmează z)."""
    rng = np.random.default_rng(seed)
    bare = np.arange(t_end - zile * ZI, t_end, H)
    nb = len(bare)
    sym = [BTC] + [f"S{i:02d}/USD:USD" for i in range(piete - 1)]
    n = nb * piete
    z = rng.normal(size=(nb, piete))
    z = z - z.mean(axis=1, keepdims=True)
    az = np.abs(z)
    rk = az.argsort(axis=1).argsort(axis=1) / (piete - 1)       # rangul lui |z| în bară
    sp = (0.0004 + 0.0090 * rk ** 2) if cost_variabil else np.full_like(z, 0.002)
    brut = 60 * rng.normal(size=(nb, piete)) + (80 * z if informativ else 0.0)
    cost = FIX + sp * 1e4                                       # jumătate de spread la intrare + jumătate la ieșire ≈ sp
    df = pd.DataFrame({"ts": np.repeat(bare, piete), "symbol": np.tile(sym, nb), "z": z.ravel(), "sp0": sp.ravel(),
                       "brut_pb": brut.ravel(), "net_long_pb": (brut - cost).ravel(), "net_short_pb": (-brut - cost).ravel()})
    df["ansamblu"] = np.clip(-0.4 + 0.3 * np.tanh(df["z"]), -1, 1)
    df["revenire"] = np.clip(-0.3 - 0.2 * np.tanh(df["z"] + rng.normal(size=n)), -1, 1)
    for v in ("trend", "relatii", "maestri", "ml"):
        df[v] = np.clip(-0.4 + 0.2 * np.tanh(df["z"] + rng.normal(size=n)), -1, 1)
    df["istoric"] = 0.0
    return df


def _scrie(con, df):
    from pariuai import experiment_scenarii as XS
    from pariuai import brain as B
    con.execute(XS.SCHEMA_SCENARII)
    con.execute(XS.SCHEMA_DECIZIE)
    con.execute(B.TABEL_PONDERI)
    con.execute("CREATE TABLE IF NOT EXISTS candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, "
                "PRIMARY KEY (symbol, ts))")
    con.executemany("INSERT OR IGNORE INTO lab_scenarii_decizie (ts, symbol, ansamblu, trend, revenire, relatii, maestri, ml, "
                    "istoric, exec_latura, exec_invatare) VALUES (?,?,?,?,?,?,?,?,?,0,0)",
                    [(int(r.ts), r.symbol, float(r.ansamblu), float(r.trend), float(r.revenire), float(r.relatii),
                      float(r.maestri), float(r.ml), float(r.istoric)) for r in df.itertuples(index=False)])
    con.executemany("INSERT OR IGNORE INTO lab_scenarii (ts, symbol, h, sp0, sp1, fund_pb, brut_pb, net_long_pb, net_short_pb) "
                    "VALUES (?,?,6,?,?,0,?,?,?)",
                    [(int(r.ts), r.symbol, float(r.sp0), float(r.sp0), float(r.brut_pb), float(r.net_long_pb),
                      float(r.net_short_pb)) for r in df.itertuples(index=False)])
    con.commit()


def _calc(df, acum):
    from pariuai import factor_comun as FC
    d = tempfile.mkdtemp()
    try:
        con = sqlite3.connect(os.path.join(d, "x.db"))
        _scrie(con, df)
        out = FC.calculeaza(con, acum)
        con.close()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return out


def test_mastile_aleg_aceleasi_piete():
    from pariuai import factor_comun as FC
    rng = np.random.default_rng(7)
    t = 1_800_000_000_000 - (1_800_000_000_000 % ZI)
    rows = []
    for b in range(30):
        npi = 3 if b % 7 == 0 else 25                          # bare cu puține piețe
        for i in range(npi):
            rows.append((t + b * H, f"S{i:02d}", float(rng.uniform(0.0001, 0.009)), float(rng.normal()),
                         float(rng.normal() * 50), float(rng.normal() * 50)))
    D = pd.DataFrame(rows, columns=["ts", "symbol", "sp0", "brut_pb", "net_long_pb", "net_short_pb"])
    P = FC.Panou(D)
    s = np.round(rng.normal(size=len(D)), 1)                   # egalități
    s[::5] = 0.0
    masca = rng.uniform(size=P.valid.shape) > 0.3
    k = np.array([int(x) for x in rng.integers(0, 6, size=len(P.bare))])
    for kk, m in ((None, None), (k, None), (k, masca)):
        tot, cnt = P.net_neutru_bare(s, kk, m)
        ML, MS = P.alegere_neutru(s, kk, m)
        t2 = np.where(ML, P.NL, 0).sum(axis=1) + np.where(MS, P.NS, 0).sum(axis=1)
        assert np.allclose(tot, t2) and np.array_equal(cnt, (ML | MS).sum(axis=1)), (tot[:5], t2[:5])
        assert not (ML & MS).any()
    for kk in (None, k):
        tot, cnt = P.net_bare(s, kk)
        ML, MS = P.alegere_top(s, kk)
        t2 = np.where(ML, P.NL, 0).sum(axis=1) + np.where(MS, P.NS, 0).sum(axis=1)
        assert np.allclose(tot, t2) and np.array_equal(cnt, (ML | MS).sum(axis=1)), (tot[:5], t2[:5], cnt[:5])
    print("  ok: alegere_neutru / alegere_top = exact piețele din net_neutru_bare / net_bare (egalități, mască, k pe bară, "
          "bare cu 3 piețe)")


def test_adevar_cunoscut_costul():
    from pariuai import factor_comun as FC
    t_end = (int(time.time() * 1000) // ZI) * ZI
    df = _lume(t_end, 8, seed=5)
    out = _calc(df, t_end + 10 * H)
    cs = out["cost_selectie"]
    assert cs["disponibil"] and cs["zile"] >= 6, cs
    an, al = cs["cosuri"]["ansamblu_neutru"], cs["cosuri"]["aleator_neutru"]
    # de mână: coșul neutru al ansamblului = 2 LONG cu abaterea cea mai mare + 2 SHORT cu cea mai mică, pe fiecare bară
    x = df.copy()
    x["e"] = x["ansamblu"] - x.groupby("ts")["ansamblu"].transform("mean")
    lo = x.sort_values(["ts", "e"], ascending=[True, False]).groupby("ts").head(2)
    sh = x.sort_values(["ts", "e"], ascending=[True, True]).groupby("ts").head(2)
    cost_mana = float(np.r_[lo["brut_pb"] - lo["net_long_pb"], -sh["brut_pb"] - sh["net_short_pb"]].mean())
    zile = sorted({int(t // ZI) for t in df["ts"]})
    assert an["tranzactii"] == 4 * 24 * len(zile), (an["tranzactii"], len(zile))
    assert abs(an["cost_pb"] - round(cost_mana, 2)) < 0.02, (an["cost_pb"], cost_mana)
    for c in cs["cosuri"].values():
        assert abs(c["net_pb"] - (c["brut_in_sens_pb"] - c["cost_pb"])) < 0.02, c
    d = cs["aleator_minus_ansamblu"]
    assert abs(d["net_pb"] - (d["din_cost_pb"] + d["din_brut_pb"])) < 0.03, d
    assert d["din_cost_pb"] > 40 and d["pe_zi"]["cost_ic95"][0] > 0, d
    assert abs(d["din_brut_pb"]) < 0.35 * d["din_cost_pb"], d
    assert an["rang_spread"] > 0.9 and abs(al["rang_spread"] - 0.5) < 0.1, (an["rang_spread"], al["rang_spread"])
    assert an["net_pb"] == out["examen_selectie"]["net_neutru_pb"], (an["net_pb"], out["examen_selectie"]["net_neutru_pb"])
    assert cs["cosuri"]["actual"]["net_pb"] == out["examen_selectie"]["net_actual_pb"]
    print(f"  ok: adevăr cunoscut „costul” — ansamblul neutru {an['net_pb']} pb față de aleator {al['net_pb']} pb: diferența "
          f"{d['net_pb']} = {d['din_cost_pb']} din cost (= de mână {cost_mana:.2f} față de {al['cost_pb']}) + "
          f"{d['din_brut_pb']} din brut; rangul spreadului {an['rang_spread']} față de {al['rang_spread']}")


def test_adevar_cunoscut_selectie_ieftina():
    from pariuai import factor_comun as FC
    t_end = FC.PROSPECTIV_DE_LA + 15 * ZI
    out = _calc(_lume(t_end, 18, seed=11), t_end + 10 * H)
    si = out["selectie_ieftina"]
    assert si["disponibil"] and si["zile_prospective"] >= FC.MIN_ZILE_EXAMEN and si["zile_reluare"] >= 2, si
    for c in ("ans_ieftin", "revenire_inv_ieftin"):
        r = si["candidati"][c]
        pr = r["prospectiv"]
        assert r["verdict"].startswith("trece"), (c, r["verdict"], pr)
        assert pr["delta_zi_medie_pb"] > 30 and pr["p_unilateral"] < 0.01 and pr["tranzactii"] > 0, pr
        assert abs(pr["delta_fata_de_control_pb"]) < 0.3 * pr["delta_zi_medie_pb"], pr
        assert 0.45 <= r["acoperire_ieftin"] <= 0.55, r["acoperire_ieftin"]
        assert r["reluare"]["zile"] == si["zile_reluare"], r["reluare"]
    al = si["candidati"]["aleator_ieftin"]
    assert al["control"] and al["verdict"].startswith("control"), al
    # la spread constant și fără informație nu trece nimic
    out2 = _calc(_lume(t_end, 18, seed=12, cost_variabil=False), t_end + 10 * H)
    for c, r in out2["selectie_ieftina"]["candidati"].items():
        assert not r["verdict"].startswith("trece"), (c, r["verdict"], r["prospectiv"])
    pr = si["candidati"]["ans_ieftin"]["prospectiv"]
    print(f"  ok: adevăr cunoscut „selecția ieftină” — ans_ieftin {pr['net_candidat_pb']} față de reperul de azi "
          f"{pr['net_reper_pb']} pb pe {pr['zile']} zile prospective (Δ {pr['delta_zi_medie_pb']} {pr['ic95_delta']}, p "
          f"{pr['p_unilateral']}) → trece (Holm); față de controlul ieftin Δ {pr['delta_fata_de_control_pb']}; la spread "
          f"constant nu trece nimic")


def test_semnaturi():
    from pariuai import factor_comun as FC
    vechi = {k: FC.semnatura(k, v) for k, v in {**FC.CANDIDATI, **FC.CONTROL}.items()}
    assert vechi == {"b04_rez": "e72fa9f9a9df", "revenire_inv": "cd11ef88cbad", "ml": "c883536f913d",
                     "aleator": "c426064d753d"}, vechi
    a = {k: FC.semnatura_cost(k, v) for k, v in {**FC.CANDIDATI_COST, **FC.CONTROL_COST}.items()}
    FC2 = importlib.reload(FC)
    b = {k: FC2.semnatura_cost(k, v) for k, v in {**FC2.CANDIDATI_COST, **FC2.CONTROL_COST}.items()}
    assert a == b and len(set(a.values())) == len(a) and not set(a.values()) & set(vechi.values()), (a, b)
    assert FC2.PREINREG_LA < FC2.PREINREG_COST_LA < FC2.PROSPECTIV_DE_LA
    assert set(FC2.PREINREGISTRARE_COST["candidati"]) == {"ans_ieftin", "revenire_inv_ieftin"}
    print(f"  ok: semnăturile fc-2 neschimbate (= stația); fc-3-cost stabile ({', '.join(f'{k} {v}' for k, v in a.items())}), "
          f"înregistrate înaintea primei zile prospective")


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
        _scrie(con, _lume(t_end, 4, piete=24, seed=3))
        E = pd.DataFrame(columns=["ts", "symbol", "h", "net_long_pb", "net_short_pb"])
        C.pas(con, E, acum, acum)
        err = con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'eroare_factor_comun'").fetchone()
        assert err is None, err
        rez = json.loads(con.execute("SELECT rezultat FROM factor_comun").fetchone()[0])
        con.close()
        assert rez["versiune"] == FC.VERSIUNE == "fc-3" and rez["disponibil"], str(rez)[:300]
        assert rez["cost_selectie"]["disponibil"] and "aleator_minus_ansamblu" in rez["cost_selectie"], rez["cost_selectie"]
        si = rez["selectie_ieftina"]
        assert si["disponibil"] and si["preinregistrare"]["inregistrat_la"] == FC.PREINREG_COST_LA, str(si)[:300]
        assert rez["selectie_proprie"]["disponibil"], str(rez["selectie_proprie"])[:300]
        from pariuai import web
        app = web.create_app(types.SimpleNamespace(store=types.SimpleNamespace(path=p)))
        rt = [x for x in app.routes if getattr(x, "path", "") == "/api/factor_comun"]
        body = json.loads(rt[0].endpoint(live=0).body)
        assert body.get("versiune") == "fc-3" and "cost_selectie" in body and "selectie_ieftina" in body, str(body)[:300]
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print(f"  ok: coordinator.pas scrie rândul fc-3 cu cost_selectie + selectie_ieftina; ruta /api/factor_comun; durata "
          f"{rez.get('durata_s')} s")


if __name__ == "__main__":
    teste = [test_mastile_aleg_aceleasi_piete, test_adevar_cunoscut_costul, test_adevar_cunoscut_selectie_ieftina,
             test_semnaturi, test_intrarea_reala_si_ruta]
    for t in teste:
        t()
    print(f"test_ai_49: OK ({len(teste)} verificări)")
