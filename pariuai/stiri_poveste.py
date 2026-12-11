"""Știri: aceeași poveste din mai multe surse = un singur eveniment (protocol B14: „maximum o contribuție per poveste
și sursă originară”; B15: „fiecare poveste comună este un cluster”).

De ce (8.12, rularea 06): în 24 h, „Tesla și SpaceX renunță la fuziune” a venit în 25 de articole din 9 surse, iar
„BlackRock, Coinbase și Strategy susțin planul cuantic pentru Bitcoin” în 14. Vocea știri le aduna pe toate: o poveste
cu 25 de titluri cântărea de 25 de ori cât o știre unică. Deduplicarea veche (Jaccard ≥ 0,85 pe titlul întreg) prindea
doar 2,4% din articole, pentru că sursele rescriu titlul („end merger talks” / „call off merger talks” / „terminate”).

Regula (calibrată pe titlurile aplicației, verificată manual):
- cuvintele de conținut ale titlului (fără cuvinte de legătură și fără cuvintele de șablon „price prediction”,
  „stock”, „conference”…), cu o singură formă pentru plural;
- un articol continuă povestea unui articol anterior din ultimele 24 h dacă au o piață comună (sau sunt amândouă numai
  MACRO), cel puțin 3 cuvinte comune și Jaccard ≥ 0,30 pe aceste cuvinte; altfel începe o poveste nouă;
- numai articole ANTERIOARE (în ordinea orei de disponibilitate): fără informații din viitor; aceleași date dau
  aceleași povești la antrenare și în timp real.
Cifre: pe 30 de legături alese la întâmplare, 28 erau aceeași poveste (93%; cele 2 greșite: două „Monero Price
Prediction” diferite — scoase prin cuvintele de șablon — și două firme la „Nasdaq London conference”).
"""
import re
from collections import defaultdict, deque

PRAG_JACCARD = 0.30
MIN_CUVINTE_COMUNE = 3
FEREASTRA_MS = 24 * 3_600_000

_LEGATURA = set("""a an the and or of to in on for with at by from as is are was were be been being it its this that these
those after amid over under into about than then but not no yes up down out off new news says said say report reports
reported could would should will may might can why what how here when where who which while just more most less least top
today week weeks day days month year years time per via vs versus us inc corp co ltd plc live update updates""".split())
# cuvinte de șablon: apar în titluri despre evenimente diferite („X Price Prediction: …”, „Y at Nasdaq … Conference”)
_SABLON = set("price prediction forecast outlook analysis stock share market conference annual investor".split())
STOP = _LEGATURA | _SABLON
_CUV = re.compile(r"[a-z0-9]+")


def cuvinte_continut(titlu: str) -> frozenset:
    t = (titlu or "").lower().replace("’", "'")
    t = re.sub(r"'s\b", "", t)
    out = set()
    for x in _CUV.findall(t):
        if len(x) < 3 or x in STOP:
            continue
        if x.endswith("ies") and len(x) > 5:
            x = x[:-3] + "y"
        elif x.endswith("s") and not x.endswith("ss") and len(x) > 4:
            x = x[:-1]
        if x in STOP:
            continue
        out.add(x)
    return frozenset(out)


def povesti(ids, ts_ms, titluri, simboluri, prag: float = PRAG_JACCARD, min_comune: int = MIN_CUVINTE_COMUNE,
            fereastra_ms: int = FEREASTRA_MS, polaritate: bool = False) -> list:
    """Pentru fiecare articol (în ordinea timpului), id-ul poveștii: id-ul primului articol al poveștii.
    `simboluri` = textul din news.symbols („BTC/USD:USD,MACRO”).
    `polaritate=True` (umbră, rularea 32 [ȘTIRI]): nu unește două titluri care se contrazic (stiri_stare.contrazic:
    decizie opusă, negare, fapte opuse, dezmințire, corecție) — „ETF aprobat” și „ETF neaprobat” rămân două povești,
    legate între ele (`grupare(...)["legata"]`)."""
    return grupare(ids, ts_ms, titluri, simboluri, prag, min_comune, fereastra_ms, polaritate)["pov"]


def grupare(ids, ts_ms, titluri, simboluri, prag: float = PRAG_JACCARD, min_comune: int = MIN_CUVINTE_COMUNE,
            fereastra_ms: int = FEREASTRA_MS, polaritate: bool = False) -> dict:
    """Gruparea cu detalii: `pov` (id-ul poveștii), `legata` (la `polaritate=True`: povestea cu care articolul ar fi
    fost unit fără verificarea contradicției, altfel None), `motiv` (de ce nu a fost unit: decizie / negare /
    dezmintire / corectie, altfel "") și `jac` (Jaccard față de articolul ales; 0 la poveste nouă)."""
    n = len(ids)
    pov = list(ids)
    legata = [None] * n
    motiv = [""] * n
    jacs = [0.0] * n
    T = [cuvinte_continut(t) for t in titluri]
    St = None
    if polaritate:
        from .stiri_stare import contrazic, stare
        St = [stare(t) for t in titluri]
    recente = defaultdict(deque)  # entitate -> articole recente (indici), pentru a compara doar cu aceeași piață
    for i in range(n):
        S = {x for x in str(simboluri[i] or "").split(",") if x}
        ent = S - {"MACRO"}
        chei = ent if ent else ({"MACRO"} if "MACRO" in S else set())
        t = int(ts_ms[i])
        cand = set()
        for k in chei:
            q = recente[k]
            while q and t - int(ts_ms[q[0]]) > fereastra_ms:
                q.popleft()
            cand.update(q)
        best, bj = 0.0, -1          # cel mai bun candidat compatibil
        best0, bj0, m0 = 0.0, -1, ""  # cel mai bun candidat, fără verificarea contradicției
        Ti = T[i]
        if len(Ti) >= min_comune:
            for j in cand:
                com = Ti & T[j]
                inter = len(com)
                if inter < min_comune:
                    continue
                jac = inter / len(Ti | T[j])
                m = contrazic(St[i], St[j], com) if St is not None and jac >= prag else ""
                if jac > best0 or (jac == best0 and j > bj0):
                    best0, bj0, m0 = jac, j, m
                if m:
                    continue
                if jac > best or (jac == best and j > bj):
                    best, bj = jac, j
        if bj >= 0 and best >= prag:
            pov[i] = pov[bj]
            jacs[i] = best
        if St is not None and bj0 >= 0 and best0 >= prag and pov[bj0] != pov[i]:
            legata[i] = pov[bj0]
            motiv[i] = m0
        for k in chei:
            recente[k].append(i)
    return {"pov": pov, "legata": legata, "motiv": motiv, "jac": jacs}


def prima_contributie(povesti_ids, simboluri) -> list:
    """Pentru fiecare articol, piețele (și MACRO) la care e PRIMA contribuție a poveștii lui; restul articolelor
    aceleiași povești nu mai adaugă nimic pe acea piață. În ordinea timpului."""
    vazut = set()
    out = []
    for p, s in zip(povesti_ids, simboluri):
        keep = []
        for x in str(s or "").split(","):
            if x and (p, x) not in vazut:
                vazut.add((p, x))
                keep.append(x)
        out.append(",".join(keep))
    return out
