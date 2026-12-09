"""Știri: tonul titlului (lexicon cu fraze, negație și propoziția principală).

De ce (8.12, rularea 07): tonul vechi (cuvinte izolate, numărate la fel oriunde în text) nu se potrivea nici cu mișcarea
prețului din jurul știrii (Spearman cu randamentul [-6 h, +1 h]: 0,02 pe 1.396 de evenimente), iar pe 150 de titluri
etichetate orb (polaritatea pentru piața legată) avea macro-F1 0,51. Greșelile tipice:
- frazele cu sens propriu erau citite pe cuvinte: „exchange inflows” (vânzare) ca „inflow” (bun), „rate-hike bets”
  ca „boost”, „worst … on record” ca „record”, „death cross”, „bear case”, „red flags” deloc;
- negația ignorată: „Whales Fail to Buy the Dip”, „won't sell”;
- propoziția secundară cântărea cât cea principală: „Gold price eases as strong jobs data boosts …” (bun),
  „DeFi Development extends Solana buying streak as DFDV shares fall” (rău);
- verbe de preț lipsă: slides, dips, bounces, climbs, sheds, withdrew, halves, jitters, rout…;
- „upgrade” de rețea citit ca recomandare de cumpărare.

Regula:
1. text normalizat: litere mici, cratimele dintre cuvinte devin spații, spațiile din jurul punctuației (GDELT:
   „$1 . 93”, „rate - hike”) se scot;
2. frazele cu sens propriu se înlocuiesc întâi cu un semn (+/−), ca să nu mai fie numărate și cuvintele lor;
3. fiecare cuvânt cu ton (forme întregi: falls, fell, falling…) are greutatea 1 în propoziția principală și 0,5 după
   „as / after / amid / while / despite / ;” (propoziția secundară);
4. o negație („not”, „no”, „fail(s) to”, „won't”, „unlikely to”…) întoarce semnul următorului cuvânt cu ton aflat
   la cel mult 3 cuvinte;
5. ton = (P − N) / (P + N), în [−1, 1]; 0 = fără cuvinte cu ton (lipsa tonului nu e ton neutru: B14).
Numai textul titlului; fără informații din viitor.
"""
import re

POZ = ["surge", "soar", "rally", "gain", "jump", "beat", "beaten", "record", "approve", "approval", "bullish",
       "inflow", "adopt", "rise", "risen", "rose", "higher", "strong", "stronger", "growth", "buyback", "boost",
       "rebound", "recover", "recovery", "outperform", "bounce", "climb", "skyrocket", "pump", "defend", "upside",
       "reclaim", "breakout", "partnership", "invest", "investment", "deal", "buys", "buying", "bought", "accumulate",
       "accumulation", "bottoming", "buoyed", "resume", "upbeat", "optimism", "milestone", "greenlight", "wins",
       "highest", "rallies", "firmer", "tops"]
NEG = ["plunge", "plummet", "tumble", "crash", "fall", "fell", "fallen", "drop", "slump", "sink", "sank", "slash",
       "hack", "hacker", "exploit", "lawsuit", "sue", "ban", "reject", "bearish", "downgrade", "outflow", "loss",
       "miss", "fraud", "probe", "investigation", "liquidate", "liquidation", "margin call", "selloff",
       "weak", "weaker", "weakness", "lower", "decline", "delist", "halt", "bankrupt", "bankruptcy", "default",
       "warning", "cut", "delay", "slide", "slip", "dip", "shed", "retreat", "withdrew", "withdraw", "outflows",
       "halves", "halved", "disappoint", "problem", "worst", "jitters", "turbulence", "gloomy", "rout", "woes",
       "anxiety", "fragile", "struggle", "stress", "scare", "panic", "fear", "fears", "concern", "concerns", "worry",
       "worries", "threat", "risk", "warn", "warns", "dump", "sell", "sells", "selling", "sold", "drain", "drained",
       "stolen", "breach", "collapse", "lowest", "eases", "eased", "audit", "scrutiny", "impairment", "capitulate",
       "capitulation", "breakdown", "controversy", "controversies", "slashes", "sinks", "underperform", "stall",
       "stalls", "losses", "down"]

# frazele cu sens propriu (înaintea cuvintelor): (expresie, semn)
FRAZE = [
    (r"\b(rate cuts?|cuts? (interest )?rates|rate easing|eases? (interest )?rates)\b", +1),
    (r"\b(rate hikes? (bets?|fears?|concerns?|worries)|hike bets|rate hikes?|hikes? rates)\b", -1),
    (r"\bexchange inflows?\b", -1),
    (r"\brecord (lows?|outflows?|loss(es)?|liquidations?)\b", -1),
    (r"\b(all time highs?|record highs?|new highs?)\b", +1),
    (r"\bon record\b", 0),
    (r"\bgolden cross\b", +1),
    (r"\bdeath cross\b", -1),
    (r"\b(red flags?|bear case|bear market)\b", -1),
    (r"\b(bull case|bull run|bull market)\b", +1),
    (r"\b(breaks?|broke|falls?|fell|drops?|dropped|slips?|slipped|sinks?|sank) (below|under|through)\b", -1),
    (r"\b(breaks?|broke|loses?|lost)( the)?[$\d.,k ]*(floor|support)\b", -1),
    (r"\b(holds?|held|defends?|defended)( the)?[$\d.,k ]*(floor|support)\b", +1),
    (r"\b(breaks?|broke|climbs?|rises?|rose|jumps?|jumped) above\b", +1),
    (r"\b(raises?|raised|lifts?|lifted|boosts?|boosted|hikes?) [^ ]* ?price target\b", +1),
    (r"\bprice target (raised|lifted|boosted|hiked)\b", +1),
    (r"\b(cuts?|lowers?|lowered|slashes|slashed) [^ ]* ?price target\b", -1),
    (r"\bprice target (cut|lowered|slashed)\b", -1),
    (r"\b(upgraded|upgrades? [^ ]+ to (buy|outperform|overweight)|rating upgrade)\b", +1),
    (r"\b(downgraded|downgrades?)\b", -1),
    (r"\b(beats?|tops?|topped) (estimates|expectations|forecasts)\b", +1),
    (r"\b(miss(es|ed)?) (estimates|expectations|forecasts)\b", -1),
    (r"\b(buys?|bought|buying) the dip\b", +1),
    (r"\bshort squeeze\b", +1),
    (r"\b(sell off|sell offs)\b", -1),
    (r"\b(expands?|expanded|adds? to|increases?) (its )?(holdings|stake|treasury)\b", +1),
    (r"\bholdings (reach|top|surpass)\b", +1),
    (r"\bload(s|ed|ing)? up\b", +1),
    (r"\bbottomed out\b", +1),
    (r"(?<![a-z0-9])\+\s?\d+(\.\d+)?\s?%", +1),
    (r"\bup \d+(\.\d+)?\s?%", +1),
    (r"\bdown \d+(\.\d+)?\s?%", -1),
    (r"\b(is|are) down today\b", -1),
    (r"\bstock (is )?down\b", -1),
    (r"\bprice (drop|decline|plunge)\b", -1),
]
NEGATII = r"\b(not|no|never|without|fails? to|failed to|unable to|unlikely to|won't|wont|can't|cannot|didn't|doesn't|isn't|aren't)\b"
SECUNDARA = r"(\bas\b|\bafter\b|\bamid\b|\bwhile\b|\bdespite\b|\beven as\b|;|—|\|)"
GREUTATE_SECUNDARA = 0.5
DISTANTA_NEGATIE = 3


def _forme(w: str) -> set:
    if " " in w:
        return {w, w + "s"}
    f = {w, w + "s", w + "es", w + "ed", w + "d", w + "ing"}
    if w.endswith("e"):
        f |= {w[:-1] + "ing", w[:-1] + "ed"}
    if w.endswith("y") and len(w) > 2 and w[-2] not in "aeiou":
        f |= {w[:-1] + "ies", w[:-1] + "ied"}
    if len(w) <= 4 and w[-1] in "bdgmnprt" and w[-2] in "aeiou" and (len(w) < 3 or w[-3] not in "aeiou"):
        f |= {w + w[-1] + "ed", w + w[-1] + "ing"}
    return f


# cuvinte care NU primesc formele generate (ar prinde alt sens): „halves” nu dă „halving”, „sell” nu dă „seller”
_FARA_FORME = {"halves", "halved", "buys", "buying", "bought", "sells", "selling", "sold", "fears", "concerns",
               "worries", "warns", "outflows", "losses", "sinks", "slashes", "stalls", "controversies", "down",
               "tops", "wins", "rallies", "highest", "lowest", "eases", "eased", "firmer", "upside", "deal"}


def _harta():
    h = {}
    for lst, s in ((POZ, +1), (NEG, -1)):
        for w in lst:
            for f in ({w} if w in _FARA_FORME else _forme(w)):
                h.setdefault(f, s)
    return h


_HARTA = _harta()
_FRAZE_RE = [(re.compile(rx), s) for rx, s in FRAZE]
_NEG_RE = re.compile(NEGATII)
_SEC_RE = re.compile(SECUNDARA)
_TOK = re.compile(r"[a-z0-9$%+']+|[;|—]")
_SEMN = {+1: " ztonpoz ", -1: " ztonneg ", 0: " "}


def normalizeaza(text: str) -> str:
    t = (text or "").lower().replace("’", "'").replace("‘", "'")
    t = re.sub(r"\s+([.,:;?!%)])", r"\1", t)        # „$1 . 93 Bln” -> „$1. 93”, „5 %” -> „5%”
    t = re.sub(r"(\d)\.\s+(\d)", r"\1.\2", t)        # „1. 93” -> „1.93”
    t = re.sub(r"(?<=[a-z])\s*-\s*(?=[a-z])", " ", t)  # „rate - hike”, „sell-off”, „all-time” -> cu spațiu
    return t


def ton(text: str) -> float:
    t = normalizeaza(text)
    for rx, s in _FRAZE_RE:
        t = rx.sub(_SEMN[s], t)
    toks = _TOK.findall(t)
    p = n = 0.0
    secundara = False
    neg_pana = -1
    i = 0
    while i < len(toks):
        w = toks[i]
        if _SEC_RE.fullmatch(w) or (w == "even" and i + 1 < len(toks) and toks[i + 1] == "as"):
            secundara = True
            i += 1
            continue
        doua = w + " " + toks[i + 1] if i + 1 < len(toks) else ""
        if _NEG_RE.fullmatch(w) or (doua and _NEG_RE.fullmatch(doua)):
            neg_pana = i + DISTANTA_NEGATIE + (1 if doua and _NEG_RE.fullmatch(doua) else 0)
            i += 1
            continue
        s = +1 if w == "ztonpoz" else -1 if w == "ztonneg" else _HARTA.get(w, 0)
        if s:
            if i <= neg_pana:
                s = -s
                neg_pana = -1
            g = GREUTATE_SECUNDARA if secundara else 1.0
            if s > 0:
                p += g
            else:
                n += g
        i += 1
    return 0.0 if p == n == 0 else (p - n) / (p + n)
