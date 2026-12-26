"""Simțurile făcute din bare (pariuai/straturi/simturi: bare, grafic, burse, multime): arhiva se citește corect, viu = istoric, nimic din viitor, luna de probă închisă, țintele. Fără internet, date inventate.
Rulare: python tests/test_straturi_simturi.py (sub un minut)."""
import atexit
import json
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
import numpy as np  # noqa: E402

from pariuai.straturi import comun as C, ecran as Ec, invatare as L_, retea as R, simturi as S, trecere as Tr  # noqa: E402
from pariuai.straturi.simturi import bare as B, burse, grafic, multime  # noqa: E402

SIMT = (grafic, burse, multime)
TMP = Path(tempfile.mkdtemp(prefix="simturi_"))
atexit.register(shutil.rmtree, TMP, True)                   # arhiva inventată nu rămâne pe disc
T_A, ZILE = C.t_utc("2026-05-01"), 34                        # destul cât o lună de trecut și câteva zile de socotit
T_B = T_A + ZILE * C.ZI
PIETE = B.piete()
ALESE = [i for i, p in enumerate(PIETE) if p.get("binance") and not p["scoasa"] and p["clasa"] == "moneda" and p["de_la"] < "2026-01-01"][:16] + [i for i, p in enumerate(PIETE) if p["clasa"] == "actiune" and p["binance"]][:5]


# ---------- o arhivă T1 inventată ----------
def _pune(d, nume, a, fel, dif=False):
    """Împachetarea din date_t1.py: întregi, diferențe, octeți pe planuri."""
    a = np.diff(np.asarray(a).astype("i8"), prepend=0) if dif else np.asarray(a)
    a = a.astype(fel)
    k = a.dtype.itemsize
    d[f"{nume}|{'d' if dif else 'n'}|{a.dtype.str[1:]}"] = a.view("u1").reshape(-1, k).T.copy() if k > 1 else a


def _inventeaza(g, piata_bara, n, btc=False):
    """Întregii unei piețe: prețul merge cu piața plus ale ei; volum, spot, primă, poziții, conturi."""
    r = .8 * piata_bara + (.0003 if btc else .0015) * g.standard_t(5, n)
    x = {"c": np.rint((np.log(50 + 100 * g.random()) + np.cumsum(r)) * 1e6), "ok": np.full(n, 5)}
    u = lambda s: np.abs(g.normal(0, s, n))
    v = 9 + g.random() * 4 + .5 * np.sin(np.arange(n) / 46) + g.normal(0, .5, n)
    x.update(o=g.integers(-3, 4, n), h=np.rint(u(.0008) * 5e4), l=np.rint(u(.0008) * 5e4), v=np.rint(v * 200), b=g.integers(60, 190, n), n=np.rint((v - 4) * 50), s=np.rint(np.log1p(u(.002) * 1e5) * 100), r1=np.rint(g.normal(0, 60, n)),
             v1=g.integers(20, 90, n), b1=g.integers(20, 230, n), vx=g.integers(60, 160, n), m1=np.rint(g.normal(0, 60, n)), oi=np.rint((14 + np.cumsum(g.normal(0, .002, n))) * 1e5), oi_ok=np.ones(n),
             ta=np.zeros(n), tp=np.zeros(n), ga=np.rint(np.clip(np.cumsum(g.normal(0, .004, n)), -1.5, 1.5) * 2000), pr_ok=np.ones(n), pc=np.rint(g.normal(-20, 30, n)), sc=np.rint(g.normal(5, 8, n)), sv=np.rint((v - 2) * 200), sb=g.integers(60, 190, n))
    x["ph"], x["pl"] = x["pc"] + g.integers(0, 30, n), x["pc"] - g.integers(0, 30, n)
    return x


TIP = {"c": ("<i4", 1), "ok": ("u1", 0), "o": ("<i2", 0), "h": ("<i2", 0), "l": ("<i2", 0), "v": ("<i2", 0), "b": ("u1", 0), "n": ("<i2", 0), "s": ("<i2", 0), "r1": ("<i2", 0), "v1": ("u1", 0), "b1": ("u1", 0), "vx": ("u1", 0), "m1": ("<i2", 0),
       "oi": ("<i4", 1), "oi_ok": ("u1", 0), "ta": ("<i4", 1), "tp": ("<i4", 1), "ga": ("<i4", 1), "pr_ok": ("u1", 0), "ph": ("<i2", 0), "pl": ("<i2", 0), "pc": ("<i2", 0), "sc": ("<i2", 0), "sv": ("<i2", 0), "sb": ("u1", 0)}


def _arhiva():
    """Fișiere în forma adevărată; o monedă listată la mijloc, una fără spot, una cu o zi fără primă și cu pozițiile lipsă la început, una moartă înainte de sfârșit."""
    g, n = np.random.default_rng(5), ZILE * B.B_ZI
    piata = {0: .0012 * g.standard_t(5, n), 1: .0008 * g.standard_t(5, n)}
    brut = {}
    for j, i in enumerate(ALESE):
        x = _inventeaza(g, piata[int(PIETE[i]["clasa"] != "moneda")], n, j == 0)
        a, b = (12 * B.B_ZI + 100, n) if j == 5 else (0, n - 900) if j == 6 else (0, n)
        if j == 3:
            x["pr_ok"][2000:2288] = 0
            for k in ("ph", "pl", "pc"):
                x[k][2000:2288] = 0
            x["oi"][:700], x["oi_ok"][:700], x["ga"][:700] = B.LIPSA4, 0, B.LIPSA2
        d = {}
        for k, (tip, dif) in TIP.items():
            if j == 4 and k in ("sc", "sv", "sb"):
                continue
            _pune(d, k, x[k][a:b], tip, bool(dif))
        T = np.arange(T_A + 8 * 3600, T_A + b * 300, 4 * 3600 if j % 2 else 8 * 3600)
        T = T[T >= T_A + a * 300]
        x["fin"] = (T + .003, np.full(len(T), 4.0 if j % 2 else 8.0), np.round(g.normal(.5e-4, 1e-4, len(T)), 8))
        d.update({"fin_t|n|i8": np.rint(x["fin"][0] * 1000).astype("<i8"), "fin_h|n|f4": x["fin"][1].astype("<f4"), "fin_r|n|f8": x["fin"][2], "t0|n|i8": np.array([(T_A + a * 300) * 1000], "<i8")})
        f = TMP / "momente/b5/2026" / f"{PIETE[i]['binance']}.npz"
        f.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(f, **d)
        brut[i] = (x, a, b)
    return brut


BRUT = _arhiva()
MAG = B.Magazie.construieste(TMP / "magazie", TMP / "momente", T_A, T_B)
IST = B.Istoric(TMP / "magazie")


class _Bare(dict):
    pass


class Clipa:
    """Ce dă procesul viu la clipa t (VIU.md): barele T1 brute, ultima terminată la t, fără prima ultimei bare (vine după un minut); decontările știute."""

    def __init__(self, t, muta=0):
        self.t, self.muta = int(t), muta
        self.piete = [PIETE[i] for i in ALESE]
        self.M = len(ALESE)
        self.finantare = [tuple(v[BRUT[i][0]["fin"][0] <= t] for v in BRUT[i][0]["fin"]) for i in ALESE]
        self.cereri = []

    def bare(self, n):
        self.cereri.append(n)
        k = (self.t - T_A) // 300                            # câte bare sunt gata
        loc = np.arange(k - n, k)
        o = _Bare()
        o.t = T_A + 300 * (loc + 1)
        for c, (tip, dif) in TIP.items():
            if c in ("ta", "tp"):
                continue
            x = np.full((n, self.M), B.LIPSA4 if c in ("c", "oi") else B.LIPSA2 if c in ("ga", "sc") else 0, "i8")
            for j, i in enumerate(ALESE):
                y, a, b = BRUT[i]
                e = (loc >= a) & (loc < b)
                if not (j == 4 and c in ("sc", "sv", "sb")):
                    x[e, j] = y[c][loc[e]].astype("i8")
            if c in ("pr_ok", "ph", "pl", "pc"):
                x[-1] = 0
            o[c] = x
        return o


def _viu(s, c):
    """Ce dă simțul pe viu, cu rezerva lipită după intrările obișnuite, ca în `simturi.tot`."""
    d = s.intrari(c)
    assert d["X"].shape == (len(ALESE), len(s.INTRARI["propriu"])) and d["rezerva"].shape == (len(ALESE), len(s.REZERVA))
    return {**d, "X": np.concatenate([d["X"], d["rezerva"]], 1)}


def _aproape(a, b, unde):
    a, b = np.asarray(a, "f8"), np.asarray(b, "f8")
    assert (np.isfinite(a) == np.isfinite(b)).all(), f"{unde}: lipsesc în locuri diferite"
    d = np.nanmax(np.abs(a - b), initial=0)
    assert d < 1e-6, f"{unde}: diferență de {d:.2g}"


# ---------- testele ----------
def test_piete():
    """Lista: o piață o singură dată, BTC și ETH primele, cele vii întâi, clasele cunoscute; dublurile arată spre piața de la care învață."""
    P, F = PIETE, B.fisa(PIETE)
    assert P[0]["baza"] == "BTC" and P[1]["baza"] == "ETH" and F["btc"] == 0 and F["eth"] == 1
    vii = [p for p in P if not p["scoasa"]]
    assert vii == P[:len(vii)] and len(vii) >= 190 and all(p["pana_la"] is None for p in vii) and all(p["pana_la"] for p in P[len(vii):])
    n = {p["simbol"] for p in P}
    assert all(p["dublura"] in n for p in P if "dublura" in p)
    fara = [p["binance"] for p in P if p.get("binance") and "dublura" not in p]
    assert len(fara) == len(set(fara)), "același contract Binance de două ori, fără semn de dublură"
    v = B.vii(F, [C.t_utc("2026-08-01"), C.t_utc("2025-01-15")])
    assert v[0, 0] and v[0].sum() > 150 and v[1].sum() > 200


def test_arhiva():
    """Ce se citește din arhivă = ce s-a pus în ea; lipsa rămâne lipsă; luna de probă nu se citește."""
    for j, i in enumerate(ALESE):
        x, a, b = BRUT[i]
        d = B.citeste_t1(TMP / "momente", PIETE[i]["binance"], T_A, T_B)
        for k in ("c", "h", "v", "b", "oi", "vx"):
            assert np.array_equal(d[k][a:b], x[k][a:b].astype(d[k].dtype)), (j, k)
        assert (d["c"][:a] == B.LIPSA4).all() and (d["c"][b:] == B.LIPSA4).all() and (d["v"][:a] == 0).all()
        if j == 3:
            assert (d["pc"][2000:2288] == B.LIPSA2).all() and np.isnan(B.desface("ga", d["ga"][:700])).all() and np.isnan(B.desface("oi", d["oi"][:700])).all()
        if j == 4:
            assert (d["sc"] == B.LIPSA2).all() and not d["sv"].any()
        # finanțarea: se află la 5 minute după decontare, iar până la următoarea rămâne aceeași
        T, ore, r = x["fin"]
        t = T_A + 300 * (1 + np.arange(ZILE * B.B_ZI))
        k = int((T[3] // 60 * 60 - T_A) // 300) - 1          # bara care se termină la decontare
        assert d["fr"][k] == np.rint(r[2] * 1e6) and d["fr"][k + 1] == np.rint(r[3] * 1e6) and d["fa"][k + 1] == 5 and d["fa"][k] == ore[3] * 60 and t[k] == int(T[3])
    assert B.citeste_t1(TMP / "momente", "NUEXISTAUSDT", T_A, T_B) is None
    for f in (lambda: B.citeste_t1(TMP / "momente", "BTCUSDT", T_A, C.T_PROBA + 300), lambda: B.Magazie.construieste(TMP / "nu", TMP / "momente", T_A, C.T_PROBA + 300),
              lambda: B.scrie_tintele(TMP / "nu", IST, C.T_PROBA, C.T_PROBA + C.ZI), lambda: B.intrari_istoric(IST, grafic, C.T_PROBA, C.T_PROBA + C.ZI)):
        try:
            f()
        except C.Sigilat:
            continue
        raise AssertionError("luna de probă s-a deschis fără amprentă")


def test_viu_ca_in_istoric():
    """La același t, din clipa vie ies aceleași intrări, aceleași s, beta, sf ca din istoric, la pornire rece și apoi minut după minut, peste o oră și peste miezul nopții."""
    d0 = T_A + 31 * C.ZI
    q = {d: IST.zi(d) for d in (d0 - C.ZI, d0)}
    G = {(s.ID, d): S.tot(s, x) for d, x in q.items() for s in SIMT}
    loc = [int(np.flatnonzero(IST.index == i)[0]) for i in ALESE]
    B._VIU.clear()
    n = 0
    for t in list(range(d0 - 7200, d0 + 9001, 300)) + [d0 + 86400 - 900, d0 + 86400]:
        c = Clipa(t)
        a, X = dict(zip(("s", "beta", "sf"), B.abateri(c))), {s.ID: _viu(s, c) for s in SIMT}
        if t % 900:
            continue
        n += 1
        d = d0 if t > d0 else d0 - C.ZI
        k = int(np.flatnonzero(q[d].tr == t)[0])
        for nume in ("s", "beta", "sf"):
            _aproape(a[nume], getattr(q[d], nume)[k][loc].astype("f4"), f"{nume} la {t - d0}")
        for s in SIMT:
            x, xf, ok = G[s.ID, d]
            _aproape(X[s.ID]["X"], x[k][loc], f"{s.ID} la {t - d0}")
            _aproape(X[s.ID]["Xf"], xf[k], f"{s.ID}, partea clasei, la {t - d0}")
            assert (X[s.ID]["ok"] == ok[k][loc]).all()
            assert X[s.ID]["X"].shape == (len(ALESE), len(S.toate(s)["propriu"])) and X[s.ID]["Xf"].shape == (4, len(s.INTRARI["factor"]))
        assert sum(x > 400 for x in c.cereri) <= (2 if n == 1 and t == d0 - 7200 else 1), c.cereri      # luna întreagă se desface numai la pornire; în rest, o singură privire: s-a schimbat ceva în ea?
    assert n > 15
    # moneda listată la mijloc, cea fără spot și cea moartă: stările lor
    ok = q[d0].gata[50][loc]
    assert ok[5] and not ok[6] and ok[4] and np.isnan(G["burse", d0][0][50, loc[4], burse.PROPRIU.cod.index("gs_60")])


def test_barele_vin_mai_tarziu():
    """Pe viu, luna de bare se umple după ce procesul a pornit, un gol se cere din urmă, o lumânare se îndreaptă, decontările vin la urmă. Orele socotite înainte de ele se refac: la primul multiplu de 5
    minute de după sosire, intrările sunt exact cele din istoric."""
    d0 = T_A + 31 * C.ZI
    q = IST.zi(d0)
    G, loc = {s.ID: S.tot(s, q) for s in SIMT}, [int(np.flatnonzero(IST.index == i)[0]) for i in ALESE]
    gol = {"c": B.LIPSA4, "oi": B.LIPSA4, "sc": B.LIPSA2, "ga": B.LIPSA2}

    class Umplere(Clipa):
        """Aceeași clipă, văzută cât barele nu au venit toate: `strica(câmp, sfârșitul barelor, tabloul)`."""
        strica, fara_fin = None, False

        def __init__(self, t):
            super().__init__(t)
            if self.fara_fin:
                self.finantare = [(np.zeros(0),) * 3 for _ in self.finantare]

        def bare(self, n):
            o = super().bare(n)
            for k in o:
                type(self).strica(k, o.t, o[k])
            return o

    def la_fel(t, unde):
        c = Clipa(t)
        k = int(np.flatnonzero(q.tr == t)[0])
        for nume, x in zip(("s", "beta", "sf"), B.abateri(c)):
            _aproape(x, getattr(q, nume)[k][loc].astype("f4"), f"{unde}: {nume}")
        for s in SIMT:
            r = _viu(s, c)
            _aproape(r["X"], G[s.ID][0][k][loc], f"{unde}: {s.ID}")
            _aproape(r["Xf"], G[s.ID][1][k], f"{unde}: {s.ID}, partea clasei")

    def umplere(k, t, x):                                    # jumătate din piețe fără ultimele două zile, una fără nimic, spotul încă nevenit
        x[np.ix_(t > d0 - 2 * C.ZI, np.arange(len(ALESE)) % 2 == 0)] = gol.get(k, 0)
        x[:, 3] = gol.get(k, 0)
        if k in ("sc", "sv", "sb"):
            x[:] = gol.get(k, 0)

    def lumanare(k, t, x):                                   # o bară goală acum trei ore și una acum două zile, apoi venite cu adevărat
        for j, inapoi in ((1, 10800), (2, 2 * C.ZI + 600)):
            i = t == d0 + 14400 - inapoi
            x[i, j] = {"c": x[i, j], "v": 0, "n": 0, "ok": 5}.get(k, x[i, j])

    def un_pret(k, t, x):                                    # o singură închidere, puțin altfel: trebuie să se vadă și ora de după ea
        if k == "c":
            x[t == d0 + 18000, 4] += 40
    for unde, t, strica, fara_fin in (("umplerea de la pornire", d0 + 7200, umplere, True), ("o lumânare îndreptată", d0 + 14400, lumanare, False), ("o închidere îndreptată", d0 + 21600, un_pret, False)):
        if unde == "umplerea de la pornire":
            B._VIU.clear()
        Umplere.strica, Umplere.fara_fin = staticmethod(strica), fara_fin
        for u in (t - 600, t - 540, t - 300):                # la multiplu de 5 și între ele
            c = Umplere(u)
            B.abateri(c)
            for s in SIMT:
                s.intrari(c)
        la_fel(t, unde)
    B._VIU.clear()


def test_nimic_din_viitor():
    """Dacă schimb tot ce urmează după t, intrările, s, beta și sf ale rândurilor de până la t nu se mișcă; iar poziția deschisă din bara de după t nu se vede."""
    d0 = T_A + 30 * C.ZI
    x = IST.m.felie(d0 - C.ZI - 3600, d0 + C.ZI)
    r = np.flatnonzero((x["t"] > d0) & (x["t"] % 900 == 0))[:40]
    A = B.Cadru(x, *IST.ore(d0 + C.ZI), IST.F, r)
    y = {k: v.copy() for k, v in x.items()}
    g = np.random.default_rng(0)
    for k in y:
        if k != "t":
            y[k][r[-1] + 1:] = y[k][r[-1] + 1:] * 1.7 + g.random()
    ot, O = IST.ore(d0 + C.ZI)
    O = {k: np.where((ot > x["t"][r[-1]])[:, None], v * 3 + 1, v) for k, v in O.items()}
    E = B.Cadru(y, ot, O, IST.F, r)
    for k in ("s", "beta", "sf"):
        assert np.array_equal(getattr(A, k), getattr(E, k), equal_nan=True), k
    for s in SIMT:
        for a, b in zip(S.tot(s, A), S.tot(s, E)):
            assert np.array_equal(a, b, equal_nan=True), s.ID


def test_tinte():
    """r0, r1, factorul și beta: socotite de mână pe câteva rânduri; mișcarea proprie în abateri are mărimea 1; țintele care ating luna de probă lipsesc."""
    d0 = T_A + 30 * C.ZI
    q, V = IST.zi(d0), IST.viitor(d0)
    y = B.tinte(q, V)
    c = B.desface("c", np.asarray(IST.m.x["c"])).T
    for k in (0, 17, 95):
        i = int((q.tr[k] - T_A) // 300) - 1
        for j, h in enumerate(C.ORIZONTURI):
            _aproape(y["r0"][k, :, j], c[i + h // 5] - c[i], "r0")
            _aproape(y["r1"][k, :, j], c[i + 1 + h // 5] - c[i + 1], "r1")
            m = (q.F["grup"] == 0) & np.isfinite(y["r0"][k, :, j]) & np.isfinite(q.s[k, :, j])
            s = q.s[k, m, j]
            w = 1 / np.maximum(s, .3 * np.median(s))
            assert abs((np.clip(y["r0"][k, m, j], -6 * s, 6 * s) * w).sum() / w.sum() - y["f"][k, 0, j]) < 1e-9
    # scorul viu socotește factorul la fel
    f = B.factor_viu(y["r0"], q.s, q.F["clasa"])
    assert np.nanmax(np.abs(f - y["f"])) < 1e-9
    e = (y["r0"] - q.beta * y["f"]) / q.s
    sd = np.nanstd(e[:, q.gata[0]], (0, 1))
    assert (sd[:3] > .5).all() and (sd[:3] < 1.4).all(), sd
    a = q.Z.beta[[int(np.flatnonzero(IST.index == i)[0]) for i in ALESE[:4]]]
    assert (a > .3).all() and (a < 2).all(), a                # toate monedele inventate merg cu piața
    # fișierele: aceleași rânduri peste tot, în forma comună
    L, de, la = [], T_A + 29 * C.ZI + 900, T_A + 32 * C.ZI
    B.scrie_tintele(TMP / "tinte", IST, de, la, spune=L.append)
    T, T1 = C.citeste_tinte(TMP / "tinte", primul_minut=False), C.citeste_tinte(TMP / "tinte")
    assert len(L) == 2 and T["t"].min() == de and T["t"].max() == la - 900 and (np.diff(C.cheie(T["t"], T["piata"])) > 0).all() and np.isfinite(T["s"]).all()
    k, j = int(np.flatnonzero((T["t"] == q.tr[17]) & (T["piata"] == ALESE[1]))[0]), int(np.flatnonzero(IST.index == ALESE[1])[0])
    assert np.allclose(T["r0"][k], y["r0"][17, j], rtol=6e-4, atol=6e-8) and np.allclose(T["f"][k], y["f"][17, j], rtol=6e-4, atol=6e-8) and np.allclose(T["s"][k], q.s[17, j], rtol=6e-4)
    assert np.allclose(T1["r0"][k], y["r0"][17, j] - y["e1"][17, j], rtol=2e-3, atol=2e-6) and np.allclose(T1["f"][k], y["f"][17, j] - y["fe1"][17, j], rtol=2e-3, atol=2e-6)      # cititorul comun scade primul minut
    P, G = B.intrari_istoric(IST, multime, de, la)
    assert np.array_equal(P["t"], T["t"]) and np.array_equal(P["piata"], T["piata"]) and P["X"].dtype == np.int16 and set(G["clasa"]) <= {0, 1, 3} and (np.diff(G["t"] * 8 + G["clasa"]) > 0).all()
    assert np.nanmax(np.abs(np.where(P["X"][k] == B.LIPSA2, np.nan, P["X"][k] * B.SCARA_X) - S.tot(multime, q)[0][17, j])) <= B.SCARA_X / 2 + 1e-6
    # ce trece în luna de probă se șterge
    t = np.array([C.T_PROBA - 900 * 4])
    f = C.scrie_tinte(TMP / "margine", t, [0], *[np.full((1, 5), .01)] * 6)[0]
    r = np.load(f)["r0"][0]
    assert np.isfinite(r[:3]).all() and np.isnan(r[3:]).all()


def test_contract_inghetat():
    """O piață cu lumânări, dar fără tranzacții (RAYUSDT după scoatere), nu intră în factor, nu are abatere și nu dă rânduri; una aproape nemișcată nu ia factorul pe seama ei."""
    d0 = T_A + 30 * C.ZI
    x = IST.m.felie(d0 - C.ZI - 3600, d0 + C.ZI)
    ot, O = IST.ore(d0 + C.ZI)
    r = np.flatnonzero((x["t"] > d0) & (x["t"] % 900 == 0))
    j = 7
    y, P = {k: v.copy() for k, v in x.items()}, {k: v.copy() for k, v in O.items()}
    for k in ("n", "v", "sv"):
        y[k][:, j] = 0
    y["c"][:, j], P["c"][:, j], P["r"][:, j], P["rv"][:, j], P["nb"][:, j], P["qv"][:, j] = 3.0, 3.0, 0, 0, 0, 0
    a, b = B.Cadru(x, ot, O, IST.F, r), B.Cadru(y, ot, P, IST.F, r)
    assert a.gata[:, j].all() and not b.gata[:, j].any() and np.isnan(b.s[:, j]).all() and b.Z.w[j] == 0
    assert np.allclose(a.sf_g[:, 0], b.sf_g[:, 0], rtol=.35) and np.allclose(a.Z.beta[:3], b.Z.beta[:3], rtol=.35)
    s, m = np.array([1e-6, .01, .01, .01, .02]), np.ones(5, bool)
    assert abs(B.factor(np.array([0, .01, .01, .01, .01]), s, np.zeros(5, int), m)[0] - .01 * (3 / .01 + 1 / .02) / (1 / .003 + 3 / .01 + 1 / .02)) < 1e-12


def test_nume():
    """Fiecare intrare are un nume pe românește, scurt, fără cuvinte interzise; câte intrări are fiecare simț."""
    for s, (a, b) in ((grafic, (30, 48)), (burse, (30, 48)), (multime, (25, 40))):
        assert s.ID in C.SIMTURI and a <= len(s.PROPRIU) <= b, (s.ID, len(s.PROPRIU))
        for L in s.LISTE.values():
            assert len(set(L.om)) == len(L.om), [x for x in L.om if L.om.count(x) > 1]
            for om in L.om:
                assert 5 < len(om) < 80 and not re.search(r"ghic|_|\bret\b", om), om


def test_rezerva():
    """Intrările de rezervă: 4–7 la fiecare simț, după cele obișnuite, în grupul lor, fiecare cu nume, unitate și o propoziție pentru pagină; aceleași în `rezerva.json`."""
    J = json.loads((RAD / "pariuai/straturi/simturi/rezerva.json").read_text(encoding="utf-8"))
    assert list(J) == [s.ID for s in SIMT] and S.toate(type("M", (), {"INTRARI": {"propriu": ["a"]}})) == {"propriu": ["a"]}
    q = IST.zi(T_A + 30 * C.ZI)
    for s in SIMT:
        r, t = s.REZERVA, S.toate(s)["propriu"]
        assert 4 <= len(r) <= 7 and set(r.grup) == {C.PRIMITE} and C.PRIMITE not in s.PROPRIU.grup + s.FACTOR.grup and t == s.PROPRIU.cod + r.cod and len(set(t)) == len(t)
        assert len(set(s.PROPRIU.om + r.om)) == len(t) and all(5 < len(om) < 80 and not re.search(r"ghic|_|\bret\b", om) for om in r.om), r.om
        assert list(s.PROPOZITII) == r.cod and all(40 < len(x) < 200 and x.endswith(".") and not re.search("ghic", x) for x in s.PROPOZITII.values())
        assert J[s.ID] == [{"cod": c, "om": om, "propozitie": s.PROPOZITII[c]} for c, om in zip(r.cod, r.om)]
        L = S.listele(s)["propriu"]
        assert L.cod == t and len(L.grup) == len(L.om) == len(t) and s.LISTE["propriu"] is s.PROPRIU and len(s.PROPRIU) == len(t) - len(r)      # lista obișnuită nu se atinge
        X, Xf, ok = s.din_cadru(q)
        Y, Yf, ok2 = S.tot(s, q)
        assert np.array_equal(X, Y[..., :len(s.PROPRIU)], equal_nan=True) and np.array_equal(Xf, Yf, equal_nan=True) and np.array_equal(ok, ok2)
        z = Y[ok][:, len(s.PROPRIU):]
        spune = [n for n, k, e in zip(r.cod, np.isfinite(z).mean(0), np.nanstd(z, 0)) if k > .5 and e > 1e-3]
        assert set(r.cod) - set(spune) <= {"arc_1z"}, (s.ID, set(r.cod) - set(spune))      # în lumea inventată fiecare spune ceva; numai liniște mai mare decât a săptămânii nu e în ea


def test_gena_cu():
    """Un creier vede rezerva numai prin gena `cu`, și numai intrările numite acolo; `fara` scoate grupuri ca înainte. Numele necunoscut se spune, nu se trece cu vederea."""
    for s in SIMT:
        L = S.listele(s)["propriu"]
        n, r = len(s.PROPRIU), s.REZERVA.cod
        ia = lambda g: L_.coloanele(L.cod, L.grup, g)
        assert ia(None) == ia({}) == ia({"cu": []}) == list(range(n)) and ia({"cu": [r[2], r[0]]}) == [*range(n), n, n + 2]
        g0 = L.grup[0]
        assert ia({"fara": [g0], "cu": [r[1]]}) == [j for j in range(n) if L.grup[j] != g0] + [n + 1]
        P = {"t": np.arange(3) * 900 + T_A, "piata": np.zeros(3, int), "X": np.zeros((3, len(L)), "f4"), "nume": L.cod, "grup": L.grup}
        try:
            L_.simt(s.ID, P, TMP / "nu", np.zeros(1, int), gene={"cu": ["nu_exista"]}, spune=None)
        except ValueError as e:
            assert "nu_exista" in str(e)
        else:
            raise AssertionError("o intrare necunoscută a trecut")
    assert L_.coloanele(["a", "b"], ["x", "y"], {"cu": ["q"]}) == [0, 1]      # partea clasei nu are rezervă


def _creier(id_, nume, grup, zar):
    g = np.random.default_rng(zar)
    d = len(nume)
    W = [[(g.normal(size=(d, 6)), g.normal(size=6)), (g.normal(size=(6, 10)) / 10, np.zeros(10))]]
    return R.parte(nume, grup, np.zeros(d), np.ones(d), W)


def test_un_creier_fara_rezerva_ramane_cum_era():
    """Același model, încărcat și hrănit cu lista întreagă: aceleași cifre, bit cu bit. Unul cu gena `cu` își ia singur coloanele primite, prin trecerea vie adevărată, iar pagina știe de unde."""
    d0 = T_A + 31 * C.ZI
    B._VIU.clear()
    c = Clipa(d0 + 4500)
    c.clasa, c.trecut, c.trecut_legaturi, c.ordine, c.oracol = C.clase(c.piete), None, None, None, None
    c.s, c.beta, c.sf = B.abateri(c)
    d = TMP / "modele_rezerva"
    for s in SIMT:
        L, F, n = S.listele(s)["propriu"], s.FACTOR, len(s.PROPRIU)
        cu = [n, n + 2]                                      # copilul a primit prima și a treia; din cele obișnuite nu mai vede primul grup
        loc = [j for j in range(n) if L.grup[j] != L.grup[0]] + cu
        for fel, ix in (("vechi", list(range(n))), ("copil", loc)):
            K = R.creier(s.ID, "simt", {"propriu": _creier(s.ID, [L.cod[j] for j in ix], [L.grup[j] for j in ix], 3), "factor": _creier(s.ID, F.cod, F.grup, 4)})
            R.salveaza(d / fel / f"{s.ID}.npz", K)
            x = _viu(s, c)
            Tq = Tr.Trecere(d / fel, len(ALESE), {s.ID: s}, None, {}, lambda m: None)
            i = C.SIMTURI.index(s.ID)
            cr = Tq.simturi[i]
            cr.incarca(d / fel)
            m, ls, ok = Tq._un_simt(cr, c)
            assert cr.stare == "gandeste", (cr.stare, cr.text)
            K0 = R.incarca(d / fel / f"{s.ID}.npz")          # fără liste: primește exact coloanele lui
            a, b, o = R.calculeaza(K0, x["X"][:, ix], x["ok"], x["Xf"], c.clasa, c.beta, c.s, c.sf)
            assert np.array_equal(np.where(o, a, np.nan)[ok], m[ok]) and np.array_equal(np.where(o, b, np.nan)[ok], ls[ok]) and ok.sum() > 20, (s.ID, fel)
            assert cr.X.shape == (len(ALESE), len(L)) and np.array_equal(cr.X, x["X"], equal_nan=True)      # ce se păstrează pentru noapte: și rezerva
            J = R.pentru_ecran(cr.C)["parti"]
            assert [q["i"] for q in J["propriu"]["intrari"]] == ix and J["propriu"]["coloane"] == len(L) and J["factor"]["coloane"] == len(F)
            if fel == "copil":
                assert [q["grup"] for q in J["propriu"]["intrari"]][-2:] == [C.PRIMITE] * 2
            # ce primește pagina prin adresele ei: coloanele cum le dă codul, fiecare cu unitatea ei
            dp = TMP / f"pagina_{fel}_{s.ID}"
            shutil.copytree(d / fel, dp / "modele")
            Ec.scrie(dp / "valori.json", Ec._json(Ec.valori(Tq)))
            cod, corp, _ = Ec.raspuns_retea(dp, s.ID)
            Q = json.loads(corp)["parti"]["propriu"]
            assert cod == 200 and [q["i"] for q in Q["intrari"]] == ix and Q["coloane"] == len(L) and all(q["valoare"] == s.VALORI["propriu"][q["nume"]] for q in Q["intrari"])


def test_noaptea():
    """`istoric`: lunile lipsă se socotesc din arhivă și rămân scrise; a doua oară se citesc; aceleași rânduri ca la învățatul de aici. Fără arhivă și fără rânduri: nimic, nu eroare."""
    import os
    d, a, b = TMP / "statie", T_A + 27 * C.ZI, T_A + 32 * C.ZI + 900
    statie, B.T1_STATIE = B.T1_STATIE, TMP / "nicaieri"      # pe stație arhiva adevărată există: proba nu se uită la ea
    try:
        assert multime.istoric(d, a, b) == (None, None)
    finally:
        B.T1_STATIE = statie
    os.environ["STRATURI_T1"] = str(TMP / "momente")
    try:
        P, G = multime.istoric(d, a, b)
        t = {f: f.stat().st_mtime_ns for f in d.rglob("*.npz")}
        P2, _G = multime.istoric(d, a, b)
    finally:
        del os.environ["STRATURI_T1"]
    assert t == {f: f.stat().st_mtime_ns for f in d.rglob("*.npz")} and len(t) >= 4 and np.array_equal(P["X"], P2["X"])
    Q, F = B.intrari_istoric(IST, multime, a, b)
    assert np.array_equal(P["t"], Q["t"]) and np.array_equal(P["piata"], Q["piata"]) and P["nume"] == Q["nume"] == S.toate(multime)["propriu"] and P["grup"][-1] == C.PRIMITE and np.allclose(P["scara"], B.SCARA_X)
    n = len(multime.PROPRIU)                                 # rezerva se uită la 28 de zile de ore: în prima lună a arhivei contează puțin și unde începe ea
    assert np.array_equal(P["X"][:, :n], Q["X"][:, :n]) and np.abs(P["X"][:, n:].astype(int) - Q["X"][:, n:]).max() <= 12
    assert np.array_equal(G["t"], F["t"]) and np.array_equal(G["clasa"], F["clasa"]) and np.array_equal(G["X"], F["X"])


def test_cifra_pe_ecran():
    """Cum se scrie valoarea unei intrări: numai pentru intrări care există, în formele știute de pagină; câteva socotite de la capăt."""
    forme = {"exp": 3, "ln1p": 3, "lin": 3, "semn": 3, "da_nu": 1}
    for s in SIMT:
        assert set(s.VALORI) == set(s.LISTE)
        for p, V in s.VALORI.items():
            assert set(V) == set(S.toate(s)[p]), (s.ID, p, set(V) ^ set(S.toate(s)[p]))      # fiecare intrare cu unitatea ei: din ea se face amprenta
            assert all(len(v) == forme[v[0]] and (len(v) == 1 or (v[1] > 0 and not re.search("ghic", v[2]))) for v in V.values())
    q = IST.zi(T_A + 30 * C.ZI)
    G, U = (dict(zip(s.PROPRIU.cod, np.moveaxis(s.din_cadru(q)[0], -1, 0))) for s in (grafic, multime))
    v = q.suma_o("qv", 168) / np.maximum(q.suma_o("nh", 168), 1) * 24 / 1e6
    assert np.allclose(30 * np.exp(G["vol_nivel"][50, 0]), v[50, 0], rtol=.02) and np.allclose(np.exp(U["ls_cat"][50, 0]), np.exp(q.B["ga"][q.r[50], 0]), rtol=1e-5)
    assert np.allclose(5.09 * np.exp(G["zb_nivel"][50, 0]), 100 * np.sqrt(q.v7[50, 0] * 288), rtol=.01) and np.allclose(8 * np.exp(U["fin_interval"][50, :2]), q.B["fh"][q.r[50], :2])


def test_viteza_pe_viu():
    """Toate cele trei simțuri, pentru un minut: mult sub 200 ms fiecare."""
    c = Clipa(T_A + 32 * C.ZI + 4500)
    B.abateri(c)
    t0 = time.perf_counter()
    c = Clipa(T_A + 32 * C.ZI + 4800)
    for s in SIMT:
        s.intrari(c)
    assert time.perf_counter() - t0 < 1.0


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            t0 = time.time()
            f()
            print(f"  {n}: bun ({time.time() - t0:.1f} s)")
    print("toate bune")
