"""Creșterea creierelor, noaptea (pariuai/straturi/crestere): paznicul din motor, familia și planul, arhiva zilelor vii, țintele și rândurile lor, paza de pe viu, dirijorul cu opriri și reluări, o noapte
adevărată cu lucrători adevărați pe piețe inventate. Fără internet; niciun profit nu se citește din datele acestea.
Rulare: python tests/test_straturi_crestere.py (vreo două minute)."""
import json
import os
import random
import shutil
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
TMP = Path(tempfile.mkdtemp(prefix="crestere_"))
os.environ.setdefault("PARIUAI_DATA", str(TMP / "date_nefolosite"))
import numpy as np  # noqa: E402

from pariuai.oracol.unelte import fus_ro  # noqa: E402
from pariuai.straturi import comun as K, invatare as L, retea as R, scor as Sc  # noqa: E402
from pariuai.straturi import crestere as Cr  # noqa: E402
from pariuai.straturi.bare_vii import MORT, TIPURI, Cinci  # noqa: E402
from pariuai.straturi.crestere import arhiva as A, dirijor as D, familia as F, lucru as Lu, paza as Pz, unelte as U  # noqa: E402
from pariuai.straturi.simturi import bare as B, burse, grafic  # noqa: E402

PIETE = B.piete()


def dosar(nume) -> Path:
    d = TMP / nume
    d.mkdir(parents=True)
    return d


def ro(zi, ora) -> int:
    """Clipa zilei și orei date, pe ceasul României."""
    t = K.t_utc(f"{zi} {ora}")
    return t - fus_ro(t)


# ---------- paznicul ----------
def test_cand_e_noapte():
    for zi in ("2026-12-27", "2026-07-10"):                  # iarna și vara
        assert Cr.noaptea(ro(zi, "01:09")) is None and Cr.noaptea(ro(zi, "06:30")) is None and Cr.noaptea(ro(zi, "07:14")) is None and Cr.noaptea(ro(zi, "23:50")) is None
        assert Cr.noaptea(ro(zi, "01:10")) == Cr.noaptea(ro(zi, "04:44")) == Cr.noaptea(ro(zi, "06:29")) == ro(zi, "06:30") and Cr.noaptea(ro(zi, "07:15")) == Cr.noaptea(ro(zi, "14:00")) == ro(zi, "23:50")
        assert Cr.e_ziua(ro(zi, "23:50")) and not Cr.e_ziua(ro(zi, "06:30"))


def test_steagul():
    d = dosar("steag")
    assert not Cr.activa(d), "fără steagul straturilor nu pornește"
    (d / "STRATURI").write_text("1", encoding="utf-8")
    assert Cr.activa(d), "pornită odată cu straturile"
    for text, da in (("0 oprită până luni", False), ("1", True), ("\ufeff0", False)):
        (d / Cr.STEAG).write_text(text, encoding="utf-8")
        assert Cr.activa(d) == da, text
    (d / "STRATURI").write_text("0", encoding="utf-8")
    (d / Cr.STEAG).write_text("1", encoding="utf-8")
    assert not Cr.activa(d)
    assert not any(x.is_dir() and x.name.lower() == Cr.STEAG.lower() for x in RAD.iterdir()), "pe Windows, un dosar cu numele steagului ar fi luat drept steag"


def test_preturile_vii_au_intaietate():
    """Cât timp prețurile Binance ajung târziu la contul curajos, nimeni nu lucrează noaptea; dar nu mai mult de zece minute la rând: atunci nu noi suntem de vină."""
    f, t, vechi = dosar("preturi") / "parcurs.json", [1e6], U.PRETURI

    def intarzie(ms, dupa=3, **k):
        if ms is not None:
            U.scrie(f, {"surse": [{"id": "kraken", "intarziere_ms": 9000, "stare": "vie"}, {"id": "binance", "intarziere_ms": ms, "stare": "vie", **k}]})
        t[0] += dupa
        return U.preturi_tarzii(lambda: t[0])
    try:
        U.PRETURI = f
        assert not intarzie(None), "fără fișier (contul nu merge) nu se așteaptă nimic"
        assert not intarzie(300) and intarzie(900) and intarzie(500) and not intarzie(350) and not intarzie(500), "tace de la 700 ms, își revine sub 400"
        assert intarzie(20, stare="ruptă") and intarzie(20, dupa=500, stare="ruptă") and not intarzie(20, dupa=200, stare="ruptă")
        assert not intarzie(50) and intarzie(5000)
        os.utime(f, (time.time() - 600,) * 2)
        assert not intarzie(None), "un fișier vechi nu spune nimic"
        f.write_text('{"surse": 5}', encoding="utf-8")
        assert not intarzie(None)
    finally:
        U.PRETURI = vechi
        U._P.update(vazut=-1e9, rau=False)


class Proces:
    """Un proces închipuit: merge până i se spune cum iese sau i se închide conducta."""

    def __init__(self):
        self.returncode, self.stdin = None, types.SimpleNamespace(close=lambda: setattr(self, "returncode", 6))

    def poll(self):
        return self.returncode

    def wait(self, _s=None):
        return self.returncode


def test_paznicul():
    d = dosar("paznic")
    (d / "STRATURI").write_text("1", encoding="utf-8")
    ceas, pornite, spuse, oprire = {"t": ro("2026-12-27", "00:50")}, [], [], threading.Event()
    pasi = []                                                # [(minutul, ce se întâmplă atunci)]
    ev = lambda m: (d / "date").mkdir(exist_ok=True) or (d / "date" / "supraveghetor.json").write_text(json.dumps({"evenimente": [{"ts": ceas["t"], "msg": m}]}), encoding="utf-8")

    class Oprire:
        def is_set(self):
            return oprire.is_set()

        def wait(self, _s):
            ceas["t"] += 60
            for t, f in list(pasi):
                if ceas["t"] >= t:
                    pasi.remove((t, f))
                    f()
            if ceas["t"] > ro("2026-12-28", "02:00"):
                oprire.set()
    la = lambda ora, f, zi="2026-12-27": pasi.append((ro(zi, ora), f))
    vii = lambda: [p for _t, _c, p in pornite if p.returncode is None]
    stare = {}
    la("01:05", lambda: stare.update(inainte=len(pornite)))
    la("01:30", lambda: vii()[0].__dict__.update(returncode=1))      # cade: se reia după un minut
    la("01:40", lambda: stare.update(dupa_cadere=len(vii())))
    la("02:00", lambda: ev("Cod nou detectat (abc). Rulez toate testele înainte să-l folosesc…"))
    la("02:10", lambda: stare.update(la_teste=len(vii())))
    la("02:40", lambda: ev("Actualizare instalată (abc)"))
    la("02:50", lambda: stare.update(dupa_teste=len(vii())))
    la("04:00", lambda: vii()[0].__dict__.update(returncode=Cr.GATA))      # a făcut tot
    la("05:00", lambda: stare.update(dupa_gata=len(vii())))
    la("01:20", lambda: stare.update(noaptea_urmatoare=len(vii())), "2026-12-28")
    Cr.supravegheaza(d, d / "date" / "straturi", Oprire(), spuse.append, lambda r, s, c: (pornite.append((ceas["t"], c, Proces())), pornite[-1][2])[1], acum=lambda: ceas["t"], dupa_pornire=60)
    assert stare == {"inainte": 0, "dupa_cadere": 1, "la_teste": 0, "dupa_teste": 1, "dupa_gata": 0, "noaptea_urmatoare": 1}, stare
    assert all(c == Cr.noaptea(t) for t, c, _p in pornite) and not vii(), "la oprirea motorului nu rămâne niciun proces"
    assert len(spuse) == 1 and "cod 1" in spuse[0], spuse
    # dimineața îl oprește, iar pornirea aplicației îi lasă întâi timp să-și umple barele
    pornite.clear(), oprire.clear(), pasi.clear()
    ceas["t"] = ro("2026-12-27", "06:00")
    la("06:04", lambda: stare.update(devreme=len(pornite)))
    la("06:10", lambda: stare.update(merge=len(vii())))
    la("06:40", lambda: (stare.update(ziua=len(vii())), oprire.set()))
    Cr.supravegheaza(d, d / "date" / "straturi", Oprire(), spuse.append, lambda r, s, c: (pornite.append((ceas["t"], c, Proces())), pornite[-1][2])[1], acum=lambda: ceas["t"], dupa_pornire=300)
    assert (stare["devreme"], stare["merge"], stare["ziua"]) == (0, 1, 0), stare


# ---------- familia ----------
def _duel(m=0.0, c=0.0, tot=0.0):
    return {"media": [m / 10, m], "tot": [tot / 10, tot], "cor": [c / 1000, c], "abatere": [0, 0], "zile": 106}


def test_familia():
    f = F.Familia(dosar("familia"), lambda: 1798300000)
    c = f.recunoaste("burse", "sha1", {"gene": {"straturi": [16, 8], "cozi": 20, "pas": 3e-3, "treceri": 4, "pas_s": 3600}, "incercari": 5})
    assert c["gene"] == {"cozi": 20} and f.linia("burse")["incercari"] == 5 and c["stare"] == "campion"
    z, G = random.Random(1), ["surate", "BTC", "ceasul", "mărimea"]
    copii = [f.naste("burse", z, G) for _ in range(40)]
    chei = [F.cheia("burse", n["gene"]) for n in copii]
    assert len(set(chei)) == 40 and F.cheia("burse", c["gene"]) not in chei, "aceeași rețetă nu se încearcă de două ori"
    for n in copii:
        a, b = F.pline("burse", c["gene"]), F.pline("burse", n["gene"])
        s = [k for k in a if not F._la_fel(a[k], b[k])]
        assert 1 <= len(s) <= 2 and n["om"] and n["parinte"] == c["nr"] and n["stare"] == "asteapta", n
        assert len(set(G) - set(b["fara"])) >= 2, "un copil vede cel puțin două grupuri"
    # doi frați puțin mai buni, care au schimbat lucruri diferite: al treilea ia de la amândoi
    a, b = f.adauga("lume", gene={}, om="x", stare="campion"), None
    f.pune_campion("lume", a["nr"])
    for g, m, cc in (({"cozi": 20}, 1.4, 1.1), ({"amintire_zile": 365}, 0.9, 1.6), ({"strange": 4.0}, -2.0, 0.5), ({"cozi": 8}, 1.0, 0.4)):
        b = f.adauga("lume", gene=g, stare="pierdut", duel=_duel(m, cc))
    n = f.naste("lume", z)
    assert n["gene"] == {"cozi": 20, "amintire_zile": 365} and "din doi copii buni" in n["om"] and len(n["din_doi"]) == 2, n
    n.update(stare="pierdut", duel=_duel(-1, -1))
    assert F.cheia("lume", f.naste("lume", z)["gene"]) != F.cheia("lume", n["gene"]), "nici rețeta adunată nu se încearcă de două ori"
    # campionul nou rămâne legat de cel dinainte; registrul se citește la loc
    f.pune_campion("burse", copii[3]["nr"], "și-a întrecut părintele")
    f.scrie()
    g = F.Familia(f.cale.parent)
    assert g.campion("burse")["nr"] == copii[3]["nr"] and g.nod("burse", c["nr"])["stare"] == "fost"
    assert g.recunoaste("burse", "sha1", {})["nr"] == c["nr"] and g.nod("burse", copii[3]["nr"])["stare"] == "fost", "părintele întors e tot el, nu unul nou"
    p = g.pentru_pagina()
    assert p["burse"]["arbore"][-1]["nr"] == copii[-1]["nr"] and len(p["burse"]["arbore"]) == 12 and p["burse"]["nume"] == "Celelalte burse"


def test_familia_nu_creste_la_nesfarsit():
    f = F.Familia(dosar("familia2"))
    f.recunoaste("grafic", "s", {})
    for _ in range(150):
        f.adauga("grafic", gene={}, stare="pierdut")
    f.scrie()
    l = F.Familia(f.cale.parent).linia("grafic")
    assert len(l["noduri"]) == F.TIN and str(l["campion"]) in l["noduri"] and "151" in l["noduri"] and l["urmatorul"] == 152


def test_mostenirea():
    """Copiii nopții mari intră în arbore și se numără ca încercări, o singură dată."""
    P = {"parinte": {"gene": {"cozi": 20, "pas_s": 3600}}, "mare": {"gene": {"cozi": 20, "straturi": [32, 16], "pas_s": 3600}, "om": "mai mulți neuroni"}, "geaman": {"gene": {"cozi": 20}, "om": "alt noroc"}}
    J = {"scris": "2026-12-26 08:00", "arhiva": "abc", "creiere": {"burse": {"plan": P, "judecata_1": None, "judecata_2": {"incercari": 11, "prag_t": 3.2, "fata_de_parinte": {"mare": {**_duel(3.9, 1), "castiga": True}, "geaman": {**_duel(), "castiga": False}}}}}, "strat2": {},
         "livrare": {"puse": {"burse": {"varianta": "mare", "sha256": "ff"}}}}
    f = F.Familia(dosar("mostenire"))
    assert f.mosteneste(J) == 2 and f.mosteneste(J) == 0 and f.linia("burse")["incercari"] == 11
    n = f.recunoaste("burse", "ff", {"gene": P["mare"]["gene"]})
    assert n["om"] == "mai mulți neuroni" and n["stare"] == "campion" and f.nod("burse", n["parinte"])["gene"] == {"cozi": 20}
    assert not f._frati("burse"), "geamănul e martor, nu frate"


# ---------- arhiva zilelor vii ----------
VII = [i for i, p in enumerate(PIETE) if p.get("binance") and not p.get("scoasa") and p["clasa"] == "moneda"][:6] + [i for i, p in enumerate(PIETE) if p.get("binance") and not p.get("scoasa") and p["clasa"] == "actiune"][:4]
SIMB = [PIETE[i]["simbol"] for i in VII]


class Simt:
    """Un simț fals: intrările lui sunt funcții de timp și de piață, deci se pot verifica la capăt."""

    def __init__(self, id_, merge=True):
        self.ID, self.INTRARI, self.merge = id_, {"propriu": ["a", "b"], "factor": ["c"]}, merge
        self.VALORI = {"propriu": {"a": ["lin", 1, "x"]}, "factor": {}}

    def intrari(self, c):
        X = np.stack([np.arange(c.M) + (c.t // 900 % 7), np.full(c.M, c.t % 86400 / 86400)], 1).astype("f4")
        return {"X": X, "ok": np.arange(c.M) != 2, "Xf": np.full((4, 1), c.t // 900 % 5, "f4")} if self.merge else None


def test_arhiva():
    """Din sfert în sfert de oră, chiar ce a văzut fiecare simț; ziua încheiată, un singur fișier; luna de probă nu se scrie."""
    d, m, tac = dosar("arhiva"), Simt("grafic"), Simt("lume", False)
    a = A.Arhiva(d, SIMB, noteaza=lambda x: (_ for _ in ()).throw(AssertionError(x)))
    cr = lambda x, d=None: types.SimpleNamespace(id=x.ID, modul=x, X=d and d["X"], Xf=d and d["Xf"])
    M = len(SIMB)
    for t in range(K.T_VIU - 1800, K.T_VIU + K.ZI + 1800, 300):
        c = types.SimpleNamespace(t=t, M=M)
        T = types.SimpleNamespace(simturi=[cr(m, m.intrari(c) if t < K.T_VIU + 40000 else None), cr(tac), types.SimpleNamespace(id="burse", modul=None, X=None, Xf=None)])
        a.pas(c, T, None, [], False) if t % 3600 != A.MINUT_BARE else None
    Z = A.zilele(d / "noapte", "intrari")
    assert [z for z, _ in Z] == ["2026-12-24"] and len(list((d / "noapte/zile/intrari/2026-12-25").glob("*.npz"))) == 2, "ziua de azi stă în bucăți"
    z = A.citeste(Z[0][1])
    assert len(z["t"]) == 96 and z["t"][0] == K.T_VIU and list(z["simturi"]) == ["grafic"] and z["X_grafic"].shape == (96, M, 2)
    assert (z["X_grafic"][5, 1:2, 0] == 1 + (int(z["t"][5]) // 900 % 7)).all() and z["ok_grafic"].dtype == "u1"
    assert z["amprente"][0] == A.amprenta(m) and (z["Xf_grafic"][7] == int(z["t"][7]) // 900 % 5).all()
    m2 = Simt("grafic")
    m2.VALORI = {"propriu": {"a": ["lin", 2, "x"]}, "factor": {}}
    assert A.amprenta(m2) != A.amprenta(m), "altă unitate, altă amprentă"


def test_arhiva_cu_rezerva():
    """Un simț cu intrări de rezervă (gena `cu`): și ele se păstrează, la urmă, cu numele lor în amprentă; coloane fără nume nu se scriu deloc."""
    d, m = dosar("arhiva_rezerva"), Simt("grafic")
    a, M, vechi = A.Arhiva(d, SIMB, noteaza=lambda x: (_ for _ in ()).throw(AssertionError(x))), len(SIMB), getattr(A.simturi, "toate", None)
    simplu, fara = m.intrari, A.amprenta(m)
    m.intrari = lambda c: {**simplu(c), "rezerva": np.full((c.M, 1), 7, "f4")}
    try:
        A.simturi.toate = lambda x: {**x.INTRARI, "propriu": [*x.INTRARI["propriu"], "de_rezerva"]}
        assert A.amprenta(m) != fara
        for t, X in ((K.T_VIU, None), (K.T_VIU + 900, np.ones((M, 3), "f4")), (K.T_VIU + 1800, np.ones((M, 2), "f4"))):
            a.pas(types.SimpleNamespace(t=t, M=M), types.SimpleNamespace(simturi=[types.SimpleNamespace(id="grafic", modul=m, X=X, Xf=None)]), None, [], False)
    finally:
        A.simturi.toate = vechi
        if vechi is None:
            del A.simturi.toate
    Z = [A.citeste(f) for f in sorted((d / "noapte/zile/intrari/2026-12-24").glob("*.npz"))]
    assert [z["X_grafic"].shape for z in Z] == [(1, M, 3)] * 2 and (Z[0]["X_grafic"][0, :2, 2] == 7).all(), "fără model se întreabă simțul; cu model, coloanele lui; două coloane din trei nu se scriu"


def _barele(zile, seed=3):
    """Ferestrele procesului viu (`Cinci`), pline cu bare inventate, în unitățile lor."""
    g, n = np.random.default_rng(seed), (zile + 1) * 288
    c = Cinci(len(SIMB))
    b0 = K.T_VIU // 300 - 288                                # și ziua dinainte
    c.pana(b0 + n)
    r = .001 * g.standard_t(5, (n, len(SIMB))) + .001 * g.standard_t(5, (n, 1))
    x = {k: np.zeros((n, len(SIMB)), t) for k, (t, _) in TIPURI.items()}
    x.update(c=np.rint((3 + np.cumsum(r, 0)) * 1e6).astype("i4"), ok=np.full((n, len(SIMB)), 5, "u1"), o=g.integers(-30, 30, (n, len(SIMB))).astype("i2"), m1=g.integers(-60, 60, (n, len(SIMB))).astype("i2"))
    x["c"][:, 9], x["ok"][:, 9] = MORT, 0                    # o piață care nu e pe Binance
    c.pune(np.arange(b0, b0 + n), x)
    return c


def test_zilele_vii():
    """Barele păstrate + abaterile din clipa aceea → aceleași ținte ca în memoria procesului viu (`scor.Trecut`); rândurile simțurilor, cu piața din lista întreagă."""
    d, zile, M = dosar("zile"), 4, len(SIMB)
    c, N = _barele(zile), dosar("zile/noapte")
    a = A.Arhiva(d, SIMB, noteaza=lambda x: (_ for _ in ()).throw(AssertionError(x)))
    fin = [np.array([[K.T_VIU + 3600 * 8 * k + .003, 8, 1e-4 * j] for k in range(12)]) for j in range(M)]
    scrise = [a.bare(K.T_VIU + zile * K.ZI + 1200, c, fin) for _ in range(zile + 1)]
    assert [f and f.stem for f in scrise] == ["2026-12-24", "2026-12-25", "2026-12-26", "2026-12-27", None], scrise
    z = A.citeste(scrise[1])
    assert z["c"].shape == (288, M) and (z["fin_n"] == 3).all() and len(z["fin"]) == 3 * M and int(z["t0"]) == K.T_VIU + K.ZI
    # ce a spus procesul viu: ieșirile lui, cu s, beta, sf
    g, Fi = np.random.default_rng(4), B.fisa([PIETE[i] for i in VII])
    fact = lambda r, s, _c: np.moveaxis(B.factor(np.moveaxis(np.asarray(r, "f8"), -1, 0), np.moveaxis(np.asarray(s, "f8"), -1, 0), Fi["grup"], ~Fi["invers"] & ~Fi["dublura"]), 0, -1)
    T, I = Sc.Trecut(["grafic"], M, Fi["clasa"], factor=fact), Sc.Iesiri(d / "iesiri", SIMB)
    for t in range(K.T_VIU, K.T_VIU + zile * K.ZI, 900):
        s = (.002 * np.sqrt(np.array(K.ORIZONTURI) / 5) * (1 + .3 * g.random((M, 1)))).astype("f4")
        beta, sf, ok = np.full((M, 5), .8, "f4"), s * .7, np.ones((M, 5), bool)
        I.scrie(t, [("grafic", "x")], np.zeros((1, M, 5)), np.zeros((1, M, 5)), ok[None], s, beta, sf)
        T.adauga(t, ["x"], np.zeros((1, M, 5)), ok[None], s, beta, sf)
    I.inchide_zile(K.T_VIU + zile * K.ZI)
    acum = K.T_VIU + zile * K.ZI
    T.completeaza(c, acum)
    # și ce a văzut graficul, cu intrările lui adevărate
    nume = A.listele(grafic)["propriu"]                      # cu cele de rezervă, dacă are
    X = g.normal(0, 1, (96 * zile, M, len(nume))).astype("f2")
    for z in range(zile):
        q = slice(96 * z, 96 * (z + 1))
        K.scrie_npz(N / "zile" / "intrari" / f"2026-12-{24 + z}.npz", {"versiune": 1, "t": K.T_VIU + z * K.ZI + 900 * np.arange(96), "piete": np.array(SIMB), "simturi": np.array(["grafic", "burse"]), "amprente": np.array([A.amprenta(grafic), "alta"]),
                    "X_grafic": X[q], "ok_grafic": np.ones((96, M), "u1"), "Xf_grafic": np.ones((96, 4, len(grafic.INTRARI["factor"])), "f2"), "X_burse": X[q], "ok_burse": np.ones((96, M), "u1")})
    r = Lu.s_zile({"noapte": str(N)})
    assert r["zile"] == zile and r["randuri"]["grafic"] == 96 * zile * M and "burse" not in r["randuri"], f"intrări cu altă amprentă nu intră: {r}"
    Y = K.citeste_tinte(N / "date" / "tinte", K.T_VIU, acum, viu=True, primul_minut=False)
    P = K.citeste_tinte(N / "date" / "tinte", K.T_VIU, acum, ("r0", "f", "s"), viu=True)
    ti, ix = {int(t): k for k, t in enumerate(T.t[:T.n])}, {i: j for j, i in enumerate(VII)}
    i, j = np.array([ti[int(t)] for t in Y["t"]]), np.array([ix[int(p)] for p in Y["piata"]])
    for x, y, w in ((Y["r0"], T.A["r"][i, j], "r0"), (Y["f"], T.A["f"][i, j], "f"), (Y["s"], T.A["s"][i, j], "s"), (P["r0"], T.A["r"][i, j] - T.A["e"][i, j][:, None], "r0 fără primul minut")):
        assert (np.isfinite(x) == np.isfinite(y)).all(), w
        assert np.nanmax(np.abs(x - y)) < 2e-6, w
    assert np.isfinite(Y["r0"][:, 4]).any() and not np.isfinite(Y["r0"][Y["t"] >= acum - 86400 + 900, 4]).any() and VII[9] not in set(Y["piata"]), "ce nu s-a încheiat e NaN; piața fără preț lipsește"
    assert Y["t"].min() == K.T_VIU + 900, "prețul de la miezul nopții de 24.12 ar fi din luna închisă"
    V = K.citeste_randuri(N / "date" / "randuri_vii", "grafic", "propriu", K.T_VIU, acum, viu=True)
    k = (V["t"] == K.T_VIU + 900 * 5) & (V["piata"] == VII[3])
    assert np.abs(V["X"][k][0] * V["scara"] - X[5, 3]).max() < 2e-3 and list(V["nume"]) == list(nume)
    assert Lu.s_zile({"noapte": str(N)})["pana_la"] == "2026-12-27"      # a doua oară: numai ce s-a adăugat


def test_lipite():
    g = np.random.default_rng(1)
    a, b = g.integers(-9, 9, (50, 3)).astype("i2"), g.integers(-9, 9, (20, 3)).astype("i2")
    x, y = Lu.Lipite(a, b), np.concatenate([a, b])
    assert x.shape == y.shape and len(x) == 70 and x.dtype == y.dtype
    for r in (slice(0, 50), slice(40, 60), slice(55, 70), slice(None)):
        assert np.array_equal(x[r], y[r])
    for r in (np.array([0, 3, 49]), np.array([48, 50, 69]), np.array([60, 61]), np.zeros(0, int)):
        assert np.array_equal(x.take(r, 0), y[r]) and np.array_equal(x[r], y[r])


def test_zilele_vii_se_invata():
    """Modelul care rămâne învață și din zilele vii date, numai până la capătul lor; ce spune pe zilele de alegere se scrie ca „încrucișat”, iar luna de probă nu se atinge."""
    import test_straturi_invatare as Ti
    d = dosar("si_din")
    A_, V = Ti.lume(zile=150, piete=8, cor=0.05, de_la="2026-02-25", zar=1, intrari=6), Ti.lume(zile=40, piete=8, cor=0.3, de_la="2026-12-24", zar=2, intrari=6)
    capat, gene = K.T_VIU + 30 * K.ZI, {"seminte": 2, "treceri": 1, "treceri_ls": 1, "pasi_min": 40, "randuri": 40000}

    def face(strica):
        t = d / f"tinte{strica}"
        K.scrie_tinte(t, **A_["T"])
        T = {k: np.array(v) for k, v in V["T"].items()}
        q = T["t"] + K.H_S[-1] > capat
        if strica:                                           # ce urmează după capăt nu are voie să schimbe nimic
            T["r0"][q] = 7.0
        K.scrie_tinte(t, **T)
        P = {"t": np.concatenate([A_["T"]["t"], V["T"]["t"]]), "piata": np.concatenate([A_["T"]["piata"], V["T"]["piata"]]), "X": Lu.Lipite(A_["X"], V["X"]), "nume": A_["nume"], "grup": A_["grup"]}
        return L.simt("grafic", P, t, np.zeros(8, int), None, d / f"iesiri{strica}", d / f"m{strica}.npz", gene, prima=K.t_utc("2026-05-01"), refa=2, spune=None, perioade=(), pana_la=K.T_HOTARARE, si_din=(K.T_VIU, capat), viu=True), q
    (r, q), (r2, _) = face(0), face(1)
    fara = L.simt("grafic", {**{k: A_["T"][k] for k in ("t", "piata")}, "X": A_["X"], "nume": A_["nume"], "grup": A_["grup"]}, d / "tinte0", np.zeros(8, int), None, None, None, gene, prima=K.t_utc("2026-05-01"), refa=2, spune=None, perioade=(), pana_la=K.T_HOTARARE)
    x, y, z = (R_["pasi"]["propriu"][-1] for R_ in (r, r2, fara))
    print("rânduri învățate cu zilele vii", x["randuri"], "și fără ele", z["randuri"], "| până la", x["zile"], "zile")
    assert x["randuri"] == z["randuri"] + int((~q).sum()) and x["zile"] == z["zile"] + 30      # 29 de zile întregi și clipa de la miezul nopții
    W = lambda c: np.concatenate([w.ravel() for N in c["creier"]["parti"]["propriu"]["retele"] for m in N for w in m])
    assert np.array_equal(W(r), W(r2)) and not np.array_equal(W(r), W(fara)), "ce e după capăt nu a contat; zilele vii da"
    O = K.citeste_iesiri(d / "iesiri0", "grafic", K.t_utc("2026-05-01"), K.T_HOTARARE)
    assert len(O["t"]) and O["t"].max() < K.T_HOTARARE and not list((d / "iesiri0/grafic").glob("*_*.npz"))
    o0, o1 = r["iesiri"], fara["iesiri"]
    v = o0["t"] < K.T_ALEGERE
    assert np.array_equal(o0["m"][v], o1["m"][o1["t"] < K.T_ALEGERE]), "mersul înainte de 1.07 nu știe nimic de zilele vii"


# ---------- paza, pe viu ----------
def _model(cale, id_="grafic", samanta=0, **meta):
    g = np.random.default_rng(samanta)
    P = R.parte(["a", "b"], ["x", "y"], np.zeros(2), np.ones(2), [R.retea_noua(g, 2, (3,), 10)])
    R.salveaza(cale, R.creier(id_, "simt", {"propriu": P}, valori=None, gene={}, **meta))
    return U.sha(cale)


def test_paza():
    M = 40
    g = np.random.default_rng(5)

    def scena(nume, cum, sferturi=8, eroare=False, ingheata=False):
        """→ (s-a întors părintele?, motivul), după `sferturi` sferturi de oră în care modelul nou spune ce dă `cum(k)`."""
        d = dosar("paza_" + nume)
        vechi, nou = _model(d / "noapte/rezerva/grafic-1.npz", samanta=1), _model(d / "modele/grafic.npz", samanta=2)
        U.scrie(d / "noapte/pusi.json", {"grafic": {"nr": 2, "sha": nou, "la": 0, "parinte": "rezerva/grafic-1.npz", "parinte_sha": vechi, "rms": [.02] * 5}})
        spus, pz = [], None
        pz = Pz.Paza(d, spus.append)
        X0 = g.normal(size=(M, 2))
        for k in range(sferturi):
            cr = types.SimpleNamespace(id="grafic", nume="Graficul", sha=U.sha(d / "modele/grafic.npz"), stare="eroare" if eroare else "gandeste", text="KeyError: x", X=X0 if ingheata else g.normal(size=(M, 2)))
            S = {"m": np.zeros((6, M, 5)), "ok": np.zeros((6, M, 5), bool)}
            S["m"][0], S["ok"][0] = cum(k), not eroare
            for t in range(900 * k, 900 * k + 900, 60):
                pz.vezi(t, types.SimpleNamespace(toate=[cr]), {"S": S, "L": {}})
        I = U.citeste(d / "noapte/intoarceri.json") or []
        assert (U.sha(d / "modele/grafic.npz") == vechi) == bool(I) == ("grafic" not in U.citeste(d / "noapte/pusi.json")) == bool(spus), nume
        return I[0]["motiv"] if I else ""
    bun = g.normal(0, .02, (M, 5))
    assert scena("bun", lambda k: g.normal(0, .02, (M, 5))) == ""
    assert "aceeași părere la toate piețele" in scena("constant", lambda k: np.full((M, 5), .01 * k))
    assert "ori mai mari" in scena("mare", lambda k: g.normal(0, .3, (M, 5)))
    assert scena("mare o clipă", lambda k: g.normal(0, .3 if k % 4 else .02, (M, 5))) == "", "o părere tare din când în când nu e o defecțiune"
    assert "aceeași părere mereu" in scena("incremenit", lambda k: bun)
    assert scena("fără date noi", lambda k: bun, ingheata=True) == "", "intrări înghețate: nu e vina modelului"
    assert "dă eroare" in scena("eroare", lambda k: 0 * bun, eroare=True)
    # primul din linia lui: nu are cine să se întoarcă, deci simțul tace
    d = dosar("paza_primul")
    h = _model(d / "modele/grafic.npz")
    U.scrie(d / "noapte/pusi.json", {"grafic": {"nr": 1, "sha": h, "la": 0, "parinte": None, "rms": None}})
    assert Pz.intoarce(d, "grafic", "probă") and not (d / "modele/grafic.npz").exists() and (d / "noapte/rezerva/grafic-intors.npz").exists() and not Pz.intoarce(d, "grafic", "probă")


# ---------- dirijorul, cu lucrători și ceas închipuiți ----------
class Lume:
    """O stație închipuită: aplicația, modelele de pe viu, ceasul. Lucrătorii „termină” după atâtea minute cât le e dat; ce iese hotărăște `iese`."""

    def __init__(self, nume, zi="2026-12-27"):
        self.d, self.zi = dosar(nume), zi
        self.S, self.N = self.d / "date/straturi", self.d / "date/straturi/noapte"
        for x, u in (("burse", ""), ("multime", ""), ("lume", "nu și-a trecut examenul")):
            self.model(self.S / f"modele/{x}.npz", x, 1, **({"umbra": u} if u else {}))
        (self.N / "date").mkdir(parents=True)
        (self.N / "lume_tabel.npz").write_bytes(b"x")
        self.t, self.pornite, self.spuse, self.minute, self.iese, self.trec, self.cad = ro(zi, "01:10"), [], [], {"simt": 25, "legatura": 60, "indoiala": 60}, {}, set(), {}

    @staticmethod
    def model(cale, x, samanta, **meta):
        P = R.parte(["a", "b"], ["x", "y"], np.zeros(2), np.ones(2), [R.retea_noua(np.random.default_rng(samanta), 2, (3,), 10)])
        R.salveaza(cale, R.creier(x, "simt" if x in F.SIMTURI else "legatura", {"propriu": P}, valori=None, incercari=3, nascut_la=1, **{"gene": {}, **meta}))

    def noapte(self, ore="06:30", **k):
        L_ = self

        class Dir(D.Dirijor):
            def lipsuri(self):
                return [], False

            def se_potriveste(self, i):
                return (self.S / "modele" / f"{i}.npz").exists()

            def _momente(self):
                return L_.d

            def lucrator(self, n, s_):
                L_.pornite.append(n)
                dur = L_.minute.get(s_["tip"], 2)
                p = types.SimpleNamespace(gata_la=L_.t + 60 * dur, cod=None)

                def poll():
                    if p.cod is None and L_.t >= p.gata_la:
                        p.cod = L_.cad.get(n, 0)
                        if p.cod == 0:
                            U.scrie(self.gata / f"{n}.json", {"nume": n, "la": int(L_.t), "secunde": 60 * dur, "rezultat": L_.lucreaza(s_)})
                    return p.cod
                p.poll, p.kill, p.wait = poll, lambda: setattr(p, "cod", -9), lambda _s=None: p.cod
                return {"p": p, "loc": 0, "pornit": True}
        D.memorie_gb, D.amprenta_pachetului = lambda: 64.0, lambda: "codul"      # amprenta adevărată ține o secundă; o verifică noaptea cu lucrători adevărați
        D.OPRIRE_S = 0
        dirijor = Dir(self.S, self.d, ro(self.zi, ore), rezerva=0, disc=0, ceas=lambda: self.t, dormi=lambda x: setattr(self, "t", self.t + 60), spune=self.spuse.append, zar=7, **k)
        return dirijor.ruleaza(), dirijor

    def lucreaza(self, s_):
        """Ce ar fi scris lucrătorul adevărat, pe scurt."""
        t, x = s_["tip"], s_["linie"]
        if t in ("simt", "legatura", "indoiala"):
            u = Path(s_["unde"])
            self.model(u / "model.npz", x, 1000 + len(self.pornite), gene=s_["gene"])
            for n in [x] if t == "simt" else [f"{x}_x", x]:
                (u / "iesiri" / n).mkdir(parents=True)
                (u / "iesiri" / n / "2026-07.npz").write_text(s_["nume"], encoding="utf-8")
            return {"sha": U.sha(u / "model.npz"), "ajuta": True, "examen": {"alegere": {"trece": s_["nume"] in self.trec or x in self.trec, "suspect": []}}}
        if t == "spune":
            (self.N / "iesiri" / x).mkdir(parents=True, exist_ok=True)
            U.scrie(self.N / "iesiri" / f"{x}.json", {"sha": U.sha(s_["model"])})
            return {}
        if t in ("judeca", "judeca_legatura"):
            assert Path(s_["campion"]["iesiri"]).is_dir() and Path(s_["campion"]["model"]).is_file(), s_["campion"]
            win = self.iese.get(x)
            nr = [c["nr"] for c in s_["copii"]]
            ales = nr[win] if win is not None and nr else None
            return {"copii": {str(n): {"duel": {**_duel(4 if n == ales else 1, 1), "orizonturi": {}}, "vii": None, "prag": 3.1, "castiga": n == ales, "motiv": "și-a întrecut părintele" if n == ales else "nu l-a întrecut limpede"} for n in nr}, "ales": ales,
                    "bate_adunarea": "bate" in self.trec}
        if t == "asculta":
            nou = {i: q["sha"] for i, q in s_["cine"].items()}
            for q in s_["cine"].values():
                assert Path(q["iesiri"]).is_dir()
            vechi = U.citeste(self.N / "strat2/asculta.json")
            U.scrie(self.N / "strat2/asculta.json", nou)
            return {"schimbat": vechi != nou}
        if t == "punere":
            return {i: {"bun": i not in self.cad, "motiv": "oprit la verificare: păreri de 40 de ori mai mari", "rms": [.02] * 5} for i in s_["modele"]}
        if t == "veghe":
            return {i: {"duel": {}, "intoarce": i in self.iese.get("veghe", ()), "motiv": "pe 9 zile vii e clar mai slab decât părintele"} for i in s_["pusi"]}
        return {"zile": 0}

    fam = property(lambda self: F.Familia(self.N))
    viu = lambda self, x: U.sha(self.S / f"modele/{x}.npz")


def test_o_noapte():
    w = Lume("noapte1")
    vechi = w.viu("burse")
    w.iese, w.trec = {"burse": 1}, {"burse", "legatura_scurta", "legatura_lunga"}
    cod, dr = w.noapte()
    f, P = w.fam, U.citeste(w.N / "plan.json")
    assert cod == Cr.GATA and P["incheiat"] and not list((w.N / "copii").iterdir()), w.spuse[-3:]
    print("\n".join("   " + x for x in w.spuse if "pe viu" in x or "planul" in x)[:900])
    c = f.campion("burse")
    assert c["nr"] == P["copii"]["burse"][1] and c["castigat"] and w.viu("burse") == c["sha"] != vechi and f.linia("burse")["incercari"] == 3 + 2
    p = U.citeste(w.N / "pusi.json")
    assert p["burse"]["sha"] == c["sha"] and U.sha(w.N / p["burse"]["parinte"]) == vechi == p["burse"]["parinte_sha"], "părintele stă în rezervă, de unde se poate întoarce"
    st = [f.nod("burse", n)["stare"] for n in P["copii"]["burse"]]
    assert st == ["pierdut", "campion"] and "limpede" in f.nod("burse", P["copii"]["burse"][0])["motiv"], "cine pierde rămâne în arbore, cu motivul"
    # graficul nu avea niciun creier: primul lui nu și-a trecut examenul, deci e pus în umbră; se vede, nu se aude
    g = R.incarca(w.S / "modele/grafic.npz", valori=None)
    assert "examenul" in g["meta"]["umbra"] and f.linia("grafic")["pe_viu"]["stare"] == "umbra" and p["grafic"]["parinte"] is None
    # legăturile: două simțuri ascultate; au învățat, dar nu bat simpla adunare, deci ajung pe viu numai ca observatoare: se văd, nu le aude nimeni; îndoiala nu are la ce
    assert set(U.citeste(w.N / "strat2/asculta.json")) == {"burse", "multime"}
    for i in F.LEGATURI:
        assert "simpla adunare" in R.incarca(w.S / f"modele/{i}.npz", valori=None)["meta"]["umbra"] and f.linia(i)["pe_viu"]["stare"] == "umbra" and f.campion(i)["sha"] == w.viu(i) and p[i]["parinte"] is None
    m = U.citeste(w.N / "iesiri/legatura_scurta.json")
    assert m["pus"] is False and "simpla adunare" in m["motiv"] and (w.N / "campioni/legatura_scurta.npz").exists() and not any(x.startswith("indoiala") for x in w.pornite)
    s_ = U.citeste(w.N / "stare.json")
    assert s_["stare"] == "gata" and s_["copii_azi"] == sum(len(P["copii"][i]) for i in P["copii"] if i != "indoiala") and s_["schimbari_azi"] == 1 and any("Celelalte burse: pe viu, copilul" in x for x in s_["azi_noapte"]), s_
    assert s_["linii"]["burse"]["incercari"] == 5 and s_["linii"]["burse"]["arbore"][-1]["stare"] == "campion"
    # a doua noapte: alt plan; ce n-a câștigat nu se încearcă din nou; legătura nu se învață încă o dată dacă aude aceleași simțuri
    w.t, w.zi, w.pornite, w.iese = ro("2026-12-28", "01:10"), "2026-12-28", [], {}
    assert w.noapte()[0] == Cr.GATA
    P2, f = U.citeste(w.N / "plan.json"), w.fam
    assert P2["noaptea"] == "2026-12-28" and "legatura_scurta-parinte" not in w.pornite and any(x.startswith("legatura_scurta-") for x in w.pornite) and f.linia("burse")["incercari"] == 7
    assert w.viu("burse") == c["sha"] and all(f.nod("burse", n)["parinte"] == c["nr"] for n in P2["copii"]["burse"])
    # legătura bate acum adunarea: ajunge pe viu, iar îndoiala are la ce să lucreze
    w.t, w.zi, w.trec, w.iese = ro("2026-12-29", "01:10"), "2026-12-29", {*w.trec, "bate", "indoiala"}, {"legatura_scurta": 0, "legatura_lunga": 0}
    assert w.noapte()[0] == Cr.GATA and w.viu("indoiala")
    assert all(not R.incarca(w.S / f"modele/{i}.npz", valori=None)["meta"].get("umbra") and w.fam.linia(i)["pe_viu"]["stare"] == "ascultat" for i in F.LEGATURI)      # numai prin examen
    # cu legături pe viu, un simț nou așteaptă legăturile învățate cu el și se pun împreună; dacă ele nu mai merită, pleacă
    w.t, w.zi, w.iese, w.pornite, w.spuse = ro("2026-12-30", "01:10"), "2026-12-30", {"multime": 0}, [], []
    a = {x: w.viu(x) for x in ("multime", "legatura_scurta")}
    assert w.noapte()[0] == Cr.GATA and "legatura_scurta-parinte" in w.pornite
    pe = [k for k, x in enumerate(w.spuse) if "pe viu acum" in x]
    assert w.viu("multime") != a["multime"] and w.viu("legatura_scurta") != a["legatura_scurta"] and len(pe) >= 3 and pe == list(range(pe[0], pe[0] + len(pe))), "toate odată"
    w.t, w.zi, w.iese, w.trec = ro("2026-12-31", "01:10"), "2026-12-31", {"burse": 0}, {"burse", "multime"}
    assert w.noapte()[0] == Cr.GATA and w.viu("indoiala") is None and "nepus" == w.fam.linia("indoiala")["pe_viu"]["stare"]
    for i in F.LEGATURI:                                     # cele învățate din nou nu mai trec: rămân numai de văzut, iar cele ascultate până ieri nu se pot întoarce singure
        assert R.incarca(w.S / f"modele/{i}.npz", valori=None)["meta"]["umbra"] and w.fam.linia(i)["pe_viu"]["stare"] == "umbra" and U.citeste(w.N / "pusi.json")[i]["parinte"] is None


def test_noaptea_creste_din_observatori():
    """Modelele de observator venite cu codul sunt părinți ca oricare alții: au copii și pot fi întrecute. Un copil care își bate părintele fără să-și treacă examenul rămâne tot observator; ascultat ajunge numai cel
    care îl trece (la o legătură: și bate simpla adunare)."""
    w = Lume("observatori")
    w.model(w.S / "modele/grafic.npz", "grafic", 5, umbra="la examen nu a trecut: la mărfuri spunea mereu LONG")
    for k, i in enumerate((*F.LEGATURI, "indoiala")):
        w.model(w.S / f"modele/{i}.npz", i, 6 + k, umbra="la examen nu a bătut simpla adunare a simțurilor", asculta={x: w.viu(x) for x in ("burse", "multime")})
    a = {i: w.viu(i) for i in ("grafic", *F.LEGATURI, "indoiala")}
    umbra, sta = lambda i: R.incarca(w.S / f"modele/{i}.npz", valori=None)["meta"].get("umbra"), lambda i: w.fam.linia(i)["pe_viu"]["stare"]
    w.iese, w.trec = {"grafic": 0, "legatura_scurta": 0}, {"burse", "multime", "legatura_scurta"}
    assert w.noapte()[0] == Cr.GATA
    f, P = w.fam, U.citeste(w.N / "plan.json")
    copil = f.nod("grafic", P["copii"]["grafic"][0])
    assert "grafic" not in P["parinti"] and f.nod("grafic", copil["parinte"])["sha"] == a["grafic"], "părintele e chiar cel de pe viu; nu se învață altul de la zero"
    assert w.viu("grafic") == copil["sha"] != a["grafic"] and copil["stare"] == "campion" and "examenul" in umbra("grafic") and sta("grafic") == "umbra", "și-a bătut părintele, dar nu a trecut examenul: tot observator"
    assert f.nod("legatura_scurta", P["copii"]["legatura_scurta"][0])["castigat"] and all(w.viu(i) != a[i] and "simpla adunare" in umbra(i) + "simpla adunare" * (i == "legatura_lunga") and sta(i) == "umbra" for i in F.LEGATURI)
    assert w.viu("indoiala") == a["indoiala"] and sta("indoiala") == "umbra" and not any(x.startswith("indoiala") for x in w.pornite), "îndoiala crește abia când amândouă legăturile sunt ascultate; până atunci rămâne cea de azi"
    assert set(U.citeste(w.N / "strat2/asculta.json")) == {"burse", "multime"}, "legăturile nu învață din observatori"
    # copilul care trece examenul e ascultat din noaptea aceea; legăturile, observatoare, nu îl țin pe loc și se învață din nou, ca să îl audă și ele
    w.t, w.zi, w.trec, w.iese, w.pornite = ro("2026-12-28", "01:10"), "2026-12-28", {"burse", "multime", "grafic"}, {"grafic": 0}, []
    assert w.noapte()[0] == Cr.GATA and not umbra("grafic") and sta("grafic") == "ascultat"
    assert w.pornite.index("punere_1") < w.pornite.index("legatura_scurta-parinte") and U.citeste(w.N / "strat2/asculta.json")["grafic"] == w.viu("grafic") and all(umbra(i) and sta(i) == "umbra" for i in F.LEGATURI)


def test_noaptea_mare_se_mosteneste():
    """Un câștigător al nopții mari pus pe viu își păstrează povestea în arbore; încercările lui se numără; cât au ținut sarcinile acolo se știe de la început aici."""
    w = Lume("mare")
    h, bate = w.viu("burse"), {"castiga": True, "media": [1, 4., 0], "tot": [1, 4., 0], "cor": [1, 4., 0], "abatere": [0, 0, 0], "zile": 100}
    U.scrie(w.d.with_name("mare_lucru") / "date_piata/pachete/straturi_noapte_2.json", {
        "scris": "2026-12-26 09:12", "arhiva": "x", "livrare": {"puse": {"burse": {"varianta": "iarta", "sha256": h}}},
        "creiere": {"burse": {"plan": {"parinte": {"gene": {}}, "iarta": {"gene": {"cozi": 8}, "om": "iartă mai puțin"}}, "judecata_1": {"prag_t": 3.1, "incercari": 7, "fata_de_parinte": {"iarta": bate}}}},
        "secunde": {"date_2024-01": 300, "burse-iarta": 900, "lume-parinte": 600, "judeca1_burse": 240, "judeca2_legatura_scurta": 1200, "legatura_scurta-e1": 5000, "indoiala-e1": 6000, "randuri_evenimente": 9, "livrare": 30, "teste": 50}, "gb": {"burse-iarta": 3.2, "legatura_scurta-e1": 5.0}})
    assert w.noapte()[0] == Cr.GATA
    f = w.fam
    n = f.campion("burse")
    assert n["om"] == "iartă mai puțin" and n["motiv"] == "și-a bătut părintele" and n["castigat"] and f.linia("burse")["incercari"] == 7 + 2, n
    m = U.citeste(w.N / "masurat.json")
    assert m["legatura"][1] == 5.0 and m["simt"][0] >= 15 and m["simt"][1] == 3.2 and m["judeca_legatura"][0] >= 2 and "teste" not in m, m
    assert [D.felul(x) for x in ("randuri_burse", "randuri_lume", "randuri_evenimente", "judeca_indoiala", "judeca1_lume", "evenimente-parinte", "legatura_lunga-e2", "indoiala-e1", "livrare")] == ["unire", "randuri_lume", None, "judeca_legatura", "judeca", None, "legatura", "indoiala", None]


def test_oprita_si_reluata():
    w = Lume("noapte2")
    w.iese, w.trec = {"lume": 0}, {"lume"}
    cod, _ = w.noapte("02:20")                               # se face ziuă înainte să termine
    P = U.citeste(w.N / "plan.json")
    gata = {f.stem for f in (w.N / "gata").glob("*.json")}
    assert cod == Cr.NEGATA and not P["incheiat"] and gata and U.citeste(w.N / "stare.json")["stare"] == "oprita"
    copii, zar, n0, facute = P["copii"], P["zar"], len(w.pornite), [x for x in w.pornite if x in gata]
    w.pornite = []
    w.t, w.zi = ro("2026-12-28", "01:10"), "2026-12-28"
    cod, _ = w.noapte()
    P2 = U.citeste(w.N / "plan.json")
    assert cod == Cr.GATA and P2["noaptea"] == "2026-12-28" and P2["incheiat"], "întâi termină planul vechi, apoi, dacă are timp, face unul nou"
    prima = w.pornite[:next(k for k, x in enumerate(w.pornite) if x.startswith("burse-") and int(x.split("-")[1]) not in copii["burse"])]
    assert not set(prima) & set(facute) - {"zile"} and n0, "nimic din ce era gata nu se mai face o dată"
    f = w.fam
    assert f.linia("burse")["incercari"] == 3 + 4 and f.linia("lume")["incercari"] == 3 + 4, "încercările se numără o singură dată, oricâte reluări"
    assert f.nod("lume", copii["lume"][0])["castigat"] and zar


def test_nimic_nu_se_pierde_la_o_oprire():
    """Un lucrător termină chiar când dirijorul e oprit: ce urma după el se face la reluare. Iar dacă dirijorul cade mereu în același plan, planul se părăsește și nopțile merg mai departe."""
    w = Lume("oprire")
    w.iese, w.trec, vechi, dupa = {"burse": 0}, {"burse"}, w.viu("burse"), D.Dirijor.dupa
    try:
        for n in ("judeca_burse", "punere_1"):              # gata scris, dar urmarea lui nu: ca o închidere în clipa aceea
            def rupt(self, m, q, n=n):
                if m == n:
                    raise KeyboardInterrupt
                return dupa(self, m, q)
            D.Dirijor.dupa = rupt
            try:
                w.noapte()
                raise AssertionError("trebuia să se oprească")
            except KeyboardInterrupt:
                pass
            D.Dirijor.dupa = dupa
            assert (w.N / f"gata/{n}.json").exists() and w.viu("burse") == vechi
        assert w.noapte()[0] == Cr.GATA
        f, P = w.fam, U.citeste(w.N / "plan.json")
        assert w.viu("burse") != vechi and f.linia("burse")["incercari"] == 3 + 2 and f.campion("burse")["castigat"] and len(P["urmate"]) == len(set(P["urmate"])) and w.pornite.count("judeca_burse") == 1
        # o greșeală care se repetă
        w = Lume("mereu")

        def cade(self, i, r):
            raise ValueError("ceva neașteptat")
        trece, D.Dirijor.trece_judecata = D.Dirijor.trece_judecata, cade
        for _ in range(D.CADERI):
            try:
                w.noapte()
                raise AssertionError("trebuia să cadă")
            except ValueError:
                pass
            assert "a căzut: ValueError" in U.citeste(w.N / "stare.json")["text"]
        P = U.citeste(w.N / "plan.json")
        D.Dirijor.trece_judecata = trece
        assert w.noapte()[0] == Cr.GATA
        P2, f = U.citeste(w.N / "plan.json"), w.fam
        assert P2["incheiat"] and all(f.nod("burse", n)["stare"] == "cazut" and "ceva neașteptat" in f.nod("burse", n)["motiv"] for n in P["copii"]["burse"]) and not set(P["copii"]["burse"]) & set(P2["copii"]["burse"])
    finally:
        D.Dirijor.dupa = dupa
    # registrul stricat: se ia copia de aseară, nu unul gol
    n = f.linia("burse")["incercari"]
    (w.N / "familia.json").write_text("{pe jumătate", encoding="utf-8")
    assert w.fam.linia("burse")["incercari"] in (n, n - 2)
    (w.N / "familia.vechi.json").unlink()
    try:
        w.fam
        raise AssertionError("un registru necitit nu e unul gol")
    except RuntimeError:
        pass


def test_un_copil_care_nu_se_poate_face():
    w = Lume("noapte3")
    f = F.Familia(w.N)
    w.cad = {"burse-2": 1}
    cod, _ = w.noapte()
    f = w.fam
    assert cod == Cr.GATA and w.pornite.count("burse-2") == 2 and f.nod("burse", 2)["stare"] == "cazut" and "nu a putut fi crescut" in f.nod("burse", 2)["motiv"]
    assert f.nod("burse", 3)["stare"] == "pierdut" and f.linia("burse")["incercari"] == 4, "celălalt copil se judecă; cel nefăcut nu e o încercare"
    # verificarea dinaintea viului oprește un model stricat
    w = Lume("noapte4")
    vechi, w.iese, w.cad = w.viu("burse"), {"burse": 0}, {"burse": 0}
    assert w.noapte()[0] == Cr.GATA and w.viu("burse") == vechi and "de 40 de ori" in w.fam.nod("burse", 2)["motiv"] and w.fam.campion("burse")["nr"] == 1
    # s-a schimbat codul: iese pe loc, ca paznicul să-l pornească din nou
    w = Lume("noapte5")
    w.cad = {"burse-2": Lu.ALT_COD}
    assert w.noapte()[0] == Cr.ALT_COD


def test_parintele_se_intoarce():
    """După șapte zile vii, un copil clar mai slab pleacă; linia merge mai departe de la părinte, iar copilul rămâne în arbore cu motivul."""
    w = Lume("noapte6")
    vechi, w.iese, w.trec = w.viu("burse"), {"burse": 0}, {"burse"}
    assert w.noapte()[0] == Cr.GATA and w.viu("burse") != vechi
    nou = w.fam.campion("burse")["nr"]
    w.t, w.zi, w.iese = ro("2026-12-30", "01:10"), "2026-12-30", {"veghe": ("burse",)}
    assert w.noapte()[0] == Cr.GATA and w.viu("burse") != vechi and "veghe" not in w.pornite, "sub șapte zile nu se judecă"
    w.t, w.zi = ro("2027-01-04", "01:10"), "2027-01-04"
    w.noapte()
    f = w.fam
    assert "veghe" in w.pornite and w.viu("burse") == vechi and f.nod("burse", nou)["stare"] == "intors" and "zile vii" in f.nod("burse", nou)["motiv"] and f.campion("burse")["nr"] == 1
    assert any("s-a întors părintele" in x for x in U.citeste(w.N / "stare.json")["azi_noapte"])
    # întors de paza din procesul viu, peste zi: noaptea următoare află
    w = Lume("noapte7")
    vechi, w.iese, w.trec = w.viu("burse"), {"burse": 0}, {"burse"}
    w.noapte()
    assert Pz.intoarce(w.S, "burse", "pe viu, o oră la rând: aceeași părere la toate piețele") and w.viu("burse") == vechi
    w.t, w.zi, w.iese = ro("2026-12-28", "01:10"), "2026-12-28", {}
    w.noapte()
    # o legătură care greșește limpede șapte zile la rând, după scorul viu: pleacă
    v = Lume("noapte8")
    v.model(v.S / "modele/legatura_scurta.npz", "legatura_scurta", 5)
    h = v.viu("legatura_scurta")
    U.scrie(v.N / "pusi.json", {"legatura_scurta": {"nr": 2, "sha": h, "la": 0, "parinte": None, "rms": None}})
    zi = lambda c: [100, 40, 20, 8, 0.0, 0.0, 100.0, 100.0, 100 * c, 100]
    U.scrie(v.S / "scor.json", {"creiere": {"legatura_scurta": {"sha": h[:16], "de_la": 0, "zile": {f"2027-01-0{k}": {"60": zi(-.05 - .01 * (k % 3))} for k in range(1, 9)}}}})
    v.noapte()
    I = U.citeste(v.N / "intoarceri.json")
    assert I[0]["creier"] == "legatura_scurta" and "greșește limpede" in I[0]["motiv"] and v.viu("legatura_scurta") != h, I
    assert w.fam.campion("burse")["nr"] == 1 and "o oră la rând" in w.fam.nod("burse", 2 if w.fam.nod("burse", 2)["stare"] == "intors" else 3)["motiv"]


def test_planul_vechi_si_un_campion_nou():
    """Între două nopți cineva pune alt model pe viu: planul început se măsura cu cel vechi, deci se face altul; copiii lui intră primii și nu se pierd."""
    w = Lume("noapte9")
    w.minute["simt"] = 60
    assert w.noapte("02:20")[0] == Cr.NEGATA
    P = U.citeste(w.N / "plan.json")
    w.model(w.S / "modele/burse.npz", "burse", 77)
    w.t, w.zi, w.spuse = ro("2026-12-28", "01:10"), "2026-12-28", []
    w.noapte()
    P2, f = U.citeste(w.N / "plan.json"), w.fam
    assert any("alt model" in x for x in w.spuse) and P2["facut_la"] > P["facut_la"] and f.nod("burse", f.linia("burse")["campion"])["sha"] == w.viu("burse")
    assert P2["copii"]["burse"] == P["copii"]["burse"], "aceiași copii, măsurați cu campionul nou"


def test_pagina_si_dirijorul():
    """Ce scrie noaptea ajunge pe pagină și la Claude: copilul la lucru, arborele, ce s-a schimbat."""
    from pariuai.dirijor import straturile
    from pariuai.straturi import ecran as Ec
    w = Lume("pagina")
    w.iese, w.trec = {"burse": 1}, {"burse"}
    vazut = []

    class Spion(list):
        def append(self, x):
            super().append(x)
            if x.startswith("burse-"):
                w.pe_pagina = True
    w.pornite = Spion()
    w.noapte()
    n = Ec.noaptea(w.S, w.t)
    json.dumps(n)
    assert n["noaptea"] == "2026-12-27" and not n["merge"] and n["copii"] == 10 and n["schimbari"] == 1 and n["linii"]["burse"]["arbore"][-1]["stare"] == "campion", n
    assert {x["stare"] for x in n["linii"]["burse"]["arbore"]} == {"campion", "fost", "pierdut"} and all(x["motiv"] for x in n["linii"]["burse"]["arbore"] if x["stare"] == "pierdut")
    c = Ec.copiii(w.S, w.t)
    assert "nu l-a întrecut" in c["multime"]["text"] and c["burse"]["nume"] == "copilul 2", c
    s_ = U.citeste(w.N / "stare.json")
    U.scrie(w.N / "stare.json", {**s_, "stare": "merge", "la_lucru": [{"creier": "lume", "nr": 9, "text": "crede mai greu", "de_la": 1}]})
    assert Ec.copiii(w.S, w.t + 60)["lume"] == {"nume": "copilul 9", "text": "învață acum: crede mai greu"} and Ec.noaptea(w.S, w.t)["merge"] and not Ec.noaptea(w.S, w.t + 7200)["merge"]
    r = straturile.noaptea(n, 1)
    print("  ", r[0][:400])
    assert len(r) == 1 and "10 copii judecați, un părinte înlocuit" in r[0] and "Celelalte burse: pe viu, copilul" in r[0] and "Celelalte burse 5" in r[0]
    assert straturile.noaptea(None, 1) == straturile.noaptea({"text": 5}, 1) == straturile.noaptea([], 1) == [] and Ec.noaptea(w.d, 0) is None


# ---------- cu lucrători adevărați, pe piețe inventate ----------
ALESE = [i for i, p in enumerate(PIETE) if p.get("binance") and not p.get("scoasa") and p["clasa"] == "moneda" and (p.get("de_la") or "2020") < "2026-01-01" and "dublura" not in p][:7]


def _arhiva_t1(d, de_la="2026-04-01", zile=140):
    """Fișiere în forma arhivei T1 (câte unul de piață), cu prețuri întâmplătoare."""
    T = {"c": ("<i4", 1), "ok": ("u1", 0), "o": ("<i2", 0), "h": ("<i2", 0), "l": ("<i2", 0), "v": ("<i2", 0), "b": ("u1", 0), "n": ("<i2", 0), "s": ("<i2", 0), "r1": ("<i2", 0), "v1": ("u1", 0), "b1": ("u1", 0), "vx": ("u1", 0), "m1": ("<i2", 0),
         "oi": ("<i4", 1), "oi_ok": ("u1", 0), "ga": ("<i4", 1), "pr_ok": ("u1", 0), "ph": ("<i2", 0), "pl": ("<i2", 0), "pc": ("<i2", 0), "sc": ("<i2", 0), "sv": ("<i2", 0), "sb": ("u1", 0)}
    g, n, a = np.random.default_rng(8), zile * 288, K.t_utc(de_la)
    piata = .0012 * g.standard_t(5, n)
    (d / "b5" / "2026").mkdir(parents=True)
    for i in ALESE:
        r = .8 * piata + .0015 * g.standard_t(5, n)
        u, v = lambda s_, _g=g: np.abs(_g.normal(0, s_, n)), 11 + .5 * np.sin(np.arange(n) / 46) + g.normal(0, .5, n)
        x = {"c": np.rint((np.log(80) + np.cumsum(r)) * 1e6), "ok": np.full(n, 5), "o": g.integers(-3, 4, n), "h": np.rint(u(.0008) * 5e4), "l": np.rint(u(.0008) * 5e4), "v": np.rint(v * 200), "b": g.integers(60, 190, n), "n": np.rint((v - 4) * 50),
             "s": np.rint(np.log1p(u(.002) * 1e5) * 100), "r1": np.rint(g.normal(0, 60, n)), "v1": g.integers(20, 90, n), "b1": g.integers(20, 230, n), "vx": g.integers(60, 160, n), "m1": np.rint(g.normal(0, 60, n)),
             "oi": np.rint((14 + np.cumsum(g.normal(0, .002, n))) * 1e5), "oi_ok": np.ones(n), "ga": np.rint(np.clip(np.cumsum(g.normal(0, .004, n)), -1.5, 1.5) * 2000), "pr_ok": np.ones(n), "ph": np.full(n, 10), "pl": np.full(n, -40), "pc": np.rint(g.normal(-20, 30, n)),
             "sc": np.rint(g.normal(5, 8, n)), "sv": np.rint((v - 2) * 200), "sb": g.integers(60, 190, n)}
        o = {}
        for k, (tip, dif) in T.items():
            y = (np.diff(x[k].astype("i8"), prepend=0) if dif else x[k]).astype(tip)
            o[f"{k}|{'d' if dif else 'n'}|{y.dtype.str[1:]}"] = y.view("u1").reshape(-1, y.dtype.itemsize).T.copy() if y.dtype.itemsize > 1 else y
        t = np.arange(a + 8 * 3600, a + n * 300, 8 * 3600)
        np.savez(d / "b5" / "2026" / f"{PIETE[i]['binance']}.npz", **o, **{"fin_t|n|i8": (t * 1000).astype("<i8"), "fin_h|n|f4": np.full(len(t), 8, "<f4"), "fin_r|n|f8": g.normal(.5e-4, 1e-4, len(t)), "t0|n|i8": np.array([a * 1000], "<i8")})


def _porneste(S, pana_la, proba, **k):
    """Procesul adevărat, pornit cum îl pornește motorul: cu conducta de intrare ținută de noi."""
    from pariuai.straturi import porneste_copil
    return porneste_copil(RAD, S / "noapte", [*Cr.comanda(RAD, S, pana_la, 2), "--rezerva", "0.3", "--disc", "0.3", "--proba", str(proba)])


def test_o_noapte_adevarata():
    """Din arhiva barelor până la modelul de pe viu, cu lucrători adevărați: graficul, care nu avea niciun creier, primește unul; copiii rămân în arbore; procesul viu poate încărca ce s-a pus. Iar când i se
    închide conducta la jumătate, procesul iese curat, fără să lase vreun lucrător, și reia de unde a rămas."""
    d = dosar("adevarata")
    S, N = d / "date/straturi", d / "date/straturi/noapte"
    _arhiva_t1(d / "momente")
    (S / "modele").mkdir(parents=True)
    shutil.copyfile(RAD / "pariuai/straturi/modele/burse.npz", S / "modele/burse.npz")
    U.scrie(d / "proba.json", {"momente": str(d / "momente"), "trimestre": ["2026-04", "2026-07"], "piete": ALESE, "gene": {"seminte": 1, "treceri": 1, "treceri_ls": 1, "pasi_min": 20, "randuri": 20000, "perechi": 0},
                               "pe_noapte": {"burse": 1, "grafic": 1, "multime": 0, "legatura_scurta": 0, "legatura_lunga": 0, "indoiala": 0}, "fara": {"multime": "probă", "lume": "probă", "legatura_scurta": "probă", "legatura_lunga": "probă", "indoiala": "probă"}, "fara_pv": True, "fara_mostenire": True})
    p, t0 = _porneste(S, time.time() + 3600, d / "proba.json"), time.time()
    while not list((N / "gata").glob("date_*.json")) and p.poll() is None and time.time() - t0 < 600:
        time.sleep(.2)
    p.stdin.close()
    cod = p.wait(60)
    lucratori = [f for f in (N / "sarcini").glob("*.json")]
    time.sleep(1)
    gata = {f.stem: f.stat().st_mtime for f in (N / "gata").glob("*.json")}
    assert cod == Cr.OPRITA and any(x.startswith("date_") for x in gata) and lucratori, ((N / "proces.log").read_text(encoding="utf-8")[-1500:], cod, gata)
    P = U.citeste(N / "plan.json")
    p = _porneste(S, time.time() + 3600, d / "proba.json")
    cod = p.wait(1500)
    p.stdin.close()
    jurnal = (N / "proces.log").read_text(encoding="utf-8")
    assert cod == Cr.GATA, jurnal[-3000:]
    P2, f = U.citeste(N / "plan.json"), F.Familia(N)
    assert P2["copii"] == P["copii"] and P2["incheiat"], "planul nu se schimbă la reluare"
    g = R.incarca(S / "modele/grafic.npz", grafic.INTRARI)
    assert g["meta"]["umbra"] and g["meta"]["nascut_la"] > t0 and g["meta"]["zile"] > 50 and f.linia("grafic")["pe_viu"]["stare"] == "umbra"
    n = f.nod("burse", P["copii"]["burse"][0])
    assert n["stare"] in ("pierdut", "campion") and n["duel"]["zile"] >= 45 and n["motiv"], n
    assert U.citeste(N / "stare.json")["stare"] == "gata" and f.linia("burse")["incercari"] == R.incarca(RAD / "pariuai/straturi/modele/burse.npz")["meta"]["incercari"] + 1
    assert not list((N / "copii").iterdir()) and not (N / "date/bucati").exists()
    T = K.citeste_tinte(N / "date/tinte", campuri=("s",))
    assert T["t"].max() < K.T_HOTARARE, "fereastra de examen nu se deschide"


def main():
    t0 = time.time()
    try:
        for n, f in list(globals().items()):
            if n.startswith("test_") and callable(f):
                t = time.time()
                f()
                print(f"{n}: bine ({time.time() - t:.1f} s)", flush=True)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"toate au trecut în {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
