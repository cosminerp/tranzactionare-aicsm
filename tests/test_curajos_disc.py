"""Bucla contului curajos nu așteaptă după disc (pariuai/curajos/registru.py, `Disc`), procesul are prioritate normală, iar secundele fără ordine se numără pe motive (lipsuri.py). Fără rețea.
Rulare: python tests/test_curajos_disc.py [bucăți din numele testelor]"""
import json
import os
import random
import sqlite3
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
import test_curajos_reteta as R  # noqa: E402
from flux_curajos import Flux, reia  # noqa: E402
from test_curajos import B, S, dosar, egal, gazda  # noqa: E402

from pariuai import curajos  # noqa: E402
from pariuai.curajos import garda  # noqa: E402
from pariuai.curajos.ecran import ecranul  # noqa: E402
from pariuai.curajos.lipsuri import MOTIVE, cat_vrea  # noqa: E402
from pariuai.curajos.registru import Registru  # noqa: E402

ZI = 86400000


def asteapta(ce, secunde=20.0):
    sf = time.monotonic() + secunde
    while not ce():
        assert time.monotonic() < sf, "nu s-a mai întâmplat"
        time.sleep(0.002)


def continutul(cale) -> dict:
    """Toate rândurile din registru, în afară de evenimente și de stările care țin de ora scrierii."""
    c = sqlite3.connect(str(cale))
    try:
        tabele = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        o = {t: sorted(map(repr, c.execute(f"SELECT * FROM {t}"))) for t in tabele if t not in ("evenimente", "stare")}
        o["stare"] = {k: json.loads(v) for k, v in c.execute("SELECT cheie, valoare FROM stare") if k != "general"}
        return o
    finally:
        c.close()


# ================= registrul =================
def test_lotul():
    """Un lot dat firului: bucla merge mai departe, iar ce se strânge între timp intră în următorul; o bază care nu primește întoarce lotul întreg și fiecare rând ajunge pe disc o singură dată, în ordinea lui."""
    d = dosar()
    r = Registru(d)
    r.pune("a", [1])
    assert r.ia("a") == [1] and r.c.execute("SELECT valoare FROM stare WHERE cheie='a'").fetchone() == ("[1]",)      # fără fir: pe loc
    bun, frana, picat, scrise = r.scrie_lot, threading.Event(), [False], []

    def incet(c, lot, greseli):
        scrise.append(threading.current_thread().name)
        assert frana.wait(20)
        if picat[0]:
            raise sqlite3.OperationalError("database or disk is full")
        return bun(c, lot, greseli)
    r.scrie_lot = incet
    r.porneste_firul()
    r.eveniment(1, "x", "unu")
    r.pune("a", [2])
    r.fisier("fise.json", "{}")
    r.fisier("stare.json", '{"n": 1}')
    t = time.monotonic()
    r.scrie({"s": {"k": 1}}, [("k1", "PF_A", 1.0, 2.0, "[]")])
    r.eveniment(2, "x", "doi")
    r.pune("b", 5)
    assert time.monotonic() - t < 10 and not r.liber() and r.ia("a") == [2] and r.ia("b") == 5 and r.ia("s") is None and r.ia("zz", 7) == 7      # ce e pe drum se vede deja; o stare nescrisă încă, nu
    assert not (d / "stare.json").exists()
    frana.set()
    asteapta(r.liber)
    assert r.culege() == (None, []) and r.ia("a") == [2] and r.ia("s") == {"k": 1} and (d / "stare.json").read_text() == '{"n": 1}' and (d / "fise.json").exists()
    assert [x[0] for x in r.c.execute("SELECT text FROM evenimente")] == ["unu"] and set(scrise) == {"curajos-disc"}
    # discul plin: lotul se întoarce
    picat[0] = True
    r.fisier("stare.json", '{"n": 2}')
    r.tranz[("curajos", 1)] = u = dict(nr=1, viata=1, t=5, jucator="j", piata="PF_A", sens=1, ce="deschide", pret=1.0, usd=10.0, net=None, cum=0, siguranta_pct=None, levier=None, risc_pct=None, orizont_s=None, de_ce="x")
    r.sterge("stoc", "cont=?", "k1")
    r.fisier("fise.json", '{"noi": 1}')
    r.scrie({"s": {"k": 2}})
    assert r.stocul("k1") == []                              # tocmai uitat, deși ștergerea nu a ajuns încă
    u["usd"] = 20.0                                          # aceeași tranzacție, completată între timp
    r.eveniment(3, "x", "trei")
    asteapta(r.liber)
    e, L = r.culege()
    assert "disk is full" in str(e) and L == [] and [x[2] for x in r.randuri["evenimente"]] == ["doi", "trei"] and r.puse == {"b": "5"} and r.stocul("k1") == [] and r.fisiere == {"fise.json": '{"noi": 1}'}
    assert (d / "stare.json").read_text() == '{"n": 1}' and r.c.execute("SELECT COUNT(*) FROM stoc").fetchone() == (1,)
    picat[0] = False
    r.scrie({"s": {"k": 3}})
    asteapta(r.liber)
    assert r.culege() == (None, []) and [x[0] for x in r.c.execute("SELECT text FROM evenimente ORDER BY rowid")] == ["unu", "doi", "trei"] and r.ia("s") == {"k": 3} and r.ia("b") == 5
    assert r.c.execute("SELECT COUNT(*) FROM stoc").fetchone() == (0,) and r.c.execute("SELECT nr, usd FROM tranzactii").fetchall() == [(1, 20.0)] and (d / "fise.json").read_text() == '{"noi": 1}'
    # un fișier care nu se poate scrie nu întoarce lotul: baza a primit tot
    (d / "stare.tmp").mkdir()
    r.fisier("stare.json", '{"n": 4}')
    r.eveniment(4, "x", "patru")
    r.scrie()
    asteapta(r.liber)
    e, L = r.culege()
    assert e is None and [x[0] for x in L] == ["stare.json"] and isinstance(L[0][1], OSError) and r.c.execute("SELECT COUNT(*) FROM evenimente").fetchone() == (4,)
    (d / "stare.tmp").rmdir()
    # oprirea: lotul din lucru se termină, iar ce mai era de scris se scrie pe loc
    r.fisier("stare.json", '{"n": 5}')
    r.pune("c", 1)
    assert r.opreste_firul() == (None, []) and r.fir is None and (d / "stare.json").read_text() == '{"n": 5}' and r.ia("c") == 1
    r.scrie()
    assert r.c.execute("SELECT valoare FROM stare WHERE cheie='c'").fetchone() == ("1",)
    r.inchide()
    assert not any(x.name == "curajos-disc" for x in threading.enumerate())


def test_o_singura_clipa():
    """Oricine ar citi baza cât firul scrie, sau după o oprire bruscă, vede o singură clipă: rândurile și starea merg împreună."""
    d, r0 = dosar(), random.Random(3)
    r = Registru(d)
    r.porneste_firul()
    vazut, n = [], 0
    cititor = sqlite3.connect(str(r.cale))
    for i in range(400):
        for _ in range(r0.randrange(4)):
            n += 1
            r.eveniment(n, "x", str(n))
        if r.liber():
            assert r.culege() == (None, [])
            r.scrie({"nr": n})
        if i % 3 == 0:
            cititor.execute("BEGIN")
            a = cititor.execute("SELECT COALESCE(MAX(t), 0), COUNT(*) FROM evenimente").fetchone()
            b = cititor.execute("SELECT valoare FROM stare WHERE cheie='nr'").fetchone()
            cititor.execute("COMMIT")
            assert a[0] == a[1] == int((b or ("0",))[0])
            vazut.append(a[0])
        time.sleep(0.0005)
    assert vazut == sorted(vazut) and vazut[-1] > 100
    cititor.close()
    r.inchide()


# ================= contul întreg =================
def test_bucla_nu_asteapta():
    """Fiecare scriere ține o secundă și jumătate: bucla își vede de drum, iar la oprire totul e pe disc, la fel ca atunci când scrie ea însăși."""
    F, L = Flux(), {}
    for cu_fir in (False, True):
        d = dosar()
        P, C = _cont(d, F)
        if cu_fir:
            bun = P.reg.scrie_lot
            P.reg.scrie_lot = lambda *a: (time.sleep(1.5) if threading.current_thread().name == "curajos-disc" else None, bun(*a))
            P.reg.porneste_firul()
        ult, gol = [time.monotonic()], []
        bate = P.flux.bate

        def cronometrat(t):
            bate(t)
            x = time.monotonic()
            gol.append(x - ult[0])
            ult[0] = x
        P.flux.bate = cronometrat
        reia(P, F, C)
        if cu_fir:
            assert max(gol) < 1.0 and P.disc["ocupat"] > 20 and P.reg.fir.ms_max >= 1500, (max(gol), P.disc, P.reg.fir.ms_max)
        assert not P.erori, list(P.erori)
        P.inchide()
        assert not any(x.name == "curajos-disc" for x in threading.enumerate())
        L[cu_fir] = continutul(d / "curajos" / "curajos.db"), json.loads((d / "curajos" / "stare.json").read_text(encoding="utf-8"))
    a, b = L[False], L[True]
    assert len(a[0]["umpleri"]) > 20 and a[0].keys() == b[0].keys()
    x, y = (z[0]["stare"].pop("conducerea") for z in (a, b))
    for t in a[0]:
        assert a[0][t] == b[0][t], (t, len(a[0][t]), len(b[0][t]))
    socoteala = lambda z: sum(q[-1] for q in z["azi"]) - sum(z["net"].values())      # cine conduce adună câștigurile când se desenează ecranul, deci cu câteva secunde mai devreme sau mai târziu; suma e aceeași
    assert egal(socoteala(x), socoteala(y), 1e-9) and x["pozitii"] == y["pozitii"]
    assert a[1]["cont"] == b[1]["cont"] and b[1]["date"]["disc"]["ocupat"] > 20
    return f"{len(a[0]['umpleri'])} umpleri"


def _cont(d, F):
    from flux_curajos import CeasFals
    C = CeasFals(F.t0)
    P = gazda(d, F, C)
    return (P[0] if isinstance(P, tuple) else P), C


def test_discul_plin():
    """Cât baza nu primește nimic, contul merge și spune; când primește iar, ajunge pe disc tot, o singură dată. Ziua se încheie pe loc, fiindcă alegerea citește din registru."""
    d = dosar()
    P, C = R.lume(d, 3)
    R.merge(P, C, 1)
    r, a = P.reg, "PF_AUSD"
    bun, plin = r.scrie_lot, [True]

    def scrie(c, lot, greseli):
        if plin[0] and not lot.gol():
            raise sqlite3.OperationalError("database or disk is full")
        return bun(c, lot, greseli)
    r.porneste_firul()
    r.scrie_lot = scrie
    R.umple(P, C, a, 1, 500.0)
    for _ in range(40):
        C.t += 1000
        P.secunda(C.t)
        asteapta(r.liber)
    assert "scrierea pe disc" in list(P.erori)[-1] and P.n_erori >= 5 and r.c.execute("SELECT COUNT(*) FROM umpleri").fetchone() == (0,)
    plin[0] = False
    for _ in range(10):
        C.t += 1000
        P.secunda(C.t)
        asteapta(r.liber)
    assert r.c.execute("SELECT nr, piata FROM umpleri").fetchall() == [(1, a)] and r.ia("casa_curajos")["cont"]["poz"][0][:2] == ["plasa", a]
    zi = P.zi
    C.t = (C.t // ZI + 1) * ZI                               # miezul nopții UTC, cu firul pornit
    P.secunda(C.t)
    P.minut(C.t)
    assert P.zi != zi and P.alegere_zi == P.zi and r.fir is not None and r.c.execute("SELECT COUNT(*) FROM acoperire WHERE zi=?", (zi,)).fetchone()[0] == 3
    P.inchide()


def test_umbra_uitata():
    """Un cont pe hârtie uitat și cerut din nou înainte ca discul să apuce să scrie o ia tot de la zero."""
    with R.Fabrica() as F:
        P, C = R.lume_cu_vera(dosar(), F, 4, ids=("vera-1",))
        K, pf = P.conducerea, next(iter(P.piete))
        R.hotaraste(P, C, mod="umbra")
        u = K.umbre["d:batranul"]
        u.motor.P[pf].poz, u.nr = 3.0, 9
        u.motor.ocupate[pf] = u.motor.P[pf]
        u.stoc[pf].murdar = True
        P.scrie(C.t)
        assert P.reg.stocul("d:batranul")[0][:2] == (pf, 3.0)
        P.reg.porneste_firul()
        frana, bun = threading.Event(), P.reg.scrie_lot
        P.reg.scrie_lot = lambda *a: (frana.wait(20), bun(*a))
        P.scrie(C.t)                                         # firul e ocupat cu lotul acesta
        R.hotaraste(P, C, mod="oprit")
        R.hotaraste(P, C, mod="umbra")
        n = K.umbre["d:batranul"]
        assert n is not u and n.poz(pf) == 0 and n.nr == 9
        frana.set()
        asteapta(P.reg.liber)
        P.scrie(C.t)
        asteapta(P.reg.liber)
        assert P.reg.stocul("d:batranul") == [] and not P.erori, list(P.erori)
        P.inchide()


# ================= semnul de viață, prioritatea =================
def test_semnul():
    """Semnul de viață se scrie din firul lui: un disc care ține o scriere nu ține și bucla."""
    d = dosar()
    vechi = garda.Garda._da_semn
    try:
        garda.Garda._da_semn = lambda self, text: (time.sleep(2), vechi(self, text))
        g = garda.Garda(d, 60)
        t = time.monotonic()
        for _ in range(20):
            g.semn()
        assert time.monotonic() - t < 10                     # scrise din buclă, cele douăzeci ar ține 40 de secunde
        asteapta(lambda: (d / "proces.viu").exists() and (d / "proces.viu").read_text())
        assert abs(int((d / "proces.viu").read_text()) - time.time()) < 10
        g.gata()
    finally:
        garda.Garda._da_semn = vechi


def test_prioritatea():
    """Motorul cere prioritate normală pentru procesul contului, iar procesul și-o ia și singur și scrie la pornire ce are."""
    d, vechi, cerut = dosar(), (curajos.os, curajos.subprocess), []
    curajos.os = types.SimpleNamespace(name="nt", environ=dict(os.environ))
    curajos.subprocess = types.SimpleNamespace(PIPE=1, STDOUT=2, Popen=lambda *a, **k: cerut.append(k["creationflags"]))
    try:
        curajos.porneste_copil(d, d / "x", ["nimic"])
    finally:
        curajos.os, curajos.subprocess = vechi
    assert cerut == [0x08000000 | 0x20]
    cod = "import sys; sys.stdout.reconfigure(encoding='utf-8')\nfrom pariuai.curajos.__main__ import prioritatea\nprint(prioritatea())" if os.name == "nt" else \
        "import os; os.nice(3)\nfrom pariuai.curajos.__main__ import prioritatea\nprint(prioritatea(), os.nice(0))"      # pe Windows nu există `os.nice`
    r = subprocess.run([sys.executable, "-c", cod], cwd=str(RAD), capture_output=True, text=True, encoding="utf-8", timeout=60)
    if os.name == "nt":
        assert r.stdout.startswith("normală"), r
    else:
        assert r.stdout.split() == ["nice", str(int(r.stdout.split()[1])), r.stdout.split()[1]] and "os.nice(5)" not in (RAD / "pariuai" / "curajos" / "__main__.py").read_text(encoding="utf-8"), r


# ================= secundele fără ordine =================
def test_lipsurile():
    """Fiecare secundă în care stau sub jumătate din ordinele pe care plasa le-ar vrea se trece la motivul care a început lipsa, până când sunt la loc."""
    d = dosar()
    P, C = R.lume(d, 20)
    R.merge(P, C, 1)
    L, f, pl = P.lipsuri, P.flux, P.casa.jucatori["plasa"]
    f.b_sus, f.dupa_binance = True, {str(i): types.SimpleNamespace(cu_binance=True) for i in range(4)}

    def trec(s, pas=1000):
        for _ in range(s):
            C.t += pas
            P.inainte(C.t)
            for p in P.piete.values():
                p.t_marcaj = p.carte.ts = C.t
                if p.date_bune:
                    P.reper(p, C.t, "marcaj")
                    P.carte(p, C.t)
            P.secunda(C.t)

    def bune(da):
        for p in P.piete.values():
            p.date_bune = da
            P.calitate(p, C.t)
    dif = lambda a: {k: v - a[k] for k, v in L.azi.items() if v != a[k]}
    assert egal(cat_vrea(pl), 30000, 1e-9) and set(L.azi) == {"cu", *MOTIVE}
    trec(3)
    assert L.azi["repornire"] >= 1 and L.motiv is None and L.azi["cu"] >= 1      # abia pornit: până s-au pus ordinele
    a = dict(L.azi)
    trec(30)
    assert dif(a) == {"cu": 30}
    a = dict(L.azi)                                          # Kraken tace, apoi datele se întorc: secundele până la punerea ordinelor sunt tot ale lui
    f.veche_k = True
    bune(False)
    trec(4)
    f.veche_k = False
    trec(3)
    bune(True)
    trec(20)
    x = dif(a)
    assert set(x) == {"cu", "kraken"} and 7 <= x["kraken"] <= 23 and sum(x.values()) == 27, x
    a = dict(L.azi)                                          # Binance rămâne în urmă, apoi cade și Kraken: de atunci e al lui
    f.veche_b = True
    bune(False)
    trec(5)
    f.k_sus = False
    trec(5)
    f.k_sus, f.veche_b = True, False
    bune(True)
    trec(20)
    x = dif(a)
    assert 4 <= x["binance"] <= 5 and x["kraken"] >= 5 and "piata" not in x, x
    a = dict(L.azi)                                          # nimic nu lipsește, dar motorul și-a retras ordinele
    bune(False)
    trec(3)
    bune(True)
    trec(75)
    assert dif(a).get("piata", 0) >= 2 and dif(a)["cu"] > 50, dif(a)
    a = dict(L.azi)                                          # oprit din comenzi sau stocul la plafon: nu lipsește nimic
    P.comenzi["pornit"] = False
    trec(3)
    P.comenzi["pornit"] = True
    poz = pl.motor.stoc_parte
    pl.motor.stoc_parte = lambda: {B: 15000.0, S: 15000.0}
    trec(3)
    pl.motor.stoc_parte = poz
    assert dif(a) == {}
    # o lipsă lungă lasă un rând
    f.veche_k = True
    bune(False)
    trec(70)
    f.veche_k = False
    bune(True)
    trec(20)
    assert "cu sub jumătate din ordine: legătura cu Kraken" in R.evenimente(P, "fara_ordine")[-1]
    # bucla a stat pe loc 7 secunde; calculatorul a dormit o oră
    a, b = dict(L.azi), dict(L.bucla)
    trec(1, 7000)
    assert dif(a) == {"cu": 7} and L.bucla["opriri"] == b["opriri"] + 1 and L.bucla["max_ms"] >= 6000
    a = dict(L.azi)
    trec(1, 3600000)
    assert dif(a)["oprit"] == 3599 and L.bucla["max_ms"] == 3599000
    e = ecranul(P, C.t)["date"]
    assert e["fara_ordine"]["azi"] == L.azi and e["fara_ordine"]["total"]["cu"] >= L.azi["cu"] and e["bucla"]["opriri"] >= 2 and set(e["disc"]) == {"ocupat", "ms", "max_ms"} and not P.erori, list(P.erori)
    tot = dict(L.total)
    P.scrie(C.t)
    P.reg.inchide()
    for jos, motiv in ((40, "repornire"), (7200, "oprit")):  # timpul cât a fost oprit se pune la socoteală
        P, C = R.lume(d, 20, C.t + 1000 * jos)
        assert P.lipsuri.total == tot
        R.merge(P, C, 2)
        assert P.lipsuri.total[motiv] - tot[motiv] >= jos - 1, (P.lipsuri.total, tot)
        P.lipsuri.zi_noua()
        assert not any(P.lipsuri.azi.values()) and P.lipsuri.bucla == {"opriri": 0, "max_ms": 0}
        tot = dict(P.lipsuri.total)
        P.scrie(C.t)
        P.reg.inchide()


def test_cat_vrea():
    """Cât ar vrea plasa nu ține de starea datelor, dar ține de plafoane, de suprascriere și de garanție."""
    P, C = R.lume(dosar(), 40)
    R.merge(P, C, 1)
    pl = P.casa.jucatori["plasa"]
    assert egal(cat_vrea(pl), 30000, 1e-9)
    for x in pl.motor.P.values():
        x.bid = x.ask = 0
        x.bin = None
    pl.aloca()
    assert egal(cat_vrea(pl), 30000, 1e-9) and not any(pl.motor.alocat.values())
    R.hotaraste(P, C, supra={"batranul": {"k": 2}})
    assert egal(cat_vrea(pl), 60000, 1e-9)
    P.casa.garantia = lambda j: __import__("pariuai.curajos.cont", fromlist=["Garantia"]).Garantia(1500.0, lambda pf, usd: 0.1)
    assert egal(cat_vrea(pl), 30000, 1e-6)                   # 15 piețe × 1.000 USD, pe amândouă părțile
    P.reg.inchide()


def main():
    t0, n = time.time(), 0
    for nume, f in list(globals().items()):
        if nume.startswith("test_") and callable(f) and (len(sys.argv) < 2 or any(a in nume for a in sys.argv[1:])):
            t = time.time()
            r = f()
            n += 1
            print(f"  {nume}: {time.time() - t:.1f} s{f' ({r})' if r else ''}", flush=True)
    print(f"test_curajos_disc: {n} teste trec ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
