"""Creierul geometric: formele se văd când trebuie, nimic nu privește în viitor. Fără rețea."""
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai.geometrie import forme as G  # noqa: E402
from pariuai.grafic import figuri as F  # noqa: E402


def serie(n, samanta=1, zg=.006):
    g = np.random.default_rng(samanta)
    c = 100 * np.exp(np.cumsum(g.normal(0, zg, n)))
    o, w = np.r_[c[0], c[:-1]], np.abs(g.normal(0, zg / 2, (2, n))) * c
    return o, np.maximum(o, c) + w[0], np.minimum(o, c) - w[1], c


def drum(*puncte, pas=1.0, zg=.12, samanta=3):
    """Un preț care trece prin puncte [(bara, preț)...], cu bare mici, ca forma să fie curată."""
    x = np.arange(puncte[-1][0] + 1)
    c = np.interp(x, *zip(*puncte)) + np.random.default_rng(samanta).normal(0, zg / 4, len(x))
    o = np.r_[c[0], c[:-1]]
    return o, np.maximum(o, c) + zg, np.minimum(o, c) - zg, c


def fel(S, *alt):
    return {t for t, *_ in G.noi(*S)}


def test_ca_inainte():
    o, h, l, c = serie(3000)
    assert list(G.pivoti(l)) == F._pivoti(list(l)) and all((x is None and not y > 0) or abs(x - y) < 1e-9 for x, y in zip(F._atr(list(h), list(l), list(c)), G.atr(h, l, c)))
    v = [x[:2] for x in G.toate(o, h, l, c) if x[0] in F.TIPURI]
    assert sorted(v) == sorted(x[:2] for x in F._indici(list(o), list(h), list(l), list(c))), "cele 16 figuri vechi rămân cum erau"


def test_fara_viitor():
    """Formele văzute până la bara q sunt aceleași, oricâte bare ar urma."""
    gasite = Counter()
    for s in range(6):
        S = serie(1500, s, .004 + .002 * s)
        T = {(t, i, round(nv, 6)) for t, i, _p, nv in G.noi(*S)}
        gasite.update(t for t, *_ in T)
        for q in np.random.default_rng(s).integers(120, 1490, 60):
            A = {(t, i, round(nv, 6)) for t, i, _p, nv in G.noi(*(x[:q] for x in S))}
            assert A == {x for x in T if x[1] < q}, (s, q, A ^ {x for x in T if x[1] < q})
    assert len(gasite) >= 26, gasite                          # aproape toate cele 32 se întâlnesc și la întâmplare


def test_puncte():
    S = serie(4000, 9)
    for t, i, p, nv in G.toate(*S):
        assert t in G.TIPURI and p[-1][0] <= i and all(0 <= x <= i for x, _y in p) and [x for x, _ in p][0] <= i and np.isfinite(nv), (t, i, p)
        assert G.FEL[t] in G.FELURI
    assert len(G.TIPURI) == 48 and len(G.FELURI) == 24


def test_forme_curate():
    inainte = [(0, 100), (10, 101), (20, 99.5), (30, 100.5)]
    fund = lambda *p: drum(*inainte, *p)  # noqa: E731
    triplu = fund((45, 95), (55, 98), (66, 95.05), (76, 97.9), (88, 94.95), (100, 99.5))
    assert "triplu_sus" in fel(triplu)
    steag = fund((45, 100), (52, 107), (60, 105), (70, 110))
    assert "steag_sus" in fel(steag)
    canal = fund((40, 104), (50, 100), (60, 102), (70, 98), (80, 100), (90, 96), (100, 98), (112, 102))
    assert "canal_sus" in fel(canal)
    gart = fund((45, 95), (60, 105), (72, 105 - 6.18), (84, 105 - 6.18 + 4), (98, 105 - 7.86), (110, 101))
    assert "gartley_sus" in fel(gart), fel(gart)
    crab = fund((45, 95), (60, 105), (72, 105 - 5), (84, 104), (100, 105 - 16.18), (112, 94))
    assert "crab_sus" in fel(crab), fel(crab)
    for S, t in ((triplu, "triplu"), (steag, "steag"), (canal, "canal"), (gart, "gartley"), (crab, "crab")):
        o, h, l, c = S
        intors = (200 - o, 200 - l, 200 - h, 200 - c)
        assert t + "_jos" in fel(intors) and t + "_jos" not in fel(S), t      # oglinda


def test_scurt():
    for n in (0, 1, 5, 14, 26):
        S = serie(n) if n else tuple(np.zeros(0) for _ in range(4))
        assert isinstance(G.toate(*S), list)


# ---------- învățarea și ora de lucru, pe un panou mic ----------
ORE = 24 * 560


def panou_mic(d, piete=9, samanta=4):
    from pariuai.atelier import panou as PN
    g, S = np.random.default_rng(samanta), ["PF_XBTUSD"] + [f"PF_T{i}USD" for i in range(piete - 1)]
    C, H, L, V = [], [], [], []
    for _ in S:
        r = g.normal(0, .006, ORE)
        c = 50 * np.exp(np.cumsum(r - .15 * np.r_[0, r[:-1]]))
        o, w = np.r_[c[0], c[:-1]], np.abs(g.normal(0, .003, (2, ORE))) * c
        C.append(c), H.append(np.maximum(o, c) + w[0]), L.append(np.minimum(o, c) - w[1]), V.append(np.full(ORE, 4e5) * np.exp(g.normal(0, .5, ORE)) / c)
    (d / "atelier" / "panou").mkdir(parents=True)
    PN.scrie(d / "atelier" / "panou" / "baza_1.npz", S, ["monede"] * piete, [True] * piete, [0] * piete, C, H, L, V, [np.full(ORE, np.nan)] * piete, {k: np.full((ORE // 24, piete), np.nan) for k in PN.ZILNICE})
    return S


class Net:
    """Bursa inventată: după istoric, încă două zile de bare."""

    def __init__(self, S):
        self.S, self.cereri = S, 0

    def piete(self):
        return {s: "" for s in self.S}

    def lumanari(self, s, de_la, pana_la):
        self.cereri += 1
        g = np.arange(max(de_la, ORE), min(pana_la, ORE + 48))
        if not len(g):
            return None
        c = 40 + np.sin(g / 9.0 + len(s)) + self.S.index(s)
        return int(g[0]), c, c + .3, c - .3, np.full(len(g), 5e5)


def test_o_ora_si_o_noapte():
    import json
    import tempfile
    from pariuai.atelier.panou import INCEPUT
    from pariuai.curajos.cititori.geometrie import Cititor
    from pariuai.dirijor import trader
    from pariuai.geometrie import invata as I, lucru as U
    d = Path(tempfile.mkdtemp())
    S = panou_mic(d)
    ceas = [(ORE + 2 + INCEPUT) * 3600 + 80]
    fus = lambda t: 7200  # noqa: E731
    U.MINIM, U.TRIMESTRE, vechi = (1500, 60), 3, (U.MINIM, U.TRIMESTRE)
    U.fereastra, fer = (lambda t=None: False), U.fereastra
    try:
        G_ = U.Geometru(d / "geometrie", Net(S), ceas=lambda: ceas[0], fus=fus)
        G_.lucreaza()
        s = json.loads((d / "geometrie" / "stare.json").read_text("utf-8"))
        assert s["stare"] == "merge" and s["piete"] == 9 and s["ora_facuta"] == ORE + 2 + INCEPUT and s["examen"] and len(s["examen"]["trimestre"]) >= 2 and 1 <= s["examen"]["nota"] <= 10 and s["invatat_din"] > 1500, s.get("examen")
        assert not s["bani"] and json.loads((d / "geometrie" / "semnale.json").read_text("utf-8"))["semnale"] == [] and (d / "geometrie" / "model.npz").is_file()
        assert not (d / "atelier" / "panou" / "coada.npz").exists(), "coada Atelierului nu se atinge"
        for h in range(3, 44):
            ceas[0] += 3600
            U.Geometru(d / "geometrie", Net(S), ceas=lambda: ceas[0], fus=fus).lucreaza()
        s = json.loads((d / "geometrie" / "stare.json").read_text("utf-8"))
        assert s["forme_24h"] > 0 and s["viu"]["n"] > 0 and len(s["examene"]) == 2 and all(-1 <= v <= 1 for v in s["semne"].values()), (s["forme_24h"], s["viu"])
        for x in s["acum"]:
            n = len(x["bare"])
            assert 40 <= n <= 130 and all(0 <= p[0] < n and np.isfinite(p[1]) for p in x["puncte"]) and (x["tinta"] - x["pret"]) * (1 if x["sens"] == "LONG" else -1) > 0 > (x["stop"] - x["pret"]) * (1 if x["sens"] == "LONG" else -1), x["tip"]
        import sqlite3
        R = sqlite3.connect(d / "geometrie" / "geometrie.db").execute("SELECT g, tf, piata, tip, COUNT(*) FROM forme GROUP BY 1, 2, 3, 4 HAVING COUNT(*)>1").fetchall()
        assert not R, "nicio formă scrisă de două ori"
        t = ceas[0]
        assert trader.formele(d, t) == s["scurte"] and trader.formele(d, t + 5 * 3600) == {}
        # cititorul: gol cât nu a trecut; apoi numai semnalele valabile, o singură dată
        c = Cititor({p: None for p in S}, d / "curajos", {"date": d})
        assert c.la_secunda(1000 * int(t)) == [] or c.la_secunda(1000 * int(t)) == ()
        z = {"id": "geo-1", "piata": S[1], "sens": -1, "pret": 40.0, "stop_pct": 1.5, "tinta_pct": 2.25, "mu_pb": 12.0, "sd_pb": 180.0, "valabil_pana": 1000 * (t + 60), "tine_pana": 1000 * (t + 86400), "de_ce": "Steag, pe o oră"}
        (d / "geometrie" / "semnale.json").write_text(json.dumps({"semnale": [z, {**z, "id": "geo-2", "piata": "PF_ALTAUSD"}, {**z, "id": "geo-3", "valabil_pana": 1000 * (t - 60)}]}), "utf-8")
        o = c.la_secunda(1000 * int(t) + 9000)
        assert len(o) == 1 and o[0].piata == S[1] and o[0].sens == -1 and o[0].stop_pb == 150 and c.la_secunda(1000 * int(t) + 19000) in ((), [])
    finally:
        U.MINIM, U.TRIMESTRE = vechi
        U.fereastra = fer
    # examenele din nopți vecine nu se adună; de la al treilea numărat încolo hotărăsc și formele alese pe viu
    s = {}
    for zi in range(62):
        s = U.sirul(s, True, 24 * zi)
        assert s["n"] == 1 + zi // 30, (zi, s)
    assert s["prima"] == 0 and U.sirul(s, False, 24 * 62)["n"] == 0 and U.sirul({"n": 0}, True, 5)["n"] == 1
    assert U.primeste(s, {"n": 200, "net_pct": .01}) and not U.primeste(s, {"n": 199, "net_pct": .5}) and not U.primeste(s, {"n": 900, "net_pct": -.01}) and not U.primeste(s, {"n": 0, "net_pct": None})
    assert not U.primeste({"n": 2}, {"n": 900, "net_pct": .5}) and not U.primeste(None, {"n": 900, "net_pct": .5})
    assert I.NUME[24:28] == ("tf_1", "tf_4", "tf_24", "sens") and I.NUME[44:49] == ("c_monede", "c_actiuni", "c_marfuri", "c_valute", "rang7") and len(I.NUME) == 63


def test_pe_harta():
    """Creierul geometric stă lângă simțuri, numai cât merge; ce îi lipsește nu strică harta."""
    import json
    import tempfile
    from pariuai.straturi import ecran as Ec
    d = Path(tempfile.mkdtemp())
    (d / "straturi").mkdir()
    (d / "geometrie").mkdir()
    L = [{"id": "grafic", "strat": 1}, {"id": "lume", "strat": 1}, {"id": "legatura_scurta", "strat": 2}]
    assert Ec.cu_geometria(L, d / "straturi", 1000) == L
    s = {"stare": "merge", "scris_la": 1000, "piete": 184, "forme_24h": 560, "invatat_din": 642977, "examen": {"nota": 4.9, "trecut": False}, "acum": [{"nume": "Steag în urcare", "piata": "PF_XBTUSD", "ceas": "4 ore"}]}
    (d / "geometrie" / "stare.json").write_text(json.dumps(s), "utf-8")
    H = Ec.cu_geometria(L, d / "straturi", 1500)
    g = H[2]
    assert [x["id"] for x in H] == ["grafic", "lume", "geometria", "legatura_scurta"] and g["umbra"] and "Steag în urcare pe BTC, 4 ore" in g["vede"] and "642.977 de forme. La examen a luat 4,9" in g["eticheta"], g
    assert Ec.cu_geometria(L, d / "straturi", 1000 + 4 * 3600) == L
    (d / "geometrie" / "stare.json").write_text(json.dumps({**s, "examen": None, "acum": []}), "utf-8")
    assert "umbra" in Ec.cu_geometria(L, d / "straturi", 1500)[2]


def test_rezultat():
    """Stopul, ținta, termenul; o oră care le atinge pe amândouă se socotește stop; nimic cât nu s-a încheiat."""
    from pariuai.geometrie import invata as I

    class P:
        t0, c, h, l = [0], [np.r_[100.0, np.full(40, 100.0)]], [np.r_[100.0, np.full(40, 100.2)]], [np.r_[100.0, np.full(40, 99.8)]]
    cost = I.COMISION + I.spread(5e6)
    r = I.rezultat(P, 0, 1, 1, 1.0, 5e6, 1)
    assert r[2] == "termen" and abs(r[0] + cost) < 1e-6 and I.rezultat(P, 0, 30, 1, 1.0, 5e6, 1) is None
    P.h[0][5] = 102.3
    r = I.rezultat(P, 0, 1, 1, 1.0, 5e6, 1)
    assert r[2] == "tinta" and abs(r[0] - 2.25 + cost) < 1e-6 and abs(r[1] - r[0] / 1.5) < 1e-6
    assert I.rezultat(P, 0, 1, -1, 1.0, 5e6, 1)[2] == "stop"
    P.l[0][5] = 98.0
    assert I.rezultat(P, 0, 1, 1, 1.0, 5e6, 1)[2] == "stop"


def test_lumea():
    """Cifrele zilelor nu privesc înainte: cu istoricul tăiat, zilele rămase au aceleași valori."""
    import tempfile
    from pariuai.atelier.panou import Panou
    from pariuai.geometrie import invata as I
    d = Path(tempfile.mkdtemp())
    panou_mic(d, 14)
    P = Panou(d / "atelier" / "panou")
    A = I.lumea(P)
    for q in (P.c, P.h, P.l, P.v):
        for m in range(len(P.S)):
            q[m] = q[m][:24 * 400 + 7]
    P.ora_max = 24 * 400 + 7
    B = I.lumea(P)
    for k in A:
        a, b = np.nan_to_num(A[k][:400]), np.nan_to_num(B[k][:400])
        assert np.allclose(a, b, atol=1e-6), k
    assert np.abs(A["rang7"]).max() == 1 and np.abs(A["latime7"]).max() <= 1
    L, X, q = I.cazuri(P, 1, 4, I.btc(P), lume=A)
    assert len(L) == len(X) > 50 and np.isfinite(X).all() and np.abs(X[:, 48:]).max() > 0


def test_reteaua():
    """Învață o regulă știută și o recunoaște pe cazuri noi."""
    from pariuai.geometrie import invata as I
    g = np.random.default_rng(3)
    X = g.normal(0, 1, (30000, len(I.NUME))).astype("f4")
    y = np.tanh(X[:, 30] * X[:, 27]) * .5 + g.normal(0, .5, len(X)).astype("f4")
    M = I.antreneaza(X[:24000], y[:24000], straturi=(24, 12), treceri=20, pas=4e-3, lot=1024, strange=1e-4)
    assert np.corrcoef(I.spune(M, X[24000:]), y[24000:])[0, 1] > .3


def test_marcaj():
    from pariuai.geometrie import lucru as U
    R = U.reusite()
    assert set(R) == {"1", "4", "24"} and all(t in G.TIPURI and len(v) == 4 for r in R.values() for t, v in r.items()) and U.incarca(Path(U.__file__).with_name("model.npz"))["medie"].shape == (63,)


def test_paznicul():
    """Pornește o dată pe oră, numai cu steag, niciodată în ferestrele P+V sau cât se testează o versiune."""
    import json
    import tempfile
    import threading
    import pariuai.geometrie as P
    r = Path(tempfile.mkdtemp())
    d = r / "date" / "geometrie"
    d.mkdir(parents=True)
    (r / "date" / "atelier" / "panou").mkdir(parents=True)
    t = 1_798_074_000 + 3600 * 2 + 80
    assert not P.de_facut(d, t)
    (r / "date" / "atelier" / "panou" / "baza_1.npz").write_bytes(b"x")
    assert P.de_facut(d, t) and not P.de_facut(d, t - 60)
    (d / "stare.json").write_text(json.dumps({"ora_facuta": int(t // 3600)}), "utf-8")
    assert not P.de_facut(d, t) and P.de_facut(d, t + 3600)
    ceas, pornite, op = [t + 3600 - 200], [], threading.Event()

    class Copil:
        returncode = 0

        def poll(self):
            return 0

    def porneste():
        pornite.append(ceas[0])
        (d / "stare.json").write_text(json.dumps({"ora_facuta": int(ceas[0] // 3600)}), "utf-8")
        return Copil()

    def acum():
        ceas[0] += 20
        if ceas[0] > t + 3600 * 6:
            op.set()
        return ceas[0]
    P.supravegheaza(r, d, op, porneste=porneste, pas_s=0, acum=acum)
    assert not pornite, "fără steag"
    (r / P.STEAG).write_text("1", "utf-8")
    op.clear()
    ceas[0] = t + 3600 - 200
    P.supravegheaza(r, d, op, porneste=porneste, pas_s=0, acum=acum)
    from pariuai.atelier import fereastra
    assert 4 <= len(pornite) <= 6 and not any(fereastra(x) for x in pornite), pornite


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
    print("Testele geometriei: toate trec")
