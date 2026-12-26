"""Creierul în straturi, pentru raportul lui Claude: ce spune acum fiecare simț, pe cine ascultă legăturile, cât a avut dreptate fiecare și ce ar face hotărârea.

Se citesc numai cele două fișiere pentru ecran ale procesului (`date/straturi/stare.json` și `minut.json`; forma lor e în `straturi/VIU.md`), fără numpy și fără să se încarce modulul. Fără ele = nimic de spus.
Un simț fără date tace și se vede că tace: nu i se pune niciodată o părere."""
from __future__ import annotations

import base64
import sys
from array import array
from pathlib import Path

from .unelte import ascunde, cate, citeste_json, durata, neutru, nr, ro

VECHI_S, LIPSA, CEL_MULT = 600, -32768, 400_000              # după zece minute nu mai e „acum”; câte numere încap într-o matrice
ORIZONT = {5: "5 minute", 15: "15 minute", 60: "o oră", 240: "4 ore", 1440: "o zi"}
IN = {5: "în 5 minute", 15: "în 15 minute", 60: "într-o oră", 240: "în 4 ore", 1440: "într-o zi"}
STARI = {"gandeste": "gândește", "fara_date": "fără date acum, tace", "neinvatat": "încă învață, tace", "lipseste": "lipsește", "eroare": "eroare, tace"}
HOTARARI = {"plasa": "Plasa", "iesirea": "Ieșirea", "sageata": "Săgeata", "ceasul": "Ceasul de 4 ore"}

_d = lambda x: x if isinstance(x, dict) else {}
_l = lambda x: [y for y in x if isinstance(y, dict)] if isinstance(x, list) else []
_t = lambda x, n: neutru(ascunde(x, n))


def intregi(d) -> list[list]:
    """Matricea din fișier, pe rânduri: întregul × scara coloanei lui; None = nu se știe."""
    n, k = d["forma"]
    a = array("h")
    if not 0 < n * k <= CEL_MULT:
        raise ValueError("mărime")
    a.frombytes(base64.b64decode(d["b64"], validate=True))
    if sys.byteorder == "big":
        a.byteswap()
    if len(a) != n * k:
        raise ValueError("lungime")
    return [[None if v == LIPSA else v * float(s) for v, s in zip(a[i:i + k], d["scara"])] for i in range(0, n * k, k)]


class Minut:
    """`minut.json`, desfăcut: {creierul: {orizontul: [(piața, mișcarea așteptată în pb, în abateri)]}}, numai unde a spus ceva."""

    def __init__(self, m):
        self.t, self.nume, self.oriz = nr(m.get("t")) or 0, [_t(x, 16) or "?" for x in m["nume"]], [int(h) for h in m["orizonturi"]]
        self.s, self.hot, self.imp, H = intregi(m["s"]), _d(m.get("hotarari")), {}, len(self.oriz)

        def spus(q):
            M = intregi(q["m"])
            return {h: [(i, M[i * H + j][0] * self.s[i][j], M[i * H + j][0]) for i in range(len(self.nume)) if M[i * H + j][0] is not None and self.s[i][j] is not None] for j, h in enumerate(self.oriz)}
        self.creiere = {}
        for i, q in _d(m.get("creiere")).items():
            try:
                self.creiere[i] = spus(q)
            except (KeyError, TypeError, ValueError, IndexError):
                continue                                     # al lui lipsește; ceilalți rămân
        q, self.proba = m.get("impreuna"), False
        if isinstance(q, dict):
            self.proba = bool(q.get("proba"))                # legăturile sunt observatoare: se văd, nu le ascultă nimeni
            self.imp = spus(q)
            c = intregi(q["incredere"])
            self.incredere = {h: [c[i * H + j][0] for i in range(len(self.nume)) if c[i * H + j][0] is not None] for j, h in enumerate(self.oriz)}

    def tari(self, L, n) -> str:
        """Cele mai apăsate păreri, după abateri, nu după pb: altfel ar fi mereu monedele cele mai agitate."""
        return ", ".join(f"{self.nume[i]} {ro(pb, 0, True)}" for i, pb, _m in sorted(L, key=lambda x: -abs(x[2]))[:n]) + " pb"


def minutul(data, t) -> Minut | None:
    """Ce spun creierele acum; None = nu se poate citi sau e vechi."""
    try:
        m = Minut(citeste_json(Path(data) / "straturi" / "minut.json") or {})
        return m if -60 <= t - m.t <= VECHI_S else None
    except (KeyError, TypeError, ValueError, IndexError, OverflowError):
        return None


def _sir(v, z=0) -> str:
    """„5 / 93 / 38 / — / 21%”: câte o cifră pentru fiecare orizont, în ordinea lui `ORIZONT`."""
    return " / ".join(ro(v.get(h), z) for h in ORIZONT) + "%"


def dreptatea(S) -> str:
    """„a nimerit 50,3 / 50,9 / 51,2 / — / —% în 3 zile: prea devreme”."""
    S = [x for x in _l(S) if nr(x.get("dreptate_pct")) is not None and x.get("orizont") in ORIZONT]
    if not S:
        return "încă nejudecat"
    zile, v = max(int(nr(x.get("zile")) or 0) for x in S), {}
    for x in S:
        if x.get("dovada") in ("semn bun", "bună", "greșește"):
            v.setdefault({"bună": "dovadă bună"}.get(x["dovada"], x["dovada"]), []).append(f"{ORIZONT[x['orizont']]} (t {ro(x.get('t'), 1, True)})")
    verdict = "; ".join(f"{k} la {', '.join(L)}" for k, L in v.items()) or ("prea devreme" if zile < 7 else "nu se deosebește de noroc")
    return f"a nimerit {_sir({x['orizont']: x['dreptate_pct'] for x in S}, 1)} în {cate(zile, 'o zi', 'zile')}: {verdict}"


def noaptea(n, f) -> list[str]:
    """Antrenamentul de azi-noapte: câți copii, cine a câștigat și de ce; câte încercări are fiecare linie. n = câmpul `noapte` din `stare.json`."""
    n = _d(n)
    if not n.get("noaptea"):
        return []
    linii = {i: x for i, x in _d(n.get("linii")).items() if isinstance(x, dict)}
    copii, noi = (int(nr(n.get(k)) or 0) for k in ("copii", "schimbari"))
    azi = "; ".join(_t(x, 260).rstrip(".") for x in (n.get("azi_noapte") or [])[:4 if f > .3 else 1] if isinstance(x, str))
    s = f"Noaptea, creierele se antrenează singure (ultima: {_t(n['noaptea'], 10)}): {cate(copii, 'un copil judecat', 'copii judecați')}, {cate(noi, 'un părinte înlocuit', 'părinți înlocuiți') if noi else 'niciun părinte înlocuit'}"
    s += (f". {azi}" if azi else "") + (f". Acum {_t(n.get('text'), 200)}" if n.get("merge") else "")
    inc = ", ".join(f"{_t(x.get('nume'), 30)} {ro(x.get('incercari'), 0)}" for x in linii.values() if nr(x.get("incercari")))
    return [s + "." + (f" Încercări de când există linia (pragul crește cu ele): {inc}." if inc and f > .6 else "")]


def pentru_claude(stare, m: Minut | None, t, f, cont=None) -> list[str]:
    """`stare` = `stare.json` al straturilor (None = nu există încă: niciun rând); `m` = `minutul`; `cont` = starea contului curajos, unde scrie cât le ascultă plasa adevărată."""
    if not isinstance(stare, dict):
        return []
    la = nr(stare.get("scris_la")) or 0
    R, C = [(_t(stare.get("text"), 260) or f"Stare: {_t(stare.get('stare'), 20)}.") + (f" Nu mai scriu de {durata(t - la)}." if t - la > VECHI_S else "")], [x for x in _l(stare.get("creiere"))[:20] if isinstance(x.get("id"), str)]
    nume = {x["id"]: _t(x.get("nume"), 40) or _t(x["id"], 40) for x in C}
    R.append("Cifrele vin câte cinci, pentru " + " / ".join(ORIZONT.values()) + "; „a nimerit” = de câte ori s-a potrivit direcția (banul aruncat: 50%)." + ("" if m else " Părerile din minutul acesta nu se pot citi."))
    stie = lambda x: STARI.get(x.get("stare"), _t(x.get("stare"), 20))
    for x in (x for x in C if x.get("strat") == 1):
        q = {h: L for h, L in (m.creiere.get(x["id"], {}) if m and x.get("stare") == "gandeste" else {}).items() if L}
        if q:
            h = min(q, key=lambda h: abs(h - 60))
            s = f"{nume[x['id']]} ({cate(max(map(len, q.values())), 'o piață', 'piețe')}): crede că urcă {_sir({h: 100 * sum(pb > 0 for _i, pb, _m in L) / len(L) for h, L in q.items()})} din ele" + (f"; cel mai apăsat, {IN.get(h, h)}: {m.tari(q[h], 3 if f > .6 else 1)}" if f > .3 else "")
        else:
            s = f"{nume[x['id']]}: {stie(x)}" + (f" ({_t(x.get('text'), 160)})" if x.get("stare") in ("eroare", "neinvatat") and x.get("text") and f > .6 else "")
        R.append(f"{s}; {dreptatea(x.get('scor'))}{'; în probă, nu îl ascultă nimeni' if x.get('umbra') else ''}.")
    leg = {}
    for x in _l(stare.get("legaturi")):
        if nr(x.get("greutate")) is not None and x["greutate"] > 0 and isinstance(x.get("din"), str) and isinstance(x.get("in"), str):
            leg.setdefault(x["in"], []).append((x["din"], x["greutate"]))
    for x in (x for x in C if x.get("strat") == 2):
        L = sorted(leg.get(x["id"], ()), key=lambda y: -y[1])
        tot = sum(g for _k, g in L)
        s = f"{nume[x['id']]}: {'ascultă ' + ', '.join(f'{nume.get(k, _t(k, 30))} {ro(100 * g / tot, 0)}%' for k, g in L) if L else stie(x)}"
        R.append(f"{s}; {dreptatea(x.get('scor'))}{('; în probă' + (', după o regulă fixă' if x.get('regula') else '') + ', nu o ascultă nimeni') if x.get('umbra') or x.get('regula') else ''}.")
    if m and m.imp:
        o = []
        for h in (60, 1440):
            L = m.imp.get(h)
            if L:
                btc, c = next((pb for i, pb, _m in L if m.nume[i] == "BTC"), None), m.incredere.get(h) or [0]
                o.append(f"{IN[h]}: BTC {ro(btc, 0, True)} pb, urcă {ro(100 * sum(pb > 0 for _i, pb, _m in L) / len(L), 0)}% din piețe, cel mai apăsat {m.tari(L, 5 if f > .6 else 2)}, încredere {ro(sum(c) / len(c), 2)} din 1")
        if o:
            R.append(("Ce spun toate împreună, după îndoială (în probă: nu ajunge la plasă), " if m.proba else "Ce spun toate împreună, după îndoială, ") + "; ".join(o) + ".")
    for i, titlu in HOTARARI.items():
        r = _d(m.hot.get(i)) if m else {}
        if r:
            mot = sorted(((len(v), _t(k, 100)) for k, v in _d(r.get("motive")).items() if isinstance(v, list)), reverse=True)[:3]
            R.append(f"{titlu} ({'joacă în cont' if r.get('mod') == 'bani' else 'numai în umbră'}): {_t(r.get('text'), 200).rstrip('.') or 'fără text'}." + (" Stă deoparte: " + "; ".join(f"{cate(n, 'o piață', 'piețe')}: {k}" for n, k in mot) + "." if mot and f > .3 else ""))
    R += noaptea(stare.get("noapte"), f)
    r = _d(_d(cont).get("reteta"))
    if r.get("text"):
        R.append("În contul curajos: " + _t(r["text"], 400))
        R += [f"  {_t(x.get('nume'), 60)}: azi {ro(x.get('azi_cu'), 2, True)} cu straturile, {ro(x.get('azi_fara'), 2, True)} fără" + (f"; în {cate(int(nr(x.get('zile')) or 0), 'o zi întreagă', 'zile întregi')} {ro(x.get('cu_usd'), 2, True)} față de {ro(x.get('fara_usd'), 2, True)}, t {ro(x.get('t'), 1, True)}" if nr(x.get("zile")) else "") for x in _l(r.get("perechi"))[:5 if f > .6 else 2]]
    return R
