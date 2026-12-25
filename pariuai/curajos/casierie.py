"""Casieria: casierul (`casier.py`) legat de contul viu. Un cuvânt din `casier.json`, citit la pornire, îi spune rolul:
  * „umbra”: contul își împarte banii ca până acum. Casierul face socoteala lui la fiecare minut, din aceleași cereri, o scrie, ține ziua fiecărui motor și își reface părerile la 00:00 UTC, ca zilele
    vii să se numere de pe acum. Nu mișcă niciun ordin;
  * „conduce”: împarte el. La trecere pornește de la cât avea fiecare motor în ultima clipă: în jos coboară pe loc, în sus urcă cu cel mult 1/30 din cerere pe zi.
Martorul: din aceleași rezultate ale motoarelor, ce ar fi adus împărțirea lui, cea de până acum și cea fixă. E o socoteală, nu un fapt: presupune că un motor aduce la fel pe fiecare dolar, oricât primește.

Contul nu atârnă de el. După cinci erori într-o zi, sau după cinci minute la rând în care socoteala a mers prea încet, casierul stă până a doua zi; o rafală răzleață a calculatorului nu e vina lui. În umbră
nu se vede nimic; la conducere rămân ultimele lui părți, niciodată peste împărțirea de până acum.

Înapoi, singur: dacă la conducere stă oprit două zile la rând, sau dacă două zile la rând plasa mare nu are ziua scrisă (deci el nu mai vede ce aduce), trece în umbră pe loc. Acolo rămâne și după reporniri, până
la o hotărâre nouă: alt „hotarat” în `casier.json`. Pe bani nu se întoarce niciodată: două săptămâni proaste nu spun care împărțire e mai bună. La orice întoarcere în umbră împărțirea de până acum revine fără
salt: în jos pe loc, în sus cel mult 1/30 din cerere pe zi."""
from __future__ import annotations

import json
import math
import statistics
import time
from pathlib import Path

from . import casier, convingere
from .plasa_mare import cate, cererea, marimi, mii

FISIER = Path(__file__).with_name("casier.json")
ZI_MS, MIN_MS, MINUTE_ZI = 86400000, 60000, 1440
GRESELI_ZI, LENT_S = 5, 0.1                                  # timp de procesor pe minut; de obicei ia sub o miime de secundă
procesor = time.thread_time                                  # ceasul lui de lucru; probele îi pun unul al lor, ca să nu atârne de calculatorul pe care rulează
ZILE_TINUTE, ZILE_MARTOR = 400, 60
ZILE_DEFECT = 2                                              # la conducere: atâtea zile la rând oprit, sau atâtea fără ziua plasei scrisă, și se dă singur înapoi
FEL = {"plasa": "plasa", "noi": "plasa"}                     # două plase cad în aceeași zi
DATIV = {"plasa": "plasei mari", "directia": "direcției", "noi": "contractelor noi"}


def regula(cale=None) -> dict:
    """{"stare", "treapta", "hotarat"}. Un fișier lipsă, stricat sau cu alt cuvânt înseamnă „umbra”: casierul nu ajunge la conducere din greșeală. O treaptă care nu se înțelege e 3.
    „hotarat”: data hotărârii, orice text; alt text înseamnă o hotărâre nouă, după ce casierul s-a dat singur înapoi."""
    o = {"stare": "umbra", "treapta": 3, "hotarat": None}
    try:
        d = json.loads(Path(cale or FISIER).read_text(encoding="utf-8-sig"))
        o["stare"] = "conduce" if d.get("stare") == "conduce" else "umbra"
        o["hotarat"] = str(d["hotarat"])[:40] if d.get("hotarat") is not None else None
        o["treapta"] = min(max(int(d["treapta"]), 1), 5)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        pass
    return o


def ziua_de(t_ms) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(t_ms // 1000))


def _bani(x: float) -> str:
    """12,4 -> „+12 USD”; −0,3 -> „−0,30 USD”."""
    x = round(x, 0 if abs(x) >= 10 else 2) or 0.0
    return f"{'+' if x > 0 else '−' if x < 0 else ''}{mii(x) if abs(x) >= 10 else f'{abs(x):.2f}'.replace('.', ',')} USD"


def _rotund(x: float) -> float:
    """O sumă de spus omului: 13.565 -> 13.600, 2.932 -> 2.900, 640 -> 640."""
    return round(x, -2) if x >= 1000 else round(x, -1)


class Casieria:
    def __init__(self, casa, creier=lambda: None, R=None):
        """casa: contul pe care îl urmărește sau îl conduce. creier: fn() -> id-ul creierului care conduce plasa mare, None = Bătrânul (din umbra lui se știe cât aduce plasa la mărimea întreagă)."""
        R = R or regula()
        self.casa, self.creier, self.conduce, self.treapta = casa, creier, R["stare"] == "conduce", R["treapta"]
        self.hotarare = [R["stare"], R["treapta"], R.get("hotarat")]      # ce spunea fișierul la pornire
        self.cereri: dict = {}                               # jucător -> ultima lui cerere
        self.parti: dict = {}                                # ce ar da (sau dă) casierul în minutul acesta
        self.azi: dict = {}                                  # ce dă împărțirea de până acum
        self.real: dict = {}                                 # jucător -> partea după care a mers contul ultima dată, oricine a hotărât-o
        self.cerut: dict = {}                                # jucător -> cât a cerut ultima dată, în USD
        self.zile: dict = {}                                 # jucător -> rândurile zilelor încheiate (`casier.ziua`)
        self.pareri: dict = {}
        self.ieri = None                                     # jucător -> {"parte", ...} la sfârșitul zilei trecute: de aici urcă
        self.zi, self.viata, self.ora_rea = None, None, 0.0
        self.condus = None                                   # creierul care conducea plasa mare la începutul zilei: după umbra lui se judecă ziua, nu după a celui ales între timp fiindcă i-a mers bine
        self.inceput = None                                  # valoarea contului și câștigul fiecărui motor de până atunci, la începutul zilei lui (00:00 UTC; ziua contului de pe ecran e a României)
        self._stare_buna = None
        self.medii: dict = {}                                # azi, pe jucători: [suma USD de la casier, suma USD de la împărțirea de până acum, suma părții adevărate, minute]
        self.martor = {"zile": 0, "casier": 0.0, "pana_acum": 0.0, "fix": 0.0, "motoare": {}}
        self.pe_zile: list = []                              # [ziua, casier, până acum]
        self.greseli, self.lente = 0, 0                      # erori azi; minute lente la rând
        self.oprit, self.de_ce = None, ""                    # ziua în care s-a oprit și de ce
        self.zi_lucru, self.ultima_oprire, self.sir = None, None, 0      # ziua de acum, ultima zi cu oprire, câte zile cu oprire la rând
        self.fara_zi = 0                                     # câte zile încheiate la rând fără rândul plasei
        self.intors = None                                   # {"zi", "de_ce", "hotarare"}: s-a dat singur înapoi în umbră
        self.inapoi = None                                   # jucător -> partea de la care urcă azi împărțirea de până acum, cât timp revine după el

    # ---------- la fiecare minut ----------
    def minut(self, cereri: list, azi: dict) -> dict:
        """O cheamă `Casa.imparte`, cu cererile jucătorilor și cu împărțirea de până acum. Întoarce împărțirea după care merge contul."""
        t0, bun = procesor(), False
        zi = ziua_de(self.casa.ceas_ms())
        if zi != self.zi_lucru:
            self._zi_noua(zi)
        try:
            if self.oprit is None:
                self._minut(cereri, azi)
                bun, dt = True, procesor() - t0
                self.lente = self.lente + 1 if dt > LENT_S else 0
                if self.lente >= GRESELI_ZI:
                    self.casa.eroare("casierul", f"socoteala a luat {1000 * dt:.0f} ms, a cincea oară la rând")
                    self._sta("socoteala lui a mers prea încet, de cinci ori la rând")
        except Exception as e:  # noqa: BLE001 — contul merge mai departe
            self._greseala(e)
        P = self._treptat(azi) if not self.conduce else self.parti if bun else self._fara_el(cereri, azi)
        self.real.update({j: x["parte"] for j, x in P.items()})
        self.cerut.update({c["jucator"]: max(float(c["brut_usd"]), 0.0) for c in cereri})
        return {**self._absenti(P), **P} if self.conduce or self.inapoi else P

    def _zi_noua(self, zi):
        """Ziua lui de lucru, ținută separat de socoteală: trebuie să meargă și când socoteala e stricată."""
        if self.ultima_oprire != self.zi_lucru:              # ziua dinainte a trecut fără oprire
            self.sir = 0
        self.zi_lucru, self.oprit, self.greseli, self.lente = zi, None, 0, 0
        if self.inapoi:
            self.inapoi = {**self.inapoi, **self.real}       # urcă mai departe de unde a rămas

    def _greseala(self, e):
        self.greseli += 1
        self.casa.eroare("casierul", e)
        if self.greseli >= GRESELI_ZI and self.oprit is None:
            self._sta("a greșit de cinci ori azi")

    def _sta(self, de_ce: str):
        """Până mâine nu mai socotește nimic; contul merge mai departe."""
        self.oprit, self.de_ce = ziua_de(self.casa.ceas_ms()), de_ce
        if self.zi not in (None, self.oprit):                # ziua de ieri nu se poate încheia: rămâne nesocotită, ca mâine să nu se împiedice tot de ea
            self.zi, self.cereri, self.medii, self.ora_rea, self.inceput = self.oprit, {}, {}, 0.0, None
        self.casa.reg.eveniment(self.casa.ceas_ms(), "casier", f"stă până mâine: {de_ce}")
        if self.ultima_oprire != self.oprit:                 # oprit din nou în aceeași zi, după o repornire: tot o zi
            self.ultima_oprire, self.sir = self.oprit, self.sir + 1
        if self.conduce and self.sir >= ZILE_DEFECT:
            self._intoarce("a stat oprit două zile la rând")

    def _intoarce(self, de_ce: str):
        """Se dă singur înapoi în umbră, pe loc, și acolo rămâne până la o hotărâre nouă, orice ar scrie încă în fișier."""
        zi = ziua_de(self.casa.ceas_ms())
        self.conduce, self.intors, self.inapoi = False, {"zi": zi, "de_ce": de_ce, "hotarare": self.hotarare}, dict(self.real)
        self.casa.reg.eveniment(self.casa.ceas_ms(), "casier", f"s-a întors singur în umbră: {de_ce}")

    def _limita(self, j: str, parte: float) -> float:
        """Cât are voie motorul azi din partea pe care i-o dă împărțirea de până acum, cât timp ea revine după casier."""
        de_la = (self.inapoi or {}).get(j)
        return parte if de_la is None else min(parte, de_la + 1 / casier.URCUS)

    def _treptat(self, azi: dict) -> dict:
        """În umbră merge împărțirea de până acum, neatinsă. După ce a condus casierul, ea revine fără salt. Nu folosește nimic din socoteala lui: s-a întors poate tocmai fiindcă aceea e stricată."""
        if not self.inapoi:
            return azi
        P = {}
        for j, x in azi.items():
            p = self._limita(j, x["parte"])
            P[j] = x if p >= x["parte"] else {**x, "parte": p, "brut_usd": x["brut_usd"] * p / x["parte"]}
        if all(j in azi and P[j] is azi[j] for j in self.inapoi if j in self.casa.jucatori):
            self.inapoi = None                               # fiecare are din nou tot ce îi dă ea
        return P

    def _fara_el(self, cereri, azi) -> dict:
        """La conducere, dar fără socoteala minutului acesta: fiecare rămâne la ultima lui parte, cel mult cât i-ar da împărțirea de până acum. Niciun salt în sus."""
        o = {}
        for c in cereri:
            j, x = c["jucator"], azi.get(c["jucator"])
            if x:
                v = (self.parti.get(j) or {}).get("parte", self.real.get(j, x["parte"]))
                p = min(x["parte"], v)
                o[j] = {**x, "parte": p, "brut_usd": p * max(float(c["brut_usd"]), 0.0)}
        return o

    def _absenti(self, P) -> dict:
        """Cât conduce casierul (și cât revine împărțirea de până acum), cine n-a cerut nimic în minutul acesta rămâne la ultima lui parte. După o pornire direcția își face întâi socoteala și abia apoi cere;
        fără un loc știut, ar cumpăra cât vrea singură."""
        return {j: {"parte": self.real[j], "brut_usd": self.real[j] * b} for j, b in self.cerut.items() if j not in P and j in self.real}

    def _treapta(self, treapta_contului) -> int:
        return min(max(self.treapta + int(treapta_contului) - 3, 1), 5)

    @staticmethod
    def _cererea(c: dict) -> dict:
        """Cererea unui jucător, cum o citește casierul: felul lui și câștigul cinstit din studiu, când cel din cerere a fost deja corectat cu zilele vii (altfel ele s-ar socoti de două ori)."""
        return {**c, "fel": c.get("fel") or FEL.get(c["jucator"], c["jucator"]), "castig_zi_usd": c.get("castig_studiu_usd", c["castig_zi_usd"])}

    def _minut(self, cereri, azi):
        k, t = self.casa, int(self.casa.ceas_ms())
        zi, C = ziua_de(t), [self._cererea(c) for c in cereri]
        if self.zi not in (None, zi):
            self._incheie(zi)                                # gazda a încheiat ziua înaintea noastră: rândurile ei sunt deja în registru
        if self.zi is None or self.condus is None:
            self.zi, self.condus = zi, self._umbra_plasei()
        if self.inceput is None:
            self.inceput = {"valoare": k.cont.valoare, "nete": {}}
        for c in C:
            self.inceput["nete"].setdefault(c["jucator"], k.cont.net_total(c["jucator"]))
        self.cereri.update({c["jucator"]: c for c in C})
        if self.viata not in (None, k.cont.viata):
            self.ieri = None                                 # viață nouă: mărimea hotărâtă de păreri, fără urcuș
        self.viata = k.cont.viata
        if self.conduce and self.ieri is None:
            self.ieri = {j: {"parte": x["parte"]} for j, x in azi.items()}      # cel mult cu o treaptă de urcuș peste împărțirea de până acum
        n = min(t // MIN_MS % 1440 + 1, 61)                  # numai prețurile zilei de azi: o cădere de la 23:30 e a zilei de ieri
        self.ora_rea = min(self.ora_rea, casier.caderea_orei({pf: list(p.ora_pret)[-n:] for pf, p in k.piete.items() if p.clasa == "monede"}))
        P = casier.imparte(k.cont.valoare, C, self._treapta(k.indrazneala), self.pareri, self.ieri, k.indrazneala)
        if not all(math.isfinite(x["brut_usd"]) for x in P.values()):
            raise ArithmeticError("împărțirea a ieșit fără număr")
        self.parti, self.azi = P, azi
        for j, x in self.parti.items():
            m, a = self.medii.setdefault(j, [0.0, 0.0, 0.0, 0]), azi.get(j) or {"parte": 0.0, "brut_usd": 0.0}
            for i, v in enumerate((x["brut_usd"], a["brut_usd"], x["parte"] if self.conduce else self._limita(j, a["parte"]), 1)):
                m[i] += v
        k.reg.adauga("casier_minute", t // MIN_MS * 60, k.id, json.dumps({j: [round(x["parte"], 4), round(x["brut_usd"]), round((azi.get(j) or {}).get("brut_usd", 0.0))] for j, x in self.parti.items()}))

    # ---------- 00:00 UTC ----------
    def _umbra_plasei(self) -> str:
        id_ = self.creier()
        return f"c:{id_}" if id_ else "batranul"

    def _incheie(self, zi_noua):
        """Ziua încheiată intră la dosarul fiecărui motor. Plasa se judecă după umbra celui care o conducea dimineața, mereu la mărimea treptei 3; ceilalți, după ce au adus în cont, la partea pe care au avut-o
        și numai din minutele în care au cerut loc.
        Întâi se socotește tot și abia la urmă se schimbă ceva: o eroare la mijloc nu lasă o zi pe jumătate, iar încercarea următoare nu o numără de două ori."""
        k, ieri, q, I = self.casa, self.zi, self.casa.reg.c.execute, self.inceput or {"valoare": 0.0, "nete": {}}
        nete = {j: k.cont.net_total(j) for j in self.cereri}
        umbre = dict(q("SELECT cont, SUM(net) FROM zile_umbre WHERE zi=? AND cont IN (?, 'batranul') GROUP BY cont", (ieri, self.condus or "batranul")).fetchall())
        A = [(a - b) / ZI_MS for a, b in q("SELECT ms_total, ms_fara_date FROM acoperire WHERE zi=?", (ieri,)) if a is not None]
        acoperire, cadere, v, R = statistics.median(A) if A else 0.0, casier.prabusire(self.ora_rea), I["valoare"] or k.cont.capital, {}
        for j, c in self.cereri.items():
            m = self.medii.get(j) or [0.0, 0.0, 0.0, 0]
            if j == "plasa":
                net = umbre.get(self.condus, umbre.get("batranul"))
                r = casier.ziua(ieri, net, self._cererea(cererea(marimi()[3])), v, 1.0, cadere, True, acoperire) if net is not None else None
            else:
                r = casier.ziua(ieri, nete[j] - I["nete"][j], c, v, m[2] / m[3], cadere, False, min(acoperire, m[3] / MINUTE_ZI)) if m[3] else None
            if r and all(math.isfinite(x) for x in r.values() if isinstance(x, float)):
                R[j] = r
        zile = {**self.zile, **{j: ([x for x in self.zile.get(j) or [] if x["zi"] != ieri] + [r])[-ZILE_TINUTE:] for j, r in R.items()}}
        pareri = {j: casier.parere(L) for j, L in zile.items()}
        martor, pe_zile = self._martor(ieri, R, casier.imparte(v, list(self.cereri.values()), self._treapta(k.indrazneala), None, None, k.indrazneala)) if R else (self.martor, self.pe_zile)
        trecut = {**(self.ieri or {}), **{j: {q_: x[q_] for q_ in ("parte", "castig", "abatere", "prabusire")} for j, x in self.parti.items()}}      # cine n-a cerut nimic chiar în ultimul minut nu o ia de la zero
        randuri, condus = [(ieri, k.id, j, json.dumps(r, ensure_ascii=False)) for j, r in R.items()], self._umbra_plasei()
        for r in randuri:
            k.reg.adauga("zile_motoare", *r)
        self.zile, self.pareri, self.martor, self.pe_zile, self.ieri = zile, pareri, martor, pe_zile, trecut
        a_mers = (self.medii.get("plasa") or [0.0, 0.0, 0.0, 0])[3] >= 0.1 * MINUTE_ZI      # cu programul închis aproape toată ziua, lipsa rândului nu e un defect
        self.fara_zi = 0 if "plasa" in R else self.fara_zi + a_mers
        self.zi, self.condus, self.medii, self.ora_rea, self.greseli, self.inceput = zi_noua, condus, {}, 0.0, 0, {"valoare": k.cont.valoare, "nete": nete}
        if self.conduce and self.fara_zi >= ZILE_DEFECT:
            self._intoarce("plasa mare n-a avut ziua scrisă două zile la rând")

    def _martor(self, ieri, R, fix) -> tuple:
        """(martorul cu ziua asta, zilele lui): câștigul fiecărui motor pe dolar, ori cât i-a dat în medie fiecare împărțire."""
        M, zi = {**self.martor, "motoare": {j: list(x) for j, x in self.martor["motoare"].items()}}, [0.0, 0.0]
        for j, r in R.items():
            m, pe_usd = self.medii.get(j) or [0.0, 0.0, 0.0, 0], r["net"] / r["brut"] if r["brut"] else 0.0
            a, b = (pe_usd * m[i] / m[3] if m[3] else 0.0 for i in (0, 1))
            x = M["motoare"].setdefault(j, [0.0, 0.0, 0])
            x[0], x[1], x[2] = round(x[0] + a, 4), round(x[1] + b, 4), x[2] + 1
            zi[0], zi[1], M["fix"] = zi[0] + a, zi[1] + b, round(M["fix"] + pe_usd * fix[j]["brut_usd"], 4)
        M["zile"], M["casier"], M["pana_acum"] = M["zile"] + 1, round(M["casier"] + zi[0], 4), round(M["pana_acum"] + zi[1], 4)
        return M, (self.pe_zile + [[ieri, round(zi[0], 2), round(zi[1], 2)]])[-ZILE_MARTOR:]

    # ---------- ecran ----------
    def partile(self, valoare: float, cereri: list, treapta: int) -> dict:
        """Împărțirea unor cereri la altă treaptă, pentru ecranul treptelor: a casierului, dacă el conduce și socoteala lui merge, altfel cea de până acum."""
        if self.conduce and self.oprit is None:
            try:
                C = []
                for c in map(self._cererea, cereri):
                    s = self.cereri.get(c["jucator"]) or {}  # ce știe casierul în plus despre motor, adus la mărimea cerută acum
                    f = c["brut_usd"] / s["brut_usd"] if s.get("brut_usd") else 1.0
                    C.append({**c, **{q: f * s[q] for q in ("abatere_zi_usd", "caderi_zi_usd") if s.get(q) is not None}, "nesiguranta": s.get("nesiguranta", casier.NESIGURANTA)})
                return casier.imparte(valoare, C, self._treapta(treapta), self.pareri, None, treapta)
            except Exception as e:  # noqa: BLE001 — pagina contului se scrie și fără el
                self.casa.eroare("treptele casierului", e)
        return convingere.imparte(valoare, cereri, treapta)

    def _motiv(self, j: str, x: dict, a: float) -> str:
        """De ce i-ar da altceva decât are azi."""
        c, p = self.cereri[j], self.pareri.get(j) or casier.parere([])
        castig, cost = p["castig"] * c["castig_zi_usd"], p["prabusire"] * casier._cadere(c) / casier.O_PRABUSIRE_LA
        fapte = casier._fapte(self.zile.get(j) or [])
        if x["brut_usd"] < a:
            if p["zile"] and p["castig"] < 0.75:
                return f"zilele vii arată mai puțin decât studiul ({fapte})"
            if cost > 0.4 * max(castig, 0.0):
                return f"căderile i-ar lua circa {casier._nr(cost, 1)} USD din cei {casier._nr(castig, 1)} pe care îi așteptăm pe zi" + ("" if c.get("caderi_masurate", True) else ", iar costul lor nu e încă măsurat")
            return "urcă treptat" if x["stare"] in ("urca", "nou") else "pune cât e dovedit, nu cât încape în cont"
        return f"zilele vii arată mai mult decât studiul ({fapte})" if p["zile"] and p["castig"] > 1.2 else "mărimea potrivită e mai mare"

    def propozitia(self, j: str) -> str:
        """„Casierul i-ar da plasei mari 3.000 USD; azi are 12.800: …”. La conducere: ce s-a schimbat de ieri și de ce; în prima lui zi, ce s-a schimbat fiindcă a venit el."""
        x, ieri = self.parti[j], (self.ieri or {}).get(j)
        nume = self.casa.jucatori[j].nume if j in self.casa.jucatori else j
        if self.conduce and (ieri is None or "castig" in ieri):
            return casier.propozitie(nume, x, ieri, self.zile.get(j) or [], self.pareri.get(j), self.cereri.get(j))
        cui, da = DATIV.get(j, f"motorului {nume}"), x["brut_usd"]
        a = ieri["parte"] * self.cereri[j]["brut_usd"] if self.conduce else self.casa.loc.get(j, (self.azi.get(j) or {}).get("brut_usd", 0.0))
        la_fel, nimic = abs(da - a) <= max(0.05 * a, 50), da < 50
        cat = f"cam cât {'avea' if self.conduce else 'are azi'}, {mii(_rotund(da))} USD" if la_fel else "nimic acum" if nimic else f"{mii(_rotund(da))} USD"
        o = f"De azi împarte casierul și {'nu ' if nimic and not la_fel else ''}îi dă {cui} {cat}" if self.conduce else f"Casierul {'nu ' if nimic and not la_fel else ''}i-ar da {cui} {cat}"
        if la_fel:
            return o + "."
        usd = " USD" if nimic else ""
        return o + (f", față de {mii(_rotund(a))}{usd} cât avea" if self.conduce else f"; azi are {mii(_rotund(a))}{usd}") + f": {self._motiv(j, x, a)}."

    def textul_martorului(self, j: str | None = None) -> str:
        """Ce ar fi adus împărțirea casierului, din aceleași rezultate; pentru un motor sau pentru tot contul."""
        M = self.martor
        x = M["motoare"].get(j) or [0.0, 0.0, 0] if j else [M["casier"], M["pana_acum"], M["zile"]]
        if not x[2]:
            return "Prima zi se socotește după miezul nopții." if not j else ""
        zile, cealalta = "într-o zi" if x[2] == 1 else f"în {cate(x[2], 'o zi', 'zile')}", "cea de până acum" if self.conduce else "cea de azi"
        return f"Socoteală, nu fapt: din aceleași rezultate, cu împărțirea lui {'ar fi adus' if j else 'contul ar fi câștigat'} {_bani(x[0])} {zile}, față de {_bani(x[1])} cu {cealalta}."

    def _text_intors(self) -> str:
        _a, l, z = self.intors["zi"].split("-")
        return f"Casierul s-a întors singur în umbră pe {int(z)}.{l}: {self.intors['de_ce']}. Banii se împart ca înainte de el{', iar sumele urcă treptat' if self.inapoi else ''}. Conduce din nou numai la o hotărâre nouă."

    def ecran(self, jucatori: list) -> dict | None:
        """Pune la textul fiecărui jucător propoziția lui și martorul; întoarce ce se scrie despre casier în stare.json. Fără el pagina arată exact ca înainte."""
        try:
            L, T = [], {}
            for r in jucatori:
                j = r["id"]
                if j in self.parti and self.oprit is None:
                    x, p = self.parti[j], self.propozitia(j)
                    T[j] = " ".join(z for z in (r.get("text") or "", p, self.textul_martorului(j)) if z)
                    L.append({"id": j, "text": p, "usd": round(x["brut_usd"]), "azi_usd": round(self.casa.loc.get(j, 0.0)), "parte_pct": round(100 * x["parte"], 1), "risc_zi_usd": round(x["risc_zi_usd"]), "stare": x["stare"], "zile": len(self.zile.get(j) or ())})
            text = f"Casierul stă până mâine: {self.de_ce}. Contul merge mai departe." if self.oprit else casier.rezumat(self.parti, self.casa.cont.valoare) if self.conduce else \
                self._text_intors() if self.intors else "Casierul stă în umbră: banii se împart ca până acum, iar el scrie ce ar face și numără zilele vii."
            o = {"stare": "conduce" if self.conduce else "umbra", "treapta": self._treapta(self.casa.indrazneala), "intors": {q: self.intors[q] for q in ("zi", "de_ce")} if self.intors else None, "text": text, "motoare": L,
                 "martor": {"text": self.textul_martorului(), "zile": self.martor["zile"], "casier_usd": round(self.martor["casier"], 2), "pana_acum_usd": round(self.martor["pana_acum"], 2), "fix_usd": round(self.martor["fix"], 2), "pe_zile": self.pe_zile}}
            json.dumps(o, allow_nan=False)
            for r in jucatori:
                r["text"] = T.get(r["id"], r.get("text"))
            return o
        except Exception as e:  # noqa: BLE001 — ecranul contului se scrie și fără el
            self.casa.eroare("ecranul casierului", e)
            return None

    # ---------- repornire ----------
    def stare(self) -> dict:
        """Se scrie împreună cu starea contului. Rolul, părțile adevărate și întoarcerea se scriu mereu; dacă restul nu se poate scrie, rămâne ultimul bun, iar contul se scrie oricum."""
        try:
            self._stare_buna = json.loads(json.dumps({"viata": self.viata, "zi": self.zi, "condus": self.condus, "inceput": self.inceput, "ora_rea": round(self.ora_rea, 5), "cereri": self.cereri, "medii": self.medii, "ieri": self.ieri,
                                                      "martor": self.martor, "pe_zile": self.pe_zile, "fara_zi": self.fara_zi}, allow_nan=False))
        except Exception as e:  # noqa: BLE001
            self.casa.eroare("starea casierului", e)
        return {**(self._stare_buna or {}), "rol": "conduce" if self.conduce else "umbra", "real": dict(self.real), "cerut": dict(self.cerut), "intors": self.intors, "inapoi": self.inapoi,
                "zi_lucru": self.zi_lucru, "ultima_oprire": self.ultima_oprire, "sir": self.sir}

    def reia(self, d: dict | None):
        """După o repornire: zilele din registru, restul din starea contului. O stare stricată a lui nu oprește contul: o ia de la început, cu zilele bune."""
        try:
            for j, r in self.casa.reg.c.execute("SELECT jucator, date FROM zile_motoare WHERE cont=? ORDER BY zi", (self.casa.id,)).fetchall():
                try:
                    r = json.loads(r)
                    casier.parere([r])
                    self.zile.setdefault(j, []).append(r)
                except Exception as e:  # noqa: BLE001 — un rând stricat se sare, celelalte zile rămân
                    self.casa.eroare("o zi a casierului", e)
            self.zile = {j: L[-ZILE_TINUTE:] for j, L in self.zile.items()}
            self.pareri = {j: casier.parere(L) for j, L in self.zile.items()}
            self._reia_rolul(d or {})
            if d:
                self._reia_ziua(d)
        except Exception as e:  # noqa: BLE001
            self._greseala(e)

    def _reia_rolul(self, d: dict):
        """Cine conduce și de unde se urcă; întâi de toate, dacă s-a dat singur înapoi: altfel o repornire l-ar pune la loc la conducere tocmai când e defect."""
        condus = d.get("rol") == "conduce"
        if self.conduce and (d.get("intors") or {}).get("hotarare") == self.hotarare:
            self.intors, self.conduce = d["intors"], False   # o repornire nu e o hotărâre nouă
        if self.conduce == condus:                           # la o schimbare de rol numărătoarea defectelor pornește de la zero
            self.sir, self.fara_zi = int(d.get("sir") or 0), int(d.get("fara_zi") or 0)
        self.zi_lucru, self.ultima_oprire = d.get("zi_lucru"), d.get("ultima_oprire")
        real, inapoi = ({j: float(p) for j, p in (x or {}).items()} for x in (d.get("real"), d.get("inapoi")))
        if not all(0 <= p <= 1 for p in (*real.values(), *inapoi.values())):
            raise ValueError("părțile adevărate nu se înțeleg")
        self.real, self.cerut = real, {j: float(b) for j, b in (d.get("cerut") or {j: c["brut_usd"] for j, c in (d.get("cereri") or {}).items()}).items()}
        if not self.conduce:
            self.inapoi = (dict(real) if condus else inapoi) or None

    def _reia_ziua(self, d: dict):
        """Ziua de acum și martorul. Dacă până acum a stat în umbră și acum conduce, urcușul lui pornește de la partea adevărată a fiecăruia, nu de la cea socotită."""
        ieri = {j: {"parte": p} for j, p in self.real.items()} or None if self.conduce and d["rol"] != "conduce" else d["ieri"]
        if not all(0 <= x["parte"] <= 1 for x in (ieri or {}).values()):
            raise ValueError("părțile de ieri nu se înțeleg")
        martor = {**self.martor, **d["martor"]}
        self.zi, self.viata, self.condus, self.inceput, self.ora_rea, self.cereri, self.medii, self.ieri, self.martor, self.pe_zile = \
            d["zi"], d["viata"], d["condus"], d["inceput"], float(d["ora_rea"]), dict(d["cereri"]), dict(d["medii"]), ieri, martor, list(d["pe_zile"])
