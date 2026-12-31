"""Datele vii ale contului curajos: legăturile lui proprii cu Kraken Futures și Binance (numai citire publică), registrele întregi, starea fiecărei piețe.

Aceeași logică dovedită la `plasa/proces.py`: fiecare mesaj se prelucrează la ora la care ajunge la rând; când datele Kraken ale unei piețe nu mai sunt bune, gazda află și retrage ordinele;
dacă Binance rămâne în urmă, reperul trece imediat pe marcajul Kraken și revine după un minut bun; un flux rămas în urmă peste 10 s se taie și se leagă din nou.

Când Kraken tace peste 3 secunde sau legătura cade, gazda află (`rupt`), iar la întoarcere primește, pe fiecare piață, tranzacțiile din pauză (`intors`): Kraken trimite la abonare ultimele lui 100.
La fluxul nou (`flux_v2.py`, din 22 februarie 2027) cele 100 nu mai vin.
După 60 de secunde fără nicio dată de la el, gazda află și că bursa ne-a anulat singură ordinele (`intrerupator`): cât nu avem legătură, semnul nostru de viață nu ajunge acolo.

Gazda (cine folosește fluxul) primește, în ordine: `inainte(t)` înaintea oricărei schimbări, `bate(t)` la fiecare trecere a buclei, apoi `carte(p, t)`, `carte_traversata(p, t)`, `tranzactie(p, t, cumparare, P, cant, ora_bursei, fel)`,
`reper(p, t, fel)`, `calitate(p, t)`, `marimi(p, t)`, `reper_schimbat(p)`, `secunda(t)`, `minut(t)`; o dată pe oră, `lista(instrumente, tickere, t)`."""
from __future__ import annotations

import gzip
import json
import math
import queue
import threading
import time
import urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..plasa import fluxuri as fx
from . import flux_v2
from .garda import cu_termen
from .piata import PiataVie

UMPLU = frozenset(("fill", "liquidation", "partialLiquidation", "coveredLiquidation"))      # tipurile care trec prin registru
NU_UMPLU = frozenset(("block", "assignment", "termination"))
FEEDURI = ("ticker", "trade", "book")
MIN = 60000
FINANTARE_MAX = 0.01                                         # o rată de peste 1% pe oră nu există pe Kraken (plafonul e 0,5%): e o cifră greșită
MARCAJ_SALT = 0.10                                           # un marcaj la peste 10% de mijlocul registrului viu nu se crede până nu îl confirmă registrul sau tickerul următor
INCALZIRE = "încălzire"                                      # datele sunt bune, dar piața nu are încă istorie destulă ca să se deschidă ceva pe ea
VOLUM_MIN_USD = 100_000.0                                    # piețele nestudiate intră numai peste atâta volum pe zi
REVINE_S = 10.0                                              # cel mult atât între două încercări de a ne lega din nou de Kraken
LIMITE_FLUX = dict(intarziere_max_ms=2000, revenire_ms=1000, tacere_kraken_ms=3000, intrerupator_ms=60000, tacere_binance_ms=10000, flux_in_urma_taie_ms=10000, marcaj_vechi_ms=120000, binance_revine_ms=60000,
                   binance_ritm_min=10, spread_max_pb=100.0, spread_min_pb=60.0, spread_ori_obisnuit=3.0, finantare_max_ora=0.001)


def citeste_comprimat(url: str, timeout: float = 12.0):
    """Ca `fluxuri.citeste` (numai GET, numai la adresele publice de acolo), dar cere răspunsul comprimat: de circa zece ori mai mic."""
    if not url.startswith(fx.PERMISE):
        raise ValueError("sursă nepermisă")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept-Encoding": "gzip"}), timeout=timeout) as f:
        b = f.read(32 * 1024 * 1024)
    return json.loads(gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b)


def _flux_b(simbol) -> str:
    return simbol.lower() + "@aggTrade"


def fise_statice() -> dict:
    return json.loads(Path(__file__).with_name("piete.json").read_text(encoding="utf-8"))


def o_piata(pf, x, k, s, z, oaspete=False):
    """O piață vie din fișa bursei `x`, tickerul `k`, ce știm noi despre ea `s` și sămânța plasei `z`; None dacă nu i se știe pasul de preț. Un oaspete (adăugat pe viu) pornește
    numai pe Kraken; perechea de pe Binance i-o dă `FluxViu.leaga`."""
    s, z = dict(s or {}), z or {}
    if k.get("volumeQuote") is not None:
        s["adv_usd"] = max(float(k["volumeQuote"]), float(s.get("adv_usd") or 0)) if not s.get("studiata") else s["adv_usd"]
    if not s.get("S") and k.get("bid") and k.get("ask"):
        s["S"] = 2e4 * (k["ask"] - k["bid"]) / (k["ask"] + k["bid"])
    s["pas"] = float(x["tickSize"]) if x else z.get("pas")
    s["zecimale"] = int(x.get("contractValueTradePrecision") or 0) if x else z.get("zecimale")
    if oaspete:
        s.update(binance=None, adv_usd=float(k.get("volumeQuote") or 0.0))
    if not s["pas"]:
        return None
    p = PiataVie(pf, s, x)
    p.oaspete = oaspete
    return p


def univers(instrumente=None, tickere=None, volum_min=VOLUM_MIN_USD, pastreaza=(), vechi=(), perechi=None) -> dict:
    """{simbol: PiataVie}: cele 68 studiate, orice perpetuă PF_ cu volum destul și cele din `pastreaza` (pe care contul are poziții), chiar suspendate. Cele din `vechi` (urmărite până acum) rămân și la jumătate din
    volumul cerut, ca lista să nu se schimbe la fiecare repornire. Fără răspuns de la bursă: numai lista de pe disc (marja se socotește atunci la 2×, prudent). `perechi`: {simbol: [perechea Binance,
    scara]} pentru contractele care nu erau în fișa noastră, găsite de cont din mers."""
    from ..plasa.samanta import seminte
    st, sem = fise_statice(), seminte()["piete"]
    afara = set(st["excluse"])
    I = {x["symbol"]: x for x in instrumente or ()}
    intretinere = 2 * sum(not x.get("tradeable", True) for x in I.values()) > len(I)      # bursa întreagă e oprită: piețele rămân, suspendate, altfel contul ar merge fără ele până la repornirea următoare
    T = {x["symbol"]: x for x in tickere or () if x.get("symbol")}
    o = {}
    for pf in sorted(set(st["piete"]) | {s for s in I if s.startswith("PF_")}):
        x, s, k = I.get(pf), st["piete"].get(pf) or {}, T.get(pf) or {}
        if pf in afara or (I and (x is None or x.get("isExpired") or not x.get("tradeable", True) and pf not in pastreaza and not intretinere)):
            continue
        volum = max(float(k.get("volumeQuote") or 0), float(s.get("adv_usd") or 0))
        if not s.get("studiata") and pf not in pastreaza and volum < volum_min * (0.5 if pf in vechi else 1.0):
            continue
        if not s.get("binance") and pf in (perechi or {}):
            s = {**s, "binance": perechi[pf][0], "scara": perechi[pf][1]}
        p = o_piata(pf, x, k, s, sem.get(pf))
        if p is not None:
            p.suspendata = bool(x) and not x.get("tradeable", True)      # suspendată chiar la pornire, dar păstrată: până spune tickerul altceva
            o[pf] = p
    return o


class _Oprire(threading.Event):
    """`Flux` așteaptă între încercări tot mai mult, până la un minut. De Kraken ne legăm mai repede, ca ordinele anulate de bursă să fie la loc imediat ce răspunde."""

    def wait(self, timeout=None):
        return super().wait(None if timeout is None else min(timeout, REVINE_S))


class FluxViu:
    TIPURI_STIUTE = UMPLU | NU_UMPLU | {None}

    def __init__(self, piete: dict, gazda, ceas=None, get=None, lim=None, cu_fise=True):
        """cu_fise=False: la pornire bursa n-a răspuns; fișele contractelor (marja, pașii) se cer din nou după zece minute, nu abia peste o oră."""
        self.piete, self.g, self.lim = piete, gazda, {**LIMITE_FLUX, **(lim or {})}
        self.ceas = ceas or fx.Ceas()
        self.get, self.get_test = get or fx.citeste, get
        self.dupa_binance = {p.binance: p for p in piete.values() if p.binance}
        self.coada = fx.coada_noua()
        self.kr = self.bi = None
        self.k_sus = self.b_sus = self.veche_k = self.veche_b = False
        self.lag_k = self.lag_b = 0.0
        self.lag_min = None
        self.t_ult_k = self.t_ult_b = self.t_date_k = 0
        self.gol = None                                      # pauza de acum: {de_la, sus (ora reluării sau 0), gata: piețele lămurite, tranz: {piață: tranzacțiile din pauză}, nevazute, umpleri, usd,
        #                                                      ora: când ne-a anulat bursa ordinele (None = nu le-a anulat), anulate: câte, orbe: piețele fără tranzacțiile de până atunci}
        self.t_rau, self.t_rupt = {"K": 0, "B": 0}, {"K": 0, "B": 0}
        self.murdare: dict = {}                              # piețe cu cel mai bun preț schimbat, netransmis încă
        self.repere: dict = {}
        self.lag_istoric, self.lag_b_istoric = deque(maxlen=2000), deque(maxlen=2000)
        self.n = dict.fromkeys(("registru", "tranzactii", "ticker", "puls", "binance", "altele", "resincronizari", "marcaje_suspecte", "erori", "coada_max"), 0)
        self.tipuri: dict = {}
        self.comutari: dict = {}
        self.sec = self.min = None
        self.t_ajutor = self.t_instr = self.t_lista = 0
        self._fir_lista = self._fir_simboluri = self._fir_perechi = None
        self.url_b = None                                    # adresa Binance, de la `porneste`
        self.b_vii: set = set()                              # perechile adăugate din mers, cât sunt în lume
        self.b_noi: set = set()                              # din ele, cele necerute încă pe legătura de acum
        self.b_iesite: set = set()                           # cele la care nu s-a renunțat încă
        self.b_cerere = None                                 # cererea fără răspuns: (numărul ei, ora)
        self.b_nr, self.b_pe_viu = 0, True                   # b_pe_viu: Binance primește abonări pe o legătură deschisă; dacă nu, legătura se reface
        self.reci: list = []                                 # piețe care își așteaptă istoria (lumânările)
        self.cu_fise = cu_fise
        self._ajutor = None
        self.rest = False
        self._oprire = threading.Event()

    # ---------- pornire ----------
    def porneste(self, url_k=fx.KRAKEN_WS, url_b=fx.BINANCE_WS, incalzire=True):
        """Fără `incalzire` nu se face nicio citire REST, nici mai târziu (teste)."""
        self.rest = incalzire
        if incalzire:
            try:
                bun = cu_termen(lambda: self.ceas.masoara(get=self.get_test), 20)
            except TimeoutError:
                bun = False
            if not bun:
                self.g.eroare("ceas", "ora serverului Kraken nu s-a putut citi; o iau din flux")
        self.kr, self.url_b = flux_v2.FluxKraken(self.coada, url_k, self._aboneaza, self.ceas, getattr(self.g, "dosar", None)), url_b      # fluxul vechi sau cel nou, după dată
        self.kr.oprire = _Oprire()
        self.kr.start()
        if self.dupa_binance:
            self.bi = fx.flux_binance(self.coada, sorted(self.dupa_binance), url_b)
            self.bi.start()
        if incalzire:
            self._porneste_ajutor(list(self.piete), la_pornire=True)

    def _aboneaza(self, f):
        """La fiecare legare: toate piețele de acum (lista se schimbă pe parcurs)."""
        f.trimite({"event": "subscribe", "feed": "heartbeat"})
        L = list(self.piete)
        for feed in FEEDURI:
            for i in range(0, len(L), 40):
                f.trimite({"event": "subscribe", "feed": feed, "product_ids": L[i:i + 40]})

    # ---------- lista piețelor, pe viu ----------
    def adauga(self, p, t):
        """O piață nouă, fără repornire. De aici încolo e în dicționarul comun."""
        self.piete[p.simbol] = p
        p.t_resinc = t                                       # fără registru în 10 secunde, se cere din nou
        for feed in FEEDURI:
            if self.kr is not None:
                self.kr.trimite({"event": "subscribe", "feed": feed, "product_ids": [p.simbol]})

    def scoate(self, pf):
        p = self.piete.pop(pf)
        self.murdare.pop(p, None)
        self.repere.pop(p, None)
        if p.binance and self.dupa_binance.get(p.binance) is p:
            del self.dupa_binance[p.binance]
            self.b_vii.discard(p.binance)
            self.b_noi.discard(p.binance)
            self.b_iesite.add(p.binance)
            self._adresa_b()
        for feed in FEEDURI:
            if self.kr is not None:
                self.kr.trimite({"event": "unsubscribe", "feed": feed, "product_ids": [pf]})

    # ---------- perechile de pe Binance, pe viu ----------
    def leaga(self, p, simbol, scara) -> bool:
        """O piață care mergea numai pe Kraken își ia prețul și de pe Binance: pe legătura deschisă deja, iar istoria (abaterea, diferența obișnuită), din lumânări. Trece pe el abia după un minut bun, ca
        oricare alta, și numai dacă stau la cel mult 3% unul de altul."""
        if p.binance or simbol in self.dupa_binance:
            return False
        p.binance, p.scara = simbol, float(scara)
        self.dupa_binance[simbol] = p
        self.b_vii.add(simbol)
        self.b_noi.add(simbol)
        self.reci.append(p.simbol)
        self._adresa_b()
        if self.bi is None and self.url_b:                   # până acum nicio piață nu avea pereche
            self.bi = fx.flux_binance(self.coada, sorted(self.dupa_binance), self.url_b)
            self.bi.start()
        return True

    def _adresa_b(self):
        """Adresa următoarei legări le are pe toate cele de acum."""
        if self.bi is not None and self.dupa_binance:
            self.bi.url = fx.flux_binance(self.coada, sorted(self.dupa_binance), self.url_b).url

    def _cere_b(self, ce, simboluri) -> bool:
        self.b_nr += 1
        return self.bi.trimite({"method": ce, "params": [_flux_b(s) for s in sorted(simboluri)], "id": self.b_nr})

    def _aboneaza_b(self, t):
        """O dată pe secundă, cel mult două mesaje (Binance taie legătura la peste zece pe secundă): perechile noi se cer pe legătura deschisă, la cele ieșite se renunță. Dacă Binance nu confirmă în zece
        secunde sau refuză, nu se mai cere așa: legătura se reface, cel mult o dată la zece minute, iar adresa ei le are."""
        if self.bi is None or not self.b_sus:
            return
        gata, self.b_iesite = self.b_iesite - set(self.dupa_binance), set()
        if gata and self.b_pe_viu:
            self._cere_b("UNSUBSCRIBE", gata)
        if self.b_cerere is not None and t - self.b_cerere[1] > 10000:
            self._abonare_refuzata(t)
        if not self.b_noi or self.b_cerere is not None:
            return
        if not self.b_pe_viu:
            if t - self.t_rupt["B"] > 600000:
                self.t_rupt["B"], self.b_noi = t, set()
                self.bi.rupe("perechi noi")
            return
        if self._cere_b("SUBSCRIBE", self.b_noi):
            self.b_cerere, self.b_noi = (self.b_nr, t), set()

    def _abonare_refuzata(self, t):
        self.b_pe_viu, self.b_cerere, self.b_noi = False, None, set(self.b_vii)
        self.g.eveniment(t, "binance", "abonarea din mers nu a fost confirmată; perechile noi intră la refacerea legăturii")

    def _raspuns_b(self, d, text, t):
        """Un mesaj de la Binance care nu e tranzacție: confirmarea unei abonări sau o eroare."""
        self.n["altele"] += 1
        rau, c = "error" in d or "code" in d, self.b_cerere
        if rau:
            self.g.eroare("Binance", text[:200])
        if c is not None and d.get("id", c[0] if rau else None) == c[0]:      # o eroare poate veni și fără numărul cererii
            self.b_cerere = None
            if rau:
                self._abonare_refuzata(t)

    def cere_perechi(self):
        """Marcajele tuturor contractelor de pe Binance, într-o citire mică, din fir separat; la gazdă ajung prin `perechi`."""
        if not self.rest or (self._fir_perechi is not None and self._fir_perechi.is_alive()):
            return

        def lucru():
            try:
                self.coada.put(("P", {x["symbol"]: float(x["markPrice"]) for x in (self.get_test or citeste_comprimat)(fx.BINANCE_REST + "premiumIndex")}))
            except Exception as e:  # noqa: BLE001
                self.coada.put(("E", f"perechi Binance: {type(e).__name__}: {e}"[:200]))
        self._fir_perechi = threading.Thread(target=lucru, name="curajos-perechi", daemon=True)
        self._fir_perechi.start()

    def cere_lista(self, t):
        """Fișele și tickerele tuturor contractelor, citite de un fir separat, cel mult o dată pe minut; vin prin coadă, la gazdă ajung prin `lista`."""
        if not self.rest or t - self.t_lista < MIN or (self._fir_lista is not None and self._fir_lista.is_alive()):
            return
        self.t_lista = t

        def lucru():
            try:
                self.coada.put(("I", *(self.get(fx.KRAKEN_REST + ce)[ce] for ce in ("instruments", "tickers"))))
            except Exception as e:  # noqa: BLE001
                self.coada.put(("E", f"lista piețelor: {type(e).__name__}: {e}"[:200]))
        self._fir_lista = threading.Thread(target=lucru, name="curajos-lista", daemon=True)
        self._fir_lista.start()

    def cere_simboluri(self):
        """Numai numele contractelor de la bursă, comprimate, ca o citire pe minut să nu coste nimic; ajung la gazdă prin `simboluri`."""
        if not self.rest or (self._fir_simboluri is not None and self._fir_simboluri.is_alive()):
            return

        def lucru():
            try:
                self.coada.put(("N", [x["symbol"] for x in (self.get_test or citeste_comprimat)(fx.KRAKEN_REST + "tickers")["tickers"] if x.get("symbol")]))
            except Exception as e:  # noqa: BLE001
                self.coada.put(("E", f"simboluri: {type(e).__name__}: {e}"[:200]))
        self._fir_simboluri = threading.Thread(target=lucru, name="curajos-simboluri", daemon=True)
        self._fir_simboluri.start()

    def _porneste_ajutor(self, incalzire=(), la_pornire=False):
        """Citirile REST lente stau într-un fir separat; rezultatele vin prin aceeași coadă."""
        if self._ajutor is not None and self._ajutor.is_alive():
            return

        def cere(f, *a):
            try:
                return f(*a, self.get)
            except Exception:  # noqa: BLE001 — a doua încercare după o pauză (de obicei: prea multe cereri deodată)
                time.sleep(3)
                return f(*a, self.get)

        def una(pf):
            p, acum = self.piete.get(pf), int(time.time())
            if p is None:
                return                                       # a ieșit între timp
            try:
                m, b = cere(fx.lumanari_kraken, pf, acum - 14400, acum), None
                if p.binance:
                    try:
                        b = cere(fx.lumanari_binance, p.binance, 240, acum)
                    except Exception as e:  # noqa: BLE001 — fără Binance rămâne marcajul
                        self.coada.put(("E", f"lumânări Binance {p.binance}: {type(e).__name__}: {e}"[:200]))
                self.coada.put(("R", (pf, m, b)))
            except Exception as e:  # noqa: BLE001
                self.coada.put(("E", f"lumânări {pf}: {type(e).__name__}: {e}"[:200]))

        def lucru():
            if incalzire:
                with ThreadPoolExecutor(6) as g:
                    list(g.map(una, incalzire))
            if not la_pornire:
                self.ceas.masoara(3, get=self.get_test)
        self._ajutor = threading.Thread(target=lucru, name="curajos-ajutor", daemon=True)
        self._ajutor.start()

    def _instrumente(self, L, t):
        """O dată pe oră: fișele la zi (marjă, protecție), piețele suspendate, pașii schimbați."""
        I = {x["symbol"]: x for x in L}
        for pf, p in self.piete.items():
            x = I.get(pf)
            p.suspendata = not x or not x.get("tradeable", True) or bool(x.get("suspended")) or bool(x.get("postOnly")) or bool(x.get("isExpired"))
            if not x:
                continue
            p.pune_fisa(x)
            pas, zec = float(x["tickSize"]), x.get("contractValueTradePrecision")
            lot = 10.0 ** -int(zec) if zec is not None else p.lot
            if pas != p.pas or lot != p.lot:
                p.pas = p.carte.pas = pas
                p.lot = lot
                self.g.pas_schimbat(p, t)
                self._cere_registru(p, t)
                self._calitate(p, t)

    # ---------- mesaje ----------
    def mesaj(self, it, t):
        """it = (nume, text) de la fluxuri, (nume, None, "sus"|"jos", motiv), ("R" / "I" / "E", …) din firul ajutător."""
        n = it[0]
        self.g.inainte(t)
        if n == "K":
            self.t_ult_k = t
            if it[1] is None:
                return self._legatura_k(it[2] == "sus", it[3], t)
            d = json.loads(it[1])
            f = d.get("feed")
            if "event" in d:                                 # un salut sau o abonare nu înseamnă că bursa merge
                self.n["altele"] += 1
                if d["event"] in ("error", "alert") or str(d["event"]).endswith("failed"):
                    self.g.eroare("Kraken", it[1][:200])
                return
            if self.tace_de_mult(t):
                self._intrerupe(t)                           # întâi asta: ce am trimis în pauză nu a ajuns
            self.t_date_k = t
            if f == "book":
                self._registru(d, t)
            elif f == "trade":
                self._tranzactie(d, t)
            elif f == "ticker":
                self._ticker(d, t)
            elif f == "heartbeat":
                self.n["puls"] += 1
            elif f == "book_snapshot":
                p = self.piete.get(d.get("product_id"))
                if p is not None:
                    p.carte.instantaneu(d)
                    p.t_resinc = 0
                    self.murdare[p] = t
                    self._lamureste(p, t)
                    self._calitate(p, t)
            elif f == "trade_snapshot":
                self._tranzactii_din_pauza(d, t)
            else:
                self.n["altele"] += 1
        elif n == "B":
            self.t_ult_b = t
            if it[1] is None:
                return self._legatura_b(it[2] == "sus", it[3], t)
            d = json.loads(it[1])
            d = d.get("data") or d
            if d.get("e") == "aggTrade":
                self._binance(d, t)
            else:
                self._raspuns_b(d, it[1], t)
        elif n == "R":
            pf, m, b = it[1]
            p = self.piete.get(pf)
            if p is not None:
                p.incalzeste(m, b)
                self.g.marimi(p, t)
                self._calitate(p, t)
        elif n == "I":
            self._instrumente(it[1], t)
            if len(it) > 2:
                self.g.lista(it[1], it[2], t)
        elif n == "N":
            self.g.simboluri(it[1], t)
        elif n == "P":
            self.g.perechi(it[1], t)
        elif n == "E":
            self.g.eroare("fir ajutător", it[1])
        elif n == "J":
            self.g.eveniment(t, "kraken", it[1])

    def _intarziere(self, ora_bursei, t):
        x = t - ora_bursei
        if self.ceas.eroare_ms is None:                      # fără ora serverului: întârzierea față de cel mai rapid mesaj văzut
            self.lag_min = x if self.lag_min is None or x < self.lag_min else self.lag_min
            x -= self.lag_min
        self.lag_k += 0.05 * (x - self.lag_k)
        self.lag_istoric.append(x)

    def _registru(self, d, t):
        self.n["registru"] += 1
        p = self.piete.get(d["product_id"])
        if p is None:
            return
        c = p.carte
        if p in self.murdare and d["timestamp"] != c.ts:
            self._carte(p, t)                                # stările de la milisecunde diferite se transmit pe rând
        r = c.modificare(d)
        self._intarziere(d["timestamp"], t)
        if r == -1:
            self.n["resincronizari"] += 1
            p.resinc += 1
            self._cere_registru(p, t)
            self._calitate(p, t)
            return
        if r == 1:
            self.murdare[p] = t
        if d["qty"] == 0:
            self.g.nivel_disparut(p, d["side"] == "buy", round(d["price"] / p.pas))
        elif r == 0:
            self.g.carte_traversata(p, t)

    def _cere_registru(self, p, t):
        p.t_resinc = t
        p.carte.goleste()
        if self.kr is not None:
            self.kr.trimite({"event": "unsubscribe", "feed": "book", "product_ids": [p.simbol]})
            self.kr.trimite({"event": "subscribe", "feed": "book", "product_ids": [p.simbol]})

    def _tranzactie(self, d, t):
        self.n["tranzactii"] += 1
        p = self.piete.get(d["product_id"])
        if p is None:
            return
        self._intarziere(d["time"], t)
        if p in self.murdare:
            self._carte(p, t)
        p.ult_tranz = (d["time"], d.get("seq") or 0)
        cumparare, P, q, fel = d["side"] == "buy", round(d["price"] / p.pas), d["qty"], d.get("type")
        self.tipuri[fel] = self.tipuri.get(fel, 0) + 1
        if fel in UMPLU or fel is None:                      # blocurile, atribuirile și tipurile necunoscute nu trec prin registru, din câte știm: nu umplu nimic, dar se numără
            self.g.tranzactie(p, t, cumparare, P, q, d["time"], fel)

    def _ticker(self, d, t):
        self.n["ticker"] += 1
        p = self.piete.get(d.get("product_id"))
        if p is None:
            return
        inchisa, p.suspendata = p.suspendata, bool(d.get("suspended")) or bool(d.get("post_only"))      # întâi asta: primul ticker al unei suspendări poate veni cu un marcaj de necrezut
        if inchisa and not p.suspendata:
            p.t_redeschisa = d.get("time") or t
        mk = d.get("markPrice")
        if not mk or not 0 < mk < math.inf:
            return
        m, ult, p.marcaj_ult = p.mijloc, p.marcaj_ult, mk
        if m and abs(mk / m - 1) > MARCAJ_SALT and not (ult and abs(mk / ult - 1) <= MARCAJ_SALT):
            self.n["marcaje_suspecte"] += 1
            self.g.eveniment(t, "marcaj", f"{p.simbol}: marcaj {mk:g}, registrul la {m:g}; aștept încă un ticker")
            return
        p.marcaj_ant = p.marcaj if p.t_marcaj else None      # marcajul reluat din registru la pornire nu e un ticker
        p.marcaj, p.t_marcaj = float(mk), t
        p.t_marcaj_sursa = d.get("time", t)                  # V2 poate repeta ultimul ticker, cu ora inițială
        r = d.get("relative_funding_rate")
        p.rata_observata = r is not None or d.get("funding_rate") is not None  # doar pentru lecții, unde lipsa nu înseamnă zero
        if r is None:
            f = d.get("funding_rate")
            r = f / mk if f else 0.0
        p.rata_de_aflat = False
        if abs(r) <= FINANTARE_MAX:                          # fals și la NaN: rămâne rata dinainte
            p.finantare_ora, p.finantare_rea = float(r), False
        elif not p.finantare_rea:
            p.finantare_rea = True
            self.g.eveniment(t, "finantare", f"{p.simbol}: rata de {r!r} pe oră nu se crede; rămâne {p.finantare_ora:g}")
        p.vol24 = float(d.get("volumeQuote") or p.vol24)
        p.observa_baza()
        if p.date_bune:
            self.g.reper(p, t, "marcaj")

    def _binance(self, d, t):
        self.n["binance"] += 1
        p = self.dupa_binance.get(d["s"])
        if p is None:
            return
        x = self.ceas.brut() + self.ceas.corectie_binance - d["T"] if self.ceas.eroare_ms is not None else 0.0
        self.lag_b += 0.05 * (x - self.lag_b)
        self.lag_b_istoric.append(x)
        pret = float(d["p"]) / p.scara
        p.t_pb = t
        p.nb += 1
        if pret != p.pb:
            p.pb = pret
            self.repere[p] = t

    def _carte(self, p, t):
        self.murdare.pop(p, None)
        c = p.carte
        if c.buna and p.date_bune:
            self.g.carte(p, t)

    def goleste_schimbarile(self, t):
        """La sfârșitul fiecărui lot de mesaje: gazda află ultimele stări."""
        if self.repere:
            for p in self.repere:
                if p.date_bune:
                    self.g.reper(p, t, "binance")
            self.repere.clear()
        for p in list(self.murdare):
            self._carte(p, t)

    # ---------- pauzele ----------
    def _rupe(self, t):
        """Din clipa asta mesajele noastre nu mai ajung la bursă. Dacă se rupe din nou înainte să ne lămurim, pauza e tot aceea."""
        if not self.t_date_k:
            return                                           # încă nu am fost legați niciodată
        self.gol = {**(self.gol or {"de_la": self.t_date_k, "nevazute": 0, "umpleri": 0, "usd": 0.0, "ora": None, "anulate": 0, "orbe": 0}), "sus": 0, "gata": set(), "tranz": {}}
        self.g.rupt(t)

    def tace_de_mult(self, t) -> bool:
        """A trecut un minut de la ultima dată primită de la Kraken: bursa ne-a anulat singură ordinele."""
        x = t - self.t_date_k
        return x >= self.lim["intrerupator_ms"] and x > self.lim["tacere_kraken_ms"] and self.t_date_k > 0

    def _intrerupe(self, t):
        """Se cheamă în fiecare secundă de la împlinirea minutului și încă o dată la prima dată primită, pentru ce am trimis între timp. Dacă bucla însăși a stat pe loc (calculatorul a dormit), legătura
        poate părea bună."""
        ora = self.t_date_k + self.lim["intrerupator_ms"]
        if self.gol is None or self.gol["gata"]:
            self._rupe(t)
        nou, self.gol["ora"] = self.gol["ora"] != ora, ora
        self.g.intrerupator(ora, t, nou)

    def _tranzactii_din_pauza(self, d, t):
        """Ultimele tranzacții ale pieței, trimise la abonare. La prima legare nu spun nimic; după o pauză, cele pe care nu le-am văzut lovesc ordinele rămase la bursă."""
        p = self.piete.get(d.get("product_id"))
        if p is None or self.gol is None or not self.gol["sus"]:
            return
        L, ult = sorted(d.get("trades") or (), key=lambda x: (x["time"], x.get("seq") or 0)), p.ult_tranz
        noi = [x for x in L if ((x["time"], x.get("seq") or 0) > ult if ult else x["time"] > self.gol["de_la"])]
        if noi and ult and ult[1] and noi[0].get("seq"):
            n = max(noi[0]["seq"] - ult[1] - 1, 0)           # mai vechi decât cele trimise acum: nu mai avem de unde le ști
            if n and self.gol["ora"] and noi[0]["time"] > self.gol["ora"]:
                self.gol["orbe"] += 1                        # nici câte au fost cât mai stăteau ordinele la bursă
            else:
                self.gol["nevazute"] += n
        if noi:
            p.ult_tranz = (noi[-1]["time"], noi[-1].get("seq") or 0)
        self.gol["tranz"][p.simbol] = [(x["side"] == "buy", round(x["price"] / p.pas), x["qty"], x["time"]) for x in noi if x.get("type") in UMPLU or x.get("type") is None]
        self._lamureste(p, t)

    def _lamureste(self, p, t, oricum=False):
        """Piața are și registrul nou, și tranzacțiile din pauză: gazda află ce s-a întâmplat cu ordinele ei."""
        g = self.gol
        if g is None or p.simbol in g["gata"] or not (oricum or (g["sus"] and p.carte.ok and p.simbol in g["tranz"])):
            return
        g["gata"].add(p.simbol)
        for k, x in zip(("umpleri", "usd", "anulate"), self.g.intors(p, t, g["tranz"].pop(p.simbol, ()))):
            g[k] += x

    def _incheie_pauza(self, t, tace):
        """La secundă: aceeași legătură și-a revenit (tranzacțiile au venit toate, la rândul lor; după un minut de tăcere, abia când fluxul a ajuns la zi) sau au trecut 10 secunde de la reluare și mai
        sunt piețe nelămurite."""
        g = self.gol
        if (not g["sus"] and self.k_sus and not tace and (not g["ora"] or self.lag_k <= self.lim["revenire_ms"])) or (g["sus"] and t - g["sus"] > 10000):
            for p in self.piete.values():
                self._lamureste(p, t, True)
        if all(pf in g["gata"] for pf in self.piete):
            self.gol = None
            self.g.pauza_incheiata(t, g)

    # ---------- starea datelor ----------
    def _legatura_k(self, sus, motiv, t):
        self.k_sus = sus
        if not sus:
            self._rupe(t)
        elif self.gol:
            self.gol["sus"] = t
        self.lag_k, self.lag_min, self.veche_k = 0.0, None, False
        if not self.gol or not self.gol["ora"]:              # într-o pauză lungă fiecare încercare ar lăsa rândul ei; încheierea pauzei spune când s-a terminat
            self.g.eveniment(t, "kraken", "legat" if sus else f"rupt: {motiv}")
        if not sus:
            self.murdare.clear()
        for p in self.piete.values():
            p.carte.goleste()
            p.t_resinc = t if sus else 0
            self._calitate(p, t)

    def _legatura_b(self, sus, motiv, t):
        self.b_sus = sus
        self.lag_b, self.veche_b, self.b_cerere = 0.0, False, None
        if sus:
            self.b_noi = set(self.b_vii) if self.b_pe_viu else set()      # legătura abia deschisă putea avea adresa de dinainte: se cer din nou, a doua oară nu strică
        self.g.eveniment(t, "binance", "legat" if sus else f"rupt: {motiv}")
        if not sus:
            for p in self.dupa_binance.values():
                p.pb, p.t_bi_bun = None, 0
                if p.cu_binance:
                    self._comuta(p, False, t)

    def _de_ce_nu(self, p, t):
        """None dacă datele pieței sunt bune acum; altfel motivul, pe înțeles."""
        if not self.k_sus:
            return "Kraken deconectat"
        if self.veche_k:
            return "fluxul Kraken e în urmă"
        c = p.carte
        if not c.ok:
            return "registrul se reface"
        if not c.buna:
            return "registru fără preț pe o parte"
        if p.inghetata:
            return "piața tace" if p.tacuta and not p.suspendata else "piața e suspendată"
        if not p.marcaj or t - p.t_marcaj > self.lim["marcaj_vechi_ms"]:
            return "marcaj vechi"
        if not p.S or not p.reper() or not p.oaspete and (p.sigma is None or p.baza is None):      # pe un oaspete joacă numai semnale: nu are nevoie de abaterea pe minut
            return INCALZIRE
        return None

    def _calitate(self, p, t):
        p.tacuta = t - max(p.t_marcaj, p.carte.ts) > self.lim["marcaj_vechi_ms"]
        m = self._de_ce_nu(p, t)
        bune, p.motiv = m is None, m
        if bune == p.date_bune:
            return
        p.date_bune = bune
        if bune:
            p.siguranta(self.lim)
            self.g.marimi(p, t)
        self.g.calitate(p, t)
        if bune:
            self.g.reper(p, t, "marcaj")
            self._carte(p, t)

    def _comuta(self, p, cu_binance, t):
        p.cu_binance = cu_binance
        p.calculeaza()
        self.comutari[cu_binance] = self.comutari.get(cu_binance, 0) + 1
        self.g.reper_schimbat(p)
        self.g.marimi(p, t)
        if p.date_bune and p.reper():
            self.g.reper(p, t, "binance" if cu_binance else "marcaj")

    # ---------- timpul ----------
    def bate(self, t):
        self.g.inainte(t)
        self.g.bate(t)
        if t // 1000 != self.sec:
            self._secunda(t)
        if t // MIN != self.min:
            self._minut(t)

    def _secunda(self, t):
        dt = min(1000 * (t // 1000 - self.sec), 60000) if self.sec is not None else 0
        self.sec = t // 1000
        L = self.lim
        tace = t - self.t_ult_k > L["tacere_kraken_ms"]
        if tace and self.k_sus and (self.gol is None or self.gol["sus"]):
            self._rupe(t)
        if self.gol:
            if self.tace_de_mult(t):
                self._intrerupe(t)
            self._incheie_pauza(t, tace)
        self.veche_k = self.lag_k > (L["revenire_ms"] if self.veche_k else L["intarziere_max_ms"]) or tace
        era, self.veche_b = self.veche_b, self.lag_b > (L["revenire_ms"] if self.veche_b else L["intarziere_max_ms"]) or t - self.t_ult_b > L["tacere_binance_ms"]
        if self.veche_b and not era and self.b_sus:
            self.g.binance_in_urma(t, self.lag_b, t - self.t_ult_b)
        for n, f, rau in (("K", self.kr, self.veche_k), ("B", self.bi, self.veche_b)):      # un flux rămas în urmă nu-și revine singur: îl tăiem și se leagă din nou
            self.t_rau[n] = (self.t_rau[n] or t) if rau and f is not None and f.sus else 0
            if self.t_rau[n] and t - self.t_rau[n] > L["flux_in_urma_taie_ms"] and t - self.t_rupt[n] > 60000:
                self.t_rupt[n], self.t_rau[n] = t, 0
                f.rupe("rămas în urmă")
        for p in self.piete.values():
            if p.binance:
                nou = p.reper_nou(self.b_sus and not self.veche_b and p.pb is not None and t - p.t_pb < 300000, t, L)
                if nou is not None:
                    self._comuta(p, nou, t)
            if p.t_resinc and self.k_sus and not p.carte.ok and t - p.t_resinc > 10000:
                self._cere_registru(p, t)
            self._calitate(p, t)
            p.ms_total += dt
            if not p.date_bune:
                p.ms_fara_date += dt
        self.comutari.clear()
        self._aboneaza_b(t)
        if self.reci and self.rest and (self._ajutor is None or not self._ajutor.is_alive()):
            self._porneste_ajutor([pf for pf in self.reci if pf in self.piete])
            self.reci = []
        self.g.secunda(t)

    def _minut(self, t):
        self.min = t // MIN
        for p in self.piete.values():
            p.minut()
            p.siguranta(self.lim)
            self.g.marimi(p, t)
        if self.rest and t - self.t_ajutor > 600000:
            if self.t_ajutor:
                self._porneste_ajutor([pf for pf, p in self.piete.items() if p.sigma is None])
                if t - self.t_instr >= 59 * MIN:
                    self.t_instr = t
                    self.cere_lista(t)
            else:
                self.t_instr = t if self.cu_fise else 0
            self.t_ajutor = t
        self.g.minut(t)

    # ---------- bucla ----------
    def ruleaza(self, oprire=None, durata_s=None):
        oprire = oprire or self._oprire
        q, ms, rau, bate = self.coada, self.ceas.ms, 0, getattr(getattr(self.g, "paznic", None), "bate", None)      # semnul către paza_proces, dacă procesul are paznic
        sf = time.monotonic() + durata_s if durata_s else None
        while not oprire.is_set() and (sf is None or time.monotonic() < sf):
            try:
                it = q.get(timeout=0.05)
            except queue.Empty:
                it = None
            k = 0
            while it is not None:
                t = ms()
                try:
                    self.mesaj(it, t)
                except Exception as e:  # noqa: BLE001 — un mesaj stricat nu oprește contul
                    self.n["erori"] += 1
                    self.g.eroare("mesaj", e)
                k += 1
                if k >= 400:
                    break
                try:
                    it = q.get_nowait()
                except queue.Empty:
                    it = None
            t = ms()
            if bate is not None:
                bate()
            try:
                self.goleste_schimbarile(t)
                self.bate(t)
                rau = 0
            except Exception as e:  # noqa: BLE001 — o socoteală greșită într-o secundă nu oprește contul; dacă se repetă fără oprire, procesul iese și paznicul îl repornește din registru
                rau += 1
                self.n["erori"] += 1
                self.g.eroare("bătaia ceasului", e)
                if rau >= 200:
                    raise
            if k >= 400:
                self.n["coada_max"] = max(self.n["coada_max"], q.qsize())

    def opreste(self):
        for f in (self.kr, self.bi):
            if f is not None:
                f.opreste()
