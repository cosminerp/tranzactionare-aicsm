"""Citirea a tot ce a aflat colectorul, pentru celelalte module: numai citire, fără să oprească scriitorul. Lipsa bazei = nimic aflat, nu o eroare.

    from pariuai.oracol import citire
    citire.dupa(id_vazut, 200)                         # evenimentele noi, în ordinea în care le-am aflat
    citire.serie("kraken_pozitii", "FET", de_la, pana_la)      # [(t_aflat, t_produs, valoare)]
    citire.la("kraken_finantare", "BTC", t)            # ultima valoare AFLATĂ până la t (None = nu știam nimic)
    citire.rezumat(6, ["FET", "BTC"])                  # text scurt, pentru gândirea lui Claude
    citire.fara_long()                                 # {moneda: {"pana_la", "de_ce", "de_la"}}: pe ce nu se intră LONG acum

Regula cinstei: ce s-a știut la clipa t e numai ce are `t_aflat` ≤ t. O valoare rămâne bună până la următoarea; cât sursa merge, se scrie din nou cel puțin o dată pe oră: dacă ultima e mai
veche de atât, sursa tăcea (`la(..., cel_mult_s=…)` întoarce atunci None)."""
from __future__ import annotations

import json
import sqlite3
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

from .baza import ZI, despacheteaza, eveniment
from .unelte import bani, cate, cifra, curata, inclinare, ora_ro, pret, procent

PAZA_S, TARZIU_S = 4 * 3600, 600
_PAZE: dict = {}                                             # pazele citite ultima oară din fiecare bază

_CAMPURI = "id, t_produs, t_aflat, sursa, fel, piete, sens, tarie, titlu, date"


def _cale(dosar):
    if dosar is None:
        from ..config import DATA_DIR
        dosar = Path(DATA_DIR) / "oracol"
    return Path(dosar) / "oracol.db"


def _deschide(dosar):
    f = _cale(dosar)
    if not f.is_file():
        return None
    c = sqlite3.connect(f.resolve().as_uri() + "?mode=ro", uri=True, timeout=3, isolation_level=None)
    c.execute("PRAGMA query_only=1")
    return c


def _intreaba(dosar, f, gol):
    try:
        c = _deschide(dosar)
        if c is None:
            return gol
        with closing(c):
            return f(c)
    except sqlite3.Error:                                    # bază abia creată, ocupată prea mult sau stricată: ca și cum n-am fi aflat nimic
        return gol


# ---------- evenimente ----------
def ultimul_id(dosar=None) -> int:
    return _intreaba(dosar, lambda c: c.execute("SELECT COALESCE(MAX(id), 0) FROM evenimente").fetchone()[0], 0)


def dupa(id: int, limita: int = 200, dosar=None) -> list[dict]:
    """Evenimentele cu numărul mai mare decât `id`, cele mai vechi primele: {id, t_produs, t_aflat, sursa, fel, piete, sens, tarie, titlu, date}. Cele aduse din urmă la prima pornire au
    `t_aflat` din trecut: cine vrea numai noutăți se uită la el."""
    return _intreaba(dosar, lambda c: [eveniment(r) for r in c.execute(f"SELECT {_CAMPURI} FROM evenimente WHERE id > ? ORDER BY id LIMIT ?", (int(id), int(limita)))], [])


def evenimente(de_la: float, pana_la: float | None = None, dosar=None, limita: int = 5000) -> list[dict]:
    """Ce am aflat între două clipe (după `t_aflat`)."""
    return _intreaba(dosar, lambda c: [eveniment(r) for r in c.execute(f"SELECT {_CAMPURI} FROM evenimente WHERE t_aflat >= ? AND t_aflat < ? ORDER BY t_aflat, id LIMIT ?",
                                                                       (de_la, 1e12 if pana_la is None else pana_la, limita))], [])


# ---------- paza ----------
def fara_long(acum: float | None = None, dosar=None) -> dict[str, dict]:
    """Pe ce monede nu se deschide LONG acum: {moneda: {"pana_la": secunda, "de_ce": o propoziție, "de_la": secunda aflării}}. Monedele, ca peste tot aici, fără „PF_”: `unelte.moneda(simbol)`.
    O singură regulă (echipa ANUNȚURI, 25.12.2026): Binance anunță că scoate moneda de la tranzacționare → 4 ore fără LONG pe contractul ei. E sprijinită, nu dovedită, și NU e un semn de SHORT.
    Nu o pornesc: un contract scos, perechi scoase, marja, Binance Alpha, alte burse. Un anunț aflat târziu ține 4 ore de la anunț, nu de la aflare.
    Dacă baza nu răspunde chiar acum, rămân pazele citite ultima oară, cât mai țin."""
    acum, cheie = time.time() if acum is None else float(acum), str(_cale(dosar))
    E = _intreaba(dosar, lambda c: [eveniment(r) for r in c.execute(f"SELECT {_CAMPURI} FROM evenimente WHERE t_aflat > ? AND t_aflat <= ? AND sursa = 'anunturi_binance' ORDER BY t_aflat, id",
                                                                    (acum - PAZA_S, acum))], None)
    if E is not None:
        P: dict = {}
        for e in E:
            if e["date"].get("ce") == "scoate":
                pana = min(e["t_aflat"], (e["t_produs"] or e["t_aflat"]) + TARZIU_S) + PAZA_S
                for m in e["date"].get("pe_kraken") or ():
                    if pana > P.get(m, {}).get("pana_la", 0):
                        P[m] = {"pana_la": pana, "de_la": e["t_aflat"], "de_ce": f"Binance scoate {m} de la tranzacționare (aflat la {ora_ro(e['t_aflat'], acum)}). După cele mai multe anunțuri ca acesta "
                                                                                 f"prețul a mai căzut câteva ore: fără LONG până la {ora_ro(pana, acum)}."}
        _PAZE[cheie] = P
    return {m: dict(p) for m, p in _PAZE.get(cheie, {}).items() if p["de_la"] <= acum < p["pana_la"]}


# ---------- serii ----------
def nume(dosar=None) -> list[tuple]:
    """Toate seriile: [(serie, piață, la câte secunde se păstrează)]"""
    return _intreaba(dosar, lambda c: c.execute("SELECT serie, piata, pas FROM nume ORDER BY serie, piata").fetchall(), [])


def _k(c, serie, piata):
    r = c.execute("SELECT k FROM nume WHERE serie=? AND piata=?", (serie, piata)).fetchone()
    return r[0] if r else None


def serie(nume: str, piata: str, de_la: float, pana_la: float | None = None, dosar=None) -> list[tuple]:
    """[(t_aflat, t_produs, valoare)] aflate între `de_la` și `pana_la`, în ordine."""
    b = 1e12 if pana_la is None else pana_la

    def f(c):
        k = _k(c, nume, piata)
        if k is None:
            return []
        c.execute("BEGIN")                                   # aceeași fotografie pentru amândouă tabelele, chiar dacă se comprimă o zi între timp
        P = c.execute("SELECT date FROM pachete WHERE k=? AND zi >= ? AND zi <= ? ORDER BY zi", (k, int(de_la // ZI), int(min(b, 1e11) // ZI))).fetchall()
        R = [r for (x,) in P for r in despacheteaza(x) if de_la <= r[0] < b]
        return R + c.execute("SELECT t_aflat, t_produs, valoare FROM cifre WHERE k=? AND t_aflat >= ? AND t_aflat < ? ORDER BY t_aflat", (k, de_la, b)).fetchall()
    return _intreaba(dosar, f, [])


def _la(c, serie, piata, t):
    k = _k(c, serie, piata)
    if k is None:
        return None
    c.execute("BEGIN")
    try:
        r = c.execute("SELECT t_aflat, t_produs, valoare FROM cifre WHERE k=? AND t_aflat <= ? ORDER BY t_aflat DESC LIMIT 1", (k, t)).fetchone()
        if r is None:
            for (x,) in c.execute("SELECT date FROM pachete WHERE k=? AND zi <= ? ORDER BY zi DESC LIMIT 2", (k, int(t // ZI))).fetchall():
                L = [q for q in despacheteaza(x) if q[0] <= t]
                if L:
                    return L[-1]
        return r
    finally:
        c.execute("COMMIT")


def la(nume: str, piata: str, t: float | None = None, dosar=None, cel_mult_s: float | None = None, cu_ora: bool = False):
    """Ultima valoare aflată până la clipa t (implicit acum). `cel_mult_s`: None dacă e mai veche de atât. `cu_ora=True` → (valoare, t_aflat, t_produs)."""
    t = time.time() if t is None else t
    r = _intreaba(dosar, lambda c: _la(c, nume, piata, t), None)
    if r is None or (cel_mult_s is not None and t - r[0] > cel_mult_s):
        return None
    return (r[2], r[0], r[1]) if cu_ora else r[2]


# ---------- rezumatul pentru Claude ----------
def rezumat(ore: float = 6, piete=None, maxim: int = 3000, dosar=None, acum: float | None = None) -> str:
    """Text scurt, în română: ce s-a întâmplat (cele mai tari întâi) și ce s-a schimbat în cifre. `piete`: numai despre ele, plus ce privește toată piața. Text gol = nu se știe nimic."""
    acum = time.time() if acum is None else acum
    de_la = acum - ore * 3600
    vreau = {str(p).upper() for p in piete} if piete else None

    def f(c):
        E = [eveniment(r) for r in c.execute(f"SELECT {_CAMPURI} FROM evenimente WHERE t_aflat >= ? AND t_aflat <= ? ORDER BY COALESCE(tarie, 0) DESC, t_aflat DESC LIMIT 3000", (de_la, acum))]
        if vreau:
            E = [e for e in E if vreau & set(e["piete"]) or (not e["piete"] and (e["tarie"] or 0) >= 2)]
        cap = f"Oracolul, ultimele {cifra(ore, 1 if ore % 1 else 0)} ore: {cate(len(E), 'întâmplare', 'întâmplări', True)} din {cate(len({e['sursa'] for e in E}), 'sursă', 'surse', True)}." if E else ""
        cifre = _schimbari(c, vreau, acum, ore)
        if not E and not cifre:
            return ""
        R, plin = [x for x in (cap,) if x], 0
        rezerva = sum(len(x) + 1 for x in cifre) + 40
        vazute = Counter()
        for e in E:
            cheie = (e["fel"], tuple(e["piete"][:1]))
            if vazute[cheie] >= 3 or vazute[e["titlu"]]:     # nu mai mult de trei rânduri de același fel despre aceeași piață; același lucru spus din două locuri: o dată
                continue
            s = "" if not e["sens"] else ", spre LONG" if e["sens"] > 0 else ", spre SHORT"
            despre = "" if e["piete"] and e["titlu"].startswith(e["piete"][0]) else f"{', '.join(e['piete'][:4]) or 'toată piața'}: "
            tarziu = f" (petrecut {ora_ro(e['t_produs'], acum)})" if e["fel"] in ("anunț", "știre", "blockchain") and e["t_produs"] and e["t_aflat"] - e["t_produs"] > 900 else ""
            r = f"- {ora_ro(e['t_aflat'], acum)}{tarziu} {despre}{curata(e['titlu'], 220)} ({e['fel']}, tărie {cifra(e['tarie'] or 0, 1 if (e['tarie'] or 0) % 1 else 0)} din 5{s})"
            if sum(len(x) + 1 for x in R) + len(r) + rezerva > maxim:
                plin += 1
                if plin > 3:
                    break
                continue
            vazute[cheie] += 1
            vazute[e["titlu"]] += 1
            R.append(r)
        return "\n".join(R + (["Cifre:"] + cifre if cifre else []))[:maxim]
    return _intreaba(dosar, f, "")


def _schimbari(c, vreau, acum, ore) -> list[str]:
    """Rânduri despre cifre: ce era la începutul intervalului și ce e acum."""
    def acum_si_atunci(serie, piata, inapoi=None):
        a, b = _la(c, serie, piata, acum), _la(c, serie, piata, acum - (inapoi or ore * 3600))
        return (a[2] if a and acum - a[0] < 2 * ZI else None), (b[2] if b else None)
    R = []
    for p in sorted(vreau)[:12] if vreau else ("BTC", "ETH"):
        L = []
        a, b = acum_si_atunci("kraken_pret", p)
        if a:
            L.append(f"preț {pret(a)}" + (f" ({procent(100 * (a / b - 1))})" if b else ""))
        a, b = acum_si_atunci("kraken_pozitii", p)
        if a:
            L.append(f"poziții deschise pe Kraken {bani(a)}" + (f" ({procent(100 * (a / b - 1))})" if b else ""))
        a, _ = acum_si_atunci("kraken_finantare", p)
        if a is not None:
            L.append(f"finanțare {procent(100 * a, 4)} pe oră")
        a, _ = acum_si_atunci("coinbase_prima", p)
        if a is not None:
            L.append(f"prima Coinbase {procent(100 * a, 2)}")
        a, _ = acum_si_atunci("upbit_prima", p)
        if a is not None:
            L.append(f"prima Upbit {procent(100 * a, 1)}")
        a, _ = acum_si_atunci("binance_long_short", p)
        if a:
            L.append(f"pe Binance {procent(100 * a / (1 + a), 0, False)} din conturi stau LONG")
        if L:
            R.append(f"- {p}: " + "; ".join(L))
    a, b = acum_si_atunci("frica_lacomie", "TOATE", ZI)
    if a is not None:
        R.append(f"- Teamă și lăcomie: {cifra(a)} din 100" + (f" (ieri {cifra(b)})" if b is not None else ""))
    a, b = acum_si_atunci("stabile_usd", "TOATE", 7 * ZI)
    if a is not None:
        R.append(f"- Monede stabile: {bani(a)}" + (f" ({procent(100 * (a / b - 1), 2)} în 7 zile)" if b else ""))
    for p, n in (("BTC", "Bitcoin"), ("ETH", "Ethereum")):
        r = _la(c, "etf_flux", p, acum)
        if r and acum - (r[1] or r[0]) < 6 * ZI:
            R.append(f"- Fonduri {n}, ultima zi: {'+' if r[2] > 0 else ''}{bani(r[2])}")
    a, b = acum_si_atunci("dvol", "BTC")
    if a is not None:
        R.append(f"- Volatilitatea așteptată la BTC (DVOL): {cifra(a, 1)}" + (f" (era {cifra(b, 1)})" if b is not None else ""))
    a, b = acum_si_atunci("inclinare_7z", "BTC")
    if a is not None:
        R.append(f"- Opțiunile BTC la 7 zile: {inclinare(a)}" + (f" (diferența era {cifra(b, 1)})" if b is not None else ""))
    return R
