"""Știri: starea faptului din titlu și contradicția dintre două titluri (M2 / U2; mandatul 07 §2.1, „testul critic”:
„ETF aprobat” și „ETF neaprobat” pot avea texte aproape identice). Culoarul Știri, rularea 32 (11.12.2026).

De ce: gruparea în povești (stiri_poveste) compară numai cuvintele de conținut, iar „not”, „no”, „never” sunt cuvinte de
legătură. „SEC approves spot Solana ETF” și „SEC does not approve spot Solana ETF” (sau „SEC rejects …”, „SEC delays
decision on …”) au 3–4 cuvinte comune și Jaccard 0,6–0,8: intră în aceeași poveste, iar vocea știri păstrează numai
primul titlu al poveștii. Dacă primul era „SEC approves”, respingerea de după se pierdea.

Prima încercare (o cheie pe titlu: „negativ” / „amânat” / „corecție”, uniri numai la aceeași cheie) a picat pe datele
aplicației: „Tesla ends talks with SpaceX” (negativ prin „ends talks”) și „merger talks collapse / fall apart / fail”
(fără marcă) sunt ACEEAȘI poveste, iar prefixul „Update:” al MT Newswires e o actualizare, nu o corecție. Pe 4.402
titluri despărțea 156 de articole, aproape toate greșit. Lecția: contradicția e între DOUĂ titluri despre același fapt,
nu o etichetă „veste proastă” a unui titlu. De aceea regula e pe perechi.

Două titluri se CONTRAZIC (nu se unesc într-o poveste; în caz ambiguu se păstrează ambele versiuni) dacă:
1. decizie opusă: amândouă au un verb de decizie și clasele diferă — aprobă („approves”, „greenlights”, „okays”,
   „authorizes”, „signs into law”) / respinge („rejects”, „denies”, „blocks”, „vetoes”, „rebuffs”, „turns down”,
   „refuses”) / amână („delays”, „postpones”, „defers”, „pushes back”, „extends deadline”). Un verb de aprobare negat
   („not approve”, „won't approve”, „fails to approve”, „no approval”) e respingere;
2. negare pe faptul comun: un fapt din celălalt titlu e negat într-unul („not”, „no”, „never”, „n't”, „fails to”;
   primul cuvânt după negator, peste „be / even / yet / do…”; aceeași rădăcină: approve / approved / approval), iar
   celălalt nu neagă nimic;
3. fapte opuse ale aceluiași actor, pe același obiect: listează / delistează, cumpără / vinde, reia / oprește, ridică /
   taie / păstrează (dobânda), câștigă / pierde, deschide / închide; fără cuvintele opuse, titlurile spun același lucru
   (Jaccard ≥ 0,5). Fără direcția prețului: „jumps” și „falls” pe aceeași știre de inflație rămân aceeași poveste;
4. dezmințire: unul dezminte („denies”, „hoax”, „unfounded”, „baseless”, „debunks”, „not true”, „false report”), iar
   celălalt e zvonul / relatarea neconfirmată („reportedly”, „rumor”, „could”, „?” …) fără dezmințire, sau dezmințirea
   numește relatarea („denies report …”, „dismisses rumors …”);
5. corecție: unul e corecție / retragere („correction”, „corrects”, „retracts”, „erratum”), iar celălalt nu.
Un titlu fără verb de decizie (anunțul: „SEC decision on Solana ETF due today”) nu contrazice nimic: anunțat →
confirmat rămâne aceeași poveste. Previziunea („reportedly”, „expected to”, „could”, „?”) e numai raportată.

Numai în umbră: vocea știri folosește în continuare gruparea veche până la dovada pe lotul etichetat (stiri_lot) și pe
date noi; influența pe ordine = zero.
"""
import re

_TOK = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
_NEGATORI = {"not", "no", "never", "cannot", "nor", "neither"}
_NEG_SUFIX = ("n't",)
_FAIL = {"fail", "fails", "failed", "failing"}
_UMPLUTURA = {"to", "the", "a", "an", "be", "been", "being", "yet", "even", "so", "just", "really", "longer", "get",
              "gets", "got", "have", "has", "had", "do", "does", "did", "is", "are", "was", "were", "it", "its"}
# expresii în care „no” / „not” nu neagă faptul („No. 1”, „not only”); „no longer” rămâne negare
_NU_NEGARE = re.compile(r"\b(no\.?\s*\d+|no[- ]code|no[- ]brainer|not only|not just|no longer (just|only)|no matter|"
                        r"no wonder|no doubt|no surprise|nonfarm)\b", re.I)

_APROBA = re.compile(r"\b(approv(e|es|ed|ing|al)|greenlight(s|ed|ing)?|green[- ]light(s|ed)?|okays?|okayed|accept(s|ed)?|"
                     r"authori[sz](e|es|ed|ation)|clear(s|ed) the way|signs? into law|signed into law|"
                     r"gives? (the )?nod|wins? approval|grants? approval)\b", re.I)
_RESPINGE = re.compile(r"\b(reject(s|ed|ing|ion)?|den(y|ies|ied|ial)|block(s|ed|ing)|vetoe?s?|vetoed|rebuff(s|ed)?|"
                       r"turn(s|ed)? down|refus(e|es|ed|al)|disapprov\w*|rules? against|ruled against|"
                       r"strikes? down|struck down)\b", re.I)
_AMANA = re.compile(r"\b(delay(s|ed|ing)?|postpon(e|es|ed|ing|ement)|defer(s|red|ring)?|push(es|ed)? back|"
                    r"extend(s|ed)? (the )?deadline|more time)\b", re.I)
_DEZMINTE = re.compile(r"\b(denies|denied|deny|debunk\w*|hoax|unfounded|baseless|not true|"
                       r"false (claim|report|rumou?r)s?|fake (news|report|claim)s?)\b", re.I)
_RELATARE = re.compile(r"\b(denies|denied|deny|debunks?|dismisses)\s+(\w+\s+){0,2}(reports?|rumou?rs?|claims?|"
                       r"speculation|story)\b", re.I)
_CORECTAT = re.compile(r"\b(correction|corrects|retract(s|ed|ion)?|erratum)\b|^\s*corrected\s*[:\-–]", re.I)
_PREVIZIUNE = re.compile(r"\b(reportedly|rumou?r(s|ed)?|could|may|might|expected to|set to|plans? to|planning to|"
                         r"consider(s|ing)?|mulls?|weighs?|eyes|eyeing|seeks?|poised|likely|unlikely|would|"
                         r"odds|bets?|predict\w*|forecast\w*|sources say|said to|in talks)\b|\?", re.I)
_APROBA_TOK = re.compile(r"^(approv\w*|greenlight\w*|okay\w*|authori[sz]\w*|accept\w*)$")
# fapte opuse ale aceluiași actor (nu direcția prețului: „jumps” / „falls” pe aceeași știre de inflație sunt aceeași
# poveste): un titlu are un cuvânt dintr-un grup, celălalt un cuvânt din grupul opus, niciunul pe amândouă
_OPUSE = (
    ({"list", "lists", "listed", "listing", "relist", "relists"}, {"delist", "delists", "delisted", "delisting"}),
    ({"buy", "buys", "bought", "buying", "purchase", "purchases", "purchased", "acquire", "acquires", "adds"},
     {"sell", "sells", "sold", "selling", "dump", "dumps", "dumped", "offload", "offloads"}),
    ({"resume", "resumes", "resumed", "reopen", "reopens", "reopened", "restart", "restarts", "lift", "lifts", "lifted"},
     {"halt", "halts", "halted", "suspend", "suspends", "suspended", "pause", "pauses", "paused", "freeze",
      "freezes", "froze", "frozen"}),
    ({"raise", "raises", "raised", "hike", "hikes", "hiked"}, {"cut", "cuts", "lower", "lowers", "lowered"},
     {"hold", "holds", "held", "keep", "keeps", "kept", "unchanged", "steady"}),
    ({"win", "wins", "won"}, {"lose", "loses", "lost"}),
    ({"open", "opens", "opened", "start", "starts", "started", "launch", "launches", "launched"},
     {"close", "closes", "closed", "shut", "shuts", "shutting", "end", "ends", "ended", "scrap", "scraps",
      "scrapped", "abandon", "abandons", "abandoned", "cancel", "cancels", "canceled", "cancelled"}),
)


_TOATE_OPUSE = frozenset(x for grup in _OPUSE for g in grup for x in g)
PRAG_OPUSE = 0.5


def _norm(t: str) -> str:
    return (t or "").replace("’", "'").replace("‘", "'").lower()


def _forma(x: str) -> str:
    """Aceeași formă ca stiri_poveste.cuvinte_continut (plural → singular)."""
    if x.endswith("ies") and len(x) > 5:
        return x[:-3] + "y"
    if x.endswith("s") and not x.endswith("ss") and len(x) > 4:
        return x[:-1]
    return x


def _rad(x: str) -> str:
    """Rădăcina scurtă a unui cuvânt (approve / approved / approval → appro; wins → win)."""
    if len(x) > 3 and x.endswith("s") and not x.endswith("ss"):
        x = x[:-1]
    if len(x) > 5:
        x = re.sub(r"(ing|ed|al|e)$", "", x)
    return x[:5]


def _negate(t: str) -> set:
    """Formele cuvintelor negate din titlu: primul cuvânt după un negator, peste cuvintele de umplutură („does not
    approve” → approve, „won't even require” → require, „not another Nvidia” → another)."""
    tok = _TOK.findall(_NU_NEGARE.sub(" ", t))
    out = set()
    for i, w in enumerate(tok):
        neg = (w in _NEGATORI or w.endswith(_NEG_SUFIX)
               or (w in _FAIL and i + 1 < len(tok) and tok[i + 1] == "to"))
        if not neg:
            continue
        for x in tok[i + 1:i + 5]:
            if x not in _UMPLUTURA:
                out.add(_forma(x))
                break
    return out


def stare(titlu: str) -> dict:
    """Starea faptului din titlu: decizia (aproba / respinge / amana / None), cuvintele negate, dezmințirea, corecția,
    previziunea."""
    t = _norm(titlu)
    neg = _negate(t)
    dec = None
    if _AMANA.search(t):
        dec = "amana"
    if _RESPINGE.search(t):
        dec = "respinge"
    if _APROBA.search(t):
        # aprobare negată („not approve”, „won't approve”, „fails to approve”, „no approval”) = respingere
        if any(_APROBA_TOK.match(x) for x in neg):
            dec = "respinge"
        elif dec != "respinge":
            dec = "aproba"
    tok = set(_TOK.findall(t))
    from .stiri_poveste import cuvinte_continut
    cuv = cuvinte_continut(titlu)
    rad = {_rad(x) for x in cuv}
    opuse = tuple(next((k for k, g in enumerate(grup) if tok & g), -1) if sum(bool(tok & g) for g in grup) == 1
                  else -1 for grup in _OPUSE)
    return {"decizie": dec, "negate": neg, "are_negare": bool(neg), "neg_rad": {_rad(x) for x in neg}, "rad": rad,
            "relatare": bool(_RELATARE.search(t)), "opuse": opuse, "rest": frozenset(x for x in cuv if x not in _TOATE_OPUSE), "dezminte": bool(_DEZMINTE.search(t)),
            "corectat": bool(_CORECTAT.search(t)), "previziune": bool(_PREVIZIUNE.search(t))}


def contrazic(a, b, comune=None) -> str:
    """Motivul pentru care două titluri (sau două `stare`) despre același subiect se contrazic, sau "" dacă nu se
    contrazic. `comune` (cuvintele de conținut comune) e păstrat pentru compatibilitate; regula 2 compară rădăcinile
    cuvintelor negate dintr-un titlu cu rădăcinile cuvintelor de conținut ale celuilalt."""
    sa = a if isinstance(a, dict) else stare(a)
    sb = b if isinstance(b, dict) else stare(b)
    if sa["decizie"] and sb["decizie"] and sa["decizie"] != sb["decizie"]:
        return "decizie"
    # negare de o singură parte: un titlu neagă un fapt pe care celălalt îl afirmă fără nicio negare („ETF not
    # approved” / „ETF approved”); două titluri care neagă amândouă („did not raise red flags” / „raised no red
    # flags”) nu se contrazic. Rădăcina cuvântului: „approve / approved / approval”, „win / wins” sunt același fapt.
    if (sb["neg_rad"] & sa["rad"] and not sa["are_negare"]) or (sa["neg_rad"] & sb["rad"] and not sb["are_negare"]):
        return "negare"
    if any(x >= 0 and y >= 0 and x != y for x, y in zip(sa["opuse"], sb["opuse"])):
        # numai pe același obiect: fără cuvintele opuse, titlurile spun același lucru (Jaccard ≥ 0,5). „GameStop dumps
        # $329M in Bitcoin, selling…” / „GameStop exits … below purchase price” e aceeași poveste (0,33)
        ra, rb = sa["rest"], sb["rest"]
        if ra and rb and len(ra & rb) / len(ra | rb) >= PRAG_OPUSE:
            return "opuse"
    # dezmințirea contrazice zvonul / relatarea neconfirmată, sau orice titlu când dezminte explicit o relatare
    # („Nvidia denies report Jensen Huang resigned”)
    if (sa["dezminte"] and not sb["dezminte"] and (sb["previziune"] or sa["relatare"])) or \
            (sb["dezminte"] and not sa["dezminte"] and (sa["previziune"] or sb["relatare"])):
        return "dezmintire"
    if sa["corectat"] != sb["corectat"]:
        return "corectie"
    return ""
