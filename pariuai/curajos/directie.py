"""Jucătorul „Direcția”: pozițiile pe zile ale surselor dovedite, duse la mărimea convingerii. Bani virtuali.

De unde știe încotro: citește, numai pentru citire, registrul Contului AI (`date/cont_ai/cont_ai.db`), unde fiecare sursă are cartea ei de exercițiu. Nu recalculează nimic și nu atinge Contul AI, care
rămâne martorul prudent. Dacă registrul lipsește sau alegerea e mai veche de 3 zile, jucătorul nu ține nimic.

Cât pune (hotărât după studiul din 25.12.2026, s_convingere/livrare/README.md):
  * patru surse, două familii la risc egal: trendul (Bitcoin și Ethereum, plus primele 40 de piețe) și modelele zilnice (modelul 2 și modelul A). Finanțarea nu aduce nimic în plus, deci nu intră;
  * tăria semnalului schimbă mărimea numai unde s-a văzut în câștig: la modelul 2 întreg, la modelul A pe jumătate, la trenduri deloc (risc egal pe poziție);
  * mărimea totală: contul oscilează pe zi cât cere treapta de îndrăzneală (Kelly × puterea cinstită 0,66 pe an), socotit la fiecare oră din riscul pozițiilor de acum;
  * riscul scris la o poziție = cât pierde contul dacă ea merge contra cu 2 abateri în 7 zile. Nu are stop: studiul stopurilor a arătat că strică; iese când sursa se întoarce.

Mută numai ce a ieșit din bandă, cu ordine care așteaptă 15 minute, apoi intră imediat. Votul orar al aplicației nu hotărăște nimic; se notează numai ce ar fi adus dacă l-am fi ascultat la intrare."""
from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import deque
from contextlib import closing
from pathlib import Path

import numpy as np

from ..cont_ai import plan, ponderi
from ..cont_ai.cont import Cont
from . import convingere
from .jucator import Jucator as Baza, Tinta

ZI_S, ORA_S = 86_400, 3_600
BAZA = 10_000.0                                              # cărțile de exercițiu ale Contului AI au mereu 10.000 USD
PUTERE, NESIGURANTA, PUTERE_MAX = 0.66, 0.28, 1.0            # puterea cinstită a direcției pe an (judecătorul, 25.12.2026) și nesiguranța ei; rezultatele vii o mută încet, cel mult până la 1
ORIZONT_ZILE = 7
ZILE_RISC = 60
BANDA, BANDA_BRUT, PRAG_USD = 0.30, 0.10, 25.0               # o poziție se mută numai dacă e la peste 30% de țintă și diferența e de cel puțin 25 USD; expunerea întreagă, la peste 10%
MINUT = 20                                                   # verificarea orară, după minutele aglomerate ale aplicației
VECHI_S = 3 * ZI_S
PARTE_VOLUM = 0.01                                           # o poziție: cel mult 1% din volumul zilnic al pieței
SPREAD_MAX_PB, VOLUM_MIN_USD = 60.0, 50_000.0                # aceleași reguli de intrare ca la Contul AI
ASTEPTARE_MS = 900_000
ORE_VOT = 6
SOC_LONG, SOC_SHORT = 6.5, 5.0                               # o zi ca 10.10.2025, în abateri zilnice
TINTA_VOL = 0.15                                             # numai raportul dintre surse contează; mărimea totală se pune după

# tarie: cât contează tăria semnalului la mărime. castig: câștigul net pe unitatea de risc în 7 zile, a + b × tăria (media 1), măsurat pe pozițiile adevărate 2018–2026 și micșorat după câți ani îl susțin; abatere: a lui.
SURSE = {
    "trend_btc_eth": {"nume": "Trend Bitcoin și Ethereum", "familie": "trend", "tarie": 0.0, "castig": (0.124, 0.0), "abatere": 1.15},
    "trend_saptamanal": {"nume": "Trend săptămânal", "familie": "trend", "tarie": 0.0, "castig": (0.06, 0.0), "abatere": 1.14},
    "model2": {"nume": "Modelul zilnic 2", "familie": "model", "tarie": 1.0, "castig": (-0.01, 0.015), "abatere": 1.15},
    "model": {"nume": "Modelul zilnic A", "familie": "model", "tarie": 0.5, "castig": (0.02, 0.0), "abatere": 1.13},
}


# ---------------------------------------------------------------- funcții pure
def tarii(sursa: str, motive: dict, ponderi_: dict, vol: dict) -> dict:
    """Tăria semnalului pe fiecare piață ținută de o sursă. La trenduri: cât de unite sunt cele 4 ferestre (1 = toate, 0,5 = 3 din 4). La modele: față de media pozițiilor (1 = obișnuită).
    Se citește din motivul scris de sursă în registru; dacă lipsește, 1 la trenduri și riscul poziției la modele."""
    o = {}
    if sursa in ("trend_btc_eth", "trend_saptamanal"):
        for p in ponderi_:
            m = re.search(r"(\d+) din (\d+) ferestre", motive.get(p) or "")
            x = abs(2 * int(m[1]) / int(m[2]) - 1) if m and int(m[2]) else 1.0
            o[p] = x or 1.0
        return o
    for p, w in ponderi_.items():
        m = re.search(r"Locul (\d+) din (\d+)", motive.get(p) or "") if sursa == "model" else None
        o[p] = abs(int(m[1]) - (int(m[2]) + 1) / 2) if m else (None if sursa == "model" else abs(w) * vol.get(p, 0.05))
    x = [v for v in o.values() if v]
    med = sum(x) / len(x) if x else 1.0
    return {p: (v / med if v else 1.0) for p, v in o.items()}


def dupa_tarie(sursa: str, w: dict, x: dict) -> dict:
    """Ponderile sursei, cu tăria lăsată numai cât a dovedit studiul. Regula trendurilor înmulțește cu tăria: aici se scoate (0,75 = tăria lor obișnuită, ca expunerea medie să rămână aceeași).
    Regula modelului 2 o are deja înăuntru, întreagă; modelul A pune risc egal, deci primește jumătate din ea."""
    if sursa in ("trend_btc_eth", "trend_saptamanal"):
        return {p: v * 0.75 / x[p] for p, v in w.items()}
    if sursa == "model":
        t = SURSE[sursa]["tarie"]
        return {p: v * (1 - t + t * x[p]) for p, v in w.items()}
    return dict(w)


def multiplicatori(randamente: dict) -> dict:
    """Cât din fiecare sursă: risc egal pe familii, apoi în familie, din randamentele ultimelor 60 de zile (funcția înghețată a Contului AI). randamente: {sursa: [randamentul zilei sau NaN]}, aliniate, ultima = ieri."""
    ids = list(randamente)
    R = np.array([randamente[s] for s in ids], float).T
    m = ponderi.tinta(R, [SURSE[s]["familie"] for s in ids], [1.0] * len(ids), TINTA_VOL)
    return {s: float(x) for s, x in zip(ids, m)}


def riscul(poz: dict, zile: dict, vol: dict) -> float:
    """Oscilația pe zi (fracție din cont) a unor poziții date ca fracții din cont: cum ar fi mers ele în ultimele 60 de zile (80%), plus riscul fiecăreia luat separat (20%), ca o potrivire întâmplătoare să nu le ascundă.
    O piață fără istoric se socotește ca și cum s-ar mișca odată cu toate celelalte, contra noastră: lipsa datelor nu are voie să mărească pozițiile."""
    k, fara = [p for p in poz if poz[p] and p in zile], sum(abs(x) * vol.get(p, 0.05) for p, x in poz.items() if p not in zile)
    if not k:
        return fara
    w = np.array([poz[p] for p in k])
    x = np.nan_to_num(np.array([zile[p] for p in k])).T @ w
    v = np.array([vol.get(p, 0.05) for p in k])
    return float(math.sqrt(0.8 * x.var() + 0.2 * float(((w * v) ** 2).sum()))) + fara


def tinte(carti: dict, tarie: dict, m: dict, zile: dict, vol: dict, volum: dict, valoare: float, indrazneala: int, putere: float = PUTERE, loc_usd: float | None = None, oprite=()) -> dict:
    """Pozițiile dorite acum. carti: {sursa: {piata: pondere}} din registru; tarie: la fel, tăriile; m: multiplicatorii; zile: {piata: randamentele ultimelor 60 de zile}; vol: volatilitatea pe zi; volum: USD pe zi.
    Întoarce {"usd": {piata: USD cu semn}, "risc_zi" (fracție), "brut", "taiat_de": None | "levier", "lichiditate": [piețe tăiate], "surse": {piata: {sursa: parte cu semn}}}."""
    ind = min(max(int(indrazneala), 1), 5)
    T, din = {}, {}
    for s, w in carti.items():
        for p, x in dupa_tarie(s, w, tarie[s]).items():
            if p not in oprite and x and m.get(s, 0.0):
                T[p] = T.get(p, 0.0) + m[s] * x
                din.setdefault(p, {})[s] = m[s] * x
    sg = riscul(T, zile, vol)
    gol = {"usd": {}, "risc_zi": 0.0, "brut": 0.0, "taiat_de": None, "lichiditate": [], "surse": {}}
    if sg <= 0 or valoare <= 0 or putere <= 0:
        return gol
    k, taiat = convingere.oscilatie_zi(putere, ind) / sg, None
    plafon = min(convingere.PLAFON_BRUT[ind] * valoare, math.inf if loc_usd is None else max(loc_usd, 0.0))
    brut = k * sum(map(abs, T.values())) * valoare
    if brut > plafon:
        k, taiat = k * plafon / brut, "levier"
    usd, subtiri = {}, []
    for p, x in T.items():
        u, lim = k * x * valoare, PARTE_VOLUM * volum.get(p, 0.0)
        if abs(u) > lim:
            u = math.copysign(lim, u)
            subtiri.append(p)
        usd[p] = u
    return {"usd": usd, "risc_zi": riscul({p: u / valoare for p, u in usd.items()}, zile, vol), "brut": sum(map(abs, usd.values())), "taiat_de": taiat, "lichiditate": sorted(subtiri), "surse": din}


def mutari(dorit: dict, tinut: dict, banda: float = BANDA, prag: float = PRAG_USD) -> dict:
    """{piata: poziția nouă}: numai ce a ieșit din bandă, ce s-a întors și ce nu mai e dorit. Când se mută, merge până la țintă.
    Dacă expunerea întreagă e la peste 10% de cea dorită (contul a scăzut sau a crescut repede), banda se strânge la 10%: levierul nu are voie să fugă în sus după o pierdere."""
    a, b = sum(map(abs, dorit.values())), sum(map(abs, tinut.values()))
    if b and abs(a / b - 1) > BANDA_BRUT:
        banda = min(banda, BANDA_BRUT)
    o = {}
    for p in set(dorit) | set(tinut):
        d, h = dorit.get(p, 0.0), tinut.get(p, 0.0)
        if d == h or (abs(d) < prag and not h):
            continue
        if abs(d) < prag:
            d = 0.0
        if d == 0 or h == 0 or abs(d - h) >= max(banda * abs(d), prag):
            o[p] = d
    return o


def soc_10_10(usd: dict, vol: dict) -> float:
    """Câți USD ar aduce (+) sau ar lua (−) o zi ca 10.10.2025, la clipa ei cea mai rea, din pozițiile date: ce e LONG cade 6,5 abateri zilnice, ce e SHORT câștigă numai 5, cel mult 80% din preț.
    Formula simplă merge împreună cu mișcările adevărate de atunci (corelație 0,92 pe pozițiile a 1.625 de zile, aceeași pierdere medie)."""
    return sum(-u * min(SOC_LONG * vol.get(p, 0.05), 0.8) if u > 0 else -u * min(SOC_SHORT * vol.get(p, 0.05), 0.8) for p, u in usd.items())


def siguranta_pozitiei(sens: int, surse: dict, tarie: dict) -> tuple:
    """(câștigul așteptat pe unitatea de risc în 7 zile, abaterea lui) al unei poziții nete. surse: {sursa: parte cu semn}. În aceeași familie nu se adună (cele două trenduri spun aproape același lucru): se ia cel mai tare; familiile se adună."""
    f = {}
    for s, x in surse.items():
        a, b = SURSE[s]["castig"]
        g = math.copysign(1, x) * sens * (a + b * tarie.get(s, 1.0))
        q = f.setdefault(SURSE[s]["familie"], [])
        q.append(g)
    return sum(max(q, key=abs) for q in f.values()), max(SURSE[s]["abatere"] for s in surse) if surse else 1.15


# ---------------------------------------------------------------- citirea Contului AI (numai citire)
def _ro(cale):
    return closing(sqlite3.connect(Path(cale).resolve().as_uri() + "?mode=ro", uri=True, timeout=0.3))


def randuri(cale, dupa: int) -> list:
    """Rândurile registrului de după numărul dat: [(nr, la, tip, date)]."""
    with _ro(cale) as c:
        return [(nr, la, tip, json.loads(d)) for nr, la, tip, d in c.execute("SELECT nr, la, tip, date FROM evenimente WHERE nr > ? ORDER BY nr", (dupa,))]


def zilele(cale, piete, zi: int) -> dict:
    """{piata: randamentele zilnice ale ultimelor 60 de zile încheiate înainte de `zi`}; o zi lipsă = 0 mișcare."""
    o = {}
    with _ro(cale) as c:
        for p in piete:
            b = dict(c.execute("SELECT zi, c FROM bare WHERE sim = ? AND zi >= ? AND zi < ?", (p, zi - ZILE_RISC - 1, zi)))
            r = [b[z] / b[z - 1] - 1 if b.get(z) and b.get(z - 1) else math.nan for z in range(zi - ZILE_RISC, zi)]
            if sum(map(math.isfinite, r)) >= 15:
                o[p] = np.clip(np.nan_to_num(np.array(r)), -0.5, 0.5)
    return o


def randamente_surse(cont: Cont, zi: int, istoric: dict) -> dict:
    """Randamentele zilnice ale surselor până ieri: istoricul înghețat al Contului AI, apoi zilele de exercițiu din registru."""
    ids = [s for s in SURSE if s in istoric and s in cont.umbra]
    z0 = min(istoric[s]["de_la"] for s in ids)
    o = {}
    for s in ids:
        x, L = np.full(max(zi - z0, 1), np.nan), istoric[s]["net"]
        i = istoric[s]["de_la"] - z0
        n = min(len(L), len(x) - i)
        x[i:i + n] = L[:n]
        for z, r in cont.randamente(s):
            if z0 <= z < zi:
                x[z - z0] = r
        o[s] = x
    return o


class Directia(Baza):
    id, nume = "directia", "Direcția"

    def __init__(self, piete, dosar, config):
        super().__init__(piete, dosar, config)
        d = Path((config or {}).get("date") or Path(dosar).parent)
        self.registru, self.bare, self.voturi, self.contracte = d / "cont_ai" / "cont_ai.db", d / "cont_ai" / "piete.db", d / "memorie.db", d / "cont_ai" / "contracte.json"
        self.istoric = json.loads((Path(plan.__file__).with_name("istoric_surse.json")).read_text(encoding="utf-8"))
        self.cont_ai, self.eroare, self.alegerea = Cont(), None, None
        self.zi_risc, self.zile, self.m = None, {}, {}
        self.cerute, self.detalii, self.ora_facuta, self.treapta = {}, {}, None, None
        self.de_facut = True                                 # e ceva de socotit: alegere nouă, treaptă nouă, ora de verificare
        self.in_lucru: dict = {}                             # {piata: [când am cerut, cât]}, până ajunge poziția la țintă
        self.cal = convingere.Calibrare()
        self.zise: deque = deque()                           # ce am zis despre fiecare poziție, până se împlinesc 7 zile
        self.zi_zisa = None
        self.zile_mele: list = []                            # [randamentul zilei / oscilația cerută]: din ele se corectează puterea
        self.ieri = None                                     # [ziua, netul meu, valoarea contului, oscilația cerută]
        self.vot, self.vot_t, self.vot_viu, self.vot_zile = {}, 0, [], {}
        self.t = 0

    # ---------- legătura cu gazda ----------
    def _calibrare(self):
        return getattr(self.gazda, "calibrare", None) or self.cal

    def _pret(self, pf):
        p = self.piete.get(pf)
        return (p.marcaj or p.mijloc) if p is not None else None

    def _tinut(self) -> dict:
        """{piata: USD cu semn} din pozițiile mele de acum."""
        o = {}
        for (j, pf), x in self.gazda.cont.poz.items():
            if j == self.id and x.cant:
                o[pf] = x.cant * (self._pret(pf) or x.mediu)
        return o

    @property
    def putere(self) -> float:
        """0,66 mutată încet de rezultatele vii: după un an întreg ele cântăresc circa 7%."""
        x = self.zile_mele
        if len(x) < 5:
            return PUTERE
        m = sum(x) / len(x)
        sd = max(math.sqrt(sum((v - m) ** 2 for v in x) / (len(x) - 1)), 0.5)
        return min(max(convingere.putere_an(m, sd, len(x), PUTERE, NESIGURANTA), 0.0), PUTERE_MAX)

    def cerere(self) -> dict | None:
        """Ce aș vrea la mărimea mea, pentru `convingere.imparte`: gazda îmi dă înapoi `gazda.loc["directia"]` = câți USD de expunere am voie."""
        if not self.detalii:
            return None
        b, v = self.detalii["brut_dorit"], self.gazda.cont.valoare
        risc = self.detalii["risc_dorit"] * v
        return {"jucator": self.id, "brut_usd": b, "pierdere_soc_usd": max(-self.detalii["soc_dorit"], 0.0), "castig_zi_usd": self.putere / math.sqrt(convingere.AN) * risc,
                "castig_studiu_usd": PUTERE / math.sqrt(convingere.AN) * risc, "abatere_zi_usd": risc, "nesiguranta": NESIGURANTA / PUTERE}      # rândul acesta îl citește numai casierul

    # ---------- citirea ----------
    def _citeste(self) -> bool:
        """Aduce rândurile noi din registrul Contului AI. True dacă a venit o alegere nouă. O eroare păstrează ce știam."""
        if not self.registru.exists():
            self.eroare = "Contul AI nu e pornit: de la el vin direcțiile"
            return False
        try:
            R = randuri(self.registru, self.cont_ai.nr)
            if not R and self.cont_ai.nr and not randuri(self.registru, self.cont_ai.nr - 1):       # registrul a fost înlocuit cu unul mai scurt
                self.cont_ai, R = Cont(), randuri(self.registru, 0)
            for r in R:
                self.cont_ai.aplica(*r)
        except (sqlite3.Error, OSError):
            return False                                     # ocupat o clipă: se reia la minutul următor
        except Exception as ex:  # noqa: BLE001 — un rând pe care versiunea asta nu-l cunoaște: rămâne ce știam, iar după 3 zile se iese
            self.eroare = f"registrul Contului AI nu se poate citi ({type(ex).__name__})"
            return False
        self.eroare = None
        nou = self.cont_ai.ultima != self.alegerea
        self.alegerea = self.cont_ai.ultima
        return nou and self.alegerea is not None

    def _riscuri(self, zi, piete) -> bool:
        """O dată pe zi (și când apare o piață nouă): mișcările ultimelor 60 de zile și multiplicatorii surselor. False dacă baza Contului AI e ocupată chiar acum."""
        if self.zi_risc != zi:
            self.zile = {}
        lipsa = [p for p in piete if p not in self.zile]
        if lipsa and self.bare.exists():
            try:
                self.zile.update(zilele(self.bare, lipsa, zi))
            except sqlite3.Error:
                return False
        if self.zi_risc != zi or not self.m:
            self.m, self.zi_risc = multiplicatori(randamente_surse(self.cont_ai, zi, self.istoric)), zi
        return True

    def _scoase(self, zi) -> set:
        try:
            C = json.loads(self.contracte.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            C = {}
        return {p for p in {q for s in SURSE for q in self.cont_ai.umbra.get(s, {"u": {}})["u"]} if plan.e_scoasa(p, C.get(p), zi)}

    # ---------- socoteala ----------
    def socoteste(self, t_ms: int) -> list | None:
        """Pozițiile dorite acum și ce trebuie mutat; None dacă datele nu se pot citi chiar acum (se reia peste un minut)."""
        self.t, zi, A, v = t_ms, t_ms // 1000 // ZI_S, self.cont_ai, self.gazda.cont.valoare
        tinut = self._tinut()
        vechi = self.alegerea is None or t_ms - self.alegerea > VECHI_S * 1000
        surse = [] if vechi else [s for s in SURSE if s in A.umbra and A.umbra[s]["u"] and A.surse.get(s, {}).get("stare") != "oprita"]
        if not surse:
            self.detalii, self.cerute = {}, {}
            self.in_lucru.clear()
            return [self._cere(p, 0.0, "Se închide: direcțiile nu mai sunt proaspete.") for p in tinut]
        info = A.piete
        vol, volum = {p: (x.get("vol") or 0.05) for p, x in info.items()}, {p: (x.get("volum") or 0.0) for p, x in info.items()}
        carti = {}
        for s in surse:
            w = {}
            for p, u in A.umbra[s]["u"].items():
                pret = self._pret(p) or A.pret.get(p)
                if pret and u and p in self.piete:
                    w[p] = u * pret / BAZA
            carti[s] = w
        if not self._riscuri(zi, {p for w in carti.values() for p in w}):
            return None
        tarie = {s: tarii(s, A.motive.get(s, {}), w, vol) for s, w in carti.items()}
        ind, loc = int(self.gazda.indrazneala), (getattr(self.gazda, "loc", None) or {}).get(self.id)
        oprite = self._scoase(zi)
        D = tinte(carti, tarie, self.m, self.zile, vol, volum, v, ind, self.putere, None, oprite)
        cerut = {"brut_dorit": D["brut"], "risc_dorit": D["risc_zi"], "soc_dorit": soc_10_10(D["usd"], vol)}
        if loc is not None and loc < D["brut"]:
            D = tinte(carti, tarie, self.m, self.zile, vol, volum, v, ind, self.putere, loc, oprite)
        for p in list(D["usd"]):                             # pe o piață cu spread mare sau volum mic nu se intră și nu se adaugă, numai se micșorează
            q, h = self.piete[p], tinut.get(p, 0.0)
            if (getattr(q, "spread_pb", None) or 0.0) > SPREAD_MAX_PB or volum.get(p, 0.0) < VOLUM_MIN_USD:
                D["usd"][p] = 0.0 if D["usd"][p] * h <= 0 else math.copysign(min(abs(D["usd"][p]), abs(h)), h)
        self.detalii = {**D, **cerut, "tarie": tarie, "vol": vol, "oprite": sorted(oprite), "soc": soc_10_10(D["usd"], vol), "levier": sum(map(abs, D["usd"].values())) / v if v > 0 else 0.0}
        M = mutari(D["usd"], tinut)
        self.cerute = {p: u for p, u in self.cerute.items() if p in D["usd"] and u}
        return [self._cere(p, u) for p, u in sorted(M.items())]

    def _fisa(self, p, usd) -> dict:
        """Ce se scrie la o poziție: siguranța adevărată, riscul, levierul, de ce."""
        D, v = self.detalii, self.gazda.cont.valoare
        S, sens = D["surse"].get(p, {}), 1 if usd > 0 else -1
        g, ab = siguranta_pozitiei(sens, S, {s: D["tarie"][s].get(p, 1.0) for s in S})
        s7 = D["vol"].get(p, 0.05) * math.sqrt(ORIZONT_ZILE) * 1e4
        brut = convingere.siguranta(g, ab)
        q = self.piete[p]
        im, mm = q.marja(abs(usd), int(self.gazda.indrazneala) >= 5) if hasattr(q, "marja") else (0.1, 0.05)
        tot = sum(map(abs, S.values()))
        motive = [f"{SURSE[s]['nume']}: {self.cont_ai.motive.get(s, {}).get(p) or 'ține poziția.'}" for s, x in sorted(S.items(), key=lambda a: -abs(a[1])) if x * sens > 0 and x * sens >= 0.2 * tot]
        contra = [SURSE[s]["nume"] for s, x in S.items() if x * sens < 0]
        if contra:
            motive.append(f"Invers spune: {', '.join(contra)}.")
        elif brut < 0.5:
            motive.append("Singură nu ar merita: ține echilibrul dintre LONG și SHORT.")
        return {"siguranta_pct": round(100 * self._calibrare().siguranta(self.id, brut), 1), "siguranta_bruta_pct": 100 * brut, "mu_pb": g * s7, "sd_pb": ab * s7,
                "risc_pct": round(100 * abs(usd) * 2 * s7 / 1e4 / v, 2) if v > 0 else None, "levier": round(convingere.levier_sigur(None, s7, mm, 1 / im), 1), "de_ce": " ".join(motive)[:400]}

    def _cere(self, p, usd, de_ce=None) -> Tinta:
        f = self._fisa(p, usd) if usd else {"siguranta_pct": None, "risc_pct": None, "levier": None, "de_ce": de_ce or self._de_ce_iese(p)}
        if usd and self.cerute.get(p, 0.0) * usd <= 0:
            self._noteaza_vot(p, 1 if usd > 0 else -1)
        self.cerute[p] = usd
        self.in_lucru[p] = [self.t, usd]
        return Tinta(self.id, p, usd, t_ms=self.t, intrare="asteptare", valabil_ms=ASTEPTARE_MS, insista=True, prag_usd=10.0, siguranta_pct=f["siguranta_pct"], risc_pct=f["risc_pct"], levier=f["levier"],
                     stop_pb=None, orizont_s=ORIZONT_ZILE * ZI_S, de_ce=f["de_ce"])

    def _tine(self, t_ms) -> list:
        """O poziție ajunsă la țintă (sau rămasă sub ea după 20 de minute) se ține așa cum e: gazda socotește ținta în USD, deci fără asta ar cumpăra și ar vinde câțiva dolari la fiecare mișcare de preț.
        De aici încolo numai verificarea orară o mută, când iese din bandă."""
        o, tinut = [], self._tinut() if self.in_lucru else {}
        for p, (t, usd) in list(self.in_lucru.items()):
            h = tinut.get(p, 0.0)
            if abs(h - usd) <= max(15.0, 0.02 * abs(usd)) or t_ms - t > ASTEPTARE_MS + 300_000:
                del self.in_lucru[p]
                if h:
                    o.append(Tinta(self.id, p, h, t_ms=t_ms, intrare="asteptare", valabil_ms=ASTEPTARE_MS, insista=False, prag_usd=max(BANDA * abs(h), PRAG_USD), orizont_s=ORIZONT_ZILE * ZI_S))
        return o

    def _de_ce_iese(self, p) -> str:
        if p in self.detalii.get("oprite", ()):
            return "Se închide: piața e anunțată pentru scoatere."
        for s in SURSE:
            m = self.cont_ai.motive.get(s, {}).get(p)
            if m:
                return f"{SURSE[s]['nume']} nu o mai ține. {m}"[:300]
        return "Nicio sursă nu o mai ține."

    # ---------- ceasul ----------
    def la_minut(self, t_ms: int) -> list:
        self.t = t_ms
        nou = self._citeste()
        ora, minut = t_ms // 3_600_000, t_ms // 60_000 % 60
        self._voturi(t_ms)
        self._ziua(t_ms)
        tine = self._tine(t_ms)
        self.de_facut |= nou or self.treapta != int(self.gazda.indrazneala) or self.ora_facuta is None or (minut >= MINUT and self.ora_facuta != ora)
        o = self.socoteste(t_ms) if self.de_facut else None
        if o is None:
            return tine
        self.de_facut, self.ora_facuta, self.treapta = False, ora if minut >= MINUT else ora - 1, int(self.gazda.indrazneala)
        self._zise(t_ms)
        return tine + o                                      # dacă o poziție se mută din nou chiar acum, contează ultima cerere

    def viata_noua(self, t_ms: int):
        """Contul a renăscut: gazda a închis tot; la minutul următor se intră din nou, la mărimea contului nou."""
        self.cerute, self.in_lucru, self.ora_facuta, self.ieri, self.vot_viu = {}, {}, None, None, []

    def _ziua(self, t_ms):
        """O dată pe zi: ce am câștigat ieri față de oscilația cerută (din asta se corectează puterea)."""
        zi, C = t_ms // 1000 // ZI_S, self.gazda.cont
        if self.ieri is None or self.ieri[0] != zi:
            net = C.net_jucator(self.id)
            if self.ieri is not None and zi - self.ieri[0] == 1 and self.ieri[2] > 0 and self.ieri[3] > 0:
                self.zile_mele = (self.zile_mele + [(net - self.ieri[1]) / self.ieri[2] / self.ieri[3]])[-730:]
            self.ieri = [zi, net, C.valoare, self.detalii.get("risc_zi", 0.0)]
        elif not self.ieri[3]:
            self.ieri[3] = self.detalii.get("risc_zi", 0.0)

    # ---------- ce am zis și ce a ieșit ----------
    def _zise(self, t_ms):
        """O dată pe zi, după alegere: siguranța spusă a fiecărei poziții; după 7 zile se compară cu prețul de atunci (minus dus-întors 12 pb)."""
        zi = t_ms // 1000 // ZI_S
        while self.zise and t_ms - self.zise[0]["t"] >= ORIZONT_ZILE * ZI_S * 1000:
            r = self.zise.popleft()
            pret = self._pret(r["p"])
            if pret and t_ms - r["t"] < (ORIZONT_ZILE + 2) * ZI_S * 1000:
                self._calibrare().noteaza(self.id, r, r["s"] * (pret / r["pret"] - 1) * 1e4 - 12.0, greutate=r["g"])
        if self.zi_zisa == zi or not self.detalii.get("usd"):
            return
        self.zi_zisa, k = zi, [(p, u) for p, u in self.detalii["usd"].items() if u and self._pret(p)]
        g = min(1.0, 10 / max(len(k), 1) / ORIZONT_ZILE)     # pozițiile unei zile câștigă și pierd împreună, iar zilele se suprapun: toate la un loc cântăresc cât circa 1,5 rezultate pe zi
        for p, u in k:
            f = self._fisa(p, u)
            self.zise.append({"t": t_ms, "p": p, "s": 1 if u > 0 else -1, "pret": self._pret(p), "g": round(g, 5), **{a: round(f[a], 2) for a in ("siguranta_pct", "siguranta_bruta_pct", "mu_pb", "sd_pb")}})

    # ---------- votul orar: numai notat ----------
    def _noteaza_vot(self, p, sens):
        pret = self._pret(p)
        if pret and p in self.vot:
            self.vot_viu.append({"t": self.t, "p": p, "s": sens, "pret": pret, "contra": self.vot[p] * sens < 0})

    def _voturi(self, t_ms):
        """La ora nouă citește votul ansamblului (numai citire) și închide intrările notate: contra noastră = am fi așteptat până se întoarce, cel mult 6 ore."""
        if t_ms - self.vot_t < ORA_S * 1000 or not self.voturi.exists():
            return
        try:
            with _ro(self.voturi) as c:
                ts = c.execute("SELECT MAX(ts) FROM predictions WHERE ts > ? AND ts <= ?", (max(self.vot_t, t_ms - 3 * ORA_S * 1000), t_ms)).fetchone()[0]
                if not ts:
                    return
                L = c.execute("SELECT symbol, signal FROM predictions WHERE ts = ? AND voice = 'ansamblu'", (ts,)).fetchall()
        except sqlite3.Error:
            return
        if not L:
            return
        self.vot_t, self.vot = int(ts), {"PF_" + {"BTC": "XBT"}.get(s.split("/")[0], s.split("/")[0]) + "USD": float(x) for s, x in L if x is not None}
        ramase = []
        for x in self.vot_viu:
            pret, v = self._pret(x["p"]), self.vot.get(x["p"])
            gata = not x["contra"] or (t_ms > x["t"] and (v is None or v * x["s"] >= 0 or t_ms - x["t"] >= ORE_VOT * ORA_S * 1000))
            if not gata or not pret:
                if t_ms - x["t"] < 2 * ORE_VOT * ORA_S * 1000:
                    ramase.append(x)
                continue
            pb = x["s"] * (x["pret"] - pret) / x["pret"] * 1e4 if x["contra"] else 0.0
            z = self.vot_zile.setdefault(str(x["t"] // 1000 // ZI_S), [0, 0, 0.0])
            z[0] += 1
            z[1] += bool(x["contra"])
            z[2] += pb
            try:
                with (Path(self.dosar) / "directie_votul.jsonl").open("a", encoding="utf-8") as f:
                    f.write(json.dumps({**x, "pret_vot": pret, "la": t_ms, "castig_pb": round(pb, 2)}, ensure_ascii=False) + "\n")
            except OSError:
                pass
        self.vot_viu = ramase

    # ---------- ecran și repornire ----------
    def ecran(self) -> dict:
        D, n, vz = self.detalii, sum(z[0] for z in self.vot_zile.values()), self.vot_zile
        nr = lambda x, z=1: f"{x:.{z}f}".replace(".", ",")
        if self.eroare or not D:
            text = (self.eroare or "Aștept prima alegere a Contului AI") + ". Nu ține nimic."
        else:
            n_, x_ = len([u for u in D["usd"].values() if u]), round(D["soc"] / 50) * 50
            text = (f"{n_} {'poziție' if n_ == 1 else 'de poziții' if n_ % 100 >= 20 or n_ and n_ % 100 == 0 else 'poziții'} pe zile, după trend și după cele două modele. Expunere {nr(D['levier'])} × contul; oscilație calculată {nr(100 * D['risc_zi'])}% pe zi."
                    + f" O zi ca 10.10.2025 ar {'aduce' if x_ > 0 else 'lua'} acum circa {abs(x_):,.0f} USD.".replace(",", ".")
                    + (" Tăiată de plafonul contului." if D["taiat_de"] else "") + " Riscul scris la o poziție = pierderea la o mișcare contra de 2 abateri în 7 zile.")
        return {"text": text, "siguranta_verificata": self._calibrare().tabel(self.id), "putere_folosita": round(self.putere, 2), "treapta": self.treapta, "oscilatie_zi_pct": round(100 * D["risc_zi"], 2) if D else None,
                "soc_10_10_usd": round(D["soc"]) if D else None, "alegerea_la": self.alegerea, "surse": {s: round(x, 3) for s, x in self.m.items()},
                "votul_orar": {"zile": len(vz), "intrari": n, "amanate": sum(z[1] for z in vz.values()), "castig_pb_pe_intrare": round(sum(z[2] for z in vz.values()) / n, 1) if n else None,
                               "text": "Numai notat: ce ar fi adus dacă intrările ar fi așteptat votul orar. Intră în regulă abia după dovezi."}}

    def stare(self) -> dict:
        return {"versiune": 1, "cerute": self.cerute, "in_lucru": self.in_lucru, "treapta": self.treapta, "ora": self.ora_facuta, "cal": self.cal.stare(), "zise": list(self.zise), "zi_zisa": self.zi_zisa, "zile_mele": self.zile_mele, "ieri": self.ieri,
                "vot_viu": self.vot_viu, "vot_zile": self.vot_zile}

    def reia(self, d: dict):
        if (d or {}).get("versiune") != 1:
            return
        self.cerute, self.in_lucru, self.treapta = dict(d["cerute"]), {p: list(x) for p, x in d["in_lucru"].items()}, d["treapta"]
        self.zi_zisa, self.zile_mele, self.ieri = d["zi_zisa"], list(d["zile_mele"]), d["ieri"]
        self.zise, self.vot_viu, self.vot_zile = deque(d["zise"]), list(d["vot_viu"]), dict(d["vot_zile"])
        self.cal.reia(d["cal"])                              # ora nu se reia: la pornire se verifică tot, din pozițiile adevărate


JUCATOR = Directia
