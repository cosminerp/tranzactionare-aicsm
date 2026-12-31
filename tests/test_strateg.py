"""Strategul (pariuai/strateg și pariuai/curajos/strateg.py): rețelele livrate, socoteala zilei fără să privească înainte, poziția care merge încet, portofoliul neutru, procesul separat și cel care îl pornește. Piață inventată, fără rețea.
Rulare: python tests/test_strateg.py (sub un minut). Potrivirea cu studiul e verificată pe date adevărate în cercetare/orchestrator/strateg."""
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import strateg as ST  # noqa: E402
from pariuai.cont_ai import m2  # noqa: E402
from pariuai.cont_ai.surse import model2_date as DZ  # noqa: E402
from pariuai.curajos.strateg import LIMITA_MS, REIA_MS, Strateg, bune  # noqa: E402
from pariuai.model_zilnic import univers as U  # noqa: E402
from pariuai.strateg import __main__ as PR, calcul as K  # noqa: E402

Z0, N, ZI_MS = 20_811, 430, 86_400_000
TMP = Path(tempfile.mkdtemp())


def piata():
    """Monede cu factor comun; una se listează târziu, alta lipsește câteva zile, una e prea mică la Kraken"""
    g = np.random.default_rng(3)
    mon = ["BTC", "ETH"] + [b for b in sorted(U.CRIPTO) if b not in ("BTC", "ETH", "XBT") and b.isalpha()][:44]
    p, zile = len(mon), [m2.ziua(z) for z in range(Z0 - N, Z0 + 3)]
    n = len(zile)
    r = g.normal(.0005, .025, n)[:, None] * g.uniform(.6, 1.4, p) + g.normal(0, .03, (n, p))
    c = 10.0 * np.arange(1, p + 1) * np.exp(np.cumsum(r, 0))
    o = np.vstack([c[:1], c[:-1]])
    h, l, v = np.maximum(o, c) * 1.01, np.minimum(o, c) * .99, np.exp(g.normal(0, .3, (n, p))) * np.linspace(3e8, 4e6, p)
    f = lambda x, col: pd.DataFrame(x, zile, col).astype("float32")
    gol = np.ones((n, p))
    gol[:N - 100, 5] = np.nan                                # listată acum 100 de zile
    sp, kr = [f"{m}USDT" for m in mon], [f"PF_{'XBT' if m == 'BTC' else m}USD" for m in mon]
    kv = v / 50 / c * gol
    kv[:, 9] = 0.0                                           # la Kraken nu se tranzacționează
    return {"spot": dict(zip(DZ.CAMP["spot"], (f(x * gol, sp) for x in (o, h, l, c, v)))), "perp": dict(zip(DZ.CAMP["perp"], (f(x * gol, sp) for x in (o, h, l, c, v * 2, v * (1 + g.normal(0, .03, (n, p))))))),
            "kraken": dict(zip(DZ.CAMP["kraken"], [f(x * gol, kr) for x in (o, h, l, c)] + [f(kv, kr)])), "prima": {q: f(g.normal(1e-4, 2e-4, (n, p)), sp) for q in DZ.CAMP["prima"]}, "fin_binance": f(g.normal(1e-4, 1e-4, (n, p)), sp),
            "spread": f(np.full((n, p), 8.0), kr), "extra": {"fng": pd.Series(50 + 20 * np.sin(np.arange(n) / 20), zile), "stab30": pd.Series(np.linspace(.01, .03, n), zile)}}, kr


taie = lambda d, u: {k: ({a: b[b.index <= u] for a, b in v.items()} if isinstance(v, dict) else v[v.index <= u]) for k, v in d.items()}
D, KR = piata()
W = K.retele()


def test_retelele():
    """16 rețele, cu exact intrările pe care le știe aplicația, și constantele din protocol"""
    assert len(W["N"]) == len(W["D"]) == 8 and len(W["nume"]) == 61 and len(W["context"]) == 10 and W["a"] == 0.3 and W["n_ori"] > W["d_ori"] > 0
    assert all([x.shape for x in w] == [(78, 32), (32,), (32, 16), (16,), (16, 1), (1,)] and all(np.isfinite(x).all() for x in w) for w in W["N"] + W["D"])
    assert abs(ST.DIRECTIA_ORI - .8964) < 1e-3 and abs(ST.STRATEG_ORI - .2988) < 1e-3
    a, b, r = ST.DIRECTIA_ORI, ST.STRATEG_ORI, ST.CORELATIE
    assert abs(a * a + b * b + 2 * a * b * r - 1) < 1e-9 and abs(b / (a + b) - .25) < 1e-9      # împreună, același risc ca înainte; un sfert al lui


def la_fel(x, y):
    """Aceleași piețe și aceleași ponderi, până la rotunjirile calculului (nu sunt aceleași pe orice procesor)"""
    return x["piete"].keys() == y["piete"].keys() and all(abs(x["piete"][p]["w"] - y["piete"][p]["w"]) < 2e-5 for p in x["piete"])


def test_ziua():
    x = K.socoteste(D, Z0, W)
    P = x["piete"]
    assert x["zi"] == Z0 and x["cate"] == len(P) >= 40 and bune(x) and set(P) <= set(KR) and KR[9] not in P and KR[5] in P      # fără volum la Kraken nu intră
    assert abs(sum(v["relativ"] for v in P.values())) < 1e-3 and x["brut"] > 1 and sorted(v["loc"] for v in P.values()) == list(range(1, len(P) + 1))
    assert all(abs(v["w"] - v["relativ"] - v["liber"]) < 3e-6 for v in P.values()) and min(P.values(), key=lambda v: v["loc"])["loc"] == 1
    # nu privește înainte: zilele de după nu schimbă nimic, oricât ar fi de stricate
    S = taie(D, m2.ziua(Z0 - 1))
    assert la_fel(K.socoteste(S, Z0, W), x)
    R = {k: ({a: b.copy() for a, b in v.items()} if isinstance(v, dict) else v.copy()) for k, v in D.items()}
    for v in R["perp"].values():
        v.iloc[-3:] *= 7
    assert la_fel(K.socoteste(R, Z0, W), x)
    # nu ține minte nimic: cu 60 sau cu 90 de zile în urmă iese același lucru
    y = K.socoteste(S, Z0, W, zile=90)["piete"]
    assert max(abs(y[p]["w"] - P[p]["w"]) for p in P) < 2e-5
    # ziua dinainte lipsește: nu se socotește pe date vechi
    try:
        K.socoteste(taie(D, m2.ziua(Z0 - 3)), Z0, W)
        assert False
    except ValueError as e:
        assert "lipsesc barele" in str(e)
    # o monedă fără bara de ieri nu intră, oricât de mare ar fi
    R = {k: ({a: b.copy() for a, b in v.items()} if isinstance(v, dict) else v.copy()) for k, v in S.items()}
    for f in ("spot", "perp", "kraken"):
        for v in R[f].values():
            v.iloc[-1, 1] = np.nan
    y = K.socoteste(R, Z0, W)["piete"]
    assert KR[1] in P and KR[1] not in y and len(y) == len(P) - 1


def test_socoteala_lui_singur():
    """Zilele de după tot ce a văzut la învățare: câștigul din pozițiile hotărâte în ajun, pe prețul Kraken al zilei, după cost; nimic din ce a văzut la învățare nu se numără"""
    assert K.socoteste(D, Z0, W)["zile"] == [] and ST.PRIMA_VIE == Z0
    x = K.socoteste(D, Z0 + 3, W)
    assert [z for z, _v in x["zile"]] == [Z0, Z0 + 1, Z0 + 2]
    a, b = K.socoteste(D, Z0 + 1, W)["piete"], K.socoteste(D, Z0, W)["piete"]
    o, c = D["kraken"]["o"], D["kraken"]["c"]
    u = m2.ziua(Z0 + 1)
    ieri = lambda p: b[p]["w"] if p in b else 0.0
    net = sum(a[p]["w"] * (float(o.loc[m2.ziua(Z0 + 2), p]) / float(o.loc[u, p]) - 1) if p in a else 0.0 for p in KR) - ST.COST_HARTIE * sum(abs((a[p]["w"] if p in a else 0.0) - ieri(p)) for p in KR)
    assert abs(net - dict(x["zile"])[Z0 + 1]) < 1e-3 * max(abs(net), 1) and c.shape == o.shape, (net, x["zile"])


def test_varstele():
    """Vârsta unei piețe e cea adevărată și când trăsăturile se fac numai pe ultimele zile"""
    S, vechi = taie(D, m2.ziua(Z0 - 1)), m2.ZILE
    a = K.pregateste(S, Z0, 60)
    try:
        m2.ZILE = 300
        b = K.pregateste(S, Z0, 60)
    finally:
        m2.ZILE = vechi
    assert len(b["R"]) == 300 < len(a["R"]) and (a["z"] == b["z"]).all() and (a["ac"] == b["ac"]).all()
    for k in ("varsta", "pvarsta"):
        i = a["nume"].index(k)
        assert np.allclose(a["X"][:, i], b["X"][:, i], atol=1e-6, equal_nan=True) and np.nanstd(a["X"][a["z"] == 59, i]) > 0


def test_poz_lenta_si_neutra():
    g = np.random.default_rng(1)
    z = np.repeat(np.arange(9), 6)
    ac = np.tile(np.arange(6), 9)
    ok = ~((ac == 2) & (z == 4)) & ~((ac == 3) & (z >= 7))    # 2 lipsește o zi; 3 dispare
    s = g.normal(0, .5, len(z)).astype(np.float32)[ok]
    z, ac = z[ok], ac[ok]
    o = K.lent(s, z, ac, 6, .3)
    for j in range(6):
        x, ieri = 0.0, None
        for q in range(9):
            k = np.flatnonzero((z == q) & (ac == j))
            if len(k):
                x = (x if ieri == q - 1 else 0.0) * .7 + .3 * float(s[k[0]])
                ieri = q
                assert abs(o[k[0]] - x) < 1e-6
    b, q, w = g.uniform(.5, 1.5, 40), 1 / g.uniform(.02, .1, 40) ** 2, g.normal(0, 1, 40)
    y = K.neutru(w, b, q)
    assert abs(y.sum()) < 1e-6 and abs((y * b).sum()) < 1e-6 and np.corrcoef(y, w)[0, 1] > .5


def test_procesul_zilei():
    """`python -m pariuai.strateg`: scrie fișierul dintr-o dată; dacă istoricul nu e cel așteptat, iese cu eroare și nu scrie nimic."""
    d = TMP / "zi"
    (d / "cont_ai" / "model2").mkdir(parents=True)
    (d / "curajos").mkdir()
    f = d / "cont_ai" / "model2" / "istoric.npz"
    DZ.salveaza(taie(D, m2.ziua(Z0 - 1)), str(f))
    S = Strateg(d / "curajos", d)
    t = Z0 * ZI_MS + 1_800_000
    assert not S.minut(t, t - 60_000) and S.proces is not None                                 # pornit, fără să aștepte
    cod = S.proces.wait(240)
    assert cod == 1 and not S.minut(t + 60_000, t) and "amprenta" in S.eroare and not S.pozitii(Z0) and not (d / "curajos" / "strateg.json").exists(), (cod, S.eroare)
    vechi, m2.P["istoric_model2_sha256"] = m2.P["istoric_model2_sha256"], hashlib.sha256(f.read_bytes()).hexdigest()
    arg = sys.argv
    try:
        sys.argv = ["x", "--date", str(d), "--zi", str(Z0), "--iesire", str(d / "curajos" / "strateg.json")]
        assert PR.main() == 0
    finally:
        sys.argv, m2.P["istoric_model2_sha256"] = arg, vechi
    S = Strateg(d / "curajos", d)
    x = K.socoteste(D, Z0, W)["piete"]
    assert set(S.pozitii(Z0)) == set(x) and all(abs(v["w"] - x[p]["w"]) < 1e-5 for p, v in S.pozitii(Z0).items()) and S.pozitii(Z0 + 2) and not S.pozitii(Z0 + 3) and not S.pozitii(Z0 - 1)
    p = max(x, key=lambda q: abs(x[q]["w"]) * x[q]["vol"])
    assert S.motiv(p).startswith(f"Locul 1 din {len(x)} după cât ar ține rețeaua") and S.motiv(p).endswith("LONG." if x[p]["w"] > 0 else "SHORT.") and S.motiv("PF_NIMICUSD") is None


FALS = """
import json, sys, time
a = dict(zip(sys.argv[1::2], sys.argv[2::2]))
fel = open(sys.argv[0] + ".fel").read()
if fel == "agatat": time.sleep(300)
if fel == "cade": print("ceva s-a stricat"); sys.exit(1)
P = {"versiune": 1, "zi": int(a["--zi"]), "cate": 40, "piete": {f"PF_{i}USD": {"w": (-1) ** i * .5, "relativ": .3, "liber": .2, "loc": i + 1, "vol": .05, "volum": 1e6} for i in range(40)}}
if fel == "stricat": P["piete"]["PF_3USD"]["w"] = None
open(a["--iesire"], "w").write(json.dumps(P))
"""


def test_cine_il_porneste():
    d = TMP / "paznic"
    (d / "curajos").mkdir(parents=True)
    f = TMP / "fals.py"
    f.write_text(FALS, encoding="utf-8")
    fel = lambda x: Path(str(f) + ".fel").write_text(x, encoding="utf-8")
    S = Strateg(d / "curajos", d, [sys.executable, str(f)])
    t = Z0 * ZI_MS + 600_000
    fel("bun")
    assert not S.minut(t, t) and S.proces is None            # fără modelul 2 pe calculator nu se încearcă nimic
    (d / "cont_ai" / "model2").mkdir(parents=True)
    (d / "cont_ai" / "model2" / "istoric.npz").write_bytes(b"x")
    assert not S.minut(t, t - 86_400_000) and S.proces is None      # Contul AI nu a ales încă azi: barele zilei lipsesc
    assert not S.minut(t, t) and S.proces is not None

    def gata(t):
        S.proces.wait(60)
        return S.minut(t, t)
    assert gata(t + 60_000) and len(S.pozitii(Z0)) == 40 and S.eroare is None and S.proces is None
    assert not S.minut(t + 120_000, t) and S.proces is None  # o dată pe zi
    # a doua zi cade: rămâne părerea de ieri, se reia peste o jumătate de oră, apoi iese
    t += 86_400_000
    fel("cade")
    S.minut(t, t)
    assert not gata(t + 60_000) and "ceva s-a stricat" in S.eroare and S.pozitii(Z0 + 1) and S.P["zi"] == Z0
    S.minut(t + 120_000, t)
    assert S.proces is None
    fel("stricat")                                           # un fișier cu o cifră lipsă nu se folosește și nu strică ce era
    S.minut(t + REIA_MS + 60_000, t)
    assert not gata(t + REIA_MS + 120_000) and S.P["zi"] == Z0 and S.eroare
    fel("bun")
    S.minut(t + 2 * REIA_MS + 120_000, t)
    assert gata(t + 2 * REIA_MS + 180_000) and S.P["zi"] == Z0 + 1 and S.eroare is None
    # agățat: după 20 de minute e oprit
    t += 86_400_000
    fel("agatat")
    S.minut(t, t)
    assert not S.minut(t + 60_000, t) and S.proces is not None
    S.minut(t + LIMITA_MS + 60_000, t)
    S.proces.wait(60)
    assert not S.minut(t + LIMITA_MS + 120_000, t) and S.eroare and S.proces is None
    # fără alegerea Contului AI, la 03:00 UTC se încearcă oricum
    t += 86_400_000
    fel("bun")
    assert not S.minut(t, None) and S.proces is None
    S.minut(t + 3 * 3_600_000, None)
    assert S.proces is not None and gata(t + 3 * 3_600_000 + 60_000)
    assert not bune({}) and not bune(None) and not bune({"versiune": 1, "zi": 1, "piete": {}}) and not bune({"versiune": 1, "zi": 1, "piete": {f"P{i}": {"w": 1.0, "vol": 0, "volum": 1} for i in range(40)}})


def main():
    for nume, f in list(globals().items()):
        if nume.startswith("test_") and callable(f):
            t = time.time()
            f()
            print(f"  {nume}: {time.time() - t:.1f} s", flush=True)
    print("test_strateg: totul trece")


if __name__ == "__main__":
    main()
