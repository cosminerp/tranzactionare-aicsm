"""Cititorul „decontarea finanțării” (pariuai/curajos/cititori/decontare.py): citirea ratei estimate înaintea decontării, când intră și când tace, suma după registru, drumul întreg prin gazda contului
curajos pe o piață cu finanțare mare (excepția din executant.py) și faptul că ceilalți jucători rămân opriți pe ea. Fără rețea. Rulare: python tests/test_decontare.py"""
import json
import sys
import threading
import time
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
from test_curajos import CeasFals, dosar, egal, piata, pune  # noqa: E402 — oprește și orice citire REST adevărată

from pariuai.curajos import cititori  # noqa: E402
from pariuai.curajos.cititori import decontare as D  # noqa: E402
from pariuai.curajos.proces import Proces  # noqa: E402

H = 3600_000
T = 1_800_000_000_000 // (4 * H) * (4 * H)                    # o decontare oarecare, la oră fixă
REGULA = {"stare": "probă", "joaca": True, "cel_mult": 30, "prag_rata": 0.005, "asteapta_s": 180, "reface_s": 60, "retrage_s": 10, "alfa": 0.7, "iesire_min": 30, "stop_pb": 400, "volum_min_usd": 100000, "parte_volum": 0.01,
          "usd_plafon": 2000, "tinut_min": 6, "siguranta_pct": 85, "pierdere_ori_tinta": 2.0, "n_dovezi": 300, "t_sursa": 4.0}


def bursa(rate, t, urm=T):
    """Răspunsul premiumIndex: {simbol: rata}."""
    return lambda url, *a: [{"symbol": s, "time": t, "nextFundingTime": urm, "lastFundingRate": str(f), "markPrice": "1"} for s, f in rate.items()]


def cititor(rate=None, regula=None, t=None, **k):
    """Cititorul cu firul oprit și citirile puse de mână."""
    pi = {pf: piata(pf, **k) for pf in ("PF_AUSD", "PF_BUSD", "PF_PEPEUSD")}
    for p in pi.values():
        p.vol24 = 5e6
    c = D.Cititor(pi, dosar(), {"decontare": {**REGULA, **(regula or {})}})
    c.fir = D.Rate(c.dosar, c.regula["prag_rata"])
    if rate:
        c.fir.get = bursa(rate, T - 5000)
        c.fir.citeste()
    return c


def test_perechea():
    S = {"AUSDT", "1000PEPEUSDT", "BTCUSDT", "DOGEUSDT", "1MBABYDOGEUSDT", "1000000MOGUSDT"}
    assert [D.perechea(p, S) for p in ("PF_AUSD", "PF_PEPEUSD", "PF_XBTUSD", "PF_XDGUSD", "PF_BABYDOGEUSD", "PF_MOGUSD", "PF_NUUSD")] == ["AUSDT", "1000PEPEUSDT", "BTCUSDT", "DOGEUSDT", "1MBABYDOGEUSDT", "1000000MOGUSDT", None]


def test_citirea():
    """Se păstrează ultima rată dinaintea decontării, nu cea a intervalului următor; una care s-a potolit dispare; seria la minut se scrie; răspunsurile stricate nu strică nimic."""
    c = cititor()
    f = c.fir
    for t, r in ((T - 600_000, -.012), (T - 60_000, -.010), (T - 4000, -.011)):
        f.get = bursa({"AUSDT": r, "BUSDT": -.004 if t < T - 60_000 else -.001, "CUSDT": .02}, t)
        f.citeste()
    assert f.inainte == {("AUSDT", T): (T - 4000, -.011)}
    f.get = bursa({"AUSDT": -.0001, "BUSDT": -.02}, T + 3000, T + 4 * H)
    f.citeste()
    assert f.inainte[("AUSDT", T)] == (T - 4000, -.011) and f.inainte[("BUSDT", T + 4 * H)] == (T + 3000, -.02) and f.rate["AUSDT"][1] == -.0001
    f.get = bursa({"BUSDT": -.02}, T + 700_000, T + 4 * H)
    f.citeste()
    assert ("AUSDT", T) not in f.inainte                         # la zece minute după, se uită
    L = [json.loads(x) for x in next(iter(c.dosar.glob("finantare_estimata_*.jsonl"))).read_text().splitlines()]
    assert len(L) == 4 and L[0]["r"]["AUSDT"] == [-.012, T // 1000] and "CUSDT" in L[0]["r"] and L[0]["t"] == T // 1000 - 600
    # ratele care nu se mișcă deloc între două citiri din același interval nu sunt estimări: cititorul tace
    multe = {f"M{i}USDT": -.0001 * i for i in range(60)}
    f2 = cititor().fir
    for t, r, bun in ((T - 120_000, multe, True), (T - 60_000, {k: v - .00001 for k, v in multe.items()}, True), (T - 55_000, {k: v - .00001 for k, v in multe.items()}, True), (T - 20_000, {k: v - .00001 for k, v in multe.items()}, False)):
        f2.get = bursa(r, t)
        f2.citeste()
        assert f2.estimata is bun, t
    c2 = cititor({"AUSDT": -.02})
    c2.fir.estimata = False
    assert not c2.la_secunda(T - 180_000) and "rata estimată" in c2.jurnal[-1]["de_ce"]
    inainte = dict(f.inainte)
    for rau in ([], [{"symbol": "AUSDT"}], [{"symbol": "AUSDT", "time": 1, "nextFundingTime": 0, "lastFundingRate": "nan"}]):
        f.get = lambda url, *a, r=rau: r
        try:
            f.citeste()
            raise AssertionError("trebuia să se plângă")
        except ValueError:
            pass
    assert f.inainte == inainte


def test_firul():
    """Firul adevărat: citește, trece peste o eroare, se oprește. Citește mai des când se apropie o decontare mare."""
    n = [0]

    def get(url, *a):
        n[0] += 1
        assert url == "https://fapi.binance.com/fapi/v1/premiumIndex"
        if n[0] == 1:
            raise ConnectionError("nu merge")
        return bursa({"AUSDT": -.01}, int(time.time() * 1000), int(time.time() * 1000) + 30_000)(url)
    f = D.Rate(dosar(), .003, get)
    f._oprire = o = threading.Event()
    asteptari = []
    o.wait = lambda s=None: asteptari.append(s) or (o.set() if len(asteptari) >= 3 else None)
    f.start()
    f.join(5)
    assert not f.is_alive() and f.erori == 1 and f.citiri == 2 and asteptari == [15.0, 5.0, 5.0]


def test_hotararea():
    """Cu trei minute înainte pune la vânzare în așteptare; dacă nu s-a umplut, o reface din minut în minut; cu zece secunde înainte se oprește; altfel tace și spune de ce."""
    c = cititor({"AUSDT": -.02, "1000PEPEUSDT": -.02, "BUSDT": -.004, "STRAINUSDT": -.03})
    assert not c.la_secunda(T - 181_000)
    o = c.la_secunda(T - 180_000)
    x = next(x for x in o if x.piata == "PF_AUSD")
    # ținta 0,7 × 200 + spreadul de 10 = 150 pb
    assert {y.piata for y in o} == {"PF_AUSD", "PF_PEPEUSD"} and x.sens == -1 and x.fel == "decontare.inainte" and x.intrare == "asteptare" and egal(x.tinta_pb, 150, 1e-3) and x.stop_pb == 400 and x.stop_pe == "departe"
    assert x.valabil_ms == 57_000 and egal(x.orizont_s, 1980) and x.finantare_socotita and x.usd_max == 2000 and x.pret_max is None and egal(x.mu_pb, .85 * (x.tinta_pb - 4) - .15 * 300) and x.n_dovezi == 300
    assert "la " in x.de_ce and "plătesc 2,00%" in x.de_ce and "cu 150 pb mai jos" in x.de_ce and c.jurnal[-1]["intra"]
    nu = {"motiv": "neumplut", "net_pb": 0.0, "usd": 0.0}
    c.rezultat(x, nu)                                            # numai AUSD s-a întors neumplut; PEPE s-a umplut
    c.fir.inainte = {k: (T - 121_000, r) for k, (_, r) in c.fir.inainte.items()}
    assert not c.la_secunda(T - 121_000) and [y.piata for y in c.la_secunda(T - 120_000)] == ["PF_AUSD"] and not c.la_secunda(T - 119_000)
    c.rezultat(x, nu)
    c.fir.inainte = {k: (T - 61_000, r) for k, (_, r) in c.fir.inainte.items()}
    y, = c.la_secunda(T - 60_000)
    assert y.valabil_ms == 50_000 and not c.la_secunda(T - 8000)
    c.rezultat(y, nu)
    assert not c.la_secunda(T - 7000) and c.jurnal[-1]["de_ce"] == "nimeni n-a cumpărat la prețul nostru" and not c.la_secunda(T + 60_000) and {d["stare"] for d in c.decont.values()} == {"gata", "intrat"}
    c.rezultat(next(q for q in o if q.piata == "PF_PEPEUSD"), {"motiv": "tinta", "net_pb": 140.0, "usd": 200.0})
    assert {d["stare"] for d in c.decont.values()} == {"gata"} and c.rez[-1]["net_pb"] == 140.0
    # motivele de tăcere
    for ce, schimba in (("spread", lambda c, p: pune(p, {9900: 50.0}, {10050: 50.0})), ("fără registru bun", lambda c, p: setattr(p, "date_bune", False)), ("volum prea mic", lambda c, p: setattr(p, "vol24", 5e4)),
                        ("prea veche", lambda c, p: c.fir.inainte.__setitem__(("AUSDT", T), (T - 300_000, -.02))), ("după costuri", lambda c, p: setattr(p, "finantare_ora", -.2))):
        c = cititor({"AUSDT": -.02})
        schimba(c, c.piete["PF_AUSD"])
        assert not c.la_secunda(T - 180_000) and ce in c.jurnal[-1]["de_ce"], (ce, c.jurnal)
        c.fir.inainte[("AUSDT", T)] = (T - 121_000, -.02)
        c.piete["PF_AUSD"] = piata("PF_AUSD")
        c.piete["PF_AUSD"].vol24 = 5e6
        assert len(c.la_secunda(T - 120_000)) == 1               # în minutul următor s-a îndreptat
    # finanțarea Kraken plătită de SHORT scade din câștig; cea încasată nu adaugă nimic
    c = cititor({"AUSDT": -.02})
    c.piete["PF_AUSD"].finantare_ora = -.005                      # 0,5% pe oră × 6 minute = 5 pb
    y, = c.la_secunda(T - 180_000)
    assert egal(y.mu_pb, x.mu_pb - 5)
    c = cititor({"AUSDT": -.02})
    c.piete["PF_AUSD"].finantare_ora = .005
    assert egal(c.la_secunda(T - 180_000)[0].mu_pb, x.mu_pb)
    # pornit abia acum: mai prinde ultimul ordin, dar nu în ultimele secunde
    assert c.la_secunda(T - 100_000) == [] and cititor({"AUSDT": -.02}, t=T - 40_000).la_secunda(T - 30_000)[0].valabil_ms == 20_000 and not cititor({"AUSDT": -.02}, t=T - 14_000).la_secunda(T - 14_000)


def test_cere_pietele():
    """O monedă cu rată mare pe care contul nu o urmărește se cere pe viu, până trece decontarea; cele urmărite deja, cele fără volum și cele care nu sunt pe Kraken, nu."""
    c = cititor({"AUSDT": -.02, "XYZUSDT": -.02, "1000MICUSDT": -.02, "STRAINUSDT": -.03, "BLANDUSDT": -.0001})
    volum = lambda **k: {f"PF_{pf}USD": {"volum_usd": v, "finantare_ora": 0.0, "spread_pb": 20.0} for pf, v in k.items()}
    c.la_bursa.update(volum(A=5e6, XYZ=2e5, MIC=1e4, BLAND=9e6))
    assert not c.la_secunda(T - 600_000) and c.cerute == {"PF_XYZUSD": (T - 600_000, T + 2_100_000)}
    c.la_bursa.update(volum(MIC=9e4))                            # s-a încins între timp
    c.la_secunda(T - 500_000)
    assert set(c.cerute) == {"PF_XYZUSD", "PF_MICUSD"} and c.cerute["PF_XYZUSD"] == (T - 500_000, T + 2_100_000)
    c.cerute.clear()
    c.la_secunda(T + 20_000)                                     # decontarea a trecut
    assert not c.cerute


def test_oprit():
    """Cât are „joaca”: false, numai notează; iar repornirea nu intră a doua oară la aceeași decontare."""
    r = json.loads(D.REGULA.read_text(encoding="utf-8"))
    assert set(r) >= set(REGULA) and r["retrage_s"] >= 5 and r["asteapta_s"] >= r["reface_s"] > 10 and 0 < r["alfa"] <= 1 and 0 < r["prag_rata"] < .02
    c = cititor({"AUSDT": -.02}, {"joaca": False})
    assert not c.la_secunda(T - 180_000) and c.jurnal[-1]["de_ce"].startswith("SHORT în așteptare") and not c.jurnal[-1]["intra"] and not c.la_secunda(T - 7000)
    c = cititor({"AUSDT": -.02})
    assert c.la_secunda(T - 180_000)
    c2 = cititor({"AUSDT": -.02}, t=T - 121_000)
    c2.reia(json.loads(json.dumps(c.stare())))
    assert not c2.la_secunda(T - 120_000) and c2.jurnal[-1]["piata"] == "PF_AUSD"


def test_proba_are_capat():
    """După `cel_mult` tranzacții umplute tace și spune de ce; ce e pe drum ocupă loc; neumplutele nu se numără; numărătoarea trece peste repornire. Regula din fișier: ce s-a sigilat."""
    rate = {"AUSDT": -.02, "BUSDT": -.02, "1000PEPEUSDT": -.02}
    c = cititor(rate, {"cel_mult": 2})
    o = c.la_secunda(T - 180_000)
    assert len(o) == 2 and sum(j["intra"] for j in c.jurnal) == 2 and "proba e plină (0 din 2)" in c.jurnal[-1]["de_ce"]
    c.rezultat(o[0], {"motiv": "neumplut", "net_pb": 0.0, "usd": 0.0})
    c.rezultat(o[1], {"motiv": "tinta", "net_pb": 100.0, "usd": 200.0})
    assert c.jucate == 1
    c.fir.inainte = {k: (T - 121_000, r) for k, (_, r) in c.fir.inainte.items()}
    y, = c.la_secunda(T - 120_000)                               # un loc: îl ia unul din cei doi rămași
    c.rezultat(y, {"motiv": "stop", "net_pb": -420.0, "usd": 200.0})
    c2 = cititor(rate, {"cel_mult": 2})
    c2.reia(json.loads(json.dumps(c.stare())))
    c2.decont.clear()
    assert c.jucate == c2.jucate == 2 and not c2.la_secunda(T - 60_000) and "proba e plină (2 din 2)" in c2.jurnal[-1]["de_ce"] and not c2.jurnal[-1]["intra"]
    r = json.loads(D.REGULA.read_text(encoding="utf-8"))
    assert [r[k] for k in ("joaca", "cel_mult", "prag_rata", "asteapta_s", "reface_s", "retrage_s", "alfa", "iesire_min", "stop_pb", "volum_min_usd", "usd_plafon", "n_dovezi")] == [True, 30, .01, 300, 60, 10, .7, 30, 400, 100000, 1000, 0]
    # nicio decontare îngăduită de regulă nu cade la socoteala câștigului: la rata cea mai mică și spread zero rămâne pe plus
    c = cititor({"AUSDT": -.01}, {**r, "cel_mult": 30})
    pune(c.piete["PF_AUSD"], {9999: 50.0}, {10000: 50.0})
    z, = c.la_secunda(T - 300_000)
    assert z.mu_pb > 20 and z.usd_max == 1000 and z.stop_pb == 400 and not cititor({"AUSDT": -.0099}, r).la_secunda(T - 300_000)


def test_prin_gazda():
    """Drumul întreg, la probă: pe o piață lăsată pe dinafară pentru finanțarea ei, ordinul așteaptă la cel mai bun preț, cineva cumpără, vine decontarea, vânzătorii își retrag ofertele (stopul nu sare fals), prețul
    cade și răscumpărarea în așteptare se umple. La a doua decontare nu cumpără nimeni; la a treia prețul nu cade și se iese la capăt."""
    g0 = cititori.gaseste
    C = CeasFals(T - 200_000)
    pf = "PF_AUSD"
    pi = {pf: piata(pf)}
    try:
        clasa = type("Cititor", (D.Cititor,), {"__init__": lambda s, p, d, k: D.Cititor.__init__(s, p, d, {**k, "decontare": REGULA})})
        cititori.gaseste = lambda eroare: [clasa]
        P = Proces(dosar() / "curajos", piete=pi, ceas=C, jucatori=("oracol",), brate=False)
        P.flux.k_sus = True
        p = pi[pf]
        p.S_studiu = p.S = 10.0
        p.vol24, p.sigma, p.baza, p.finantare_ora = 5e6, 10.0, 0.0, -.003
        P.marimi(p, C.t)
        p.siguranta(P.flux.lim)
        assert p.afara.startswith("finanțare")
        O, k = P.casa.jucatori["oracol"], P.casa
        c, proba = O.cititori[0], O.proba
        c.fir = D.Rate(c.dosar, .005)
        ex = proba.executant

        def bate(ms):
            for _ in range(int(ms // 250)):
                C.t += 250
                P.inainte(C.t)
                p.t_marcaj = C.t
                if C.t % 1000 == 0:
                    if C.t % 10_000 == 0:
                        c.fir.get = bursa({"AUSDT": -.02}, C.t, (C.t // (4 * H) + 1) * 4 * H)
                        c.fir.citeste()
                    for q in P.case:
                        q.secunda(C.t)

        def registru(m, larg_sus=5, larg_jos=5):
            pune(p, {m - larg_jos - i: 50.0 for i in range(30)}, {m + larg_sus + i: 50.0 for i in range(30)})
            P.carte(p, C.t)

        def cumpara(P_, q=100.0):
            P.tranzactie(p, C.t, True, P_, q, C.t, "fill")
        bate(21_000)                                             # T − 179 s
        (x,) = ex.vii.values()
        assert x.op.piata == pf and x.op.intrare == "asteptare" and not x.cant and not k.executant.vii
        bate(5000)
        cumpara(10010)                                           # cineva cumpără peste prețul nostru (100,05)
        assert x.cant and egal(x.mediu, 100.05) and 195 < x.usd < 205
        bate(170_000)                                            # până aproape de decontare: nimic nou, poziția rămâne una
        assert len(ex.vii) == 1 and c.decont[("AUSDT", T)]["stare"] == "intrat"
        bate(T - C.t)
        registru(10000, larg_sus=1500, larg_jos=5)               # vânzătorii dispar: mijlocul urcă 7%, cumpărătorii nu
        bate(5000)
        assert len(ex.vii) == 1
        registru(9840)                                           # a căzut 1,6%: răscumpărarea aștepta la −150 pb
        bate(2000)
        r = c.rez[-1]
        assert not ex.vii and r["motiv"] == "tinta" and 140 < r["net_pb"] < 150 and O.feluri["decontare.inainte"]["n"] == 1 and O.feluri["decontare.inainte"]["iesit"] == 1, (r, ex.refuzate)
        # a doua decontare, peste patru ore: nimeni nu cumpără
        registru(10000)
        C.t = T + 4 * H - 200_000
        bate(260_000)
        assert not ex.vii and len(c.rez) == 1 and c.decont[("AUSDT", T + 4 * H)] == {"pf": pf, "stare": "gata", "urm": c.decont[("AUSDT", T + 4 * H)]["urm"], "viu": False, "n": 3} and c.jurnal[-1]["de_ce"].startswith("nimeni")
        # a treia: se umple, dar prețul nu cade; la 30 de minute după decontare iese imediat
        C.t = T + 8 * H - 200_000
        bate(90_000)
        cumpara(10010)
        bate(110_000 + 1799_000)
        assert len(ex.vii) == 1
        bate(65_000)
        r = c.rez[-1]
        assert not ex.vii and len(c.rez) == 2 and r["motiv"] == "orizont" and -30 < r["net_pb"] < 0, r
        assert not k.executant.vii and not P.n_erori, P.erori
        P.inchide()
    finally:
        cititori.gaseste = g0


def main():
    t0, n = time.time(), 0
    for nume, f in list(globals().items()):
        if nume.startswith("test_") and callable(f) and (len(sys.argv) < 2 or any(a in nume for a in sys.argv[1:])):
            f()
            n += 1
            print(f"  {nume}", flush=True)
    print(f"test_decontare: {n} teste trec ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
