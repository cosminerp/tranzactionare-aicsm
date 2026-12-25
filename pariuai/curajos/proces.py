"""Gazda contului curajos: leagă datele vii de cele două conturi (cel curajos și varianta prudentă), de jucători și de umbrele din care se învață; ascultă comenzile, ține zilele, scrie starea.
Totul e virtual: nu există nicio cale de trimis ordine.

Un singur fir. Ordinea la fiecare mesaj: ajung la bursa simulată ordinele a căror oră a venit, apoi piața lovește ce stă, apoi jucătorii și umbrele văd noutatea și cer. O decizie are efect după
250 ms, plus cât e fluxul în urmă peste 100 ms, plus cât așteaptă la limita de mesaje. După o repornire se continuă din registru; ordinele nu se reiau, iar ce s-a tranzacționat în pauză nu umple nimic."""
from __future__ import annotations

import importlib
import json
import os
import time
from collections import deque
from pathlib import Path

from ..plasa import fluxuri as fx
from ..plasa.bursa import Latenta, cotatie_ev
from ..plasa.formator import JOS, SUS
from ..plasa.piata_vie import S_MINIM
from ..plasa.samanta import seminte
from .brate import BRATE, K_BATRAN, Q_BRAT, Umbra, alege_batranul
from .casa import CAPITAL_USD, Casa
from .ecran import ecranul
from .flux import MIN, FluxViu, univers
from .plasa_mare import PlasaMare, marimi
from .registru import Registru

ZI = 86400000
ACTIVE_MAX = 30                                              # cel mult atâtea piețe alese pe zi, ca în proba plasei
ACOPERIRE_ZI = 0.75                                          # o zi vie intră la alegere numai cu date bune trei sferturi din ea
COTA_VOLUM = 0.05                                            # rulajul pe o piață: cel mult 5% din volumul ei mediu pe zi
JUCATORI = ("vanator", "directie")                           # modulele celorlalți jucători; lipsă = nu joacă
COMENZI = {"pornit": True, "indrazneala": 3, "piete_oprite": [], "piete_favorite": [], "campion": "automat", "viata_noua": 0}


def zi_text(t_ms: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(t_ms // 1000))


def scrie_fisier(cale: Path, text: str):
    """Fișier temporar + înlocuire, cu câteva reîncercări (pe Windows cineva îl poate citi chiar atunci)."""
    tmp = cale.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    for i in range(6):
        try:
            os.replace(tmp, cale)
            return
        except PermissionError:
            time.sleep(0.02 * (i + 1))


class Proces:
    def __init__(self, dosar, date=None, piete=None, ceas=None, get=None, lim=None, capital=CAPITAL_USD, jucatori=JUCATORI, brate=True, prudent=True):
        """`dosar` = date/curajos; `date` = dosarul `date` al aplicației (de unde se citesc comenzile și creierele). `piete`: {simbol: PiataVie} gata făcute (teste); altfel se cer de la bursă."""
        self.dosar = Path(dosar)
        self.dosar.mkdir(parents=True, exist_ok=True)
        self.date = Path(date) if date else self.dosar.parent
        self.ceas = ceas or fx.Ceas()
        self.erori: deque = deque(maxlen=20)
        self.n_erori, self._spuse = 0, {}
        self.reg = Registru(self.dosar)
        self._get = get
        g = self.reg.ia("general", {}) or {}
        self.piete = piete if piete is not None else self._piete(g)
        self.lat = Latenta(250)
        self.cota = {pf: COTA_VOLUM * p.adv for pf, p in self.piete.items()}
        self.marimi_plasa = marimi()
        self.comenzi = {**COMENZI, **(g.get("comenzi") or {})}
        self.sam = seminte()
        arg = (self.piete, self.lat, self.reg, self.ceas.ms, self.eroare, capital)
        self.casa = Casa("curajos", "Contul curajos", *arg)
        self.prudent = Casa("prudent", "Varianta prudentă", *arg) if prudent else None
        self.case = [c for c in (self.casa, self.prudent) if c]
        for c in self.case:
            c.adauga(PlasaMare(self.piete, self.dosar, {"marime": self.marimi_plasa["prudent" if c is self.prudent else 3], "cota": self.cota}))
        self._jucatori_din_module(jucatori)
        self.brate = {k: Umbra(f"k{k:g}", f"Brațul {k:g}".replace(".", ","), self.piete, self.lat, self.cota, k=k, des=True, la_umplere=self._la_umplere_umbra) for k in BRATE} if brate else {}
        m3 = self.marimi_plasa[3]
        self._marime_umbra = dict(q_usd=m3["usd_pe_ordin"], plafon_piata=m3["usd_pe_piata"], plafon_parte=m3["usd_pe_parte"])
        self.batran = Umbra("batranul", "Bătrânul", self.piete, self.lat, self.cota, la_umplere=self._la_umplere_umbra, **self._marime_umbra)
        self.creiere: dict = {}                              # id -> Umbra unui creier viu
        self.inchise: set = set()                            # piețele pe care acum numai se închide; aceeași mulțime la toate umbrele
        self._leaga_umbrele()
        self.flux = FluxViu(self.piete, self, self.ceas, get, lim)
        self.zi = self.pornit_la = None
        self.alegere = ({}, {}, {JOS: [], SUS: []}, {}, {})  # ce a ales Bătrânul pentru azi
        self.alegere_zi = None
        self.conduce = {"creier": None, "nume": "Bătrânul", "de_la": 0}
        self.curba: list = []                                # [secunda epoch, valoarea], cel mult 400 de puncte: când se umple, pasul se dublează
        self.curba_pas = 60
        self.t_zbor = self.t_scris = self.t_comenzi = self.t_spread = 0
        self._cmd_mtime = None
        self._cpu = (time.process_time(), time.perf_counter())
        self.cpu_pct = 0.0
        self.calibrare: list = []
        self._incarca(g)

    # ---------- pornire ----------
    def _piete(self, g) -> dict:
        """Piețele de la bursă (fișele cu marja și treptele de preț, volumul pe 24 de ore); fără răspuns, lista de pe disc."""
        get, r = self._get or fx.citeste, []
        for ce in ("instruments", "tickers"):
            for i in range(3):
                try:
                    r.append(get(fx.KRAKEN_REST + ce)[ce])
                    break
                except Exception as e:  # noqa: BLE001
                    if i == 2:
                        r.append(None)
                        self.eroare("piețe", e)
                    else:
                        time.sleep(1 + 2 * i)
        return univers(*r, pastreaza=set(g.get("piete_cu_pozitii") or ()))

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
                self.casa.adauga(cls(self.piete, self.dosar, {"date": self.date}))
            except Exception as e:  # noqa: BLE001
                self.eroare(n, e)

    def _leaga_umbrele(self):
        self.umbre = [*self.brate.values(), self.batran, *self.creiere.values()]
        for u in self.umbre:
            u.motor.inchise = self.inchise
        self.umbre_pf = {pf: tuple(u.bursa[pf] for u in self.umbre) for pf in self.piete}

    def _incarca(self, g):
        t = self.ceas.ms()
        self.zi, self.pornit_la = g.get("zi"), g.get("pornit_la")
        self.curba, self.curba_pas = [list(x) for x in g.get("curba") or ()], g.get("curba_pas") or 60
        self.conduce = g.get("conduce") or self.conduce
        marcaje = g.get("marcaje") or {}
        for pf, v in marcaje.items():
            if pf in self.piete and v:
                self.piete[pf].marcaj = self.piete[pf].marcaj or v      # numai pentru valoarea pozițiilor până vine primul ticker
        for pf, v in (g.get("acoperire") or {}).items():
            if pf in self.piete:
                self.piete[pf].ms_total, self.piete[pf].ms_fara_date = v
        self.reluat = False
        for c in self.case:
            d = self.reg.ia("casa_" + c.id)
            if d:
                self.reluat = True
                c.reia(d, t, marcaje)
        for u in self.umbre:
            self._reia_umbra(u, marcaje)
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

    def _reia_umbra(self, u, marcaje=None):
        d = self.reg.ia("umbra_" + u.nume)
        if not d:
            return
        u.nr, u.respinse, u.pornit_la = d["nr"], d.get("respinse", 0), d.get("pornit_la")
        for pf, poz, t_poz, date in self.reg.c.execute("SELECT piata, poz, t_poz, date FROM stoc WHERE cont=?", (u.nume,)):
            u.pune_stoc(pf, poz, t_poz, json.loads(date), (marcaje or {}).get(pf))

    def porneste(self, url_k=fx.KRAKEN_WS, url_b=fx.BINANCE_WS, incalzire=True):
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

    # ---------- umbrele ----------
    def _la_umplere_umbra(self, u, pf, sens, pret, cant, t, fel, inchide, com, poz_dupa):
        self.reg.adauga("umpleri_umbre", u.nume, u.nr, pf, int(t), sens, fel, int(bool(inchide)), pret, cant, self.piete[pf].marcaj)

    # ---------- ce spune fluxul ----------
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
            k.bursa.tranzactie(pf, t, cumparare, P, q)
        parte = JOS if cumparare else SUS
        for b in self.umbre_pf[pf]:
            b.tranzactie(t, parte, P, q)
        for k in self.case:
            k.spune(t, pf, "tranzactie")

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

    def marimi(self, p, t):
        """S-au schimbat mărimile pieței sau pragurile ei de siguranță: motoarele află; sub 5 pb spread obișnuit sau ieșită din comun, numai închideri."""
        pf = p.simbol
        bun = p.S >= S_MINIM and p.afara is None
        (self.inchise.discard if bun else self.inchise.add)(pf)
        for k in self.case:
            j = k.jucatori["plasa"]
            (j.motor.inchise.discard if bun and pf not in k.piete_oprite else j.motor.inchise.add)(pf)
            k.pazeste(j, j.marimi_noi, t, pf)
        e = dict(fel="marime", piata=pf, t=t, S=p.S, sigma=p.sigma, baza=p.baza if p.baza is not None else 0.0)
        for u in self.umbre:
            u.motor.la_eveniment(e)

    def reper_schimbat(self, p):
        for k in self.case:
            k.jucatori["plasa"].reper_schimbat(p.simbol)
        for u in self.umbre:
            x = u.motor.P[p.simbol]
            x.bin, x.ist = None, []

    def pas_schimbat(self, p, t):
        """Bursa a schimbat treapta de preț: ordinele erau în pașii vechi, deci se scot."""
        pf = p.simbol
        self.eveniment(t, "pas", f"{pf}: pas {p.pas:g}, treaptă de cantitate {p.lot:g}")
        for k in self.case:
            k.bursa.uita(pf=pf)
            k.bursa.consum.pop(pf, None)
            k.jucatori["plasa"].pas_nou(pf)
        for u in self.umbre:
            u.bursa[pf].uita_ordinele()
            u.motor.P[pf].pas = u.bursa[pf].pas = p.pas
            u.bursa[pf].lot = p.lot

    # ---------- timpul ----------
    def secunda(self, t):
        self.lat.ms = int(self.lat.baza + max(0.0, self.flux.lag_k - 100.0))
        for u in self.umbre:
            u.aloca()
        for k in self.case:
            k.secunda(t)
        if t - self.t_comenzi >= 5000:
            self.t_comenzi = t
            self._citeste_comenzi(t)
        if t - self.t_scris >= 5000:
            self.t_scris = t
            self.scrie(t)

    def minut(self, t):
        zi = zi_text(t)
        if self.zi is None:
            self.zi, self.pornit_la = zi, self.pornit_la or t
        if zi != self.zi:
            self._zi_noua(t, zi)
        elif self.alegere_zi != zi:
            self._alege(t, zi)
        for u in self.umbre:
            u.minut(t)
        self._cine_conduce(t)
        for k in self.case:
            k.minut(t)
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
        """Bătrânul, până când există creiere vii și un campion."""
        nou = {"creier": None, "nume": "Bătrânul"}
        if self.conduce.get("creier") != nou["creier"] or not self.conduce.get("de_la"):
            self.conduce = {**nou, "de_la": t // 1000}
            self.eveniment(t, "conduce", f"plasa mare e condusă de {nou['nume']}")
        k_jos, k_sus, ordinea, q_jos, q_sus = self.alegere
        fav = [pf for pf in self.casa.piete_favorite if pf in self.piete]
        self.casa.jucatori["plasa"].condu(k_jos, k_sus, {p: [pf for pf in fav if pf in L] + [pf for pf in L if pf not in fav] for p, L in ordinea.items()}, q_jos, q_sus)
        if self.prudent:
            self.prudent.jucatori["plasa"].condu(*self.alegere)

    # ---------- ziua ----------
    def _zi_noua(self, t, zi):
        """00:00 UTC: se încheie ziua conturilor și a umbrelor, volumul mediu se aduce la zi, apoi Bătrânul alege din nou."""
        A = self.reg.adauga
        for k in self.case:
            c = k.cont
            c.evalueaza()
            net, v0 = (c.valoare - c.intrat) - (c.zi0["valoare"] - c.zi0["intrat"]), c.zi0["valoare"] or c.capital
            A("zile", self.zi, k.id, "*", net, 100 * net / v0, c.nr_tranz - c.zi0["tranzactii"], c.rulaj_tot - c.zi0["rulaj"], c.valoare)
            for j, (n0, n) in c.pe_zi.items():
                A("zile", self.zi, k.id, j, c.net_total(j) - n0, 100 * (c.net_total(j) - n0) / v0, n, None, None)
            c.incepe_ziua()
            k.murdar = True
        for u in self.umbre:
            for r in u.incheie_ziua(t):
                A("zile_umbre", self.zi, u.nume, *r)
        for pf, p in self.piete.items():
            A("acoperire", self.zi, pf, p.ms_total, p.ms_fara_date, p.S, p.sigma, p.adv)
            if p.vol24:
                p.adv = (13 * p.adv + p.vol24) / 14 if p.adv else p.vol24
                self.cota[pf] = COTA_VOLUM * p.adv
            p.ms_total = p.ms_fara_date = 0
        self.eveniment(t, "zi", f"s-a încheiat ziua {self.zi}")
        self.zi = zi
        self.scrie(t, {"adv": {pf: round(p.adv, 1) for pf, p in self.piete.items()}})      # întâi pe disc: alegerea citește zilele din registru, iar o oprire acum nu mai încheie ziua a doua oară
        self.reg.curata(t // 1000)
        self._alege(t, zi)

    def zile_brate(self, zi) -> dict:
        """{piață: {k: (câștig pe zile la 100 USD pe ordin, umpleri pe zile)}}: ultimele 14 zile dinaintea lui `zi`, din studiu și din zilele vii cu destule date."""
        bune = {(z, pf) for z, pf, tot, fara in self.reg.c.execute("SELECT zi, piata, ms_total, ms_fara_date FROM acoperire WHERE zi<?", (zi,)) if tot and tot - fara >= ACOPERIRE_ZI * ZI}
        vii: dict = {}
        for z, cont, pf, net, n in self.reg.c.execute("SELECT zi, cont, piata, net, umpleri FROM zile_umbre WHERE zi<? AND cont IN ('k1','k2','k3.5')", (zi,)):
            vii.setdefault((pf, cont), {})[z] = (net * 100.0 / Q_BRAT, n)
        o = {}
        for pf in self.piete:
            u, o[pf] = (self.sam["piete"].get(pf) or {}).get("umbra") or {}, {}
            zv = {z for z, q in bune if q == pf}
            for k in K_BATRAN:
                x = u.get("%g" % k)
                d = {z: (a, b) for z, a, b in zip(self.sam["zile"], x["net"], x["umpleri"])} if x else {}
                for z in zv:
                    d[z] = vii.get((pf, f"k{k:g}"), {}).get(z, (0.0, 0))
                z14 = sorted(z for z in d if z < zi)[-14:]
                o[pf][k] = ([d[z][0] for z in z14], [d[z][1] for z in z14])
        return o

    def _alege(self, t, zi):
        """Bătrânul: pe fiecare piață lățimea cu cel mai bun scor pe 14 zile, numai unde scorul e pe plus; cel mult 30 de piețe, cele cu scorul cel mai mare, care își iau și locul în ordinea asta."""
        self.alegere_zi = zi
        gata = self.reg.c.execute("SELECT piata, k FROM alegeri WHERE zi=? AND activ=1 ORDER BY loc", (zi,)).fetchall()
        if not gata:
            L = sorted(((s, pf, k) for pf, (k, s) in alege_batranul(self.zile_brate(zi)).items()), key=lambda x: (-x[0], x[1]))
            bune = [x for x in L if not self.piete[x[1]].afara][:ACTIVE_MAX]
            gata = [(pf, k) for _s, pf, k in bune]
            activ = {pf for pf, _k in gata}
            for i, (s, pf, k) in enumerate(L):
                self.reg.adauga("alegeri", zi, pf, k, round(s, 4), i + 1, int(pf in activ))
            self.eveniment(t, "alegere", f"Bătrânul: {len(gata)} piețe pentru {zi}")
        k = {pf: k for pf, k in gata if pf in self.piete}
        self.alegere = ({pf: k.get(pf) for pf in self.piete}, {pf: k.get(pf) for pf in self.piete}, {JOS: list(k), SUS: list(k)}, {}, {})
        self.batran.condu(*self.alegere)

    # ---------- comenzile ----------
    def _citeste_comenzi(self, t):
        f = self.date / "dirijor" / "comenzi.json"
        try:
            m = f.stat().st_mtime_ns
            if m == self._cmd_mtime:
                return
            d = json.loads(f.read_text(encoding="utf-8")).get("curajos") or {}
        except (OSError, ValueError, AttributeError):
            return                                           # lipsește sau e pe jumătate scris: rămân cele știute
        self._cmd_mtime = m
        c = dict(self.comenzi)
        if isinstance(d.get("pornit"), bool):
            c["pornit"] = d["pornit"]
        if isinstance(d.get("indrazneala"), (int, float)) and 1 <= d["indrazneala"] <= 5:
            c["indrazneala"] = int(d["indrazneala"])
        for k in ("piete_oprite", "piete_favorite"):
            if isinstance(d.get(k), list):
                c[k] = [str(x) for x in d[k]][:200]
        if isinstance(d.get("campion"), str):
            c["campion"] = d["campion"]
        v = d.get("viata_noua")
        if isinstance(v, (int, float)):
            if int(v) > int(c["viata_noua"]) and not self.casa.preturi_proaspete(t):
                self._cmd_mtime = None                       # după o repornire: întâi prețuri noi, apoi închiderea; se încearcă din nou peste 5 secunde
                return
            cerut = int(v) > int(c["viata_noua"]) and "viata_noua" in (self.reg.ia("general", {}) or {}).get("comenzi", {})      # la prima pornire numărătorul de acum e punctul de plecare
            c["viata_noua"] = int(v)
            if cerut:
                self.eveniment(t, "comanda", "viață nouă")
                self.casa.sfarsit(t, "cerut")
        if c != self.comenzi:
            dif = {k: c[k] for k in c if c[k] != self.comenzi[k]}
            self.eveniment(t, "comanda", json.dumps(dif, ensure_ascii=False))
            self.comenzi = c
            self._aplica_comenzi(t)
            self._cine_conduce(t)

    def _aplica_comenzi(self, t):
        c, k = self.comenzi, self.casa
        k.deschide, k.indrazneala = c["pornit"], c["indrazneala"]
        k.cont.general = c["indrazneala"] >= 5               # numai treapta 5 folosește tabelul general de marjă al bursei; în Europa nu se poate așa
        k.piete_oprite, k.piete_favorite = frozenset(c["piete_oprite"]), tuple(c["piete_favorite"])
        j = k.jucatori["plasa"]
        j.pornit = c["pornit"]
        j.pune_marimea(self.marimi_plasa[c["indrazneala"]])
        for pf in self.piete:
            (j.motor.inchise.add if pf in k.piete_oprite or pf in self.inchise else j.motor.inchise.discard)(pf)

    # ---------- scriere ----------
    def _fisier(self, nume, d):
        try:
            scrie_fisier(self.dosar / nume, json.dumps(d, ensure_ascii=False, separators=(",", ":")))
        except OSError as e:
            self.eroare("fișier", e)

    def scrie(self, t, extra=None):
        S = {"general": {"zi": self.zi, "pornit_la": self.pornit_la, "viu_la": t, "comenzi": self.comenzi, "conduce": self.conduce, "curba": self.curba, "curba_pas": self.curba_pas,
                         "marcaje": {pf: p.marcaj for pf, p in self.piete.items() if p.marcaj}, "acoperire": {pf: [p.ms_total, p.ms_fara_date] for pf, p in self.piete.items()},
                         "piete_cu_pozitii": sorted({pf for k in self.case for (_j, pf), x in k.cont.poz.items() if x.cant})}, **(extra or {})}
        for k in self.case:
            if k.murdar:
                S["casa_" + k.id] = k.stare()
                k.murdar = False
        stoc = []
        for u in self.umbre:
            r = u.randuri_murdare()
            if r:
                stoc += r
                S["umbra_" + u.nume] = {"nr": u.nr, "respinse": u.respinse, "pornit_la": u.pornit_la}
        self.reg.scrie(S, stoc)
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

    # ---------- bucla ----------
    def ruleaza(self, oprire=None, durata_s=None):
        self.flux.ruleaza(oprire, durata_s)

    def inchide(self):
        t = self.ceas.ms()
        self.flux.opreste()
        self.eveniment(t, "stop", "oprire ordonată")
        for k in self.case:
            k.murdar = True
        self.scrie(t)
        self.reg.inchide()
