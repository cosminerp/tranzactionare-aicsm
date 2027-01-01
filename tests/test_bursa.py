"""1.01.2027. Contul „Bursa”, pe hârtie: fonduri din toate clasele, o hotărâre pe zi. Prețuri inventate, fără rețea, dosare temporare. Rulare: python tests/test_bursa.py (sub un minut)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
import numpy as np  # noqa: E402

from pariuai import bursa as B  # noqa: E402
from pariuai.bursa import calcul as C, cont as K, echipa as Ec, fonduri as F, invata as I, lucru as L, yahoo as Y  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="bursa_"))
utc = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp()
aproape = lambda a, b, e=1e-6: abs(a - b) <= e * max(1.0, abs(b))


def zile_bursa(n, de_la=date(2023, 1, 2)):
    o, z = [], de_la
    while len(o) < n:
        if z.weekday() < 5:
            o.append(z.isoformat())
        z += timedelta(days=1)
    return o


def lume(n=760, samanta=1):
    """Prețuri inventate pentru toate simbolurile: {simbol: ca la yahoo.citeste}."""
    g, Z, o = np.random.default_rng(samanta), zile_bursa(n), {}
    for s in F.TOATE:
        d = g.normal(.0003, .012, n) + np.repeat(g.normal(0, .0012, n // 40 + 1), 40)[:n]
        c = 50 * np.exp(np.cumsum(d)) if not s.startswith("^") else 15 + 5 * np.sin(np.arange(n) / 50) + g.normal(0, .5, n)
        op = c * np.exp(g.normal(0, .003, n))
        o[s] = {"zile": list(Z), "o": op, "h": np.maximum(op, c) * 1.004, "l": np.minimum(op, c) * .996, "c": c, "a": c * np.linspace(.97, 1, n), "v": np.full(n, 4e6), "sfarsit": None, "fus": -18000}
    return o


def pana(D, i):
    return {s: {**d, "zile": d["zile"][:i], **{k: d[k][:i] for k in "ohlcav"}} for s, d in D.items()}


LUME = lume()


def test_cand_lucreaza():
    for acum, p, u in (("2027-01-01 18:00", "2026-12-31 22:15", "2027-01-01 22:15"), ("2027-01-01 22:15", "2027-01-01 22:15", "2027-01-04 22:15"), ("2027-01-03 12:00", "2027-01-01 22:15", "2027-01-04 22:15"), ("2027-01-05 22:14", "2027-01-04 22:15", "2027-01-05 22:15")):
        assert B.prag(utc(acum)) == utc(p) and B.urmatoarea(utc(acum)) == utc(u), acum


def test_paznicul():
    """Pornește o dată pe seară; dacă prețurile nu sunt gata, încearcă din nou după jumătate de oră; după reușită tace până a doua seară."""
    d = TMP / "paznic" / "bursa"
    d.mkdir(parents=True)
    ceas, pornite, stop = {"t": utc("2027-01-04 21:00")}, [], threading.Event()

    class Proces:
        def __init__(self, cod):
            self.returncode, self.cod, self.pasi = None, cod, 0

        def poll(self):
            self.pasi += 1
            if self.pasi >= 3 and self.returncode is None:
                self.returncode = self.cod
                if self.cod == B.GATA:
                    (d / "stare.json").write_text("{}")
                    os.utime(d / "stare.json", (ceas["t"], ceas["t"]))
            return self.returncode

    def porneste(_r, _d, lectie=False):
        assert not lectie, "fără istoric nu se învață nimic"
        pornite.append(ceas["t"])
        return Proces((B.LIPSA, B.LIPSA, B.GATA, B.GATA)[len(pornite) - 1])

    class Oprire:
        is_set = stop.is_set

        def wait(self, _s):
            ceas["t"] += 60
            if ceas["t"] > utc("2027-01-06 12:00"):
                stop.set()
    (d / "stare.json").write_text("{}")
    os.utime(d / "stare.json", (utc("2027-01-01 22:30"),) * 2)
    B.supravegheaza(TMP, d, Oprire(), porneste=porneste, acum=lambda: ceas["t"], dupa_pornire=0)
    ore = [datetime.fromtimestamp(t, timezone.utc).strftime("%d %H:%M") for t in pornite]
    assert len(ore) == 4 and ore[0] == "04 22:15" and ore[1][:5] == "04 22" and ore[2][:5] == "04 23" and ore[3] == "05 22:15", ore


def test_lectiile_asculta():
    """Lecțiile merg numai cât e voie antrenarea, cel mult patru pe zi, una câte una; pusă pe „nu”, cea începută se oprește; seara contului are întâietate."""
    d = TMP / "lectii" / "bursa"
    (d.parent / "dirijor").mkdir(parents=True)
    d.mkdir()
    (d / "istoric.npz").write_bytes(b"x")
    voie = lambda v: (d.parent / "dirijor" / "comenzi.json").write_text(json.dumps({"creiere": {"pornit": v}}))
    voie(False)
    gata = lambda t: ((d / "stare.json").write_text("{}"), os.utime(d / "stare.json", (t, t)))
    ceas, pornite, stop = {"t": utc("2027-01-05 08:00")}, [], threading.Event()
    gata(utc("2027-01-04 22:20"))

    class Proces:
        def __init__(self, lectie):
            self.returncode, self.lectie, self.la, self.stdin = None, lectie, ceas["t"], open(os.devnull, "w")

        def poll(self):
            if self.returncode is None and ceas["t"] - self.la >= 240:
                self.returncode = B.GATA
                if self.lectie:
                    L_ = Ec._lista(d)
                    Ec._pune(d, L_ + [{"nr": len(L_), "facuta_la": ceas["t"], "pana_la": "x"}])
                else:
                    gata(ceas["t"])
            return self.returncode

        def kill(self):
            self.returncode = -9

        def wait(self, _s=None):                             # nu răspunde la bună-voie: se oprește cu forța
            if self.returncode is None:
                raise subprocess.TimeoutExpired("x", 1)
            return self.returncode

    def porneste(_r, _d, lectie=False):
        assert all(p.returncode is not None for p in pornite), "un singur proces odată"
        pornite.append(Proces(lectie))
        return pornite[-1]
    pasi = [(utc("2027-01-05 09:00"), lambda: voie(True)), (utc("2027-01-05 09:06"), lambda: voie(False)), (utc("2027-01-05 11:00"), lambda: voie(True))]

    class Oprire:
        is_set = stop.is_set

        def wait(self, _s):
            ceas["t"] += 60
            while pasi and ceas["t"] >= pasi[0][0]:
                pasi.pop(0)[1]()
            if ceas["t"] > utc("2027-01-06 06:00"):
                stop.set()
    B.supravegheaza(TMP, d, Oprire(), porneste=porneste, acum=lambda: ceas["t"], dupa_pornire=0)
    ora = lambda p: datetime.fromtimestamp(p.la, timezone.utc).strftime("%d %H:%M")
    lectii, seri_ = [p for p in pornite if p.lectie], [ora(p) for p in pornite if not p.lectie]
    assert [p.returncode for p in lectii[:3]] == [B.GATA, -9, B.GATA] and ora(lectii[0]) == "05 09:00" and ora(lectii[2]) == "05 11:00", [(ora(p), p.returncode) for p in lectii]
    assert seri_ == ["05 22:15"], seri_
    pe_zi = {}
    for x in Ec._lista(d):
        pe_zi[Ec._ziua(x["facuta_la"])] = pe_zi.get(Ec._ziua(x["facuta_la"]), 0) + 1
    assert pe_zi == {"2027-01-05": 4, "2027-01-06": 4}, pe_zi


def test_echipa():
    """Pornește cu cele opt din pachet; crește până la 32, apoi pleacă cea mai veche; o rețea stricată lipsește, iar fără niciuna bună răspund cele din pachet."""
    d, g = TMP / "echipa", np.random.default_rng(3)
    pachet = C.retele()
    assert len(pachet) == 8 and Ec.starea(d)["cate"] == 8 and len(Ec.citeste(d)) == 8 and Ec.urmatoarea(d) == 8
    noua = lambda: {**{k: v + g.normal(0, .01, v.shape).astype(np.float32) for k, v in pachet[0].items()}, "nota": 1.5}
    t = utc("2027-02-01 03:00")
    for k in range(26):
        r = Ec.adauga(d, noua(), "2027-01-29", t + 60 * k)
        assert r["nr"] == 8 + k
    L_ = Ec._lista(d)
    assert len(L_) == 32 and [x["nr"] for x in L_] == list(range(2, 34)) and len(list((d / "echipa").glob("*.npz"))) == 32 and not (d / "echipa" / "r1.npz").exists()
    s = Ec.starea(d, t + 3600)
    assert (s["cate"], s["azi"], s["pana_la"]) == (32, 26, "2027-01-29") and Ec.starea(d, t + 90000)["azi"] == 0 and Ec.urmatoarea(d) == 34
    X = g.normal(0, 1, (50, len(pachet[0]["mu"]))).astype(np.float32)
    assert np.abs(C.raspunde(Ec.citeste(d), X)).max() <= 1
    (d / "echipa" / "r5.npz").write_bytes(b"stricat")
    assert len(Ec.citeste(d)) == 31
    (d / "echipa.json").write_text("{", "utf-8")
    assert len(Ec.citeste(d)) == 8 and np.allclose(C.raspunde(Ec.citeste(d), X), C.raspunde(pachet, X))


def test_fisierul_citit_chiar_atunci():
    """Pe Windows, pagina poate ține fișierul deschis o clipă: scrierea așteaptă, nu cade."""
    f, adevarat, n = TMP / "tinut" / "x.json", os.replace, []

    def tinut(a, b):
        n.append(1)
        if len(n) < 4:
            raise PermissionError("ținut de pagină")
        return adevarat(a, b)
    os.replace = tinut
    try:
        Ec._scrie(f, b"1")
        assert f.read_bytes() == b"1" and len(n) == 4
        os.replace = lambda a, b: (_ for _ in ()).throw(PermissionError("mereu"))
        try:
            K.inlocuieste(f, f, 2)
            raise AssertionError("trebuia să spună că nu se poate")
        except PermissionError:
            pass
    finally:
        os.replace = adevarat


def test_istoricul():
    """Zilele noi se lipesc de cele vechi fără salt, și după o divizare, și după un dividend."""
    n = len(LUME["SPY"]["zile"])
    vechi = pana(LUME, n - 20)
    nou = {s: {**d, "zile": d["zile"][n - 200:], **{k: d[k][n - 200:] / (4 if k in "ohlca" else .25) for k in "ohlcav"}} for s, d in LUME.items()}      # între timp, toate s-au divizat cu patru
    for s in nou:
        nou[s]["a"] = nou[s]["a"] * .99
    I_ = Ec.lipeste(vechi, nou)
    for s in ("SPY", "GLD", "^VIX"):
        a = I_[s]
        assert a["zile"] == LUME[s]["zile"] and np.allclose(a["c"], LUME[s]["c"] / 4) and np.allclose(a["a"], LUME[s]["a"] / 4 * .99) and np.allclose(a["v"], LUME[s]["v"] * 4)
    f = TMP / "istoric" / "istoric.npz"
    Ec.scrie_istoricul(f, I_)
    J = Ec.istoricul(f)
    assert set(J) == set(F.TOATE) and J["SPY"]["zile"] == LUME["SPY"]["zile"] and np.allclose(J["GLD"]["a"], I_["GLD"]["a"], rtol=1e-6)
    assert Ec.lipeste({"X": {k: v for k, v in pana(LUME, 5)["SPY"].items()}}, {"X": nou["SPY"]})["X"]["zile"] == nou["SPY"]["zile"], "fără nicio zi comună rămâne numai ce a venit acum"
    f.write_bytes(b"x")
    assert Ec.istoricul(f) is None and Ec.istoricul(TMP / "nu-e.npz") is None


def test_lectia():
    """O lecție adevărată, scurtă: rețeaua învață, intră în echipă, iar ecranul o vede fără să pară că s-a făcut seara. Oprită pe drum, nu lasă nimic."""
    d, lung = TMP / "lectia", lume(1620, 7)
    Ec.scrie_istoricul(d / "istoric.npz", lung)
    (d / "stare.json").write_text(json.dumps({"stare": "merge", "cont": {}}))
    os.utime(d / "stare.json", (1000, 1000))
    assert L.lectia(d, 1.8e9, oprire=lambda: True) is None and not (d / "echipa.json").exists()
    r = L.lectia(d, 1.8e9, pasi=3)
    s = json.loads((d / "stare.json").read_text("utf-8"))
    assert r["nr"] == 8 and r["pana_la"] == lung["SPY"]["zile"][-1] and len(Ec.citeste(d)) == 9 and s["echipa"]["cate"] == 9 and s["echipa"]["azi"] == 1 and int((d / "stare.json").stat().st_mtime) == 1000
    P, zile, *x, cx = L.panou(lung, "2099-01-01")
    e = I.exemple(C.masa(P, *x, cx))
    a, b, c = (I.invata(e, k, 30) for k in (1, 1, 2))
    assert np.array_equal(a["W0"], b["W0"]) and not np.array_equal(a["W0"], c["W0"]), "aceeași sămânță, aceeași rețea"
    assert a["nota"] > I.invata(e, 1, 1)["nota"] and e["X"].shape[1] == len(C.retele()[0]["mu"]) and e["zi"].max() <= len(zile) - 3, "învață; ultimele două zile n-au încă urmare"
    Ec.scrie_istoricul(TMP / "scurt" / "istoric.npz", LUME)
    assert L.lectia(TMP / "scurt", 1.8e9) is None, "din prea puțin nu învață"


def test_yahoo():
    sf = utc("2027-01-04 21:00")
    r = {"chart": {"result": [{"meta": {"gmtoffset": -18000, "currentTradingPeriod": {"regular": {"end": sf}}}, "timestamp": [utc("2026-12-31 14:30"), utc("2027-01-04 14:30")],
                              "indicators": {"quote": [{"open": [1, 2], "high": [1, 2], "low": [1, 2], "close": [1, None], "volume": [5, 6]}], "adjclose": [{"adjclose": [.9, 2]}]}}]}}
    d = Y.citeste(r)
    assert d["zile"] == ["2026-12-31", "2027-01-04"] and d["a"][0] == .9 and np.isnan(d["c"][1])
    assert Y.ultima_incheiata(d, sf - 60) == "2026-12-31" and Y.ultima_incheiata(d, sf + 60) == "2026-12-31" and Y.ultima_incheiata(d, sf + 901) == "2027-01-04", "bara zilei de azi se numără abia după închidere"
    for rau in ({}, {"chart": {"result": None}}, {"chart": {"result": [{"meta": {}, "timestamp": []}]}}, {"chart": {"result": [{"meta": {}, "indicators": {"quote": [{}]}}]}}):
        assert Y.citeste(rau) is None

    class Sesiune:
        cereri = 0

        def __init__(self, cod):
            self.cod = cod

        def get(self, adresa, params, timeout):
            Sesiune.cereri += 1
            assert adresa.startswith("https://query") and set(params) == {"period1", "period2", "interval", "events"}, "numai prețuri publice, nimic despre cont"
            return type("R", (), {"status_code": self.cod, "json": lambda s: r})()
    o = Y.aduce(("SPY", "^VIX"), dormi=lambda s: None, sesiune=Sesiune(200))
    assert set(o) == {"SPY", "^VIX"}
    Sesiune.cereri = 0
    try:
        Y.aduce(F.TOATE, dormi=lambda s: None, sesiune=Sesiune(429))
        raise AssertionError("trebuia să se oprească")
    except Y.Refuzat:
        assert Sesiune.cereri == 24, "opt simboluri refuzate la rând, câte trei încercări, apoi se lasă"


def test_o_zi():
    """Banii ies la socoteală: valoarea de mâine = cea de azi + câștig − cost + dobândă."""
    S = K.nou("2027-01-01")
    S["ordine"] = {"GLD": 2000.0, "USO": -1000.0, "TLT": 3000.0}
    vol = {"GLD": 1e9, "USO": 2e7, "TLT": 5e6}
    r = K.trece_ziua(S, "2027-01-04", {"GLD": .5}, {"GLD": .01, "USO": -.02, "TLT": 0.0}, .04 / 252, vol)      # nu ținea nimic peste noapte: saltul de la deschidere nu e al lui
    cost = 2000 * 2e-4 + 1000 * 4e-4 + 3000 * 8e-4
    assert aproape(r["castig"], 20 + 20, 1e-2) and aproape(r["cost"], cost, 1e-2) and aproape(r["dobanda"], 10000 * .04 / 252, 1e-2), r
    assert aproape(S["valoare"], 10000 + 40 - cost + 10000 * .04 / 252) and S["pozitii"]["USO"]["usd"] == -980.0 and S["ordine"] == {}
    inainte, liber = S["valoare"], S["valoare"] - (2020 - 980 + 3000)
    S["ordine"] = {"GLD": 0.0, "USO": 500.0, "TLT": 3100.0}
    r = K.trece_ziua(S, "2027-01-05", {"GLD": .1, "USO": .1}, {"GLD": .3, "USO": .1}, .04 / 252, vol)        # TLT fără preț azi: nu se mișcă și nu se schimbă
    assert "GLD" not in S["pozitii"] and S["pozitii"]["TLT"]["usd"] == 3000.0 and aproape(S["pozitii"]["USO"]["usd"], 550.0) and S["pozitii"]["USO"]["de_la"] == "2027-01-05"
    cost, dob = 2222 * 2e-4 + (1078 + 500) * 4e-4, liber * .04 / 252 - 980 * .01 / 252
    assert aproape(S["valoare"], inainte + 202 - 98 + 50 - cost + dob, 1e-9), "GLD iese la deschidere, deci nu ia și ziua; USO trece pe LONG"
    T = [x for x in S["tranzactii"] if x["zi"] == "2027-01-05"]
    assert {x["fond"] for x in T} == {"GLD", "USO"} and all("castig" in x for x in T)
    assert aproape(sum(x["castig"] for x in T) + sum(x["castig"] for x in S["pozitii"].values()), S["valoare"] - 10000 - S["total"]["dobanda"], 1e-4), "câștigul fiecărui fond, adunat, e câștigul contului fără dobândă"


def test_indatorat():
    """Cu mai multe poziții decât bani, împrumutul se plătește."""
    S = K.nou("2027-01-01")
    S["pozitii"] = {"TLT": {"usd": 25000.0, "de_la": "2027-01-01", "castig": 0.0}}
    r = K.trece_ziua(S, "2027-01-04", {"TLT": 0.0}, {"TLT": 0.0}, .04 / 252, {})
    assert aproape(r["dobanda"], -15000 * .05 / 252, 1e-2)


def test_hotararea():
    S, vol = K.nou("2027-01-01"), {p: 1e9 for p in F.FONDURI}
    o = K.hotaraste(S, {p: .5 for p in ("SPY", "QQQ", "GLD", "TLT", "UUP", "EEM", "XLE", "XLF")} | {"USO": -.5}, vol)
    assert sum(map(abs, o.values())) <= 30000.01 and max(map(abs, o.values())) <= 3000.01 and o["USO"] < 0, o
    o = K.hotaraste(S, {"SPY": .005, "QQQ": .012, "IWM": .012, "EWJ": .012, "GLD": .004}, vol)
    assert all(abs(u) >= K.minim.MINIM for u in o.values()) and aproape(sum(o.values()), 410.0, .01) and "GLD" not in o, o      # banii mici se strâng la cele mari, din aceeași clasă; singurul din clasa lui, prea mic, nu se deschide
    S["pozitii"] = {"SPY": {"usd": 1000.0, "de_la": "x", "castig": 0.0}, "GLD": {"usd": 1000.0, "de_la": "x", "castig": 0.0}, "TLT": {"usd": 900.0, "de_la": "x", "castig": 0.0}}
    o = K.hotaraste(S, {"SPY": .115, "GLD": .13}, vol)
    assert set(o) == {"GLD", "TLT"} and o["TLT"] == 0.0, "o schimbare sub o cincime nu se face; ce nu se mai vrea se închide"
    assert K.hotaraste(S, {"EWK": .2}, {"EWK": 1e4}).get("EWK") is None, "cel mult 1% din volumul fondului"


def test_fara_viitor():
    """Ce hotărăște la închiderea unei zile nu se schimbă dacă prețurile de după ar fi altele."""
    mar = {"retea": .1, "trend": .6}
    n = len(LUME["SPY"]["zile"])
    alt = lume(samanta=2)
    amestec = {s: {**d, **{k: np.r_[d[k][:n - 30], alt[s][k][n - 30:]] for k in "ohlcav"}} for s, d in LUME.items()}
    g = np.random.default_rng(5)
    W = []
    for D in (LUME, amestec):
        P, zile, *x, cx = L.panou(D, "2099-01-01")
        m = C.masa(P, *x, cx)
        if not W:
            k = len(m["nume"]) + len(m["nume_c"]) + len(F.CLASE)
            R = [{"mu": np.zeros(k, np.float32), "sd": np.ones(k, np.float32), "W0": g.normal(0, .2, (k, 8)), "W1": np.zeros(8), "W2": g.normal(0, .3, (8, 4)), "W3": np.zeros(4), "W4": g.normal(0, .5, (4, 1)), "W5": np.zeros(1)}]
        W.append(L.parti(m, R, mar))
    t = n - 33                                               # curățarea prețurilor greșite se uită la două zile de după: numai ele lipsesc din comparație
    for a, b in zip(*W):
        assert np.allclose(a[:t], b[:t], atol=1e-9) and not np.allclose(a[-5:], b[-5:]), "trecutul rămâne, viitorul se vede că s-a schimbat"


def seri(d, la):
    for i in la:
        e = L.seara(d, acum=1.8e9 + i, aduce=lambda *a, **k: pana(LUME, i), noteaza=lambda m: None)
    return e


def test_serile():
    """Seară de seară sau după o pauză, contul ajunge în același loc; fișierele stricate și prețurile vechi nu îl strică."""
    n, MAR = len(LUME["SPY"]["zile"]), L.MARIMI
    f = TMP / "marimi.json"
    f.write_text('{"retea": 0, "trend": 0.6}')
    L.MARIMI = f
    try:
        a = seri(TMP / "a", range(n - 12, n + 1))
        b = seri(TMP / "b", (n - 12, n - 7, n))
        assert a["cont"] == b["cont"] and a["pozitii"] == b["pozitii"] and a["cont"]["pozitii"] > 5 and a["zi"] == LUME["SPY"]["zile"][-1]
        assert aproape(a["cont"]["valoare"] - 10000, sum(c["net"] for c in a["clase"]) + a["cont"]["dobanda"], 2e-3), "pe clase, tot câștigul"
        assert all(abs(p["usd"]) > 0 and p["sens"] in ("LONG", "SHORT") and p["nume"] for p in a["pozitii"]) and len(a["curba"]) == 13
        c0 = (TMP / "a" / "cont.json").read_bytes()
        seri(TMP / "a", (n,))
        assert json.loads((TMP / "a" / "cont.json").read_text("utf-8")) == json.loads(c0), "aceeași seară făcută de două ori nu schimbă contul"
        for strica in ("spy", "putine"):
            brut = pana(LUME, n)
            if strica == "spy":
                del brut["SPY"]
            else:
                brut = {s: d for k, (s, d) in enumerate(brut.items()) if s in ("SPY", *F.CONTEXT) or k % 3}
            try:
                L.seara(TMP / "a", acum=1.8e9, aduce=lambda *a, **k: brut, noteaza=lambda m: None)
                raise AssertionError(strica)
            except L.Lipsa:
                assert json.loads((TMP / "a" / "cont.json").read_text("utf-8")) == json.loads(c0)
        (TMP / "b" / "cont.json").write_text("{", "utf-8")
        S = K.citeste(TMP / "b" / "cont.json")
        assert S and S["zi"] == LUME["SPY"]["zile"][n - 8], "un fișier stricat: se ia copia de dinainte"
        (TMP / "b" / "cont.ieri.json").unlink()
        try:
            seri(TMP / "b", (n,))
            raise AssertionError("nu se pornește un cont nou peste unul stricat")
        except L.Lipsa:
            pass
    finally:
        L.MARIMI = MAR


def test_fisierele_livrate():
    """Mărimile și rețelele din pachet se citesc și se potrivesc între ele."""
    mar = json.loads(L.MARIMI.read_text("utf-8"))
    assert mar["trend"] >= 0 and mar["retea"] >= 0 and mar["trend"] + mar["retea"] > 0
    assert len(F.FONDURI) == 129 and len(F.TOATE) == len(set(F.TOATE)) == 134 and set(c for c, _ in F.FONDURI.values()) == set(F.CLASE) == set(F.NUME_CLASE)
    if mar["retea"]:
        R = C.retele()
        P, zile, *x, cx = L.panou(LUME, "2099-01-01")
        m = C.masa(P, *x, cx)
        X, zi, pi = C.intrari(m, [len(zile) - 1])
        r = C.raspunde(R, X)
        assert len(R) == 8 and X.shape[1] == len(R[0]["mu"]) and r.shape == (len(zi),) and np.isfinite(r).all() and (np.abs(r) <= 1).all()


JS = r"""
const fs=require('fs'),vm=require('vm'),[A,F]=process.argv.slice(-2);const el=()=>({addEventListener(){},dataset:{},style:{},setAttribute(){},getAttribute(){},children:[],childNodes:[]});
const doc={...el(),documentElement:el(),createElement:()=>({...el(),content:el()}),getElementById:()=>null,querySelectorAll:()=>[],hidden:false};
const w={document:doc,addEventListener(){},matchMedia:()=>({matches:false,addEventListener(){}}),setInterval(){},setTimeout(){},localStorage:{getItem(){},setItem(){}},location:{hash:''},Intl,Date,Math,Number,String,Object,Array,Set,Map,JSON,console,isNaN};w.window=w;vm.createContext(w);
vm.runInContext(fs.readFileSync(A,'utf8'),w);const c=w.contAI,b=JSON.parse(fs.readFileSync(F,'utf8')),d={stare:'ruleaza',surse:[],cont:{},pozitii:[]},O={};c.S.d=d;
c.S.cont='bursa';O.lipsa=c.FA.portofoliu(d);c.LUAT.bursa={t:Date.now(),d:b};c.S.ecran='portofoliu';O.plin=c.FA.portofoliu(d);c.S.ecran='acasa';O.acasa=c.FA.acasa(d);c.S.cont='prudent';O.prudent=c.FA.portofoliu(d);c.S.cont='bursa';
c.LUAT.bursa={t:Date.now(),d:{...b,pozitii:[],ordine:[],tranzactii:[],curba:b.curba.slice(0,1),cont:{...b.cont,pozitii:0,levier:0}}};O.gol=c.FA.portofoliu(d);c.LUAT.bursa.d.regula="**unu** <b>\ndoi";O.regula=c.FA.portofoliu(d);c.MOD.dirijor={d:{claude:{},setari:{antrenare_cand:"nu"}},la:Date.now()};O.scoala=c.FA.scoala(d);c.LUAT.bursa.d.echipa={cate:32,cel_mult:32,pe_zi:4,azi:3,pana_la:"2027-02-01"};O.echipa=c.FA.portofoliu(d);c.LUAT.bursa={t:Date.now(),d:{...b,pozitii:[{...b.pozitii[0],nume:'<img src=x>',fond:'<b>',luni3:null,an:null}]}};O.rau=c.FA.portofoliu(d);c.LUAT.bursa={t:Date.now(),d:{stare:'nepornit'}};O.nepornit=c.FA.portofoliu(d);console.log(JSON.stringify(O));"""


def test_ecranul():
    node = shutil.which("node")
    if not node:
        return print("   (node lipsește: ecranul nu s-a verificat aici)")
    f = TMP / "a" / "stare.json"
    if not f.is_file():
        test_serile()
    r = subprocess.run([node, "-", str(RAD / "pariuai" / "static" / "ai" / "ai.js"), str(f)], input=JS, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-900:]
    O, e = json.loads(r.stdout), json.loads(f.read_text("utf-8"))
    assert not any(k in x for x in O.values() for k in ("undefined", "NaN", "[object", "Infinity", "Invalid")), [k for k, x in O.items() for q in ("undefined", "NaN", "[object") if q in x]
    assert "contul Bursa" in O["plin"] and "Ce clase aduc bani" in O["plin"] and all(c["nume"] in O["plin"] for c in e["clase"]) and O["plin"].count('<td class="c-nume">') == len(e["pozitii"]) and "b-curba" in O["plin"]
    assert "<h1>Contul Bursa " in O["acasa"] and "în exercițiu" in O["acasa"] and "Ce clase aduc bani" not in O["prudent"] and 'data-v="bursa"' in O["prudent"], "se trece dintr-un cont în altul"
    assert "b-curba" not in O["gol"] and "Nicio schimbare la următoarea deschidere" in O["gol"]
    assert not any(k in O["gol"] for k in ("Ce clase aduc bani", "Ce ține", "Ultimele schimbări")) and all(k in O["plin"] for k in ("Ce ține", "Ultimele schimbări", "De ce nu e pe Kraken"))   # înainte de prima deschidere: fără rânduri goale
    assert "Răspund 8 rețele din 32, învățate până la 31 decembrie. Cât antrenarea e oprită, rămân acestea." in O["scoala"] and "Răspund 32 de rețele din 32, învățate până la 1 februarie. Azi a învățat 3 noi din 4." in O["echipa"]
    assert "Cum hotărăște" in O["regula"] and "<b>unu</b> &lt;b&gt;" in O["regula"] and "De ce nu e pe Kraken" in O["gol"]
    assert "<img" not in O["rau"] and "&lt;img" in O["rau"] and "Fără istoric" in O["rau"]
    assert all('data-v="bursa"' not in O[k] and "Ce clase aduc bani" not in O[k] for k in ("lipsa", "nepornit")), "cât contul n-a pornit, pagina e ca înainte"


def test_legaturile():
    """Motorul îl pornește numai cu steagul lui, iar pagina îi citește starea pe loc."""
    assert '("bursa", "BURSA", "cont-bursa")' in (RAD / "pariuai" / "engine.py").read_text("utf-8")
    assert '"/api/bursa"' in (RAD / "pariuai" / "web_cache.py").read_text("utf-8") and '@app.get("/api/bursa")' in (RAD / "pariuai" / "web.py").read_text("utf-8")
    t = "".join(p.read_text("utf-8") for p in (RAD / "pariuai" / "bursa").glob("*.py"))
    assert not any(k in t for k in ("keyring", "private", "ordin_real", "POST", ".post(")), "numai citire: nicio cheie și niciun ordin trimis"


if __name__ == "__main__":
    for n, f in [(n, f) for n, f in list(globals().items()) if n.startswith("test_")]:
        f()
        print("OK", n, flush=True)
    shutil.rmtree(TMP, ignore_errors=True)
    print("Contul Bursa: trece")
