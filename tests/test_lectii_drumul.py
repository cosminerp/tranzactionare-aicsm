"""Drumul de la o lecție la o tranzacție virtuală: semnalul, cititorul, proba pe sume mici, intrarea în cont și întoarcerea la probă. Date inventate, fără rețea."""
import json
import os
import random
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

os.environ.setdefault("EWT_SIMULARE", "1")
RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
from test_audit_bani import A, B, T, casa, dosar, registrul  # noqa: E402
from pariuai.curajos.cititori.lectii import Cititor, ZI_MS  # noqa: E402
from pariuai.curajos.convingere import Oportunitate  # noqa: E402
from pariuai.curajos.oracol import Oracol, Probator  # noqa: E402
from pariuai.lectii.captura import Captura  # noqa: E402
from pariuai.lectii.motor import INTRE, M, VALABIL, Motor  # noqa: E402
from pariuai.lectii.serviciu import publica, stare  # noqa: E402

T0 = 1_800_000_000_000


def motor(d):
    """Un motor care știe un singur lucru: peste 15 minute, piața cu spread mic aduce 60 USD la 1.500 față de celelalte."""
    a = Motor(d / "a.db")
    a.r.n[3], a.r.b[3, 9, 1] = 500, -40 * 60 / (np.tanh(2) / 2)
    return a


def minut(a, i, **k):
    t = T0 + i * M
    q = lambda p, s: [p * (1 - s), p * (1 + s), 1e6, 1e6, 0., True, t - 100]  # noqa: E731
    a.pas(dict(t=t, piete={"PF_AUSD": q(100., 0.), "PF_BUSD": q(100., .001)}, evenimente=[], pierdute=0, **k))
    return a.ia("semnale", [])


def test_semnalul_cere_dovada():
    a = motor(dosar())
    assert minut(a, 0) == [] and a.ia("trimise", 0) == 0     # termenul nu e dovedit: nimic, oricât de bună ar părea alegerea
    a.bune = {3: 2.4}
    assert minut(a, 1, recuperat=True) == []                 # minut recuperat după o pauză: nu e o prognoză făcută la timp
    L = minut(a, 2)
    assert len(L) == 1 and (L[0]["piata"], L[0]["sens"], L[0]["minute"]) == ("PF_AUSD", 1, 15) and L[0]["valabil_pana"] == L[0]["t"] + VALABIL and L[0]["mu_pb"] > 0, L
    assert len(minut(a, 3)) == 1 and a.ia("trimise") == 1    # aceeași mișcare nu se trimite din nou cât ține
    for i in range(4, 2 + INTRE):
        minut(a, i)
    a.r.b[3, 9, 1] *= -1                                     # acum cealaltă piață pare mai bună
    L = minut(a, 2 + INTRE)
    assert a.ia("trimise") == 2 and L[-1]["id"] != "lectie", L
    a.r.b[3, 9, 1] = 0.                                      # fără avantaj peste costuri nu se trimite nimic
    n = a.ia("trimise")
    for i in range(3 + INTRE, 40):
        minut(a, i)
    assert a.ia("trimise") == n
    a.inchide()


def scrie(d, *S, versiune=1):
    f = d / "lectii" / "semnale.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(dict(versiune=versiune, scris_la=0, semnale=list(S))), "utf-8")
    os.utime(f, ns=(random.randrange(10**18), random.randrange(10**18)))


def semnal(i=0, t=T, **k):
    return {**dict(id=f"lectie-{i}", t=t, piata=A, sens=1, minute=60, mu_pb=30., valabil_pana=t + VALABIL, de_ce="probă"), **k}


def test_fisierul_are_numai_ce_e_valabil():
    d = dosar()
    (d / "lectii").mkdir()
    a = motor(d)
    a.bune = {3: 2.4}
    minut(a, 0)
    r = d / "lectii"
    for dupa, n in ((5, 1), (74, 1), (76, 0)):
        publica(r, stare(a, T0 // 1000 + dupa, {}, {}))
        assert len(json.loads((r / "semnale.json").read_text())["semnale"]) == n, dupa
    (r / "semnale.json").unlink()
    publica(r, stare(a, T0 // 1000 + 5, {}, {}, demo=True))
    assert not (r / "semnale.json").exists()                 # datele artificiale nu ajung niciodată la cont
    a.inchide()


def test_cititorul():
    d = dosar()
    P = casa().piete
    c = Cititor(P, d / "curajos", {"date": d})
    assert c.la_secunda(T) == ()
    scrie(d, semnal(1), semnal(2, t=T + 60000), semnal(3, t=T - 100000), semnal(4, piata="PF_NUEXISTA"), semnal(5, sens=0), semnal(6, mu_pb=-3.), semnal(7, minute=10080))
    L = c.la_secunda(T + 5000)                               # numai primul: al doilea e din viitor, al treilea a expirat, restul nu au noimă
    assert len(L) == 1 and L[0].fel == "lectii.ore" and L[0].orizont_s == 3600 and L[0].stop_pb == 2.5 * L[0].sd_pb and L[0].n_dovezi == 0, L
    scrie(d, semnal(1))
    assert not c.la_secunda(T + 8000)                        # același semnal, scris din nou
    n = Cititor(P, d / "curajos", {"date": d})
    n.reia(json.loads(json.dumps(c.stare())))
    assert not n.la_secunda(T + 9000)                        # nici după o repornire
    scrie(d, semnal(9), versiune=2)
    assert not n.la_secunda(T + 12000)
    (d / "lectii" / "semnale.json").write_text('{"versiune": 1, "semn')
    assert not n.la_secunda(T + 15000)


def gazda(d):
    k, pr = casa(), casa()
    pr.id, pr.proba_usd = "proba", 200.
    o = Oracol(k.piete, d / "curajos", {"date": d}, [Cititor])
    k.adauga(o)
    pr.adauga(Probator(o))
    o.proba = pr
    return k, pr, o


def secunde(k, pr, t, n, pret=None):
    for i in range(n):
        for x in (k, pr):
            if pret:
                for p in x.piete.values():
                    p.marcaj = pret
                    registrul(p, pret)
            x.bursa.pana_la(t + 1000 * i)
            x.secunda(t + 1000 * i)
            x.carte(A, t + 1000 * i)
    return t + 1000 * n


def trece(o, fel="lectii.ore", zile=10, pe_zi=6, net=40.):
    z = random.Random(1)
    c = o.cititori[0]
    for i in range(zile * pe_zi):
        op = Oportunitate("oracol", A, 1, T - (zile - i // pe_zi) * ZI_MS, 30., 90., 3600, 200., fel=fel)
        o._noteaza(op, {"motiv": "termen", "usd": 200., "net_pb": net + z.gauss(0, 25), "siguranta_pct": 60}, "proba")
    return o.feluri[fel]["unde"], c


def test_de_la_proba_la_cont():
    """Pe două copii ale aceleiași simulări: cu regula neverificată, contul mare nu intră (joacă numai proba, 200 USD); cu regula trecută, intră, iese la termen, scrie netul, iar rezultatul se numără o singură dată."""
    for trecut in (False, True):
        d = dosar()
        k, pr, o = gazda(d)
        if trecut:
            assert trece(o)[0] == "cont"
        scrie(d, semnal(1, minute=5))
        t = secunde(k, pr, T + 3000, 5)
        mare, mic = k.cont.net_cant.get(A, 0.), pr.cont.net_cant.get(A, 0.)
        assert (mare > 0, mic > 0) == (trecut, not trecut), (trecut, mare, mic)
        assert trecut or abs(mic * 100 - 200) < 3
        t = secunde(k, pr, t, 310, pret=100.03)              # sensul e bun, +3 pb, dar costurile sunt mai mari: iese pe minus
        c = k if trecut else pr
        assert not c.cont.net_cant and c.cont.inchideri == 1 and not c.erori, (c.cont.net_cant, c.erori)
        f = o.feluri["lectii.ore"]
        assert f["n"] == (61 if trecut else 1) and f["n_cont"] == int(trecut) and (f["net_cont"] < 0 if trecut else f["proba"][-1] < 0), f
        net = c.cont.net_total("oracol")
        assert net < 0 and abs(sum(x[-1] for x in c.reg.randuri.get("pozitii_inchise", [])) - net) < .01, net
        n = o.cititori[0].stare()["zile"]["lectii.ore"]
        assert len(n) == (11 if trecut else 1), n
        secunde(k, pr, t, 60)
        assert k.cont.nr + pr.cont.nr == 2                   # semnalul nu se mai execută a doua oară


def test_norocul_nu_ajunge():
    """O singură zi bună, oricâte tranzacții; un avantaj făcut dintr-o zi ieșită din comun; date puține și după o repornire."""
    _k, _p, o = gazda(dosar())
    assert trece(o, zile=1, pe_zi=200)[0] == "proba"
    _k, _p, o = gazda(dosar())
    c = o.cititori[0]
    for i in range(80):
        zi = i // 8
        o._noteaza(Oportunitate("oracol", A, 1, T + zi * ZI_MS, 30., 90., 3600, 200., fel="lectii.zi"), {"motiv": "termen", "usd": 200., "net_pb": 900. if zi == 4 else -20. + i % 7, "siguranta_pct": 60}, "proba")
    assert o.feluri["lectii.zi"]["unde"] == "proba" and sum(o.feluri["lectii.zi"]["proba"]) > 0
    _k, _p, n = gazda(dosar())
    n.reia(json.loads(json.dumps(o.stare())))
    assert n.feluri["lectii.zi"]["unde"] == "proba" and n.cititori[0].zile == c.zile
    # dacă în cont ultimele 30 ies pe minus, se întoarce singur la probă, de la capăt
    _k, _p, o = gazda(dosar())
    assert trece(o)[0] == "cont"
    for i in range(30):
        o._noteaza(Oportunitate("oracol", A, 1, T + i * 1000, 30., 90., 3600, 200., fel="lectii.ore"), {"motiv": "stop", "usd": 900., "net_pb": -15., "siguranta_pct": 60}, "cont")
    assert o.feluri["lectii.ore"]["unde"] == "proba" and not o.feluri["lectii.ore"]["proba"]


def test_cat_de_des_trece_o_regula_fara_avantaj():
    """600 de reguli fără niciun avantaj, 60 de zile, câte zece tranzacții pe zi care merg pe jumătate împreună. Trec din noroc cam două din o sută; cu costuri de 16 pb, sub una."""
    z, trecute = np.random.default_rng(5), {}
    P = casa().piete
    for cost in (0., 16.):
        n = 0
        for _ in range(600):
            c, L = Cititor(P, dosar_gol, {"date": dosar_gol}), []
            zi = z.normal(-cost, 60, (60, 1)) + z.normal(0, 60, (60, 10))
            for d in range(60):
                c.zile["x"] = {str(k): float(zi[k].sum()) for k in range(d + 1)}
                L = zi[:d + 1].ravel()
                if len(L) >= c.cere[0] and L.sum() > 0 and L.mean() / L.std(ddof=1) * len(L) ** .5 > c.cere[1] and c.dovedit("x"):
                    n += 1
                    break
        trecute[cost] = n / 600
    assert trecute[0.] < .06 and trecute[16.] < .02, trecute
    print(f"   fără avantaj trec {100 * trecute[0.]:.1f}%; cu costuri de 16 pb, {100 * trecute[16.]:.1f}%")


dosar_gol = Path(tempfile.gettempdir()) / "nu_exista_lectii"


def test_lectiile_nu_se_asculta_pe_ele():
    c = Captura(dosar(), lambda *a: None)
    for fel, n in (("lectii.ore", 0), ("geometrie.forme", 1)):
        c.evenimente.clear()
        c("refuz", SimpleNamespace(fel=fel, piata=A, sens=1, jucator="oracol"), "probă", None, T)
        assert len(c.evenimente) == n, fel
    c.inchide()


if __name__ == "__main__":
    for nume, f in list(globals().items()):
        if nume.startswith("test_"):
            f()
            print("OK", nume)
    print("Drumul lecțiilor: trece")
