"""Cititorul „decontarea finanțării” (pariuai/curajos/cititori/decontare.py): citirea ratei estimate înaintea decontării, când intră și când tace, suma după registru, drumul întreg prin gazda contului
curajos pe o piață cu finanțare mare (excepția din executant.py) și faptul că ceilalți jucători rămân opriți pe ea. Fără rețea. Rulare: python tests/test_decontare.py"""
import copy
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
from pariuai.curajos.convingere import Oportunitate  # noqa: E402
from pariuai.curajos.proces import Proces  # noqa: E402

H = 3600_000
T = 1_800_000_000_000 // (4 * H) * (4 * H)                    # o decontare oarecare, la oră fixă
REGULA = {"stare": "probă", "joaca": True, "prag_rata": 0.003, "intrare_s": 1, "iesire_min": 5, "raport_cost": 1.5, "cadere_pe_rata": 0.5, "stop_pb": 400, "volum_min_usd": 100000, "parte_din_castig": 0.2,
          "parte_registru": 0.5, "parte_volum": 0.01, "usd_plafon": 5000, "n_dovezi": 900, "t_sursa": 5.0,
          "trepte": [{"de_la_raport": 1.5, "siguranta_pct": 60, "castig_pb": 120, "pierdere_pb": 100, "net_asteptat_pb": 20}, {"de_la_raport": 2.5, "siguranta_pct": 66, "castig_pb": 150, "pierdere_pb": 110, "net_asteptat_pb": 55}]}


def bursa(rate, t, urm=T):
    """Răspunsul premiumIndex: {simbol: rata}."""
    return lambda url, *a: [{"symbol": s, "time": t, "nextFundingTime": urm, "lastFundingRate": str(f), "markPrice": "1"} for s, f in rate.items()]


def cititor(rate=None, regula=None, **k):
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
    """La secunda ei, o singură dată, SHORT cu suma din registru și cu prețul-limită de partea bună; altfel tace și spune de ce."""
    c = cititor({"AUSDT": -.02, "1000PEPEUSDT": -.02, "BUSDT": -.002, "STRAINUSDT": -.03})
    assert not c.la_secunda(T) and not c.la_secunda(T + 900)
    o = c.la_secunda(T + 1000)
    assert {x.piata for x in o} == {"PF_AUSD", "PF_PEPEUSD"} and not c.la_secunda(T + 2000)
    x, p = next(x for x in o if x.piata == "PF_AUSD"), c.piete["PF_AUSD"]
    # brut 0,5 × 200 = 100 pb; cost 12 + 10 spread = 22; net 78; se lasă registrului 15,6 pb: bid 99,95 până la 99,794 → 16 niveluri de câte 50
    assert x.sens == -1 and x.fel == "decontare.short" and x.finantare_socotita and egal(x.pret_max, 99.95 * (1 - .2 * 78 * 1e-4), 1e-6) and x.stop_pb == 400 and x.tinta_pb is None and egal(x.orizont_s, 299)
    assert x.intrare == "imediat" and x.n_dovezi == 900 and egal(x.mu_pb, .66 * 150 - .34 * 110) and egal(x.usd_max, 5000) and D.incape(p, 15.6) > 10000
    assert "cine e SHORT pe Binance plătește 2,00%" in x.de_ce and "100 pb în 5 minute" in x.de_ce
    # motivele de tăcere
    for ce, schimba in (("nu acoperă", lambda c, p: c.fir.inainte.__setitem__(("AUSDT", T), (T - 5000, -.0062))), ("spread", lambda c, p: pune(p, {9900: 50.0}, {10050: 50.0})), ("fără registru bun", lambda c, p: setattr(p, "date_bune", False)),
                        ("volum prea mic", lambda c, p: setattr(p, "vol24", 5e4)), ("prea veche", lambda c, p: c.fir.inainte.__setitem__(("AUSDT", T), (T - 200_000, -.02))),
                        ("registru prea subțire", lambda c, p: pune(p, {9995: 1.0}, {10005: 1.0})), ("nu acoperă", lambda c, p: setattr(p, "finantare_ora", -.1))):
        c = cititor({"AUSDT": -.02})
        schimba(c, c.piete["PF_AUSD"])
        assert not c.la_secunda(T + 1000) and ce in c.jurnal[-1]["de_ce"], (ce, c.jurnal)
    c = cititor({"AUSDT": -.02})
    assert not c.la_secunda(T + 5000) and "prea târziu" in c.jurnal[-1]["de_ce"]
    # finanțarea Kraken plătită de SHORT scumpește și poate tăia din câștig; cea încasată nu adaugă nimic
    c = cititor({"AUSDT": -.02})
    c.piete["PF_AUSD"].finantare_ora = -.005                      # 0,5% pe oră × 299 s = 4,2 pb
    y = c.la_secunda(T + 1000)[0]
    assert egal(y.mu_pb, x.mu_pb) and c.jurnal[-1]["intra"]
    c = cititor({"AUSDT": -.012})                                 # brut 60, cost 22, raport 2,7: treapta a doua cere 55 net, sunt 38
    y = c.la_secunda(T + 1000)[0]
    assert egal(y.mu_pb, .66 * 150 - .34 * 110 - 17) and y.usd_max == 5000
    # intrare înaintea decontării: rata trebuie să fie proaspătă, iar durata crește
    c = cititor({"AUSDT": -.02}, {"intrare_s": -10})
    assert not c.la_secunda(T - 11_000) and egal(c.la_secunda(T - 9000)[0].orizont_s, 309)


def test_cere_pietele():
    """O monedă cu rată mare pe care contul nu o urmărește se cere pe viu, până trece decontarea; cele urmărite deja, cele fără volum și cele care nu sunt pe Kraken, nu."""
    c = cititor({"AUSDT": -.02, "XYZUSDT": -.02, "1000MICUSDT": -.02, "STRAINUSDT": -.03, "BLANDUSDT": -.0001})
    volum = lambda **k: {f"PF_{pf}USD": {"volum_usd": v, "finantare_ora": 0.0, "spread_pb": 20.0} for pf, v in k.items()}
    c.la_bursa.update(volum(A=5e6, XYZ=2e5, MIC=1e4, BLAND=9e6))
    assert not c.la_secunda(T - 600_000) and c.cerute == {"PF_XYZUSD": (T - 600_000, T + 600_000)}
    c.la_bursa.update(volum(MIC=9e4))                            # s-a încins între timp
    c.la_secunda(T - 500_000)
    assert set(c.cerute) == {"PF_XYZUSD", "PF_MICUSD"} and c.cerute["PF_XYZUSD"] == (T - 500_000, T + 600_000)
    c.cerute.clear()
    c.la_secunda(T + 20_000)                                     # decontarea a trecut
    assert not c.cerute


def test_oprit():
    """Regula livrată nu joacă până nu e scrisă din studiu: numai notează; iar repornirea nu intră a doua oară."""
    r = json.loads(D.REGULA.read_text(encoding="utf-8"))
    assert set(r) >= set(REGULA) and r["trepte"][0]["de_la_raport"] <= r["raport_cost"] and all(a["de_la_raport"] < b["de_la_raport"] for a, b in zip(r["trepte"], r["trepte"][1:]))
    c = cititor({"AUSDT": -.02}, {"joaca": False})
    assert not c.la_secunda(T + 1000) and c.jurnal[-1]["de_ce"].startswith("SHORT") and not c.jurnal[-1]["intra"]
    c = cititor({"AUSDT": -.02})
    assert c.la_secunda(T + 1000)
    d = json.loads(json.dumps(c.stare()))
    c2 = cititor({"AUSDT": -.02})
    c2.reia(d)
    assert not c2.la_secunda(T + 1500) and c2.jurnal[-1]["piata"] == "PF_AUSD"


def test_prin_gazda():
    """Pe o piață lăsată pe dinafară pentru finanțarea ei, semnalul care a socotit-o intră (întâi la probă, sume mici) și iese la orizont; altcineva tot nu are voie; cu spread mare nu intră nici el."""
    g0 = cititori.gaseste
    C = CeasFals(T - 20_000)
    pi = {pf: piata(pf) for pf in ("PF_AUSD", "PF_BUSD")}
    try:
        clasa = type("Cititor", (D.Cititor,), {"__init__": lambda s, p, d, k: D.Cititor.__init__(s, p, d, {**k, "decontare": REGULA})})
        cititori.gaseste = lambda eroare: [clasa]
        P = Proces(dosar() / "curajos", piete=pi, ceas=C, jucatori=("oracol",), brate=False)
        P.flux.k_sus = True
        for p in pi.values():
            p.S_studiu = p.S = 10.0
            p.vol24, p.sigma, p.baza, p.finantare_ora = 5e6, 10.0, 0.0, -.003
            P.marimi(p, C.t)
            p.siguranta(P.flux.lim)
            assert p.afara.startswith("finanțare")
        O, k = P.casa.jucatori["oracol"], P.casa
        c, proba = O.cititori[0], O.proba
        c.fir = D.Rate(c.dosar, .003, bursa({"AUSDT": -.02}, T - 5000))
        c.fir.citeste()

        def bate(ms):
            for _ in range(int(ms // 250)):
                C.t += 250
                P.inainte(C.t)
                for p in pi.values():
                    p.t_marcaj = C.t
                if C.t % 1000 == 0:
                    for q in P.case:
                        q.secunda(C.t)
        bate(20_000)
        assert C.t == T and not proba.executant.vii
        bate(2000)
        (x,), = [list(proba.executant.vii.values())]
        assert x.op.piata == "PF_AUSD" and x.op.sens == -1 and 195 < x.usd < 205 and not k.executant.vii
        altul = Oportunitate("oracol", "PF_BUSD", 1, C.t, 50.0, 50.0, 60, 100.0, n_dovezi=1000, t_sursa=5.0, fel="decontare.altceva")
        proba.executant.primeste([altul], C.t)
        larg = copy.copy(altul)
        larg.finantare_socotita = True
        pune(pi["PF_BUSD"], {9900: 50.0}, {10050: 50.0})
        proba.executant.primeste([larg], C.t)
        assert proba.executant.refuzate["piață ieșită din comun"] == 2 and len(proba.executant.vii) == 1
        pune(pi["PF_AUSD"], {9895 - i: 50.0 for i in range(30)}, {9905 + i: 50.0 for i in range(30)})      # a căzut 1%
        P.carte(pi["PF_AUSD"], C.t)
        bate(296_000)
        assert len(proba.executant.vii) == 1
        bate(6000)
        r = c.rez[-1]
        assert not proba.executant.vii and r["motiv"] == "orizont" and 70 < r["net_pb"] < 85 and O.feluri["decontare.short"]["n"] == 1, r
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
