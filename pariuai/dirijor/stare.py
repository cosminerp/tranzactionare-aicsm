"""Ce află Claude la fiecare apel: un raport scurt, numai din cifrele și textele noastre, cel mult 25.000 de semne.
Nu intră: chei, căi de pe calculator, conturi reale, setările motorului, titluri sau texte de știri și niciun alt text venit din afară (ar putea ascunde instrucțiuni). Numele de piețe și de
creiere trec numai dacă au forma noastră. Un fișier lipsă = „nu există încă”, niciodată o eroare."""
from __future__ import annotations

import functools
import json
import math
import sqlite3
import time
from pathlib import Path

from . import atelierul, rezerva, straturile, trader, urme
from .baza import Baza
from .hotarari import BATRANUL, ID, MAX_NASTERI, MAX_PIETE, MIN_VII, PIATA, RITM_INDRAZNEALA_S, ZILE_VII_CAMPION, Lume
from .unelte import ORA, ZI, ascunde, cate, citeste_json, curata, durata, neutru, nr, ora, ro, scurt

MAX_SEMNE = 25_000
CAPITAL, TINTA = 10_000.0, 0.5
FISIERE = {"curajos": ("curajos", "stare.json"), "creiere": ("creiere", "stare.json"), "vii": ("creiere", "vii.json"), "plasa": ("plasa", "stare.json"), "cont_ai": ("cont_ai", "stare.json"), "oracol": ("oracol", "stare.json"),
           "straturi": ("straturi", "stare.json")}
# ce poate fi pornit și totuși să nu meargă: (id, numele, steagul din rădăcină, setarea din pagină, câte secunde poate tăcea)
MODULE = (("curajos", "Contul curajos", "CONT_CURAJOS", "curajos_pornit", 300), ("creiere", "Fabrica de creiere", "CREIERE", "creiere_pornit", 1800), ("plasa", "Plasa adâncă", "PLASA_LIVE", None, 900),
          ("cont_ai", "Contul AI prudent", "CONT_AI", None, 3600), ("oracol", "Colectorul de știri și cifre", "ORACOL", None, 900), ("straturi", "Creierul în straturi", "STRATURI", None, 900), ("atelier", "Atelierul", "ATELIER", None, None))
DECONTARE = Path(__file__).resolve().parent.parent / "curajos" / "cititori" / "decontare.json"
PROTOCOL = Path(__file__).resolve().parent.parent / "creiere" / "protocol.json"      # regula examenului și a locurilor, scrisă de fabrică
CANDIDATI = {"mica": 1, "medie": 3, "mare": 6}               # câți încearcă fabrica la o naștere a ei (`creiere/fabrica.py`: FIRE)
CINE = {"cosmin": "Cosmin", "claude": "Claude", "aplicatia": "Aplicația", "orchestrator": "Coordonatorul", "fabrica": "fabrica"}


# ---------- citirea ----------
_CITITE: dict = {}


def citeste(data_dir) -> dict:
    """Stările celorlalte module, numai citite: {nume: dicționar sau None}. Un fișier neschimbat nu se desface din nou."""
    o = {}
    for k, p in FISIERE.items():
        f = Path(data_dir).joinpath(*p)
        try:
            x = f.stat()
        except OSError:
            _CITITE.pop(str(f), None)
            o[k] = None
            continue
        semn_ = (x.st_mtime_ns, x.st_size, x.st_ino)          # și numărul fișierului: pe Windows ceasul merge în pași de ~15 ms, deci două scrieri pot avea aceeași oră și aceeași mărime
        if (_CITITE.get(str(f)) or (None,))[0] != semn_:
            _CITITE[str(f)] = semn_, citeste_json(f)
        o[k] = _CITITE[str(f)][1]
    return o


def _d(x) -> dict:
    return x if isinstance(x, dict) else {}


def _l(x) -> list:
    return [y for y in x if isinstance(y, dict)] if isinstance(x, list) else []


def _t(x, n) -> str:
    """Un text scris de modulele noastre: scurt, pe un rând, fără căi, adrese, chei și fără semnele cu care programul Claude ar citi fișiere."""
    return neutru(ascunde(x, n))


def _id(x) -> str | None:
    return x if isinstance(x, str) and ID.fullmatch(x) else None


def _sigur(implicit):
    """Un câmp stricat în starea altui modul nu are voie să oprească discuția sau ecranul: bucata lui lipsește, restul merge."""
    def d(f):
        @functools.wraps(f)
        def g(*a, **k):
            try:
                return f(*a, **k)
            except Exception:  # noqa: BLE001
                return implicit(*a, **k)
        return g
    return d


@_sigur(lambda *a, **k: Lume())
def lume(F: dict, engine=None) -> Lume:
    """Ce există acum: piețe, creiere, viața contului. Față de asta se verifică hotărârile."""
    c, k, p = _d(F.get("curajos")), _d(F.get("creiere")), _d(F.get("plasa"))
    piete = {x.get("piata") for x in _l(c.get("piete"))} | set(_d(p.get("piete"))) | {m.get("id") for m in _l(list(getattr(engine, "markets", None) or []))}
    toate = {b["id"]: {"nume": _t(b.get("nume"), 40) or b["id"], "stare": b.get("stare"), "specie": b.get("specie"), "zile_vii": int(nr(_d(b.get("viu")).get("zile")) or 0)} for b in _l(k.get("creiere")) if _id(b.get("id"))}
    v = {b["id"]: _t(b.get("nume"), 40) or b["id"] for b in _l(_d(F.get("vii")).get("vii")) if _id(b.get("id"))} or {i: b["nume"] for i, b in toate.items() if b["stare"] in ("campion", "viu")}
    v.pop(BATRANUL, None)
    um = {u.get("id"): nr(u.get("net_usd")) for u in _l(c.get("umbre")) if isinstance(u.get("id"), str)}
    viata = nr(_d(c.get("viata")).get("nr"))
    sef = conduce(c)
    return Lume(piete=frozenset(x for x in piete if isinstance(x, str) and PIATA.fullmatch(x)), vii=v, creiere=toate, conduce=sef[0] if sef and sef[0] not in (BATRANUL, NIMENI) else None, hotarat_de=_id(_d(c.get("conduce")).get("hotarat_de")), campion=_id(k.get("campion")) or _id(_d(F.get("vii")).get("campion")),
                specii={s["id"]: _t(s.get("nume"), 40) or s["id"] for s in _l(k.get("specii")) if _id(s.get("id"))}, preluate=frozenset(x for x in (k.get("preluate") if isinstance(k.get("preluate"), list) else []) if isinstance(x, str)),
                creiere_la=nr(k.get("scris_la")) or 0.0, curajos_la=nr(c.get("scris_la")) or 0.0, curajos_stare=c.get("stare") if isinstance(c.get("stare"), str) else None,
                valoare=nr(_d(c.get("cont")).get("valoare")), viata=int(viata) if viata is not None and 0 <= viata <= 1_000_000 else None, reper=um.get(BATRANUL))


NIMENI = "nimeni"


def conduce(c) -> tuple[str, str] | None:
    """(id, nume) al celui care conduce plasa mare; contul scrie „creier: null” când conduce Bătrânul și „nimeni: true” când plasa nu mai deschide nimic."""
    d = _d(_d(c).get("conduce"))
    if d.get("nimeni") is True:
        return NIMENI, "Nimeni"
    i = _id(d.get("creier")) or (BATRANUL if d and d.get("creier") is None else None)
    return (i, _t(d.get("nume"), 40) or i) if i else None


# ---------- ce e pornit, dar nu merge ----------
def _steag(rad, nume) -> bool:
    """Steagul din rădăcină: există și nu începe cu „0”, exact cum îl citește motorul."""
    try:
        return (Path(rad) / nume).read_text(encoding="utf-8-sig", errors="replace").split()[:1] != ["0"]
    except OSError:
        return False


@_sigur(lambda *a, **k: None)
def _boala(id_, x, S, tace_s, data, t) -> str | None:
    """Ce nu merge la un modul pornit, într-o jumătate de frază; None = merge. Nu judecă rezultatele, numai dacă trăiește."""
    if id_ == "atelier":
        return atelierul.defect(data, t)
    if not x:
        return "nu a pornit deloc: nu a scris nimic până acum"
    la, st = nr(x.get("scris_la")) or (nr(x.get("la")) or 0) / 1000, x.get("stare")
    if la and t - la > (6 * tace_s if st == "antreneaza" else tace_s):
        return f"nu mai dă semne de viață de {durata(t - la)}"
    if st == "oprit":
        return "stă oprit, deși e pornit din setări" if id_ in ("curajos", "creiere") else "s-a oprit"
    if st in ("asteapta_date", "incalzire"):
        return "nu are date bune de la burse" + (f" ({_t(x.get('text'), 120).rstrip('.')})" if x.get("text") else "")
    return "nu îi răspunde nicio sursă" if st == "fara_surse" else None


def nu_merge(F: dict, S: dict, rad, data, t: float) -> list[dict]:
    """[{id, nume, ce}] pentru ce e pornit și nu merge. La modulele cu buton în pagină hotărăște butonul, chiar dacă steagul lipsește; la celelalte, steagul."""
    o = []
    for id_, nume, steag, setare, tace_s in MODULE:
        if S.get(setare) if setare else _steag(rad, steag):
            ce = _boala(id_, _d(F.get(id_)), S, tace_s, data, t)
            if ce and setare and not _steag(rad, steag):
                ce = "e pornit din setări, dar pe calculator nu l-a pornit nimeni (îi lipsește steagul)"
            if ce:
                o.append({"id": id_, "nume": nume, "ce": ce})
    return o


# ---------- ținta ----------
def _fara_tinta() -> dict:
    return {"pct_zi": TINTA, "masurat_24h_pct": None, "masurat_7z_pct": None, "de_la_inceput_pct_zi": None, "zile": 0, "usd_zi_necesar": CAPITAL * TINTA / 100, "usd_zi_masurat": None, "explicatie": "Ținta nu se poate socoti acum."}


@_sigur(lambda c, t: tinta(None, t) if c else _fara_tinta())
def tinta(c: dict | None, t: float) -> dict:
    """Ținta față de ce s-a măsurat. Totul în % pe zi, față de valoarea contului la începutul intervalului; ce nu se poate măsura încă e null."""
    c = _d(c)
    cont, viata, pz = _d(c.get("cont")), _d(c.get("viata")), nr(c.get("tinta_pct_zi")) or TINTA
    val, cap, start = nr(cont.get("valoare")), nr(viata.get("capital_start")) or CAPITAL, nr(viata.get("pornita_la"))
    zile = max(0.0, (t - start) / ZI) if start else 0.0
    azi = time.strftime("%Y-%m-%d", time.gmtime(t))
    intregi = [z for z in _l(c.get("zile")) if isinstance(z.get("zi"), str) and z["zi"] < azi and nr(z.get("net_pct")) is not None]
    sapte = sorted(intregi, key=lambda z: z["zi"])[-7:]
    m7 = 100 * (math.prod(max(0.0, 1 + z["net_pct"] / 100) for z in sapte) ** (1 / 7) - 1) if len(sapte) == 7 else None
    m0 = 100 * ((val / cap) ** (1 / zile) - 1) if val and val > 0 and zile >= 1 else None
    usd7 = [nr(z.get("net_usd")) for z in sapte]
    usd = sum(usd7) / 7 if len(usd7) == 7 and None not in usd7 else (val - cap) / zile if m0 is not None else None
    cere = pz / 100 * (val or cap)
    an = f"{ro(pz, 1)}% pe zi ar face într-un an din 10.000 USD circa {ro(CAPITAL * (1 + pz / 100) ** 365, -3)} USD: e o direcție, nu o promisiune."
    if not c:
        e = f"Contul curajos nu a pornit încă. Ținta înseamnă {ro(cere, 0)} USD pe zi la un cont de 10.000 USD. {an}"
    elif m0 is None:
        e = f"Contul merge de {durata(t - start)}; prima măsurătoare întreagă vine după 24 de ore. Ținta înseamnă acum {ro(cere, 0)} USD pe zi." if start else f"Contul pornește. Ținta înseamnă {ro(cere, 0)} USD pe zi."
    else:
        e = f"În {cate(max(1, round(zile)), 'o zi', 'zile')} contul a făcut în medie {ro(m0, 2, True)}% pe zi; ținta cere {ro(pz, 1)}%, adică {ro(cere, 0)} USD pe zi. "
        e += ("Câteva zile nu dovedesc nimic, nici bune, nici rele. " if zile < 20 else "") + an
    r = lambda x, z=3: None if x is None or not math.isfinite(x) else round(x, z)
    return {"pct_zi": pz, "masurat_24h_pct": r(nr(cont.get("net_24h_pct"))) if zile >= 1 else None, "masurat_7z_pct": r(m7), "de_la_inceput_pct_zi": r(m0), "zile": r(zile, 1),
            "usd_zi_necesar": r(cere, 2), "usd_zi_masurat": r(usd, 2), "explicatie": e}


# ---------- piața, din ce are deja aplicația ----------
def _fara_piata(*_a, **_k) -> dict:
    return {"btc": {}, "eth": {}, "urca": None, "din": None, "sd_zi": None, "sd_7z": None, "regim": None, "regim_de_la": None}


@_sigur(_fara_piata)
def piata(engine, F: dict, t: float) -> dict:
    """BTC și ETH pe 24 de ore și 7 zile, câte piețe urcă, cât de agitat e Bitcoinul, starea pe 30 de zile."""
    o = _fara_piata()
    tk = getattr(engine, "tickers", None)
    tk = dict(tk) if isinstance(tk, dict) else {}
    sim = {m.get("id"): m.get("symbol") for m in _l(list(getattr(engine, "markets", None) or []))}
    cale, S = getattr(getattr(engine, "store", None), "path", None), {}
    try:
        if cale and Path(cale).is_file():
            con = sqlite3.connect(Path(cale).resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
            try:
                for k, pf, alt in (("btc", "PF_XBTUSD", "BTC/USD:USD"), ("eth", "PF_ETHUSD", "ETH/USD:USD")):
                    S[k] = [(a, b) for a, b in con.execute("SELECT ts, c FROM candles WHERE symbol=? AND ts>=? ORDER BY ts", (sim.get(pf) or alt, int((t - 7 * ZI - 2 * ORA) * 1000))) if nr(b)]
            finally:
                con.close()
    except sqlite3.Error:
        pass
    ultima = lambda s, inapoi: next((b for a, b in reversed(s) if a <= (t - inapoi) * 1000), None)
    for k, pf, alt in (("btc", "PF_XBTUSD", "BTC/USD:USD"), ("eth", "PF_ETHUSD", "ETH/USD:USD")):
        s, x = S.get(k) or [], _d(tk.get(sim.get(pf) or alt))
        acum = nr(x.get("last")) or (s[-1][1] if s else None)
        for nume, inapoi in (("24h", ZI), ("7z", 7 * ZI)):
            a = ultima(s, inapoi)
            o[k][nume] = 100 * (acum / a - 1) if acum and a else nr(x.get("change24")) if nume == "24h" else None
    r = [math.log(b / a) for (_, a), (_, b) in zip(S.get("btc") or [], (S.get("btc") or [])[1:])]
    for k, n in (("sd_zi", 24), ("sd_7z", 168)):
        y = r[-n:]
        if len(y) >= .8 * n:
            m = sum(y) / len(y)
            o[k] = 100 * (sum((q - m) ** 2 for q in y) / (len(y) - 1) * 24) ** .5
    for sch in ([nr(x.get("change24")) for x in map(_d, tk.values()) if (nr(x.get("vol24")) or 0) >= 1e6], [nr(q.get("zi_pct")) for q in _l(_d(F.get("cont_ai")).get("piete"))]):
        sch = [x for x in sch if x is not None]
        if len(sch) >= 10:
            o["urca"], o["din"] = sum(x > 0 for x in sch), len(sch)
            break
    g = _d(_d(F.get("cont_ai")).get("regim"))
    if g.get("acum") in ("urcare", "coborare", "lateral"):
        o["regim"], o["regim_de_la"] = g["acum"], (nr(g.get("de_la")) or 0) / 1000 or None
    return o


# ---------- bucățile raportului ----------
def _vechime(d, t) -> str:
    x = nr(d.get("scris_la"))
    return "fără oră" if not x else f"scris acum {durata(t - x)}" if t - x >= 60 else "la zi"


def _pz(sens, piata_) -> str | None:
    return f"{scurt(piata_)} {sens}" if isinstance(piata_, str) and PIATA.fullmatch(piata_) and sens in ("LONG", "SHORT") else None


_NECITIT = _sigur(lambda *a, **k: ["Nu se poate citi acum."])


@_NECITIT
def _curajos(c, t, f) -> list[str]:
    if not c:
        return ["Nu există încă: contul curajos nu a pornit."]
    k, v, cap, inv = _d(c.get("cont")), _d(c.get("viata")), conduce(c), _d(c.get("invatare"))
    g, net = lambda x, z=2, s=False: ro(k.get(x), z, s), nr(k.get("pozitii_net_usd"))
    R = [f"Stare: {_t(c.get('stare'), 20)} ({_vechime(c, t)}). {_t(c.get('text'), 240)}",
         f"Viața {ro(v.get('nr'), 0)}, începută acum {durata(t - nr(v.get('pornita_la')))} cu {ro(v.get('capital_start'), 0)} USD." if nr(v.get("pornita_la")) else "Viața de acum: fără dată de început.",
         f"Valoare {g('valoare')} USD. De la început {g('net_total', 2, True)} USD ({g('net_total_pct', 2, True)}%), în 24 h {g('net_24h', 2, True)} ({g('net_24h_pct', 2, True)}%), azi {g('net_azi', 2, True)} ({g('net_azi_pct', 2, True)}%)." + (f" Peste toate viețile {g('net_toate_vietile', 2, True)} USD." if (nr(v.get("nr")) or 0) > 1 and nr(k.get("net_toate_vietile")) is not None else ""),
         f"Tranzacții: {g('tranzactii_azi', 0)} azi, {g('tranzactii_24h', 0)} în 24 h, {g('tranzactii_total', 0)} în total; pe câștig {g('pct_castigatoare', 1)}%. Rulaj 24 h {g('rulaj_24h', 0)}, comisioane {g('comisioane_total')}, finanțare {g('finantare_total', 2, True)}.",
         f"Poziții {g('pozitii', 0)}: brut {g('pozitii_usd', 0)}, net {g('pozitii_net_usd', 0, True)}; ordine {g('ordine_deschise', 0)}; levier {g('levier')}; marjă {g('marja_pct', 1)}%. Costul curajului: scădere maximă {g('scadere_max_pct', 1)}%, cea mai proastă oră {g('cea_mai_proasta_ora_usd')} USD." + (f" Dacă toate piețele urcă 1%, contul {'câștigă' if net > 0 else 'pierde'} circa {ro(abs(net) / 100, 0)} USD." if net else "")]
    if cap:
        de_la = nr(_d(c.get("conduce")).get("de_la"))
        R.append("Plasa mare nu mai deschide nimic, din hotărârea coordonatorului: pe viu a pierdut. Creierele ei se antrenează pe hârtie." if cap[0] == NIMENI else f"Plasa mare e condusă de {cap[1]} ({cap[0]})" + (f" de {durata(t - de_la)}." if de_la else "."))
    z = [f"{x['zi'][8:10]}.{x['zi'][5:7]} {ro(x.get('net_pct'), 2, True)}% ({ro(x.get('tranzactii'), 0)})" for x in _l(c.get("zile"))[-int(14 * f) or -1:] if isinstance(x.get("zi"), str) and len(x["zi"]) == 10]
    cal = [f"{ro(x.get('de_la'), 0)}–{ro(x.get('pana_la'), 0)}%: zis {ro(x.get('zis_pct'), 1)}, ieșit {ro(x.get('iesit_pct'), 1)} din {ro(x.get('n'), 0)}" for x in _l(c.get("calibrare"))[:10]]
    pt = _d(c.get("putere"))
    P = sorted((x for x in _l(c.get("piete")) if isinstance(x.get("piata"), str) and PIATA.fullmatch(x["piata"]) and nr(x.get("net")) is not None), key=lambda x: -x["net"])
    n = max(2, int(5 * f))
    pie = lambda L: " | ".join(f"{scurt(x['piata'])} {ro(x['net'], 2, True)} ({ro(x.get('tranzactii'), 0)})" for x in L)
    poz = [f"{_pz(x.get('sens'), x.get('piata'))} {ro(x.get('usd'), 0)} USD, levier {ro(x.get('levier'), 1)}, siguranță {ro(x.get('siguranta_pct'), 0)}%, risc {ro(x.get('risc_pct'))}% din cont, net {ro(x.get('net'), 2, True)}, {_t(x.get('jucator'), 20)}"
           for x in sorted(_l(c.get("pozitii")), key=lambda x: -(nr(x.get("usd")) or 0))[:max(3, int(6 * f))] if _pz(x.get("sens"), x.get("piata"))]
    um = [f"{_t(x.get('nume'), 40)} {ro(x.get('net_usd'), 2, True)} ({ro(x.get('umpleri'), 0)})" for x in sorted(_l(c.get("umbre")), key=lambda x: -(nr(x.get("net_usd")) or 0)) if x.get("id") != BATRANUL and not str(x.get("id")).startswith("c:")][:max(8, int(20 * f))]
    vt = [f"viața {ro(x.get('nr'), 0)}: maxim {ro(x.get('maxim'), 0)}, final {ro(x.get('final'), 0)}. {_t(x.get('motiv'), int(300 * f))} Lecția: {_t(x.get('lectie'), int(220 * f))}" for x in _l(c.get("vieti"))[-max(1, int(5 * f)):]]
    da = _d(c.get("date"))
    pz = _d(da.get("pauze"))
    for titlu, L, sep in (("Zile", z, " | "), ("Siguranța zisă față de ieșită", cal, " | "), ("Brațe de probă, pe aceeași piață, de la început (în paranteză umplerile)", um, " | "), ("Poziții mari", poz, "\n  "), ("Vieți încheiate", vt, "\n  ")):
        if L:
            R.append(f"{titlu}: " + (sep + sep.join(L) if "\n" in sep else sep.join(L)))
    if P:
        R.append("Piețe pe plus, cu tot cu pozițiile deschise (în paranteză cele încheiate): " + (pie([x for x in P if x["net"] > 0][:n]) or "niciuna") + ". Pe minus: " + (pie([x for x in P[::-1] if x["net"] < 0][:n]) or "niciuna") + ".")
    if pt:
        R.append(f"Puterea semnalelor (Sharpe pe an): măsurată {ro(pt.get('masurata'), 1)}, necesară pentru 0,5% pe zi {ro(pt.get('necesara_05'), 1)}, pentru 1% {ro(pt.get('necesara_1'), 1)}. {_t(pt.get('text'), 160)}")
    if da:
        R.append(f"Date: Kraken {_t(da.get('kraken'), 20)}, Binance {_t(da.get('binance'), 20)}, piețe urmărite: {ro(da.get('piete_urmarite'), 0)}, cu date bune: {ro(da.get('piete_bune'), 0)}, erori de la pornire: {ro(da.get('erori_total'), 0)}" + (f"; fluxurile au lipsit de {cate(int(nr(pz['n'])), 'o dată', 'ori')}, {cate(int(nr(pz.get('secunde')) or 0), 'o secundă', 'secunde')} cu totul" if nr(pz.get("n")) else "") + ".")
    fl = [f"{scurt(x['piata'])} până la {ora(x['pana_la'], t)}" for x in _l(c.get("fara_long"))[:12] if isinstance(x.get("piata"), str) and PIATA.fullmatch(x["piata"]) and nr(x.get("pana_la"))]
    if fl:
        R.append("Paza: plasa nu pune acum ordine LONG pe " + ", ".join(fl) + " (Binance a anunțat că scoate moneda).")
    if inv:
        R.append(f"Hrana pentru creiere: {'se adună' if inv.get('merge') is True else 'nu se adună'}{' (' + _t(inv.get('motiv'), 120) + ')' if inv.get('motiv') else ''}; creiere încărcate în cont: {ro(inv.get('creiere_vii'), 0)}.")
    return R


@_NECITIT
def _casierul(c, f) -> list[str]:
    """Cine ar primi banii contului, după zilele vii ale fiecărui motor. În umbră numai socotește; martorul spune ce ar fi adus."""
    k = _d(_d(c).get("casier"))
    if not k:
        return []
    m = _d(k.get("martor"))
    return [("Conduce: el împarte banii contului. " if k.get("stare") == "conduce" else "") + (_t(k.get("text"), 260) or "În umbră.")] \
        + [f"{_t(x.get('text'), int(300 * max(f, .6)))} ({ro(x.get('parte_pct'), 0)}% din cât cere, risc {ro(x.get('risc_zi_usd'), 0)} USD pe zi, {cate(int(nr(x.get('zile')) or 0), 'o zi vie', 'zile vii')})" for x in _l(k.get("motoare"))[:8]] + ([f"Martorul: {_t(m.get('text'), 260)}"] if m.get("text") else [])


@_NECITIT
def _probe(c, f) -> list[str]:
    """Semnalele noi: fiecare fel joacă întâi tranzacții mici, abia apoi contul mare. Decontarea are regula ei, sigilată în fișierul cititorului."""
    o, d = next((x for x in _l(_d(c).get("jucatori")) if x.get("id") == "oracol"), None), citeste_json(DECONTARE) or {}
    R = []
    if d:
        R.append(f"Decontarea: SHORT pe Kraken în ultimele {ro((nr(d.get('asteapta_s')) or 300) / 60, 0)} minute dinaintea decontării finanțării Binance, când rata e sub −{ro(100 * (nr(d.get('prag_rata')) or 0), 1)}%; ieșirea așteaptă mai jos. {'Joacă numai' if d.get('joaca') is True else 'Nu joacă încă;'} {_t(d.get('stare'), 220)}. "
                 f"După {ro(d.get('cel_mult'), 0)} de tranzacții tace și așteaptă hotărârea coordonatorului." + ("" if o else " Cititorul ei nu se vede încă în cont."))
    if o:
        R.append(_t(o.get("text"), 300))
        R += [f"{_t(x.get('fel'), 60)}: {_t(x.get('unde'), 20)}, proba {_t(x.get('proba'), 20)}; {ro(x.get('n'), 0)} încheiate, zis {ro(x.get('zis_pct'), 0)}%, ieșit {ro(x.get('iesit_pct'), 0)}%, net {ro(x.get('net_pb'), 1, True)} pb pe tranzacție" for x in _l(o.get("semnale"))[:max(5, int(14 * f))]]
    return R


@_sigur(lambda *a, **k: None)
def _motoare(B: Baza, c, data, t):
    return urme.Motoare(B, c, data, t, B.una("SELECT MAX(t) FROM apeluri WHERE rezultat='raspuns'"))


@_NECITIT
def _randurile(mot, f) -> list[str]:
    return mot.randuri(f) if mot else ["Nu se poate citi acum."]


@_NECITIT
def _straturi(F, minut, t, f) -> list[str]:
    return straturile.pentru_claude(F.get("straturi"), minut, t, f, F.get("curajos"))


@_sigur(lambda *a, **k: {})
def _retete(data) -> dict:
    """{creierul: rețeta}, din registrul fabricii. Fără ea, Claude nu ar avea din ce alege când cere o naștere: ce s-a încercat și cu ce rezultat."""
    return {i: _d(b) for i, b in _d((citeste_json(Path(data) / "creiere" / "registru.json") or {}).get("creiere")).items() if _id(i)}


@_NECITIT
def _creiere(k, L: Lume, t, f, ore=(None, None), retete=None) -> list[str]:
    """`ore` = ferestrele contului curajos (ultima oră, ultima zi): fiecare creier față de Bătrânul, în același timp și pe aceleași piețe."""
    if not k:
        return ["Nu există încă: fabrica de creiere nu a pornit."]
    d, retete = _d(k.get("date")), retete or {}
    R = [f"Stare: {_t(k.get('stare'), 20)} ({_vechime(k, t)}). {_t(k.get('text'), 240)} {_t(k.get('regula'), 260)}".rstrip(),
         f"Hrana: {ro(d.get('minute'), 0)} minute, {ro(d.get('umpleri'), 0)} umpleri, azi {ro(d.get('azi_umpleri'), 0)}." + (f" Următoarea naștere: {ora(k['urmatoarea_nastere_la'], t)}." if nr(k.get("urmatoarea_nastere_la")) else "")]
    s = [f"{x['id']} ({_t(x.get('ce_fac'), 90)}): născuți {ro(x.get('nascuti'), 0)}, vii {ro(x.get('vii'), 0)}, la pensie {ro(x.get('pensionati'), 0)}, respinși {ro(x.get('respinsi'), 0)}" for x in _l(k.get("specii"))[:12] if _id(x.get("id"))]
    if s:
        R.append("Specii: " + " | ".join(s))
    b = [f"{w.nume} {ro(w.u[BATRANUL][0], 2, True)} ({ro(w.u[BATRANUL][1], 0)} umpleri)" for w in ore if w is not None and BATRANUL in w.u]
    if b:
        R.append("Bătrânul, pe umbra lui: " + ", ".join(b) + ". Lângă fiecare creier stă ce a făcut el în același timp.")
    arena = lambda b: b.get("cerut_de") == "arena"
    lista = lambda b, c: b[c] if isinstance(b.get(c), list) else []

    def reteta(b):
        r = _d(retete.get(b["id"]))
        g = _d(r.get("gene"))
        x = [f"intrări {'+'.join(x for x in lista(b, 'grupuri') if _id(x)) or '—'}", f"straturi {'-'.join(ro(x, 0) for x in lista(b, 'straturi')[:4]) or '—'}"]
        x += [f(g[c]) for c, f in (("zile", lambda v: cate(int(v), "o zi", "zile")), ("rata", lambda v: f"rata {ro(v, 5).rstrip('0')}"), ("seminte", lambda v: f"semințe {ro(v, 0)}")) if nr(g.get(c)) is not None]
        return ", ".join(x)

    def examen(b):
        e = _d(b.get("examen"))
        return f"examen{' dat în studiu, nu aici:' if e.get('din_studiu') is True else ''} {ro(e.get('usd_zi'))} USD pe zi (Bătrânul {ro(e.get('usd_zi_batran'))}, t {ro(e.get('t'), 1)})"

    def viu(b):
        v = _d(b.get("viu"))
        s = f"pe viu {ro(v.get('usd_zi'))} (Bătrânul {ro(v.get('usd_zi_batran'))}) în {ro(v.get('zile'), 1)} zile, {ro(v.get('umpleri'), 0)} umpleri"
        for w in ore:
            x = urme.fata_de_batran(w, b["id"])
            s += f"; {w.nume} {ro(x[0], 2, True)} (Bătrânul {ro(x[1], 2, True)}), {cate(x[2], 'o umplere', 'umpleri')}" if x else ""
        return s

    def fisa(b):
        par, zice = [x for x in lista(b, "parinti") if _id(x)], b.get("motiv") and (arena(b) or b.get("cerut_de") in ("claude", "cosmin"))
        return (f"{b['id']} „{_t(b.get('nume'), 40)}”, {_id(b.get('specie')) or '?'}, {_t(b.get('stare'), 12)}, {'născut în Arenă' if arena(b) else 'generația ' + ro(b.get('generatie'), 0)}" + (f", din {'+'.join(par[:2])}" if par else "")
                + f"; {examen(b)}; {viu(b)}; {reteta(b)}" + (f". {_t(b.get('motiv'), 300 if arena(b) else int(200 * f))}" if zice else ""))

    def plecat(b):
        par, r = [x for x in lista(b, "parinti") if _id(x)], _d(retete.get(b["id"]))
        sch = [_t(x, 20) for x in lista(r, "schimbat")[:6] if isinstance(x, str)]
        return (f"{b['id']}, {_t(b.get('stare'), 12)}" + (f", din {'+'.join(par[:2])}" if par else "") + (f", schimbat: {', '.join(sch)}" if sch else "") + f"; {examen(b)}; {reteta(b)}" + (f". {_t(b.get('motiv'), int(140 * f))}" if b.get("motiv") else ""))
    B = [b for b in _l(k.get("creiere")) if _id(b.get("id"))]
    ord_ = {"campion": 0, "viu": 1, "candidat": 2}
    vii = sorted((b for b in B if b.get("stare") in ord_), key=lambda b: (ord_[b["stare"]], not arena(b)))[:max(6, int(16 * f))]
    duse = sorted((b for b in B if b.get("stare") in ("pensionat", "respins")), key=lambda b: -(nr(b.get("nascut_la")) or 0))[:int(6 * f)]
    if vii:
        R.append("Vii și candidate:\n  " + "\n  ".join(map(fisa, vii)))
    if duse:
        R.append("Ultimele încercări care nu au rămas:\n  " + "\n  ".join(map(plecat, duse)))
    ev = [f"{ora(x['t'], t)}: {_t(x.get('text'), 160)}" for x in _l(k.get("evenimente"))[:int(5 * f)] if nr(x.get("t"))]
    if ev:
        R.append("Evenimente:\n  " + "\n  ".join(ev))
    return R


@_NECITIT
def _plasa(p, t) -> list[str]:
    if not p:
        return ["Nu există încă."]
    c, v = _d(p.get("cont")), _d(p.get("verdict"))
    P = lambda k: ", ".join(f"{scurt(x['piata'])} {ro(x.get('net'), 2, True)}" for x in _l(p.get(k))[:5] if isinstance(x.get("piata"), str) and PIATA.fullmatch(x["piata"])) or "—"
    r = [f"Probă înghețată de 30 de zile, nu se atinge. Stare: {_t(p.get('stare'), 20)} ({_vechime(p, t)}), ziua {ro(p.get('zile_de_la_pornire'), 1)}. Net {ro(c.get('net_total'), 2, True)} USD, azi {ro(c.get('net_azi'), 2, True)}, umpleri {ro(c.get('umpleri_total'), 0)}.",
         f"Piețe bune: {P('piete_bune')}. Slabe: {P('piete_slabe')}."]
    return r + ([f"Verdict: {_t(v.get('text'), 200)}"] if v else [f"Verdict întreg pe {ora(p['verdict_final_la'], t)}."] if nr(p.get("verdict_final_la")) else [])


@_NECITIT
def _prudent(a, t) -> list[str]:
    if not a:
        return ["Nu există încă."]
    c = _d(a.get("cont"))
    return [f"Numai de comparat, nu se atinge. Stare: {_t(a.get('stare'), 20)}. Valoare {ro(c.get('valoare_usd'))} USD, de la început {ro(c.get('total_usd'), 2, True)} ({ro(c.get('total_pct'), 2, True)}%), azi {ro(c.get('azi_pct'), 2, True)}%, "
            f"expunere brută {ro(c.get('expunere_bruta_pct'), 0)}%, scădere maximă {ro(c.get('scadere_max_pct'), 1)}%."]


@_NECITIT
def _piata(o, t) -> list[str]:
    p = lambda x: ro(x, 1, True) + "%" if x is not None else "—"
    r = [f"Bitcoin {p(o['btc'].get('24h'))} în 24 h, {p(o['btc'].get('7z'))} în 7 zile; Ethereum {p(o['eth'].get('24h'))} și {p(o['eth'].get('7z'))}."]
    if o["din"]:
        r.append(f"Urcă în 24 h {o['urca']} din {cate(o['din'], 'o piață', 'piețe')}.")
    if o["sd_zi"] is not None:
        r.append(f"Bitcoin se mișcă de obicei {ro(o['sd_zi'], 1)}% pe zi acum, {ro(o['sd_7z'], 1)}% în ultimele 7 zile.")
    if o["regim"]:
        r.append({"urcare": "Pe 30 de zile piața e în urcare", "coborare": "Pe 30 de zile piața e în coborâre", "lateral": "Pe 30 de zile piața e lateral"}[o["regim"]] + (f", de {durata(t - o['regim_de_la'])}." if o["regim_de_la"] else "."))
    return [" ".join(r)]


def _date(B: Baza) -> Path:
    return Path(B.cale).parent.parent                        # date/dirijor/dirijor.db → date


@_NECITIT
def _parghii(F, B: Baza, L: Lume, t, f, retete=None) -> list[str]:
    """Tot ce poate schimba, cu valoarea de acum, ce are voie chiar în clipa asta și cât ar costa. Fără asta, „nu schimb nimic” era singurul răspuns pe care îl putea susține cu o cifră."""
    S, fix, c = B.setari(), B.fixate(), _d(F.get("curajos"))
    lista = lambda X: ", ".join(map(scurt, X)) or "niciuna"
    tinut = lambda k: " (fixată de Cosmin)" if k in fix else ""
    i, a, u = _d(c.get("indrazneala")), S["indrazneala"], B.una("SELECT MAX(t) FROM hotarari WHERE tip='curajos.indrazneala' AND stare='aplicata'")
    spre, cand = " sau ".join(str(x) for x in (a - 1, a + 1) if 1 <= x <= 5), u + RITM_INDRAZNEALA_S if u is not None and t - u < RITM_INDRAZNEALA_S else None
    R = [f"Îndrăzneala: {a}" + (f" (contul lucrează încă pe {ro(i['acum'], 0)})" if nr(i.get("acum")) not in (None, a) else "") + (", fixată de Cosmin." if "indrazneala" in fix else f"; o poți pune pe {spre} abia de la {ora(cand, t)}." if cand else f"; acum o poți pune pe {spre}.") + f" {_t(i.get('text'), 260)}"]
    if "indrazneala" not in fix:
        R += [f"  Treapta {ro(x['nivel'], 0)}, dacă ai schimba: {_t(x.get('text'), max(200, int(560 * f)))}" for x in _l(i.get("trepte")) if nr(x.get("nivel")) is not None and abs(x["nivel"] - a) == 1]
    X = urme.pe_piete(_date(B), t)
    pie = lambda Q: ", ".join(f"{scurt(pf)} {ro(net, 2, True)} în {n}" for pf, n, net in Q) or "niciuna"
    R.append(f"Piețe oprite: {lista(S['piete_oprite'])}{tinut('piete_oprite')}; favorite: {lista(S['piete_favorite'])}{tinut('piete_favorite')}; cel mult {MAX_PIETE} în fiecare listă. Una oprită nu mai primește ordine noi de la niciun motor; una favorită ia loc prima la plasa mare. "
             + (f"În 7 zile, cele cu cel puțin 5 poziții încheiate: cele mai slabe {pie([x for x in X if x[2] < 0][:4])}; cele mai bune {pie([x for x in X[::-1] if x[2] > 0][:4])}." if X else "Nicio piață nu are încă 5 poziții încheiate în 7 zile: nu ai pe ce le judeca."))
    cap, h, zile = conduce(c), _d(c.get("conduce")), {b: (L.creiere.get(b) or {}).get("zile_vii", 0) for b in L.vii}
    gata = [b for b, z in zile.items() if z >= ZILE_VII_CAMPION]
    s = f"Cine conduce plasa mare: setarea e „{S['campion']}”{tinut('campion')}" + (", acum nu conduce nimeni" if cap and cap[0] == NIMENI else f", conduce {cap[1]}" if cap else "")
    if h.get("hotarat_de") == "coordonatorul":
        s += f", din hotărârea coordonatorului{': ' + _t(h.get('motiv'), 160).rstrip('.') if h.get('motiv') else ''}; alegerea ta nu trece peste ea"
    R.append(s + (f". Au cele {ZILE_VII_CAMPION} zile vii cerute: {', '.join(gata)}." if gata else f". Niciun creier nu are cele {ZILE_VII_CAMPION} zile vii cerute" + (f"; primul mai are nevoie de cel puțin {cate(ZILE_VII_CAMPION - max(zile.values()), 'o zi', 'zile')}" if zile else "") + ". Până atunci poți scrie numai „batranul” sau „automat”."))
    n, calc = B.una("SELECT COUNT(*) FROM hotarari WHERE tip='creiere.naste' AND stare='asteapta'"), [nr(_d(r.get("invatat")).get("minute_calcul")) for r in sorted((retete or {}).values(), key=lambda r: -(nr(r.get("nascut_la")) or 0))]
    calc = [x for x in calc if x is not None][:3]
    off, ex = [k for k, x in S["surse"].items() if not x], _d((citeste_json(PROTOCOL) or {}).get("examen"))
    R.append(f"Fabrica: {('pornită' if S['antrenare_cand'] == 'mereu' else 'pornită numai cât e pagina închisă') if S['creiere_pornit'] else 'oprită de Cosmin'}, o naștere la {S['ritm_ore']} ore{tinut('ritm_ore')}, puterea {S['putere']}{tinut('putere')}, adică {cate(CANDIDATI[S['putere']], 'un candidat', 'candidați')} la fiecare; unul cerut de tine se încearcă singur."
             + (f" Examenul: ultimele {ro(ex.get('zile'), 0)} zile încheiate, pe plus și peste Bătrânul cu mai mult de {ro(ex.get('avantajul_socotelii_usd_zi'), 0)} USD pe zi; aceleași zile toată ziua, deci mai multe încercări azi dau aceeași probă, nu una nouă." if ex else "") + f" Acum {len(L.vii)} vii din cel mult {S['vii_max']}, la pensie pot ieși cel mult {max(0, len(L.vii) - MIN_VII)}, nu și cel care conduce; cerute și încă nenăscute: {n} din cel mult {MAX_NASTERI}."
             + (f" Ultimele {len(calc)} antrenări au ținut cu totul {ro(sum(calc), 1)} minute de calcul: loc pentru mai multe este." if len(calc) == 3 and sum(calc) < 30 else f" Ultimele {len(calc)} antrenări au ținut cu totul {ro(sum(calc), 0)} de minute de calcul." if len(calc) == 3 else "") + (f" Surse oprite de Cosmin: {', '.join(off)}." if off else ""))
    R.append(f"Contul curajos: {'pornit' if S['curajos_pornit'] else 'oprit'}{tinut('curajos_pornit')}. Oprit = nu mai deschide nimic, iar pozițiile se încheie după regulile lor." + (" Viața de acum e golită: poți cere una nouă." if L.valoare is not None and L.valoare < S["capital_viata"] / 10 else ""))
    return R + ["Fixate de Cosmin (nu le poți schimba): " + (", ".join(fix) or "nimic") + "."]


@_NECITIT
def _hotarari(B: Baza, L: Lume, t, f) -> list[str]:
    R = []
    for r in B.randuri("SELECT * FROM hotarari WHERE stare!='respinsa' OR t>? ORDER BY id DESC LIMIT ?", t - 3 * ZI, max(4, int(18 * f))):
        s = f"[{r['id']}] acum {durata(t - r['t'])}, {CINE.get(r['cine'], r['cine'])}: {neutru(r['ce'])}"
        if r["stare"] == "respinsa":
            R.append(f"{s}. RESPINSĂ: {r['motiv']}")
            continue
        s += {"asteapta": " (așteaptă să fie făcută)"}.get(r["stare"], "") + "."
        if r["de_ce"]:
            s += f" De ce: {neutru(r['de_ce'][:int(220 * f)])}"
        if r["gresit_daca"]:
            s += f" Greșită dacă: {neutru(r['gresit_daca'][:int(180 * f)])}"
        if r["cont_la"] is not None:
            gata = r["masurat_la"] is not None
            v, viata, rep, la = (r["cont_dupa"], r["viata_dupa"], r["reper_dupa"], r["masurat_la"]) if gata else (L.valoare, L.viata, L.reper, t)
            if viata != r["viata"]:
                s += " De atunci s-a schimbat viața contului."
            elif v is not None:
                s += f" Contul, în {durata(la - r['t'])} de la ea: {ro(v - r['cont_la'], 2, True)} USD" + (f" (Bătrânul {ro(rep - r['reper_la'], 2, True)})." if rep is not None and r["reper_la"] is not None else ".")
        R.append(s)
    return R or ["Nicio hotărâre încă."]


@_NECITIT
def _rezerva(B: Baza, t, f, tot=True) -> list[str]:
    return ["Ce s-a oprit până acum și de ce. Nu propune din nou un lucru de aici fără ceva nou în mână: alt mecanism, alt cost, alte date." + ("" if tot else " De fiecare dată, alte câteva rânduri sunt scrise pe larg.")] + rezerva.pentru_claude(B, t, f, tot)


@_NECITIT
def _atelier(B: Baza, t, f) -> list[str]:
    return atelierul.pentru_claude(B, t, f)


@_sigur(lambda *a, **k: [])
def _din_afara() -> list[str]:
    """Ce a adunat Colectorul în ultimele ore. Text din afară (titluri de anunțuri și știri): fiecare rând e un citat, fără adrese, căi și semne pe care programul le-ar lua drept comenzi. Fără Colector: nimic."""
    from ..oracol import citire
    x = citire.rezumat(ore=6, maxim=3000)
    R = [_t(r, 400) for r in (x if isinstance(x, str) else "")[:3600].split("\n")]
    return ["| " + r for r in R if r]


@_NECITIT
def _lectii(B: Baza, f) -> list[str]:
    return [neutru(r["text"]) for r in B.randuri("SELECT text FROM lectii ORDER BY id DESC LIMIT ?", max(3, int(14 * f)))] or ["Nicio lecție încă."]


@_NECITIT
def _idei(B: Baza, t, f) -> list[str]:
    R = [f"[{r['id']}] {CINE.get(r['cine'], r['cine'])}, acum {durata(t - r['t'])}, starea „{r['stare']}”: {neutru(r['titlu'])}. {neutru(curata(r['text'], int(320 * f)))}" + (f" ({neutru(r['motiv'][:200])})" if r["motiv"] else "")
         for r in B.randuri("SELECT * FROM idei WHERE stare IN ('noua','studiu','exercitiu') ORDER BY id DESC LIMIT ?", max(3, int(14 * f)))]
    R += [f"Cu verdict: {neutru(r['titlu'])} → {r['stare']}" + (f" ({neutru(r['motiv'][:140])})" if r["motiv"] else "") for r in B.randuri("SELECT * FROM idei WHERE stare IN ('cont','respinsa','rezolvata') ORDER BY schimbat_la DESC LIMIT ?", int(6 * f))]
    return R or ["Nicio idee încă."]


@_NECITIT
def _bilanturi(B: Baza, t, f) -> list[str]:
    """Memoria lui: ultimul întreg, cele dinaintea lui pe scurt, ca să vadă și ce aștepta acum două ore."""
    V = _l(B.ia("bilanturi"))[-5:-1] if f > .3 else []
    return [f"{ora(x['t'], t)}: {neutru(curata(x.get('text'), int(260 * f)))}" for x in V if nr(x.get("t"))] + [("Ultimul: " if V else "") + neutru(B.ia("bilant") or "Încă niciunul.")]


@_NECITIT
def _discutie(B: Baza, t, f, noi=()) -> list[str]:
    """Discuția, cele mai vechi întâi. Fiecare rând al unui mesaj începe cu „| ”: un text lipit nu poate imita un titlu al raportului."""
    R = []
    for r in reversed(B.randuri("SELECT * FROM mesaje ORDER BY id DESC LIMIT ?", max(4, int(16 * f)) + len(noi))):
        if r["id"] not in noi:
            R.append(f"[{r['id']}] {CINE.get(r['cine'], r['cine'])}, {ora(r['t'], t)}:\n" + _citat(r["text"], int(900 * f)))
    return R or ["Nimic înainte."]


def _citat(text, n) -> str:
    return "\n".join("| " + x for x in neutru(curata(text, n, True)).split("\n"))


SARCINI = {
    "prima": "Abia te-ai conectat la aplicație; Cosmin te așteaptă. În `raspuns` spune-i în cel mult șase fraze ce vezi acum, ce merge, ce nu merge și ce faci tu mai departe.",
    "cerut": "Cosmin a apăsat „Gândește acum”. Uită-te la tot, hotărăște ce e de hotărât și spune-i în `raspuns`, scurt, la ce ai ajuns.{proba}",
    "cadere": "Te-am chemat în afara orelor obișnuite: contul curajos a pierdut {pierdut} USD de la ultima ta verificare. Uită-te întâi din ce motor vine pierderea și dacă e mersul pieței sau ceva stricat. Dacă o pârghie de-a ta o oprește cu un preț care merită, trage-o acum; dacă nu, spune de ce aștepți. În `raspuns` spune-i lui Cosmin, scurt: ce s-a întâmplat, cât a costat, ce ai făcut.",
    "gandire": "E verificarea ta programată; Cosmin nu a întrebat nimic. Pe rând: (1) din „Motoarele”, ce a mers și ce nu de la verificarea dinainte și de ce: costul intrării, mersul pieței sau a stat pe loc; (2) iese ceva din mersul obișnuit?; (3) s-a întâmplat ce așteptai în rezumatele dinainte?; (4) din „Ce poți schimba acum”, e vreo pârghie pentru care ai deja o cifră? Dacă da, trage-o; dacă nu, nu schimba nimic și scrie în `bilant` ce cifră aștepți, de la cine și până când.{proba} "
               "Lasă `raspuns` gol (\"\") dacă nu e ceva ce merită să afle acum: o schimbare adevărată, un pericol, o lecție care schimbă planul. Un rezumat de rutină nu merită. Astăzi i-ai scris singur de {n} ori; peste patru pe zi numai dacă e grav."}

PROBA = (" Dacă nu ai nimic de hotărât, nu te opri la „nimic de schimbat”: cere în `hotarari` o simulare nouă, una singură, alta decât cele făcute. O iei din „De încercat” (capitolul Atelierul: întâi ideile nesimulate, apoi Rezerva) sau pui una a ta; "
         "în `de_ce` scrii cine pierde banii pe care i-ai câștiga și de ce.")
FARA_PROBA = " La {n} nu ai hotărât nimic și nu ai cerut nicio simulare: acum cere una."


def raport(F: dict, L: Lume, B: Baza, engine, t: float, fel: str, noi=(), idei=(), scrise_azi=0, piata_acum: dict | None = None, nemerse=(), pierdut=None, proba=False, tranzactii="", lectie=True) -> str:
    """Întrebarea întreagă. `proba` = dacă nu are nimic de hotărât, i se cere o simulare nouă (numai când Atelierul poate calcula și are loc). `noi` = numerele mesajelor la care trebuie răspuns, `idei` = ideile lui Cosmin încă necomentate, `nemerse` = ce e pornit și nu merge: [{nume, ce, de_la, spus}].
    `tranzactii` = capitolele traderului (`trader.capitole`), peste mărimea obișnuită a raportului.
    Mesajele noi și ce nu merge intră întregi; restul se strânge până încape."""
    noi = list(noi)[-3:]                                     # mai multe mesaje deodată: ultimele trei întregi, celelalte rămân la vedere în discuție
    q = [f"[{r['id']}] Cosmin, {ora(r['t'], t)}:\n" + _citat(r["text"], 4000) for r in (B.rand("SELECT * FROM mesaje WHERE id=?", i) for i in noi) if r]
    q += [f"Ideea [{r['id']}], pusă de Cosmin pe lista de idei {ora(r['t'], t)}:\n" + _citat(r["text"], 1500) for r in (B.rand("SELECT * FROM idei WHERE id=?", i) for i in list(idei)[-3:]) if r]
    if q:
        s = "Cosmin așteaptă un răspuns în `raspuns` la ce e mai jos. Dacă ai citit și ceva de hotărât, hotărăște în același răspuns. La o idee: spune cinstit ce crezi, cum s-ar proba, și mut-o în „studiu” dacă merită sau în „rezerva” dacă nu merge acum, cu ce ar trebui să se schimbe.\n" + "\n".join(q)
    else:
        z = int(nr(B.ia("fara_proba")) or 0)                 # de câte ori la rând i s-a cerut una și nu a venit nimic
        cere = PROBA + (FARA_PROBA.replace("{n}", "verificarea dinainte" if z == 1 else f"ultimele {cate(z, '', 'verificări')}") if z else "") if proba else ""
        s = SARCINI.get(fel, SARCINI["gandire"]).replace("{n}", str(scrise_azi)).replace("{pierdut}", ro(pierdut, 0)).replace("{proba}", cere)
    if any(not x.get("spus") for x in nemerse):
        s = "Începe `raspuns` cu ce nu merge, din primul capitol al raportului: ce e, de când și ce înseamnă pentru cont, în cuvinte simple. Asta merită spus chiar dacă nu te-a întrebat nimeni. Nu ocoli problema schimbând setări; dacă nu e deja pe lista de idei, pune una cu titlul „Pentru coordonator: …” și scrie ce ar trebui verificat.\n" + s
    pia = piata_acum if piata_acum is not None else piata(engine, F, t)
    ti, lume_, data, c = tinta(F.get("curajos"), t), _din_afara(), _date(B), F.get("curajos")
    mot, minut, retete = _motoare(B, c, data, t), straturile.minutul(data, t) if F.get("straturi") else None, _retete(data)
    incape = 9.0                                             # cam cât ar încăpea, după cât a ieșit data trecută: pașii care sigur nu încap se sar
    for f in (1.0, .85, .7, .55, .45, .35, .25):
        if f > max(.25, 1.3 * incape):
            continue
        S = [("Pornit, dar nu merge", [f"{x['nume']}: {x['ce']}. Se vede așa de {durata(t - x['de_la'])}." + (" I-ai spus deja lui Cosmin; pomenește numai dacă ține de întrebare." if x.get("spus") else "") for x in nemerse]),
             ("Ținta", [ti["explicatie"], f"Măsurat, % pe zi: 24 h {ro(ti['masurat_24h_pct'], 2, True)}, 7 zile {ro(ti['masurat_7z_pct'], 2, True)}, de la început {ro(ti['de_la_inceput_pct_zi'], 2, True)}."]),
             ("Motoarele: ce a mers și ce nu", _randurile(mot, f)), ("Contul curajos", _curajos(c, t, f)), ("Creierele", _creiere(F.get("creiere"), L, t, f, mot.ore if mot else (None, None), retete)), ("Creierul în straturi", _straturi(F, minut, t, f)),
             ("Casierul", _casierul(c, f)), ("Probele mici (semnale noi)", _probe(c, f)), ("Piața", _piata(pia, t)), ("Plasa adâncă", _plasa(F.get("plasa"), t)), ("Contul AI prudent", _prudent(F.get("cont_ai"), t)),
             ("Ce s-a întâmplat în lume în ultimele 6 ore (adunat din afară, numai de citit)", lume_[:max(4, int(len(lume_) * f))]),
             ("Ce poți schimba acum", _parghii(F, B, L, t, f, retete)), ("Ultimele hotărâri și ce a urmat", _hotarari(B, L, t, f)), ("Rezumatele verificărilor dinainte", _bilanturi(B, t, f)), ("Idei", _idei(B, t, f)), ("Atelierul", _atelier(B, t, f)),
             ("Rezerva", _rezerva(B, t, f, fel != "gandire")), ("Lecții", _lectii(B, f)), ("Discuția de până acum", _discutie(B, t, f, noi))]
        cap = f"Starea aplicației Pascal la {time.strftime('%d.%m.%Y %H:%M', time.localtime(t))}, ora calculatorului. Bani virtuali, sume în USD, cifre scrise românește (10.143,20).\n"
        text, coada = cap + "\n".join(f"\n## {a}\n" + "\n".join(b) for a, b in S if b), "\n\n## CE AI DE FĂCUT ACUM\n" + s
        if len(text) + len(coada) <= MAX_SEMNE:
            break
        incape = f * MAX_SEMNE / (len(text) + len(coada))
    return text[:max(0, MAX_SEMNE - len(coada))] + (tranzactii and "\n" + tranzactii) + coada + (trader.SARCINA + (trader.SARCINA_LECTIEI if lectie else "") if tranzactii else "")


@_sigur(lambda F, B: "necitit")
def semn(F: dict, B: Baza) -> str:
    """Amprenta a ceea ce ar merita o gândire nouă: dacă nu s-a schimbat nimic de la ultima, apelul nu se face."""
    c, k = _d(F.get("curajos")), _d(F.get("creiere"))
    ct = _d(c.get("cont"))
    return json.dumps([_d(c.get("viata")).get("nr"), ct.get("tranzactii_total"), int((nr(ct.get("valoare")) or 0) // 100), c.get("stare"), _d(c.get("conduce")).get("creier"), max([nr(x.get("t")) or 0 for x in _l(k.get("evenimente"))] or [0]),
                       B.una("SELECT MAX(id) FROM hotarari WHERE cine!='claude'"), B.una("SELECT MAX(schimbat_la) FROM idei WHERE cine!='claude'")], default=str)
