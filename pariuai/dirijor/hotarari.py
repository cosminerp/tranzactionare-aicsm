"""Hotărârile: o listă închisă, verificată strict, oricine ar cere (Claude, coordonatorul prin cutie, Cosmin din pagină). Ce nu e în listă nu se poate face, orice text ar veni.
Fiecare hotărâre rămâne scrisă, cu starea ei și cu motivul respingerii. Din ele se face `comenzi.json`, singurul loc de unde ceilalți primesc comenzi.
Aici nu există niciun drum spre bani reali, chei, limitele lui Cosmin, Contul AI prudent, proba plasei, P+V, H-V1 sau M26."""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from ..antrenare import CAND, e_voie
from . import atelierul, rezerva, trader
from .baza import SURSE, Baza
from .unelte import ORA, ZI, cate, curata, durata, nr, ro, scrie_atomic, scurt, vorba

RITM_INDRAZNEALA_S = 6 * ORA
MAX_PIETE, MAX_PIETE_COSMIN, MAX_NASTERI, MIN_VII, MAX_IDEI, MAX_CERERI = 10, 60, 4, 3, 12, 50
PUTERI, BATRANUL = ("mica", "medie", "mare"), "batranul"
STARI_IDEE = ("noua", "studiu", "exercitiu", "cont", "rezerva", "respinsa", "rezolvata")
CERERE = re.compile(r"\s*pentru coordonator\b", re.I)      # ideile prin care Claude cere o reparație; numai pe ele le poate închide el, când vede că merge
PIATA, ID = re.compile(r"PF_[A-Z0-9]{2,24}USD"), re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")


class Respins(Exception):
    """Hotărârea nu se aplică; textul e motivul arătat pe ecran."""


class LaFel(Exception):
    """E deja așa: nimic de făcut și nimic de scris."""


@dataclass
class Lume:
    """Ce există acum în aplicație, citit din fișierele celorlalte module; față de asta se verifică o hotărâre."""
    piete: frozenset = frozenset()
    vii: dict = field(default_factory=dict)                  # id → nume, fără Bătrânul
    creiere: dict = field(default_factory=dict)              # id → {nume, stare, specie}, toate cele știute
    campion: str | None = None
    conduce: str | None = None                               # creierul care conduce acum plasa mare, oricine l-ar fi ales; None = Bătrânul sau nu se știe
    hotarat_de: str | None = None                            # cine l-a pus: „fabrica”, „cosmin”, „claude” sau „coordonatorul” (contul curajos, `reteta.json`)
    specii: dict = field(default_factory=dict)               # id → nume
    preluate: frozenset = frozenset()
    creiere_la: float = 0.0                                  # când și-a scris fabrica starea ultima oară
    curajos_la: float = 0.0
    curajos_stare: str | None = None
    valoare: float | None = None                             # contul curajos, USD
    viata: int | None = None
    reper: float | None = None                               # netul Bătrânului, cu care se compară efectul unei hotărâri


# ---------- câte o verificare pentru fiecare fel de hotărâre: întoarce (valoarea curată, ce scrie pe ecran, setările de schimbat) ----------
def _intreg(v, lo, hi, mesaj) -> int:
    x = nr(v)
    if x is None or x != int(x) or not lo <= x <= hi:
        raise Respins(mesaj)
    return int(x)


def _logic(v) -> bool:
    if not isinstance(v, bool):
        raise Respins("Se așteaptă da sau nu.")
    return v


def _indrazneala(v, S, L, B, cine, t):
    v, a = _intreg(v, 1, 5, "Îndrăzneala e un număr întreg de la 1 la 5."), S["indrazneala"]
    if v == a:
        raise LaFel
    if cine != "cosmin":
        if abs(v - a) > 1:
            raise Respins(f"Cel mult o treaptă odată; acum e {a}.")
        u = B.una("SELECT MAX(t) FROM hotarari WHERE tip='curajos.indrazneala' AND stare='aplicata'")
        if u is not None and t - u < RITM_INDRAZNEALA_S:
            raise Respins(f"O treaptă la cel mult 6 ore; ultima schimbare a fost acum {durata(t - u)}.")
    return v, f"Îndrăzneala de la {a} la {v}", {"indrazneala": v}


def _curajos_pornit(v, S, L, B, cine, t):
    if _logic(v) == S["curajos_pornit"]:
        raise LaFel
    return v, "Contul curajos: " + ("pornit" if v else "oprit"), {"curajos_pornit": v}


def _piata(x, L):
    """„SOXL” sau „BTC” → PF_SOXLUSD, PF_XBTUSD, numai dacă piața există; altfel rămâne cum a fost scrisă și se respinge."""
    y = f"PF_{ {'BTC': 'XBT'}.get(x.upper(), x.upper())}USD" if isinstance(x, str) and not PIATA.fullmatch(x) else x
    return y if y in L.piete else x


def _lista_piete(cheie, alta, titlu, gol):
    def f(v, S, L, B, cine, t):
        v = [_piata(x, L) if isinstance(x, str) else x for x in v] if isinstance(v, list) else v
        if not isinstance(v, list) or not all(isinstance(x, str) and PIATA.fullmatch(x) for x in v):
            raise Respins("Se așteaptă o listă de piețe, scrise ca PF_SOXLUSD.")
        v, maxim = list(dict.fromkeys(v)), MAX_PIETE_COSMIN if cine == "cosmin" else MAX_PIETE
        if len(v) > maxim:
            raise Respins(f"Cel mult {maxim} piețe în listă.")
        if L.piete or cine != "cosmin":
            straine = [scurt(x) for x in v if x not in L.piete]
            if straine:
                raise Respins("Nu există printre piețele urmărite: " + ", ".join(straine[:5]) + ".")
        if sorted(v) == sorted(S[cheie]):
            raise LaFel
        rest, schimb = [x for x in S[alta] if x not in v], {cheie: v}
        if len(rest) != len(S[alta]):
            if cine != "cosmin":
                raise Respins("Apare și în cealaltă listă: " + ", ".join(scurt(x) for x in S[alta] if x in v) + ". O piață nu poate fi și oprită, și favorită.")
            schimb[alta] = rest
        return v, f"{titlu}: " + ", ".join(map(scurt, v)) if v else gol, schimb
    return f


ZILE_VII_CAMPION = 7                                         # `creiere/protocol.json`: campion.zile_vii_intregi


def _campion(v, S, L, B, cine, t):
    if v not in ("automat", BATRANUL) and not (isinstance(v, str) and ID.fullmatch(v) and v in L.vii):
        raise Respins("Poate conduce numai un creier viu, Bătrânul sau „automat”.")
    if v == S["campion"]:
        raise LaFel
    if cine == "claude" and L.hotarat_de == "coordonatorul" and v != "automat":
        raise Respins("Cine conduce a hotărât coordonatorul, după o regulă scrisă dinainte; alegerea ta nu ar trece peste ea.")      # altfel ar scrie „aplicată” și nu s-ar întâmpla nimic
    if cine != "cosmin" and B.una("SELECT 1 FROM hotarari WHERE tip='creiere.pensioneaza' AND stare='asteapta' AND valoare=?", json.dumps(v)):
        raise Respins("Așteaptă să iasă la pensie; nu mai poate conduce.")
    if cine != "cosmin" and v not in ("automat", BATRANUL) and (z := (L.creiere.get(v) or {}).get("zile_vii", 0)) < ZILE_VII_CAMPION:
        raise Respins(f"Are {z} din cele {ZILE_VII_CAMPION} zile vii care îi trebuie ca să conducă; până atunci stă în umbră.")      # aceeași regulă ca în fabrică; Cosmin poate alege pe oricine
    return v, "Campionul se alege singur" if v == "automat" else f"Conduce {L.vii.get(v, 'Bătrânul')}", {"campion": v}


def _viata_noua(v, S, L, B, cine, t):
    """Contul nu se mai resetează, oricine ar cere (hotărârea lui Cosmin, 27.12.2026): fiecare resetare tăia poziții de câteva ore și nu se mai vedea cât aduce una dusă până la capăt.
    O viață nouă vine numai după ce asta s-a golit, tot cu 10.000 USD."""
    if v is not True:
        raise Respins("Se așteaptă da.")
    if L.valoare is None or t - L.curajos_la > 300:
        raise Respins("Nu se știe acum cât mai are contul curajos.")
    if L.valoare >= S["capital_viata"] / 10:
        raise Respins(f"Contul nu se mai resetează. Viața de acum nu e golită: mai are {ro(L.valoare, 0)} USD.")
    u = B.rand("SELECT t, viata FROM hotarari WHERE tip='curajos.viata_noua' AND stare='asteapta' ORDER BY id DESC LIMIT 1")
    if u and t - u["t"] < 600:
        raise LaFel                                          # deja cerută; contul se închide ordonat
    return True, "Viață nouă pentru contul curajos", {"viata_noua": S["viata_noua"] + 1}


def _naste(v, S, L, B, cine, t):
    if not isinstance(v, dict):
        raise Respins("Lipsește descrierea creierului.")
    if not S["creiere_pornit"]:
        raise Respins("Fabrica de creiere e oprită din pagină.")
    if not L.specii:
        raise Respins("Fabrica de creiere nu a pornit încă.")
    if not isinstance(v.get("specie"), str) or v["specie"] not in L.specii:
        raise Respins("Specia nu există. Există: " + ", ".join(L.specii) + ".")
    par = v.get("parinte")
    if par is not None and not (isinstance(par, str) and (par in L.creiere or par in L.vii)):
        raise Respins("Părintele nu există.")
    g = v.get("grupuri")
    if not isinstance(g, list) or not g or not all(isinstance(x, str) and x in SURSE for x in g):
        raise Respins("Grupurile de intrări pot fi: " + ", ".join(SURSE) + ".")
    oprite = [x for x in g if not S["surse"].get(x, True)]
    if oprite:
        raise Respins("Surse oprite din pagină: " + ", ".join(oprite) + ".")
    a = v.get("ascuns")
    if not isinstance(a, list) or not 1 <= len(a) <= 3:
        raise Respins("Straturile ascunse: unul până la trei numere, de la 4 la 128.")
    rata = nr(v.get("rata"))
    if rata is None or not 1e-5 <= rata <= 1e-2:
        raise Respins("Rata de învățare e între 0,00001 și 0,01.")
    nume = v.get("nume")
    nume = nume if isinstance(nume, str) and re.fullmatch(r"[A-Za-zĂÂÎȘȚăâîșț0-9][A-Za-zĂÂÎȘȚăâîșț0-9 .-]{1,23}", nume) else None
    o = {"specie": v["specie"], "nume": nume, "parinte": par, "grupuri": [x for x in SURSE if x in g], "ascuns": [_intreg(x, 4, 128, "Un strat are între 4 și 128 de neuroni.") for x in a],
         "zile": _intreg(v.get("zile"), 3, 60, "Învață din 3 până la 60 de zile."), "rata": rata, "seminte": _intreg(v.get("seminte", 1), 1, 5, "Semințe: de la 1 la 5.")}
    n = B.una("SELECT COUNT(*) FROM hotarari WHERE tip='creiere.naste' AND stare='asteapta'")
    if n >= MAX_NASTERI:
        raise Respins(f"Sunt deja {n} creiere care așteaptă să se nască.")
    fel = {k: x for k, x in o.items() if k != "nume"}
    for r in B.randuri("SELECT t, valoare FROM hotarari WHERE tip='creiere.naste' AND stare IN ('asteapta','aplicata') AND t>?", t - 7 * ZI):
        if {k: x for k, x in json.loads(r["valoare"]).items() if k in fel} == fel:
            raise Respins(f"Același creier a fost cerut acum {durata(t - r['t'])}.")
    ce = f"Un creier nou: {nume or v['specie']}"
    return o, ce + (f", copilul lui {(L.creiere.get(par) or {}).get('nume') or L.vii.get(par) or par}" if par else ""), {}


def _pensioneaza(v, S, L, B, cine, t):
    if v == BATRANUL:
        raise Respins("Bătrânul rămâne mereu: cu el se compară toate.")
    if not isinstance(v, str) or v not in L.vii:
        raise Respins("Nu e printre creierele vii.")
    if v == S["campion"]:                                    # ales anume, nu de fabrică: cine l-a ales îl schimbă întâi
        raise Respins("Cosmin l-a ales să conducă: rămâne până îl schimbă sau îl eliberează el." if cine != "cosmin" and "campion" in B.fixate() else "A fost ales să conducă; schimbă întâi campionul.")
    if v == L.conduce:                                       # pus de fabrică sau de coordonator: fabrica nu l-ar scoate, iar cererea ar rămâne în așteptare
        raise Respins("Conduce acum plasa mare; cât conduce, nu iese la pensie.")
    asteapta = [json.loads(r["valoare"]) for r in B.randuri("SELECT valoare FROM hotarari WHERE tip='creiere.pensioneaza' AND stare='asteapta'")]
    if v in asteapta:
        raise LaFel
    if len([x for x in L.vii if x not in asteapta]) - 1 < MIN_VII:
        raise Respins(f"Rămân mereu cel puțin {MIN_VII} creiere vii, pe lângă Bătrânul.")
    return v, f"{L.vii[v]} iese la pensie", {}


def _ritm(v, S, L, B, cine, t):
    v = _intreg(v, 1, 24, "Ritmul nașterilor: de la 1 la 24 de ore.")
    if v == S["ritm_ore"]:
        raise LaFel
    return v, f"Un creier nou la fiecare {durata(v * ORA) if v > 1 else 'oră'}", {"ritm_ore": v}


def _putere(v, S, L, B, cine, t):
    if v not in PUTERI:
        raise Respins("Puterea de antrenare: mica, medie sau mare.")
    if v == S["putere"]:
        raise LaFel
    return v, "Puterea de antrenare: " + {"mica": "mică"}.get(v, v), {"putere": v}


def _creiere_pornit(v, S, L, B, cine, t):
    if _logic(v) == S["creiere_pornit"]:
        raise LaFel
    return v, "Antrenarea pe calculator: " + ("pornită" if v else "oprită"), {"creiere_pornit": v}


def _cand(v, S, L, B, cine, t):
    """Trei feluri, cu două setări: voia lui Cosmin (`creiere_pornit`) și dacă se așteaptă să închidă pagina (`antrenare_cand`)."""
    if v not in CAND:
        raise Respins("Antrenarea poate fi: acum nu, cât e pagina închisă sau mereu.")
    n = {"creiere_pornit": v != "nu", "antrenare_cand": S["antrenare_cand"] if v == "nu" else v}
    if all(S[k] == x for k, x in n.items()):
        raise LaFel
    return v, "Antrenarea pe calculator: " + {"nu": "oprită", "inchisa": "numai cât e pagina închisă", "mereu": "mereu"}[v], n


NUME_SURSE = {"valuri": "valurile", "binance": "Binance", "btc_eth": "Bitcoin și Ethereum", "ora": "ora din zi", "finantare": "finanțarea", "trecut": "trecutul pieței", "clasa": "felul pieței"}


def _surse(v, S, L, B, cine, t):
    if not isinstance(v, dict) or not v or not all(k in SURSE and isinstance(x, bool) for k, x in v.items()):
        raise Respins("Sursele pot fi: " + ", ".join(SURSE) + ", fiecare cu da sau nu.")
    n = {**S["surse"], **v}
    if n == S["surse"]:
        raise LaFel
    if not any(n.values()):
        raise Respins("Cel puțin o sursă rămâne pornită.")
    off = [NUME_SURSE[k] for k in SURSE if not n[k]]
    return n, "Creierele învață din toate sursele" if not off else "Creierele nu mai văd: " + ", ".join(off), {"surse": n}


def _claude_pornit(v, S, L, B, cine, t):
    if _logic(v) == S["claude_pornit"]:
        raise LaFel
    return v, "Claude: " + ("pornit" if v else "oprit"), {"claude_pornit": v}


def _apeluri(v, S, L, B, cine, t):
    v = _intreg(v, 1, 200, "Numărul de apeluri pe zi: de la 1 la 200.")
    if v == S["apeluri_max"]:
        raise LaFel
    return v, f"Claude: cel mult {cate(v, 'un apel', 'apeluri')} pe zi", {"apeluri_max": v}


def _trezeste(v, S, L, B, cine, t):
    r = rezerva.adormita(B, v) if numar_de_rand(v) else None
    if r is None:
        raise Respins("Nu e în Rezervă, sau s-a trezit deja.")
    return v, f"Din rezervă, în studiu: {r['nume']}", {}


def _simulare(v, S, L, B, cine, t):
    """Regula o verifică limbajul motorului, câmp cu câmp. Întoarce (regula curată, aceeași în cuvinte, amprenta); `aplica` scrie cererea."""
    if cine == "claude" and atelierul.cate_azi(B, cine, t) >= atelierul.PE_ZI:
        raise Respins(f"Azi s-au cerut deja {cate(atelierul.PE_ZI, 'o simulare', 'simulări')}.")
    try:
        regula, cuvinte, amprenta = atelierul.citeste_regula(v, B)
        atelierul.destul(B, regula, t)
    except atelierul.Refuz as e:                             # și cea fără destul istoric: refuzată pe loc, nu ocupă locul gândirii și nu ridică pragul
        raise Respins(str(e)) from None
    d = atelierul.facuta(B, amprenta, t)
    if d is not None and d["stare"] != "gata":
        raise LaFel
    if d is not None:
        c = json.loads(d["rezultat"])
        raise Respins(f"Aceeași simulare s-a calculat acum {durata(t - d['t'])}: {'a trecut' if c['trece'] else 'nu a trecut'}, {atelierul.in_cifre(c, True)}.")
    return (regula, cuvinte, amprenta), "Simulare: " + vorba(regula.get("nume"), 90), {}


# tip → (verificarea, numele scurt, setarea pe care Cosmin o poate fixa, starea la început)
CLAUDE = {"curajos.indrazneala": (_indrazneala, "Îndrăzneala", "indrazneala", "aplicata"), "curajos.pornit": (_curajos_pornit, "Contul curajos", "curajos_pornit", "aplicata"),
          "curajos.piete_oprite": (_lista_piete("piete_oprite", "piete_favorite", "Piețe oprite", "Nicio piață oprită"), "Piețe oprite", "piete_oprite", "aplicata"),
          "curajos.piete_favorite": (_lista_piete("piete_favorite", "piete_oprite", "Piețe favorite", "Nicio piață favorită"), "Piețe favorite", "piete_favorite", "aplicata"),
          "curajos.campion": (_campion, "Campionul", "campion", "aplicata"), "curajos.viata_noua": (_viata_noua, "Viață nouă", None, "asteapta"),
          "creiere.naste": (_naste, "Un creier nou", None, "asteapta"), "creiere.pensioneaza": (_pensioneaza, "La pensie", None, "asteapta"),
          "creiere.ritm_ore": (_ritm, "Ritmul nașterilor", "ritm_ore", "aplicata"), "creiere.putere": (_putere, "Puterea de antrenare", "putere", "aplicata"),
          "rezerva.trezeste": (_trezeste, "Trezirea din rezervă", None, "aplicata"), "simulare": (_simulare, "Simulare", None, "asteapta")}
COSMIN = {**CLAUDE, "creiere.pornit": (_creiere_pornit, "Fabrica de creiere", "creiere_pornit", "aplicata"), "creiere.cand": (_cand, "Când se antrenează", "antrenare_cand", "aplicata"), "creiere.surse": (_surse, "Sursele creierelor", "surse", "aplicata"),
          "claude.pornit": (_claude_pornit, "Claude", "claude_pornit", "aplicata"), "claude.apeluri_max": (_apeluri, "Apeluri pe zi", "apeluri_max", "aplicata")}
TIP_SETARE = {x[2]: k for k, x in COSMIN.items() if x[2]}
FIXABILE = {x[2] for x in CLAUDE.values() if x[2]}           # numai ce ar putea schimba și Claude; restul e oricum numai al lui Cosmin, deci nu are ce fixa sau elibera
FIXAT = "Cosmin a fixat asta: o schimbă numai el sau o eliberează din pagină."


def schema(simulari=False, tranzactii=False, lectie=True) -> dict:
    """Forma răspunsului, dată programului oficial prin --json-schema. Numai ASCII și fără semne speciale pentru linia de comandă din Windows; limitele fine le verifică `aplica`. `simulari`: numai când există motorul; `tranzactii`: numai când jucătorul lui
    Claude merge în contul curajos."""
    piete = {"type": "array", "items": {"type": "string"}}
    v = {"curajos.indrazneala": {"type": "integer", "enum": [1, 2, 3, 4, 5]}, "curajos.pornit": {"type": "boolean"}, "curajos.piete_oprite": piete, "curajos.piete_favorite": piete, "curajos.campion": {"type": "string"},
         "curajos.viata_noua": {"type": "boolean"}, "creiere.pensioneaza": {"type": "string"}, "creiere.ritm_ore": {"type": "integer"}, "creiere.putere": {"type": "string", "enum": list(PUTERI)}, "rezerva.trezeste": {"type": "integer"},
         "creiere.naste": {"type": "object", "additionalProperties": False, "required": ["specie", "grupuri", "ascuns", "zile", "rata"], "properties": {
             "specie": {"type": "string"}, "nume": {"type": ["string", "null"]}, "parinte": {"type": ["string", "null"]}, "grupuri": {"type": "array", "items": {"type": "string", "enum": list(SURSE)}},
             "ascuns": {"type": "array", "items": {"type": "integer"}}, "zile": {"type": "integer"}, "rata": {"type": "number"}, "seminte": {"type": "integer"}}}}
    obiect = lambda p, cer: {"type": "object", "additionalProperties": False, "required": cer, "properties": p}
    txt = {"type": "string"}
    sim = [obiect({"ce": {"const": "simulare"}, "valoare": atelierul.forma(), "idee": {"type": ["integer", "null"]}, "de_ce": txt, "gresit_daca": txt}, ["ce", "valoare", "de_ce"])] if simulari else []
    return obiect({"bilant": txt, "raspuns": txt,
                   "hotarari": {"type": "array", "items": {"anyOf": [obiect({"ce": {"const": k}, "valoare": v[k], "de_ce": txt, "gresit_daca": txt}, ["ce", "valoare", "de_ce", "gresit_daca"]) for k in v] + sim}},
                   "idei": {"type": "array", "items": obiect({"titlu": txt, "text": txt}, ["titlu", "text"])},
                   "idei_stare": {"type": "array", "items": obiect({"id": {"type": "integer"}, "stare": {"type": "string", "enum": ["studiu", "exercitiu", "rezerva", "rezolvata"]}, "motiv": txt, "trezire": txt}, ["id", "stare", "motiv"])},
                   "lectii": {"type": "array", "items": txt}, **(trader.forma(lectie) if tranzactii else {})}, ["bilant", "raspuns", "hotarari", *((*(("lectia",) if lectie else ()), "tranzactii", "inchide") if tranzactii else ())])


# ---------- aplicarea ----------
def _scrie(B: Baza, t, cine, tip, valoare, ce, de_ce, gresit, stare, motiv, apel, L: Lume) -> int:
    contul = tip.startswith("curajos.") and stare != "respinsa" and L.valoare is not None and t - L.curajos_la < 600
    return B.pune("INSERT INTO hotarari (t, cine, tip, valoare, ce, de_ce, gresit_daca, stare, motiv, apel, cont_la, viata, reper_la) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", t, cine, tip,
                  json.dumps(valoare, ensure_ascii=False), ce, de_ce or None, gresit or None, stare, motiv, apel, L.valoare if contul else None, L.viata, L.reper if contul else None)


def aplica(B: Baza, L: Lume, lista, cine: str, t: float, apel=None, maxim=3) -> list[dict]:
    """Trece fiecare cerere prin lista închisă și scrie ce s-a hotărât. Întoarce [{tip, ce, stare, motiv}] pentru jurnal; „la_fel” = era deja așa, nu se scrie nimic."""
    voie, rez, nou, cate_ = COSMIN if cine == "cosmin" else CLAUDE, [], False, {True: 0, False: 0}      # simulările se numără separat de schimbări
    with B:
        for i, h in enumerate(lista[:MAX_CERERI] if isinstance(lista, list) else [lista]):
            h = h if isinstance(h, dict) else {"ce": h if isinstance(h, str) else None}
            tip, v = h.get("ce"), h.get("valoare")
            de_ce, gresit = (vorba(h.get(k), 400) for k in ("de_ce", "gresit_daca"))
            if not isinstance(tip, str) or tip not in voie:
                tip, ce, motiv, v = "necunoscut", "Cerere în afara listei: " + (curata(str(tip), 60) or "fără nume"), "Nu e pe lista lucrurilor care se pot schimba.", None
            else:
                verifica, nume, cheie, stare = voie[tip]
                S, motiv = B.setari(), None
                try:
                    v, ce, schimb = verifica(v, S, L, B, cine, t)
                    cate_[tip == "simulare"] += 1
                    if tip == "simulare":
                        motiv = f"Cel mult {cate(atelierul.PE_GANDIRE, 'o simulare', 'simulări')} odată." if cate_[True] > atelierul.PE_GANDIRE else None
                    elif cate_[False] > maxim:
                        motiv = f"Cel mult {maxim} schimbări odată."
                    elif cine != "cosmin" and cheie and cheie in B.fixate():
                        motiv = FIXAT
                except LaFel:
                    rez.append({"tip": tip, "ce": nume, "stare": "la_fel", "motiv": None})
                    continue
                except sqlite3.Error:
                    raise                                    # baza, nu cererea: totul se dă înapoi și se reia
                except Exception as e:  # noqa: BLE001 — o valoare ciudată se respinge; nu oprește restul răspunsului
                    if not isinstance(e, Respins):
                        e = "Valoarea nu se poate citi."
                    motiv = FIXAT if cine != "cosmin" and cheie and cheie in B.fixate() else str(e)
                    v = json.loads(json.dumps(v, default=str)[:400]) if _scurt_json(v) else None
                    ce = f"Simulare: {vorba(h['valoare'].get('nume'), 90) or 'fără nume'}" if tip == "simulare" and isinstance(h.get("valoare"), dict) else nume if v is None or isinstance(v, (dict, bool)) else f"{nume}: {curata(', '.join(scurt(str(x)) for x in v) if isinstance(v, list) else str(v), 80)}"
            if tip == "simulare" and isinstance(v, tuple):
                v, cuvinte, amprenta = v
            if motiv:
                if cine == "cosmin":
                    raise Respins(motiv)                     # Cosmin primește motivul pe loc, în pagină
                if not B.una("SELECT 1 FROM hotarari WHERE cine=? AND tip=? AND ce=? AND stare='respinsa' AND t>? AND (tip!='simulare' OR motiv=?)", cine, tip, ce, t - ZI, motiv):      # aceeași cerere respinsă nu umple ecranul; la o simulare, alt motiv e o știre nouă
                    _scrie(B, t, cine, tip, v, ce, de_ce, gresit, "respinsa", motiv, apel, L)
                rez.append({"tip": tip, "ce": ce, "stare": "respinsa", "motiv": motiv})
                continue
            if not nou and tip not in ("simulare", "rezerva.trezeste"):      # numai ce ajunge în comenzi.json
                B.seteaza("nr", B.ia("nr") + 1, t=t)
                nou = True
            if tip == "rezerva.trezeste":
                rezerva.trezeste(B, rezerva.adormita(B, v), t, cine, de_ce or "Cerută din nou.", "studiu")
            if tip == "creiere.naste":
                v = {"id": f"c-{B.ia('nr')}-{i + 1}", **v, "cerut_de": "cosmin" if cine == "cosmin" else "claude", "de_ce": de_ce}
            for k, x in schimb.items():
                B.seteaza(k, x, cine, t, True if cine == "cosmin" and k == cheie and k in FIXABILE else None)
            if tip == "curajos.campion":                     # ales de Cosmin: o pensionare cerută înainte și încă nefăcută cade
                B.pune("UPDATE hotarari SET stare='respinsa', motiv='A fost ales să conducă.' WHERE tip='creiere.pensioneaza' AND stare='asteapta' AND valoare=?", json.dumps(v, ensure_ascii=False))
            id_ = _scrie(B, t, cine, tip, v, ce, de_ce, gresit, stare, None, apel, L)
            if tip == "simulare":
                atelierul.noteaza(B, t, cine, v, cuvinte, amprenta, de_ce, h.get("idee") if numar_de_rand(h.get("idee")) else None, id_)
            rez.append({"tip": tip, "ce": ce, "stare": stare, "motiv": None})
    return rez


def _scurt_json(v) -> bool:
    try:
        return len(json.dumps(v)) <= 400
    except (TypeError, ValueError, RecursionError):
        return False


def setare(B: Baza, L: Lume, cheie, valoare, t: float) -> dict:
    """Ce schimbă Cosmin din pagină: se aplică imediat și rămâne fixat până îl eliberează el."""
    tip = TIP_SETARE.get(cheie) if isinstance(cheie, str) else None
    if tip is None:
        raise Respins("Setarea nu există.")
    r = aplica(B, L, [{"ce": tip, "valoare": valoare}], "cosmin", t)[0]
    if r["stare"] == "la_fel" and cheie in FIXABILE:
        with B:
            B.seteaza(cheie, B.setari()[cheie], "cosmin", t, True)      # aceeași valoare, dar de acum e hotărârea lui
    return r


def elibereaza(B: Baza, cheie, t: float):
    if cheie not in FIXABILE:
        raise Respins("Setarea asta o schimbi oricum numai tu." if cheie in TIP_SETARE else "Setarea nu există.")
    if cheie in B.fixate():
        with B:
            B.pune("UPDATE setari SET fixat=0 WHERE cheie=?", cheie)
            _scrie(B, t, "cosmin", TIP_SETARE[cheie] + ".liber", None, COSMIN[TIP_SETARE[cheie]][1] + ": o poate schimba din nou Claude", None, None, "aplicata", None, None, Lume())


# ---------- idei și lecții ----------
def numar_de_rand(x) -> bool:
    """Un număr care poate fi al unui rând din bază (SQLite nu primește întregi mai mari de 63 de biți)."""
    return isinstance(x, int) and not isinstance(x, bool) and 0 < x < 1 << 63


def _amprenta(text) -> str:
    return re.sub(r"\W+", " ", text).casefold().strip()


def idee(B: Baza, titlu, text, cine, t: float) -> int | None:
    """O idee nouă; aceeași idee nu se scrie de două ori. Întoarce numărul ei sau None."""
    text = vorba(text, 4000, True)
    titlu = vorba(titlu, 90) or curata(re.split(r"(?<=[.!?])\s|\n", text)[0], 70)
    if not text and not titlu:
        return None
    text, am = text or titlu, {_amprenta(titlu), _amprenta(text)}
    if any(_amprenta(r["titlu"]) in am or _amprenta(r["text"]) in am for r in B.randuri("SELECT titlu, text FROM idei WHERE stare!='rezolvata' ORDER BY id DESC LIMIT 400") + B.randuri("SELECT nume AS titlu, ce AS text FROM rezerva WHERE stare='doarme'")):
        return None                                          # o are deja, pe listă sau în Rezervă (de acolo se trezește, nu se scrie a doua oară)
    if cine != "cosmin" and B.una("SELECT COUNT(*) FROM idei WHERE cine=? AND stare IN ('noua','studiu')", cine) >= MAX_IDEI:
        return None                                          # întâi le duce la capăt pe cele deschise
    return B.pune("INSERT INTO idei (t, cine, titlu, text, stare, schimbat_la, vazuta) VALUES (?,?,?,?,'noua',?,?)", t, cine, titlu, text, t, int(cine != "cosmin"))


def idee_stare(B: Baza, id_, stare, motiv, cine, t: float, trezire=None):
    """Verdictul nu-l dă cel care a avut ideea și nici Claude: „cont” vine din socoteală (coordonatorul, cu motivul ei) sau de la Cosmin. Ce nu merge nu se aruncă: trece în Rezervă, cu motivul și cu semnul
    care ar trezi-o (`trezire`); de acolo se întoarce în studiu. „Respinsă” spune numai Cosmin sau coordonatorul. „Rezolvată” = o cerere de reparație care s-a făcut: nu are ce căuta în Rezervă, unde stau numai
    lucruri care ar mai putea merge."""
    r = B.rand("SELECT * FROM idei WHERE id=?", id_) if numar_de_rand(id_) else None
    if r is None:
        raise Respins("Ideea nu există.")
    if stare not in STARI_IDEE:
        raise Respins("Starea unei idei: noua, studiu, exercitiu, cont, rezolvata sau respinsa.")
    motiv = vorba(motiv, 500) or None
    if cine == "claude":
        stare = "rezerva" if stare == "respinsa" else stare
        if stare == "rezolvata" and not (r["cine"] == "claude" and CERERE.match(r["titlu"])):
            raise Respins("Rezolvată se scrie numai la o cerere pentru coordonator; o idee de încercat trece în rezervă.")
        if stare not in ("studiu", "exercitiu", "rezerva", "rezolvata"):
            raise Respins("O idee intră în cont numai după regula scrisă înainte, nu la cererea lui Claude.")
        if r["stare"] in ("cont", "respinsa", "rezolvata") and stare != r["stare"]:
            raise Respins("Ideea are deja verdict.")
        if r["stare"] == "rezerva" and stare == "exercitiu":
            raise Respins("Din Rezervă trece întâi în studiu; în exercițiu urcă singură, când o arată cifrele.")
    if cine != "cosmin" and not motiv:
        raise Respins("Lipsește motivul.")
    if stare == r["stare"] and motiv == r["motiv"]:
        return
    if stare == "rezerva":
        rezerva.pune(B, t, r["titlu"], r["text"], motiv, None, trezire, "coordonator", r["cine"], idee=id_)
    elif r["stare"] == "rezerva" and stare == "rezolvata":
        B.pune("UPDATE rezerva SET stare='inchisa', verificat_la=? WHERE idee=? AND stare='doarme'", t, id_)      # rămâne scris, dar nu se mai verifică și nu se mai arată
    elif r["stare"] == "rezerva":
        d = B.rand("SELECT * FROM rezerva WHERE idee=? AND stare='doarme'", id_)
        if d:
            rezerva.trezeste(B, d, t, cine, motiv, stare)
            return
    B.pune("UPDATE idei SET stare=?, motiv=?, schimbat_la=? WHERE id=?", stare, motiv if motiv or cine != "cosmin" else r["motiv"], t, id_)


def inchide_rezolvate(B: Baza, t: float):
    """La pornire: cererile de reparație trecute în Rezervă numai fiindcă nu exista starea „rezolvată”."""
    for r in B.randuri("SELECT * FROM idei WHERE cine='claude' AND stare='rezerva' AND motiv LIKE 'Rezolvat%'"):
        if CERERE.match(r["titlu"]):
            with B:
                idee_stare(B, r["id"], "rezolvata", r["motiv"], "claude", t)


def lectie(B: Baza, text, cine, t: float) -> int | None:
    text = vorba(text, 400)
    if len(text) < 8 or any(_amprenta(r["text"]) == _amprenta(text) for r in B.randuri("SELECT text FROM lectii ORDER BY id DESC LIMIT 300")):
        return None
    return B.pune("INSERT INTO lectii (t, cine, text) VALUES (?,?,?)", t, cine, text)


def _in_rezerva(B: Baza, x: dict, t: float) -> str:
    """Din cutia coordonatorului: un lucru nou oprit ({nume, ce, de_ce_oprit, cifra, trezire, unde, urmatoarea}) sau o verificare făcută ({id, ultimul, urmatoarea})."""
    if "id" in x:
        r = rezerva.adormita(B, x["id"]) if numar_de_rand(x["id"]) else None
        text = vorba(x.get("ultimul"), 300)
        if r is None or not text:
            return "verificare din rezervă necitită: lipsește rândul sau textul"
        B.pune("UPDATE rezerva SET ultimul=?, verificat_la=?, urmatoarea=? WHERE id=?", text, t, rezerva._data(x.get("urmatoarea")) or t + rezerva.PAS_S[r["unde"]], r["id"])
        rezerva._adauga(B, r, t, text)
        return f"rezerva {r['id']} verificată"
    id_ = rezerva.pune(B, t, x.get("nume"), x.get("ce"), x.get("de_ce_oprit"), x.get("cifra"), x.get("trezire"), x.get("unde") if isinstance(x.get("unde"), str) else "coordonator", "orchestrator", x.get("cheie"), rezerva._data(x.get("urmatoarea")))
    return f"în rezervă: {id_}" if id_ else "rând de rezervă necitit: lipsește numele sau locul verificării"


def primeste(B: Baza, L: Lume, d: dict, cine: str, t: float, apel=None, la=(), maxim=3) -> dict:
    """Un răspuns întreg (al lui Claude sau din cutie): totul într-o singură tranzacție. `la` = mesajele lui Cosmin la care răspunde."""
    lista = lambda k, n: [x for x in (d.get(k) if isinstance(d.get(k), list) else [])][:n]
    note = []
    with B:
        rez = aplica(B, L, d.get("hotarari") if isinstance(d.get("hotarari"), list) else [], cine, t, apel, maxim)
        for x in lista("idei", maxim):
            if isinstance(x, dict) and idee(B, x.get("titlu"), x.get("text"), cine, t):
                note.append("idee nouă")
        for x in lista("idei_stare", 10):
            x = x if isinstance(x, dict) else {}
            try:
                idee_stare(B, x.get("id"), x.get("stare"), x.get("motiv"), cine, t, x.get("trezire"))
            except Respins as e:
                note.append(f"stare de idee respinsă: {e}")
        for x in lista("rezerva", 20) if cine == "orchestrator" else ():
            note.append(_in_rezerva(B, x if isinstance(x, dict) else {}, t))
        for x in lista("lectii", maxim):
            if lectie(B, x, cine, t):
                note.append("lecție nouă")
        text, id_ = vorba(d.get("raspuns"), 4000, True), None
        if text:
            id_ = B.mesaj(cine, text, "raspuns", t, apel)
        for m in la:
            B.pune("UPDATE mesaje SET stare='raspuns', apel=? WHERE id=? AND cine='cosmin'", apel, m)
    straine = [k for k in d if k not in ("bilant", "raspuns", "hotarari", "idei", "idei_stare", "lectii", "la", "cine", *(("rezerva",) if cine == "orchestrator" else ("tranzactii", "inchide")))]
    if straine:
        note.append("câmpuri neștiute, lăsate deoparte: " + curata(", ".join(map(str, straine)), 120))
    return {"hotarari": rez, "raspuns": id_, "note": note}


# ---------- ce s-a întâmplat după ----------
def confirma(B: Baza, L: Lume, t: float) -> bool:
    """O naștere, o pensionare sau o viață nouă e „aplicată” abia când modulul ei a făcut-o. Întoarce True dacă s-a schimbat lista de comenzi."""
    schimbat = False
    for r in B.randuri("SELECT id, t, tip, valoare, viata FROM hotarari WHERE stare='asteapta'"):
        v, stare, motiv = json.loads(r["valoare"]), None, None
        if r["tip"] == "creiere.naste":
            if v.get("id") in L.preluate:
                stare = "aplicata"
            elif L.creiere_la > r["t"] + 2 * ZI and t - L.creiere_la < ORA:
                stare, motiv = "respinsa", "Fabrica nu a preluat-o în două zile."
        elif r["tip"] == "creiere.pensioneaza":
            if L.creiere_la > r["t"] and L.vii and v not in L.vii:
                stare = "aplicata"
        elif r["tip"] == "curajos.viata_noua" and L.viata is not None and L.curajos_la > r["t"] and (r["viata"] is None or L.viata > r["viata"]):
            stare = "aplicata"
        if stare:
            with B:
                B.pune("UPDATE hotarari SET stare=?, motiv=? WHERE id=?", stare, motiv, r["id"])
                if r["tip"].startswith("creiere."):
                    B.seteaza("nr", B.ia("nr") + 1, t=t)
                    schimbat = True
    return schimbat


def masoara(B: Baza, L: Lume, t: float):
    """După 24 de ore se scrie cât are contul, ca fiecare hotărâre să aibă un înainte și un după (și cât a făcut Bătrânul în același timp)."""
    if L.valoare is None or t - L.curajos_la > 600:
        return
    for r in B.randuri("SELECT id FROM hotarari WHERE stare='aplicata' AND cont_la IS NOT NULL AND masurat_la IS NULL AND t<=?", t - ZI):
        B.pune("UPDATE hotarari SET cont_dupa=?, viata_dupa=?, reper_dupa=?, masurat_la=? WHERE id=?", L.valoare, L.viata, L.reper, t, r["id"])


# ---------- comenzile ----------
CINE_COMANDA = {"orchestrator": "coordonator", "cosmin": "cosmin", "claude": "claude"}


def comenzi(B: Baza, t: float | None = None) -> dict:
    """Exact forma din contract; `creiere.pornit` = e voie acum (hotărârea lui Cosmin și, dacă așa a ales, pagina închisă), iar `creiere.asteapta_pagina` = numai pagina deschisă îl ține pe loc; `scris_la` îl pune scrierea. `campion_cine` = cine a ales campionul („cosmin”, „claude”, „coordonator”; „aplicatia” cât nu l-a ales nimeni): contul curajos pune alegerea lui Cosmin
    peste hotărârea coordonatorului, iar pe a lui Claude, sub ea."""
    S, cine = B.setari(), B.una("SELECT cine FROM setari WHERE cheie='campion'")
    voie = e_voie(S["creiere_pornit"], S["antrenare_cand"], t)
    val = lambda tip: [json.loads(r["valoare"]) for r in B.randuri("SELECT valoare FROM hotarari WHERE tip=? AND stare='asteapta' ORDER BY id", tip)]
    return {"versiune": 1, "scris_la": 0, "nr": S["nr"],
            "curajos": {"pornit": S["curajos_pornit"], "indrazneala": S["indrazneala"], "piete_oprite": S["piete_oprite"], "piete_favorite": S["piete_favorite"], "campion": S["campion"], "campion_cine": CINE_COMANDA.get(cine, "aplicatia"), "viata_noua": S["viata_noua"], "capital_viata": S["capital_viata"]},
            "creiere": {"pornit": voie, "asteapta_pagina": bool(S["creiere_pornit"]) and not voie, "ritm_ore": S["ritm_ore"], "putere": S["putere"], "vii_max": S["vii_max"], "surse": S["surse"], "nasteri": val("creiere.naste"), "pensionari": [x for x in val("creiere.pensioneaza") if x != S["campion"]]}}


def scrie_comenzi(B: Baza, dosar, t: float, vechi: dict | None) -> bool:
    """Scrie numai dacă s-a schimbat ceva față de ce e pe disc. False = fișierul e ținut de altcineva, se reia la pasul următor."""
    c = comenzi(B, t)
    if vechi and {**vechi, "scris_la": 0} == c:
        return True
    return scrie_atomic(Path(dosar) / "comenzi.json", {**c, "scris_la": round(t, 1)})
