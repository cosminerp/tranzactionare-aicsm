"""Jucătorul „Direcția”: pozițiile pe zile ale surselor dovedite, duse la mărimea convingerii. Bani virtuali.

De unde știe încotro: citește, numai pentru citire, registrul Contului AI (`date/cont_ai/cont_ai.db`), unde fiecare sursă are cartea ei de exercițiu. Nu recalculează nimic și nu atinge Contul AI, care
rămâne martorul prudent. Dacă registrul lipsește sau alegerea e mai veche de 3 zile, jucătorul nu ține nimic.

Cât pune (hotărât după studiul din 25.12.2026, s_convingere/livrare/README.md):
  * patru surse, două familii la risc egal: trendul (Bitcoin și Ethereum, plus primele 40 de piețe) și modelele zilnice (modelul 2 și modelul A). Finanțarea nu aduce nimic în plus, deci nu intră;
  * tăria semnalului schimbă mărimea numai unde s-a văzut în câștig: la modelul 2 întreg, la modelul A pe jumătate, la trenduri deloc (risc egal pe poziție);
  * mărimea totală: contul oscilează pe zi cât cere treapta de îndrăzneală (Kelly × puterea cinstită 0,66 pe an), socotit la fiecare oră din riscul pozițiilor de acum;
  * riscul scris la o poziție = cât pierde contul dacă ea merge contra cu 2 abateri în 7 zile. Nu are stop: studiul stopurilor a arătat că strică; iese când sursa se întoarce.

Mută numai ce a ieșit din bandă, cu ordine care așteaptă 15 minute, apoi intră imediat. Votul orar al aplicației nu hotărăște nimic; se notează numai ce ar fi adus dacă l-am fi ascultat la intrare.

Companiile (`companii.py`, 26.12.2026): perpetuele Kraken pe acțiuni și fonduri intră în trendul săptămânal ca monedele, dar la jumătate din mărimea lor. Pe istoricul 13.07.2022–23.12.2026, la aceeași expunere:
fără ele Sharpe 1,74 și cea mai rea zi −16,2%; întregi 1,65 și −15,8%; la jumătate 1,70 și −16,0%. Pragul scris dinainte (cel mult 0,05 mai puțin) l-au trecut numai la jumătate. Câștig nu aduc aproape deloc.

Opțiune, oprită: puține și mari (cererea lui Cosmin, 26.12.2026). `directia.json` în dosarul contului, {"cate": 10}, citit în fiecare minut; lipsă sau 0 = toate semnalele. Pe același istoric, la aceeași expunere:
    toate semnalele     +136% pe an, Sharpe 1,74, scădere maximă −52%, cea mai rea zi −16%, 11% șanse ca într-un an contul să treacă pe sub jumătate
    cele mai sigure 10   −11% pe an, Sharpe 0,68, scădere maximă −96%, cea mai rea zi −47%, 74% șanse (numai pe monede: +97%, 1,21, −78%, −35%, 67%)
De aceea nu e regula contului. Cum lucrează când e pornită (circa 3.000 USD pe poziție la un cont de 10.000):
  * tăria unui semnal = siguranța lui adevărată (câștigul așteptat pe unitatea de risc), cea scrisă pe ecran; la egalitate, riscul pe care îl pun sursele pe el;
  * o poziție rămâne cât semnalul ei e în primele 15 și nu și-a schimbat sensul; cel mult 6 din aceeași clasă (monede, companii) și cel mult 7 pe același sens;
  * suma urmează siguranța și cât de liniștită e piața, între 1.500 și 5.000 USD (la un cont mai mare de 10.000 cresc amândouă odată cu el); cel mult 1% din volumul pe 24 de ore al pieței, altfel se sare;
  * la o schimbare mare întâi se închide, apoi se deschide pe locul rămas liber: fiecare poziție se mută o singură dată, iar contul nu ține niciodată de două ori mai mult."""
from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter, deque
from contextlib import closing
from pathlib import Path

import numpy as np

from .. import minim
from ..analist.serviciu import scoruri
from ..cont_ai import instrumente, plan, ponderi
from ..cont_ai.cont import Cont
from ..model_zilnic import univers
from ..strateg import DIRECTIA_ORI, STRATEG_ORI
from . import convingere
from .companii import Companii
from .jucator import Jucator as Baza, Tinta
from .plasa_mare import cate as cate_sunt
from .strateg import Strateg

ZI_S, ORA_S = 86_400, 3_600
BAZA = 10_000.0                                              # cărțile de exercițiu ale Contului AI au mereu 10.000 USD
PUTERE, NESIGURANTA, PUTERE_MAX = 0.66, 0.28, 1.0            # puterea cinstită a direcției pe an (judecătorul, 25.12.2026) și nesiguranța ei; rezultatele vii o mută încet, cel mult până la 1
ORIZONT_ZILE = 7
ZILE_RISC = 60
BANDA, BANDA_BRUT, PRAG_USD = 0.30, 0.10, minim.MINIM / 2     # o poziție se mută numai dacă e la peste 30% de țintă și diferența e de cel puțin 100 USD; expunerea întreagă, la peste 10%
MINUT = 20                                                   # verificarea orară, după minutele aglomerate ale aplicației
VECHI_S = 3 * ZI_S
PARTE_VOLUM = 0.01                                           # o poziție: cel mult 1% din volumul zilnic al pieței
RISC_POZITIE, PESTE_PLAFON = 0.03, 1.1                       # vezi `cu_plafon`; o poziție ținută se taie când a ajuns la o zecime peste plafon
SPREAD_MAX_PB, VOLUM_MIN_USD = 60.0, 50_000.0                # aceleași reguli de intrare ca la Contul AI
ASTEPTARE_MS = 900_000
ORE_VOT = 6
SOC_LONG, SOC_SHORT = 6.5, 5.0                               # o zi ca 10.10.2025, în abateri zilnice
COMPANII = 0.5                                               # cu cât din mărimea unei monede intră o companie în trendul săptămânal (proba din 26.12.2026)
CATE, CATE_MAX = 0, 40                                       # câte poziții mari se țin (`directia.json`); 0 = toate semnalele, regula contului
RAMANE, PE_CLASA, PE_SENS = 1.5, 0.6, 0.7                    # la 10 poziții: rămâne în primele 15, cel mult 6 dintr-o clasă, cel mult 7 pe un sens
MARE_MIN, MARE_MAX = 1_500.0, 5_000.0                        # USD pe poziție, la un cont de 10.000
LOC_SCHIMB = 1.25                                            # cât poate trece expunerea peste cea dorită cât timp se schimbă pozițiile între ele
TINTA_VOL = 0.15                                             # numai raportul dintre surse contează; mărimea totală se pune după

# tarie: cât contează tăria semnalului la mărime. castig: câștigul net pe unitatea de risc în 7 zile, a + b × tăria (media 1), măsurat pe pozițiile adevărate 2018–2026 și micșorat după câți ani îl susțin; abatere: a lui.
SURSE = {
    "trend_btc_eth": {"nume": "Trend Bitcoin și Ethereum", "familie": "trend", "tarie": 0.0, "castig": (0.124, 0.0), "abatere": 1.15},
    "trend_saptamanal": {"nume": "Trend săptămânal", "familie": "trend", "tarie": 0.0, "castig": (0.06, 0.0), "abatere": 1.14},
    "model2": {"nume": "Modelul zilnic 2", "familie": "model", "tarie": 1.0, "castig": (-0.01, 0.015), "abatere": 1.15},
    "model": {"nume": "Modelul zilnic A", "familie": "model", "tarie": 0.5, "castig": (0.02, 0.0), "abatere": 1.13},
    "strateg": {"nume": "Strategul", "familie": "strateg", "tarie": 1.0, "castig": (-0.01, 0.018), "abatere": 1.08},      # nu trece prin multiplicatori: vezi `alatura`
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


def mutari(dorit: dict, tinut: dict, banda: float = BANDA, prag: float | None = None) -> dict:
    """{piata: poziția nouă}: numai ce a ieșit din bandă, ce s-a întors și ce nu mai e dorit. Când se mută, merge până la țintă.
    Dacă expunerea întreagă e la peste 10% de cea dorită (contul a scăzut sau a crescut repede), banda se strânge la 10%: levierul nu are voie să fugă în sus după o pierdere."""
    prag = PRAG_USD if prag is None else prag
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


def alatura(D: dict, w: dict, risc_zi: float, valoare: float, volum: dict, zile: dict, vol: dict, plafon: float = math.inf) -> dict:
    """Strategul lângă celelalte surse: ele la DIRECTIA_ORI din mărimea lor, el la mărimea lui, iar pe o piață rămâne o singură poziție, suma lor. w: {piața: partea din cont la un risc de 1 pe zi}; risc_zi: oscilația cerută pe zi.
    El nu e adus mereu la același risc, fiindcă tocmai asta știe: să țină mai puțin când e mai puțin sigur (cu mărimea readusă, câștigul din probă dispărea). Limita de 1% din volumul pieței și plafonul contului rămân."""
    usd, din, subtiri = {}, {}, set(D["lichiditate"])
    for p, u in D["usd"].items():
        T, usd[p] = sum(D["surse"][p].values()), DIRECTIA_ORI * u
        din[p] = {s: usd[p] * x / T for s, x in D["surse"][p].items()} if T else {}
    for p, x in w.items():
        a = STRATEG_ORI * risc_zi * valoare * x
        usd[p] = usd.get(p, 0.0) + a
        din.setdefault(p, {})["strateg"] = a
    for p, u in usd.items():
        lim = PARTE_VOLUM * volum.get(p, 0.0)
        if abs(u) > lim:
            usd[p] = math.copysign(lim, u)
            subtiri.add(p)
    brut, taiat = sum(map(abs, usd.values())), D["taiat_de"]
    if brut > plafon * valoare > 0:
        usd, taiat = {p: u * plafon * valoare / brut for p, u in usd.items()}, "levier"
    return {**D, "usd": usd, "risc_zi": riscul({p: u / valoare for p, u in usd.items()}, zile, vol) if valoare > 0 else 0.0, "brut": sum(map(abs, usd.values())), "taiat_de": taiat, "lichiditate": sorted(subtiri), "surse": din}


def plafon_usd(p: str, vol: dict, valoare: float) -> float:
    """Câți USD într-o piață înseamnă RISC_POZITIE din cont, la o mișcare contra de 2 abateri în 7 zile"""
    return RISC_POZITIE * valoare / (2 * (vol.get(p) or 0.05) * math.sqrt(ORIZONT_ZILE))


def cu_plafon(usd: dict, tinut: dict, vol: dict, valoare: float) -> dict:
    """Nicio poziție nu riscă singură peste RISC_POZITIE din cont, la o mișcare contra de 2 abateri în 7 zile. Ce se taie nu se mută pe altele. Ce rămâne sub 200 USD nu se deschide; ce e deja ținut se micșorează.
    De ce: în ultimele zile din 2026 o singură poziție SHORT a ajuns să riște 5,6% din cont. Probat pe 13.07.2022–23.12.2026 cu regula de hotărâre scrisă înainte (cercetare/orchestrator/risc_pozitie): scăderea maximă 40% în loc de 55%, cea mai rea zi −14% în loc
    de −17%, Sharpe 1,71 în loc de 1,68. Un stop pe poziție a stricat (1,29 la 1% din cont, 1,57 la 2%), de aceea nu e niciunul."""
    o = {}
    for p, u in usd.items():
        x = math.copysign(min(abs(u), plafon_usd(p, vol, valoare)), u)
        if abs(x) >= minim.MINIM or tinut.get(p):
            o[p] = x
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


# ---------------------------------------------------------------- puține și mari
def locuri(cate: int) -> tuple:
    """(câte poziții, până la ce loc rămâne una ținută, cel mult câte dintr-o clasă, cel mult câte pe un sens): 10 -> 10, 15, 6, 7"""
    return (cate, *(max(int(cate * x + 0.5), 1) for x in (RAMANE, PE_CLASA, PE_SENS)))


def clasa(p: str) -> str:
    """„monede”, „companii” (acțiuni și fonduri) sau clasa din lista aplicației (metale, mărfuri, indici…)"""
    m = univers.motiv(p)
    return "companii" if instrumente.e_actiune(p) else "monede" if m in (None, "necunoscut") else m


def semnale(surse: dict, tarie: dict, vol: dict, volum: dict, volum_24h: dict, tinut: dict, jos: float, spread: dict | None = None, oprite=()) -> tuple:
    """Semnalele care merită singure și încap pe piața lor. surse: {piața: {sursa: parte cu semn}}; volum: USD pe zi de obicei; volum_24h: în ultimele 24 de ore; tinut: {piața: USD cu semn}; jos: cea mai mică poziție.
    Întoarce ({piața: fișa ei pentru `alege`}, {piața: partea după convingere: Kelly, adică siguranța împărțită la cât se mișcă piața}, {piața: câți USD duce})."""
    S, parte, duce = {}, {}, {}
    for p, din in surse.items():
        T, s = sum(din.values()), vol.get(p, 0.05)
        sens = 1 if T > 0 else -1
        g, ab = siguranta_pozitiei(sens, din, {q: tarie[q].get(p, 1.0) for q in din})
        if not T or g <= 0:
            continue                                         # sursele se contrazic: singură nu ar merita
        acum, obisnuit, h = PARTE_VOLUM * volum_24h.get(p, 0.0), PARTE_VOLUM * volum.get(p, 0.0), max(tinut.get(p, 0.0) * sens, 0.0)
        intra = acum >= jos and ((spread or {}).get(p) or 0.0) <= SPREAD_MAX_PB and volum.get(p, 0.0) >= VOLUM_MIN_USD and p not in oprite
        q = max(acum, min(h, obisnuit)) if intra else min(h, max(acum, obisnuit))      # o poziție ținută nu se taie fiindcă e weekend și volumul zilei e mic, dacă îl are de obicei; dar nici nu crește
        if intra or q >= jos / 2:
            S[p], parte[p], duce[p] = {"taria": g / ab, "risc": abs(T) * s, "sens": sens, "clasa": clasa(p), "intra": intra}, g / (ab * ab * s), q
    return S, parte, duce


def _cel_mult(o, rest, S: dict, n: int, pe_clasa: int, pe_sens: int) -> int:
    """La câte poziții se poate ajunge din `o` cu cele din `rest`, sub cele două limite (tăietura cea mai mică dintre sensuri și clase)"""
    k, are = Counter(x for p in o for x in (S[p]["clasa"], S[p]["sens"])), Counter((S[p]["clasa"], S[p]["sens"]) for p in rest)
    clase = {c for c, _s in are}
    return min(n, len(o) + min(sum(pe_sens - k[s] for s in afara) + sum(min(pe_clasa - k[c], sum(are[c, s] for s in (1, -1) if s not in afara)) for c in clase) for afara in ((), (1,), (-1,), (1, -1))))


def _coboara(ordine, S: dict, n: int, pe_clasa: int, pe_sens: int, luate=()) -> list:
    """Coboară pe listă de la cel mai tare semnal și ia ce are loc, după `luate`. Un semnal se sare și când, luat, ar împiedica strângerea tuturor locurilor (de exemplu al cincilea SHORT pe monede, când
    companiile au numai SHORT-uri)."""
    o, rest = list(luate), [p for p in ordine if p not in luate]
    plin = _cel_mult(o, rest, S, n, pe_clasa, pe_sens)
    for p in list(rest):
        rest.remove(p)
        if len(o) < n and sum(S[x]["clasa"] == S[p]["clasa"] for x in o) < pe_clasa and sum(S[x]["sens"] == S[p]["sens"] for x in o) < pe_sens and _cel_mult([*o, p], rest, S, n, pe_clasa, pe_sens) >= plin:
            o.append(p)
    return o


def alege(S: dict, tinute: dict, cate: int = 10) -> list:
    """Pozițiile mari, de la cea mai sigură. S: {piața: {"taria", "risc", "sens": ±1, "clasa", "intra": se poate intra acum pe ea?}}; tinute: {piața: sensul} celor mari ținute acum.
    Întâi rămân cele ținute al căror semnal e încă în primele 15 (din toate, sau din lista făcută cu aceleași limite de clasă și de sens), apoi se completează cu cele mai tari."""
    n, ramane, pc, ps = locuri(cate)
    ordine = sorted((p for p, x in S.items() if x["intra"] or tinute.get(p) == x["sens"]), key=lambda p: (-round(S[p]["taria"], 4), -S[p]["risc"], p))
    primele = {*ordine[:ramane], *_coboara(ordine, S, ramane, int(RAMANE * pc), int(RAMANE * ps))}
    raman = _coboara([p for p in ordine if p in primele and tinute.get(p) == S[p]["sens"]], S, n, pc, ps)
    o = _coboara([p for p in ordine if S[p]["intra"]], S, n, pc, ps, raman)
    return [p for p in ordine if p in o]


def marimi(alese: list, parte: dict, duce: dict, total: float, jos: float, sus: float) -> dict:
    """{piața: USD, fără semn}: `total` împărțit după `parte` (convingerea), fiecare între `jos` și `sus` și cel mult cât duce piața ei. Când totalul nu ajunge pentru toate la minim, cele mai slabe se lasă."""
    L = list(alese)
    while L and total < 0.8 * jos * len(L):
        L.pop()
    if not L:
        return {}
    b = {p: min(sus, duce[p]) for p in L}
    a = {p: min(jos, total / len(L), b[p]) for p in L}
    f = lambda k: {p: min(max(k * parte[p], a[p]), b[p]) for p in L}
    if sum(b.values()) <= total:
        return b
    x, y = 0.0, max(b[p] / parte[p] for p in L)
    for _ in range(80):
        k = (x + y) / 2
        x, y = (k, y) if sum(f(k).values()) < total else (x, k)
    return f(y)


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
        self.setare, self.cate = Path(dosar) / "directia.json", CATE
        self.companii = Companii(dosar, (config or {}).get("get"))
        self.strateg = Strateg(dosar, d)
        self.alese: dict = {}                                # {piata: sensul} pozițiilor mari alese ultima dată
        self.la_rand: dict = {}                              # {piata: USD}: măriri care așteaptă să se facă loc

    # ---------- legătura cu gazda ----------
    def _cate_acum(self) -> int:
        """Câte poziții mari se țin, citit pe viu. Un fișier greșit sau scris pe jumătate nu schimbă nimic."""
        try:
            n = json.loads(self.setare.read_text(encoding="utf-8-sig")).get("cate", CATE)
        except FileNotFoundError:
            return CATE
        except (OSError, ValueError, AttributeError):
            return self.cate
        return n if type(n) is int and 0 <= n <= CATE_MAX else self.cate

    def _volum_24h(self, p, obisnuit=0.0) -> float:
        """USD tranzacționați pe piață în ultimele 24 de ore; lipsă: cât știe gazda din lista bursei, apoi volumul obișnuit"""
        return getattr(self.piete[p], "vol24", None) or ((self.config or {}).get("la_bursa") or {}).get(p, {}).get("volum_usd") or obisnuit

    def _motiv(self, s, p):
        return self.cont_ai.motive.get(s, {}).get(p) or (self.companii.P.get("piete", {}).get(p, {}).get("motiv") if s == "trend_saptamanal" else self.strateg.motiv(p) if s == "strateg" else None)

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
        castig = self.detalii.get("castig_dorit", self.detalii["risc_dorit"]) * v      # pozițiile puține și mari mișcă mai tare contul, dar nu se socotește că ar câștiga mai mult decât toate semnalele la aceeași expunere
        return {"jucator": self.id, "brut_usd": b, "pierdere_soc_usd": max(-self.detalii["soc_dorit"], 0.0), "intretinere_soc_usd": self.detalii.get("intretinere_dorita", 0.0), "castig_zi_usd": self.putere / math.sqrt(convingere.AN) * castig,
                "castig_studiu_usd": PUTERE / math.sqrt(convingere.AN) * castig, "abatere_zi_usd": risc, "nesiguranta": NESIGURANTA / PUTERE}      # rândul acesta îl citește numai casierul

    def _intretinere_soc(self, usd: dict, vol: dict) -> float:
        """Marja de întreținere a pozițiilor la prețurile din clipa cea mai rea a unei zile ca 10.10.2025, cu comisionul de închidere: exact tabelul după care contul ar fi lichidat (la monedele mici, de două până
        la cinci ori mai mult decât la cele mari)."""
        s, general = 0.0, int(self.gazda.indrazneala) >= 5
        for p, u in usd.items():
            x, q = abs(u) * (1 - min((SOC_LONG if u > 0 else SOC_SHORT) * vol.get(p, 0.05), 0.8)), self.piete.get(p)
            s += x * ((q.marja(x, general)[1] if hasattr(q, "marja") else 0.05) + 5e-4)
        return s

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
        return {p for p in {q for s in SURSE for q in self.cont_ai.umbra.get(s, {"u": {}})["u"]} | set(self.companii.semnale(zi)) | set(self.strateg.pozitii(zi)) if plan.e_scoasa(p, C.get(p), zi)}

    # ---------- socoteala ----------
    def socoteste(self, t_ms: int) -> list | None:
        """Pozițiile dorite acum și ce trebuie mutat; None dacă datele nu se pot citi chiar acum (se reia peste un minut)."""
        self.t, zi, A, v = t_ms, t_ms // 1000 // ZI_S, self.cont_ai, self.gazda.cont.valoare
        tinut = self._tinut()
        vechi = self.alegerea is None or t_ms - self.alegerea > VECHI_S * 1000
        surse = [] if vechi else [s for s in SURSE if s in A.umbra and A.umbra[s]["u"] and A.surse.get(s, {}).get("stare") != "oprita"]
        if not surse:
            cerute = [p for p, u in self.cerute.items() if u and p in self.piete and p not in tinut]
            self.detalii, self.cerute, self.alese, self.la_rand = {}, {}, {}, {}
            self.in_lucru.clear()
            return [self._cere(p, 0.0, "Se închide: direcțiile nu mai sunt proaspete.") for p in [*tinut, *cerute]]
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
        X = {} if self.cate else {p: x for p, x in self.strateg.pozitii(zi).items() if p in self.piete and (self._pret(p) or A.pret.get(p))}
        if not self._riscuri(zi, {p for w in carti.values() for p in w} | set(X)):
            return None
        vol, volum = {**{p: x["vol"] for p, x in X.items()}, **vol}, {**{p: x["volum"] for p, x in X.items()}, **volum}
        ind, loc, zile = int(self.gazda.indrazneala), (getattr(self.gazda, "loc", None) or {}).get(self.id), self.zile
        oprite, motive = self._scoase(zi), dict(A.motive)
        C = {p: x for p, x in self.companii.semnale(zi).items() if p in self.piete and p not in oprite} if "trend_saptamanal" in carti else {}
        if C:                                                # companiile vin cu trendul lor, dacă sursa trendului joacă
            vol, volum = {**vol, **{p: x["vol"] for p, x in C.items()}}, {**volum, **{p: x["volum"] for p, x in C.items()}}
            zile, motive["trend_saptamanal"] = {**zile, **self.companii.zile(zi)}, {**motive.get("trend_saptamanal", {}), **{p: x["motiv"] for p, x in C.items()}}
            if not self.cate:
                carti["trend_saptamanal"] = {**carti["trend_saptamanal"], **{p: COMPANII * x["pondere"] for p, x in C.items()}}
        tarie = {s: tarii(s, motive.get(s, {}), w, vol) for s, w in carti.items()}
        D = tinte(carti, tarie, self.m, zile, vol, volum, v, ind, self.putere, None, oprite)
        if self.cate:
            return self._mari(D, C, tarie, vol, volum, zile, v, loc, tinut, oprite)
        X = {p: x["w"] for p, x in X.items() if p not in oprite}
        if X:
            D = alatura(D, X, convingere.oscilatie_zi(self.putere, min(max(ind, 1), 5)) if self.putere > 0 else 0.0, v, volum, zile, vol, convingere.PLAFON_BRUT[min(max(ind, 1), 5)])
            med = sum(abs(x) * vol[p] for p, x in X.items()) / len(X) or 1.0
            tarie["strateg"] = {p: abs(x) * vol[p] / med for p, x in X.items()}
        cerut_vechi = self.detalii.get("brut_dorit")         # după ea a împărțit gazda locul de acum
        cerut = {"brut_dorit": D["brut"], "risc_dorit": D["risc_zi"], "soc_dorit": soc_10_10(D["usd"], vol), "intretinere_dorita": self._intretinere_soc(D["usd"], vol)}
        if loc is not None and loc < D["brut"] and (not cerut_vechi or loc < 0.999 * cerut_vechi):      # gazda a dat mai puțin decât s-a cerut: toate scad la fel. Un loc cât cererea de ora trecută nu e o tăiere
            f = max(loc, 0.0) / D["brut"]                    # expunerea de aici e deja tăiată de volumele piețelor, ca și cererea: se compară la fel cu la fel
            D = {**D, "usd": {p: f * u for p, u in D["usd"].items()}, "risc_zi": f * D["risc_zi"], "brut": f * D["brut"], "taiat_de": "levier"}
        try:
            sc = scoruri(self.registru.parent.parent, zi)    # părerea analistului: goală cât timp nu și-a trecut examenul
        except Exception:  # noqa: BLE001 — fără ea se lucrează ca până acum
            sc = {}
        if sc:
            F = minim.factori(D["usd"], sc)
            D = {**D, "usd": {p: u * F.get(p, 1.0) for p, u in D["usd"].items()}}
        limita = {}
        for p in list(D["usd"]):                             # pe o piață cu spread mare sau volum mic nu se intră și nu se adaugă, numai se micșorează
            q, h = self.piete[p], tinut.get(p, 0.0)
            limita[p] = PARTE_VOLUM * volum.get(p, 0.0)
            if (getattr(q, "spread_pb", None) or 0.0) > SPREAD_MAX_PB or volum.get(p, 0.0) < VOLUM_MIN_USD:
                D["usd"][p], limita[p] = 0.0 if D["usd"][p] * h <= 0 else math.copysign(min(abs(D["usd"][p]), abs(h)), h), abs(h)
        toate = {p for p, u in D["usd"].items() if u}
        usd = minim.tinte(D["usd"], tinut, limita, minim.MINIM, lambda p: p in C)      # nicio poziție de câțiva dolari: suma fiecărei părți stă în mai puține poziții, de cel puțin 200 USD; companiile, între ele
        usd = cu_plafon(usd, tinut, vol, v)
        D = {**D, "usd": usd, "brut": sum(map(abs, usd.values())), "risc_zi": riscul({p: u / v for p, u in usd.items()}, zile, vol) if v > 0 else 0.0, "mici": sorted(toate - set(usd))}
        self.detalii = {**D, **cerut, "tarie": tarie, "vol": vol, "oprite": sorted(oprite), "soc": soc_10_10(D["usd"], vol), "levier": sum(map(abs, D["usd"].values())) / v if v > 0 else 0.0}
        M = mutari(D["usd"], tinut)
        M.update({p: D["usd"][p] for p, h in tinut.items() if p in D["usd"] and p not in M and abs(h) > PESTE_PLAFON * plafon_usd(p, vol, v)})      # peste plafon se taie oricât de puțin ar fi de tăiat, fără bandă și fără prag
        M.update({p: 0.0 for p, u in self.cerute.items() if u and not D["usd"].get(p) and p not in M and p in self.piete})      # cerută și încă necumpărată, dar semnalul a dispărut: cererea se retrage
        for p, (_t, u) in self.in_lucru.items():             # se lucrează încă la o mărime care nu mai e cea dorită: rămâne cea nouă
            d = D["usd"].get(p, 0.0)
            if d and p not in M and abs(u - d) > max(BANDA * abs(d), PRAG_USD):
                M[p] = d
        self.cerute = {p: u for p, u in self.cerute.items() if p in D["usd"] and u}
        return [self._cere(p, u) for p, u in sorted(M.items())]

    def _mari(self, D0, C, tarie, vol, volum, zile, v, loc, tinut, oprite) -> list:
        """Cele mai sigure `cate` semnale, la expunerea pe care ar avea-o toate monedele la un loc (D0); C = companiile cu direcție, aici la mărime întreagă."""
        w = {p: x["pondere"] for p, x in C.items()}
        w = dupa_tarie("trend_saptamanal", w, tarii("trend_saptamanal", {p: x["motiv"] for p, x in C.items()}, w, vol))      # exact ca la monede
        surse = {**D0["surse"], **{p: {"trend_saptamanal": self.m.get("trend_saptamanal", 0.0) * x} for p, x in w.items()}}
        scara = max(v / BAZA, 1.0)
        jos, sus = MARE_MIN * scara, MARE_MAX * scara
        S, parte, duce = semnale(surse, tarie, vol, volum, {p: self._volum_24h(p, volum.get(p, 0.0)) for p in surse}, tinut, jos, {p: getattr(self.piete[p], "spread_pb", None) for p in surse}, getattr(self.gazda, "piete_oprite", ()))
        tinute = {**{p: 1 if h > 0 else -1 for p, h in tinut.items() if abs(h) >= jos / 2}, **self.alese}
        L = alege(S, tinute, self.cate)
        semn = lambda total: {p: S[p]["sens"] * u for p, u in marimi(L, parte, duce, total, jos, sus).items()}
        usd = semn(D0["brut"])
        fel = lambda usd: {"brut": sum(map(abs, usd.values())), "risc_zi": riscul({p: u / v for p, u in usd.items()}, zile, vol), "soc": soc_10_10({p: u for p, u in usd.items() if u > 0 or p not in C}, vol)}      # un SHORT pe o companie nu se socotește că ar câștiga din căderea monedelor
        x = fel(usd)
        cerut = {"brut_dorit": x["brut"], "risc_dorit": x["risc_zi"], "soc_dorit": x["soc"], "intretinere_dorita": self._intretinere_soc(usd, vol), "castig_dorit": D0["risc_zi"] * min(x["brut"] / D0["brut"], 1.0) if D0["brut"] else 0.0}
        taiat = D0["taiat_de"]
        if loc is not None and loc < x["brut"]:
            usd, taiat = semn(loc), "levier"
            x = fel(usd)
        self.alese = {p: S[p]["sens"] for p in usd}
        self.detalii = {**cerut, **x, "usd": usd, "taiat_de": taiat, "lichiditate": sorted(p for p in usd if duce[p] < sus and abs(usd[p]) >= 0.999 * duce[p]), "surse": surse, "tarie": tarie, "vol": vol, "oprite": sorted(oprite),
                        "levier": x["brut"] / v if v > 0 else 0.0, "semnale": len(surse), "companii": len(C)}
        M = mutari(usd, tinut)
        M.update({p: 0.0 for p, u in self.cerute.items() if u and p not in usd and p not in M and p in self.piete})      # cerută și încă neumplută, dar nu mai e aleasă: ordinul ei se retrage
        self.cerute = {p: u for p, u in self.cerute.items() if u}
        return self._pe_rand(M, tinut)

    def _creste(self, p, usd, tinut) -> float:
        """Cu cât ar crește expunerea mutarea asta, în USD (0 = numai micșorează sau închide)"""
        h = tinut.get(p, 0.0)
        return max(abs(usd) - (abs(h) if h * usd > 0 else 0.0), 0.0)

    def _pe_rand(self, M: dict, tinut: dict) -> list:
        """Micșorările pleacă pe loc; măririle, în ordinea siguranței, numai pe locul liber, iar restul stau la rând până se închide ce se închide."""
        o = [self._cere(p, u) for p, u in sorted(M.items()) if not self._creste(p, u, tinut)]
        self.la_rand = {p: M[p] for p in self.detalii["usd"] if p in M and self._creste(p, M[p], tinut)}
        return o + self._elibereaza(tinut)

    def _elibereaza(self, tinut: dict) -> list:
        o, liber = [], LOC_SCHIMB * self.detalii["brut"] - sum(map(abs, tinut.values())) - sum(self._creste(p, u, tinut) for p, (_t, u) in self.in_lucru.items() if p not in self.la_rand)
        for p, u in list(self.la_rand.items()):
            x = self._creste(p, u, tinut)
            if x <= liber + 1.0:
                del self.la_rand[p]
                liber -= x
                o.append(self._cere(p, u))
        return o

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
        motive = [f"{SURSE[s]['nume']}: {self._motiv(s, p) or 'ține poziția.'}" for s, x in sorted(S.items(), key=lambda a: -abs(a[1])) if x * sens > 0 and x * sens >= 0.2 * tot]
        contra = [SURSE[s]["nume"] for s, x in S.items() if x * sens < 0]
        if contra:
            motive.append(f"Invers spune: {', '.join(contra)}.")
        elif brut < 0.5:
            motive.append("Singură nu ar merita: ține echilibrul dintre LONG și SHORT.")
        return {"siguranta_pct": round(100 * self._calibrare().siguranta(self.id, brut), 1), "siguranta_bruta_pct": 100 * brut, "mu_pb": g * s7, "sd_pb": ab * s7,
                "risc_pct": round(100 * abs(usd) * 2 * s7 / 1e4 / v, 2) if v > 0 else None, "levier": round(convingere.levier_sigur(None, s7, mm, 1 / im), 1), "de_ce": " ".join(motive)[:400]}

    def risc_acum(self, p, usd) -> float | None:
        """Riscul scris la o poziție, la mărimea și la oscilația de acum: după o tăiere, cel de la cerere ar fi vechi"""
        s, v = self.detalii.get("vol", {}).get(p), self.gazda.cont.valoare
        return 100 * abs(usd) * 2 * s * math.sqrt(ORIZONT_ZILE) / v if s and v > 0 else None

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
        if p in self.detalii.get("mici", ()):
            return f"Semnalul ei e prea slab pentru o poziție de {minim.MINIM:.0f} USD: banii merg la semnalele mai puternice."
        if self.cate and p in self.detalii.get("surse", ()):
            return f"Nu mai e între cele mai sigure {self.cate} semnale: locul ei merge la unul mai tare."
        if p in self.companii.P.get("afara", {}):
            return f"Trendul săptămânal nu o mai ține: {self.companii.P['afara'][p]}."
        for s in SURSE:
            m = self._motiv(s, p)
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
        tine, cate = self._tine(t_ms), self._cate_acum()
        if cate != self.cate:
            self.cate, self.de_facut, self.alese, self.la_rand = cate, True, {}, {}
        self.companii.minut(t_ms, self.piete)
        nou |= self.strateg.minut(t_ms, self.alegerea)
        if self.la_rand:
            tine = tine + self._elibereaza(self._tinut())
        self.de_facut |= nou or self.treapta != int(self.gazda.indrazneala) or self.ora_facuta is None or (minut >= MINUT and self.ora_facuta != ora)
        rabda = self.de_facut and (cate or any(map(instrumente.e_actiune, self._tinut()))) and not self.companii.gata(t_ms, self.piete)      # fără istoricul lor, companiile ținute s-ar închide degeaba
        o = self.socoteste(t_ms) if self.de_facut and not rabda else None
        if o is None:
            return tine
        self.de_facut, self.ora_facuta, self.treapta = False, ora if minut >= MINUT else ora - 1, int(self.gazda.indrazneala)
        self._zise(t_ms)
        return tine + o                                      # dacă o poziție se mută din nou chiar acum, contează ultima cerere

    def viata_noua(self, t_ms: int):
        """Contul a renăscut: gazda a închis tot; la minutul următor se intră din nou, la mărimea contului nou."""
        self.cerute, self.in_lucru, self.ora_facuta, self.vot_viu, self.alese, self.la_rand = {}, {}, None, [], {}, {}      # reperul de ieri rămâne: pierderea vieții încheiate e și ea un rezultat
        self.detalii = {}                                    # cererea veche era la mărimea contului dinainte: până la socoteala nouă nu se cere nimic, deci nici nu se taie după ea

    def _ziua(self, t_ms):
        """O dată pe zi: ce am câștigat ieri față de oscilația cerută (din asta se corectează puterea)."""
        zi, C = t_ms // 1000 // ZI_S, self.gazda.cont
        if self.ieri is None or self.ieri[0] != zi:
            net = C.net_total(self.id)                       # peste toate viețile: altfel pierderea care a golit contul ar lipsi tocmai din seria care reglează riscul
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
    def _cu_strategul(self) -> bool:
        return any("strateg" in s for s in self.detalii.get("surse", {}).values())

    def _strategul(self) -> dict:
        """Ce arată pagina despre Strateg: dacă lucrează, cât ține, cele mai mari poziții ale lui și socoteala lui singur, pe hârtie, la mărimea de azi"""
        P, S = self.strateg.P, {p: x["strateg"] for p, x in (self.detalii.get("surse") or {}).items() if "strateg" in x}
        ind, v = min(max(int(self.treapta or 1), 1), 5), self.gazda.cont.valoare if self.gazda is not None else 0.0
        zile, scara = [x for _z, x in P.get("zile") or ()], STRATEG_ORI * convingere.oscilatie_zi(self.putere, ind) * max(v, 0.0)
        top = sorted(S, key=lambda p: -abs(S[p]))[:6]
        return {"lucreaza": bool(S), "ziua": P.get("zi"), "piete": len(S), "usd": round(sum(map(abs, S.values()))), "net_usd": round(sum(S.values())), "primele": [{"piata": p, "sens": "LONG" if S[p] > 0 else "SHORT", "usd": round(abs(S[p]))} for p in top],
                "hartie": {"zile": len(zile), "usd": round(scara * sum(zile), 2)}, "eroare": self.strateg.eroare}

    def ecran(self) -> dict:
        D, n, vz = self.detalii, sum(z[0] for z in self.vot_zile.values()), self.vot_zile
        nr = lambda x, z=1: f"{x:.{z}f}".replace(".", ",")
        if self.eroare or not D:
            inca = len(self._tinut())
            text = (self.eroare or "Aștept prima alegere a Contului AI") + (". Nu ține nimic." if not inca else ". Ține încă o poziție." if inca == 1 else f". Ține încă {inca} {'de poziții' if inca % 100 >= 20 or inca % 100 == 0 else 'poziții'}.")
        else:
            n_, x_ = len([u for u in D["usd"].values() if u]), round(D["soc"] / 50) * 50
            k_, l_ = Counter(map(clasa, D["usd"])), sum(u > 0 for u in D["usd"].values())
            una = {"monede": "monedă", "companii": "companie"}
            fel = (f" mari, cele mai sigure din {cate_sunt(D['semnale'], 'semnal', 'semnale')}: {', '.join(f'{b} {una.get(a, a) if b == 1 else a}' for a, b in k_.most_common())}; {l_} LONG și {n_ - l_} SHORT." if self.cate else (" pe zile, după trend, după cele două modele și după Strateg" if self._cu_strategul() else " pe zile, după trend și după cele două modele") + (f", din care {cate_sunt(k_['companii'], 'o companie', 'companii')}" if k_["companii"] else "") + f". Nu mai deschide nimic sub {minim.MINIM:.0f} USD.")
            text = (f"{n_} {'poziție' if n_ == 1 else 'de poziții' if n_ % 100 >= 20 or n_ and n_ % 100 == 0 else 'poziții'}{fel} Expunere {nr(D['levier'])} × contul; oscilație calculată {nr(100 * D['risc_zi'])}% pe zi."
                    + f" O zi ca 10.10.2025 ar {'aduce' if x_ > 0 else 'lua'} acum circa {abs(x_):,.0f} USD.".replace(",", ".")
                    + (" Tăiată de plafonul contului." if D["taiat_de"] else "") + f" Nicio poziție nu riscă singură peste {100 * RISC_POZITIE:.0f}% din cont, la o mișcare contra de 2 abateri în 7 zile.")
        return {"text": text, "siguranta_verificata": self._calibrare().tabel(self.id), "putere_folosita": round(self.putere, 2), "treapta": self.treapta, "oscilatie_zi_pct": round(100 * D["risc_zi"], 2) if D else None,
                "soc_10_10_usd": round(D["soc"]) if D else None, "alegerea_la": self.alegerea, "surse": {s: round(x, 3) for s, x in self.m.items()},
                "cate": self.cate, "la_rand": len(self.la_rand), "companii": {"cu_directie": len(self.companii.P.get("piete", ())), "fara": self.companii.P.get("afara", {}), "eroare": self.companii.eroare},
                "strateg": self._strategul(),
                "votul_orar": {"zile": len(vz), "intrari": n, "amanate": sum(z[1] for z in vz.values()), "castig_pb_pe_intrare": round(sum(z[2] for z in vz.values()) / n, 1) if n else None,
                               "text": "Numai notat: ce ar fi adus dacă intrările ar fi așteptat votul orar. Intră în regulă abia după dovezi."}}

    def stare(self) -> dict:
        return {"versiune": 1, "cerute": self.cerute, "in_lucru": self.in_lucru, "treapta": self.treapta, "ora": self.ora_facuta, "cal": self.cal.stare(), "zise": list(self.zise), "zi_zisa": self.zi_zisa, "zile_mele": self.zile_mele, "ieri": self.ieri, "ieri_total": True,
                "vot_viu": self.vot_viu, "vot_zile": self.vot_zile, "cate": self.cate, "alese": self.alese}

    def reia(self, d: dict):
        if (d or {}).get("versiune") != 1:
            return
        self.cerute, self.in_lucru, self.treapta = dict(d["cerute"]), {p: list(x) for p, x in d["in_lucru"].items()}, d["treapta"]
        self.zi_zisa, self.zile_mele, self.ieri = d["zi_zisa"], list(d["zile_mele"]), d["ieri"]
        if self.ieri is not None and not d.get("ieri_total"):
            self.ieri = [self.ieri[0], self.ieri[1] + self.gazda.cont.vechi.get(self.id, 0.0), *self.ieri[2:]]      # scris de versiunea dinainte, numai cu viața de acum
        self.zise, self.vot_viu, self.vot_zile = deque(d["zise"]), list(d["vot_viu"]), dict(d["vot_zile"])
        self.cate, self.alese = d.get("cate", 0), dict(d.get("alese") or {})      # o stare scrisă de versiunea dinainte ținea toate semnalele
        self.cal.reia(d["cal"])                              # ora nu se reia: la pornire se verifică tot, din pozițiile adevărate


JUCATOR = Directia
