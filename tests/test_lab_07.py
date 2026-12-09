import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 07 — registrul tuturor încercărilor și regula nouă de promovare (protocol C, „Validarea statistică” și
„Deflated Sharpe”).

- Registrul `lab_incercari`: încercările de dinainte (jurnalele LAB și AI) și fiecare braț live intră în N pentru DSR.
- Bootstrap staționar (bloc mediu 5 zile), LCB 95% al câștigului zilnic (bootstrap și HAC), PSR/DSR, Hansen SPA, Holm,
  PBO prin CSCV (8 blocuri, 70 de combinații).
- Promovarea: la 30 de zile doar triere (t ≥ 2,5); promovează numai cu Holm sau SPA, LCB 95% zilnic > 0 și DSR ≥ 0,95
  cu toate încercările. O strategie cu adevărat bună se promovează în continuare.
Pe codul vechi pică: modulul `validare` nu există, iar o strategie care pierde bani dar pierde mai puțin decât producția
(t ≥ 2,5) era promovată.
Rulează: python tests/test_lab_07.py"""
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_lab07_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import config  # noqa: E402
from pariuai import validare as V  # noqa: E402
from pariuai.laborator import Laborator  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def zile(n, start="2026-09-01"):
    return [(pd.Timestamp(start) + pd.Timedelta(days=d)).strftime("%Y-%m-%d") for d in range(n)]


def lab_cu(nume_db, serii: dict, tranzactii: int = 150):
    """Un laborator cu capitalul zilnic dat (strategie → randamente zilnice); variantele sunt „idei”."""
    st = Store(os.path.join(TMP, nume_db))
    lab = Laborator(st)
    lab.file = lab.file.with_name(nume_db + ".json")
    rows, z = [], None
    for sid, r in serii.items():
        if sid != "productie":
            lab._insert(sid, f"Idee {sid}", {"prag": 0.30}, "idee")
            st.executemany("INSERT INTO lab_tranzactii VALUES (?,?,?,?,?,?,?,?)",
                           [(sid, "X", 1, 0, 1, 0.0, 0.0, "timp")] * tranzactii)
        e = 10000.0 * np.cumprod(1 + np.asarray(r, float))
        z = zile(len(r))
        rows += [(sid, d, float(v)) for d, v in zip(z, e)]
    st.executemany("INSERT OR REPLACE INTO lab_capital VALUES (?,?,?)", rows)
    return st, lab


def test_bootstrap_si_limite():
    idx = V.indici_stationari(200, 4000, 5, np.random.default_rng(1))
    assert idx.shape == (4000, 200) and idx.min() >= 0 and idx.max() < 200
    salturi = (np.diff(idx, axis=1) != 1) & ~((idx[:, :-1] == 199) & (idx[:, 1:] == 0))
    lung = 199 / salturi.sum(axis=1).mean()
    assert 4.3 < lung < 5.8, lung
    ok(f"bootstrap staționar: blocuri contigue (circular) cu lungimea medie {lung:.2f} zile (ținta 5)")
    rng = np.random.default_rng(7)
    x = rng.normal(0.002, 0.01, 120)
    m, T = x.mean(), len(x)
    u = x - m
    om = u @ u / T + sum(2 * (1 - k / 6) * (u[k:] @ u[:-k]) / T for k in range(1, 6))
    assert abs(V.lcb_hac(x, 5) - (m - 1.645 * math.sqrt(om / T))) < 1e-12
    lb = V.lcb_bootstrap(x, 5, 10_000)
    assert lb < m and abs(lb - V.lcb_hac(x, 5)) < 0.0015, (lb, V.lcb_hac(x, 5))
    ok(f"LCB 95% zilnic: HAC (Bartlett, L = 5) exact după formulă; bootstrap {lb * 100:.3f}% ≈ HAC "
       f"{V.lcb_hac(x, 5) * 100:.3f}% (media {m * 100:.3f}%)")


def test_dsr():
    assert V.sr_prag(1, 0.1) == 0.0
    assert V.sr_prag(10, 0.1) < V.sr_prag(73, 0.1) < V.sr_prag(500, 0.1)
    assert abs(V.sr_prag(73, 0.1) - 0.1 * ((1 - V.EULER) * 2.2058 + V.EULER * 2.5731)) < 1e-3, V.sr_prag(73, 0.1)
    rng = np.random.default_rng(3)
    x = rng.normal(0.003, 0.01, 90)  # Sharpe zilnic ~0,3
    p1, d73 = V.psr(x, 0.0), V.dsr(x, 73, 0.1)["dsr"]
    assert p1 > 0.95 and d73 < p1, (p1, d73)
    assert V.dsr(x, 73, None)["s_trials_sursa"] == "1/√T"
    ok(f"DSR: SR* crește cu numărul de încercări; aceeași serie are PSR {p1:.3f} cu o încercare și DSR {d73:.3f} cu 73")


def test_spa_holm_pbo():
    rng = np.random.default_rng(11)
    T = 90
    D = pd.DataFrame(rng.normal(0, 0.004, (T, 10)), columns=[f"n{k}" for k in range(10)])
    D["bun"] = rng.normal(0.003, 0.004, T)
    r = V.spa_holm(D, reps=4000)
    assert r["holm_trece"]["bun"] and r["spa_p"] <= 0.05 and r["cel_mai_bun"] == "bun", r
    assert sum(r["holm_trece"][f"n{k}"] for k in range(10)) == 0, r["holm_p"]
    nul = V.spa_holm(D.drop(columns=["bun"]), reps=4000)
    assert nul["spa_p"] > 0.05 and not any(nul["holm_trece"].values()), nul
    assert all(nul["holm_p"][c] >= nul["p"][c] for c in nul["p"])
    ok(f"Holm și SPA: varianta cu avantaj trece (Holm p {r['holm_p']['bun']:.4f}, SPA p {r['spa_p']:.4f}); "
       f"10 variante fără avantaj nu trec (SPA p {nul['spa_p']:.3f})")
    zgomot = pd.DataFrame(rng.normal(0, 0.01, (96, 12)))
    pz = V.pbo_cscv(zgomot)
    clar = zgomot.copy()
    clar[0] = clar[0] + 0.02
    pc = V.pbo_cscv(clar)
    assert pz["combinatii"] == 70 and 0.15 < pz["pbo"] < 0.85, pz
    assert pc["pbo"] < 0.1, pc
    assert V.pbo_cscv(zgomot.head(10))["pbo"] is None
    ok(f"PBO (CSCV, 8 blocuri, 70 de jumătăți): {pz['pbo']} pe zgomot, {pc['pbo']} cu o variantă clar mai bună; "
       "sub 16 zile: „insuficient”")


def test_registrul():
    st = Store(os.path.join(TMP, "reg.db"))
    lab = Laborator(st)
    lab.file = lab.file.with_name("reg.json")
    n0 = V.n_incercari(st)
    assert n0 == len(V.INCERCARI_ISTORICE) >= 50, n0
    V.asigura_registru(st)
    assert V.n_incercari(st) == n0
    verdicte = {r[0] for r in st.query("SELECT verdict FROM lab_incercari")}
    assert {"slabă", "respinsă: taie o tranzacție"} <= verdicte
    lab.ensure_experiments(config.load())
    ids = [r[0] for r in st.query("SELECT id FROM lab_strategii")]
    st.executemany("INSERT OR REPLACE INTO lab_capital VALUES (?,?,?)", [(i, "2026-12-08", 10000.0) for i in ids])
    lab._insert("s_nou", "Idee fără nicio zi", {"prag": 0.30}, "idee")  # fără rezultat încă: nu e încercare
    rap = lab.validare_raport()
    n_live = len(ids)
    assert rap["n_incercari"] == n0 + n_live and rap["pe_culoar"]["LAB"] >= 40 and rap["pe_culoar"]["AI"] >= 10, rap
    assert st.query("SELECT COUNT(*) FROM lab_incercari WHERE id='live:exp_d2_aleator'")[0][0] == 1
    assert st.query("SELECT COUNT(*) FROM lab_incercari WHERE id='live:s_nou'")[0][0] == 0
    V.inregistreaza(st, "lab07_test", "LAB", "D2", "o încercare nouă", "test", "pb/zi", -3.0, 10, "slabă")
    assert V.n_incercari(st) == n0 + n_live + 1
    ok(f"registrul încercărilor: {n0} de dinainte (inclusiv cele slabe și respinse) + {n_live} brațe live cu rezultat = "
       f"{rap['n_incercari']}; idempotent; o încercare nouă crește N")


def test_promovarea():
    rng = np.random.default_rng(5)
    T = 40
    rp = rng.normal(-0.005, 0.004, T)  # producția pierde 0,5%/zi
    # 1) „pierde mai puțin”: bate producția clar (t ≥ 2,5), dar pierde bani → vechea regulă o promova, cea nouă nu
    st, lab = lab_cu("prom_a.db", {"productie": rp, "sa": rp + 0.003 + rng.normal(0, 0.001, T)})
    cand = lab.promotion_candidate()
    assert cand is None, cand
    tri = lab._triere
    assert len(tri) == 1 and tri[0]["id"] == "sa" and tri[0]["t"] >= 2.5 and not tri[0]["trece"], tri
    assert any("limita inferioară" in m for m in tri[0]["motive"]), tri
    assert tri[0]["holm_p"] <= 0.05, tri  # bate producția sigur; dar nu câștigă bani
    ok(f"o strategie care doar pierde mai puțin decât producția (t = {tri[0]['t']}, Holm p {tri[0]['holm_p']}) "
       f"trece trierea, dar nu e promovată: LCB 95% zilnic {tri[0]['lcb95_zi_pct']}% ≤ 0")
    # 2) norocul celei mai bune din multe variante: 12 variante fără avantaj; regula nouă nu promovează niciuna
    rp2 = rng.normal(0.0, 0.006, 45)
    c = rng.normal(0, 1, 45)
    serii = {"productie": rp2}
    for k in range(12):
        serii[f"z{k}"] = rp2 + 0.003 * (0.7 * c + 0.71 * rng.normal(0, 1, 45))
    serii["z0"] = serii["z0"] + np.where(np.arange(45) % 2 == 0, 0.0016, 0.0)  # noroc construit: t mare pe 45 de zile
    st2, lab2 = lab_cu("prom_b.db", serii)
    vechi_t = max(x["t"] for x in lab2._triere) if lab2.promotion_candidate() is None and lab2._triere else None
    assert lab2.promotion_candidate() is None
    ok(f"din 12 variante fără avantaj real, una cu noroc (t = {vechi_t}) nu mai e promovată "
       "(Holm pe toată familia, LCB și DSR cu toate încercările)")
    # 3) nu oprește promovarea: o strategie cu adevărat bună (câștigă bani, bate producția) e promovată
    rp3 = rng.normal(0.0, 0.004, 40)
    st3, lab3 = lab_cu("prom_c.db", {"productie": rp3, "sb": rp3 + 0.006 + rng.normal(0, 0.001, 40)})
    cand = lab3.promotion_candidate()
    assert cand and cand["id"] == "sb" and cand["validare"]["trece"], (cand, lab3._triere)
    v = cand["validare"]
    assert v["dsr"] >= 0.95 and v["lcb95_zi_pct"] > 0 and v["lcb95_hac_zi_pct"] > 0 and v["holm_p"] <= 0.05
    assert v["n_incercari"] >= len(V.INCERCARI_ISTORICE) and 0 <= v["p_sharpe_maxim"] <= 0.05, v
    s = config.load()
    ch = lab3.promote(cand, s)
    assert ch == {"prag_semnal": 0.30}, ch
    ok(f"o strategie cu adevărat bună e promovată în continuare: Holm p {v['holm_p']}, LCB 95% {v['lcb95_zi_pct']}%/zi, "
       f"DSR {v['dsr']} cu {v['n_incercari']} încercări; doar pragul se schimbă")


def test_raport_pe_brat():
    rng = np.random.default_rng(9)
    serii = {"productie": rng.normal(0, 0.005, 12)}
    for k in range(6):
        serii[f"r{k}"] = rng.normal(0.001 * k, 0.005, 12)
    st, lab = lab_cu("rap.db", serii)
    t0 = time.time()
    rap = lab.validare_raport()
    dur = time.time() - t0
    b = rap["brate"]["r5"]
    assert b["zile"] == 12 and b["lcb95_zi_pct"] < b["medie_zi_pct"] and b["dsr"] is not None, b
    rk = {r["id"]: r for r in lab.ranking({})}
    assert rk["r5"]["validare"] == b and "triere" in rap and rap["pbo"]["pbo"] is None
    assert lab.validare_raport() is not None and lab._valid[0] == lab.last_bar
    json.dumps(rap, ensure_ascii=False)
    assert dur < 5, dur
    ok(f"raportul orar: pe braț LCB 95% (bootstrap și HAC), Sharpe zilnic și DSR; în clasament; calculat o dată pe bară "
       f"({dur:.2f} s)")


if __name__ == "__main__":
    t = time.time()
    test_bootstrap_si_limite()
    test_dsr()
    test_spa_holm_pbo()
    test_registrul()
    test_promovarea()
    test_raport_pe_brat()
    print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI [LAB] 07 AU TRECUT ({time.time() - t:.0f}s)")
