"""Rețeta straturilor la plasa mare (pariuai/curajos/reteta.py), cine conduce plasa și jumătățile (conducere.py), paza „fără LONG” (paza.py): fără părere totul e ca înainte, bit cu bit; împărțirea nu
depinde de repornire; miezul nopții; nicio poziție peste 24 de ore; plafoanele rămân; întoarcerea singură la Bătrânul; conturile pe hârtie. Fără rețea.
Rulare: python tests/test_curajos_reteta.py [bucăți din numele testelor]"""
import json
import math
import os
import sys
import time
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
import numpy as np  # noqa: E402
import test_curajos as T  # noqa: E402 — lumea mică a contului: piețe false, fluxul înregistrat, fabrica de creiere falsă
from flux_curajos import CeasFals, Flux, reia  # noqa: E402
from test_curajos import B, S, T0, dosar, egal, gazda, motor, proces_mic  # noqa: E402

from pariuai.curajos import conducere, ecran, reteta  # noqa: E402
from pariuai.curajos.brate import BRATE  # noqa: E402
from pariuai.curajos.conducere import BATRANUL, hotararea, t_perechi  # noqa: E402
from pariuai.curajos.parcurs import zi_ro  # noqa: E402
from pariuai.curajos.reteta import Iesirea, Parerea, cu_parte, la_sorti  # noqa: E402

MIN, ORA, ZI = 60000, 3600000, 86400000


# ================= unelte =================
def scrie_parerea(d, t_ms, mu: dict, ok=None, versiune=1):
    """`date/straturi/parere.npz`, în forma scrisă de procesul straturilor."""
    f = d / "straturi" / "parere.npz"
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "wb") as h:
        np.savez_compressed(h, versiune=versiune, t=int(t_ms // 1000), scris_la=t_ms / 1000, model=np.array("abc123"), piete=np.array(list(mu)), mu=np.array(list(mu.values()), "f4"),
                            ok=np.array([1] * len(mu) if ok is None else ok, "u1"))
    _nou(f)
    return f


_ora = [10**9]


def _nou(f):
    """Un fișier rescris în aceeași clipă trebuie să pară schimbat, oricât de rar bate ceasul fișierelor."""
    _ora[0] += 10**9
    os.utime(f, ns=(_ora[0], _ora[0]))


def hotaraste(P, C, **h):
    """Scrie fișierul coordonatorului și lasă contul să-l citească."""
    P.conducerea.fisier.write_text(json.dumps(h, ensure_ascii=False), encoding="utf-8")
    _nou(P.conducerea.fisier)
    P.conducerea.citeste(C.t)


def spune(P, C, mu: dict):
    """Părerea straturilor, pusă de mână."""
    P.conducerea.parerea.citeste = lambda t: None
    P.conducerea.parerea.acum, P.conducerea.parerea.t = dict(mu), C.t // 1000


def lume(d, n=4, ora=T0, **k):
    """Procesul pe piețe false, cu Bătrânul care alege k = 1 pe toate, în ordinea numelor."""
    P, C = proces_mic(d, n, ora, **k)
    brat = lambda k: {"net": [(10.0 if k == 1.0 else -10.0) + i % 3 for i in range(14)], "umpleri": [10] * 14, "intrari": 140, "pe_plus": 90}
    P.sam = {**P.sam, "zile": [f"2026-12-{i:02d}" for i in range(10, 24)], "piete": {pf: {f"{k:g}": brat(k) for k in BRATE} for pf in P.piete}}
    P.casa.miscarea_orei = lambda: P.agitat                  # cât s-a mișcat Bitcoin în ultima oră, în mâna testului
    P.agitat = 0.005
    return P, C


def merge(P, C, minute=1, pret=None):
    """Trec minutele, cu ticker nou pe fiecare piață; pret: {piața: marcajul}."""
    for _ in range(minute):
        C.t = (C.t // MIN + 1) * MIN
        for pf, p in P.piete.items():
            p.marcaj, p.t_marcaj, p.carte.ts = (pret or {}).get(pf, p.marcaj), C.t, C.t
        P.secunda(C.t)
        P.minut(C.t)


def umple(P, C, pf, sens, usd, pret=None, dt=0):
    """O umplere a plasei în contul adevărat, pe drumul ei: banii, etichetele, apoi motorul."""
    pl, p = P.casa.jucatori["plasa"], P.piete[pf]
    pret = pret or p.marcaj
    P.casa.cont.umplere("plasa", pf, sens, pret, usd / pret, C.t + dt, 0, 2e-4, None)
    pl._hraneste(C.t + dt, pf, dict(fel="umplere", piata=pf, t=C.t + dt, parte=B if sens > 0 else S, pret=pret, cant=usd / pret))


def evenimente(P, fel):
    return [r[0] for r in P.reg.c.execute("SELECT text FROM evenimente WHERE fel=? ORDER BY rowid", (fel,))] + [r[2] for r in P.reg.randuri.get("evenimente", ()) if r[1] == fel]


def eticheta(P, pf):
    return P.conducerea.iesirea.P[pf][0]


# ================= părerea =================
def test_parerea():
    """Se citește cu vârsta ei: cel mult trei minute; o piață fără date lipsește; un fișier stricat se spune o dată, iar până la capătul vârstei rămâne părerea dinainte."""
    d, erori = dosar(), []
    p = Parerea(d / "straturi" / "parere.npz", lambda unde, e: erori.append((unde, str(e))))
    p.citeste(T0)
    assert p.acum == {} and p.varsta_s(T0) is None and not erori
    f = scrie_parerea(d, T0, {"PF_AUSD": 3.5, "PF_BUSD": -2.0, "PF_CUSD": 0.0, "PF_DUSD": 9.0, "PF_EUSD": math.nan}, [1, 1, 1, 0, 1])
    p.citeste(T0 + 4000)
    assert p.acum == {"PF_AUSD": 3.5, "PF_BUSD": -2.0, "PF_CUSD": 0.0} and p.varsta_s(T0 + 4000) == 4 and p.model == "abc123"
    for dt, bun in ((-5000, True), (-6000, False), (180000, True), (181000, False), (100000, True)):
        p.citeste(T0 + dt)
        assert bool(p.acum) == bun, dt
    f.write_bytes(f.read_bytes()[:200])                      # stricat
    _nou(f)
    for _ in range(3):
        p.citeste(T0 + 120000)
    assert len(erori) == 1 and p.acum["PF_AUSD"] == 3.5
    p.citeste(T0 + 190000)
    assert p.acum == {}
    scrie_parerea(d, T0 + 180000, {"PF_AUSD": 1.0}, versiune=2)
    p.citeste(T0 + 190000)
    assert p.acum == {} and len(erori) == 2 and "versiune" in erori[1][1]
    scrie_parerea(d, T0 + 180000, {"PF_AUSD": 1.0})
    p.citeste(T0 + 190000)
    assert p.acum == {"PF_AUSD": 1.0}
    f.unlink()                                               # înlocuit chiar acum sau șters: rămâne ultima, cât nu e veche
    p.citeste(T0 + 200000)
    assert p.acum == {"PF_AUSD": 1.0}
    p.citeste(T0 + 180000 + 181000)
    assert p.acum == {} and len(erori) == 2
    try:                                                     # odată unite, straturile și contul trebuie să vorbească aceeași formă
        from pariuai.straturi import citire
        citire.scrie_parere
    except (ImportError, AttributeError):
        return "fără scriitorul straturilor lângă noi"
    citire.scrie_parere(d / "straturi", T0 // 1000 + 600, ["PF_AUSD", "PF_BUSD"], np.array([1.5, -4.0]), np.array([True, False]), "f" * 64)
    p.citeste(T0 + 610000)
    assert p.acum == {"PF_AUSD": 1.5} and p.model == "f" * 12 and len(erori) == 2


# ================= ieșirea =================
def cu_reteta(mu, eticheta=("batranul", True), **k):
    """Motorul pe o piață la 100,00 (99,95 / 100,05; S = 20 pb, sigma = 10 pb), cu rețeta la ieșire; mu = [părerea], schimbată de test."""
    M = motor(1, **k)
    M.reteta = Iesirea(lambda pf: mu[0], lambda pf, t: eticheta)
    return M


def umplere(M, t, sens, cant, pret):
    M.la_eveniment(dict(piata="P0", t=t, fel="umplere", parte=B if sens > 0 else S, pret=pret, cant=cant))


def test_iesirea():
    """Părerea de partea poziției: ordinul de ieșire se retrage. Altfel stă la cel puțin 3 jumătăți de spread de prețul corect și se strânge în două ore până la ieșirea de azi. Fără părere, chiar ea."""
    for sens in (1, -1):
        mu = [None]
        M, f = cu_reteta(mu), motor(1)
        parte, x, y = S if sens > 0 else B, M.P["P0"], f.P["P0"]
        for m in (M, f):
            umplere(m, 60000, sens, 4.0, 100.0 - 0.30 * sens)
        t = lambda minute: 60000 + minute * MIN
        for minute in (0, 1, 60, 119, 120, 239, 240, 900):
            azi = f.tinta(y, parte, t(minute))
            mu[0] = None
            assert M.tinta(x, parte, t(minute)) == azi and azi[2] is True, minute
            mu[0] = 5.0 * sens                               # așteaptă
            assert M.tinta(x, parte, t(minute)) is None, minute
            for contra in (-5.0 * sens, 0.0):
                mu[0] = contra
                d = 30.0 * max(1 - minute / 120, 0.0)        # 3 × 10 pb, strânse în două ore
                departe = round((1 + sens * d * 1e-4) * 10000, 6)
                P = max(azi[0], math.ceil(departe - 1e-6)) if sens > 0 else min(azi[0], math.floor(departe + 1e-6))
                assert M.tinta(x, parte, t(minute)) == (P, azi[1], True), (sens, minute, contra)
        mu[0] = -5.0 * sens
        assert M.tinta(x, parte, t(0))[0] == 10000 + 30 * sens and M.tinta(x, parte, t(60))[0] == 10000 + 15 * sens and M.tinta(x, parte, t(300))[0] == azi[0]
        # prin evenimente: ordinul de ieșire stă, se retrage când părerea se întoarce, apoi iar stă
        A = [a for a in M.la_eveniment(dict(piata="P0", t=90000, fel="binance", pret=100.0)) if a["parte"] == parte]
        assert [a["fel"] for a in A] in (["muta"], []) and x.cred[parte][2] and x.cred[parte][0] == 10000 + round(30 * (1 - 0.5 / 120)) * sens or A, A
        mu[0] = 5.0 * sens
        A = [a for a in M.la_eveniment(dict(piata="P0", t=91000, fel="binance", pret=100.0)) if a["parte"] == parte]
        assert [a["fel"] for a in A] == ["anuleaza"] and x.cred[parte] is None
        M.reteta.pornita = False                             # rețeta oprită din fișier: pe loc, ieșirea de azi
        M.la_eveniment(dict(piata="P0", t=110000, fel="binance", pret=100.0))
        f.la_eveniment(dict(piata="P0", t=110000, fel="binance", pret=100.0))
        assert x.cred[parte] == y.cred[parte] and x.cred[parte][2]
    # o poziție de pe jumătatea „fără” nu simte nimic, oricare ar fi părerea
    M, f = cu_reteta([5.0], (BATRANUL, False)), motor(1)
    for m in (M, f):
        umplere(m, 60000, 1, 4.0, 99.7)
    assert all(M.tinta(M.P["P0"], S, t(q)) == f.tinta(f.P["P0"], S, t(q)) is not None for q in (0, 30, 200, 1000)) and M.iese_imediat("P0", t(1439)) == 0 == f.iese_imediat("P0", t(1439)) and M.iese_imediat("P0", t(1440)) == -4.0
    r = Iesirea(lambda pf: -3.0, None).regula
    assert r("P0", 1, 20.0, 0.0) == r("P0", 1, 20.0, -5.0) == (False, 30.0) and r("P0", 1, 20.0, 60.0) == (False, 15.0) and r("P0", 1, 20.0, 500.0) == (False, 0.0) and r("P0", -1, 20.0, 500.0) == (True, None)
    r = Iesirea(None, None)                                  # după o repornire: ce s-a închis se uită, ce n-are etichetă o primește
    r.reia({"PF_X": [["vera-1", True], 5, True], "PF_Y": [["vera-1", True], 6, True]}, {"PF_X": 7, "PF_Z": 9.4}, (BATRANUL, False))
    assert r.P == {"PF_X": [("vera-1", True), 5, True], "PF_Z": [(BATRANUL, False), 9, False]}
    # aceeași regulă ca în studiul din care vine
    try:
        from pariuai.straturi.hotarare import iesirea as studiu
    except ImportError:
        return "fără studiul straturilor lângă noi"
    M = cu_reteta([None])
    for m in (-7.0, 0.0, 3.0):
        for p in (1, -1):
            for q in (0.0, 40.0, 120.0, 500.0):
                M.reteta.parere = lambda pf: m
                a, b = M.reteta.regula("P0", p, 24.0, q), studiu.hotaraste(m, p, 12.0, q)
                assert a[0] == b[0] and (a[1] is b[1] is None or egal(a[1], b[1])), (m, p, q, a, b)


def test_cel_mult_24_de_ore():
    """Cu ieșirea retrasă, o poziție completată de două ori pe drum se închide la 24 de ore de la PRIMA umplere, nu de la media lor; fără să o fi atins rețeta, regula rămâne cea de azi."""
    for mu, ore in ((5.0, 24), (-5.0, 24), (None, 24 + 10)):      # și când rețeta numai a depărtat ordinul de ieșire
        M = cu_reteta([mu])
        M.k_parte = {B: {"P0": 1.0}, S: {"P0": None}}
        for h in (0, 10, 20):                                # media umplerilor e la ora 10
            umplere(M, h * ORA + 60000, 1, 5.0, 99.8)
            M.la_eveniment(dict(piata="P0", t=h * ORA + 61000, fel="binance", pret=100.0))
        inchide = next(m for m in range(0, 40 * 60) if M.iese_imediat("P0", 60000 + m * MIN))
        assert inchide == ore * 60 and M.iese_imediat("P0", 60000 + inchide * MIN) == -15.0, (mu, inchide / 60)
        umplere(M, 60000 + inchide * MIN, -1, 15.0, 100.0)
        assert not M.reteta.P and not M.iese_imediat("P0", 10**10)
    # în contul întreg: ordinul imediat pleacă la 24 de ore, chiar dacă părerea ține mai departe poziția
    d = dosar()
    P, C = lume(d, 2, brate=False, prudent=False)
    merge(P, C)
    hotaraste(P, C, mod="tot")
    spune(P, C, {"PF_AUSD": 8.0, "PF_BUSD": 8.0})
    orizont = lambda pf, parte: P.casa.jucatori["plasa"].motiv(C.t, pf, parte, 100.0, 0)["orizont_s"]
    assert orizont("PF_AUSD", B) == 86400 and orizont("PF_AUSD", S) == 14400      # pe ecran: așteaptă numai poziția de partea părerii
    umple(P, C, "PF_AUSD", 1, 1000.0)
    t0, b = C.t, P.casa.bursa
    C.t += 15 * ORA
    P.piete["PF_AUSD"].marcaj = 100.0
    umple(P, C, "PF_AUSD", 1, 1000.0)
    P.casa.jucatori["plasa"].la_eveniment(C.t, "PF_AUSD", "carte")
    P.casa.jucatori["plasa"].la_eveniment(C.t, "PF_AUSD", "marcaj")
    assert not any(o.inchide for o in b.viu.values()) and P.conducerea.iesirea.P["PF_AUSD"][1:] == [t0, True]
    C.t = t0 + ZI - MIN
    P.casa.jucatori["plasa"].la_minut(C.t)
    assert ("plasa", "PF_AUSD", "ieșire") not in b.pe_drum
    C.t = t0 + ZI
    P.casa.jucatori["plasa"].la_minut(C.t)
    m = b.pe_drum[("plasa", "PF_AUSD", "ieșire")][0]
    assert m.fel == "imediat" and egal(m.cant, 20.0) and m.parte == S and m.inchide
    b.pana_la(C.t + 1000)
    assert P.casa.cont.poz[("plasa", "PF_AUSD")].cant == 0 and "PF_AUSD" not in P.conducerea.iesirea.P and not P.erori, list(P.erori)
    P.inchide()


# ================= fără părere, bit cu bit =================
def test_fara_parere_ca_azi():
    """Fluxul înregistrat, prin contul întreg: cu rețeta pe „tot” și pe „jumătăți” și cu Bătrânul scris în fișier, dar fără nicio părere sau cu una veche, fiecare umplere e cea dinainte."""
    F = Flux()

    def ruleaza(h, veche=False):
        d, C = dosar(), CeasFals(F.t0)
        P = gazda(d, F, C, jucatori=())
        if h is not None:
            P.conducerea.fisier.write_text(json.dumps(h), encoding="utf-8")
        if veche:
            scrie_parerea(d, F.t0 - 200000, dict.fromkeys(P.piete, 50.0))
        reia(P, F, C, pana_la=F.t0 + 46 * MIN)
        P.scrie(C.t)
        assert P.conducerea.hot == hotararea(h or {}) and not P.erori, list(P.erori)
        q = P.reg.c.execute
        U = [q("SELECT cont, nr, jucator, piata, t, sens, cum, pret, cant, net, poz_dupa FROM umpleri ORDER BY cont, nr").fetchall(),
             [r for r in q("SELECT * FROM umpleri_umbre ORDER BY cont, nr").fetchall() if r[0][:2] not in ("r:", "d:")], P.casa.cont.valoare, P.casa.bursa.n]
        r = {n: [x[1:] for x in q("SELECT * FROM umpleri_umbre WHERE cont=? ORDER BY nr", (n,)).fetchall()] for n in (BATRANUL, "r:batranul", "d:batranul")}
        bani, s = P.casa.cont.net_total("plasa"), json.loads((d / "curajos" / "stare.json").read_text(encoding="utf-8"))
        P.inchide()
        return U, r, bani, s
    U0, r0, bani, s0 = ruleaza(None)
    assert len(U0[0]) >= 14 and len(U0[1]) >= 25 and not r0["r:batranul"] and s0["reteta"]["mod"] == "oprit" and s0["reteta"]["perechi"] == [] and s0["reteta"]["text"] == ""
    U1, r1, _b, s1 = ruleaza({"mod": "jumatati", "conducator": "batranul", "motiv": "probă"}, veche=True)
    U2, r2, _b, s2 = ruleaza({"mod": "tot"})
    assert U1 == U0 == U2
    assert r1["r:batranul"] == r1[BATRANUL] == r2["r:batranul"] and r1["d:batranul"] != r1[BATRANUL]      # pe hârtie la fel: rețeta fără părere e Bătrânul, iar „numai ieșirea” e alta
    x, y = (next(p for p in s["reteta"]["perechi"] if p["id"] == "jumatati") if s is s1 else None for s in (s1, s2))
    assert egal(x["azi_cu"] + x["azi_fara"], round(bani, 2), 0.02) and y is None and "ieșirea e cea obișnuită" in s1["reteta"]["text"] and "Straturile tac de" in s1["reteta"]["text"] and "nu au scris încă nimic" in s2["reteta"]["text"]


# ================= jumătățile =================
def test_la_sorti():
    """Hotărâtă dinainte: aceeași formulă pentru oricine, jumătate-jumătate, alta în fiecare zi, iar cele două probe nu se leagă una de alta."""
    import hashlib
    P = [f"PF_{a}{b}USD" for a in "ABCDEFGHIJKLMNOPQRST" for b in "ABCDEFGHIJ"]
    zile = [f"2027-01-{i:02d}" for i in range(1, 31)]
    H = np.array([[la_sorti(p, z, "reteta-1") for z in zile] for p in P])
    K = np.array([[la_sorti(p, z, "conducator-1") for z in zile] for p in P])
    assert la_sorti("PF_XBTUSD", "2026-12-27", "reteta-1") == (int(hashlib.sha256(b"PF_XBTUSD|2026-12-27|reteta-1").hexdigest(), 16) % 2 == 0)
    assert abs(H.mean() - 0.5) < 0.02 and abs(H.mean(0) - 0.5).max() < 0.13 and abs((H[:, 1:] == H[:, :-1]).mean() - 0.5) < 0.02 and abs((H == K).mean() - 0.5) < 0.02
    assert conducere.SARE_RETETA == "reteta-1" and conducere.SARE_CONDUCATOR == "conducator-1"


def test_jumatatile():
    """Poziția rămâne pe jumătatea pe care s-a deschis, peste miezul nopții UTC și peste o repornire; banii celor două jumătăți dau la un loc câștigul plasei; în registru, eticheta și părerea la fiecare umplere."""
    d, zi = dosar(), T0 // ZI * ZI
    P, C = lume(d, 8, zi + 23 * ORA + 57 * MIN)
    merge(P, C)
    hotaraste(P, C, mod="jumatati", motiv="proba pe jumătăți")
    mu = {pf: (6.0 if i % 2 else -6.0) for i, pf in enumerate(P.piete)}
    spune(P, C, mu)
    azi, maine = conducere.ziua_de(C.t), conducere.ziua_de(C.t + ZI)
    z1, z2 = ({pf: la_sorti(pf, z, "reteta-1") for pf in P.piete} for z in (azi, maine))
    muta = [pf for pf in P.piete if z1[pf] != z2[pf]]
    assert len(muta) >= 3 and 2 <= sum(z1.values()) <= 6
    for pf in P.piete:
        umple(P, C, pf, 1, 1000.0)
    assert {pf: eticheta(P, pf) for pf in P.piete} == {pf: (BATRANUL, z1[pf]) for pf in P.piete}
    pret = {pf: 100.0 + i for i, pf in enumerate(P.piete)}
    merge(P, C, 1, pret)                                     # 23:59
    x = P.conducerea.azi_pereche("jumatati")
    cu = sum(1000.0 * (pret[pf] / 100 - 1) - 0.2 for pf in P.piete if z1[pf])
    assert egal(x[0], cu, 1e-6) and egal(sum(x), P.casa.cont.net_total("plasa"), 1e-9)
    P.scrie(C.t)
    R = {r[3]: r for r in P.reg.c.execute("SELECT * FROM reteta_umpleri")}
    for i, pf in enumerate(P.piete):
        cont, nr, t, _pf, sens, conduce, r_cu, r_mu, v, asteapta, la = R[pf]
        assert (cont, sens, conduce, r_cu, r_mu, v) == ("curajos", 1, BATRANUL, int(z1[pf]), mu[pf], 0.0) and (asteapta, la) == ((1, None) if mu[pf] > 0 else (0, 30.0)), R[pf]
    # 00:00 UTC: jumătățile se trag din nou, pozițiile rămân pe ale lor
    merge(P, C, 2, pret)
    assert P.zi == maine and {pf: eticheta(P, pf)[1] for pf in P.piete} == z1 and all(P.conducerea.eticheta(pf, C.t) == (BATRANUL, z2[pf]) for pf in P.piete)
    P.scrie(C.t)
    q = P.reg.c.execute
    assert egal(sum(r[0] for r in q("SELECT net FROM reteta_zile WHERE zi=? AND cu=1", (azi,))), cu, 1e-6) and dict(q("SELECT piata, cu FROM reteta_zile WHERE zi=?", (azi,))) == {pf: int(v) for pf, v in z1.items()}
    a = dict((r[0], r[1:]) for r in q("SELECT pereche, cu, fara, umpleri_cu, umpleri_fara, intreaga FROM reteta_perechi WHERE zi=?", (azi,)))
    assert set(a) == {"jumatati", "r:batranul", "d:batranul"} and egal(a["jumatati"][0], cu, 1e-6) and a["jumatati"][2:] == (sum(z1.values()), 8 - sum(z1.values()), 0)      # ziua a început fără probă: nu e întreagă
    # repornire: aceleași etichete, aceleași sorți, banii continuă
    inainte, stare = P.conducerea.azi_pereche("jumatati"), json.loads(json.dumps(P.conducerea.stare()))
    P.inchide()
    P, C = lume(d, 8, C.t)
    assert P.conducerea.hot["mod"] == "jumatati" and P.conducerea.iesirea.pornita and {pf: eticheta(P, pf)[1] for pf in P.piete} == z1 and json.loads(json.dumps(P.conducerea.stare())) == stare
    assert set(P.conducerea.umbre) == {"r:batranul", "d:batranul"}
    spune(P, C, mu)
    merge(P, C, 1, pret)
    assert egal(P.conducerea.azi_pereche("jumatati")[0], inainte[0], 1e-6)
    pf = next(p for p in muta if z1[p])                      # închisă și deschisă din nou: de acum pe jumătatea de azi
    umple(P, C, pf, -1, 1000.0 * pret[pf] / 100)
    assert pf not in P.conducerea.iesirea.P
    umple(P, C, pf, -1, 500.0)
    assert eticheta(P, pf) == (BATRANUL, False) and egal(sum(P.conducerea.azi_pereche("jumatati")), P.casa.cont.net_total("plasa") - P.casa.cont.pe_zi["plasa"][0], 1e-9)
    # o umplere care trece peste zero: banii celei vechi rămân ai ei, iar de aici începe alta, pe jumătatea de azi
    pf = next(p for p in muta if z1[p] and p != pf)
    x = P.conducerea.azi_pereche("jumatati")
    umple(P, C, pf, -1, 2000.0 * (pret[pf] + 1) / 100, pret[pf] + 1)
    y = P.conducerea.azi_pereche("jumatati")
    assert egal(y[0] - x[0], 20.0 - 2e-4 * 20 * (pret[pf] + 1), 1e-6) and egal(y[1], x[1]) and eticheta(P, pf) == (BATRANUL, False) and P.conducerea.iesirea.P[pf][1] == C.t and not P.erori, (x, y, list(P.erori))
    # viață nouă: etichetele se uită, socoteala continuă
    P.casa.sfarsit(C.t, "cerut")
    assert not P.conducerea.iesirea.P and P.conducerea.net == {} and egal(sum(P.conducerea.azi_pereche("jumatati")), P.casa.cont.net_total("plasa") - P.casa.cont.pe_zi["plasa"][0], 1e-9)
    merge(P, C)
    umple(P, C, pf, 1, 300.0)
    assert egal(sum(P.conducerea.azi_pereche("jumatati")), P.casa.cont.net_total("plasa") - P.casa.cont.pe_zi["plasa"][0], 1e-9) and not P.erori, list(P.erori)
    P.inchide()


def test_ziua_de_pe_ecran():
    """„Azi” e ziua României, ca în restul paginii: la 22:00 UTC toate cifrele lui „azi” o iau de la zero, iar cele două jumătăți dau mereu câștigul de azi al plasei."""
    with Fabrica() as F:
        d = dosar()
        P, C = lume_cu_vera(d, F, 6, T0 // ZI * ZI + 21 * ORA + 50 * MIN)
        K, pf = P.conducerea, list(P.piete)
        hotaraste(P, C, mod="jumatati", conducator="vera-1", motiv="examen")
        merge(P, C)
        spune(P, C, dict.fromkeys(pf, 3.0))
        for q in pf[:4]:
            umple(P, C, q, 1, 1000.0)
        for u in (K.umbre["r:batranul"], P.batran):
            u.bursa[pf[0]].viu[B] = [9950, 10.0, 0, False, 0.0]
            u.bursa[pf[0]]._umple(B, 10.0, C.t, 0)

        def cifre(pret):
            merge(P, C, 1, dict.fromkeys(pf, pret))
            P.scrie(C.t)
            s = json.loads((d / "curajos" / "stare.json").read_text(encoding="utf-8"))
            r, plasa = s["reteta"], next(j for j in s["jucatori"] if j["id"] == "plasa")
            p = {x["id"]: x for x in r["perechi"]}
            assert egal(p["jumatati"]["azi_cu"] + p["jumatati"]["azi_fara"], plasa["net_azi"], 0.02)
            return plasa["net_azi"], p["r:batranul"]["azi_cu"], p["r:batranul"]["azi_fara"], K.preluat["azi"], r["preluat"]["azi_usd"], r["preluat"]["net_usd"]
        a = cifre(101.0)
        assert egal(a[0], 39.2, 1e-6) and a[1] == a[2] == round(15 - 995 * 2e-4, 2) and egal(a[3], 39.2, 1e-6) and a[4] == a[5] == 39.2, a
        while zi_ro(C.t + MIN) == P.zi_cont:
            merge(P, C, 1, dict.fromkeys(pf, 101.0))
        b = cifre(101.0)                                     # 00:00, ora României
        assert P.zi_cont == zi_ro(C.t) and b[:5] == (0, 0, 0, 0, 0) and b[5] == 39.2, b
        assert cifre(100.5)[:3] == (-20.0, -5.0, -5.0) and not P.erori, list(P.erori)
        P.inchide()


def test_plafoanele():
    """Oricât ar ține rețeta, pe o parte stau cel mult 15.000 USD (stoc și ordine), pe o piață cel mult 3.000, iar fiecare jumătate cel mult 7.500; cât mai încape în contul întreg se împarte și el."""
    n = 40
    M = motor(n)
    pf = list(M.P)
    M.k_parte = {B: dict.fromkeys(pf, 1.0), S: dict.fromkeys(pf, 1.0)}
    celula, ordine = {p: i % 2 for i, p in enumerate(pf)}, {B: pf, S: pf}
    suma = lambda al, z=None: sum(v for p, v in al.items() if z is None or celula[p] == z)
    M.aloca(15000.0, ordine, None, (celula, 2))
    assert suma(M.alocat[B], 0) == suma(M.alocat[B], 1) == 7500.0 and list(M.alocat[B])[:3] == pf[:3]
    M.aloca(15000.0, ordine, 6000.0, (celula, 2))
    assert suma(M.alocat[B], 0) == suma(M.alocat[B], 1) == 3000.0
    for p in pf[:10:2]:                                      # jumătatea 0 ține deja 10.000, mai mult decât partea ei (a venit dintr-o hotărâre dinainte)
        M.P[p].poz = 20.0
        M.ocupate[p] = M.P[p]
    M.aloca(15000.0, ordine, None, (celula, 2))
    assert suma(M.alocat[B], 0) == 0 and egal(suma(M.alocat[B], 1), 5000.0) and suma(M.alocat[S], 0) == suma(M.alocat[S], 1) == 7500.0
    for p in pf[1:12:2]:
        M.P[p].poz = 20.0
        M.ocupate[p] = M.P[p]
    M.aloca(15000.0, ordine, None, (celula, 2))
    assert suma(M.alocat[B]) == 0
    M.aloca(15000.0, ordine)
    assert suma(M.alocat[B]) == 0 and suma(M.alocat[S]) == 15000.0
    # în contul întreg, cu o părere care ține tot: umpleri la grămadă, iar stocul și ordinele nu trec niciodată de plafoane
    for h in ({"mod": "jumatati"}, {"mod": "tot"}):
        d = dosar()
        P, C = lume(d, 40, brate=False, prudent=False)
        merge(P, C)
        pl, stoc = P.casa.jucatori["plasa"], 0.0
        for q in P.piete:                                    # motorul vede registrul și reperul
            pl.la_eveniment(C.t, q, "carte")
            pl.la_eveniment(C.t, q, "marcaj")
        inainte = (pl.ordinea, pl.motor.k_parte)
        hotaraste(P, C, **h)
        merge(P, C)
        assert pl.celule is None and (pl.ordinea, pl.motor.k_parte) == inainte and suma(pl.motor.alocat[B]) == 15000.0 and len(pl.motor.alocat[B]) == 15      # straturile tac: plafonul e al tuturor, ca înainte
        spune(P, C, dict.fromkeys(P.piete, 20.0))
        merge(P, C)                                          # straturile au început să vorbească: din secunda următoare fiecare jumătate are partea ei
        for pas in range(60):
            merge(P, C)
            spune(P, C, dict.fromkeys(P.piete, 20.0))
            for q, p in P.piete.items():
                pl.la_eveniment(C.t, q, "carte")
                pl.la_eveniment(C.t, q, "marcaj")
            P.casa.bursa.pana_la(C.t + 5000)
            for q in list(P.piete):                          # toate cumpărările noastre se umplu
                for o in [o for o in list(P.casa.bursa.viu.values()) if o.pf == q and o.parte == B]:
                    P.casa.bursa.tranzactie(q, C.t + 6000, False, o.P - 5, 1e6)
            m = pl.motor
            stoc = m.stoc_parte()[B]
            ordine_usd = sum(x.cred[B][1] * m.F(x) for x in m.P.values() if x.cred[B] and not x.cred[B][2])
            pe = {}
            for q, x in m.P.items():
                e = P.conducerea.iesirea.P[q][0][1] if x.poz else P.conducerea.eticheta(q, C.t)[1]
                pe[e] = pe.get(e, 0.0) + abs(x.poz) * m.F(x) + (x.cred[B][1] * m.F(x) if x.cred[B] and not x.cred[B][2] else 0.0)
                assert abs(x.poz) * m.F(x) <= 3000.0 * 1.001
            assert stoc + ordine_usd <= 15000.0 * 1.001 and P.casa._brut() <= 5 * P.casa.cont.valoare * 1.001 and (h["mod"] == "tot" or max(pe.values()) <= 7500.0 * 1.001), (pas, stoc, ordine_usd, pe)
        ies = [o.pf for o in P.casa.bursa.viu.values() if o.inchide]
        assert stoc > 14000 and bool(ies) == (h["mod"] == "jumatati") and not any(P.conducerea.iesirea.P[q][0][1] for q in ies) and not P.erori, (stoc, ies, list(P.erori))      # plin; ies numai cele „fără”
        P.scrie(C.t)
        o = P.reg.c.execute("SELECT DISTINCT r.cu, t.orizont_s FROM reteta_umpleri r JOIN umpleri u ON u.cont=r.cont AND u.nr=r.nr JOIN tranzactii t ON t.cont=u.cont AND t.piata=u.piata AND t.ce='deschide'").fetchall()
        assert sorted(o) == [(0, 14400.0), (1, 86400.0)][h["mod"] == "tot":], o      # pe ecran: cât poate ține
        # bursa scoate un contract: eticheta pleacă odată cu poziția, iar banii rămân la jumătatea ei
        q = next(q for q, x in m.P.items() if x.poz)
        P.casa.inchide_piata(q, C.t)
        K = P.conducerea
        assert q not in K.iesirea.P and egal(sum(K.azi_pereche("jumatati")), P.casa.cont.net_total("plasa"), 1e-9) and not P.erori, list(P.erori)
        P.inchide()


# ================= creierele: partea =================
def creier_mic(piete, samanta=3, stiute=None):
    """Un creier adevărat de formă (rețele mici, la întâmplare), cum îl citește contul."""
    from pariuai.creiere import intrari as I
    from pariuai.creiere import retea as R
    g, ix = np.random.default_rng(samanta), np.arange(I.D)
    retele = lambda prag, scara: [[[g.normal(0, scara, (I.D, 8)).astype("f4"), g.normal(0, scara, 8).astype("f4")], [g.normal(0, scara, (8, R.K)).astype("f4"), np.full(R.K, prag, "f4")]] for _ in range(2)]
    return R, {"q_usd": 1000.0, "ix": ix, "med": np.zeros(I.D, "f4"), "ab": np.ones(I.D, "f4"), "rata": retele(-7.0, 0.1), "castig": retele(0.02, 0.3), "suma": retele(-1.0, 0.1), "piete": None if stiute is None else np.array(stiute)}, I


def test_partea():
    """La câștigul așteptat al fiecărei lățimi se adaugă jumătate din părere, cu semnul părții; numai pe piețele din părere. Fără nicio părere e chiar creierul."""
    from pariuai.curajos.invatare import CreierViu
    pf = [f"PF_{chr(65 + i)}USD" for i in range(12)]
    R, model, I = creier_mic(pf, stiute=pf[:10])
    X = np.random.default_rng(5).normal(0, 0.6, (12, 2, I.D))
    bune = np.array([True] * 8 + [False] + [True] * 3)
    c = CreierViu("vera-1", "Vera", model, "sha", None)
    c.stie = np.isin(pf, model["piete"])
    c.hotaraste(R, X, bune, pf)
    assert (c.k[:8] >= 0).any() and (c.k[8] == -1).all() and (c.k[10:] == -1).all()
    assert cu_parte(R, c, X, bune, pf, {}) is c and cu_parte(R, c, X, bune, pf, {"PF_ZUSD": 9.0}) is c
    mu = {pf[0]: 60.0, pf[1]: -60.0, pf[3]: 25.0, pf[8]: 500.0, pf[10]: 500.0}
    d = cu_parte(R, c, X, bune, pf, mu)
    _v, r, e, u = R.valori(model, X)
    for j, p in enumerate(pf):
        for s, sg in enumerate((1, -1)):
            if p not in mu:
                assert d.k[j, s] == c.k[j, s] and d.pret[j, s] == c.pret[j, s] and d.suma[j, s] == c.suma[j, s]
                continue
            v = r[j, s] * (e[j, s] + 0.5 * mu[p] * sg) * 1e-4
            k = int(v.argmax())
            sta = v[k] > 0 and bune[j] and j < 10
            assert d.k[j, s] == (k if sta else -1) and egal(d.pret[j, s], v[k] / u[j, s, k] if sta else 0.0) and egal(d.suma[j, s], u[j, s, k]), (p, s)
    assert d.k[0, 0] >= 0 and d.k[0, 1] == -1 and d.k[1, 0] == -1 and d.k[1, 1] >= 0 and d.umbra is c.umbra      # o părere tare ține numai partea ei
    c.k = None                                               # sub o oră de istorie creierul nu hotărăște
    assert cu_parte(R, c, X, bune, pf, mu) is c
    try:                                                     # aceeași socoteală ca în studiul din care vine
        from pariuai.straturi.hotarare import plasa as studiu
    except ImportError:
        return "fără studiul straturilor lângă noi"
    k, pret, suma, _e = studiu.valoare(model, X[:1], np.array([60.0]))
    assert (k == d.k[:1]).all() and np.allclose(pret, d.pret[:1]) and np.allclose(suma, d.suma[:1]) and studiu.MU_E == reteta.MU_E


# ================= conducătorul =================
class Fabrica:
    """Vera și Ada, printre creierele vii, cu rețeaua falsă din `test_curajos`: Vera stă pe LONG cu k = 2, Ada cu k = 1."""
    def __init__(self):
        M = T.fabrica()
        assert M is not None, "fabrica de creiere nu e lângă noi"
        self.retea = M[2]
        self.retea.valori = lambda model, X: tuple(np.where(np.arange(6) == model["k"], v, 1e-9) * np.ones((*X.shape[:2], 6)) for v in (1e-2, 10.0, 10.0, 500.0))

    def __enter__(self):
        import pariuai.creiere as pachet
        from pariuai.curajos import invatare
        self.vechi = sys.modules.get("pariuai.creiere.retea"), getattr(pachet, "retea", None), invatare.MINUTE_CREIER
        sys.modules["pariuai.creiere.retea"], pachet.retea, invatare.MINUTE_CREIER = self.retea, self.retea, 1
        return self

    def __exit__(self, *_):
        import pariuai.creiere as pachet
        from pariuai.curajos import invatare
        invatare.MINUTE_CREIER = self.vechi[2]
        if self.vechi[0] is None:
            sys.modules.pop("pariuai.creiere.retea", None)
        else:
            sys.modules["pariuai.creiere.retea"], pachet.retea = self.vechi[0], self.vechi[1]

    def vii(self, d, *ids, campion=BATRANUL):
        import hashlib
        (d / "creiere" / "modele").mkdir(parents=True, exist_ok=True)
        L = []
        for i in ids:
            f = d / "creiere" / "modele" / f"{i}.npz"
            f.write_text(json.dumps({"k": {"vera-1": 2, "ada-1": 0}[i]}), encoding="utf-8")
            L.append({"id": i, "nume": {"vera-1": "Vera", "ada-1": "Ada"}[i], "model": f"modele/{i}.npz", "sha256": hashlib.sha256(f.read_bytes()).hexdigest()})
        f = d / "creiere" / "vii.json"
        f.write_text(json.dumps({"versiune": 1, "campion": campion, "vii": L}), encoding="utf-8")
        _nou(f)


def lume_cu_vera(d, F, n=6, ora=T0, ids=("vera-1", "ada-1"), **k):
    F.vii(d, *ids)
    P, C = lume(d, n, ora, **k)
    merge(P, C, 1)
    for pf, p in P.piete.items():                            # motoarele văd registrul și reperul
        P.carte(p, C.t)
        P.reper(p, C.t, "marcaj")
    merge(P, C, 2)
    assert set(P.inv.creiere) == set(ids) and not P.erori, list(P.erori)
    return P, C


def latimi(P, parte=B):
    return dict(P.casa.jucatori["plasa"].motor.k_parte[parte])


def test_conducatorul():
    """Vera preia la prima oră liniștită, din fișier; pozițiile Bătrânului rămân ale lui, iar pe piețele lor ea intră după ce se închid; Bătrânul se întoarce pe loc, din fișier."""
    with Fabrica() as F:
        d = dosar()
        P, C = lume_cu_vera(d, F)
        pf, K = list(P.piete), P.conducerea
        assert P.conduce["creier"] is None and P.conduce["hotarat_de"] == "fabrica" and set(latimi(P).values()) == {1.0}
        umple(P, C, pf[0], 1, 1000.0)
        umple(P, C, pf[1], -1, 1000.0)
        P.agitat = 0.021                                     # Bitcoin s-a mișcat cu 2,1% în ultima oră: nu acum
        hotaraste(P, C, mod="umbra", conducator="vera-1", motiv="a trecut examenul pe iulie–septembrie")
        merge(P, C)
        assert P.conduce["creier"] is None and K.preluat is None and "2,1%" in K.asteapta and set(latimi(P).values()) == {1.0} and P.conduce["motiv"].startswith("Vera așteaptă o oră liniștită (Bitcoin s-a mișcat cu 2,1%")
        s = K.ecran(C.t)
        assert "Hotărârea coordonatorului e să o conducă Vera: a trecut examenul pe iulie–septembrie." in s["text"] and "2,1%" in s["text"] and s["preluat"] is None
        P.agitat = None                                      # prea puține prețuri Bitcoin ca să se știe
        merge(P, C)
        assert P.conduce["creier"] is None and "o oră întreagă" in K.asteapta
        P.agitat = 0.004
        merge(P, C)
        assert P.conduce["creier"] == "vera-1" and P.conduce["hotarat_de"] == "coordonatorul" and P.conduce["motiv"] == "hotărârea coordonatorului (a trecut examenul pe iulie–septembrie)" and K.preluat["de_la"] == C.t
        k = latimi(P)
        assert k[pf[0]] is None and k[pf[1]] is None and {k[p] for p in pf[2:]} == {2.0} and set(latimi(P, S).values()) == {None}      # pe piețele cu pozițiile Bătrânului nu intră încă
        assert {eticheta(P, p) for p in pf[:2]} == {(BATRANUL, False)} and P.casa.cont.poz[("plasa", pf[0])].cant == 10.0
        x = P.casa.jucatori["plasa"].motor.P[pf[0]]
        assert P.casa.jucatori["plasa"].motor.tinta(x, S, C.t)[2] is True      # iar ele ies ca înainte
        umple(P, C, pf[0], -1, 1000.0)
        umple(P, C, pf[2], 1, 1000.0)
        merge(P, C)
        assert latimi(P)[pf[0]] == 2.0 and latimi(P)[pf[1]] is None and latimi(P)[pf[2]] == 2.0 and eticheta(P, pf[2]) == ("vera-1", False)
        assert evenimente(P, "conduce")[-1] == "plasa mare e condusă de Vera: hotărârea coordonatorului (a trecut examenul pe iulie–septembrie)"
        # repornire: ea conduce mai departe, fără să aștepte din nou liniștea
        P.scrie(C.t)
        P.inchide()
        P, C = lume_cu_vera(d, F, ora=C.t)
        K, P.agitat = P.conducerea, 0.05
        merge(P, C)
        assert P.conduce["creier"] == "vera-1" and K.preluat["de_la"] < C.t - MIN and eticheta(P, pf[2]) == ("vera-1", False) and not P.erori, list(P.erori)
        # creierul dispare o vreme: ține locul Bătrânul; când se întoarce, conduce el
        F.vii(d, "ada-1")
        C.t += 30000
        merge(P, C)
        assert P.conduce["creier"] is None and "vera-1" not in P.inv.creiere and K.asteapta and latimi(P)[pf[5]] == 1.0 and "ține locul Bătrânul" in K.ecran(C.t)["text"]
        F.vii(d, "vera-1", "ada-1")
        C.t += 30000
        merge(P, C, 2)
        assert P.conduce["creier"] == "vera-1" and latimi(P)[pf[5]] == 2.0
        # fișierul zice din nou Bătrânul: pe loc, oricât de agitată e piața; poziția ei rămâne a ei
        hotaraste(P, C, mod="umbra", conducator=BATRANUL, motiv="ajunge")
        assert P.conduce["creier"] is None and K.preluat is None and latimi(P)[pf[5]] == 1.0 and latimi(P)[pf[2]] is None and eticheta(P, pf[2]) == ("vera-1", False)
        assert "O conduce Bătrânul, din hotărârea coordonatorului: ajunge." in K.ecran(C.t)["text"]
        P.inchide()


def test_cine_hotaraste():
    """Cosmin din pagină trece peste fișier, Claude din aplicație nu; fără fișier, alegerea oricui e ascultată, ca înainte. Dacă în comenzi nu scrie cine a ales, se caută în registrul Dirijorului."""
    import sqlite3
    with Fabrica() as F:
        d = dosar()
        P, C = lume_cu_vera(d, F)
        (d / "dirijor").mkdir()

        def comanda(campion, **k):
            f = d / "dirijor" / "comenzi.json"
            f.write_text(json.dumps({"curajos": {"campion": campion, "viata_noua": 0, **k}}), encoding="utf-8")
            _nou(f)
            P._citeste_comenzi(C.t)
            merge(P, C)
            return P.conduce["creier"], P.conduce["hotarat_de"]
        assert comanda("ada-1") == ("ada-1", "claude")       # nu se știe cine: ca înainte, cât fișierul nu spune altceva
        hotaraste(P, C, conducator="vera-1", motiv="examen")
        merge(P, C)
        assert (P.conduce["creier"], P.conduce["hotarat_de"]) == ("vera-1", "coordonatorul")
        assert comanda("ada-1", campion_cine="claude") == ("vera-1", "coordonatorul") and comanda(BATRANUL, campion_cine="claude") == ("vera-1", "coordonatorul")
        assert comanda("ada-1", campion_cine="cosmin") == ("ada-1", "cosmin") and comanda(BATRANUL, campion_cine="cosmin") == (None, "cosmin") and P.conducerea.preluat is None
        assert comanda("automat", campion_cine="cosmin") == ("vera-1", "coordonatorul")
        db = sqlite3.connect(d / "dirijor" / "dirijor.db")
        db.execute("CREATE TABLE setari (cheie TEXT PRIMARY KEY, valoare TEXT, fixat INTEGER, t REAL, cine TEXT)")
        for cine, iese in (("cosmin", ("ada-1", "cosmin")), ("claude", ("vera-1", "coordonatorul"))):
            db.execute("INSERT OR REPLACE INTO setari VALUES ('campion', '\"ada-1\"', 1, 0, ?)", (cine,))
            db.commit()
            assert comanda("ada-1") == iese, cine
        db.close()
        assert not P.erori, list(P.erori)
        P.inchide()


def test_intoarcerea():
    """Bătrânul se întoarce singur și pe loc: −400 USD într-o zi sau 600 în urma umbrei lui în cinci zile, nu mai devreme de două. Rămâne până la altă hotărâre; aceeași, scrisă din nou, nu o schimbă."""
    with Fabrica() as F:
        d = dosar()
        P, C = lume_cu_vera(d, F, brate=False, prudent=False)
        K, pf = P.conducerea, list(P.piete)
        hotaraste(P, C, conducator="vera-1", motiv="examen")
        merge(P, C)
        assert P.conduce["creier"] == "vera-1"
        umple(P, C, pf[0], 1, 3000.0)
        merge(P, C, 1, {pf[0]: 87.0})                        # −390
        assert P.conduce["creier"] == "vera-1" and egal(K.preluat["azi"], -390.6, 1e-3)
        merge(P, C, 1, {pf[0]: 86.6})                        # −402,6
        assert P.conduce["creier"] is None and K.preluat is None and K.intors["text"].startswith("Vera a pierdut 40") and "limita e 400" in K.intors["text"], K.intors
        assert P.casa.cont.poz[("plasa", pf[0])].cant == 30.0 and eticheta(P, pf[0]) == ("vera-1", False) and latimi(P)[pf[1]] == 1.0 and latimi(P)[pf[0]] is None
        assert "Conduce din nou Bătrânul: Vera a pierdut 40" in K.ecran(C.t)["text"] and "Conduce din nou" in K.propozitii(C.t)
        assert P.conduce["hotarat_de"] == "paza" and P.conduce["motiv"] == K.intors["text"] and evenimente(P, "conduce")[-1] == f"plasa mare e condusă de Bătrânul: {K.intors['text']}"
        merge(P, C, 3, {pf[0]: 100.0})
        hotaraste(P, C, conducator="vera-1", motiv="examen")      # același fișier, copiat din nou la o instalare
        merge(P, C)
        assert P.conduce["creier"] is None
        P.scrie(C.t)
        P.inchide()
        P, C = lume_cu_vera(d, F, ora=C.t, brate=False, prudent=False)
        K = P.conducerea
        merge(P, C)
        assert P.conduce["creier"] is None and K.intors["text"].startswith("Vera a pierdut")
        hotaraste(P, C, mod="umbra", conducator="vera-1", motiv="examen")      # s-a schimbat numai rețeta: hotărârea despre conducător e aceeași
        merge(P, C)
        assert P.conduce["creier"] is None
        hotaraste(P, C, conducator="vera-1", motiv="a doua încercare")
        merge(P, C)
        assert P.conduce["creier"] == "vera-1" and K.intors is None and egal(K.preluat["net"], 0.0) and not P.erori, list(P.erori)
        # în urma Bătrânului: socoteala pe ore, cu mâna
        t0 = C.t

        def dupa(ore, net, umbra, azi=0.0):
            K.preluat.update(net=net, umbra=umbra, azi=azi)
            return K._paza(t0 + int(ore * ORA))
        K._aduna_tot = lambda: None
        assert dupa(1, 0.0, 700.0) == "" and dupa(47.9, -10.0, 700.0) == ""
        assert dupa(48, -10.0, 580.0) == "" and dupa(49, -10.0, 595.0) == "Vera a rămas cu 605 USD în urma umbrei Bătrânului în 2 zile, iar limita e 600"
        assert dupa(50, 300.0, 890.0) == "" and dupa(51, -900.0, -400.0).startswith("Vera a pierdut")      # −900 față de acum o oră: e mai întâi o zi rea
        for h in range(52, 24 * 9):                          # nouă zile pe loc: o rămânere veche de peste cinci zile nu mai contează
            assert dupa(h, 0.0, 590.0) == "", h
        assert len(K.preluat["probe"]) <= 24 * 5 + 2 and dupa(24 * 9, 0.0, 1180.0) == "" and "5 zile" in dupa(24 * 9 + 1, 0.0, 1195.0)
        assert "în 24 de ore" in dupa(24 * 9 + 2, -401.0, 0.0, azi=-10.0) and " azi" in dupa(24 * 9 + 3, 0.0, 0.0, azi=-400.0)
        P.inchide()


def test_vera_pe_jumatate():
    """„pe”: „jumatate”: în fiecare zi UTC, jumătate din piețe ale Verei și jumătate ale Bătrânului, trase la sorți; fiecare cu cel mult 7.500 USD pe parte; ea se compară cu jumătatea lui."""
    with Fabrica() as F:
        d = dosar()
        P, C = lume_cu_vera(d, F, 40, brate=False, prudent=False)
        K, pl, zi = P.conducerea, P.casa.jucatori["plasa"], conducere.ziua_de(C.t)
        ale_ei = {p for p in P.piete if la_sorti(p, zi, "conducator-1")}
        umple(P, C, min(ale_ei), 1, 1000.0)                  # a Bătrânului, pe o piață care azi e a ei
        hotaraste(P, C, mod="oprit", conducator="vera-1", pe="jumatate", motiv="semn, nu dovadă")
        merge(P, C)
        k = latimi(P)
        ea = {p for p, v in k.items() if v == 2.0}
        assert ea < ale_ei - {min(ale_ei)} and len(ea) == 8 and {p for p, v in k.items() if v == 1.0} == (set(P.piete) - ale_ei) | {min(ale_ei)} and 12 < len(ale_ei) < 28      # poziția lui rămâne la el, cu piață cu tot
        assert P.conduce["pe"] == "jumatate" and K.pe_jumatate and K.preluat["pe"] == "jumatate"
        P.casa.secunda(C.t + 1000)
        al, stoc = pl.motor.alocat[B], pl.motor.stoc_parte()[B]
        suma = {x: sum(v for p, v in al.items() if (k[p] == 2.0) == x) for x in (True, False)}
        assert egal(suma[True], 7500.0, 0.01) and egal(suma[False], 7500.0 - stoc, 0.01), (suma, stoc)
        ea, el = sorted(p for p, v in k.items() if v == 2.0 and p in al), sorted(p for p, v in k.items() if v == 1.0 and p in al and p != min(ale_ei))
        umple(P, C, ea[0], 1, 1000.0)
        umple(P, C, el[0], 1, 1000.0)
        merge(P, C, 1, {ea[0]: 99.0, el[0]: 103.0})
        assert eticheta(P, ea[0]) == ("vera-1", False) and eticheta(P, el[0]) == (BATRANUL, False) and egal(K.preluat["net"], -10.2, 1e-3) and egal(K._martor(), 29.8, 1e-3) and egal(K.azi_pereche("conducator")[0], -10.2, 1e-3)
        s = K.ecran(C.t)
        assert "O conduce Vera, pe jumătate din piețe, trase la sorți în fiecare zi, din hotărârea coordonatorului: semn, nu dovadă. De la preluare: −10 USD, față de +30 USD la jumătatea Bătrânului." in s["text"] and [p["id"] for p in s["perechi"]] == ["conducator"]
        x, aduna = json.loads(json.dumps(K.preluat)), K._aduna_tot
        K._aduna_tot = lambda: None
        K.preluat.update(net=-50.0, batran=560.0, umbra=-9000.0)      # se judecă față de jumătatea lui, nu față de umbră
        assert K._paza(C.t + 49 * ORA) == "Vera a rămas cu 610 USD în urma jumătății Bătrânului în 2 zile, iar limita e 600"
        K.preluat, K._aduna_tot = x, aduna
        # laolaltă cu jumătățile rețetei: patru celule a câte 3.750
        spune(P, C, dict.fromkeys(P.piete, 4.0))
        hotaraste(P, C, mod="jumatati", conducator="vera-1", pe="jumatate", motiv="semn, nu dovadă")
        assert K.preluat["net"] != 0                         # aceeași hotărâre despre conducător: socoteala ei continuă
        spune(P, C, dict.fromkeys(P.piete, 4.0))
        merge(P, C)
        P.casa.secunda(C.t + 1000)
        celula, n = pl.celule[:2]
        pe = {}
        for p, v in pl.motor.alocat[B].items():
            pe[celula[p]] = pe.get(celula[p], 0.0) + v
        for z, x in pl.motor.stoc_celule(celula).items():
            pe[z] = pe.get(z, 0.0) + x[B]
        assert n == 4 and len(pe) == 4 and max(pe.values()) <= 3750.01 and sum(pe.values()) <= 15000.01, pe
        # tot la ea: martorul e altul, deci socoteala o ia de la capăt, fără să aștepte liniștea
        P.agitat = 0.09
        hotaraste(P, C, mod="oprit", conducator="vera-1", pe="tot", motiv="semn, nu dovadă")
        assert P.conduce["creier"] == "vera-1" and P.conduce["pe"] == "tot" and egal(K.preluat["net"], 0.0) and pl.celule is None and not P.erori, list(P.erori)
        P.inchide()


# ================= pe hârtie =================
def test_pe_hartie():
    """„umbra”: patru conturi pe hârtie, cu aceleași hotărâri, sume și plafoane ca martorul lor; nimic nu se schimbă în contul adevărat. Se reiau după o repornire și dispar curat când rețeta se oprește."""
    with Fabrica() as F:
        d, zi = dosar(), T0 // ZI * ZI
        P, C = lume_cu_vera(d, F, ora=zi + 22 * ORA)
        K, pf = P.conducerea, list(P.piete)
        nume = ["r:batranul", "d:batranul", "r:vera-1", "d:vera-1"]
        assert not K.umbre and not any(u.nume[:2] in ("r:", "d:") for u in P.umbre)
        hotaraste(P, C, mod="umbra")
        spune(P, C, {pf[0]: 7.0, pf[1]: -7.0})
        assert list(K.umbre) == nume and [u.nume for u in P.umbre][-4:] == nume and not K.iesirea.pornita
        merge(P, C, 2)
        r, dd, rv, dv, b = *(K.umbre[n] for n in nume), P.batran
        v = P.inv.creiere["vera-1"].umbra
        assert r.motor.k_parte == dd.motor.k_parte == b.motor.k_parte and r.ordinea == b.ordinea and dv.motor.k_parte == v.motor.k_parte and dv.motor.q_parte == v.motor.q_parte
        assert (r.plafon_parte, r.motor.p["Q"], r.motor.p["plafon"]) == (b.plafon_parte, b.motor.p["Q"], b.motor.p["plafon"]) == (15000, 1000, 3000) and r.motor.inchise is b.motor.inchise
        assert rv.motor.k_parte[B][pf[2]] == 2.0             # partea: pe piața cu părerea împotrivă, LONG-ul Verei pleacă dacă nu mai merită
        for u in (r, dd, b):                                 # aceeași umplere la toți trei; de aici se despart ieșirile
            for q in pf[:3]:
                u.bursa[q].viu[B] = [9950, 10.0, 0, False, 0.0]
                u.bursa[q]._umple(B, 10.0, C.t, 0)
        x = lambda u, q: u.motor.tinta(u.motor.P[q], S, C.t + MIN)
        assert x(r, pf[0]) is None and x(r, pf[1])[0] > x(b, pf[1])[0] and x(r, pf[2]) == x(b, pf[2]) and x(dd, pf[0])[0] == x(dd, pf[1])[0] == x(r, pf[1])[0]      # părerea ține prima, o depărtează pe a doua, tace despre a treia
        assert not P.casa.cont.poz and P.casa.jucatori["plasa"].motor.k_parte[B] == b.motor.k_parte[B]
        merge(P, C, 1, {pf[0]: 101.0})
        s = K.ecran(C.t)
        p = {q["id"]: q for q in s["perechi"]}
        assert egal(p["r:batranul"]["azi_cu"], p["r:batranul"]["azi_fara"]) and p["r:batranul"]["azi_cu"] > 0 and "Straturile se ascultă deocamdată numai pe hârtie, peste Bătrânul: azi +" in s["text"] and "fără asta." in s["text"], s["text"]
        # miezul nopții: perechile zilei, cu Vera față de Bătrânul alături
        merge(P, C, 121, {pf[0]: 101.0})
        P.scrie(C.t)
        q = P.reg.c.execute
        a = {r_[0]: r_[1:] for r_ in q("SELECT pereche, cu, fara, umpleri_cu, umpleri_fara, intreaga FROM reteta_perechi")}
        assert set(a) == {*nume, "c:vera-1"} and a["r:batranul"][:4] == a["d:batranul"][:4] and a["r:batranul"][2:] == (3, 3, 0) and egal(a["r:batranul"][0], a["r:batranul"][1]) and a["r:batranul"][0] > 0, a
        net, poz = {n: K.umbre[n].net_acum() for n in nume}, {n: dict(K.umbre[n].motor.reteta.P) for n in nume}
        assert poz["r:batranul"][pf[0]][2] is True and poz["r:batranul"][pf[2]][2] is False      # rețeta a atins prima poziție, nu și pe a treia
        P.inchide()
        # repornire: aceleași poziții, cu ora primei umpleri
        P, C = lume_cu_vera(d, F, ora=C.t)
        K = P.conducerea
        merge(P, C, 1, {pf[0]: 101.0})
        assert {n: K.umbre[n].net_acum() for n in nume} == net and {n: K.umbre[n].motor.reteta.P for n in nume} == poz and K.umbre["r:batranul"].poz(pf[0]) == 10.0 and K.umbre["r:batranul"].nr == 3
        # o zi întreagă, cu părere și cu date bune
        for x_ in P.piete.values():
            x_.ms_total, x_.ms_fara_date = ZI, 0
        K.intregi, K.minute = set(nume) | {"c:vera-1"}, [1440, 1300]
        K.zi_noua("2026-12-30", {n: (5.0 if n[0] == "r" else 2.0, 1) for n in (*nume, BATRANUL, "c:vera-1")}, 0.9)
        assert K.zile["r:batranul"] == [("2026-12-30", 5.0, 2.0)] and K.minute == [0, 0] and K.intregi == set(nume) | {"c:vera-1"}
        K.minute = [1440, 700]                               # straturile au tăcut jumătate de zi: ziua nu spune nimic despre ele, dar despre „numai ieșirea”, da
        K.zi_noua("2026-12-31", {n: (5.0, 1) for n in (*nume, BATRANUL, "c:vera-1")}, 0.9)
        K.zi_noua("2027-01-01", {n: (5.0, 1) for n in (*nume, BATRANUL, "c:vera-1")}, 0.5)      # date proaste
        assert len(K.zile["r:batranul"]) == 1 and len(K.zile["d:batranul"]) == 2 and "Într-o zi întreagă: +5,00 USD față de +2,00 USD, dar e încă prea puțin" in K.ecran(C.t)["text"], K.ecran(C.t)["text"]
        # creierul pleacă: conturile lui pleacă și ele; oprit: nu mai rămâne nimic, nici pe disc
        F.vii(d, "ada-1")
        C.t += 30000
        merge(P, C)
        assert list(K.umbre) == nume[:2] and not P.reg.c.execute("SELECT COUNT(*) FROM stoc WHERE cont LIKE '%:vera-1' AND cont NOT LIKE 'c:%'").fetchone()[0]
        P.scrie(C.t)
        hotaraste(P, C, mod="oprit")
        merge(P, C)
        P.scrie(C.t)
        assert not K.umbre and not any(u.nume[:2] in ("r:", "d:") for u in P.umbre) and not P.reg.c.execute("SELECT COUNT(*) FROM stoc WHERE cont LIKE 'r:%' OR cont LIKE 'd:%'").fetchone()[0] and K.ecran(C.t)["text"] == ""
        hotaraste(P, C, mod="umbra")                         # pornită din nou: de la zero, dar numărul umplerilor merge mai departe
        assert K.umbre["r:batranul"].nr == 3 and K.umbre["r:batranul"].net_acum() == 0 and not K.umbre["r:batranul"].motor.ocupate and not P.erori, list(P.erori)
        P.inchide()


# ================= fișierul =================
def test_fisierul():
    """Lipsă = ca înainte; stricat = rămâne hotărârea dinainte, iar greșeala se scrie o dată; o clipă în care lipsește (e înlocuit) nu schimbă nimic."""
    assert hotararea({}) == conducere.FARA_HOTARARE and hotararea({"mod": "umbra", "conducator": "automat", "motiv": "  a\n b "}) == {**conducere.FARA_HOTARARE, "mod": "umbra", "motiv": "a b"}
    for rau in ([], {"mod": "pornit"}, {"pe": "sfert"}, {"reteta": "toata"}, {"conducator": "../x"}, {"conducator": 7}):
        try:
            hotararea(rau)
            raise AssertionError(rau)
        except ValueError:
            pass
    d = dosar()
    P, C = lume(d, 3, brate=False, prudent=False)
    merge(P, C)
    K = P.conducerea
    hotaraste(P, C, mod="tot", conducator=BATRANUL)
    assert K.hot["mod"] == "tot" and K.iesirea.pornita
    for text in ("{\"mod\": \"umbr", '{"mod": "sigur"}'):
        K.fisier.write_text(text, encoding="utf-8")
        _nou(K.fisier)
        n = P.n_erori
        for _ in range(3):
            K.citeste(C.t)
        assert K.hot["mod"] == "tot" and P.n_erori == n + 1
    K.fisier.unlink()
    K.citeste(C.t)
    K.citeste(C.t)
    assert K.hot["mod"] == "tot"
    hotaraste(P, C, mod="tot", conducator=BATRANUL)
    K.fisier.unlink()
    for _ in range(3):
        K.citeste(C.t)
    assert K.hot == conducere.FARA_HOTARARE and not K.iesirea.pornita and not K.umbre
    # o zi în care s-a schimbat regula nu e o zi întreagă a perechii ei
    hotaraste(P, C, mod="jumatati", conducator=BATRANUL)
    for h, ramane in (({"motiv": "x"}, {"jumatati", "conducator"}), ({"motiv": "x", "reteta": "iesirea"}, {"conducator"}), ({"motiv": "x", "conducator": "vera-1"}, {"jumatati"}), ({"mod": "tot"}, {"conducator"})):
        hotaraste(P, C, mod="jumatati", conducator=BATRANUL)
        K.intregi = {"jumatati", "conducator"}
        hotaraste(P, C, **{"mod": "jumatati", "conducator": BATRANUL, **h})
        assert K.intregi == ramane, h
    # o stare stricată a ei nu oprește contul; hotărârea se ia din nou din fișier
    hotaraste(P, C, mod="umbra")
    umple(P, C, "PF_AUSD", 1, 1000.0)
    P.scrie(C.t)
    P.reg.pune("conducerea", {"hot": 7})
    P.reg.inchide()
    P, C = lume(d, 3, ora=C.t, brate=False, prudent=False)
    assert P.n_erori == 1 and P.conducerea.hot["mod"] == "oprit" and eticheta(P, "PF_AUSD") == (BATRANUL, False) and P.casa.jucatori["plasa"].motor.reteta is P.conducerea.iesirea
    P.conducerea.citeste(C.t)
    assert P.conducerea.hot["mod"] == "umbra" and set(P.conducerea.umbre) == {"r:batranul", "d:batranul"}
    # o greșeală a ei, oriunde: minutul contului merge până la capăt, conduce Bătrânul, starea se scrie
    def cade(*_a):
        raise RuntimeError("stricat")
    for unde in ("conducatorul", "alege", "hartie", "la_umplere", "_umplere", "stare", "ecran", "propozitii", "zi_cont_noua", "zi_noua", "citeste", "potriveste_umbrele"):
        if unde == "la_umplere":
            continue                                         # ea însăși e paza lui `_umplere`
        n, vechi = P.n_erori, P.casa.cont.minute[-1][0] if P.casa.cont.minute else 0
        setattr(P.conducerea, unde, cade)
        P.zi, P.zi_cont = ("2026-12-01", "2026-12-01") if unde.startswith("zi_") else (P.zi, P.zi_cont)
        P.t_vii = P.t_comenzi = 0
        merge(P, C)
        umple(P, C, "PF_BUSD", 1, 100.0)
        P.scrie(C.t)
        delattr(P.conducerea, unde)
        assert P.n_erori > n and P.casa.cont.minute[-1][0] == C.t // MIN > vechi and P.reg.ia("general")["viu_la"] == C.t and P.conduce["creier"] is None and json.loads((d / "curajos" / "stare.json").read_text(encoding="utf-8"))["scris_la"] == C.t // 1000, unde
    P.inchide()
    assert t_perechi([]) is None and t_perechi([("a", 1.0, 0.0)] * 5) is None and egal(t_perechi([("a", 1.0, 0.0), ("b", 3.0, 0.0), ("c", 5.0, 0.0)]), 3.0 / 2.0 * math.sqrt(3))


# ================= paza „fără LONG” =================
def test_fara_long():
    """Binance anunță că scoate moneda: patru ore plasa nu pune LONG pe ea, nicăieri unde se joacă plasa; SHORT-ul rămâne, iar o poziție LONG deschisă iese după regula ei. Drumul e cel adevărat al știrii."""
    from pariuai.oracol import baza
    from pariuai.oracol.cititori import anunturi
    d = dosar()
    P, C = lume(d, 3)
    pl, pz = P.casa.jucatori["plasa"], P.prudent.jucatori["plasa"]

    def bate(n=1):
        merge(P, C, n)
        for p in P.piete.values():
            P.carte(p, C.t)
            P.reper(p, C.t, "marcaj")

    def citit():
        P.fara_long._t = None
        P.fara_long.secunda(C.t)
        P.fara_long._lucru.result(10)
        P.fara_long.secunda(C.t)
    bate(2)
    umple(P, C, "PF_BUSD", 1, 1000.0)
    citit()
    assert not P.fara_long.piete and set(latimi(P).values()) == {1.0} and all(pl.motor.k_de(q, B) == 1.0 for q in P.piete)

    class Net:
        def ia(self, url, antete=None):
            A = [{"id": 1, "code": "a1", "title": "Binance Will Delist A, B on 2027-01-05", "type": 1, "releaseDate": C.t - 30000}] if url.endswith("=161") else [{"id": 9, "code": "z", "title": "Join the Trading Competition", "releaseDate": 1}]
            return json.dumps({"data": {"catalogs": [{"articles": A}]}}).encode()
    c, bz = anunturi.Binance(), baza.Baza(d / "oracol")
    c.comun = {"contracte": {"A", "B"}}
    for _ in c.cai:
        E, _x = c.citeste(Net(), C.t / 1000)
        bz.scrie([(c.id, C.t / 1000, E, [], {})])
    bz.c.close()
    citit()
    assert P.fara_long.piete == {"PF_AUSD", "PF_BUSD"} and not P.erori, (P.fara_long.lista, list(P.erori))
    for m in (pl.motor, pz.motor, P.batran.motor):
        assert m.k_de("PF_AUSD", B) is None and m.k_de("PF_AUSD", S) == 1.0 and m.k_de("PF_CUSD", B) == 1.0 and not m.poate(m.P["PF_AUSD"], B) and m.poate(m.P["PF_AUSD"], S)
    assert P.brate[1.0].motor.k_de("PF_AUSD", B) == 1.0     # brațele din care se învață rămân neatinse
    bate(2)
    P.casa.bursa.pana_la(C.t + 1000)
    viu = {(o.pf, o.parte, o.inchide) for o in P.casa.bursa.viu.values() if o.jucator == "plasa"}
    assert ("PF_AUSD", B, False) not in viu and ("PF_AUSD", S, False) in viu and ("PF_BUSD", S, True) in viu and ("PF_CUSD", B, False) in viu, viu      # iar LONG-ul pe B așteaptă la ieșire, ca înainte
    P.scrie(C.t)
    s = json.loads((d / "curajos" / "stare.json").read_text(encoding="utf-8"))
    assert [x["piata"] for x in s["fara_long"]] == ["PF_AUSD", "PF_BUSD"] and "Binance scoate A de la tranzacționare" in next(j["text"] for j in s["jucatori"] if j["id"] == "plasa")
    ev = [r[0] for r in P.reg.c.execute("SELECT text FROM evenimente WHERE fel='paza' ORDER BY rowid")]
    assert len(ev) == 2 and all("nu mai pune ordine LONG" in x for x in ev)
    C.t += 4 * ORA                                           # singură, când îi trece ora, și fără o citire nouă
    P.fara_long.secunda(C.t)
    assert not P.fara_long.piete and pl.motor.k_de("PF_AUSD", B) == 1.0 and pl.motor.fara_long is P.batran.motor.fara_long is P.fara_long.piete
    P.inchide()


def test_numai_iesirea():
    """„reteta”: „iesirea”: în contul adevărat, numai ieșirea mai departe, fără nicio părere: nimic nu se retrage, partea creierului nu se schimbă, iar jumătățile merg și cu straturile mute."""
    with Fabrica() as F:
        d = dosar()
        P, C = lume_cu_vera(d, F, 12, brate=False, prudent=False)
        K, pl, pf = P.conducerea, P.casa.jucatori["plasa"], list(P.piete)
        hotaraste(P, C, mod="jumatati", reteta="iesirea", conducator="vera-1", motiv="numai ieșirea a trecut")
        merge(P, C)
        assert not K.parerea.acum and pl.celule is not None and pl.celule[1] == 2 and P.conduce["creier"] == "vera-1" and P.inv.creiere["vera-1"].umbra.motor.k_parte[S] == pl.motor.k_parte[S]
        z = {p: la_sorti(p, conducere.ziua_de(C.t), "reteta-1") for p in pf}
        cu, fara = next(p for p in pf if z[p]), next(p for p in pf if not z[p])
        for p in (cu, fara):
            umple(P, C, p, 1, 1000.0)
        t = lambda p: pl.motor.tinta(pl.motor.P[p], S, C.t)[0]
        assert t(cu) == 10030 and t(fara) == 10005           # 30 pb de prețul corect față de cel mai bun preț
        spune(P, C, {cu: 50.0, fara: 50.0})                  # o părere oricât de tare nu schimbă nimic aici
        assert t(cu) == 10030 and t(fara) == 10005 and K.umbre["r:batranul"].motor.reteta.parere(cu) == 50.0 and K.umbre["d:batranul"].motor.reteta.parere(cu) == 0.0      # pe hârtie, rețeta întreagă rămâne întreagă
        spune(P, C, dict.fromkeys(pf, -50.0))
        merge(P, C)
        assert set(latimi(P, S).values()) == {None}          # nici partea: Vera nu stă pe SHORT, iar aici părerea nu o împinge
        hotaraste(P, C, mod="jumatati", conducator="vera-1", motiv="numai ieșirea a trecut")
        assert {p for p, v in latimi(P, S).items() if v} == {p for p in pf if z[p] and p != cu}      # martorul testului: cu rețeta întreagă ar împinge-o, pe jumătatea ei
        hotaraste(P, C, mod="jumatati", reteta="iesirea", conducator="vera-1", motiv="numai ieșirea a trecut")
        spune(P, C, {})
        P.scrie(C.t)
        s = json.loads((d / "curajos" / "stare.json").read_text(encoding="utf-8"))["reteta"]
        assert "Jumătate din piețe stau mai departe la ieșire: azi" in s["text"] and "Straturile" not in s["text"] and s["reteta"] == "iesirea" and P.reg.c.execute("SELECT cu, asteapta, la_pb FROM reteta_umpleri ORDER BY nr").fetchall() == [(1, 0, 30.0), (0, 0, 30.0)]
        K.intregi, K.minute = {"jumatati", "d:batranul", "r:batranul"}, [1440, 0]
        K.zi_noua("2026-12-30", {n: (1.0, 1) for n in (*K.umbre, BATRANUL, "c:vera-1")}, 1.0)      # straturile au tăcut toată ziua: pentru „numai ieșirea” e tot o zi bună
        assert len(K.zile["jumatati"]) == 1 and len(K.zile["d:batranul"]) == 1 and "r:batranul" not in K.zile
        hotaraste(P, C, mod="tot", reteta="iesirea", conducator="vera-1", motiv="numai ieșirea a trecut")
        merge(P, C)
        assert pl.celule is None and "Toate piețele stau mai departe la ieșire. Pe hârtie, peste Vera: azi" in K.ecran(C.t)["text"] and t(fara) == 10005 and not P.erori, list(P.erori)      # poziția de pe „fără” rămâne pe a ei
        P.inchide()


def test_intra_singura():
    """„apoi”: după 7 zile întregi pe plus pe hârtie, la fiecare conducător în parte, numai ieșirea mai departe intră singură în cont, o singură dată, și rămâne acolo după reporniri."""
    P, C = lume(dosar(), 4)
    K, H = P.conducerea, {"mod": "umbra", "reteta": "iesirea", "conducator": "batranul", "pe": "tot", "motiv": "proba", "apoi": {"mod": "tot", "zile": 7}}
    hotaraste(P, C, **H)
    merge(P, C, 1)
    assert K.hot["mod"] == "umbra" and "d:batranul" in K.umbre and "intră singură în cont după 7 zile întregi pe plus; are 0" in K.ecran(C.t)["text"], K.ecran(C.t)["text"]

    def zi(i, cu, fara):
        K.zi_noua(f"2026-12-{10 + i:02d}", {**{n: (cu if n[:2] == "d:" else fara, 1) for n in K.umbre}, BATRANUL: (fara, 1)}, 1.0)
        K.citeste(C.t)

    zi(0, 9.0, 0.0)                                          # ziua hotărârii nu e întreagă
    for i in range(1, 7):
        zi(i, 3.0 if i % 2 else -1.0, 0.5)
    assert len(K.zile["d:batranul"]) == 6 and K.hot["mod"] == "umbra" and not K.iesirea.pornita
    zi(7, -20.0, 0.5)                                        # a șaptea zi strică socoteala: rămâne pe hârtie
    assert K.hot["mod"] == "umbra"
    n = len(evenimente(P, "hotarare"))
    zi(8, 40.0, 0.5)                                         # opt zile la un loc pe plus: intră
    assert K.hot["mod"] == "tot" and K.iesirea.pornita and K.hot["apoi"] == {} and len(evenimente(P, "hotarare")) == n + 1 and "intră singură" not in K.ecran(C.t)["text"]
    zi(9, -500.0, 0.5)
    assert K.hot["mod"] == "tot" and K._ajunsa(conducere.hotararea(H)) == K.hot      # odată ajunsă, tot așa se citește și după o repornire
    K.zile["d:vera-1"] = [(z, 0.0, 1.0) for z, *_ in K.zile["d:batranul"]]            # la Vera nu aduce: cât conduce și ea, rămâne pe hârtie
    assert K._ajunsa(conducere.hotararea({**H, "conducator": "vera-1", "pe": "jumatate"}))["mod"] == "umbra"
    for rea in ({"mod": "umbra", "zile": 7}, {"mod": "tot", "zile": 1}, {"mod": "tot"}, {"mod": "tot", "zile": 7.5}, "tot"):
        try:
            conducere.hotararea({**H, "apoi": rea})
            raise AssertionError(rea)
        except ValueError:
            pass
    P.reg.inchide()


def test_nimeni():
    """„nimeni”: plasa nu mai deschide și nu mai cere loc în cont, ce ține se închide, conturile pe hârtie merg mai departe. Pornește din nou singură numai cu un creier care are pe hârtie, cu ieșirea mai departe,
    7 zile întregi pe plus la un loc și cel puțin 5 din ele pe plus; dacă el nu mai poate conduce, iar nu deschide nimeni."""
    with Fabrica() as F:
        d = dosar()
        P, C = lume_cu_vera(d, F)
        pf, K, pl, H = list(P.piete), P.conducerea, P.casa.jucatori["plasa"], {"mod": "umbra", "reteta": "iesirea", "conducator": "nimeni", "pe": "tot", "motiv": "pe viu a pierdut", "intoarce": {"zile": 7}}
        alocat = lambda: sum(sum(x.values()) for x in pl.motor.alocat.values())
        umple(P, C, pf[0], 1, 1000.0)
        assert alocat() > 0 and pl.cerere()["brut_usd"] > 0
        hotaraste(P, C, **H)
        merge(P, C, 2)
        t = K.ecran(C.t)["text"]
        assert P.conduce["nimeni"] and P.conduce["creier"] is None and P.conduce["nume"] == "Nimeni" and not pl.pornit and pl.cerere() is None and "plasa" not in P.casa.loc, P.conduce
        assert alocat() == 0 and P.casa.cont.poz[("plasa", pf[0])].cant and {"d:vera-1", "d:batranul", "r:vera-1"} <= set(K.umbre), K.umbre.keys()
        assert "Nu mai deschide nimic: pe viu a pierdut. Ce ține se închide după regulile lui" in t and "are 7 zile întregi pe plus la un loc, cel puțin 5 din ele pe plus." in t and "plasa mare nu mai deschide nimic" in evenimente(P, "conduce")[-1], t
        P._aplica_comenzi(C.t)
        assert not pl.pornit                                 # comutatorul paginii nu o pornește peste hotărâre

        def zi(i, cu):
            K.zi_noua(f"2026-12-{10 + i:02d}", {**{n: (cu if n[:2] == "d:" else 0.0, 1) for n in K.umbre}, "c:vera-1": (0.0, 1), BATRANUL: (0.0, 1)}, 1.0)
            K.citeste(C.t)
        zi(0, 9.0)                                           # ziua hotărârii nu e întreagă
        for i, x in enumerate((50.0, -5.0, 9.0, -1.0, 9.0, -1.0, 9.0)):
            zi(i + 1, x)
        assert len(K.zile["d:vera-1"]) == 7 and K.hot["conducator"] == "nimeni" and "Vera are 7 zile, +70 USD" in K.ecran(C.t)["text"], K.ecran(C.t)["text"]      # la un loc pe plus, dar numai 4 zile din 7
        zi(8, 4.0)
        assert K.hot["conducator"] == "nimeni"               # 9, −5, 9…: tot 4 din 7
        zi(9, 4.0)
        h = K.hot
        assert h["conducator"] == "vera-1" and h["mod"] == "tot" and h["altfel"] == "nimeni" and "a adus" in h["motiv"] and K._ajunsa(conducere.hotararea(H)) == h, h      # și după o repornire tot așa se citește
        merge(P, C, 3)
        assert P.conduce["creier"] == "vera-1" and not P.conduce["nimeni"] and pl.pornit and pl.cerere() and alocat() > 0
        K.preluat["azi"] = -500.0                            # paza o întoarce: nu vine Bătrânul, plasa stă din nou
        merge(P, C, 1)
        assert P.conduce["nimeni"] and P.conduce["hotarat_de"] == "paza" and not pl.pornit and "Plasa stă din nou: Vera a pierdut" in K.ecran(C.t)["text"], (P.conduce, K.ecran(C.t)["text"])
        e = ecran.ecranul(P, C.t)
        assert e["conduce"]["nimeni"] is True and "plasa mare nu mai deschide nimic." in e["text"] and not P.erori, list(P.erori)
        P.scrie(C.t)
        P.inchide()
        for rea in ({"zile": 3}, {"zile": 7.5}, {"mod": "tot", "zile": 7}, 7):
            try:
                conducere.hotararea({**H, "intoarce": rea})
                raise AssertionError(rea)
            except ValueError:
                pass


def test_binance_in_urma():
    """Cât prețul Binance e în urmă, piețele merg pe marcajul Kraken: se numără de fiecare dată, se scrie cel mult o dată la zece minute, iar numărul trece peste repornire și ajunge pe ecran."""
    d = dosar()
    P, C, L = T.lume_vie(d)
    f = P.flux
    f.b_sus, f.t_ult_b = True, C.t
    f.lim = {**f.lim, "tacere_binance_ms": 10000}
    L.bate(2000)
    assert P.urme == 0 and not f.veche_b
    for i in range(3):
        f.lag_b, f.t_ult_b = 3200.0, C.t
        L.bate(2000)
        assert f.veche_b and P.urme == i + 1
        f.lag_b, f.t_ult_b = 100.0, C.t
        L.bate(2000)
        assert not f.veche_b
    P.scrie(C.t)
    ev = [r[0] for r in P.reg.c.execute("SELECT text FROM evenimente WHERE fel='binance'")]
    assert ev == ["prețul Binance e în urmă cu 3,2 s; piețele merg pe marcajul Kraken cel puțin un minut (de când există contul: o dată)"], ev
    s = json.loads((d / "curajos" / "stare.json").read_text(encoding="utf-8"))["date"]
    assert s["binance_in_urma"] == 3 and s["intarziere_binance_ms"] == 100
    P.inchide()
    P, C, L = T.lume_vie(d, ora=C.t)
    assert P.urme == 3
    P.inchide()


def main():
    t0, n = time.time(), 0
    for nume, f in list(globals().items()):
        if nume.startswith("test_") and callable(f) and (len(sys.argv) < 2 or any(a in nume for a in sys.argv[1:])):
            t = time.time()
            r = f()
            n += 1
            print(f"  {nume}: {time.time() - t:.1f} s{f' ({r})' if r else ''}", flush=True)
    print(f"test_curajos_reteta: {n} teste trec ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
