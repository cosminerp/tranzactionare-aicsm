"""Datele vii ale contului curajos: legăturile lui proprii cu Kraken Futures și Binance (numai citire publică), registrele întregi, starea fiecărei piețe.

Aceeași logică dovedită la `plasa/proces.py`: fiecare mesaj se prelucrează la ora la care ajunge la rând; când datele Kraken ale unei piețe nu mai sunt bune, gazda află și retrage ordinele;
dacă Binance rămâne în urmă, reperul trece imediat pe marcajul Kraken și revine după un minut bun; un flux rămas în urmă peste 10 s se taie și se leagă din nou.

Gazda (cine folosește fluxul) primește, în ordine: `inainte(t)` înaintea oricărei schimbări, apoi `carte(p, t)`, `carte_traversata(p, t)`, `tranzactie(p, t, cumparare, P, cant, ora_bursei, fel)`,
`reper(p, t, fel)`, `calitate(p, t)`, `marimi(p, t)`, `reper_schimbat(p)`, `secunda(t)`, `minut(t)`."""
from __future__ import annotations

import json
import math
import queue
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..plasa import fluxuri as fx
from .piata import PiataVie

UMPLU = frozenset(("fill", "liquidation", "partialLiquidation", "coveredLiquidation"))      # tipurile care trec prin registru
NU_UMPLU = frozenset(("block", "assignment", "termination"))
MIN = 60000
MARCAJ_SALT = 0.10                                           # un marcaj la peste 10% de mijlocul registrului viu nu se crede până nu îl confirmă registrul sau tickerul următor
VOLUM_MIN_USD = 100_000.0                                    # piețele nestudiate intră numai peste atâta volum pe zi
LIMITE_FLUX = dict(intarziere_max_ms=2000, revenire_ms=1000, tacere_kraken_ms=3000, tacere_binance_ms=10000, flux_in_urma_taie_ms=10000, marcaj_vechi_ms=120000, binance_revine_ms=60000,
                   binance_ritm_min=10, spread_max_pb=100.0, spread_min_pb=60.0, spread_ori_obisnuit=3.0, finantare_max_ora=0.001)


def fise_statice() -> dict:
    return json.loads(Path(__file__).with_name("piete.json").read_text(encoding="utf-8"))


def univers(instrumente=None, tickere=None, volum_min=VOLUM_MIN_USD, pastreaza=(), vechi=()) -> dict:
    """{simbol: PiataVie}: cele 68 studiate, orice perpetuă PF_ cu volum destul și cele din `pastreaza` (pe care contul are poziții). Cele din `vechi` (urmărite până acum) rămân și la jumătate din
    volumul cerut, ca lista să nu se schimbe la fiecare repornire. Fără răspuns de la bursă: numai lista de pe disc (marja se socotește atunci la 2×, prudent)."""
    from ..plasa.samanta import seminte
    st, sem = fise_statice(), seminte()["piete"]
    afara = set(st["excluse"])
    I = {x["symbol"]: x for x in instrumente or ()}
    T = {x["symbol"]: x for x in tickere or () if x.get("symbol")}
    o = {}
    for pf in sorted(set(st["piete"]) | {s for s in I if s.startswith("PF_")}):
        x, s, k = I.get(pf), dict(st["piete"].get(pf) or {}), T.get(pf) or {}
        if pf in afara or (I and (x is None or not x.get("tradeable", True) or x.get("isExpired"))):
            continue
        if k.get("volumeQuote") is not None:
            s["adv_usd"] = max(float(k["volumeQuote"]), float(s.get("adv_usd") or 0)) if not s.get("studiata") else s["adv_usd"]
        if not s.get("studiata") and pf not in pastreaza and float(s.get("adv_usd") or 0) < volum_min * (0.5 if pf in vechi else 1.0):
            continue
        if not s.get("S") and k.get("bid") and k.get("ask"):
            s["S"] = 2e4 * (k["ask"] - k["bid"]) / (k["ask"] + k["bid"])
        z = sem.get(pf) or {}
        s["pas"] = float(x["tickSize"]) if x else z.get("pas")
        s["zecimale"] = int(x.get("contractValueTradePrecision") or 0) if x else z.get("zecimale")
        if s["pas"]:
            o[pf] = PiataVie(pf, s, x)
    return o


class FluxViu:
    TIPURI_STIUTE = UMPLU | NU_UMPLU | {None}

    def __init__(self, piete: dict, gazda, ceas=None, get=None, lim=None, cu_fise=True):
        """cu_fise=False: la pornire bursa n-a răspuns; fișele contractelor (marja, pașii) se cer din nou după zece minute, nu abia a doua zi."""
        self.piete, self.g, self.lim = piete, gazda, {**LIMITE_FLUX, **(lim or {})}
        self.ceas = ceas or fx.Ceas()
        self.get, self.get_test = get or fx.citeste, get
        self.dupa_binance = {p.binance: p for p in piete.values() if p.binance}
        self.coada = fx.coada_noua()
        self.kr = self.bi = None
        self.k_sus = self.b_sus = self.veche_k = self.veche_b = False
        self.lag_k = self.lag_b = 0.0
        self.lag_min = None
        self.t_ult_k = self.t_ult_b = 0
        self.t_rau, self.t_rupt = {"K": 0, "B": 0}, {"K": 0, "B": 0}
        self.murdare: dict = {}                              # piețe cu cel mai bun preț schimbat, netransmis încă
        self.repere: dict = {}
        self.lag_istoric, self.lag_b_istoric = deque(maxlen=2000), deque(maxlen=2000)
        self.n = dict.fromkeys(("registru", "tranzactii", "ticker", "puls", "binance", "altele", "resincronizari", "marcaje_suspecte", "erori", "coada_max"), 0)
        self.tipuri: dict = {}
        self.comutari: dict = {}
        self.sec = self.min = None
        self.t_ajutor = self.t_instr = 0
        self.cu_fise = cu_fise
        self._ajutor = None
        self.rest = False
        self._oprire = threading.Event()

    # ---------- pornire ----------
    def porneste(self, url_k=fx.KRAKEN_WS, url_b=fx.BINANCE_WS, incalzire=True):
        """Fără `incalzire` nu se face nicio citire REST, nici mai târziu (teste)."""
        self.rest = incalzire
        if incalzire and not self.ceas.masoara(get=self.get_test):
            self.g.eroare("ceas", "ora serverului Kraken nu s-a putut citi; o iau din flux")
        self.kr = fx.flux_kraken(self.coada, self.piete, url_k)
        self.kr.start()
        if self.dupa_binance:
            self.bi = fx.flux_binance(self.coada, sorted(self.dupa_binance), url_b)
            self.bi.start()
        if incalzire:
            self._porneste_ajutor(list(self.piete), la_pornire=True)

    def _porneste_ajutor(self, incalzire=(), instrumente=False, la_pornire=False):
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
            p, acum = self.piete[pf], int(time.time())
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
            if instrumente:
                try:
                    self.coada.put(("I", self.get(fx.KRAKEN_REST + "instruments")["instruments"]))
                except Exception as e:  # noqa: BLE001
                    self.coada.put(("E", f"instrumente: {type(e).__name__}: {e}"[:200]))
        self._ajutor = threading.Thread(target=lucru, name="curajos-ajutor", daemon=True)
        self._ajutor.start()

    def _instrumente(self, L, t):
        """O dată pe zi: fișele la zi (marjă, protecție), piețele suspendate, pașii schimbați."""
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
            if "event" in d:
                self.n["altele"] += 1
                if d["event"] in ("error", "alert") or str(d["event"]).endswith("failed"):
                    self.g.eroare("Kraken", it[1][:200])
            elif f == "book":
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
                    self._calitate(p, t)
            elif f != "trade_snapshot":                      # ultimele tranzacții trimise la abonare nu umplu nimic
                self.n["altele"] += 1
        elif n == "B":
            self.t_ult_b = t
            if it[1] is None:
                return self._legatura_b(it[2] == "sus", it[3], t)
            d = json.loads(it[1])
            d = d.get("data") or d
            if d.get("e") == "aggTrade":
                self._binance(d, t)
        elif n == "R":
            pf, m, b = it[1]
            p = self.piete[pf]
            p.incalzeste(m, b)
            self.g.marimi(p, t)
            self._calitate(p, t)
        elif n == "I":
            self._instrumente(it[1], t)
        elif n == "E":
            self.g.eroare("fir ajutător", it[1])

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
        cumparare, P, q, fel = d["side"] == "buy", round(d["price"] / p.pas), d["qty"], d.get("type")
        self.tipuri[fel] = self.tipuri.get(fel, 0) + 1
        if fel in UMPLU or fel is None:                      # blocurile, atribuirile și tipurile necunoscute nu trec prin registru, din câte știm: nu umplu nimic, dar se numără
            self.g.tranzactie(p, t, cumparare, P, q, d["time"], fel)

    def _ticker(self, d, t):
        self.n["ticker"] += 1
        p = self.piete.get(d.get("product_id"))
        mk = d.get("markPrice")
        if p is None or not mk or not 0 < mk < math.inf:
            return
        m, ult, p.marcaj_ult = p.mijloc, p.marcaj_ult, mk
        if m and abs(mk / m - 1) > MARCAJ_SALT and not (ult and abs(mk / ult - 1) <= MARCAJ_SALT):
            self.n["marcaje_suspecte"] += 1
            self.g.eveniment(t, "marcaj", f"{p.simbol}: marcaj {mk:g}, registrul la {m:g}; aștept încă un ticker")
            return
        p.marcaj_ant = p.marcaj if p.t_marcaj else None      # marcajul reluat din registru la pornire nu e un ticker
        p.marcaj, p.t_marcaj = float(mk), t
        r = d.get("relative_funding_rate")
        if r is None:
            f = d.get("funding_rate")
            r = f / mk if f else 0.0
        p.finantare_ora = float(r)
        p.vol24 = float(d.get("volumeQuote") or p.vol24)
        p.suspendata = bool(d.get("suspended")) or bool(d.get("post_only"))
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

    # ---------- starea datelor ----------
    def _legatura_k(self, sus, motiv, t):
        self.k_sus = sus
        self.lag_k, self.lag_min, self.veche_k = 0.0, None, False
        self.g.eveniment(t, "kraken", "legat" if sus else f"rupt: {motiv}")
        if not sus:
            self.murdare.clear()
        for p in self.piete.values():
            p.carte.goleste()
            p.t_resinc = t if sus else 0
            self._calitate(p, t)

    def _legatura_b(self, sus, motiv, t):
        self.b_sus = sus
        self.lag_b, self.veche_b = 0.0, False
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
        if p.suspendata:
            return "piața e suspendată"
        if not p.marcaj or t - p.t_marcaj > self.lim["marcaj_vechi_ms"]:
            return "marcaj vechi"
        if p.sigma is None or p.baza is None or not p.S or not p.reper():
            return "încălzire"
        return None

    def _calitate(self, p, t):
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
        if t // 1000 != self.sec:
            self._secunda(t)
        if t // MIN != self.min:
            self._minut(t)

    def _secunda(self, t):
        dt = min(1000 * (t // 1000 - self.sec), 60000) if self.sec is not None else 0
        self.sec = t // 1000
        L = self.lim
        self.veche_k = self.lag_k > (L["revenire_ms"] if self.veche_k else L["intarziere_max_ms"]) or t - self.t_ult_k > L["tacere_kraken_ms"]
        self.veche_b = self.lag_b > (L["revenire_ms"] if self.veche_b else L["intarziere_max_ms"]) or t - self.t_ult_b > L["tacere_binance_ms"]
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
        self.g.secunda(t)

    def _minut(self, t):
        self.min = t // MIN
        for p in self.piete.values():
            p.minut()
            p.siguranta(self.lim)
            self.g.marimi(p, t)
        if self.rest and t - self.t_ajutor > 600000:
            if self.t_ajutor:
                self._porneste_ajutor([pf for pf, p in self.piete.items() if p.sigma is None], t - self.t_instr > 86400000)
                if t - self.t_instr > 86400000:
                    self.t_instr = t
            else:
                self.t_instr = t if self.cu_fise else 0
            self.t_ajutor = t
        self.g.minut(t)

    # ---------- bucla ----------
    def ruleaza(self, oprire=None, durata_s=None):
        oprire = oprire or self._oprire
        q, ms, rau = self.coada, self.ceas.ms, 0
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
