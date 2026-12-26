"""Dirijorul nopții: un singur proces, care aproape numai așteaptă. Face planul (ce copii se nasc azi-noapte), pornește lucrătorii, adună ce au ieșit, pune pe viu ce a câștigat și scrie de ce.

Ordinea unei nopți:
  1. zilele noi, strânse de procesul viu, intră în date; modelele puse de cel puțin 7 zile vii se compară cu părinții lor, iar unul clar mai slab pleacă;
  2. dacă lipsesc (prima noapte, sau s-au schimbat intrările unui simț), rândurile din anii de învățat se fac din arhiva barelor de pe calculator;
  3. copiii simțurilor învață deodată, fiecare e judecat în pereche cu campionul; pragul ține seama de toate încercările de când există linia;
  4. dacă s-a schimbat ceva din ce ascultă legăturile, ele se învață din nou (nu e o încercare); apoi copiii lor; apoi îndoiala, dacă are la ce;
  5. ce a câștigat se verifică încă o dată și se pune pe viu: simțurile numai împreună cu legăturile care le-au ascultat. Cine nu și-a trecut examenul (la o legătură: și cine nu bate simpla adunare) se
     pune ca observator (`umbra` în fișă): gândește, se vede, se măsoară și are copii, dar nu îl aude nimeni. „Ascultat” se ajunge numai prin examen.
Tot ce e gata e scris în `noapte/gata`, iar planul nu se schimbă pe drum: după o oprire (instalare, dimineață, cădere) se reia de unde a rămas, oricâte nopți ar ține. Un plan nou, cel mult o dată pe noapte."""
from __future__ import annotations

import importlib
import os
import random
import subprocess
import sys
import time
from pathlib import Path

from . import ALT_COD, GATA, NEGATA, OPRITA
from . import paza as Pz, unelte
from .familia import GENE0, INDOIALA, LEGATURI, NUME, PE_NOAPTE, SIMTURI, STAU, Familia
from .lucru import ALT_COD as LUCRATOR_ALT_COD, BARE_SIMT, PORNIT, VEGHE_T, ZILE_ASCUNSE, ZILE_DE_INVATAT, ZILE_VII
from .unelte import NT, ZI, amprenta_pachetului, amprenta_randurilor, aproape_de_pv, citeste, copiaza, disc_gb, inlocuieste, memorie_gb, prioritate_mica, scrie, sha, sterge

T_VIU, T_ALEGERE = 1798070400, 1782864000                    # 24.12.2026 și 1.07.2026, ca în `comun` (aici fără numpy)
TRIMESTRE, TREBUIE = [f"{a}-{l:02d}" for a in (2024, 2025, 2026) for l in (1, 4, 7, 10)], "2025-07"      # fără trimestrele de la TREBUIE încoace nu se poate; unul mai vechi poate lipsi
GB = {"date": 2.5, "unire": 3.0, "randuri_lume": 5.0, "zile": 1.5, "simt": 4.0, "spune": 2.5, "judeca": 4.0, "asculta": 1.0, "legatura": 9.0, "judeca_legatura": 9.0, "indoiala": 9.0, "veghe": 1.5, "punere": 2.5}      # cât cere, la început, fiecare
MINUTE = {"date": 6, "unire": 2, "randuri_lume": 3, "zile": 3, "simt": 25, "spune": 3, "judeca": 8, "asculta": 1, "legatura": 100, "judeca_legatura": 20, "indoiala": 120, "veghe": 3, "punere": 3}      # cât cred că ține, până se măsoară
REZERVA_GB, DISC_GB = 8.0, 8.0                               # memoria și locul de pe disc lăsate mereu aplicației
STRANGE_S = 420                                              # ultimele minute: numai strânge
PORNIRE_S = 240                                              # cât are voie un lucrător să-și încarce modulele
CADERI = 3                                                   # un plan în care dirijorul însuși cade de atâtea ori se părăsește: nopțile merg mai departe și fără nimeni lângă ele
DIMINEATA = ("zile", "veghe")                                # sarcinile dinaintea planului
OPRIRE_S = 8                                                 # cât li se lasă lucrătorilor ca să iasă singuri


def grupurile(x) -> list:
    """Grupurile de intrări ale unui simț, din codul lui, fără cele din rezervă (pe acelea le alege gena `cu`)."""
    try:
        m = importlib.import_module(f"pariuai.straturi.simturi.{x}")
    except Exception:  # noqa: BLE001
        return []
    L = getattr(m, "LISTE", None)
    return sorted({g for l in L.values() for g in l.grup} if L else {m.grup(n) for p in m.INTRARI.values() for n in p} if callable(getattr(m, "grup", None)) else set())


def felul(n) -> str | None:
    """Felul unei sarcini a nopții mari, după numele ei: ce a ținut și cât a cerut acolo se știe din prima noapte de aici."""
    x, rest = n.split("-")[0], n.split("_", 1)[-1]
    if n.startswith("judeca"):
        return "judeca" if rest in SIMTURI else "judeca_legatura" if rest in (*LEGATURI, INDOIALA) else None
    return "date" if n.startswith("date_") else "randuri_lume" if n == "randuri_lume" else "unire" if n.startswith("randuri_") and rest in BARE_SIMT else "simt" if x in SIMTURI else "legatura" if x in LEGATURI else INDOIALA if x == INDOIALA else None


def trece(ex) -> bool:
    e = ((ex or {}).get("examen") or {}).get("alegere") or {}
    return bool(e.get("trece") and not e.get("suspect"))


class Dirijor:
    def __init__(self, dosar, radacina, pana_la, procese=6, rezerva=REZERVA_GB, disc=DISC_GB, parinte_viu=lambda: True, ceas=time.time, dormi=time.sleep, spune=None, proba=None, zar=None):
        """dosar = date/straturi. proba: numai pentru teste ({"piete", "trimestre", "gene", "momente", "pe_noapte", "fara", "fara_pv", "fara_mostenire"})."""
        self.S, self.N, self.rad, self.pana_la, self.procese, self.rezerva, self.disc = Path(dosar), Path(dosar) / "noapte", Path(radacina), float(pana_la), procese, rezerva, disc
        self.viu, self.ceas, self.dormi, self._spune, self.proba, self.zar = parinte_viu, ceas, dormi, spune, proba or {}, random.Random(zar)
        self.gata, self.cod, self.F = self.N / "gata", amprenta_pachetului(), Familia(self.N, ceas)
        self.merg, self.incercate, self.cazute, self.amanate, self.sarite, self.motiv_oprire = {}, {}, {}, set(), {**STAU, **(proba or {}).get("fara", {})}, ""
        self.GB, self.masurat = dict(GB), citeste(self.N / "masurat.json") or {}      # {felul sarcinii: [minute, GB]}, măsurate pe calculatorul acesta
        self.GB.update({t: 1.25 * gb + .3 for t, (_, gb) in self.masurat.items() if gb})
        self.stop, self.t_stare, self.t_putina, self.tace, self.S_ = self.N / f"stop_{os.getpid()}", 0.0, None, "", {}
        unelte.PRETURI = self.S.parent / "curajos" / "parcurs.json"
        self.momente, self.plan, self.capat = self._momente(), citeste(self.N / "plan.json"), GATA
        for d in ("gata", "sarcini", "lucratori", "copii", "tmp"):
            (self.N / d).mkdir(parents=True, exist_ok=True)
        sterge(*self.N.glob("stop_*"))                       # rămase de la un dirijor închis cu forța: numerele proceselor se refolosesc

    # ---------- ce are de lucru ----------
    def _momente(self):
        from .. import bare_t1
        d = self.proba.get("momente") or bare_t1(self.rad)
        return Path(d) if d and Path(d).is_dir() else None

    def _lume_tabel(self):
        """Tabelul pe ore al lumii: pus lângă noapte sau lăsat de noaptea mare în dosarul de lucru; se copiază o dată."""
        f = self.N / "lume_tabel.npz"
        if not f.is_file():
            for g in sorted((self.rad.with_name(self.rad.name + "_lucru") / "modele" / "straturi_noapte").glob("cod_*/date/lume_tabel.npz"), reverse=True)[:1]:
                copiaza(g, f)
        return f if f.is_file() else None

    def rezultat(self, n):
        g = citeste(self.gata / f"{n}.json")
        return g and g["rezultat"]

    def e_gata(self, n) -> bool:
        return (self.gata / f"{n}.json").exists()

    def inchisa(self, n) -> bool:
        return n in self.cazute or self.e_gata(n)

    def noaptea(self) -> str:
        x = time.localtime(self.pana_la)
        return time.strftime("%Y-%m-%d", x) + ("z" if x.tm_hour >= 12 else "")      # fereastra de zi are planul ei

    def viul(self, id_):
        """(fișierul de pe viu, amprenta, fișa lui) sau None."""
        f = self.S / "modele" / f"{id_}.npz"
        h = sha(f)
        if h is None:
            return None
        try:
            from .. import retea as R
            K = R.incarca(f, valori=None)
            return f, h, {**K["meta"], "gene": {**(K["meta"].get("gene") or {}), **({"clasa": False} if id_ in SIMTURI and "factor" not in K["parti"] else {})}}
        except Exception as e:  # noqa: BLE001 — un fișier stricat pe viu: linia pornește de la genele ei
            self.spune(f"{NUME[id_]}: modelul de pe viu nu se poate citi ({type(e).__name__}: {str(e)[:120]})")
            return None

    def se_potriveste(self, id_) -> bool:
        """Modelul de pe viu vede intrările pe care le dă codul de acum?"""
        from .. import retea as R
        from .arhiva import listele
        try:
            R.incarca(self.S / "modele" / f"{id_}.npz", listele(importlib.import_module(f"pariuai.straturi.simturi.{id_}")) if id_ in SIMTURI else None)
            return True
        except Exception:  # noqa: BLE001
            return False

    # ---------- familia, la început ----------
    def recunoaste(self):
        """Ce s-a întâmplat de noaptea trecută: noaptea mare moștenită, părinți întorși de pază, modele aduse de o instalare."""
        F, J = self.F, None if self.proba.get("fara_mostenire") else citeste(self.rad.with_name(self.rad.name + "_lucru") / "date_piata" / "pachete" / "straturi_noapte_2.json")
        n = F.mosteneste(J)
        if n:
            self.spune(f"am trecut în arbore {n} copii ai nopții mari")
        stiute = set(self.masurat)                           # și cât a ținut acolo fiecare fel de sarcină, câtă memorie a cerut: numai până se măsoară aici
        for x, s in ((J or {}).get("secunde") or {}).items():
            if s and felul(x) and felul(x) not in stiute:
                self.masoara(felul(x), s / 60, (J.get("gb") or {}).get(x))
        intorsi = set()
        for r in citeste(self.N / "intoarceri.json") or []:
            if r["creier"] in F.d["linii"] and not r.get("citit"):
                intorsi.add(r["creier"])
                x = next((x for x in F.linia(r["creier"])["noduri"].values() if x.get("sha") == r["sha"]), None)
                if x:
                    x.update(stare="intors", motiv=r["motiv"], castigat=False)
                    if F.linia(r["creier"])["campion"] == x["nr"]:
                        F.linia(r["creier"])["campion"] = None
        if (self.N / "intoarceri.json").exists():
            scrie(self.N / "intoarceri.json", [{**r, "citit": True} for r in citeste(self.N / "intoarceri.json") or []])
        for i in F.d["linii"]:
            v = self.viul(i)
            if v is None:
                continue
            c0 = F.linia(i)["campion"]
            stiut = any(x.get("sha") == v[1] for x in F.linia(i)["noduri"].values())      # un câștigător al nopții mari, pus acum pe viu, își păstrează povestea
            c = F.recunoaste(i, v[1], v[2], "venit cu codul" if not stiut else "s-a întors" if i in intorsi or c0 is not None else "")
            F.linia(i)["pe_viu"] = {"stare": "umbra" if v[2].get("umbra") else "ascultat", "motiv": str(v[2].get("umbra") or ""), "nr": c["nr"]}
            if c0 is not None and c0 != c["nr"]:
                self.spune(f"{NUME[i]}: pe viu e alt model decât știam (nr. {c['nr']}, {c['om'][:80]}); linia merge mai departe de la el")
        F.scrie()

    def lipsuri(self) -> tuple:
        """(simțurile ale căror rânduri trebuie făcute, lipsesc țintele?)"""
        D, baza = self.N / "date", amprenta_randurilor()
        tinte = (citeste(D / "tinte" / "fisa.json") or {}).get("amprenta") != baza
        return [x for x in SIMTURI if x not in self.sarite and (citeste(D / "randuri" / x / "fisa.json") or {}).get("amprenta") != amprenta_randurilor(x)], tinte

    # ---------- planul ----------
    def plan_nou(self) -> dict:
        """Hotărât o dată, scris înainte să învețe cineva. Copiii nefăcuți de data trecută intră primii."""
        F, acum, vii = self.F, self.ceas(), (citeste(self.N / "date" / "zile.json") or {}).get("pana_la")
        for i, l in F.d["linii"].items():                    # ce a rămas de la un plan părăsit
            for n in l["noduri"].values():
                if n["stare"] in ("asteapta", "castigat"):
                    n["stare"] = "asteapta"
        for d in ("gata", "sarcini", "copii", "lucratori"):
            for f in (self.N / d).iterdir():
                if f.name not in ("zile.json", "veghe.json"):
                    sterge(f)
        P = {"noaptea": self.noaptea(), "facut_la": int(acum), "cod": self.cod, "copii": {}, "parinti": {}, "judecate": [], "incheiat": None, "vii_pana": None}
        if vii:                                              # zilele vii mai vechi de ZILE_ASCUNSE se învață; ultimele rămân ascunse, pentru duel
            capat = (int(acum) // ZI - ZILE_ASCUNSE) * ZI
            P["vii_pana"] = capat if capat - T_VIU >= ZILE_DE_INVATAT * ZI else None
        cati = {**PE_NOAPTE, **self.proba.get("pe_noapte", {})}
        for i in (*SIMTURI, *LEGATURI, INDOIALA):
            if i in self.sarite:
                continue
            l, gr, c = F.linia(i), grupurile(i) if i in SIMTURI else (), F.campion(i)
            if i in SIMTURI and not self.se_potriveste(i):   # niciun creier pe viu, sau unul care vede alte intrări: întâi părintele, cu genele știute
                n = F.adauga(i, gene=c["gene"] if c else GENE0.get(i, {}), om="primul din linia lui" if not (self.S / "modele" / f"{i}.npz").exists() else "învățat din nou: s-au schimbat intrările")
                P["parinti"][i] = F.pune_campion(i, n["nr"])["nr"]
            elif c is None:                                  # prima legătură: învață din ce spun simțurile de azi; pe viu ajunge numai dacă merită
                F.pune_campion(i, F.adauga(i, gene=GENE0.get(i, {}), om="prima din linia ei", parinte=None)["nr"])
                l["pe_viu"] = {"stare": "nepus", "motiv": "încă nu a învățat", "nr": None}
            vechi = [n["nr"] for n in l["noduri"].values() if n["stare"] == "asteapta" and n["nr"] != P["parinti"].get(i)]
            nr = vechi[:cati.get(i, 0)]
            while len(nr) < cati.get(i, 0):
                n = F.naste(i, self.zar, gr)
                if n is None:
                    break
                nr.append(n["nr"])
            P["copii"][i] = nr
        P["campioni"] = {i: F.linia(i)["campion"] for i in P["copii"]}
        P["incercari"] = {i: F.linia(i)["incercari"] + len(nr) for i, nr in P["copii"].items()}
        P["zar"] = {f"{i}-{nr}": self.zar.randrange(2 ** 31) for i, L in P["copii"].items() for nr in [*L, *([P["parinti"][i]] if i in P["parinti"] else [])]}
        F.d["nopti"] += 1
        F.scrie()
        copiaza(F.cale, F.copie)
        self.plan = P
        self.scrie_planul()
        self.spune("planul nopții: " + "; ".join(f"{NUME[i]}: " + ", ".join(f"copilul {nr} ({F.nod(i, nr)['om'][:90]})" for nr in L) for i, L in P["copii"].items() if L and i in SIMTURI))
        return P

    def scrie_planul(self):
        scrie(self.N / "plan.json", self.plan, True)

    def sarcini(self) -> dict:
        """Tot ce e de făcut, în ordinea folosului: {numele: {tip, dupa, nevoie, prioritate, …}}."""
        P, o = self.plan, {}
        S = [i for i in SIMTURI if i in P["copii"]]
        lipsa, tinte = self.lipsuri()
        lipsa = [x for x in S if x in lipsa] if not tinte else S
        D = [f"date_{t}" for t in self.proba.get("trimestre", TRIMESTRE)] if lipsa else []
        for d in D:
            o[d] = {"tip": "date", "trimestru": d[5:], "simturi": lipsa, "tinte": tinte, "dupa": [], "prioritate": 0}
        for x in S:
            r = [f"randuri_{x}"] if x in lipsa else []
            if r:
                o[r[0]] = {"tip": "unire" if x in BARE_SIMT else "randuri_lume", "linie": x, "dupa": D, "nevoie": [d for d in D if d[5:] >= TREBUIE], "prioritate": 2}
            par = f"{x}-{P['parinti'][x]}" if x in P["parinti"] else f"spune_{x}"
            for n, nr in ((par, P["parinti"].get(x)), *((f"{x}-{nr}", nr) for nr in P["copii"][x])):
                o[n] = {"tip": "spune" if n == f"spune_{x}" else "simt", "linie": x, "nr": nr, "dupa": r, "nevoie": r, "prioritate": 10 if n == par else 20}
            o[f"judeca_{x}"] = {"tip": "judeca", "linie": x, "dupa": [par, *(f"{x}-{nr}" for nr in P["copii"][x])], "nevoie": [par], "prioritate": 5}
        L = [i for i in LEGATURI if i in P["copii"]]
        J = [f"judeca_{x}" for x in S]
        o["punere_1"] = {"tip": "punere", "cine": S, "dupa": J, "prioritate": 4}
        if len(S) >= 2 and L:
            o["asculta"] = {"tip": "asculta", "dupa": J, "prioritate": 6}
            for i in L:
                for n, nr in ((f"{i}-parinte", None), *((f"{i}-{nr}", nr) for nr in P["copii"][i])):
                    o[n] = {"tip": "legatura", "linie": i, "nr": nr, "dupa": ["asculta"], "nevoie": ["asculta"], "prioritate": 30 if nr is None else 40}
                o[f"judeca_{i}"] = {"tip": "judeca_legatura", "linie": i, "dupa": [f"{i}-parinte", *(f"{i}-{nr}" for nr in P["copii"][i])], "nevoie": [f"{i}-parinte"], "prioritate": 7}
            jl = [f"judeca_{i}" for i in L]
            if INDOIALA in P["copii"]:
                for n, nr in ((f"{INDOIALA}-parinte", None), *((f"{INDOIALA}-{nr}", nr) for nr in P["copii"][INDOIALA])):
                    o[n] = {"tip": "indoiala", "linie": INDOIALA, "nr": nr, "dupa": jl, "nevoie": jl, "prioritate": 50 if nr is None else 60}
                o[f"judeca_{INDOIALA}"] = {"tip": "judeca_legatura", "linie": INDOIALA, "dupa": [f"{INDOIALA}-parinte", *(f"{INDOIALA}-{nr}" for nr in P["copii"][INDOIALA])], "nevoie": [f"{INDOIALA}-parinte"], "prioritate": 8}
            o["punere_2"] = {"tip": "punere", "cine": [*S, *L, INDOIALA], "dupa": ["punere_1", *jl, *([f"judeca_{INDOIALA}"] if INDOIALA in P["copii"] else [])], "prioritate": 4}
        for n, q in o.items():
            q["nume"] = n
        return o

    # ---------- cine câștigă ----------
    def alesul(self, x) -> dict | None:
        """După judecata simțului x: {"nr", "model", "iesiri", "nou" (nu e cel de pe viu), "ascultat", "motiv"}; None dacă linia nu are nimic bun de folosit."""
        r, P, c = self.rezultat(f"judeca_{x}") or {}, self.plan, self.F.campion(x)
        nr, par = r.get("ales"), P["parinti"].get(x)
        viu = self.F.linia(x).get("pe_viu") or {}
        if nr is None and par is None:
            return c and {"nr": c["nr"], "model": str(self.S / "modele" / f"{x}.npz"), "iesiri": str(self.N / "iesiri"), "sha": c["sha"], "nou": False, "ascultat": viu.get("stare") == "ascultat", "motiv": viu.get("motiv", "")}
        viu = viu if par is None else {}
        n = f"{x}-{nr if nr is not None else par}"
        if not self.e_gata(n):
            return None
        bun = trece(self.rezultat(n)) or (nr is not None and viu.get("stare") == "ascultat")      # cine îl bate pe unul ascultat merită și el ascultat
        return {"nr": nr if nr is not None else par, "model": str(self.N / "copii" / n / "model.npz"), "iesiri": self._iesiri(n, x), "sha": self.rezultat(n)["sha"], "nou": True, "ascultat": bun,
                "motiv": "" if bun else "pe 1.07–14.10.2026 nu și-a trecut examenul"}

    def _iesiri(self, n, x) -> str:
        """Ce a spus copilul n pe zilele de alegere: la el sau, dacă a fost deja pus, la campioni."""
        d = self.N / "copii" / n / "iesiri"
        return str(d if (d / x).is_dir() else self.N / "iesiri")

    def aleasa(self, i) -> dict | None:
        """La fel, pentru o legătură sau îndoială: „pus” = merită ascultată. Una care nu merită ajunge pe viu numai ca observator; rămâne campioana liniei ei, în `campioni/`: copiii ei au de cine să treacă."""
        r, c = self.rezultat(f"judeca_{i}"), self.F.campion(i)
        if r is None:
            return None
        nr, reinvatata = r.get("ales"), not (self.rezultat(f"{i}-parinte") or {}).get("la_fel")
        if nr is None and not reinvatata:
            m = citeste(self.N / "iesiri" / f"{i}.json") or {}
            return {"nr": c["nr"], "iesiri": str(self.N / "iesiri"), "model": str(self.N / "campioni" / f"{i}.npz"), "sha": c["sha"], "nou": False, "pus": bool(m.get("pus")), "motiv": m.get("motiv", ""), "bate": m.get("bate")}
        n = f"{i}-{nr}" if nr is not None else f"{i}-parinte"
        q = self.rezultat(n)
        pus, motiv = trece(q), "pe 1.07–14.10.2026 nu și-a trecut examenul"
        if i in LEGATURI and pus and not r.get("bate_adunarea"):
            pus, motiv = False, "nu bate simpla adunare a simțurilor"
        if i == INDOIALA and pus and not q.get("ajuta"):
            pus, motiv = False, "nu îmbunătățește legăturile"
        return {"nr": nr if nr is not None else c["nr"], "iesiri": self._iesiri(n, f"{i}_x"), "model": str(self.N / "copii" / n / "model.npz"), "sha": q["sha"], "nou": True, "pus": pus, "motiv": "" if pus else motiv, "bate": r.get("bate_adunarea")}

    def _viu(self, i) -> str | None:
        """Cum stă pe viu modelul liniei i: „ascultat”, „umbra” (observator), „nepus”."""
        return (self.F.linia(i).get("pe_viu") or {}).get("stare")

    def legaturi_vii(self) -> bool:
        """E pe viu vreo legătură ascultată? Observatorii nu țin simțurile pe loc."""
        return any(self._viu(i) == "ascultat" and (self.S / "modele" / f"{i}.npz").exists() for i in LEGATURI)

    # ---------- pornirea unei sarcini ----------
    def pregateste(self, n, q) -> dict | None:
        """Fișierul lucrătorului; None = nu e nevoie de el (rezultatul e scris pe loc)."""
        N, P, F, x, t = self.N, self.plan, self.F, q.get("linie"), q["tip"]
        s = {"nume": n, "tip": t, "noapte": str(N), "parinte": os.getpid(), "stop": str(self.stop), "gata": str(self.gata / f"{n}.json"), "cod": self.cod, "linie": x, "noaptea": (P or {}).get("noaptea"), "fara_pv": bool(self.proba.get("fara_pv"))}
        gata = lambda r: scrie(self.gata / f"{n}.json", {"nume": n, "la": int(self.ceas()), "secunde": 0, "rezultat": r})
        if t in ("date", "randuri_lume"):
            s.update({k: q[k] for k in ("trimestru", "simturi", "tinte") if k in q}, momente=str(self.momente), lume_tabel=str(self._lume_tabel()), piete=self.proba.get("piete"))
        if t in ("unire", "randuri_lume"):
            s["trimestre"] = [d[5:] for d in q["dupa"] if self.e_gata(d)]
        elif t == "spune":
            c = F.campion(x)
            if (citeste(N / "iesiri" / f"{x}.json") or {}).get("sha") == c["sha"] and (N / "iesiri" / x).is_dir():
                return gata({"la_fel": True})
            s["model"] = str(self.S / "modele" / f"{x}.npz")
        elif t in ("simt", "legatura", "indoiala"):
            c = F.nod(x, q["nr"]) if q["nr"] is not None else F.campion(x)
            if t != "simt":
                aude = self.ce_aude(x)
                m = citeste(N / "iesiri" / f"{x}.json") or {}      # părintea se învață din nou numai dacă s-a schimbat ce aude
                if q["nr"] is None and m.get("sha") == c.get("sha") and m.get("asculta") == aude and (N / "iesiri" / f"{x}_x").is_dir():
                    return gata({"la_fel": True})
            s.update(gene={**c["gene"], **self.proba.get("gene", {})}, zar=P["zar"].get(f"{x}-{q['nr']}", 0), nr=c["nr"], parinte_nr=c.get("parinte"), om=c["om"], incercari=max(P["incercari"].get(x, 1), 1), unde=str(N / "copii" / n),
                     vii_pana=P["vii_pana"] if t == "simt" else None)
            if t == "indoiala":
                s.update(legaturi={i: self.aleasa(i)["iesiri"] for i in LEGATURI}, asculta=aude)
        elif t in ("judeca", "judeca_legatura"):
            par = f"{x}-{P['parinti'][x]}" if x in P["parinti"] and t == "judeca" else None if t == "judeca" or (self.rezultat(f"{x}-parinte") or {}).get("la_fel") else f"{x}-parinte"
            s.update(incercari=max(P["incercari"].get(x, 1), 1), ascunse_de_la=P["vii_pana"], campion={"iesiri": str(N / "copii" / par / "iesiri") if par else str(N / "iesiri"), "model": str(N / "copii" / par / "model.npz" if par else self.S / "modele" / f"{x}.npz" if t == "judeca" else N / "campioni" / f"{x}.npz")},
                     copii=[{"nr": nr, "unde": str(N / "copii" / f"{x}-{nr}")} for nr in P["copii"][x] if self.e_gata(f"{x}-{nr}")], bate=None if par else (citeste(N / "iesiri" / f"{x}.json") or {}).get("bate"))
            if not s["copii"] and not par and (t == "judeca" or x == INDOIALA or s["bate"] is not None):
                return gata({"copii": {}, "ales": None, "bate_adunarea": s["bate"]})
        elif t == "asculta":
            A = {i: self.alesul(i) for i in P["copii"] if i in SIMTURI}
            s["cine"] = {i: {"sha": a["sha"], "iesiri": a["iesiri"]} for i, a in A.items() if a and a["ascultat"]}
        elif t == "punere":
            if n == "punere_1" and self.legaturi_vii():
                return gata({})                              # simțurile noi așteaptă legăturile învățate cu ele
            s["modele"] = self.de_pus(q["cine"])
            if not s["modele"]:
                return gata({})
        elif t == "veghe":
            s["pusi"] = q["pusi"]
        return s

    def ce_aude(self, i):
        """Amprentele celor pe care îi ascultă legătura (sau îndoiala) i în noaptea asta; None dacă nu are pe cine."""
        if i in LEGATURI:
            a = citeste(self.N / "strat2" / "asculta.json") or {}
            return a if len(a) >= 2 else None
        A = [self.aleasa(l) for l in LEGATURI]
        return {l: a["sha"] for l, a in zip(LEGATURI, A)} if all(a and a["pus"] for a in A) else None

    def fara_rost(self, n, tip, x) -> bool:
        """O legătură fără două simțuri de ascultat, sau îndoiala fără amândouă legăturile: nu se învață în noaptea asta."""
        if tip not in ("legatura", "indoiala") or self.ce_aude(x) is not None:
            return False
        self.cade(n, "sub două simțuri ascultate: nu are ce lega" if tip == "legatura" else "nu are sens fără amândouă legăturile, iar ele nu merită amândouă puse")
        return True

    def cade(self, n, motiv):
        """O sarcină care nu are rost în noaptea asta: cine o aștepta merge mai departe fără ea."""
        self.cazute[n] = motiv
        self.spune(f"{n}: {motiv}")

    def de_pus(self, cine) -> dict:
        """{creierul: {"model", "iesiri", "vechi"}}: ce a câștigat și nu e încă pe viu."""
        o = {}
        for i in cine:
            a = self.alesul(i) if i in SIMTURI else self.aleasa(i)
            if a and a["nou"] and sha(self.S / "modele" / f"{i}.npz") != self._final(i, a):
                o[i] = {"model": a["model"], "iesiri": a["iesiri"], "vechi": str(self.N / "iesiri") if (self.N / "iesiri" / (i if i in SIMTURI else f"{i}_x")).is_dir() and self.F.campion(i) else None}
        return o

    def _final(self, i, a):
        """Amprenta sub care a ajuns pe viu modelul acesta (cel din umbră are motivul scris în fișă, deci altă amprentă)."""
        return (self.plan.get("puse") or {}).get(i, {}).get("sha", a["sha"])

    def porneste(self, n, q):
        s = self.pregateste(n, q)
        if s is not None:
            self.merg[n] = {"t": self.ceas(), "tip": q["tip"], "pornit": False, **self.lucrator(n, s)}
        elif self.e_gata(n):                                 # nu a fost nevoie de niciun lucrător
            self.dupa(n, q)

    def lucrator(self, n, s) -> dict:
        """Procesul care face sarcina s: {"p", "loc": de unde începe el în jurnalul lui}."""
        scrie(self.N / "sarcini" / f"{n}.json", s)
        with open(self.N / "lucratori" / f"{n}.txt", "ab") as f:
            loc = f.tell()
            env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", **{k: str(self.N / "tmp") for k in ("TEMP", "TMP", "TMPDIR")}, **{k: "1" for k in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS")}}
            p = subprocess.Popen([sys.executable, "-B", "-m", "pariuai.straturi.crestere", "--lucrator", str(self.N / "sarcini" / f"{n}.json")], stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, cwd=str(self.rad), env=env,
                                 **({"creationflags": 0x4000 | 0x08000000} if NT else {}))
        return {"p": p, "loc": loc}

    # ---------- ce s-a terminat ----------
    def aduna(self, S):
        for n, m in list(self.merg.items()):
            c, de_ce = m["p"].poll(), ""
            if c is None:
                de_ce = self.blocat(n, m)
                if not de_ce:
                    continue
                self.omoara(m)
            del self.merg[n]
            if c == 0 and self.e_gata(n):
                g = citeste(self.gata / f"{n}.json")
                if g["secunde"]:
                    self.masoara(m["tip"], g["secunde"] / 60, g.get("gb"))
                    scrie(self.N / "masurat.json", self.masurat)
                self.dupa(n, S[n])
                continue
            if c == LUCRATOR_ALT_COD:
                self.motiv_oprire, self.capat = "s-a schimbat codul straturilor: o iau de la capăt cu cel nou", ALT_COD
                return
            self.incercate[n] = self.incercate.get(n, 0) + 1
            coada = de_ce or self.coada(n)
            if self.incercate[n] >= 2:
                self.cade(n, f"nu a mers nici a doua oară. {coada[-300:]}")
                self.dupa_cadere(n, S[n], coada)
            else:
                self.spune(f"{n}: a căzut (cod {c}), o mai încerc o dată. {coada[-300:]}")

    @staticmethod
    def omoara(m):
        m["p"].kill()
        try:
            m["p"].wait(30)
        except subprocess.TimeoutExpired:
            pass

    def coada(self, n):
        try:
            return " | ".join(r.strip() for r in (self.N / "lucratori" / f"{n}.txt").read_text(encoding="utf-8", errors="replace")[-1500:].splitlines()[-4:])
        except OSError:
            return "fără jurnal"

    def blocat(self, n, m) -> str:
        t = self.ceas() - m["t"]
        if not m["pornit"]:
            try:
                with open(self.N / "lucratori" / f"{n}.txt", "rb") as f:
                    f.seek(m["loc"])
                    m["pornit"] = PORNIT.encode() in f.read()
            except OSError:
                pass
            if not m["pornit"] and t > PORNIRE_S:
                return f"nu a pornit în {t:.0f} s: a rămas la încărcarea modulelor"
        return f"ține de {t / 60:.0f} minute, mult peste cât trebuie" if t > 60 * max(90, 6 * self.cat_tine(m["tip"])) else ""

    def cat_tine(self, tip) -> float:
        return self.masurat[tip][0] if tip in self.masurat else MINUTE[tip] if not self.proba else 1

    def masoara(self, tip, minute, gb):
        """Cea mai lungă și cea mai mare dintre cele din urmă: una scurtă trage socoteala în jos numai pe jumătate."""
        m = lambda v, nou: nou if v is None else v if nou is None else max(nou, .5 * v + .5 * nou)
        v = self.masurat.get(tip) or (None, None)
        self.masurat[tip] = [round(m(v[0], minute), 2), round(m(v[1], gb), 2) if gb or v[1] else None]
        if self.masurat[tip][1]:
            self.GB[tip] = 1.25 * self.masurat[tip][1] + .3

    def dupa(self, n, q):
        D = self.N / "date"
        if n.startswith("date_") and all(self.e_gata(d) for d in self.S_ if d.startswith("date_")) and q["tinte"]:
            scrie(D / "tinte" / "fisa.json", {"amprenta": amprenta_randurilor()})
        if n.startswith("randuri_"):
            sterge(self.N / "iesiri" / f"{q['linie']}.json", *(self.N / "iesiri" / f"{i}.json" for i in (*LEGATURI, INDOIALA)))      # ce au spus campionii pe rândurile vechi nu mai e bun
            if not any(d.startswith("randuri_") and not self.inchisa(d) for d in self.S_):
                sterge(D / "bucati")                         # s-au unit: nu mai țin loc pe disc
        if q["tip"] in ("judeca", "judeca_legatura"):
            self.trece_judecata(q["linie"], self.rezultat(n))
        if q["tip"] == "punere":
            self.pune(self.rezultat(n), q["cine"], n == "punere_2" or "punere_2" not in self.S_)
        if n not in DIMINEATA:
            self.plan.setdefault("urmate", []).append(n)
            self.scrie_planul()
        self.stare()

    def dupa_cadere(self, n, q, coada):
        if q["tip"] in ("simt", "legatura", "indoiala") and q.get("nr") is not None:
            self.F.nod(q["linie"], q["nr"]).update(stare="cazut", motiv=f"nu a putut fi crescut: {coada[-160:]}")
            self.F.scrie()

    def trece_judecata(self, i, r):
        """Copiii judecați intră în arbore, fiecare cu motivul; încercările se numără o singură dată, oricâte reluări ar avea noaptea."""
        P, F = self.plan, self.F
        if i in P["judecate"] or r is None:
            return
        l = F.linia(i)
        for nr in P["copii"][i]:
            n, d = F.nod(i, nr), (r["copii"] or {}).get(str(nr))
            if d:
                n.update(duel={k: d["duel"][k] for k in ("media", "tot", "cor", "abatere", "zile")}, vii=d["vii"], prag=d["prag"], stare="castigat" if nr == r["ales"] else "pierdut",
                         motiv=d["motiv"] if nr == r["ales"] or not d["castiga"] else f"și-a întrecut părintele, dar mai puțin decât copilul {r['ales']}")
            l["incercari"] += n["stare"] in ("pierdut", "castigat")
            if n["stare"] == "pierdut":
                sterge(self.N / "copii" / f"{i}-{nr}")
        P["judecate"].append(i)
        F.scrie()
        self.scrie_planul()
        b = [nr for nr in P["copii"][i] if F.nod(i, nr)["stare"] == "castigat"]
        self.spune(f"{NUME[i]}: " + (f"copilul {b[0]} și-a întrecut părintele ({F.nod(i, b[0])['om'][:120]})" if b else "niciun copil nu și-a întrecut părintele; rămâne cel de azi"))

    # ---------- pe viu ----------
    def pune(self, r, cine, la_urma):
        """Modelele verificate ajung pe viu; procesul viu le vede singur în minutul următor. Cel dinainte rămâne în rezervă, de unde îl poate întoarce paza."""
        P = self.plan
        P.setdefault("puse", {})
        for i in cine:
            a, v = self.alesul(i) if i in SIMTURI else self.aleasa(i), (r or {}).get(i)
            if v and a and v["bun"]:
                self._pe_viu(i, a, v)
            elif v and a:
                self.spune(f"{NUME[i]}: {v['motiv']}")
                self._respins(i, a, v["motiv"])
                P["puse"][i] = {"sha": sha(self.S / "modele" / f"{i}.npz"), "nr": None}      # nu se mai încearcă în planul acesta
            if la_urma and i not in SIMTURI and a and a["nou"] and not a["pus"] and self._viu(i) == "ascultat":      # nu s-a putut pune nici ca observator, iar cea ascultată a învățat cu alte simțuri sau a fost întrecută
                self._scoate(i, a["motiv"])
        if la_urma and self._viu(INDOIALA) == "ascultat" and not all(self._viu(i) == "ascultat" for i in LEGATURI):      # îndoiala nu are de ce se îndoi
            self._scoate(INDOIALA, "nu are sens fără amândouă legăturile")
        self.F.scrie()
        self.scrie_planul()

    def _scoate(self, i, motiv):
        """De pe viu, în rezervă. În locul ei gândește o regulă fixă (`observatori.py`)."""
        f = self.S / "modele" / f"{i}.npz"
        if f.exists():
            (self.N / "rezerva").mkdir(exist_ok=True)
            inlocuieste(f, self.N / "rezerva" / f"{i}-{(self.F.linia(i).get('pe_viu') or {}).get('nr') or 'veche'}.npz")
        self.F.linia(i)["pe_viu"] = {"stare": "nepus", "motiv": motiv, "nr": None}

    def _respins(self, i, a, motiv):
        n = self.F.nod(i, a["nr"])
        if n["stare"] == "castigat":
            n.update(stare="pierdut", motiv=motiv)

    def _campioana(self, i, a, h):
        """Campionul liniei: ce a spus pe zilele de alegere (față de el se judecă următorii) și, la stratul 2, modelul și pe cine a ascultat."""
        N, x, F = self.N, i if i in SIMTURI else f"{i}_x", self.F
        if Path(a["iesiri"]) != N / "iesiri":
            sterge(N / "iesiri" / x)
            (N / "iesiri").mkdir(exist_ok=True)
            inlocuieste(Path(a["iesiri"]) / x, N / "iesiri" / x)
        if i not in SIMTURI:
            copiaza(a["model"], N / "campioni" / f"{i}.npz")
        scrie(N / "iesiri" / f"{i}.json", {"sha": h, **({} if i in SIMTURI else {"asculta": self.ce_aude(i), "pus": a["pus"], "motiv": a["motiv"], "bate": a.get("bate")})})
        n = F.nod(i, a["nr"])
        n.update(sha=h, castigat=n["stare"] == "castigat" or n.get("castigat", False))
        F.pune_campion(i, n["nr"])

    def _pe_viu(self, i, a, v):
        from .. import retea as R
        P, F, N, f, de_pus = self.plan, self.F, self.N, self.S / "modele" / f"{i}.npz", self.N / "copii" / f"{i}.npz"
        umbra, era = not a["ascultat" if i in SIMTURI else "pus"], self._viu(i)
        if umbra:                                            # vorbește și e măsurat pe viu, dar celelalte straturi nu îl aud
            K = R.incarca(a["model"])
            K["meta"]["umbra"] = a["motiv"]
            R.salveaza(de_pus, K)
        else:
            copiaza(a["model"], de_pus)
        h, vechi, nr0 = sha(de_pus), sha(f), (F.linia(i).get("pe_viu") or {}).get("nr")
        P["puse"][i] = {"sha": h, "nr": a["nr"]}
        self.scrie_planul()                                  # întâi se scrie ce urmează: o oprire aici nu îl pune de două ori
        if vechi != h:
            rez = f"rezerva/{i}-{nr0 or 'vechi'}.npz" if vechi else None
            if rez:
                copiaza(f, N / rez)
            pusi = citeste(N / "pusi.json", {})
            inapoi = not (umbra and i not in SIMTURI and era == "ascultat")      # o legătură ascultată, scoasă fiindcă nu mai merită, nu se întoarce singură în locul observatoarei
            pusi[i] = {"nr": a["nr"], "sha": h, "la": int(self.ceas()), "parinte": rez if inapoi else None, "parinte_sha": vechi, "rms": v["rms"]}
            scrie(N / "pusi.json", pusi)
            copiaza(de_pus, f)
        self._campioana(i, a, h)
        F.nod(i, a["nr"])["pus_la"] = int(self.ceas())
        F.linia(i)["pe_viu"] = {"stare": "umbra" if umbra else "ascultat", "motiv": a["motiv"] if umbra else "", "nr": a["nr"]}
        self.spune(f"{NUME[i]}: pe viu acum, modelul {a['nr']}" + (f", în umbră: {a['motiv']}" if umbra else ""))

    # ---------- bucla ----------
    def spune(self, m):
        r = f"{time.strftime('%d.%m %H:%M', time.localtime(self.ceas()))} {m}"
        if self._spune:
            return self._spune(r)
        print(r, flush=True)
        try:
            j = self.N / "jurnal.txt"
            if j.exists() and j.stat().st_size > 1_000_000:
                inlocuieste(j, self.N / "jurnal.vechi.txt")
            with open(j, "a", encoding="utf-8") as f:
                f.write(r + "\n")
        except OSError:
            pass

    def gata_de(self, n, S):
        """True = se poate porni; None = nu se va putea (îi lipsește ceva); False = mai așteaptă."""
        q = S[n]
        if any(d in self.cazute for d in q.get("nevoie", ())):
            return None
        return all(self.inchisa(d) or d in self.amanate for d in q["dupa"])

    def incape(self, tip) -> bool:
        return self.ceas() + 66 * self.cat_tine(tip) < self.pana_la - STRANGE_S

    def merge(self, S) -> bool:
        """Până se termină S, noaptea sau răbdarea. → True dacă s-a închis tot ce era în S."""
        self.S_ = S
        for n in S:                                          # terminate chiar când ne opream: ce trebuia făcut după ele se face acum
            if n not in DIMINEATA and self.e_gata(n) and n not in self.plan.get("urmate", ()):
                self.dupa(n, S[n])
        while True:
            self.aduna(S)
            acum = self.ceas()
            if not self.viu() or (self.N / "OPRESTE").exists():
                self.motiv_oprire = self.motiv_oprire or "oprire cerută"
            if acum > self.pana_la - STRANGE_S:
                self.motiv_oprire, self.capat = self.motiv_oprire or "s-a terminat noaptea", NEGATA
            if disc_gb(self.N) < self.disc:
                self.motiv_oprire = self.motiv_oprire or f"au rămas sub {self.disc:.0f} GB liberi pe disc"
            putina = memorie_gb() < self.rezerva / 3         # aplicația are întâietate la memorie
            self.t_putina = (self.t_putina or acum) if putina and len(self.merg) <= 1 else None
            if self.t_putina and acum - self.t_putina > 60:
                self.motiv_oprire = self.motiv_oprire or "memorie puțină pe calculator"
            if self.motiv_oprire:
                self.opreste()
                return False
            if len(self.merg) > 1 and putina:                # cel mai nou lucrător se oprește și își așteaptă din nou rândul
                n = max(self.merg, key=lambda k: self.merg[k]["t"])
                m = self.merg.pop(n)
                self.omoara(m)
                self.GB[m["tip"]] *= 1.5
                self.spune(f"memorie puțină: opresc {n}, o reiau când e loc")
            ramase = [n for n in S if not self.inchisa(n) and n not in self.merg]
            for n in list(ramase):
                if self.gata_de(n, S) is None:
                    self.cazute[n] = "îi lipsește ceva dinaintea ei"
                    ramase.remove(n)
            self.amanate = {n for n in ramase if S[n].get("nr") is not None and self.plan and S[n]["nr"] in self.plan["copii"].get(S[n]["linie"], ()) and not self.incape(S[n]["tip"])}      # copiii care nu mai încap nu îi țin pe loc pe ceilalți
            if not self.merg and all(n in self.amanate for n in ramase):
                return True
            tace = "" if self.proba.get("fara_pv") else "decizie P+V" if aproape_de_pv(acum + 60) else "prețurile contului curajos întârzie" if unelte.preturi_tarzii() else ""
            if tace != self.tace:
                self.spune(f"tac: {tace}" if tace else "pot lucra din nou")
                self.tace = tace
            for n in sorted(ramase, key=lambda n: S[n]["prioritate"]) if not tace else ():
                if len(self.merg) >= self.procese:
                    break
                tip = S[n]["tip"]
                if not self.gata_de(n, S) or self.fara_rost(n, tip, S[n].get("linie")) or n in self.amanate:
                    continue
                if not self.incape(tip) and tip not in ("punere", "asculta"):
                    if not self.merg:
                        self.motiv_oprire, self.capat = "ce urmează nu mai încape până dimineață", NEGATA
                    break
                tineri, cere = sum(self.GB[m["tip"]] for m in self.merg.values() if acum - m["t"] < 120), self.GB[tip]      # cei abia porniți nu și-au luat încă memoria
                if self.merg and memorie_gb() - tineri - cere < self.rezerva:
                    break
                self.porneste(n, S[n])
            if acum - self.t_stare > 60:
                self.stare()
            self.dormi(2 if self.merg or tace else 0.05)

    def opreste(self):
        """Niciun lucrător nu rămâne în urmă: întâi li se cere (se uită la fișier din două în două secunde), apoi se închid. Ce făceau se face din nou la reluare."""
        if self.merg:
            self.spune(f"mă opresc ({self.motiv_oprire}); rămân pentru reluare: {', '.join(self.merg)}")
            self.stop.touch()
            t = time.time()
            while time.time() - t < OPRIRE_S and any(m["p"].poll() is None for m in self.merg.values()):
                time.sleep(0.3)
            for m in self.merg.values():
                if m["p"].poll() is None:
                    self.omoara(m)
            self.merg = {}
            sterge(self.stop)

    def dimineata(self):
        """Zilele noi și veghea: înaintea oricărui plan, ca o linie cu un campion prost să nu nască din el."""
        for n in ("zile", "veghe"):
            g = citeste(self.gata / f"{n}.json")
            if g and self.ceas() - g["la"] > 12 * 3600:
                sterge(self.gata / f"{n}.json")
        S = {"zile": {"nume": "zile", "tip": "zile", "dupa": [], "prioritate": 0}}
        pusi = {i: {"la": p["la"], "model": str(self.S / "modele" / f"{i}.npz"), "parinte": str(self.N / p["parinte"])} for i, p in (citeste(self.N / "pusi.json") or {}).items()
                if i in SIMTURI and p.get("parinte") and self.ceas() - p["la"] > ZILE_VII * ZI and sha(self.S / "modele" / f"{i}.npz") == p["sha"]}
        if pusi:
            S["veghe"] = {"nume": "veghe", "tip": "veghe", "pusi": pusi, "dupa": ["zile"], "prioritate": 1}
        if not self.merge(S):
            return False
        for i, r in {**(self.rezultat("veghe") or {}), **self.veghe_strat2()}.items():
            if r["intoarce"] and Pz.intoarce(self.S, i, r["motiv"], self.ceas):
                self.spune(f"{NUME[i]}: s-a întors părintele: {r['motiv']}")
        return True

    def veghe_strat2(self) -> dict:
        """Legăturile puse de cel puțin șapte zile, după scorul viu pe care îl ține procesul viu: una care greșește limpede (corelația sub zero, t sub VEGHE_T) pleacă, iar cea dinainte se întoarce."""
        from ..scor import corelatie, pe_zile
        o, C = {}, (citeste(self.S / "scor.json") or {}).get("creiere") or {}
        for i, p in (citeste(self.N / "pusi.json") or {}).items():
            c = C.get(i) or {}
            if i in SIMTURI or c.get("sha") != p["sha"][:16] or sha(self.S / "modele" / f"{i}.npz") != p["sha"]:
                continue
            zile = [[v for v in map(corelatie, z.values()) if v is not None] for _zi, z in sorted((c.get("zile") or {}).items())]
            zile = [sum(z) / len(z) for z in zile if z]
            m, _e, t = pe_zile(zile)
            if len(zile) >= ZILE_VII and t is not None and t <= VEGHE_T:
                o[i] = {"intoarce": True, "motiv": f"pe {len(zile)} zile vii greșește limpede: corelația {m:+.3f} (t {t:+.1f})".replace(".", ",").replace("-", "−")}
        return o

    def ruleaza(self) -> int:
        """→ codul de ieșire: GATA = tot ce era de făcut în noaptea asta s-a făcut."""
        prioritate_mica()
        try:
            if self.momente is None and any(self.lipsuri()):
                self.stare("nu are istoria din care se învață: lipsește arhiva barelor de pe calculator", "oprita")
                self.spune("lipsește arhiva barelor de 5 minute; nu am din ce învăța")
                return GATA
            if self._lume_tabel() is None:
                self.sarite["lume"] = "lipsește tabelul ei pe ore (noapte/lume_tabel.npz)"
            self.spune(f"pornesc; cel mult {self.procese} lucrători, până la {time.strftime('%H:%M', time.localtime(self.pana_la))}; libere: {memorie_gb():.0f} GB de memorie, {disc_gb(self.N):.0f} GB pe disc")
            if not self.dimineata():
                return self.capat or OPRITA
            self.recunoaste()
            for _ in range(2):                               # întâi se termină planul început; apoi, cel mult unul nou pe noapte
                P = self.plan
                if P and not P["incheiat"] and (de_ce := self.schimbat(P)):
                    self.spune(f"planul început nu mai e bun: {de_ce}; fac altul")
                    if len(P.get("caderi", ())) >= CADERI:   # copiii unui plan stricat nu se mai încearcă; ai celorlalte intră primii
                        for x in (self.F.nod(i, nr) for i, L in P["copii"].items() for nr in L):
                            if x and x["stare"] in ("asteapta", "castigat"):
                                x.update(stare="cazut", motiv=f"noaptea lui a căzut de {CADERI} ori: {P['caderi'][-1]}")
                    P = self.plan = None
                if P and P["incheiat"] and P["noaptea"] == self.noaptea():
                    break
                if P is None or P["incheiat"]:
                    if not self.incape("simt"):
                        break
                    self.cazute, self.incercate, self.amanate = {}, {}, set()
                    P = self.plan_nou()
                P["cod"] = self.cod
                if not self.merge(self.sarcini()):
                    return self.capat or OPRITA
                self.incheie()
            self.stare("gata pentru noaptea asta", "gata")
            return GATA
        except Exception as e:
            self.motiv_oprire = f"a căzut: {type(e).__name__}: {str(e)[:160]}"
            if self.plan and not self.plan["incheiat"]:
                self.plan.setdefault("caderi", []).append(self.motiv_oprire[9:])
                self.scrie_planul()
            raise
        finally:
            self.opreste()
            if self.motiv_oprire:
                self.stare(f"oprită: {self.motiv_oprire}; se reia de unde a rămas", "oprita")

    def schimbat(self, P) -> str:
        """De ce nu se mai poate termina planul început: codul nou dă alte rânduri, sau pe viu e între timp alt campion decât cel cu care se măsoară copiii lui. „” = e bun."""
        l, t = self.lipsuri()
        if len(P.get("caderi", ())) >= CADERI:
            return f"a căzut de {CADERI} ori ({P['caderi'][-1]})"
        if P["cod"] != self.cod and (t or l):
            return "s-au schimbat intrările simțurilor"
        alti = [NUME[i] for i, nr in P["campioni"].items() if self.F.linia(i)["campion"] not in (nr, *P["copii"].get(i, ())) and i in SIMTURI]
        return f"pe viu e alt model ({', '.join(alti)})" if alti else ""

    def incheie(self):
        """Planul s-a închis: ce a rămas nefăcut trece în planul următor, dosarele copiilor pleacă."""
        P, F = self.plan, self.F
        for i, L in P["copii"].items():
            if i not in P["judecate"]:                       # linia nu a ajuns la judecată (părintele nu s-a putut face, nu are ce lega): copiii ei așteaptă, nenumărați
                for nr in L:
                    if F.nod(i, nr)["stare"] not in ("cazut", "asteapta"):
                        F.nod(i, nr)["stare"] = "asteapta"
        for f in (self.N / "copii").iterdir():
            sterge(f)
        P["incheiat"] = int(self.ceas())
        F.scrie()
        self.scrie_planul()

    # ---------- pentru pagină și Dirijor ----------
    def stare(self, text=None, cum="merge"):
        """`noapte/stare.json`: ce face acum, ce s-a schimbat azi-noapte, arborele. cum: „merge”, „gata”, „oprita”."""
        self.t_stare = acum = self.ceas()
        F, P = self.F, self.plan or {}
        la, azi, randuri = [], [], []
        for n, m in self.merg.items():
            q = self.S_.get(n, {})
            if q.get("nr") is not None:
                x = F.nod(q["linie"], q["nr"])
                la.append({"creier": q["linie"], "nr": q["nr"], "text": x["om"], "de_la": int(m["t"])})
        for i, l in F.d["linii"].items():
            for x in l["noduri"].values():
                if x.get("duel") and x["nr"] in (P.get("copii") or {}).get(i, ()) or (x["stare"] == "cazut" and x["nr"] in (P.get("copii") or {}).get(i, ())):
                    azi.append({"t": int(x.get("pus_la") or P.get("facut_la") or acum), "creier": i, "nr": x["nr"], "schimbat": x["om"], "castigat": x["stare"] in ("campion", "castigat"), "motiv": x["motiv"], **({"eroare": x["motiv"]} if x["stare"] == "cazut" else {})})
        for r in [r for r in citeste(self.N / "intoarceri.json") or [] if acum - r["t"] < ZI]:
            randuri.append(f"{NUME.get(r['creier'], r['creier'])}: s-a întors părintele ({r['motiv']})")
        for i, v in (P.get("puse") or {}).items():
            if v.get("nr") is not None:
                randuri.append(f"{NUME[i]}: pe viu, copilul {v['nr']} ({F.nod(i, v['nr'])['om'][:140]})" + (f", în umbră: {(F.linia(i).get('pe_viu') or {}).get('motiv')}" if (F.linia(i).get("pe_viu") or {}).get("stare") == "umbra" else ""))
        S = self.S_
        text = text or (("învață " + ", ".join(f"{NUME[x['creier']]}: copilul {x['nr']} ({x['text'][:80]})" for x in la)) if la else "pregătește datele" if any(m["tip"] in ("date", "unire", "randuri_lume", "zile") for m in self.merg.values())
                        else "judecă" if self.merg else f"tace: {self.tace}" if self.tace else "lucrează")
        try:
            scrie(self.N / "stare.json", {"versiune": 2, "t": int(acum), "noaptea": P.get("noaptea"), "stare": cum, "text": text, "la_lucru": la, "gata": sum(self.inchisa(n) for n in S), "din": len(S), "copii_azi": len(azi), "schimbari_azi": sum(x["castigat"] for x in azi),
                                          "azi_noapte": randuri or ["Niciun copil nu și-a întrecut părintele."] if P.get("incheiat") else randuri, "ultimele": azi[-20:], "sarite": self.sarite, "linii": F.pentru_pagina()})
        except OSError:
            pass
