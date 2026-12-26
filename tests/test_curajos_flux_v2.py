"""Contul curajos pe fluxul Kraken nou (`pariuai/curajos/flux_v2.py`): traducerea în amândouă sensurile, registrul tăiat la adâncime, suma de control, căderile, piețele venite și plecate din mers, alegerea fluxului.
Fără rețea: o bursă falsă care vorbește v2 și, la sfârșit, un server pe calculatorul acesta. Mesajele adevărate sunt cele primite de sonda din 25.12.2026."""
import asyncio
import json
import os
import queue
import random
import socket
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
for _k in ("NO_PROXY", "no_proxy"):
    os.environ[_k] = "127.0.0.1,localhost"
import test_curajos as TC  # noqa: E402
from flux_curajos import CeasFals, Flux, reia  # noqa: E402
from pariuai.curajos import flux, flux_v2 as V  # noqa: E402
from pariuai.curajos.flux import FluxViu  # noqa: E402
from pariuai.plasa import fluxuri as fx  # noqa: E402
from pariuai.wsfeed import VECHI_PANA, VECHI_PANA_LA, WS_URL_NOU, suma_carte  # noqa: E402

A, B = "PF_AUSD", "PF_BUSD"
VIU = {                                                      # primite pe viu, 25.12.2026, 01:46
    "carte": '{"channel":"book","type":"snapshot","data":[{"symbol":"PF_ZECUSD","bids":[{"price":809.17,"qty":0.42},{"price":809.15,"qty":0.55},{"price":809.11,"qty":0.89},{"price":809.02,"qty":1.26},{"price":809.01,"qty":2.19},'
             '{"price":809.00,"qty":1.87},{"price":808.94,"qty":5.69},{"price":808.93,"qty":140.18},{"price":808.91,"qty":0.01},{"price":808.82,"qty":1.24}],"asks":[{"price":809.64,"qty":3.37},{"price":809.65,"qty":7.50},'
             '{"price":809.66,"qty":1.81},{"price":809.67,"qty":1.99},{"price":809.73,"qty":1.02},{"price":809.77,"qty":0.90},{"price":809.83,"qty":0.26},{"price":809.84,"qty":0.02},{"price":809.86,"qty":0.50},'
             '{"price":809.87,"qty":3.27}],"checksum":1968924441,"timestamp":"2026-12-24T23:46:00.583266126Z"}]}',
    "schimbare": '{"channel":"book","type":"update","data":[{"symbol":"PF_ZECUSD","checksum":2943191129,"timestamp":"2026-12-24T23:46:00.586952544Z","bids":[],"asks":[{"price":809.65,"qty":0.00},{"price":809.90,"qty":3.10}]}]}',
    "tranzactie": '{"channel":"trade","type":"update","data":[{"symbol":"PF_XBTUSD","side":"sell","price":49274,"qty":0.0021,"ord_type":"limit","trade_id":119049689,"timestamp":"2026-12-24T23:46:00.605257607Z"}]}',
    "tranzactie_v1": '{"product_id":"PF_XBTUSD","feed":"trade","uid":"ce7669ce-06cb-4c32-899b-090bb2421c3f","side":"sell","type":"fill","time":1798155960605,"qty":0.0021,"price":49274.0,"seq":1435409}',
    "ticker": '{"channel":"ticker","type":"update","data":[{"symbol":"PF_MOGUSD","timestamp":"2026-12-24T23:46:01.003733772Z","volume":165591096000,"volume_quote":8884.106547979999959352,"suspended":false,"bid":0.00000005546,'
              '"ask":0.00000005557,"last":0.00000005483,"low":0.00000005211,"high":0.00000005513,"open":0.00000005240,"mark":0.00000005552,"premium":0.117223,"bid_qty":276846000,"ask_qty":4974527000,"vwap":0.0000000536508711,'
              '"change":0.00000000243,"change_pct":4.6400,"open_interest":504078950000.00000000000,"funding_rate":0.000000000009401842,"funding_rate_prediction":0.000000000008499886,"relative_funding_rate":0.000171410066666667,'
              '"relative_funding_rate_prediction":0.000153289191666667,"trades":49,"next_funding_rate_time":"2026-12-25T00:00:00.000000000Z"}]}'}


def rfc(t):
    return datetime.fromtimestamp(t // 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + f".{t % 1000:03d}257607Z"


class Bursa:
    """Ține registrele întregi și spune în v2 numai ce se vede la adâncimea cerută. Nivelurile împinse afară nu se anunță, cele intrate da, ca în mesajele adevărate. Prețurile sunt în pași."""

    def __init__(self, adancime=500, zp=2, zq=2):
        self.ad, self.zp, self.zq, self.R, self.strica = adancime, zp, zq, {}, 0

    def pune(self, s, m=10000, n=30, cant=50.0):
        self.R[s] = ({m - 5 - i: cant for i in range(n)}, {m + 5 + i: cant for i in range(n)})

    def vede(self, s, i):
        return sorted(self.R[s][i].items(), reverse=i == 0)[:self.ad]

    def text(self, L):
        return [(f"{P / 10 ** self.zp:.{self.zp}f}", f"{q:.{self.zq}f}") for P, q in L]

    def mesaj(self, tip, s, t, b, a):
        lat = lambda L: "[" + ",".join(f'{{"price":{p},"qty":{q}}}' for p, q in self.text(L)) + "]"
        suma = suma_carte(self.text(self.vede(s, 1)[:10]), self.text(self.vede(s, 0)[:10])) ^ self.strica
        return f'{{"channel":"book","type":"{tip}","data":[{{"symbol":"{s}","bids":{lat(b)},"asks":{lat(a)},"checksum":{suma},"timestamp":"{rfc(t)}"}}]}}'

    def instantaneu(self, s, t):
        return self.mesaj("snapshot", s, t, self.vede(s, 0), self.vede(s, 1))

    def schimba(self, s, t, L):
        """L = [(0 cumpărări | 1 vânzări, preț, cantitate)]. None dacă la adâncimea cerută nu se vede nimic."""
        era = [dict(self.vede(s, i)) for i in (0, 1)]
        for i, P, q in L:
            if q > 0:
                self.R[s][i][P] = q
            else:
                self.R[s][i].pop(P, None)
        ies = [[(P, 0) for P in era[i] if P not in self.R[s][i]] + [(P, q) for P, q in self.vede(s, i) if era[i].get(P) != q] for i in (0, 1)]
        return self.mesaj("update", s, t, *ies) if any(ies) else None

    @staticmethod
    def tranzactie(s, t, parte, pret, cant, nr, **k):
        return json.dumps({"channel": "trade", "type": "update", "data": [{"symbol": s, "side": parte, "price": pret, "qty": cant, "ord_type": "limit", "trade_id": nr, "timestamp": rfc(t), **k}]})

    @staticmethod
    def ticker(s, t, mark, tip="update", **k):
        return json.dumps({"channel": "ticker", "type": tip, "data": [{"symbol": s, "timestamp": rfc(t), "mark": mark, "relative_funding_rate": 0.0, "volume_quote": 1e6, "suspended": False, **k}]})


class Gazda:
    """Ține minte tot ce îi spune fluxul."""
    dosar = None

    def __init__(self):
        self.ev = []

    def intors(self, p, t, tranz):
        self.ev.append(("intors", p.simbol, list(tranz)))
        return 0, 0.0, 0

    def __getattr__(self, nume):
        return lambda *a: self.ev.append((nume, *[getattr(x, "simbol", x) for x in a]))

    def ia(self, *nume):
        L = [x for x in self.ev if x[0] in nume]
        self.ev.clear()
        return L


class Leg:
    """O legătură falsă: ține minte cererile."""
    sus, reconectari, mesaje, octeti, ultima_eroare, oprire, name = True, 0, 0, 0, "", threading.Event(), "falsă"

    def __init__(self, name):
        self.cereri, self.taieri, self.name = [], [], name

    def trimite(self, d):
        self.cereri.append(d)
        return True

    def rupe(self, motiv):
        self.taieri.append(motiv)

    def ia(self):
        L, self.cereri = [(d["method"], d["params"]["channel"], d["params"]["symbol"]) for d in self.cereri if "params" in d], []
        return L


def lume(nume=(A, B), adancimi=(500, 100, 25, 10), t0=TC.T0, niveluri=30):
    """Fluxul contului cu traducătorul lui, fără rețea: `L.t(text)` și `L.b(text)` sunt mesaje sosite pe cele două legături."""
    C, g = CeasFals(t0), Gazda()
    f = FluxViu({s: TC.piata(s) for s in nume}, g, C)
    v = f.kr = V.FluxV2(f.coada, "ws://fals", f._aboneaza, adancimi=adancimi)
    v.t, v.b = Leg("t"), Leg("b")

    def goleste():
        while not f.coada.empty():
            f.mesaj(f.coada.get(), C.t)
        f.goleste_schimbarile(C.t)

    class L:
        cont, trad, ceas, gazda, bursa = f, v, C, g, Bursa(adancimi[0])

        @staticmethod
        def t(x):
            v._de_la_t(("K", x) if isinstance(x, str) else x)
            goleste()

        @staticmethod
        def b(x):
            v.viu = time.monotonic()                         # aici nu bate niciun puls: pe un calculator ocupat cartea l-ar aștepta degeaba
            v._de_la_b(("KC", x) if isinstance(x, str) else x)
            goleste()

        @staticmethod
        def leaga():
            """Legătura tranzacțiilor s-a deschis; contul se abonează."""
            L.t(("K", None, "sus", ""))
            f._aboneaza(v)
            goleste()

        @staticmethod
        def la_fel(s, bursa=None):
            """Registrul contului e exact ce se vede la bursă."""
            c, U = f.piete[s].carte, bursa or L.bursa
            return c.ok and c.b == dict(U.vede(s, 0)) and c.a == dict(U.vede(s, 1)) and (c.bb, c.ba) == (max(c.b, default=0), min(c.a, default=0))
    for s in nume:
        L.bursa.pune(s, n=niveluri)
    return L


def porneste(**k):
    L = lume(**k)
    L.leaga()
    for s in L.cont.piete:
        L.t(L.bursa.ticker(s, L.ceas.t, 100.0, "snapshot"))
        L.b(L.bursa.instantaneu(s, L.ceas.t))
        assert L.la_fel(s)
    L.trad.t.ia(), L.trad.b.ia(), L.gazda.ev.clear()
    return L


def test_mesajele_adevarate():
    """Suma de control iese pe registrul și pe schimbarea primite de la bursă; aceeași tranzacție, spusă de cele două fluxuri, ajunge la fel la cont; tickerul dă exact ce citește `_ticker`."""
    L = lume(("PF_ZECUSD", "PF_XBTUSD", "PF_MOGUSD"), adancimi=(10,))
    L.leaga()
    L.b(VIU["carte"])
    c = L.cont.piete["PF_ZECUSD"].carte
    assert (len(c.b), len(c.a), c.bb, c.ba, c.ts) == (10, 10, 80917, 80964, 1798155960583)
    L.b(VIU["schimbare"])
    assert L.trad.sume == [2, 0] and 80965 not in c.a and c.a[80990] == 3.10 and len(c.a) == 10 and c.ts == 1798155960586 and L.cont.n["resincronizari"] == 0
    L.gazda.ev.clear()
    p = L.cont.piete["PF_XBTUSD"]
    p.pas = p.carte.pas = 1.0
    L.t(VIU["tranzactie"])
    L.cont.mesaj(("K", VIU["tranzactie_v1"]), L.ceas.t)
    a, b = L.gazda.ia("tranzactie")
    assert a[:-1] == b[:-1] == ("tranzactie", "PF_XBTUSD", L.ceas.t, False, 49274, 0.0021, 1798155960605) and (a[-1], b[-1]) == (None, "fill")
    L.t(VIU["ticker"])
    p = L.cont.piete["PF_MOGUSD"]
    assert (p.marcaj, p.finantare_ora, p.vol24, p.suspendata) == (5.552e-08, 0.000171410066666667, 8884.10654798, False) and p.t_marcaj == L.ceas.t
    assert V._ms("2026-12-24T23:46:00Z") == V._ms("2026-12-24T23:46:00.0004Z") == 1798155960000 and V._ms("2026-12-24T23:46:00.5Z") == 1798155960500
    # lichidările și blocurile, dacă bursa le spune vreodată; ce nu spune rămâne necunoscut
    assert [V._fel(x) for x in ({"ord_type": "limit"}, {"ord_type": "market"}, {}, {"ord_type": "liquidation"}, {"type": "partialLiquidation"}, {"ord_type": "block"}, {"ord_type": "stop-loss"})] == [
        None, None, None, "liquidation", "liquidation", "block", None]
    L.t(VIU["ticker"].replace('"funding_rate":0.000000000009401842,', "").replace('"relative_funding_rate":0.000171410066666667,', ""))
    assert p.finantare_ora == 0.000171410066666667           # lipsă nu înseamnă zero


def test_cererile():
    """Cererile contului, în limba nouă: tickerul și tranzacțiile pe o legătură, cartea pe cealaltă."""
    L = lume()
    assert L.trad.trimite({"event": "subscribe", "feed": "heartbeat"}) is True and not L.trad.t.cereri
    L.leaga()
    assert L.trad.t.cereri == [{"method": "subscribe", "params": {"channel": c, "asset_class": "derivatives", "symbol": [A, B], "snapshot": True}, "req_id": i} for i, c in ((1, "ticker"), (2, "trade"))]
    assert L.trad.b.cereri == [{"method": "subscribe", "params": {"channel": "book", "asset_class": "derivatives", "symbol": [A, B], "depth": 500, "snapshot": True}, "req_id": 3}]


def test_taierea_la_adancime():
    """Registrul contului e, la fiecare mesaj, exact ce arată bursa la adâncimea cerută, deși nivelurile împinse afară nu le anunță nimeni; numerele de ordine nu sar."""
    r = random.Random(7)
    for ad in (10, 25, 100):
        L = porneste(nume=(A,), adancimi=(ad,), niveluri=2 * ad)
        m, mesaje, afara = 10000, 0, 0
        for k in range(1500):
            L.ceas.t += 5
            m += r.choice((-1, 0, 0, 0, 1))
            R, S = L.bursa.R[A], []
            for _ in range(r.randint(1, 6)):
                i = r.randint(0, 1)
                P = m + (1 if i else -1) * int(1 + r.expovariate(3 / ad))
                S.append((i, P, r.choice((0, 0, round(r.uniform(0.01, 90), 2)))))
            S += [(0, P, 0) for P in R[0] if P >= m] + [(1, P, 0) for P in R[1] if P <= m]      # prețul trece: nimic nu rămâne încrucișat
            plin = len(R[0]) > ad or len(R[1]) > ad
            x = L.bursa.schimba(A, L.ceas.t, [y for y in S if (y[1] < m if y[0] == 0 else y[1] > m) or y[2] == 0])
            if x:
                mesaje, afara = mesaje + 1, afara + plin
                L.b(x)
            c = L.cont.piete[A].carte
            assert L.la_fel(A) and len(c.b) <= ad and len(c.a) <= ad, (ad, k)
        assert L.trad.sume == [mesaje + 1, 0] and L.cont.n["resincronizari"] == 0 and mesaje > 1000 and afara > 300, (ad, mesaje, afara)


def test_suma_gresita():
    """O sumă care nu iese nu ajunge în registrul contului: el vede un gol și cere registrul din nou. Dacă nici două instantanee la rând nu ies, socoteala sumei e de vină, iar piața merge fără ea."""
    L = porneste()
    f, v = L.cont, L.trad
    v.cerut_la.clear()                                       # au trecut 5 secunde de la abonare
    L.bursa.strica = 1
    L.b(L.bursa.schimba(A, L.ceas.t, [(0, 9999, 7.0)]))
    assert f.n["resincronizari"] == 1 and not f.piete[A].carte.ok and f.piete[B].carte.ok and v.b.ia() == [("unsubscribe", "book", [A]), ("subscribe", "book", [A])] and v.carti[A] is None
    L.b(L.bursa.schimba(A, L.ceas.t, [(0, 9998, 7.0)]))        # rest din abonarea veche
    assert not f.piete[A].carte.ok and v.sume == [2, 1]
    L.bursa.strica = 0
    L.b(L.bursa.instantaneu(A, L.ceas.t))
    assert L.la_fel(A) and f.piete[A].carte.b[9999] == 7.0
    # din nou, imediat: bursa nu e întrebată mai des de o dată la 5 secunde; contul cere iar după zece
    L.bursa.strica = 1
    L.b(L.bursa.schimba(A, L.ceas.t, [(0, 9999, 8.0)]))
    assert v.carti[A] is None and v.b.ia() == [] and f.n["resincronizari"] == 2
    v.cerut_la.clear()
    f.k_sus, f.sec = True, L.ceas.t // 1000 - 1
    L.ceas.t += 10001
    f.bate(L.ceas.t)
    assert v.b.ia()[-1] == ("subscribe", "book", [A])
    # suma nu mai iese deloc: al doilea instantaneu trece fără ea, iar un registru încrucișat tot nu trece
    for k in range(2):
        assert not f.piete[A].carte.ok
        L.b(L.bursa.instantaneu(A, L.ceas.t))
    assert L.la_fel(A) and v.fara_suma == {A} and sum("suma de control" in str(x) for x in L.gazda.ev) == 1
    L.b(L.bursa.schimba(A, L.ceas.t, [(0, 9999, 9.0)]))
    assert L.la_fel(A)
    n = f.n["resincronizari"]
    L.b(L.bursa.schimba(A, L.ceas.t, [(0, 10006, 9.0)]))
    assert f.n["resincronizari"] == n + 1 and not f.piete[A].carte.ok


def test_adancimea():
    """Adâncimea refuzată sau prea mare pentru calculatorul acesta coboară singură, cu un rând în jurnal; o piață refuzată nu le încurcă pe celelalte."""
    L = porneste()
    v = L.trad
    refuz = lambda s, e, canal="book": json.dumps({"method": "subscribe", "error": e, "success": False, "result": {"channel": canal, "symbol": s, "depth": 500}})
    v.b.sus = True
    for _ in range(2):
        L.b(refuz("PF_NUUSD", "Currency pair not supported"))
    er = [x for x in L.gazda.ia("eroare")]
    assert len(er) == 1 and "PF_NUUSD" in er[0][2] and v.adancimi[0] == 500
    try:
        L.b(refuz(A, "Subscription depth not supported"))
        raise AssertionError("trebuia să se lege din nou")
    except ConnectionError:
        pass
    v._cere_cartile()
    assert v.adancimi == (100, 25, 10) and v.b.cereri[-1]["params"]["depth"] == 100
    for _ in range(3):
        L.cont.kr.rupe("rămas în urmă")
    while not L.cont.coada.empty():
        L.cont.mesaj(L.cont.coada.get(), L.ceas.t)
    assert v.adancimi == (25, 10) and len(v.b.taieri) == 3 and not v.t.taieri and [x[3].split("; ")[1] for x in L.gazda.ia("eveniment")] == ["cer 100 niveluri", "cer 25 niveluri"]


def test_caderile():
    """Cade numai cartea: goluri de secvență, fără pauză, iar tranzacțiile curg. Cade legătura tranzacțiilor: „jos” și „sus”, registrele vin pe loc de aici, iar tranzacțiile pierdute rămân necunoscute: contul
    așteaptă zece secunde și lămurește piețele fără ele, ca azi când instantaneul lipsește."""
    L = porneste()
    f, v, C, g = L.cont, L.trad, L.ceas, L.gazda
    v.b.sus = False
    L.b(("KC", None, "jos", "tăiat"))
    assert f.k_sus and f.gol is None and f.n["resincronizari"] == 2 and not any(p.carte.ok for p in f.piete.values()) and not v.b.cereri
    L.t(L.bursa.tranzactie(A, C.t, "sell", 99.95, 3.0, 11))
    assert len(g.ia("tranzactie")) == 1
    v.b.sus = True
    v._cere_cartile()
    assert v.b.ia() == [("subscribe", "book", [A, B])]
    L.bursa.schimba(A, C.t, [(0, 9995, 0), (0, 9994, 12.0)])
    for s in (A, B):
        L.b(L.bursa.instantaneu(s, C.t))
        assert L.la_fel(s)
    # legătura tranzacțiilor
    t1 = C.t
    f.bate(C.t)
    L.t(("K", None, "jos", "tăiat"))
    C.t += 2000
    x = L.bursa.schimba(A, C.t, [(0, 9994, 44.0)])
    L.b(x)
    assert f.t_date_k == t1 and f.coada.empty() and not f.k_sus and f.gol and not f.piete[A].carte.ok and g.ia("rupt")      # cât suntem rupți, cartea nu dă semne de viață în locul tranzacțiilor
    L.leaga()
    assert L.la_fel(A) and L.la_fel(B) and f.piete[A].carte.b[9994] == 44.0 and v.b.ia() == [] and [x[1] for x in v.t.ia()] == ["ticker", "trade"]
    L.t(json.dumps({"channel": "trade", "type": "snapshot", "data": [{"symbol": A, "side": "sell", "price": 90.0, "qty": 900.0, "ord_type": "limit", "trade_id": 12, "timestamp": rfc(t1 + 500)}]}))
    L.t(L.bursa.tranzactie(A, C.t, "sell", 99.94, 3.0, 15))
    assert v.pierdute == 3 and len(g.ia("tranzactie")) == 1 and f.gol and not f.gol["gata"]
    for i in range(1, 12):
        C.t += 1000
        L.t('{"channel":"heartbeat"}')
        f.bate(C.t)
        assert (f.gol is None) == (i > 10), i
    assert [x for x in g.ia("intors", "pauza_incheiata") if x[0] == "intors"] == [("intors", A, []), ("intors", B, [])]
    # o tranzacție repetată nu lovește de două ori; o numărătoare luată de la capăt nu oprește nimic
    for nr, t, bune in ((15, C.t - 12000, 0), (16, C.t, 1), (16, C.t, 0), (1, C.t + 5, 1), (2, C.t + 5, 1)):
        L.t(L.bursa.tranzactie(A, t, "buy", 100.05, 1.0, nr))
        assert len(g.ia("tranzactie")) == bune, nr
    assert v.pierdute == 3 and v.repetate == 2


def test_ordinea_legaturilor():
    """Cartea nu trece înaintea tranzacțiilor: așteaptă când legătura lor tace sau e în urmă. Tranzacțiile nu așteaptă niciodată."""
    L = porneste(nume=(A,))
    v, C = L.trad, L.ceas
    fir = lambda x: threading.Thread(target=v._de_la_b, args=(("KC", x),), daemon=True)

    def asteapta(pregateste, elibereaza, sta=True):
        C.t += 10
        L.t(L.bursa.ticker(A, C.t, 100.0))                   # la zi
        pregateste()
        x = fir(L.bursa.schimba(A, C.t + 5, [(0, 9000 + C.t % 900, 5.0)]))
        x.start()
        x.join(0.3 if sta else 5)
        assert (x.is_alive() and L.cont.coada.empty()) is sta
        elibereaza()
        x.join(5)
        assert not x.is_alive() and not L.cont.coada.empty()
        while not L.cont.coada.empty():
            L.cont.mesaj(L.cont.coada.get(), C.t)
        assert L.la_fel(A)
    asteapta(lambda: None, lambda: None, False)
    asteapta(lambda: setattr(v, "viu", v.viu - 2), lambda: v._de_la_t(("K", '{"channel":"heartbeat"}')))
    asteapta(lambda: L.t(L.bursa.tranzactie(A, C.t - 2500, "buy", 100.05, 1.0, 5)), lambda: v._de_la_t(("K", L.bursa.tranzactie(A, C.t, "buy", 100.05, 1.0, 6))))
    # dacă legătura lor cade, cartea nu mai așteaptă: registrele rămân la zi aici, iar contul nu află nimic până la întoarcere
    v.viu -= 2
    x = fir(L.bursa.schimba(A, C.t + 9, [(0, 8000, 5.0)]))
    x.start()
    x.join(0.15)
    v._de_la_t(("K", None, "jos", "tăcere"))
    x.join(5)
    assert not x.is_alive() and L.cont.coada.qsize() == 1 and {round(-k * 100): float(x[1]) for k, x in v.carti[A].niv[0].items()} == dict(L.bursa.vede(A, 0))
    # alt ceas pe legătura tranzacțiilor, mereu cu 5 s în urmă: nu e întârziere, deci cartea nu stă
    L = porneste(nume=(A,))
    for k in range(5):
        L.ceas.t += 100
        L.t(L.bursa.ticker(A, L.ceas.t - 5000, 100.0))
        L.b(L.bursa.schimba(A, L.ceas.t, [(0, 9000 + k, 5.0)]))
    assert L.la_fel(A) and L.trad.ramas <= 100
    # contul taie ce e în urmă: legătura tranzacțiilor numai dacă ea e de vină
    L = porneste(nume=(A,))
    L.trad.rupe("rămas în urmă")
    L.trad.ramas = 5000
    L.trad.rupe("rămas în urmă")
    assert len(L.trad.b.taieri) == len(L.trad.t.taieri) == 1


def test_piata_din_mers():
    """O piață adăugată cere numai ce e al ei; un registru cerut din nou vine de aici, fără bursă; o piață scoasă nu mai aduce nimic."""
    L = porneste()
    f, v, C, N = L.cont, L.trad, L.ceas, "PF_NOUAUSD"
    L.bursa.pune(N, 5000)
    f.adauga(TC.piata(N), C.t)
    assert v.t.ia() == [("subscribe", "ticker", [N]), ("subscribe", "trade", [N])] and v.b.ia() == [("subscribe", "book", [N])]
    L.b(L.bursa.instantaneu(N, C.t))
    L.t(L.bursa.ticker(N, C.t, 50.0, "snapshot"))
    assert L.la_fel(N) and f.piete[N].marcaj == 50.0
    f._cere_registru(f.piete[N], C.t)
    assert not f.piete[N].carte.ok and v.b.ia() == [] and f.coada.qsize() == 1
    L.b(L.bursa.schimba(N, C.t, [(1, 5005, 3.0)]))
    assert L.la_fel(N)
    f.scoate(N)
    assert v.t.ia() == [("unsubscribe", "ticker", [N]), ("unsubscribe", "trade", [N])] and v.b.ia() == [("unsubscribe", "book", [N])] and not any(N in D for D in (v.cerute, v.carti, v.tick, v.ult))
    L.b(L.bursa.schimba(N, C.t, [(1, 5005, 4.0)]))
    L.t(L.bursa.ticker(N, C.t, 50.0))
    assert N not in v.tick and f.n["erori"] == 0 and v.neintelese == 0


def test_tickerul_tacut_si_starea_bursei():
    """Un ticker care tace se repetă la un minut, cât legătura e vie, cel mult zece minute; apoi se cere din nou și, fără răspuns, marcajul se învechește. Starea întregii burse ajunge la fiecare piață pe loc."""
    L = porneste(nume=(A,))
    f, v, C, p = L.cont, L.trad, L.ceas, L.cont.piete[A]
    ceas, adevarat = [v.viu], time.monotonic
    time.monotonic = lambda: ceas[0]
    try:
        for s in range(1, 1400):
            C.t += 1000
            ceas[0] += 1
            L.t('{"channel":"heartbeat"}')
            assert C.t - p.t_marcaj <= 62000 if s <= 600 else s < 740 or C.t - p.t_marcaj > f.lim["marcaj_vechi_ms"], s
    finally:
        time.monotonic = adevarat
    assert v.t.ia() == [("unsubscribe", "ticker", [A]), ("subscribe", "ticker", [A])] * 2 and sum(d["method"] == "ping" for d in v.t.cereri) == 0
    stare = lambda x: L.t(json.dumps({"channel": "status", "type": "update", "data": [{"futures_exchange": x, "spot_exchange": "online"}]}))
    stare("online")
    assert not p.suspendata and not L.gazda.ia("eveniment")
    for x, oprita in (("maintenance", True), ("post_only", True), ("online", False)):
        stare(x)
        assert p.suspendata is oprita and len(L.gazda.ia("eveniment")) == 1
    L.t(L.bursa.ticker(A, C.t, 100.0, suspended=True))
    assert p.suspendata
    L.t('{"channel":"ticker","type":"update","data":[{"symbol":5}]}')
    L.t('{"channel":"trade","type":"update","data":[{"symbol":"PF_AUSD","side":"buy"}]}')
    assert v.neintelese == 1 and len(L.gazda.ia("eroare")) == 1      # prima e o piață necunoscută


class FluxFals:
    """În locul legăturilor adevărate, pentru alegere."""
    def __init__(self, *a):
        self.arg, self.oprit, self.sus, self.reconectari, self.oprire, self.pornit = a, False, False, 0, threading.Event(), False

    def start(self):
        self.pornit = True

    def opreste(self):
        self.oprit = True


def test_alegerea():
    """Vechiul până la 22 februarie 2027, noul de atunci, fără repornire; zece minute fără registre îi lasă locul celuilalt, dacă serverul lui răspunde; fișierul FLUX_V2; câte un rând în jurnal."""
    zi = lambda *a: datetime(*a, tzinfo=timezone.utc).timestamp() * 1000
    assert VECHI_PANA * 1000 == zi(2027, 2, 22) and VECHI_PANA_LA * 1000 == zi(2027, 3, 1)
    assert [V.permise(t, s)[0] for s in (None, "nou", "vechi") for t in (zi(2026, 12, 26), zi(2027, 2, 22) - 1, zi(2027, 2, 22), zi(2027, 3, 1) - 1, zi(2027, 3, 1))] == [
        "vechi", "vechi", "nou", "nou", "nou", "nou", "nou", "nou", "nou", "nou", "vechi", "vechi", "vechi", "vechi", "nou"]
    d, C, q, serverul = TC.dosar(), CeasFals(zi(2027, 1, 10)), queue.SimpleQueue(), [True]
    vechi = V.fx.Flux, V.FluxV2, V.raspunde
    V.fx.Flux, V.FluxV2, V.raspunde = FluxFals, FluxFals, lambda url: serverul[0]

    def merge(k, s, date=False, sus=None):
        """Trec s secunde."""
        for _ in range(s):
            C.t += 1000
            if sus is not None:
                k.usa.put(("K", None, "sus" if sus else "jos", ""))
            if date:
                k.usa.put(("K", '{"feed":"book","product_id":"PF_AUSD"}'))
            else:
                k.usa.put(("K", '{"feed":"heartbeat"}'))
            k.vezi()

    def jurnal():
        L = []
        while not q.empty():
            L.append(q.get())
        return [x[1] for x in L if x[0] == "J"], [x[2:] for x in L if x[0] == "K" and x[1] is None]
    try:
        k = V.FluxKraken(q, fx.KRAKEN_WS, "abonare", C, d)
        k.oprire = flux._Oprire()
        assert k.care == "vechi" and k.f.arg[2:4] == (fx.KRAKEN_WS, "abonare") and isinstance(k.oprire, flux._Oprire) and isinstance(k.f.oprire, flux._Oprire)
        merge(k, 3000, True)
        assert k.care == "vechi" and jurnal() == ([], [])
        # la dată, din mers: întâi „jos” de la cel vechi, care de aici nu mai poate spune nimic
        k.usa.put(("K", None, "sus", ""))
        C.t, f0, u0 = zi(2027, 2, 22) - 500, k.f, k.usa
        merge(k, 1, True)
        assert k.care == "nou" and f0.oprit and k.f.pornit and k.url == WS_URL_NOU and k.reconectari == 1 and isinstance(k.f.oprire, flux._Oprire)
        assert jurnal() == (["trec pe fluxul nou Kraken: cel vechi se închide la 1 martie 2027"], [("sus", ""), ("jos", "schimb fluxul")])
        u0.put(("K", None, "jos", "târziu"))
        assert q.empty()
        # steagul: „vechi” îl ține până la 28 februarie, nu mai mult
        (d / "FLUX_V2").write_text("vechi\n", encoding="utf-16")
        merge(k, 1, True)
        assert k.care == "vechi"
        C.t = zi(2027, 3, 1) - 1500
        merge(k, 1, True)
        assert k.care == "vechi"
        merge(k, 1, True)
        assert k.care == "nou" and [x.split(": ")[1] for x in jurnal()[0]] == ["așa cere fișierul FLUX_V2", "cel vechi se închide la 1 martie 2027"]
        merge(k, 4000)                                       # după închidere nu mai e unde să ne întoarcem
        assert k.care == "nou" and jurnal() == ([], [])
        # înainte de dată: „nou” îl pornește de azi; fără fișier, înapoi la cel vechi
        C.t = zi(2027, 1, 10)
        (d / "FLUX_V2").write_text("NOU", encoding="utf-8-sig")
        k = V.FluxKraken(q, fx.KRAKEN_WS, None, C, d)
        assert k.care == "nou"
        (d / "FLUX_V2").unlink()
        merge(k, 1, True)
        assert k.care == "vechi" and jurnal()[0] == ["trec pe fluxul vechi Kraken: fișierul FLUX_V2 nu mai cere altul"]
        # zece minute de nelegare, cu internetul căzut: rămâne; cu serverul nou în picioare: trece, o dată
        serverul[0] = False
        merge(k, 900, sus=False)
        assert k.care == "vechi"
        serverul[0] = True
        merge(k, 15)                                         # internetul abia s-a întors: cel vechi are timp să se lege
        assert k.care == "vechi"
        merge(k, 1, True)
        jurnal()
        merge(k, 599, sus=False)
        assert k.care == "vechi"
        merge(k, 2, sus=False)
        assert k.care == "nou" and jurnal()[0] == ["fluxul vechi Kraken nu mai dă date de 10 minute; trec pe cel nou"]
        merge(k, 5000, True)
        assert k.care == "nou" and jurnal()[0] == []
        # bursa întreagă tace trei ore: din ce în ce mai rar
        merge(k, 3 * 3600)
        n = len(jurnal()[0])
        assert 2 <= n <= 4, n
        # pe un server de probă nu se schimbă nimic, orice dată ar fi
        C.t = zi(2028, 1, 1)
        k = V.FluxKraken(q, "ws://127.0.0.1:9", None, C, d)
        merge(k, 1500, sus=False)
        assert k.care == "vechi"
    finally:
        V.fx.Flux, V.FluxV2, V.raspunde = vechi


def prin_v2(P, F, adancime):
    """De aici încolo tot ce i se dă contului în v1 trece întâi prin bursa falsă, în v2, și prin traducător. Schimbările din aceeași clipă ale unei piețe vin într-un singur mesaj, ca la bursă."""
    f, q, zp = P.flux, queue.SimpleQueue(), {s: round(-__import__("math").log10(p)) for s, p in zip(F.simboluri, F.pas)}
    v = f.kr = V.FluxV2(q, "ws://fals", f._aboneaza, adancimi=(adancime,))
    v._in_urma = lambda: False
    U, brut, goleste0, rest = {s: Bursa(adancime, z, 6) for s, z in zp.items()}, f.mesaj, f.goleste_schimbarile, {}
    n = v.nr = [0, 0]

    def livreaza(t):
        while not q.empty():
            brut(q.get(), t)

    def spune(s, t):
        x = rest.pop(s, None)
        x = x and U[s].schimba(s, x[0], x[1])
        if x:
            n[0] += 1
            v._de_la_b(("KC", x))
            livreaza(t)

    def mesaj(it, t):
        P.inainte(t)                                         # ceasul bate la fel de des: în v1 vin și mesaje care nu schimbă nimic, iar la ele ajung la bursă ordinele plecate
        if it[0] != "K":
            return brut(it, t)
        if it[1] is None:
            v._de_la_t(it)
            f._aboneaza(v)
            return livreaza(t)
        d = json.loads(it[1])
        s, ce = d["product_id"], d["feed"]
        pasi = lambda x: round(x * 10 ** zp[s])
        if ce == "book":
            n[1] += 1
            if s in rest and rest[s][0] != d["timestamp"]:
                spune(s, t)
            rest.setdefault(s, (d["timestamp"], []))[1].append((int(d["side"] == "sell"), pasi(d["price"]), d["qty"]))
            return
        spune(s, t)
        if ce == "book_snapshot":
            U[s].R[s] = tuple({pasi(x["price"]): x["qty"] for x in d[k]} for k in ("bids", "asks"))
            v._de_la_b(("KC", U[s].instantaneu(s, d["timestamp"])))
        elif ce == "trade":
            v._de_la_t(("K", Bursa.tranzactie(s, d["time"], d["side"], d["price"], d["qty"], d["seq"])))
        elif ce == "ticker":
            v._de_la_t(("K", Bursa.ticker(s, t, d["markPrice"], relative_funding_rate=d["relative_funding_rate"], volume_quote=d["volumeQuote"])))
        livreaza(t)

    def goleste(t):
        for s in list(rest):
            spune(s, t)
        goleste0(t)
    f.mesaj, f.goleste_schimbarile = mesaj, goleste
    return v


def umplerile(P):
    P.reg.scrie()
    q = P.reg.c.execute
    return (q("SELECT * FROM umpleri WHERE cont='curajos' ORDER BY nr").fetchall(), sorted(q("SELECT cont, piata, t, sens, pret, cant, fel FROM umpleri_umbre").fetchall()))


def test_aceleasi_umpleri(minute=30, adancimi=(500,)):
    """Fluxul înregistrat (FET și MON, 04.11.2026), spus în v1 și în v2: aceleași umpleri, la aceeași milisecundă, în cont și în umbre, și aceiași bani."""
    F, r = Flux(), {}
    for ad in (None, *adancimi):
        C = CeasFals(F.t0)
        P = TC.gazda(TC.dosar(), F, C)
        v = prin_v2(P, F, ad) if ad else None
        reia(P, F, C, pana_la=F.t0 + minute * 60000)
        assert not P.erori, list(P.erori)
        r[ad] = (*umplerile(P), round(P.casa.cont.evalueaza(), 6))
        if v:
            assert v.sume[1] == 0 and v.sume[0] == v.nr[0] + 2 and v.nr[0] < v.nr[1] and P.flux.n["resincronizari"] == v.neintelese == v.repetate == 0, v.stare()
        P.inchide()
    c, u, bani = r[None]
    if adancimi == (500,):
        assert r[500] == r[None] and len(c) > 20 and len(u) >= 5, (len(c), len(u))
    return " · ".join(f"{ad or 'v1'}: {len(x[0])} umpleri în cont, {len(x[1])} în umbre, {x[2]:.2f} USD" for ad, x in r.items())


def port_liber():
    with socket.socket() as q:
        q.bind(("127.0.0.1", 0))
        return q.getsockname()[1]


class Server:
    """Un server v2 pe calculatorul acesta, peste `Bursa`: confirmă abonările piață cu piață, trimite instantaneele și pulsul, taie când i se cere."""

    def __init__(self, bursa, adancime_max=1000):
        import websockets
        self.W, self.bursa, self.max, self.cereri, self.leg, self.port, self.gata = websockets, bursa, adancime_max, [], {}, port_liber(), threading.Event()
        threading.Thread(target=lambda: asyncio.run(self._tine()), daemon=True).start()
        assert self.gata.wait(10)

    async def _tine(self):
        self.bucla = asyncio.get_running_loop()
        async with self.W.serve(self._una, "127.0.0.1", self.port):
            self.gata.set()
            await asyncio.Future()

    async def _puls(self, ws):
        while True:
            await asyncio.sleep(0.3)
            await ws.send('{"channel":"heartbeat"}')

    async def _una(self, ws):
        await ws.send('{"channel":"status","type":"update","data":[{"futures_exchange":"online"}]}')
        puls = asyncio.create_task(self._puls(ws))
        try:
            async for m in ws:
                d = json.loads(m)
                self.cereri.append(d)
                p = d.get("params") or {}
                canal = p.get("channel")
                self.leg["b" if canal == "book" else "t"] = ws
                (self.abonate.update if d["method"] == "subscribe" else self.abonate.difference_update)((canal, s) for s in p.get("symbol") or ())
                for s in p.get("symbol") or ():
                    bun, t = canal != "book" or p["depth"] <= self.max, int(time.time() * 1000)
                    await ws.send(json.dumps({"method": d["method"], "success": bun, "result": {"channel": canal, "symbol": s}, "req_id": d["req_id"], **({} if bun else {"error": "Subscription depth not supported"})}))
                    if bun and d["method"] == "subscribe" and canal != "trade":
                        self.bursa.ad = p.get("depth", self.bursa.ad)
                        await ws.send(self.bursa.instantaneu(s, t) if canal == "book" else self.bursa.ticker(s, t, 100.0, "snapshot"))
        except self.W.ConnectionClosed:
            pass
        finally:
            puls.cancel()

    abonate: set = set()

    def spune(self, leg, text):
        d = json.loads(text)
        if "channel" in d and (d["channel"], d["data"][0]["symbol"]) not in self.abonate:
            return                                           # numai ce s-a cerut, ca bursa
        asyncio.run_coroutine_threadsafe(self.leg[leg].send(text), self.bucla).result(5)

    def taie(self, leg):
        """Cartea se închide frumos, cum face bursa la o repornire; legătura tranzacțiilor se rupe fără niciun cuvânt."""
        ws = self.leg.pop(leg)
        if leg == "b":
            asyncio.run_coroutine_threadsafe(ws.close(), self.bucla)
        else:
            self.bucla.call_soon_threadsafe(ws.transport.abort)


class ServerVechi(Server):
    """Aceeași bursă, spusă în v1."""
    async def _una(self, ws):
        puls = asyncio.create_task(self._puls(ws))
        try:
            async for m in ws:
                d = json.loads(m)
                self.cereri.append(d)
                self.leg["v"], t = ws, int(time.time() * 1000)
                for s in d.get("product_ids") or () if d["event"] == "subscribe" else ():
                    if d["feed"] == "book":
                        lat = lambda i: [{"price": P / 100, "qty": q} for P, q in self.bursa.vede(s, i)]
                        await ws.send(json.dumps({"feed": "book_snapshot", "product_id": s, "timestamp": t, "seq": self.seq.setdefault(s, 0), "bids": lat(0), "asks": lat(1)}))
        except self.W.ConnectionClosed:
            pass
        finally:
            puls.cancel()

    async def _puls(self, ws):
        while True:
            await asyncio.sleep(0.3)
            await ws.send('{"feed":"heartbeat","time":1}')

    seq = {}

    def schimba(self, s, t, L):
        for i, P, q in L:
            self.seq[s] += 1
            self.spune("v", json.dumps({"feed": "book", "product_id": s, "side": V.PARTI[i], "seq": self.seq[s], "price": P / 100, "qty": q, "timestamp": t}))


def test_sonda():
    """Sonda pentru calculatorul contului, pe două servere de aici care spun aceeași piață: verdictul e bun; dacă fluxul nou minte, se vede. Traducătorul copiat în ea e cel de acum."""
    import subprocess
    cale = Path(__file__).resolve().parent.parent / "instrumente" / "sonda_curajos_v2.py"
    if not cale.is_file():
        return                                               # sonda nu face parte din aplicația instalată
    sursa = (cale.parent.parent / "pariuai" / "curajos" / "flux_v2.py").read_text(encoding="utf-8")
    assert sursa in cale.read_text(encoding="utf-8"), "traducătorul din sondă e vechi: python instrumente/sonda_curajos_v2.py --reface"
    U, UV, d, r, gata = Bursa(), Bursa(10 ** 6), TC.dosar(), random.Random(3), threading.Event()
    nume = ["PF_XBTUSD", "PF_ETHUSD", "PF_FETUSD"]
    for s in nume:
        U.pune(s, n=700)
    UV.R = U.R
    N, S = Server(U), ServerVechi(UV)
    lac = threading.Lock()

    def piata():
        nr, urm = 0, 0
        while not gata.wait(0.01):
            s, t = r.choice(nume), int(time.time() * 1000)
            L = [(0, 9995 - r.randint(0, 600), round(r.uniform(0.1, 9), 2)), (1, 10005 + r.randint(0, 600), round(r.uniform(0.1, 9), 2))]
            try:
                with lac:
                    x = U.schimba(s, t, L)
                    S.schimba(s, t, L)
                    N.spune("b", x) if x else None
                    if r.random() < 0.2:
                        nr += 1
                        S.spune("v", json.dumps({"feed": "trade", "product_id": s, "uid": str(nr), "side": "buy", "type": "liquidation" if nr % 9 == 0 else "fill", "seq": nr, "time": t, "qty": 1.5, "price": 100.05}))
                        N.spune("t", U.tranzactie(s, t, "buy", 100.05, 1.5, nr))
                    if time.time() > urm:
                        urm = time.time() + 1
                        for s in nume:
                            S.spune("v", json.dumps({"feed": "ticker", "product_id": s, "time": t, "markPrice": 100.0, "relative_funding_rate": 0.0, "volumeQuote": 1e6, "suspended": False, "post_only": False}))
                            N.spune("t", U.ticker(s, t, 100.0))
            except Exception:  # noqa: BLE001 — una dintre legături nu e încă deschisă sau e ruptă de sondă
                pass
    threading.Thread(target=piata, daemon=True).start()
    (d / "piete.json").write_text(json.dumps({"piete": dict.fromkeys(nume, {}), "excluse": {}}), encoding="utf-8")
    p = subprocess.run([sys.executable, "-B", str(cale), str(d / "sonda.json"), str(cale.parent.parent), "24", str(d / "piete.json"), f"ws://127.0.0.1:{S.port}", f"ws://127.0.0.1:{N.port}/v2/public"],
                       capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
    gata.set()
    assert p.returncode == 0, p.stderr[-1500:]
    D = json.loads((d / "sonda.json").read_text(encoding="utf-8"))
    c, rele = D["cifre"], [x for x in D["verdict"][1:] if x[0] == "D" and not any(y in x for y in ("întârzierea p95", "procesor", "căderi în"))]      # cele trei atârnă de cât de ocupat e calculatorul
    assert not rele and c["preturi"]["secunde_x_piete"] >= 30 and c["tranzactii"]["potrivite"] == c["tranzactii"]["vechi"] > 50 and c["carte"]["sume_gresite"] == 0, (D["verdict"], c)
    assert c["probe"]["registru_cerut_din_nou_s"] < 5 and c["probe"]["cade_cartea_s"] < 9 and c["probe"]["cad_tranzactiile_s"] < 9 and c["tranzactii"]["tipuri"].get("liquidation | limit", 0) > 3, c["probe"]
    return D["verdict"][0]


def pana(c, sec=15):
    t = time.time()
    while time.time() - t < sec:
        if c():
            return True
        time.sleep(0.02)
    return False


def test_pe_un_server():
    """Cu legături adevărate, din fișierul FLUX_V2: adâncimea refuzată coboară, o cădere a cărții nu oprește tranzacțiile, una a tranzacțiilor se vede ca o reconectare, iar oprirea chiar oprește."""
    U, d, g = Bursa(), TC.dosar(), Gazda()
    U.pune(A), U.pune(B)
    S = Server(U, adancime_max=100)
    (d / "FLUX_V2").write_text("nou", encoding="utf-8")
    f = FluxViu({s: TC.piata(s) for s in (A, B)}, g, fx.Ceas())
    for p in f.piete.values():
        p.carte.goleste()
    f.kr = V.FluxKraken(f.coada, "ws://127.0.0.1:1/ws/v1", f._aboneaza, f.ceas, d, url_nou=f"ws://127.0.0.1:{S.port}/v2/public")
    f.kr.oprire, oprire = flux._Oprire(), threading.Event()
    bucla = threading.Thread(target=f.ruleaza, args=(oprire,), daemon=True)
    f.kr.start(), bucla.start()
    acum, c = lambda: int(time.time() * 1000), {s: p.carte for s, p in f.piete.items()}
    bune = lambda: all(x.ok and x.b == dict(U.vede(s, 0)) and x.a == dict(U.vede(s, 1)) for s, x in c.items())
    try:
        assert pana(bune) and f.kr.f.adancimi[0] == 100 and f.kr.sus and f.piete[A].marcaj == 100.0, (list(g.ev)[-5:], f.kr.ultima_eroare)
        S.spune("b", U.schimba(A, acum(), [(0, 9996, 1.5), (1, 10005, 0)]))
        S.spune("t", U.tranzactie(A, acum(), "buy", 100.05, 50.0, 1))
        assert pana(lambda: bune() and c[A].bb == 9996 and f.n["tranzactii"] == 1)
        n = f.n["resincronizari"]
        S.taie("b")
        assert pana(lambda: f.n["resincronizari"] >= n + 2) and f.k_sus
        S.spune("t", U.tranzactie(A, acum(), "sell", 99.95, 5.0, 2))
        assert pana(lambda: f.n["tranzactii"] == 2) and pana(bune) and not [x for x in g.ev if x[0] == "rupt"]
        carti = sum((x.get("params") or {}).get("channel") == "book" for x in S.cereri)
        S.taie("t")
        assert pana(lambda: not f.k_sus) and pana(lambda: f.k_sus and bune()) and f.gol and f.kr.reconectari == 1
        assert carti == sum((x.get("params") or {}).get("channel") == "book" for x in S.cereri) and f.n["erori"] == 0
        jurnal = [x[3] for x in g.ev if x[0] == "eveniment" and x[2] == "kraken"]
        assert len([x for x in jurnal if "fluxul nou" in x and "uws" in x]) == 1 and len([x for x in jurnal if "niveluri" in x]) == 1, jurnal
        return f"{f.n['registru']} schimbări, {len(jurnal)} rânduri în jurnal"
    finally:
        f.kr.opreste()
        assert pana(lambda: not any(x.is_alive() for x in (f.kr, f.kr.f.t, f.kr.f.b)))
        oprire.set()


def main():
    t0, n = time.time(), 0
    for nume, f in list(globals().items()):
        if nume.startswith("test_") and callable(f) and (len(sys.argv) < 2 or any(a in nume for a in sys.argv[1:])):
            t = time.time()
            nota = f()
            n += 1
            print(f"  {nume}: {time.time() - t:.1f} s{' — ' + nota if nota else ''}", flush=True)
    print(f"test_curajos_flux_v2: {n} teste trec ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
