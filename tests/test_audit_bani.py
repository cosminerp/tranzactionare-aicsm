"""Auditul din 26.12.2026, partea de bani: fiecare greșeală găsită atunci, întoarsă în probă. Cazurile sunt ale auditului (cercetare/audit_26_12), cifrele sunt inventate, fără rețea."""
import os
import sys
import tempfile
from math import sqrt
from pathlib import Path

os.environ.setdefault("EWT_SIMULARE", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai.curajos import convingere, directie as DIR  # noqa: E402
from pariuai.curajos.casa import Casa  # noqa: E402
from pariuai.curajos.convingere import Oportunitate, imparte  # noqa: E402
from pariuai.curajos.directie import Directia  # noqa: E402
from pariuai.curajos.jucator import Jucator, Tinta  # noqa: E402
from pariuai.curajos.piata import PiataVie  # noqa: E402
from pariuai.curajos.registru import Registru  # noqa: E402
from pariuai.plasa.bursa import Latenta  # noqa: E402
from pariuai.plasa.conturi import MAKER  # noqa: E402

A, B, T = "PF_AUSD", "PF_BUSD", 1798509600000
_tmp = tempfile.TemporaryDirectory(prefix="audit_bani_", ignore_cleanup_errors=True)


class Proba(Jucator):
    id = "proba"


def dosar():
    return Path(tempfile.mkdtemp(dir=_tmp.name))


def casa(studiata=True, directie=False):
    P = {}
    for pf in (A, B):
        p = P[pf] = PiataVie(pf, dict(pas=.01, zecimale=2, S=20., adv_usd=1e9, beta=1., binance=None, studiata=studiata))
        p.marcaj, p.t_marcaj, p.sigma, p.baza, p.date_bune = 100., T, 10., 0., True
        registrul(p, 100.)
    erori = []
    k = Casa("curajos", "Contul curajos", P, Latenta(250), Registru(dosar()), lambda: T, lambda u, e: erori.append((u, e)), 1e4)
    k.erori = erori
    k.adauga(Proba(P, ".", {}))
    if directie:
        DIR.RISC_POZITIE = 99.0                              # aici o singură poziție ține tot contul, ca să se vadă trecerea dintr-una în alta; plafonul de 3% pe poziție are proba lui (test_curajos_directie)
        k.d = d = Directia(P, dosar(), {})
        k.adauga(d)
        d.alegerea, d.zi_risc, d.m = T, T // 86400000, {"model2": 1}
        vreau(d, A)
        vol = .66 / sqrt(365) / 3
        d.cont_ai.piete, d.zile = {pf: dict(vol=vol, volum=1e9) for pf in P}, {pf: [vol, -vol] * 30 for pf in P}
    return k


def registrul(p, m, q=1000.):
    b = round(m * 100)
    p.carte.b, p.carte.a, p.carte.bb, p.carte.ba, p.carte.ok = {b - 5: q}, {b + 5: q}, b - 5, b + 5, True


def vreau(d, *piete):
    d.cont_ai.umbra = {"model2": {"u": {pf: 100 / len(piete) for pf in piete}}}


def umple(k, pf, t, q, P=9990):
    k.bursa.tranzactie(pf, t, False, P, q, ora=t - 1)


def merge(k, t, n=1):
    for i in range(n):
        k.secunda(t + 1000 * i)
        k.bursa.pana_la(t + 1000 * i + 999)
    return t + 1000 * n


def intrat():
    """Direcția ține 300 A, cumpărate la 99,95: treapta 3, cont de 10.000."""
    k = casa(directie=True)
    k.executant.primeste(k.d.socoteste(T), T)
    t = merge(k, T + 1000)
    umple(k, A, t, 400)
    assert abs(k.cont.net_cant[A] - 300) < 1, k.cont.net_cant
    k.imparte()
    return k, t


def test_1_plafonul_se_tine_si_in_tranzitie():
    """Din A în B: B nu poate cumpăra banii pe care îi ocupă încă A. În orice ordine s-ar executa bucățile, expunerea stă sub 5 × contul, iar la capăt B e la mărimea cerută."""
    for ordine in ("intai B", "bucati", "intai A"):
        k, t = intrat()
        vreau(k.d, B)
        k.executant.primeste(k.d.socoteste(t), t)
        maxim, parti = 0.0, {"intai B": [(B, 999)] * 5 + [(A, 999)] * 5, "bucati": [(B, 70), (A, 40)] * 30, "intai A": [(A, 999)] * 2}[ordine]
        for pf, q in [*parti, *[(A, 999), (B, 999)] * 6]:
            t = merge(k, t, 16)
            p = k.piete[pf]
            k.bursa.tranzactie(pf, t, pf == A, 10010 if pf == A else 9990, q, ora=t - 1)
            k.cont.evalueaza()
            maxim = max(maxim, k._brut() / k.cont.valoare)
            assert k._brut() + sum(k.executant.rezervat().values()) <= 5.0001 * k.cont.valoare, (ordine, maxim, p.simbol)
        assert maxim <= 5.0001 and A not in k.cont.net_cant and abs(k.cont.net_cant[B] - 300) < 8 and not k.erori, (ordine, maxim, k.cont.net_cant, k.erori)
    # o tranzacție cu cap și coadă nu intră nici ea pe locul unui ordin care așteaptă
    k, t = intrat()
    k.executant.primeste([Tinta("directia", B, 15000, t, intrare="asteptare")], t)
    t = merge(k, t)
    liber = k.brut_liber()
    assert abs(liber - (5 * k.cont.valoare - k._brut() - 15000)) < 20 and k.executant._loc(Oportunitate("proba", B, 1, t, 60., 80., orizont_s=600, stop_pb=50))[0] <= liber


def test_2_iesirea_inceputa_trece_prin_repornire():
    """Oprire înainte de prima execuție a ieșirii, după o parte și după ultima: ieșirea se încheie o singură dată, chiar dacă prețul s-a întors."""
    for cat in (0., 4., None):
        k = casa()
        k.executant.primeste([Oportunitate("proba", A, 1, T, 60., 80., orizont_s=600, stop_pb=50, n_dovezi=10000, t_sursa=20, usd_max=1000., valabil_ms=1000)], T)
        k.bursa.pana_la(T + 270)
        q0 = k.cont.net_cant[A]
        registrul(k.piete[A], 99.05, cat if cat else 1000.)
        k.carte(A, T + 600)
        assert [x.motiv for x in k.executant.vii.values()] == ["stop"]
        if cat != 0.:
            k.bursa.pana_la(T + 900)
        ramas, d = k.cont.net_cant.get(A, 0.), k.stare()
        assert abs(ramas - {0.: q0, 4.: q0 - 4, None: 0.}[cat]) < 1e-6
        n = casa()
        n.reia(d, T + 1000)
        t = merge(n, T + 5000, 8)
        assert not n.cont.net_cant and not n.executant.vii and n.cont.inchideri == 1, (cat, n.cont.net_cant)
        merge(n, t, 5)
        assert not n.cont.net_cant and n.cont.inchideri == 1


def test_3_semnalul_retras_nu_mai_cumpara():
    """Piața se oprește înainte să se cumpere, semnalul dispare, iar la redeschidere, la ±20%, nu se cumpără nimic. Cu semnalul încă valabil se cumpără cel mult banii ceruți."""
    for salt in (80., 120.):
        for semnal in (False, True):
            k = casa(directie=True)
            p, d = k.piete[A], k.d
            k.executant.primeste(d.socoteste(T), T)
            merge(k, T + 1000)
            p.date_bune, p.suspendata = False, True
            if not semnal:
                d.cont_ai.umbra = {"model2": {"u": {}}}
            k.executant.primeste(d.socoteste(T + 60000), T + 60000)
            for i in range(2, 30):
                merge(k, T + i * 60000)
                k.executant.primeste(d._tine(T + i * 60000), T + i * 60000)
            p.date_bune, p.suspendata, p.marcaj, p.t_marcaj = True, False, salt, T + 1799900
            registrul(p, salt)
            k.carte(A, T + 1799900)
            merge(k, T + 1800000, 5)
            usd = k.cont.net_cant.get(A, 0.) * salt
            assert (usd == 0 and (("directia", A) not in k.executant.tinte)) if not semnal else 20000 < usd <= 30000 * 1.021, (salt, semnal, usd)
            if not semnal:
                assert d.ecran()["text"].endswith("Nu ține nimic.")
    k, t = intrat()                                          # iar textul spune ce e în registru, nu ce s-a cerut
    k.d.cont_ai.umbra = {"model2": {"u": {}}}
    k.d.socoteste(t)
    assert k.d.ecran()["text"].endswith("Ține încă o poziție."), k.d.ecran()["text"]


def test_4_ce_a_fost_inainte_de_activare_nu_umple():
    """Ordinul e viu la +250 ms. O tranzacție făcută la 249 sau 250 și aflată la 300 nu îl umple și nu îi scurtează rândul; una de la 251, da."""
    for ora, umplut in ((249, 0.), (250, 0.), (251, 1.)):
        k = casa()
        k.piete[A].carte.b[10000] = 0.
        k.bursa.asteapta(T, ("proba", A, "a"), "proba", A, "B", 10000, 1.)
        k.bursa.pana_la(T + 250)
        k.bursa.tranzactie(A, T + 300, False, 10000, 1., ora=T + ora)
        assert k.cont.net_cant.get(A, 0.) == umplut, (ora, k.cont.net_cant)
    k = casa()
    k.piete[A].carte.b = {9995: 5.}
    k.bursa.asteapta(T, ("proba", A, "a"), "proba", A, "B", 9995, 1.)
    k.bursa.pana_la(T + 250)
    o = k.bursa.viu[("proba", A, "a")]
    k.bursa.tranzactie(A, T + 300, False, 9995, 3., ora=T + 200)
    assert o.fata == 5.
    k.bursa.tranzactie(A, T + 300, False, 9995, 3., ora=T + 280)
    assert o.fata == 2. and o.rest == 1.
    # la fel registrul: o vânzare coborâtă la prețul nostru înainte de activare nu ne umple; una de după, da
    c = k.piete[A].carte
    c.a, c.ba, c.b, c.bb, c.ts = {9995: 9.}, 9995, {9990: 5.}, 9990, T + 200
    k.bursa.cotatie(A, T + 310)
    assert not k.cont.net_cant
    c.ts = T + 305
    k.bursa.cotatie(A, T + 310)
    assert k.cont.net_cant == {A: 1.}


def test_5_rezerva_la_prabusire_foloseste_marja_contului():
    """La monedele mici marja de întreținere e 10–25%, nu 5%: o împărțire acceptată trebuie să lase contul viu după același șoc, la fiecare treaptă care promite asta."""
    for studiata in (True, False):
        for treapta in (1, 2, 3):
            k = casa(studiata, directie=True)
            k.indrazneala = treapta
            for brut in (15000., 24000., 40000., 60000.):
                usd, vol = {A: brut / 2, B: brut / 2}, {A: .4495 / 6.5, B: .4495 / 6.5}      # 6,5 abateri = 44,95% în jos
                soc = brut * .4495
                x = imparte(10000, [dict(jucator="directia", brut_usd=brut, castig_zi_usd=12, pierdere_soc_usd=soc, intretinere_soc_usd=k.d._intretinere_soc(usd, vol))], treapta, golit=k.cont.golit)["directia"]
                n = casa(studiata)
                for pf in (A, B):
                    n.cont.umplere("directia", pf, 1, 100, x["brut_usd"] / 200, T, 0, MAKER)
                assert n._mort({A: 55.05, B: 55.05}) is None, (studiata, treapta, brut, x)
    vechi = imparte(10000, [dict(jucator="directia", brut_usd=20000., castig_zi_usd=12, pierdere_soc_usd=8990.)], 3)["directia"]
    assert vechi["parte"] > .999                             # fără tabel, regula veche: 5% din expunere
    k = casa(False, directie=True)
    k.d.socoteste(T)
    assert k.d.cerere()["intretinere_soc_usd"] > .05 * k.d.cerere()["brut_usd"]


def test_6_pierderea_lichidarii_ramane_in_serie():
    k, t = intrat()
    d = k.d
    d._ziua(T + 1300)
    d.ieri[3] = .03
    for _ in range(2):                                       # două vieți pierdute în aceeași zi
        p, v = k.piete[A], k.cont.viata
        p.marcaj = 70.
        registrul(p, 70.)
        k.sfarsit(t, "lichidat")
        k.pauza = None
        p.marcaj = 100.
        registrul(p, 100.)
        k.cont.umplere("directia", A, 1, 100., 250., t, 0, MAKER)
        assert k.cont.viata == v + 1
    total = k.cont.net_total("directia")
    ieri = list(d.ieri)
    d.reia({**d.stare()})                                    # și peste o repornire
    d._ziua(T + 86400000)
    assert total < -15000 and len(d.zile_mele) == 1 and abs(d.zile_mele[0] - (total - ieri[1]) / ieri[2] / .03) < 1e-9, (total, d.zile_mele)
    s = {**d.stare(), "ieri": [ieri[0], 5.0, 1e4, .03]}
    del s["ieri_total"]                                      # stare scrisă de versiunea dinainte: numai viața de acum
    d.reia(s)
    assert abs(d.ieri[1] - 5.0 - k.cont.vechi["directia"]) < 1e-9


def test_8_finantarea_nu_se_pierde_la_repornire():
    """Două ore, cu o rată care se schimbă între ele, cu și fără oprire: aceiași bani. Până vine prima rată nu se plătește nimic, iar o ieșire de atunci plătește la ultima rată știută."""
    def ruleaza(oprire):
        k = casa()
        k.piete[A].finantare_ora = .001
        k.cont.umplere("proba", A, 1, 100, 100, T, 0, MAKER)
        k.minut(T + 3600000)
        if oprire:
            d, k = k.stare(), casa()
            k.reia(d, T + 3600000)
            assert k.piete[A].rata_de_aflat
            k.minut(T + 3600000 + 60000)
            assert abs(k.cont.poz["proba", A].finantare + 10) < 1e-9
            k.piete[A].rata_de_aflat = False                 # a venit primul ticker
        k.piete[A].finantare_ora = -.0005
        k.minut(T + 7200000)
        return k.cont.poz["proba", A].finantare
    assert abs(ruleaza(False) + 5) < 1e-9 and abs(ruleaza(True) + 5) < 1e-9
    k = casa()
    k.piete[A].finantare_ora = .001
    k.cont.umplere("proba", A, 1, 100, 100, T, 0, MAKER)
    d, n = k.stare(), casa()
    n.reia(d, T)
    n.piete[A].finantare_ora = .001                          # din registru: ultima știută
    n.cont.umplere("proba", A, -1, 100, 100, T + 3600000, 0, MAKER)
    assert abs(n.cont.poz["proba", A].finantare + 10) < 1e-9


def test_9_inchiderea_fortata_nu_ia_de_doua_ori():
    for refacut in (False, True):
        k = casa()
        c = k.piete[A].carte
        c.b = {9995: 1., 9000: 1.}
        k.cont.umplere("proba", A, 1, 100, 2, T, 0, MAKER)
        k.bursa.imediat(T + 1000, ("proba", A, "a"), "proba", A, "S", 1, inchide=True)
        k.bursa.pana_la(T + 1270)
        if refacut:
            k.bursa.nivel_disparut(A, "B", 9995)             # nivelul a dispărut și a reapărut: e cantitate nouă
        k.cont.inchide_piata(A, T + 1300, 5)
        assert abs(k.cont.pret_inchidere[A] - (99.95 if refacut else 90.)) < 1e-9, (refacut, k.cont.pret_inchidere)


if __name__ == "__main__":
    for nume, f in list(globals().items()):
        if nume.startswith("test_"):
            f()
            print("OK", nume)
    print("Banii din audit: trec")
