import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 10 — U7: poarta pentru bani reali, statistică, nu calendar (Cosmin, 8.12; protocol C).

- Condițiile statistice: 30 de zile, LCB 95% pe blocuri de 5 zile, aceeași limită valabilă la verificarea zilnică
  (secvență de încredere), DSR cu toate încercările din registru, o creștere și o scădere a pieței trecute cu profit.
- Raportul spune cât mai lipsește: zilele estimate la avantajul de acum (mai repede cu avantaj mare).
- Cerințele protocolului (90 de zile, 620 de tranzacții, MDD < 7%) rămân în poartă.
Pe codul vechi pică: modulul `validare_poarta` nu există, iar `engine._gate_real` nu avea nici verificarea zilnică,
nici perioadele de piață, nici „cât mai lipsește”.
Rulează: python tests/test_lab_10.py"""
import json
import math
import os
import sys
import tempfile
import time
import types
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_lab10_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import validare as V  # noqa: E402
from pariuai import validare_poarta as P  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
T0 = pd.Timestamp("2026-09-01", tz="UTC")


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def baza(nume, r, btc_sapt, tranzactii=0):
    """Contul principal cu randamentele zilnice `r` (plus ziua în curs) și BTC cu mișcarea săptămânală dată."""
    st = Store(os.path.join(TMP, nume))
    e = 10000.0 * np.cumprod(1 + np.asarray(r, float))
    eq = [(int((T0 + pd.Timedelta(days=d, hours=23)).timestamp()), "simulare", float(v)) for d, v in enumerate(e)]
    eq.append((int((T0 + pd.Timedelta(days=len(r), hours=1)).timestamp()), "simulare", float(e[-1])))  # ziua în curs (nu intră în randamente)
    st.executemany("INSERT INTO equity VALUES (?,?,?)", eq)
    px, c = 50000.0, []
    for d in range(-1, len(r) + 1):
        if d >= 0:
            px *= (1 + btc_sapt[(d // 7) % len(btc_sapt)]) ** (1 / 7)
        c.append(("BTC/USD:USD", int((T0 + pd.Timedelta(days=d, hours=23)).timestamp() * 1000), px, px, px, px, 1.0))
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", c)
    st.executemany("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, exit_ts, exit, pnl, reason, mode, why) "
                   "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                   [("X/USD:USD", "long", 1, 1, 0, 1, 1, 1, 1.0, "timp", "simulare", "")] * tranzactii)
    return st


def test_secventa_valabila_la_verificare_zilnica():
    """Pe un cont fără avantaj, verificat în fiecare zi din ziua 30 până la 365: limita fixă de 95% se deschide din
    noroc mult peste 5%, secvența de încredere nu."""
    rng = np.random.default_rng(20261208)
    n, T = 600, 365
    x = rng.normal(0, 0.01, (n, T))
    cs = np.cumsum(x, 1)
    cs2 = np.cumsum(x * x, 1)
    t = np.arange(1, T + 1)
    m = cs / t
    s = np.sqrt(np.maximum(cs2 / t - m * m, 1e-18))
    w = np.array([P.latime_cs(int(k)) for k in t])
    fix = ((m - 1.645 * s / np.sqrt(t)) > 0)[:, 29:].any(1).mean()
    sec = ((m - s * w) > 0)[:, 29:].any(1).mean()
    assert fix > 0.15 and sec <= 0.07, (fix, sec)
    assert P.latime_cs(30) > P.latime_cs(90) > P.latime_cs(365) > 1.645 / math.sqrt(365)
    ok(f"verificată zilnic 30–365 de zile, fără avantaj: limita fixă se deschide din noroc în {fix * 100:.1f}% din "
       f"conturi, secvența de încredere în {sec * 100:.1f}% (≤ 5% ± zgomot)")


def test_perioade_si_ce_lipseste():
    rng = np.random.default_rng(3)
    r = pd.Series(rng.normal(0.004, 0.005, 56), index=[(T0 + pd.Timedelta(days=d)).strftime("%Y-%m-%d") for d in range(56)])
    zi = [(T0 + pd.Timedelta(days=d)).strftime("%Y-%m-%d") for d in range(-1, 56)]
    px = 50000 * np.cumprod([1.0] + [(1 + (0.06 if (d // 7) % 2 == 0 else -0.06)) ** (1 / 7) for d in range(56)])
    btc = pd.Series(px, index=zi)
    per = P.perioade_piata(r, btc)
    assert len(per) == 8 and [p["tip"] for p in per[:2]] == ["creștere", "scădere"], per
    v = P.evalueaza(r, btc, 80, reps=2000)
    assert v["trecut"] and all(c["ok"] for c in v["conditii"]), v["conditii"]
    # același cont, dar pe scăderi pierde: P5 nu trece
    r2 = r.copy()
    for p in per:
        if p["tip"] == "scădere":
            r2.loc[p["de_la"]:p["pana_la"]] = -0.002
    v2 = P.evalueaza(r2, btc, 80, reps=2000)
    p5 = next(c for c in v2["conditii"] if c["cod"] == "P5")
    assert not v2["trecut"] and not p5["ok"], p5
    # piață doar în creștere: nicio perioadă de scădere
    v3 = P.evalueaza(r, pd.Series(50000 * 1.01 ** np.arange(57), index=zi), 80, reps=2000)
    assert not v3["trecut"] and "creștere și una de scădere" in v3["cat_mai_lipseste"], v3["cat_mai_lipseste"]
    ok(f"perioadele de piață (7 zile, BTC ±2%): {sum(p['tip'] == 'creștere' for p in per)} creșteri și "
       f"{sum(p['tip'] == 'scădere' for p in per)} scăderi; trece doar dacă le trece pe amândouă cu profit")
    # cât mai lipsește: avantaj mare → mai repede; avantaj ≤ 0 → niciodată
    est = {}
    for mu in (0.002, 0.004, 0.008):
        x = pd.Series(np.random.default_rng(5).normal(0, 0.01, 20) - np.random.default_rng(5).normal(0, 0.01, 20).mean() + mu,
                      index=r.index[:20])
        est[mu] = P.evalueaza(x, btc, 80, reps=2000)["zile_estimate_deschidere"]
    assert None not in est.values() and est[0.008] < est[0.004] < est[0.002], est
    z = P.evalueaza(r * 0 - 0.001, btc, 80, reps=2000)
    assert z["zile_estimate_deschidere"] is None and "nu se deschide" in z["cat_mai_lipseste"]
    assert all("nu se deschide" in c["valoare"] for c in z["conditii"] if c["cod"] in ("P2", "P3", "P4")), z["conditii"]
    ok(f"cât mai lipsește (deviația 1%/zi): la +0,2%/zi ziua {est[0.002]}, la +0,4%/zi ziua {est[0.004]}, la +0,8%/zi "
       f"ziua {est[0.008]}; la −0,1%/zi „nu se deschide la avantajul de acum”")


def test_randamente_fara_ziua_in_curs():
    eq = pd.DataFrame({"ts": [int((T0 + pd.Timedelta(days=d, hours=h)).timestamp()) for d in range(3) for h in (1, 23)],
                       "equity": [9990, 10100, 10100, 10201, 10201, 5000]})
    r = P.randamente_cont(eq)
    assert list(r.index) == ["2026-09-01", "2026-09-02"] and abs(r.iloc[0] - 0.01) < 1e-12 and abs(r.iloc[1] - 0.01) < 1e-12, r
    ok("randamentele zilnice: închiderea fiecărei zile UTC încheiate, prima zi față de capitalul de pornire, fără ziua în curs")


def test_poarta_in_aplicatie():
    from pariuai.engine import Engine
    rng = np.random.default_rng(11)
    bun = rng.normal(0.004, 0.004, 100)
    # 100 de zile cu avantaj clar, 700 de tranzacții, piața a trecut prin creșteri și scăderi
    st = baza("bun.db", bun, [0.06, -0.06], 700)
    eng = types.SimpleNamespace(store=st, s={"capital_simulare": 10000.0})
    t = time.time()
    g = Engine._gate_real(eng)
    dur = time.time() - t
    cer = [c["cerinta"] for c in g["verificari"]]
    assert g["trecut"], g["verificari"]
    assert any("90 de zile" in c for c in cer) and any("620" in c for c in cer) and any("7%" in c for c in cer), cer
    assert any("verificarea zilnică" in c for c in cer) and any("creștere și una de scădere" in c for c in cer), cer
    assert g["statistica"]["n_incercari"] == len(V.INCERCARI_ISTORICE) and g["cat_mai_lipseste"]
    json.dumps(g, ensure_ascii=False, allow_nan=False)
    ok(f"poarta din aplicație: 100 de zile cu avantaj, 700 de tranzacții, creșteri și scăderi trecute → deschisă "
       f"({len(cer)} verificări, {dur:.2f} s)")
    # același avantaj, 40 de zile: statistica U7 e îndeplinită, dar protocolul (90 de zile, 620) ține poarta închisă
    st2 = baza("scurt.db", bun[:40], [0.06, -0.06], 300)
    g2 = Engine._gate_real(types.SimpleNamespace(store=st2, s={"capital_simulare": 10000.0}))
    assert g2["statistica"]["trecut"] and not g2["trecut"], g2["verificari"]
    rate = [c["cerinta"] for c in g2["verificari"] if not c["ok"]]
    assert len(rate) == 2 and all("protocol" in c for c in rate), rate
    # fără avantaj: închisă, cu motivul
    st3 = baza("zero.db", rng.normal(-0.0005, 0.006, 60), [0.06, -0.06], 300)
    g3 = Engine._gate_real(types.SimpleNamespace(store=st3, s={"capital_simulare": 10000.0}))
    assert not g3["trecut"] and "nu se deschide" in g3["cat_mai_lipseste"], g3["cat_mai_lipseste"]
    ok("protocolul rămâne: la 40 de zile statistica U7 trece, dar 90 de zile și 620 de tranzacții țin poarta închisă; "
       "fără avantaj, poarta spune de ce nu se deschide")


def test_raportul_laboratorului_pe_brat():
    from pariuai.laborator import Laborator
    st = Store(os.path.join(TMP, "lab.db"))
    lab = Laborator(st)
    lab.file = lab.file.with_name("lab10.json")
    rng = np.random.default_rng(2)
    z = [(T0 + pd.Timedelta(days=d)).strftime("%Y-%m-%d") for d in range(12)]
    rows = []
    for sid, mu in (("idee_buna", 0.004), ("idee_slaba", -0.002)):
        lab._insert(sid, f"Idee {sid}", {"prag": 0.30}, "idee")
        e = 10000.0 * np.cumprod(1 + rng.normal(mu, 0.004, 12))
        rows += [(sid, d, float(v)) for d, v in zip(z, e)]
    st.executemany("INSERT OR REPLACE INTO lab_capital VALUES (?,?,?)", rows)
    rap = V.raport(st, reps=2000)
    pb, ps = rap["brate"]["idee_buna"]["poarta"], rap["brate"]["idee_slaba"]["poarta"]
    assert not pb["trecut"] and "P1" in pb["lipsesc"] and pb["zile_estimate_deschidere"] is not None, pb
    assert ps["zile_estimate_deschidere"] is None, ps
    json.dumps(rap, ensure_ascii=False)
    ok(f"raportul orar al laboratorului, pe braț: ce lipsește din poartă și în câte zile s-ar deschide "
       f"(idee bună: ziua {pb['zile_estimate_deschidere']}; idee slabă: niciodată)")


def test_limitele_lui_cosmin_in_poarta():
    """9.12: Cosmin a scos limitele de pierdere pe demo (100% / 100%). Poarta pentru bani reali le cere repuse
    (3% / 10%); poarta doar citește setările, nu le schimbă."""
    from pariuai.engine import Engine
    rng = np.random.default_rng(11)
    st = baza("limite.db", rng.normal(0.004, 0.004, 100), [0.06, -0.06], 700)
    s_demo = {"capital_simulare": 10000.0, "stop_zilnic_pct": 100.0, "stop_total_pct": 100.0}
    g = Engine._gate_real(types.SimpleNamespace(store=st, s=dict(s_demo)))
    rate = [c for c in g["verificari"] if not c["ok"]]
    assert not g["trecut"] and len(rate) == 1 and "Limitele de pierdere" in rate[0]["cerinta"], rate
    assert "100% / 100%" in rate[0]["valoare"], rate
    s_real = dict(s_demo, stop_zilnic_pct=3.0, stop_total_pct=10.0)
    g2 = Engine._gate_real(types.SimpleNamespace(store=st, s=s_real))
    assert g2["trecut"], [c for c in g2["verificari"] if not c["ok"]]
    assert s_demo["stop_zilnic_pct"] == 100.0  # nicio setare schimbată
    ok("poarta pentru bani reali: cu limitele scoase pe demo (100% / 100%) rămâne închisă și spune de ce; "
       "cu 3% / 10% se deschide")


if __name__ == "__main__":
    t = time.time()
    test_secventa_valabila_la_verificare_zilnica()
    test_perioade_si_ce_lipseste()
    test_randamente_fara_ziua_in_curs()
    test_poarta_in_aplicatie()
    test_raportul_laboratorului_pe_brat()
    test_limitele_lui_cosmin_in_poarta()
    print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI [LAB] 10 AU TRECUT ({time.time() - t:.0f}s)")
