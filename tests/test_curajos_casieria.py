"""Casieria (pariuai/curajos/casierie.py): casierul legat de contul curajos. În umbră nu mișcă nimic, dar numără zilele; un cuvânt schimbat în `casier.json` îl pune la conducere de la pornirea următoare, fără salt
de ordine; o greșeală a lui nu oprește și nu încetinește contul; costul căderilor stă numai în fișa plasei; pagina spune o propoziție de motor și socoteala martorului. Fără rețea.
Rulare: python tests/test_curajos_casieria.py [numele unor teste] (câteva secunde)."""
import calendar
import json
import math
import re
import sys
import time
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
from test_curajos import B, S, T0, Lume, Proba, dosar, egal, proces_mic  # noqa: E402

from pariuai.curajos import casier, casierie, convingere, ecran, plasa_mare  # noqa: E402
from pariuai.curajos.casierie import Casieria, regula  # noqa: E402
from pariuai.curajos.plasa_mare import PlasaMare, marimi  # noqa: E402

ZI, MIN = 86400000, 60000
VII = Path(casierie.__file__).parent                         # fișierele modulului; `flux_curajos` pune în locul lor, pentru probe, unele neschimbate
DIRECTIA = {"jucator": "directia", "brut_usd": 40000.0, "castig_zi_usd": 11.0, "castig_studiu_usd": 11.0, "abatere_zi_usd": 315.0, "pierdere_soc_usd": 1400.0, "nesiguranta": 0.42}


class Directia(Proba):
    """Un motor cu cerere fixă, ca direcția."""
    id, nume, c = "directia", "Direcția", DIRECTIA

    def cerere(self):
        return self.c


class DirectiaTarzie(Directia):
    """Ca direcția adevărată: în primul minut după o pornire își face socoteala și nu cere încă nimic."""
    prima = True

    def cerere(self):
        prima, self.prima = self.prima, False
        return None if prima else self.c


def fisierul(stare, treapta=3, hotarat=None):
    casierie.MINUTE_ZI = 1                                   # în probe o zi are câteva minute; ziua de 1.440 se verifică în `test_ziua_adevarata`
    casierie.FISIER = dosar() / "casier.json"
    casierie.FISIER.write_text(json.dumps({"stare": stare, "treapta": treapta, **({"hotarat": hotarat} if hotarat else {})}), encoding="utf-8")


def lume(stare="umbra", de_la=None, creier=lambda: None, M=None, cerere=DIRECTIA, fel=Directia, treapta=3, hotarat=None):
    """O casă cu direcția și plasa mare; rolul casierului vine din fișier, ca la pornirea adevărată. de_la: altă lume, din al cărei registru și din a cărei stare scrisă se repornește."""
    fisierul(stare, treapta, hotarat)
    L = Lume(1, jucatori=[fel])
    k = L.casa
    k.jucatori["directia"].c = cerere
    k.adauga(PlasaMare(L.piete, ".", {"marime": (M or marimi())[3]}))
    k.casier = Casieria(k, creier)
    if de_la:
        de_la.casa.reg.scrie()
        L.t, k.reg = de_la.t, de_la.casa.reg
        k.reia(json.loads(json.dumps(de_la.casa.stare())), L.t)
    return L


def minute(L, n):
    for _ in range(n):
        L.t += MIN
        L.casa.minut(L.t)


def ziua_gazdei(L, umbra, directia=0.0, bune=1.0, cont="batranul"):
    """Rândurile pe care le scrie gazda la 00:00 UTC, înaintea primului minut al zilei noi; direcția a adus în cont `directia` USD."""
    zi, A = casierie.ziua_de(L.t), L.casa.reg.adauga
    L.cont.vechi["directia"] = L.cont.vechi.get("directia", 0.0) + directia
    for pf, x in (("PF_AUSD", umbra + 5.0), ("PF_BUSD", -5.0)):
        A("zile_umbre", zi, cont, pf, x, 1, 0.0, 0.0, 0.0)
    A("acoperire", zi, "PF_AUSD", ZI, round(ZI * (1 - bune)), 20.0, 10.0, 1e9)
    L.casa.reg.scrie()


def miezul(L, *a, **k):
    ziua_gazdei(L, *a, **k)
    L.t = (L.t // ZI + 1) * ZI
    L.casa.minut(L.t)


def parti(L):
    """Partea adevărată a fiecărui motor, din locul pe care îl are în cont."""
    return {j: L.casa.loc[j] / b for j, b in L.casa.casier.cerut.items() if j in L.casa.loc}


def cu(obiect, nume, altceva):
    """Pune altceva în locul unei funcții cât ține un bloc `with`."""
    class Loc:
        def __enter__(self):
            self.bun = getattr(obiect, nume)
            setattr(obiect, nume, altceva)

        def __exit__(self, *_a):
            setattr(obiect, nume, self.bun)
    return Loc()


# ================= fișierul =================
def test_regula():
    """Un cuvânt în fișier; orice altceva decât „conduce” înseamnă umbră."""
    f = dosar() / "x.json"
    assert regula(f) == {"stare": "umbra", "treapta": 3, "hotarat": None}
    for text, bun in (('{"stare": "conduce", "treapta": 2}', ("conduce", 2)), ('\ufeff{"stare": "conduce", "treapta": 3}', ("conduce", 3)), ('{"stare": "umbra", "treapta": 5}', ("umbra", 5)), ('{"stare": "conduce", "treapta": 9}', ("conduce", 5)),
                      ('{"stare": "conduce", "treapta": "trei"}', ("conduce", 3)), ('{"stare": "Conduce!"}', ("umbra", 3)), ('{"stare": true}', ("umbra", 3)), ("", ("umbra", 3)), ("[1]", ("umbra", 3)), ("null", ("umbra", 3)), ('{"stare": "conduce"', ("umbra", 3))):
        f.write_text(text, encoding="utf-8")
        assert (regula(f)["stare"], regula(f)["treapta"]) == bun, text
    f.write_text('{"stare": "conduce", "treapta": 5, "hotarat": "2027-01-02"}', encoding="utf-8")
    assert regula(f) == {"stare": "conduce", "treapta": 5, "hotarat": "2027-01-02"}


def test_fisierele_vii():
    """Cele două fișiere care se schimbă fără cod, cum sunt acum în modul: rolul casierului se înțelege, iar costul căderilor are sens și dă o împărțire întreagă."""
    d = json.loads((VII / "casier.json").read_text(encoding="utf-8-sig"))
    assert d["stare"] in ("umbra", "conduce") and d["treapta"] in (1, 2, 3, 4, 5) and regula(VII / "casier.json") == {"stare": d["stare"], "treapta": d["treapta"], "hotarat": d.get("hotarat")}
    c = json.loads((VII / "marimi.json").read_text(encoding="utf-8"))["caderi"]
    assert 0 <= c["usd_pe_zi"] and 0 <= c["zi_ca_10_10_la_inchidere_usd"] <= c["zi_ca_10_10_la_minim_usd"] <= c["la_usd_pe_parte"] == 15000 and c["zi_ca_10_10_la_cate_zile"] >= 1 and isinstance(c["masurat"], bool), c
    L = lume(M=marimi(VII / "marimi.json"))
    minute(L, 1)
    x = L.casa.casier.parti
    assert set(x) == {"plasa", "directia"} and all(0 <= y["parte"] <= 1 for y in x.values()) and not L.erori
    assert ("nu e încă măsurat" in L.casa.casier.propozitia("plasa")) <= (not c["masurat"])


# ================= umbra =================
def test_umbra():
    """În umbră contul merge la cent ca fără casier; el scrie la fiecare minut ce ar face, la miezul nopții trece ziua fiecărui motor și își reface părerile; martorul se verifică cu creionul."""
    L, F = lume(), lume()
    F.casa.casier = None
    n = 0
    for zi in range(3):
        for G in (L, F):
            minute(G, 5)
        n += 5
        k = L.casa.casier
        assert L.casa.loc == F.casa.loc and set(L.casa.loc) == {"plasa", "directia"}
        if not zi:
            prima = {j: (x["brut_usd"], L.casa.loc[j]) for j, x in k.parti.items()}
            assert prima["plasa"][0] < 0.5 * prima["plasa"][1] and prima["directia"][0] < 0.8 * prima["directia"][1]      # ar face altceva, deci umbra chiar e umbră
        for G in (L, F):
            miezul(G, 20.0, -50.0)
        n += 1
        assert L.casa.loc == F.casa.loc and k.pareri["plasa"]["zile"] == k.pareri["directia"]["zile"] == zi + 1 and k.medii["plasa"][3] == k.medii["directia"][3] == 1      # mediile o iau de la capăt
        if not zi:                                           # +20 USD la 15.000 și −50 USD la cât avea direcția: fiecare împărțire ia pe măsura locului dat
            x, y = prima["plasa"], prima["directia"]
            M = k.martor
            assert egal(M["casier"], 20 / 15000 * x[0] - 50 * y[0] / y[1], 1e-4) and egal(M["pana_acum"], 20 / 15000 * x[1] - 50, 1e-4) and M["zile"] == 1 and k.pe_zile == [["2026-12-28", round(M["casier"], 2), round(M["pana_acum"], 2)]]
            assert egal(M["fix"], M["casier"], 1e-4)         # fără zile vii și fără urcuș, împărțirea fixă e chiar a lui
    L.casa.reg.scrie()
    q = L.casa.reg.c.execute
    assert q("SELECT COUNT(*), COUNT(DISTINCT t) FROM casier_minute").fetchone() == (n, n) and q("SELECT zi, jucator FROM zile_motoare ORDER BY zi, jucator").fetchall() == [(f"2026-12-{z}", j) for z in (28, 29, 30) for j in ("directia", "plasa")]
    r = json.loads(q("SELECT date FROM zile_motoare WHERE jucator='plasa' ORDER BY zi DESC").fetchone()[0])
    assert egal(r["net"], 20) and r["brut"] == 15000 and r["umbra"] and egal(r["asteptat"], 0.5 * marimi()[3]["usd_zi_istoric"]) and r["prabusire"] == 0
    r = [json.loads(x[0]) for x in q("SELECT date FROM zile_motoare WHERE jucator='directia' ORDER BY zi")]
    assert [x["net"] for x in r] == [-50.0] * 3 and all(egal(x["asteptat"], x["brut"] / 40000 * 11.0, 1e-6) and not x["umbra"] for x in r)      # fiecare zi cu câștigul ei, nu cu tot ce s-a adunat
    m = json.loads(q("SELECT date FROM casier_minute ORDER BY t DESC").fetchone()[0])
    assert m["plasa"] == [round(k.parti["plasa"]["parte"], 4), round(k.parti["plasa"]["brut_usd"]), round(F.casa.loc["plasa"])] and not L.erori and not F.erori


def test_pareri():
    """Părerile se refac din zilele vii: 15 zile cu dublul câștigului cinstit cer mai mult pentru plasă, 15 zile proaste o trec în rezervă; contul, în umbră, rămâne la fel."""
    B_, R_ = lume(), lume()
    for G in (B_, R_):
        minute(G, 1)
    loc, start = dict(B_.casa.loc), B_.casa.casier.parti["plasa"]["parte"]
    for i in range(20):
        miezul(B_, 32.0 + (15 if i % 2 else -15))
        miezul(R_, -20.0 + (15 if i % 2 else -15))
    b, r = B_.casa.casier, R_.casa.casier
    assert b.pareri["plasa"]["castig"] > 1.5 and b.parti["plasa"]["parte"] > 1.5 * start and r.pareri["plasa"]["castig"] < 0.3 and r.parti["plasa"]["parte"] == 0
    assert B_.casa.loc == R_.casa.loc == loc
    t = r.propozitia("plasa")
    assert t.startswith("Casierul nu i-ar da plasei mari nimic acum; azi are ") and "zilele vii arată mai puțin decât studiul" in t and "în ultimele 14 zile în contul umbră" in t, t


def test_ziua_adevarata():
    """O zi prinsă pe jumătate cântărește pe jumătate; o cădere de la 23:30 e numai a zilei ei; plasa se judecă după creierul de dimineață, nu după cel ales la miezul nopții fiindcă i-a mers bine."""
    cine = ["bun"]
    L = lume(creier=lambda: cine[0])
    minute(L, 2)
    cine[0] = "norocos"                                      # schimbat la prânz
    minute(L, 2)
    ziua_gazdei(L, 100.0, cont="batranul")
    ziua_gazdei(L, 900.0, cont="c:norocos")
    miezul(L, 7.0, bune=0.5, cont="c:bun")
    r = L.casa.casier.zile["plasa"][-1]
    assert egal(r["net"], 7) and egal(r["asteptat"], 0.25 * marimi()[3]["usd_zi_istoric"], 1e-6), r
    miezul(L, 11.0, cont="c:norocos")
    miezul(L, 13.0, cont="batranul")                         # creierul de dimineață n-are rânduri: se ia Bătrânul
    assert [x["net"] for x in L.casa.casier.zile["plasa"]] == [7, 11, 13]
    L.t = (L.t // ZI + 1) * ZI                               # nicio umbră și nicio piață cu date: ziua nu se numără
    L.casa.minut(L.t)
    assert len(L.casa.casier.zile["plasa"]) == 3 and L.casa.casier.martor["zile"] == 3 and not L.erori
    # la treapta 1 contul ține o plasă mică, dar umbra ei e tot cea întreagă: ziua se judecă la mărimea umbrei
    M = marimi()
    L = lume(M={3: M[1]})
    minute(L, 1)
    miezul(L, 20.0)
    r = L.casa.casier.zile["plasa"][0]
    assert L.casa.casier.cereri["plasa"]["brut_usd"] == M[1]["usd_pe_parte"] < 5000 and r["brut"] == 15000 and egal(r["asteptat"], 0.5 * M[3]["usd_zi_istoric"])
    # un motor se judecă numai din minutele în care a cerut loc: 720 din 1.440 înseamnă jumătate din câștigul așteptat
    L = lume()
    casierie.MINUTE_ZI = 1440
    L.t = (T0 // ZI + 1) * ZI
    k = L.casa.casier
    L.casa.minut(L.t)
    k.medii["directia"] = [720 * x for x in k.medii["directia"]]
    miezul(L, 20.0, 9.0)
    r = k.zile["directia"][0]
    assert egal(r["net"], 9) and egal(r["asteptat"], 0.5 * k.azi["directia"]["parte"] * 11.0, 1e-4) and k.inceput["nete"]["directia"] == 9.0 and k.inceput["valoare"] == L.cont.valoare
    miezul(L, 20.0, 9.0)                                     # un singur minut din zi: nu spune nimic
    assert len(k.zile["directia"]) == 1 and len(k.zile["plasa"]) == 2
    # în procesul întreg, cu gazda adevărată: 14 monede scad 10% la 23:30
    miez = calendar.timegm((2026, 12, 29, 0, 0, 0)) * 1000
    fisierul("umbra")
    P, C = proces_mic(dosar(), 14, ora=miez - 40 * MIN)
    k = P.casa.casier
    for m in range(-40, 30):
        C.t = miez + m * MIN
        for q in P.piete.values():
            q.clasa, q.marcaj, q.ms_total, q.ms_fara_date = "monede", 90.0 if m > -30 else 100.0, ZI, 0
            q.ora_pret.append(q.marcaj)
        P.batran.umplere("PF_AUSD", 1, 100.0, 1.0, C.t, 0, False) if m == -20 else None
        P.minut(C.t)
        if m == -1:
            assert egal(k.ora_rea, -0.1)
    assert k.ora_rea == 0.0 and len(k.zile["plasa"]) == 1 and egal(k.zile["plasa"][0]["prabusire"], 0.1 / 0.41, 1e-2) and k.zile["plasa"][0]["zi"] == "2026-12-28" and not P.erori, (k.zile, P.erori)
    P.inchide()


# ================= repornirea =================
def test_repornirea():
    """Zilele, părerile, urcușul, mediile zilei și martorul trec prin repornire; oprit chiar la miezul nopții, ziua se încheie o singură dată."""
    L = lume()
    for i in range(2):
        minute(L, 3)
        miezul(L, 30.0, 10.0)
    minute(L, 4)
    a = L.casa.casier
    N = lume(de_la=L)
    b = N.casa.casier
    for q in ("zile", "pareri", "ieri", "martor", "pe_zile", "medii", "cereri", "condus", "zi", "viata", "ora_rea"):
        assert getattr(a, q) == getattr(b, q), q
    minute(L, 1)
    minute(N, 1)
    assert a.parti == b.parti and L.casa.loc == N.casa.loc and len(b.zile["plasa"]) == 2
    # gazda a scris ziua, apoi curentul s-a oprit înainte ca el s-o încheie; iar după ce a încheiat-o, o pornire din starea veche tot nu o numără de două ori
    ziua_gazdei(N, 30.0, 10.0)
    X = lume(de_la=N)
    Y = lume(de_la=N)
    for G in (X, Y):
        G.t = (G.t // ZI + 1) * ZI
        if G is Y:                                           # zilele din registru cuprind deja ziua scrisă de X
            Y.casa.casier.zile = {}
            Y.casa.casier.reia(json.loads(json.dumps(N.casa.casier.stare())))
            assert len(Y.casa.casier.zile["plasa"]) == 3
        G.casa.minut(G.t)
        G.casa.reg.scrie()
        c = G.casa.casier
        assert [x["zi"] for x in c.zile["plasa"]] == ["2026-12-28", "2026-12-29", "2026-12-30"] and c.martor["zile"] == 3 == c.pareri["plasa"]["zile"]
    assert N.casa.reg.c.execute("SELECT COUNT(*) FROM zile_motoare").fetchone()[0] == 6
    # o stare stricată și un rând stricat nu opresc nimic: zilele bune rămân
    N.casa.reg.c.execute("UPDATE zile_motoare SET date='{stricat' WHERE zi='2026-12-29' AND jucator='plasa'")
    buna = {**N.casa.casier.stare(), "rol": "conduce"}
    for rau in ({"zi": 5}, [1], {**buna, "ieri": {"plasa": {"parte": "mult"}}}, {**buna, "ieri": {"plasa": {"parte": math.nan}}}, {**buna, "rol": "umbra", "real": {"plasa": 7}}):
        R = lume("conduce")
        R.casa.reg, R.t = N.casa.reg, N.t
        R.casa.casier.reia(rau)
        minute(R, 2)
        assert [len(R.casa.casier.zile[j]) for j in ("plasa", "directia")] == [2, 3] and R.casa.loc and [u for u, _e in R.erori] == ["o zi a casierului", "casierul"], R.erori


# ================= conducerea =================
def ordinele(P, C, secunde):
    """Procesul viu pe piețe false; câți USD stau în ordine pe fiecare parte, la fiecare secundă."""
    o = []
    for _ in range(secunde):
        C.t += 1000
        P.inainte(C.t)
        for q in P.piete.values():
            q.t_marcaj = C.t
            P.casa.spune(C.t, q.simbol, "marcaj")
            P.carte(q, C.t)
        P.secunda(C.t)
        if C.t % MIN == 0:
            P.minut(C.t)
        P.inainte(C.t + 500)
        x = P.casa.bursa.suma_ordine()
        o.append((x["cumparare_usd"], x["vanzare_usd"]))
    return o


def test_un_cuvant():
    """Procesul întreg: în umbră plasa ține ordine de 15.000 USD pe o parte; se schimbă un singur cuvânt în fișier, iar de la pornirea următoare ordinele sunt ale casierului, din prima secundă și fără niciun vârf.
    Cu fișierul neschimbat repornirea nu schimbă nimic."""
    d = dosar()
    fisierul("umbra")
    P, C = proces_mic(d, 20)
    P.reg.c.executemany("INSERT INTO alegeri VALUES (?,?,1.0,1.0,?,1)", [("2026-12-28", pf, i) for i, pf in enumerate(P.piete)])
    P.minut(C.t)
    umbra = ordinele(P, C, 130)
    k = P.casa.casier
    ar_da = k.parti["plasa"]["brut_usd"]
    assert not k.conduce and max(umbra) == umbra[-1] == (15000, 15000) and 1000 < ar_da < 8000 and len(k.stare()["cereri"]) == 1
    P.inchide()
    P, C = proces_mic(d, 20, ora=C.t)                        # același cuvânt: totul rămâne
    P.secunda(C.t)
    P.minut(C.t)
    assert ordinele(P, C, 65)[-1] == (15000, 15000)
    P.inchide()
    text = casierie.FISIER.read_text(encoding="utf-8")
    casierie.FISIER.write_text(text.replace("umbra", "conduce"), encoding="utf-8")
    P, C = proces_mic(d, 20, ora=C.t)
    k = P.casa.casier
    P.secunda(C.t)                                           # ordinea din bucla adevărată: secunda, apoi primul minut
    P.minut(C.t)
    conduce = ordinele(P, C, 130)
    s = ecran.ecranul(P, C.t)
    assert k.conduce and egal(P.casa.loc["plasa"], ar_da, 1e-3) and all(max(x) <= ar_da + 1 for x in conduce) and min(conduce[-1]) > 0.9 * ar_da and not P.erori, (ar_da, conduce[:3], conduce[-1], list(P.erori))
    assert s["casier"]["stare"] == "conduce" and "De azi împarte casierul și îi dă plasei mari 4.600 USD, față de 15.000 cât avea: căderile i-ar lua" in s["jucatori"][0]["text"], s["jucatori"][0]["text"]
    P.inchide()


def test_urcusul():
    """La trecere fiecare pornește de la partea lui adevărată: cine primește mai puțin coboară pe loc, cine merită mai mult urcă cu cel mult 1/30 din cerere pe zi, și după miezul nopții, și după altă repornire."""
    M = json.loads(plasa_mare.FISA.read_text(encoding="utf-8"))
    M["caderi"].update(usd_pe_zi=0.5, zi_ca_10_10_la_minim_usd=6000)
    f = dosar() / "marimi.json"
    f.write_text(json.dumps(M), encoding="utf-8")
    M, tare = marimi(f), {**DIRECTIA, "brut_usd": 60000.0, "castig_zi_usd": 300.0, "castig_studiu_usd": 9.0}
    L = lume(M=M, cerere=tare)                               # direcția se crede foarte bună (zilele ei vii) și ia aproape tot locul; casierul, după studiu, i-ar da plasei mai mult
    minute(L, 2)
    miezul(L, 15.9, 9.0)
    minute(L, 1)
    real, vrea = parti(L), {j: x["parte"] for j, x in L.casa.casier.parti.items()}
    assert L.casa.casier.ieri["plasa"]["parte"] > real["plasa"] + 0.3      # în umbră a trecut un miez de noapte: el are deja „ieri” al lui, care nu e cel adevărat
    assert real["plasa"] < 0.3 and vrea["plasa"] > real["plasa"] + 0.3 and vrea["directia"] < real["directia"] - 0.2, (real, vrea)
    N = lume("conduce", de_la=L, M=M, cerere=tare)
    minute(N, 1)
    acum = parti(N)
    assert egal(acum["plasa"], real["plasa"] + 1 / 30, 1e-6) and vrea["directia"] <= acum["directia"] < real["directia"] - 0.2 and N.casa.casier.parti["plasa"]["stare"] == "urca", (real, vrea, acum)
    minute(N, 30)
    assert parti(N) == acum                                  # în aceeași zi nu mai urcă
    sir = [acum["plasa"]]
    for i in range(12):
        miezul(N, 15.9, 9.0)
        sir.append(parti(N)["plasa"])
        if i == 5:
            N = lume("conduce", de_la=N, M=M, cerere=tare)
            minute(N, 1)
            assert parti(N)["plasa"] == sir[-1]
    assert all(0 < b - a <= 1 / 30 + 1e-9 for a, b in zip(sir, sir[1:])), sir
    # cine nu cere nimic chiar în ultimul minut al zilei nu o ia de la zero a doua zi
    p, j = parti(N)["directia"], N.casa.jucatori["directia"]
    j.c = None
    minute(N, 1)
    assert egal(N.casa.loc["directia"], p * tare["brut_usd"])      # tace un minut: locul ei rămâne
    miezul(N, 15.9, 9.0)
    j.c = tare
    minute(N, 1)
    assert p > 0.3 and parti(N)["directia"] > 0.9 * p
    # o zi foarte proastă a motorului: jos dintr-odată
    for x in (-400.0, -400.0, -400.0):
        miezul(N, x, 9.0)
    assert parti(N)["plasa"] < sir[-1] - 0.2 and not N.erori, (parti(N), sir[-1])
    # pornit direct la conducere, fără nicio stare dinainte: cel mult cu o treaptă peste împărțirea de până acum
    Z = lume("conduce", M=M, cerere=tare)
    Z.casa.minut(Z.t)
    assert egal(parti(Z)["plasa"], real["plasa"] + 1 / 30, 1e-6)
    # direcția nu mai cere mare lucru: plasa tot treptat urcă; la o viață nouă, cu 10.000 USD și nicio poziție, pornește din nou de la împărțirea de până acum
    Z.casa.jucatori["directia"].c = {**tare, "castig_zi_usd": 0.0}
    minute(Z, 1)
    assert egal(parti(Z)["plasa"], real["plasa"] + 1 / 30, 1e-6) and Z.casa.casier.azi["plasa"]["parte"] == 1
    Z.casa.sfarsit(Z.t, "cerut")
    minute(Z, 1)
    assert Z.casa.casier.viata == 2 and parti(Z)["plasa"] == 1 and not Z.erori


def test_repornit_la_conducere():
    """La conducere, o repornire nu umflă pe nimeni: direcția, care în primul minut nu cere încă nimic, rămâne la ultima ei parte, altfel ar cumpăra cât vrea singură. În umbră, ca înainte de casier."""
    L = lume()
    minute(L, 3)
    azi = L.casa.loc["directia"]
    N = lume("conduce", de_la=L, fel=DirectiaTarzie)
    minute(N, 1)
    assert egal(N.casa.loc["directia"], azi)                 # la preluare: întâi cât avea, apoi, când cere, cât îi dă casierul
    minute(N, 1)
    taiat = N.casa.loc["directia"]
    assert taiat < 0.6 * azi
    for _ in range(2):
        N = lume("conduce", de_la=N, fel=DirectiaTarzie)
        minute(N, 1)
        assert egal(N.casa.loc["directia"], taiat) and N.casa.loc["plasa"] > 0 and "directia" not in N.casa.casier.parti
        minute(N, 1)
        assert egal(N.casa.loc["directia"], taiat) and not N.erori
    # pornit și cu socoteala stricată din prima clipă: tot ultima parte, nu împărțirea de până acum
    X = lume("conduce", de_la=N, fel=DirectiaTarzie)
    with cu(casier, "imparte", lambda *a, **q: 1 / 0):
        for _ in range(8):
            minute(X, 1)
            assert egal(X.casa.loc["directia"], taiat) and X.casa.loc["plasa"] <= N.casa.loc["plasa"] + 1e-6
    # oprit chiar la miezul nopții (ziua nu se poate încheia, iar cererile se uită) și repornit atunci: tot ultima parte
    Z = lume("conduce", de_la=N)
    with cu(casier, "imparte", strica):
        miezul(Z, 20.0)
        minute(Z, 5)
        assert Z.casa.casier.oprit and not Z.casa.casier.cereri
        Z = lume("conduce", de_la=Z, fel=DirectiaTarzie)
        minute(Z, 1)
        assert egal(Z.casa.loc["directia"], taiat)
    U = lume(de_la=L, fel=DirectiaTarzie)
    minute(U, 1)
    assert "directia" not in U.casa.loc and not U.erori
    minute(U, 1)
    assert egal(U.casa.loc["directia"], azi)


def test_treapta():
    """Treapta casierului se mută odată cu a contului; plafoanele rămân ale contului."""
    fisierul("conduce", 2)
    L = Lume(1, jucatori=[Directia])
    k = L.casa
    k.casier = Casieria(k)
    x = {}
    for n in (1, 2, 3, 4, 5):
        k.indrazneala, k.casier.ieri = n, None
        L.t += MIN
        k.minut(L.t)
        x[n] = k.casier.parti["directia"]["parte"]
        t = min(max(n - 1, 1), 5)
        assert k.casier._treapta(n) == t and egal(x[n], min(casier.imparte(10000.0, [k.casier.cereri["directia"]], t, None, None, n)["directia"]["parte"], 1.0))
    assert x[1] == x[2] < x[3] < x[4]


# ================= trecerea înapoi =================
def strica(*_a, **_k):
    raise RuntimeError("probă")


def evenimente(L):
    L.casa.reg.scrie()
    return [x[0] for x in L.casa.reg.c.execute("SELECT text FROM evenimente WHERE fel='casier' ORDER BY rowid")]


# direcția cere mult și e foarte sigură de ea, deci împărțirea de azi și a casierului diferă tare; plasa e bună, iar el o ține mai mare
TARE = {**DIRECTIA, "brut_usd": 60000.0, "castig_zi_usd": 300.0, "castig_studiu_usd": 9.0}


def test_inapoi_oprit():
    """La conducere, oprit două zile la rând: se dă înapoi în umbră chiar în minutul a cincea greșeală, fără salt; o repornire nu îl pune la loc, numai o hotărâre nouă."""
    F = lume(cerere=TARE)
    minute(F, 1)
    azi = parti(F)
    N = lume("conduce", cerere=TARE)
    minute(N, 3)
    k, inainte = N.casa.casier, parti(N)
    assert inainte["directia"] < azi["directia"] - 0.3       # casierul ține direcția mult mai mică
    with cu(casier, "imparte", strica):
        minute(N, 20)
        inainte = {j: min(p, azi[j]) for j, p in inainte.items()}      # oprit, dar încă la conducere: ultimele lui părți, cel mult cât dă împărțirea de până acum
        assert k.conduce and k.sir == 1 and parti(N) == inainte and evenimente(N) == ["stă până mâine: a greșit de cinci ori azi"]
        miezul(N, 20.0)
        minute(N, 3)
        assert k.conduce and k.sir == 1                      # patru greșeli a doua zi: încă nu
        minute(N, 1)
        assert not k.conduce and k.intors["zi"] == "2026-12-29" and k.oprit == "2026-12-29"
        assert evenimente(N)[1:] == ["stă până mâine: a greșit de cinci ori azi", "s-a întors singur în umbră: a stat oprit două zile la rând"]
        acum = parti(N)                                      # în sus cel mult 1/30, în jos pe loc
        assert egal(acum["directia"], inainte["directia"] + 1 / 30, 1e-6) and acum["plasa"] == min(azi["plasa"], inainte["plasa"] + 1 / 30)
        minute(N, 30)
        assert parti(N) == acum
        e = k.ecran([{"id": "plasa", "text": "Textul ei."}])
        assert e["stare"] == "umbra" and e["intors"] == {"zi": "2026-12-29", "de_ce": "a stat oprit două zile la rând"} and "stă până mâine" in e["text"]
        sir = [acum["directia"]]
        for i in range(4):                                   # socoteala lui e stricată de tot, iar împărțirea de azi tot revine, treptat; cu reporniri la mijloc, dintre care una cu direcția tăcută în primul minut
            miezul(N, 20.0)
            if i in (1, 2):
                N = lume("conduce", de_la=N, cerere=TARE, fel=DirectiaTarzie if i == 2 else Directia)
                minute(N, 1)
                assert not N.casa.casier.conduce and egal(N.casa.loc["directia"] / TARE["brut_usd"], sir[-1] + (1 / 30 if i == 1 else 1 / 30), 1e-6), i
                minute(N, 1)
            sir.append(parti(N)["directia"])
        assert all(egal(b - a, 1 / 30, 1e-6) for a, b in zip(sir, sir[1:])), sir
    k = N.casa.casier
    miezul(N, 20.0)                                          # reparat: socotește din nou, dar nu conduce
    assert k.oprit is None and not k.conduce and k.intors and k.parti
    e = k.ecran([])
    assert e["text"] == "Casierul s-a întors singur în umbră pe 29.12: a stat oprit două zile la rând. Banii se împart ca înainte de el, iar sumele urcă treptat. Conduce din nou numai la o hotărâre nouă." and len(e["text"]) < 260
    for i in range(40):
        miezul(N, 20.0)
    assert k.inapoi is None and parti(N) == azi and "urcă treptat" not in k.ecran([])["text"]      # a ajuns: de aici e chiar împărțirea de până acum
    # aceeași hotărâre în fișier: rămâne în umbră; „umbra” o șterge; altă dată sau altă treaptă: conduce din nou, de la partea adevărată, cu numărătoarea de la zero
    assert not lume("conduce", de_la=N, cerere=TARE).casa.casier.conduce
    for alt in (dict(hotarat="2027-02-10"), dict(treapta=5)):
        X = lume("conduce", de_la=N, cerere=TARE, **alt)
        x = X.casa.casier
        assert x.conduce and x.intors is None and x.sir == 0 and x.fara_zi == 0 and x.inapoi is None
        minute(X, 1)
        assert parti(X)["plasa"] <= azi["plasa"] + 1 / 30 + 1e-9 and not X.erori
    U = lume("umbra", de_la=N, cerere=TARE)
    minute(U, 1)
    assert U.casa.casier.intors is None and lume("conduce", de_la=U, cerere=TARE).casa.casier.conduce


def test_inapoi_numaratoarea():
    """Numai două zile la rând: o zi bună între ele o ia de la zero, două opriri în aceeași zi sunt una, cinci minute lente la rând fac cât cinci greșeli, iar în umbră nu se întâmplă nimic."""
    N = lume("conduce")
    minute(N, 2)
    for zi in range(6):                                      # oprit din două în două zile
        with cu(casier, "imparte", strica if zi % 2 == 0 else casier.imparte):
            minute(N, 8)
            if zi % 2 == 0:
                assert N.casa.casier.oprit and N.casa.casier.sir == 1
        miezul(N, 20.0, 5.0)
    assert N.casa.casier.conduce and N.casa.casier.intors is None
    # oprit, repornit, oprit din nou în aceeași zi: o singură zi. A doua zi, după încă o repornire: înapoi
    with cu(casier, "imparte", strica):
        for _ in range(3):
            minute(N, 6)
            assert N.casa.casier.oprit and N.casa.casier.sir == 1 and N.casa.casier.conduce
            N = lume("conduce", de_la=N)
        miezul(N, 20.0, 5.0)
        minute(N, 2)
        N = lume("conduce", de_la=N)
        minute(N, 5)
        assert N.casa.casier.intors and not N.casa.casier.conduce and N.casa.casier.sir == 2
    # prea încet, două zile la rând
    L, ceas = lume("conduce"), [0.0]
    minute(L, 2)
    bun = casier.imparte

    def incet(*a, **q):
        ceas[0] += 0.5
        return bun(*a, **q)
    with cu(casierie, "procesor", lambda: ceas[0]), cu(casier, "imparte", incet):
        minute(L, 8)
        assert L.casa.casier.conduce and L.casa.casier.sir == 1
        miezul(L, 20.0, 5.0)
        minute(L, 8)
    assert L.casa.casier.intors["de_ce"] == "a stat oprit două zile la rând"
    # în umbră: aceleași opriri, contul la cent ca fără casier; iar la preluare numărătoarea pornește de la zero
    U, F = lume(), lume()
    F.casa.casier = None
    with cu(casier, "imparte", strica):
        for _ in range(3):
            for G in (U, F):
                minute(G, 7)
                miezul(G, 20.0, 5.0)
            assert U.casa.loc == F.casa.loc
        minute(U, 7)
    u = U.casa.casier
    assert u.intors is None and u.sir == 4 and lume("conduce", de_la=U).casa.casier.sir == 0


def test_inapoi_fara_zi():
    """Plasa fără ziua scrisă două zile la rând: el nu mai vede ce aduce, deci se dă înapoi la a doua încheiere. O zi scrisă între ele sau o zi în care programul abia a mers nu se numără."""
    def zi_goala(L):                                         # gazda n-a scris nicio umbră și nicio piață cu date
        L.t = (L.t // ZI + 1) * ZI
        L.casa.minut(L.t)
    N = lume("conduce")
    k = N.casa.casier
    minute(N, 2)
    for _ in range(3):
        zi_goala(N)
        assert k.fara_zi == 1 and k.conduce
        miezul(N, 20.0, 5.0)
        assert k.fara_zi == 0
    zi_goala(N)
    N = lume("conduce", de_la=N)                             # numărătoarea trece prin repornire
    k = N.casa.casier
    assert k.fara_zi == 1
    minute(N, 1)
    zi_goala(N)
    assert not k.conduce and k.intors["de_ce"] == "plasa mare n-a avut ziua scrisă două zile la rând" and evenimente(N)[-1].startswith("s-a întors singur în umbră") and not N.erori and k.parti
    assert "plasa mare n-a avut ziua scrisă două zile la rând" in k.ecran([])["text"] and len(k.ecran([])["text"]) < 260
    # programul a mers sub o zecime din fiecare zi: lipsa rândului e firească
    L = lume("conduce")
    casierie.MINUTE_ZI = 1440
    minute(L, 3)
    for _ in range(5):
        zi_goala(L)
        minute(L, 100)
    assert L.casa.casier.conduce and L.casa.casier.fara_zi == 0
    zi_goala(L)
    minute(L, 150)
    zi_goala(L)
    assert L.casa.casier.fara_zi == 1 and L.casa.casier.conduce


def test_inapoi_cu_mana():
    """Schimbat „conduce” în „umbra” în fișier: împărțirea de până acum revine tot fără salt, trece prin reporniri, iar la capăt e chiar ea. O stare a versiunii de dinainte se citește."""
    F = lume(cerere=TARE)
    minute(F, 1)
    azi = parti(F)
    N = lume("conduce", cerere=TARE)
    for _ in range(3):
        minute(N, 2)
        miezul(N, 15.9, 9.0)
    condus = parti(N)
    assert condus["directia"] < azi["directia"] - 0.3 and condus["plasa"] > azi["plasa"]
    # starea scrisă de versiunea dinainte (fără câmpurile de acum), la conducere și în umbră
    noi = ("cerut", "intors", "inapoi", "zi_lucru", "ultima_oprire", "sir", "fara_zi")
    for rol in ("conduce", "umbra"):
        X = lume(rol, cerere=TARE)
        N.casa.reg.scrie()
        X.casa.reg, X.t = N.casa.reg, N.t
        X.casa.casier.reia({q: v for q, v in json.loads(json.dumps(N.casa.casier.stare())).items() if q not in noi})
        minute(X, 1)
        x = parti(X)
        assert not X.erori and len(X.casa.casier.zile["plasa"]) == 3 and (egal(x["directia"], condus["directia"], 1e-6) if rol == "conduce" else egal(x["directia"], condus["directia"] + 1 / 30, 1e-6)), rol
    U = lume("umbra", de_la=N, cerere=TARE, fel=DirectiaTarzie)
    minute(U, 1)
    assert egal(U.casa.loc["directia"], condus["directia"] * TARE["brut_usd"], 1e-6)      # tăcută în primul minut: rămâne unde era
    minute(U, 1)
    assert parti(U)["plasa"] == azi["plasa"] and egal(parti(U)["directia"], condus["directia"] + 1 / 30, 1e-6)      # în jos pe loc, în sus treptat
    for _ in range(3):                                       # trei reporniri în aceeași zi nu urcă de trei ori
        U = lume("umbra", de_la=U, cerere=TARE)
        minute(U, 1)
        assert egal(parti(U)["directia"], condus["directia"] + 1 / 30, 1e-6)
    k, r = U.casa.casier, []
    for i in range(30):
        miezul(U, 15.9, 9.0)
        r.append(parti(U)["directia"])
        if k.inapoi:                                         # ziua direcției se judecă la partea pe care a avut-o cu adevărat
            assert egal(k.medii["directia"][2] / k.medii["directia"][3], r[-1], 1e-6)
    assert all(0 <= b - a <= 1 / 30 + 1e-9 for a, b in zip(r, r[1:])) and k.inapoi is None and parti(U) == azi and k.intors is None and not U.erori


# ================= greșelile și încetineala =================
def test_greselile():
    """O eroare a lui nu oprește minutul contului și nu mută nimic în umbră; la conducere nimeni nu urcă; după cinci stă până a doua zi, iar o zi care nu se poate încheia se sare."""
    chemari = [0]

    def strica(*_a, **_k):
        chemari[0] += 1
        raise RuntimeError("probă")
    for rol in ("umbra", "conduce"):
        L, chemari[0] = lume(rol), 0
        minute(L, 3)
        loc, k, zi = dict(L.casa.loc), L.casa.casier, L.t // ZI
        with cu(casier, "imparte", strica):
            for _ in range(20):
                minute(L, 1)
                assert L.casa.loc == loc, rol
        L.casa.reg.scrie()
        assert chemari[0] == 5 == k.greseli and k.oprit == casierie.ziua_de(L.t) and len(L.erori) == 5 and all(u == "casierul" for u, _e in L.erori), (rol, chemari, L.erori)
        q = L.casa.reg.c.execute
        assert q("SELECT COUNT(*) FROM minute WHERE cont='curajos'").fetchone()[0] == 23 and q("SELECT COUNT(*) FROM casier_minute").fetchone()[0] == 3 and q("SELECT text FROM evenimente WHERE fel='casier'").fetchall() == [("stă până mâine: a greșit de cinci ori azi",)]
        e = k.ecran([{"id": "plasa", "text": "Textul ei."}])
        assert "stă până mâine" in e["text"] and e["motoare"] == []
        if rol == "conduce":                                 # cât stă el, împărțirea de până acum poate numai să micșoreze
            k.casa.jucatori["directia"].c = {**DIRECTIA, "castig_zi_usd": 0.0}
            minute(L, 1)
            assert L.casa.loc["directia"] == 0 and L.casa.loc["plasa"] == loc["plasa"]
            k.casa.jucatori["directia"].c = DIRECTIA
        miezul(L, 20.0, 5.0)                                 # a doua zi o ia de la capăt, cu ziua încheiată
        assert k.oprit is None and k.greseli == 0 and len(k.zile["plasa"]) == 1 and L.t // ZI == zi + 1 and k.parti["plasa"]["parte"] > 0
    # încheierea zilei se strică la mijloc de două ori, apoi merge: ziua e una singură peste tot
    L = lume()
    minute(L, 3)
    k, bun, n = L.casa.casier, casier.parere, [0]

    def uneori(*a, **q):
        n[0] += 1
        if n[0] <= 2:
            raise RuntimeError("probă")
        return bun(*a, **q)
    with cu(casier, "parere", uneori):
        miezul(L, 20.0, 5.0)
        assert k.zi == "2026-12-28" and not k.zile and k.martor["zile"] == 0
        minute(L, 3)
    L.casa.reg.scrie()
    assert k.zi == "2026-12-29" and [len(k.zile[j]) for j in ("plasa", "directia")] == [1, 1] and k.martor["zile"] == 1 and k.greseli == 0 and L.casa.reg.c.execute("SELECT COUNT(*) FROM zile_motoare").fetchone()[0] == 2
    # se strică mereu: ziua se sare, iar următoarea merge
    with cu(casier, "ziua", strica):
        miezul(L, 20.0, 5.0)
        minute(L, 9)
    assert k.oprit == "2026-12-30" == k.zi and len(k.zile["plasa"]) == 1
    miezul(L, 20.0, 5.0)
    minute(L, 1)
    miezul(L, 21.0, 5.0)
    assert [x["zi"][-2:] for x in k.zile["plasa"]] == ["28", "31"] and k.martor["zile"] == 2 and k.oprit is None
    # o împărțire fără număr nu ajunge la ordine; o stare care nu se poate scrie nu oprește scrierea contului, iar cea bună rămâne
    L = lume("conduce")
    minute(L, 2)
    k, loc, bun = L.casa.casier, dict(L.casa.loc), L.casa.casier.stare()
    with cu(casier, "imparte", lambda *a, **q: {j: {**x, "brut_usd": math.nan} for j, x in k.parti.items()}):
        minute(L, 1)
    assert L.casa.loc == loc and "fără număr" in str(L.erori[-1][1])
    k.medii["plasa"][0] = math.nan
    d = L.casa.stare()
    assert d["casier"] == bun and d["cont"] and L.erori[-1][0] == "starea casierului" and json.dumps(d, allow_nan=False)


def test_viteza():
    """Socoteala ține sub o miime de secundă pe minut; cinci lente la rând îl opresc până a doua zi, rafalele răzlețe ale calculatorului nu; una care nu se așază se oprește singură."""
    L = lume()
    k, T = L.casa.casier, []
    minut = k.minut

    def masoara(*a):
        t0 = time.thread_time()
        o = minut(*a)
        T.append(time.thread_time() - t0)
        return o
    k.minut = masoara
    for _ in range(3):
        minute(L, 300)
        miezul(L, 20.0, 5.0)
    T.sort()
    print(f"    {1000 * T[len(T) // 2]:.2f} ms de procesor pe minut")
    assert T[len(T) // 2] < 0.01 and not L.erori             # mijlociul: o rafală a calculatorului nu îl mișcă
    ceas, n, bun = [0.0], [0], casier.imparte

    def incet(cat):
        """Împărțirea ține atâtea secunde de procesor câte spune `cat(al câtelea minut)`."""
        def f(*a, **q):
            n[0] += 1
            ceas[0] += cat(n[0])
            return bun(*a, **q)
        return f
    for rol in ("umbra", "conduce"):
        L, F = lume(rol), lume(rol)
        minute(L, 3)
        minute(F, 3)
        n[0] = 0
        with cu(casierie, "procesor", lambda: ceas[0]), cu(casier, "imparte", incet(lambda i: 0.5 if i % 5 else 0.0)):      # patru rafale, apoi un minut bun: nu e vina lui
            minute(L, 60)
        minute(F, 60)
        k = L.casa.casier
        assert n[0] == 60 and k.oprit is None and not L.erori and L.casa.loc == F.casa.loc and k.parti == F.casa.casier.parti, rol
        n[0], k.lente = 0, 0
        with cu(casierie, "procesor", lambda: ceas[0]), cu(casier, "imparte", incet(lambda i: 0.5)):
            minute(L, 60)
        minute(F, 60)
        assert n[0] == 5 and k.oprit == casierie.ziua_de(L.t) and L.casa.loc == F.casa.loc and [str(e) for _u, e in L.erori] == ["socoteala a luat 500 ms, a cincea oară la rând"], (rol, n, L.erori)      # 60 de minute costă cât cinci
        assert k.ecran([])["text"] == "Casierul stă până mâine: socoteala lui a mers prea încet, de cinci ori la rând. Contul merge mai departe."
        miezul(L, 20.0, 5.0)
        assert k.oprit is None and k.lente == 0 and len(k.zile["plasa"]) == 1
    with cu(casier, "PASI_MAX", 3):
        try:
            casier.imparte(10000.0, [DIRECTIA])
        except ArithmeticError as e:
            assert "nu s-a așezat" in str(e)
        else:
            raise AssertionError("fără limită")


# ================= costul căderilor =================
def test_costul_caderilor():
    """Stă numai în blocul „caderi” din fișa plasei: schimbat acolo, fără cod, schimbă partea casierului, cererea către contul de azi, ziua rea de pe ecran și propoziția."""
    M0 = json.loads(plasa_mare.FISA.read_text(encoding="utf-8"))
    m, c = marimi(), M0["caderi"]
    assert not c["masurat"] and [round(m[i]["la_minimul_zilei"]) for i in (1, 2, 3, 4, 5, "prudent")] == [-1470, -3675, -7350, -7350, -7350, -3675 if M0["varianta_prudenta_cu_dovada_de_azi"]["usd_pe_parte"] == 7500 else round(m["prudent"]["la_minimul_zilei"])]
    assert not any(q in x for x in (M0["trepte"]["1"], M0["trepte"]["2"], M0["trepte"]["3"], M0["varianta_prudenta_cu_dovada_de_azi"]) for q in ("pierdere_zi_10_10", "la_minimul_zilei", "crestere_pct_zi", "crestere_pct_zi_daca_viul_prinde_jumatate"))      # nu mai e scris și în altă parte
    assert [round(m[i][q], 3) for i in (1, 2, 3) for q in ("crestere_pct_zi", "crestere_pct_zi_daca_viul_prinde_jumatate")] == [0.06, 0.013, 0.079, -0.006, 0.108, -0.051]      # cifrele studiului
    c.update(usd_pe_zi=1.0, masurat=True, zi_ca_10_10_la_minim_usd=3000, zi_ca_10_10_la_inchidere_usd=600)
    f = dosar() / "marimi.json"
    f.write_text(json.dumps(M0, ensure_ascii=False), encoding="utf-8")
    m2 = marimi(f)
    L, N = lume(), lume(M=m2)
    for G in (L, N):
        minute(G, 1)
    a, b = L.casa.casier, N.casa.casier
    assert b.parti["plasa"]["parte"] > 2 * a.parti["plasa"]["parte"] and egal(m2[3]["caderi_zi_usd"], 1.0) and egal(m2[1]["caderi_zi_usd"], 1.0 * m2[1]["usd_pe_parte"] / 15000) and m2[3]["pierdere_zi_10_10"] == -600
    assert a.propozitia("plasa").endswith("iar costul lor nu e încă măsurat.") and "măsurat" not in b.propozitia("plasa") and egal(N.casa.jucatori["plasa"].cerere()["pierdere_soc_usd"], 3000), (a.propozitia("plasa"), b.propozitia("plasa"))
    P, C = proces_mic(dosar(), 1)
    P.marimi_plasa = m2                                      # și propozițiile treptelor, tot de acolo
    t = ecran.treptele(P)[2]["text"]
    assert "dacă iese pe jumătate, cât s-a văzut până acum pe registrul adevărat, aduce circa 0,13% pe zi." in t and t.endswith("O zi ca 10 octombrie 2025 ar costa circa 600 USD, la ghinion 3.000."), t
    P.inchide()
    c["usd_pe_zi"] = 9.0
    f.write_text(json.dumps(M0, ensure_ascii=False), encoding="utf-8")
    G = lume(M=marimi(f))
    minute(G, 1)
    t = G.casa.casier.propozitia("plasa")
    assert "căderile i-ar lua circa 9,0 USD din cei 15,9 pe care îi așteptăm pe zi." in t, t
    # la încheierea zilei fișa se citește din nou
    with cu(plasa_mare, "marimi", marimi), cu(casierie, "marimi", lambda: marimi(f)):
        miezul(G, 10.0)
    assert egal(G.casa.casier.zile["plasa"][0]["soc"], 9.0 * 320 / 0.55, 1e-3)


# ================= ecranul =================
def test_ecranul():
    """O propoziție de motor și martorul, spus ca socoteală; română curată, fără numere stricate; dacă partea lui de ecran se strică, pagina rămâne cum era."""
    L = lume()
    minute(L, 2)
    k = L.casa.casier
    J = lambda: [{"id": j, "text": "Textul lui."} for j in L.casa.jucatori]
    o, texte = J(), []
    e = k.ecran(o)
    p = next(r["text"] for r in o if r["id"] == "plasa")
    assert re.fullmatch(r"Textul lui\. Casierul i-ar da plasei mari 3\.000 USD; azi are 12\.800: căderile i-ar lua circa 12,6 USD din cei 15,9 pe care îi așteptăm pe zi, iar costul lor nu e încă măsurat\.", p), p
    assert e["stare"] == "umbra" and "Prima zi se socotește după miezul nopții." == e["martor"]["text"] and [x["id"] for x in e["motoare"]] == ["directia", "plasa"] and e["motoare"][1]["azi_usd"] == round(L.casa.loc["plasa"])
    texte += [r["text"] for r in o] + [e["text"]]
    for i in range(3):
        miezul(L, 25.0, -40.0)
    o = J()
    e = k.ecran(o)
    m = k.martor["motoare"]["plasa"]
    p = next(r["text"] for r in o if r["id"] == "plasa")
    assert p.endswith(f"Socoteală, nu fapt: din aceleași rezultate, cu împărțirea lui ar fi adus {casierie._bani(m[0])} în 3 zile, față de {casierie._bani(m[1])} cu cea de azi."), p
    assert e["martor"]["text"].startswith("Socoteală, nu fapt: din aceleași rezultate, cu împărțirea lui contul ar fi câștigat ") and len(e["martor"]["pe_zile"]) == 3 and egal(sum(x[1] for x in e["martor"]["pe_zile"]), e["martor"]["casier_usd"], 0.02)
    texte += [r["text"] for r in o] + [e["text"], e["martor"]["text"]]
    N = lume("conduce", de_la=L)
    minute(N, 1)
    for i in range(3):
        o = J()
        e = N.casa.casier.ecran(o)
        assert e["stare"] == "conduce" and e["text"].startswith("Lucrează ")
        texte += [r["text"] for r in o] + [e["text"], e["martor"]["text"]]
        miezul(N, 40.0, 60.0)
    for t in texte:
        assert not re.search(r"ghic|garant|nan|inf\b|None|_|\{|\.\.|  |shadow|bot\b", t.lower().replace("...", "")) and t[-1] == ".", t
    # partea lui de ecran se strică: textele jucătorilor rămân, contul își scrie pagina
    o = J()
    with cu(casier, "propozitie", lambda *a, **q: 1 / 0):
        assert N.casa.casier.ecran(o) is None and o == J() and N.erori[-1][0] == "ecranul casierului"
    fisierul("umbra")
    P, C = proces_mic(dosar(), 3)
    P.minut(C.t)
    s = ecran.ecranul(P, C.t)
    assert s["casier"]["stare"] == "umbra" and "Casierul i-ar da plasei mari" in s["jucatori"][0]["text"] and json.dumps(s, allow_nan=False)
    with cu(casierie, "mii", lambda x: 1 / 0):
        s2 = ecran.ecranul(P, C.t)
    fara = lambda x: {q: v for q, v in x.items() if q not in ("casier", "jucatori", "date")}
    assert s2["casier"] is None and s2["jucatori"][0]["text"] + s["jucatori"][0]["text"][len(s2["jucatori"][0]["text"]):] == s["jucatori"][0]["text"] and "Casierul" not in s2["jucatori"][0]["text"] and fara(s2) == fara(s) and "ecranul casierului" in str(s2["date"]["erori"])
    P.inchide()


def test_treptele():
    """Ecranul treptelor: în umbră, exact cifrele de până acum; la conducere, ziua rea se socotește cu părțile casierului."""
    fisierul("umbra")
    P, C = proces_mic(dosar(), 3)
    P.minut(C.t)
    k, P.casa.casier = P.casa.casier, None
    fara = [ecran.o_zi_rea(P, n) for n in range(1, 6)]
    P.casa.casier = k
    assert [ecran.o_zi_rea(P, n) for n in range(1, 6)] == fara
    k.conduce = True
    P.minut(C.t + MIN)
    cu_el = [ecran.o_zi_rea(P, n) for n in range(1, 6)]
    assert egal(cu_el[2][1], P.casa.loc["plasa"] / 15000 * 7350, 1e-6) and all(a[1] < b[1] for a, b in zip(cu_el[1:3], fara[1:3])), (cu_el, fara)
    with cu(casier, "imparte", strica):                      # socoteala lui se strică: pagina contului se scrie oricum, cu treptele de până acum
        P._trepte = (None,)
        s = ecran.ecranul(P, C.t + MIN)
        assert [ecran.o_zi_rea(P, n) for n in range(1, 6)] == fara and s["casier"]["stare"] == "conduce" and "treptele casierului" in str(P.erori)
    P._trepte = (None,)
    a = ecran.treptele(P)                                    # părerile lui se schimbă peste noapte: treptele se socotesc din nou, chiar dacă valoarea contului a rămas
    k.pareri = {"plasa": {**casier.parere([]), "castig": 2.0, "zile": 9}}
    assert ecran.treptele(P) is a
    P.zi = "2026-12-29"
    b = ecran.treptele(P)
    assert b[2]["zi_rea_usd"] < a[2]["zi_rea_usd"] - 500
    k.conduce = False                                        # s-a dat înapoi în mijlocul zilei: treptele se socotesc din nou
    assert ecran.treptele(P) is not b and [(x["zi_rea_usd"], x["zi_rea_ghinion_usd"]) for x in ecran.treptele(P)] == [(round(-x, -1), round(-y, -1)) for x, y in fara]
    P.inchide()


def main():
    T = {k: v for k, v in globals().items() if k.startswith("test_") and callable(v)}
    alese = [n if n.startswith("test_") else "test_" + n for n in sys.argv[1:]] or list(T)
    t0 = time.time()
    for n in alese:
        t = time.time()
        T[n]()
        print(f"  ok {n[5:]} ({time.time() - t:.1f} s)", flush=True)
    print(f"OK contul curajos: casieria ({len(alese)} teste, {time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
