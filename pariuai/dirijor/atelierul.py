"""Legătura cu Atelierul (`pariuai/atelier/`): Claude cere o simulare în limbajul mic și închis al motorului, motorul o calculează singur în fundal, iar rezultatul se întoarce aici și mută ideea.

Drumul: hotărârea „simulare” se verifică pe loc cu limbajul motorului și cu câtă istorie are clasa cerută (una care nu are din ce fi judecată se întoarce cu motivul și nu se numără), apoi se scrie în tabelul `simulari` în aceeași tranzacție cu răspunsul; abia după aceea pleacă în coada motorului (o cădere între ele nu pierde
și nu dublează nimic). Când motorul a terminat: trece → ideea urcă în „exercițiu” (brațul mic îl pornește motorul); nu trece → ideea intră în Rezervă, cu cifrele. Un braț oprit de motor își duce ideea înapoi în Rezervă.
Fără motor, felul acesta de hotărâre nici nu apare în lista lui Claude.

Din motor se folosesc numai `cere`, `rezultat`, `stare`, `activ`, listele din `limbaj` și numărătoarea din `acoperire`; el reface singur, lunar, regulile cu braț viu și pe cele cu t peste 1, iar aici se citește ce a ieșit. Orele lui sunt în milisecunde."""
from __future__ import annotations

import json
from pathlib import Path

from . import rezerva
from .unelte import ORA, ZI, ascunde, cate, curata, durata, inceputul_zilei, neutru, nr, ro, vorba

PE_GANDIRE, PE_ZI, LA_RAND = 1, 20, 3                        # cu atâtea la rând nu se mai cere alta; din cele 24 pe zi ale motorului, patru rămân coordonatorului și verificărilor din Rezervă
OP = {"sub": "<", "peste": ">", "egal": "=", "‹": "<", "›": ">", "<": "<", ">": ">", "=": "="}      # semnele „<” și „>” nu trec prin linia de comandă din Windows: Claude scrie cuvinte
ASCUNS = ("trece", "nu trece", "prea puține")
ASTEAPTA_MAX_S = 3 * ZI
PUTINE = 30                                                  # sub atâtea tranzacții pe istoricul văzut, o regulă nu a fost judecată, ci numai s-a potrivit prea rar
BRATE = 12                                                   # câte brațe mici ține motorul deodată


class Refuz(Exception):
    """Simularea nu se poate cere; textul e motivul pentru cel care a cerut-o."""


class PreaPutin(Refuz):
    """Regula e bună, dar clasa ei nu are destul istoric. `de_la` = clipa de la care va avea, sau None."""

    def __init__(self, motiv, de_la=None):
        super().__init__(motiv)
        self.de_la = de_la


def motor():
    """Modulul motorului, sau None cât nu există ori nu se poate încărca."""
    try:
        from .. import atelier
        return atelier if all(callable(getattr(atelier, x, None)) for x in ("cere", "rezultat", "stare")) else None
    except Exception:  # noqa: BLE001 — un motor stricat nu are voie să oprească discuția
        return None


def limbajul():
    try:
        from ..atelier import limbaj
        return limbaj if callable(getattr(limbaj, "verifica", None)) else None
    except Exception:  # noqa: BLE001
        return None


def numaratoarea():
    """Câtă istorie are fiecare clasă (`acoperire.py` al motorului); None la un motor care nu o socotește."""
    try:
        from ..atelier import acoperire
        return acoperire if callable(getattr(acoperire, "verdict", None)) and callable(getattr(acoperire, "pe_scurt", None)) else None
    except Exception:  # noqa: BLE001
        return None


def _date(B) -> Path:
    return Path(B.cale).parent.parent                        # date/dirijor/dirijor.db → date


def gata(date, radacina=None) -> bool:
    """Motorul există, are steagul pornit și istoricul de prețuri: abia atunci i se spune lui Claude că poate cere simulări."""
    m = motor()
    try:
        return m is not None and limbajul() is not None and (radacina is None or not callable(getattr(m, "activ", None)) or bool(m.activ(radacina))) and _starea(m, date).get("stare") != "fara_istoric"
    except Exception:  # noqa: BLE001
        return False


def _starea(m, date) -> dict:
    s = m.stare(data_dir=date)
    return s if isinstance(s, dict) else {}


def _brate(s) -> list[dict]:
    """Brațele vii din starea motorului."""
    return [x for x in s["brate"][:40] if isinstance(x, dict) and isinstance(x.get("id"), str)] if isinstance(s.get("brate"), list) else []


def defect(date, t) -> str | None:
    """Ce nu merge la motorul pornit, într-o jumătate de frază; None = merge."""
    m = motor()
    if m is None:
        return "nu e instalat"
    s = _starea(m, date)
    if s.get("stare") == "fara_istoric":
        return "nu are istoricul de prețuri pe calculatorul acesta"
    q = [_clipa(x.get("ceruta_la")) for x in (s.get("in_coada") if isinstance(s.get("in_coada"), list) else []) if isinstance(x, dict)]
    asteapta = t - min((x for x in q if x), default=t)
    if asteapta > 6 * ORA and not s.get("pauza"):
        return f"nu mai calculează: cea mai veche simulare așteaptă de {durata(asteapta)}"
    return "nu mai primește prețurile zilnice de la bursă" if s.get("eroare_zi") and t - (_clipa(s.get("panou_la")) or t) > 3 * ZI else None


# ---------- cererea ----------
def _semne(v):
    """Regula cu „sub”, „peste”, „egal” scrise ca semnele motorului; o condiție fără semn și fără prag rămâne numai cu seria ei (ea dă sensul). Restul neatins, ca motorul să spună el ce nu e bun."""
    def c_(c):
        if not isinstance(c, dict):
            return c
        c = {k: x for k, x in c.items() if x is not None and (k != "fata_de" or c.get("op") is not None or c.get("prag") is not None)}
        return {**c, "op": OP[c["op"].strip().lower()]} if isinstance(c.get("op"), str) and c["op"].strip().lower() in OP else c
    return {**v, "cand": [c_(c) for c in v["cand"]]} if isinstance(v, dict) and isinstance(v.get("cand"), list) else v


def destul(B, regula, t):
    """PreaPutin, cu motivul adevărat și cu ce se poate cere în loc, dacă regula nu are cum să fie judecată pe istoricul de acum."""
    a, m = numaratoarea(), motor()
    try:
        x = a.verdict(regula, _starea(m, _date(B)).get("acoperire"), t) if a is not None and m is not None else None
    except Exception:  # noqa: BLE001 — o numărătoare de necitit nu oprește o cerere: motorul verifică și el, exact
        x = None
    if x:
        raise PreaPutin(ascunde(x["motiv"], 300), nr(x.get("de_la")))


def citeste_regula(v, B=None) -> tuple[dict, str, str]:
    """(regula curată, aceeași într-o frază, amprenta ei) sau Refuz cu motivul motorului. Cu baza, se cer și serii care au istoric pe calculatorul acesta."""
    l, m = limbajul(), motor()
    if l is None or m is None:
        raise Refuz("Atelierul nu a pornit încă.")
    try:
        r = l.verifica(_semne(v), (_starea(m, _date(B)).get("serii") or None) if B is not None else None)
        return r, vorba(l.in_cuvinte(r), 600), str(l.amprenta(r))
    except Exception as e:  # noqa: BLE001 — Refuz-ul motorului sau o regulă pe care nu o poate citi
        raise Refuz(ascunde(str(e), 300) or "Regula nu se poate citi.") from None


def facuta(B, amprenta, t) -> dict | None:
    """Aceeași regulă, cerută deja în ultimele 30 de zile."""
    return B.rand("SELECT * FROM simulari WHERE amprenta=? AND t>? AND stare IN ('de_trimis','asteapta','gata') ORDER BY id DESC LIMIT 1", amprenta, t - 30 * ZI)


def cate_azi(B, cine, t) -> int:
    return B.una("SELECT COUNT(*) FROM simulari WHERE cine=? AND t>=? AND rezerva IS NULL", cine, inceputul_zilei(t)) or 0


def noteaza(B, t, cine, regula, cuvinte, amprenta, de_ce, idee=None, hotarare=None, rand_rezerva=None) -> int:
    """Scrie cererea; pleacă la motor abia după ce tranzacția e încheiată. Fără idee legată, se face una, ca drumul ei să se vadă; o regulă cu numele unui rând din Rezervă îl trezește pe acela și se întoarce tot pe el."""
    r = B.rand("SELECT id, stare FROM idei WHERE id=?", idee) if idee else None
    if rand_rezerva is None:
        d = B.rand("SELECT * FROM rezerva WHERE stare='doarme' AND nume=?", vorba(regula.get("nume"), 90)) if r is None else None
        if d:
            idee = rezerva.trezeste(B, d, t, cine, "Se încearcă în atelier.", "studiu")
        elif r is None or r["stare"] in ("cont", "respinsa", "rezolvata"):
            idee = B.pune("INSERT INTO idei (t, cine, titlu, text, stare, motiv, schimbat_la, vazuta) VALUES (?,?,?,?,'studiu',?,?,1)", t, cine, vorba(regula.get("nume"), 90) or "O simulare", " ".join(x for x in (vorba(de_ce, 600), cuvinte) if x), "Se calculează în atelier.", t)
        else:
            if r["stare"] == "rezerva":
                d = B.rand("SELECT * FROM rezerva WHERE idee=? AND stare='doarme'", idee)
                if d:
                    rezerva.trezeste(B, d, t, cine, "Se încearcă altfel, în atelier.", "studiu")
            if r["stare"] != "exercitiu":                    # o variantă nouă nu o dă jos pe cea care a trecut deja
                B.pune("UPDATE idei SET stare='studiu', motiv='Se calculează în atelier.', schimbat_la=? WHERE id=?", t, idee)
    return B.pune("INSERT INTO simulari (t, cine, nume, regula, cuvinte, de_ce, amprenta, stare, idee, hotarare, rezerva) VALUES (?,?,?,?,?,?,?,'de_trimis',?,?,?)", t, cine, vorba(regula.get("nume"), 90) or "O simulare", json.dumps(regula, ensure_ascii=False), cuvinte,
                  vorba(de_ce, 400) or None, amprenta, idee, hotarare, rand_rezerva)


# ---------- motorul ----------
def cifre(r) -> dict | None:
    """Din rezultatul motorului, numai cifrele de care avem nevoie, cu numele noastre. None = încă nu e gata. (Motorul: `rezultat` = {trece, ascuns, t, prag_t, n, net_pb, de_ce_nu, vazut: {…}}.)"""
    if not isinstance(r, dict) or r.get("stare") != "gata" or not isinstance(r.get("rezultat"), dict):
        return None
    e = r["rezultat"]
    v = e["vazut"] if isinstance(e.get("vazut"), dict) else {}
    x = lambda k: nr(v.get(k)) if nr(v.get(k)) is not None else nr(e.get(k))
    ani, luna, nu = v.get("pe_ani"), v.get("luna_rea"), e.get("de_ce_nu")
    ani = {str(k): nr(y.get("net_pb")) if isinstance(y, dict) else nr(y) for k, y in (list(ani.items())[-12:] if isinstance(ani, dict) else ())}
    a, k_ = (e[q] if isinstance(e.get(q), dict) else {} for q in ("pe_activ", "pe_contract"))
    baza = {"activ_n": int(nr(a["n"])), "activ_pb": nr(a.get("net_pb")), "activ_t": nr(a.get("t")), "contract_n": int(nr(k_.get("n")) or 0), "contract_pb": nr(k_.get("net_pb"))} if nr(a.get("n")) else {}      # partea veche, pe activul de bază
    return {"n": int(x("n") or 0), "net_pb": x("net_pb"), "t": x("t"), "prag_t": x("prag_t"), "ascuns": e.get("ascuns") if e.get("ascuns") in ASCUNS else None, "trece": e.get("trece") is True,
            "zile": x("zile"), "piete": x("piete"), "plus_pct": x("castigatoare_pct"), "net_cost_15_pb": x("net_cost_15_pb"), "la_intamplare_pb": x("la_intamplare_pb"), "an_pct": x("an_pct"), "scadere_max_pct": x("scadere_max_pct"), "luna_rea_pct": nr(luna.get("pct")) if isinstance(luna, dict) else None,
            "pe_ani": {k: y for k, y in ani.items() if y is not None and k.isdigit()}, "motiv": ascunde("; ".join(str(y) for y in nu[:6]), 400) or None if isinstance(nu, list) else None, **baza}


def _clipa(x) -> float | None:
    """Motorul scrie în milisecunde."""
    return nr(x) / 1000 if nr(x) is not None else None


def _de_la(x) -> float | None:
    """La un eșec din lipsă de istoric, clipa de la care motorul socotește că va fi destul."""
    r = x.get("rezultat") if isinstance(x, dict) else None
    return nr(r.get("de_la")) if isinstance(r, dict) else None


def _pe_rand(motiv) -> str:
    """Motivul, așa cum stă pe rândul din Rezervă, unde îl citește și Cosmin: ce lipsește și de când va fi destul, fără sfaturile pentru Claude și cu numele obișnuit al clasei."""
    a, b = motiv.find(" Cere în loc "), motiv.find(" Aici va fi ")
    motiv = motiv if a < 0 else motiv[:a] + (motiv[b:] if b > a else "")
    for k, v in getattr(limbajul(), "CLASE", {}).items():
        motiv = motiv.replace(f"clasa „{k}”", f"clasa „{v}”")
    return "Atelierul: " + motiv


def _cheia(d) -> dict:
    """Cheia unui rând din Rezervă: `simulare` = regula lui, `atelier` = numărul ei la motor, după primul calcul."""
    try:
        x = json.loads(d["cheie"] or "{}")
    except ValueError:
        x = None
    return x if isinstance(x, dict) else {}


def in_cifre(c, scurt=False) -> str:
    """„214 tranzacții, +12,0 pb în medie, t 2,4 din 3,1 cerut; pe ultimele 90 de zile, ascunse: nu trece”."""
    s = "nicio tranzacție pe istoric" if not c["n"] else cate(c["n"], "o tranzacție", "tranzacții") + f", {ro(c['net_pb'], 1, True)} pb în medie, t {ro(c['t'], 1)}" + (f" din {ro(c['prag_t'], 1)} cerut" if c.get("prag_t") is not None else "") + (f"; {ro(c['activ_n'], 0)} pe activul de bază, nu pe contractul Kraken" if c.get("activ_n") else "")
    return s if scurt or not c.get("ascuns") else s + f"; pe ultimele 90 de zile, ascunse: {c['ascuns']}"


def pe_larg(c) -> str:
    """Tot ce are voie să știe Claude despre partea văzută a istoricului; din cea ascunsă, numai cuvântul."""
    s = in_cifre(c, True)
    for k, f in (("zile", lambda v: f"în {cate(int(v), 'o zi', 'zile')} diferite"), ("piete", lambda v: f"pe {cate(int(v), 'o piață', 'piețe')}"), ("net_cost_15_pb", lambda v: f"la cost ×1,5: {ro(v, 1, True)} pb"), ("la_intamplare_pb", lambda v: f"aceleași piețe, la ore luate la întâmplare: {ro(v, 1, True)} pb"), ("plus_pct", lambda v: f"pe plus {ro(v, 0)}%"),
                 ("an_pct", lambda v: f"{ro(v, 1, True)}% pe an"), ("scadere_max_pct", lambda v: f"scădere maximă {ro(v, 1)}%"), ("luna_rea_pct", lambda v: f"cea mai rea lună {ro(v, 1, True)}%")):
        s += "; " + f(c[k]) if c.get(k) is not None else ""
    if c.get("activ_n"):
        s += f"; pe activul de bază: {ro(c['activ_pb'], 1, True)} pb, t {ro(c['activ_t'], 1)}; pe contractul Kraken: " + (f"{ro(c['contract_pb'], 1, True)} pb în {cate(c['contract_n'], 'o tranzacție', 'tranzacții')}" if c["contract_n"] else "încă nimic")
    s += "; pe ani: " + ", ".join(f"{k} {ro(v, 0, True)}" for k, v in sorted(c["pe_ani"].items())) + " pb" if c.get("pe_ani") else ""
    return s + (f"; pe ultimele 90 de zile, ascunse: {c['ascuns']}" if c.get("ascuns") else "") + (f". De ce nu: {c['motiv']}" if c.get("motiv") and not c["trece"] else "")


def trimite(B, t, jurnal=lambda m: None):
    """Cererile scrise pleacă la motor; un refuz se întoarce la hotărâre și la idee, cu motivul."""
    m = motor()
    if m is None:
        return
    for r in B.randuri("SELECT * FROM simulari WHERE stare='de_trimis' ORDER BY id LIMIT 6"):
        x = m.cere(json.loads(r["regula"]), r["cine"], r["de_ce"] or "", data_dir=_date(B))
        id_ = x.get("id") if isinstance(x, dict) and isinstance(x.get("id"), str) else None
        motiv = None if id_ else ascunde(x.get("refuz") if isinstance(x, dict) else None, 300) or "Motorul nu a primit cererea."
        jurnal(f"atelier: {r['nume']} → {id_ or 'refuzată: ' + motiv}")
        with B:
            if id_:
                B.pune("UPDATE simulari SET stare='asteapta', id_atelier=? WHERE id=?", id_, r["id"])
                continue
            B.pune("UPDATE simulari SET stare='respinsa', motiv=?, gata_la=? WHERE id=?", motiv, t, r["id"])
            B.pune("UPDATE hotarari SET stare='respinsa', motiv=? WHERE id=?", motiv, r["hotarare"])
            if r["rezerva"]:
                B.pune("UPDATE rezerva SET ultimul=?, urmatoarea=? WHERE id=?", _pe_rand(motiv), nr(x.get("de_la")) or t + 3 * ZI, r["rezerva"])      # se mai încearcă peste trei zile, sau când are destul istoric
            elif r["idee"]:
                B.pune("UPDATE idei SET motiv=?, schimbat_la=? WHERE id=? AND stare='studiu'", "Simularea nu a pornit: " + motiv, t, r["idee"])


def aduna(B, t, spune, jurnal=lambda m: None):
    """Rezultatele gata: ideea se mută singură, cu cifrele la motiv. `spune` pune anunțul în discuție (numai când ceva trece sau se trezește), în aceeași tranzacție cu mutarea."""
    m = motor()
    for r in B.randuri("SELECT * FROM simulari WHERE stare='asteapta' ORDER BY id LIMIT 60") if m is not None else ():
        try:
            x = m.rezultat(r["id_atelier"], data_dir=_date(B))
            c = cifre(x)
        except Exception as e:  # noqa: BLE001 — un rezultat de necitit nu le ține în loc pe celelalte
            jurnal(f"atelier: rezultatul pentru {r['nume']} nu se poate citi ({type(e).__name__})")
            x = c = None
        esec = isinstance(x, dict) and x.get("stare") == "esec" and (_clipa(x.get("gata_la")) or t) > r["t"] - 60      # un eșec dinaintea cererii nu e răspunsul ei: motorul o ia de la capăt
        if c is None and not esec and t - r["t"] < ASTEAPTA_MAX_S:
            continue
        with B:
            if c is None:
                motiv = (ascunde((x["rezultat"] if isinstance(x.get("rezultat"), dict) else {}).get("motiv"), 300) or "Eroare de calcul.") if esec else "Motorul nu a terminat calculul în trei zile."
                B.pune("UPDATE simulari SET stare='eroare', motiv=?, gata_la=? WHERE id=?", motiv, t, r["id"])
                B.pune("UPDATE hotarari SET stare='respinsa', motiv=? WHERE id=?", motiv, r["hotarare"])
                B.pune("UPDATE idei SET motiv=?, schimbat_la=? WHERE id=? AND stare='studiu'", "Simularea nu s-a terminat: " + motiv, t, r["idee"])
                B.pune("UPDATE rezerva SET ultimul=?, urmatoarea=? WHERE id=?", _pe_rand(motiv), _de_la(x) or t + 7 * ZI, r["rezerva"])
                jurnal(f"atelier: {r['nume']} nu s-a terminat ({motiv})")
                continue
            text = in_cifre(c)
            B.pune("UPDATE simulari SET stare='gata', rezultat=?, motiv=?, gata_la=? WHERE id=?", json.dumps(c, ensure_ascii=False), c["motiv"], t, r["id"])
            B.pune("UPDATE hotarari SET stare='aplicata', motiv=? WHERE id=?", ("A trecut: " if c["trece"] else "Nu a trecut: ") + text + ".", r["hotarare"])
            d = B.rand("SELECT * FROM rezerva WHERE id=?", r["rezerva"]) if r["rezerva"] else None
            if d and d["stare"] == "doarme":
                a = _la_zi(B, m, d, r["id_atelier"], c, t, x)
            else:                                            # a unei idei; sau a unui rând trezit între timp, deci tot a unei idei
                a = _ideea(B, m, {**r, "idee": d["idee"]} if d else r, c, text, t, x)
            if a:
                spune(a)
        jurnal(f"atelier: {r['nume']}: {'trece' if c['trece'] else 'nu trece'}, {text}")


def _brat(B, m, id_) -> str:
    """Brațul mic îl pornește motorul, singur, la tot ce trece, cât are loc."""
    b = _brate(_starea(m, _date(B)))
    return "Pornește un braț mic, pe viu, cu 1.000 USD virtuali." if len(b) < BRATE or any(x["id"] == id_ for x in b) else f"Cele {BRATE} brațe mici sunt toate ocupate; rămâne în exercițiu, fără braț."


def _ideea(B, m, r, c, text, t, x) -> str | None:
    i = B.rand("SELECT * FROM idei WHERE id=?", r["idee"]) if r["idee"] else None
    if c["trece"]:
        d = B.rand("SELECT * FROM rezerva WHERE idee=? AND stare='doarme'", i["id"]) if i and i["stare"] == "rezerva" else None      # pusă deoparte cât se calcula
        if d:
            rezerva.trezeste(B, d, t, "aplicatia", text + ".", "exercitiu")
        elif i and i["stare"] in ("noua", "studiu", "rezerva"):
            B.pune("UPDATE idei SET stare='exercitiu', motiv=?, schimbat_la=? WHERE id=?", text + ".", t, i["id"])
        return f"O simulare a trecut proba: {_numele(r, i)}. {text}. {_brat(B, m, r['id_atelier'])}"
    if i and i["stare"] in ("noua", "studiu", "rezerva"):
        _coboara(B, i, r, c, t, x, "Simularea nu a trecut: " + text + ".", c["motiv"] or "Simularea nu a trecut pragul.")
    return None


def _numele(r, i) -> str:
    """Regula și ideea din care vine, când se numesc altfel."""
    return r["nume"] + (f" (din ideea „{i['titlu'].rstrip('.')}”)" if i and i["titlu"] != r["nume"] else "")


def _coboara(B, i, r, c, t, x, motiv, de_ce):
    """Ideea trece în Rezervă, cu regula, cifra și semnul ei."""
    B.pune("UPDATE idei SET stare='rezerva', motiv=?, schimbat_la=? WHERE id=?", motiv, t, i["id"])
    id_ = rezerva.pune(B, t, i["titlu"], r["cuvinte"] or i["text"], de_ce, in_cifre(c, True), _semnul(c, x), "atelier", i["cine"], {"simulare": json.loads(r["regula"]), "atelier": r["id_atelier"]}, idee=i["id"])
    B.pune("UPDATE rezerva SET urmatoarea=? WHERE id=?", _clipa(x.get("urmatoarea")), id_)


def _semnul(c, x) -> str:
    if c["n"] < PUTINE:
        return "Regula scrisă mai larg: așa cum e, s-a potrivit prea rar ca să se poată judeca."
    return f"Aceeași simulare, refăcută singură {'în fiecare lună' if x.get('rezerva') is True else 'la trei luni'} pe date noi, trece pragul."      # motorul: lunar ce are t peste 1, restul la 90 de zile


def _la_zi(B, m, d, id_atelier, c, t, x) -> str | None:
    """Un calcul nou pentru ceva din Rezervă: cifra, data, istoria; dacă trece, se trezește."""
    text, la = "Atelier: " + in_cifre(c), _clipa(x.get("gata_la")) or t
    rezerva._adauga(B, d, la, text)
    B.pune("UPDATE rezerva SET verificat_la=?, ultimul=?, urmatoarea=?, cheie=? WHERE id=?", la, text, _clipa(x.get("urmatoarea")), json.dumps({**_cheia(d), "atelier": id_atelier}, ensure_ascii=False), d["id"])
    _cifre_noi(B, id_atelier, c, la)
    if not c["trece"]:
        return None
    idee = rezerva.trezeste(B, B.rand("SELECT * FROM rezerva WHERE id=?", d["id"]), t, "aplicatia", in_cifre(c) + ".", "exercitiu")
    B.pune("UPDATE simulari SET idee=? WHERE id_atelier=? AND idee IS NULL", idee, id_atelier)
    return f"S-a trezit din rezervă: {d['nume']}. {in_cifre(c)}. {_brat(B, m, id_atelier)}"


def _cifre_noi(B, id_atelier, c, la):
    """O refacere a motorului ajunge și la simularea ideii; Claude o vede ca nouă numai când trece."""
    B.pune("UPDATE simulari SET rezultat=?, motiv=?, gata_la=?, vazuta=CASE WHEN ? THEN 0 ELSE vazuta END WHERE id_atelier=? AND stare='gata'", json.dumps(c, ensure_ascii=False), c["motiv"], la, c["trece"], id_atelier)


def urmareste(B, t, spune, jurnal=lambda m: None):
    """Ce a schimbat motorul singur: ce a refăcut din Rezervă și ideile din exercițiu cărora le-a oprit brațul. Un calcul deja văzut nu se ia drept unul nou."""
    m = motor()
    if m is None:
        return
    for d in B.randuri("SELECT * FROM rezerva WHERE stare='doarme' AND unde='atelier'"):
        id_ = _cheia(d).get("atelier")
        x = m.rezultat(id_, data_dir=_date(B)) if isinstance(id_, str) else None
        c, la = cifre(x), _clipa((x or {}).get("gata_la"))
        if la is None or la <= (d["verificat_la"] or 0) + 60:
            continue
        if c is None:
            if x.get("stare") == "esec":                     # refacerea nu a mai avut din ce să judece: motivul adevărat în locul cifrei vechi, iar regula se cere din nou la data ei
                motiv = _pe_rand(ascunde((x["rezultat"] if isinstance(x.get("rezultat"), dict) else {}).get("motiv"), 300) or "eroare de calcul.")
                with B:
                    rezerva._adauga(B, d, la, motiv)
                    B.pune("UPDATE rezerva SET verificat_la=?, ultimul=?, urmatoarea=?, cheie=? WHERE id=?", la, motiv, _de_la(x) or t + 7 * ZI, json.dumps({k: v for k, v in _cheia(d).items() if k != "atelier"}, ensure_ascii=False), d["id"])
                jurnal(f"atelier: {d['nume']}: {motiv}")
            continue
        with B:
            a = _la_zi(B, m, d, id_, c, t, x)
            if a:
                spune(a)
        jurnal(f"atelier: {d['nume']} refăcută: {in_cifre(c)}")
    vii = {x["id"] for x in _brate(_starea(m, _date(B)))}
    for i in B.randuri("SELECT * FROM idei WHERE stare='exercitiu' AND id IN (SELECT idee FROM simulari WHERE stare='gata')"):
        S = [r for r in B.randuri("SELECT * FROM simulari WHERE idee=? AND stare='gata' ORDER BY id DESC", i["id"]) if json.loads(r["rezultat"])["trece"]]
        if not S or any(r["id_atelier"] in vii for r in S):
            continue
        r = S[0]
        x = m.rezultat(r["id_atelier"], data_dir=_date(B))
        c = cifre(x)
        if c is None or c["trece"] and x.get("rezerva") is not True:      # trecută și totuși în rezerva motorului = brațul a pierdut prea mult
            continue
        de_ce = "Brațul mic a pierdut o cincime din bani și s-a oprit." if c["trece"] else f"La refacerea lunară nu mai ține ({in_cifre(c)}) și brațul mic s-a oprit."
        with B:
            if not c["trece"]:
                _cifre_noi(B, r["id_atelier"], c, _clipa(x.get("gata_la")) or t)
            _coboara(B, i, r, c, t, x, de_ce, de_ce)
            spune(f"Înapoi în rezervă: {_numele(r, i)}. {de_ce}")
        jurnal(f"atelier: {r['nume']}: {de_ce}")


def reia_rezerva(B, t, jurnal=lambda m: None):
    """Cele din Rezervă care se verifică în atelier și nu au fost calculate niciodată: se cer pe rând, cel mult două pe zi, ca să rămână loc pentru idei noi. De acolo mai departe le reface motorul."""
    if (B.una("SELECT COUNT(*) FROM simulari WHERE rezerva IS NOT NULL AND t>=?", inceputul_zilei(t)) or 0) >= 2:
        return
    for d in B.randuri("SELECT * FROM rezerva r WHERE stare='doarme' AND unde='atelier' AND NOT EXISTS (SELECT 1 FROM simulari s WHERE s.rezerva=r.id AND (s.stare IN ('de_trimis','asteapta') OR r.urmatoarea>?)) ORDER BY id", t):
        if "simulare" not in _cheia(d) or "atelier" in _cheia(d):
            continue
        try:
            regula, cuvinte, amprenta = citeste_regula(_cheia(d)["simulare"])
            destul(B, regula, t)
        except PreaPutin as e:                               # rămâne aici, cu motivul adevărat; se cere singură când clasa ei are destul istoric
            if d["ultimul"] != (motiv := _pe_rand(str(e))):
                B.pune("UPDATE rezerva SET ultimul=?, urmatoarea=? WHERE id=?", motiv, e.de_la or t + 30 * ZI, d["id"])
                jurnal(f"atelier: {d['nume']}: {e}")
            continue
        except Refuz as e:
            B.pune("UPDATE rezerva SET ultimul=?, unde='coordonator', urmatoarea=? WHERE id=?", "Atelierul nu poate face simularea: " + ascunde(str(e), 200), t + 7 * ZI, d["id"])      # la mâna coordonatorului, nu încercată la nesfârșit
            jurnal(f"atelier: {d['nume']} nu se poate cere ({ascunde(str(e), 200)})")
            return
        with B:
            noteaza(B, t, "aplicatia", regula, cuvinte, amprenta, "Verificarea din Rezervă.", rand_rezerva=d["id"])
        return


# ---------- ce se vede ----------
def starea(B, t) -> dict | None:
    """Pentru ecran și pentru gândire: starea motorului, curățată, plus ce am cerut noi. None = nu există."""
    m = motor()
    if m is None:
        return None
    s = _starea(m, _date(B))
    text = lambda k: ascunde(s.get(k), 200) or None
    numar = lambda k: int(s[k]) if nr(s.get(k)) is not None else None
    u = B.rand("SELECT nume, rezultat, gata_la FROM simulari WHERE stare='gata' ORDER BY gata_la DESC, id DESC LIMIT 1")
    c = json.loads(u["rezultat"]) if u else None
    br = [{"nume": ascunde(x.get("nume"), 90), "in_cuvinte": ascunde(x.get("in_cuvinte"), 600) or None, "pornit_la": int(_clipa(x.get("pornit_la")) or 0) or None, **{k: nr(x.get(k)) for k in ("tranzactii", "net_usd", "net_pb", "asteptat_pb")}} for x in _brate(s)]
    return {"stare": text("stare"), "text": text("text"), "pauza": text("pauza"), "acum": ascunde(s["lucreaza"].get("nume"), 90) or None if isinstance(s.get("lucreaza"), dict) else None, "cerute": numar("cerute"), "trecute": numar("trecute"), "prag_t": nr(s.get("prag_t")), "asteapta": B.una("SELECT COUNT(*) FROM simulari WHERE stare IN ('de_trimis','asteapta')"), "azi": cate_azi(B, "claude", t), "cel_mult_pe_zi": PE_ZI,
            "ultima": {"nume": u["nume"], "la": int(u["gata_la"]), "trece": c["trece"], "text": in_cifre(c)} if u else None, "brate": br, "acoperire": _acoperirea(s)}


def _acoperirea(s) -> list[str]:
    """Câte zile și piețe are istoricul văzut al fiecărei clase, pe scurt; gol la un motor care nu le numără."""
    a = numaratoarea()
    try:
        return [ascunde(x, 900) for x in a.pe_scurt(s.get("acoperire"))[:3]] if a is not None else []
    except Exception:  # noqa: BLE001
        return []


# ---------- ce mai e de încercat ----------
def e_loc(B, t) -> bool:
    """Se mai poate cere o simulare: nu s-au dat toate cele de azi și nu așteaptă deja câteva."""
    return cate_azi(B, "claude", t) < PE_ZI and (B.una("SELECT COUNT(*) FROM simulari WHERE stare IN ('de_trimis','asteapta')") or 0) < LA_RAND


def de_incercat(B, t, f) -> list[str]:
    """De unde se poate lua o simulare nouă: ideile nesimulate, apoi ce din Rezervă nu a fost judecat (câteva la fiecare gândire, pe rând); la urmă, numele celor făcute, ca să nu fie cerute din nou.
    Numai numerele și numele: textele lor sunt la „Idei” și la „Rezerva”."""
    I = B.randuri("SELECT id, titlu FROM idei i WHERE stare IN ('noua','studiu') AND titlu NOT LIKE 'Pentru coordonator%' AND NOT EXISTS (SELECT 1 FROM simulari s WHERE s.idee=i.id AND s.stare IN ('de_trimis','asteapta','gata')) ORDER BY cine!='cosmin', id DESC LIMIT 12")
    o = [f"Idei nesimulate: {'; '.join('[' + str(r['id']) + '] ' + r['titlu'].rstrip('.') for r in I)}."] if I else []
    R, n = [], max(2, int(5 * f))
    for r in B.randuri("SELECT * FROM rezerva WHERE stare='doarme' AND unde IN ('atelier','coordonator') ORDER BY cine='orchestrator', id DESC LIMIT 200"):
        c = B.rand("SELECT rezultat FROM simulari WHERE stare='gata' AND (rezerva=? OR idee IS NOT NULL AND idee=? OR id_atelier=?) ORDER BY id DESC LIMIT 1", r["id"], r["idee"], _cheia(r).get("atelier") or "-")
        c = json.loads(c["rezultat"]) if c else None
        if r["cod"] in rezerva.FARA_REGULA or r["nume"].startswith("Pentru coordonator") or (c["n"] >= PUTINE if c else r["unde"] == "atelier"):      # nu se scrie în limbaj; sau e judecată; sau o cere aplicația singură
            continue
        R.append(f"Din Rezervă, nejudecată: [{r['id']}] {r['nume']}" + (f", s-a potrivit prea rar ({in_cifre(c, True)}): scrie-o mai larg" if c else "") + (f". Ar trezi-o: {curata(r['trezire'], int(140 * f))}" if r["trezire"] else ""))
    k = n * (B.una("SELECT COUNT(*) FROM apeluri") or 0)
    o += [R[(k + i) % len(R)] for i in range(min(n, len(R)))]
    F = [curata(r["nume"], 60) for r in B.randuri("SELECT nume, MAX(id) FROM simulari WHERE stare IN ('de_trimis','asteapta','gata') GROUP BY nume ORDER BY MAX(id) DESC LIMIT ?", max(10, int(30 * f)))]
    return o + ([f"Făcute deja sau la rând; nu le cere din nou, nici cu alt prag: {'; '.join(F)}."] if F else [])


def ale_ideilor(B) -> dict:
    """{ideea: {n, net_pb, t, ascuns, trece, pe_activ, stare}}: ultima simulare a fiecărei idei; cea care a trecut rămâne în fața variantelor de după ea."""
    o = {}
    for r in B.randuri("SELECT idee, stare, rezultat, cuvinte FROM simulari WHERE idee IS NOT NULL ORDER BY id"):
        c = json.loads(r["rezultat"]) if r["rezultat"] else {}
        if (o.get(r["idee"]) or {}).get("trece") and not c.get("trece"):
            continue
        o[r["idee"]] = {"stare": "asteapta" if r["stare"] in ("de_trimis", "asteapta") else r["stare"], **{k: c.get(k) for k in ("n", "net_pb", "t", "ascuns", "trece")}, "pe_activ": c.get("activ_n"), "in_cuvinte": r["cuvinte"] or None}
    return o


def noi(B) -> list[int]:
    """Rezultatele pe care Claude nu le-a văzut încă, cele mai vechi întâi, cel mult 12 la o gândire."""
    return [r["id"] for r in B.randuri("SELECT id FROM simulari WHERE vazuta=0 AND stare IN ('gata','respinsa','eroare') AND rezerva IS NULL ORDER BY gata_la, id LIMIT 12")]


def pentru_claude(B, t, f) -> list[str]:
    """Rezultatele noi întregi, cele vechi pe scurt, refuzurile cu motivul. Gol = nu există motor."""
    s = starea(B, t)
    if s is None or s["stare"] == "fara_istoric":
        return []
    o = [f"Simulări cerute vreodată: {ro(s['cerute'], 0)}, trecute: {ro(s['trecute'], 0)}; pragul de acum: t {ro(s['prag_t'], 1)}. Azi ai cerut {s['azi']} din {PE_ZI}; așteaptă {s['asteapta']}.", *s["acoperire"]]
    o += [f"Braț mic, pe viu, {x['nume']}: " + (f"{ro(x['net_usd'], 2, True)} USD în {cate(int(x['tranzactii']), 'o tranzacție', 'tranzacții')}; {ro(x['net_pb'], 1, True)} pb pe tranzacție, " if x["tranzactii"] else "încă nicio tranzacție; ") + f"simularea spunea {ro(x['asteptat_pb'], 1, True)} pb" for x in s["brate"]]
    for r in (B.rand("SELECT * FROM simulari WHERE id=?", i) for i in noi(B)):
        cap = f"NOU, {r['nume']}" + (f" (ideea [{r['idee']}])" if r["idee"] else "")
        c = json.loads(r["rezultat"]) if r["stare"] == "gata" else None
        o.append(cap + (f": {'TRECE' if c['trece'] else 'nu trece'}. {pe_larg(c)[0].upper()}{pe_larg(c)[1:]}. Regula: {r['cuvinte'] or '—'}" if c else f": nu s-a calculat. {r['motiv']}"))
    for r in B.randuri("SELECT * FROM simulari WHERE vazuta=1 AND stare='gata' AND rezerva IS NULL ORDER BY id DESC LIMIT ?", max(3, int(10 * f))):
        c = json.loads(r["rezultat"])
        o.append(f"Mai veche, {r['nume']}: {'trece' if c['trece'] else 'nu trece'}, {in_cifre(c, True)}")
    for r in B.randuri("SELECT nume FROM simulari WHERE stare IN ('de_trimis','asteapta') AND rezerva IS NULL ORDER BY id LIMIT 8"):
        o.append(f"Se calculează: {r['nume']}")
    X = de_incercat(B, t, f)
    return [neutru(x) for x in o + ([f"De încercat ({'loc pentru una nouă acum' if e_loc(B, t) else 'acum nu mai e loc pentru una nouă'}). Dacă iei un rând din Rezervă, dă regulii exact numele lui: rezultatul se scrie pe el.", *("  " + x for x in X)] if X else [])]


def vazute(B, ids):
    """Numai cele care chiar au fost în întrebare: un rezultat sosit cât gândea Claude rămâne pentru data viitoare."""
    for i in ids:
        B.pune("UPDATE simulari SET vazuta=1 WHERE id=?", i)


# ---------- limbajul, pentru rol și pentru forma răspunsului ----------
EXEMPLE = (
    ("SHORT-ii plătesc ca să stea și tot mai mulți intră; când prețul nu mai cade, ies toți pe aceeași ușă.",
     {"nume": "Finanțare negativă și poziții care cresc", "univers": {"clasa": "mici", "volum_min_usd": 500000, "cel_mult_piete": 60},
      "cand": [{"serie": "finantare_24h", "fata_de": "valoare", "op": "sub", "prag": -0.0005}, {"serie": "pozitii_deschise_schimbare_24h", "fata_de": "valoare", "op": "peste", "prag": 0.2}],
      "sens": "LONG", "tine_ore": 8, "stop_pct": 5, "tinta_pct": None, "acoperire": "nimic", "cel_mult_deodata": 10}),
    ("Cine e lichidat vinde la orice preț. Contra valului a pierdut la câteva minute (e în Rezervă); ce e nou aici: se intră abia când vânzarea forțată de patru ore s-a terminat, și acoperit cu piața.",
     {"nume": "După o vânzare forțată", "univers": {"clasa": "mici", "volum_min_usd": 1000000, "cel_mult_piete": 60},
      "cand": [{"serie": "pret_schimbare_4h", "fata_de": "z30", "op": "sub", "prag": -3}, {"serie": "volum_1h_raport", "fata_de": "valoare", "op": "peste", "prag": 5}],
      "sens": "LONG", "tine_ore": 12, "stop_pct": 6, "tinta_pct": None, "acoperire": "piata", "cel_mult_deodata": 8}),
    ("După zile de liniște, ordinele de stop stau adunate deasupra maximului; când e atins, ele însele împing prețul mai departe.",      # pragurile, alese numai ca să se potrivească destul de des: 549 de tranzacții văzute
     {"nume": "Ieșirea din liniște", "univers": {"clasa": "toate", "volum_min_usd": 1000000, "cel_mult_piete": 100},
      "cand": [{"serie": "volatilitate_raport", "fata_de": "valoare", "op": "sub", "prag": 0.8}, {"serie": "distanta_max_30z", "fata_de": "valoare", "op": "peste", "prag": -0.02}],
      "sens": "LONG", "tine_ore": 48, "stop_pct": 4, "tinta_pct": None, "acoperire": "btc", "cel_mult_deodata": 5}))


def rolul(date=None) -> str:
    """Bucata de rol despre Atelier; goală cât nu există motor. Seriile se iau din limbajul motorului (numai cele cu istoric pe calculatorul acesta), ca rolul să nu spună altceva decât ce se verifică."""
    l, m = limbajul(), motor()
    if l is None or m is None:
        return ""
    st = _starea(m, date) if date is not None else {}
    au = st.get("serii") or l.SERII
    serii = {k: v for k, v in l.SERII.items() if k in au}
    zilnice = [k for k in getattr(l, "NUMAI_VII", ()) if k in serii]
    unu = lambda v: "; ".join(str(y) for y in v[::-1]) if isinstance(v, (tuple, list)) else str(v)
    return f"""
# Atelierul: ideile se probează înainte să se creadă
Poți cere simulări: descrii o regulă în limbajul de mai jos, aplicația o calculează singură pe istoricul nostru, cu costurile adevărate, și primești rezultatul la o verificare următoare. O ceri ca hotărâre: `ce` = "simulare", `valoare` = regula, `de_ce` = mecanismul, `idee` = numărul ideii din care vine (sau null: atunci se face una).
- Întâi mecanismul, apoi simularea: cine pierde bani în partea cealaltă și de ce trebuie să o facă. Dacă nu poți spune asta într-o frază, alegi altă idee.
- Când nu ai nimic de hotărât în cont, verificarea tot lasă ceva: o simulare nouă, alta decât cele făcute. „De încercat”, din raport, îți dă ideile nesimulate, ce din Rezervă nu a fost judecat și numele celor făcute.
- O idee, nu o plasă de idei. Fiecare simulare cerută ridică pragul pentru toate următoarele; zece variante ale aceleiași reguli fac ca și cea bună să nu mai poată trece. Cel mult {cate(PE_GANDIRE, "una", "simulări")} la o verificare, {PE_ZI} pe zi.
- Alegi pragurile din mecanism, nu din rezultat. Dacă prima încercare nu trece, schimbi mecanismul, nu a treia zecimală.
- Pe istoricul văzut primești toate cifrele. Uită-te întâi la „la ore luate la întâmplare”: atât aduce mersul pieței, fără semnal; numai restul e ideea ta. Pe ultimele 90 de zile, ascunse, primești numai „trece”, „nu trece” sau „prea puține”. Nu încerca să le afli din întrebări puse altfel: tocmai ele te apără de tine.
- Ce trece pornește singur, cu un braț mic de bani virtuali. Ce nu trece intră în Rezervă și se reface la dată. Verdictul îl dă socoteala, nu tu.
- Când Cosmin scrie o idee în cuvinte și se poate spune în limbajul acesta, o traduci tu și ceri simularea în același răspuns; îi spui simplu ce ai înțeles și ce se măsoară.

Regula are câmpurile: nume; univers (clasa, volum_min_usd = volumul minim pe zi, cel_mult_piete); cand = una până la patru condiții legate cu „și”, fiecare cu serie, fata_de, op (sub, peste, iar la ora și ziua și egal), prag; sens (LONG, SHORT, contra, cu); tine_ore; stop_pct și tinta_pct în procente, sau null; acoperire; cel_mult_deodata. La „contra” și „cu”, o condiție numai cu `serie` = o mișcare de preț (pret_schimbare_…) dă sensul.
Limite: numele 3–90 de semne; volum_min_usd de la 50000; cel_mult_piete 1–100; tine_ore 1–720; stop_pct 0,3–50; tinta_pct 0,3–100; cel_mult_deodata 1–30.
Clasele: {"; ".join(f"{k} = {v}" for k, v in l.CLASE.items())}.{"".join(chr(10) + x for x in _acoperirea(st))}
fata_de: {"; ".join(f"{k} = {v}" for k, v in l.FATA_DE.items())}.
Acoperirea: {"; ".join(f"{k} = {v}" for k, v in l.ACOPERIRE.items())}.{f"""
Numai pentru piețele care există azi, deci arată puțin mai bine decât a fost: {", ".join(zilnice)}.""" if zilnice else ""}
Seriile, știute la închiderea orei:
{chr(10).join(f"- {k}: {unu(v)}" for k, v in serii.items())}

Trei exemple de idei bine puse: mecanismul, apoi regula. Arată cum se scrie, nu ce câștigă; asta o spune simularea.
{chr(10).join(f"- {m}{chr(10)}  {json.dumps(r, ensure_ascii=False)}" for m, r in EXEMPLE)}
"""


def forma() -> dict:
    """Forma regulii în răspunsul lui Claude. Numai ASCII și fără semnele speciale ale liniei de comandă din Windows; numele seriilor le verifică motorul."""
    s, n, i = {"type": "string"}, {"type": "number"}, {"type": "integer"}
    lista = lambda *x: {"type": "string", "enum": list(x)}
    ob = lambda p, cer: {"type": "object", "additionalProperties": False, "required": cer, "properties": p}
    return ob({"nume": s, "univers": ob({"clasa": s, "volum_min_usd": n, "cel_mult_piete": i}, ["clasa"]), "cand": {"type": "array", "items": ob({"serie": s, "fata_de": s, "op": lista("sub", "peste", "egal"), "prag": n}, ["serie"])},
               "sens": lista("LONG", "SHORT", "contra", "cu"), "tine_ore": i, "stop_pct": {"type": ["number", "null"]}, "tinta_pct": {"type": ["number", "null"]}, "acoperire": s, "cel_mult_deodata": i}, ["nume", "univers", "cand", "sens", "tine_ore"])
