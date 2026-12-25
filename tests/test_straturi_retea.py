"""Straturile, rețelele: forma, mersul înainte refăcut separat (cum o va face pagina), păstrarea, golurile, adunarea celor două părți, viteza. Fără internet, câteva secunde."""
import base64
import json
import math
import sys
import tempfile
import time
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
import numpy as np  # noqa: E402

from pariuai.straturi import comun as C, retea as R  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="straturi_"))


def _parte(g, d, h=range(5), ascunse=(48, 24), seminte=3, prefix="i"):
    e = 2 * len(list(h))
    W = []
    for _ in range(seminte):
        r = R.retea_noua(g, d, ascunse, e)
        r[-1] = (g.normal(0, .05, r[-1][0].shape).astype("f4"), g.normal(0, .05, e).astype("f4"))
        W.append(r)
    k = e // 2
    return R.parte([f"{prefix}{j}" for j in range(d)], ["gr" + str(j % 4) for j in range(d)], g.normal(size=d), np.exp(g.normal(size=d)), W, h=h, om=[f"intrarea {j}" for j in range(d)],
                   cal={"a": g.uniform(.2, 1, k), "b": g.normal(0, .001, k), "c": g.normal(0, .1, k), "d": g.uniform(.5, 1, k)})


def _creier(g):
    return R.creier("grafic", "simt", {"propriu": _parte(g, 40), "factor": _parte(g, 12, ascunse=(16,), prefix="f")}, invatat_pana=C.T_ALEGERE, incercari=4)


def _pagina(J, x):
    """Formula scrisă separat, număr cu număr, din JSON (cum o reface pagina 3D): (m, ls) pe orizonturile părții."""
    mat = lambda a: (a["forma"], [v for (v,) in __import__("struct").iter_unpack("<f", base64.b64decode(a["b64"]))])
    z0 = [0.0 if v != v else max(-J["taie"], min(J["taie"], (v - m) / a)) for v, m, a in zip(x, J["med"], J["ab"])]
    y = None
    for ret in J["retele"]:
        z = z0
        for l, (W, b) in enumerate(ret):
            (_n, k), w = mat(W)
            _f, pr = mat(b)
            z = [sum(z[i] * w[i * k + j] for i in range(len(z))) + pr[j] for j in range(k)]
            if l < len(ret) - 1:
                z = [math.tanh(v) for v in z]
        y = z if y is None else [p + q for p, q in zip(y, z)]
    y = [v / len(J["retele"]) for v in y]
    k = len(J["orizonturi"])
    return [J["a"][i] * y[i] + J["b"][i] for i in range(k)], [max(J["ls_lim"][0], min(J["ls_lim"][1], J["c"][i] + J["d"][i] * y[k + i])) for i in range(k)]


def test_pastrarea_si_pagina():
    g = np.random.default_rng(0)
    c = _creier(g)
    R.salveaza(TMP / "grafic.npz", c)
    c2 = R.incarca(TMP / "grafic.npz", {"propriu": [f"i{j}" for j in range(40)]})
    X, Xf = g.normal(size=(30, 40)).astype("f4"), g.normal(size=(4, 12)).astype("f4")
    X[3, 7] = np.nan
    cl = g.integers(0, 4, 30)
    be, s, sf = np.full((30, 5), .9, "f4"), np.full((30, 5), .01, "f4"), np.full((30, 5), .006, "f4")
    a, b = R.calculeaza(c, X, 1, Xf, cl, be, s, sf), R.calculeaza(c2, X, 1, Xf, cl, be, s, sf)
    assert all(np.array_equal(x, y) for x, y in zip(a, b)) and a[2].all()
    assert c2["id"] == "grafic" and c2["fel"] == "simt" and c2["meta"] == c["meta"] and c2["parti"]["propriu"]["om"][3] == "intrarea 3" and R.parametri(c2) == R.parametri(c)
    assert R.grupuri(c2["parti"]["propriu"])["gr1"][:2] == [1, 5]
    try:
        R.incarca(TMP / "grafic.npz", {"propriu": ["alta"] * 40})
        raise AssertionError("a primit un creier făcut pentru alte intrări")
    except ValueError:
        pass
    # pagina: aceleași cifre, din JSON
    J = json.loads(json.dumps(R.pentru_ecran(c2), allow_nan=False))
    for i in range(6):
        mp, lp = _pagina(J["parti"]["propriu"], X[i].tolist())
        mf, lf = _pagina(J["parti"]["factor"], Xf[cl[i]].tolist())
        k = .9 * .006 / .01
        m = [p + k * f for p, f in zip(mp, mf)]
        l = [.5 * math.log(math.exp(2 * p) + k * k * math.exp(2 * f)) for p, f in zip(lp, lf)]
        assert np.abs(np.array(m) - a[0][i]).max() < 1e-5 and np.abs(np.array(l) - a[1][i]).max() < 1e-5
    act = R.activari(c2["parti"]["propriu"], X[0])
    assert [len(x) for x in act] == [40, 48, 24, 10] and np.abs(act[1]).max() <= 1


def _refuza(cale, *a, **k):
    try:
        R.incarca(cale, *a, **k)
    except R.AlteIntrari as e:
        return str(e)
    return ""


def test_amprenta_intrarilor():
    """Capcana din 25.12.2026: patru intrări ale mulțimii și-au schimbat unitatea și și-au păstrat numele; creierul vechi se încărca și greșea pe tăcute. Acum e refuzat, cu numele lor."""
    g = np.random.default_rng(4)
    nume = [f"i{j}" for j in range(12)]
    V = {"propriu": {n: ["exp" if j % 3 else "lin", 0.01 * (j + 1), "%"] for j, n in enumerate(nume)}}
    c = R.creier("multime", "simt", {"propriu": _parte(g, 12)}, valori=V)
    f = TMP / "multime.npz"
    R.salveaza(f, c)
    X = g.normal(size=(20, 12)).astype("f4")
    c2 = R.incarca(f, {"propriu": nume}, V)
    assert c2["amprente"] == c["amprente"] and len(c["amprente"]["propriu"]) == 64 and np.array_equal(R.calculeaza(c, X)[0], R.calculeaza(c2, X)[0])
    assert not _refuza(f, valori={"propriu": {n: tuple(v) for n, v in V["propriu"].items()}})      # aceleași valori, scrise altfel
    # aceleași nume, altă unitate la patru intrări: creierul ar merge și ar da alte cifre; încărcarea îl oprește și spune care
    N = {"propriu": {n: ([v[0], v[1] * 100, "pb"] if n in ("i2", "i5", "i7", "i11") else v) for n, v in V["propriu"].items()}}
    gresit = X.copy()
    gresit[:, [2, 5, 7, 11]] *= 100
    assert np.abs(R.calculeaza(c2, gresit)[0] - R.calculeaza(c2, X)[0]).max() > 1e-3
    m = _refuza(f, {"propriu": nume}, N)
    print(m[:230])
    assert "4 intrări" in m and all(f"{n} (" in m for n in ("i2", "i5", "i7", "i11")) and "i3 (" not in m and "din nou" in m
    # altă transformare; o unitate care dispare; altă ordine; o intrare lipsă
    assert "i4 (" in _refuza(f, valori={"propriu": {**V["propriu"], "i4": ["semn", *V["propriu"]["i4"][1:]]}}) and "i0 (" in _refuza(f, valori={"propriu": {n: v for n, v in V["propriu"].items() if n != "i0"}})
    assert "altă ordine" in _refuza(f, {"propriu": nume[::-1]}, V) and "i6" in _refuza(f, {"propriu": [n for n in nume if n != "i6"]}, V)
    # un creier dinainte de amprente, sau un fișier umblat: refuzate; numai cine cere anume să se uite în el îl poate deschide
    with np.load(f) as z:
        d = {k: z[k] for k in z.files}
    C.scrie_npz(TMP / "vechi.npz", {k: v for k, v in d.items() if "fise" not in k and "amprenta" not in k})
    C.scrie_npz(TMP / "umblat.npz", {**d, "propriu.fise": np.array(str(d["propriu.fise"]).replace("0.01", "0.02", 1))})
    assert "înainte de amprenta" in _refuza(TMP / "vechi.npz", {"propriu": nume}, V) and "a fost schimbat" in _refuza(TMP / "umblat.npz", valori=N) and R.incarca(TMP / "vechi.npz", valori=None)["id"] == "multime"
    # fără să i se ceară: incarca ia singură VALORI din codul simțului
    import types
    import pariuai.straturi as pachet
    vechi = {n: sys.modules.get(n) for n in ("pariuai.straturi.simturi", "pariuai.straturi.simturi.multime")}
    try:
        modul = types.ModuleType("pariuai.straturi.simturi.multime")
        dosar = types.ModuleType("pariuai.straturi.simturi")
        dosar.__path__ = []
        sys.modules.update({"pariuai.straturi.simturi": dosar, "pariuai.straturi.simturi.multime": modul})
        modul.VALORI = V
        assert not _refuza(f) and R.creier("multime", "simt", c["parti"])["amprente"] == c["amprente"]
        modul.VALORI = N
        assert "4 intrări" in _refuza(f)
    finally:
        for n, m in vechi.items():
            sys.modules.pop(n, None)
            if m is not None:
                sys.modules[n] = m
        if vechi["pariuai.straturi.simturi"] is None and hasattr(pachet, "simturi"):
            del pachet.simturi
    # un creier care vede numai o parte din intrări își alege singur coloanele din X întreg
    toate = ["alta0", *nume[:5], "alta1", *nume[5:]]
    p = R.incarca(f, {"propriu": toate}, V)
    Y = np.full((20, 14), 9.0, "f4")
    Y[:, [toate.index(n) for n in nume]] = X
    assert np.array_equal(R.calculeaza(p, Y)[0], R.calculeaza(c, X)[0]) and [i["i"] for i in R.pentru_ecran(p)["parti"]["propriu"]["intrari"]] == [toate.index(n) for n in nume]
    # a doua plasă: unitatea s-a schimbat, VALORI nu; intrările stau departe de tot ce a văzut
    Z = c["parti"]["propriu"]["med"] + c["parti"]["propriu"]["ab"] * X
    assert R.intrari_straine(c["parti"]["propriu"], Z) == []
    Z[:, 3] = Z[:, 3] * 100 + 50 * c["parti"]["propriu"]["ab"][3]
    assert R.intrari_straine(c["parti"]["propriu"], Z) == ["i3"]


def test_golurile_si_mastile():
    g = np.random.default_rng(1)
    P = _parte(g, 10, h=(0, 1, 2))
    X = g.normal(size=(8, 10)).astype("f4")
    m, ls = R.spune(P, X)
    assert np.isfinite(m[:, :3]).all() and np.isnan(m[:, 3:]).all()
    M, L, ok = R.calculeaza(R.creier("ordine", "simt", {"propriu": P}), X, np.array([1, 1, 0, 1, 1, 1, 1, 1]))
    assert ok[:, :3].all(1).tolist() == [True, True, False] + [True] * 5 and not ok[:, 3:].any() and (M[2] == 0).all() and (L[:, 3:] == 0).all()
    # o intrare lipsă = valoarea obișnuită; întregii cu scară = aceleași numere
    Y = X.copy()
    Y[:, 4] = np.nan
    Z = X.copy()
    Z[:, 4] = P["med"][4]
    assert np.allclose(R.spune(P, Y)[0][:, :3], R.spune(P, Z)[0][:, :3], atol=1e-6)
    sc = np.full(10, 1e-4, "f4")
    q = np.rint(X / sc).astype("i2") if np.abs(X).max() < 3.2 else np.clip(np.rint(X / sc), -32767, 32767).astype("i2")
    q[:, 4] = -32768
    X2 = np.clip(X, -3.2767, 3.2767)
    X2[:, 4] = np.nan
    assert np.allclose(R.spune(P, q, sc)[0][:, :3], R.spune(P, X2)[0][:, :3], atol=1e-4)
    # nou-născutul nu spune nimic
    N = R.parte(P["intrari"], P["grup"], P["med"], P["ab"], [R.retea_noua(g, 10, (8,), 10)])
    m, ls = R.spune(N, X)
    assert (m == 0).all() and (ls == 0).all()


def test_adunarea():
    """Media și abaterea mișcării întregi, față de o socoteală cu numere trase la întâmplare."""
    g = np.random.default_rng(2)
    beta, s, sf, mp, lp, mf, lf = 1.3, .02, .009, .15, -.3, -.2, .1
    m, ls = R.aduna(*(np.full((1, 5), v, "f4") for v in (mp, lp, mf, lf, beta, s, sf)))
    r = s * (mp + math.exp(lp) * g.normal(size=2_000_000)) + beta * sf * (mf + math.exp(lf) * g.normal(size=2_000_000))
    assert abs(m[0, 0] - r.mean() / s) < 2e-3 and abs(ls[0, 0] - math.log(r.std() / s)) < 2e-3
    m0, l0 = R.aduna(np.zeros((1, 5)), np.zeros((1, 5)), None, None, np.full((1, 5), np.nan), np.ones((1, 5)), np.ones((1, 5)))
    assert (m0 == 0).all() and (l0 == 0).all()


def test_viteza():
    g = np.random.default_rng(3)
    P = {"propriu": _parte(g, 60, ascunse=(64, 32), seminte=5), "factor": _parte(g, 30, ascunse=(64, 32), seminte=5, prefix="f")}
    c, X, Xf, cl, u = R.creier("grafic", "simt", P), g.normal(size=(150, 60)).astype("f4"), g.normal(size=(4, 30)).astype("f4"), g.integers(0, 4, 150), np.ones((150, 5), "f4")
    R.calculeaza(c, X, 1, Xf, cl, u, u, u)
    d = []
    for _ in range(30):
        t = time.perf_counter()
        R.calculeaza(c, X, 1, Xf, cl, u, u, u)
        d.append(time.perf_counter() - t)
    print(f"un creier întreg, 150 de piețe: {np.median(d) * 1000:.2f} ms")
    assert np.median(d) < 0.02                               # ținta e 5 ms; pragul testului lasă loc unei mașini ocupate


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("bine:", n)
