"""Gazda contului curajos: leagă datele vii de cele două conturi (cel curajos și varianta prudentă), de jucători și de umbrele din care se învață; ascultă comenzile, ține zilele, scrie starea.
Totul e virtual: nu există nicio cale de trimis ordine.

Un singur fir. Ordinea la fiecare mesaj: ajung la bursa simulată ordinele a căror oră a venit, apoi piața lovește ce stă, apoi jucătorii și umbrele văd noutatea și cer. O decizie are efect după
250 ms, plus cât e fluxul în urmă peste 100 ms, plus cât așteaptă la limita de mesaje. După o repornire se continuă din registru; ordinele nu se reiau, iar ce s-a tranzacționat în pauză nu umple nimic.
După un minut fără nicio dată de la Kraken bursa ne anulează singură ordinele (`intrerupator`); la întoarcere se pun la loc."""
from __future__ import annotations

import calendar
import importlib
import json
import sqlite3
import statistics
import time
from collections import deque
from pathlib import Path

from ..plasa import fluxuri as fx
from ..plasa.bursa import Latenta, cotatie_ev
from ..plasa.formator import JOS, SUS
from ..plasa.piata_vie import S_MINIM
from .brate import BRATE, Umbra, alege_batranul, seminte
from .casa import CAPITAL_USD, Casa
from .casierie import Casieria
from .clipe import Clipe
from .conducere import Conducerea
from .deblocari import Deblocarile, piete_cerute
from .ecran import ecranul
from .flux import MIN, FluxViu, univers
from .garda import cu_termen
from .gemeni import Gemenii
from .invatare import Invatare, semnatura
from .lipsuri import Lipsuri
from .noi import PlasaNoi
from .noi import regula as regula_noi
from .oracol import PROBA_USD, Probator
from .parcurs import Parcurs, durata, zi_ro
from .paza import FaraLong
from .piete_vii import ZILE_NOI, PieteVii
from .plasa_mare import PlasaMare, cate, marimi, mii
from .registru import Registru, numar

ZI = 86400000
ACOPERIRE_ZI = 0.75                                          # o zi vie intră la alegere numai cu date bune trei sferturi din ea
TERMEN_PIETE_S = 40                                          # cât se așteaptă la pornire lista de la bursă, cu tot cu reîncercări; apoi se pornește cu cea păstrată
COTA_VOLUM = 0.05                                            # rulajul pe o piață: cel mult 5% din volumul ei mediu pe zi
JUCATORI = ("directie", "oracol", "claude")                                   # modulele celorlalți jucători; lipsă = nu joacă
CAMPURI_FISA = ("symbol", "tickSize", "contractValueTradePrecision", "tradeable", "isExpired", "suspended", "postOnly", "makerProtectionMillis", "marginSchedules", "marginLevels")
COMENZI = {"pornit": True, "indrazneala": 3, "piete_oprite": [], "piete_favorite": [], "campion": "automat", "campion_cine": None, "viata_noua": 0}


def zi_text(t_ms: int) -> str:
    """Ziua UTC: pe ea merge tot ce vine din studiu (brațele, alegerea Bătrânului, volumele). Ziua contului, cea de pe ecran, e a României (`parcurs.zi_ro`)."""
    return time.strftime("%Y-%m-%d", time.gmtime(t_ms // 1000))


class Proces:
    def __init__(self, dosar, date=None, piete=None, ceas=None, get=None, lim=None, capital=CAPITAL_USD, jucatori=JUCATORI, brate=True, prudent=True, pas=lambda text: None):
        """`dosar` = date/curajos; `date` = dosarul `date` al aplicației (de unde se citesc comenzile și creierele). `piete`: {simbol: PiataVie} gata făcute (teste); altfel se cer de la bursă.
        `pas`: chemată după fiecare pas al pornirii (`Garda.pas`): scrie unde am ajuns și dă semn de viață, ca o pornire înceată să nu pară una blocată."""
        self.dosar = Path(dosar)
        self.dosar.mkdir(parents=True, exist_ok=True)
        self.date = Path(date) if date else self.dosar.parent
        self.ceas = ceas or fx.Ceas()
        self.erori: deque = deque(maxlen=20)
        self.n_erori, self._spuse = 0, {}
        self.reg = Registru(self.dosar)
        self._get, self.cu_fise = get, True                  # cu_fise: bursa a răspuns la pornire
        g = self.reg.ia("general", {}) or {}
        self.garda = None                                    # pusă de `__main__`: află din buclă că procesul trăiește
        self.paznic = None                                   # paza_proces.Paznic, tot de acolo: scoate singur un proces agățat sau unul care strânge memorie
        self._raspuns, self.noi_regula = (None, None), regula_noi()
        self._fise: dict = {}                                # fișa și tickerul fiecărei piețe de acum, pentru `fise.json`
        self._fise_noi = False
        pas("registrul e deschis; cer lista piețelor")
        self.piete = piete if piete is not None else self._piete(g)
        pas(f"{len(self.piete)} piețe{'' if self.cu_fise else ', din fișele păstrate: bursa nu a răspuns'}; fac conturile și jucătorii")
        self.fixe = dict(self.piete)                         # cele de la pornire: numai pe ele stau plasa, brațele și creierele; în `piete` intră și ies și oaspeții
        self.lista_vie = PieteVii(self, *self._raspuns)
        self.lista_vie.urmareste_noi = self.noi_regula["stare"] != "stins"
        self.lat = Latenta(250)
        self.cota = {pf: COTA_VOLUM * p.adv for pf, p in self.piete.items()}
        self.marimi_plasa = marimi()
        self.comenzi = {**COMENZI, **(g.get("comenzi") or {})}
        self.sam = seminte()                                 # brațele pe 10–23.12, din simulatorul studiului, la aceeași mărime
        self.sanse = {(pf, float(k)): list(v) for pf, k, v in g.get("sanse") or ()}      # (piața, lățimea) -> [minute cu umpleri pe viu, din care pe plus]
        self._sanse_k: dict = {}
        self._socoteste_sansele()
        arg = (self.piete, self.lat, self.reg, self.ceas.ms, self.eroare, capital)
        self.casa = Casa("curajos", "Contul curajos", *arg)
        self.casa.casier = Casieria(self.casa, lambda: self.conduce.get("creier"))
        self.prudent = Casa("prudent", "Varianta prudentă", *arg) if prudent else None
        self.case = [c for c in (self.casa, self.prudent) if c]
        for c in self.case:
            c.adauga(PlasaMare(self.piete, self.dosar, {"marime": self.marimi_plasa["prudent" if c is self.prudent else 3], "cota": self.cota, "sansa": self.sansa, "rau_pb": self.sam["rau_pb"]}))
        self._jucatori_din_module(jucatori)
        self.noi = None                                      # contul de urmărit al contractelor noi, când `noi.json` zice „umbra”
        if self.noi_regula["stare"] != "stins":
            j = PlasaNoi(self.piete, self.dosar, {"regula": self.noi_regula, "listate": lambda: self.lista_vie.noi(self.ceas.ms())})
            k = self.casa
            if self.noi_regula["stare"] == "umbra":
                k = self.noi = Casa("noi", "Contractele noi", *arg)
                self.case.append(k)
            k.adauga(j)
        o = self.casa.jucatori.get("oracol")
        if o is not None:                                    # contul de probă al Oracolului: felurile noi de semnale, pe sume mici
            o.proba = Casa("oracol_proba", "Proba Oracolului", *arg)
            o.proba.proba_usd = PROBA_USD
            o.proba.adauga(Probator(o))
            self.case.append(o.proba)
        self.brate = {k: Umbra(f"k{k:g}", f"Brațul {k:g}".replace(".", ","), self.piete, self.lat, {}, k=k, des=True, la_umplere=self._la_umplere_umbra) for k in BRATE} if brate else {}
        m3 = self.marimi_plasa[3]
        self.marime_umbra = dict(q_usd=m3["usd_pe_ordin"], plafon_piata=m3["usd_pe_piata"], plafon_parte=m3["usd_pe_parte"])
        self.batran = Umbra("batranul", "Bătrânul", self.piete, self.lat, self.cota, la_umplere=self._la_umplere_umbra, **self.marime_umbra)
        self.gemenii = None
        if brate:
            try:
                self.gemenii = Gemenii(self.piete, self.reg)
            except Exception as e:  # noqa: BLE001 — un braț de urmărit nu are voie să oprească contul
                self.eroare("Gemenii", e)
        self.deblocari = None
        if brate:
            try:
                self.deblocari = Deblocarile(self.piete, self.reg, self.date.parent, get=self._get or fx.citeste)      # steagul lui stă în rădăcina aplicației
            except Exception as e:  # noqa: BLE001
                self.eroare("Deblocările", e)
        self.inchise: set = set()                            # piețele pe care acum numai se închide; aceeași mulțime la toate umbrele
        self.inv = None
        self.fara_long = FaraLong(self)                      # piețele pe care plasa nu pune acum ordine LONG
        for j in (j for k in self.case for j in k.jucatori.values() if isinstance(j, PlasaMare)):
            j.motor.fara_long = self.fara_long.piete
        self.conducerea = self.casa.conducerea = Conducerea(self)      # cine conduce plasa mare și ce parte din ea ascultă straturile
        self.casa.jucatori["plasa"].motor.reteta = self.conducerea.iesirea
        self.leaga_umbrele()
        self.flux = FluxViu(self.piete, self, self.ceas, get, lim, self.cu_fise)
        self.zi = self.zi_cont = self.pornit_la = None       # ziua studiului (UTC) și ziua contului (a României)
        self.trecut_brate: dict = {}                         # piața -> k -> {ziua: (câștigul la 1.000 USD pe ordin, umpleri)}, din studiu și din zilele vii
        self.alegere = ({}, {}, {JOS: [], SUS: []}, {}, {})  # ce a ales Bătrânul pentru azi
        self.alegere_zi = None
        self.conduce = {"creier": None, "nume": "Bătrânul", "de_la": 0}
        self.goluri = {"n": 0, "secunde": 0, "umpleri": 0, "usd": 0.0, "nevazute": 0}      # pauzele legăturii cu Kraken, de când există contul
        self.intreruperi = {"n": 0, "ordine": 0}             # din ele, cele de peste un minut, și câte ordine ne-a anulat bursa atunci
        self.urme, self.t_urma = 0, None                     # de câte ori a rămas în urmă prețul Binance, tot de atunci, și ora ultimului eveniment scris despre asta
        self.curba: list = []                                # [secunda epoch, valoarea], cel mult 400 de puncte: când se umple, pasul se dublează
        self.curba_pas = 60
        self.t_zbor = self.t_scris = self.t_comenzi = self.t_spread = self.t_vii = 0
        self.disc = {"ocupat": 0}                            # de câte ori lotul dinainte nu era gata, de la pornire
        self.lipsuri = Lipsuri(self, g.get("lipsuri"), g.get("viu_la"))
        self._cmd_semn = None
        self._cpu = (time.process_time(), time.perf_counter())
        self.cpu_pct = 0.0
        self.parcurs = None
        pas("conturile sunt gata; reiau starea scrisă")
        self._incarca(g)
        pas("starea e reluată; încarc creierele")
        self.inv = Invatare(self)
        self.clipe = self.casa.clipe = Clipe(self)           # ce era în jur la fiecare umplere, pentru creiere
        self.reg.scrie()                                     # pozițiile încheiate chiar la reluare (contracte scoase de bursă): poveștile le citesc de acolo
        self.parcurs = self.casa.povesti = Parcurs(self)     # drumul de la informație la învățătură, pentru ecranul Creier
        self.casa.captura = None
        try:
            if (self.date / "lectii" / "activ").is_file():
                from ..lectii.captura import Captura
                self.casa.captura = self.casa.povesti = Captura(self.date / "lectii", self.parcurs)
        except Exception as e:
            self.eroare("captura lecțiilor", e)
        pas("creierele sunt încărcate; pornesc legăturile")

    # ---------- pornire ----------
    def _piete(self, g) -> dict:
        """Piețele de la bursă (fișele cu marja și treptele de preț, volumul pe 24 de ore). Fără răspuns (calculatorul abia pornit, internetul încă nu): fișele păstrate de la pornirea trecută, ca
        nicio poziție să nu rămână fără piață; dacă nu sunt nici ele, lista din aplicație."""
        get, r, sf = self._get or fx.citeste, [], time.monotonic() + TERMEN_PIETE_S
        for ce in ("instruments", "tickers"):
            for i in range(3):
                try:
                    r.append(cu_termen(lambda: get(fx.KRAKEN_REST + ce)[ce], max(sf - time.monotonic(), 0.1)))
                    break
                except Exception as e:  # noqa: BLE001
                    if i == 2 or time.monotonic() >= sf:
                        r.append(None)
                        self.eroare("piețe", e)
                        break
                    if self._get is None:
                        time.sleep(1 + 2 * i)
        self.cu_fise = bool(r[0])
        if not self.cu_fise:
            try:
                d = json.loads((self.dosar / "fise.json").read_text(encoding="utf-8"))
                r = [d["instruments"], d["tickers"]]
            except (OSError, ValueError, KeyError):
                pass
        self._raspuns = r
        pastreaza = set(g.get("piete_cu_pozitii") or ())
        try:
            pastreaza |= piete_cerute(self.reg, self.date.parent, self.ceas.ms())
        except Exception as e:  # noqa: BLE001
            self.eroare("Deblocările", e)
        if self.noi_regula["stare"] != "stins":              # contractele noi rămân în flux 30 de zile, oricât de mic le-ar fi volumul
            pastreaza |= {pf for pf, t0 in (self.reg.ia("contracte") or {}).items() if t0 and self.ceas.ms() - t0 < ZILE_NOI * ZI}
        o = univers(*r, pastreaza=pastreaza, vechi=set(self.reg.ia("piete") or ()), perechi=self.reg.ia("perechi"))
        T = {x["symbol"]: x for x in r[1] or () if x.get("symbol")}
        self._fise = {x["symbol"]: (x, T.get(x["symbol"]) or {}) for x in r[0] or () if x["symbol"] in o}
        if self.cu_fise:
            self.reg.pune("piete", list(o))
            self._scrie_fisele(o)
        return o

    def _scrie_fisele(self, piete):
        """`fise.json`: marja și treptele de preț ale tuturor piețelor de acum, cu oaspeți cu tot, ca la o pornire fără internet nicio poziție să nu rămână fără piață. O piață care nu mai e în lista
        bursei își păstrează fișa de dinainte."""
        self._fise_noi = False
        L = [self._fise[pf] for pf in piete if pf in self._fise]
        self._fisier("fise.json", {"instruments": [{k: x.get(k) for k in CAMPURI_FISA} for x, _k in L],
                                   "tickers": [{"symbol": x["symbol"], **{k: t.get(k) for k in ("volumeQuote", "bid", "ask")}} for x, t in L]})

    def _jucatori_din_module(self, nume):
        """Jucătorii celorlalți agenți: modulul `pariuai/curajos/<nume>.py` cu o clasă `Jucator` proprie sau `JUCATOR = Clasa`. Lipsa lor nu e o eroare; un modul stricat se notează."""
        for n in nume:
            try:
                m = importlib.import_module(f"{__package__}.{n}")
            except ModuleNotFoundError as e:
                if e.name != f"{__package__}.{n}":
                    self.eroare(n, e)
                continue
            except Exception as e:  # noqa: BLE001
                self.eroare(n, e)
                continue
            cls = getattr(m, "JUCATOR", None) or getattr(m, "Jucator", None)
            try:
                j = cls(self.piete, self.dosar, {"date": self.date, "eroare": self.eroare, "get": self._get, "la_bursa": self.lista_vie.la_bursa})
                if j is not None:
                    self.casa.adauga(j)
            except Exception as e:  # noqa: BLE001
                self.eroare(n, e)

    def leaga_umbrele(self):
        """După ce apare sau dispare un creier: cine primește evenimentele fiecărei piețe."""
        plase = [self.batran, *(c.umbra for c in (self.inv.creiere.values() if self.inv else ())), *self.conducerea.umbre.values()]
        self.umbre = [*self.brate.values(), *plase]
        for u in self.umbre:
            u.motor.inchise = self.inchise
        for u in plase:
            u.motor.fara_long = self.fara_long.piete
        self.umbre_pf = {pf: tuple(u.bursa[pf] for u in self.umbre) if pf in self.fixe else () for pf in self.piete}

    # ---------- lista piețelor, pe viu ----------
    def lista(self, instrumente, tickere, t):
        V = self.lista_vie
        V.lista(instrumente, tickere, t)
        self._fise.update({pf: (V.fise[pf], V.tickere.get(pf) or {}) for pf in self.piete if pf in V.fise})
        self._scrie_fisele(self.piete)

    def simboluri(self, S, t):
        self.lista_vie.simboluri(S, t)

    def perechi(self, preturi, t):
        self.lista_vie.perechi(preturi, t)

    def _la_noi(self, ce, *a):
        """Jucătorul contractelor noi, oriunde ar sta, află de schimbările pieței (el singur are piețe adăugate pe viu)."""
        for k in self.case:
            j = k.jucatori.get("noi")
            if j is not None:
                k.pazeste(j, getattr(j, ce), *a)

    def libera(self, pf) -> bool:
        """Niciun cont și niciun braț de urmărit nu mai are nimic pe piața asta."""
        return all(k.libera(pf) for k in self.case) and not any(pf in z["q"] for z in (self.deblocari.poz.values() if self.deblocari is not None else ()))

    def adauga_piata(self, p, t):
        V, pf = self.lista_vie, p.simbol
        for k in self.case:
            k.bursa.adauga_piata(pf)
        self.umbre_pf[pf] = ()
        self.flux.adauga(p, t)
        self._fise[pf], self._fise_noi = (V.fise[pf], V.tickere.get(pf) or {}), True

    def piata_scoasa(self, pf, t):
        """Bursa nu mai are contractul: pozițiile conturilor se încheie. Cele ale umbrelor se uită la repornire (o umbră e o măsurătoare, nu un cont)."""
        for k in self.case:
            k.inchide_piata(pf, t)

    def scoate_piata(self, pf, t):
        self.flux.scoate(pf)
        self._fise.pop(pf, None)
        self._fise_noi = True
        del self.umbre_pf[pf]
        for k in self.case:
            k.bursa.scoate_piata(pf)
            k.cont.ord.pop(pf, None)

    def _incarca(self, g):
        t = self.ceas.ms()
        self.zi, self.zi_cont, self.pornit_la = g.get("zi"), g.get("zi_cont") or g.get("zi"), g.get("pornit_la")
        self.curba, self.curba_pas = [list(x) for x in g.get("curba") or ()], g.get("curba_pas") or 60
        self.conduce = g.get("conduce") or self.conduce
        self.goluri.update(g.get("goluri") or {})
        self.intreruperi.update(g.get("intreruperi") or {})
        self.urme = g.get("binance_in_urma") or 0
        for pf, v in (g.get("finantari") or {}).items():
            if pf in self.piete:
                self.piete[pf].finantare_ora = float(v)      # ultima știută; prima venită îi ia locul
        marcaje = g.get("marcaje") or {}
        for pf, v in marcaje.items():
            if pf in self.piete and v:
                self.piete[pf].marcaj = self.piete[pf].marcaj or v      # numai pentru valoarea pozițiilor până vine primul ticker
        for pf, v in (g.get("acoperire") or {}).items():
            if pf in self.piete:
                self.piete[pf].ms_total, self.piete[pf].ms_fara_date = v
        self.reluat = False
        try:
            self.conducerea.reia(self.reg.ia("conducerea"))
        except Exception as e:  # noqa: BLE001 — o stare stricată a ei nu oprește contul: fișierul de hotărâre se citește oricum din nou
            self.eroare("conducerea", e)
            self.conducerea = self.casa.conducerea = Conducerea(self)
            self.casa.jucatori["plasa"].motor.reteta = self.conducerea.iesirea
        self.conducerea.potriveste_umbrele()
        self.leaga_umbrele()
        for c in self.case:
            d = self.reg.ia("casa_" + c.id)
            if d:
                self.reluat = True
                c.reia(d, t, marcaje)
                c.cont.pornita_la = c.cont.pornita_la or self.pornit_la or 0
        self.conducerea.dupa_reluare(self.conduce.get("creier"))
        for u in self.umbre:
            self.reia_umbra(u, marcaje)
        try:
            d = json.loads((self.dosar / "spreaduri.json").read_text(encoding="utf-8"))
            if t - d["t"] < 12 * 3600000:                    # spreadurile vechi de peste 12 ore nu mai descriu ultima zi
                for pf, v in d["piete"].items():
                    if pf in self.piete:
                        self.piete[pf].spread.extend(v)
        except (OSError, ValueError, KeyError):
            pass
        for pf, v in (self.reg.ia("adv", {}) or {}).items():
            if pf in self.piete:
                self.piete[pf].adv = v
                self.cota[pf] = COTA_VOLUM * v
        for p in self.piete.values():
            p.calculeaza()
        self._aplica_comenzi(t)

    def reia_umbra(self, u, marcaje=None):
        d = self.reg.ia("umbra_" + u.nume)
        if not d:
            return
        u.nr, u.respinse, u.pornit_la = d["nr"], d.get("respinse", 0), d.get("pornit_la")
        for pf, poz, t_poz, date in self.reg.stocul(u.nume):
            u.pune_stoc(pf, poz, t_poz, json.loads(date), (marcaje or {}).get(pf))
        r = u.motor.reteta
        if r is not None:
            self.ferit("umbre", r.reia, d.get("reteta"), {pf: x.t_poz for pf, x in u.motor.ocupate.items() if x.poz}, tuple(r.eticheta(None, None)))

    def uita_umbra(self, u):
        """O umbră care nu mai merge: dacă se întoarce vreodată, o ia de la zero, fără pozițiile vechi (numărul umplerilor merge mai departe)."""
        try:
            self.reg.sterge("stoc", "cont=?", u.nume)
            self.reg.pune("umbra_" + u.nume, {"nr": u.nr})
        except sqlite3.Error as e:
            self.eroare("umbre", e)

    def porneste(self, url_k=fx.KRAKEN_WS, url_b=fx.BINANCE_WS, incalzire=True):
        self.reg.porneste_firul()                            # de aici discul nu mai ține bucla în loc
        self.flux.porneste(url_k, url_b, incalzire)

    def eroare(self, unde, e):
        self.n_erori += 1
        x, t = f"{unde}: {type(e).__name__ + ': ' if isinstance(e, BaseException) else ''}{e}"[:300], self.ceas.ms()
        if t - self._spuse.get(x, -MIN) >= MIN:              # aceeași eroare se scrie cel mult o dată pe minut
            self._spuse[x] = t
            self.erori.append(x)
            self.reg.eveniment(t, "eroare", x)
        if len(self._spuse) > 500:
            self._spuse.clear()

    def eveniment(self, t, fel, text):
        self.reg.eveniment(t, fel, text)

    def ferit(self, unde, f, *a):
        """Pentru ce numai măsoară, alege sau povestește: o greșeală de acolo se notează, iar contul merge mai departe."""
        try:
            return f(*a)
        except Exception as e:  # noqa: BLE001
            self.eroare(unde, e)

    # ---------- umbrele ----------
    def _la_umplere_umbra(self, u, pf, sens, pret, cant, t, fel, inchide, com, poz_dupa):
        self.reg.adauga("umpleri_umbre", u.nume, u.nr, pf, int(t), sens, fel, int(bool(inchide)), pret, cant, self.piete[pf].marcaj)
        self.inv.umplere(u, pf, t, sens, pret, cant, com)
        if u is self.batran:
            self.clipe.umplere("batranul", pf, t, sens, pret, cant, fel, inchide, None if inchide else u.motor.k_de(pf, JOS if sens > 0 else SUS))

    def arata_umbrei(self, u, t):
        """O umbră nouă (un creier abia sosit) vede piețele așa cum sunt acum, fără să aștepte următoarea schimbare."""
        u.motor.inchise = self.inchise
        for pf, p in self.fixe.items():
            u.motor.la_eveniment(dict(fel="marime", piata=pf, t=t, S=p.S, sigma=p.sigma, baza=p.baza if p.baza is not None else 0.0))
            if p.date_bune and p.carte.buna and p.reper():
                u.bursa[pf].reper(t, dict(fel="binance", piata=pf, t=t, pret=p.reper()))
                u.bursa[pf].cotatie(t, p.carte.bb, p.carte.ba, cotatie_ev(pf, t, p.carte.bb, p.carte.ba, p.pas))

    # ---------- ce spune fluxul ----------
    def bate(self, t):
        """La fiecare trecere a buclei, după mesaje."""
        self.clipe.bate(t)

    def inainte(self, t):
        for c in self.case:
            if c.bursa.urm <= t:
                c.bursa.pana_la(t)
        if t - self.t_zbor >= 100:
            self.t_zbor = t
            for L in self.umbre_pf.values():
                for b in L:
                    z = b.zb
                    if z[JOS] or z[SUS]:
                        b.pana_la(t)

    def carte(self, p, t):
        pf, c = p.simbol, p.carte
        for k in self.case:
            k.carte(pf, t)
        e = cotatie_ev(pf, t, c.bb, c.ba, p.pas)
        for b in self.umbre_pf[pf]:
            b.cotatie(t, c.bb, c.ba, e)

    def carte_traversata(self, p, t):
        for k in self.case:
            if k.bursa.traversat(p.simbol):
                k.bursa.cotatie(p.simbol, t)

    def nivel_disparut(self, p, cumparare, P):
        for k in self.case:
            if k.bursa.consum:
                k.bursa.nivel_disparut(p.simbol, JOS if cumparare else SUS, P)

    def tranzactie(self, p, t, cumparare, P, q, ora_bursei=None, fel=None):
        pf = p.simbol
        for k in self.case:
            k.bursa.tranzactie(pf, t, cumparare, P, q, ora_bursei)
        parte = JOS if cumparare else SUS
        for b in self.umbre_pf[pf]:
            b.tranzactie(t, parte, P, q, ora_bursei)
        for k in self.case:
            k.spune(t, pf, "tranzactie")
        if pf in self.fixe:
            self.parcurs("tranzactie", p, t, cumparare, P)
            self.inv.tranzactie(p, cumparare, P, q, t if ora_bursei is None else ora_bursei, fel)
            self.clipe.tranzactie(pf, t, cumparare, P, q, ora_bursei)

    def reper(self, p, t, fel):
        pf = p.simbol
        for k in self.case:
            k.spune(t, pf, fel)
        r = p.reper()
        if r and (fel == "marcaj" or p.cu_binance):
            e = dict(fel="binance", piata=pf, t=t, pret=r)
            for b in self.umbre_pf[pf]:
                b.reper(t, e)

    def calitate(self, p, t):
        pf = p.simbol
        for k in self.case:
            k.date_schimbate(pf, t, p.date_bune)
        if not p.date_bune:                                  # fără preț pe registru motoarele își retrag toate ordinele
            e = cotatie_ev(pf, t, 0, 0, p.pas)
            for b in self.umbre_pf[pf]:
                b.cotatie(t, 0, 0, e)

    def rupt(self, t):
        """Kraken tace sau legătura a căzut: ordinele rămân la bursă (cel mult un minut, vezi `intrerupator`), iar anulările noastre ajung abia la întoarcere. Altfel o prăbușire cu legătura ruptă ar ieși
        prea frumos."""
        for k in self.case:
            k.bursa.rupe()
        for L in self.umbre_pf.values():
            for b in L:
                b.rupta = True

    def intrerupator(self, ora, t, nou):
        """Un minut fără nicio dată de la Kraken: bursa ne-a anulat singură toate ordinele, la `ora` (funcția ei „dead man's switch”, cu 60 de secunde). În proba pe panele de 30 de minute asta a costat 1,6 USD
        într-o zi obișnuită, față de 23 cu ordinele lăsate acolo. `nou`: abia acum, nu la întoarcere."""
        n = len(self.casa.bursa.stau())
        for k in self.case:
            k.bursa.intrerupator(ora)
        for L in self.umbre_pf.values():
            for b in L:
                if b.rupta:
                    b.intrerupator(ora, t)
        if nou:
            self.eveniment(t, "pauza", f"Kraken tace de un minut, deci bursa ne-a anulat singură ordinele ({cate(n, 'un ordin', 'ordine')} în contul curajos); se pun la loc când răspunde")

    def intors(self, p, t, tranz) -> tuple:
        """`tranz`: tranzacțiile publice din pauză, [(cumpărare, preț în pași, cantitate, ora bursei)]. Întoarce ce s-a întâmplat cu ordinele contului: (umpleri, USD, câte a anulat bursa)."""
        pf, c, x, b = p.simbol, p.carte, self.casa.cont, self.casa.bursa
        n, r, a = x.nr, x.rulaj_tot, b.n["anulate_de_bursa"]
        for k in self.case:
            k.intoarce(pf, t, tranz)
        bid, ask = (c.bb, c.ba) if c.buna else (0, 0)        # registrul nou lovește și umbrele, chiar dacă motoarele nu au încă voie să-l vadă
        e = cotatie_ev(pf, t, *((bid, ask) if p.date_bune else (0, 0)), p.pas)
        for u in self.umbre_pf[pf]:
            if u.rupta:
                u.intoarce(t, tranz, bid, ask, e)
        return x.nr - n, x.rulaj_tot - r, b.n["anulate_de_bursa"] - a

    def pauza_incheiata(self, t, gol):
        """Toate piețele s-au lămurit după o pauză."""
        G, s = self.goluri, max(round(((gol["sus"] or t) - gol["de_la"]) / 1000), 1)
        for k, v in (("n", 1), ("secunde", s), *((k, gol[k]) for k in ("umpleri", "usd", "nevazute"))):
            G[k] += v
        umpleri = f"{cate(gol['umpleri'], 'o umplere', 'umpleri')} ({mii(gol['usd'])} USD)"
        if gol["ora"]:
            self.intreruperi["n"] += 1
            self.intreruperi["ordine"] += gol["anulate"]
            ce = f"în primul minut ordinele contului curajos au avut {umpleri}, apoi bursa ne-a anulat singură {cate(gol['anulate'], 'un ordin', 'ordine')}; punem la loc tot ce mai e nevoie"
            if gol["orbe"]:
                ce += f"; pe {cate(gol['orbe'], 'o piață', 'piețe')} nu se mai văd tranzacțiile din primul minut"
        else:
            ce = f"ordinele rămase la bursă au avut în contul curajos {umpleri}"
        self.eveniment(t, "pauza", f"legătura cu Kraken a lipsit {f'{s} s' if s < 120 else durata(s)}; {ce}; {cate(gol['nevazute'], 'o tranzacție publică a rămas nevăzută', 'tranzacții publice au rămas nevăzute')}")

    def binance_in_urma(self, t, lag, tacere):
        """Prețul Binance a rămas în urmă sau a tăcut: piețele trec pe marcajul Kraken cel puțin un minut. Se numără de fiecare dată; se scrie cel mult o dată la zece minute."""
        self.urme += 1
        if self.t_urma is None or t - self.t_urma >= 600000:
            self.t_urma = t
            cat = f"{max(lag, tacere) / 1000:.1f}".replace(".", ",")
            self.eveniment(t, "binance", f"prețul Binance e în urmă cu {cat} s; piețele merg pe marcajul Kraken cel puțin un minut (de când există contul: {cate(self.urme, 'o dată', 'ori')})")

    def marimi(self, p, t):
        """S-au schimbat mărimile pieței sau pragurile ei de siguranță: motoarele află; sub 5 pb spread obișnuit sau ieșită din comun, numai închideri."""
        pf = p.simbol
        self._la_noi("marimi_noi", t, pf)
        if pf not in self.fixe:
            return
        bun = p.S >= S_MINIM and p.afara is None
        (self.inchise.discard if bun else self.inchise.add)(pf)
        for k in self.case:
            j = k.jucatori.get("plasa")
            if j is None:
                continue
            (j.motor.inchise.discard if bun and pf not in k.piete_oprite else j.motor.inchise.add)(pf)
            k.pazeste(j, j.marimi_noi, t, pf)
        e = dict(fel="marime", piata=pf, t=t, S=p.S, sigma=p.sigma, baza=p.baza if p.baza is not None else 0.0)
        for u in self.umbre:
            u.motor.la_eveniment(e)

    def reper_schimbat(self, p):
        self._la_noi("reper_schimbat", p.simbol)
        if p.simbol not in self.fixe:
            return
        for k in self.case:
            if "plasa" in k.jucatori:
                k.jucatori["plasa"].reper_schimbat(p.simbol)
        for u in self.umbre:
            x = u.motor.P[p.simbol]
            x.bin, x.ist = None, []

    def pas_schimbat(self, p, t):
        """Bursa a schimbat treapta de preț: ordinele erau în pașii vechi, deci se scot."""
        pf = p.simbol
        self.clipe.pas_schimbat(pf)
        self.eveniment(t, "pas", f"{pf}: pas {p.pas:g}, treaptă de cantitate {p.lot:g}")
        for k in self.case:
            k.bursa.uita(pf=pf)
            k.bursa.consum.pop(pf, None)
            if "plasa" in k.jucatori and pf in self.fixe:
                k.jucatori["plasa"].pas_nou(pf)
        self._la_noi("pas_nou", pf)
        for u in self.umbre if pf in self.fixe else ():
            u.bursa[pf].uita_ordinele()
            u.motor.P[pf].pas = u.bursa[pf].pas = p.pas
            u.bursa[pf].lot = p.lot

    # ---------- timpul ----------
    def secunda(self, t):
        self.lat.ms = int(self.lat.baza + max(0.0, self.flux.lag_k - 100.0))
        for u in self.umbre:
            u.strange(t) if u.motor.supra > 1 else u.aloca()
        for k in self.case:
            k.secunda(t)
        self.lista_vie.secunda(t)
        if self._fise_noi:
            self._scrie_fisele(self.piete)                   # înainte ca pe oaspetele abia intrat să se poată deschide ceva
        if self.gemenii is not None:
            try:
                self.gemenii.secunda(t)
            except Exception as e:  # noqa: BLE001
                self.eroare("Gemenii", e)
        if self.deblocari is not None:
            try:
                self.deblocari.secunda(t)
            except Exception as e:  # noqa: BLE001
                self.eroare("Deblocările", e)
        self.ferit("paza fără LONG", self.fara_long.secunda, t)
        self.ferit("lipsuri", self.lipsuri.secunda, t)
        self.conducerea.parerea.citeste(t)
        if t - self.t_comenzi >= 5000:
            self.t_comenzi = t
            self._citeste_comenzi(t)
            self.ferit("reteta.json", self.conducerea.citeste, t)
        if t - self.t_vii >= 30000:
            self.t_vii = t
            self.inv.citeste_vii(t)
            self.ferit("rețeta pe hârtie", self.conducerea.potriveste_umbrele, t)
        if t - self.t_scris >= 5000:
            self.t_scris = t
            if self.garda is not None:
                self.garda.semn()                            # înainte de scris: cu discul plin sau registrul blocat bucla trăiește, iar o repornire ar pierde tocmai ce nu s-a putut scrie
            self.scrie(t)

    def minut(self, t):
        zi, zi_cont = zi_text(t), zi_ro(t)
        if self.zi is None:
            self.zi, self.zi_cont, self.pornit_la = zi, zi_cont, self.pornit_la or t
        if zi_cont != self.zi_cont:
            self._zi_noua_cont(t, zi_cont)
        if zi != self.zi:
            self._zi_noua(t, zi)
        elif self.alegere_zi != zi:
            self._alege(t, zi)
        try:
            self.inv.minut(t)
        except Exception as e:  # noqa: BLE001 — învățarea nu are voie să oprească contul
            self.eroare("învățare", e)
        self.ferit("rețeta pe hârtie", self.conducerea.hartie, t)
        for u in self.umbre:
            u.minut(t)
        self._cine_conduce(t)
        for k in self.case:
            k.minut(t)
        self.parcurs("minut", t)
        if self.casa.captura is not None:
            self.ferit("captura lecțiilor", self.casa.captura.minut, t, self.piete, self.casa.cont.poz)
        s = t // 1000
        if not self.curba or s - self.curba[-1][0] >= self.curba_pas:
            self.curba.append([s, round(self.casa.cont.valoare, 2)])
            if len(self.curba) > 400:
                self.curba, self.curba_pas = self.curba[::2], self.curba_pas * 2
        if t - self.t_spread > 600000:
            self.t_spread = t
            self._fisier("spreaduri.json", {"t": t, "piete": {pf: [round(x, 2) for x in p.spread] for pf, p in self.piete.items()}})

    # ---------- cine conduce plasa mare ----------
    def _cine_conduce(self, t):
        """Creierul hotărât de coordonator, de Cosmin sau de fabrică (vezi `conducere.py`), dacă trăiește și are istorie destulă; altfel Bătrânul. Varianta prudentă e mereu a Bătrânului."""
        C, c, ales, celule = self.conducerea, None, self.alegere, None
        try:
            c = C.conducatorul(t)
            ales, celule = C.alege(t, c)
        except Exception as e:  # noqa: BLE001 — în minutul acesta ține locul Bătrânul
            self.eroare(f"creierul {c.nume}" if c is not None else "conducerea", e)
            c = C.cine = None
            C.alta_supra = self.ferit("conducerea", C.pune_supra)
        nou = {"creier": c.id if c else None, "nume": c.nume if c else "Nimeni" if C.gol else "Bătrânul", "nimeni": C.gol, "hotarat_de": C.hotarat_de, "pe": "jumatate" if C.pe_jumatate else "tot", "motiv": C.de_ce()}
        if any(self.conduce.get(k) != nou[k] for k in ("creier", "pe", "nimeni") if k in self.conduce or k == "nimeni" and C.gol) or not self.conduce.get("de_la"):
            nou["de_la"] = t // 1000
            cum = f"{nou['nume']}{', pe jumătate din piețe' if C.pe_jumatate else ''}{': ' + nou['motiv'] if nou['motiv'] else ''}"
            self.eveniment(t, "conduce", f"plasa mare nu mai deschide nimic: {nou['motiv']}" if C.gol else f"plasa mare e condusă de {cum}")
            self.parcurs("invatat", "plasa mare nu mai deschide nimic; creierele ei se antrenează pe hârtie" if C.gol else f"plasa mare e condusă acum de {cum}")
        self.conduce = {**self.conduce, **nou}
        k_jos, k_sus, ordinea, q_jos, q_sus = ales
        fav = [pf for pf in self.casa.piete_favorite if pf in self.piete]
        pl = self.casa.jucatori["plasa"]
        pl.fara_sef, pl.pornit = C.gol, self.comenzi["pornit"] and not C.gol
        pl.condu(k_jos, k_sus, {p: [pf for pf in fav if pf in L] + [pf for pf in L if pf not in fav] for p, L in ordinea.items()}, q_jos, q_sus, celule)
        if C.alta_supra:
            pl.strange(t)                                    # mai puține ordine sau mai mici: ce e în plus pleacă pe loc, nu când se mișcă piața fiecăruia
        if self.prudent:
            self.prudent.jucatori["plasa"].condu(*self.alegere)

    # ---------- ziua ----------
    def _zi_noua_cont(self, t, zi):
        """Miezul nopții, ora României: se încheie ziua conturilor, cea de pe ecran, și odată cu ea numerele Drumului."""
        A, ieri, self.zi_cont = self.reg.adauga, self.zi_cont, zi      # ziua nouă întâi: orice s-ar strica mai jos, ziua nu se încheie de două ori
        for k in self.case:
            c = k.cont
            c.evalueaza()
            net, v0 = (c.valoare - c.intrat) - (c.zi0["valoare"] - c.zi0["intrat"]), c.zi0["valoare"] or c.capital
            A("zile", ieri, k.id, "*", net, 100 * net / v0, c.nr_tranz - c.zi0["tranzactii"], c.rulaj_tot - c.zi0["rulaj"], c.valoare)
            for j, (n0, n) in c.pe_zi.items():
                A("zile", ieri, k.id, j, c.net_total(j) - n0, 100 * (c.net_total(j) - n0) / v0, n, None, None)
            c.incepe_ziua()
            k.murdar = True
        self.ferit("rețeta, la miezul nopții", self.conducerea.zi_cont_noua)
        self.lipsuri.zi_noua()
        self.eveniment(t, "zi", f"s-a încheiat ziua {ieri}, ora României")
        self.scrie(t, pe_loc=True)                           # de aici află și Drumul

    def _zi_noua(self, t, zi):
        """00:00 UTC: se încheie ziua umbrelor, volumul mediu se aduce la zi, apoi Bătrânul alege din nou. Studiul lui e pe zile UTC, deci și aici."""
        A, ieri, self.zi = self.reg.adauga, self.zi, zi
        umbre = {}
        for u in self.umbre:
            R = u.incheie_ziua(t)
            umbre[u.nume] = (sum(r[1] for r in R), sum(r[2] for r in R))
            for r in R:
                A("zile_umbre", ieri, u.nume, *r)
        self.ferit("rețeta, la miezul nopții", self.conducerea.zi_noua, ieri, umbre, statistics.median([(p.ms_total - p.ms_fara_date) / ZI for p in self.fixe.values()] or [0.0]))
        a = calendar.timegm(time.strptime(ieri, "%Y-%m-%d"))
        for c, (n, w) in self.inv.castigate(a, a + 86400).items():
            v = self.sanse.setdefault(c, [0, 0])
            v[0] += n
            v[1] += w
        self._socoteste_sansele()
        for pf, p in self.piete.items():
            A("acoperire", ieri, pf, p.ms_total, p.ms_fara_date, p.S, p.sigma, p.adv)
            if p.vol24:
                p.adv = (13 * p.adv + p.vol24) / 14 if p.adv else p.vol24
                self.cota[pf] = COTA_VOLUM * p.adv
            p.ms_total = p.ms_fara_date = 0
        self.eveniment(t, "zi", f"s-a încheiat ziua {ieri} UTC a brațelor")
        self.scrie(t, {"adv": {pf: round(p.adv, 1) for pf, p in self.piete.items()}}, pe_loc=True)      # întâi pe disc: alegerea citește zilele din registru, iar o oprire acum nu mai încheie ziua a doua oară
        self.reg.curata(t // 1000)
        self.inv.curata()
        self.clipe.curata()
        self._alege(t, zi)

    @staticmethod
    def zile_dinainte(zi, n) -> list:
        """Ultimele n zile calendaristice dinaintea lui `zi`, de la cea mai veche."""
        a = calendar.timegm(time.strptime(zi, "%Y-%m-%d"))
        return [time.strftime("%Y-%m-%d", time.gmtime(a - 86400 * i)) for i in range(n, 0, -1)]

    def _citeste_trecutul(self, zi):
        """Zilele încheiate ale celor șase brațe: din studiu și din registru (o zi vie numai cu date bune trei sferturi din ea)."""
        bune: dict = {}
        for z, pf, tot, fara in self.reg.c.execute("SELECT zi, piata, ms_total, ms_fara_date FROM acoperire WHERE zi<?", (zi,)):
            if tot and tot - fara >= ACOPERIRE_ZI * ZI:
                bune.setdefault(pf, set()).add(z)
        vii: dict = {}
        for z, cont, pf, net, n in self.reg.c.execute("SELECT zi, cont, piata, net, umpleri FROM zile_umbre WHERE zi<? AND cont LIKE 'k%'", (zi,)):
            vii.setdefault((pf, cont), {})[z] = (net, n)
        self.trecut_brate = {}
        for pf in self.fixe:
            o = self.trecut_brate[pf] = {}
            for k in BRATE:
                x = (self.sam["piete"].get(pf) or {}).get(f"{k:g}")
                o[k] = {z: (a, b) for z, a, b in zip(self.sam["zile"], x["net"], x["umpleri"]) if z < zi} if x else {}
                for z in bune.get(pf, ()):
                    o[k][z] = vii.get((pf, f"k{k:g}"), {}).get(z, (0.0, 0))

    def _alege(self, t, zi):
        """Bătrânul, exact ca în studiul de mărime: pe fiecare piață lățimea cu cel mai bun scor pe ultimele 14 zile cu date, la ordine de 1.000 USD, numai unde scorul e pe plus; locurile sub plafonul
        pe parte se dau în ordinea scorului."""
        self._citeste_trecutul(zi)
        self.inv.zi_noua(zi)
        self.alegere_zi = zi
        gata = self.reg.c.execute("SELECT piata, k FROM alegeri WHERE zi=? AND activ=1 ORDER BY loc", (zi,)).fetchall()
        if not gata:
            L = sorted(((s, pf, k) for pf, (k, s) in alege_batranul(self.trecut_brate).items()), key=lambda x: (-x[0], x[1]))
            gata = [(pf, k) for _s, pf, k in L]
            for i, (s, pf, k) in enumerate(L):
                self.reg.adauga("alegeri", zi, pf, k, round(s, 4), i + 1, 1)
            self.eveniment(t, "alegere", f"Bătrânul: {len(gata)} piețe pentru {zi}")
            self.parcurs("invatat", f"Bătrânul a ales din nou, după ultimele 14 zile: {'merită ' + cate(len(gata), 'o piață', 'piețe') if gata else 'nicio piață nu merită acum'}")
        k = {pf: k for pf, k in gata if pf in self.fixe}
        self.alegere = ({pf: k.get(pf) for pf in self.fixe}, {pf: k.get(pf) for pf in self.fixe}, {JOS: list(k), SUS: list(k)}, {}, {})
        self.batran.condu(*self.alegere)

    # ---------- siguranța plasei ----------
    def _socoteste_sansele(self):
        """Pentru fiecare lățime: partea umplerilor ieșite pe plus, cea din studiu (cât 200 de cazuri) împreună cu cele vii."""
        for k in BRATE:
            S = [x[f"{k:g}"] for x in self.sam["piete"].values()]
            n0, w0 = sum(x["intrari"] for x in S), sum(x["pe_plus"] for x in S)
            n, w = (sum(v[i] for (_pf, q), v in self.sanse.items() if q == k) for i in (0, 1))
            m = min(n0, 200)
            self._sanse_k[k] = (n + m, (w + m * w0 / n0) / (n + m), w0 / n0) if n0 else (n, w / n if n else None, None)

    def sansa(self, pf, k):
        """Câte umpleri de felul ăsta (piața, lățimea) au ieșit pe plus până acum, în procente. Abaterea pieței față de restul se crede după câte cazuri are; sub 30 de cazuri cu totul: nu se știe."""
        N, p0, ps = self._sanse_k.get(k) or (0, None, None)
        if N < 30:
            return None
        x, (n, w) = (self.sam["piete"].get(pf) or {}).get(f"{k:g}"), self.sanse.get((pf, k)) or (0, 0)
        p = p0 + ((x["pe_plus"] + 20 * ps) / (x["intrari"] + 20) - ps if x and ps is not None else 0.0)
        return round(100 * (w + 30 * p) / (n + 30), 1)

    # ---------- comenzile ----------
    def _citeste_comenzi(self, t):
        f = self.date / "dirijor" / "comenzi.json"
        try:
            m = semnatura(f)
            if m == self._cmd_semn:
                return
            d = json.loads(f.read_text(encoding="utf-8")).get("curajos") or {}
        except (OSError, ValueError, AttributeError):
            return                                           # lipsește sau e pe jumătate scris: rămân cele știute
        self._cmd_semn = m
        c = dict(self.comenzi)
        if isinstance(d.get("pornit"), bool):
            c["pornit"] = d["pornit"]
        if isinstance(d.get("indrazneala"), (int, float)) and 1 <= d["indrazneala"] <= 5:
            c["indrazneala"] = int(d["indrazneala"])
        for k in ("piete_oprite", "piete_favorite"):
            if isinstance(d.get(k), list):
                c[k] = [str(x) for x in d[k]][:200]
        if isinstance(d.get("campion"), str):
            c["campion"], c["campion_cine"] = d["campion"], self._cine_a_ales(d)
        v = d.get("viata_noua")
        if isinstance(v, (int, float)):
            if int(v) > int(c["viata_noua"]) and not self.casa.preturi_proaspete(t):
                self._cmd_semn = None                       # după o repornire: întâi prețuri noi, apoi închiderea; se încearcă din nou peste 5 secunde
                return
            cerut = int(v) > int(c["viata_noua"]) and "viata_noua" in (self.reg.ia("general", {}) or {}).get("comenzi", {})      # la prima pornire numărătorul de acum e punctul de plecare
            c["viata_noua"] = int(v)
            if cerut and self.casa.cont.valoare >= self.casa.cont.golit:
                self.eveniment(t, "comanda", "viață nouă refuzată: contul nu se mai resetează cât nu s-a golit")      # ultima pază, oricine ar fi scris comanda
            elif cerut:
                self.eveniment(t, "comanda", "viață nouă")
                self.casa.sfarsit(t, "cerut")
        if c != self.comenzi:
            dif = {k: c[k] for k in c if c[k] != self.comenzi[k]}
            self.eveniment(t, "comanda", json.dumps(dif, ensure_ascii=False))
            self.comenzi = c
            self._aplica_comenzi(t)
            self._cine_conduce(t)

    def _cine_a_ales(self, d) -> str | None:
        """Cine a ales campionul din comenzi: „cosmin”, „claude” sau „aplicatia”. O comandă care nu o spune: se citește din registrul Dirijorului (numai citire); None = nu se știe."""
        if isinstance(d.get("campion_cine"), str):
            return d["campion_cine"]
        try:
            c = sqlite3.connect((self.date / "dirijor" / "dirijor.db").resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
            try:
                r = c.execute("SELECT cine FROM setari WHERE cheie='campion'").fetchone()
            finally:
                c.close()
            return r[0] if r else None
        except sqlite3.Error:
            return None

    def _aplica_comenzi(self, t):
        c, k = self.comenzi, self.casa
        k.deschide, k.indrazneala = c["pornit"], c["indrazneala"]
        k.cont.general = c["indrazneala"] >= 5               # numai treapta 5 folosește tabelul general de marjă al bursei; în Europa nu se poate așa
        k.piete_oprite, k.piete_favorite = frozenset(c["piete_oprite"]), tuple(c["piete_favorite"])
        j = k.jucatori["plasa"]
        j.pornit = c["pornit"] and not j.fara_sef
        self.conducerea.pune_supra()                         # și mărimile treptei, cu ordinele suprascrierii dacă e una
        for pf in self.fixe:
            (j.motor.inchise.add if pf in k.piete_oprite or pf in self.inchise else j.motor.inchise.discard)(pf)

    # ---------- scriere ----------
    def _fisier(self, nume, d):
        try:
            self.reg.fisier(nume, json.dumps(d, ensure_ascii=False, separators=(",", ":"), default=numar))
        except OSError as e:
            self.eroare("fișier", e)

    def scrie(self, t, extra=None, pe_loc=False):
        """Pe viu scrie firul discului: bucla îi dă lotul și merge mai departe, iar dacă el nu l-a terminat pe cel dinainte, se încearcă din nou peste 5 secunde, cu tot ce s-a strâns. `pe_loc`: aici, ca înainte
        (la miezul nopții și la oprire: ce urmează citește din registru)."""
        r, fir = self.reg, self.reg.fir
        if fir is not None:
            if not (fir.gata.wait(30) if pe_loc else r.liber()):
                self.disc["ocupat"] += 1
                if pe_loc:
                    raise TimeoutError("discul nu răspunde de jumătate de minut")
                return
            e, L = r.culege()
            for nume, x in L:
                self.eroare(f"fișierul {nume}", x)
            if e is not None:
                self._nescris()
                self.eroare("scrierea pe disc", e)
        if fir is None or pe_loc:
            r.fir = None
            try:
                self._pe_disc(t, extra)
                self._pentru_ecran(t)
            finally:
                r.fir = fir
        else:
            self._pentru_ecran(t)
            self._pe_disc(t, extra)

    def _nescris(self):
        """Nu a ajuns pe disc (plin, blocat): la scrierea următoare merge tot."""
        for x in (*self.case, *(s for u in self.umbre for s in u.stoc.values()), *([self.gemenii] if self.gemenii is not None else ()), *([self.deblocari] if self.deblocari is not None else ())):
            x.murdar = True

    def _pe_disc(self, t, extra):
        S = {"general": {"zi": self.zi, "zi_cont": self.zi_cont, "pornit_la": self.pornit_la, "viu_la": t, "comenzi": self.comenzi, "conduce": self.conduce, "curba": self.curba, "curba_pas": self.curba_pas, "goluri": self.goluri, "intreruperi": self.intreruperi, "binance_in_urma": self.urme, "lipsuri": self.lipsuri.stare(), "sanse": [[pf, k, v] for (pf, k), v in self.sanse.items()],
                         "marcaje": {pf: p.marcaj for pf, p in self.piete.items() if p.marcaj}, "finantari": {pf: p.finantare_ora for pf, p in self.piete.items() if p.finantare_ora}, "acoperire": {pf: [p.ms_total, p.ms_fara_date] for pf, p in self.piete.items()},
                         "piete_cu_pozitii": sorted({pf for k in self.case for (_j, pf), x in k.cont.poz.items() if x.cant})}, **(extra or {})}
        if self.casa.murdar and (st := self.ferit("conducerea", self.conducerea.stare)):
            S["conducerea"] = st                             # în aceeași scriere cu contul: etichetele și socotelile ei sunt ale pozițiilor lui
        for k in self.case:
            if k.murdar:
                S["casa_" + k.id] = k.stare()
                k.murdar = False
        if self.gemenii is not None and self.gemenii.murdar:
            S["gemenii"], self.gemenii.murdar = self.gemenii.stare(), False
        db = self.deblocari if self.deblocari is not None and self.deblocari.murdar else None
        if db:
            try:
                S["deblocari"] = db.stare()
            except Exception as e:  # noqa: BLE001 — un braț stricat nu oprește scrierea contului
                self.eroare("Deblocările", e)
                db = None
        stoc = []
        for u in self.umbre:
            r = u.randuri_murdare()
            if r:
                stoc += r
                S["umbra_" + u.nume] = {"nr": u.nr, "respinse": u.respinse, "pornit_la": u.pornit_la, **({"reteta": u.motor.reteta.P} if u.motor.reteta is not None else {})}
        try:
            L = self.reg.scrie(S, stoc)
        except Exception:
            self._nescris()
            raise
        for nume, x in L:
            self.eroare(f"fișierul {nume}", x)
        if db:
            db.murdar = False                                # numai după ce a plecat spre disc; o scriere nereușită se reia (`_nescris`), ca o poziție deschisă să nu se piardă

    def _pentru_ecran(self, t):
        c, w = time.process_time(), time.perf_counter()
        if w - self._cpu[1] > 1:
            self.cpu_pct = 100.0 * (c - self._cpu[0]) / (w - self._cpu[1])
            self._cpu = (c, w)
        try:
            d = ecranul(self, t)
        except Exception as e:  # noqa: BLE001 — ecranul nu are voie să oprească contul
            self.eroare("ecran", e)
            return
        self._fisier("stare.json", d)
        self.parcurs("scrie", t)

    # ---------- bucla ----------
    def ruleaza(self, oprire=None, durata_s=None):
        self.flux.ruleaza(oprire, durata_s)

    def inchide(self):
        t = self.ceas.ms()
        self.flux.opreste()
        if self.casa.captura is not None:
            self.ferit("captura lecțiilor", self.casa.captura.inchide)
        if "oracol" in self.casa.jucatori:
            self.casa.jucatori["oracol"].opreste()
        self.inv.inchide(t)
        self.clipe.inchide()
        self.fara_long.inchide()
        self.eveniment(t, "stop", "oprire ordonată")
        for k in self.case:
            k.murdar = True
        if self.gemenii is not None:
            self.gemenii.murdar = True
        if self.deblocari is not None:
            self.deblocari.murdar = True
        try:
            e, _L = self.reg.opreste_firul()
        except TimeoutError as x:
            e = x
        if e is not None:
            self._nescris()
            self.eroare("scrierea pe disc", e)
        self.scrie(t)
        self.reg.inchide()
