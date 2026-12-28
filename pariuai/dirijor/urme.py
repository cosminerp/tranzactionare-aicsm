"""Ce a făcut fiecare motor și fiecare creier în ultima oră și în ultima zi, și de ce.

Contul curajos scrie numai totalul de la început și pe cel de azi. Aici se păstrează, la cinci minute, câte o urmă a lui (tabelul `urme` din baza noastră); diferența dintre două urme e câștigul din acel timp,
cu tot cu pozițiile deschise. Cât a costat intrarea, ce s-a închis și pe ce piețe se citește din registrul contului (`date/curajos/curajos.db`), iar de ce a stat pe loc, din `parcurs.json`: numai citire.
Un fișier lipsă sau stricat = lipsește rândul lui, niciodată o eroare."""
from __future__ import annotations

import json
import re
import sqlite3
import statistics
from pathlib import Path

from .hotarari import BATRANUL, PIATA
from .unelte import ORA, ZI, ascunde, cate, citeste_json, durata, neutru, nr, ro, scurt

PAS_S, DESE_S, RARE_S = 300, 26 * ORA, 8 * ZI                # din cinci în cinci minute, 26 de ore; apoi câte una pe oră, opt zile
OBISNUIT_MIN, MISCA_USD = 24, 1.0                            # din câte ore se socotește cât se mișcă de obicei un motor; sub un USD pe oră nu e o mișcare cu care să compari
CHEIE = re.compile(r"[a-z0-9][a-z0-9_.:-]{0,45}")            # „plasa”, „batranul”, „c:ada-1”, „k1.5”

_d = lambda x: x if isinstance(x, dict) else {}
_l = lambda x: [y for y in x if isinstance(y, dict)] if isinstance(x, list) else []


# ---------- urmele ----------
def acum(c) -> dict | None:
    """Ce se păstrează din starea contului: valoarea, netul peste toate viețile, netul și tranzacțiile fiecărui motor („j”), netul și umplerile fiecărei umbre („u”)."""
    k = _d(_d(c).get("cont"))
    val = nr(k.get("valoare"))
    if val is None:
        return None
    net = next((y for y in (nr(k.get("net_toate_vietile")), nr(k.get("net_total")), val) if y is not None))
    ia = lambda L, a, b: {x["id"]: [nr(x[a]), nr(x.get(b)) or 0] for x in _l(L)[:60] if isinstance(x.get("id"), str) and CHEIE.fullmatch(x["id"]) and nr(x.get(a)) is not None}
    return {"v": nr(_d(c.get("viata")).get("nr")), "val": val, "net": net, "j": ia(c.get("jucatori"), "net_total", "tranzactii_total"), "u": ia(c.get("umbre"), "net_usd", "umpleri")}


def noteaza(B, c, t):
    """Nimic în primele minute de după o repornire a contului: creierele și umbrele lor nu sunt încă toate la loc, iar o urmă fără ele ar face din tot câștigul lor unul al ultimei ore."""
    la, u = nr(_d(c).get("scris_la")), B.una("SELECT MAX(t) FROM urme WHERE t<=?", t)
    if la is None or not -60 <= t - la < PAS_S or 0 <= t - (nr(c.get("pornit_la")) or 0) < 180 or u is not None and t - u < PAS_S or (x := acum(c)) is None:
        return
    with B:
        B.pune("DELETE FROM urme WHERE t>? OR t<? OR cap=0 AND t<?", t, t - RARE_S, t - DESE_S)      # și cele din viitor: ceasul a fost dat înapoi
        B.pune("INSERT INTO urme (t, cap, date) VALUES (?,?,?)", t, int(not B.una("SELECT 1 FROM urme WHERE t>=?", t - t % ORA)), json.dumps(x))


def urma(B, clipa) -> tuple | None:
    """(ora, urma) cea mai apropiată de clipa cerută: contul poate fi mai tânăr decât fereastra, sau noi am fost opriți."""
    a, b = (B.rand(f"SELECT t, date FROM urme WHERE t{s} ORDER BY t {o} LIMIT 1", clipa) for s, o in (("<=?", "DESC"), (">?", "ASC")))
    r = min((x for x in (a, b) if x), key=lambda x: abs(x["t"] - clipa), default=None)
    return (r["t"], json.loads(r["date"])) if r else None


def obisnuit(B) -> dict:
    """{motorul: cu câți USD se mișcă într-o oră obișnuită} (abaterea, din urmele pe oră); „cont” = tot contul. Lipsește cât nu sunt destule ore sau motorul stă mai mult pe loc."""
    R, P = [(r["t"], json.loads(r["date"])) for r in B.randuri("SELECT t, date FROM urme WHERE cap=1 ORDER BY t")], {}
    for (t0, a), (t1, b) in zip(R, R[1:]):
        if .7 * ORA <= t1 - t0 <= 1.4 * ORA:
            for k in b["j"]:
                P.setdefault(k, []).append(b["j"][k][0] - a["j"].get(k, [0])[0])
            P.setdefault("cont", []).append(b["net"] - a["net"])
    return {k: sd for k, v in P.items() if len(v) >= OBISNUIT_MIN and (sd := statistics.stdev(v)) >= MISCA_USD}


class Fereastra:
    """De la o urmă până acum: cât a făcut contul, fiecare motor și fiecare umbră."""

    def __init__(self, x, r, t):
        self.t0, a = r
        self.s, self.cont, self.alta_viata = t - self.t0, x["net"] - a["net"], x["v"] != a["v"]
        self.j, self.u = ({k: (v[0] - a[f].get(k, [0, 0])[0], v[1] - a[f].get(k, [0, 0])[1]) for k, v in x[f].items()} for f in ("j", "u"))

    @property
    def nume(self) -> str:
        """„ultima oră”, „ultimele 25 de minute”, „ultimele 24 de ore”."""
        return "ultima oră" if .9 <= self.s / ORA <= 1.15 else "ultimele " + durata(self.s)


def fereastra(B, c, t, de_la) -> Fereastra | None:
    """None = nu există încă o urmă de comparat, sau e de sub un sfert de oră."""
    x, r = acum(c), urma(B, de_la)
    return Fereastra(x, r, t) if x and r and t - r[0] >= 3 * PAS_S else None


def ferestre(B, c, t) -> tuple:
    """(ultima oră, ultima zi); a doua lipsește cât contul e prea tânăr ca să spună altceva decât prima."""
    ora, ziua = fereastra(B, c, t, t - ORA), fereastra(B, c, t, t - ZI)
    return ora, ziua if ziua is not None and (ora is None or ziua.s > 2 * ora.s) else None


def fata_de_batran(w: Fereastra | None, id_) -> tuple | None:
    """(creierul, Bătrânul, umplerile lui) în aceeași fereastră, pe umbre, deci pe aceeași piață și cu aceleași plafoane."""
    a, b = (w.u.get("c:" + id_), w.u.get(BATRANUL)) if w else (None, None)
    return (a[0], b[0], int(a[1])) if a and b else None


# ---------- registrul contului ----------
def _registru(data):
    f = Path(data) / "curajos" / "curajos.db"
    return sqlite3.connect(f.resolve().as_uri() + "?mode=ro", uri=True, timeout=2) if f.is_file() else None


def _randuri(data, sql, *p) -> list:
    try:
        con = _registru(data)
        if con is None:
            return []
        try:
            return con.execute(sql, p).fetchall()
        finally:
            con.close()
    except sqlite3.Error:                                    # alt fel de registru, sau prins chiar acum
        return []


def fapte(data, t0) -> dict:
    """{motorul: {intrari, usd, comision, pret, inchise}} de la clipa t0. `pret` = cu cât a intrat și a ieșit mai rău decât prețul corect din clipa aceea (minus = mai bine); `inchise` = [(piața, sensul, net)]."""
    o = {}
    ia = lambda j: o.setdefault(j, {"intrari": 0, "usd": 0.0, "comision": 0.0, "pret": 0.0, "inchise": []})
    for j, n, usd in _randuri(data, "SELECT jucator, COUNT(*), SUM(usd) FROM tranzactii WHERE cont='curajos' AND ce='deschide' AND t>=? GROUP BY jucator", int(t0 * 1000)):
        ia(j).update(intrari=n, usd=usd or 0.0)
    for j, com, pret in _randuri(data, "SELECT jucator, SUM(comision), SUM(CASE WHEN marcaj>0 THEN sens*(pret-marcaj)*cant END) FROM umpleri WHERE cont='curajos' AND t>=? GROUP BY jucator", int(t0 * 1000)):
        ia(j).update(comision=com or 0.0, pret=pret or 0.0)
    for j, pf, sens, net in _randuri(data, "SELECT jucator, piata, sens, net FROM pozitii_inchise WHERE cont='curajos' AND inchisa_la>=? AND net IS NOT NULL ORDER BY net DESC", int(t0 * 1000)):
        if isinstance(pf, str) and PIATA.fullmatch(pf):
            ia(j)["inchise"].append((pf, sens, net))
    return o


def pe_piete(data, t, zile=7, minim=5) -> list[tuple]:
    """[(piața, câte poziții încheiate, netul lor)] din ultimele zile, de la cea mai slabă la cea mai bună, numai cele cu destule."""
    return [(pf, n, net) for pf, n, net in _randuri(data, "SELECT piata, COUNT(*), SUM(net) FROM pozitii_inchise WHERE cont='curajos' AND inchisa_la>=? AND net IS NOT NULL GROUP BY piata HAVING COUNT(*)>=? ORDER BY SUM(net)", int((t - zile * ZI) * 1000), minim)
            if isinstance(pf, str) and PIATA.fullmatch(pf)]


def de_ce_nu(data, jucator) -> str | None:
    """„6 × nu mai e loc…; 4 × …”: de ce nu a intrat un motor la ultimele momente bune pe care le-a văzut."""
    N = {}
    for x in _l(_d(citeste_json(Path(data) / "curajos" / "parcurs.json")).get("drumuri")):
        nu = ascunde(_d(x.get("hotaraste")).get("nu"), 110) if x.get("stare") == "refuzata" and x.get("jucator") == jucator else ""
        nu = re.sub(r"[, ]*(?:la )?[\d.,]+%.*", "", nu)      # „așteaptă un preț mai bun, la 0,8% de cel corect”: cifra e a unei singure piețe
        if nu:
            N[nu] = N.get(nu, 0) + 1
    return neutru("; ".join(f"{n} × {k}" for k, n in sorted(N.items(), key=lambda x: -x[1])[:4])) or None


# ---------- în cuvinte ----------
def _inchise(L) -> str:
    if not L:
        return "nicio poziție încheiată"
    cap, coada = ([f"{scurt(pf)} {ro(n, 2, True)}" for pf, _s, n in X if (n > 0) == bun] for X, bun in ((L[:2], True), (L[-2:][::-1], False)))
    return (f"{cate(len(L), 'o poziție încheiată', 'poziții încheiate')}, {sum(n > 0 for *_x, n in L)} pe plus, net {ro(sum(n for *_x, n in L), 2, True)}"
            + (f" (cel mai bine {', '.join(cap)}" + (f"; cel mai rău {', '.join(coada)}" if coada else "") + ")" if cap else f" (cel mai rău {', '.join(coada)})" if coada else ""))


def _pe_scurt(net, x, s, sd) -> str:
    """O fereastră a unui motor: cât a făcut, din ce, cât e costul și cât mersul pieței, și dacă iese din obișnuit."""
    x = x or {"intrari": 0, "usd": 0.0, "comision": 0.0, "pret": 0.0, "inchise": []}
    t = f"{ro(net, 2, True)} USD; " + (f"{cate(x['intrari'], 'o intrare', 'intrări')} de {ro(x['usd'], 0)} USD, " if x["intrari"] else "nicio intrare, ") + _inchise(x["inchise"])
    if x["comision"] or x["pret"]:
        cost = x["comision"] + x["pret"]
        t += f". Costul: comision {ro(x['comision'])}, preț {'mai rău' if x['pret'] >= 0 else 'mai bun'} decât cel corect cu {ro(abs(x['pret']))}; fără el, {ro(net + cost, 2, True)} din mersul pieței"
    if sd:
        k = abs(net) / (sd * (s / ORA) ** .5)
        t += f". De obicei se mișcă cu ±{ro(sd * (s / ORA) ** .5, 0 if sd >= 10 else 1)} în atâta timp: " + ("e în mersul obișnuit" if k < 2 else "e neobișnuit de mult")
    return t + "."


def _surse(P, cu_sursa) -> str:
    """Pozițiile deschise ale unui motor: pe parte și, la direcție, după sursa principală (ce scrie înaintea primelor două puncte din „de ce”; la alte motoare acolo poate fi un text din afară)."""
    o, S = [], {}
    for sens in ("LONG", "SHORT"):
        L = [x for x in P if x.get("sens") == sens]
        if L:
            o.append(f"{sens} {len(L)} de {ro(sum(nr(x.get('usd')) or 0 for x in L), 0)} USD, net {ro(sum(nr(x.get('net')) or 0 for x in L), 2, True)}")
    for x in P if cu_sursa else ():
        sursa, _, rest = str(x.get("de_ce") or "").partition(": ")
        if rest and 3 <= len(sursa) <= 40:
            s = S.setdefault(neutru(ascunde(sursa, 40)), [0, 0.0])
            s[0], s[1] = s[0] + 1, s[1] + (nr(x.get("net")) or 0)
    return "; ".join(o) + (". După sursă: " + ", ".join(f"{k} {ro(v[1], 2, True)} ({v[0]})" for k, v in sorted(S.items(), key=lambda q: -q[1][0])[:5]) if S else "")


class Motoare:
    """Rândurile raportului: contul întreg, apoi fiecare motor. Citește o singură dată; `randuri(f)` le scrie mai lungi sau mai scurte. `ultima` = clipa gândirii dinainte."""

    def __init__(self, B, c, data, t, ultima=None):
        self.c, self.t = _d(c), t
        self.J = [x for x in _l(self.c.get("jucatori"))[:10] if isinstance(x.get("id"), str) and CHEIE.fullmatch(x["id"])]
        self.ore = self.ora, self.ziua = ferestre(B, self.c, t)
        self.ultima, self.sd = fereastra(B, self.c, t, ultima) if ultima else None, obisnuit(B)
        val = nr(_d(self.c.get("cont")).get("valoare")) or 0
        for x in self.J:
            if x["id"] not in self.sd and nr(x.get("oscilatie_zi_pct")):
                self.sd[x["id"]] = x["oscilatie_zi_pct"] / 100 * val / 24 ** .5      # cât spune motorul însuși, până sunt destule ore măsurate
        self.fapte = [(w, fapte(data, w.t0)) for w in self.ore if w is not None]
        self.nu = {x["id"]: de_ce_nu(data, x["id"]) for x in self.J}

    def randuri(self, f) -> list[str]:
        if not self.J:
            return []
        R, w = [], self.ultima
        if w is not None:
            R.append(f"De la verificarea ta dinainte ({durata(w.s)}): contul {ro(w.cont, 2, True)} USD" + "".join(f", {k} {ro(v[0], 2, True)}" for k, v in w.j.items() if v[0] or v[1]) + (f"; Bătrânul, pe umbra lui, {ro(w.u[BATRANUL][0], 2, True)}" if BATRANUL in w.u else "") + "." + (" Între timp s-a schimbat viața contului." if w.alta_viata else ""))
        if self.ora is None:
            R.append("Pe ore nu se poate socoti încă: contul merge de prea puțin timp.")
        for x in self.J:
            i, loc, P = x["id"], nr(x.get("loc_usd")), [p for p in _l(self.c.get("pozitii")) if p.get("jucator") == x["id"]]
            o = [f"{neutru(ascunde(x.get('nume'), 40)) or i} ({i}){', OPRIT' if x.get('pornit') is False else ''}" + (f", loc de {ro(loc, 0)} USD" if loc else "") + ": " + (neutru(ascunde(x.get("text"), max(120, int(330 * f)))) or "—")]
            o += [f"În {w.nume}: " + _pe_scurt(w.j.get(i, (0.0, 0))[0], F.get(i), w.s, self.sd.get(i)) for w, F in self.fapte]
            o.append(f"De la început: {ro(x.get('net_total'), 2, True)} USD, {cate(int(nr(x.get('tranzactii_total')) or 0), 'o tranzacție', 'tranzacții')}" + (f"; puterea măsurată {ro(x['putere'], 1)}" if nr(x.get("putere")) is not None else "") + ".")
            if P and f > .3:
                o.append("Ține acum: " + _surse(P, i == "directia") + ".")
            if self.nu[i] and f > .3:
                o.append(f"De ce nu a intrat, la ultimele momente văzute: {self.nu[i]}.")
            R.append("\n  ".join(o))
        return R
