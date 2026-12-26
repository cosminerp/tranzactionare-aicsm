"""Contul curajos pe fluxul nou al bursei Kraken, `wss://uws.kraken.com/v2/public`. Cel vechi, `wss://futures.kraken.com/ws/v1`, se închide la 1 martie 2027.

`FluxV2` vorbește v2 cu bursa și v1 cu contul: primește cererile lui `flux.py` și pune în aceeași coadă mesaje în forma veche. `FluxKraken` alege fluxul și trece de la unul la altul fără repornire; contul vede o
reconectare obișnuită. Formatele sunt cele din `pariuai/wsfeed.py`, văzute pe viu de sonda din 25.12.2026.

Două legături: una cu tranzacțiile și tickerul, alta cu cartea de ordine. La v2 tranzacțiile din timpul unei căderi nu se mai află, deci legătura lor trebuie să fie ușoară și să nu cadă din vina cărții.
Ordinea dintre ele:
  * O tranzacție sosită înaintea schimbării din carte merge mai departe pe loc. Ordinele care stau deja se umplu la fel: coada din fața lor s-a notat la așezare și scade numai cu tranzacții. Un ordin așezat între timp
    își notează coada de dinaintea tranzacției, de obicei mai lungă: iese o umplere mai puțin, nu una în plus.
  * Invers ar ieși prea frumos: cartea arată coada deja scurtată, ordinul se așază, apoi vine tranzacția și o mai scurtează o dată. De aceea cartea nu trece înaintea tranzacțiilor: când legătura lor tace peste 1,5 s sau
    e cu peste 1 s în urma cărții, cartea stă pe loc până o ajunge. Contul o vede atunci târzie și se apără singur, ca la v1 (3 s fără nimic = pauză; 10 s în urmă = legătura se taie).
  * Cade legătura tranzacțiilor: contul vede „jos” și „sus”. Instantaneu de tranzacții nu există și nu trimitem unul gol: contul așteaptă 10 secunde și apoi lovește ordinele rămase cu prețul de la întoarcere, ca azi
    când instantaneul lipsește. Registrele le primește pe loc, dacă legătura cărții a rămas bună.
  * Cade numai cartea: contul vede câte un gol de secvență pe piață, își retrage ordinele și cere registrele din nou. Tranzacțiile merg mai departe.

Cartea: 500 de niveluri pe parte. În fluxul înregistrat (FET și MON), 99% din ordinele contului stau la cel mult 55 pb de preț (până la 24 de niveluri), ale umbrelor la cel mult 130 pb (până la 56). Acolo umplerile ies
aceleași și la 10 niveluri, dar pe registrele dese (ZEC: 49 de niveluri în 18 pb) aceeași distanță înseamnă sute de niveluri, iar un ordin așezat dincolo de adâncime ar părea primul la rând. Fluxul vechi dă registrul întreg, deci 500 nu aduc mai multe schimbări decât prelucrăm azi. Dacă bursa refuză adâncimea sau cartea rămâne în
urmă de trei ori în 30 de minute, se coboară la 100, 25, apoi 10. Kraken nu anunță nivelurile ieșite din adâncime: le tăiem noi. Suma de control (primele 10 niveluri) se verifică la fiecare mesaj.

Ce nu spune fluxul nou: `post_only` pe piață (îl știm numai pentru toată bursa, din canalul `status`) și tipul tranzacției (lichidare, bloc); rămân necunoscute. Tickerul vine numai când se schimbă ceva, nu în fiecare
secundă: cât legătura e vie, ultimul se repetă la un minut, cel mult 10 minute; apoi se cere din nou."""
from __future__ import annotations

import json
import math
import socket
import threading
import time
import types
import zlib
from bisect import bisect_left, insort
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from ..plasa import fluxuri as fx
from ..wsfeed import VECHI_PANA, VECHI_PANA_LA, WS_URL_NOU

ADANCIMI = (500, 100, 25, 10)
AVANS_MS = 1000                                              # atât poate fi cartea înaintea tranzacțiilor
TACERE_T_S = 1.5                                             # pulsul vine cam o dată pe secundă
TACERE_CARTE_S = 3.0                                         # cartea mută atât: se leagă din nou, ca să nu jucăm pe un registru oprit
CERERE_S = 5.0                                               # registrul unei piețe se cere de la bursă cel mult o dată la 5 s
REPETA_S, REABONARE_S = 60.0, 600.0                          # tickerul tăcut: se repetă la un minut; după 10 minute se cere din nou
RABDARE_S = 600.0                                            # un flux fără nicio dată atâta timp îi lasă locul celuilalt
STEAG = "FLUX_V2"
CANALE = ("ticker", "trade", "book")
PARTI = ("buy", "sell")
OPRITA, NUMAI_ASTEPTARE = ("maintenance", "cancel_only"), ("post_only",)      # stările bursei anunțate pe canalul `status`
TICKER = dict(bid="bid", ask="ask", bid_qty="bid_size", ask_qty="ask_size", last="last", mark="markPrice", funding_rate="funding_rate", relative_funding_rate="relative_funding_rate", open_interest="openInterest",
              funding_rate_prediction="funding_rate_prediction", relative_funding_rate_prediction="relative_funding_rate_prediction", volume="volume", volume_quote="volumeQuote", change_pct="change", suspended="suspended")
FELURI = (("liquid", "liquidation"), ("block", "block"), ("assign", "assignment"), ("terminat", "termination"))
NEINTELES = (KeyError, TypeError, ValueError, AttributeError, IndexError)
_secunde: dict = {}                                          # secunda ca text -> epoch


def _ms(x: str) -> int:
    """Ora bursei („2026-12-24T23:46:00.605257607Z”) în milisecunde, fără rotunjire."""
    s = _secunde.get(x[:19])
    if s is None:
        if len(_secunde) > 200:
            _secunde.clear()
        s = _secunde[x[:19]] = round(datetime.fromisoformat(x[:19] + "+00:00").timestamp()) * 1000
    return s + (int(x[20:].rstrip("Z")[:3].ljust(3, "0")) if x[19:20] == "." else 0)


def _fel(x: dict):
    """Tipul v1 al unei tranzacții, dacă fluxul nou îl spune. `ord_type` limit sau market nu îl spune: rămâne necunoscut, iar contul o ia ca pe o umplere obișnuită."""
    t = str(x.get("type") or x.get("ord_type") or "").lower()
    return next((v for k, v in FELURI if k in t), None)


class CarteV2:
    """Primele `adancime` niveluri ale unei piețe, cu textul lor exact: din el se face suma de control."""
    __slots__ = ("adancime", "chei", "niv", "seq", "ts", "cu_suma", "_suma")

    def __init__(self, adancime: int, seq: int = 0):
        self.adancime, self.seq, self.ts, self.cu_suma = adancime, seq, 0, True      # seq: numărul ultimei schimbări spuse contului
        self.chei = ([], [])                                 # cumpărările (prețul cu minus) și vânzările: cel mai bun preț e primul
        self.niv = ({}, {})                                  # cheie -> (preț, cantitate, textul lor din suma de control)
        self._suma = None                                    # se socotește din nou numai când se schimbă primele 10 niveluri

    def aplica(self, x: dict) -> list:
        """Nivelurile schimbate de un mesaj, [(parte, preț, cantitate)], cu ștergerile întâi. Un nivel pomenit de mai multe ori contează o dată, cu ultima lui stare."""
        sterse, puse = [], []
        for i, nume in enumerate(("bids", "asks")):
            K, N, era = self.chei[i], self.niv[i], {}
            zece = K[9] if len(K) > 9 else math.inf
            for n in x.get(nume) or ():
                p, q = n["price"], n["qty"]
                k = float(p) if i else -float(p)
                v = N.get(k)
                era.setdefault(k, v)
                if float(q) > 0:
                    if v is None:
                        insort(K, k)
                    N[k] = (p, q, p.replace(".", "").lstrip("0") + q.replace(".", "").lstrip("0"))
                elif v is not None:
                    del N[k], K[bisect_left(K, k)]
            while len(K) > self.adancime:
                k = K.pop()
                era.setdefault(k, N.pop(k))
            zece = max(zece, K[9]) if len(K) > 9 else math.inf
            for k, v in era.items():
                if k <= zece:
                    self._suma = None
                a = N.get(k)
                if a is None:
                    if v is not None:
                        sterse.append((PARTI[i], v[0], "0.0"))
                elif v is None or a[1] != v[1]:
                    puse.append((PARTI[i], a[0], a[1]))
        return sterse + puse

    def suma(self) -> int:
        """CRC32 pe primele 10 vânzări, apoi primele 10 cumpărări, ca `wsfeed.suma_carte`."""
        if self._suma is None:
            (kb, ka), (nb, na) = self.chei, self.niv
            self._suma = zlib.crc32("".join([na[k][2] for k in ka[:10]] + [nb[k][2] for k in kb[:10]]).encode())
        return self._suma

    def incrucisata(self) -> bool:
        b, a = self.chei
        return bool(b and a and -b[0] >= a[0])


class _Carti(fx.Flux):
    """Legătura cărții: se deschide abia când contul a cerut un registru."""
    cerute = ()

    def _deschide(self):
        while not self.cerute:
            if self.oprire.wait(0.05):
                raise ConnectionError("oprire")
        return super()._deschide()


class FluxV2:
    """Aceeași față ca `fluxuri.Flux`, pentru fluxul nou. `coada` primește numai mesaje în forma v1, plus ("J", text) pentru jurnal."""

    def __init__(self, coada, url, la_deschidere, tacere_s=fx.TACERE_S, adancimi=ADANCIMI):
        self.nume, self.coada, self.url, self.adancimi = "K", coada, url, tuple(adancimi)      # adancimi[0] = cea cerută acum
        self.lac = threading.Lock()                          # registrele și ce se spune contului despre ele
        self.cerute: dict = {}                               # piață -> fluxurile cerute de cont
        self.carti: dict = {}                                # piață -> registrul ei bun, sau None până vine instantaneul
        self.pe_server: set = set()                          # registrele cerute pe legătura de acum a cărții
        self.cerut_la: dict = {}
        self.tick: dict = {}                                 # piață -> [ora ultimului ticker primit, ora ultimului spus contului, tickerul]
        self.ult: dict = {}                                  # piață -> (ora, numărul) ultimei tranzacții
        self.gata = False                                    # contul știe că suntem legați
        self.viu = self.t_ora = 0.0                          # ultimul mesaj pe legătura tranzacțiilor; ultimul care avea oră
        self.ora_t = self.ora_b = 0                          # până la ce oră a bursei au ajuns tranzacțiile și cartea
        self.ramas, self.decalaj = 0, math.inf               # cu câte ms e legătura tranzacțiilor în urma cărții; diferența obișnuită dintre ceasurile lor
        self.bursa = None                                    # starea anunțată: online, maintenance, …
        self.sume, self.rele, self.fara_suma = [0, 0], {}, set()
        self.pierdute = self.repetate = self.neintelese = self.goluri = self.bune = self.refuzate = 0
        self.feluri: dict = {}                               # felul tranzacțiilor, așa cum îl scrie bursa -> câte
        self.spuse: set = set()                              # refuzurile scrise deja
        self.urme: list = []                                 # orele la care contul a tăiat cartea rămasă în urmă
        self.pinguri: dict = {}
        self._t_neinteles, self._req = -math.inf, 0
        self.t = fx.Flux("K", types.SimpleNamespace(put=self._de_la_t), url, lambda _f: la_deschidere(self), tacere_s)
        self.b = _Carti("KC", types.SimpleNamespace(put=self._de_la_b), url, lambda _f: self._cere_cartile(), min(TACERE_CARTE_S, tacere_s))
        self.t.name, self.b.name, self.b.cerute = "curajos-kraken", "curajos-kraken-carte", self.carti
        self.oprire = threading.Event()

    # ---------- fața lui `Flux` ----------
    @property
    def oprire(self):
        return self.t.oprire

    @oprire.setter
    def oprire(self, e):
        self.t.oprire = self.b.oprire = e

    sus = property(lambda self: self.t.sus)
    reconectari = property(lambda self: self.t.reconectari)
    mesaje = property(lambda self: self.t.mesaje + self.b.mesaje)
    octeti = property(lambda self: self.t.octeti + self.b.octeti)
    ultima_eroare = property(lambda self: self.t.ultima_eroare or self.b.ultima_eroare)

    def start(self):
        self.t.start()
        self.b.start()

    def opreste(self):
        self.t.opreste()
        self.b.opreste()

    def rupe(self, motiv: str):
        """Contul taie ce a rămas în urmă. Dacă numai cartea e de vină, tranzacțiile nu se pierd."""
        if self._in_urma() or not self.b.sus:
            return self.t.rupe(motiv)
        m = time.monotonic()
        self.urme = [x for x in self.urme if m - x < 1800] + [m]
        if len(self.urme) >= 3 and len(self.adancimi) > 1:
            self.urme = []
            self._mai_putin("cartea a rămas în urmă de trei ori în 30 de minute")
        self.b.rupe(motiv)

    def trimite(self, d: dict) -> bool:
        """O cerere a contului, în forma v1. Un registru cerut din nou („unsubscribe” + „subscribe”) vine de aici, dacă e bun; altfel, de la bursă. O piață e scoasă când nu mai are niciun flux cerut."""
        ce, feed, ids = d.get("event"), d.get("feed"), list(d.get("product_ids") or ())
        if feed not in CANALE or ce not in ("subscribe", "unsubscribe"):
            return self.sus                                  # pulsul vine singur la fluxul nou
        cer, renunta, m = [], [], time.monotonic()
        with self.lac:
            for s in ids:
                C = self.cerute.setdefault(s, set())
                if ce == "subscribe":
                    C.add(feed)
                    if feed != "book":
                        continue
                    r = self.carti.setdefault(s, None)
                    if r is not None:
                        self._instantaneu(s, r)
                    elif self.b.sus and m - self.cerut_la.get(s, -math.inf) > CERERE_S:
                        cer.append(s)
                else:
                    C.discard(feed)
                    if not C:
                        for D in (self.cerute, self.tick, self.ult, self.carti, self.cerut_la, self.rele):
                            D.pop(s, None)
                        renunta.append(s)
        bun = feed == "book" or self._cere(self.t, ce, feed, ids)
        for L in (renunta, cer):
            self._cere(self.b, "unsubscribe", "book", [s for s in L if s in self.pe_server])
        self._cere(self.b, "subscribe", "book", cer)
        return bun

    def stare(self) -> dict:
        return dict(adancime=self.adancimi[0], sume_bune=self.sume[0], sume_gresite=self.sume[1], fara_suma=sorted(self.fara_suma), goluri=self.goluri, tranzactii_pierdute=self.pierdute, repetate=self.repetate,
                    neintelese=self.neintelese, feluri=dict(self.feluri), bursa=self.bursa, reconectari=self.t.reconectari, reconectari_carte=self.b.reconectari, eroare=self.t.ultima_eroare, eroare_carte=self.b.ultima_eroare)

    # ---------- cererile spre bursă ----------
    def _cere(self, leg, ce, canal, ids) -> bool:
        if not ids or not leg.sus:
            return False
        p = {"channel": canal, "asset_class": "derivatives", "symbol": list(ids)}
        if canal == "book":
            p["depth"] = self.adancimi[0]
            (self.pe_server.update if ce == "subscribe" else self.pe_server.difference_update)(ids)
            if ce == "subscribe":
                self.cerut_la.update(dict.fromkeys(ids, time.monotonic()))
        if ce == "subscribe":
            p["snapshot"] = True
        self._req += 1
        return leg.trimite({"method": ce, "params": p, "req_id": self._req})

    def _cere_cartile(self):
        self.pe_server.clear()
        L = list(self.carti)
        for i in range(0, len(L), 40):
            self._cere(self.b, "subscribe", "book", L[i:i + 40])

    def _ping(self, leg):
        """Documentația cere cel puțin un ping pe minut."""
        m = time.monotonic()
        if m - self.pinguri.setdefault(leg.name, m) > fx.PING_S:
            self.pinguri[leg.name] = m
            self._req += 1
            leg.trimite({"method": "ping", "req_id": self._req})

    def _jurnal(self, text):
        self.coada.put(("J", text))

    def _mai_putin(self, motiv):
        self.adancimi = self.adancimi[1:]
        self._jurnal(f"cartea de pe fluxul nou Kraken: {motiv}; cer {self.adancimi[0]} niveluri")

    def _raspuns(self, d, leg):
        """Confirmarea sau refuzul unei cereri."""
        if d.get("method") != "subscribe" and not d.get("error") or d.get("method") in ("unsubscribe", "ping", "pong"):
            return
        if d.get("success"):
            self.bune += leg is self.b
            return
        r, e = d.get("result") or {}, str(d.get("error"))[:120]
        if leg is self.b:
            self.refuzate += 1
            if len(self.adancimi) > 1 and ("depth" in e.lower() or not self.bune and self.refuzate >= min(20, len(self.carti))):
                self._mai_putin(f"bursa refuză {self.adancimi[0]} niveluri ({e})")
                raise ConnectionError("adâncime refuzată")     # se leagă din nou, cu mai puține
        x = f"{r.get('channel') or 'abonare'} {r.get('symbol') or d.get('symbol') or '?'}: {e}"
        if x not in self.spuse:
            self.spuse.add(x)
            self._eroare(x)

    def _eroare(self, x):
        self.coada.put(("K", json.dumps({"event": "error", "message": x}, ensure_ascii=False)))

    def _neinteles(self, e, text):
        """Un mesaj stricat nu taie legătura; se scrie cel mult unul pe minut."""
        self.neintelese += 1
        m = time.monotonic()
        if m - self._t_neinteles > 60:
            self._t_neinteles = m
            self._eroare(f"mesaj neînțeles pe fluxul nou ({type(e).__name__}: {e}): {text[:80]}")

    # ---------- legătura cu tranzacțiile și tickerul ----------
    def _de_la_t(self, x):
        self.viu = time.monotonic()
        if x[1] is None:
            with self.lac:                                   # nimic despre registre între „jos” și „sus”
                self.gata, self.ramas, self.decalaj = x[2] == "sus", 0, math.inf
                self.coada.put(x)
            return
        try:
            d = json.loads(x[1])
            canal = d.get("channel")
            if canal == "ticker":
                for y in d["data"]:
                    self._ticker(y, d.get("type") == "update")
            elif canal == "trade":
                if d.get("type") == "update":                # un instantaneu ar fi cu tranzacții vechi: nu lovesc nimic
                    for y in sorted(d["data"], key=lambda y: y.get("trade_id") or 0):
                        self._tranzactie(y)
            elif canal == "heartbeat":
                self._puls()
            elif canal == "status":
                self._stare_bursa((d.get("data") or [{}])[0])
            else:
                self._raspuns(d, self.t)
        except NEINTELES as e:
            self._neinteles(e, x[1])

    def _ora(self, ts):
        x = max(self.ora_b - ts, 0)
        self.decalaj = min(self.decalaj, x)                  # dacă bursa ar scrie orele altfel pe cele două legături, cartea tot n-ar sta degeaba
        self.ora_t, self.ramas, self.t_ora = max(self.ora_t, ts), x - self.decalaj, self.viu

    def _tranzactie(self, x):
        s, nr, ts, p, q, parte = x["symbol"], x.get("trade_id"), _ms(x["timestamp"]), x["price"], x["qty"], x["side"]
        if parte not in PARTI or not (p > 0 and q > 0):
            raise ValueError("tranzacție fără preț, cantitate sau parte")
        self._ora(ts)
        ult, brut = self.ult.get(s), x.get("type") or x.get("ord_type")
        self.feluri[brut] = self.feluri.get(brut, 0) + 1
        d = {"feed": "trade", "product_id": s, "uid": f"v2:{nr}", "side": parte, "time": ts, "qty": q, "price": p}
        if isinstance(nr, int):                              # numărătoare fără salturi pe fiecare piață
            if ult and nr <= ult[1] and ts <= ult[0]:
                self.repetate += 1
                return
            self.pierdute += max(nr - ult[1] - 1, 0) if ult else 0
            self.ult[s], d["seq"] = (ts, nr), nr
        fel = _fel(x)
        if fel:
            d["type"] = fel
        self.coada.put(("K", json.dumps(d)))

    def _ticker(self, x, viu):
        s = x["symbol"]
        if "ticker" not in self.cerute.get(s, ()):
            return                                           # scoasă între timp
        d = {"feed": "ticker", "product_id": s, **{v: x[n] for n, v in TICKER.items() if x.get(n) is not None}}
        if x.get("timestamp"):
            d["time"] = _ms(x["timestamp"])
            if viu:                                          # instantaneul are ora ultimei schimbări, nu pe cea de acum
                self._ora(d["time"])
        if "funding_rate" not in d and "relative_funding_rate" not in d:
            d["relative_funding_rate"] = math.nan            # necunoscută: contul o păstrează pe cea dinainte, nu o ia drept zero
        self.tick[s] = [self.viu, self.viu, d]
        self._spune_ticker(d)

    def _spune_ticker(self, d):
        if self.bursa in OPRITA:
            d = {**d, "suspended": True}
        elif self.bursa in NUMAI_ASTEPTARE:
            d = {**d, "post_only": True}
        self.coada.put(("K", json.dumps(d)))

    def _puls(self):
        m, cer = self.viu, []
        if m - self.t_ora > TACERE_T_S:
            self.ramas = 0                                   # legătura e vie, dar n-a avut ce spune
        for s, v in list(self.tick.items()):
            if s not in self.cerute:
                self.tick.pop(s, None)                       # scoasă chiar când îi venea tickerul
            elif m - v[1] > REPETA_S:
                if m - v[0] <= REABONARE_S:
                    v[1] = m
                    self._spune_ticker(v[2])
                else:                                        # poate am rămas neabonați: până răspunde bursa, marcajul se învechește
                    v[1] = m + REABONARE_S - REPETA_S
                    cer.append(s)
        for ce in ("unsubscribe", "subscribe"):
            self._cere(self.t, ce, "ticker", cer)
        self.coada.put(("K", '{"feed":"heartbeat"}'))
        self._ping(self.t)

    def _stare_bursa(self, x):
        st = x.get("futures_exchange") or x.get("system")
        if st and st != self.bursa:
            era, self.bursa = self.bursa, st
            if era or st != "online":
                self._jurnal(f"Kraken anunță starea bursei: {st}")
            for v in list(self.tick.values()):               # contul află pe loc, nu la tickerul următor
                self._spune_ticker(v[2])

    # ---------- legătura cu cartea ----------
    def _in_urma(self) -> bool:
        """Legătura tranzacțiilor tace sau e în urma cărții."""
        return self.gata and (self.ramas > AVANS_MS or time.monotonic() - self.viu > TACERE_T_S)

    def _de_la_b(self, x):
        if x[1] is None:
            self.bune = self.refuzate = 0
            if x[2] == "jos":
                with self.lac:
                    self.pe_server.clear()
                    for s, r in self.carti.items():
                        if r is not None:
                            self._gol(s, r, max(self.ora_b, self.ora_t))
            return
        while self._in_urma() and not self.oprire.is_set():
            time.sleep(0.02)
        try:                                                 # textul exact al numerelor intră în suma de control, deci rămâne text
            d = json.loads(x[1], parse_float=str, parse_int=str) if '"book"' in x[1][:80] else json.loads(x[1])
            canal = d.get("channel")
            if canal == "book":
                self._carte(d["data"], d.get("type") == "snapshot")
            elif canal == "heartbeat":
                self._ping(self.b)
            elif canal is None:
                self._raspuns(d, self.b)
        except NEINTELES as e:
            self._neinteles(e, x[1])

    def _carte(self, date, instantaneu):
        with self.lac:
            for x in date:
                s = x["symbol"]
                r = self.carti.get(s)
                if s not in self.carti or r is None and not instantaneu:
                    continue                                 # piață scoasă sau rest dintr-o abonare veche
                if instantaneu:
                    r = CarteV2(self.adancimi[0], r.seq if r else 0)
                    self.bune += 1                           # adâncimea e primită
                L, ts = r.aplica(x), _ms(x["timestamp"]) if x.get("timestamp") else self.ora_b
                r.ts, self.ora_b = ts, max(self.ora_b, ts)
                if not self._buna(s, r, x.get("checksum"), instantaneu):
                    self._gol(s, r, ts)
                elif instantaneu:
                    self.carti[s] = r
                    self._instantaneu(s, r)
                elif self.gata:
                    for parte, p, q in L:
                        r.seq += 1
                        self.coada.put(("K", f'{{"feed":"book","product_id":"{s}","side":"{parte}","seq":{r.seq},"price":{p},"qty":{q},"timestamp":{ts}}}'))

    def _buna(self, s, r, suma, instantaneu) -> bool:
        if r.cu_suma and suma is not None:
            if int(suma) == r.suma():
                self.sume[0] += 1
                if instantaneu:
                    self.rele.pop(s, None)
                return True
            self.sume[1] += 1
            if not instantaneu:
                return False
            self.rele[s] = self.rele.get(s, 0) + 1
            if self.rele[s] < 2:
                return False
            r.cu_suma = False                                # nici al doilea instantaneu la rând nu iese: nu registrul e greșit, ci socoteala sumei
            if not self.fara_suma:
                self._jurnal(f"suma de control a cărții nu iese nici pe instantaneu ({s}); acolo merg fără ea")
            self.fara_suma.add(s)
        return not r.incrucisata()

    def _gol(self, s, r, ts):
        """Registrul nu mai e bun. Contul vede un număr sărit și îl cere din nou, ca la v1."""
        self.carti[s] = None
        self.goluri += 1
        if self.gata:
            self.coada.put(("K", f'{{"feed":"book","product_id":"{s}","side":"buy","seq":{r.seq + 2},"price":0,"qty":0,"timestamp":{ts}}}'))

    def _instantaneu(self, s, r):
        if self.gata:
            b, a = (",".join([f'{{"price":{N[k][0]},"qty":{N[k][1]}}}' for k in K]) for K, N in zip(r.chei, r.niv))
            self.coada.put(("K", f'{{"feed":"book_snapshot","product_id":"{s}","timestamp":{r.ts},"seq":{r.seq},"bids":[{b}],"asks":[{a}]}}'))


# ---------- alegerea ----------
def permise(acum_ms: float, steag=None) -> list:
    """Fluxurile care se pot folosi acum, în ordinea preferinței. Steagul „vechi” nu mai contează după 28 februarie 2027."""
    s = acum_ms / 1000
    if s >= VECHI_PANA_LA:
        return ["nou"]
    return ["nou", "vechi"] if steag == "nou" or steag != "vechi" and s >= VECHI_PANA else ["vechi", "nou"]


def citeste_steag(cale):
    """„nou”, „vechi” sau None, oricum ar fi scris Windows fișierul (UTF-8 cu sau fără semn la început, UTF-16)."""
    try:
        b = Path(cale).read_bytes().replace(b"\0", b"").lstrip(b"\xef\xbb\xbf\xff\xfe \t\r\n").lower()
    except (OSError, TypeError):
        return None
    return next((x for x in ("nou", "vechi") if b.startswith(x.encode())), None)


def raspunde(url: str) -> bool:
    """Serverul primește legături? Dacă nu, e căzut internetul și n-are rost să schimbăm fluxul."""
    u = urlsplit(url)
    try:
        socket.create_connection((u.hostname, u.port or (443 if u.scheme == "wss" else 80)), 5).close()
        return True
    except OSError:
        return False


class _Usa:
    """Coada văzută de fluxul de acum. După o schimbare, cel vechi nu mai poate spune nimic."""

    def __init__(self, coada):
        self.coada, self.deschisa, self.sus, self.date = coada, True, False, False

    def put(self, x):
        if not self.deschisa:
            return
        if x[0] == "K":
            if x[1] is None:
                self.sus = x[2] == "sus"
            elif x[1].startswith('{"feed":"book'):           # fără registre contul nu poate face nimic: numai ele se socotesc date
                self.date = True
        self.coada.put(x)


class FluxKraken(threading.Thread):
    """Legătura cu Kraken pe care o vede contul: fluxul vechi până la 22 februarie 2027, de atunci cel nou. Un flux care nu mai dă registre timp de 10 minute îi lasă locul celuilalt, dacă serverul aceluia
    răspunde (altfel e căzut internetul). Fișierul date/curajos/FLUX_V2 hotărăște altfel: `nou` pornește fluxul nou de azi, `vechi` îl ține pe cel vechi până la 28 februarie 2027. Se citește din mers.
    Pe altă adresă decât cea a bursei (probe) nu se schimbă nimic."""

    def __init__(self, coada, url_vechi, la_deschidere, ceas, dosar=None, url_nou=None, rabdare_s=RABDARE_S):
        super().__init__(name="curajos-flux", daemon=True)
        self.nume, self.coada, self.la_deschidere, self.ceas = "K", coada, la_deschidere, ceas
        self.adrese = {"vechi": url_vechi, "nou": url_nou or (WS_URL_NOU if url_vechi == fx.KRAKEN_WS else None)}
        self.steag = None if dosar is None else Path(dosar) / STEAG
        self.lac, self._oprire = threading.RLock(), threading.Event()
        self.rabdare_s = self.rabdare = rabdare_s            # se dublează la fiecare schimb fără folos, până vin iar date (altfel, într-o întreținere, am tot sări de pe unul pe altul)
        self.picat, self.cheie = None, None                  # fluxul lăsat fiindcă nu dădea date; (steagul, ordinea) de atunci
        self._incearca, self._reconectari = 0.0, 0
        self._leaga(self._tinta()[0])

    # ---------- fața lui `Flux` ----------
    @property
    def oprire(self):
        return self._oprire

    @oprire.setter
    def oprire(self, e):
        self._oprire, self.f.oprire = e, type(e)()

    url = property(lambda self: self.adrese[self.care])
    sus = property(lambda self: getattr(self.f, "sus", False))
    reconectari = property(lambda self: self._reconectari + self.f.reconectari)
    mesaje = property(lambda self: self.f.mesaje)
    octeti = property(lambda self: self.f.octeti)
    ultima_eroare = property(lambda self: self.f.ultima_eroare)

    def trimite(self, d: dict) -> bool:
        return self.f.trimite(d)

    def rupe(self, motiv: str):
        self.f.rupe(motiv)

    def opreste(self):
        with self.lac:
            self._oprire.set()
            self.f.opreste()

    def start(self):
        if self.care == "nou":
            self.coada.put(("J", "datele vin de pe fluxul nou Kraken (uws.kraken.com)"))
        self.f.start()
        super().start()

    # ---------- alegerea ----------
    def _tinta(self) -> tuple:
        """(fluxul care ar trebui folosit, ce e voie acum)."""
        if self.adrese["nou"] is None:
            return "vechi", ["vechi"]
        st = citeste_steag(self.steag)
        L = permise(self.ceas.brut() + self.ceas.corectie, st)
        if (st, L) != self.cheie:                            # altă dată sau alt steag: ce a picat înainte nu mai contează
            self.cheie, self.picat = (st, L), None
        return next((x for x in L if x != self.picat), L[0]), L

    def vezi(self):
        """O dată pe secundă: e la rând alt flux? Orele sunt ale ceasului contului."""
        (tinta, L), m = self._tinta(), self.ceas.brut() / 1000
        if self.usa.date:
            self.usa.date, self.t_date, self.rabdare = False, m, self.rabdare_s
        tace, alt = m - self.t_date, next((x for x in L if x != self.care), None)
        if tinta != self.care:
            de_ce = "așa cere fișierul FLUX_V2" if tinta == self.cheie[0] else "cel vechi se închide la 1 martie 2027" if tinta == "nou" else "fișierul FLUX_V2 nu mai cere altul"
            self._trece(tinta, f"trec pe fluxul {tinta} Kraken: {de_ce}")
        elif alt is None or tace < self.rabdare * 0.9:
            self._raspunde_de = None
        else:                                                # din ultimul minut al așteptării: serverul celălalt răspunde, și nu abia de acum?
            if m >= self._incearca:
                self._incearca = m + self.rabdare_s / 30
                self._raspunde_de = (self._raspunde_de or m) if raspunde(self.adrese[alt]) else None
            if tace >= self.rabdare and self._raspunde_de is not None and m - self._raspunde_de >= self.rabdare_s / 20:
                self.picat, self.rabdare = self.care, min(2 * self.rabdare, 16 * self.rabdare_s)
                self._trece(alt, f"fluxul {self.care} Kraken nu mai dă date de {round(tace / 60)} minute; trec pe cel {alt}")

    def _leaga(self, care):
        self.care, self.usa, self._raspunde_de, self.t_date = care, _Usa(self.coada), None, self.ceas.brut() / 1000
        self.f = (fx.Flux if care == "vechi" else lambda _n, *a: FluxV2(*a))("K", self.usa, self.adrese[care], self.la_deschidere, fx.TACERE_S)

    def _trece(self, care, motiv):
        with self.lac:
            if self._oprire.is_set():
                return
            f, u = self.f, self.usa
            u.deschisa = False
            self._reconectari += f.reconectari + 1
            f.opreste()
            if u.sus:
                self.coada.put(("K", None, "jos", "schimb fluxul"))
            self.coada.put(("J", motiv))
            self._leaga(care)
            self.f.oprire = type(self._oprire)()
            self.f.start()

    def run(self):
        while not self._oprire.wait(1.0):
            try:
                self.vezi()
            except Exception as e:  # noqa: BLE001 — alegerea nu are voie să oprească datele
                self.coada.put(("E", f"alegerea fluxului Kraken: {type(e).__name__}: {e}"[:200]))
