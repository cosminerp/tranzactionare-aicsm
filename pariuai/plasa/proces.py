"""Procesul probei live: leagă fluxurile publice de motorul înghețat (R5), de bursa simulată și de registru. Totul e virtual: nu există nicio cale de trimis ordine.

Ordinea lucrurilor: fiecare mesaj se prelucrează la ora la care ajunge la rând (nu la ora bursei), deci orice întârziere a noastră se vede și în simulare. Un ordin are efect după
250 ms de la decizie, plus cât e fluxul în urmă peste 100 ms, plus cât așteaptă la limita de mesaje a bursei. Când datele Kraken ale unei piețe nu mai sunt bune (legătură ruptă,
număr sărit, întârziere peste 2 s, marcaj vechi), toate ordinele ei se retrag, iar timpul se trece la „fără date”. Dacă Binance e în urmă sau rupt, reperul trece imediat pe
marcajul Kraken (ca în studiu, la piețele fără Binance) și revine după un minut bun. După o repornire se continuă din registru; tranzacțiile din timpul pauzei nu umplu nimic."""
from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import fluxuri as fx
from .bursa import Latenta, cotatie_ev
from .conturi import RAR, UNITATI_LIMITA, Cont, Poarta
from .formator import scor
from .inregistrare import Inregistrare
from .piata_vie import S_MINIM, Piata
from .registru import Registru

K_UMBRE = (("k1", 1.0), ("k2", 2.0), ("k3.5", 3.5))
UMPLU = frozenset(("fill", "liquidation", "partialLiquidation", "coveredLiquidation"))      # tipurile de tranzacții care trec prin registru, deci ne pot umple
NU_UMPLU = frozenset(("block", "assignment", "termination"))                                 # se fac în afara registrului
ZI, MIN = 86400000, 60000


def zi_text(t_ms: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(t_ms // 1000))


class Proces:
    def __init__(self, dosar, samanta: dict, protocol: dict, ceas=None, inregistreaza=True, get=None, cu_verdict=False):
        self.dosar = Path(dosar)
        self.dosar.mkdir(parents=True, exist_ok=True)
        self.sam, self.prot = samanta, protocol
        self.lim = L = protocol["limite"]
        self.cu_verdict = cu_verdict
        self.ceas = ceas or fx.Ceas()
        self.get, self.get_test = get or fx.citeste, get
        self.rest = False                                    # citirile REST pornesc numai din `porneste`
        self.lat = Latenta(L["latenta_ms"])
        exc = set(samanta.get("excluse") or ())
        self.piete = {pf: Piata(pf, d) for pf, d in samanta["piete"].items() if pf not in exc}
        self.dupa_binance = {p.binance: p for p in self.piete.values() if p.binance}
        self.reg = Registru(self.dosar)
        n = protocol.get("numaratoare") or {"nr": 1, "de_ce": ""}
        self.numar = self.reg.numaratoare(int(n["nr"]), n.get("de_ce") or "", self.ceas.ms())      # poate începe totul de la zero, cu ce a fost înainte păstrat
        self.zi_numar = zi_text(self.numar["de_la"])
        self._pastreaza_verdictul()
        self.cota = {pf: L["cota_din_volum"] * p.adv for pf, p in self.piete.items()}
        baza = dict(Q=L["ordin_usd"], plafon=L["plafon_piata_usd"])
        u = lambda n, k: Cont(n, self.piete, self.lat, {**baza, "plafon_net_usd": None, "plafon_parte_usd": None}, self.cota, k, self._la_umplere)
        c = lambda n, extra, po: Cont(n, self.piete, self.lat, {**baza, "plafon_net_usd": L["plafon_net_usd"], "plafon_parte_usd": L["plafon_parte_usd"], **extra}, self.cota, None, self._la_umplere, po)
        self.cont, self.des = c("cont", RAR, Poarta(L["unitati_mesaje_10s"])), c("des", {}, None)
        self.umbre = {n: u(n, k) for n, k in K_UMBRE}
        self.conturi = [self.cont, self.des, *self.umbre.values()]
        for x in (self.cont, self.des):
            x.motor.beta = {pf: p.beta for pf, p in self.piete.items()}
        self.k_ales = {x.nume: dict(x.motor.k_piata) for x in self.conturi}
        self.rec = Inregistrare(self.dosar / "flux", self.piete, L["inregistrare_zile"], int(L["inregistrare_gb"] * 1024 ** 3)) if inregistreaza else None
        self.coada = fx.coada_noua()
        self.paznic = None                                   # paza_proces.Paznic, pus de __main__
        self.kr = self.bi = None
        self.k_sus = self.b_sus = False
        self.lag_k = self.lag_b = 0.0
        self.lag_min = None
        self.veche_k = self.veche_b = False
        self.t_ult_k = self.t_ult_b = 0                      # ora ultimului mesaj de pe fiecare flux
        self.t_rau = {"K": 0, "B": 0}                        # de când e fiecare flux în urmă
        self.t_rupt = {"K": 0, "B": 0}                       # când l-am tăiat ultima oară fiindcă rămăsese în urmă
        self.murdare: dict = {}                              # piețe cu cel mai bun preț schimbat, netransmis încă motorului
        self.repere: dict = {}
        self.lag_istoric, self.lag_b_istoric = deque(maxlen=4000), deque(maxlen=4000)
        self.n = dict.fromkeys(("registru", "tranzactii", "ticker", "puls", "binance", "altele", "resincronizari", "goluri_tranzactii", "erori", "coada_max"), 0)
        self.pe_piata: dict = {}
        self.tipuri: dict = {}                               # câte tranzacții de fiecare tip, așa cum le numește bursa
        self.mostre: dict = {}
        self.erori: deque = deque(maxlen=20)
        self.comutari: dict = {}
        self._spuse: dict = {}                               # aceeași eroare se scrie cel mult o dată pe minut
        self._alegere_zi = self._zi_instr = self._num = None
        self._verdict = None                                 # procesul care socotește verdictul zilei
        self._zi_verdict = None
        self.verdict = self._citeste_verdict()
        self.minute_net = {"cont": deque(maxlen=61), "des": deque(maxlen=61)}
        self._oprire = threading.Event()
        self._ajutor = None
        self.t_zbor = self.t_scris = self.t_spread = self.t_ajutor = self.t_prima = 0
        self.sec = self.min = self.ora = None
        self.zi = None
        self._cpu = (time.process_time(), time.perf_counter())
        self.cpu_pct = 0.0
        self.disc = {}
        self._incarca()

    # ---------- pornire ----------
    def _incarca(self):
        self.reluat = any([self.reg.incarca(c) for c in self.conturi])
        g = self.reg.ia("general", {}) or {}
        self.zi, self.pornit_la = g.get("zi"), g.get("pornit_la")
        self.cea_mai_proasta = g.get("cea_mai_proasta") or {}
        for pf, v in (g.get("marcaje") or {}).items():
            if pf in self.piete and v:
                self.piete[pf].marcaj = v                    # numai pentru valoarea pozițiilor până vine primul ticker (t_marcaj rămâne 0, deci nu se cotează)
        self.ora_net = g.get("ora_net") or {}
        for pf, v in (g.get("acoperire") or {}).items():     # timpul cu și fără date și valurile zilei începute: o repornire nu le șterge
            if pf in self.piete:
                p = self.piete[pf]
                p.ms_total, p.ms_fara_date, p.resinc, p.valuri = v[0], v[1], v[2], list(v[3:6])
        try:
            d = json.loads((self.dosar / "spreaduri.json").read_text(encoding="utf-8"))
            if self.ceas.ms() - d["t"] < 12 * 3600000:       # spreadurile vechi de peste 12 ore nu mai descriu ultima zi
                for pf, v in d["piete"].items():
                    if pf in self.piete:
                        self.piete[pf].spread.extend(v)
        except (OSError, ValueError, KeyError):
            pass
        for pf, v in (self.reg.ia("adv", {}) or {}).items():
            if pf in self.piete:
                self.piete[pf].adv = v
                self.cota[pf] = self.lim["cota_din_volum"] * v
        for p in self.piete.values():
            p.calculeaza()

    def porneste(self, creeaza_k=None, creeaza_b=None, url_k=fx.KRAKEN_WS, url_b=fx.BINANCE_WS, incalzire=True):
        """Ceasul, instrumentele, apoi fluxurile; lumânările pentru încălzire vin din firul ajutător. Fără `incalzire` nu se face nicio citire REST, nici mai târziu."""
        self.rest = incalzire
        if incalzire:
            if not self.ceas.masoara(get=self.get_test):
                self.eroare("ceas", "ora serverului Kraken nu s-a putut citi; o iau din flux")
            self._instrumente()
        self.kr = fx.flux_kraken(self.coada, self.piete, url_k, creeaza_k)
        self.kr.start()
        if self.dupa_binance:
            self.bi = fx.flux_binance(self.coada, sorted(self.dupa_binance), url_b, creeaza_b)
            self.bi.start()
        if incalzire:
            self._porneste_ajutor(list(self.piete), la_pornire=True)

    def _instrumente(self, I=None, t=None):
        """Pasul de preț, treapta de cantitate și starea fiecărei piețe, de la bursă: la pornire și apoi în fiecare zi."""
        t = t or self.ceas.ms()
        if I is None:
            try:
                I = self.get(fx.KRAKEN_REST + "instruments")["instruments"]
            except Exception as e:  # noqa: BLE001 — rămân valorile din studiu
                I = []
                self.eroare("instrumente", e)
        I = {x["symbol"]: x for x in I}
        for pf, p in self.piete.items():
            x = I.get(pf)
            if I:
                p.suspendata = not x or not x.get("tradeable", True) or bool(x.get("suspended")) or bool(x.get("postOnly")) or bool(x.get("isExpired"))
            if not x:
                continue
            pas, zec = float(x["tickSize"]), x.get("contractValueTradePrecision")
            lot = 10.0 ** -int(zec) if zec is not None else p.lot
            if pas != p.pas or lot != p.lot:
                self.reg.eveniment(t, "pas", f"{pf}: pas {p.pas:g} → {pas:g}, treaptă {p.lot:g} → {lot:g}")
                p.pas = p.carte.pas = pas
                p.lot = lot
                for c in self.conturi:                       # ordinele erau în pașii vechi: se scot, registrul se cere din nou
                    c.bursa[pf].uita_ordinele()
                    c.motor.P[pf].pas = c.bursa[pf].pas = pas
                    c.bursa[pf].lot = lot
                if self.kr is not None:
                    self._cere_registru(p, t)
                    self._calitate(p, t)
        self.reg.c.executemany("INSERT OR REPLACE INTO pasi VALUES (?,?,?)", [(pf, p.pas, p.lot) for pf, p in self.piete.items()])

    def _porneste_ajutor(self, incalzire=(), instrumente=False, la_pornire=False):
        """Citirile REST lente (ceasul, lumânările) stau într-un fir separat; rezultatele vin prin aceeași coadă."""
        if self._ajutor is not None and self._ajutor.is_alive():
            return

        def cere(f, *a):
            try:
                return f(*a, self.get)
            except Exception:  # noqa: BLE001 — o a doua încercare, după o pauză scurtă (de obicei: prea multe cereri deodată)
                time.sleep(3)
                return f(*a, self.get)

        def una(pf):
            p, acum = self.piete[pf], int(time.time())
            try:
                m = cere(fx.lumanari_kraken, pf, acum - 14400, acum)
                b = None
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
        self._ajutor = threading.Thread(target=lucru, name="plasa-ajutor", daemon=True)
        self._ajutor.start()

    def eroare(self, unde, e):
        self.n["erori"] += 1
        x, t = f"{unde}: {type(e).__name__ + ': ' if isinstance(e, BaseException) else ''}{e}"[:300], self.ceas.ms()
        if t - self._spuse.get(x, -60000) >= 60000:
            self._spuse[x] = t
            self.erori.append(x)
            self.reg.eveniment(t, "eroare", x)
        if len(self._spuse) > 500:
            self._spuse.clear()

    # ---------- verdictul zilnic, în alt proces ----------
    def _pastreaza_verdictul(self):
        """La o numărătoare nouă, verdictul celei vechi se mută în `verdict_1.json`, ca să nu fie rescris."""
        f = self.dosar / "verdict.json"
        try:
            nr = json.loads(f.read_text(encoding="utf-8")).get("numaratoare", 1)
            if nr < self.numar["nr"]:
                os.replace(f, self.dosar / f"verdict_{nr}.json")
        except (OSError, ValueError, AttributeError):
            pass

    def _citeste_verdict(self):
        try:
            v = json.loads((self.dosar / "verdict.json").read_text(encoding="utf-8"))
            c = v["conturi"]["cont"]
            if v.get("numaratoare", 1) != self.numar["nr"]:
                return None                                  # verdictul unei numărători mai vechi
            return {"hotarare": v["hotarare"], "text": v["text"], "facut_la": v["facut_la"], "zile": v["zile"], "zile_bune": v["zile_bune"],
                    "net_usd_zi": c["net_usd_zi"], "t": c["t"], "criterii": {n: x["trece"] for n, x in c["criterii"].items()}}
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _porneste_verdict(self, zi, t):
        """O dată pe zi (și la pornire, dacă lipsește): simulatorul studiului pe zilele încheiate, apoi criteriile din protocol."""
        if self._verdict is not None:
            if self._verdict.poll() is None:
                return
            if self._verdict.returncode:
                self.eroare("verdict", f"cod {self._verdict.returncode}")
            self._verdict, self.verdict = None, self._citeste_verdict()
        if self._zi_verdict == zi or not self.cu_verdict:
            return
        self._zi_verdict = zi
        steaguri = 0x08000000 | 0x00004000 if os.name == "nt" else 0      # fără fereastră, prioritate sub normal
        try:
            with (self.dosar / "verdict.log").open("ab") as f:
                self._verdict = subprocess.Popen([sys.executable, "-X", "utf8", "-m", __package__ + ".verdict", "--dosar", str(self.dosar), "--pana-la", zi], stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                                                 cwd=str(Path(__file__).resolve().parents[len(__package__.split("."))]), creationflags=steaguri)
        except OSError as e:
            self.eroare("verdict", e)

    # ---------- umpleri ----------
    def _la_umplere(self, c, pf, sens, pret, cant, t, fel, inchide, com, poz_dupa):
        p = self.piete[pf]
        q = p.carte
        self.reg.umpleri.append((c.nume, c.nr, pf, int(t), sens, fel, int(bool(inchide)), pret, cant, pret * cant, com, poz_dupa, p.marcaj,
                                 q.bb * p.pas if q.bb else None, q.ba * p.pas if q.ba else None, "B" if p.cu_binance else "M", c.motor.k_piata.get(pf)))

    # ---------- mesaje ----------
    def mesaj(self, it, t):
        """it = (nume, text) de la fluxuri, (nume, None, "sus"|"jos", motiv), ("R", …) sau ("E", …) din firul ajutător."""
        n = it[0]
        if n == "K":
            self.t_ult_k = t
            if it[1] is None:
                return self._legatura_k(it[2] == "sus", it[3], t)
            d = json.loads(it[1])
            f = d.get("feed")
            if "event" in d:                                 # răspunsuri la abonare, anunțuri, erori (au și ele câmpul „feed”)
                self.n["altele"] += 1
                self._mostra(str(d["event"]), it[1][:600])
                if d["event"] in ("error", "alert") or str(d["event"]).endswith("failed"):
                    self.eroare("Kraken", it[1][:200])
                return
            if f == "book":
                return self._registru(d, t)
            if f == "trade":
                return self._tranzactie(d, t)
            if f == "ticker":
                return self._ticker(d, t)
            if f == "heartbeat":
                self.n["puls"] += 1
                return self._mostra(f, it[1])
            if f == "book_snapshot":
                p = self.piete.get(d.get("product_id"))
                if p is not None:
                    self._mostra(f, it[1][:600])
                    p.carte.instantaneu(d)
                    p.bune.append((p.carte.ts, p.carte.bb, p.carte.ba))
                    p.t_resinc = 0
                    self.murdare[p] = t
                    self._calitate(p, t)
                return
            if f == "trade_snapshot":
                self._mostra(f, it[1][:900])
                return self._recuperate(d, t)
            self.n["altele"] += 1
            self._mostra(str(f), it[1][:600])
        elif n == "B":
            self.t_ult_b = t
            if it[1] is None:
                return self._legatura_b(it[2] == "sus", it[3], t)
            d = json.loads(it[1])
            d = d.get("data") or d
            if d.get("e") == "aggTrade":
                return self._binance(d, t, it[1])
            self.n["altele"] += 1
            self._mostra("binance_altele", it[1][:600])
        elif n == "R":
            pf, m, b = it[1]
            self.piete[pf].incalzeste(m, b)
            self._marimi(self.piete[pf], t)
            self._calitate(self.piete[pf], t)
        elif n == "I":
            self._instrumente(it[1], t)
        elif n == "E":
            self.eroare("REST", it[1])

    def _mostra(self, fel, text):
        """Primele două mesaje din fiecare fel, pentru raportul de probă."""
        m = self.mostre.setdefault(fel, [])
        if len(m) < 2:
            m.append(text if isinstance(text, str) else json.dumps(text))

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
            self._cotatie(p, t)                              # stările de la milisecunde diferite se transmit pe rând
        r = c.modificare(d)
        self._intarziere(d["timestamp"], t)
        if r == 1:
            self.murdare[p] = t
            p.bune.append((d["timestamp"], c.bb, c.ba))
        elif r == -1:
            self.n["resincronizari"] += 1
            p.resinc += 1
            self.reg.eveniment(t, "registru", f"{p.simbol}: număr sărit la {d['seq']}")
            self._cere_registru(p, t)
            self._calitate(p, t)
        self.pe_piata[p.simbol] = self.pe_piata.get(p.simbol, 0) + 1
        self._mostra("book", d)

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
        s = d.get("seq")
        if p.tranz_seq is not None and s is not None and s != p.tranz_seq + 1:
            self.n["goluri_tranzactii"] += 1
        p.tranz_seq = s
        if p in self.murdare:
            self._cotatie(p, t)
        cumparare, P, q, fel = d["side"] == "buy", round(d["price"] / p.pas), d["qty"], d.get("type")
        if p.val[0] != cumparare or d["time"] - p.val[1] > 10:
            self._inceput_de_val(p, cumparare, P, d["time"])
        p.val[0] = cumparare
        p.val[1] = p.ult_tranz = d["time"]
        if self.rec is not None:
            self.rec.tranzactie(t, p.simbol, cumparare, P, q, d["time"], fel)
        self.tipuri[fel] = self.tipuri.get(fel, 0) + 1
        if fel not in UMPLU and fel not in NU_UMPLU and fel is not None and self.tipuri[fel] == 1:
            self.reg.eveniment(t, "tip_necunoscut", f"tranzacție de tipul „{fel}”, pe care nu îl știu: nu ne umple, dar se numără")
        if fel in UMPLU or fel is None:
            parte = "B" if cumparare else "S"
            for c in self.conturi:
                c.bursa[p.simbol].tranzactie(t, parte, P, q)
        self._mostra("trade", d)

    def _inceput_de_val(self, p, cumparare, P, ora):
        """Îndoiala principală a studiului, verificată pe viu: valul începe chiar la cel mai bun preț pe care îl arăta registrul nostru înainte de el (la ora bursei)?"""
        exact, cel = False, 0
        for ts, bb, ba in reversed(p.bune):
            if ts < ora:                                     # stările din ultimele 5 ms pot fi deja urma valului (mesajul registrului poate purta o oră puțin mai mică decât a tranzacției)
                cel = ba if cumparare else bb
                exact = exact or P == cel
                if exact or ts < ora - 5:
                    break
        if cel:
            p.valuri[0] += 1
            p.valuri[1] += exact
            p.valuri[2] += 0.0 if exact else abs(P - cel) / cel * 1e4

    def _recuperate(self, d, t):
        """Ultimele tranzacții, trimise la abonare: numai pentru înregistrare; nu umplu nimic."""
        p = self.piete.get(d.get("product_id"))
        if p is None or self.rec is None:
            return
        ult = p.ult_tranz
        L = sorted(d.get("trades") or (), key=lambda x: (x["time"], x.get("seq") or 0))
        if ult is not None:
            for x in L:
                if x["time"] > ult:
                    self.rec.tranzactie(t, p.simbol, x["side"] == "buy", round(x["price"] / p.pas), x["qty"], x["time"], x.get("type"), True)
        if L:
            p.ult_tranz = L[-1]["time"]

    def _ticker(self, d, t):
        self.n["ticker"] += 1
        p = self.piete.get(d.get("product_id"))
        if p is None:
            return
        mk = d.get("markPrice")
        if not mk or mk <= 0:
            return
        p.marcaj, p.t_marcaj = float(mk), t
        r = d.get("relative_funding_rate")
        if r is None:
            f = d.get("funding_rate")
            r = f / mk if f else 0.0
        p.finantare_ora = float(r)
        p.vol24 = float(d.get("volumeQuote") or p.vol24)
        p.suspendata = bool(d.get("suspended")) or bool(d.get("post_only"))
        p.observa_baza()
        if self.rec is not None:
            self.rec.marcaj(t, p.simbol, p.marcaj, p.finantare_ora)
        if p.reper():                                        # și când prețul nu s-a schimbat: motorul hotărăște cel puțin o dată pe secundă (pauzele lui expiră și pe o piață liniștită)
            self._reper(p, t)
        self._mostra("ticker", d)

    def _binance(self, d, t, text):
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
        self._mostra("aggTrade", text)

    def _reper(self, p, t):
        """Prețul de reper s-a schimbat: află toate motoarele."""
        e = dict(fel="binance", piata=p.simbol, t=t, pret=p.reper())
        for c in self.conturi:
            c.bursa[p.simbol].reper(t, e)

    def _cotatie(self, p, t):
        self.murdare.pop(p, None)
        c = p.carte
        if self.rec is not None and c.ok:
            self.rec.cotatie(t, p.simbol, c.bb, c.ba)
        if p.date_bune and c.buna:
            e = cotatie_ev(p.simbol, t, c.bb, c.ba, p.pas)
            for x in self.conturi:
                x.bursa[p.simbol].cotatie(t, c.bb, c.ba, e)

    def goleste_schimbarile(self, t):
        """La sfârșitul fiecărui lot de mesaje: motorul află ultimele stări."""
        if self.repere:
            for p in self.repere:
                if self.rec is not None and p.pb is not None:      # legătura s-a rupt între mesaj și scriere: prețul de dinainte nu mai e reper, deci nu e nimic de scris. Până pe 28.12.2026 aici cădea procesul
                    self.rec.binance(t, p.simbol, p.pb)
                if p.cu_binance:
                    self._reper(p, t)
            self.repere.clear()
        for p in list(self.murdare):
            self._cotatie(p, t)

    # ---------- starea datelor ----------
    def _legatura_k(self, sus, motiv, t):
        self.k_sus = sus
        self.lag_k, self.lag_min, self.veche_k = 0.0, None, False
        self.reg.eveniment(t, "kraken", "legat" if sus else f"rupt: {motiv}")
        if not sus:
            self.murdare.clear()
        for p in self.piete.values():
            p.carte.goleste()
            p.bune.clear()
            p.tranz_seq, p.t_resinc = None, t if sus else 0
            self._calitate(p, t)

    def _legatura_b(self, sus, motiv, t):
        self.b_sus = sus
        self.lag_b, self.veche_b = 0.0, False
        self.reg.eveniment(t, "binance", "legat" if sus else f"rupt: {motiv}")
        for p in self.dupa_binance.values():
            if not sus:
                p.pb, p.t_bi_bun = None, 0                   # prețul de dinainte de ruptură nu mai e reper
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
        bune = m is None
        p.motiv = m
        if bune == p.date_bune:
            return
        p.date_bune = bune
        if self.rec is not None:
            self.rec.date_bune(t, p.simbol, bune)
        if bune:
            p.siguranta(self.lim)
            self._marimi(p, t)
            if p.reper():
                self._reper(p, t)
            self._cotatie(p, t)
        else:
            e = cotatie_ev(p.simbol, t, 0, 0, p.pas)         # fără preț pe registru motorul își retrage toate ordinele
            for c in self.conturi:
                c.bursa[p.simbol].cotatie(t, 0, 0, e)

    def _marimi(self, p, t):
        e = dict(fel="marime", piata=p.simbol, t=t, S=p.S, sigma=p.sigma, baza=p.baza if p.baza is not None else 0.0)
        lat = p.S >= S_MINIM and p.afara is None             # altfel numai închideri
        for c in self.conturi:
            c.motor.la_eveniment(e)
            if not c.oprit:
                c.motor.k_piata[p.simbol] = self.k_ales[c.nume].get(p.simbol) if lat else None

    # ---------- timpul ----------
    def bate(self, t):
        """Chemată după fiecare lot de mesaje și cel puțin de 10 ori pe secundă."""
        if t - self.t_zbor >= 100:
            self.t_zbor = t
            for c in self.conturi:
                for b in c.bursa.values():
                    z = b.zb
                    if z["B"] or z["S"]:
                        b.pana_la(t)
        if t // 1000 != self.sec:
            self._secunda(t)
        if t // MIN != self.min:
            self._minut(t)
        if t - self.t_scris >= 5000:
            self.t_scris = t
            self.scrie(t)

    def _secunda(self, t):
        dt = min(1000 * (t // 1000 - self.sec), 60000) if self.sec is not None else 0
        self.sec = t // 1000
        L = self.lim
        # în urmă: întârzierea medie a trecut de prag (se iartă abia când coboară sub pragul de revenire) sau fluxul tace
        self.veche_k = self.lag_k > (L["revenire_ms"] if self.veche_k else L["intarziere_max_ms"]) or t - self.t_ult_k > L["tacere_kraken_ms"]
        self.veche_b = self.lag_b > (L["revenire_ms"] if self.veche_b else L["intarziere_max_ms"]) or t - self.t_ult_b > L["tacere_binance_ms"]
        self.lat.ms = int(self.lat.baza + max(0.0, self.lag_k - 100.0))
        for n, f, rau in (("K", self.kr, self.veche_k), ("B", self.bi, self.veche_b)):      # un flux rămas în urmă nu-și revine singur (văzut pe stație: până la 47 s): îl tăiem și ne legăm din nou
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
        if self.comutari:                                    # schimbările de reper se notează laolaltă, nu piață cu piață
            self.reg.eveniment(t, "reper", "; ".join(f"{n} piețe pe {'Binance' if b else 'marcajul Kraken'}" for b, n in self.comutari.items()))
            self.comutari = {}
        if not self.cont.oprit or not self.des.oprit:
            self._verifica_oprirea(t)

    def _comuta(self, p, cu_binance, t):
        """Reperul pieței trece pe Binance sau pe marcajul Kraken; motoarele uită prețurile vechi, ca să nu ia schimbarea drept mișcare."""
        p.cu_binance = cu_binance
        p.calculeaza()
        self.comutari[cu_binance] = self.comutari.get(cu_binance, 0) + 1
        if p.nepotrivita():
            self.reg.eveniment(t, "reper", f"{p.simbol}: perechea {p.binance} stă la peste 3% de marcajul Kraken; rămâne pe marcaj")
        for c in self.conturi:
            x = c.motor.P[p.simbol]
            x.bin, x.ist = None, []
        self._marimi(p, t)
        if p.reper():
            self._reper(p, t)

    def _verifica_oprirea(self, t):
        self.t_prima = self.t_prima or t
        if t - self.t_prima < 300000 and any(not p.t_marcaj and any(c.poz(pf) for c in (self.cont, self.des)) for pf, p in self.piete.items()):
            return                                           # după o repornire: întâi un preț proaspăt pentru fiecare poziție (cel mult 5 minute)
        prag = -self.lim["oprire_pct"] / 100.0 * self.lim["capital_usd"]
        for c in (self.cont, self.des):
            if not c.oprit:
                n = c.net_total()
                if n <= prag:
                    c.opreste(t, f"pierderea a ajuns la {n:.2f} USD, limita e {prag:.0f} USD ({self.lim['oprire_pct']:g}% din {self.lim['capital_usd']:.0f} USD)")
                    self.reg.eveniment(t, "oprire", f"{c.nume}: {c.oprit['motiv']}")

    def _minut(self, t):
        self.min = t // MIN
        zi = zi_text(t)
        if self.zi is None:
            self.zi, self.pornit_la = zi, self.pornit_la or t
            for c in self.conturi:
                for s in c.stoc.values():
                    s.t_fin = t
        if zi != self.zi:
            self._zi_noua(t, zi)
        elif self._alegere_zi != zi:
            self._alege(t, zi)
        for pf, p in self.piete.items():
            p.minut()
            vechi, nou = p.afara, p.siguranta(self.lim)
            if bool(nou) != bool(vechi):
                self.reg.eveniment(t, "siguranta", f"{pf}: {'pe dinafară, ' + nou if nou else 'din nou în joc'}")
            self._marimi(p, t)
            for c in self.conturi:
                x = c.motor.P[pf]
                if x.poz:
                    c.finanteaza(pf, t)
                    if p.date_bune and (c.oprit or c.motor.iese_imediat(pf, t)):
                        c.iese_imediat(pf, t)                # poziție mai veche de 24 h (sau rămasă după oprire)
        R = []
        for c in (self.cont, self.des):
            n = c.net_total()
            poz = [c.poz(pf) * (p.marcaj or 0.0) for pf, p in self.piete.items() if c.poz(pf)]
            R.append((self.min * 60, c.nume, round(n, 4), round(sum(map(abs, poz)), 2), round(sum(poz), 2)))
            q = self.minute_net[c.nume]
            q.append((self.min, n))
            vechi = next((v for m, v in q if self.min - m <= 60), n)
            if n - vechi < (self.cea_mai_proasta.get(c.nume) or {"usd": 0.0})["usd"]:
                self.cea_mai_proasta[c.nume] = {"usd": round(n - vechi, 2), "pana_la": self.min * 60}
        self.reg.c.executemany("INSERT OR REPLACE INTO minute VALUES (?,?,?,?,?)", R)
        if self.min % 5 == 0:
            self.reg.c.executemany("INSERT OR REPLACE INTO marimi VALUES (?,?,?,?,?,?)", [(self.min * 60, pf, p.S, p.sigma, p.baza, int(p.afara is not None)) for pf, p in self.piete.items()])
        ora = t // 3600000
        if ora != self.ora:
            if self.ora is not None:
                for c in self.conturi:
                    o, a = c.ia_ora(), self.ora_net.get(c.nume) or [0.0, 0, 0]
                    n = c.net_total()
                    self.reg.c.execute("INSERT OR REPLACE INTO ore VALUES (?,?,?,?,?,?,?,?,?,?,?)", (self.ora * 3600, c.nume, round(n - a[0], 4), c.nr - a[1], o["mesaje"], o["max_10s"],
                                                                                                 o["ferestre"], o["peste"], o["lot_max_10s"], o["lot_peste"], c.respinse - a[2]))
            self.ora = ora
            self.ora_net = {c.nume: [c.net_total(), c.nr, c.respinse] for c in self.conturi}
            if self.rec is not None:
                self.disc = self.rec.curata(t / 1000)
        if self.rec is not None:
            self.rec.scrie(sincron=True)
        if self.rest and t - self.t_ajutor > 600000:
            self.t_ajutor = t
            self._porneste_ajutor([pf for pf, p in self.piete.items() if p.sigma is None], self._zi_instr != zi)
            self._zi_instr = zi
        if t % ZI > 300000:                                  # la cinci minute după miezul nopții, când ziua e scrisă toată
            self._porneste_verdict(zi, t)
        if t - self.t_spread > 600000:
            self.t_spread = t
            self._scrie_fisier("spreaduri.json", {"t": t, "piete": {pf: [round(x, 2) for x in p.spread] for pf, p in self.piete.items()}})

    # ---------- ziua și alegerea ----------
    def _zi_noua(self, t, zi):
        """00:00 UTC: se încheie ziua (pe conturi și piețe), volumul mediu se aduce la zi, apoi se alege lățimea pe fiecare piață."""
        R, A = [], []
        for c in self.conturi:
            for pf, s in c.stoc.items():
                c.finanteaza(pf, t)
                n = c.net(pf)
                if s.n != s.n_zi0 or c.poz(pf) or n != s.net_zi0 or c.activ[pf]:
                    R.append((self.zi, c.nume, pf, self.k_ales[c.nume].get(pf), int(c.activ[pf]), n - s.net_zi0, s.comision - s.com_zi0, s.finantare - s.fin_zi0, s.rulaj - s.rul_zi0,
                              s.n - s.n_zi0, c.poz(pf) * (self.piete[pf].marcaj or 0.0)))
                s.net_zi0, s.com_zi0, s.fin_zi0, s.rul_zi0, s.n_zi0, s.murdar = n, s.comision, s.finantare, s.rulaj, s.n, True
            c.zi_mesaje = 0
        for pf, p in self.piete.items():
            A.append((self.zi, pf, p.ms_total, p.ms_fara_date, p.S, p.sigma, p.adv, "B" if p.cu_binance else "M", p.resinc, *p.valuri))
            p.valuri = [0, 0, 0.0]
            if p.vol24:
                p.adv = (13 * p.adv + p.vol24) / 14
                self.cota[pf] = self.lim["cota_din_volum"] * p.adv
            p.ms_total = p.ms_fara_date = p.resinc = 0
        self.reg.c.executemany("INSERT OR REPLACE INTO zile VALUES (?,?,?,?,?,?,?,?,?,?,?)", R)
        self.reg.c.executemany("INSERT OR REPLACE INTO acoperire VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", A)
        self.reg.pune("adv", {pf: round(p.adv, 1) for pf, p in self.piete.items()})
        self.reg.eveniment(t, "zi", f"s-a încheiat ziua {self.zi}")
        self.zi = zi
        self._alege(t, zi)
        self.scrie(t)                                        # începutul zilei noi, imediat pe disc: o oprire acum nu mai încheie ziua a doua oară

    def umbre_zile(self, zi) -> dict:
        """{piață: {nume umbră: (câștig pe zile, umpleri pe zile)}}: ultimele 14 zile dinaintea lui `zi`, din studiu și din zilele live cu destule date."""
        prag = self.lim["acoperire_zi_alegere"]
        bune = {(z, pf) for z, pf, tot, fara in self.reg.c.execute("SELECT zi, piata, ms_total, ms_fara_date FROM acoperire WHERE zi<? AND zi>=?", (zi, self.zi_numar)) if tot and (tot - fara) >= prag * ZI}
        live: dict = {}
        for z, c, pf, net, n in self.reg.c.execute("SELECT zi, cont, piata, net, umpleri FROM zile WHERE zi<? AND zi>=? AND cont IN ('k1','k2','k3.5')", (zi, self.zi_numar)):
            live.setdefault((pf, c), {})[z] = (net, n)
        o = {}
        for pf in self.piete:
            u, o[pf] = self.sam["piete"][pf]["umbra"], {}
            for nume, k in K_UMBRE:
                x = u["%g" % k]
                d = {z: (a, b) for z, a, b in zip(self.sam["zile"], x["net"], x["umpleri"])}
                for z in {z for z, q in bune if q == pf}:
                    d[z] = live.get((pf, nume), {}).get(z, (0.0, 0))
                z14 = sorted(z for z in d if z < zi)[-14:]
                o[pf][nume] = ([d[z][0] for z in z14], [d[z][1] for z in z14])
        return o

    def _alege(self, t, zi):
        """Regula din studiu: pe fiecare piață lățimea cu cel mai bun scor pe 14 zile; fără scor pe plus, piața stă. Active: cel mult 30, cele cu scorul cel mai mare."""
        self._alegere_zi = zi
        gata = self.reg.c.execute("SELECT piata, k, activ FROM alegeri WHERE zi=?", (zi,)).fetchall()
        if gata:
            ales = {pf: k for pf, k, a in gata if a}
        else:
            kd, L = dict(K_UMBRE), []
            for pf, u in self.umbre_zile(zi).items():
                s = {n: scor(*v) for n, v in u.items()}
                n = max(s, key=lambda a: s[a])
                L.append((s[n], pf, kd[n]))
            L.sort(key=lambda x: (-x[0], x[1]))
            bune = [x for x in L if x[0] > 0 and not self.piete[x[1]].afara][:self.lim["piete_active_max"]]      # cele ieșite din comun acum nu ocupă un loc
            ales = {pf: k for _s, pf, k in bune}
            self.reg.c.executemany("INSERT OR REPLACE INTO alegeri VALUES (?,?,?,?,?,?)", [(zi, pf, k, round(s, 4), i + 1, int(pf in ales)) for i, (s, pf, k) in enumerate(L)])
            self.reg.eveniment(t, "alegere", f"{len(ales)} piețe active")
        for c in (self.cont, self.des):
            c.alege(ales)
            self.k_ales[c.nume] = {pf: ales.get(pf) for pf in self.piete}
        for p in self.piete.values():
            self._marimi(p, t)

    # ---------- scriere ----------
    def _scrie_fisier(self, nume, d):
        f = self.dosar / nume
        tmp = f.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            for i in range(5):
                try:
                    os.replace(tmp, f)
                    break
                except PermissionError:                      # Windows: cineva citește fișierul chiar acum
                    time.sleep(0.02 * (i + 1))
        except OSError as e:
            self.eroare("fișier", e)

    def scrie(self, t):
        self.reg.scrie(self.conturi, {"general": {"zi": self.zi, "pornit_la": self.pornit_la, "cea_mai_proasta": self.cea_mai_proasta, "ora_net": self.ora_net, "viu_la": t,
                                             "marcaje": {pf: p.marcaj for pf, p in self.piete.items() if p.marcaj},
                                             "acoperire": {pf: [p.ms_total, p.ms_fara_date, p.resinc, *p.valuri] for pf, p in self.piete.items()}}})
        if self.rec is not None:
            self.rec.scrie()
        c, w = time.process_time(), time.perf_counter()
        if w - self._cpu[1] > 1:
            self.cpu_pct = 100.0 * (c - self._cpu[0]) / (w - self._cpu[1])
            self._cpu = (c, w)
        self._scrie_fisier("stare.json", self.stare(t))

    def _fisa(self, c) -> dict:
        o = c.ordine_deschise()
        poz = {pf: c.poz(pf) * (p.marcaj or 0.0) for pf, p in self.piete.items() if c.poz(pf)}
        s = c.stoc.values()
        return {"net_azi": round(sum(c.net_azi(pf) for pf in c.stoc), 2), "net_total": round(c.net_total(), 2), "umpleri_azi": c.umpleri_azi(), "umpleri_total": c.nr,
                "ordine_deschise": o["n"], "ordine_cumparare_usd": o["cumparare_usd"], "ordine_vanzare_usd": o["vanzare_usd"], "pozitii": len(poz),
                "pozitii_usd": round(sum(map(abs, poz.values())), 2), "pozitii_net_usd": round(sum(poz.values()), 2), "piete_active": sum(c.activ.values()),
                "comisioane_total": round(sum(x.comision for x in s), 2), "finantare_total": round(sum(x.finantare for x in s), 2), "rulaj_total": round(sum(x.rulaj for x in s), 2),
                "mesaje_azi": c.zi_mesaje, "respinse_total": c.respinse, "oprit": c.oprit}

    def _numaratori(self) -> dict:
        """A câta numărătoare e asta și ce a fost înainte (rămas în bază, neluat în calcul)."""
        if self._num is None:
            self._num = [{"nr": nr, "de_la": (a or 0) // 1000, "pana_la": (b or 0) // 1000, "net": None if net is None else round(net, 2), "umpleri": n, "motiv": m}
                         for nr, a, b, net, n, m in self.reg.c.execute("SELECT nr, de_la, pana_la, net, umpleri, motiv FROM numaratori WHERE in_calcul=0 ORDER BY nr")]
        return {"nr": self.numar["nr"], "de_la": self.numar["de_la"] // 1000, "inainte": self._num}

    def _valuri(self) -> dict:
        n, e, a = (sum(p.valuri[i] for p in self.piete.values()) for i in range(3))
        return {"azi": n, "la_cel_mai_bun_pret_pct": round(100 * e / n, 1) if n else None, "abatere_medie_pb": round(a / n, 2) if n else None}

    def stare(self, t) -> dict:
        """Ce citește ecranul (vezi CONTRACT.md)."""
        fara = {pf: p.motiv for pf, p in self.piete.items() if not p.date_bune}
        act = [pf for pf in self.piete if self.cont.activ[pf]]
        afara = {pf: self.piete[pf].afara for pf in act if self.piete[pf].afara}
        merg = [pf for pf in act if self.piete[pf].date_bune and pf not in afara]
        if self.cont.oprit:
            st, txt = "oprit", "Oprit automat: " + self.cont.oprit["motiv"]
        elif not merg:
            motive = sorted(set(fara.values()), key=lambda m: -list(fara.values()).count(m))
            st = "incalzire" if motive[:1] == ["încălzire"] else "asteapta_date"
            txt = "Așteaptă date: " + (motive[0] if motive else "nicio piață aleasă pentru azi")
        else:
            st, txt = "merge", f"Merge: ordine virtuale pe {len(merg)} din {len(act)} piețe alese azi" + (f"; {len(afara)} pe dinafară acum ({', '.join(pf[3:-3] for pf in list(afara)[:3])})" if afara else "")
        piete = sorted(((round(self.cont.net(pf), 2), pf) for pf in self.piete if self.cont.stoc[pf].n), reverse=True)
        lag = sorted(self.lag_istoric)
        zile = (t - self.pornit_la) / ZI if self.pornit_la else 0.0
        o, od, po = self.cont.ora, self.des.ora, self.cont.poarta
        tot, far = sum(p.ms_total for p in self.piete.values()), sum(p.ms_fara_date for p in self.piete.values())
        V = self.prot["verdict"]
        return {"versiune": 1, "scris_la": t // 1000, "simulare": True, "stare": st, "text": txt, "pornit_la": (self.pornit_la or t) // 1000, "zile_de_la_pornire": round(zile, 2),
                "verdict_intermediar_dupa_zile": V["intermediar_zile"], "verdict_final_dupa_zile": V["final_zile"],
                "verdict_intermediar_la": (self.pornit_la or t) // 1000 + V["intermediar_zile"] * 86400, "verdict_final_la": (self.pornit_la or t) // 1000 + V["final_zile"] * 86400,
                "verdict": self.verdict, "numaratoare": self._numaratori(), "capital_usd": self.lim["capital_usd"], "cont": self._fisa(self.cont), "cont_des": self._fisa(self.des), "umbre": {n: self._fisa(c) for n, c in self.umbre.items()},
                "cea_mai_proasta_ora": self.cea_mai_proasta.get("cont"), "piete_bune": [{"piata": p, "net": n} for n, p in piete[:5] if n > 0], "piete_slabe": [{"piata": p, "net": n} for n, p in piete[::-1][:5] if n < 0],
                "piete": {pf: {"activ": self.cont.activ[pf], "k": self.k_ales["cont"].get(pf), "net": round(self.cont.net(pf), 2), "umpleri": self.cont.stoc[pf].n, "poz_usd": round(self.cont.poz(pf) * (p.marcaj or 0), 2),
                               "spread_pb": round(p.S, 1), "sigma_pb": round(p.sigma, 1) if p.sigma else None, "reper": "Binance" if p.cu_binance else "marcaj", "date": p.motiv or "bune", "afara": p.afara}
                          for pf, p in self.piete.items() if self.cont.activ[pf] or self.cont.stoc[pf].n},
                "date": {"kraken": "legat" if self.k_sus else "deconectat", "binance": "legat" if self.b_sus else "deconectat", "intarziere_ms": round(self.lag_k), "intarziere_p95_ms": round(lag[int(.95 * len(lag))]) if lag else None,
                         "intarziere_binance_ms": round(self.lag_b), "latenta_ordin_ms": self.lat.ms, "piete_urmarite": len(self.piete), "pe_reper_binance": sum(p.cu_binance for p in self.piete.values()), "valuri": self._valuri(), "piete_fara_date": fara, "fara_date_azi_pct": round(100 * far / tot, 2) if tot else 0.0,
                         "tipuri_tranzactii": {str(k): n for k, n in self.tipuri.items()}, "tipuri_necunoscute": {str(k): n for k, n in self.tipuri.items() if k is not None and k not in UMPLU and k not in NU_UMPLU},
                         "resincronizari": self.n["resincronizari"], "reconectari": (self.kr.reconectari if self.kr else 0) + (self.bi.reconectari if self.bi else 0), "erori": list(self.erori)[-3:]},
                "mesaje_bursa": {"limita_unitati_10s": UNITATI_LIMITA, "ora_aceasta": o["mesaje"], "max_unitati_10s": po.maxim, "asteptari": po.asteptari, "intarziere_max_ms": po.intarziere_max,
                                 "des_ora_aceasta": od["mesaje"], "des_max_unitati_10s": od["max_10s"], "des_ferestre": od["ferestre"], "des_ferestre_peste_limita": od["peste"], "des_in_loturi_peste_limita": od["lot_peste"]},
                "inregistrare": {"octeti": self.disc.get("octeti"), "plafon_octeti": self.rec.plafon if self.rec else None}, "proces": {"pid": os.getpid(), "procesor_pct": round(self.cpu_pct, 1)}}

    # ---------- bucla ----------
    def ruleaza(self, oprire=None, durata_s=None):
        oprire = oprire or self._oprire
        q, ms = self.coada, self.ceas.ms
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
                except Exception as e:  # noqa: BLE001 — un mesaj stricat nu oprește proba
                    self.eroare("mesaj", e)
                k += 1
                if k >= 400:
                    break
                try:
                    it = q.get_nowait()
                except queue.Empty:
                    it = None
            t = ms()
            self.goleste_schimbarile(t)
            self.bate(t)
            if self.paznic is not None:
                self.paznic.bate()
            if k >= 400:
                self.n["coada_max"] = max(self.n["coada_max"], q.qsize())

    def inchide(self):
        t = self.ceas.ms()
        for f in (self.kr, self.bi):
            if f is not None:
                f.opreste()
        if self._verdict is not None and self._verdict.poll() is None:
            self._verdict.kill()                             # se reia la pornirea următoare
        self.reg.eveniment(t, "stop", "oprire ordonată")
        self.scrie(t)
        if self.rec is not None:
            self.rec.inchide()
        self.reg.inchide()
