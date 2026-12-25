"""Brațul „Deblocările” din contul curajos: calendarul înghețat, coșul după regulă, orele de intrare și ieșire, banii la cent, finanțarea, întârzierea de cel mult două ore, registrele stricate, oprirea la 20%,
steagul, repornirea fără dubluri și legătura cu gazda. Fără rețea: piețe false, cu registre puse de mână.
Rulare: python tests/test_deblocari.py (câteva secunde). Nu depinde de ceas și nici de steagurile din rădăcină."""
import hashlib
import json
import sys
import threading
import time
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
from test_curajos import CeasFals, MARJA_10, dosar, egal, piata, pune  # noqa: E402

from pariuai.curajos import deblocari, ecran  # noqa: E402
from pariuai.curajos.deblocari import MIN, ORA, ZI, Deblocarile, calendarul, piete_cerute, zi_ms  # noqa: E402
from pariuai.curajos.flux import fise_statice  # noqa: E402
from pariuai.curajos.proces import Proces  # noqa: E402
from pariuai.curajos.registru import Registru  # noqa: E402
from pariuai.plasa.conturi import TAKER  # noqa: E402

AMPRENTA = "0e59f123c999f68aa90cacd73d04a3afb1ba1185aac2b30ce07ca50a96f5d079"
COS = ["PF_" + x + "USD" for x in "SOL ZEC HYPE XRP NEAR ADA DOGE TAO SUI STRK".split()]
REZERVE = ["PF_" + x + "USD" for x in "XMR RIVER UNI ENA LTC".split()]
EIGEN, INTRARE, T_EIGEN = "PF_EIGENUSD", zi_ms("2026-12-26"), zi_ms("2027-01-01")


class LumeD:
    """Brațul singur, pe piețe false; ora e în mâna testului."""
    def __init__(self, t, steag="1", rad=None, piete=None, date=None, reg=None):
        self.rad = rad or dosar()
        if steag is not None:
            self.steag(steag)
        self.reg = reg or Registru(self.rad / "date" / "curajos")
        self.p = piete if piete is not None else {pf: piata(pf, 40.0 if pf == EIGEN else 100.0) for pf in [EIGEN, "PF_XBTUSD", "PF_ETHUSD", *COS, *REZERVE]}
        self.D, self.t = Deblocarile(self.p, self.reg, self.rad, date), t

    def steag(self, x):
        (self.rad / "DEBLOCARI").write_text(x, encoding="utf-8")

    def pana(self, t, pas=MIN):
        """Bate ceasul din `pas` în `pas` până la ora t, inclusiv."""
        while self.t < t:
            self.t = min(self.t + pas, t)
            self.D.secunda(self.t)

    def ev(self) -> list:
        self.reg.scrie()
        return [x[0] for x in self.reg.c.execute("SELECT text FROM evenimente WHERE fel='deblocari' ORDER BY rowid")]


def pret(p, x, cant=50.0, larg=5):
    """Marcajul la x și registrul în jurul lui, cu `larg` pași de fiecare parte."""
    p.marcaj, m = x, round(x * 100)
    pune(p, {m - larg - i: cant for i in range(30)}, {m + larg + i: cant for i in range(30)})


def test_calendar():
    """Fișierul de date e cel înghețat pe 25.12.2026; are numai fapte, cu piețe pe care contul le cunoaște."""
    f = RAD / "pariuai" / "curajos" / "deblocari.json"
    b = f.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(b).hexdigest() == AMPRENTA and b"http" not in b
    d, st = calendarul(), fise_statice()
    ev = d["evenimente"]
    assert len(ev) == len({e["id"] for e in ev}) == 20 and [e["T"] for e in ev] == sorted(e["T"] for e in ev) and all(e["procent"] >= 3 and e["T"] - e["intrare"] == 6 * ZI for e in ev)
    assert {e["piata"] for e in ev} | set(d["volume"]) <= set(st["piete"]) - set(st["excluse"]) and all(len(v) == 30 for v in d["volume"].values())
    e = ev[0]
    assert e["id"] == "EIGEN 2027-01-01" and (e["intrare"], e["T"]) == (INTRARE, T_EIGEN) and list(e["cos"]) == COS and set(e["cos"].values()) == {0.1} and egal(sum(e["cos"].values()), 1.0)
    assert [x["id"] for x in ev[1:4]] == ["ONDO 2027-01-18", "KAITO 2027-01-20", "XPL 2027-01-25"] and not any("cos" in x for x in ev[1:])


def test_cos():
    """Coșul făcut după regulă e chiar cel scris; lipsesc BTC, ETH, moneda însăși și monedele din preajma propriei deblocări."""
    d = calendarul()
    L = LumeD(INTRARE - ORA)
    D, ev = L.D, {e["id"]: e for e in L.D.ev}
    fara_cos = {k: v for k, v in ev["EIGEN 2027-01-01"].items() if k != "cos"}
    assert D.ordinea(fara_cos)[:10] == D.ordinea(ev["EIGEN 2027-01-01"])[:10] == COS and D.ordinea(fara_cos)[10] == "PF_XMRUSD" and len(set(D.ordinea(ev["EIGEN 2027-01-01"]))) == len(D.ordinea(ev["EIGEN 2027-01-01"]))
    for e in D.ev:
        o = D.ordinea(e)
        assert not {e["piata"], "PF_XBTUSD", "PF_ETHUSD"} & set(o) and len(o) >= 30
    # ONDO se deblochează pe 18 ianuarie: lipsește din coșurile făcute până la 25 ianuarie inclusiv, apoi se întoarce; în al lui KAITO (13 ianuarie) lipsește XPL, la 12 zile de data lui, dar EIGEN, la 12 zile după, poate
    o = {k: set(D.ordinea(e)) for k, e in ev.items()}
    assert "PF_ONDOUSD" not in o["XPL 2027-01-25"] | o["EIGEN 2027-02-01"] and "PF_ONDOUSD" in o["XPL 2027-02-25"] and "PF_XPLUSD" not in o["KAITO 2027-01-20"] and EIGEN in o["KAITO 2027-01-20"]
    v = sorted(d["volume"][EIGEN])
    assert D.volum(EIGEN) == (v[14] + v[15]) / 2 > 20000 > D.volum("PF_KAITOUSD") and D.volum("PF_NIMICUSD") == 0.0
    D.vol["PF_NOUAUSD"] = [9e9] * 13                         # sub 14 zile de volum nu se știe încă
    assert D.volum("PF_NOUAUSD") == 0.0 and "PF_NOUAUSD" not in D.ordinea(ev["ONDO 2027-01-18"])


def test_drum():
    """De la pornire la încheiere: intră la prima secundă de după 00:00 UTC, ține șase zile, trece printr-o repornire, iese la 00:00 UTC în ziua deblocării. Banii, la cent, socotiți separat din rândul scris."""
    L = LumeD(INTRARE - 150 * MIN)
    D, e = L.D, L.p[EIGEN]
    for p in L.p.values():
        p.vol24 = 7e6
    pret(L.p["PF_SOLUSD"], 100.0, cant=0.6)                  # registru subțire: suma coboară pe două niveluri
    L.pana(INTRARE)
    assert not D.poz and D.steag and D.vol["PF_SOLUSD"][-1] == 7_000_000 and len(D.vol["PF_SOLUSD"]) == 30 and D.vol["PF_SOLUSD"][:29] == calendarul()["volume"]["PF_SOLUSD"][1:]      # ziua încheiată s-a adăugat
    assert "așteaptă; urmează EIGEN, din 26 decembrie" in D.ecran(L.t)["text"]
    L.pana(INTRARE + 1000, 500)
    z = D.poz["EIGEN 2027-01-01"]
    assert z["t"] == INTRARE + 1000 and z["intarziere_s"] == 1 and z["t_semnal"] == INTRARE and list(z["q"]) == [EIGEN, *COS] and z["pondere"] == dict.fromkeys(COS, 0.1) and z["usd"] == 1000.0
    assert egal(z["q"][EIGEN], -25.0) and all(egal(z["q"][pf], 1.0) for pf in COS) and egal(z["pret"][EIGEN], 39.95) and egal(z["pret"]["PF_ZECUSD"], 100.05) and egal(z["pret"]["PF_SOLUSD"], (0.6 * 100.05 + 0.4 * 100.06))
    com = (25 * 39.95 + 9 * 100.05 + z["pret"]["PF_SOLUSD"]) * TAKER
    assert egal(z["com"], com) and egal(D.net(), 25 * (39.95 - 40.0) - 9 * 0.05 + 100.0 - z["pret"]["PF_SOLUSD"] - com, 1e-6) and D.umpleri == 11 and D.murdar
    text = L.ev()[-1]
    assert "vinde EIGEN și cumpără câte o zecime din SOL, ZEC, HYPE, XRP, NEAR, ADA, DOGE, TAO, SUI, STRK, 1.000 USD pe fiecare parte" in text and "pe 1 ianuarie se deblochează 4% din ce circulă" in text and "întârziere" not in text
    r = L.reg.c.execute("SELECT * FROM deblocari").fetchall()
    assert len(r) == 1 and r[0][0] == "EIGEN 2027-01-01" and r[0][7] is None and r[0][12] is None      # rândul e scris de la intrare, fără ieșire
    # finanțarea: SHORT primește 1 pb pe oră la EIGEN, LONG plătește 2 pb pe oră la SOL
    e.finantare_ora, L.p["PF_SOLUSD"].finantare_ora = 1e-4, 2e-4
    L.pana(INTRARE + 10 * ORA)
    assert egal(z["fin"], 10 * (1000 * 1e-4 - 100 * 2e-4), 1e-3)
    e.finantare_ora = L.p["PF_SOLUSD"].finantare_ora = 0.0
    # repornire: starea trece prin registru, poziția se reia o singură dată
    L.reg.scrie({"deblocari": D.stare()})
    M = LumeD(L.t, rad=L.rad, piete=L.p, reg=L.reg)
    assert json.loads(json.dumps(M.D.stare())) == json.loads(json.dumps(D.stare())) and M.D.poz is not D.poz
    L, D = M, M.D
    L.pana(INTRARE + ORA * 26)
    assert len(D.poz) == 1 and D.umpleri == 11 and "ține SHORT EIGEN până pe 1 ianuarie și LONG pe câte zece monede mari; urmează ONDO, din 12 ianuarie" in D.ecran(L.t)["text"]
    pret(e, 38.0)                                            # EIGEN −5%, restul +1%: +60 USD brut
    for pf in COS:
        pret(L.p[pf], 101.0)
    L.pana(T_EIGEN - 1000)
    assert len(D.poz) == 1 and egal(D.net(), 25 * (39.95 - 38.0) + 9 * (101 - 100.05) + 101 - z["pret"]["PF_SOLUSD"] - com + z["fin"], 1e-6)
    L.pana(T_EIGEN)
    assert not D.poz and D.n == D.castigate == 1 and D.umpleri == 22
    L.reg.scrie()
    r = L.reg.c.execute("SELECT * FROM deblocari").fetchall()
    assert len(r) == 1
    r = r[0]
    P = json.loads(r[9])
    brut, rulaj = sum(q * (b - a) for _w, q, a, b in P.values()), sum(abs(q) * (a + b) for _w, q, a, b in P.values())
    assert P[EIGEN][0] == -1 and P["PF_ADAUSD"][0] == 0.1 and egal(P[EIGEN][3], 38.05) and egal(P["PF_ADAUSD"][3], 100.95) and (r[6], r[7], r[14]) == (INTRARE + 1000, T_EIGEN, "termen")
    assert egal(r[10], rulaj * TAKER, 1e-6) and egal(r[12], brut - rulaj * TAKER + r[11], 1e-6) and egal(r[12], D.bani - 1000, 1e-6) and egal(r[13], r[12] / 10, 1e-6) and 50 < r[12] < 60
    assert "iese (termen): +5" in L.ev()[-1] and "O deblocare încheiată, 1 pe plus" in D.ecran(L.t)["text"]
    L.pana(T_EIGEN + 3 * ORA)
    assert not D.poz and D.n == 1 and D.facute == ["EIGEN 2027-01-01"]      # nu mai intră o dată


def test_intarziere():
    """Aplicația pornită târziu: în două ore intră și scrie întârzierea; după două ore nu mai intră deloc."""
    L = LumeD(INTRARE + 50 * MIN)
    L.pana(INTRARE + 50 * MIN + 1000, 1000)
    z = L.D.poz["EIGEN 2027-01-01"]
    assert z["intarziere_s"] == 3001 and "a intrat cu 50 de minute întârziere" in L.ev()[-1]
    L = LumeD(INTRARE + 2 * ORA - 1000)
    L.pana(INTRARE + 2 * ORA, 1000)
    assert len(L.D.poz) == 1
    L = LumeD(INTRARE + 2 * ORA)
    L.pana(INTRARE + 2 * ORA + 1000, 1000)
    assert not L.D.poz and L.ev() == ["EIGEN 2027-01-01: nu intră; aplicația nu mergea la ora intrării"] and L.D.facute == ["EIGEN 2027-01-01"]
    L.pana(T_EIGEN + ORA)
    assert not L.D.poz and len(L.ev()) == 1
    L = LumeD(T_EIGEN + ORA)                                 # pornit după data deblocării: nu are ce face și nu scrie nimic
    L.pana(T_EIGEN + 2 * ORA)
    assert not L.D.poz and not L.ev()


def test_registre():
    """Intră numai când toate cele 11 registre sunt bune; după zece minute, moneda din coș care nu merge se înlocuiește cu următoarea."""
    L = LumeD(INTRARE)
    L.p["PF_DOGEUSD"].date_bune = False
    L.pana(INTRARE + 9 * MIN, 1000)
    assert not L.D.poz
    L.pana(INTRARE + 10 * MIN + 2000, 1000)
    z = L.D.poz["EIGEN 2027-01-01"]
    assert set(z["pondere"]) == set(COS) - {"PF_DOGEUSD"} | {"PF_XMRUSD"} and set(z["pondere"].values()) == {0.1} and egal(z["q"]["PF_XMRUSD"], 1.0) and "a intrat cu 10 minute întârziere" in L.ev()[-1]
    # moneda însăși: registru stricat, spread peste 100 pb, registru prea subțire; după două ore se lasă, cu motivul
    for strica, motiv in ((lambda p: setattr(p, "date_bune", False), "registrul EIGEN nu a fost bun"), (lambda p: pret(p, 40.0, larg=21), "registrul EIGEN nu a fost bun"), (lambda p: pret(p, 40.0, cant=0.5), "un registru era prea subțire"), (lambda p: setattr(p, "marcaj", float("nan")), "registrul EIGEN nu a fost bun")):
        L = LumeD(INTRARE)
        strica(L.p[EIGEN])
        L.pana(INTRARE + 2 * ORA + 1000, 5000)
        assert not L.D.poz and motiv in L.ev()[-1] and "nu intră" in L.ev()[-1], motiv
    L = LumeD(INTRARE)
    pret(L.p[EIGEN], 40.0, larg=21)
    L.pana(INTRARE + ORA, 5000)
    pret(L.p[EIGEN], 40.0)
    L.pana(INTRARE + ORA + 5000, 5000)
    assert L.D.poz["EIGEN 2027-01-01"]["intarziere_s"] == 3605
    # piața lipsește din flux; volum prea mic; prea puține monede pentru coș
    L = LumeD(INTRARE)
    del L.p[EIGEN]
    L.pana(INTRARE + 2 * ORA + 1000, 5000)
    assert "piața nu e în fluxul contului" in L.ev()[-1]
    L = LumeD(INTRARE)
    L.D.vol[EIGEN] = [19999] * 30
    L.pana(INTRARE + 5000, 1000)
    assert not L.D.poz and "volumul e prea mic, 19.999 USD pe zi" in L.ev()[-1] and len(L.ev()) == 1
    L = LumeD(INTRARE, piete={pf: piata(pf) for pf in [EIGEN, *COS[:9]]})
    L.pana(INTRARE + 2 * ORA + 1000, 5000)
    assert not L.D.poz and "prea puține registre bune pentru coș" in L.ev()[-1]
    # suma: cel mult 3% din volumul zilnic
    L = LumeD(INTRARE)
    L.D.vol[EIGEN] = [25000] * 30
    L.pana(INTRARE + 1000, 1000)
    z = L.D.poz["EIGEN 2027-01-01"]
    assert z["usd"] == 750.0 and egal(z["q"][EIGEN], -18.75) and egal(z["q"]["PF_SOLUSD"], 0.75)


def doua(n=3):
    """Un calendar mic: n monede care se deblochează la câte zece zile."""
    from pariuai.curajos.deblocari import INTRARE_ZILE
    ev = []
    for i in range(n):
        T = T_EIGEN + 10 * i * ZI
        ev.append({"piata": f"PF_M{i}USD", "data": time.strftime("%Y-%m-%d", time.gmtime(T // 1000)), "procent": 10.0, "primesc": "echipa", "T": T, "intrare": T - INTRARE_ZILE * ZI, "id": f"M{i}"})
    pf = [e["piata"] for e in ev] + COS
    return {"evenimente": ev, "volume_pana_la": "2026-12-23", "volume": {p: [10**6 if p in COS else 5 * 10**5] * 30 for p in pf}}, {p: piata(p) for p in pf}


def test_stop():
    """Oprirea la 20%: numai după două minute la rând; un marcaj lipsă nu hotărăște nimic. La −300 USD adunat brațul se oprește singur."""
    d, p = doua()
    L = LumeD(INTRARE, date=d, piete=p)
    L.pana(INTRARE + 1000, 1000)
    a = p["PF_M0USD"]
    pret(a, 121.0)
    L.pana(INTRARE + MIN)
    assert L.D.poz["M0"]["rau"] == 1
    pret(a, 119.0)
    L.pana(INTRARE + 2 * MIN)
    assert L.D.poz["M0"]["rau"] == 0 and L.D.poz
    pret(a, 125.0)
    a.date_bune = False                                      # registrul se reface: prețul nu se crede
    L.pana(INTRARE + 10 * MIN)
    assert L.D.poz["M0"]["rau"] == 0
    a.date_bune = True
    L.pana(INTRARE + 11 * MIN)
    assert L.D.poz
    L.pana(INTRARE + 12 * MIN)
    assert not L.D.poz and L.D.n == 1 and L.D.castigate == 0 and egal(L.D.bani - 1000, -10 * (125.05 - 99.95) - 10 * 0.10 - (999.5 + 1000.5 + 1250.5 + 999.5) * TAKER, 1e-6) and "iese (stop): −" in L.ev()[-1].replace("-", "−") and not L.D.oprit
    pret(a, 100.0)
    L.pana(d["evenimente"][1]["intrare"] + 1000)
    assert list(L.D.poz) == ["M1"]
    pret(p["PF_M1USD"], 121.0)
    L.pana(L.t + 3 * MIN)
    assert L.D.n == 2 and not L.D.poz and L.D.oprit and "s-a oprit singur la" in L.ev()[-1]
    L.pana(d["evenimente"][2]["intrare"] + ORA)
    assert not L.D.poz and "M2" not in L.D.facute and "s-a oprit singur" in L.D.ecran(L.t)["text"]


def test_steag():
    """Fără steag nu există; „0” închide ce ține; dacă fișierul dispare, nu mai intră, dar poziția merge până la data ei."""
    L = LumeD(INTRARE, steag=None)
    L.pana(INTRARE + 3 * ORA)
    assert not L.D.poz and not L.D.se_vede() and not L.ev() and not L.D.facute and piete_cerute(L.reg, L.rad, INTRARE) == set()
    L.steag("0 oprit până luni")
    assert piete_cerute(L.reg, L.rad, INTRARE) == set() and deblocari.steagul(L.rad) is False
    L.steag("1")
    assert piete_cerute(L.reg, L.rad, INTRARE) == {f"PF_{x}USD" for x in ("EIGEN", "ONDO", "KAITO", "XPL", "PYTH")} and piete_cerute(L.reg, L.rad, zi_ms("2027-06-01")) == {EIGEN, "PF_XPLUSD"}
    d, p = doua()
    L = LumeD(INTRARE, date=d, piete=p)
    L.pana(INTRARE + 1000, 1000)
    (L.rad / "DEBLOCARI").unlink()
    L.pana(d["evenimente"][0]["T"] - MIN)
    assert list(L.D.poz) == ["M0"] and L.D.se_vede() and "oprit din steag" not in L.D.ecran(L.t)["text"]
    L.reg.scrie({"deblocari": L.D.stare()})
    assert piete_cerute(L.reg, L.rad, L.t) == {"PF_M0USD", *COS}      # după o repornire fără steag, piețele poziției rămân în flux
    L.pana(d["evenimente"][1]["intrare"] + ORA)
    assert not L.D.poz and L.D.n == 1 and L.D.facute == ["M0"]
    L = LumeD(INTRARE, date=d, piete={pf: piata(pf) for pf in p})
    L.pana(INTRARE + 1000, 1000)
    L.steag("0")
    L.pana(INTRARE + MIN)
    assert not L.D.poz and "iese (oprit din steag)" in L.ev()[-1]


def test_stop_fara_date():
    """Un singur picior fără date nu mai oprește stopul: intră cu ultimul lui marcaj bun (proba judecătorului: −503 USD înainte)."""
    L = LumeD(INTRARE)
    L.pana(INTRARE + 10 * MIN)
    sol = L.p["PF_SOLUSD"]
    pret(sol, 102.0)
    L.pana(INTRARE + 11 * MIN)
    sol.date_bune, sol.marcaj = False, 7.0                   # un marcaj venit fără registru bun nu se crede
    pret(L.p[EIGEN], 47.8)                                   # −19,5%: încă nu
    L.pana(INTRARE + 20 * MIN)
    z = L.D.poz["EIGEN 2027-01-01"]
    assert z["ult"]["PF_SOLUSD"] == 102.0 and z["rau"] == 0 and egal(L.D._pierdere(z), (-25 * 7.8 + 2.0) / 1000)
    pret(L.p[EIGEN], 52.0)                                   # −30%
    L.pana(INTRARE + 22 * MIN)
    assert z["iese"]["motiv"] == "stop" and set(z["q"]) == {"PF_SOLUSD"} and egal(z["pret1"][EIGEN], 52.05)
    L.pana(INTRARE + 22 * MIN + 2 * ORA + MIN)               # SOL nu își mai revine: după două ore, ultimul marcaj bun, cu 1% pierdere, și se spune
    e = L.ev()
    assert not L.D.poz and egal(z["pret1"]["PF_SOLUSD"], 102 * 0.99) and "fără registru, socotite la ultimul marcaj cu 1% pierdere: SOL" in e[-2] and "iese (stop)" in e[-2] and "s-a oprit singur" in e[-1] and any("SOL nu are date bune de zece minute" in x for x in e)
    assert -310 < L.D.bani - 1000 < -300 and L.D.oprit is not None
    # fără niciun picior viu (legătura cu Kraken căzută) nu se hotărăște nimic
    L = LumeD(INTRARE)
    L.pana(INTRARE + 10 * MIN)
    pret(L.p[EIGEN], 52.0)
    for p in L.p.values():
        p.date_bune = False
    L.pana(INTRARE + ORA)
    assert L.D.poz["EIGEN 2027-01-01"]["rau"] == 0 and L.D.poz["EIGEN 2027-01-01"]["iese"] is None


def test_registru_subtire():
    """Nu ia oricât de jos din registru: la peste 1% de mijloc așteaptă; la ieșire, după două ore iese oricum (proba judecătorului: 80 USD la vârf, restul cu 20% mai jos)."""
    def subtire(p, x):
        m, p.marcaj = round(x * 100), x
        pune(p, {m - 5: 2.0, round(m * .8): 500.0}, {m + 5: 2.0, round(m * 1.2): 500.0})
    L = LumeD(INTRARE)
    subtire(L.p[EIGEN], 40.0)
    L.pana(INTRARE + 30 * MIN, 5000)
    assert not L.D.poz and "prea subțire" in L.D.ecran(L.t)["text"]
    pret(L.p[EIGEN], 40.0)
    L.pana(INTRARE + 30 * MIN + 5000, 5000)
    assert egal(L.D.poz["EIGEN 2027-01-01"]["pret"][EIGEN], 39.95)
    L.pana(T_EIGEN - MIN)
    subtire(L.p[EIGEN], 40.0)
    L.pana(T_EIGEN + 2 * ORA)
    z = L.D.poz["EIGEN 2027-01-01"]
    assert set(z["q"]) == {EIGEN}                            # coșul e închis; EIGEN așteaptă
    L.pana(T_EIGEN + 2 * ORA + MIN)
    assert not L.D.poz and egal(z["pret1"][EIGEN], (2 * 40.05 + 23 * 48.0) / 25) and not z["socotite"]
    # dacă registrul își revine între timp, iese la prețul lui
    L = LumeD(INTRARE)
    L.pana(T_EIGEN - MIN)
    subtire(L.p[EIGEN], 40.0)
    L.pana(T_EIGEN + ORA)
    z = L.D.poz["EIGEN 2027-01-01"]
    pret(L.p[EIGEN], 40.0)
    L.pana(T_EIGEN + ORA + MIN)
    assert not L.D.poz and egal(z["pret1"][EIGEN], 40.05)


def test_finantare_dupa_oprire():
    """După o oprire de opt ore, finanțarea ei vine din istoricul bursei; până vine tickerul nu se socotește nimic cu rata zero; fără istoric, cu rata de acum."""
    cereri, poarta = [], threading.Event()

    def get(url):
        poarta.wait(10)
        cereri.append(url)
        if "SOL" in url:
            raise OSError("fără internet")
        r = [{"timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime((INTRARE + i * ORA) // 1000)), "fundingRate": 1.0, "relativeFundingRate": 1e-4 if i != 3 else 5e-4} for i in range(-5, 30)]
        return {"rates": r if "EIGEN" in url else [{**x, "relativeFundingRate": 0.0} for x in r]}
    L = LumeD(INTRARE)
    L.pana(INTRARE + 2 * ORA + 30 * MIN)
    z = L.D.poz["EIGEN 2027-01-01"]
    assert z["fin"] == 0.0
    L.reg.scrie({"deblocari": L.D.stare()})
    for p in L.p.values():
        p.t_marcaj, p.finantare_ora = 0, 0.0                 # abia repornit: marcaje din registru, niciun ticker
    t1 = INTRARE + 10 * ORA + 30 * MIN
    M = LumeD(t1, rad=L.rad, piete=L.p, reg=L.reg)
    M.D._get = get
    M.pana(t1 + 3 * MIN)
    z = M.D.poz["EIGEN 2027-01-01"]
    assert z["fin"] == 0.0 and not cereri and z["t_fin"][EIGEN] == INTRARE + 2 * ORA + 30 * MIN
    for pf, p in L.p.items():
        p.t_marcaj, p.finantare_ora = 1, 2e-4 if pf in (EIGEN, "PF_SOLUSD") else 0.0
    M.pana(t1 + 4 * MIN)
    assert z["fin"] == 0.0 and list(M.D._istoric.values()) == [None] * 11      # cererile sunt pe drum, în alte fire; gazda nu a așteptat
    poarta.set()
    for _ in range(500):
        if None not in M.D._istoric.values():
            break
        time.sleep(0.01)
    M.pana(t1 + 5 * MIN)
    # EIGEN: 2:30–10:35 = 8 ore și 5 minute; ora 3 la 5 pb, restul la 1 pb (SHORT încasează). SOL, fără istoric: aceleași ore la rata de acum, 2 pb (LONG plătește)
    ore = 8 + 5 / 60
    assert egal(z["fin"], 1000 * (1e-4 * (ore - 1) + 5e-4) - 100 * 2e-4 * ore, 1e-6) and len(cereri) == 11 and all(x.startswith("https://futures.kraken.com/derivatives/api/v3/historical-funding-rates?symbol=PF_") for x in cereri)
    M.pana(t1 + 65 * MIN)
    assert egal(z["fin"], 1000 * (1e-4 * (ore - 1) + 5e-4 + 2e-4) - 100 * 2e-4 * (ore + 1), 1e-6) and len(cereri) == 11      # mai departe, rata vie


def test_lichidare():
    """EIGEN +150% dintr-o dată: brațul e lichidat, iar pierderea nu trece de cei 1.000 USD (proba judecătorului: −1.506 USD înainte)."""
    L = LumeD(INTRARE)
    L.pana(INTRARE + 10 * MIN)
    pret(L.p[EIGEN], 100.0, larg=5)
    L.pana(INTRARE + 10 * MIN + 1000, 1000)
    assert L.D.poz                                           # o secundă nu ajunge: poate fi un marcaj greșit
    L.pana(INTRARE + 10 * MIN + 2000, 1000)
    L.reg.scrie()
    r = L.reg.c.execute("SELECT net_usd, net_pct, motiv FROM deblocari").fetchone()
    assert not L.D.poz and r == (-1000.0, -100.0, "lichidare") and L.D.bani == 0.0 and L.D.oprit and "iese (lichidare): -1000.00 USD" in L.ev()[-2] and egal(L.D.net(), -1000.0)
    # o secundă cu marcaj greșit nu lichidează
    L = LumeD(INTRARE)
    L.pana(INTRARE + 10 * MIN)
    for x in (100.0, 40.0, 100.0, 40.0):
        L.p[EIGEN].marcaj = x
        L.pana(L.t + 1000, 1000)
    assert len(L.D.poz) == 1 and L.D.n == 0


def test_iesire_grea():
    """La ieșire, fiecare registru bun se închide pe loc; cele stricate așteaptă, cele cu spread mare cel mult 30 de minute, iar un contract dispărut se socotește după două ore, la ultimul marcaj, cu 1% pierdere."""
    d, p = doua(1)
    L = LumeD(INTRARE, date=d, piete=p)
    L.pana(INTRARE + 1000, 1000)
    T = d["evenimente"][0]["T"]
    L.pana(T - MIN)
    pret(p["PF_SOLUSD"], 100.0, larg=80)
    p["PF_ZECUSD"].date_bune = False
    adio = p.pop("PF_XRPUSD")
    L.pana(T, 1000)
    z = L.D.poz["M0"]
    assert set(z["q"]) == {"PF_SOLUSD", "PF_ZECUSD", "PF_XRPUSD"} and L.D.umpleri == 19
    L.reg.scrie({"deblocari": L.D.stare()})                  # repornire în mijlocul ieșirii
    L = LumeD(L.t, rad=L.rad, piete=p, reg=L.reg, date=d)
    L.pana(T + 29 * MIN)
    assert len(L.D.poz["M0"]["q"]) == 3
    p["PF_ZECUSD"].date_bune = True
    L.pana(T + 31 * MIN)
    z = L.D.poz["M0"]
    assert set(z["q"]) == {"PF_XRPUSD"} and egal(z["pret1"]["PF_SOLUSD"], 99.2)
    L.pana(T + 2 * ORA + MIN)
    assert not L.D.poz and L.D.n == 1 and L.D.umpleri == 22
    L.reg.scrie()
    P = json.loads(L.reg.c.execute("SELECT picioare FROM deblocari").fetchone()[0])
    assert egal(P["PF_XRPUSD"][3], 0.99 * adio.marcaj)


def test_volume():
    """Volumul zilei încheiate se adaugă numai în primele zece minute ale zilei și numai după ce au venit tickerele; un calendar înghețat din nou aduce volumele lui."""
    L = LumeD(INTRARE - 2 * ORA)
    v0 = {k: list(v) for k, v in L.D.vol.items()}
    L.pana(INTRARE - MIN)
    assert L.D.vol == v0
    L.pana(INTRARE + 3 * MIN)
    assert L.D.vol == v0 and L.D.zi == INTRARE // ZI - 1     # tickerele nu au venit
    for p in L.p.values():
        p.vol24 = 123456.7
    L.pana(INTRARE + 4 * MIN)
    assert L.D.zi == INTRARE // ZI and L.D.vol["PF_SOLUSD"] == v0["PF_SOLUSD"][1:] + [123457] and L.D.vol["PF_ONDOUSD"] == v0["PF_ONDOUSD"]      # ONDO nu e în lumea asta mică
    L.pana(INTRARE + ZI - MIN)
    assert L.D.vol["PF_SOLUSD"][-2] != 123457
    L.reg.scrie({"deblocari": L.D.stare()})
    M = LumeD(INTRARE + ZI + 3 * ORA, rad=L.rad, piete=L.p, reg=L.reg)      # pornit la 03:00: ziua de ieri rămâne nenumărată, fiindcă tickerul ar arăta alte 24 de ore
    M.pana(INTRARE + ZI + 4 * ORA)
    assert M.D.vol == L.D.vol and M.D.zi == INTRARE // ZI + 1
    d = calendarul()
    d["volume_pana_la"], d["volume"] = "2027-01-20", {pf: [5] * 30 for pf in d["volume"]}
    assert Deblocarile(L.p, L.reg, L.rad, d).vol["PF_SOLUSD"] == [5] * 30


def test_in_gazda():
    """Cu steagul în rădăcină, gazda aduce EIGEN în flux oricât de mic i-ar fi volumul, brațul intră din piețele ei, contul curajos rămâne neatins, iar după repornire poziția e una singură."""
    st = fise_statice()
    I = [{"symbol": s, "tickSize": 0.01, "contractValueTradePrecision": 2, "tradeable": True, "marginSchedules": {"europa": {"retail": MARJA_10}}} for s in st["piete"]]
    T = [{"symbol": s, "volumeQuote": 1000.0 if s in (EIGEN, "PF_KAITOUSD", "PF_PYTHUSD") else 5e6, "bid": 9.99, "ask": 10.01} for s in st["piete"]]

    def get(url, _t=0):
        return {"instruments": I} if url.endswith("instruments") else {"tickers": T}
    # „adv” din fișă e sub prag și la EIGEN; fără steag lipsește
    r = dosar()
    P = Proces(r / "date" / "curajos", ceas=CeasFals(INTRARE - ORA), get=get, jucatori=())
    assert EIGEN not in P.piete and not P.deblocari.se_vede() and "deblocari" not in {u["id"] for u in ecran.ecranul(P, P.ceas.t)["umbre"]}
    P.inchide()
    r = dosar()
    (r / "DEBLOCARI").write_text("1", encoding="utf-8")

    def porneste(t):
        P = Proces(r / "date" / "curajos", ceas=CeasFals(t), get=get, jucatori=())
        for pf, p in P.piete.items():
            p.marcaj, p.t_marcaj, p.sigma, p.baza, p.date_bune = 100.0, t, 10.0, 0.0, True
            pret(p, 100.0)
        return P
    P = porneste(INTRARE - 2000)
    assert {EIGEN, "PF_KAITOUSD", "PF_ONDOUSD", "PF_XPLUSD", "PF_PYTHUSD", *COS} <= set(P.piete) and P.deblocari.se_vede()
    for i in range(5):
        P.ceas.t = INTRARE - 2000 + 1000 * i
        P.deblocari.secunda(P.ceas.t)
    assert list(P.deblocari.poz) == ["EIGEN 2027-01-01"] and P.casa.cont.valoare == 10000.0 and not P.casa.cont.poz
    # o scriere nereușită nu pierde poziția: se scrie data viitoare
    vechi, P.reg.scrie = P.reg.scrie, lambda *a, **k: (_ for _ in ()).throw(OSError("disc ocupat"))
    try:
        P.scrie(P.ceas.t)
        raise AssertionError("trebuia să se plângă")
    except OSError:
        pass
    P.reg.scrie = vechi
    assert P.deblocari.murdar
    # o greșeală în rândul unui braț nu îngheață pagina contului: rândul lipsește, eroarea se notează
    for b in (P.gemenii, P.deblocari):
        b.ecran = lambda t: 1 / 0
    d = ecran.ecranul(P, P.ceas.t)
    assert not {"gemenii", "deblocari"} & {u["id"] for u in d["umbre"]} and d["curba"][-1][1] == 10000.0 and sum("ecranul brațului" in x for x in P.erori) == 2
    del P.gemenii.ecran, P.deblocari.ecran
    P.erori.clear()
    # nici o greșeală în starea lui nu oprește scrierea contului
    P.deblocari.stare = lambda: 1 / 0
    P.ceas.t += 1000
    P.scrie(P.ceas.t)
    assert P.reg.ia("general")["viu_la"] == P.ceas.t and json.loads((r / "date" / "curajos" / "stare.json").read_text(encoding="utf-8")) and P.deblocari.murdar and "Deblocările: ZeroDivisionError" in P.erori[-1]
    del P.deblocari.stare
    P.erori.clear()
    P.scrie(P.ceas.t)
    assert not P.deblocari.murdar
    d = json.loads((r / "date" / "curajos" / "stare.json").read_text(encoding="utf-8"))
    u = d["umbre"][-1]
    assert u["id"] == "deblocari" and u["nume"] == "Deblocările" and u["umpleri"] == 11 and "ține SHORT EIGEN până pe 1 ianuarie" in u["text"] and not P.erori
    s = json.loads(json.dumps(P.deblocari.stare()))
    del P                                                    # oprire bruscă: fără inchide()
    P = porneste(INTRARE + 60 * MIN)
    assert json.loads(json.dumps(P.deblocari.stare())) == s and EIGEN in P.piete
    for i in range(300):
        P.ceas.t += 1000
        P.secunda(P.ceas.t)
    assert len(P.deblocari.poz) == 1 and P.deblocari.umpleri == 11 and not P.erori
    P.inchide()
    (r / "DEBLOCARI").unlink()                               # fără steag, piețele poziției tot rămân
    P = porneste(T_EIGEN - 2000)
    assert {EIGEN, *COS} <= set(P.piete) and "PF_PYTHUSD" not in P.piete
    for _ in range(4):
        P.ceas.t += 1000
        P.secunda(P.ceas.t)
    assert not P.deblocari.poz and P.deblocari.n == 1 and P.reg.c.execute("SELECT count(*) FROM deblocari").fetchone()[0] == 1 and not P.erori
    P.inchide()


def main():
    t0, n = time.time(), 0
    for nume, f in list(globals().items()):
        if nume.startswith("test_") and callable(f):
            if len(sys.argv) > 1 and not any(a in nume for a in sys.argv[1:]):
                continue
            t = time.time()
            f()
            n += 1
            print(f"  {nume}: {time.time() - t:.1f} s", flush=True)
    print(f"test_deblocari: {n} teste trec ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
