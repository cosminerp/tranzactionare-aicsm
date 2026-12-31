"""„Plasa adâncă” live (pariuai/plasa): motorul înghețat, bursa simulată prudentă, limitele, oprirea la −5%, repornirea fără dubluri, contabilitatea la cent, fluxurile
(reconectare, număr sărit, date vechi), selecția zilnică, simulatorul studiului, verdictul și procesul separat. Fără rețea: un server WebSocket minuscul pe 127.0.0.1 și mesaje construite.
Rulare: python tests/test_plasa.py (sub un minut). Nu depinde de steagurile din rădăcină, de oră sau de variabilele de mediu."""
import base64
import calendar
import hashlib
import http.client
import json
import math
import os
import random
import socket
import sqlite3
import struct
import subprocess
import sys
import tempfile
import threading
import time
import types
import urllib.request
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
for _v in ("PARIUAI_DATA", "HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
    os.environ.pop(_v, None)
os.environ["NO_PROXY"] = "127.0.0.1"
import numpy as np  # noqa: E402

from pariuai import plasa  # noqa: E402
from pariuai.plasa import comparatie, fluxuri as fx, formator as FM, protocol, verdict  # noqa: E402
from pariuai.plasa.bursa import ATINS, EGAL, IMEDIAT, TRECUT, Bursa, Latenta  # noqa: E402
from pariuai.plasa.carte import Carte  # noqa: E402
from pariuai.plasa.conturi import Poarta  # noqa: E402
from pariuai.plasa.inregistrare import Inregistrare, citeste  # noqa: E402
from pariuai.plasa.proces import Proces  # noqa: E402
from pariuai.plasa.samanta import seminte  # noqa: E402
from pariuai.plasa.simulator_studiu import StareSim, simuleaza, valuri  # noqa: E402

DATE = Path(__file__).with_name("date_plasa")
TMP = Path(tempfile.mkdtemp(prefix="test_plasa_"))


PROT = protocol.incarca()
B, S = FM.JOS, FM.SUS
T0 = calendar.timegm((2026, 12, 28, 10, 0, 0)) * 1000            # o oră oarecare, fixă; nimic nu depinde de ceasul calculatorului


def _fara_retea(*_a, **_k):
    raise AssertionError("testul a încercat să iasă în rețea")


urllib.request.urlopen = http.client.HTTPSConnection.connect = _fara_retea      # orice citire REST adevărată strică testul


def egal(a, b, e=1e-9):
    return abs(a - b) <= e * max(1.0, abs(b))


class Ceas:
    """Ceas de test: ora e cea pe care o spunem noi."""
    corectie = corectie_binance = 0.0
    eroare_ms = 1.0

    def __init__(self, t=T0):
        self.t = t

    def ms(self):
        return self.t

    def brut(self):
        return float(self.t)

    def masoara(self, *_a, **_k):
        return True


def samanta(n=3, pas=0.01, lot=2, S_pb=10.0, scor_bun=True, binance=True, adv=1e9):
    """n piețe inventate, toate la prețul 100, cu umbră pe plus (deci alese)."""
    u = {"net": [1.0 + 0.1 * i for i in range(14)], "umpleri": [5] * 14} if scor_bun else {"net": [-1.0] * 14, "umpleri": [5] * 14}
    z = [f"2026-12-{d:02d}" for d in range(10, 24)]
    return {"zile": z, "excluse": ["PF_RUNEUSD"], "piete": {f"PF_T{i}USD": dict(pas=pas, zecimale=lot, S=S_pb, sigma=5.0, adv_usd=adv, beta=1.0, binance=f"T{i}USDT" if binance else None, scara=1.0,
                                                                                umbra={"1": {"net": [x * (1 + .01 * i) for x in u["net"]], "umpleri": u["umpleri"]}, "2": {"net": [0.0] * 14, "umpleri": [5] * 14}, "3.5": {"net": [-1.0] * 14, "umpleri": [5] * 14}})
                                                          for i in range(n)}}


class Banc:
    """Procesul întreg, hrănit cu mesaje construite, pe ceasul nostru: aceeași cale ca live, de la textul JSON până la registru."""
    def __init__(self, nume, sam=None, t=T0, rec=False, lim=None, prot=None):
        self.c = Ceas(t)
        p = json.loads(json.dumps(prot or PROT))
        p["limite"].update(lim or {})
        self.dosar = TMP / nume
        self.p = Proces(self.dosar, sam or samanta(), p, ceas=self.c, inregistreaza=rec)
        self.seq = {pf: 100 for pf in self.p.piete}
        self.ts = {pf: 10 for pf in self.p.piete}

    def m(self, d, flux="K"):
        self.p.mesaj((flux, json.dumps(d)), self.c.t)

    def gata(self):
        self.p.goleste_schimbarile(self.c.t)
        self.p.bate(self.c.t)

    def trece(self, ms, pas=100):
        """Timpul trece; tickerul vine în fiecare secundă, ca de la bursă."""
        s = self.c.t + ms
        while self.c.t < s:
            v = self.c.t // 1000
            self.c.t = min(self.c.t + pas, s)
            if self.c.t // 1000 != v and self.p.k_sus:
                for pf in self.p.piete:
                    self.ticker(pf)
            self.gata()

    def leaga(self, bid=9995, ask=10005, binance=True):
        self.p.mesaj(("K", None, "sus", ""), self.c.t)
        for pf in self.p.piete:
            self.carte(pf, bid, ask)
            self.ticker(pf)
        if binance:
            self.p.mesaj(("B", None, "sus", ""), self.c.t)
        for pf, p in self.p.piete.items():
            m0 = self.c.t // 60000
            r = random.Random(pf)
            k = {m0 - i: 100 * (1 + r.gauss(0, 5e-4)) for i in range(120, 0, -1)}
            self.p.mesaj(("R", (pf, k, dict(k))), self.c.t)
        self.gata()

    def carte(self, pf, bid, ask, cant=50.0, niveluri=60):
        pas = self.p.piete[pf].pas
        self.niv = getattr(self, "niv", {})
        self.niv[pf] = ({bid - i: cant for i in range(niveluri)}, {ask + i: cant for i in range(niveluri)})
        self.m(dict(feed="book_snapshot", product_id=pf, timestamp=self.c.t, seq=self.seq[pf], tickSize=None, bids=[dict(price=P * pas, qty=q) for P, q in self.niv[pf][0].items()], asks=[dict(price=P * pas, qty=q) for P, q in self.niv[pf][1].items()]))

    def nivel(self, pf, parte, P, q, ts=None, seq=None):
        self.seq[pf] = self.seq[pf] + 1 if seq is None else seq
        D = self.niv[pf][0 if parte == "buy" else 1]
        D.__setitem__(P, q) if q else D.pop(P, None)
        self.m(dict(feed="book", product_id=pf, side=parte, seq=self.seq[pf], price=P * self.p.piete[pf].pas, qty=q, timestamp=self.c.t if ts is None else ts))

    def muta(self, pf, bid, ask, cant=50.0):
        """Piața se mută la un preț nou, nivel cu nivel, fără tranzacții."""
        b, a = self.niv[pf]
        sus = bid > max(b)
        for parte, D, tinta in ((("sell", a, ask), ("buy", b, bid)) if sus else (("buy", b, bid), ("sell", a, ask))):
            for P in [P for P in D if (P > tinta if parte == "buy" else P < tinta)]:
                self.nivel(pf, parte, P, 0)
            if tinta not in D:
                self.nivel(pf, parte, tinta, cant)
        self.gata()

    def tranz(self, pf, parte, P, q, tip="fill", ora=None):
        self.ts[pf] += 1
        self.m(dict(feed="trade", product_id=pf, uid=f"u{self.ts[pf]}", side=parte, type=tip, seq=self.ts[pf], time=self.c.t if ora is None else ora, qty=q, price=P * self.p.piete[pf].pas))

    def ticker(self, pf, marcaj=None, rata=0.0):
        self.marc = getattr(self, "marc", {})
        self.rata = getattr(self, "rata", {})
        if marcaj is not None:
            self.marc[pf] = marcaj
        if rata:
            self.rata[pf] = rata
        self.m(dict(feed="ticker", product_id=pf, time=self.c.t, markPrice=self.marc.get(pf, 100.0), bid=1, ask=1, relative_funding_rate=self.rata.get(pf, 0.0), volumeQuote=1e6, suspended=False, post_only=False))

    def bin(self, pf, pret, ora=None):
        self.m(dict(stream="x", data=dict(e="aggTrade", s=self.p.piete[pf].binance, p=repr(pret), q="1", T=self.c.t if ora is None else ora, E=self.c.t)), "B")

    def ordine(self, cont="cont"):
        c = {x.nume: x for x in self.p.conturi}[cont]
        return {(pf, k): o for pf, b in c.bursa.items() for k, o in b.viu.items() if o}


PF = "PF_T0USD"


# ================= motorul și bursa =================
def test_amprente():
    a = hashlib.sha256((RAD / "pariuai/plasa/formator.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    assert a == "341379b4ca20f7c62dcee4db0ca739b277b4319e96ed7d20b47e49ec301d4424", "motorul R5 trebuie să fie cel din studiu, neschimbat"
    assert hashlib.sha256((DATE / "bursa_studiu.txt").read_bytes().replace(b"\r\n", b"\n")).hexdigest() == "38c9af853746b34769622f85690faf31a3e7ca398e61c3ac4f70e2b239fdf5aa"
    assert PROT["regula"]["motor_sha256"] == a and PROT["amprenta"] == protocol.amprenta(RAD / "pariuai/plasa/protocol.json")
    d = TMP / "protocol"
    d.mkdir()
    s = (RAD / "pariuai/plasa/protocol.json").read_bytes()
    (d / "protocol.sha256").write_bytes((RAD / "pariuai/plasa/protocol.sha256").read_bytes())
    (d / "protocol.json").write_bytes(s.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    protocol.incarca(d)                                      # sfârșiturile de rând de Windows nu schimbă amprenta
    (d / "protocol.json").write_bytes(s.replace(b'"t_minim": 2.0', b'"t_minim": 1.0'))
    try:
        protocol.incarca(d)
    except RuntimeError:
        return
    raise AssertionError("un protocol schimbat trebuie să oprească pornirea")


def test_nicio_cale_de_ordine():
    """În tot pachetul: nicio adresă de ordine, nicio cheie, nicio trimitere; citirile merg numai la cele trei adrese publice."""
    for f in (RAD / "pariuai/plasa").glob("*.py"):
        t = f.read_text(encoding="utf-8").lower()
        for x in ("sendorder", "editorder", "cancelorder", "api_key", "apikey", "authent", "secret", "urllib.request.request(", "method=", '"post"', "signed_challenge", "keyring"):
            assert x not in t, (f.name, x)
    for u in ("https://futures.kraken.com/derivatives/api/v3x/", "http://futures.kraken.com/derivatives/api/v3/tickers", "https://exemplu.ro/"):
        try:
            fx.citeste(u)
        except ValueError:
            continue
        raise AssertionError(u)


def bursa_studiu():
    m = types.ModuleType("bursa_studiu")
    vechi = sys.modules.get("formator")
    sys.modules["formator"] = FM
    try:
        exec(compile((DATE / "bursa_studiu.txt").read_text(encoding="utf-8"), "bursa_studiu", "exec"), m.__dict__)
    finally:
        if vechi is None:
            del sys.modules["formator"]
        else:
            sys.modules["formator"] = vechi
    return m.Bursa


class CarteInfinita:
    """Cantitate nesfârșită în față: la preț egal nu se umple niciodată (ca în studiu, când ora așezării nu se știe)."""
    class _D(dict):
        def get(self, *_a):
            return float("inf")
    a = b = _D()


def test_paritate_registru():
    """3 ore din registrul adevărat MON: bursa live dă aceleași umpleri și aceleași ordine ca bursa simulată din studiu, iar ea dă umplerile simulatorului C."""
    z = np.load(DATE / "proba_registru.npz")
    z = {k: z[k] for k in z.files}
    pas = float(z["pas"])
    t0, m0, T00 = (int(z[k]) for k in ("t0", "m0", "T0"))
    rt, nt, te = z["rt"], z["nt"], z["t4"]
    ib, jn, ie = np.searchsorted(rt, t0), np.searchsorted(nt, t0), np.searchsorted(te, t0)
    E = sorted([(int(te[i]), 1, i) for i in range(ie, len(te))] + [(int(rt[i]), 2, i) for i in range(ib, len(rt))] + [(int(nt[i]), 3, i) for i in range(jn, len(nt))])
    BS, INF = bursa_studiu(), 1 << 62

    class Jurnal:
        poarta = None
        respinse = 0

        def __init__(self):
            self.u, self.n = [], 0

        def mesaj(self, *_a):
            self.n += 1

        def umplere(self, pf, sens, pret, q, t, fel, inch):
            self.u.append((t, sens, fel, pret, q, int(inch)))
    med = lambda i: dict(ad_med_bid=float(z["mB"][i]), ad_med_ask=float(z["mA"][i]))
    for K in ("k1", "k0.3"):
        rez = []
        for live, egale in ((False, True), (False, False), (True, False)):      # studiul cu orele de așezare ale ordinelor; studiul fără ele; bursa live
            M = FM.Formator({"X": pas}, dict(k=float(K[1:]), gol=.4), {"X": float(z["cota"])})
            j = Jurnal()
            b = Bursa(M, "X", pas, Latenta(250), j, 0.0, CarteInfinita()) if live else BS(M, "X", pas, 250)
            x = M.P["X"]

            def cotatie(t, i):
                bb, ba = int(z["bb"][i]), int(z["ba"][i])
                if live:
                    b.cotatie(t, bb, ba, dict(fel="cotatie", piata="X", t=t, bid=bb * pas if bb > 0 else None, ask=ba * pas if ba > 0 else None, ad_bid=float(z["dB"][i]), ad_ask=float(z["dA"][i]), **med(i)))
                else:
                    b.cotatie(t, bb, ba, float(z["dB"][i]), float(z["dA"][i]), **med(i))
            binance = lambda t, p: b.reper(t, dict(fel="binance", piata="X", t=t, pret=p)) if live else b.binance(t, p)
            urm = lambda: min([v[0][0] for v in b.zb.values() if v], default=INF)
            mi = [-1]

            def marime(t):
                m = (t - T00 * 1000) // 60000 - m0
                if m != mi[0]:
                    mi[0] = m
                    M.la_eveniment(dict(piata="X", t=t, fel="marime", S=float(z["S"][m]), sigma=float(z["sig"][m]), baza=float(z["bz"][m])))
            for i in range(max(0, jn - 400), jn):
                binance(int(nt[i]), float(z["np"][i]))
            cotatie(int(rt[ib - 1]), ib - 1)
            b.zb = {B: [], S: []}
            x.zbor, x.cred = {B: [], S: []}, {B: None, S: None}
            for t, fel, i in E:
                while urm() <= t:
                    ta = urm()
                    marime(ta)
                    b.pana_la(ta)
                marime(t)
                if fel == 1:
                    a = (t, "S" if z["f4"][i] == 0 else "B", int(z["p4"][i]), float(z["q4"][i]))
                    b.tranzactie(*a) if live else b.tranzactie(*a, int(z["l4"][i]) if egale else None)
                elif fel == 2:
                    cotatie(t, i)
                else:
                    binance(t, float(z["np"][i]))
            rez.append((j.u if live else b.umpleri, dict(b.viu), x.poz))
        (uc, _v, _p), (us, vs, ps), (ul, vl, pl) = rez
        C = z[K]
        assert len(C) == len(uc) and all(a[0] == c[0] and a[1] == c[1] and egal(a[3], c[3]) and egal(a[4], c[4], 1e-3) for a, c in zip(uc, C))
        assert len(us) == len(ul) >= 2 and all(a[:3] == c[:3] and egal(a[3], c[3]) and egal(a[4], c[4]) and a[5] == c[5] for a, c in zip(us, ul)), (us, ul)
        assert egal(ps, pl) and all((vs[k] is None) == (vl[k] is None) and (vs[k] is None or vs[k][0] == vl[k][0]) for k in (B, S))


def un_ordin(lot=0.0, carte=None, lat=250, param=None):
    M = FM.Formator({PF: .01}, param)
    L = Latenta(lat)
    b = Bursa(M, PF, .01, L, None, lot, carte)
    M.la_eveniment(dict(piata=PF, t=0, fel="marime", S=10.0, sigma=5.0, baza=0.0))
    b.reper(-4000, dict(piata=PF, t=-4000, fel="binance", pret=100.05))
    b.cotatie(0, 10000, 10010, dict(fel="cotatie", piata=PF, t=0, bid=100.0, ask=100.1, ad_bid=1., ad_ask=1., ad_med_bid=1., ad_med_ask=1.))
    return M, b, L


def test_rand_si_latenta():
    c = Carte(.01)
    c.instantaneu(dict(bids=[dict(price=99.89, qty=7.0), dict(price=100.0, qty=1.0)], asks=[dict(price=100.1, qty=1.0)], seq=1, timestamp=0))
    M, b, L = un_ordin(carte=c)
    b.tranzactie(249, "S", 9000, 99)
    assert M.P[PF].poz == 0 and b.viu[B] is None             # înainte de 250 ms ordinul nu există la bursă
    b.pana_la(250)
    assert b.viu[B][0] == 9989 and b.viu[B][4] == 7.0        # 7 unități stăteau deja la prețul nostru
    b.tranzactie(300, "S", 9989, 3.0)
    b.tranzactie(301, "S", 9989, 4.0)
    assert M.P[PF].poz == 0 and b.viu[B][4] == 0.0           # exact cât era în față: încă nimic pentru noi
    b.tranzactie(302, "S", 9989, 0.25)
    assert egal(M.P[PF].poz, 0.25)                           # la rând
    b.tranzactie(303, "S", 9988, 0.1)
    assert egal(M.P[PF].poz, 0.35)                           # a trecut prin noi: cel mult cât s-a tranzacționat
    # treapta de cantitate: ordinul pleacă rotunjit în jos, motorul știe cât a plecat
    M, b, L = un_ordin(lot=.1)
    b.pana_la(250)
    assert egal(b.viu[B][1], .9) and egal(M.P[PF].cred[B][1], .9)
    # ordinul se mută, iar cel vechi e umplut în parte cât mesajul e pe drum: cel nou ajunge numai cu restul, nu cu toată cantitatea
    M, b, L = un_ordin()
    b.cotatie(2000, 9990, 10010, dict(fel="cotatie", piata=PF, t=2000, bid=99.9, ask=100.1, ad_bid=1., ad_ask=1., ad_med_bid=1., ad_med_ask=1.))
    b.tranzactie(2100, "S", 9980, 0.4)
    assert egal(M.P[PF].poz, 0.4) and b.viu[B][0] == 9989
    b.pana_la(2250)
    assert b.viu[B][0] == 9983 and egal(b.viu[B][1], 100 / 100.05 - 0.4)
    # latența mai mare (flux în urmă) se vede la ordinele hotărâte de atunci încolo
    M, b, L = un_ordin()
    L.ms = 900
    b.reper(4000, dict(piata=PF, t=4000, fel="binance", pret=99.94))      # Binance cade: cumpărarea se retrage
    b.pana_la(4800)
    assert b.viu[B] is not None
    b.pana_la(4900)
    assert b.viu[B] is None
    # post-only: piața a coborât sub ordinul aflat pe drum
    M, b, L = un_ordin()
    b.cotatie(100, 9970, 9985, dict(fel="cotatie", piata=PF, t=100, bid=99.7, ask=99.85, ad_bid=1., ad_ask=1., ad_med_bid=1., ad_med_ask=1.))
    b.pana_la(250)
    assert b.viu[B] is None or b.viu[B][0] < 9985
    # piața trece peste ordinul nostru fără tranzacții: umplere întreagă, cea proastă
    M, b, L = un_ordin(lat=1000)
    b.pana_la(1000)
    b.cotatie(3000, 9970, 9985, dict(fel="cotatie", piata=PF, t=3000, bid=99.7, ask=99.85, ad_bid=1., ad_ask=1., ad_med_bid=1., ad_med_ask=1.))
    assert egal(M.P[PF].poz * 100.05, 100.0, 1e-3)


def test_poarta():
    """În orice 10 secunde pleacă cel mult 500 de unități; ordinea se păstrează; același moment = același lot."""
    g, p = random.Random(3), Poarta()
    t, L = 0, []
    for _ in range(4000):
        t += g.choice((0, 0, 0, 3, 40, 200, 900))
        L.append((t, p.pleaca(t)))
    assert all(b >= a for a, b in L) and all(x[1] <= y[1] for x, y in zip(L, L[1:]))
    lot = {}
    for _a, b in L:
        lot[b] = lot.get(b, 0) + 1
    T = sorted(lot)
    for i, a in enumerate(T):
        s = 0
        for b in T[i:]:
            if b >= a + 10000:
                break
            s += 9 + lot[b]
        assert s <= 500, (a, s)
    assert p.asteptari > 0 and p.maxim <= 500
    p = Poarta()
    assert [p.pleaca(5) for _ in range(400)] == [5] * 400 and p.suma == 409      # o retragere generală încape într-un singur lot


def test_carte():
    g, c = random.Random(1), Carte(.5)
    c.instantaneu(dict(bids=[dict(price=50 - i * .5, qty=1.0) for i in range(5)], asks=[dict(price=51 + i * .5, qty=1.0) for i in range(5)], seq=9, timestamp=1))
    b, a, q = {100 - i: 1.0 for i in range(5)}, {102 + i: 1.0 for i in range(5)}, 9
    assert c.modificare(dict(seq=8, side="buy", price=50.0, qty=0.0, timestamp=1)) == 0 and c.bb == 100      # mesaj mai vechi decât instantaneul
    for i in range(3000):
        buy = g.random() < .5
        D = b if buy else a
        P = g.randint(80, 100) if buy else g.randint(102, 122)
        v = 0.0 if g.random() < .45 else float(g.randint(1, 9))
        q += 1
        vechi = (c.bb, c.ba)
        r = c.modificare(dict(seq=q, side="buy" if buy else "sell", price=P * .5, qty=v, timestamp=i))
        D.__setitem__(P, v) if v else D.pop(P, None)
        assert (c.bb, c.ba) == (max(b, default=0), min(a, default=0)) and (r == 1) == ((c.bb, c.ba) != vechi), i
    assert c.modificare(dict(seq=q + 2, side="buy", price=50.0, qty=1.0, timestamp=1)) == -1 and not c.ok and c.sarituri == 1
    assert c.modificare(dict(seq=q + 3, side="buy", price=50.0, qty=1.0, timestamp=1)) == -2
    c.instantaneu(dict(bids=[dict(price=10.0, qty=1.0), dict(price=9.5, qty=1.0)], asks=[dict(price=10.5, qty=2.0), dict(price=11.0, qty=8.0)], seq=1, timestamp=1))
    assert egal(c.pret_imediat(1, 4.0), (2 * 10.5 + 2 * 11) / 4) and egal(c.pret_imediat(-1, 4.0), (10 + 3 * 9.5) / 4)      # restul, la cel mai prost nivel văzut


def test_inceput_de_val():
    """Verificarea îndoielii principale: prima tranzacție a valului față de cel mai bun preț dinainte, și când registrul ajunge înaintea tranzacției."""
    x = Banc("val", samanta(1))
    x.leaga()
    p, t = x.p.piete[PF], x.c.t
    x.nivel(PF, "buy", 9996, 5.0, ts=t + 100)
    x.nivel(PF, "buy", 9996, 0, ts=t + 199)                  # valul a consumat nivelul; mesajul registrului a venit primul, cu o oră puțin mai mică
    x.tranz(PF, "sell", 9996, 5.0, ora=t + 200)
    assert p.valuri == [1, 1, 0.0]
    x.tranz(PF, "sell", 9995, 5.0, ora=t + 205)              # același val
    assert p.valuri[0] == 1
    x.nivel(PF, "sell", 10004, 5.0, ts=t + 300)
    x.tranz(PF, "buy", 10009, 1.0, ora=t + 400)              # prețul de la care pornește nu e cel pe care îl știam
    assert p.valuri[:2] == [2, 1] and egal(p.valuri[2], 5 / 10004 * 1e4)
    x.p.inchide()


# ================= procesul, pe mesaje construite =================
def test_cotare_si_limite():
    x = Banc("limite", samanta(40))
    x.leaga()
    x.trece(3000)
    p = x.p
    assert sum(p.cont.activ.values()) == 30 and p.stare(x.c.t)["stare"] == "merge"
    o = x.ordine()
    d = p.cont.ordine_deschise()
    assert len(o) == 60 and 2900 < d["cumparare_usd"] <= 3000 and 2900 < d["vanzare_usd"] <= 3000
    q = o[(PF, B)] if (PF, B) in o else next(iter(o.values()))
    assert 9930 < q[0] < 9995 - 6 or q[0] > 10005 + 6        # niciodată la cel mai bun preț: cel puțin 7 pb în spatele lui
    # cele mai bune 30 după scor: T10..T39 (scorul crește cu numărul pieței)
    assert {pf for pf, a in p.cont.activ.items() if a} == {f"PF_T{i}USD" for i in range(10, 40)}
    # valuri repetate pe aceeași piață: cel mult 300 USD pe piață
    pf = "PF_T39USD"
    x.tranz(pf, "sell", 9800, 50.0, tip="block")             # blocurile se fac în afara registrului: nu ne pot umple
    x.tranz(pf, "sell", 9800, 50.0, tip="ceva_nou")          # un tip necunoscut nu umple, dar se vede în stare
    x.tranz(pf, "sell", 9800, 50.0, tip="ceva_nou")
    x.trece(500)
    d = p.stare(x.c.t)["date"]
    assert p.cont.poz(pf) == 0 and d["tipuri_necunoscute"] == {"ceva_nou": 2} and d["tipuri_tranzactii"] == {"block": 1, "ceva_nou": 2}
    p.scrie(x.c.t)
    assert p.reg.c.execute("SELECT COUNT(*) FROM evenimente WHERE fel='tip_necunoscut'").fetchone()[0] == 1
    x.tranz(pf, "sell", 9800, 50.0, tip="partialLiquidation")      # lichidarea parțială trece prin registru: ne umple
    x.trece(500)
    assert p.cont.poz(pf) > 0 and p.stare(x.c.t)["date"]["tipuri_necunoscute"] == {"ceva_nou": 2}
    for _ in range(12):
        x.tranz(pf, "sell", 9800, 50.0)
        x.trece(21000, 500)
    assert 200 < abs(p.cont.poz(pf)) * 100 <= 301 and (pf, B) not in x.ordine()
    # valul general, pe toate piețele deodată: suma intrărilor pe o parte rămâne sub plafon, iar netul nu trece de 3.000 + ordinele deja pe drum
    for i in range(10, 40):
        x.tranz(f"PF_T{i}USD", "sell", 9800, 50.0)
    x.trece(30000, 500)
    net = sum(p.cont.poz(f) * 100 for f in p.piete)
    assert 2900 < net <= 3301, net
    assert not [k for k in x.ordine() if k[1] == B and not x.ordine()[k][3]]      # netul e la plafon: nicio cumpărare nouă
    p.inchide()


def test_date_rele():
    x = Banc("date_rele", samanta(3))
    x.leaga()
    x.trece(3000)
    p, a, b = x.p, "PF_T0USD", "PF_T1USD"
    assert len(x.ordine()) == 6
    # 1. număr sărit pe o piață: numai ordinele ei se retrag, după latență; cu instantaneu nou revine
    class Kr:
        def __init__(self):
            self.trimise, self.sus, self.reconectari = [], True, 0

        def trimite(self, d):
            self.trimise.append(d)
            return True

        def rupe(self, m):
            self.trimise.append("rupe")

        def opreste(self):
            pass
    p.kr = Kr()
    x.nivel(a, "buy", 9990, 5.0, seq=x.seq[a] + 2)
    x.gata()
    assert not p.piete[a].date_bune and [d["event"] for d in p.kr.trimise] == ["unsubscribe", "subscribe"] and p.kr.trimise[1]["product_ids"] == [a]
    assert (a, B) in x.ordine()                              # retragerea are și ea latență
    x.trece(400)
    assert {k[0] for k in x.ordine()} == {b, "PF_T2USD"} and p.n["resincronizari"] == 1
    x.trece(5000)
    x.carte(a, 9995, 10005)
    x.gata()
    x.trece(1000)
    assert (a, B) not in x.ordine() and (a, B) in x.ordine("des")      # contul rărește mesajele: după o retragere revine abia peste 15 s
    x.trece(11000)
    assert (a, B) in x.ordine() and p.piete[a].ms_fara_date >= 4000 and p.piete[b].ms_fara_date <= 1000
    # 2. fluxul Kraken rămâne în urmă: toate ordinele se retrag; după 10 s legătura se taie; când e din nou la zi, revin
    for i in range(80):
        x.nivel(b, "buy", 9900 - i % 7, 5.0 + i, ts=x.c.t - 9000)
    x.trece(1500)
    assert p.veche_k and p.stare(x.c.t)["stare"] == "asteapta_date" and "în urmă" in p.stare(x.c.t)["text"]
    assert p.lat.ms > 8000 and x.ordine()                    # vedem piața cu 9 s în urmă, deci și retragerea noastră se vede abia peste atât: între timp ordinele pot fi lovite
    x.trece(11000)
    assert not x.ordine() and p.kr.trimise.count("rupe") == 1
    for i in range(120):
        x.nivel(b, "buy", 9900 - i % 7, 5.0 + i)
    x.trece(17000)
    assert not p.veche_k and len(x.ordine()) == 6
    # 3. tăcere de peste 3 s, fără ca legătura să cadă
    p.k_sus = False                                          # (oprește tickerul bancului)
    s = x.c.t + 4000
    p.k_sus = True
    while x.c.t < s:
        x.c.t += 100
        x.gata()
    assert p.veche_k and not x.ordine()
    x.trece(17000)
    assert len(x.ordine()) == 6
    # 4. legătura cade: tot se retrage; registrul nu se mai crede până la instantaneul nou
    p.mesaj(("K", None, "jos", "probă"), x.c.t)
    for _ in range(5):
        x.c.t += 100
        x.gata()
    assert not x.ordine() and all(q.motiv == "Kraken deconectat" for q in p.piete.values())
    p.mesaj(("K", None, "sus", ""), x.c.t)
    x.trece(500)
    assert not x.ordine()
    for pf in p.piete:
        x.carte(pf, 9995, 10005)
    x.trece(17000)
    assert len(x.ordine()) == 6
    p.inchide()


def test_reperul():
    """Binance după un minut bun; marcajul Kraken imediat ce Binance nu merge, fără ca piața să rămână fără date (văzut pe stație: Binance până la 47 s în urmă)."""
    x = Banc("reper", samanta(2))
    x.leaga()
    p, q = x.p, x.p.piete[PF]
    assert not q.cu_binance
    rar = "PF_T1USD"
    for i in range(130):
        x.bin(PF, 100.0 + random.random() * .001)
        if i % 15 == 0:
            x.bin(rar, 100.0 + random.random() * .001)       # 4 tranzacții pe minut: ultimul preț ar fi mai vechi decât marcajul
        x.trece(1000)
    assert q.cu_binance and not p.piete[rar].cu_binance and q.ritm > 50 and p.piete[rar].ritm < 6 and len(x.ordine()) == 4
    for i in range(80):
        x.bin(PF, 100.0, ora=x.c.t - 30000)
    fara = q.ms_fara_date
    x.trece(1100)
    assert not q.cu_binance and q.date_bune and len(x.ordine()) == 4
    x.trece(5000)
    assert q.ms_fara_date == fara
    # prețul Binance se mută odată cu marcajul: ordinul se recalculează; o pereche nepotrivită nu devine reper
    p.lag_b = 0.0
    q._bn, q._bd = 5000.0, 1.0
    assert q.nepotrivita() and q.reper_nou(True, x.c.t + 10 ** 6, p.lim) is None
    p.inchide()


def test_siguranta():
    """MOVR la 25.12: spread 181 pb și finanțare 0,27% pe oră. Cât e așa, numai închideri; când își revine, intră din nou."""
    x = Banc("siguranta", samanta(3, S_pb=33.0))
    x.leaga(9990, 10010)
    x.trece(3000)
    p, a, b = x.p, "PF_T0USD", "PF_T1USD"
    assert len(x.ordine()) == 6
    x.muta(a, 9910, 10090)                                   # spread 180 pb
    x.ticker(b, rata=0.00274)
    x.trece(61000 * 17, 1000)
    o = x.ordine()
    assert {k[0] for k in o} == {"PF_T2USD"}, o.keys()
    s = p.stare(x.c.t)
    assert "180 pb" in s["piete"][a]["afara"] and s["piete"][b]["afara"] == "finanțare 0,27% pe oră" and "2 pe dinafară" in s["text"]
    assert p.umbre["k1"].motor.k_piata[a] is None            # și umbrele stau, ca scorul lor să fie al contului
    # o poziție veche se poate închide și atunci
    p.cont.motor.P[a].poz, p.cont.motor.P[a].t_poz = 1.0, x.c.t
    x.muta(a, 9911, 10090)
    x.trece(2000)
    assert (a, S) in x.ordine() and x.ordine()[(a, S)][3] is True
    p.cont.motor.P[a].poz = 0.0
    x.rata = {}
    x.trece(61000, 1000)
    assert p.piete[b].afara is None and (b, B) in x.ordine()
    p.inchide()


def test_bani_la_cent():
    """Umpleri, comisioane, finanțare, ieșire imediată după 24 h: netul contului = ce iese din registru, la cent; miezul nopții nu pierde nimic."""
    t = calendar.timegm((2026, 12, 28, 20, 0, 0)) * 1000
    x = Banc("bani", samanta(3), t=t)
    x.leaga()
    for pf in x.p.piete:
        x.ticker(pf, rata=0.0002)
    g, p = random.Random(5), x.p
    for i in range(420):
        pf = f"PF_T{g.randint(0, 2)}USD"
        if g.random() < .5:
            x.tranz(pf, g.choice(("sell", "buy")), 10000 + g.randint(-90, 90), round(g.uniform(.05, 3), 2))
        else:
            m = 10000 + g.randint(-25, 25)
            x.muta(pf, m - 5, m + 5)
            x.ticker(pf, m / 100)
        x.trece(60000, 5000 if i % 9 else 1000)
    assert p.zi == "2026-12-29"
    x.trece(24 * 3600000, 30000)                             # o zi fără tranzacții: pozițiile rămase ies imediat la 24 h
    p.scrie(x.c.t)
    r = p.reg.c
    feluri = {f for (f,) in r.execute("SELECT DISTINCT fel FROM umpleri")}
    assert {TRECUT, IMEDIAT} <= feluri and (EGAL in feluri or ATINS in feluri), feluri
    for c in p.conturi:
        bani = {}
        poz = {}
        for pf, sens, pret, cant, com, fel, nr in r.execute("SELECT piata, sens, pret, cant, comision, fel, nr FROM umpleri WHERE cont=? ORDER BY nr", (c.nume,)):
            assert egal(com, pret * cant * (5e-4 if fel == IMEDIAT else 2e-4)) and egal(cant * 100, round(cant * 100), 1e-6)
            bani[pf] = bani.get(pf, 0.0) - sens * pret * cant - com
            poz[pf] = poz.get(pf, 0.0) + sens * cant
        for pf, s in c.stoc.items():
            assert egal(poz.get(pf, 0.0), c.poz(pf), 1e-6), (c.nume, pf)
            assert abs(bani.get(pf, 0.0) + s.finantare - s.bani) < 1e-6
        total = sum(bani.values()) + sum(s.finantare for s in c.stoc.values()) + sum(poz.get(pf, 0) * p.piete[pf].marcaj for pf in p.piete)
        zile = r.execute("SELECT COALESCE(SUM(net),0) FROM zile WHERE cont=?", (c.nume,)).fetchone()[0]
        azi = sum(c.net_azi(pf) for pf in c.stoc)
        assert abs(total - c.net_total()) < 1e-6 and abs(zile + azi - c.net_total()) < 1e-6 and c.nr == r.execute("SELECT COUNT(*) FROM umpleri WHERE cont=?", (c.nume,)).fetchone()[0]
    assert p.cont.nr > 20 and sum(abs(s.finantare) for s in p.cont.stoc.values()) > 0
    # finanțarea: 1 unitate la 100, 0,02% pe oră, trei ore = 0,06 USD plătiți de cine a cumpărat
    c, s = p.cont, p.cont.stoc[PF]
    p.piete[PF].marcaj, p.piete[PF].finantare_ora = 100.0, .0002
    c.motor.P[PF].poz, s.t_fin, v = 1.0, x.c.t, s.finantare
    c.finanteaza(PF, x.c.t + 3 * 3600000)
    assert abs(s.finantare - v + .06) < 1e-9
    c.motor.P[PF].poz = 0.0
    p.reg.inchide()


def test_oprirea():
    """−5% din 10.000 USD: contul închide tot, imediat, și rămâne oprit și după repornire; umbrele merg mai departe."""
    x = Banc("oprire", samanta(12), lim=dict(plafon_net_usd=1e9))
    x.leaga()
    x.trece(3000)
    p = x.p
    for i in range(12):
        p.cont.motor.P[f"PF_T{i}USD"].poz = 3.0              # 300 USD pe fiecare piață
        p.cont.motor.P[f"PF_T{i}USD"].t_poz = x.c.t
        p.cont.stoc[f"PF_T{i}USD"].bani, p.cont.stoc[f"PF_T{i}USD"].murdar = -300.0, True
    x.trece(2000)                                            # la plafonul pieței cumpărările se retrag
    assert not [k for k in x.ordine() if k[1] == B]
    for i in range(12):                                      # totul coboară cu 13%
        x.muta(f"PF_T{i}USD", 8695, 8705)
        x.ticker(f"PF_T{i}USD", 87.0)
    x.trece(1200)
    assert not p.cont.oprit and p.cont.net_total() > -500
    for i in range(12):
        x.muta(f"PF_T{i}USD", 8595, 8605)
        x.ticker(f"PF_T{i}USD", 86.0)
    x.trece(1500)
    assert p.cont.oprit and "limita e -500 USD" in p.cont.oprit["motiv"] and not any(p.cont.poz(f) for f in p.piete) and not x.ordine()
    n = p.cont.net_total()
    assert -525 < n < -500 and p.stare(x.c.t)["stare"] == "oprit" and not p.des.oprit
    x.trece(20000, 500)
    assert not x.ordine() and x.ordine("k1") and p.cont.net_total() == n
    p.scrie(x.c.t)
    p.reg.inchide()
    y = Banc("oprire", samanta(12), t=x.c.t + 60000)
    y.leaga(8595, 8605)
    y.trece(5000)
    assert y.p.cont.oprit == p.cont.oprit and not y.ordine() and egal(y.p.cont.net_total(), n) and y.p.stare(y.c.t)["text"].startswith("Oprit automat")
    y.trece(86400000 - (y.c.t % 86400000) + 5000, 60000)     # nici a doua zi nu pornește singur
    assert y.p.cont.oprit and not any(y.p.cont.activ.values())
    y.p.inchide()


def test_repornire():
    """Procesul moare fără să apuce să închidă nimic; cel nou continuă din registru: fără dubluri, fără umpleri pentru timpul cât a stat."""
    x = Banc("repornire", samanta(3), rec=True)
    x.leaga()
    x.trece(3000)
    x.tranz(PF, "sell", 9950, 50.0)
    x.trece(6000, 500)
    p = x.p
    n1, poz1 = p.cont.nr, p.cont.poz(PF)
    assert n1 >= 1 and poz1 > 0 and p.reg.c.execute("SELECT COUNT(*) FROM umpleri WHERE cont='cont'").fetchone()[0] == n1
    alese = p.reg.c.execute("SELECT zi, piata, k, activ FROM alegeri").fetchall()
    p.rec.scrie(sincron=True)
    p.t_scris = x.c.t                                        # încă o umplere, care nu apucă să fie scrisă
    x.tranz("PF_T1USD", "buy", 10050, 50.0)
    x.gata()
    assert p.cont.nr > n1
    p.reg.c.close()                                          # moarte bruscă: nimic nu se mai scrie
    y = Banc("repornire", samanta(3), t=x.c.t + 1800000, rec=True)
    q = y.p
    assert q.piete[PF].ms_total >= 4000 and q.piete[PF].valuri[0] >= 1      # timpul acoperit al zilei nu se pierde la repornire
    assert q.reluat and q.cont.nr == n1 and egal(q.cont.poz(PF), poz1) and q.pornit_la == p.pornit_la and not y.ordine()
    y.p.mesaj(("K", None, "sus", ""), y.c.t)
    for pf in q.piete:
        y.m(dict(feed="trade_snapshot", product_id=pf, trades=[dict(product_id=pf, side="sell", type="fill", seq=1, time=y.c.t - 60000, qty=99.0, price=90.0), dict(product_id=pf, side="buy", type="fill", seq=2, time=y.c.t - 50000, qty=99.0, price=110.0)]))
    y.gata()
    assert q.cont.nr == n1                                   # tranzacțiile din pauză nu umplu nimic
    y.leaga()
    y.trece(3000)
    y.tranz("PF_T1USD", "buy", 10050, 50.0)
    y.trece(6000, 500)
    r = q.reg.c.execute("SELECT cont, nr FROM umpleri").fetchall()
    assert len(r) == len(set(r)) and q.cont.nr == n1 + 1 and q.reg.c.execute("SELECT zi, piata, k, activ FROM alegeri").fetchall() == alese
    assert q.cont.stoc[PF].t_fin >= y.c.t - 61000
    q.inchide()
    # înregistrarea: oprirea bruscă a lăsat fișierul orei neterminat; procesul nou scrie în altul și amândouă se citesc
    f = sorted((x.dosar / "flux").rglob("*.txt.gz"))
    assert [g.name for g in f] == ["10.txt.gz", "10_02.txt.gz"]
    assert all(sum(1 for _ in citeste(g)) >= 3 for g in f)
    p.rec.f.close()


def test_numaratoarea_noua():
    """Protocolul cere altă numărătoare: conturile încep de la zero, ce a fost înainte rămâne în bază, marcat și neluat în calcul; a doua repornire nu mai schimbă nimic."""
    vechi, nou = json.loads(json.dumps(PROT)), PROT
    del vechi["numaratoare"]                                 # așa era protocolul primei zile
    t0 = calendar.timegm((2026, 12, 25, 20, 0, 0)) * 1000
    x = Banc("numar", samanta(3), t=t0, prot=vechi)
    x.leaga()
    x.trece(3000)
    x.tranz(PF, "sell", 9950, 50.0)
    x.trece(4 * 3600000 + 600000, 20000)                     # trece și miezul nopții: ziua de 25 se încheie
    x.tranz("PF_T1USD", "buy", 10050, 50.0)
    x.trece(20000, 500)
    p, r = x.p, x.p.reg.c
    p.scrie(x.c.t)
    r.execute("DELETE FROM stare WHERE cheie='numaratoare'")
    r.execute("DROP TABLE numaratori")                       # baza scrisă de versiunea de dinainte nu le are
    (x.dosar / "verdict.json").write_text(json.dumps({"hotarare": "prea devreme"}), encoding="utf-8")
    nr1, net1, poz1 = p.cont.nr, p.cont.net_total(), p.cont.poz("PF_T1USD")
    umpl = r.execute("SELECT * FROM umpleri WHERE cont='cont' ORDER BY nr").fetchall()
    zile = r.execute("SELECT SUM(net) FROM zile WHERE cont='cont' AND zi='2026-12-25'").fetchone()[0]
    assert nr1 >= 2 and poz1 and p.zi == "2026-12-26" and zile
    p.reg.inchide()
    y = Banc("numar", samanta(3), t=x.c.t + 5000, prot=nou)
    q, r = y.p, y.p.reg.c
    assert not q.reluat and q.numar == {"nr": 2, "de_la": x.c.t + 5000} and q.cont.nr == 0 and not any(c.poz(pf) for c in q.conturi for pf in q.piete) and (y.dosar / "verdict_1.json").exists()
    assert [tuple(a[1:]) for a in r.execute("SELECT * FROM umpleri WHERE cont='cont@1' ORDER BY nr")] == [tuple(a[1:]) for a in umpl]      # nimic șters
    assert r.execute("SELECT SUM(net) FROM zile WHERE cont='cont@1' AND zi='2026-12-25'").fetchone()[0] == zile and r.execute("SELECT poz FROM stoc WHERE cont='cont@1' AND piata='PF_T1USD'").fetchone()[0] == poz1
    n = r.execute("SELECT nr, de_la, pana_la, in_calcul, umpleri FROM numaratori ORDER BY nr").fetchall()
    assert n == [(1, p.pornit_la, y.c.t, 0, nr1), (2, y.c.t, None, 1, None)], n
    assert q.umbre_zile("2026-12-27")[PF]["k1"][0][-1] == 2.3      # ziua veche nu intră nici în alegerea lățimii
    y.leaga()
    y.trece(17000)
    y.tranz(PF, "sell", 9950, 50.0)
    y.trece(8000, 500)
    s = q.stare(y.c.t)
    assert s["cont"]["umpleri_total"] == q.cont.nr == 1 and s["pornit_la"] >= y.c.t // 1000 - 60 and s["verdict"] is None and abs(s["cont"]["net_total"]) < 5
    assert s["numaratoare"]["nr"] == 2 and s["numaratoare"]["inainte"][0]["umpleri"] == nr1 and abs(s["numaratoare"]["inainte"][0]["net"] - net1) < .5
    q.inchide()
    z = Banc("numar", samanta(3), t=y.c.t + 60000, prot=nou)      # a doua repornire: continuă numărătoarea a doua
    assert z.p.reluat and z.p.cont.nr == 1 and z.p.numar == q.numar and z.p.pornit_la == q.pornit_la
    z.leaga()
    z.trece(24 * 3600000, 60000)
    r = z.p.reg.c
    R = verdict.socoteste(r, comparatie.deschide(z.dosar, 2), nou, "2026-12-27")
    assert R["zile"] == 1 and R["numaratoare"] == 2 and abs(R["conturi"]["cont"]["net_total_usd"] - r.execute("SELECT SUM(net) FROM zile WHERE cont='cont' AND zi='2026-12-26'").fetchone()[0]) < .01 and R["conturi"]["cont"]["umpleri"] == 1, R["zile"]
    z.p.inchide()


def test_ziua_si_alegerea():
    """Prima zi: exact alegerea studiului pe 10–23.12. Apoi zilele live intră în scor numai dacă au destule date."""
    sam = seminte()
    x = Banc("alegere", sam)
    x.trece(100)
    r = x.p.reg.c.execute("SELECT piata, k, scor, activ FROM alegeri ORDER BY loc").fetchall()
    assert len(r) == 68 and [a[0][3:-3] for a in r[:7]] == ["MOVR", "RIVER", "SOXS", "SOXL", "KAS", "STRK", "XMR"] and [a[1] for a in r[:7]] == [2, 1, 1, 1, 2, 3.5, 1] and sum(a[3] for a in r) == 30
    assert abs(r[0][2] - 4.02) < .01 and not {"PF_%sUSD" % m for m in "RUNE LUNA2 CTSI CATI GPS YFI MOG".split()} & set(x.p.piete)
    x.p.inchide()
    x = Banc("zile", samanta(2), t=calendar.timegm((2026, 12, 28, 23, 0, 0)) * 1000)
    x.leaga()
    p = x.p
    u = p.umbre_zile("2026-12-29")[PF]["k1"]
    assert u[0][-1] == 2.3 and len(u[0]) == 14               # ziua live n-a ajuns încă
    p.umbre["k1"].stoc[PF].bani, p.umbre["k1"].stoc[PF].n = -7.0, 3
    for q in p.piete.values():
        q.ms_total = 80000000
    p.piete["PF_T1USD"].ms_fara_date = 40000000
    x.trece(3601000, 5000)
    assert p.zi == "2026-12-29"
    u0, u1 = p.umbre_zile("2026-12-29")[PF]["k1"], p.umbre_zile("2026-12-29")["PF_T1USD"]["k1"]
    assert egal(u0[0][-1], -7.0) and u0[1][-1] == 3 and len(u0[0]) == 14 and u1[0][-1] > 0      # T1 a avut date numai jumătate de zi: ziua ei nu intră
    assert p.umbre_zile("2026-12-28")[PF]["k1"][0][-1] == 2.3
    p.inchide()


def test_inregistrare():
    x = Banc("flux", samanta(2), rec=True)
    x.leaga()
    g = random.Random(2)
    astept = {pf: [] for pf in x.p.piete}
    for i in range(300):
        pf = f"PF_T{g.randint(0, 1)}USD"
        if g.random() < .3:
            P, q = 10000 + g.randint(-9, 9), round(g.uniform(.01, 9), 2)
            x.tranz(pf, "sell", P, q, ora=x.c.t - 80)
            astept[pf].append((x.c.t - 80, 0, P, q))
        else:
            m = 10000 + g.randint(-9, 9)
            x.muta(pf, m - 5, m + 5)
        x.trece(g.randint(1, 900), 300)
    ult = {pf: (p.carte.bb, p.carte.ba) for pf, p in x.p.piete.items()}
    x.p.inchide()
    f = sorted((x.dosar / "flux").rglob("*.txt.gz"))
    tr, q = {pf: [] for pf in ult}, {}
    for e in (e for p in f for e in citeste(p)):
        if e[0] == "T":
            tr[e[2]].append((e[1] - e[6], e[3], e[4], e[5]))
        elif e[0] in "AQ":
            q[e[2]] = (e[3], e[4])
    assert tr == astept and q == ult
    # legătura cu Binance cade între ultimul preț primit și scrierea lui: nu e nimic de scris și procesul merge mai departe (pe 27 și 28.12.2026 cădea aici de patru ori)
    y = Banc("rupt_binance", rec=True)
    y.leaga()
    y.bin("PF_T0USD", 100.02)
    y.p.mesaj(("B", None, "jos", "probă"), y.c.t)
    assert y.p.repere and y.p.piete["PF_T0USD"].pb is None and not y.p.piete["PF_T0USD"].cu_binance
    y.gata()
    assert not y.p.repere
    y.trece(1500)
    y.p.inchide()
    # fișier rupt la mijloc (proces oprit brusc): se citește până unde e întreg
    d = f[0].read_bytes()
    r = TMP / "rupt.txt.gz"
    r.write_bytes(d[: len(d) * 2 // 3])
    n, tot = sum(1 for _ in citeste(r)), sum(1 for _ in citeste(f[0]))
    assert 0 < n < tot
    # plafonul de spațiu și de zile: pleacă întâi cele mai vechi, ora curentă rămâne
    rec = Inregistrare(TMP / "plafon", x.p.piete, zile=3, plafon_octeti=2500)
    for z in ("2026-12-01", "2026-12-26", "2026-12-27", "2026-12-28"):
        (TMP / "plafon" / z).mkdir(parents=True)
        for h in ("08", "09"):
            (TMP / "plafon" / z / f"{h}.txt.gz").write_bytes(b"x" * 1000)
    c = rec.curata(T0 / 1000)
    assert c == {"octeti": 2000, "fisiere": 2, "sterse": 4} and not (TMP / "plafon" / "2026-12-01").exists() and (TMP / "plafon" / "2026-12-28" / "09.txt.gz").exists()


# ================= simulatorul studiului și verdictul =================
def test_simulatorul_studiului():
    z = np.load(DATE / "proba_simulator.npz")
    z = {k: z[k] for k in z.files}
    N0 = int(z["N0"])
    tr = list(zip(*[z[k].tolist() for k in ("et", "ef", "ep", "ep0", "eq", "em")]))
    s, U, Z = StareSim(), [], []
    for d in range(2):                                       # zi cu zi, cu starea dusă mai departe, ca live
        mi = [((N0 + i) * 60000, float(z["V"][i]) if z["F"][i] else 0.0, float(z["w"][i]), float(z["hs"][i]), int(not z["soc"][i]), float(z["rata"][i // 60]) if i % 60 == 0 else 0.0, float(z["V"][i + 1])) for i in range(d * 1440, (d + 1) * 1440)]
        a = (N0 + d * 1440) * 60000
        k = next((i for i, x in enumerate(tr) if x[0] >= a), len(tr))
        s = StareSim(json.loads(json.dumps(s.dict())))
        Z += simuleaza(s, [x for x in tr[max(0, k - 60):] if x[0] < a + 86400000], mi, float(z["pas"]), float(z["adv"][d]), umpleri=U)[0]
    C = z["C"]
    assert len(U) == len(C) > 40, (len(U), len(C))
    for a, c in zip(U, C):
        assert a[0] == c[0] and a[1] == c[1] and egal(a[3], c[3]) and egal(a[4], c[4], 1e-5) and a[5] == c[5], (a, c)
    assert all(abs(a - b) < 1e-4 for a, b in zip(Z, z["net"]))
    assert [x[3] for x in valuri([(0, 0, 10, 1., 1.), (5, 0, 9, 1., 1.), (14, 0, 8, 1., 1.), (16, 1, 9, 1., 1.), (40, 1, 11, 1., 1.)])] == [10, 10, 10, 9, 11]


def test_comparatia_si_verdictul():
    """O zi întreagă trece prin înregistrare → simulatorul studiului → verdict; apoi criteriile, pe registre construite."""
    x = Banc("verdict", samanta(2, binance=False), t=calendar.timegm((2026, 12, 28, 0, 0, 1)) * 1000, rec=True)
    x.leaga(binance=False)
    x.p.reg.c.executemany("INSERT OR REPLACE INTO pasi VALUES (?,?,?)", [(pf, q.pas, q.lot) for pf, q in x.p.piete.items()])
    g = random.Random(4)
    for i in range(400):
        pf = f"PF_T{g.randint(0, 1)}USD"
        sus = g.random() < .5
        P = 10000 + (1 if sus else -1) * g.choice((5, 5, 40, 60, 90))
        x.tranz(pf, "buy" if sus else "sell", 10005 if sus else 9995, .5)
        x.tranz(pf, "buy" if sus else "sell", P, round(g.uniform(.2, 3), 2))
        x.trece(216000, 12000 if i % 5 else 2000)
    p = x.p
    p.scrie(x.c.t)
    assert p.zi == "2026-12-29"
    r, sim = p.reg.c, comparatie.deschide(x.dosar)
    n = comparatie.ziua(x.dosar, "2026-12-28", r, sim)
    a = comparatie.asemanare(r, sim, ["2026-12-28"], "cont")
    assert set(n) == {"PF_T0USD", "PF_T1USD"} and a["intrari_simulator"] > 20 and a["intrari_live"] > 20 and .5 < a["raport_suma"] < 1.5 and a["regasite_live"] > .5, a
    R = verdict.socoteste(r, sim, PROT, "2026-12-29")
    assert R["hotarare"] == "prea devreme" and R["zile"] == 1 and abs(R["conturi"]["cont"]["net_total_usd"] - r.execute("SELECT SUM(net) FROM zile WHERE cont='cont'").fetchone()[0]) < .01
    I = verdict.pe_intrari([tuple(v) for v in r.execute("SELECT piata, sens, pret, cant, comision FROM umpleri WHERE cont='cont' ORDER BY nr")], {pf: q.marcaj for pf, q in p.piete.items()})
    assert abs(sum(I) - (p.cont.net_total() - sum(s.finantare for s in p.cont.stoc.values()))) < 1e-6      # câștigul pe intrări, adunat, e chiar netul
    sim.close()
    # procesul pornește singur socoteala zilei, în alt proces, și o arată în stare
    p.cu_verdict = True
    assert p.stare(x.c.t)["verdict"] is None
    p._porneste_verdict(p.zi, x.c.t)
    assert p._verdict.wait(60) == 0, (x.dosar / "verdict.log").read_text(encoding="utf-8")
    p._porneste_verdict(p.zi, x.c.t)
    v = p.stare(x.c.t)["verdict"]
    assert p._verdict is None and v["hotarare"] == "prea devreme" and v["zile"] == 1 and set(v["criterii"]) == set(R["conturi"]["cont"]["criterii"]) and not list(p.erori), v
    p.inchide()

    def registru(zile, pe_zi, stricat=lambda *_a: None):
        c = sqlite3.connect(":memory:", isolation_level=None)
        from pariuai.plasa.registru import SCHEMA
        c.executescript(SCHEMA)
        s = sqlite3.connect(":memory:", isolation_level=None)
        s.executescript(comparatie.SCHEMA)
        nr = 0
        for d in range(zile):
            t = T0 + d * 86400000
            zi = time.strftime("%Y-%m-%d", time.gmtime(t / 1000))
            for i, pf in enumerate(("A", "B", "C", "D")):
                net = pe_zi(d, i)
                c.execute("INSERT INTO acoperire VALUES (?,?,86400000,0,1,1,1,'M',0,10,10,0)", (zi, pf))
                nr += 2                                      # o intrare și o ieșire care fac exact netul zilei
                for k, sens, pret in ((nr - 1, 1, 100.0), (nr, -1, 100.0 + net)):
                    c.execute("INSERT INTO umpleri VALUES ('cont',?,?,?,?,0,?,?,1,?,0,0,100,99,101,'M',1)", (k, pf, t + k, sens, int(sens < 0), pret, pret))
                c.execute("INSERT INTO zile VALUES (?,'cont',?,1,1,?,0,0,200,2,0)", (zi, pf, net))
                s.execute("INSERT INTO sim_zile VALUES (?,?,1,?,2,200)", (zi, pf, net))
                s.execute("INSERT INTO sim_umpleri VALUES (?,?,?,1,0,0,100,1,100)", (zi, pf, t + nr))
        stricat(c, s)
        return verdict.socoteste(c, s, PROT, "2027-12-31")
    zgomot = random.Random(8)
    bun = lambda d, i: 1.0 + zgomot.uniform(-.8, .8)
    R = registru(31, bun)
    assert R["hotarare"] == "trece", (R["text"], R["conturi"]["cont"]["criterii"])
    assert registru(12, bun)["hotarare"] == "intermediar: pe drumul bun" and registru(12, lambda d, i: -.1)["hotarare"] == "intermediar: pe minus" and registru(9, bun)["hotarare"] == "prea devreme"
    pica = lambda R: {n for n, v in R["conturi"]["cont"]["criterii"].items() if not v["trece"]}
    schimbat = lambda c, s: c.executemany("INSERT INTO evenimente VALUES (?,'pornire',?)", [(1, '{"protocol": "aa"}'), (2, '{"protocol": "aa"}'), (3, '{"protocol": "bb"}')])
    R = registru(31, bun, schimbat)
    assert R["hotarare"] == "trece" and R["protocoale"] == ["aa", "bb"] and "2 versiuni" in R["text"]
    R = registru(31, lambda d, i: zgomot.uniform(-1, 1.02))
    assert R["hotarare"] == "nu trece" and "dovada (t pe zile)" in pica(R)
    assert pica(registru(31, lambda d, i: 3 + zgomot.random() if i < 2 else -1.0)) == {"pe plus fără cele mai bune 2 piețe"}
    assert pica(registru(31, bun, lambda c, s: s.execute("UPDATE sim_umpleri SET t = t + 3600000"))) == {"umplerile seamănă cu simulatorul studiului"}
    assert pica(registru(31, bun, lambda c, s: c.execute("INSERT INTO stare VALUES ('cont_cont', ?)", (json.dumps({"oprit": {"t": 1, "motiv": "x"}}),)))) == {"neoprit de limita de pierdere"}


# ================= rețeaua (server local) și procesul separat =================
class Server:
    """Server WebSocket minuscul, numai cu biblioteca standard."""
    def __init__(self, la_mesaj=lambda leg, d: None):
        self.la_mesaj, self.leg, self.s = la_mesaj, [], socket.socket()
        self.s.bind(("127.0.0.1", 0))
        self.s.listen(8)
        self.url = f"ws://127.0.0.1:{self.s.getsockname()[1]}/ws"
        threading.Thread(target=self._primeste, daemon=True).start()

    def _primeste(self):
        while True:
            try:
                c, _ = self.s.accept()
            except OSError:
                return
            d = b""
            while b"\r\n\r\n" not in d:
                d += c.recv(4096)
            k = next(r.split(":", 1)[1].strip() for r in d.decode("latin1").split("\r\n") if r.lower().startswith("sec-websocket-key"))
            a = base64.b64encode(hashlib.sha1((k + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
            c.sendall(f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {a}\r\n\r\n".encode())
            self.leg.append(c)
            threading.Thread(target=self._asculta, args=(c,), daemon=True).start()

    def _asculta(self, c):
        def ia(n):
            d = b""
            while len(d) < n:
                x = c.recv(n - len(d))
                if not x:
                    raise ConnectionError
                d += x
            return d
        try:
            while True:
                a, b = ia(2)
                n = b & 127
                n = struct.unpack(">H", ia(2))[0] if n == 126 else n
                m = ia(4)
                d = bytes(x ^ m[i & 3] for i, x in enumerate(ia(n)))
                if a & 15 == 1:
                    self.la_mesaj(c, json.loads(d))
        except (OSError, ConnectionError):
            pass

    @staticmethod
    def trimite(c, d):
        b = json.dumps(d).encode()
        n = len(b)
        c.sendall(b"\x81" + (bytes([n]) if n < 126 else b"\x7e" + struct.pack(">H", n) if n < 65536 else b"\x7f" + struct.pack(">Q", n)) + b)

    def inchide(self):
        self.s.close()
        for c in self.leg:
            c.close()



def test_trimite_numai_firul_legaturii():
    """Pe 29.12.2026 bucla plasei a rămas agățată două zile într-o trimitere, cât firul legăturii citea din același canal. De atunci cererile de pe alte fire le scrie firul legăturii."""
    import websocket
    venite, scris_de = [], []
    k = Server(lambda c, m: venite.append(m))

    class Leg(websocket.WebSocket):
        def send(self, *a, **b):
            scris_de.append(threading.current_thread())
            return super().send(*a, **b)

    def leaga(url):
        w = Leg(enable_multithread=True)
        w.connect(k.url, timeout=5)
        return w
    q = fx.coada_noua()
    f = fx.Flux("X", q, k.url, la_deschidere=lambda f: f.trimite({"n": 0}), tacere_s=6, creeaza=leaga)
    assert not f.trimite({"n": -1})                          # fără legătură nu pleacă nimic și se știe
    f.start()
    def pana(g, s=40):
        t = time.time()
        while not g() and time.time() - t < s:
            time.sleep(.01)
        return g()
    assert pana(lambda: f.sus and venite == [{"n": 0}])
    t = time.time()
    assert f.trimite({"n": 1}) and f.trimite({"n": 2}) and time.time() - t < .5       # cine cere nu așteaptă rețeaua
    assert pana(lambda: len(venite) == 3) and venite == [{"n": 0}, {"n": 1}, {"n": 2}] and f.reconectari == 0      # nu venea niciun mesaj de la bursă
    assert set(scris_de) == {f}
    # un mesaj spart în două, cu o pauză mai lungă decât trezirea, ajunge întreg
    b = json.dumps({"feed": "ticker", "x": "y" * 40}).encode()
    b = b"\x81" + bytes([len(b)]) + b
    k.leg[-1].sendall(b[:20])
    time.sleep(1.4)
    k.leg[-1].sendall(b[20:])
    ia = []
    assert pana(lambda: (not q.empty() and ia.append(q.get())) or any(x[1] for x in ia)) and json.loads(next(x[1] for x in ia if x[1]))["x"] == "y" * 40 and f.reconectari == 0
    assert pana(lambda: f.reconectari == 1)                  # tăcere peste prag: legătura se reface singură
    assert pana(lambda: venite[-1] == {"n": 0})
    f.opreste()
    f.join(5)
    assert not f.is_alive()
    k.inchide()


def test_retea():
    """Calea adevărată prin websocket-client: abonare, instantaneu, ordine; legătura cade → ordinele se retrag → se leagă și se abonează singură din nou."""
    sam, abon = samanta(2), []

    def la_mesaj(c, d):
        abon.append((d["event"], d["feed"], tuple(d.get("product_ids") or ())))
        Server.trimite(c, {"event": d["event"] + "d", "feed": d["feed"], "product_ids": d.get("product_ids")})
        t = int(time.time() * 1000)
        for pf in d.get("product_ids") or ():
            if d["event"] == "subscribe" and d["feed"] == "book":
                Server.trimite(c, dict(feed="book_snapshot", product_id=pf, timestamp=t, seq=5, tickSize=None, bids=[dict(price=99.95 - i / 100, qty=5.0) for i in range(40)], asks=[dict(price=100.05 + i / 100, qty=5.0) for i in range(40)]))
            if d["event"] == "subscribe" and d["feed"] == "ticker":
                Server.trimite(c, dict(feed="ticker", product_id=pf, time=t, markPrice=100.0, relative_funding_rate=0.0, volumeQuote=1e6))
    k, b = Server(la_mesaj), Server()

    def get(url, _t=0):
        t = time.time()
        if "tickers" in url:
            return {"serverTime": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + ".%03dZ" % (t % 1 * 1000)}
        if url.endswith("time"):
            return {"serverTime": t * 1000}
        if "instruments" in url:
            return {"instruments": [dict(symbol=pf, tickSize=.01, contractValueTradePrecision=2, tradeable=True) for pf in sam["piete"]]}
        g, m = random.Random(1), int(t // 60)
        if "/mark/" in url:
            return {"candles": [dict(time=(m - i) * 60000, close=str(100 * (1 + g.gauss(0, 5e-4)))) for i in range(90, 0, -1)]}
        return [[(m - i) * 60000, 0, 0, 0, str(100 * (1 + g.gauss(0, 5e-4)))] for i in range(90, 0, -1)]
    stop, gata, L = threading.Event(), threading.Event(), []

    def lucru():                                             # registrul (SQLite) stă într-un singur fir, ca în procesul adevărat
        p = Proces(TMP / "retea", sam, PROT, get=get)
        L.append(p)
        p.porneste(url_k=k.url, url_b=b.url)
        gata.set()
        p.ruleaza(stop)
        p.inchide()
    fir = threading.Thread(target=lucru, daemon=True)
    fir.start()
    assert gata.wait(20)
    p = L[0]

    def asteapta(f, s=12):
        t = time.time()
        while time.time() - t < s:
            if f():
                return True
            time.sleep(.02)
        return False
    ordine = lambda: sum(1 for c in p.cont.bursa.values() for o in list(c.viu.values()) if o)
    def bate():                                              # tickerul de la bursă, de două ori pe secundă
        while not stop.wait(.5):
            for pf in sam["piete"]:
                try:
                    Server.trimite(k.leg[-1], dict(feed="ticker", product_id=pf, time=int(time.time() * 1000), markPrice=100.0, relative_funding_rate=0.0, volumeQuote=1e6))
                except OSError:
                    pass
    puls = threading.Thread(target=bate, daemon=True)
    puls.start()
    assert asteapta(lambda: ordine() == 4), (p.stare(p.ceas.ms())["text"], list(p.erori))
    assert ("subscribe", "heartbeat", ()) in abon and {a[1] for a in abon} == {"heartbeat", "ticker", "trade", "book"} and "@aggTrade" in p.bi.url
    n = len(abon)
    vazut = []
    k.leg[-1].shutdown(socket.SHUT_RDWR)
    assert asteapta(lambda: vazut.append(ordine()) or not vazut[-1]), "legătura a căzut, ordinele trebuiau retrase"
    ordine = lambda: sum(1 for c in p.des.bursa.values() for o in list(c.viu.values()) if o)      # „des” revine după o secundă, contul abia după 15
    assert asteapta(lambda: ordine() == 4) and p.kr.reconectari == 1 and len(abon) == 2 * n
    stop.set()
    fir.join(5)
    assert not fir.is_alive() and not list(p.erori), list(p.erori)
    k.inchide()
    b.inchide()
    c = fx.Ceas()
    c.masoara(3, get=lambda u, t: {"serverTime": "2030-01-01T00:00:00.000Z"} if "tickers" in u else {"serverTime": 5})
    assert abs(c.ms() - calendar.timegm((2030, 1, 1, 0, 0, 0)) * 1000) < 2000 and c.ms() >= c.ms() - 1


COPIL = """import os,sys,time
f=open(sys.argv[1],'a');f.write('sus\\n');f.flush()
if len(sys.argv)>2: sys.exit(5)
while os.read(0,1): pass
f.write('jos\\n');f.close()"""


def test_supraveghetor():
    """Firul din motor: steagul pornește și oprește procesul, moartea lui îl repornește cu pauză crescătoare, moartea aplicației îl închide."""
    d = TMP / "app"
    d.mkdir()
    j = d / "jurnal.txt"
    for text, vrea in ((None, False), ("0\n", False), ("0", False), ("0 oprit până luni", False), ("", True), ("da\n0", True), ("\ufeff0\n", False), ("1\n", True)):
        (d / plasa.STEAG).unlink(missing_ok=True)
        if text is not None:
            (d / plasa.STEAG).write_text(text, encoding="utf-8")
        assert plasa.activ(d) is vrea, text
    note, stop, cmd = [], threading.Event(), [[sys.executable, "-c", COPIL, str(j)]]
    fir = threading.Thread(target=plasa.supravegheaza, args=(d, d / "date", stop, note.append, lambda r, x: plasa.porneste_copil(r, x, cmd[0]), (.05, .1, .2), .03), daemon=True)
    fir.start()

    def asteapta(f, s=15):
        t = time.time()
        while time.time() - t < s:
            if f():
                return True
            time.sleep(.02)
        return False
    scris = lambda: j.read_text().split() if j.exists() else []
    assert asteapta(lambda: scris() == ["sus"])
    (d / plasa.STEAG).write_text("0", encoding="utf-8")      # oprit din steag, ordonat
    assert asteapta(lambda: scris() == ["sus", "jos"]) and asteapta(lambda: any("steagul" in n for n in note))
    cmd[0] = [sys.executable, "-c", COPIL, str(j), "cade"]
    (d / plasa.STEAG).write_text("da", encoding="utf-8")
    assert asteapta(lambda: len([n for n in note if "s-a oprit (cod 5)" in n]) >= 4)
    p = [n.split("peste ")[1] for n in note if "cod 5" in n][:4]
    assert p == ["0.05 s", "0.1 s", "0.2 s", "0.2 s"], p
    cmd[0] = [sys.executable, "-c", COPIL, str(j)]
    n = scris().count("jos")
    assert asteapta(lambda: scris()[-1] == "sus" and scris().count("sus") > n + 4)
    time.sleep(.3)
    stop.set()
    fir.join(10)
    assert not fir.is_alive() and scris()[-1] == "jos"
    # aplicația moare brusc: conducta se închide odată cu ea și procesul se oprește singur
    j2 = d / "jurnal2.txt"
    prog = "import sys,os,time;sys.path.insert(0,sys.argv[1]);from pariuai import plasa;p=plasa.porneste_copil(sys.argv[2],sys.argv[2],[sys.executable,'-c',sys.argv[3],sys.argv[4]])\nwhile not os.path.exists(sys.argv[4]): time.sleep(.02)\nos._exit(9)"
    assert subprocess.run([sys.executable, "-c", prog, str(RAD), str(d), COPIL, str(j2)], timeout=30).returncode == 9
    assert asteapta(lambda: j2.read_text().split() == ["sus", "jos"])


def test_procesul():
    """`python -m pariuai.plasa` adevărat, fără rețea (adresele duc la un server local): scrie starea, ține lacătul, se oprește ordonat când se închide conducta."""
    d = TMP / "proces"
    k = Server()
    env = dict(os.environ, PLASA_PROBA_URL=k.url)
    cmd = [sys.executable, "-X", "utf8", "-m", "pariuai.plasa", "--dosar", str(d), "--parinte", str(os.getpid())]
    p = subprocess.Popen(cmd, cwd=str(RAD), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    t = time.time()
    while time.time() - t < 25 and not (d / "stare.json").exists():
        time.sleep(.05)
    s = json.loads((d / "stare.json").read_text(encoding="utf-8"))
    assert s["versiune"] == 1 and s["simulare"] is True and s["stare"] in ("asteapta_date", "incalzire") and s["capital_usd"] == 10000 and s["cont"]["umpleri_total"] == 0
    from pariuai.plasa.__main__ import Lacat
    lacat = Lacat(d / "lacat")
    assert not lacat.incuie()                                # un singur proces pe dosar
    p.stdin.close()
    assert p.wait(15) == 0
    iesire = p.stdout.read().decode("utf-8", "replace")
    p.stdout.close()
    assert "oprit, cod 0" in iesire and "Traceback" not in iesire, iesire
    assert lacat.incuie()
    lacat.f.close()
    k.inchide()
    c = sqlite3.connect(d / "plasa.db")
    assert [r[0] for r in c.execute("SELECT fel FROM evenimente WHERE fel IN ('pornire','stop')")] == ["pornire", "stop"]
    c.close()


def test_motorul_aplicatiei():
    """În motor e un singur element nou în lista de studii separate; fără steag nu se întâmplă nimic."""
    t = (RAD / "pariuai/engine.py").read_text(encoding="utf-8")
    assert t.count('("plasa", "PLASA_LIVE", "plasa-adanca")') == 1
    import ast
    f = next(n for n in ast.walk(ast.parse((RAD / "pariuai/plasa/__init__.py").read_text(encoding="utf-8"))) if isinstance(n, ast.FunctionDef) and n.name == "ruleaza")
    assert [a.arg for a in f.args.args] == ["engine", "data_dir"]
    sus = {a.name.split(".")[0] for n in ast.parse((RAD / "pariuai/plasa/__init__.py").read_text(encoding="utf-8")).body if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    assert sus <= {"annotations", "os", "subprocess", "sys", "threading", "time", "Path"}, sus      # importul din motor nu aduce nimic greu
    contract = (RAD / "pariuai/plasa/CONTRACT.md").read_text(encoding="utf-8")
    x = Banc("contract")
    s = x.p.stare(x.c.t)
    for c in [*s, *s["cont"], *s["date"], *s["mesaje_bursa"]]:
        assert f"`{c}`" in contract, f"câmpul {c} lipsește din contract"
    json.dumps(s, allow_nan=False)
    x.p.inchide()


def main():
    t0, picate = time.time(), []
    for nume, f in [(n, f) for n, f in globals().items() if n.startswith("test_") and callable(f)]:
        t = time.time()
        f()
        print(f"OK   {nume}  ({time.time() - t:.1f} s)", flush=True)
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"test_plasa: toate testele trec ({time.time() - t0:.0f} s)", picate or "")


if __name__ == "__main__":
    main()
