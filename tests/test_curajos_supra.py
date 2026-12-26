"""Suprascrierea plasei mari (κ): ordinele unei părți însumează κ × (plafonul − stocul), iar stocul se oprește tot la plafon; poarta de mesaje care duce 60–120 de ordine (pariuai/curajos/poarta.py);
garanția bursei, cu tot cu ordinele care așteaptă; conturile pe hârtie. κ = 1: tot ce era înainte, bit cu bit. Fără rețea.
Rulare: python tests/test_curajos_supra.py [bucăți din numele testelor]"""
import json
import math
import random
import sys
import time
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
import numpy as np  # noqa: E402
import test_curajos as T  # noqa: E402 — lumea mică a contului: piețe false, casa, fluxul fals
import test_curajos_reteta as R  # noqa: E402 — procesul pe piețe false, cu Bătrânul, Vera și fișierul de hotărâre
from test_curajos import B, S, Proba, dosar, egal, motor, pune  # noqa: E402

from pariuai.curajos import conducere  # noqa: E402
from pariuai.curajos.brate import Umbra  # noqa: E402
from pariuai.curajos.casa import GARANTIE_MAX, LIBER_SUPRA, UNITATI_ASTEPTARE, UNITATI_IMEDIAT  # noqa: E402
from pariuai.curajos.conducere import AZI, BATRANUL, hotararea, marimea, supra, varianta  # noqa: E402
from pariuai.curajos.cont import Garantia  # noqa: E402
from pariuai.curajos.ecran import ecranul  # noqa: E402
from pariuai.curajos.plasa_mare import PlasaMare  # noqa: E402
from pariuai.curajos.poarta import Poarta, acum  # noqa: E402
from pariuai.plasa.bursa import cotatie_ev  # noqa: E402
from pariuai.plasa.conturi import Poarta as PoartaVeche  # noqa: E402

MIN = 60000
PLAFON = 15000.0
DOI = {"k": 2, "ordin": 2000, "piata": 4000}                 # Bătrânul, în protocolul pe aprilie–iunie
UNU = {"k": 2, "ordin": 1000, "piata": 2000}                 # Vera, tot acolo


# ================= unelte =================
class Plasa(T.Lume):
    """Plasa mare pe n piețe la 100 USD (99,95 / 100,05), k = 1 pe toate: cumpărările stau la 99,80, vânzările la 100,20. Alături, dacă se cere, un cont pe hârtie cu aceleași hotărâri."""

    def __init__(self, n, supra=1.0, q=1000.0, piata=3000.0, poarta=True, umbra=False, jucatori=(), garantie=None, **k):
        super().__init__(n, poarta=poarta, jucatori=jucatori, **k)
        self.pf = list(self.piete)
        self.j = PlasaMare(self.piete, ".", {"marime": {"usd_pe_ordin": q, "usd_pe_piata": piata, "usd_pe_parte": PLAFON}})
        self.casa.adauga(self.j)
        toate = dict.fromkeys(self.pf, 1.0)
        L = (toate, dict(toate), {B: list(self.pf), S: list(self.pf)})
        self.j.condu(*L)
        self.u, self.umpleri, self.umpleri_u = None, [], []
        vechi = self.cont.la_umplere
        self.cont.la_umplere = lambda d: (self.umpleri.append((d["piata"], d["t"], d["sens"], round(d["pret"] * d["cant"], 6))), vechi(d))
        if umbra:
            self.u = Umbra("s", "S", self.piete, self.lat, {}, q_usd=q, plafon_piata=piata, plafon_parte=PLAFON,
                           la_umplere=lambda u, pf, sens, pret, cant, t, *_: self.umpleri_u.append((pf, t, sens, round(pret * cant, 6))))
            self.u.poarta, self.u.poarta_imediat, self.u.garantie_usd = Poarta(UNITATI_ASTEPTARE, LIBER_SUPRA) if poarta else None, Poarta(UNITATI_IMEDIAT) if poarta else None, garantie
            self.u.condu(*L)
        self.supra(supra)
        for pf in self.pf:
            self.j.marimi_noi(self.t, pf)
            if self.u:
                self.u.motor.la_eveniment(dict(fel="marime", piata=pf, t=self.t, S=20.0, sigma=10.0, baza=0.0))
        self.vede()
        self.pana(1000)
        self.vede()

    def supra(self, k):
        self.j.motor.supra = float(k)
        if self.casa.bursa.poarta is not None:
            self.casa.poarta.liber = LIBER_SUPRA if k > 1 else Poarta(UNITATI_ASTEPTARE).liber
        if self.u:
            self.u.motor.supra = float(k)

    def vede(self, piete=None):
        """Motoarele află reperul și registrul de acum."""
        for pf in piete or self.pf:
            p = self.piete[pf]
            self.casa.spune(self.t, pf, "marcaj")
            if self.u:
                self.u.bursa[pf].reper(self.t, dict(fel="binance", piata=pf, t=self.t, pret=p.reper()))
            self.casa.carte(pf, self.t)
            if self.u:
                self.u.bursa[pf].cotatie(self.t, p.carte.bb, p.carte.ba, cotatie_ev(pf, self.t, p.carte.bb, p.carte.ba, p.pas))

    def trece(self, ms):
        """Ca în proces: mesajele ajung, apoi, la secundă, locurile se împart din nou."""
        for _ in range(int(ms)):
            self.t += 1
            self.bursa.pana_la(self.t)
            if self.u:
                for b in self.u.bursa.values():
                    b.pana_la(self.t)
            if self.t % 1000 == 0:
                if self.u:
                    self.u.strange(self.t) if self.u.motor.supra > 1 else self.u.aloca()
                self.casa.secunda(self.t)

    def cade(self, pf, pret, cant=50.0):
        """Registrul Kraken trece peste ordinele noastre; reperul (Binance) nu s-a mișcat încă: motorul nu apucă să-și retragă singur ordinele."""
        m = round(pret * 100)
        pune(self.piete[pf], {m - 5 - i: cant for i in range(30)}, {m + 5 + i: cant for i in range(30)})
        p = self.piete[pf]
        self.casa.carte(pf, self.t)
        if self.u:
            self.u.bursa[pf].cotatie(self.t, p.carte.bb, p.carte.ba, cotatie_ev(pf, self.t, p.carte.bb, p.carte.ba, p.pas))

    def ordine(self, parte, inchide=False):
        """{piața: USD} ce stă la bursă."""
        return {o.pf: o.rest * o.P / 100 for o in self.bursa.viu.values() if o.parte == parte and o.inchide == inchide and o.jucator == "plasa"}

    def ordine_u(self, parte, inchide=False):
        return {pf: b.viu[parte][1] * b.viu[parte][0] / 100 for pf, b in self.u.bursa.items() if b.viu[parte] and b.viu[parte][3] == inchide}

    def stoc(self, parte=B):
        return self.j.motor.stoc_parte()[parte]


def fereastra(plecari):
    """Cele mai multe unități plecate în 10 secunde: loturile = mesajele cu aceeași oră."""
    u, c = np.unique(np.array(plecari), return_counts=True)
    s = np.r_[0, np.cumsum(9 + c)]
    return int((s[1:] - s[np.searchsorted(u, u - 10000, "right")]).max())


# ================= poarta de mesaje =================
def test_poarta():
    """Orice i s-ar cere, în orice 10 secunde pleacă cel mult `limita` unități; nimeni nu pleacă înainte să ceară; cât nu e nevoie să aștepte nimeni, orele sunt cele ale porții dinainte."""
    for samanta in range(24):
        r, t = random.Random(samanta), 0
        limita, liber = r.choice(((375, None), (375, 150), (100, None), (40, None), (60, 20)))
        g, v, la_fel, plecari, asteptari = Poarta(limita, liber), PoartaVeche(limita), liber is None, [], 0
        ritm = r.choice((3000, 400, 60) if limita == 375 else (3000, 1000))
        for _ in range(500):
            t += r.choice((0, 0, r.randrange(ritm), r.randrange(ritm), r.randrange(4 * ritm)))
            if r.random() < 0.02:
                n = r.randrange(1, 90)
                k = g.pe_loc(t, n)
                assert 0 <= k <= n
                plecari += [t] * k
                la_fel = False
                continue
            ora = g.pleaca(t)
            assert ora >= t
            asteptari += ora > t
            plecari.append(ora)
            if la_fel:
                x = v.pleaca(t)
                assert ora == x or x > t, (samanta, t, ora, x)
                la_fel = x == t
        assert g.maxim == fereastra(plecari) <= limita, (samanta, g.maxim, fereastra(plecari), limita)
        assert g.asteptari == asteptari and g.loturi == len(set(plecari))
    g, v = Poarta(40), PoartaVeche(40)                       # un lot iese din fereastră fix la 10 secunde
    assert [g.pleaca(t) for t in (0, 5, 10, 15, 10000)] == [v.pleaca(t) for t in (0, 5, 10, 15, 10000)] == [0, 5, 10, 15, 10000]
    # 20 de mesaje pe secundă, un minut și jumătate: poarta dinainte rămâne în urmă tot mai mult, aceasta le strânge în loturi
    g, v = Poarta(375, LIBER_SUPRA), PoartaVeche(375)
    a, b = ([p.pleaca(t) - t for t in range(0, 90000, 100) for _ in range(2)] for p in (g, v))
    assert max(a) <= 3000 and b[-1] > 100000 and max(a[len(a) // 2:]) <= max(a[: len(a) // 2]), (max(a), b[-1])


def test_poarta_pe_loc():
    """Ce nu poate aștepta pleacă chiar acum, într-un singur lot, cât mai e loc; și cu poarta plină, unitățile păstrate duc câteva zeci."""
    g = Poarta(375, 150)
    assert g.pe_loc(0, 60) == 60 and g.maxim == 69 and g.loturi == 1
    assert g.pe_loc(0, 5) == 5 and g.maxim == 74 and g.loturi == 1      # tot în lotul acela
    g = Poarta(375, 150)
    ore = [g.pleaca(t) for t in range(0, 20000, 20)]         # 50 pe secundă: plin
    assert any(o > 19980 for o in ore)
    n = g.pe_loc(20000, 500)
    assert 21 <= n <= 60 and g.maxim <= 375, n               # 30 de unități nu le ia nimeni altcineva: cel puțin 21 de anulări într-un lot
    assert fereastra([*ore, *[20000] * n]) <= 375
    assert g.pe_loc(20000, 500) == 0                         # mai mult nu încape
    ora = g.pleaca(20001)
    assert ora > 20001 and fereastra([*ore, *[20000] * n, ora]) <= 375
    h = Poarta(UNITATI_IMEDIAT)                              # când trebuie, și din unitățile ordinelor imediate, dar 40 rămân pentru ele
    assert acum(20001, 500, g, h) == 51 and h.maxim == 60 and h.pleaca(20002) == 20002 == h.pleaca(20002) and acum(20001, 500, g) == 0 and acum(20001, 500, None) == 500
    h = Poarta(UNITATI_IMEDIAT)
    assert acum(0, 7, Poarta(375), h) == 7 and h.maxim == 0


# ================= un singur mesaj la rând =================
def test_un_singur_mesaj():
    """Un ordin are cel mult un mesaj la rând: hotărârea nouă îl înlocuiește, îi ia locul și nu mai cere nimic de la limită; jucătorul primește câte o confirmare pentru fiecare."""
    def pline(L):
        for g in (L.casa.poarta, *((L.u.poarta,) if L.u else ())):
            for t in range(L.t - 9000, L.t, 30):
                g.pleaca(t)
    L = Plasa(3, 2, umbra=True, jucatori=(Proba,))
    L.trece(20000)
    j, b, pf = L.casa.jucatori["proba"], L.bursa, "PF_AUSD"
    pline(L)
    u0, l0 = L.casa.poarta.suma, ("proba", pf, B)
    for i, P in enumerate((9950, 9940, 9930)):
        assert b.asteapta(L.t + i, l0, "proba", pf, B, P, 1.0)
    Q = b.pe_drum[l0]
    assert [m.fel for m in Q] == ["anuleaza", "anuleaza", "pune"] and Q[-1].P == 9930 and len({m.pleaca for m in Q}) == 1 and Q[0].pleaca > L.t + 100 and L.casa.poarta.suma <= u0 + 10
    ora = Q[0].pleaca
    b.anuleaza(L.t + 3, l0, "proba", pf, B)                  # se răzgândește de tot: anularea ia locul mutării
    assert [m.fel for m in Q] == ["anuleaza"] * 4 and Q[-1].pleaca == ora and L.casa.poarta.suma <= u0 + 10
    b.asteapta(L.t + 4, l0, "proba", pf, B, 9920, 2.0)
    L.trece(ora - L.t + 240)
    assert l0 not in b.viu and not j.ord
    L.trece(20)
    assert (b.viu[l0].P, b.viu[l0].rest) == (9920, 2.0) and [e["pret"] for _t, _l, e in j.ord] == [None] * 4 + [99.2] and not any(e["respins"] for _t, _l, e in j.ord) and l0 not in b.pe_drum
    # un ordin imediat are rândul lui: nu ia locul nimănui și nimeni nu i-l ia
    pline(L)
    h = L.casa.poarta_imediat
    for t in range(L.t - 100, L.t):
        h.pleaca(t)
    l1 = ("proba", pf, "x")
    b.imediat(L.t, l1, "proba", pf, B, 1.0)
    b.asteapta(L.t, l1, "proba", pf, B, 9910, 1.0)
    b.imediat(L.t, l1, "proba", pf, B, 1.0)
    Q = b.pe_drum[l1]
    assert [m.fel for m in Q] == ["imediat", "pune", "imediat"] and Q[0].pleaca > L.t and Q[1].P == 9910 and Q[1].pleaca != Q[0].pleaca and Q[2].pleaca >= Q[0].pleaca
    # contul pe hârtie, la fel: motorul mută de trei ori cât stă la rând
    L = Plasa(2, 2, umbra=True)
    L.trece(20000)
    pline(L)
    L.j.motor.p["retragere_pb"] = L.u.motor.p["retragere_pb"] = 100.0      # prețul fuge, dar aici ne uităm la mutări, nu la retragerea de trei secunde
    for x in (99.92, 99.84, 99.76):
        L.piete["PF_AUSD"].marcaj = x
        L.vede(["PF_AUSD"])
        L.t += 1
    q, x = L.u.bursa["PF_AUSD"].zb[B], L.u.motor.P["PF_AUSD"]
    Q = L.bursa.pe_drum[("plasa", "PF_AUSD", B)]
    assert [y[1]["fel"] for y in q] == ["anuleaza", "anuleaza", "muta"] == [*(m.fel for m in Q[:-1]), "muta"] and len({y[1]["pleaca"] for y in q}) == 1 and len(q) == len(x.zbor[B]) == 3 and round(q[-1][1]["pret"] * 100) == Q[-1].P == x.cred[B][0]
    L.trece(8000)
    assert not L.u.bursa["PF_AUSD"].zb[B] and not x.zbor[B] and L.u.bursa["PF_AUSD"].viu[B][0] == x.cred[B][0] == b_viu(L, "PF_AUSD") and not L.erori


def b_viu(L, pf, parte=B):
    o = L.bursa.viu.get(("plasa", pf, parte))
    return None if o is None else o.P


def test_retragerea():
    """`retrage`: anulările noi pleacă pe loc cât încap; ce nu încape ia locul mesajului care stătea la rând pentru același ordin; anulările vechi se grăbesc numai când partea e plină și numai ale jucătorului."""
    def lume(liber):
        L = Plasa(30, 2, jucatori=(Proba,))
        L.trece(20000)
        g = L.casa.poarta
        for t in range(L.t - 9000, L.t, 20):
            g.pleaca(t)
        for i in range(500):                                 # și cele 30 de unități păstrate s-au dus, afară de `liber`
            if g.limita - g._folosit(L.t) <= liber:
                break
            g.pe_loc(L.t, 1)
        return L, L.bursa, g
    L, b, g = lume(0)
    pf = L.pf[:12]
    b.asteapta(L.t, ("plasa", pf[0], B), "plasa", pf[0], B, 9900, 5.0)
    rand = b.pe_drum[("plasa", pf[0], B)][0].pleaca
    b.retrage(L.t, "plasa", [(q, B) for q in pf], False)     # partea nu e plină: unitățile ordinelor imediate nu se ating
    a = [b.pe_drum[("plasa", q, B)][-1] for q in pf]
    assert all(m.fel == "anuleaza" and m.pleaca > L.t for m in a) and a[0].pleaca == rand and L.casa.poarta_imediat.maxim == 0 and g.maxim <= UNITATI_ASTEPTARE
    b.anuleaza(L.t, ("proba", pf[0], B), "proba", pf[0], B)
    al_ei = b.pe_drum[("proba", pf[0], B)][0]
    b.retrage(L.t + 1, "plasa", [(L.pf[20], B)], True)       # acum e plină: pleacă toate, și cele care stăteau la rând, dar nu și ale altui jucător
    assert all(m.pleaca == L.t + 1 and m.ora == L.t + 251 for m in a) and b.pe_drum[("plasa", L.pf[20], B)][-1].pleaca == L.t + 1 and al_ei.pleaca > L.t + 1 and L.casa.poarta_imediat.maxim == 9 + 13
    L.trece(260)
    assert not any(b_viu(L, q) for q in (*pf, L.pf[20]))
    # un mesaj plecat când întârzierea era mare ajunge înaintea anulării trimise după el
    L = Plasa(3, 2)
    L.trece(30000)
    b = L.bursa
    L.lat.ms = 900
    b.asteapta(L.t, ("plasa", pf[1], B), "plasa", pf[1], B, 9900, 5.0)
    L.lat.ms = 250
    L.t += 1
    b.retrage(L.t, "plasa", [(pf[1], B)], True)
    x, y = b.pe_drum[("plasa", pf[1], B)]
    assert x.fel == "pune" and y.ora == x.ora == L.t + 899
    L.trece(1000)
    assert b_viu(L, pf[1]) is None and not L.erori


def test_strangerea():
    """După o împărțire nouă, un ordin prea mare se micșorează pe loc, unul fără loc pleacă, iar cele care încap nu se ating, oricât s-ar fi mișcat piața între timp."""
    M = motor(4)
    M.supra = 2.0
    M.k_parte = {p: dict.fromkeys(M.P, 1.0) for p in (B, S)}
    pf = list(M.P)
    M.aloca(PLAFON, {B: pf, S: []})
    for q in pf:
        M.la_eveniment(dict(piata=q, t=60000, fel="binance", pret=100.0))
    assert [M.P[q].cred[B][1] for q in pf] == [10.0] * 4
    M.alocat = {B: {pf[0]: 1000.0, pf[1]: 500.0, pf[2]: 950.0}, S: {}}
    for q in pf:
        M.P[q].bin = 99.0
    A = M.strange(61000)
    assert [(q, a["fel"]) for q, a in A] == [(pf[1], "muta"), (pf[3], "anuleaza")] and egal(A[0][1]["cant"] * 99.0, 500.0)
    M.P[pf[0]].cred[B] = (*M.P[pf[0]].cred[B][:2], True)     # un ordin de ieșire nu ține de locuri
    M.alocat = {B: {}, S: {}}
    assert [q for q, _a in M.strange(62000)] == [pf[1], pf[2]]


# ================= câte ordine =================
def test_suma_ordinelor():
    """Ordinele de intrare ale unei părți însumează κ × (plafonul − stocul), pe fiecare parte cu stocul ei; o intrare le scade pe loc, de la coada listei."""
    for k, cate in ((1, 15), (1.5, 22), (2, 30), (4, 60)):
        L = Plasa(64, k)
        L.trece(3000)
        for parte in (B, S):
            o = L.ordine(parte)
            assert list(o) == L.pf[: len(o)] and len(o) in (cate, cate + 1) and abs(sum(o.values()) - k * PLAFON) <= 0.02 * k * PLAFON, (k, parte, len(o), sum(o.values()))
        assert L.casa.poarta.maxim <= UNITATI_ASTEPTARE and L.casa.poarta.liber == (LIBER_SUPRA if k > 1 else 365) and not L.erori
        L.cade("PF_AUSD", 99.70)                             # o singură piață: se umple cumpărarea ei
        assert [u[0] for u in L.umpleri] == ["PF_AUSD"] and egal(L.umpleri[0][3], 1000, 5e-3)
        plecate = {m.pf for Q in L.bursa.pe_drum.values() for m in Q if m.fel == "anuleaza" and m.pleaca == L.t}
        assert len(plecate) == (0 if k == 1 else round(k)) or k == 1.5 and len(plecate) in (1, 2), (k, plecate)
        L.trece(260)
        o = L.ordine(B)
        if k > 1:                                            # la κ = 1 ordinul fără loc așteaptă următoarea mișcare a pieței lui, ca înainte
            vrea = k * (PLAFON - L.stoc())                   # piața abia umplută își pune din nou ordinul după pauza ei de 15 secunde
            assert 0.995 * vrea - 1000 <= sum(o.values()) <= vrea + 100 and not plecate & set(o), (k, sum(o.values()), L.stoc())
        assert abs(sum(L.ordine(S).values()) - k * PLAFON) <= 1000 + 0.02 * k * PLAFON      # pe cealaltă parte lipsește numai vânzarea pieței umplute: acolo stă acum ieșirea
        assert L.ordine(S, True).keys() == {"PF_AUSD"} and not L.erori


def test_locurile_cu_supra():
    """`aloca`, față de regula scrisă pe larg: κ = 1 dă aceleași numere ca înainte; κ > 1 umflă numai ce se cere, nu și mărimile, limita pe piață, ordinea sau partea fiecărei celule."""
    def dupa_regula(M, plafon, ordinea, brut, celule, k):
        """Regula, scrisă încă o dată, pe un singur fir."""
        celula, n, ks = celule or ({}, 1, None)
        stoc = {p: sum(abs(x.poz) * M.F(x) for x in M.P.values() if x.poz * (1 if p == B else -1) > 0) for p in (B, S)}
        al = {B: {}, S: {}}
        for p, L in ordinea.items():
            tot = min(plafon - stoc[p], math.inf if brut is None else brut)
            luat = {}
            for pf in L:
                z = celula.get(pf)
                if celule is not None:
                    ale = sum(abs(M.P[q].poz) * M.F(M.P[q]) for q in celula if celula[q] == z and M.P[q].poz * (1 if p == B else -1) > 0)
                    loc = ks[z] * min(plafon / n - ale, tot, (math.inf if brut is None else brut) / n) - luat.get(z, 0.0)
                else:
                    loc = k * tot - luat.get(z, 0.0)
                x = M.P[pf]
                if loc < 10 and celule is None:
                    break
                if loc < 10 or M.k_de(pf, p) is None or not M.poate(x, p):
                    continue
                q = min(M.p["Q"], M.plafon_pe.get(pf, M.p["plafon"]) - abs(x.poz) * M.F(x), loc)
                if q >= 10:
                    al[p][pf] = q
                    luat[z] = luat.get(z, 0.0) + q
        return al
    for samanta in range(300):
        r = random.Random(samanta)
        n = r.randrange(1, 40)
        M = motor(n, r.choice((100.0, 1000.0)), 3000.0)
        pf = list(M.P)
        toate = {p: {q: r.choice((1.0, 2.0, None)) if r.random() < 0.2 else 1.0 for q in pf} for p in (B, S)}
        M.k_parte = toate
        for q in pf:
            if r.random() < 0.4:
                M.P[q].poz = r.choice((-1, 1)) * r.uniform(0.2, 32.0)
                M.ocupate[q] = M.P[q]
        ordinea = {p: r.sample(pf, r.randrange(0, n + 1)) for p in (B, S)}
        plafon, brut = r.choice((3000.0, PLAFON)), r.choice((None, 0.0, 700.0, 5000.0, 50000.0))
        k = r.choice((1.0, 1.0, 1.5, 2.0, 4.0))
        celule = None if r.random() < 0.5 else ({q: r.random() < 0.5 for q in pf}, 2, {True: k, False: r.choice((1.0, k))})      # jumătatea Bătrânului poate avea alt κ
        M.supra = k
        M.plafon_pe = {q: 2000.0 for q in pf if r.random() < 0.2}
        M.aloca(plafon, ordinea, brut, celule)
        a, b = M.alocat, dupa_regula(M, plafon, ordinea, brut, celule, k)
        assert all(list(a[p]) == list(b[p]) and all(egal(a[p][q], b[p][q], 1e-9) for q in a[p]) for p in (B, S)), (samanta, a, b)
        for p in (B, S):
            assert sum(a[p].values()) <= k * max(min(plafon - M.stoc_parte()[p], math.inf if brut is None else brut), 0.0) + 1e-6
    # κ egal cu 1 nu cere nimic nou: nici garanția contului, nici retrageri pe loc
    L = Plasa(20)
    chemate = []
    L.casa.garantia = lambda *a, **k: chemate.append(a)
    L.bursa.retrage = lambda *a: chemate.append(a)
    L.cade("PF_AUSD", 99.70)
    L.trece(2000)
    assert L.umpleri and not chemate and not L.erori


# ================= căderea =================
def caderea(k, q, ritm_ms, n=64, poarta=True, umbra=True, umple_poarta=False, latenta=250):
    """Registrele tuturor piețelor trec peste cumpărările noastre, una la fiecare `ritm_ms`; reperul nu s-a mișcat încă. Întoarce (lumea, ora la care stocul a ajuns la plafon, ce mai stătea atunci)."""
    L = Plasa(n, k, q, 3000.0 if q == 1000 else 4000.0, poarta=poarta, umbra=umbra)
    L.lat.baza = L.lat.ms = latenta
    L.trece(40000)
    if umple_poarta:                                         # chiar înainte, fluxul a mutat multe ordine: poarta e plină și mai așteaptă mesaje la rând
        for i in range(400):
            L.t += 1
            L.casa.poarta.pleaca(L.t)
            if L.u:
                L.u.poarta.pleaca(L.t)
    plin, ce = None, None
    for i, pf in enumerate(L.pf):
        L.cade(pf, 99.70)
        if plin is None and L.stoc() > PLAFON - 10:
            plin, ce = L.t, L.ordine(B)
            for o in list(L.bursa.viu.values()):             # pe loc: fiecare intrare a părții are anularea pe drum, iar nimic nu o urmează
                if o.parte == B and not o.inchide:
                    Q = L.bursa.pe_drum[o.loc]
                    assert Q[-1].fel == "anuleaza" and Q[-1].pleaca <= L.t and all(m.fel == "anuleaza" for m in Q if m.pleaca > L.t), (o.pf, [(m.fel, m.pleaca - L.t) for m in Q])
        L.trece(ritm_ms)
    return L, plin, ce


def test_caderea():
    """O cădere care trece prin toate piețele: stocul se oprește la plafon, plus ce se mai umple cât anulările sunt pe drum. Ordinele de vânzare rămân, iar ieșirile celor umplute pleacă."""
    for k, q, ritm in ((4, 1000.0, 10), (4, 1000.0, 40), (2, 2000.0, 10), (2, 1000.0, 100), (3, 1000.0, 1)):
        L, plin, ce = caderea(k, q, ritm)
        A = [x for x in L.umpleri if x[2] > 0]
        assert L.umpleri == L.umpleri_u, (k, q, ritm)         # contul pe hârtie, cu aceleași reguli, face exact la fel
        if ritm == 100:                                      # o cădere mai înceată decât anulările: ordinele pleacă dinaintea ei, iar stocul nici nu ajunge la plafon
            assert plin is None and 0.6 * PLAFON < L.stoc() < PLAFON, L.stoc()
            continue
        dupa = [x for x in A if x[1] > plin]
        assert all(x[1] <= plin + 250 for x in dupa) and {x[0] for x in dupa} <= set(ce)
        stoc = sum(x[3] for x in A)
        assert 0.99 * PLAFON < sum(x[3] for x in A if x[1] <= plin) <= PLAFON + q and egal(L.stoc(), stoc, 5e-3) and stoc <= PLAFON + q + sum(ce.values()), (k, q, ritm, stoc)
        if ritm >= 40:
            assert stoc <= PLAFON + (250 // ritm + 1) * q, (k, q, ritm, stoc)
        assert not L.ordine(B) and not L.ordine_u(B)
        L.vede()
        L.trece(20000)
        L.vede()
        L.trece(1000)
        assert len(L.umpleri) == len(A) and not L.ordine(B) and not L.ordine_u(B)      # cât stocul e la plafon, nu mai apare niciunul
        assert L.ordine(S, True).keys() == L.ordine_u(S, True).keys() == {x[0] for x in A}
        assert L.casa.poarta.maxim <= UNITATI_ASTEPTARE and L.casa.poarta_imediat.maxim <= UNITATI_IMEDIAT and L.u.poarta.maxim <= UNITATI_ASTEPTARE and not L.erori


def test_caderea_deodata():
    """Cazul cel mai rău: toate registrele trec peste noi în aceeași clipă. Se umplu toate ordinele care stăteau, κ × plafonul, și niciunul în plus."""
    for k, q in ((2, 2000.0), (4, 1000.0)):
        L, plin, _ce = caderea(k, q, 0)
        A = [x for x in L.umpleri if x[2] > 0]
        assert L.umpleri == L.umpleri_u and all(x[1] == plin for x in A) and egal(sum(x[3] for x in A), k * PLAFON, 0.03), sum(x[3] for x in A)
        L.trece(30000)
        L.vede()
        L.trece(1000)
        assert not L.ordine(B) and len(L.umpleri) == len(A) and not L.erori


def test_caderea_cu_poarta_plina():
    """Limita de mesaje e atinsă chiar când vine căderea: anulările pleacă totuși pe loc, din unitățile păstrate și din ale ordinelor imediate; o mutare care aștepta la rând nu pune ordinul la loc."""
    L, plin, _ce = caderea(3, 1000.0, 20, umbra=False, umple_poarta=True)
    A = [x for x in L.umpleri if x[2] > 0]
    assert all(x[1] <= plin + 250 for x in A) and L.casa.poarta.maxim <= UNITATI_ASTEPTARE and L.casa.poarta_imediat.maxim <= UNITATI_IMEDIAT and not L.erori
    # mutări hotărâte, dar neplecate: poarta e plină, iar prețul cobora
    L = Plasa(40, 3, 1000.0, umbra=True)
    L.trece(40000)
    for g in (L.casa.poarta, L.u.poarta):
        for t in range(L.t - 9000, L.t, 30):
            g.pleaca(t)
    for pf in L.pf:                                          # reperul scade cu 8 pb: ordinele stau prea aproape, deci se mută mai jos, când le vine rândul
        L.piete[pf].marcaj = 99.92
    L.vede()
    amanate = [m for Q in L.bursa.pe_drum.values() for m in Q if m.fel == "pune" and m.parte == B and not m.inchide and m.pleaca > L.t]
    assert len(amanate) >= 20, len(amanate)
    for pf in L.pf[:16]:
        L.cade(pf, 99.60)
    assert L.stoc() > PLAFON - 10
    for m in amanate:                                        # la piețele umplute, mutarea neplecată nu mai are ce muta: bursa o refuză
        assert m.fel == "anuleaza" and m.pleaca <= L.t and m.cant == 0.0 or m.pf in L.pf[:16] and m.rest <= 1e-9, (m.pf, m.fel, m.pleaca - L.t, m.rest)
    L.trece(260)
    assert not L.ordine(B) and not L.ordine_u(B) and not any(m.parte == B and not m.inchide and m.rest > 1e-9 for Q in L.bursa.pe_drum.values() for m in Q)
    L.trece(15000)
    assert not L.ordine(B) and not L.ordine_u(B) and L.casa.poarta.maxim <= UNITATI_ASTEPTARE and L.casa.poarta_imediat.maxim <= UNITATI_IMEDIAT and not L.erori
    for x in (L.j.motor.P.values(), L.u.motor.P.values()):   # fiecare mesaj și-a primit răspunsul
        assert all(not y.zbor[B] and y.cred[B] is None or y.poz < 0 for y in x)


def test_dupa_cadere():
    """Când pozițiile se închid, locul se întoarce: ordinele se pun din nou, tot κ × (plafonul − stocul)."""
    L, _plin, _ce = caderea(3, 1000.0, 20)
    inchise = [pf for pf, x in L.j.motor.P.items() if x.poz > 0]
    for pf in L.pf:
        L.piete[pf].marcaj = 99.70
    L.vede()
    L.trece(16000)
    L.vede()
    L.trece(1000)
    for pf in inchise[: len(inchise) // 2]:                  # piața urcă înapoi peste ieșiri
        L.cade(pf, 100.60)
    L.trece(1500)
    L.vede()
    L.trece(16000)
    L.vede()
    L.trece(1500)
    o, stoc = L.ordine(B), L.stoc()
    assert 0 < stoc < PLAFON - 3000 and abs(sum(o.values()) - 3 * (PLAFON - stoc)) <= 0.03 * 3 * PLAFON, (sum(o.values()), stoc)
    assert not L.erori


def test_loc_pentru_ceilalti():
    """Ce deschid ceilalți jucători ia din loc: la suprascriere, ordinele plasei se strâng în cel mult o secundă, și pe piețele care tac."""
    L = Plasa(40, 2, jucatori=(Proba,))
    L.trece(3000)
    assert abs(sum(L.ordine(B).values()) - 30000) < 600
    L.cont.umplere("proba", "PF_AUSD", 1, 100.0, 420.0, L.t, 0, 5e-4, None)      # 42.000 din cele 50.000 USD ale contului întreg
    L.trece(1300)                                            # nicio piață nu a mai mișcat
    liber = L.casa.brut_liber()
    assert egal(liber, 8000, 0.02) and all(abs(sum(L.ordine(p).values()) - 2 * liber) <= 1100 for p in (B, S)), (liber, sum(L.ordine(B).values()))


# ================= garanția =================
def test_garantia():
    """max(|poziția + cumpărările|, |poziția − vânzările|) × rata contractului; un ordin ia cât mai încape până la limită, iar sub minim, nimic."""
    trepte = lambda pf, usd: 0.5 if usd >= 25000 else (0.2 if pf < "c" else 0.1)
    for samanta in range(400):
        r = random.Random(samanta)
        G, X = Garantia(r.uniform(500, 9000), trepte), {}
        cere = lambda: sum((e := max(abs(p + b), abs(p - s))) * trepte(pf, e) for pf, (p, b, s) in X.items())
        for pf in r.sample("abcdef", r.randrange(0, 6)):
            X[pf] = [r.uniform(-9000, 9000), r.choice((0.0, r.uniform(0, 4000))), r.choice((0.0, r.uniform(0, 4000)))]
            G.pune(pf, X[pf][0] / 2, X[pf][1])
            G.pune(pf, X[pf][0] / 2, 0.0, X[pf][2])
        assert egal(G.tot, cere(), 1e-7)
        for _ in range(12):
            pf, parte, usd, minim = r.choice("abcdef"), r.choice((B, S)), r.uniform(10, 30000 if r.random() < 0.2 else 2000), r.choice((10.0, 500.0))
            x, inainte = X.setdefault(pf, [0.0, 0.0, 0.0]), cere()
            q = G.ia(pf, parte, usd, minim)
            assert q == 0 or minim <= q <= usd or q == usd
            x[1 if parte == B else 2] += usd
            incape = cere() <= G.limita + 1e-9
            x[1 if parte == B else 2] += q - usd
            assert egal(G.tot, cere(), 1e-7), samanta
            assert (q == usd) == incape or abs(cere() - G.limita) < 1e-6, (samanta, q, usd, cere(), G.limita)
            assert q == 0 or cere() <= max(G.limita, inainte) + 1e-6, (samanta, q, cere(), G.limita, inainte)
    G = Garantia(100.0, lambda pf, usd: 0.1)
    assert G.ia("a", B, 900.0, 10.0) == 900.0 and G.ia("a", S, 900.0, 10.0) == 900.0 and egal(G.tot, 90.0)      # cealaltă parte a aceleiași piețe nu cere nimic în plus
    M = motor(20)                                            # locurile se dau pe rând de pe amândouă părțile: nici una nu ia tot
    M.k_parte, pf = {p: dict.fromkeys(M.P, 1.0) for p in (B, S)}, list(M.P)
    M.supra = 2.0
    M.aloca(PLAFON, {B: pf[:10], S: pf[10:]}, None, None, Garantia(900.0, lambda pf, usd: 0.1))
    assert [[q for q, u in M.alocat[p].items() if u] for p in (B, S)] == [pf[:5], pf[10:14]]
    assert G.ia("b", S, 500.0, 200.0) == 0.0 and egal(G.ia("b", S, 500.0, 50.0), 100.0) and egal(G.tot, 100.0) and G.ia("c", B, 50.0, 10.0) == 0.0


def test_garantia_contului():
    """Ordinele plasei nu duc garanția contului, cu tot cu pozițiile și ordinele celorlalți, peste 80% din el: se iau pe rând de pe amândouă părțile, cele mai bune întâi. La κ = 1 nu se schimbă nimic."""
    def lume(k, usd, cate=3, rata=None):
        L = Plasa(40, k, jucatori=(Proba,))
        for pf in L.pf[-cate:] if usd else ():
            L.cont.umplere("proba", pf, 1, 100.0, usd / 100, L.t, 0, 0.0, None)
        L.trece(2500)
        L.vede()
        L.trece(17000)
        L.vede()
        L.trece(1000)
        L.cont.reface_marja()
        return L
    L = lume(2, 0)
    assert egal(L.cont.im_total, 3000, 0.02) and egal(L.cont.garantia_rea(), 6000, 0.02)      # 30 de piețe × 1.000 USD × 10%; cazul rău: amândouă părțile
    L = lume(2, 14000)                                       # „proba” ține 42.000 USD: 4.200 din 8.000
    liber = min(2 * L.casa.brut_liber(), 30000)
    assert L.cont.im_total <= GARANTIE_MAX * L.cont.valoare and egal(sum(L.ordine(B).values()), liber, 0.1)
    L = Plasa(40, 4, jucatori=(Proba,))
    L.casa.brut_liber = lambda: 50000.0                      # ca să hotărască numai garanția
    for pf in L.pf[-3:]:
        L.cont.umplere("proba", pf, 1, 100.0, 220.0, L.t, 0, 0.0, None)      # 66.000 USD la 10%: 6.600
    for _ in range(4):
        L.trece(16000)
        L.vede()
        if _ == 1:
            L.bursa.asteapta(L.t, ("proba", "PF_BUSD", B), "proba", "PF_BUSD", B, 9900, 50.0)      # și un ordin al ei, de 5.000 USD
    L.trece(1000)
    L.cont.reface_marja()
    im, rea, o = L.cont.im_total, L.cont.garantia_rea(), {p: L.ordine(p) for p in (B, S)}
    assert 0.79 * L.cont.valoare < im <= 0.801 * L.cont.valoare and rea > im, (im, rea, L.cont.valoare)
    assert set(o[S]) == set(o[B]) | set(L.pf[-3:]) and set(o[B]) == set(L.pf[:9]), (list(o[B]), list(o[S]))      # pe piețele unde „proba” e LONG, o vânzare nu cere nimic în plus
    G = L.casa.garantia("plasa")                             # fără ordinele de intrare ale plasei: numai „proba”
    assert egal(G.tot, 6600 + 500, 1e-3) and G.limita == GARANTIE_MAX * L.cont.valoare
    # la κ = 1 limita aceasta nu există: aceleași 15 ordine
    M = Plasa(40, 1, jucatori=(Proba,))
    M.casa.brut_liber = lambda: 50000.0
    for pf in M.pf[-3:]:
        M.cont.umplere("proba", pf, 1, 100.0, 220.0, M.t, 0, 0.0, None)
    M.trece(3000)
    assert len(M.ordine(B)) == 15 == len(M.ordine(S))
    # pozițiile plasei și ieșirile lor: din garanție se scad numai când se cere partea celorlalți
    L = Plasa(12, 2, jucatori=(Proba,))
    L.trece(1000)
    L.cade("PF_AUSD", 99.70)
    L.trece(1000)
    assert L.ordine(S, True) and egal(L.casa.garantia("plasa").tot, 1000 * 0.1, 0.01) and abs(L.casa.garantia("plasa", pozitii=False).tot) < 1e-6
    assert not L.erori


def test_mesaje_pe_viu():
    """Zece minute cu 60 de ordine pe parte, pe piețe care se mișcă toate: limita bursei e ținută, iar un ordin rămas prea aproape de piață e mutat sau retras în mai puțin de o secundă."""
    r = random.Random(5)
    L = Plasa(60, 4, umbra=False)
    x = dict.fromkeys(L.pf, 0.0)
    for s in range(600):
        comun = r.gauss(0, 1.5) * (6 if 200 < s < 260 else 1)
        for pf in L.pf:
            x[pf] += comun * 0.7 + r.gauss(0, 1.0)
            p = L.piete[pf]
            p.marcaj = 100 * math.exp(x[pf] * 1e-4)
            m = round(p.marcaj * 100)
            pune(p, {m - 5 - i: 50.0 for i in range(30)}, {m + 5 + i: 50.0 for i in range(30)})
            L.casa.spune(L.t, pf, "marcaj")
            L.casa.carte(pf, L.t)
            L.trece(r.choice((16, 17)))
    g = L.casa.poarta
    assert g.maxim <= UNITATI_ASTEPTARE and L.casa.poarta_imediat.maxim <= UNITATI_IMEDIAT and L.bursa.n["muta"] > 1000, L.bursa.n
    assert g.intarziere_max <= 5000, g.intarziere_max
    assert L.stoc(B) <= 2 * PLAFON and L.stoc(S) <= 2 * PLAFON and not L.erori
    return f"{L.bursa.n['muta']} mutări, cel mult {g.maxim} de unități la 10 secunde, cea mai lungă așteptare {g.intarziere_max} ms"


# ================= fișierul de hotărâre =================
def test_hotararea():
    """`supra` și `supra_umbra`, pe conducători: κ, ordinul și plafonul pe piață; ce lipsește e ca azi, iar ce nu se înțelege lasă hotărârea dinainte."""
    assert supra({}) == AZI == {"k": 1.0, "ordin": 1000, "piata": 3000} and supra({"k": 2}) == {"k": 2.0, "ordin": 1000, "piata": 3000} and supra(DOI) == DOI and supra({"k": 2.5, "ordin": 1500.0, "piata": 1500}) == {"k": 2.5, "ordin": 1500, "piata": 1500}
    for x in (1, "2", None, [2], {"k": 0.5}, {"k": 5}, {"k": "2"}, {"k": True}, {"k": None}, {"k": float("nan")}, {"ordin": 500}, {"ordin": 2500}, {"piata": 900}, {"piata": 5000}, {"ordin": 2000, "piata": 1500}, {"k": 2, "plafon": 2000}):
        try:
            supra(x)
        except ValueError:
            continue
        raise AssertionError(x)
    h = hotararea({})
    assert h["supra"] == h["supra_umbra"] == {}
    h = hotararea({"supra": {"batranul": DOI, "vera-1": UNU, "ada-1": {"k": 1}}, "supra_umbra": {"batranul": [DOI, {"k": 2}, DOI, {"k": 1}, {"k": 3}, {"k": 4}], "vera-1": UNU, "ada-1": []}})
    assert h["supra"] == {"batranul": DOI, "vera-1": UNU} and h["supra_umbra"] == {"batranul": [DOI, supra({"k": 2}), supra({"k": 3})], "vera-1": [UNU]}, h
    assert hotararea(json.loads(json.dumps(h))) == h         # așa se întoarce din stare
    for x in ({"supra": 2}, {"supra": UNU}, {"supra": {"vera-1": 2}}, {"supra": {"Vera 1": UNU}}, {"supra_umbra": ["2x2000"]}, {"supra_umbra": {"vera-1": [2]}}):
        try:
            hotararea(x)
        except ValueError:
            continue
        raise AssertionError(x)
    m = {"usd_pe_ordin": 500, "usd_pe_piata": 1500, "usd_pe_parte": 7500, "x": 1}
    assert marimea(m, AZI) is m and marimea(m, DOI) == {**m, "usd_pe_ordin": 1000, "usd_pe_piata": 2000} and marimea(m, UNU) == {**m, "usd_pe_ordin": 500, "usd_pe_piata": 1000}
    assert varianta(UNU) == "2x1000x2000" and varianta(supra({"k": 1.5})) == "1.5x1000x3000" and conducere.din_nume("sd1.5x1000x3000") == supra({"k": 1.5}) and conducere.din_nume("d") is conducere.din_nume("r") is None
    d = dosar()
    P, C = R.lume(d, 4)
    R.merge(P, C, 2)
    j, k = P.casa.jucatori["plasa"], P.casa
    m3 = P.marimi_plasa[3]
    assert j.motor.supra == 1 and j.marime is m3 and k.poarta.liber == Poarta(UNITATI_ASTEPTARE).liber and P.prudent.jucatori["plasa"].motor.supra == 1
    R.hotaraste(P, C, supra={"vera-1": UNU}, motiv="numai a Verei")      # conduce Bătrânul: a lui nu s-a schimbat
    assert j.motor.supra == 1 and j.marime is m3
    R.hotaraste(P, C, supra={"batranul": DOI}, motiv="probă")
    assert j.motor.supra == 2 and j.marime["usd_pe_ordin"] == 2 * m3["usd_pe_ordin"] == j.motor.p["Q"] and j.motor.p["plafon"] == 4000 and j.plafon_parte == m3["usd_pe_parte"] and k.poarta.liber == LIBER_SUPRA
    p = P.prudent.jucatori["plasa"]                          # varianta prudentă rămâne cum era
    assert p.motor.supra == 1 and p.marime == P.marimi_plasa["prudent"] and P.prudent.poarta.liber != LIBER_SUPRA
    assert "suprascriere la Bătrânul: 2×, ordine de 2.000 USD, cel mult 4.000 pe piață" in R.evenimente(P, "hotarare")[-1] and P.conducerea.hot["mod"] == "oprit" and not P.conducerea.umbre
    P.comenzi["indrazneala"] = 1                             # la o treaptă mai mică, în aceeași proporție
    P._aplica_comenzi(C.t)
    m1 = P.marimi_plasa[1]
    assert j.motor.supra == 2 and j.marime["usd_pe_ordin"] == 2 * m1["usd_pe_ordin"] and egal(j.marime["usd_pe_piata"], m1["usd_pe_piata"] * 4 / 3) and j.marime["usd_pe_parte"] == m1["usd_pe_parte"]
    P.comenzi["indrazneala"] = 3
    P._aplica_comenzi(C.t)
    R.hotaraste(P, C, supra={"batranul": {"k": 7}})          # nu se înțelege: rămâne cea dinainte
    assert j.motor.supra == 2 and P.conducerea.hot["supra"] == {"batranul": DOI} and "supra" in list(P.erori)[-1]
    P.scrie(C.t)
    P.reg.inchide()
    P2, C2 = R.lume(d, 4, C.t + 60000)                       # repornire: se reia din stare, înainte ca fișierul să fie citit din nou
    j2 = P2.casa.jucatori["plasa"]
    assert j2.motor.supra == 2 and j2.motor.p["Q"] == 2000 and j2.motor.p["plafon"] == 4000 and P2.casa.poarta.liber == LIBER_SUPRA
    P2.conducerea.fisier.unlink()                            # fișierul dispare: totul ca înainte
    R.merge(P2, C2, 1)
    for _ in range(conducere.LIPSURI):
        P2.conducerea.citeste(C2.t)
    assert j2.motor.supra == 1 and j2.marime is P2.marimi_plasa[3] and P2.casa.poarta.liber == Poarta(UNITATI_ASTEPTARE).liber
    P2.reg.inchide()


def trec(P, C, secunde, minute=True):
    """Trec secundele cu piața vie: marcaj și registru noi pe fiecare piață."""
    for _ in range(secunde):
        C.t += 1000
        P.inainte(C.t)
        for p in P.piete.values():
            p.t_marcaj = p.carte.ts = C.t
            P.reper(p, C.t, "marcaj")
            P.carte(p, C.t)
        P.secunda(C.t)
        if minute and C.t % MIN == 0:
            P.minut(C.t)


def stau(P, parte=B):
    """Câți USD de ordine de intrare ale plasei stau la bursă."""
    return sum(o.rest * o.P * P.piete[o.pf].pas for o in P.casa.bursa.stau() if o.parte == parte and not o.inchide and o.jucator == "plasa")


def test_al_cui_e_ordinul():
    """Fiecare conducător cu κ, ordinul și plafonul lui: trec odată cu el, și când paza îl aduce înapoi pe Bătrânul; o suprascriere mai mică retrage pe loc ordinele în plus."""
    with R.Fabrica() as F:
        P, C = R.lume_cu_vera(dosar(), F, 40, ids=("vera-1",))
        m, pl, K = P.casa.jucatori["plasa"].motor, P.casa.jucatori["plasa"], P.conducerea
        tr = {"supra": {"batranul": {"k": 3}, "vera-1": UNU}}
        R.hotaraste(P, C, **tr, conducator="batranul", motiv="a")
        trec(P, C, 40)
        assert m.supra == 3 and m.p["Q"] == 1000 and m.p["plafon"] == 3000 and 39000 < stau(P) < 40100, stau(P)      # 40 de piețe × 1.000 USD, sub 3 × 15.000
        R.hotaraste(P, C, **tr, conducator="vera-1", motiv="b")
        assert P.conduce["creier"] == "vera-1" and m.supra == 2 and m.p["plafon"] == 2000 and pl.marime["usd_pe_piata"] == 2000
        P.inainte(C.t + 300)
        assert stau(P) < 30100, stau(P)                      # ce e în plus a plecat pe loc
        trec(P, C, 40)
        assert 28500 < stau(P) < 30100 and P.batran.motor.supra == 1 and P.inv.creiere["vera-1"].umbra.motor.p["plafon"] == 3000, stau(P)
        pf = pl.ordinea[B][0]
        assert egal(m.tinta(m.P[pf], B, C.t)[1] * m.F(m.P[pf]), 1000, 0.01)
        m.P[pf].poz = 1500 / m.F(m.P[pf])                    # mai încap 500 din cele 2.000 pe piață
        pl.aloca()
        assert egal(m.alocat[B][pf], 500, 1e-6)
        m.P[pf].poz = 0.0
        K.preluat["azi"] = -450.0                            # paza: Bătrânul se întoarce, cu cifrele lui
        trec(P, C, 60)
        assert P.conduce["creier"] is None and K.hotarat_de == "paza" and m.supra == 3 and m.p["plafon"] == 3000 and not P.erori, list(P.erori)
        R.hotaraste(P, C, conducator="batranul", motiv="c")  # fără suprascriere: pe loc, ca azi
        P.inainte(C.t + 300)
        assert m.supra == 1 and 14000 < stau(P) < 15100 and P.casa.poarta.liber != LIBER_SUPRA, stau(P)
        P.reg.inchide()


def test_pe_jumatati():
    """Pe jumătate din piețe, fiecare jumătate cu ale ei: κ, ordinul și plafonul Verei pe piețele ei, ale Bătrânului pe ale lui, fiecare în jumătatea ei de plafon."""
    with R.Fabrica() as F:
        P, C = R.lume_cu_vera(dosar(), F, 60, ids=("vera-1",))
        m, pl, K = P.casa.jucatori["plasa"].motor, P.casa.jucatori["plasa"], P.conducerea
        for sv, sb, qv, qb in ((UNU, DOI, 1000, 2000), (AZI, DOI, 1000, 2000), (UNU, AZI, 1000, 1000)):
            R.hotaraste(P, C, supra={"batranul": sb, "vera-1": sv}, conducator="vera-1", pe="jumatate", motiv=f"{sv}{sb}")
            R.merge(P, C, 2)
            assert K.pe_jumatate and m.supra == max(sv["k"], sb["k"]) == 2 and P.casa.poarta.liber == LIBER_SUPRA
            pl.aloca()
            celula = pl.celule[0]
            ale = {c: {q: u for q, u in m.alocat[B].items() if K.eticheta(q, C.t)[0] == c} for c in ("vera-1", BATRANUL)}
            for c, x, q0 in (("vera-1", sv, qv), (BATRANUL, sb, qb)):
                n = sum(K.eticheta(q, C.t)[0] == c for q in P.piete)
                vrea = min(x["k"] * PLAFON / 2, n * q0)
                assert egal(sum(ale[c].values()), vrea, 1e-6) and max(ale[c].values()) <= q0 + 1e-9, (c, x, n, sum(ale[c].values()), vrea)
            assert len(set(celula.values())) == 2
            a, b = next(iter(ale["vera-1"])), next(iter(ale[BATRANUL]))
            for q, x in ((a, sv), (b, sb)):                  # plafonul pe piață, și cum se depărtează ordinul când ținem deja ceva
                m.P[q].poz = (x["piata"] - 300) / m.F(m.P[q])
                m.ocupate[q] = m.P[q]
            pl.aloca()
            assert egal(m.alocat[B][b], 300, 1e-6) and egal(m.alocat[B].get(a, 300.0), 300, 1e-6) and m.plafon_pe.get(b, m.p["plafon"]) == sb["piata"] and m.plafon_pe.get(a, m.p["plafon"]) == sv["piata"]
            for q in (a, b):
                m.P[q].poz = 0.0
        R.hotaraste(P, C, supra={"batranul": DOI, "vera-1": UNU}, conducator="vera-1", pe="tot", motiv="iar peste tot")
        assert m.plafon_pe == {} and pl.celule is None and m.p["plafon"] == 2000 and not P.erori, list(P.erori)
        P.reg.inchide()


# ================= conturile pe hârtie =================
def test_pe_hartie():
    """`supra_umbra`: pentru fiecare variantă, un cont lângă conducătorul ei și, cât rețeta merge, încă unul cu ieșirea mai departe; martorul e cel fără suprascriere."""
    with R.Fabrica() as F:
        d = dosar()
        P, C = R.lume_cu_vera(d, F, 24)
        K = P.conducerea
        R.hotaraste(P, C, mod="oprit", supra_umbra={"batranul": [DOI, {"k": 3}], "vera-1": UNU, "nimeni-1": UNU})
        assert list(K.umbre) == ["s2x2000x4000:batranul", "s3x1000x3000:batranul", "s2x1000x2000:vera-1"]
        assert [K.martorul(n) for n in K.umbre] == ["batranul", "batranul", "c:vera-1"] and all(u.motor.reteta is None for u in K.umbre.values())
        R.hotaraste(P, C, mod="umbra", supra_umbra={"batranul": DOI, "vera-1": UNU, "ada-1": UNU})
        assert list(K.umbre) == ["s2x2000x4000:batranul", "s2x1000x2000:vera-1", "r:batranul", "d:batranul", "sd2x2000x4000:batranul", "r:vera-1", "d:vera-1", "sd2x1000x2000:vera-1", "s2x1000x2000:ada-1"], list(K.umbre)
        assert K.martorul("sd2x2000x4000:batranul") == "d:batranul" and K.martorul("sd2x1000x2000:vera-1") == "d:vera-1" and all(K._umbra(K.martorul(n)) is not None for n in K.umbre)
        for n, u in K.umbre.items():
            f, b = n.split(":")
            x = {"batranul": DOI}.get(b, UNU) if f[0] == "s" else AZI
            assert u.nume == n and u.motor.supra == x["k"] and u.motor.p["Q"] == x["ordin"] and u.motor.p["plafon"] == x["piata"] and u.plafon_parte == PLAFON
            assert (u.poarta is not None) == (u.poarta_imediat is not None) == (u.garantie_usd is not None) == (f[0] == "s") and (u.motor.reteta is None) == (f[0] == "s" and f[1] != "d")
            assert f[0] != "s" or (u.poarta.limita, u.poarta.liber) == (UNITATI_ASTEPTARE, LIBER_SUPRA) and egal(u.garantie_usd, GARANTIE_MAX * P.casa.cont.valoare)
        assert K.umbre["s2x2000x4000:batranul"].titlu == "Suprascriere 2×, ordine de 2.000 USD, cel mult 4.000 pe piață, peste Bătrânul"
        assert K.umbre["sd2x1000x2000:vera-1"].titlu == "Suprascriere 2×, ordine de 1.000 USD, cel mult 2.000 pe piață, cu ieșirea mai departe, peste Vera"
        assert K.felul("s1.5x1000x3000") == "Suprascriere 1,5×, ordine de 1.000 USD, cel mult 3.000 pe piață"
        assert set(K.umbre.values()) <= set(P.umbre) and all(u.bursa[pf] in P.umbre_pf[pf] for u in K.umbre.values() for pf in P.piete)
        trec(P, C, 130)
        pun = lambda n: sum(b.viu[B][1] * b.viu[B][0] * b.pas for b in K._umbra(n).bursa.values() if b.viu[B] and not b.viu[B][3])
        a = {n: pun(n) for n in ("batranul", "s2x2000x4000:batranul", "sd2x2000x4000:batranul", "c:vera-1", "s2x1000x2000:vera-1", "d:vera-1")}
        assert egal(a["batranul"], 15000, 0.02) and egal(a["s2x2000x4000:batranul"], 30000, 0.02) and egal(a["sd2x2000x4000:batranul"], 30000, 0.02), a
        assert egal(a["c:vera-1"], 15000, 0.02) and egal(a["d:vera-1"], 15000, 0.02) and egal(a["s2x1000x2000:vera-1"], 24000, 0.03), a      # 24 de piețe × 1.000 USD
        # o piață cade peste ordine: fiecare cont pe hârtie se umple și scrie sub numele lui
        pf = next(iter(P.piete))
        p = P.piete[pf]
        m = round(p.marcaj / p.pas)
        pune(p, {m - 60 - i: 90.0 for i in range(30)}, {m - 50 + i: 90.0 for i in range(30)})
        P.carte(p, C.t)
        n = {u.nume: u.nr for u in P.umbre}
        assert n["batranul"] == n["s2x2000x4000:batranul"] == n["sd2x2000x4000:batranul"] == 1, n
        assert egal(K.umbre["s2x2000x4000:batranul"].poz(pf), 2 * P.batran.poz(pf), 0.01)
        trec(P, C, 5)
        P.scrie(C.t)
        stoc = {r[0] for r in P.reg.c.execute("SELECT DISTINCT cont FROM stoc")}
        assert {"s2x2000x4000:batranul", "sd2x2000x4000:batranul", "batranul"} <= stoc
        e = {x["id"]: x for x in ecranul(P, C.t)["reteta"]["perechi"]}
        assert set(e) == set(K.umbre) and e["s2x2000x4000:batranul"]["azi_cu"] != 0 and not P.erori, list(P.erori)
        poz = K.umbre["s2x2000x4000:batranul"].poz(pf)
        P.reg.inchide()
        # repornire: aceleași conturi, cu pozițiile lor
        P, C = R.lume(d, 24, C.t + 2000)
        K = P.conducerea
        u = K.umbre["s2x2000x4000:batranul"]
        assert egal(u.poz(pf), poz) and u.motor.supra == 2 and P.casa.jucatori["plasa"].motor.supra == 1
        # nu se mai cer: dispar, iar dacă se întorc, o iau de la zero
        R.hotaraste(P, C, mod="umbra")
        assert not any(n[0] == "s" for n in K.umbre) and K.umbre
        R.hotaraste(P, C, mod="umbra", supra_umbra={"batranul": [DOI]})
        assert K.umbre["s2x2000x4000:batranul"].poz(pf) == 0 and not P.erori, list(P.erori)
        P.reg.inchide()


def test_perechile_zilei():
    """La sfârșitul zilei fiecare cont pe hârtie se compară cu martorul lui: suprascrierea cu ieșirea mai departe față de aceeași ieșire, iar aceea, față de creier, nu față de Bătrânul."""
    with R.Fabrica() as F:
        P, C = R.lume_cu_vera(dosar(), F, 6, ids=("vera-1",))
        K = P.conducerea
        R.hotaraste(P, C, mod="umbra", supra_umbra={"batranul": DOI, "vera-1": UNU})
        K.intregi = {*K.umbre, "c:vera-1"}
        K.minute = [100, 100]
        umbre = {n: (float(i), i) for i, n in enumerate(("batranul", "c:vera-1", *K.umbre))}
        K.zi_noua("2026-12-28", umbre, 1.0)
        P.reg.scrie()
        o = {r[0]: r[1:] for r in P.reg.c.execute("SELECT pereche, cu, fara, umpleri_cu, umpleri_fara FROM reteta_perechi WHERE intreaga=1")}
        d, u = varianta(DOI), varianta(UNU)
        L = {"r:batranul": "batranul", "d:batranul": "batranul", f"s{d}:batranul": "batranul", f"sd{d}:batranul": "d:batranul", "r:vera-1": "c:vera-1", "d:vera-1": "c:vera-1", f"s{u}:vera-1": "c:vera-1", f"sd{u}:vera-1": "d:vera-1",
             "c:vera-1": "batranul"}
        assert o == {a: (umbre[a][0], umbre[b][0], umbre[a][1], umbre[b][1]) for a, b in L.items()}, o
        P.reg.inchide()


def test_garantia_pe_hartie():
    """Contul pe hârtie are voie cât ar avea plasa în contul adevărat: 80% din el, minus ce iau ceilalți jucători."""
    L = Plasa(40, 4, umbra=True, garantie=2000.0)
    L.trece(20000)
    L.vede()
    L.trece(1000)
    o = {p: L.ordine_u(p) for p in (B, S)}
    assert set(o[B]) == set(o[S]) and len(o[B]) == 20 and egal(sum(o[B].values()), 20000, 0.02), (len(o[B]), sum(o[B].values()))      # 20 de piețe × 1.000 USD × 10%
    assert len(L.ordine(B)) == 40                            # contul: numai până la 80% din 10.000
    P, C = R.lume(dosar(), 4)
    P.casa.adauga(Proba(P.piete, ".", {}))
    R.merge(P, C, 1)
    R.hotaraste(P, C, supra_umbra={"batranul": UNU})
    u = P.conducerea.umbre["s2x1000x2000:batranul"]
    assert egal(u.garantie_usd, 8000, 1e-3)
    pf = list(P.piete)[1]
    rata = P.piete[pf].marja(20000.0)[0]
    P.casa.cont.umplere("proba", pf, 1, P.piete[pf].marcaj, 20000 / P.piete[pf].marcaj, C.t, 0, 0.0, None)
    P.casa.cont.umplere("plasa", pf, 1, P.piete[pf].marcaj, 2000 / P.piete[pf].marcaj, C.t, 0, 0.0, None)      # ce ține plasa contului nu se scade: contul pe hârtie e plasa însăși
    R.merge(P, C, 1)
    assert egal(u.garantie_usd, 0.8 * P.casa.cont.valoare - rata * 20000, 1e-3) and not P.erori, (u.garantie_usd, rata, list(P.erori))
    P.reg.inchide()


# ================= ecranul =================
def test_ecranul():
    """Câmpurile noi: marja la cazul rău și limita ei, stocul și ordinele pe părți, suprascrierea și conturile pe hârtie. Textul de la κ = 1 e cel dinainte."""
    P, C = R.lume(dosar(), 24)
    R.merge(P, C, 2)
    trec(P, C, 20)
    e = ecranul(P, C.t)
    j, c = next(x for x in e["jucatori"] if x["id"] == "plasa"), e["cont"]
    assert j["supra"] == 1 and "și 15.000 USD pe o parte." in j["text"] and "retrage" not in j["text"] and egal(j["ordine_long_usd"], 15000, 0.02) and egal(j["ordine_short_usd"], 15000, 0.02) and j["stoc_long_usd"] == j["stoc_short_usd"] == 0
    assert c["marja_limita_pct"] == 80 and c["marja_rea_pct"] >= c["marja_pct"] > 0 and e["reteta"]["supra"] == e["reteta"]["supra_umbra"] == {} and e["indrazneala"]["usd_pe_ordin"] == j["usd_pe_ordin"] == 1000 and "fără suprascriere" not in json.dumps(e, ensure_ascii=False)
    P.reg.inchide()
    P, C = R.lume(dosar(), 24)
    R.hotaraste(P, C, supra={"batranul": DOI}, supra_umbra={"batranul": {"k": 3}})
    R.merge(P, C, 2)
    trec(P, C, 20)
    R.umple(P, C, next(iter(P.piete)), 1, 900.0)
    e = ecranul(P, C.t)
    j, c = next(x for x in e["jucatori"] if x["id"] == "plasa"), e["cont"]
    assert j["supra"] == 2 and "2 ori cât mai încape până la 15.000 USD" in j["text"] and egal(j["stoc_long_usd"], 900, 0.01) and 26000 < j["ordine_long_usd"] < 30600, j
    assert c["marja_pct"] <= 80 and c["marja_rea_pct"] > 1.5 * c["marja_pct"], c
    assert e["indrazneala"]["usd_pe_ordin"] == j["usd_pe_ordin"] == 2000 and e["indrazneala"]["usd_pe_piata"] == 4000 and "ordinele plasei sunt de 2.000 USD" in json.dumps(e, ensure_ascii=False) and "socotit fără suprascriere" in json.dumps(e, ensure_ascii=False)
    assert e["reteta"]["supra"] == {"batranul": DOI} and [x["id"] for x in e["reteta"]["perechi"]] == ["s3x1000x3000:batranul"] and not P.erori, list(P.erori)
    P.reg.inchide()


def main():
    t0, n = time.time(), 0
    for nume, f in list(globals().items()):
        if nume.startswith("test_") and callable(f) and (len(sys.argv) < 2 or any(a in nume for a in sys.argv[1:])):
            t = time.time()
            r = f()
            n += 1
            print(f"  {nume}: {time.time() - t:.1f} s{f' ({r})' if r else ''}", flush=True)
    print(f"test_curajos_supra: {n} teste trec ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
