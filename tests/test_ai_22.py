import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[AI] 22 — R8 (Cosmin, 9.12): ponderea unei voci ține de context, nu doar de ultimele zile.
Precizia relativă a fiecărei voci (abaterea ei de la media barei față de abaterea pieței de la mediana barei) se ține
pe context (regim, BTC 24 h, volatilitate, știre, clasă, oră), cu contracție spre media vocii când exemplele sunt puține,
și se reverifică la fiecare bară, doar din rezultatele cunoscute atunci. Contextul dă doar ORDINEA piețelor (valorile
semnalului rămân), ca umbră verificată după 6 h; intră în decizie numai când poarta o arată mai bună pe date nevăzute.
Reluarea barei rămâne exactă.
Rulează: python tests/test_ai_22.py"""
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_ai22_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import brain as B  # noqa: E402

PASSED = []
BAR = 3_600_000
H = 6
T0 = 1_790_000_000_000 // (24 * BAR) * (24 * BAR)
CRYPTO = [f"C{j}/USD:USD" for j in range(20)]
ACTIUNI = [f"A{j}X/USD:USD" for j in range(20)]
TRAD = ["XAU/USD:USD"]          # o singură piață „tradițională”, pe o singură bară: prea puține exemple
BTC = "BTC/USD:USD"


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _cere():
    assert hasattr(B, "precizie_context") and hasattr(B, "_combina_context"), \
        "lipsește R8: precizia vocilor pe context (regim, BTC, volatilitate, știre, clasă, oră) și media pe context"


def _clase():
    return {**{s: "crypto" for s in CRYPTO + [BTC]}, **{s: "actiuni" for s in ACTIUNI}, **{s: "traditional" for s in TRAD}}


def _store(nume, bare=48, seed=5):
    """„trend” alege bine piețele crypto și greșit acțiunile; „ml” invers; celelalte voci de preț: zgomot.
    Toate spun „scade” în medie (nivelul comun -0,3), ca pe 7–9.12."""
    from pariuai.store import Store
    st = Store(Path(TMP) / nume)
    rng = np.random.default_rng(seed)
    syms = CRYPTO + ACTIUNI + [BTC]
    n_c = bare + H + 30
    # lumânări: BTC urcă (contextul „urca”), restul mers aleator
    px = {}
    for j, s in enumerate(syms + TRAD):
        drift = 0.0015 if s == BTC else 0.0
        px[s] = 100 * np.exp(np.cumsum(rng.normal(drift, 0.004, n_c)))
    t_c0 = T0 - 30 * BAR
    st.executemany("INSERT INTO candles (symbol, ts, o, h, l, c, v) VALUES (?,?,?,?,?,?,?)",
                   [(s, t_c0 + i * BAR, float(p[i]), float(p[i]), float(p[i]), float(p[i]), 1.0)
                    for s, p in px.items() for i in range(n_c)])
    rows = []
    for i in range(bare):
        t = T0 + i * BAR
        piete = syms + (TRAD if i == 0 else [])
        y = rng.normal(0.0, 0.01, len(piete))
        dy = y - np.median(y)
        for j, s in enumerate(piete):
            bun = np.sign(dy[j]) * 0.1 + rng.normal(0, 0.01)
            rau = -bun
            cls = _clase()[s]
            voci = {"trend": -0.3 + (bun if cls == "crypto" else rau),
                    "ml": -0.3 + (rau if cls == "crypto" else bun),
                    "revenire": -0.3 + rng.normal(0, 0.1), "relatii": -0.3 + rng.normal(0, 0.1),
                    "maestri": -0.3 + rng.normal(0, 0.1)}
            for v, sig in voci.items():
                rows.append((t, s, v, H, float(sig), 0.0, 100.0, float(y[j]), 1, 1))
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, "
                   "regime) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    return st, T0 + (bare + H - 1) * BAR


def test_precizia_pe_context_contractie_si_fara_viitor():
    _cere()
    st, t = _store("a.db")
    tab = B.precizie_context(st, t, _clase(), H)
    v = tab["voci"]
    assert tab["bare"] == 48, tab["bare"]
    cl_t, cl_m = v["trend"]["dims"]["clasa"], v["ml"]["dims"]["clasa"]
    assert cl_t["crypto"] > 0.85 and cl_t["actiuni"] < 0.15, cl_t
    assert cl_m["crypto"] < 0.15 and cl_m["actiuni"] > 0.85, cl_m
    # contracția: piața tradițională are o singură bară → aproape de media vocii, nu 0 sau 100%
    g = v["trend"]["g"]
    assert abs(cl_t["traditional"] - g) < 0.04, (cl_t["traditional"], g)
    assert 0.4 < v["revenire"]["g"] < 0.6, v["revenire"]
    # contextul BTC: BTC urcă în lumânări → barele cu istoric de 24 h sunt „urca”
    assert "urca" in v["trend"]["dims"]["btc"], v["trend"]["dims"]["btc"]
    # fără viitor: cu „acum” mutat 20 de bare înapoi, doar barele cu ts + 6 h ≤ acum
    tab2 = B.precizie_context(st, t - 20 * BAR, _clase(), H)
    assert tab2["bare"] == 48 - 20, tab2["bare"]
    # vocile fără vot orar (istoric) nu intră
    assert "istoric" not in v
    ok("precizia relativă pe context: trend 85%+ pe crypto / sub 15% pe acțiuni, ml invers; o bară → contracție spre "
       "media vocii; fără rezultate din viitor")


def _voci_acum(t, seed=11):
    rng = np.random.default_rng(seed)
    syms = CRYPTO + ACTIUNI + [BTC]
    d = pd.DataFrame({"symbol": syms, "ts": t, "c": 100.0, "vol24": rng.uniform(0.002, 0.02, len(syms)),
                      "atr_pct": 0.01, "mag": 1.0, "clasa": [_clase()[s] for s in syms]})
    a, b = rng.normal(0, 0.1, len(syms)), rng.normal(0, 0.1, len(syms))
    d["trend"], d["ml"] = -0.3 + a, -0.3 + b
    for v in ("revenire", "relatii", "maestri"):
        d[v] = -0.3 + rng.normal(0, 0.1, len(syms))
    for v in ("stiri", "kronos", "istoric"):
        d[v] = 0.0
    return d


def _rc(x, y):
    return pd.Series(np.asarray(x, float)).rank().corr(pd.Series(np.asarray(y, float)).rank())


def test_umbra_urmeaza_vocea_buna_in_contextul_ei_decizia_ramane_pana_la_poarta():
    _cere()
    st, t = _store("b.db")
    br = B.Brain(st, lambda: {})
    br.weights = {v: (0.0 if v in B.FARA_VOT_ORAR else 1.0 / 7) for v in B.VOCI}
    voci = _voci_acum(t)
    dec = br.decide(voci, H, 1).set_index("symbol").reindex(voci["symbol"])
    assert br.context_voci.get("calculat") and br.context_voci.get("bare_verificate") == 48, br.context_voci
    assert br.context_voci["acum"]["btc"] == "urca", br.context_voci["acum"]
    simplu = B._combina(voci, br.current_weights(1))[2].clip(-1, 1).to_numpy()
    d, c = dec["semnal"].to_numpy(), dec["semnal_context"].to_numpy()
    # poarta închisă: decizia e exact cea de acum
    assert np.allclose(d, simplu, atol=1e-15), "fără poartă, decizia nu se schimbă"
    cr = voci["clasa"].eq("crypto").to_numpy()
    ac = voci["clasa"].eq("actiuni").to_numpy()
    # umbra: pe crypto, ordinea urmează mai mult trend; pe acțiuni, mai mult ml
    assert _rc(c[cr], voci["trend"][cr]) > _rc(simplu[cr], voci["trend"][cr]) + 0.1, \
        (_rc(c[cr], voci["trend"][cr]), _rc(simplu[cr], voci["trend"][cr]))
    assert _rc(c[ac], voci["ml"][ac]) > _rc(simplu[ac], voci["ml"][ac]) + 0.1, \
        (_rc(c[ac], voci["ml"][ac]), _rc(simplu[ac], voci["ml"][ac]))
    # aceleași valori: nivelul, tăria și câte piețe trec orice prag (pozițiile de studiu) rămân identice
    assert np.allclose(np.sort(c), np.sort(simplu), atol=1e-15)
    for prag in (0.05, 0.1, 0.35):
        assert (np.abs(c) > prag).sum() == (np.abs(simplu) > prag).sum()
    # poarta deschisă: ordinea din context decide, decizia fără context se păstrează ca umbră
    br.context_poarta = {"deschisa": True}
    dec2 = br.decide(voci, H, 1).set_index("symbol").reindex(voci["symbol"])
    assert np.allclose(dec2["semnal"].to_numpy(), c, atol=1e-15)
    assert np.allclose(dec2["semnal_simplu"].to_numpy(), simplu, atol=1e-15)
    # sub 12 bare verificate, contextul nu există (nici umbră)
    st2, t2 = _store("c.db", bare=8)
    br2 = B.Brain(st2, lambda: {})
    br2.weights = dict(br.weights)
    v2 = _voci_acum(t2)
    dd = br2.decide(v2, H, 1)
    assert br2.context_voci.get("calculat") is False and dd["semnal_context"].isna().all()
    ok("umbra: pe crypto ordinea urmează trend, pe acțiuni ml; aceleași valori ale semnalului (câte piețe peste 0,05 / "
       "0,1 / 0,35: identic); decizia neschimbată până la poartă, apoi decide ordinea din context")


def test_reluarea_ramane_exacta():
    _cere()
    for deschisa, nume in ((False, "d.db"), (True, "e.db")):
        st, t = _store(nume)
        br = B.Brain(st, lambda: {})
        br.weights = {v: (0.0 if v in B.FARA_VOT_ORAR else 1.0 / 7) for v in B.VOCI}
        br.context_poarta = {"deschisa": deschisa}
        voci = _voci_acum(t, seed=12)
        dec = br.decide(voci, H, 1)
        br.log_predictions(voci, dec, H, 1)
        r = br.reia_ansamblu(int(t))
        assert r.get("ponderi_salvate") and r["piete"] == len(voci) and r["identice"] == r["piete"], (deschisa, r)
        voci_salvate = {v for (v,) in st.query("SELECT DISTINCT voice FROM predictions WHERE ts=?", (int(t),))}
        assert B.VOCE_CONTEXT in voci_salvate and ((B.VOCE_SIMPLU in voci_salvate) == deschisa), voci_salvate
    ok("reluarea barei: 41/41 piețe identice cu poarta închisă și deschisă; umbra „ansamblu_context” salvată, "
       "„ansamblu_simplu” doar cu poarta deschisă")


def _store_poarta(nume, bare, ctx_bun=True, seed=7):
    from pariuai.store import Store
    st = Store(Path(TMP) / nume)
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(bare):
        t = T0 + i * BAR
        y = rng.normal(0, 0.01, 40)
        bun = -0.3 + 0.2 * np.tanh(y * 100) + rng.normal(0, 0.05, 40)
        zg = -0.3 + rng.normal(0, 0.1, 40)
        a, c = (zg, bun) if ctx_bun else (bun, zg)
        for j in range(40):
            rows.append((t, f"P{j}/USD:USD", "ansamblu", H, float(a[j]), 0.0, 100.0, float(y[j]), 1, 1))
            rows.append((t, f"P{j}/USD:USD", B.VOCE_CONTEXT, H, float(c[j]), 0.0, 100.0, float(y[j]), 1, 1))
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, "
                   "regime) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    return st, T0 + (bare + H - 1) * BAR


def test_poarta_se_deschide_doar_pe_date_nevazute():
    _cere()
    st, t = _store_poarta("p1.db", 60, True)
    p = B.poarta_context(st, t)
    assert p["deschisa"] and p["bare"] == 60 and p["t_ajustat"] >= 2 and p["net_context_pb"] >= p["net_decizie_pb"], p
    st, t = _store_poarta("p2.db", 30, True)
    p = B.poarta_context(st, t)
    assert not p["deschisa"] and p["bare"] == 30, p           # prea puține bare
    st, t = _store_poarta("p3.db", 60, False)
    p = B.poarta_context(st, t)
    assert not p["deschisa"] and p["ic_context"] < p["ic_decizie"], p
    # fără viitor: cu „acum” mutat înapoi, doar barele cu ts + 6 h ≤ acum
    st, t = _store_poarta("p4.db", 60, True)
    p = B.poarta_context(st, t - 20 * BAR)
    assert p["bare"] == 40 and not p["deschisa"], p
    ok("poarta: se deschide la ≥ 48 de bare verificate cu IC mai bun (t ajustat ≥ 2) și net cel puțin egal; închisă cu "
       "30 de bare, cu umbra mai slabă sau cu bare încă neverificate")


if __name__ == "__main__":
    tests = [test_precizia_pe_context_contractie_si_fara_viitor,
             test_umbra_urmeaza_vocea_buna_in_contextul_ei_decizia_ramane_pana_la_poarta,
             test_reluarea_ramane_exacta, test_poarta_se_deschide_doar_pe_date_nevazute]
    fail = 0
    for f in tests:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            fail += 1
            import traceback
            traceback.print_exc()
            print("  ✘", f.__name__, "—", e)
    print(f"{len(PASSED)}/{len(tests)} trec")
    sys.exit(1 if fail else 0)
